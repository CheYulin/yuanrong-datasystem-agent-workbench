// Experimental current-OpenViking ABI port of the public PR #2520 Yuanrong
// bridge.
#include "datasystem/kv_client.h"
#include "openviking_cache_provider_v1.h"
#include "script_sources.h"
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <fcntl.h>
#include <fstream>
#include <functional>
#include <iomanip>
#include <limits>
#include <memory>
#include <mutex>
#include <nlohmann/json.hpp>
#include <random>
#include <sstream>
#include <stdexcept>
#include <string>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <vector>
using Json = nlohmann::json;
using namespace datasystem;
namespace {
struct Failure : std::runtime_error {
  int code;
  Failure(int c, const std::string &m) : std::runtime_error(m), code(c) {}
};
int64_t now_ms() {
  return std::chrono::duration_cast<std::chrono::milliseconds>(
             std::chrono::system_clock::now().time_since_epoch())
      .count();
}
std::string text(OvCacheByteSliceV1 s) {
  if (!s.data && s.len)
    throw Failure(OV_CACHE_STATUS_INVALID_ARGUMENT, "null borrowed input");
  return s.len ? std::string(reinterpret_cast<const char *>(s.data), s.len)
               : std::string();
}
std::string hex(const std::string &s) {
  constexpr char chars[] = "0123456789abcdef";
  std::string out;
  out.reserve(s.size() * 2);
  for (unsigned char c : s) {
    out.push_back(chars[c >> 4]);
    out.push_back(chars[c & 15]);
  }
  return out;
}
std::string unhex(const std::string &s) {
  auto digit = [](char c) -> unsigned {
    if (c >= '0' && c <= '9')
      return c - '0';
    if (c >= 'a' && c <= 'f')
      return c - 'a' + 10;
    throw Failure(OV_CACHE_STATUS_INVALID_DATA, "invalid encoded cache bytes");
  };
  if (s.size() % 2)
    throw Failure(OV_CACHE_STATUS_INVALID_DATA, "invalid encoded cache length");
  std::string out;
  out.reserve(s.size() / 2);
  for (size_t i = 0; i < s.size(); i += 2)
    out.push_back(char((digit(s[i]) << 4) | digit(s[i + 1])));
  return out;
}
int status_code(const Status &s) {
  switch (s.GetCode()) {
  case K_INVALID:
  case K_OUT_OF_RANGE:
  case K_FILE_NAME_TOO_LONG:
    return OV_CACHE_STATUS_INVALID_ARGUMENT;
  case K_MASTER_TIMEOUT:
  case K_RPC_DEADLINE_EXCEEDED:
  case K_FUTURE_TIMEOUT:
  case K_WORKER_TIMEOUT:
    return OV_CACHE_STATUS_TIMEOUT;
  case K_NOT_READY:
  case K_SHUTTING_DOWN:
  case K_WORKER_ABNORMAL:
  case K_CLIENT_WORKER_DISCONNECT:
  case K_RPC_UNAVAILABLE:
  case K_RPC_PEER_DEAD:
  case K_RPC_NETWORK_BLIP:
  case K_NO_AVAILABLE_WORKER:
    return OV_CACHE_STATUS_UNAVAILABLE;
  case K_NOT_AUTHORIZED:
    return OV_CACHE_STATUS_AUTHENTICATION;
  default:
    return OV_CACHE_STATUS_INTERNAL;
  }
}
bool missing(const Status &s) {
  return s.GetCode() == K_NOT_FOUND || s.GetCode() == K_NOT_FOUND_IN_L2CACHE;
}
void checked(const Status &s) {
  if (!s.IsOk())
    throw Failure(status_code(s), s.ToString());
}
enum Phase {
  OwnerRead,
  StateRead,
  Decode,
  Encode,
  StateWrite,
  HostCopy,
  PhaseCount
};
struct Measurements {
  std::array<uint64_t, PhaseCount> ns{};
  uint64_t lock_wait_ns = 0, state_read_bytes = 0, state_write_bytes = 0,
           output_bytes = 0;
};
thread_local Measurements *active_measurements = nullptr;
uint64_t monotonic_ns() {
  return std::chrono::duration_cast<std::chrono::nanoseconds>(
             std::chrono::steady_clock::now().time_since_epoch())
      .count();
}
struct PhaseTimer {
  Phase phase;
  uint64_t begin = monotonic_ns();
  Measurements *metrics = active_measurements;
  explicit PhaseTimer(Phase p) : phase(p) {}
  ~PhaseTimer() {
    if (metrics)
      metrics->ns[phase] += monotonic_ns() - begin;
  }
};
struct MeasureScope {
  Measurements *previous = active_measurements;
  explicit MeasureScope(Measurements &m) { active_measurements = &m; }
  ~MeasureScope() { active_measurements = previous; }
};
struct Allocations {
  const OvCacheHostApiV1 *host;
  struct Entry {
    uint8_t *p;
    size_t size, alignment;
  };
  std::vector<Entry> entries;
  explicit Allocations(const OvCacheHostApiV1 *h) : host(h) {}
  ~Allocations() {
    for (auto &e : entries)
      host->dealloc(e.p, e.size, e.alignment);
  }
  void *allocate(size_t n, size_t a) {
    if (!n)
      return nullptr;
    auto p = host->alloc(n, a);
    if (!p)
      throw Failure(OV_CACHE_STATUS_INTERNAL, "Host allocator refused output");
    try {
      entries.push_back({p, n, a});
    } catch (...) {
      host->dealloc(p, n, a);
      throw;
    }
    std::memset(p, 0, n);
    return p;
  }
  OvCacheOwnedBufferV1 copy(const std::string &s) {
    PhaseTimer timer(HostCopy);
    if (active_measurements)
      active_measurements->output_bytes += s.size();
    auto p = static_cast<uint8_t *>(allocate(s.size(), alignof(uint8_t)));
    if (p)
      std::memcpy(p, s.data(), s.size());
    return {p, s.size()};
  }
  void release() { entries.clear(); }
};
void error_buffer(const OvCacheHostApiV1 *host, OvCacheOwnedBufferV1 *out,
                  const std::string &msg) noexcept {
  if (!out || !host || !host->alloc || !host->dealloc)
    return;
  *out = {};
  try {
    Allocations a(host);
    *out = a.copy(msg.substr(0, 60000));
    a.release();
  } catch (...) {
    *out = {};
  }
}
struct State {
  const OvCacheHostApiV1 *host;
  std::shared_ptr<KVClient> client;
  std::string owner_key, state_key, token;
  std::mutex mutex, audit_mutex;
  int lock_fd = -1;
  bool initialized = false, owns = false, poisoned = false;
  size_t max_state_bytes = 32 * 1024 * 1024;
  std::ofstream audit;
  uint64_t sequence = 0;
  ~State() {
    try {
      if (initialized)
        (void)client->ShutDown();
    } catch (...) {
    }
    if (lock_fd >= 0)
      ::close(lock_fd);
  }
  void mutation(const Status &s) {
    if (!s.IsOk()) {
      poisoned = true;
      throw Failure(status_code(s),
                    s.ToString() +
                        "; mutation outcome unknown; handle fenced locally");
    }
  }
  void verify_owner() {
    PhaseTimer timer(OwnerRead);
    if (poisoned)
      throw Failure(OV_CACHE_STATUS_UNAVAILABLE,
                    "provider poisoned by prior uncertain mutation; use a "
                    "fresh namespace");
    std::string actual;
    auto s = client->Get(owner_key, actual);
    if (!s.IsOk()) {
      if (missing(s))
        throw Failure(OV_CACHE_STATUS_UNAVAILABLE,
                      "namespace owner key missing; no automatic reclaim");
      checked(s);
    }
    if (actual != token) {
      poisoned = true;
      throw Failure(OV_CACHE_STATUS_UNAVAILABLE, "namespace ownership changed");
    }
  }
  Json load() {
    verify_owner();
    std::string raw;
    Status s;
    {
      PhaseTimer timer(StateRead);
      s = client->Get(state_key, raw);
    }
    if (active_measurements)
      active_measurements->state_read_bytes = raw.size();
    if (missing(s))
      return Json{{"version", 1}, {"items", Json::object()}};
    checked(s);
    if (raw.size() > max_state_bytes)
      throw Failure(OV_CACHE_STATUS_INVALID_DATA,
                    "state record exceeds configured limit");
    PhaseTimer decode_timer(Decode);
    auto d = Json::parse(raw);
    if (!d.is_object() || d.value("version", 0) != 1 || !d.contains("items") ||
        !d["items"].is_object())
      throw Failure(OV_CACHE_STATUS_INVALID_DATA,
                    "invalid provider state record");
    auto &items = d["items"];
    const auto now = now_ms();
    for (auto i = items.begin(); i != items.end();) {
      if (i.value().value("expires", int64_t(0)) > 0 &&
          i.value()["expires"].get<int64_t>() <= now)
        i = items.erase(i);
      else
        ++i;
    }
    return d;
  }
  void save(const Json &d) {
    std::string raw;
    {
      PhaseTimer timer(Encode);
      raw = d.dump();
    }
    if (active_measurements)
      active_measurements->state_write_bytes = raw.size();
    if (raw.size() > max_state_bytes)
      throw Failure(OV_CACHE_STATUS_UNAVAILABLE,
                    "experimental whole-state record capacity exceeded");
    PhaseTimer timer(StateWrite);
    mutation(client->Set(state_key, StringView(raw.data(), raw.size())));
  }
};
State &state(void *p) {
  if (!p)
    throw Failure(OV_CACHE_STATUS_INVALID_ARGUMENT, "null provider handle");
  return *static_cast<State *>(p);
}
template <class F>
int call(void *p, OvCacheOwnedBufferV1 *error, const char *op, F fn) noexcept {
  if (error)
    *error = {};
  State *s = static_cast<State *>(p);
  if (!s)
    return OV_CACHE_STATUS_INVALID_ARGUMENT;
  const auto begin = monotonic_ns();
  const auto wall_begin = now_ms();
  const auto pid = getpid(), tid = static_cast<pid_t>(syscall(SYS_gettid));
  Measurements metrics;
  int code = OV_CACHE_STATUS_OK;
  try {
    std::unique_lock<std::mutex> lock(s->mutex);
    metrics.lock_wait_ns = monotonic_ns() - begin;
    MeasureScope scope(metrics);
    fn(*s);
  } catch (const Failure &e) {
    code = e.code;
    error_buffer(s->host, error, e.what());
  } catch (const Json::exception &e) {
    code = OV_CACHE_STATUS_INVALID_DATA;
    error_buffer(s->host, error, e.what());
  } catch (const std::exception &e) {
    code = OV_CACHE_STATUS_INTERNAL;
    error_buffer(s->host, error, e.what());
  } catch (...) {
    code = OV_CACHE_STATUS_INTERNAL;
    error_buffer(s->host, error, "unknown provider exception");
  }
  const auto end = monotonic_ns();
  if (s->audit.is_open()) {
    try {
      std::lock_guard<std::mutex> lock(s->audit_mutex);
      uint64_t accounted = metrics.lock_wait_ns;
      for (auto n : metrics.ns)
        accounted += n;
      Json row{{"sequence", ++s->sequence},
               {"operation", op},
               {"status", code},
               {"pid", pid},
               {"tid", tid},
               {"wall_ms", wall_begin},
               {"start_monotonic_ns", begin},
               {"end_monotonic_ns", end},
               {"duration_us", double(end - begin) / 1000.0},
               {"lock_wait_us", double(metrics.lock_wait_ns) / 1000.0},
               {"owner_get_us", double(metrics.ns[OwnerRead]) / 1000.0},
               {"state_get_us", double(metrics.ns[StateRead]) / 1000.0},
               {"decode_us", double(metrics.ns[Decode]) / 1000.0},
               {"encode_us", double(metrics.ns[Encode]) / 1000.0},
               {"state_set_us", double(metrics.ns[StateWrite]) / 1000.0},
               {"host_copy_us", double(metrics.ns[HostCopy]) / 1000.0},
               {"provider_other_us",
                double(end - begin > accounted ? end - begin - accounted : 0) /
                    1000.0},
               {"state_read_bytes", metrics.state_read_bytes},
               {"state_write_bytes", metrics.state_write_bytes},
               {"output_bytes", metrics.output_bytes},
               {"audit_emit_in_duration", false}};
      s->audit << row.dump() << '\n';
      s->audit.flush();
    } catch (...) {
    }
  }
  return code;
}
int64_t deadline(uint64_t ttl) {
  auto now = now_ms();
  if (ttl > uint64_t(std::numeric_limits<int64_t>::max() - now))
    throw Failure(OV_CACHE_STATUS_INVALID_ARGUMENT, "TTL overflow");
  return now + int64_t(ttl);
}
Json *find(Json &d, const std::string &key, const char *kind = nullptr) {
  auto &items = d["items"];
  auto i = items.find(hex(key));
  if (i == items.end())
    return nullptr;
  if (kind && i->value("kind", std::string()) != kind)
    throw Failure(OV_CACHE_STATUS_INVALID_DATA,
                  "cache key has a different data type");
  return &*i;
}
Json &ensure(Json &d, const std::string &key, const char *kind) {
  if (auto p = find(d, key, kind))
    return *p;
  auto &o = d["items"][hex(key)];
  o = {{"kind", kind}, {"expires", int64_t(0)}};
  if (std::string(kind) == "hash")
    o["fields"] = Json::object();
  if (std::string(kind) == "zset")
    o["members"] = Json::object();
  return o;
}
std::string hget(Json &d, const std::string &key, const std::string &field,
                 bool &present) {
  auto p = find(d, key, "hash");
  if (!p) {
    present = false;
    return {};
  }
  auto i = (*p)["fields"].find(hex(field));
  present = i != (*p)["fields"].end();
  return present ? unhex(i->get<std::string>()) : std::string();
}
uint64_t hset(Json &d, const std::string &key, const std::string &field,
              const std::string &value) {
  auto &f = ensure(d, key, "hash")["fields"];
  auto k = hex(field);
  bool fresh = !f.contains(k);
  f[k] = hex(value);
  return fresh ? 1 : 0;
}
uint64_t zadd(Json &d, const std::string &key, double score,
              const std::string &member) {
  if (!std::isfinite(score))
    throw Failure(OV_CACHE_STATUS_INVALID_ARGUMENT,
                  "sorted-set score must be finite");
  auto &m = ensure(d, key, "zset")["members"];
  auto k = hex(member);
  bool fresh = !m.contains(k);
  m[k] = score;
  return fresh ? 1 : 0;
}
std::vector<std::pair<std::string, double>> zsorted(Json &d,
                                                    const std::string &key) {
  std::vector<std::pair<std::string, double>> out;
  auto p = find(d, key, "zset");
  if (!p)
    return out;
  for (auto i = (*p)["members"].begin(); i != (*p)["members"].end(); ++i)
    out.emplace_back(unhex(i.key()), i.value().get<double>());
  std::sort(out.begin(), out.end(), [](const auto &a, const auto &b) {
    return a.second < b.second || (a.second == b.second && a.first < b.first);
  });
  return out;
}
// Redis glob subset used by CacheFS: literals, '*', '?', backslash escapes and
// character classes.
bool glob(const std::string &p, const std::string &s, size_t i = 0,
          size_t j = 0) {
  while (i < p.size()) {
    char c = p[i++];
    if (c == '*') {
      while (i < p.size() && p[i] == '*')
        ++i;
      for (size_t n = j; n <= s.size(); ++n)
        if (glob(p, s, i, n))
          return true;
      return false;
    }
    if (j == s.size())
      return false;
    if (c == '?') {
      ++j;
      continue;
    }
    if (c == '\\') {
      if (i < p.size())
        c = p[i++];
      if (c != s[j++])
        return false;
      continue;
    }
    if (c == '[') {
      bool invert = i < p.size() && p[i] == '^';
      if (invert)
        ++i;
      bool match = false, closed = false;
      while (i < p.size()) {
        if (p[i] == ']') {
          ++i;
          closed = true;
          break;
        }
        unsigned char lo = p[i++];
        if (lo == '\\' && i < p.size())
          lo = p[i++];
        unsigned char hi = lo;
        if (i + 1 < p.size() && p[i] == '-' && p[i + 1] != ']') {
          ++i;
          hi = p[i++];
        }
        if (static_cast<unsigned char>(s[j]) >= lo &&
            static_cast<unsigned char>(s[j]) <= hi)
          match = true;
      }
      if (!closed)
        throw Failure(OV_CACHE_STATUS_INVALID_ARGUMENT,
                      "unterminated glob class");
      if (match == invert)
        return false;
      ++j;
      continue;
    }
    if (c != s[j++])
      return false;
  }
  return j == s.size();
}
OvCacheOwnedBufferArrayV1 array(Allocations &a,
                                const std::vector<std::string> &values) {
  if (values.size() > 100000)
    throw Failure(OV_CACHE_STATUS_INVALID_DATA, "too many array results");
  auto p = static_cast<OvCacheOwnedBufferV1 *>(
      a.allocate(values.size() * sizeof(OvCacheOwnedBufferV1),
                 alignof(OvCacheOwnedBufferV1)));
  for (size_t i = 0; i < values.size(); ++i)
    p[i] = a.copy(values[i]);
  return {p, values.size()};
}
struct Value {
  uint32_t kind = OV_CACHE_SCRIPT_NULL;
  std::string bytes;
  int64_t integer = 0;
  std::vector<Value> children;
  static Value number(int64_t n) {
    Value v;
    v.kind = OV_CACHE_SCRIPT_INTEGER;
    v.integer = n;
    return v;
  }
  static Value buffer(std::string s) {
    Value v;
    v.kind = OV_CACHE_SCRIPT_BYTES;
    v.bytes = std::move(s);
    return v;
  }
  static Value list(std::vector<Value> a) {
    Value v;
    v.kind = OV_CACHE_SCRIPT_ARRAY;
    v.children = std::move(a);
    return v;
  }
};
OvCacheScriptValueV1 pack(Allocations &a, const Value &v) {
  OvCacheScriptValueV1 out{};
  out.kind = v.kind;
  if (v.kind == OV_CACHE_SCRIPT_INTEGER)
    out.integer = v.integer;
  if (v.kind == OV_CACHE_SCRIPT_BYTES)
    out.bytes = a.copy(v.bytes);
  if (v.kind == OV_CACHE_SCRIPT_ARRAY) {
    out.items_len = v.children.size();
    out.items = static_cast<OvCacheScriptValueV1 *>(
        a.allocate(out.items_len * sizeof(OvCacheScriptValueV1),
                   alignof(OvCacheScriptValueV1)));
    for (size_t i = 0; i < out.items_len; ++i)
      out.items[i] = pack(a, v.children[i]);
  }
  return out;
}
uint64_t unsigned_number(const std::string &s) {
  size_t n = 0;
  auto v = std::stoull(s, &n);
  if (n != s.size() || s.empty() || s[0] == '-')
    throw Failure(OV_CACHE_STATUS_INVALID_ARGUMENT,
                  "invalid unsigned script argument");
  return v;
}
double real_number(const std::string &s, bool range = false) {
  size_t n = 0;
  auto v = std::stod(s, &n);
  if (n != s.size() || std::isnan(v) || (!range && !std::isfinite(v)))
    throw Failure(OV_CACHE_STATUS_INVALID_ARGUMENT,
                  "invalid numeric script argument");
  return v;
}
std::vector<std::string> inputs(const OvCacheByteSliceV1 *p, size_t n) {
  if (n && !p)
    throw Failure(OV_CACHE_STATUS_INVALID_ARGUMENT, "null input array");
  if (n > 100000)
    throw Failure(OV_CACHE_STATUS_INVALID_ARGUMENT, "too many input items");
  std::vector<std::string> a;
  a.reserve(n);
  for (size_t i = 0; i < n; ++i)
    a.push_back(text(p[i]));
  return a;
}
int create(const OvCacheHostApiV1 *host, OvCacheByteSliceV1 params,
           void **output, OvCacheOwnedBufferV1 *error) noexcept {
  if (output)
    *output = nullptr;
  if (error)
    *error = {};
  if (!output || !host || host->abi_version != 1 ||
      host->struct_size < sizeof(OvCacheHostApiV1) || !host->alloc ||
      !host->dealloc)
    return OV_CACHE_STATUS_INVALID_ARGUMENT;
  try {
    auto cfg = Json::parse(text(params));
    if (!cfg.value("single_host_exclusive", false))
      throw Failure(
          OV_CACHE_STATUS_INVALID_ARGUMENT,
          "experimental provider requires single_host_exclusive=true");
    auto ns = cfg.at("namespace").get<std::string>();
    if (ns.empty() || ns.size() > 64 ||
        !std::all_of(ns.begin(), ns.end(), [](unsigned char c) {
          return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
                 (c >= '0' && c <= '9') || c == '_';
        }))
      throw Failure(
          OV_CACHE_STATUS_INVALID_ARGUMENT,
          "namespace must be 1..64 ASCII alphanumeric/underscore characters");
    auto s = std::make_unique<State>();
    s->host = host;
    s->owner_key = "ovyr_owner_" + ns;
    s->state_key = "ovyr_state_" + ns;
    s->max_state_bytes = cfg.value("max_state_bytes", size_t(32 * 1024 * 1024));
    if (s->max_state_bytes == 0 || s->max_state_bytes > 64 * 1024 * 1024)
      throw Failure(OV_CACHE_STATUS_INVALID_ARGUMENT,
                    "max_state_bytes must be 1..64MiB");
    auto lock_path = "/tmp/openviking_yuanrong_" + ns + ".lock";
    s->lock_fd = ::open(lock_path.c_str(),
                        O_CREAT | O_RDWR | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (s->lock_fd < 0 || flock(s->lock_fd, LOCK_EX | LOCK_NB) != 0)
      throw Failure(OV_CACHE_STATUS_UNAVAILABLE,
                    "namespace already locked on this host");
    struct stat lock_stat {};
    if (fstat(s->lock_fd, &lock_stat) != 0 || lock_stat.st_size != 0)
      throw Failure(OV_CACHE_STATUS_UNAVAILABLE,
                    "namespace has an uncleared crash/uncertain-close marker; "
                    "use a fresh namespace");
    ConnectOptions options;
    options.host = cfg.value("host", std::string("127.0.0.1"));
    options.port = cfg.value("port", int32_t(31501));
    options.connectTimeoutMs = cfg.value("connect_timeout_ms", int32_t(10000));
    options.requestTimeoutMs = cfg.value("request_timeout_ms", int32_t(5000));
    if (options.port <= 0 || options.port > 65535 ||
        options.connectTimeoutMs <= 0 || options.requestTimeoutMs <= 0)
      throw Failure(OV_CACHE_STATUS_INVALID_ARGUMENT,
                    "invalid endpoint/timeouts");
    s->client = std::make_shared<KVClient>(options);
    KVClientConfig::Builder builder;
    if (cfg.contains("client_log_dir"))
      builder.LogDir(cfg.at("client_log_dir").get<std::string>());
    if (cfg.contains("client_log_name"))
      builder.LogName(cfg.at("client_log_name").get<std::string>());
    const auto trace_threshold = cfg.value("trace_threshold_us", uint64_t(0));
    if (trace_threshold)
      builder.MonitorConfigPath("");
    KVClientConfig client_config;
    checked(builder.Build(client_config));
    checked(s->client->Init(client_config));
    s->initialized = true;
    if (trace_threshold) {
      Json update{
          {"client_slow_log_process_slower_than",
           std::to_string(trace_threshold)},
          {"client_slow_log_rpc_slower_than", std::to_string(trace_threshold)}};
      checked(s->client->UpdateConfig(update.dump()));
    }
    std::random_device rnd;
    std::ostringstream token;
    for (int i = 0; i < 8; ++i)
      token << std::hex << std::setw(8) << std::setfill('0') << rnd();
    s->token = token.str();
    const auto marker = std::string("ACTIVE ") + s->token + "\n";
    if (::write(s->lock_fd, marker.data(), marker.size()) !=
            static_cast<ssize_t>(marker.size()) ||
        fsync(s->lock_fd) != 0)
      throw Failure(OV_CACHE_STATUS_UNAVAILABLE,
                    "cannot persist namespace ownership marker");
    SetParam owner_options;
    owner_options.existence = ExistenceOpt::NX;
    checked(s->client->Set(s->owner_key,
                           StringView(s->token.data(), s->token.size()),
                           owner_options));
    std::string actual;
    checked(s->client->Get(s->owner_key, actual));
    if (actual != s->token)
      throw Failure(OV_CACHE_STATUS_UNAVAILABLE,
                    "namespace already owned; use a fresh namespace, never "
                    "delete an active owner");
    s->owns = true;
    // Initial validation is read-only: existing cache state survives a clean
    // provider restart.
    (void)s->load();
    const auto audit = cfg.value("audit_path", std::string());
    if (!audit.empty()) {
      s->audit.open(audit, std::ios::app);
      if (!s->audit)
        throw Failure(OV_CACHE_STATUS_INVALID_ARGUMENT,
                      "cannot open audit_path");
    }
    *output = s.release();
    return OV_CACHE_STATUS_OK;
  } catch (const Failure &e) {
    error_buffer(host, error, e.what());
    return e.code;
  } catch (const std::exception &e) {
    error_buffer(host, error, e.what());
    return OV_CACHE_STATUS_INVALID_ARGUMENT;
  } catch (...) {
    error_buffer(host, error, "provider create exception");
    return OV_CACHE_STATUS_INTERNAL;
  }
}
int ping(void *p, OvCacheOwnedBufferV1 *e) {
  return call(p, e, "ping", [](State &s) {
    s.verify_owner();
    checked(s.client->HealthCheck());
  });
}
int close_provider(void *p, OvCacheOwnedBufferV1 *e) noexcept {
  if (e)
    *e = {};
  if (!p)
    return OV_CACHE_STATUS_INVALID_ARGUMENT;
  std::unique_ptr<State> s(static_cast<State *>(p));
  int code = OV_CACHE_STATUS_OK;
  try {
    std::lock_guard<std::mutex> lock(s->mutex);
    if (s->owns && !s->poisoned) {
      s->verify_owner();
      s->mutation(s->client->Del(s->owner_key));
      s->owns = false;
    }
  } catch (const Failure &x) {
    code = x.code;
    error_buffer(s->host, e, x.what());
  } catch (const std::exception &x) {
    code = OV_CACHE_STATUS_INTERNAL;
    error_buffer(s->host, e, x.what());
  } catch (...) {
    code = OV_CACHE_STATUS_INTERNAL;
    error_buffer(s->host, e, "owner close exception");
  }
  try {
    if (s->initialized) {
      auto status = s->client->ShutDown();
      s->initialized = false;
      if (!status.IsOk() && code == OV_CACHE_STATUS_OK) {
        code = status_code(status);
        error_buffer(s->host, e, status.ToString());
      }
    }
  } catch (const std::exception &x) {
    code = OV_CACHE_STATUS_INTERNAL;
    error_buffer(s->host, e, x.what());
  } catch (...) {
    code = OV_CACHE_STATUS_INTERNAL;
    error_buffer(s->host, e, "shutdown exception");
  }
  if (s->poisoned && code == OV_CACHE_STATUS_OK) {
    code = OV_CACHE_STATUS_UNAVAILABLE;
    error_buffer(s->host, e,
                 "uncertain mutation: namespace remains fenced after close");
  }
  if (code == OV_CACHE_STATUS_OK &&
      (ftruncate(s->lock_fd, 0) != 0 || fsync(s->lock_fd) != 0)) {
    code = OV_CACHE_STATUS_INTERNAL;
    error_buffer(s->host, e, "cannot clear clean-close marker");
  }
  return code;
}
int get(void *p, OvCacheByteSliceV1 k, OvCacheOptionalOwnedBufferV1 *out,
        OvCacheOwnedBufferV1 *e) {
  if (!out)
    return OV_CACHE_STATUS_INVALID_ARGUMENT;
  *out = {};
  return call(p, e, "get", [&](State &s) {
    auto d = s.load();
    auto x = find(d, text(k), "string");
    if (x) {
      Allocations a(s.host);
      OvCacheOptionalOwnedBufferV1 v{};
      v.value = a.copy(unhex((*x)["value"].get<std::string>()));
      v.present = 1;
      *out = v;
      a.release();
    }
  });
}
int set(void *p, OvCacheByteSliceV1 k, OvCacheByteSliceV1 v,
        OvCacheSetOptionsV1 options, uint8_t *out, OvCacheOwnedBufferV1 *e) {
  if (!out)
    return OV_CACHE_STATUS_INVALID_ARGUMENT;
  *out = 0;
  return call(p, e, "set", [&](State &s) {
    if (options.expiration_ms < -1 ||
        options.condition > OV_CACHE_SET_CONDITION_XX ||
        (options.keep_ttl && options.expiration_ms >= 0))
      throw Failure(OV_CACHE_STATUS_INVALID_ARGUMENT, "invalid SetOptions");
    auto d = s.load();
    auto key = text(k);
    auto old = find(d, key);
    bool exists = old != nullptr;
    if ((options.condition == OV_CACHE_SET_CONDITION_NX && exists) ||
        (options.condition == OV_CACHE_SET_CONDITION_XX && !exists)) {
      *out = OV_CACHE_SET_CONDITION_NOT_MET;
      return;
    }
    int64_t expires =
        options.keep_ttl && old ? old->value("expires", int64_t(0)) : 0;
    if (options.expiration_ms >= 0)
      expires = deadline(uint64_t(options.expiration_ms));
    d["items"][hex(key)] = {
        {"kind", "string"}, {"value", hex(text(v))}, {"expires", expires}};
    s.save(d);
    *out = OV_CACHE_SET_APPLIED;
  });
}
int del(void *p, const OvCacheByteSliceV1 *keys, size_t n, uint64_t *out,
        OvCacheOwnedBufferV1 *e) {
  if (!out)
    return OV_CACHE_STATUS_INVALID_ARGUMENT;
  *out = 0;
  return call(p, e, "del", [&](State &s) {
    auto ks = inputs(keys, n);
    auto d = s.load();
    uint64_t removed = 0;
    for (auto &k : ks)
      removed += d["items"].erase(hex(k));
    if (removed)
      s.save(d);
    *out = removed;
  });
}
int mget(void *p, const OvCacheByteSliceV1 *keys, size_t n,
         OvCacheOptionalOwnedBufferArrayV1 *out, OvCacheOwnedBufferV1 *e) {
  if (!out)
    return OV_CACHE_STATUS_INVALID_ARGUMENT;
  *out = {};
  return call(p, e, "mget", [&](State &s) {
    auto ks = inputs(keys, n);
    auto d = s.load();
    Allocations a(s.host);
    auto items = static_cast<OvCacheOptionalOwnedBufferV1 *>(
        a.allocate(n * sizeof(OvCacheOptionalOwnedBufferV1),
                   alignof(OvCacheOptionalOwnedBufferV1)));
    for (size_t i = 0; i < n; ++i) {
      auto x = find(d, ks[i]);
      if (x && x->value("kind", std::string()) == "string") {
        items[i].present = 1;
        items[i].value = a.copy(unhex((*x)["value"].get<std::string>()));
      }
    }
    *out = {items, n};
    a.release();
  });
}
int mset(void *p, const OvCacheKeyValueV1 *entries, size_t n,
         OvCacheOwnedBufferV1 *e) {
  return call(p, e, "mset", [&](State &s) {
    if (n && !entries)
      throw Failure(OV_CACHE_STATUS_INVALID_ARGUMENT, "null entries");
    auto d = s.load();
    for (size_t i = 0; i < n; ++i)
      d["items"][hex(text(entries[i].key))] = {
          {"kind", "string"},
          {"value", hex(text(entries[i].value))},
          {"expires", int64_t(0)}};
    if (n)
      s.save(d);
  });
}
int expire(void *p, OvCacheByteSliceV1 k, uint64_t ms, uint8_t *out,
           OvCacheOwnedBufferV1 *e) {
  if (!out)
    return OV_CACHE_STATUS_INVALID_ARGUMENT;
  *out = 0;
  return call(p, e, "expire", [&](State &s) {
    auto d = s.load();
    if (auto x = find(d, text(k))) {
      if (!ms)
        d["items"].erase(hex(text(k)));
      else
        (*x)["expires"] = deadline(ms);
      s.save(d);
      *out = 1;
    }
  });
}
int hash_get(void *p, OvCacheByteSliceV1 k, OvCacheByteSliceV1 f,
             OvCacheOptionalOwnedBufferV1 *out, OvCacheOwnedBufferV1 *e) {
  if (!out)
    return OV_CACHE_STATUS_INVALID_ARGUMENT;
  *out = {};
  return call(p, e, "hget", [&](State &s) {
    auto d = s.load();
    bool present;
    auto value = hget(d, text(k), text(f), present);
    if (present) {
      Allocations a(s.host);
      OvCacheOptionalOwnedBufferV1 v{};
      v.present = 1;
      v.value = a.copy(value);
      *out = v;
      a.release();
    }
  });
}
int hash_set(void *p, OvCacheByteSliceV1 k, OvCacheByteSliceV1 f,
             OvCacheByteSliceV1 v, uint64_t *out, OvCacheOwnedBufferV1 *e) {
  if (!out)
    return OV_CACHE_STATUS_INVALID_ARGUMENT;
  *out = 0;
  return call(p, e, "hset", [&](State &s) {
    auto d = s.load();
    auto n = hset(d, text(k), text(f), text(v));
    s.save(d);
    *out = n;
  });
}
int sorted_add(void *p, OvCacheByteSliceV1 k, double score,
               OvCacheByteSliceV1 member, uint64_t *out,
               OvCacheOwnedBufferV1 *e) {
  if (!out)
    return OV_CACHE_STATUS_INVALID_ARGUMENT;
  *out = 0;
  return call(p, e, "zadd", [&](State &s) {
    auto d = s.load();
    auto n = zadd(d, text(k), score, text(member));
    s.save(d);
    *out = n;
  });
}
int sorted_scan(void *p, OvCacheByteSliceV1 k, OvCacheByteSliceV1 pattern,
                uint32_t count, OvCacheOwnedBufferArrayV1 *out,
                OvCacheOwnedBufferV1 *e) {
  if (!out)
    return OV_CACHE_STATUS_INVALID_ARGUMENT;
  *out = {};
  return call(p, e, "zscan", [&](State &s) {
    (void)count;
    auto d = s.load();
    auto pat = text(pattern);
    std::vector<std::string> v;
    for (auto &x : zsorted(d, text(k)))
      if (glob(pat, x.first))
        v.push_back(x.first);
    Allocations a(s.host);
    *out = array(a, v);
    a.release();
  });
}
int sorted_range(void *p, OvCacheByteSliceV1 k, double min, double max,
                 uint32_t limit, OvCacheOwnedBufferArrayV1 *out,
                 OvCacheOwnedBufferV1 *e) {
  if (!out)
    return OV_CACHE_STATUS_INVALID_ARGUMENT;
  *out = {};
  return call(p, e, "zrangebyscore", [&](State &s) {
    if (std::isnan(min) || std::isnan(max))
      throw Failure(OV_CACHE_STATUS_INVALID_ARGUMENT, "NaN score range");
    auto d = s.load();
    std::vector<std::string> v;
    if (limit)
      for (auto &x : zsorted(d, text(k)))
        if (x.second >= min && x.second <= max) {
          v.push_back(x.first);
          if (v.size() >= limit)
            break;
        }
    Allocations a(s.host);
    *out = array(a, v);
    a.release();
  });
}
int sorted_remove(void *p, OvCacheByteSliceV1 k,
                  const OvCacheByteSliceV1 *members, size_t n, uint64_t *out,
                  OvCacheOwnedBufferV1 *e) {
  if (!out)
    return OV_CACHE_STATUS_INVALID_ARGUMENT;
  *out = 0;
  return call(p, e, "zrem", [&](State &s) {
    auto names = inputs(members, n);
    auto d = s.load();
    auto x = find(d, text(k), "zset");
    uint64_t removed = 0;
    if (x) {
      for (auto &name : names)
        removed += (*x)["members"].erase(hex(name));
      if ((*x)["members"].empty())
        d["items"].erase(hex(text(k)));
      if (removed)
        s.save(d);
    }
    *out = removed;
  });
}
int script(void *p, OvCacheByteSliceV1 id, OvCacheByteSliceV1 source,
           const OvCacheByteSliceV1 *keys, size_t nk,
           const OvCacheByteSliceV1 *args, size_t na, OvCacheScriptValueV1 *out,
           OvCacheOwnedBufferV1 *e) {
  if (!out)
    return OV_CACHE_STATUS_INVALID_ARGUMENT;
  *out = {};
  return call(p, e, "execute_script", [&](State &s) {
    auto name = text(id);
    if (text(source) != expected_script_source(name))
      throw Failure(OV_CACHE_STATUS_UNSUPPORTED_OPERATION,
                    "script source differs from pinned contract");
    auto ks = inputs(keys, nk), a = inputs(args, na);
    auto d = s.load();
    Value result;
    bool changed = false;
    if (name == "ragfs.cache.query.begin_fill.v1") {
      if (nk != 2 || na != 6)
        throw Failure(OV_CACHE_STATUS_INVALID_ARGUMENT,
                      "begin_fill arity mismatch");
      bool present;
      auto epoch = hget(d, ks[0], "__epoch", present);
      bool created = !present;
      if (created) {
        epoch = a[1];
        hset(d, ks[0], "__epoch", epoch);
      }
      bool hit;
      auto value = hget(d, ks[0], a[0], hit);
      auto ttl = unsigned_number(a[2]);
      auto &bucket = ensure(d, ks[0], "hash");
      double score;
      if (ttl) {
        bucket["expires"] = deadline(ttl);
        score = real_number(a[4]) + double(ttl);
      } else if (created) {
        auto pending = unsigned_number(a[3]);
        bucket["expires"] = deadline(pending);
        score = real_number(a[4]) + double(pending);
      } else {
        auto expires = bucket.value("expires", int64_t(0));
        score = expires > 0
                    ? real_number(a[4]) +
                          double(std::max<int64_t>(0, expires - now_ms()))
                    : real_number(a[5]);
      }
      zadd(d, ks[1], score, ks[0]);
      changed = true;
      result = Value::list({Value::buffer(epoch), Value::number(hit ? 1 : 0)});
      if (hit)
        result.children.push_back(Value::buffer(value));
    } else if (name == "ragfs.cache.query.fill_if_epoch.v1") {
      if (nk != 2 || na != 6)
        throw Failure(OV_CACHE_STATUS_INVALID_ARGUMENT,
                      "fill_if_epoch arity mismatch");
      bool present;
      auto epoch = hget(d, ks[0], "__epoch", present);
      if (!present || epoch != a[0])
        result = Value::number(0);
      else {
        hset(d, ks[0], a[1], a[2]);
        auto ttl = unsigned_number(a[3]);
        auto &bucket = ensure(d, ks[0], "hash");
        bucket["expires"] = ttl ? deadline(ttl) : 0;
        zadd(d, ks[1],
             ttl ? real_number(a[4]) + double(ttl) : real_number(a[5]), ks[0]);
        changed = true;
        result = Value::number(1);
      }
    } else if (name == "ragfs.cache.query.delete_bucket.v1") {
      if (na) {
        if (nk != 1 || na != 4 || a[0] != "cleanup_expired")
          throw Failure(OV_CACHE_STATUS_INVALID_ARGUMENT,
                        "cleanup_expired arity/mode mismatch");
        auto max = unsigned_number(a[3]);
        auto lo = real_number(a[1], true), hi = real_number(a[2], true);
        uint64_t removed = 0;
        auto index = find(d, ks[0], "zset");
        if (index && max) {
          std::vector<std::string> candidates;
          for (auto &x : zsorted(d, ks[0]))
            if (x.second >= lo && x.second <= hi) {
              candidates.push_back(x.first);
              if (candidates.size() >= max)
                break;
            }
          for (auto &key : candidates)
            if (!find(d, key))
              removed += (*index)["members"].erase(hex(key));
          if ((*index)["members"].empty())
            d["items"].erase(hex(ks[0]));
        }
        changed = removed > 0;
        result = Value::number(int64_t(removed));
      } else {
        if (nk != 2)
          throw Failure(OV_CACHE_STATUS_INVALID_ARGUMENT,
                        "delete_bucket arity mismatch");
        d["items"].erase(hex(ks[0]));
        if (auto index = find(d, ks[1], "zset")) {
          (*index)["members"].erase(hex(ks[0]));
          if ((*index)["members"].empty())
            d["items"].erase(hex(ks[1]));
        }
        changed = true;
        result = Value::number(1);
      }
    } else
      throw Failure(OV_CACHE_STATUS_UNSUPPORTED_OPERATION,
                    "unsupported named script: " + name);
    Allocations alloc(s.host);
    auto packed = pack(alloc, result);
    if (changed)
      s.save(d);
    *out = packed;
    alloc.release();
  });
}
} // namespace
extern "C" OV_CACHE_PROVIDER_EXPORT const OvCacheProviderApiV1 *
openviking_cache_provider_v1(void) {
  static const OvCacheProviderApiV1 api = [] {
    OvCacheProviderApiV1 a{};
    a.abi_version = OV_CACHE_PROVIDER_ABI_V1;
    a.struct_size = sizeof(a);
    a.create = create;
    a.ping = ping;
    a.close = close_provider;
    a.get = get;
    a.set = set;
    a.del = del;
    a.unlink = del;
    a.mget = mget;
    a.mset = mset;
    a.expire = expire;
    a.hget = hash_get;
    a.hset = hash_set;
    a.zadd = sorted_add;
    a.zscan = sorted_scan;
    a.zrangebyscore = sorted_range;
    a.zrem = sorted_remove;
    a.execute_script = script;
    return a;
  }();
  return &api;
}

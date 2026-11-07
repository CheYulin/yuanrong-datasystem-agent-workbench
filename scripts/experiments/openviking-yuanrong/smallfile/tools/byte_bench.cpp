#include <algorithm>
#include <atomic>
#include <barrier>
#include <chrono>
#include <cmath>
#include <cstring>
#include <datasystem/kv_client.h>
#include <filesystem>
#include <fstream>
#include <hiredis.h>
#include <iomanip>
#include <iostream>
#include <memory>
#include <numeric>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

using Clock = std::chrono::steady_clock;
using Ns = std::chrono::nanoseconds;
static int64_t ns() { return std::chrono::duration_cast<Ns>(Clock::now().time_since_epoch()).count(); }
static int64_t wallns() {
    return std::chrono::duration_cast<Ns>(std::chrono::system_clock::now().time_since_epoch()).count();
}
static std::string quoted(const std::string &s) {
    std::ostringstream o;
    o << '"';
    for (unsigned char c : s) {
        if (c == '"' || c == '\\')
            o << '\\' << c;
        else if (c < 32)
            o << "\\u" << std::hex << std::setw(4) << std::setfill('0') << int(c) << std::dec;
        else
            o << c;
    }
    return o.str() + '"';
}
struct Options {
    std::string backend, mode = "local", host = "127.0.0.1", prefix, output, op = "get", logdir, stats_dir;
    int port = 0, alternate_port = 0, threads = 1, keys = 1024, size = 4096, iterations = 0, ttl = 0;
    double seconds = 5, warmup = 1;
    bool trace = false;
};
Options parse(int argc, char **argv) {
    Options a;
    for (int i = 1; i < argc; ++i) {
        std::string k = argv[i];
        if (k == "--trace") {
            a.trace = true;
            continue;
        }
        if (++i >= argc)
            throw std::runtime_error("Missing option value: " + k);
        std::string v = argv[i];
        if (k == "--backend")
            a.backend = v;
        else if (k == "--mode")
            a.mode = v;
        else if (k == "--host")
            a.host = v;
        else if (k == "--port")
            a.port = std::stoi(v);
        else if (k == "--alternate-port")
            a.alternate_port = std::stoi(v);
        else if (k == "--prefix")
            a.prefix = v;
        else if (k == "--output")
            a.output = v;
        else if (k == "--op")
            a.op = v;
        else if (k == "--threads")
            a.threads = std::stoi(v);
        else if (k == "--keys")
            a.keys = std::stoi(v);
        else if (k == "--size")
            a.size = std::stoi(v);
        else if (k == "--seconds")
            a.seconds = std::stod(v);
        else if (k == "--warmup")
            a.warmup = std::stod(v);
        else if (k == "--iterations")
            a.iterations = std::stoi(v);
        else if (k == "--logdir")
            a.logdir = v;
        else if (k == "--ttl")
            a.ttl = std::stoi(v);
        else if (k == "--stats-dir")
            a.stats_dir = v;
        else
            throw std::runtime_error("Unknown option: " + k);
    }
    if (a.backend != "yr" && a.backend != "redis" && a.backend != "valkey" && a.backend != "dragonfly")
        throw std::runtime_error("Invalid backend");
    if (a.mode != "local" && a.mode != "meta")
        throw std::runtime_error("Invalid mode");
    if (a.op != "get" && a.op != "set")
        throw std::runtime_error("Invalid op");
    if (a.threads < 1 || a.threads > 64 || a.keys < a.threads || a.keys > 65536 || a.size < 32 ||
        a.size > 1048576 || a.seconds <= 0 || a.seconds > 60 || a.warmup < 0 || a.warmup > 10 ||
        a.port < 1025 || a.port > 65535 || a.output.empty() || a.prefix.empty() || a.prefix.size() > 40 ||
        a.ttl < 0)
        throw std::runtime_error("Invalid experiment bounds");
    if (a.trace && (a.iterations <= 0 || a.iterations > 10000 || a.logdir.empty()))
        throw std::runtime_error("Trace requires bounded iterations and logdir");
    if (a.alternate_port && (a.backend != "yr" || a.alternate_port < 1025 || a.alternate_port > 65535 ||
                             a.alternate_port == a.port))
        throw std::runtime_error("Invalid alternate Worker port");
    if (!a.stats_dir.empty() && a.backend == "yr")
        throw std::runtime_error("RESP INFO applies only to RESP backends");
    return a;
}
class Client {
  public:
    explicit Client(const Options &a) : a_(a) {
        if (a.backend == "yr") {
            datasystem::ConnectOptions c;
            c.host = a.host;
            c.port = a.port;
            c.connectTimeoutMs = 5000;
            c.requestTimeoutMs = 5000;
            c.enableLocalCache = (a.mode == "local");
            c.dataPlacementPolicy = a.mode == "meta" ? datasystem::DataPlacementPolicy::PREFERRED_META_OWNER
                                                     : datasystem::DataPlacementPolicy::PREFERRED_SAME_NODE;
            yr_ = std::make_unique<datasystem::KVClient>(c);
            datasystem::KVClientConfig config;
            auto status = datasystem::KVClientConfig::Builder()
                              .LogDir(a.logdir)
                              .LogMonitorEnable(a.trace)
                              .VLogLevel(a.trace ? 1 : 0)
                              .MinLogLevel(a.trace ? 0 : 2)
                              .MaxLogFileNum(0)
                              .MonitorConfigPath("")
                              .Build(config);
            if (!status.IsOk())
                throw std::runtime_error(status.ToString());
            status = yr_->Init(config);
            if (!status.IsOk())
                throw std::runtime_error("YR Init: " + status.ToString());
            status = yr_->UpdateConfig(
                a.trace
                    ? R"({"client_slow_log_process_slower_than":"1","client_slow_log_rpc_slower_than":"1","request_sample_rate":"1","access_sample_rate":"1","diagnostic_sample_rate":"1"})"
                    : R"({"client_slow_log_process_slower_than":"0","client_slow_log_rpc_slower_than":"0","request_sample_rate":"0","access_sample_rate":"0","diagnostic_sample_rate":"1"})");
            if (!status.IsOk())
                throw std::runtime_error("YR UpdateConfig: " + status.ToString());
        } else {
            timeval timeout{5, 0};
            resp_ = redisConnectWithTimeout(a.host.c_str(), a.port, timeout);
            if (!resp_ || resp_->err)
                throw std::runtime_error(std::string("RESP connect: ") +
                                         (resp_ ? resp_->errstr : "allocation"));
            redisSetTimeout(resp_, timeout);
        }
    }
    ~Client() {
        if (yr_)
            yr_->ShutDown();
        if (resp_)
            redisFree(resp_);
    }
    std::string set(const std::string &key, const std::string &value) {
        if (yr_) {
            datasystem::SetParam p;
            p.ttlSecond = a_.ttl;
            auto s = yr_->Set(key, datasystem::StringView(value.data(), value.size()), p);
            return s.IsOk() ? "" : s.ToString();
        }
        redisReply *r = static_cast<redisReply *>(
            a_.ttl ? redisCommand(resp_, "SET %b %b EX %d", key.data(), key.size(), value.data(),
                                  value.size(), a_.ttl)
                   : redisCommand(resp_, "SET %b %b", key.data(), key.size(), value.data(), value.size()));
        if (!r)
            return resp_->errstr;
        std::string error = r->type == REDIS_REPLY_STATUS && r->len == 2 && std::memcmp(r->str, "OK", 2) == 0
                                ? ""
                                : std::string(r->str ? r->str : "Unexpected reply");
        freeReplyObject(r);
        return error;
    }
    std::string get(const std::string &key, std::string &value) {
        if (yr_) {
            auto s = yr_->Get(key, value);
            return s.IsOk() ? "" : s.ToString();
        }
        auto *r = static_cast<redisReply *>(redisCommand(resp_, "GET %b", key.data(), key.size()));
        if (!r)
            return resp_->errstr;
        std::string error;
        if (r->type == REDIS_REPLY_STRING)
            value.assign(r->str, r->len);
        else
            error = r->str ? std::string(r->str, r->len) : "Missing / non-string response";
        freeReplyObject(r);
        return error;
    }
    std::string del(const std::string &key) {
        if (yr_) {
            auto s = yr_->Del(key);
            return s.IsOk() ? "" : s.ToString();
        }
        auto *r = static_cast<redisReply *>(redisCommand(resp_, "DEL %b", key.data(), key.size()));
        if (!r)
            return resp_->errstr;
        bool ok = r->type == REDIS_REPLY_INTEGER;
        freeReplyObject(r);
        return ok ? "" : "DEL type";
    }
    void snapshot(const std::string &stage) {
        if (a_.stats_dir.empty())
            return;
        for (const auto *section : {"commandstats", "latencystats", "stats", "cpu"}) {
            auto *raw = static_cast<redisReply *>(redisCommand(resp_, "INFO %s", section));
            std::unique_ptr<redisReply, decltype(&freeReplyObject)> reply(raw, freeReplyObject);
            bool ok = reply && reply->type == REDIS_REPLY_STRING;
            auto name = stage + "-" + section + (ok ? ".txt" : ".error.txt");
            std::ofstream out(std::filesystem::path(a_.stats_dir) / name);
            if (ok)
                out.write(reply->str, reply->len);
            else if (reply && reply->str)
                out.write(reply->str, reply->len);
            else
                out << "INFO reply unavailable\n";
        }
    }

  private:
    Options a_;
    std::unique_ptr<datasystem::KVClient> yr_;
    redisContext *resp_ = nullptr;
};
struct Sample {
    int64_t start_ns, wall_ns;
    double us;
    int key;
    bool api_ok, payload_ok;
    std::string status;
};
struct Result {
    uint64_t success = 0, errors = 0, mismatch = 0, warmup = 0, warmup_errors = 0, warmup_mismatches = 0;
    int64_t first = 0, last = 0, validation_ns = 0;
    std::string first_error;
    std::vector<double> latency;
    std::vector<Sample> samples;
};
std::string payload(int size, int key, int epoch) {
    std::string p(size, '\0');
    uint64_t seed = 0x7a6d030fc2349815ULL ^ (uint64_t(key) * 0x9e3779b97f4a7c15ULL);
    for (int i = 0; i < size; ++i) {
        seed ^= seed << 13;
        seed ^= seed >> 7;
        seed ^= seed << 17;
        p[i] = char(seed);
    }
    uint64_t k = key, e = epoch;
    std::memcpy(p.data(), &k, 8);
    std::memcpy(p.data() + 8, &e, 8);
    return p;
}
double percentile(const std::vector<double> &v, double q) {
    if (v.empty())
        return 0;
    return v[std::min(v.size() - 1, static_cast<size_t>(std::ceil(q * v.size()) - 1))];
}
void must(const std::string &error, const std::string &what) {
    if (!error.empty())
        throw std::runtime_error(what + ": " + error);
}
void must(const datasystem::Status &status, const std::string &what) {
    if (!status.IsOk())
        throw std::runtime_error(what + ": " + status.ToString());
}
int main(int argc, char **argv) {
    try {
        auto a = parse(argc, argv);
        auto output = std::filesystem::path(a.output);
        if (std::filesystem::exists(output))
            throw std::runtime_error("Refuse existing output");
        std::filesystem::create_directories(output.parent_path());
        if (!a.stats_dir.empty() && !std::filesystem::create_directory(a.stats_dir))
            throw std::runtime_error("Refuse existing stats directory");
        std::vector<std::unique_ptr<Client>> clients;
        for (int t = 0; t < a.threads; ++t) {
            auto c = a;
            if (a.alternate_port && t % 2)
                c.port = a.alternate_port;
            clients.push_back(std::make_unique<Client>(c));
        }
        std::vector<int> key_owners(a.keys);
        for (int t = 0; t < a.threads; ++t)
            for (int i = t * a.keys / a.threads; i < (t + 1) * a.keys / a.threads; ++i)
                key_owners[i] = t;
        std::vector<std::string> keys, initial, changed;
        for (int i = 0; i < a.keys; ++i) {
            std::ostringstream k;
            k << a.prefix << ":" << std::setw(8) << std::setfill('0') << i;
            auto key = k.str();
            key.resize(64, 'x');
            keys.push_back(key);
            initial.push_back(payload(a.size, i, 0));
            if (a.op == "set")
                changed.push_back(payload(a.size, i, 1));
        }
        int64_t prepare_start = ns();
        for (int i = 0; i < a.keys; ++i)
            must(clients[key_owners[i]]->set(keys[i], initial[i]), "Prefill");
        for (int i = 0; i < a.keys; ++i) {
            std::string v;
            must(clients[key_owners[i]]->get(keys[i], v), "Prefill verify");
            if (v != initial[i])
                throw std::runtime_error("Prefill mismatch");
        }
        int64_t prepare_ns = ns() - prepare_start;
        std::vector<Result> results(a.threads);
        std::vector<uint8_t> touched(a.keys, 0);
        std::barrier gate(a.threads + 1);
        std::atomic<bool> abort = false;
        int64_t start = 0, stop = 0, wall_start = 0;
        std::vector<std::thread> threads;
        for (int t = 0; t < a.threads; ++t)
            threads.emplace_back([&, t] {
                auto &r = results[t];
                int lo = t * a.keys / a.threads, hi = (t + 1) * a.keys / a.threads, i = lo;
                std::string value;
                auto call = [&] {
                    return a.op == "get" ? clients[t]->get(keys[i], value)
                                         : clients[t]->set(keys[i], changed[i]);
                };
                auto validate = [&] {
                    if (a.op == "set") {
                        touched[i] = 1;
                        return true;
                    }
                    return value == initial[i];
                };
                int64_t warm_end = ns() + int64_t(a.warmup * 1e9);
                try {
                    r.latency.reserve(200000);
                    value.reserve(a.size);
                    while (ns() < warm_end && !abort) {
                        auto error = call();
                        if (!error.empty()) {
                            ++r.warmup_errors;
                            r.first_error = "Warmup API: " + error;
                            abort = true;
                            break;
                        }
                        if (!validate()) {
                            ++r.warmup_mismatches;
                            r.first_error = "Warmup payload mismatch";
                            abort = true;
                            break;
                        }
                        ++r.warmup;
                        if (++i == hi)
                            i = lo;
                    }
                } catch (const std::exception &e) {
                    r.first_error = std::string("Warmup exception: ") + e.what();
                    ++r.errors;
                    abort = true;
                }
                gate.arrive_and_wait();
                gate.arrive_and_wait();
                std::this_thread::sleep_until(Clock::time_point(Ns(start)));
                uint64_t n = 0;
                try {
                    while (!abort && (a.iterations ? n < uint64_t(a.iterations) : ns() < stop)) {
                        if (a.trace)
                            must(datasystem::Context::SetTraceId("sf" + std::to_string(t) + "i" +
                                                                 std::to_string(n)),
                                 "SetTraceId");
                        int64_t w = a.trace ? wallns() : 0;
                        int64_t b = ns();
                        if (!r.first)
                            r.first = b;
                        auto error = call();
                        int64_t e = ns();
                        if (a.trace)
                            must(datasystem::Context::SetTraceId(""), "Clear trace prefix");
                        bool ok = error.empty();
                        auto vb = ns();
                        bool match = ok && validate();
                        r.validation_ns += ns() - vb;
                        if (!ok) {
                            ++r.errors;
                            r.first_error = error;
                            abort = true;
                        } else if (!match) {
                            ++r.mismatch;
                            r.first_error = "Payload mismatch";
                            abort = true;
                        } else {
                            ++r.success;
                            r.latency.push_back((e - b) / 1000.0);
                        }
                        if (a.trace)
                            r.samples.push_back({b, w, (e - b) / 1000.0, i, ok, match, error});
                        ++n;
                        if (++i == hi)
                            i = lo;
                        r.last = ns();
                    }
                } catch (const std::exception &e) {
                    r.first_error = std::string("Measure exception: ") + e.what();
                    ++r.errors;
                    abort = true;
                    r.last = ns();
                }
            });
        gate.arrive_and_wait();
        clients[0]->snapshot("pre");
        start = ns() + 20000000;
        stop = start + int64_t(a.seconds * 1e9);
        wall_start = wallns() + 20000000;
        gate.arrive_and_wait();
        for (auto &thread : threads)
            thread.join();
        clients[0]->snapshot("post");
        int64_t last = start;
        uint64_t total = 0, errors = 0, mismatch = 0;
        std::vector<double> pooled;
        for (auto &r : results) {
            last = std::max(last, r.last);
            total += r.success;
            errors += r.errors;
            mismatch += r.mismatch;
            pooled.insert(pooled.end(), r.latency.begin(), r.latency.end());
        }
        uint64_t final_verified = 0;
        for (int i = 0; i < a.keys; ++i) {
            std::string v;
            auto error = clients[key_owners[i]]->get(keys[i], v);
            if (!error.empty() || v != (a.op == "set" && touched[i] ? changed[i] : initial[i])) {
                ++mismatch;
                if (errors + mismatch < 3)
                    std::cerr << "Postflight mismatch key " << i << " " << error << "\n";
            } else
                ++final_verified;
        }
        std::sort(pooled.begin(), pooled.end());
        double elapsed = (last - start) / 1e9,
               mean = pooled.empty() ? 0 : std::accumulate(pooled.begin(), pooled.end(), 0.0) / pooled.size();
        std::ofstream out(output);
        out << std::setprecision(12) << "{\n\"schema\":1,\"backend\":" << quoted(a.backend)
            << ",\"mode\":" << quoted(a.mode) << ",\"operation\":" << quoted(a.op)
            << ",\"threads\":" << a.threads << ",\"size_bytes\":" << a.size << ",\"keys\":" << a.keys
            << ",\"key_bytes\":64,\"ttl_seconds\":" << a.ttl << ",\"prefix\":" << quoted(a.prefix)
            << ",\"trace_enabled\":" << (a.trace ? "true" : "false") << ",\"requested_seconds\":" << a.seconds
            << ",\"elapsed_seconds\":" << elapsed << ",\"measure_start_monotonic_ns\":" << start
            << ",\"measure_start_wall_ns\":" << wall_start
            << ",\"prefill_and_verify_seconds\":" << prepare_ns / 1e9 << ",\"success\":" << total
            << ",\"errors\":" << errors << ",\"mismatches\":" << mismatch
            << ",\"postflight_verified_keys\":" << final_verified
            << ",\"success_ops_per_second\":" << (elapsed > 0 ? total / elapsed : 0)
            << ",\"successful_bytes_per_second\":" << (elapsed > 0 ? total * double(a.size) / elapsed : 0)
            << ",\"latency_us\":{\"count\":" << pooled.size() << ",\"mean\":" << mean
            << ",\"p50\":" << percentile(pooled, .5) << ",\"p95\":" << percentile(pooled, .95)
            << ",\"p99\":" << percentile(pooled, .99) << ",\"max\":" << (pooled.empty() ? 0 : pooled.back())
            << "},\"clients\":[";
        for (int t = 0; t < a.threads; ++t) {
            auto &r = results[t];
            if (t)
                out << ',';
            out << "{\"id\":" << t << ",\"success\":" << r.success << ",\"errors\":" << r.errors
                << ",\"mismatch\":" << r.mismatch << ",\"warmup\":" << r.warmup
                << ",\"warmup_errors\":" << r.warmup_errors
                << ",\"warmup_mismatches\":" << r.warmup_mismatches
                << ",\"validation_ns\":" << r.validation_ns << ",\"first_ns\":" << r.first
                << ",\"last_ns\":" << r.last << ",\"first_error\":" << quoted(r.first_error) << '}';
        }
        out << "],\"primary_port\":" << a.port << ",\"alternate_worker_port\":" << a.alternate_port
            << ",\"aborted\":" << (abort ? "true" : "false") << ",\"histogram_us\":[";
        std::vector<uint64_t> histogram(200, 0);
        for (double x : pooled) {
            int b = std::clamp(int(std::floor(std::log2(std::max(.01, x) / .01) * 8)), 0, 199);
            ++histogram[b];
        }
        for (size_t b = 0; b < histogram.size(); ++b) {
            if (b)
                out << ',';
            out << "{\"lower\":" << .01 * std::pow(2.0, b / 8.0)
                << ",\"upper\":" << .01 * std::pow(2.0, (b + 1) / 8.0) << ",\"count\":" << histogram[b]
                << '}';
        }
        out << "],\"latency_sample\":[";
        bool first_sample = true;
        for (int t = 0; t < a.threads; ++t) {
            auto &v = results[t].latency;
            size_t keep = std::min<size_t>(128, v.size());
            for (size_t i = 0; i < keep; ++i) {
                size_t index = keep < 2 ? 0 : i * (v.size() - 1) / (keep - 1);
                if (!first_sample)
                    out << ',';
                first_sample = false;
                out << "{\"thread\":" << t << ",\"index\":" << index << ",\"us\":" << v[index] << '}';
            }
        }
        out << "]}\n";
        out.close();
        if (a.trace) {
            std::ofstream events(output.parent_path() / "operations.ndjson");
            for (int t = 0; t < a.threads; ++t)
                for (size_t n = 0; n < results[t].samples.size(); ++n) {
                    auto &s = results[t].samples[n];
                    events << std::setprecision(12) << "{\"thread\":" << t << ",\"index\":" << n
                           << ",\"trace_prefix\":"
                           << quoted("sf" + std::to_string(t) + "i" + std::to_string(n))
                           << ",\"key\":" << quoted(keys[s.key]) << ",\"operation\":" << quoted(a.op)
                           << ",\"size_bytes\":" << a.size << ",\"monotonic_ns\":" << s.start_ns
                           << ",\"wall_ns\":" << s.wall_ns << ",\"latency_us\":" << s.us
                           << ",\"api_ok\":" << (s.api_ok ? "true" : "false")
                           << ",\"payload_ok\":" << (s.payload_ok ? "true" : "false")
                           << ",\"status\":" << quoted(s.status) << "}\n";
                }
        }
        for (auto &key : keys)
            must(clients[0]->del(key), "Owned key cleanup");
        std::cout << output << " " << total << " successes " << errors << " errors " << mismatch
                  << " mismatches\n";
        return errors || mismatch || abort ? 2 : 0;
    } catch (const std::exception &e) {
        std::cerr << "byte_bench: " << e.what() << "\n";
        return 1;
    }
}

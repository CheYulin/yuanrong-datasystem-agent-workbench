#include "openviking_cache_provider_v1.h"
#include "script_sources.h"
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdlib>
#include <cstring>
#include <dlfcn.h>
#include <fstream>
#include <iostream>
#include <map>
#include <mutex>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>
namespace {
struct Allocation {
  size_t size, alignment;
};
std::mutex alloc_mutex;
std::map<uint8_t *, Allocation> allocations;
std::atomic<int> fail_after{-1};
uint8_t *allocate(size_t n, size_t align) {
  if (fail_after.load() == 0)
    return nullptr;
  if (fail_after.load() > 0)
    --fail_after;
  void *p = nullptr;
  if (posix_memalign(&p, std::max(align, sizeof(void *)), n) != 0)
    return nullptr;
  std::lock_guard<std::mutex> lock(alloc_mutex);
  allocations[static_cast<uint8_t *>(p)] = {n, align};
  return static_cast<uint8_t *>(p);
}
void deallocate(uint8_t *p, size_t n, size_t align) {
  if (!p)
    return;
  std::lock_guard<std::mutex> lock(alloc_mutex);
  auto i = allocations.find(p);
  if (i == allocations.end() || i->second.size != n ||
      i->second.alignment != align) {
    std::cerr << "Host allocator ownership/size/alignment mismatch\n";
    std::abort();
  }
  allocations.erase(i);
  std::free(p);
}
const OvCacheHostApiV1 host{1, sizeof(OvCacheHostApiV1), allocate, deallocate};
void check(bool condition, const char *msg) {
  if (!condition)
    throw std::runtime_error(msg);
}
OvCacheByteSliceV1 bytes(const std::string &s) {
  return {reinterpret_cast<const uint8_t *>(s.data()), s.size()};
}
std::string content(const OvCacheOwnedBufferV1 &b) {
  check(b.data || !b.len, "noncanonical buffer");
  return b.len ? std::string(reinterpret_cast<char *>(b.data), b.len)
               : std::string();
}
void free_buffer(OvCacheOwnedBufferV1 &b) {
  deallocate(b.data, b.len, alignof(uint8_t));
  b = {};
}
void free_optional(OvCacheOptionalOwnedBufferV1 &b) {
  free_buffer(b.value);
  b = {};
}
void free_array(OvCacheOwnedBufferArrayV1 &a) {
  for (size_t i = 0; i < a.len; ++i)
    free_buffer(a.items[i]);
  deallocate(reinterpret_cast<uint8_t *>(a.items), a.len * sizeof(*a.items),
             alignof(OvCacheOwnedBufferV1));
  a = {};
}
void free_script(OvCacheScriptValueV1 &v) {
  free_buffer(v.bytes);
  for (size_t i = 0; i < v.items_len; ++i)
    free_script(v.items[i]);
  deallocate(reinterpret_cast<uint8_t *>(v.items),
             v.items_len * sizeof(*v.items), alignof(OvCacheScriptValueV1));
  v = {};
}
struct Tester {
  const OvCacheProviderApiV1 *api;
  void *handle = nullptr;
  unsigned assertions = 0;
  std::string params;
  void ok(int code, OvCacheOwnedBufferV1 &e) {
    auto msg = content(e);
    free_buffer(e);
    if (code != 0)
      throw std::runtime_error("callback status " + std::to_string(code) +
                               ": " + msg);
    ++assertions;
  }
  void require(bool condition, const char *msg) {
    check(condition, msg);
    ++assertions;
  }
  OvCacheScriptValueV1 script(const std::string &id,
                              const std::vector<std::string> &keys,
                              const std::vector<std::string> &args) {
    std::vector<OvCacheByteSliceV1> k, a;
    for (auto &x : keys)
      k.push_back(bytes(x));
    for (auto &x : args)
      a.push_back(bytes(x));
    auto src = expected_script_source(id);
    OvCacheScriptValueV1 out{};
    OvCacheOwnedBufferV1 e{};
    ok(api->execute_script(handle, bytes(id), bytes(src), k.data(), k.size(),
                           a.data(), a.size(), &out, &e),
       e);
    return out;
  }
  void run() {
    OvCacheOwnedBufferV1 e{};
    ok(api->create(&host, bytes(params), &handle, &e), e);
    require(handle, "create handle");
    ok(api->ping(handle, &e), e);
    void *second = nullptr;
    int duplicate = api->create(&host, bytes(params), &second, &e);
    require(duplicate == OV_CACHE_STATUS_UNAVAILABLE && !second,
            "duplicate namespace must fail");
    free_buffer(e);
    std::string k = "plain", v("\0\1\xff", 3);
    uint8_t applied = 255;
    OvCacheSetOptionsV1 options{-1, 0, 0};
    ok(api->set(handle, bytes(k), bytes(v), options, &applied, &e), e);
    require(applied == OV_CACHE_SET_APPLIED, "set applied");
    OvCacheOptionalOwnedBufferV1 out{};
    ok(api->get(handle, bytes(k), &out, &e), e);
    require(out.present && content(out.value) == v, "binary get");
    free_optional(out);
    options.condition = OV_CACHE_SET_CONDITION_NX;
    ok(api->set(handle, bytes(k), bytes(std::string("wrong")), options,
                &applied, &e),
       e);
    require(applied == OV_CACHE_SET_CONDITION_NOT_MET, "NX existing");
    options.condition = OV_CACHE_SET_CONDITION_XX;
    std::string absent = "absent";
    ok(api->set(handle, bytes(absent), bytes(v), options, &applied, &e), e);
    require(applied == OV_CACHE_SET_CONDITION_NOT_MET, "XX absent");
    options.condition = OV_CACHE_SET_CONDITION_NONE;
    std::string empty = "empty";
    ok(api->set(handle, bytes(empty), bytes(std::string()), options, &applied,
                &e),
       e);
    ok(api->get(handle, bytes(empty), &out, &e), e);
    require(out.present && !out.value.data && !out.value.len,
            "canonical empty value");
    free_optional(out);
    std::vector<OvCacheByteSliceV1> ks{bytes(k), bytes(absent), bytes(empty)};
    OvCacheOptionalOwnedBufferArrayV1 many{};
    ok(api->mget(handle, ks.data(), ks.size(), &many, &e), e);
    require(many.len == 3 && many.items[0].present && !many.items[1].present &&
                many.items[2].present,
            "ordered mixed-hit mget");
    for (size_t i = 0; i < many.len; ++i)
      free_optional(many.items[i]);
    deallocate(reinterpret_cast<uint8_t *>(many.items),
               many.len * sizeof(*many.items),
               alignof(OvCacheOptionalOwnedBufferV1));
    uint8_t expired = 0;
    ok(api->expire(handle, bytes(k), 0, &expired, &e), e);
    require(expired == 1, "expire existing");
    ok(api->get(handle, bytes(k), &out, &e), e);
    require(!out.present, "expired get missing");
    uint64_t added = 0;
    std::string bucket = "hash", field = "f";
    ok(api->hset(handle, bytes(bucket), bytes(field), bytes(v), &added, &e), e);
    require(added == 1, "hset fresh count");
    ok(api->hset(handle, bytes(bucket), bytes(field), bytes(v), &added, &e), e);
    require(added == 0, "hset update count");
    ok(api->hget(handle, bytes(bucket), bytes(field), &out, &e), e);
    require(out.present && content(out.value) == v, "hget binary");
    free_optional(out);
    fail_after = 0;
    int oom = api->hget(handle, bytes(bucket), bytes(field), &out, &e);
    require(oom == OV_CACHE_STATUS_INTERNAL && !out.present &&
                !out.value.data && !out.value.len,
            "allocation failure zeros output");
    fail_after = -1;
    free_buffer(e);
    std::string idx = "index", a = "a", b = "b", c = "c";
    ok(api->zadd(handle, bytes(idx), 2, bytes(b), &added, &e), e);
    ok(api->zadd(handle, bytes(idx), 1, bytes(a), &added, &e), e);
    ok(api->zadd(handle, bytes(idx), 2, bytes(c), &added, &e), e);
    OvCacheOwnedBufferArrayV1 list{};
    ok(api->zrangebyscore(handle, bytes(idx), 1, 2, 2, &list, &e), e);
    require(list.len == 2 && content(list.items[0]) == a &&
                content(list.items[1]) == b,
            "score/member order and limit");
    free_array(list);
    std::string pattern = "[ab]";
    ok(api->zscan(handle, bytes(idx), bytes(pattern), 1, &list, &e), e);
    require(list.len == 2, "zscan count is hint, all matches returned");
    free_array(list);
    auto begin = script(
        "ragfs.cache.query.begin_fill.v1", {"query_bucket", "query_index"},
        {"q", "epoch_A", "10000", "300000", "1000", "18446744073709551615"});
    require(begin.kind == OV_CACHE_SCRIPT_ARRAY && begin.items_len == 2 &&
                content(begin.items[0].bytes) == "epoch_A" &&
                begin.items[1].integer == 0,
            "begin miss epoch");
    free_script(begin);
    auto fill = script(
        "ragfs.cache.query.fill_if_epoch.v1", {"query_bucket", "query_index"},
        {"epoch_A", "q", v, "10000", "1000", "18446744073709551615"});
    require(fill.integer == 1, "fill matching epoch");
    free_script(fill);
    auto hit = script(
        "ragfs.cache.query.begin_fill.v1", {"query_bucket", "query_index"},
        {"q", "epoch_B", "10000", "300000", "1000", "18446744073709551615"});
    require(hit.items_len == 3 && hit.items[1].integer == 1 &&
                content(hit.items[2].bytes) == v &&
                content(hit.items[0].bytes) == "epoch_A",
            "begin hit and original epoch");
    free_script(hit);
    auto stale = script(
        "ragfs.cache.query.fill_if_epoch.v1", {"query_bucket", "query_index"},
        {"stale", "q", "bad", "10000", "1000", "18446744073709551615"});
    require(stale.integer == 0, "reject stale epoch");
    free_script(stale);
    auto removed = script("ragfs.cache.query.delete_bucket.v1",
                          {"query_bucket", "query_index"}, {});
    require(removed.integer == 1, "delete bucket");
    free_script(removed);
    auto late = script(
        "ragfs.cache.query.fill_if_epoch.v1", {"query_bucket", "query_index"},
        {"epoch_A", "q", "bad", "10000", "1000", "18446744073709551615"});
    require(late.integer == 0, "no resurrection by late fill");
    free_script(late);
    auto pending = script(
        "ragfs.cache.query.begin_fill.v1", {"expiring_bucket", "query_index"},
        {"q", "epoch_T", "10", "10", "1000", "18446744073709551615"});
    free_script(pending);
    std::this_thread::sleep_for(std::chrono::milliseconds(30));
    auto gc = script("ragfs.cache.query.delete_bucket.v1", {"query_index"},
                     {"cleanup_expired", "-inf", "2000", "128"});
    require(gc.integer == 1, "cleanup expired index member");
    free_script(gc);
    // A failed Host allocation must not publish the scripted mutation.
    fail_after = 1;
    std::string script_id = "ragfs.cache.query.begin_fill.v1",
                src = expected_script_source(script_id);
    std::vector<std::string> ak{"oom_bucket", "oom_index"},
        av{"q", "oom_epoch", "10000", "300000", "1000", "18446744073709551615"};
    std::vector<OvCacheByteSliceV1> rk, rv;
    for (auto &x : ak)
      rk.push_back(bytes(x));
    for (auto &x : av)
      rv.push_back(bytes(x));
    OvCacheScriptValueV1 failed{};
    int allocation_error =
        api->execute_script(handle, bytes(script_id), bytes(src), rk.data(),
                            rk.size(), rv.data(), rv.size(), &failed, &e);
    require(allocation_error == OV_CACHE_STATUS_INTERNAL && !failed.items &&
                !failed.items_len && !failed.bytes.data,
            "partial script allocation cleanup");
    fail_after = -1;
    free_buffer(e);
    ok(api->hget(handle, bytes(ak[0]), bytes(std::string("__epoch")), &out, &e),
       e);
    require(!out.present, "OOM script did not commit");
    std::string wrong_source = "different Lua source";
    OvCacheScriptValueV1 wrong{};
    int wrong_status = api->execute_script(
        handle, bytes(script_id), bytes(wrong_source), rk.data(), rk.size(),
        rv.data(), rv.size(), &wrong, &e);
    require(wrong_status == OV_CACHE_STATUS_UNSUPPORTED_OPERATION &&
                !wrong.items && !wrong.items_len,
            "same ID with mismatched script source rejected");
    free_buffer(e);
    auto expires_before_fill = script(
        "ragfs.cache.query.begin_fill.v1", {"pending_bucket", "pending_index"},
        {"q", "pending_epoch", "10", "10", "1000", "18446744073709551615"});
    free_script(expires_before_fill);
    std::this_thread::sleep_for(std::chrono::milliseconds(30));
    auto expired_fill = script("ragfs.cache.query.fill_if_epoch.v1",
                               {"pending_bucket", "pending_index"},
                               {"pending_epoch", "q", "late", "10000", "1000",
                                "18446744073709551615"});
    require(expired_fill.integer == 0,
            "expired pending epoch cannot be resurrected");
    free_script(expired_fill);
    std::mutex failures_mutex;
    std::vector<std::string> failures;
    std::vector<std::thread> threads;
    for (int t = 0; t < 8; ++t)
      threads.emplace_back([&, t] {
        for (int n = 0; n < 8; ++n) {
          const auto f = std::string("thread_") + std::to_string(t),
                     value = std::to_string(n),
                     key = std::string("concurrent_hash");
          OvCacheOwnedBufferV1 error{};
          uint64_t count = 0;
          int result = api->hset(handle, bytes(key), bytes(f), bytes(value),
                                 &count, &error);
          if (result != OV_CACHE_STATUS_OK || count != (n == 0 ? 1u : 0u)) {
            std::lock_guard<std::mutex> lock(failures_mutex);
            failures.push_back(content(error));
          }
          free_buffer(error);
        }
      });
    for (auto &t : threads)
      t.join();
    require(failures.empty(),
            "concurrent callbacks completed without lost-write errors");
    for (int t = 0; t < 8; ++t) {
      const auto field = std::string("thread_") + std::to_string(t);
      ok(api->hget(handle, bytes(std::string("concurrent_hash")), bytes(field),
                   &out, &e),
         e);
      require(out.present && content(out.value) == "7",
              "concurrent state updates preserved");
      free_optional(out);
    }
    auto original = handle;
    ok(api->close(handle, &e), e);
    handle = nullptr;
    (void)original;
    // Clean close releases ownership, and the persisted hash survives provider
    // restart.
    ok(api->create(&host, bytes(params), &handle, &e), e);
    ok(api->hget(handle, bytes(bucket), bytes(field), &out, &e), e);
    require(out.present && content(out.value) == v,
            "restart reads persisted real KV state");
    free_optional(out);
    ok(api->close(handle, &e), e);
    handle = nullptr;
    require(allocations.empty(), "all Host allocations released");
    std::cout << "{\"status\":\"passed\",\"assertions\":" << assertions
              << ",\"host_allocations_remaining\":" << allocations.size()
              << "}\n";
  }
  ~Tester() {
    if (handle) {
      OvCacheOwnedBufferV1 e{};
      api->close(handle, &e);
      free_buffer(e);
    }
  }
};
} // namespace
int main(int argc, char **argv) {
  try {
    check(argc == 3, "usage: provider_contract_test LIBRARY PARAMS_JSON_FILE");
    void *lib = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!lib)
      throw std::runtime_error(dlerror());
    auto entry = reinterpret_cast<const OvCacheProviderApiV1 *(*)()>(
        dlsym(lib, "openviking_cache_provider_v1"));
    check(entry, "missing exported symbol");
    auto api = entry();
    check(api && api->abi_version == 1 &&
              api->struct_size == sizeof(OvCacheProviderApiV1),
          "ABI table mismatch");
    std::ifstream file(argv[2]);
    check(bool(file), "params file not readable");
    std::ostringstream body;
    body << file.rdbuf();
    {
      Tester t{api, nullptr, 0, body.str()};
      t.run();
    }
    dlclose(lib);
    return 0;
  } catch (const std::exception &e) {
    std::cerr << "contract failure: " << e.what() << '\n';
    return 1;
  }
}

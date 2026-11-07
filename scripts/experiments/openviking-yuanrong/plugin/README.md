# Experimental OpenViking × Yuanrong CacheFS plugin

This is a **new experimental port**, not the user's private library and not a byte-for-byte rebuild of the historical provider. It uses real public DataSystem KV calls and the current OpenViking dynamic C ABI. There is no Redis proxy, fake worker or local-memory substitute for the cache data.

## Pinned provenance and API changes

- Reference: https://github.com/volcengine/OpenViking/pull/2520 and public fork `tuofang/OpenViking` / `ragfs-add-cache`, HEAD `ebd3e08d30dbfc41a3b4dc804ddcffa6df1ca292`.
- Current OpenViking: `b8e88959f3ab437b4d08514eceaa7221cca470dc`. `script_sources.h` embeds the exact three CacheFS script bodies from `crates/ragfs/src/cache/wrapper.rs`; the plugin checks both ID and full source before dispatch.
- Current DataSystem master: `5693607ffadabd4a450e3bceca93ee7373d8defd`. The historical bridge used `datasystem/datasystem.h` and `DsClient::KV()`. This current SDK has removed that umbrella API: this port uses `datasystem/kv_client.h` and direct `KVClient`.
- JSON dependency: nlohmann/json v3.11.3, `vendor/nlohmann/json.hpp`, SHA-256 `9bea4c8066ef4a1c206b2be5a36302f8926f7fdc6087af5d20b417d0cf103ea6`. Upstream single header retains its MIT license notice.

## Deliberately bounded concurrency and state design

Only **one provider owner on one host** may use a namespace. This is a single-host experiment, not a distributed lock or HA implementation. Set `single_host_exclusive=true` explicitly. Multiple threads in that owner may call the ABI concurrently; a mutex serializes SDK access and state changes.

1. Create takes `flock(LOCK_EX|LOCK_NB)` on `/tmp/openviking_yuanrong_<namespace>.lock`. Namespace characters are restricted to ASCII letters, digits and underscore.
2. An on-disk ACTIVE marker is written and fsynced before acquiring the SDK owner key. A leftover marker rejects automatic restart after process death or uncertain shutdown. Clean close alone clears it. Use a new namespace for each run.
3. The plugin uses real SDK `Set(..., ExistenceOpt::NX)` for `ovyr_owner_<namespace>` and then reads it back to verify its random token. NX success alone does not prove the write applied.
4. Every operation revalidates ownership, reads `ovyr_state_<namespace>` through SDK `Get`, and decodes the state record. Logical strings, hashes and sorted sets are encoded within that one record. Binary keys/fields/values use hex encoding. TTL deadlines are millisecond values inside the record.
5. A mutation or named script modifies a private decoded copy and publishes it using **one SDK Set**. This avoids pretending that sequential writes to multiple SDK keys are a transaction. Failed output allocation occurs before script commit, so it cannot leave a scripted mutation with unusable output.
6. A mutating SDK error has an uncertain outcome. The handle is poisoned, the provider stops accepting operations, and neither the owner key nor ACTIVE marker is automatically reclaimed. Late server-side completion cannot be treated as a successful retry.
7. Clean close consumes the handle, deletes its verified owner key, shuts the SDK down, clears the local marker, and releases the file lock. The state key remains available across a clean restart.

The owner key is not a distributed fencing lease. Worker eviction, network partitions, multi-host operation, lease recovery and owner replacement are outside the experiment's supported scope. Never manually remove an active owner's key or marker. After an abnormal exit, use a fresh namespace; do not reuse a namespace until the old process is stopped and all old worker requests are known to be finished. Cache state is disposable; backend filesystem data remains authoritative.

## Implemented ABI operations

Required lifecycle: `create`, `ping`, `close`.

Current CacheFS startup requirement: `hget`, `hset`, `expire`, `zadd`, `zscan`, `zrangebyscore`, `zrem`, `unlink`, `execute_script`.

Additional probes: `get`, `set` (NX/XX/keep-TTL/millisecond expiration), `del`, `mget`, `mset`.

Named atomic scripts:

- `ragfs.cache.query.begin_fill.v1`: create/read epoch, refresh pending/data TTL, index bucket and return a concurrent hit when present.
- `ragfs.cache.query.fill_if_epoch.v1`: publish only if the captured epoch is still current; set final TTL and index score.
- `ragfs.cache.query.delete_bucket.v1`: atomically delete a query bucket plus index member, or perform bounded expired-index GC. `-inf` score arguments are accepted for GC.

Other ABI callbacks are NULL and are unsupported. QueueFS/PathLock/list/set/counter semantics are not implemented. Keep QueueFS on SQLite and PathLock on filesystem for this experiment.

ABI outputs use the OpenViking Host allocator with exact sizes/alignments. Empty buffers use NULL+0. Partial allocation is rolled back before returning an error. Exceptions are contained inside callbacks. Current OpenViking holds its lifecycle read lock across calls and invokes terminal close only after calls drain; callers using the raw ABI directly must obey the same lifecycle rule.

## Build

Use the same C++ runtime/ABI as the SDK, e.g. source the SDK's GCC toolset environment first. Build artifacts are outside the source directory.

```sh
cmake -S plugin -B plugin-build -DCMAKE_BUILD_TYPE=Release \
  -DDATASYSTEM_INCLUDE_DIR="$DS_SDK_ROOT/include" \
  -DDATASYSTEM_LIBRARY_DIR="$DS_SDK_ROOT/lib" \
  -DOPENVIKING_INCLUDE_DIR="$OV_ROOT/crates/ragfs/include" \
  -DNLOHMANN_INCLUDE_DIR="$PWD/plugin/vendor"
cmake --build plugin-build -j 4
nm -D plugin-build/libopenviking_yuanrong_cache.so | rg openviking_cache_provider_v1
ldd plugin-build/libopenviking_yuanrong_cache.so
```

Set `LD_LIBRARY_PATH` to the SDK runtime dependencies and matching libstdc++ when the deployment layout does not resolve them through the SDK RPATH.

## Configuration

Merge this provider object into a complete OpenViking base configuration. Keys other than `library` are owned by this experimental plugin.

```json
{
  "service_name": "ovyr_lab",
  "cache": {
    "provider": "dynamic",
    "params": {
      "library": "/absolute/path/libopenviking_yuanrong_cache.so",
      "host": "127.0.0.1",
      "port": 31501,
      "namespace": "ovyr_unique_run_identifier",
      "single_host_exclusive": true,
      "connect_timeout_ms": 10000,
      "request_timeout_ms": 5000,
      "max_state_bytes": 33554432
    }
  },
  "storage": {
    "agfs": {
      "backend": "local",
      "cachefs": {"backend": "cache"},
      "queuefs": {"backend": "sqlite"},
      "pathlock": {"provider": "filesystem"}
    }
  }
}
```

`audit_path` is optional. If set, the plugin appends one JSONL record per callback with operation, status, wall time and callback duration (including lock wait). Auditing flushes each record and changes latency, so use a separate diagnostic run rather than mixing audited and unaudited performance comparisons. The audit sequence is not a DataSystem Trace ID.

## Direct contract validation against a real running worker

Create a JSON file containing **only** the provider-owned params (omit `library`). Use a new namespace.

```sh
plugin-build/provider_contract_test \
  "$PWD/plugin-build/libopenviking_yuanrong_cache.so" provider-params.json
```

The executable dlopens the real plugin and uses a tracking Host allocator. It exercises:

- duplicate owner rejection, ping, clean close and persisted-state restart;
- binary/empty values, ordered mixed-hit MGET, NX/XX, expiration;
- hash add/update counts, sorted-set range/order, scan count-as-hint;
- begin/fill/hit/epoch mismatch/delete/late-fill prevention;
- TTL expiry plus expired-index GC with `-inf`;
- injected Host allocation failures, zero error outputs and cleanup;
- same-ID script-source mismatch and expired pending-fill rejection;
- 8 concurrent threads updating separate hash fields without lost state;
- exact allocator ownership/size/alignment and zero outstanding allocations.

This is an actual SDK/worker contract probe, not a mock test. A passing result does not replace OpenViking end-to-end resource/query/mutation tests, concurrent workload tests, fault recovery tests or performance measurements. A syntax-only compile is not a passing runtime test.

## Performance interpretation

This implementation deliberately favors a simple single-record commit boundary over throughput. Each callback performs an owner GET plus whole-state GET; mutations add a whole-state SET. JSON parsing, hex expansion, serialization, payload copies and one mutex can dominate tail latency. State growth increases network/SHM traffic even when a caller changes one field. The default record cap is 32 MiB (configurable up to 64 MiB); capacity rejection causes cache fallback rather than unbounded growth.

Do not interpret this prototype's performance as an optimized Yuanrong cache design or infer RDMA use from configuration. Measure local-backend/Redis/current-plugin paths separately, record successful business operations, cache hit/miss/fallback and SDK Trace timing, and report the actual transport and coverage. Scaling beyond this single-host experiment requires a new storage-side atomic protocol or correctly fenced service, not removal of the mutex alone.

## Diagnostic Trace capture without SDK source patches

The latest SDK exposes `KVClient::UpdateConfig`, while `KVClientConfig::Builder` has logging fields but no slow-summary threshold methods. With provider param `trace_threshold_us: 1`, this plugin initializes the SDK through an otherwise unspecified Builder (environment values retain their normal priority), explicitly leaves file-monitor configuration empty, and calls:

```json
{
  "client_slow_log_process_slower_than": "1",
  "client_slow_log_rpc_slower_than": "1"
}
```

Values are strings because that is the public UpdateConfig JSON contract. The plugin fails create if this API call fails. The observed configuration-change records and actual parsed summaries must be checked in the run logs; syntax compatibility alone is not proof of effective capture. The first SDK Init freezes process-level logging settings, so set these before starting each process:

```sh
unset DATASYSTEM_CLIENT_CONFIG_PATH
export DATASYSTEM_CLIENT_LOG_DIR="$RUN_DIR/client-logs"
export DATASYSTEM_LOG_MONITOR_ENABLE=true
export DATASYSTEM_MIN_LOG_LEVEL=0
export DATASYSTEM_LOG_V=1
export DATASYSTEM_PERF_TRACE_LOG=true
export DATASYSTEM_MAX_LOG_FILE_NUM=0
```

The default SDK process/RPC summary thresholds are 2,000/5,000 us when `trace_threshold_us` is absent/zero. Lowering a threshold to 1 us improves coverage but still does not guarantee every request has every worker phase. Worker thresholds must be configured separately; lowering client flags does not change the worker.

Optional params `client_log_dir` and `client_log_name` explicitly override the corresponding Builder fields. A non-empty `DATASYSTEM_CLIENT_CONFIG_PATH` enables file monitoring and conflicts with UpdateConfig; it must be unset for API-based threshold changes.

When `audit_path` is enabled, plugin JSONL records include `pid`, Linux `tid`, wall-start time, local monotonic start/end, and measured `lock_wait_us`, `owner_get_us`, `state_get_us`, `decode_us`, `encode_us`, `state_set_us`, `host_copy_us`, `provider_other_us`, `state_read_bytes`, `state_write_bytes`, `output_bytes`. These are actual callback measurements rather than assigned phase budgets. `provider_other_us` is the nonnegative unaccounted callback remainder, including object manipulation and measurement overhead. The end timestamp is taken **before** audit formatting/flush, so its cost affects caller latency but is not included in `duration_us`.

SDK Trace IDs are not propagated from the audit sequence. Analyze SDK Get/Set traces using the current official trace pipeline and correlate local process/thread/time lanes where evidence permits. Do not subtract unrelated cross-host monotonic clocks or label the whole residual as network time.

## Additional adversarial checks before broader deployment

The included harness covers deterministic happy-path and Host allocation failures. Before broadening scope, add separate runs for: external process duplicate owner; killed provider plus ACTIVE marker rejection; worker disconnect during a mutating Set and fail-closed restart; state-cap rejection with readable old state; malformed state records; and sustained state growth. Keep the old provider stopped before attempting any manual namespace cleanup. Sharing a namespace across containers with separate `/tmp` mounts or across hosts is not supported by the file lock and is outside this experiment's isolation boundary.

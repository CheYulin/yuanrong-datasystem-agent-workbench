# Real RAGFS / OpenViking Provider workload

`workload.py` only imports an already-built `ragfs_python` native module and mounts a real on-disk `localfs`. It never installs a mock filesystem, mock DataSystem store, or fake binding. `http_e2e.py` only calls a separately started real OpenViking server.

## Inputs, status and version boundaries

- Reference branch: `tuofang/OpenViking@ebd3e08d30dbfc41a3b4dc804ddcffa6df1ca292`; API mode `historical`. Its built-in `yuanrong` provider uses the old SDK umbrella `datasystem/datasystem.h` / DsClient. The original source may not compile against the latest public SDK; do not silently label a newly ported library as that original implementation.
- Current OV inspected: `b8e88959f3ab437b4d08514eceaa7221cca470dc`; API mode `latest`. Dynamic CacheFS uses query envelopes plus Hash/ZSET/TTL/named atomic scripts. At this exact revision, byte `read` goes directly to backend; `ls`/read_dir, stat, tree/glob/grep have query-cache paths. Cache hit/benefit is not expected for byte read.
- Each process imports exactly one native binding version. Use separate venvs/PYTHONPATH/processes for the two revisions. This harness does not switch binary search paths on your behalf.
- `source-head` and `runtime-revision` are caller-verified metadata; the harness records the imported module absolute path and SHA256 rather than inventing a binary revision.
- `prepare`, `run`, `verify` are distinct required commands. A run uses a fresh output directory; it never overwrites a completed experiment, reuses an uncertain owner namespace, kills processes, or edits shared services.

## Prepare a deterministic real corpus

```bash
python3 workload.py prepare --root <artifacts>/corpus-512x4k \
  --files 512 --bytes 4096 --groups 16
```

This creates actual Markdown files containing a known needle, plus empty and binary files. `corpus.manifest.json` lists every byte count and SHA256. Run copies the corpus to its own data directory and checks the immutable prepared inventory first.

## Latest dynamic provider

Create a JSON object containing only `cache.params` fields for the experimental real DataSystem plugin, for example:

```json
{
  "library": "/absolute/path/libopenviking_yuanrong_cache.so",
  "host": "127.0.0.1",
  "port": 31501,
  "single_host_exclusive": true,
  "request_timeout_ms": 5000,
  "connect_timeout_ms": 10000,
  "max_state_bytes": 33554432,
  "trace_threshold_us": 1
}
```

The harness assigns a fresh ASCII owner namespace for each run, sets `audit_path=<run-output>/provider-callbacks.jsonl` and `client_log_dir=<run-output>/sdk-client`, and stores the resulting effective parameters. These fields are specific to this experimental plugin, not built-in universal OV provider fields. Source currently uses **audit_path**, not stats_path. `trace_threshold_us=1` uses this port's `KVClient::UpdateConfig` path to lower both Client latency thresholds after Init; verify the actual deployed SDK supports it.

```bash
python3 workload.py run --api latest --mode dynamic \
  --corpus <artifacts>/corpus-512x4k --output <artifacts>/dynamic-repeat01 \
  --run-id dynamic-repeat01 --provider-params <private-config>/provider-params.json \
  --source-head b8e88959f3ab437b4d08514eceaa7221cca470dc \
  --runtime-revision <verified-DataSystem-build-revision> \
  --concurrency 1 4 16 --iterations 100
python3 workload.py verify --output <artifacts>/dynamic-repeat01
```

Each run creates an independent cache-off RAGFS binding as an oracle over the same actual disk directory. Target queries are checked against canonical hashes of that oracle, not against fabricated expected binding responses. File bytes, names, query membership and file metadata are retained. Timestamps, directory allocation size and unneeded `extra` fields are normalized explicitly because they are not stable across independent copies.

Benchmark sequence is first-touch (`cold`), one warm-up pass, then warmed concurrency 1/4/16. Each thread executes read/ls/tree/glob/grep for every iteration. Concurrency means threads sharing one binding/runtime, not separate Client processes. Latest glob follows all continuation pages; its timing is an entire paginated query. The first-touch sequence shares one initially fresh namespace; it is not five mutually independent cold experiments. OS page cache is not flushed, and the oracle has touched the disk before timing. Do not call this a cold-storage benchmark.

The per-call timer covers Python binding invocation through return, including argument/result conversion and GIL reacquisition; it does not isolate Rust backend time. Record correctness work and per-call logging outside that invocation interval, while recognizing that this work consumes CPU and cohort wall time. Throughput from cohort wall time includes harness and validation overhead. P99 is nearest-rank over successful calls; sample counts below100 carry a warning. Final success requires zero operation errors/mismatches, four mutation checks and, for dynamic mode, callback cache acceptance.

### Cache acceptance, separate from mere result correctness

`cache-acceptance.json` checks real plugin audit records against same-process Linux monotonic operation windows:

1. Cold cohort must contain a successful `execute_script` callback (query fill).
2. Every warm concurrency cohort must contain successful nonempty `hget` output, and total warm count must exceed cold count.
3. Warm script fallback count must be lower than successful nonempty hget count.
4. Callback errors in benchmark cohorts fail the gate; successful backend fallback alone cannot pass dynamic acceptance.
5. The state-read and state-write byte footprint must both be positive.

This follows the inspected CacheFS source: a valid cached envelope is returned by hget/decode; a miss enters begin-fill and fill-if-epoch scripts. The plugin audit measures actual DataSystem-backed state loading and publication; it is not an SDK mock. This gate does not prove production-scale efficiency or HA. CacheFS metrics and additional script-specific audit fields should be preserved when available.

The harness does not corrupt disk behind the cache to infer hits. All post-start mutations go through RAGFS: write/overwrite, range read, empty/binary roundtrip, rename, delete and subtree remove_all/recreate. Each mutation stage compares queries against cache-off again. `mutation-operations.jsonl` times real forwarded binding calls; the timing wrapper changes no storage results. Expected missing-file errors are recorded and distinguished from semantic failures in `mutation-checks.json`. If an immediate query differs, the full canonical actual/expected values are saved under mutation-mismatches and up to3seconds of convergence polling is recorded. This diagnostic does not change the immediate strict failure into a pass.

## Cache-off baseline and historical reference

Run cache-off with the same corpus, concurrency and iteration counts in the same CPU/memory quota. Use a fresh directory for each independent repeat:

```bash
python3 workload.py run --api latest --mode off \
  --corpus <artifacts>/corpus-512x4k --output <artifacts>/off-repeat01 \
  --run-id off-repeat01 --source-head <verified-OV-SHA> \
  --runtime-revision <verified-runtime-revision> --concurrency 1 4 16 --iterations 100
python3 workload.py verify --output <artifacts>/off-repeat01
```

For an actually built historical binding, set `--api historical --mode yuanrong` and pass that historical provider's host/port/timeouts/sdk_concurrency JSON. The helper uses inline `cache.enabled/provider/namespace/yuanrong/traversal_mode=cached_traversal`; its glob returns a flat list with `node_limit`, while latest uses page_size/continuation_token. The API differences are intentional and source-derived. Historical and Redis runs record that external SDK/cache evidence is still required; the dynamic acceptance schema is not misapplied to them.

At least three sequential independent repeats of each target/baseline are preferable for a performance claim. Do not run the compared groups concurrently. Keep resource monitors in a separate cgroup, and record all background load rather than assuming the host is exclusive.

## Required artifacts

- `run.status.json`: initializing/benchmarking/passed/failed, imported native module digest, source/runtime references, close outcome and explicit limits.
- `operations.jsonl`: every native read/ls/tree/glob/grep attempt, operation-only nanoseconds, phase/concurrency, correctness and digest, exception/error data, validation work and same-host timing.
- `summary.json`: per-operation successful P50/P95/P99/max, attempts/errors/mismatches, cohort times and validation-inclusive goodput.
- `oracle.json`, `binding-stats-before-mutation.json`, `mutation-checks.json`, `mutation-operations.jsonl`.
- `provider-callbacks.jsonl`, `cache-acceptance.json`, SDK and Worker logs for Trace pipeline.
- `verification.json` after explicit `verify`; no command treats absent output as a skipped success.

A passed binding test remains narrower than an HTTP/service route E2E and narrower than semantic retrieval validation. `get_stats()` supplies filesystem statistics, not automatically CacheFS hit counters. Pair result correctness with the callback/SDK evidence above.

## HTTP route E2E against a real service

Start the actual current OpenViking server with this plugin and real local content storage/DataSystem worker. Keep QueueFS on SQLite and PathLock on filesystem. Initialization still creates real service/vector infrastructure. Indexed namespaces may invoke an embedder even with `vectors_only`; without private model keys use an explicitly labelled deterministic **model-only fixture endpoint**, never MockLocalAGFS, fake vector storage or fake DS. The driver itself installs no fixture or service monkeypatch.

```bash
export OV_LAB_API_KEY=<private-local-server-key>
python3 http_e2e.py --base-url http://127.0.0.1:<owned-port> \
  --uri-parent viking://resources --output <artifacts>/http-e2e \
  --source-head <verified-current-OV-SHA> --model-mode deterministic_fixture
```

Use `model-mode=external` only when real models are used; `not_exercised` only when the selected namespace/path performs no model calls. Current source's system namespace is file-only, with mutable custom asset roots; use only an authorized dedicated lab root, not an existing system template or production asset. It avoids semantic/vector mutation work and is therefore a filesystem-route check, not full RAG quality evidence.

The script creates a unique owned child beneath the caller's existing URI parent, checks nonexistence, then executes ready → mkdir → write/read → first/warm tree/glob/grep → overwrite/read/grep invalidation → rename/old-path404/new-path read → delete/new-path404. Every HTTP request/response/latency and final status is retained. It only deletes its own newly created file; no shared namespace is removed and no process is stopped. Bind server and HTTP test to the experiment's explicit ports.

Source anchors for this API shape: `crates/ragfs-python/src/lib.rs` new/mount/read/write/tree_directory/glob_directory; `crates/ragfs/src/plugins/localfs/mod.rs` `local_dir`; `openviking/server/routers/{filesystem,content,search}.py`; `openviking/core/namespace_policy.py`. Source semantics explain intended behavior; actual SDK/binding/service results must still be obtained on the target host.

## Fixed-quota matrix orchestration

After all concurrent build jobs have stopped and the host inventory is recorded, run run_matrix.py once from its own supervisor/job handle. It starts separate per-run Coordinator/Worker units via the task lifecycle helper, on ports32712/32732 by default. It never stops the HTTP/shared smoke cluster. Each off/dynamic execution has a new Worker state and namespace, then the exact owned units are stopped. A matrix is not automatically restarted if its observation session disappears; inspect its systemd job and matrix.status.json first.

```bash
python3 run_matrix.py --task-root <task-root> --matrix-id perf01 \
  --source-head <verified-OV-SHA> --runtime-revision <verified-DS-SHA> \
  --iterations 100 --repeats 3
```

Quota bounds are Coordinator400%/4G, Worker800%/16G, Client800%/16G and monitor100%/1G. They are CPU quotas, not exclusive pinned cores; other host processes and the initial/final process inventory are retained. Concurrency1/4/16 means threads sharing that8-CPU Client quota. pidstat/iostat/dstat and cgroup cpu.stat/memory.current/memory.peak/io.stat are recorded when the real tools are available; tool failures remain visible in monitor.receipt.json. monitor.py terminates only the child tools it created.

Each formal run still performs mutation checks after its stable-query timing. Strict stale results are retained as executed_with_findings; they are not dropped from correctness reporting or relabelled pass to obtain a performance chart. If a run has no summary or its setup/runtime fails, the matrix records a runtime failure. Every compared performance result must cite actual sample counts, trace/logging configuration and quota. SDK diagnostic logging and callback audit add overhead; this is a trace-enabled experiment, not an uninstrumented production ceiling.

Monitor/client units execute an installed `/usr/bin/bash` and then exec the requested interpreter using structured positional arguments. The child process opens its own stdout/stderr logs. This avoids actual observed SELinux203/EXEC and209/STDOUT failures from systemd directly opening/executing task-root paths; SELinux is not disabled. Formal telemetry is accepted only when the monitor launch succeeded, STOP was observed before timeout, samples exist, all3tools have nonempty stdout and none exited prematurely. A monitor stilllive15seconds after STOP is stopped only after matching its own Description and InvocationID; reused/foreign units are never stopped.

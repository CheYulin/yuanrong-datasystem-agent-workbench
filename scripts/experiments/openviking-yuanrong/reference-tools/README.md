# Historical public Yuanrong provider: actual native tests and F1 reproduction

This is the public `tuofang/OpenViking` reference branch `ebd3e08d30dbfc41a3b4dc804ddcffa6df1ca292`, not the current-main dynamic plugin or the user's private SDK implementation.

## Actual results (receipts in evidence/)

- Original Rust package tests: 13 passed, zero failed/ignored. Exactly **2** are real-Worker integration tests (`native_yuanrong_provider_round_trips_kv_and_batch_operations` and `native_yuanrong_cached_filesystem_hits_fills_writes_and_invalidates`); the other 11 are unit/Fake-store tests. Both native gates were enabled using the actual `yuanrong-native` feature and `OPENVIKING_RUN_YUANRONG_INTEGRATION=true`.
- Native command: 82.254 seconds including compile/link/test; wrapper: 82.586 seconds. Original 16 provider/sys files matched the pinned public commit before and after.
- F1 two-binding reproduction: one writer, one reader, same explicit namespace and LocalFS directory/mount, all content mutation through RAGFS. After writer recursively removed `/lab/tree`, the disk file and directory were absent, but the reader returned `old-v1` (hex `6f6c642d7631`) rather than NotFound. Strict correctness **failed**; the reproduction harness completed successfully in 3.351 seconds. This applies to this historical branch only.
- Initial F1 launcher attempt failed with systemd EXEC203 before Python/test execution. The preserved failed receipt is separate; the successful attempt used the existing lab's `/usr/bin/bash -c 'exec "$@"'` launch pattern. No global permissions or policy were changed.
- Locked graph verification: binding 337 packages, provider 166 packages; `cargo metadata --offline --locked` passed and left all lockfiles unchanged. This verifies dependency resolution, not a fresh uncached compilation.

Historical cluster and all child-owned test/build processes were stopped after the checks. Source logs and worker/client logs remain in the task's per-Run directories. Unrelated kasandbox Worker/etcd processes on this host were identified by different command paths/cgroups and were not stopped; this host cannot be claimed exclusive solely from our cleanup.

## Rebuild / native tests manually

Use a fresh source directory and a compatible, explicitly pinned historical SDK whose headers still contain `datasystem/datasystem.h` / `DsClient`. The actual lab used the separately recorded rc44-era source/Worker `2ff37e2f7c5fb45f3feea7c3fb969b8f84b920d6`; do not substitute latest SDK `5693607`, which removed that API. Preserve SDK and binding hashes from actual receipts.

```sh
export REF=/path/to/pinned/OpenViking-reference
export SDK=/path/to/compatible-historical-sdk/cpp
export RUSTUP_HOME=/path/to/lab/tools/rustup
export CARGO_HOME=/path/to/lab/tools/cargo
export CARGO_TARGET_DIR=/path/to/lab/cargo-target/reference
export CARGO_BUILD_JOBS=6
export YUANRONG_SDK_INCLUDE="$SDK/include"
export YUANRONG_SDK_LIB_DIR="$SDK/lib"
export LD_LIBRARY_PATH="$SDK/lib:/path/to/matching/service/lib:/path/to/matching/libstdc++:$LD_LIBRARY_PATH"
cp locks/root-workspace.Cargo.lock "$REF/Cargo.lock"
cp locks/binding.Cargo.lock "$REF/crates/ragfs-python-native/Cargo.lock"
cp locks/provider.Cargo.lock "$REF/crates/ragfs-cache-yuanrong/Cargo.lock"
cd "$REF"
cargo metadata --offline --locked --format-version 1 \
  --manifest-path crates/ragfs-python-native/Cargo.toml --features yuanrong-native
cargo build --locked --release --manifest-path crates/ragfs-python-native/Cargo.toml --features yuanrong-native --jobs 6
# Start the task-owned historical Worker first; use its actual isolated host/port.
export OPENVIKING_RUN_YUANRONG_INTEGRATION=true
export YUANRONG_WORKER_HOST=127.0.0.1
export YUANRONG_WORKER_PORT=32733
export DATASYSTEM_CLIENT_LOG_DIR=/path/to/new-run/client-logs
export DATASYSTEM_LOG_MONITOR_ENABLE=true
export DATASYSTEM_MIN_LOG_LEVEL=0
export DATASYSTEM_LOG_V=1
export DATASYSTEM_PERF_TRACE_LOG=true
export DATASYSTEM_MAX_LOG_FILE_NUM=0
cargo test --offline --locked --release \
  --manifest-path crates/ragfs-cache-yuanrong/Cargo.toml \
  --features yuanrong-native --jobs 6 -- --nocapture --test-threads=1
```

`ragfs-cache-yuanrong` is excluded from the root workspace. Root `cargo test -p ragfs-cache-yuanrong` does not select it; use its explicit manifest. `run_native_tests.py` records the original seed-and-prune process on a fresh native crate with no existing lock; when installing the bundled effective locks, use the direct locked commands above rather than overwriting a previously recorded lock silently.

## F1 manual reproduction

Prepare the historical binding module path and matching SDK environment, then run on a fresh Run directory:

```sh
export PYTHONPATH=/path/to/historical/binding-directory
python reproduce_generation.py --root /path/to/lab \
  --run-id reference-f1-new-id --port 32733
```

The driver constructs two actual `RAGFSBindingClient` objects with the same explicit cache namespace and same LocalFS mount. It creates/writes through the writer, primes the reader, removes through the writer, verifies the real disk path is absent, and then records the reader result without retrying it into a pass. A different result must be recorded honestly as `not_reproduced` or failed setup, not forced to match the prior outcome.

Do not interpret this historical multi-reader generation result as the same issue as current-main asynchronous query invalidation. Do not mutate files directly on the backend while claiming an RAGFS-only invalidation test.

源码下载包中的 `SOURCE-SHA256SUMS` 仅覆盖随包分发的源码/锁。执行回执保留在实验记录 `evidence/` 与正式报告输入清单，原始运行证据不混入源码包。

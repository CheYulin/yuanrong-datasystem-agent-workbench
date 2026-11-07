# RESP lifecycle helper

`lifecycle.py` owns one new Redis/Valkey/Dragonfly instance for a named experiment Run. It does not load keys or run a benchmark. The main experiment runner owns corpus size and measurement windows.

```sh
python3 competitor-tools/lifecycle.py --root /path/to/task start --run-id resp-redis-003 --backend redis
python3 competitor-tools/lifecycle.py --root /path/to/task status --run-id resp-redis-003
python3 competitor-tools/lifecycle.py --root /path/to/task stop --run-id resp-redis-003
```

The default root is the parent of `competitor-tools`. Executables must be real files at `bin/redis-server`, `bin/valkey-server`, and `bin/dragonfly`. The three backend ports are 33851/33852/33853; the server binds IPv4 loopback. A busy port or existing unit/Run/runtime is rejected, rather than reused. Each Run retains persistent receipts under `runs/<run-id>` and uses a new `/dev/shm/ovsf-20261107-runtime/<run-id>/resp` directory. Stop preserves those files.

Each system service requests AllowedCPUs `0,2,4,6,8,10,12,14`, CPUQuota `800%`, MemoryMax `16G`, and a 4GiB database cap. Redis/Valkey use noeviction, no scheduled snapshot and no AOF; current I/O threads handle reads and writes. Deprecated `io-threads-do-reads` is queried for evidence, not treated as an effective knob. Dragonfly defaults to `--io-backend uring` with `force_epoll=false`; only an explicit `--io-backend epoll` requests epoll. The upstream binary may automatically fall back, so readiness also requires actual `INFO server.multiplexing_api=iouring` or `epoll` to match the requested backend. A mismatch is retained as a failed attempt and only that owned unit is stopped. Use a fresh Run to try an explicit epoll alternative. Persistence remains off as described in `../competitor-analysis.md`.

Readiness requires the exact recorded systemd invocation, MainPID/start time/control group, a loopback listening socket owned by that PID, PING, INFO, and a bounded allowlist of CONFIG GET diagnostics. Empty/unsupported fields stay unavailable. Stop checks the unique Description owner marker and InvocationID again; it never kills by global process name, never sends FLUSH/SHUTDOWN/CONFIG SET, and does not touch another unit.

The lifecycle tool now hashes files in chunks and supports Python 3.9 syntax; it does not require `hashlib.file_digest` (introduced in 3.11). Syntax checking alone does not prove runtime compatibility or readiness. The original early smoke failures remain in the task's receipts. To avoid the observed PID1 SELinux restriction on `StandardOutput=append:` to the task directory, a fixed `/usr/bin/bash -c` wrapper receives log paths and the server argv only as quoted positional arguments, redirects, and `exec`s the server. No eval, policy change, or global SELinux modification is used. The server retains the same PID across exec for ownership checks.

Formal measurements should stop other services owned by this task before running the next backend on the same CPU set. Do not stop unrelated services. Keep startup failures and diagnostics separate from successful measurements. Never bundle downloaded competitor software archives/binaries into the script package by copying this directory indiscriminately; use an explicit source allowlist.

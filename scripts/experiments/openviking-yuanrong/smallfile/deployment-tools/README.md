# Two-Worker lifecycle (new experiment only)

Core lifecycle frozen SHA: `118720ff87d3940f5f1100af30ae841316c046562fb44008fe73169a804fe05d`.
These scripts do not start services until the operator explicitly invokes `start`.
Use the existing Python 3.12 runtime for reproducibility:

```bash
OVSF_PY=/path/to/ov-yuanrong-lab/venv/bin/python
OVSF_ROOT=/var/tmp/ovsf-manual
OVSF_SOURCE=/path/to/datasystem
"$OVSF_PY" "$OVSF_ROOT/deployment-tools/build_membership_probe.py" \
  --source-root "$OVSF_SOURCE" --task-root "$OVSF_ROOT"
"$OVSF_PY" "$OVSF_ROOT/deployment-tools/lifecycle.py" start \
  --task-root "$OVSF_ROOT" --source-root "$OVSF_SOURCE" --run-id smoke-meta-001 --trace
"$OVSF_PY" "$OVSF_ROOT/deployment-tools/lifecycle.py" status --task-root "$OVSF_ROOT" --run-id smoke-meta-001
"$OVSF_PY" "$OVSF_ROOT/deployment-tools/lifecycle.py" stop --task-root "$OVSF_ROOT" --run-id smoke-meta-001
"$OVSF_PY" "$OVSF_ROOT/deployment-tools/lifecycle.py" archive --task-root "$OVSF_ROOT" --run-id smoke-meta-001
```

Default Coordinator33811, Worker33831/33832, loopback only. Two Workers share one fresh cluster namespace and a real same-host ID. Independent UDS/log/state/health files live in `/var/tmp/ovsf-runtime-20261107/<run>`; durable `runs/<run>/deployment.json` captures identities, hashes, flags and readiness. Runtime directories are retained after stop; `archive` copies verified regular files only after all recorded units are terminal, retaining the source. Non-regular endpoints are recorded as skipped. No automatic cleanup/deletion.

The public C++ probe uses `CoordinatorServiceDiscovery::Init/GetAllWorkers` and requires exactly the two expected READY endpoints with the same host ID, twice. It is a real Coordinator membership query, not a TCP-only health check and not proof of ACTIVE routing-ring state or final key placement. The latter still require the diagnostic workload and correlated logs.

The compiler helper prefers GCC toolset15 if installed, matching the built SDK. It refuses existing output/build receipts. SDK include/lib and the compiler are required; no new Python packages are used. The tested local syntax checks do not prove the remote helper link/run, systemd, NUMA availability, cluster convergence or performance; the first real smoke must verify those.

Worker0: CPUQuota400%, MemoryMax8G, AllowedCPUs0,2,4,6. Worker1:400%/8G/8,10,12,14. Coordinator:200%/4G/32,34. Preflight requires distinct physical cores on NUMA0. Each Worker uses2048MiB SHM. Main mode disables monitor/vlog/perf Trace and all three request/access/diagnostic samples; `--trace` enables the diagnostics with1us gates. Default systemd journaling is used; no `StandardOutput=append:` path or SELinux changes.

`stop` validates exact run-prefixed role/name, random owner Description, InvocationID, PID and `/proc` start ticks before stopping successful owned launches only. A foreign/restarted identity causes refusal. Startup failure retains journals and attempts only the same guarded cleanup. A missing membership probe, occupied port, existing run/runtime directory or wrong source HEAD refuses startup.

For narrow route inspection after logs are copied/stable:

```bash
"$OVSF_PY" "$OVSF_ROOT/deployment-tools/extract_set_targets.py" \
  --input /path/to/copied/client.INFO --key-prefix exact_run_key_prefix_ \
  --output /path/to/fresh/selected-targets.json
```

This helper records real `[Set] attempt...worker` lines and provenance only. It deliberately leaves `placement_verified:false`: match them with the official Trace pipeline, successful Worker Publish, actual API status/content checks and metadata-owner evidence before asserting affinity. It does not parse benchmark latency, turn missing into zero, or replace the Trace ingestion owned by the main workflow.

Local self-check:

```bash
python3 -m unittest discover -s deployment-tools -p test_lifecycle.py -v
g++ -std=c++17 -fsyntax-only -I /path/to/pinned569/include \
  affinity_config_probe.cpp deployment-tools/cluster_membership_probe.cpp
```

Eight focused checks passed locally. They cover guards, mode flags, local port collision, hardlink-safe atomic JSON and exact membership response validation. They use a disposable loopback listener and mocks; they do not start/stop any real service.

#!/usr/bin/env python3
"""Build the public-API experiment externally, then schedule endpoint clients.
No service deployment, dependency tidy, or product-file mutation is performed.
"""
import argparse
import collections
import hashlib
import json
import math
import os
from pathlib import Path
import queue
import shutil
import statistics
import subprocess
import threading
import time
import uuid

HERE = Path(__file__).resolve().parent
CASES = ("blob_put", "blob_write_to", "range_4k", "range_4m")
KAS_MODULE = "gitcode.com/openeuler/KASandbox/storage-yr"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def emit_file(stream, value):
    stream.write(json.dumps(value, separators=(",", ":")) + "\n")
    stream.flush()


def kas_source_sha(module):
    digest = hashlib.sha256()
    suffixes = (".go", ".c", ".cc", ".cpp", ".h", ".hpp", ".s", ".S", ".sql")
    for source in sorted(module.rglob("*")):
        if source.is_file() and (source.suffix in suffixes or source.name in ("go.mod", "go.sum")):
            digest.update(str(source.relative_to(module)).encode()+b"\0"+source.read_bytes()+b"\0")
    return digest.hexdigest()


def build(args, out):
    runtime = args.runtime_root.resolve(strict=True)
    shared = runtime / "packages/shared"
    mod, sums = shared / "go.mod", shared / "go.sum"
    products = [mod, sums]
    kas = getattr(args, "kas_root", None)
    binding = None
    if kas is not None:
        kas = kas.resolve(strict=True)
        module = (kas / "storage-yr").resolve(strict=True)
        if not module.is_relative_to(kas):
            raise ValueError("storage-yr must resolve inside --kas-root")
        declared = [line.split()[1].strip('"') for line in (module/"go.mod").read_text().splitlines()
                    if line.strip().startswith("module ")]
        if declared != [KAS_MODULE]:
            raise ValueError(f"--kas-root must contain module {KAS_MODULE} in storage-yr")
        products.extend((module/"go.mod", module/"go.sum"))
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=kas, text=True, capture_output=True)
        diff = subprocess.run(["git", "diff", "HEAD", "--binary", "--", "storage-yr"], cwd=kas, capture_output=True)
        binding = {"kas_root":str(kas), "module_dir":str(module), "module_path":KAS_MODULE,
                   "git_head":head.stdout.strip() if head.returncode==0 else None,
                   "module_diff_sha256":hashlib.sha256(diff.stdout).hexdigest() if diff.returncode==0 else None,
                   "module_source_sha256":kas_source_sha(module)}
    # Also protects build() callers that do not pass through the CLI guard.
    if out.resolve().is_relative_to(runtime) or kas is not None and out.resolve().is_relative_to(kas):
        raise ValueError("output must be outside runtime and KAS repositories")
    before = {str(p): sha(p) for p in products}
    external = out / "runtime.mod"
    shutil.copyfile(mod, external)
    shutil.copyfile(sums, external.with_suffix(".sum"))
    env = dict(os.environ, GOWORK="off", GOFLAGS="", CGO_ENABLED="1")
    binary = out / "provider-bench"
    command = ["go", "build", "-mod=readonly", "-buildvcs=false",
               f"-modfile={external}", "-tags=mooncake,yuanrong", "-o", str(binary), str(HERE / "main.go")]
    record = {"command":command, "cwd":str(shared), "product_module_sha256":before,
              "source_sha256":sha(HERE/"main.go"), "GOWORK":"off", "CGO_ENABLED":"1", "tags":"mooncake,yuanrong"}
    if binding is not None:
        record["kas_binding"] = binding
    try:
        info = json.loads(subprocess.check_output(
            ["go", "mod", "edit", "-json", f"-modfile={external}"], cwd=shared, env=env))
        for item in info.get("Replace") or []:
            new, old = item["New"], item["Old"]
            source = old["Path"] + ("@" + old["Version"] if old.get("Version") else "")
            if binding is not None and old["Path"] == KAS_MODULE:
                # Version-specific replaces otherwise override our explicit local binding.
                subprocess.run(["go", "mod", "edit", f"-modfile={external}",
                                f"-dropreplace={source}"], cwd=shared, env=env, check=True)
                continue
            if new.get("Version"):
                continue
            target = (shared / new["Path"]).resolve(strict=True)
            if not target.is_relative_to(runtime):
                raise ValueError("existing local replace escapes --runtime-root; inspect explicitly")
            subprocess.run(["go", "mod", "edit", f"-modfile={external}",
                            f"-replace={source}={target}"], cwd=shared, env=env, check=True)
        if binding is not None:
            version = next((r["Version"] for r in info.get("Require") or [] if r["Path"] == KAS_MODULE), "v0.0.0")
            binding["required_version"] = version
            subprocess.run(["go", "mod", "edit", f"-modfile={external}",
                            f"-require={KAS_MODULE}@{version}", f"-replace={KAS_MODULE}={module}"],
                           cwd=shared, env=env, check=True)
            selected = json.loads(subprocess.check_output(
                ["go", "list", "-mod=readonly", f"-modfile={external}", "-m", "-json", KAS_MODULE],
                cwd=shared, env=env))
            binding["selected_module"] = selected
            selected_dir = selected.get("Replace", {}).get("Dir")
            if selected.get("Path") != KAS_MODULE or not selected_dir or Path(selected_dir).resolve(strict=True) != module:
                raise ValueError("go list selected a different KAS replacement directory")
        record["external_module_sha256"] = sha(external)
        record["go_version"] = subprocess.check_output(["go", "version"], env=env, text=True).strip()
        revision = subprocess.run(["git", "rev-parse", "HEAD"], cwd=runtime, text=True, capture_output=True)
        diff = subprocess.run(["git", "diff", "HEAD", "--binary"], cwd=runtime, capture_output=True)
        storage_tree = hashlib.sha256()
        for source in sorted((shared/"pkg/storage").rglob("*")):
            if source.is_file() and source.suffix in (".go", ".cc", ".h", ".sql"):
                storage_tree.update(str(source.relative_to(shared)).encode()+b"\0"+source.read_bytes()+b"\0")
        record.update(runtime_git_head=revision.stdout.strip() if revision.returncode==0 else None,
                      runtime_tracked_diff_sha256=hashlib.sha256(diff.stdout).hexdigest() if diff.returncode==0 else None,
                      runtime_storage_tree_sha256=storage_tree.hexdigest())
        with (out / "build.log").open("w") as log:
            subprocess.run(command, cwd=shared, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
    finally:
        after = {str(p): sha(p) if p.is_file() else None for p in products}
        record["product_module_files_unchanged"] = before == after
        source_same = binding is None or kas_source_sha(module) == binding["module_source_sha256"]
        if binding is not None:
            binding["module_source_unchanged"] = source_same
        (out / "build.json").write_text(json.dumps(record, indent=2) + "\n")
        if before != after or not source_same:
            raise RuntimeError("product module files or KAS sources changed during external build")
    record["binary_sha256"] = sha(binary)
    record["external_sum_sha256"] = sha(external.with_suffix(".sum"))
    (out / "build.json").write_text(json.dumps(record, indent=2) + "\n")
    return binary


class Client:
    def __init__(self, binary, endpoint, args, prefix, table, output, events, log_label):
        self.endpoint, self.events = endpoint, events
        self.env = dict(os.environ)
        # Avoid process-global endpoint/credential leakage between providers.
        for name in list(self.env):
            if name.startswith(("YR_", "MOONCAKE_")):
                del self.env[name]
        self.env.update(endpoint.get("env", {}))
        if endpoint["backend"] == "yr":
            if self.env.get("YR_PART_CHECKSUM", "none") != "none":
                raise ValueError("fair comparison requires YR_PART_CHECKSUM=none")
            self.env["YR_PART_CHECKSUM"] = "none"
        self.command = [str(binary), "--url", endpoint["url"], "--endpoint-id", endpoint["id"],
                        "--prefix", prefix, "--frame-table", str(table),
                        "--data-mib", str(args.data_mib), "--blob-kib", str(args.blob_kib),
                        "--seed", str(args.seed), "--corpus", args.corpus,
                        "--compression", args.compression, "--level", str(args.level),
                        "--frame-kib", str(args.frame_kib), "--encode-workers", str(args.encode_workers),
                        "--timeout", f"{args.timeout}s"]
        self.log = (output / (log_label + ".stderr.log")).open("w")
        self.stray = (output / (log_label + ".stdout.log")).open("w")
        self.proc = None

    def start(self, action):
        self.proc = subprocess.Popen(self.command + ["--action", action], env=self.env,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log,
                                     text=True, bufsize=1)
        self.reader = threading.Thread(target=self.read, daemon=True)
        self.reader.start()

    def read(self):
        for line in self.proc.stdout:
            try:
                value = json.loads(line)
                if not isinstance(value, dict) or "event" not in value:
                    raise ValueError("not a protocol record")
            except (ValueError, TypeError):
                self.stray.write(line)
                self.stray.flush()
                continue
            self.events.put((self.endpoint["id"], value))
        self.events.put((self.endpoint["id"], {"event": "exit", "code": self.proc.wait()}))

    def send(self, request):
        self.proc.stdin.write(json.dumps(request) + "\n")
        self.proc.stdin.flush()

    def close(self, timeout):
        if self.proc is not None:
            try:
                self.proc.stdin.close()
                self.proc.wait(timeout=timeout)
            except (BrokenPipeError, subprocess.TimeoutExpired):
                self.proc.kill()
                self.proc.wait()
        if self.proc is not None:
            self.reader.join(timeout=timeout)
        self.log.close()
        self.stray.close()
        return self.proc.returncode if self.proc is not None else None


def receive(events, timeout, raw, context):
    endpoint, record = events.get(timeout=timeout)
    record = dict(context, **record)
    record["endpoint_id"] = endpoint
    emit_file(raw, record)
    if record["event"] in ("fatal", "exit"):
        raise RuntimeError(f"client {endpoint}: {record}")
    return record


def wait_ready(events, count, timeout, raw, context):
    ready = {}
    deadline = time.monotonic() + timeout
    while len(ready) < count:
        value = receive(events, max(0.01, deadline-time.monotonic()), raw, context)
        if value["event"] == "ready":
            if value.get("ok") is False:
                raise RuntimeError("client setup operation failed")
            ready[value["endpoint_id"]] = value
    return ready


def one_shot(binary, endpoint, args, prefix, table, out, raw, action):
    events = queue.Queue()
    client = Client(binary, endpoint, args, prefix, table, out, events, action+"-"+endpoint["id"])
    began = time.monotonic_ns()
    try:
        client.start(action)
        values = wait_ready(events, 1, args.timeout, raw, {"backend": endpoint["backend"], "stage": action})
        return values[endpoint["id"]]
    finally:
        code = client.close(args.timeout)
        emit_file(raw, {"event": "client_lifetime", "backend": endpoint["backend"],
                        "endpoint_id": endpoint["id"], "stage": action,
                        "wall_ns": time.monotonic_ns()-began, "exit_code":code})
        if code not in (None,0):
            raise RuntimeError(f"{action} client exited {code}")


def requests(case, concurrency, trial, phase, instances, data_mib, seed):
    result = []
    length = (4<<10) if case == "range_4k" else (4<<20)
    pages = max(1, ((data_mib<<20)-length)//4096+1)
    for j in range(concurrency):
        # Stable across provider, instance count, and first/reused phases.
        offset = ((seed + trial*104729 + j*15485863)*2654435761 % pages)*4096
        result.append({"id": f"{case}-n{instances}-c{concurrency}-t{trial}-{phase}-{j}",
                       "case": case, "ordinal": trial*concurrency+j, "offset": offset,
                       "reader_phase": phase})
    return result


def group(binary, endpoints, args, prefix, tables, out, raw, samples, case, concurrency, trial):
    count = len(endpoints)
    context = {"backend": endpoints[0]["backend"], "instances": count, "client_endpoint_processes":count,
               "global_concurrency": concurrency, "case": case, "trial": trial}
    plans = {phase: requests(case, concurrency, trial, phase, count, args.data_mib, args.seed)
             for phase in ("first_wave", "reused_context")}
    assigned = {r["id"]: (trial*concurrency+j)%count for phase in plans.values() for j,r in enumerate(phase)}
    clients, events, completed, partial = [], queue.Queue(), set(), {}
    began = time.monotonic_ns()
    try:
        for endpoint in endpoints:
            label = f'{context["backend"]}-n{count}-c{concurrency}-{case}-t{trial}-{endpoint["id"]}'
            client = Client(binary, endpoint, args, prefix+endpoint["id"]+"/", tables[endpoint["id"]], out, events, label)
            clients.append(client)
            client.start("worker")
        ready = wait_ready(events, count, args.timeout, raw, context)
        if any(r.get("payload_sha256") != args.expected_sha256 for r in ready.values()):
            raise ValueError("worker input SHA differs from prepared inputs")
        emit_file(raw, dict(context, event="group_startup", wall_ns=time.monotonic_ns()-began))
        for phase, jobs in plans.items():
            wanted = {r["id"] for r in jobs}
            wave_start = time.monotonic_ns()
            for request in jobs:
                clients[assigned[request["id"]]].send(request)
            deadline = time.monotonic()+args.timeout
            operations = {}
            while operations.keys() != wanted:
                value = receive(events, max(0.01, deadline-time.monotonic()), raw, context)
                if value["event"] == "operation_done" and value["id"] in wanted:
                    operations[value["id"]] = value
                    partial[value["id"]] = value
            operation_wait = time.monotonic_ns()-wave_start
            validation_start = time.monotonic_ns()
            for request in jobs:
                clients[assigned[request["id"]]].send(dict(request, stage="validate"))
            wave = []
            deadline = time.monotonic()+args.timeout
            while len(wave) < len(jobs):
                value = receive(events, max(0.01, deadline-time.monotonic()), raw, context)
                if value["event"] == "sample" and value["id"] in wanted and value["id"] not in completed:
                    completed.add(value["id"])
                    samples.append(value)
                    wave.append(value)
            span = max(x["operation_end_unix_ns"] for x in wave)-min(x["operation_start_unix_ns"] for x in wave)
            success = sum(x["ok"] for x in wave)
            emit_file(raw, dict(context, event="wave", reader_phase=phase, attempted=len(jobs),
                succeeded=success, failed=len(jobs)-success, active_endpoints=len(set(assigned[x["id"]] for x in jobs)),
                operation_span_ns=span, operation_wait_ns=operation_wait,
                validation_wall_ns=time.monotonic_ns()-validation_start,
                operation_span_throughput_Bps=(sum(x["logical_bytes"] for x in wave)*1e9/span
                                              if span > 0 and success == len(jobs) else None)))
    except Exception as error:
        for jobs in plans.values():
            for request in jobs:
                if request["id"] in completed:
                    continue
                failure = dict(context, **request, event="sample", ok=False, error=f"{type(error).__name__}: {error}",
                               endpoint_id=endpoints[assigned[request["id"]]]["id"])
                if request["id"] in partial:
                    failure = dict(partial[request["id"]], **failure)
                emit_file(raw, failure)
                samples.append(failure)
    finally:
        codes = [client.close(args.timeout) for client in clients]
        emit_file(raw, dict(context, event="group_lifetime", wall_ns=time.monotonic_ns()-began, client_exit_codes=codes))
    return sum(code not in (None,0) for code in codes)


def validate_endpoints(data, maximum):
    if not isinstance(data, list):
        raise ValueError("endpoint config must be a list")
    seen = set()
    for entry in data:
        if entry.get("backend") not in ("mc", "yr") or not entry.get("id", "").replace("-", "").replace("_", "").isalnum():
            raise ValueError("endpoint needs backend mc/yr and a simple nonsecret id")
        if entry["id"] in seen:
            raise ValueError("endpoint ids must be globally unique")
        seen.add(entry["id"])
        scheme = "mooncake://" if entry["backend"] == "mc" else "yr://"
        if not entry.get("url", "").startswith(scheme):
            raise ValueError("endpoint public URL does not match backend")
        if any(not isinstance(k, str) or not isinstance(v, str) for k,v in entry.get("env", {}).items()):
            raise ValueError("endpoint environment must contain string values")
    by_backend = {b: [e for e in data if e["backend"] == b] for b in ("mc", "yr")}
    for backend, values in by_backend.items():
        if len(values) < maximum:
            raise ValueError(f"{backend} needs {maximum} independent endpoint configurations")
        variable = "YR_WORKER_ADDRESS" if backend == "yr" else "MOONCAKE_MASTER_ADDR"
        addresses = [e.get("env", {}).get(variable) for e in values[:maximum]]
        if any(not x for x in addresses):
            raise ValueError(f"{variable} must be explicit for every client endpoint")
        if backend == "yr" and len(set(addresses)) != len(addresses):
            raise ValueError("YR client entries must explicitly attach distinct local worker endpoints")
        # MC clients may share one Master while distinct client/TE addresses
        # register with that cluster; server pool count comes from deployment proof.
    return by_backend


def summary(samples, planned):
    groups = collections.defaultdict(list)
    for item in samples:
        groups[tuple(item[k] for k in ("backend", "instances", "global_concurrency", "case", "reader_phase"))].append(item)
    rows = []
    for key, values in sorted(groups.items()):
        good = sorted(x["operation_ns"] for x in values if x["ok"])
        rows.append(dict(zip(("backend", "instances", "global_concurrency", "case", "reader_phase"), key),
                         attempted=len(values), succeeded=len(good), failed=len(values)-len(good),
                         operation_median_ns=statistics.median(good) if good else None,
                         operation_p95_ns=good[math.ceil(.95*len(good))-1] if good else None))
    return {"planned_samples": planned, "recorded_samples": len(samples),
            "succeeded": sum(x["ok"] for x in samples), "failed": sum(not x["ok"] for x in samples),
            "rows": rows, "scope": "public StorageProvider microbenchmark; setup and correctness have separate records"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-root", type=Path, required=True)
    parser.add_argument("--kas-root", type=Path, help="optional KAS checkout root containing the canonical storage-yr module")
    parser.add_argument("--output", type=Path, required=True, help="new external result directory")
    parser.add_argument("--endpoints", type=Path, help="private external endpoint JSON; needed unless --build-only")
    parser.add_argument("--build-only", action="store_true")
    parser.add_argument("--instances", type=int, nargs="+", default=[1,2,4])
    parser.add_argument("--concurrency", type=int, nargs="+", default=[1,8])
    parser.add_argument("--trials", type=int, default=5, help="fresh client-process trials per matrix row")
    parser.add_argument("--cases", nargs="+", choices=CASES+("seekable_store_file",), default=list(CASES))
    parser.add_argument("--data-mib", type=int, default=64)
    parser.add_argument("--blob-kib", type=int, default=4096)
    parser.add_argument("--seed", type=int, default=258)
    parser.add_argument("--corpus", choices=("mixed", "random"), default="mixed")
    parser.add_argument("--compression", choices=("none", "zstd", "lz4"), default="none")
    parser.add_argument("--level", type=int, default=2, help="zstd EncoderLevel 1-4; runtime LZ4 is always Fast")
    parser.add_argument("--frame-kib", type=int, default=2048)
    parser.add_argument("--encode-workers", type=int, default=1)
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args()
    if any(n not in (1,2,4) for n in args.instances) or any(n not in (1,8) for n in args.concurrency) or args.trials < 1:
        parser.error("instances=1/2/4, global concurrency=1/8, trials>=1 required")
    if args.compression == "zstd" and not 1 <= args.level <= 4:
        parser.error("zstd EncoderLevel must be 1-4 (0 is invalid in the current public compression path)")
    if args.frame_kib <= 0 or args.encode_workers <= 0 or args.timeout <= 0:
        parser.error("frame size, encoder workers and timeout must be positive")
    if not 4 <= args.data_mib <= 1024 or not 1 <= args.blob_kib <= min(4096,args.data_mib*1024) or not 0 <= args.seed < 1<<64:
        parser.error("seekable=4-1024 MiB, Blob=1-4096 KiB and uint64 seed required")
    if any(len(x) != len(set(x)) for x in (args.instances,args.concurrency,args.cases)):
        parser.error("duplicate matrix dimensions are not allowed")
    out = args.output.resolve()
    runtime = args.runtime_root.resolve()
    kas = args.kas_root.resolve(strict=True) if args.kas_root is not None else None
    if out.is_relative_to(runtime) or out.is_relative_to(HERE.parents[2]) or kas is not None and out.is_relative_to(kas):
        parser.error("output must be outside runtime, KAS and workbench repositories")
    out.mkdir(parents=True, exist_ok=False)
    binary = build(args, out)
    if args.build_only:
        return
    if not args.endpoints:
        parser.error("--endpoints is required for execution")
    endpoints = validate_endpoints(json.loads(args.endpoints.read_text()), max(args.instances))
    prefix = "provider-bench/"+uuid.uuid4().hex+"/"
    config = vars(args).copy()
    config = {k:str(v) if isinstance(v,Path) else v for k,v in config.items()}
    settings = ("YR_PART_CHECKSUM", "YR_WRITE_MODE", "YR_ENABLE_LOCAL_CACHE",
                "YR_ENABLE_CROSS_NODE_CONNECTION", "YR_CATALOG_MAX_CONNS", "YR_CONNECT_TIMEOUT_MS",
                "YR_REQUEST_TIMEOUT_MS", "YR_UPLOAD_STAGING_MAX_BYTES", "MOONCAKE_PROTOCOL", "MOONCAKE_GLOBAL_SEGMENT_SIZE",
                "MOONCAKE_LOCAL_BUFFER_SIZE", "MOONCAKE_MOUNT_SEGMENT_SIZE", "MOONCAKE_CHUNK_CACHE_MB",
                "MOONCAKE_GET_MAX_CONCURRENCY", "MOONCAKE_NUMA_POOL_SIZE")
    config["native_settings"] = {e["id"]:{k:e.get("env",{}).get(k,"unset: runtime default") for k in settings
                                         if k.startswith("YR_" if e["backend"]=="yr" else "MOONCAKE_")}
                                  for values in endpoints.values() for e in values}
    for values in endpoints.values():
        for e in values:
            if e["backend"] == "yr": config["native_settings"][e["id"]]["YR_PART_CHECKSUM"] = "none"
    config["effective_codec"] = ({"type":"zstd", "encoder_level":args.level, "encoder_concurrency":1, "frame_crc":True}
                                 if args.compression=="zstd" else {"type":"lz4", "level":"Fast", "encoder_concurrency":1,
                                                                  "block_checksum":True, "frame_checksum":False}
                                 if args.compression=="lz4" else {"type":"none"})
    config.update(instance_semantics="client endpoint fanout; server counts require external deployment manifest",
                  prefix=prefix, optional_payload_checksum="none", setup_excluded_from_operation=True,
                  endpoint_ids={k:[e["id"] for e in v] for k,v in endpoints.items()},
                  endpoint_config_sha256=sha(args.endpoints))
    (out/"config.json").write_text(json.dumps(config,indent=2)+"\n")
    tables, samples, fingerprints = {}, [], set()
    client_exit_failures, cleanup_failures = 0, 0
    # Two providers and two waves; endpoint count does not multiply offered concurrency.
    planned = 2*len(args.instances)*sum(args.concurrency)*len(args.cases)*args.trials*2
    with (out/"samples.jsonl").open("w") as raw:
        try:
            for backend in ("mc", "yr"):
                for endpoint in endpoints[backend][:max(args.instances)]:
                    table = out/(endpoint["id"]+".frames")
                    tables[endpoint["id"]] = table
                    ready = one_shot(binary,endpoint,args,prefix+endpoint["id"]+"/",table,out,raw,"prepare")
                    fingerprints.add(ready["payload_sha256"])
            if len(fingerprints) != 1:
                raise ValueError("prepared endpoints do not have identical inputs")
            args.expected_sha256 = next(iter(fingerprints))
            config["payload_sha256"] = args.expected_sha256
            (out/"config.json").write_text(json.dumps(config,indent=2)+"\n")
            for count in args.instances:
                for concurrency in args.concurrency:
                    for case in args.cases:
                        for trial in range(args.trials):
                            # Paired trials alternate execution order to reduce monotonic drift.
                            for backend in (("mc","yr") if trial%2==0 else ("yr","mc")):
                                client_exit_failures += group(binary,endpoints[backend][:count],args,prefix,tables,out,raw,samples,case,concurrency,trial)
        finally:
            for backend in ("mc", "yr"):
                for endpoint in endpoints[backend][:max(args.instances)]:
                    try:
                        one_shot(binary,endpoint,args,prefix+endpoint["id"]+"/",tables.get(endpoint["id"],out/"unused.frames"),out,raw,"cleanup")
                    except Exception as error:
                        cleanup_failures += 1
                        emit_file(raw,{"event":"cleanup_failed","endpoint_id":endpoint["id"],"error":str(error)})
            result = summary(samples,planned)
            result.update(client_exit_failures=client_exit_failures, cleanup_failures=cleanup_failures)
            (out/"summary.json").write_text(json.dumps(result,indent=2)+"\n")
    if result["failed"] or client_exit_failures or cleanup_failures or result["recorded_samples"] != result["planned_samples"]:
        raise SystemExit("run incomplete or failed; inspect samples.jsonl including failures")


if __name__ == "__main__":
    main()

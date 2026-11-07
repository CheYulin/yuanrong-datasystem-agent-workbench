#!/usr/bin/env python3
"""Real LocalFS RAGFS workload: deterministic corpus, cache-off oracle, mutations, latencies.
No mock filesystem, KV store or model is installed by this harness.
"""
import argparse
import concurrent.futures
import datetime
import hashlib
import importlib
import json
import math
from pathlib import Path
import shutil
import statistics
import sys
import threading
import time
import uuid

MOUNT = "/lab"
OPERATIONS = ("read", "ls", "tree", "glob", "grep")


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".incoming")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def sha(value):
    return hashlib.sha256(value).hexdigest()


def utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def corpus_inventory(root):
    return [{"path": str(p.relative_to(root)), "bytes": p.stat().st_size, "sha256": sha(p.read_bytes())}
            for p in sorted(root.rglob("*")) if p.is_file()]


def prepare(args):
    root = args.root.resolve()
    if root.exists():
        raise ValueError("prepare root already exists; choose a fresh exact target")
    if args.files < 1 or args.bytes < 256 or args.groups < 1:
        raise ValueError("files>=1, bytes>=256 and groups>=1 are required")
    corpus = root / "corpus"
    corpus.mkdir(parents=True)
    for i in range(args.files):
        path = corpus / f"group-{i % args.groups:03d}" / f"doc-{i:06d}.md"
        path.parent.mkdir(exist_ok=True)
        prefix = f"# OpenViking Yuanrong corpus {i}\nOVLAB_NEEDLE group={i % args.groups:03d} doc={i:06d}\n"
        padding = ("deterministic on-disk corpus text\n" * (args.bytes // 16 + 1)).encode()
        path.write_bytes(prefix.encode() + padding[:max(0, args.bytes-len(prefix.encode()))])
    (corpus / "empty.bin").write_bytes(b"")
    (corpus / "binary.bin").write_bytes(bytes(range(256)))
    inventory = corpus_inventory(corpus)
    save(root / "corpus.manifest.json", {"schema_version": 1, "created_utc": utc(),
         "status": "prepared", "files_requested": args.files, "bytes_per_text_file": args.bytes,
         "groups": args.groups, "files": inventory,
         "inventory_sha256": sha(json.dumps(inventory, sort_keys=True).encode())})
    print(json.dumps({"status": "prepared", "root": str(root), "files": len(inventory)}))


def canonical(value):
    """Ignore mtime and directory allocation size; retain file bytes and query membership."""
    if isinstance(value, (bytes, bytearray)):
        return {"bytes": len(value), "sha256": sha(bytes(value))}
    if isinstance(value, list):
        rows = [canonical(x) for x in value]
        return sorted(rows, key=lambda x: json.dumps(x, sort_keys=True))
    if isinstance(value, dict):
        ignored = {"modTime", "mod_time", "mtime", "extra", "next_token"}
        is_dir = value.get("isDir", value.get("is_dir", False))
        return {k: canonical(v) for k,v in sorted(value.items())
                if k not in ignored and not (k == "size" and is_dir)}
    return value


def result_digest(value):
    normalized = canonical(value)
    return sha(json.dumps(normalized, ensure_ascii=False, sort_keys=True).encode())


def binding_config(mode, api, service_name, work, provider_params):
    if api == "historical":
        config = {"enabled": mode != "off", "provider": "yuanrong", "namespace": service_name,
                  "max_file_size_bytes": 1048576, "traversal_mode": "cached_traversal"}
        if mode == "yuanrong":
            config["yuanrong"] = provider_params
        elif mode != "off":
            raise ValueError("historical API supports --mode off or yuanrong")
        return {"cache": config}, None
    if mode not in {"off", "dynamic", "redis"}:
        raise ValueError("latest API supports --mode off, dynamic or redis")
    canonical_config = {"service_name": service_name,
                        "storage": {"workspace": str(work / "workspace"), "agfs": {
                            "cachefs": {"backend": "local" if mode == "off" else "cache"},
                            "queuefs": {"backend": "sqlite"}, "pathlock": {"provider": "filesystem"}}}}
    if mode != "off":
        canonical_config["cache"] = {"provider": mode, "params": provider_params}
    path = work / (service_name + ".ov.conf")
    save(path, canonical_config)
    return {"service_name": service_name, "pathlock": {"provider": "filesystem"}}, path


def make_client(cls, mode, api, service_name, work, params, data):
    config, path = binding_config(mode, api, service_name, work, params)
    client = cls(config=config, **({"config_path": str(path)} if path else {}))
    client.mount("localfs", MOUNT, {"local_dir": str(data)})
    return client


def query(client, api, operation, relative_file):
    if operation == "read":
        return client.read(MOUNT + "/" + relative_file)
    if operation == "ls":
        return client.ls(MOUNT)
    if operation == "tree":
        return client.tree_directory(MOUNT, show_hidden=False, node_limit=None, level_limit=None)
    if operation == "grep":
        return client.grep(MOUNT, "OVLAB_NEEDLE", recursive=True, node_limit=None, level_limit=None)
    if operation == "glob":
        if api == "historical":
            return client.glob_directory(MOUNT, "**/*.md", node_limit=None, level_limit=None)
        entries, token, seen = [], None, set()
        while True:
            page = client.glob_directory(MOUNT, "**/*.md", page_size=10000, continuation_token=token)
            if not isinstance(page, dict) or "entries" not in page:
                raise TypeError("latest glob must return entries/next_token page")
            entries.extend(page["entries"])
            token = page.get("next_token")
            if token is None:
                return entries
            if token in seen:
                raise RuntimeError("glob continuation token loop")
            seen.add(token)
    raise ValueError(operation)


class Recorder:
    def __init__(self, output):
        self.lock = threading.Lock()
        self.path = output
        self.stream = self.path.open("x", encoding="utf-8", buffering=1024*1024)
        self.rows = []

    def record(self, row):
        with self.lock:
            self.rows.append(row)
            self.stream.write(json.dumps(row, ensure_ascii=False) + "\n")

    def close(self):
        with self.lock:
            self.stream.close()


def observed(recorder, client, api, op, relative, expected, phase, concurrency, worker=0, iteration=0):
    row = {"utc": utc(), "phase": phase, "concurrency": concurrency, "worker": worker,
           "iteration": iteration, "operation": op, "thread_id": threading.get_native_id(),
           "start_monotonic_ns": time.monotonic_ns()}
    start = time.perf_counter_ns()
    try:
        value = query(client, api, op, relative)
        row["duration_ns"] = time.perf_counter_ns() - start
        validation_start = time.perf_counter_ns()
        actual = result_digest(value)
        row.update({"result_digest": actual, "expected_digest": expected,
                    "status": "ok" if actual == expected else "mismatch",
                    "result_count": len(value) if hasattr(value, "__len__") else None,
                    "validation_ns": time.perf_counter_ns()-validation_start})
    except Exception as error:
        row.update({"duration_ns": time.perf_counter_ns()-start, "status": "error",
                    "error_type": type(error).__name__, "error": str(error)[:2000]})
    row["end_monotonic_ns"] = time.monotonic_ns()
    recorder.record(row)
    return row


def quantile(values, q):
    if not values:
        return None
    values = sorted(values)
    return values[max(0, math.ceil(q*len(values))-1)]


def summaries(rows, windows):
    result = []
    for phase, concurrency, elapsed in windows:
        for op in OPERATIONS:
            selected = [r for r in rows if r["phase"] == phase and r["concurrency"] == concurrency and r["operation"] == op]
            if not selected:
                continue
            good = [r["duration_ns"]/1e6 for r in selected if r["status"] == "ok"]
            result.append({"phase": phase, "concurrency": concurrency, "operation": op,
                           "attempts": len(selected), "successes": len(good),
                           "errors": sum(r["status"] == "error" for r in selected),
                           "mismatches": sum(r["status"] == "mismatch" for r in selected),
                           "p50_ms": quantile(good, .5), "p95_ms": quantile(good, .95),
                           "p99_ms": quantile(good, .99), "max_ms": max(good) if good else None,
                           "p99_sample_warning": len(good) < 100,
                           "cohort_wall_seconds": elapsed,
                           "operation_successes_per_cohort_second": len(good)/elapsed if elapsed else None})
    return result


class MutationCalls:
    """Timing-only forwarding wrapper over the real native binding."""
    def __init__(self, client, recorder):
        self.client, self.recorder = client, recorder

    def __getattr__(self, name):
        method = getattr(self.client, name)
        def timed(*args, **kwargs):
            start = time.perf_counter_ns()
            row = {"phase": "mutation", "operation": name, "utc": utc(),
                   "start_monotonic_ns": time.monotonic_ns(), "thread_id": threading.get_native_id()}
            try:
                value = method(*args, **kwargs)
                row.update(status="returned", duration_ns=time.perf_counter_ns()-start)
                return value
            except Exception as error:
                row.update(status="exception", duration_ns=time.perf_counter_ns()-start,
                           error_type=type(error).__name__, error=str(error)[:2000])
                raise
            finally:
                row["end_monotonic_ns"] = time.monotonic_ns()
                self.recorder.record(row)
        return timed


def mutation_checks(target, oracle, api, data, recorder, relative):
    target = MutationCalls(target, recorder)
    checks = []
    def check(label, action):
        started = time.perf_counter_ns()
        try:
            action()
            checks.append({"check": label, "status": "passed", "duration_ns": time.perf_counter_ns()-started})
        except Exception as error:
            checks.append({"check": label, "status": "failed", "duration_ns": time.perf_counter_ns()-started, "error_type": type(error).__name__, "error": str(error)[:2000]})
    def compare_all():
        for op in OPERATIONS:
            a = query(target, api, op, relative)
            b = query(oracle, api, op, relative)
            if result_digest(a) != result_digest(b):
                detected = time.monotonic_ns()
                expected_digest = result_digest(b)
                diagnostic = {"operation": op, "observed_utc": utc(), "detected_monotonic_ns": detected,
                              "actual": canonical(a), "cache_off_expected": canonical(b),
                              "strict_immediate_check": "failed", "polls": 0, "converged_after_ns": None}
                until = time.monotonic() + 3.0
                while time.monotonic() < until:
                    time.sleep(.01)
                    diagnostic["polls"] += 1
                    later = query(target, api, op, relative)
                    if result_digest(later) == expected_digest:
                        diagnostic["converged_after_ns"] = time.monotonic_ns() - detected
                        break
                mismatch_root = recorder.path.parent / "mutation-mismatches"
                mismatch_root.mkdir(exist_ok=True)
                snapshot = mismatch_root / (str(detected) + "-" + op + ".json")
                save(snapshot, diagnostic)
                raise AssertionError("immediate cache-off mismatch after mutation: " + op + "; diagnostics=" + str(snapshot))
    def write_and_read():
        target.write(MOUNT + "/" + relative, b"OVLAB_NEEDLE CHANGED-CONTENT\n")
        assert bytes(target.read(MOUNT + "/" + relative)) == b"OVLAB_NEEDLE CHANGED-CONTENT\n"
        assert (data / relative).read_bytes() == b"OVLAB_NEEDLE CHANGED-CONTENT\n"
        assert bytes(target.read(MOUNT + "/" + relative, offset=5, size=7)) == b"OVLAB_NEEDLE CHANGED-CONTENT\n"[5:12]
        compare_all()
    check("write_read_and_query_invalidation", write_and_read)
    def empty_binary():
        for name, value in [("mutation-empty.bin", b""), ("mutation-binary.bin", bytes(range(256)))]:
            target.write(MOUNT + "/" + name, value)
            assert bytes(target.read(MOUNT + "/" + name)) == value
            assert (data / name).read_bytes() == value
        compare_all()
    check("empty_and_binary_round_trip", empty_binary)
    def rename_delete():
        path = MOUNT + "/mutation-renamed.md"
        target.mv(MOUNT + "/" + relative, path)
        assert bytes(target.read(path)) == (data / "mutation-renamed.md").read_bytes()
        try:
            target.read(MOUNT + "/" + relative)
        except Exception as error:
            assert not (data / relative).exists()
            message = (type(error).__name__ + " " + str(error)).lower()
            assert "notfound" in message or "not found" in message or "no such" in message, message
        else:
            raise AssertionError("old path remains readable after rename")
        target.mv(path, MOUNT + "/" + relative)
        compare_all()
        target.write(MOUNT + "/mutation-delete.md", b"OVLAB_NEEDLE delete\n")
        query(target, api, "tree", relative)
        target.rm(MOUNT + "/mutation-delete.md")
        assert not (data / "mutation-delete.md").exists()
        compare_all()
    check("rename_delete_query_invalidation", rename_delete)
    def subtree():
        target.mkdir(MOUNT + "/mutation-subtree")
        target.write(MOUNT + "/mutation-subtree/leaf.md", b"OVLAB_NEEDLE stale\n")
        assert bytes(target.read(MOUNT + "/mutation-subtree/leaf.md")) == b"OVLAB_NEEDLE stale\n"
        compare_all()
        target.rm(MOUNT + "/mutation-subtree", recursive=True)
        target.mkdir(MOUNT + "/mutation-subtree")
        target.write(MOUNT + "/mutation-subtree/leaf.md", b"OVLAB_NEEDLE fresh\n")
        assert bytes(target.read(MOUNT + "/mutation-subtree/leaf.md")) == b"OVLAB_NEEDLE fresh\n"
        compare_all()
    check("remove_all_recreate_subtree", subtree)
    return checks


def callback_audit(path, operation_rows):
    if not path.is_file():
        return {"valid": False, "errors": ["provider callback audit file missing"]}
    callbacks = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    if not callbacks:
        return {"valid": False, "errors": ["provider callback audit empty"]}
    groups = []
    for phase, concurrency in sorted({(r["phase"], r["concurrency"]) for r in operation_rows}):
        ops = [r for r in operation_rows if r["phase"] == phase and r["concurrency"] == concurrency]
        lo, hi = min(r["start_monotonic_ns"] for r in ops), max(r["end_monotonic_ns"] for r in ops)
        rows = [r for r in callbacks if lo <= r["start_monotonic_ns"] < hi]
        groups.append({"phase": phase, "concurrency": concurrency,
            "callbacks": len(rows), "errors": sum(r["status"] != 0 for r in rows),
            "successful_scripts": sum(r["operation"] == "execute_script" and r["status"] == 0 for r in rows),
            "successful_nonempty_hget": sum(r["operation"] == "hget" and r["status"] == 0 and r.get("output_bytes",0)>0 for r in rows),
            "state_read_bytes": sum(r.get("state_read_bytes",0) for r in rows),
            "state_write_bytes": sum(r.get("state_write_bytes",0) for r in rows)})
    cold = next((x for x in groups if x["phase"] == "cold"), {})
    warm = [x for x in groups if x["phase"] == "warm"]
    errors = []
    if any(row["status"] != 0 for row in callbacks): errors.append("provider callback error anywhere in this run")
    if cold.get("successful_scripts",0) < 1: errors.append("no cold query-fill script observed")
    if not warm or any(x["successful_nonempty_hget"] < 1 for x in warm): errors.append("warm nonempty hget not observed in each concurrency cohort")
    if sum(x["successful_nonempty_hget"] for x in warm) <= cold.get("successful_nonempty_hget",0): errors.append("warm nonempty hget count does not exceed cold")
    if any(x["errors"] for x in groups): errors.append("provider errors present; fallback-only correctness not accepted")
    if sum(x["state_read_bytes"] for x in groups) <= 0 or sum(x["state_write_bytes"] for x in groups) <= 0: errors.append("real state read/write footprint absent")
    for x in warm:
        if x["successful_scripts"] >= x["successful_nonempty_hget"]: errors.append("warm script fallback is not lower than nonempty hget")
    return {"valid": not errors, "errors": errors, "cohorts": groups, "total_callback_rows": len(callbacks), "total_callback_errors": sum(row["status"] != 0 for row in callbacks),
            "meaning": "Successful nonempty hget plus low script fallback and correct query results support warm query-hit path; no bypassed disk mutation used.",
            "clock_basis": "same Linux host/process Python monotonic_ns and C++ steady_clock nanoseconds",
            "audit_format": "experimental ovyr provider audit v1"}


def run(args):
    corpus_root = args.corpus.resolve(strict=True)
    manifest = read_json(corpus_root / "corpus.manifest.json")
    if manifest["status"] != "prepared" or corpus_inventory(corpus_root / "corpus") != manifest["files"]:
        raise ValueError("prepared corpus is missing or modified")
    output = args.output.resolve()
    if output.exists():
        raise ValueError("run output already exists; independent executions require a fresh path")
    if output.is_relative_to(corpus_root) or corpus_root.is_relative_to(output):
        raise ValueError("corpus and run output must be disjoint")
    output.mkdir(parents=True)
    status = {"schema_version": 1, "run_id": args.run_id, "status": "initializing", "started_utc": utc(),
              "api": args.api, "mode": args.mode, "source_head": args.source_head,
              "runtime_binary_revision": args.runtime_revision,
              "corpus_manifest_sha256": sha((corpus_root / "corpus.manifest.json").read_bytes()),
              "concurrencies": args.concurrency, "iterations_per_operation_per_thread": args.iterations,
              "limitations": ["cold means first operation sequence on a fresh cache namespace, not independent cold operations or a flushed OS cache",
                  "cache-off oracle checks warm the OS page cache before timing",
                  "per-call validation is outside latency but consumes CPU and cohort wall time",
                  "concurrency is threads sharing one binding/runtime, not independent clients",
                  "binding success alone does not prove cache hit; inspect provider counters and SDK logs",
                  "timestamps/directory allocation sizes normalized, file content and query membership checked",
                  "latest glob timing includes all continuation pages"]}
    save(output / "run.status.json", status)
    target = oracle = recorder = mutation_recorder = None
    try:
        params = read_json(args.provider_params) if args.provider_params else {}
        if args.mode != "off" and not params:
            raise ValueError("cache-enabled run requires explicit --provider-params JSON")
        data = output / "data"
        shutil.copytree(corpus_root / "corpus", data)
        module = importlib.import_module(args.binding_module)
        cls = getattr(module, "RAGFSBindingClient")
        status["binding_module_file"] = str(Path(module.__file__).resolve())
        status["binding_module_sha256"] = sha(Path(module.__file__).read_bytes())
        identity = "ovlab_" + sha(args.run_id.encode())[:12] + "_" + uuid.uuid4().hex
        if args.mode == "dynamic":
            params = dict(params)
            params["namespace"] = identity
            params["audit_path"] = str(output / "provider-callbacks.jsonl")
            params["client_log_dir"] = str(output / "sdk-client")
            (output / "sdk-client").mkdir()
            save(output / "effective-provider-params.json", params)
        target = make_client(cls, args.mode, args.api, identity, output, params, data)
        oracle = make_client(cls, "off", args.api, identity+"_oracle", output, {}, data)
        status["cache_effect_evidence"] = "external_provider_counters_and_SDK_logs_required" if args.mode != "off" else "not_applicable_cache_off"
        status["capabilities"] = target.get_capabilities()
        status["health"] = target.health()
        relative = next(item["path"] for item in manifest["files"] if item["path"].endswith(".md"))
        expected = {op: result_digest(query(oracle, args.api, op, relative)) for op in OPERATIONS}
        save(output / "oracle.json", {"digests": expected, "relative_read_file": relative,
                                      "normalization": status["limitations"][5]})
        recorder = Recorder(output / "operations.jsonl")
        windows = []
        start = time.perf_counter()
        for op in OPERATIONS:
            observed(recorder, target, args.api, op, relative, expected[op], "cold", 1)
        windows.append(("cold", 1, time.perf_counter()-start))
        start = time.perf_counter()
        for op in OPERATIONS:
            observed(recorder, target, args.api, op, relative, expected[op], "warmup", 1)
        windows.append(("warmup", 1, time.perf_counter()-start))
        status["status"] = "benchmarking"
        save(output / "run.status.json", status)
        for concurrency in args.concurrency:
            barrier = threading.Barrier(concurrency+1)
            def worker(index):
                barrier.wait()
                for iteration in range(args.iterations):
                    for op in OPERATIONS:
                        observed(recorder, target, args.api, op, relative, expected[op], "warm", concurrency, index, iteration)
            with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as executor:
                futures = [executor.submit(worker, i) for i in range(concurrency)]
                start = time.perf_counter()
                barrier.wait()
                for future in futures:
                    future.result()
                windows.append(("warm", concurrency, time.perf_counter()-start))
        metrics = []
        for label,client in [("target",target),("oracle",oracle)]:
            if hasattr(client,"get_stats"):
                metrics.append({"label":label,"get_stats":client.get_stats()})
        save(output / "binding-stats-before-mutation.json", metrics)
        acceptance = callback_audit(output / "provider-callbacks.jsonl", recorder.rows) if args.mode == "dynamic" else {
            "valid": args.mode == "off", "status": "not_applicable" if args.mode == "off" else "historical_SDK_evidence_required", "errors": []}
        save(output / "cache-acceptance.json", acceptance)
        status["cache_effect_evidence"] = acceptance
        mutation_recorder = Recorder(output / "mutation-operations.jsonl")
        mutations = mutation_checks(target, oracle, args.api, data, mutation_recorder, relative)
        save(output / "mutation-checks.json", mutations)
        summary = {"rows": summaries(recorder.rows, windows), "total_attempts": len(recorder.rows),
                   "errors": sum(r["status"] == "error" for r in recorder.rows),
                   "mismatches": sum(r["status"] == "mismatch" for r in recorder.rows),
                   "mutations_failed": sum(r["status"] != "passed" for r in mutations),
                   "cache_acceptance_failed": args.mode == "dynamic" and not acceptance["valid"],
                   "windows": [{"phase":p,"concurrency":c,"wall_seconds":t} for p,c,t in windows]}
        save(output / "summary.json", summary)
        status["status"] = "passed" if not (summary["errors"] or summary["mismatches"] or summary["mutations_failed"] or summary["cache_acceptance_failed"]) else "failed"
        status["summary"] = {k:v for k,v in summary.items() if k not in {"rows","windows"}}
    except Exception as error:
        status.update({"status":"failed", "error_type":type(error).__name__, "error":str(error)})
    finally:
        for writer in (recorder, mutation_recorder):
            if writer is not None:
                writer.close()
        close = []
        for label,client in [("target",target),("oracle",oracle)]:
            if client is not None:
                try:
                    if hasattr(client,"close"):
                        client.close()
                        close.append({"client":label,"status":"closed"})
                    else:
                        close.append({"client":label,"status":"no_close_API_process_exit_required"})
                except Exception as error:
                    close.append({"client":label,"status":"failed","error":str(error)})
                    status["status"] = "failed"
        if args.mode == "dynamic" and recorder is not None:
            try:
                final_acceptance = callback_audit(output / "provider-callbacks.jsonl", recorder.rows)
                save(output / "cache-acceptance.json", final_acceptance)
                status["cache_effect_evidence"] = final_acceptance
                if not final_acceptance["valid"]:
                    status["status"] = "failed"
                if (output / "summary.json").exists():
                    final_summary = read_json(output / "summary.json")
                    final_summary["cache_acceptance_failed"] = not final_acceptance["valid"]
                    save(output / "summary.json", final_summary)
            except Exception as error:
                status.update(status="failed", cache_audit_error=str(error))
        status["close"] = close
        status["finished_utc"] = utc()
        save(output / "run.status.json", status)
        print(json.dumps({"output":str(output),"status":status["status"],"error":status.get("error")}),flush=True)

    return 0 if status["status"] == "passed" else 1


def verify(args):
    root=args.output.resolve(strict=True)
    status=read_json(root/'run.status.json')
    summary=read_json(root/'summary.json')
    rows=[json.loads(line)for line in (root/'operations.jsonl').read_text().splitlines()]
    expected=10+sum(status['concurrencies'])*status['iterations_per_operation_per_thread']*len(OPERATIONS)
    failures=[]
    if len(rows)!=expected or summary['total_attempts']!=len(rows):failures.append('attempt count mismatch')
    if any(row['status']!='ok' or row.get('result_digest')!=row.get('expected_digest')for row in rows):failures.append('operation error/mismatch')
    mutations=read_json(root/'mutation-checks.json')
    if len(mutations)!=4 or any(x['status']!='passed'for x in mutations):failures.append('mutation gate failed/incomplete')
    if status['status']!='passed':failures.append('run status not passed')
    if status['mode']=='dynamic' and not read_json(root/'cache-acceptance.json')['valid']:failures.append('dynamic cache acceptance failed')
    if any(x['status']=='failed'for x in status.get('close',[])):failures.append('close failed')
    result={'valid':not failures,'errors':failures,'attempts':len(rows),'expected_attempts':expected,
            'mutations':len(mutations),'scope':'real binding/localfs results; cache hits require external counter evidence'}
    save(root/'verification.json',result);print(json.dumps(result));return int(bool(failures))


def main():
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='command',required=True)
    p=sub.add_parser('prepare');p.add_argument('--root',type=Path,required=True);p.add_argument('--files',type=int,default=512);p.add_argument('--bytes',type=int,default=4096);p.add_argument('--groups',type=int,default=16)
    p=sub.add_parser('run');p.add_argument('--corpus',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--run-id',required=True);p.add_argument('--api',choices=['historical','latest'],required=True);p.add_argument('--mode',choices=['off','yuanrong','dynamic','redis'],required=True);p.add_argument('--provider-params',type=Path);p.add_argument('--binding-module',default='ragfs_python');p.add_argument('--source-head',required=True);p.add_argument('--runtime-revision',required=True);p.add_argument('--concurrency',type=int,nargs='+',default=[1,4,16]);p.add_argument('--iterations',type=int,default=100)
    p=sub.add_parser('verify');p.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.command=='prepare':prepare(args);return 0
    if args.command=='verify':return verify(args)
    if args.iterations<1 or any(x<1 for x in args.concurrency)or len(set(args.concurrency))!=len(args.concurrency):parser.error('iterations/concurrency must be unique positive integers')
    return run(args)


if __name__=='__main__':
    raise SystemExit(main())

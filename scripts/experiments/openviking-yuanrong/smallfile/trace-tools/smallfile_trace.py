#!/usr/bin/env python3
"""Prepare immutable raw-log Runs and join measured calls to validated SDK evidence.

This does not launch workloads. `prepare` writes a plan only. `execute` is explicit,
and calls the pinned upstream pipeline through pipeline_runner.py. No raw parser is
implemented: root access matching uses the analyzer's own ACCESS_RE on Triage JSON.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tarfile
import time

HERE = Path(__file__).resolve().parent
RUN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*\Z")
SHA_RE = re.compile(r"[0-9a-f]{40}\Z")
FLOWS = {"get": "DS_KV_CLIENT_GET", "set": "DS_KV_CLIENT_SET"}
META = {"label", "implementation", "local_cache", "placement", "read_path", "size", "load", "client_shape"}


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def write_new(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def disjoint(a, b):
    a, b = Path(a).resolve(), Path(b).resolve()
    return not (a.is_relative_to(b) or b.is_relative_to(a))


def analyzer_identity(source):
    head = subprocess.run(["git", "-C", str(source), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    patch = subprocess.run(["git", "-C", str(source), "diff", "--binary", "HEAD"], capture_output=True, check=True).stdout
    return {"head": head, "patch_sha256": hashlib.sha256(patch).hexdigest() if patch else None}


def load_runs(spec_path):
    spec = read(spec_path)
    if spec.get("schema_version") != 1:
        raise ValueError("Expected schema_version=1")
    for field in ("runtime_head", "source_base"):
        if not SHA_RE.fullmatch(str(spec.get(field, ""))):
            raise ValueError(f"Explicit 40-character {field} is required")
    rows = spec.get("runs")
    if not isinstance(rows, list) or not rows:
        raise ValueError("At least one logical Run is required")
    ids = [row.get("id") for row in rows]
    if any(not isinstance(x, str) or not RUN_RE.fullmatch(x) or x in {".", ".."} for x in ids) or len(ids) != len(set(ids)):
        raise ValueError("Run IDs must be safe and unique")
    return spec


def read_operations(path):
    rows = []
    with Path(path).open(encoding="utf-8") as stream:
        for line_no, line in enumerate(stream, 1):
            if line.strip():
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError(f"Operation line {line_no} is not an object")
                rows.append(row)
    if not rows:
        raise ValueError("Diagnostic operation file is empty")
    prefixes = [row.get("trace_prefix") for row in rows]
    if any(not isinstance(x, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,36}", x) for x in prefixes) or len(prefixes) != len(set(prefixes)):
        raise ValueError("Measured call prefixes must be safe ASCII, <=36 bytes and unique per Run")
    for row in rows:
        if not number(row.get("latency_us")) or type(row.get("thread")) is not int or type(row.get("index")) is not int:
            raise ValueError("Diagnostic call lacks measured latency/thread/index")
    return rows


def eligible(summary, row):
    if summary.get("backend") != "yr":
        return False, "not_applicable_non_DataSystem_backend"
    if row.get("profile") != "diagnostic" or summary.get("trace_enabled") is not True:
        return False, "not_applicable_performance_Trace_disabled"
    if summary.get("operation") not in FLOWS:
        raise ValueError("Only independent GET/SET Runs are supported")
    return True, None


def inventory(root):
    root = root.resolve(strict=True)
    files, aliases = [], []
    for path in sorted(root.rglob("*")):
        name = str(path.relative_to(root))
        if path.is_symlink():
            target = path.resolve(strict=True)
            if not target.is_relative_to(root) or not target.is_file():
                raise ValueError(f"Unsafe log symlink: {path}")
            aliases.append({"path": name, "target": str(target.relative_to(root))})
        elif path.is_file():
            files.append({"path": name, "bytes": path.stat().st_size, "sha256": sha(path)})
        elif not path.is_dir():
            raise ValueError(f"Special file in log tree: {path}")
    if not files:
        raise ValueError(f"No regular logs: {root}")
    return {"files": files, "aliases": aliases}


def prepare(args):
    spec_path = args.spec.resolve(strict=True)
    spec = load_runs(spec_path)
    output, work = args.output.resolve(), args.work_dir.resolve()
    analyzer = args.analyzer_source.resolve(strict=True)
    analyzer_version = analyzer_identity(analyzer)
    if analyzer_version["patch_sha256"] != args.analyzer_patch_sha256:
        raise ValueError("Analysis patch differs from explicit expected SHA256")
    if analyzer_version["patch_sha256"] is None:
        raise ValueError("This full raw_logs workflow requires the explicitly versioned compatibility patch")
    if not disjoint(output, work):
        raise ValueError("Preparation and pipeline work dirs must be disjoint")
    if output.exists() or work.exists():
        raise ValueError("Use new preparation and pipeline work dirs; existing evidence is immutable")
    all_roots, prepared, excluded, metadata = [], [], [], {}
    for row in spec["runs"]:
        summary_path = Path(row["summary"]).resolve(strict=True)
        summary = read(summary_path)
        yes, reason = eligible(summary, row)
        if not yes:
            excluded.append({"id": row["id"], "reason": reason, "summary_sha256": sha(summary_path)})
            continue
        if row.get("writers_stopped") is not True or type(row.get("process_exit_code")) is not int:
            raise ValueError(f"{row['id']}: explicit stopped-writer/exit receipt is required")
        ops_path = Path(row["operations"]).resolve(strict=True)
        calls = read_operations(ops_path)
        expected = sum(int(c.get("success", 0)) + int(c.get("errors", 0)) + int(c.get("mismatch", 0)) for c in summary.get("clients", []))
        if expected != len(calls):
            raise ValueError(f"{row['id']}: measured operations {len(calls)} != client attempts {expected}")
        roots = row.get("log_roots")
        if not isinstance(roots, dict) or not roots:
            raise ValueError("Each diagnostic Run needs complete named log_roots")
        for role, value in roots.items():
            if not RUN_RE.fullmatch(role):
                raise ValueError("Log root role must be a safe name")
            root = Path(value).resolve(strict=True)
            if not root.is_dir() or not disjoint(root, output) or not disjoint(root, work):
                raise ValueError("Log roots must be directories disjoint from all outputs")
            if any(not disjoint(root, previous) for previous in all_roots):
                raise ValueError("Logical Runs may not share/overlap log roots")
            all_roots.append(root)
        prepared.append((row, summary, summary_path, ops_path))
        fields = row.get("metadata", {})
        if not isinstance(fields, dict) or set(fields) - META:
            raise ValueError("Unsupported descriptive Run metadata")
        metadata[row["id"]] = fields
    if not prepared:
        raise ValueError("No DataSystem diagnostic Runs; no zero-valued substitute is created")
    output.mkdir(parents=True)
    records, arguments = [], []
    for row, summary, summary_path, ops_path in prepared:
        run_id = row["id"]
        before = {role: inventory(Path(root)) for role, root in row["log_roots"].items()}
        archive = output / "archives" / f"{run_id}.tar.gz"
        archive.parent.mkdir(exist_ok=True)
        temporary = archive.with_suffix(".incoming")
        with tarfile.open(temporary, "w:gz", dereference=False) as tar:
            for role, root in row["log_roots"].items():
                for item in before[role]["files"]:
                    tar.add(Path(root) / item["path"], arcname=f"{role}/{item['path']}", recursive=False)
        after = {role: inventory(Path(root)) for role, root in row["log_roots"].items()}
        if before != after:
            temporary.unlink()
            raise ValueError(f"{run_id}: writers changed logs during full snapshot")
        temporary.rename(archive)
        records.append({"id": run_id, "archive": str(archive), "archive_sha256": sha(archive),
                        "inventory": before, "summary": str(summary_path), "summary_sha256": sha(summary_path),
                        "operations": str(ops_path), "operations_sha256": sha(ops_path),
                        "measured_calls": len(read_operations(ops_path)), "process_exit_code": row["process_exit_code"],
                        "alias_policy": "aliases recorded; their regular targets archived once"})
        arguments.extend(["--run", f"{run_id}={archive}"])
    metadata_path = output / "run-metadata.json"
    write_new(metadata_path, metadata)
    command = [sys.executable, str(HERE / "pipeline_runner.py"), "--analyzer-source", str(analyzer),
               "--source-head", spec["runtime_head"], "--source-base", spec["source_base"],
               "--work-dir", str(work), "--jobs", "1", "--input-layout", "raw_logs",
               "--run-metadata", str(metadata_path), *arguments]
    if args.analyzer_patch_sha256:
        command.extend(["--analyzer-patch-sha256", args.analyzer_patch_sha256])
    plan = {"schema_version": 1, "status": "prepared_not_executed", "spec": str(spec_path), "spec_sha256": sha(spec_path),
            "runtime_head": spec["runtime_head"], "source_base": spec["source_base"],
            "analyzer_identity": analyzer_version,
            "runner_sha256": sha(HERE / "pipeline_runner.py"), "metadata_sha256": sha(metadata_path),
            "runs": records, "excluded": excluded, "command_argv": command,
            "preflight_argv": command + ["--preflight-only"],
            "commands_shell_display_only": {"preflight": shlex.join(command + ["--preflight-only"]), "pipeline": shlex.join(command)},
            "privacy": "Full logs/config remain private; this preparation is not a public export."}
    write_new(output / "plan.json", plan)
    print(json.dumps({"plan": str(output / "plan.json"), "runs": len(records), "executed": False}))


def execute(args):
    plan = read(args.plan)
    if sha(HERE / "pipeline_runner.py") != plan["runner_sha256"] or sha(plan["spec"]) != plan["spec_sha256"]:
        raise ValueError("Frozen runner/spec changed")
    command = list(plan["preflight_argv"] if args.stage == "preflight" else plan["command_argv"])
    metadata_path = command[command.index("--run-metadata") + 1]
    if sha(metadata_path) != plan["metadata_sha256"]:
        raise ValueError("Run metadata changed")
    for row in plan["runs"]:
        for path, field in ((row["archive"], "archive_sha256"), (row["summary"], "summary_sha256"), (row["operations"], "operations_sha256")):
            if sha(path) != row[field]:
                raise ValueError(f"Frozen input changed: {path}")
    if args.resume:
        command.append("--resume")
    raise SystemExit(subprocess.run(command, check=False).returncode)


def root_fact(trace, flow, access_re):
    unique = {}
    for item in trace.get("evidence", []):
        text = item.get("text", "")
        match = access_re.search(text)
        if match is not None and match.group(2) == flow:
            status, _, us, size = match.groups()
            unique.setdefault(text.strip(), {"status": int(status), "duration_us": int(us), "size_bytes": int(size),
                                           "source": {k: item.get(k) for k in ("source", "member", "line")}})
    if len(unique) != 1:
        return {"status": None, "duration_us": None, "size_bytes": None,
                "reason": "missing_root_access" if not unique else "ambiguous_root_access"}
    return next(iter(unique.values()))


def join_run(run_id, calls, traces, operation, access_re):
    flow = FLOWS[operation]
    prefixes, roots = {}, {}
    for trace_id, trace in traces.items():
        if trace.get("flows", {}).get(flow, 0) > 0:
            prefix, separator, _ = trace_id.partition(";")
            if separator:
                prefixes.setdefault(prefix, []).append(trace_id)
    output = []
    for call in calls:
        candidates = prefixes.get(call["trace_prefix"], [])
        item = {"run": run_id, "operation": operation, "thread": call["thread"], "index": call["index"],
                "trace_prefix": call["trace_prefix"], "api_us": call["latency_us"],
                "api_ok": call.get("api_ok"), "payload_ok": call.get("payload_ok"), "legacy_combined_ok": call.get("ok"),
                "status": call.get("status"), "trace_id": None, "sdk_root_us": None, "wrapper_gap_us": None}
        if len(candidates) != 1:
            item["join_state"] = "missing_trace" if not candidates else "ambiguous_prefix"
        else:
            trace_id = candidates[0]
            trace = traces[trace_id]
            item["trace_id"] = trace_id
            if trace.get("flows", {}).get(flow) != 1 or any(trace.get("flows", {}).get(x, 0) for x in FLOWS.values() if x != flow):
                item["join_state"] = "ambiguous_sdk_root_population"
            else:
                fact = root_fact(trace, flow, access_re)
                roots[trace_id] = fact
                item["sdk_root_evidence"] = fact
                item["sdk_root_us"] = fact["duration_us"]
                item["latency_summary_us"] = trace.get("latency_summary_us", {})
                item["rpc_event_count"] = len(trace.get("rpc_calls", []))
                if fact["duration_us"] is None:
                    item["join_state"] = fact["reason"]
                else:
                    gap = float(call["latency_us"]) - fact["duration_us"]
                    item["wrapper_gap_us"] = gap
                    item["join_state"] = "matched" if gap >= -1.0 else "root_exceeds_api_window"
                    item["closure_tolerance_us"] = 1.0
        output.append(item)
    return {"run": run_id, "operation": operation, "measured_calls": len(calls),
            "join_states": dict(Counter(x["join_state"] for x in output)), "rows": output,
            "nonmeasured_sdk_root_traces": sum(1 for trace in traces.values() if trace.get("flows", {}).get(flow, 0) > 0) - len({x["trace_id"] for x in output if x["trace_id"]}),
            "limitations": ["Prefix matching is exact within one logical Run, never by timestamp proximity.",
                            "No public SDK getter exposes the final Trace ID; the SDK adds ;12hex after the supplied prefix.",
                            "Wrapper gap includes SDK entry/exit/log/return processing and is not pure CPU or network time.",
                            "GET access status normalizes NotFound to zero; actual application status/payload validation remains authoritative.",
                            "latencySummary observations can nest/overlap; their sum is not an E2E budget.",
                            "Nonmeasured roots include prefill/warmup/postflight/cleanup; no background-to-measured extrapolation is made."]}


def join(args):
    spec = load_runs(args.spec)
    plan = read(args.plan)
    if sha(args.spec) != plan["spec_sha256"]:
        raise ValueError("Join spec differs from frozen input preparation")
    if analyzer_identity(args.analyzer_source) != plan["analyzer_identity"]:
        raise ValueError("Join analyzer differs from frozen source/patch identity")
    prepared = {row["id"]: row for row in plan["runs"]}
    sys.path.insert(0, str(args.analyzer_source.resolve() / "scripts"))
    from trace_analysis.ingest.triage import ACCESS_RE
    from trace_analysis.delivery_validation import validate_pipeline_bundle
    import extract_trace_summary as extractor
    root = args.pipeline_root.resolve(strict=True)
    current_validation = validate_pipeline_bundle(root)
    if current_validation.get("valid") is not True:
        raise ValueError(f"Current delivery validation failed: {current_validation.get('errors')}")
    selected = dict(extractor.sealed_runs(root))
    configured = read(root.parent / "pipeline.manifest.json")
    if configured.get("source_head") != spec["runtime_head"] or configured.get("source_base") != spec["source_base"]:
        raise ValueError("Pipeline runtime/source baseline differs from frozen specification")
    configs = {row["id"]: row for row in configured["runs"]}
    if set(selected) != set(prepared) or set(configs) != set(prepared):
        raise ValueError("Sealed pipeline/configured/prepared logical Run sets differ")
    result = {"schema_version": 1, "pipeline_valid": True, "pipeline_validation_sha256": sha(root / "pipeline.validation.json"),
              "spec_sha256": sha(args.spec), "plan_sha256": sha(args.plan),
              "fresh_delivery_validation": current_validation, "runs": [], "excluded": []}
    for row in spec["runs"]:
        summary = read(row["summary"])
        yes, reason = eligible(summary, row)
        if not yes:
            result["excluded"].append({"id": row["id"], "reason": reason})
            continue
        if row["id"] not in selected:
            raise ValueError(f"No sealed Run model for {row['id']}")
        receipt = prepared[row["id"]]
        if sha(row["summary"]) != receipt["summary_sha256"] or sha(row["operations"]) != receipt["operations_sha256"]:
            raise ValueError("Application evidence differs from frozen input preparation")
        if len(configs[row["id"]].get("inputs", [])) != 1 or sha(configs[row["id"]]["inputs"][0]) != receipt["archive_sha256"]:
            raise ValueError("Pipeline raw archive differs from frozen input preparation")
        model = read(selected[row["id"]])
        joined = join_run(row["id"], read_operations(row["operations"]), model["traces"], summary["operation"], ACCESS_RE)
        joined.update({"triage_sha256": sha(selected[row["id"]]), "operations_sha256": sha(row["operations"]),
                       "summary_sha256": sha(row["summary"])})
        result["runs"].append(joined)
    result["all_measured_calls_uniquely_matched"] = all(set(row["join_states"]) <= {"matched"} for row in result["runs"])
    write_new(args.output, result)
    print(json.dumps({"output": str(args.output), "all_matched": result["all_measured_calls_uniquely_matched"]}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prepare")
    for name in ("spec", "output", "work-dir", "analyzer-source"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--analyzer-patch-sha256")
    p.set_defaults(fn=prepare)
    p = sub.add_parser("execute")
    p.add_argument("--plan", type=Path, required=True)
    p.add_argument("--stage", choices=("preflight", "pipeline"), required=True)
    p.add_argument("--resume", action="store_true")
    p.set_defaults(fn=execute)
    p = sub.add_parser("join")
    for name in ("spec", "plan", "pipeline-root", "analyzer-source", "output"):
        p.add_argument("--" + name, type=Path, required=True)
    p.set_defaults(fn=join)
    args = parser.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()

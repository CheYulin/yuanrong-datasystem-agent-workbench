#!/usr/bin/env python3
"""Normalize observed fields from the latest upstream pipeline's sealed triage outputs.

This reads upstream JSON, not raw product logs.  It does not reconstruct missing
phases, add overlapping windows, or treat per-Trace accumulations as SDK calls.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path

DERIVED_PARENT_FIELDS = {"client.process.get", "client.process.set", "client.process.create", "client.process.exist",
                         "worker.process.get", "worker.process.create", "worker.process.publish", "worker.process.exist"}
DROP_COUNTER_FIELDS = {"tick_dropped", "phase_dropped"}
RPC_DURATION_FIELDS = {"framework_us", "e2e_us", "client_req_framework_us", "remote_processing_us",
                       "server_req_queue_us", "server_exec_us", "network_residual_us"}
STAGE_FIELDS = {"triage": "triage_json", "evidence": "evidence_json", "bottleneck": "analysis_json",
                "write": "write_analysis_json", "numa": "numa_analysis_json", "issues": "issues_analysis_json"}


def sha256(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def percentile(values, q):
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    low, high = math.floor(position), math.ceil(position)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def read_json(path):
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)


def contained_file(root, value):
    path = Path(value)
    resolved = (root / path).resolve() if not path.is_absolute() else path.resolve()
    if not resolved.is_relative_to(root.resolve()) or not resolved.is_file():
        raise ValueError(f"Missing or escaped publication file: {value}")
    return resolved


def sealed_runs(root):
    """Select the publication named by validation, never a stale compatibility copy."""
    root = root.resolve()
    validation = read_json(root / "pipeline.validation.json")
    suite = validation.get("suite", {})
    if validation.get("valid") is not True or suite.get("valid") is not True:
        raise ValueError("Pipeline/suite is not valid; retain failed outputs separately")
    analysis = contained_file(root, suite["analysis"])
    publication = analysis.parent
    if read_json(publication / "publication.validation.json").get("valid") is not True:
        raise ValueError("Selected publication is not sealed valid")
    manifest_path = publication / "suite.manifest.json"
    manifest = read_json(manifest_path)
    if manifest.get("schema_version") != 1:
        raise ValueError("Unsupported suite manifest schema")
    rows = manifest.get("runs", [])
    ids = [row["id"] for row in rows]
    if len(set(ids)) != len(ids) or not ids:
        raise ValueError("Missing/duplicate logical Run IDs")
    return [(row["id"], contained_file(publication, row["triage_json"])) for row in rows]


def validated_stage_runs(root):
    """Opt-in partial output: hash and validate every model without sealing a failed suite."""
    root = root.resolve()
    validation_path = root / "pipeline.validation.json"
    validation = read_json(validation_path)
    configured = validation.get("runs")
    if not isinstance(configured, dict) or not configured:
        raise ValueError("No Run stage-validation receipts")
    runs, models = [], []
    for run, run_validation in configured.items():
        if not run or any(c in run for c in "/\\:"):
            raise ValueError("Invalid logical Run ID")
        checkpoint_path = contained_file(root, f"runs/{run}/pipeline.checkpoint.json")
        checkpoint = read_json(checkpoint_path)
        config = checkpoint["result"]["run"]
        if config.get("id") != run:
            raise ValueError("Checkpoint Run identity mismatch")
        stages = {}
        for stage, field in STAGE_FIELDS.items():
            check = run_validation.get(stage, {})
            checkpoint_check = checkpoint["result"]["validation"].get(stage, {})
            if check.get("valid") is not True or checkpoint_check != check:
                raise ValueError(f"{run}: stage {stage} invalid or checkpoint differs")
            model = contained_file(root, config[field])
            digest = sha256(model)
            if checkpoint.get("artifacts", {}).get(config[field]) != digest:
                raise ValueError(f"{run}: stage {stage} changed after checkpoint")
            stages[stage] = {"path": config[field], "sha256": digest, "validation": check}
        runs.append((run, contained_file(root, config["triage_json"])))
        models.append({"run": run, "checkpoint": str(checkpoint_path.relative_to(root)),
                       "checkpoint_sha256": sha256(checkpoint_path), "models": stages})
    suite = validation.get("suite", {})
    failed_raw_contract = suite.get("valid") is False and any("unmatched Trace IDs" in str(error) for error in suite.get("errors", []))
    metadata = {"pipeline_valid": validation.get("valid") is True,
                "suite_status": "failed_raw_archive_filename_contract" if failed_raw_contract else "not_sealed_by_this_extractor",
                "suite_validation": suite,
                "source": "validated_run_stage_models_not_sealed_publication",
                "pipeline_validation_sha256": sha256(validation_path), "model_validations": models}
    return runs, metadata


def numeric(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def normalize(runs, *, sealed):
    values = defaultdict(list)
    eligible = Counter()
    observed_traces = defaultdict(set)
    provenance = []
    rejected = Counter()
    ambiguous = Counter()
    dropped = Counter()
    limitations = [
        "Only explicitly present, finite, non-negative upstream JSON values are measured; absent fields remain missing, including when a phase is absent from an entire Run.",
        "latencySummary rows are per-Trace accumulated observations; upstream sums matching fields within a Trace. Nested/client/worker phases overlap and must not be added into an end-to-end total.",
        "client_access.trace_max is a distribution of per-Trace maxima, not a request-latency distribution. RPC rows sample individual observed RPC events; these sample populations differ.",
        "Trace operations identify SDK access surfaces. Measured application calls, prefill, warmup, postflight and cleanup populations remain separate; prefix joins are performed by the companion tool, not inferred here.",
        "Quantiles are linear interpolation at (n-1)*q, matching upstream analysis.stats/suite; application workload percentiles use nearest-rank and remain separate.",
        "RPC network_residual_us is an observed diagnostic field, not pure network RTT. No cross-host monotonic-clock subtraction is performed.",
        "Upstream client/worker process parent budgets are derived from total-minus-recorded-subphases and clamped at zero; an emitted zero is not proof of zero CPU work. Dropped-tick/phase counters are counts and are excluded from latency rows.",
        "RPC fields are an explicit duration allowlist from brpc_perf_trace.h; cntl_deadline_us is an absolute deadline and is excluded. RPC zeros can reflect clock guards or microsecond truncation and do not prove a physically absent phase.",
    ]
    if not sealed:
        limitations.append("Explicit --run inputs bypass sealed-publication discovery; these are provisional inputs, not evidence that the full pipeline passed.")
    for run, path in runs:
        summary = read_json(path)
        traces = summary.get("traces")
        if not isinstance(traces, dict):
            raise ValueError(f"{run}: expected upstream triage traces mapping")
        provenance.append({"run": run, "source": path.name, "sha256": sha256(path), "traces": len(traces)})
        for trace_id, trace in traces.items():
            client_ops = {name: count for name, count in trace.get("flows", {}).items()
                          if name.startswith("DS_") and "CLIENT" in name and numeric(count) and count > 0}
            if len(client_ops) != 1:
                ambiguous[run, "multiple_sdk_operations" if client_ops else "no_sdk_operation"] += 1
                continue
            operation = next(iter(client_ops))
            eligible[run, operation] += 1

            def add(phase, value, unit):
                if not numeric(value) or value < 0:
                    rejected[run, phase] += 1
                    return
                key = (run, operation, phase, unit)
                values[key].append(float(value))
                observed_traces[key].add(trace_id)

            access = trace.get("access_latency_ms_by_role", {}).get("client", {})
            if numeric(access.get("count")) and access["count"] > 0 and "max" in access:
                max_ms = access["max"]
                add("client_access.trace_max", max_ms * 1000 if numeric(max_ms) else max_ms, "trace_max")
            for field, value in trace.get("latency_summary_us", {}).items():
                if field in DROP_COUNTER_FIELDS:
                    if numeric(value) and value > 0:
                        dropped[run, field] += value
                    continue
                add("latencySummary." + field, value, "trace_accumulation")
            for event in trace.get("rpc_calls", []):
                method = event.get("method")
                if not isinstance(method, str) or not method:
                    rejected[run, "rpc_event_missing_method"] += 1
                    continue
                for field, value in event.get("fields_us", {}).items():
                    if field not in RPC_DURATION_FIELDS:
                        continue
                    add("rpc." + method + "." + field, value, "rpc_event")
            for event in trace.get("rpc_stage_windows", []):
                if event.get("operation") != operation or not isinstance(event.get("stage_key"), str):
                    continue
                add("rpc_stage_window." + event["stage_key"], event.get("duration_us"), "rpc_stage_event")
    rows = []
    for (run, operation, phase, unit), samples in sorted(values.items()):
        key = (run, operation, phase, unit)
        rows.append({"run": run, "operation": operation, "phase": phase, "samples": len(samples),
                     "p50_us": percentile(samples, .5), "p99_us": percentile(samples, .99),
                     "coverage": {"observed_traces": len(observed_traces[key]),
                                  "eligible_single_operation_traces": eligible[run, operation],
                                  "sample_unit": unit, "missing_imputed": False,
                                  "value_kind": "upstream_derived_parent_budget" if phase.removeprefix("latencySummary.") in DERIVED_PARENT_FIELDS else "upstream_reported_field"}})
    for (run, reason), count in sorted(ambiguous.items()):
        limitations.append(f"{run}: excluded {count} traces from per-operation attribution: {reason}.")
    measured_runs = {row["run"] for row in rows}
    for run, _ in runs:
        if run not in measured_runs:
            limitations.append(f"{run}: no attributable observed SDK phase rows; no zero-valued SDK latency was generated.")
    for (run, phase), count in sorted(rejected.items()):
        limitations.append(f"{run}: excluded {count} invalid/non-finite/negative observations for {phase}; no clamping.")
    for (run, field), count in sorted(dropped.items()):
        limitations.append(f"{run}: upstream reports accumulated {field}={count}; these diagnostic counts are not microseconds or complete phase coverage.")
    if not rows:
        limitations.append("No attributable observed SDK phases were available; no zero-valued placeholder rows were produced.")
    return {"schema_version": 1, "rows": rows, "limitations": limitations,
            "sources": provenance, "sealed_pipeline": sealed,
            "percentile_method": "linear interpolation, index=(n-1)*q"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--pipeline-root", type=Path)
    choice.add_argument("--run", action="append", metavar="RUN=TRIAGE_JSON")
    parser.add_argument("--allow-validated-stages", action="store_true",
                        help="Explicitly extract validated Run models despite unsealed/failed suite; preserves pipeline_valid=false")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    metadata = {}
    if args.allow_validated_stages:
        if not args.pipeline_root:
            parser.error("--allow-validated-stages requires --pipeline-root")
        runs, metadata = validated_stage_runs(args.pipeline_root)
    elif args.pipeline_root:
        runs = sealed_runs(args.pipeline_root)
        validation = read_json(args.pipeline_root / "pipeline.validation.json")
        publication = contained_file(args.pipeline_root, validation["suite"]["analysis"]).parent
        manifest = read_json(publication / "suite.manifest.json")
        metadata = {"pipeline_valid": True, "suite_status": "valid", "source": "sealed_publication",
                    "publication": str(publication), "analyzer_base": manifest.get("source_head") or manifest.get("source_ref"),
                    "analyzer_tool_head": manifest.get("tool_head"),
                    "analyzer_patch_sha256": manifest.get("analysis_patch_sha256"),
                    "pipeline_validation_sha256": sha256(args.pipeline_root / "pipeline.validation.json")}
    else:
        runs = []
        for item in args.run:
            run, value = item.split("=", 1)
            if not run or any(c in run for c in "/\\:"):
                raise ValueError("Logical Run ID must be a single directory name")
            runs.append((run, Path(value).resolve()))
        if len({run for run, _ in runs}) != len(runs):
            raise ValueError("Duplicate logical Run IDs")
    result = normalize(runs, sealed=bool(args.pipeline_root) and not args.allow_validated_stages)
    result.update(metadata)
    if args.allow_validated_stages:
        result["limitations"].append("Explicit --allow-validated-stages verified all six stage models and checkpoint hashes per Run, but does not bypass, repair, or mark the failed suite/publication valid.")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    print(json.dumps({"output": str(args.output), "rows": len(result["rows"]), "sealed_pipeline": result["sealed_pipeline"]}))


if __name__ == "__main__":
    main()

"""Replay Guest cold readbacks and account for missing Checkpoint traces."""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
from runpy import run_path
import sys

from log_phases import owns, rpc_blocks, time_ns


def audit(scope, runtime):
    raw = (scope / "summary.json").read_bytes()
    summary = json.loads(raw)
    count = summary["pairs_complete"]
    writes = [row for row in summary["snapshot_write"] if row["pair"] <= count]
    assert len(writes) == 2 * count
    checkpoints = defaultdict(list)
    wanted = {"sandbox-checkpoint", "checkpoint-sync-upload", "checkpoint-control-prefetch-inline",
              "checkpoint-control-local-metadata"}
    labels = tuple(f'"name":"{label}"'.encode() for label in wanted)
    trace_digest = sha256()
    with (scope / "spans.jsonl").open("rb") as traces:
        for line in traces:
            trace_digest.update(line)
            if not line.endswith(b"\n"):
                break
            if any(label in line for label in labels):
                row = json.loads(line)
                if row["name"] in wanted:
                    checkpoints[row["trace"]].append(row)
    roots = [(trace, span) for trace, spans in checkpoints.items() for span in spans if span["name"] == "sandbox-checkpoint"]
    result = []
    matched_ids = set()
    for row in writes:
        suffix = {"yuanrong": "yr", "mooncake": "mc"}[row["provider"]]
        profile = f"gion176-{row['pair']:02d}-{suffix}"
        new = json.loads((scope / f"{profile}-written.json").read_bytes())
        verify, = json.loads((scope / f"{profile}-write-verify.json").read_bytes())
        assert row["byte_correct"] and verify["correct"] and verify["cleanup"]
        assert verify["sha256"] == new["sha256"] == summary["file_sha256"]
        assert verify["bytes"] == new["logical_bytes"] == summary["file_bytes"]
        assert verify["complete_ns"] == row["cold_restore_ns"]
        cold_profile = f"gion176-{row['pair']:02d}-verify-{suffix}"
        ready = runtime / "state" / f"{cold_profile}-last-ready.json"
        if not ready.exists():
            ready = runtime / "state" / f"{cold_profile}-ready.json"
        ready_bytes = ready.read_bytes()
        recorded = json.loads(ready_bytes)
        assert sha256(ready_bytes).hexdigest() == row["cold_ready_sha256"]
        assert recorded["name"] == cold_profile and recorded["provider"] == row["provider"]
        assert recorded["cacheWasEmptyBeforeStart"] and recorded["emptyBefore"]["cache"]
        assert recorded["templateCacheFs"] == "xfs"
        block, = rpc_blocks((runtime / "data" / profile / "logs/orchestrator.log").read_text().splitlines(), "Checkpoint")
        assert owns(block, new["source_id"])
        a, b = time_ns(block[0]) - 5_000_000, time_ns(block[-1]) + 5_000_000
        matching = [(trace, span) for trace, span in roots if a <= span["start_ns"] < span["end_ns"] <= b]
        assert len(matching) <= 1, profile
        timings = None
        if matching:
            trace, root = matching[0]
            assert trace not in matched_ids and root["status"] != 2
            matched_ids.add(trace)
            spans = checkpoints[trace]
            assert len({s["name"] for s in spans}) == len(spans)
            assert all(root["start_ns"] <= s["start_ns"] < s["end_ns"] <= root["end_ns"] and s["status"] != 2 for s in spans)
            timings = {s["name"]: s["end_ns"] - s["start_ns"] for s in spans}
            if "checkpoint-control-prefetch-inline" in timings and "checkpoint-control-local-metadata" not in timings:
                assert row["variant"] == "borrowed" and row["fetched_metadata"]["prefetch_blocks"] > 0
        result.append(dict(pair=row["pair"], provider=row["provider"], variant=row["variant"], timings_ns=timings,
                           cold_restore_ns=row["cold_restore_ns"], snapshot_ns=row["snapshot_ns"],
                           prefetch_blocks=row["fetched_metadata"]["prefetch_blocks"]))
    return dict(status=summary["status"], pairs=count, summary_sha256=sha256(raw).hexdigest(),
                trace_sha256=trace_digest.hexdigest(), rows=result)


def complete_report(scope, audit_report):
    assert (scope / "terminal").read_text().strip() == "bench=0 cleanup=0"
    assert (scope / "controller-terminal").read_text().strip().startswith("reduce=")
    summary_raw = (scope / "summary.json").read_bytes()
    assert sha256(summary_raw).hexdigest() == audit_report["summary_sha256"]
    summary = json.loads(summary_raw)
    assert summary["status"] == "PASS" and summary["pairs_complete"] == summary["pairs_planned"] == 16
    assert summary["original_config_preserved"] and summary["original_provider_idle"]
    assert summary["reclaimed_trial_caches"] == 64 and not summary["cache_reclaim_errors"]
    assert summary["objects"] == 24 and summary["verified_raw_bytes"] == 1817165233
    assert summary["file_bytes"] == 4 << 20 and set(summary["cache_medium_by_pair"].values()) == {"xfs"}
    assert summary["pgx_query_exec_mode"] == "cache_statement" and summary["yr_client_fd_prewarm"] == 0
    assert summary["pool_min_idle_conns"] == 2 and summary["catalog_plan"] == "force_generic_plan"
    catalog = json.loads((scope / "catalog-plan-proof.json").read_bytes())
    assert catalog == {"plan_cache_mode": "force_generic_plan", "synchronous_commit": "on"}
    artifact = Path("/home/worktrees/kas-guest-prefetch-build175")
    build_receipt = (artifact / "artifacts.sha256").read_bytes()
    assert sha256(build_receipt).hexdigest() == summary["artifact_receipt_sha256"]
    pins = dict(reversed(line.split()) for line in build_receipt.decode().splitlines())
    builds = {"baseline": "current", "borrowed": "release"}
    assert summary["orchestrator_sha256_by_variant"] == {arm: pins[name + "/orchestrator"] for arm, name in builds.items()}

    sys.path.insert(0, str(scope))
    from summarize import distribution

    compare_core = run_path(str(scope / "compare-core.py"))
    assert summary["kas_by_variant"] == compare_core["REVISIONS"]
    check_timing = compare_core["check_timing"]
    restores = summary["rows"]
    writes = summary["snapshot_write"]
    assert len(restores) == 64 and len(writes) == 32
    comparisons = [
        check_timing([r for r in restores if r["phase"] == "fresh_frontend"],
                     ("start_plus_read_ns",), "fresh_frontend"),
        check_timing([r for r in restores if r["phase"] == "reused_frontend_new_vm"],
                     ("complete_ns",), "reused_frontend_new_vm"),
        check_timing(writes, ("snapshot_ns", "cold_restore_ns"), "snapshot_write"),
    ]
    stages = ["checkpoint-sync-upload", "checkpoint-control-prefetch-inline", "checkpoint-control-local-metadata"]
    captured = {}
    for arm in builds:
        captured[arm] = {}
        for provider in ("yuanrong", "mooncake"):
            rows = [row for row in audit_report["rows"] if row["variant"] == arm and row["provider"] == provider]
            assert len(rows) == 8
            timings = [row["timings_ns"] for row in rows if row["timings_ns"] is not None]
            metrics = {}
            for stage in stages:
                values = [timing[stage] for timing in timings if stage in timing]
                if values:
                    metrics[stage] = distribution(values)
            captured[arm][provider] = dict(checkpoint_roots=len(timings), timings=metrics)
    return dict(status="PASS", pairs=16, summary_sha256=audit_report["summary_sha256"],
                trace_sha256=audit_report["trace_sha256"], source=summary["kas_by_variant"],
                comparisons=comparisons, captured=captured)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scope", type=Path)
    parser.add_argument("runtime", type=Path)
    parser.add_argument("--complete", action="store_true")
    args = parser.parse_args()
    record = audit(args.scope, args.runtime)
    if args.complete:
        record = complete_report(args.scope, record)
    print(json.dumps(record, indent=2, sort_keys=True))

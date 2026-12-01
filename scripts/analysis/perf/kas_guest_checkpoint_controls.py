"""Compare matched Guest requests and quantify time spent before storage upload."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from kas_guest_request_phases import index, latency, snapshot, summarize


PROVIDERS = ("yuanrong", "mooncake")


def partition(write, trace):
    base, _ = snapshot(write, trace)
    resume = trace["resume_phases"]
    controls = trace["control_phases"]
    wait = resume["wait_for_envd_ns"]
    assert 0 <= resume["init_envd_union_ns"] <= wait <= resume["resume_total_ns"]
    preupload = {
        "snapshot_prepare_ns": trace["snapshot_preparation_ns"],
        "resume_before_or_after_wait_ns": resume["resume_total_ns"] - wait,
        "wait_for_envd_ns": wait,
        "prefetch_read_ns": controls["prefetch_ns"],
        "envd_upgrade_ns": controls["envd_upgrade_ns"],
        "local_metadata_ns": controls["local_metadata_ns"] or 0,
    }
    if "inline_metadata_ns" in controls:
        preupload["inline_metadata_ns"] = controls["inline_metadata_ns"] or 0
    stages = {
        "total_ns": base["total_ns"],
        "outside_handler_ns": base["outside_handler_ns"],
        **preupload,
        "preupload_other_ns": base["handler_before_upload_ns"] - sum(preupload.values()),
        "sync_upload_ns": base["upload_ns"],
        "upload_finish_ns": trace["upload_finish_ns"],
        "postupload_other_ns": base["handler_after_upload_ns"] - trace["upload_finish_ns"],
    }
    assert min(stages.values()) >= 0
    assert stages["total_ns"] == sum(value for key, value in stages.items() if key != "total_ns")
    return stages


def potential_metadata_overlap_savings(trace):
    """Estimate time saved by overlapping the rewrite with other artifacts.

    Assumes unchanged measured artifact durations and upload scheduling. This
    is a timing model. The local rewrite and metadata artifact stay ordered.
    """
    artifacts = trace["artifact_intervals_unix_ns"]
    start = trace["upload_interval_unix_ns"][0]
    finishes = {name: end - start for name, (_, end) in artifacts.items()}
    metadata_end = finishes.pop("metadata")
    others_end = max(finishes.values())
    local = trace["control_phases"]["local_metadata_ns"] or 0
    sequential = local + max(others_end, metadata_end)
    overlap = max(others_end, local + metadata_end)
    return sequential - overlap


def cold_readbacks(writes, traces, restore_ready):
    ready = {row["cold_ready_sha256"] for row in writes}
    assert len(ready) == len(writes) and ready.isdisjoint(restore_ready)
    readbacks = {}
    for row in writes:
        key = row["pair"], row["provider"]
        controls = traces[key]["control_phases"]
        inline = controls["inline_metadata_ns"] is not None
        local = controls["local_metadata_ns"] is not None
        fetched = row["fetched_metadata"]
        assert len(fetched["sha256"]) == 64 and len(bytes.fromhex(fetched["sha256"])) == 32
        assert row["cold_restore_ns"] > 0 and fetched["version"] > 1 and fetched["bytes"] > 0
        assert fetched["prefetch_blocks"] >= 0
        path = "local" if local else "no_hint"
        if inline:
            assert row["variant"] == "borrowed"
            path = "fallback" if local else "inline"
            if not local:
                assert fetched["prefetch_blocks"] > 0
        readbacks[key] = {"elapsed_ns": row["cold_restore_ns"], "metadata_path": path, **fetched}
    return readbacks


def report(summary_file, trace_file, completed_prefix):
    summary_raw, trace_raw = summary_file.read_bytes(), trace_file.read_bytes()
    summary, traces = map(json.loads, (summary_raw, trace_raw))
    rows = traces["rows"]
    count = len(rows) // 2
    assert len(rows) == 2 * count and 0 < count <= summary["pairs_complete"]
    cold = "inline_metadata_ns" in rows[0]["control_phases"]
    assert all(("inline_metadata_ns" in row["control_phases"]) == cold for row in rows)
    if not completed_prefix:
        assert count == summary["pairs_complete"] == summary["pairs_planned"] and summary["status"] == "PASS"
        assert summary["reclaimed_trial_caches"] == (4 if cold else 2) * count and not summary["cache_reclaim_errors"]
        assert summary["original_config_preserved"] and summary["original_provider_idle"]
    expected = {(pair, side) for pair in range(1, count + 1) for side in PROVIDERS}
    trace_by_request = index(rows, expected, lambda row: row)
    writes = [row for row in summary["snapshot_write"] if row["pair"] <= count]
    assert len(writes) == len(expected)
    assert all(row["byte_correct"] and row["snapshot_cleanup"] and row["logical_file_bytes"] == summary["file_bytes"]
               for row in writes)
    checked_restores = [row for row in summary["rows"] if row["pair"] <= count]
    assert len(checked_restores) == 4 * count and all(
        row["correct"] and row["cleanup"] and row["bytes"] == summary["file_bytes"]
        and row["sha256"] == summary["file_sha256"] for row in checked_restores
    )
    if cold:
        readbacks = cold_readbacks(writes, trace_by_request, {row["fresh_ready_sha256"] for row in checked_restores})
    stages = index(writes, expected, lambda row: partition(row, trace_by_request[row["pair"], row["provider"]]))
    modes = {pair: summary["variant_by_pair"][str(pair)] for pair in range(1, count + 1)}
    cohorts = {}
    for mode in sorted(set(modes.values())):
        pairs = [pair for pair in modes if modes[pair] == mode]
        cohort = summarize(pairs, stages)
        trial_savings = {
            provider: {pair: potential_metadata_overlap_savings(trace_by_request[pair, provider]) for pair in pairs}
            for provider in PROVIDERS
        }
        cohort["potential_overlap_savings"] = {
            provider: latency(list(savings.values())) for provider, savings in trial_savings.items()
        }
        for row in cohort["paired"]:
            row["potential_overlap_savings_ns"] = {p: trial_savings[p][row["pair"]] for p in PROVIDERS}
            if cold:
                row["cold_readback"] = {p: readbacks[row["pair"], p] for p in PROVIDERS}
        if cold:
            cohort["cold_readback_latency"] = {
                p: latency([readbacks[pair, p]["elapsed_ns"] for pair in pairs]) for p in PROVIDERS
            }
        cohorts[mode] = cohort
    return {
        "pairs": count,
        "status": "PREFIX" if completed_prefix else "PASS",
        "source": summary["kas_by_variant"],
        "summary_sha256": sha256(summary_raw).hexdigest(),
        "upload_phases_sha256": sha256(trace_raw).hexdigest(),
        "cohorts": cohorts,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("summary", type=Path)
    parser.add_argument("upload_phases", type=Path)
    parser.add_argument("--completed-prefix", action="store_true")
    args = parser.parse_args()
    print(json.dumps(report(args.summary, args.upload_phases, args.completed_prefix), indent=2, sort_keys=True))

"""Reconcile Guest SDK timings with nested Checkpoint and upload spans."""

import argparse
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
from statistics import median


PROVIDERS = ("yuanrong", "mooncake")
RESTORE_PHASES = ("fresh_frontend", "reused_frontend_new_vm")


def latency(values):
    return {"p50_ns": median(values), "p95_ns": sorted(values)[ceil(.95 * len(values)) - 1]}


def restore(row):
    fields = ("create_ns", "connect_ns", "file_read_ns")
    assert sum(row[field] for field in fields) == row["complete_ns"]
    if row["phase"] == "fresh_frontend":
        fields = ("frontend_start_ns", *fields)
        total = row["start_plus_read_ns"]
    else:
        total = row["complete_ns"]
    return {"total_ns": total, **{field: row[field] for field in fields}}


def snapshot(row, phase):
    total = row["snapshot_ns"]
    assert total == phase["sdk_total_ns"]
    assert row["order_position"] == phase["order_position"]
    upload_start, upload_end = phase["upload_interval_unix_ns"]
    upload = upload_end - upload_start
    assert upload == phase["sync_upload_ns"]
    handler = phase["checkpoint_handler_ns"]
    after_upload = phase["sync_upload_finish_to_handler_end_ns"]
    outside = total - handler
    before_upload = handler - upload - after_upload
    stages = {
        "outside_handler_ns": outside,
        "handler_before_upload_ns": before_upload,
        "upload_ns": upload,
        "handler_after_upload_ns": after_upload,
    }
    artifacts = phase["artifact_intervals_unix_ns"]
    ends = sorted((end, name, start) for name, (start, end) in artifacts.items())
    assert len(ends) == 6 and all(upload_start <= start < end <= upload_end for end, _, start in ends)
    last_end, last, last_start = ends[-1]
    tail_start = max(last_start, ends[-2][0])
    return {"total_ns": total, **stages}, {
        "artifact": last,
        "artifact_ns": last_end - last_start,
        "until_exclusive_tail_ns": tail_start - upload_start,
        "exclusive_tail_ns": last_end - tail_start,
        "after_all_artifacts_ns": upload_end - last_end,
    }


def index(rows, expected, select):
    indexed = {(row["pair"], row["provider"]): select(row) for row in rows}
    assert len(indexed) == len(rows) and indexed.keys() == expected
    return indexed


def summarize(pair_numbers, indexed):
    fields = tuple(indexed[pair_numbers[0], PROVIDERS[0]])
    paired = []
    for pair in pair_numbers:
        yr, mc = (indexed[pair, provider] for provider in PROVIDERS)
        assert yr.keys() == mc.keys()
        assert all(min(row.values()) >= 0 and row["total_ns"] == sum(
            value for field, value in row.items() if field != "total_ns"
        ) for row in (yr, mc))
        paired.append({"pair": pair, "delta_ns": {field: yr[field] - mc[field] for field in fields},
                       **dict(zip(PROVIDERS, (yr, mc)))})
    return {
        "values": {
            provider: {field: latency([row[provider][field] for row in paired]) for field in fields}
            for provider in PROVIDERS
        },
        "ranks_by_delta": {field: [row["pair"] for row in sorted(
            paired, key=lambda row: row["delta_ns"][field], reverse=True
        )] for field in fields},
        "paired": paired,
    }


def reduce(root, checkpoint_only=False):
    summary_raw = (root / "summary.json").read_bytes()
    trace_raw = (root / ("checkpoint-comparison.json" if checkpoint_only else "upload-phases.json")).read_bytes()
    summary, trace = map(json.loads, (summary_raw, trace_raw))
    assert summary["status"] == "PASS"
    count = summary["pairs_planned"]
    assert count == summary["pairs_complete"] and count > 0
    assert summary["original_config_preserved"] and summary["original_provider_idle"]
    assert summary["reclaimed_trial_caches"] == 2 * count and not summary["cache_reclaim_errors"]
    pairs = list(range(1, count + 1))
    expected = {(pair, provider) for pair in pairs for provider in PROVIDERS}
    assert all(row["correct"] and row["cleanup"] and row["sha256"] == summary["file_sha256"]
               and row["bytes"] == summary["file_bytes"] for row in summary["rows"])
    assert all(row["byte_correct"] and row["snapshot_cleanup"] for row in summary["snapshot_write"])
    assert len(summary["rows"]) == 4 * count
    indexed = {
        phase: index([row for row in summary["rows"] if row["phase"] == phase], expected, restore)
        for phase in RESTORE_PHASES
    }
    if checkpoint_only:
        assert trace["status"] == "PASS" and trace["summary_sha256"] == sha256(summary_raw).hexdigest()
        traced = index(trace["checkpoint_rows"], expected, lambda row: row)
        def read_checkpoint(row):
            phase = traced[row["pair"], row["provider"]]
            assert phase["total_ns"] == row["snapshot_ns"] and phase["order_position"] == row["order_position"]
            return {key: value for key, value in phase.items() if key.endswith("_ns")}
        indexed["snapshot"] = index(summary["snapshot_write"], expected, read_checkpoint)
    else:
        traced = index(trace["rows"], expected, lambda row: row)
        snapshots = index(summary["snapshot_write"], expected,
                          lambda row: snapshot(row, traced[row["pair"], row["provider"]]))
        indexed["snapshot"] = {key: stages for key, (stages, _) in snapshots.items()}
        for key, (stages, tail) in snapshots.items():
            assert stages["upload_ns"] == sum(value for field, value in tail.items()
                                             if field.endswith("_ns") and field != "artifact_ns"), key
    variants = {int(key): variant for key, variant in summary["variant_by_pair"].items()}
    assert set(variants) == set(pairs)
    assert all(row["variant"] == variants[row["pair"]] for row in summary["rows"] + summary["snapshot_write"])
    cohorts = {
        variant: {phase: summarize([pair for pair in pairs if variants[pair] == variant], data)
                  for phase, data in indexed.items()}
        for variant in sorted(set(variants.values()))
    }
    if not checkpoint_only:
        for cohort in cohorts.values():
            for row in cohort["snapshot"]["paired"]:
                row["upload_tail"] = {p: snapshots[row["pair"], p][1] for p in PROVIDERS}
    return {
        "pairs": count,
        "summary_sha256": sha256(summary_raw).hexdigest(),
        "phase_input_sha256": sha256(trace_raw).hexdigest(),
        "cohorts": cohorts,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--checkpoint-only", action="store_true")
    args = parser.parse_args()
    print(json.dumps(reduce(args.run, args.checkpoint_only), indent=2))

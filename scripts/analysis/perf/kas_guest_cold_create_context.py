"""Reconcile the cold restore outlier with its Create logs and range-read spans."""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

from log_phases import grpc_ns, owns, rpc_blocks, stage, stage_ns, time_ns


SIDES = {"yuanrong": "yr", "mooncake": "mc"}
SPANS = ("load-snapshot", "read object into writer", "read", "chunk.fetch", "sandbox-wait-for-start", "envd-init")
MARKERS = tuple(f'"name":"{name}"'.encode() for name in SPANS)


def union(intervals, boundary):
    lower, upper = boundary
    total, end = 0, lower
    for lo, hi in sorted(intervals):
        lo, hi = max(lower, lo), min(upper, hi)
        total += max(0, hi - max(lo, end))
        end = max(end, hi)
    return total


def replay(run, logs, pair):
    raw = (run / "summary.json").read_bytes()
    summary = json.loads(raw)
    candidate = {n: {} for n in range(1, summary["pairs_complete"] + 1)
                 if summary["variant_by_pair"][str(n)] == "borrowed"}
    for row in summary["snapshot_write"]:
        if row["pair"] in candidate:
            candidate[row["pair"]][row["provider"]] = row
    assert candidate and all(set(records) == set(SIDES) for records in candidate.values())
    if pair is None:
        assert summary["status"] == "PASS" and summary["pairs_complete"] == summary["pairs_planned"] == 40
        pair = max(candidate, key=lambda n: candidate[n]["yuanrong"]["cold_restore_ns"] - candidate[n]["mooncake"]["cold_restore_ns"])

    rows, windows, readiness = {}, {}, {}
    for side, suffix in SIDES.items():
        record = candidate[pair][side]
        profile = f"gion190-{pair:02d}-verify-{suffix}"
        logfile = (logs / profile / "logs/orchestrator.log").read_bytes()
        (block,) = rpc_blocks(logfile.decode().splitlines(), "Create")
        (readback,) = json.loads((run / f"gion190-{pair:02d}-{suffix}-write-verify.json").read_bytes())
        assert readback["correct"] and readback["bytes"] == 4 << 20 and readback["sha256"] == summary["file_sha256"]
        assert readback["complete_ns"] == record["cold_restore_ns"] and owns(block, readback["owned_id"])
        md, _ = stage(block, "setMmds (FC API) cost")
        wait, _ = stage(block, "wait envd ready cost")
        windows[side] = (time_ns(block[0]) - 5_000_000, time_ns(block[-1]) + 5_000_000)
        readiness[side] = (time_ns(md), time_ns(wait))
        assert windows[side][0] <= readiness[side][0] < readiness[side][1] <= windows[side][1]
        rows[side] = {
            "create_ns": readback["create_ns"], "complete_ns": readback["complete_ns"],
            "rpc_ns": grpc_ns(block), "ready_after_mmds_ns": readiness[side][1] - readiness[side][0],
            "rootfs_path_ns": stage_ns(block, "get rootfs-provider path cost"),
            "load_snapshot_ns": stage_ns(block, "load snapshot cost"),
            "orchestrator_log_sha256": sha256(logfile).hexdigest(),
        }

    intervals = {side: defaultdict(list) for side in SIDES}
    trace_hash = sha256()
    with (run / "spans.jsonl").open("rb") as tracefile:
        for line in tracefile:
            if not line.endswith(b"\n"):
                assert summary["status"] != "PASS"
                break
            trace_hash.update(line)
            if not any(marker in line for marker in MARKERS):
                continue
            span = json.loads(line)
            if span["name"] not in SPANS or span["status"] == 2:
                continue
            start, end = span["start_ns"], span["end_ns"]
            for side, (lower, upper) in windows.items():
                if lower <= start < end <= upper:
                    intervals[side][span["name"]].append((start, end))
    for side, row in rows.items():
        row["spans"] = {
            name: {"count": len(data), "in_create_ns": union(data, windows[side]),
                   "in_readiness_ns": union(data, readiness[side])}
            for name, data in sorted(intervals[side].items())
        }
        assert "load-snapshot" in row["spans"]
    return {"pair": pair, "variant": "borrowed", "run_status": summary["status"],
            "summary_sha256": sha256(raw).hexdigest(), "trace_sha256": trace_hash.hexdigest(), "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("logs", type=Path)
    parser.add_argument("--pair", type=int)
    args = parser.parse_args()
    print(json.dumps(replay(args.run, args.logs, args.pair), indent=2, sort_keys=True))

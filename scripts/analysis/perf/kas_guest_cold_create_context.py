"""Reconcile cold restores with their Create logs and range-read spans."""

import argparse
from bisect import bisect_right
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
    count = summary["pairs_complete"]
    variants = {n: summary["variant_by_pair"][str(n)] for n in range(1, count + 1)}
    records = [r for r in summary["snapshot_write"] if r["pair"] in variants]
    indexed = {(r["pair"], r["provider"]): r for r in records}
    assert len(records) == len(indexed) == count * len(SIDES)
    assert set(indexed) == {(n, side) for n in variants for side in SIDES}
    assert all(row["variant"] == variants[row["pair"]] for row in records)
    full = pair is None
    if full:
        assert summary["status"] == "PASS" and count == summary["pairs_planned"] == 40
        candidate = [n for n, arm in variants.items() if arm == "borrowed"]
        pair = max(candidate, key=lambda n: indexed[n, "yuanrong"]["cold_restore_ns"]
                   - indexed[n, "mooncake"]["cold_restore_ns"])
    else:
        assert variants[pair] == "borrowed"

    rows, windows, readiness = {}, {}, {}
    for key, record in indexed.items():
        trial, side = key
        if not full and trial != pair:
            continue
        suffix = SIDES[side]
        profile = f"gion190-{trial:02d}-verify-{suffix}"
        logfile = (logs / profile / "logs/orchestrator.log").read_bytes()
        (block,) = rpc_blocks(logfile.decode().splitlines(), "Create")
        (readback,) = json.loads((run / f"gion190-{trial:02d}-{suffix}-write-verify.json").read_bytes())
        assert readback["correct"] and readback["cleanup"]
        assert readback["bytes"] == summary["file_bytes"] == 4 << 20 and readback["sha256"] == summary["file_sha256"]
        assert readback["complete_ns"] == record["cold_restore_ns"] and owns(block, readback["owned_id"])
        duration = grpc_ns(block)
        assert 0 < duration <= readback["create_ns"]
        md, _ = stage(block, "setMmds (FC API) cost")
        wait, _ = stage(block, "wait envd ready cost")
        start, end = time_ns(block[0]), time_ns(block[-1])
        ready_from, ready_until = time_ns(md), time_ns(wait)
        assert start <= ready_from < ready_until <= end
        windows[key] = (start - 5_000_000, end + 5_000_000)
        readiness[key] = (ready_from, ready_until)
        rows[key] = {
            "create_ns": readback["create_ns"], "complete_ns": readback["complete_ns"],
            "rpc_ns": duration, "ready_after_mmds_ns": ready_until - ready_from,
            "rootfs_path_ns": stage_ns(block, "get rootfs-provider path cost"),
            "load_snapshot_ns": stage_ns(block, "load snapshot cost"),
            "orchestrator_log_sha256": sha256(logfile).hexdigest(),
        }

    ordered = sorted((lower, upper, key) for key, (lower, upper) in windows.items())
    assert all(left[1] <= right[0] for left, right in zip(ordered, ordered[1:]))
    starts = [lower for lower, _, _ in ordered]
    intervals = {key: defaultdict(list) for key in rows}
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
            index = bisect_right(starts, start) - 1
            if index >= 0:
                _, upper, key = ordered[index]
                if start < end <= upper:
                    intervals[key][span["name"]].append((start, end))
    for key, row in rows.items():
        row["spans"] = {
            name: {"count": len(data), "in_create_ns": union(data, windows[key]),
                   "in_readiness_ns": union(data, readiness[key])}
            for name, data in sorted(intervals[key].items())
        }
        if not full:
            assert "load-snapshot" in row["spans"]
    result = {"pair": pair, "variant": "borrowed", "run_status": summary["status"],
              "summary_sha256": sha256(raw).hexdigest(), "trace_sha256": trace_hash.hexdigest(),
              "rows": {side: rows[pair, side] for side in SIDES}}
    if full:
        result["cold_creates"] = [
            {"pair": trial, "provider": side, "variant": variants[trial], **row}
            for (trial, side), row in sorted(rows.items())
        ]
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("logs", type=Path)
    parser.add_argument("--pair", type=int)
    args = parser.parse_args()
    print(json.dumps(replay(args.run, args.logs, args.pair), indent=2, sort_keys=True))

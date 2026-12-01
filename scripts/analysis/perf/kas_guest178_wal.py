"""Attribute owned Guest catalog spans to PostgreSQL execution and WAL work."""

from collections import defaultdict
from hashlib import sha256
import argparse
import json
from pathlib import Path
import re
from runpy import run_path
import time


def anchor(sample):
    before, realtime, after = sample
    assert 0 < before <= after and after - before < 100_000
    return realtime - (before + after) // 2, (after - before + 1) // 2


def now():
    before = time.monotonic_ns()
    realtime = time.time_ns()
    return before, realtime, time.monotonic_ns()


def clipped(interval, spans):
    lo, hi = interval
    return [(max(lo, start), min(hi, end)) for start, end in spans if start < hi and lo < end]


def catalog_intervals(raw, offset):
    lines = raw.splitlines()
    ready, ready_ns = lines[0].split()
    assert ready == b"ready"
    events = defaultdict(lambda: defaultdict(list))
    for line in lines[1:]:
        if not line:
            continue
        event, pid, tid, low, high, *flags = line.decode().split()
        assert pid == tid and int(pid) > 1 and int(ready_ns) <= int(low) < int(high)
        if event == "wal_lock":
            assert flags in (["0"], ["1"])
            if flags == ["1"]:
                continue
        elif event == "sync":
            assert flags == ["1", "0", "1"]
            event = "wal_fdatasync"
        else:
            assert not flags and (event == "wal" or event.startswith("sql_"))
        events[int(pid)][event].append((int(low) + offset, int(high) + offset))
    for by_event in events.values():
        for name in ("wal_lock", "wal_fdatasync"):
            assert all(any(a <= lo < hi <= b for a, b in by_event["wal"]) for lo, hi in by_event[name])
    return int(ready_ns) + offset, events


def phases(interval, pid, events, occupied):
    own = events[pid]
    own_wait = clipped(interval, own["wal_lock"])
    peer_sync = [w for other, stages in events.items() if other != pid for w in stages["wal_fdatasync"]]
    return {"wall_ns": interval[1] - interval[0],
            "peer_fdatasync_during_wait_ns": occupied([w for lock in own_wait for w in clipped(lock, peer_sync)]),
            **{key + "_ns": occupied(clipped(interval, values)) for key, values in sorted(own.items())}}


def report(run, observed, complete):
    if complete:
        assert (run / "terminal").read_text().strip() == "bench=0 cleanup=0"
        assert (observed / "terminal").read_text().strip() == "controller=0 probe=0"
    assert not re.search(r"\b(?:lost|dropped)\b", (observed / "errors.log").read_text(), re.I)
    before, t0 = anchor(map(int, (observed / "clock-before").read_text().split()))
    after_file = observed / "clock-after"
    after, t1 = anchor(map(int, after_file.read_text().split()) if after_file.exists() else now())
    offset = (before + after) // 2
    uncertainty = max(abs(before-offset)+t0, abs(after-offset)+t1)
    assert uncertainty <= 1_000_000
    raw_probe = (observed / "events.log").read_bytes()
    if not raw_probe.endswith(b"\n"):
        assert not complete
        raw_probe = raw_probe.rsplit(b"\n", 1)[0] + b"\n"
    ready, events = catalog_intervals(raw_probe, offset)
    assert any(stages["wal_fdatasync"] for stages in events.values())

    summary_raw = (run / "summary.json").read_bytes()
    summary = json.loads(summary_raw)
    count = summary["pairs_complete"]
    if complete:
        assert summary["status"] == "PASS" and count == summary["pairs_planned"] == 16
    receipts = {pair: json.loads((run / f"gion178-{pair:02d}-yr-trace-received.json").read_bytes())
                for pair in range(1, count + 1)}
    assert all(r["status"] == "PASS" for r in receipts.values())
    ids = {r["trace"]: pair for pair, r in receipts.items()}
    assert len(ids) == count
    pattern = re.compile(rb'"trace":"(' + b"|".join(x.encode() for x in sorted(ids)) + rb')"')
    spans = defaultdict(dict)
    digest = sha256()
    with (run / "spans.jsonl").open("rb") as stream:
        for line in stream:
            digest.update(line)
            if not line.endswith(b"\n"):
                assert not complete
                break
            if pattern.search(line):
                s = json.loads(line)
                group = spans[ids[s["trace"]]]
                assert s["span"] not in group
                group[s["span"]] = s

    helper = run_path(str(run / "reduce_storage.py"))
    window, descendants, occupied = (helper[key] for key in ("window", "descendants", "occupied"))
    rows, earlier = [], []
    pattern = re.compile(r"kas-catalog-(intent|publish)-pg-(\d+)\Z")
    for pair, spans_by_id in sorted(spans.items()):
        upload, = (s for s in spans_by_id.values() if s["name"] == "checkpoint-sync-upload")
        u0, u1 = window(upload)
        if u0 < ready + uncertainty:
            earlier.append(pair)
            continue
        artifacts = {s["span"]: s["name"].removeprefix("checkpoint-upload-") for s in spans_by_id.values()
                     if s["name"].startswith("checkpoint-upload-") and s["name"] != "checkpoint-upload-mode-v3"}
        assert len(artifacts) == 6
        by_artifact = defaultdict(dict)
        for name, span in descendants(spans_by_id, artifacts, upload["span"]):
            if match := pattern.fullmatch(span["name"]):
                call, pid = match.group(1), int(match.group(2))
                assert call not in by_artifact[name] and span["status"] != 2
                assert u0 <= span["start_ns"] < span["end_ns"] <= u1
                by_artifact[name][call] = phases(window(span), pid, events, occupied)
        assert all(set(by_artifact[body]) == {"intent", "publish"} for body in ("memfile-body", "rootfs-body"))
        last = artifacts[max(artifacts, key=lambda a: spans_by_id[a]["end_ns"])]
        rows.append(dict(pair=pair, variant=summary["variant_by_pair"][str(pair)], sync_upload_ns=u1-u0,
                         last_artifact=last, catalog=by_artifact))
    assert len(rows) + len(earlier) == count
    return dict(status="PASS" if complete else "PREFIX", summary_sha256=sha256(summary_raw).hexdigest(),
                trace_sha256=digest.hexdigest(), probe_sha256=sha256(raw_probe).hexdigest(),
                clock_uncertainty_ns=uncertainty, before_probe=earlier, rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("observed", type=Path)
    parser.add_argument("--complete", action="store_true")
    args = parser.parse_args()
    print(json.dumps(report(args.run, args.observed, args.complete), indent=2, sort_keys=True))

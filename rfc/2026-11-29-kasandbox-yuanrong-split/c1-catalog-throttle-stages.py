"""Align catalog runqueue throttling with verified benchmark stages."""

import argparse
from collections import defaultdict
from math import ceil
import hashlib
import json
from pathlib import Path


def load(path):
    return json.loads(path.read_bytes())


def intervals(spans):
    merged = []
    for start, end in sorted(spans):
        assert start < end
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def intersection(left, right):
    return [(max(a, c), min(b, d)) for a, b in left for c, d in right if max(a, c) < min(b, d)]


def length(spans):
    return sum(end - start for start, end in spans)


def read_trace(trial, start, end):
    lines = (trial / "throttle.raw").read_text().strip().splitlines()
    assert not (trial / "throttle.stderr").read_text().strip()
    assert lines[0].split()[0] == "ready" and lines[-1].split()[0] == "end"
    first, last = int(lines[0].split()[1]), int(lines[-1].split()[1])
    assert first <= start < end <= last
    events = defaultdict(list)
    for line in lines[1:-1]:
        kind, probe, tick, queue = line.split()
        assert kind == "event" and probe in ("kprobe:throttle_cfs_rq", "kprobe:unthrottle_cfs_rq")
        events[queue].append((int(tick), probe == "kprobe:throttle_cfs_rq"))
    paired, edge = [], 0
    for activity in events.values():
        throttled = None
        for tick, begin in sorted(activity):
            assert first <= tick <= last
            if begin:
                assert throttled is None, "duplicate throttle entry"
                throttled = tick
            elif throttled is None:
                edge += 1
            else:
                assert throttled < tick
                low, high = max(throttled, start), min(tick, end)
                if low < high:
                    paired.append((low, high))
                throttled = None
        edge += throttled is not None
    return paired, edge, sum(len(x) for x in events.values())


def reduce(root):
    assert (root / "bench/terminal").read_text().strip() == "verify=0"
    trial = root / "perf307-1"
    receipt = load(trial / "window.json")["measurements"][0]
    raw = (trial / "samples-4096/samples.jsonl").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == receipt["sample_sha256"]
    assert receipt["samples"] == 576 and receipt["catalog_cpu_period_usec"] == 100000
    assert receipt["source"] == "4e76a6e1f5e5aa2193704af7dbca9d80beea95b9"
    clock = load(trial / "clock.json")
    left, right = clock["before"], clock["after"]
    offsets = [epoch - (start + end) // 2 for start, epoch, end in (left, right)]
    offset = sum(offsets) // 2
    uncertainty = max(abs(t - offset) + (end-start+1)//2 for t,(start,_,end) in zip(offsets,(left,right)))
    assert uncertainty < 500_000
    paired, edge, events = read_trace(trial, left[2], right[0])
    assert events > 0 and len(paired) > 0 and edge == 0
    mapped = [(start + offset, end + offset) for start, end in paired]
    observed = intervals(mapped)
    stages = defaultdict(list)
    requests = defaultdict(list)
    count = 0
    lo, hi = left[2] + offset, right[0] + offset
    for line in raw.splitlines():
        row = json.loads(line)
        if row["event"] == "sample":
            count += 1
            assert row["ok"] and row["logical_bytes"] == 4 << 20
        backend, kind = row.get("backend"), row["event"]
        if backend not in ("yr","mc"):
            continue
        if kind == "group_startup":
            phase = "startup"
            a, b = row["start_epoch_ns"], row["end_epoch_ns"]
        elif kind == "sample":
            phase = row["reader_phase"]
            a, b = row["operation_start_unix_ns"], row["operation_end_unix_ns"]
            requests[backend, phase, row["global_concurrency"]].append((a,b))
        elif kind == "wave":
            phase = "validate"
            a, b = row["validation_start_epoch_ns"], row["validation_end_epoch_ns"]
        else:
            continue
        assert lo <= a < b <= hi
        stages[backend, phase].append((a,b))
    assert count == receipt["samples"] and len(stages) == 8
    phase_stats = {}
    for (backend, phase), spans in sorted(stages.items()):
        checked = intervals(spans)
        overlap = intersection(observed, checked)
        phase_stats[f"{backend}_{phase}"] = {
            "phase_wall_ms": round(length(checked) / 1e6, 3),
            "throttle_overlap_ms": round(length(overlap) / 1e6, 3),
            "overlap_windows": sum(bool(intersection(observed, [span])) for span in checked),
        }
    request_stats = {}
    for (backend, phase, c), spans in sorted(requests.items()):
        request_stats[f"{backend}_{phase}_c{c}"] = {
            "calls": len(spans),
            "p95_ms": round(sorted(end-start for start,end in spans)[ceil(.95*len(spans))-1]/1e6,3),
            "calls_overlapping_throttle": sum(bool(intersection(observed,[span])) for span in spans),
        }
    resources = load(trial / "resources.json")
    stats = []
    for side in ("before","after"):
        stats.append(dict((k,int(v)) for k,v in map(str.split,resources[side]["groups"]["CATALOG"].splitlines())))
    return {
        "samples": count, "clock_uncertainty_ns": uncertainty, "trace_events": events,
        "matched_runqueue_intervals": len(paired), "summed_runqueue_throttle_ms": round(length(mapped)/1e6,3),
        "total_any_runqueue_throttle_ms": round(length(observed)/1e6,3),
        "catalog_counter_deltas": {k: stats[1][k] - stats[0][k] for k in ("nr_throttled","throttled_usec")},
        "stages": phase_stats, "requests": request_stats,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(reduce(args.run_directory.resolve()), indent=2))

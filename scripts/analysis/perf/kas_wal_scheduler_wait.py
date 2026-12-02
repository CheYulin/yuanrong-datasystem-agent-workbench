"""Split PostgreSQL WAL sync wait by Linux scheduler state for a verified Put trace."""

import argparse
from collections import defaultdict
from contextlib import redirect_stdout
from io import StringIO
import json
from math import ceil
from pathlib import Path
import runpy
from statistics import median


def intersection(left, right):
    for first_start, first_end in left:
        for second_start, second_end in right:
            start, end = max(first_start, second_start), min(first_end, second_end)
            if start < end:
                yield start, end


def scheduler_events(path, offset, backend_ids):
    by_pid = defaultdict(lambda: defaultdict(list))
    with path.open() as events:
        for line in events:
            if not line.startswith("stage_offcpu "):
                continue
            _, pid, tid, start, end, state = line.split()
            pid, tid, start, end, state = map(int, (pid, tid, start, end, state))
            if pid not in backend_ids:
                continue
            assert pid == tid and state in (0, 1, 2, 256)
            # Observed sched_switch states on this kernel. 256 is preempted and runnable.
            label = {0: "runnable", 1: "interruptible", 2: "uninterruptible", 256: "runnable"}[state]
            by_pid[pid][label].append((start + offset, end + offset))
    return by_pid


def compare_call(query, syncs, states, overlap):
    matched = tuple(intersection((query,), syncs))
    result = {"wal_fdatasync_ns": overlap(query, matched)}
    for name in ("uninterruptible", "interruptible", "runnable"):
        result[f"wal_{name}_ns"] = overlap(query, tuple(intersection(matched, states[name])))
    result["wal_other_or_oncpu_ns"] = result["wal_fdatasync_ns"] - sum(
        result[f"wal_{name}_ns"] for name in ("uninterruptible", "interruptible", "runnable"))
    assert result["wal_other_or_oncpu_ns"] >= 0
    return result


def run(root):
    assert (root / "terminal").read_text().strip() == "verify=0"
    output = StringIO()
    with redirect_stdout(output):
        verified = runpy.run_path(str(root / "reduce.py"))
    assert output.getvalue() == (root / "summary.json").read_text()
    traces, within, overlap = (verified[key] for key in ("traces", "within", "overlap"))
    backend_ids = {pid for trace in traces.values() for name in ("pgx.batch", "pgx.query")
                   for _, _, pid in trace[name]}
    log = root / "trial/wal-events.log"
    sched = scheduler_events(log, verified["offset"], backend_ids)

    phases = defaultdict(list)
    with (root / "trial/samples/samples.jsonl").open() as records:
        for line in records:
            sample = json.loads(line)
            if sample["event"] != "sample" or sample["backend"] != "yr":
                continue
            trace = traces[sample["diagnostic_sdk_pid"], sample["diagnostic_request_sequence"]]
            queries = trace["pgx.batch"] + trace["pgx.query"]
            admissions = trace["overlap.admission"]
            publications = trace["publish"]
            for label, spans in (("admission", admissions), ("publication", publications)):
                (start, end, _), = spans
                (a, b, pid), = [query for query in queries if start <= query[0] < query[1] <= end]
                result = compare_call((a, b), within[pid], sched[pid], overlap)
                phases[sample["reader_phase"], label].append({
                    "trial": sample["trial"], "operation_ns": sample["operation_ns"],
                    "sql_ns": b-a, **result})
    rows = []
    for (phase, stage), samples in sorted(phases.items()):
        assert len(samples) == 48 and len({r["trial"] for r in samples}) == len(samples)
        statistics = {}
        for key in samples[0].keys() - {"trial"}:
            values = sorted(row[key]/1e6 for row in samples)
            statistics[key.removesuffix("_ns")] = {
                "p50": median(values), "p95": values[ceil(.95 * len(values))-1], "max": values[-1]}
        rows.append({"phase": phase, "stage": stage, "milliseconds": dict(sorted(statistics.items())),
                     "slowest_operation": max(samples, key=lambda row: row["operation_ns"])})
    return {"status": "PASS", "diagnostic_only": True, "result_source": verified["receipt"]["source"],
            "matched_requests": 96, "state_semantics": "uninterruptible within fdatasync, not device attribution",
            "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("proof", type=Path)
    print(json.dumps(run(parser.parse_args().proof), indent=2))

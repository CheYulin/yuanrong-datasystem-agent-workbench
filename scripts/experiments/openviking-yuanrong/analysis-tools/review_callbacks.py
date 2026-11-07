#!/usr/bin/env python3
"""Independent callback/cohort overlap review; reads completed artifacts only."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

PHASES = ("lock_wait_us", "owner_get_us", "state_get_us", "decode_us", "encode_us", "state_set_us", "host_copy_us", "provider_other_us")


def jsonl(path):
    with path.open() as stream:
        return [json.loads(line) for line in stream if line.strip()]


def overlap(intervals, start, end):
    events = defaultdict(int)
    for begin, finish in intervals:
        if start <= begin < finish <= end:
            events[begin] += 1
            events[finish] -= 1
    active, peak, area, busy, multiple, last = 0, 0, 0, 0, 0, start
    for instant in sorted(events):
        elapsed = instant - last
        area += elapsed * active
        busy += elapsed if active else 0
        multiple += elapsed if active > 1 else 0
        active += events[instant]
        peak = max(peak, active)
        last = instant
    return {"peak": peak, "mean_over_envelope": area / (end - start),
            "busy_share_of_envelope": busy / (end - start),
            "overlap_share_of_envelope": multiple / (end - start),
            "mean_when_busy": area / busy if busy else None}


def parse_stat(text):
    return dict(line.split() for line in text.splitlines() if len(line.split()) == 2)


def resource_cohort(samples, begin, finish):
    selected = [row for row in samples if begin <= row["monotonic_ns"] <= finish]
    units = sorted({unit for row in selected for unit in row.get("units", {})})
    result = []
    for unit in units:
        observed = [(row["monotonic_ns"], row["units"][unit]) for row in selected if unit in row.get("units", {})]
        records = [(t, v, parse_stat(v.get("cgroup_files", {}).get("cpu.stat", ""))) for t, v in observed]
        valid = [(t, v, s) for t, v, s in records if "usage_usec" in s]
        memory = [int(v["cgroup_files"]["memory.current"]) for _, v in observed if "memory.current" in v.get("cgroup_files", {})]
        row = {"unit": unit, "samples_inside_cohort": len(observed),
               "memory_current_min_bytes": min(memory) if memory else None,
               "memory_current_max_bytes": max(memory) if memory else None,
               "cpu_average_cores": None, "cpu_coverage_seconds": None}
        if len(valid) >= 2:
            first, last = valid[0], valid[-1]
            elapsed = (last[0] - first[0]) / 1e9
            row["cpu_coverage_seconds"] = elapsed
            row["cpu_average_cores"] = (int(last[2]["usage_usec"]) - int(first[2]["usage_usec"])) / 1e6 / elapsed
            for field in ("nr_periods", "nr_throttled", "throttled_usec"):
                if field in first[2] and field in last[2]:
                    row[field + "_delta"] = int(last[2][field]) - int(first[2][field])
        result.append(row)
    return result


def analyze(root):
    work = root / "workload"
    operations_path = work / "operations.jsonl"
    callback_path = work / "provider-callbacks.jsonl"
    telemetry_path = root / "monitor/cgroup-host.jsonl"
    operations = jsonl(operations_path)
    callbacks = jsonl(callback_path) if callback_path.exists() else []
    telemetry = jsonl(telemetry_path) if telemetry_path.exists() else []
    groups = defaultdict(list)
    for row in operations:
        groups[row["phase"], row["concurrency"]].append(row)
    result, assigned = [], set()
    for (phase, concurrency), apps in groups.items():
        app_intervals = [(row["start_monotonic_ns"], row["start_monotonic_ns"] + row["duration_ns"]) for row in apps]
        begin = min(a for a, _ in app_intervals)
        finish = max(b for _, b in app_intervals)
        observed = []
        for index, row in enumerate(callbacks):
            if begin <= row["start_monotonic_ns"] < row["end_monotonic_ns"] <= finish:
                assigned.add(index)
                observed.append(row)
        by_operation = defaultdict(list)
        for row in observed:
            by_operation[row["operation"]].append(row)
        callback_rows = []
        for operation, members in sorted(by_operation.items()):
            sums = {field: sum(row[field] for row in members if field in row) for field in PHASES}
            counts = {field: sum(field in row for row in members) for field in PHASES}
            duration = sum(row["duration_us"] for row in members)
            callback_rows.append({"operation": operation, "callbacks": len(members),
                                  "status_counts": dict(Counter(str(row["status"]) for row in members)),
                                  "mean_duration_us": duration / len(members),
                                  "phase_means_us": {field: sums[field] / counts[field] if counts[field] else None for field in PHASES},
                                  "phase_observations": counts,
                                  "sdk_api_calls_from_positive_timed_scopes": {
                                      "Get_owner": sum(row.get("owner_get_us", 0) > 0 for row in members),
                                      "Get_state": sum(row.get("state_get_us", 0) > 0 for row in members),
                                      "Set_state": sum(row.get("state_set_us", 0) > 0 for row in members)},
                                  "phase_share_of_summed_callback_duration": {field: sums[field] / duration if counts[field] and duration else None for field in PHASES},
                                  "max_state_read_bytes": max((row.get("state_read_bytes", 0) for row in members), default=None),
                                  "max_state_write_bytes": max((row.get("state_write_bytes", 0) for row in members), default=None)})
        callback_intervals = [(row["start_monotonic_ns"], row["end_monotonic_ns"]) for row in observed]
        result.append({"phase": phase, "concurrency_setting": concurrency, "application_calls": len(apps),
                       "application_status_counts": dict(Counter(row["status"] for row in apps)),
                       "application_operation_counts": dict(Counter(row["operation"] for row in apps)),
                       "envelope_seconds": (finish - begin) / 1e9,
                       "application_overlap": overlap(app_intervals, begin, finish),
                       "callback_overlap": overlap(callback_intervals, begin, finish),
                       "callbacks": callback_rows,
                       "resources": resource_cohort(telemetry, begin, finish)})
    paths = [p for p in (operations_path, callback_path, telemetry_path) if p.exists()]
    return {"run": root.name, "cohorts": result, "callbacks_total": len(callbacks),
            "callbacks_fully_in_cohort": len(assigned), "callbacks_outside_or_straddling_cohorts": len(callbacks) - len(assigned),
            "sources": [{"name": str(p.relative_to(root)), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in paths],
            "limitations": [
                "Application call intervals end at start+duration_ns; operations.end_monotonic_ns also includes validation and is deliberately excluded.",
                "Callback grouping uses full containment in a cohort envelope on the same host's monotonic clock; no callback-to-application request identity is inferred. Background callbacks can fall inside a cohort.",
                "Provider phase means describe this experimental single-record/serialized plugin. owner_get/state_get/state_set are SDK API wall durations, not pure remote service or transport times.",
                "SDK API call counts are source-backed counts of positive OwnerRead/StateRead/StateWrite timer scopes, one Get/Get/Set respectively; these are not backend RPC counts, omit create/close and untimed HealthCheck, and remain distinct from parser access-event counts. Successful hget unconditionally executes exactly two SDK Get calls.",
                "lock_wait_us spans callback entry bookkeeping plus mutex acquisition, not a pure kernel-lock wait counter; c1 provides a small entry baseline.",
                "Provider audit flush happens after duration_us; the full callback cost seen by the caller can exceed audited duration. Audit phase shares are not application latency shares.",
                "Overlap is measured interval concurrency, not proof of simultaneous CPU execution; quota is not dedicated-core exclusivity.",
                "Cgroup CPU deltas use only samples fully inside a cohort; missing or too-short coverage remains null. Memory min/max are sampled current values, not per-cohort peaks.",
                "One replicate is provisional; callback observations are not independent application samples. Use final repeat distribution and strict mutation findings separately.",
            ]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run-root", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    result = analyze(a.run_root)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open("x") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    print(json.dumps({"run": result["run"], "cohorts": len(result["cohorts"]), "callbacks": result["callbacks_total"]}))


if __name__ == "__main__":
    main()

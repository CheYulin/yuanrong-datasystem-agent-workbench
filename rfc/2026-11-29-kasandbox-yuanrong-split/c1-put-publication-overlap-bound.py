"""Bound the time saved by overlapping catalog publication SQL with SDK acknowledgements."""

import argparse
from collections import defaultdict
from contextlib import redirect_stdout
from io import StringIO
import json
from math import ceil
from pathlib import Path
from random import Random
import runpy
from statistics import median


def quantile(values, q):
    return sorted(values)[ceil(len(values) * q) - 1]


def phase_report(phase, evidence):
    groups = defaultdict(list)
    observations = []
    for row in sorted(evidence["groups"]["yr", phase], key=lambda item: item["trial"]):
        trial = row["trial"]
        yr, mc = (evidence["paired"][trial, phase, backend] for backend in ("yr", "mc"))
        key = yr["diagnostic_sdk_pid"], yr["diagnostic_request_sequence"]
        trace = evidence["traces"][key]
        (gate, _, _), = trace["overlap.release_gate"]
        (_, payload_done, _), = trace["overlap.payload_publish"]
        (_, manifest_done, _), = trace["native.manifest_put"]
        (publish_start, _, _), = trace["publish"]
        ready = max(payload_done, manifest_done)
        assert gate < ready <= publish_start
        # Allow parsing, planning, execution and their protocol time to run early.
        # Retain commit, its WAL sync and both backend acknowledgements.
        shiftable = row["publish_sql_ns"] - row["publish_commit_ns"]
        assert 0 <= row["publish_fdatasync_ns"] <= row["publish_commit_ns"]
        assert shiftable >= 0
        saved = min(shiftable, ready - gate)
        before = yr["operation_ns"]
        assert 0 <= saved < before
        yr_first = yr["operation_start_unix_ns"] < mc["operation_start_unix_ns"]
        groups[yr["endpoint_id"], yr_first].append(trial)
        assert len(observations) == trial
        observations.append((before, mc["operation_ns"], before - saved, shiftable, saved))

    assert len(observations) == 48 and sorted(map(len, groups.values())) == [6] * 8
    baseline, mooncake, modeled, shiftable, saved = map(list, zip(*observations))
    rng = Random(336)
    gaps = []
    for _ in range(5000):
        sample = [trial for stratum in sorted(groups)
                  for trial in rng.choices(groups[stratum], k=len(groups[stratum]))]
        gaps.append(quantile([modeled[trial] for trial in sample], .95)
                    - quantile([mooncake[trial] for trial in sample], .95))
    scale = 1e6
    return {
        "samples_per_backend": len(observations),
        "observed_p95_ms": quantile(baseline, .95) / scale,
        "same_window_mooncake_p95_ms": quantile(mooncake, .95) / scale,
        "modeled_p95_ms": quantile(modeled, .95) / scale,
        "modeled_gap_p95_ci_ms": [quantile(gaps, q) / scale for q in (.025, .975)],
        "shiftable_sql_p50_ms": median(shiftable) / scale,
        "shiftable_sql_p95_ms": quantile(shiftable, .95) / scale,
        "modeled_save_p50_ms": median(saved) / scale,
        "modeled_save_p95_ms": quantile(saved, .95) / scale,
    }


def replay(trace_dir):
    output = StringIO()
    with redirect_stdout(output):
        evidence = runpy.run_path(str(trace_dir / "reduce.py"))
    assert output.getvalue() == (trace_dir / "summary.json").read_text()
    assert evidence["out"]["status"] == "PASS" and evidence["out"]["verified_samples"] == 192
    return {
        "scope": "diagnostic model, no extra PostgreSQL round trip assumed",
        "status": "PASS",
        "phases": {phase: phase_report(phase, evidence)
                   for phase in ("first_wave", "reused_context")},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace_dir", type=Path)
    args = parser.parse_args()
    print(json.dumps(replay(args.trace_dir.resolve()), indent=2))

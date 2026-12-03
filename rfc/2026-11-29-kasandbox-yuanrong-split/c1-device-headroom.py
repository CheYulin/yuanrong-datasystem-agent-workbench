"""Estimate C1 Put p95 sensitivity to verified WAL-device service time."""

import argparse
from collections import defaultdict
from contextlib import redirect_stdout
from io import StringIO
import json
from math import ceil
from pathlib import Path
from random import Random
import runpy


PHASES = ("first_wave", "reused_context")


def rank(values, quantile):
    return sorted(values)[ceil(len(values) * quantile) - 1]


def model(root):
    rendered = StringIO()
    with redirect_stdout(rendered):
        device = runpy.run_path(str(root / "reduce-device.py"))
    if rendered.getvalue() != (root / "device-summary.json").read_text():
        raise ValueError("device joins do not match the sealed result")
    pg = device["pg"]
    report = json.loads(rendered.getvalue())
    assert report["status"] == "PASS" and pg["out"]["verified_samples"] == 192
    assert report["sync_calls"] == report["with_device_match"] == report["with_queue_match"] == 192
    assert len(report["observations"]) == 192
    physical = {}
    requests = defaultdict(int)
    for row in report["observations"]:
        key = (row["phase"], row["trial"], row["stage"])
        assert key not in physical and 0 < row["device_service_union_ns"] <= row["sync_ns"]
        physical[key] = row["device_service_union_ns"]
        requests[row["completed_wal_requests"]] += 1

    phases = {}
    for phase in PHASES:
        groups = defaultdict(list)
        samples = []
        for trial in range(48):
            yr, mc = (pg["paired"][trial, phase, side] for side in ("yr", "mc"))
            trace = pg["traces"][yr["diagnostic_sdk_pid"], yr["diagnostic_request_sequence"]]
            (_, admitted, _), = trace["overlap.admission"]
            ready = max((end for _, end, _ in trace["overlap.prepare"]), default=admitted)
            groups[yr["endpoint_id"], yr["operation_start_unix_ns"] < mc["operation_start_unix_ns"]].append(trial)
            samples.append((yr["operation_ns"], mc["operation_ns"], admitted, ready))
        assert sorted(map(len, groups.values())) == [6] * 8
        rng = Random(285)
        draws = [[i for group in groups.values() for i in rng.choices(group, k=len(group))]
                 for _ in range(5000)]
        mc_values = [m for _, m, _, _ in samples]
        mc_draws = [rank([mc_values[i] for i in draw], .95) for draw in draws]

        scenarios = []
        for saved in (0, .25, .5, .75, 1):
            values = []
            for trial, (yr, _, admitted, ready) in enumerate(samples):
                shortened = admitted - round(saved * physical[phase, trial, "admission"])
                exposed = max(admitted, ready) - max(shortened, ready)
                values.append(yr - exposed - round(saved * physical[phase, trial, "publication"]))
            assert min(values) > 0
            delta = [rank([values[i] for i in draw], .95) - peer for draw, peer in zip(draws, mc_draws)]
            scenarios.append({"device_service_reduction": saved,
                              "yuanrong_p95_ms": round(rank(values, .95) / 1e6, 3),
                              "paired_p95_delta_ci_ms": [round(rank(delta, q) / 1e6, 3) for q in (.025, .975)]})
        phases[phase] = {"mooncake_p95_ms": round(rank(mc_values, .95) / 1e6, 3), "scenarios": scenarios}
    return {"verified_samples": 192, "completed_wal_requests_per_sync": dict(sorted(requests.items())),
            "phases": phases}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace_directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(model(args.trace_directory.resolve()), indent=2))

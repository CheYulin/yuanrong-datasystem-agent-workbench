"""Model C1 Put latency with one measured stage shortened, on trace 283."""

import argparse
from contextlib import redirect_stdout
from io import StringIO
import json
from math import ceil
from pathlib import Path
from random import Random
import runpy
from statistics import median


def p95(values):
    return sorted(values)[ceil(0.95 * len(values)) - 1]


def compare(yr, mc, strata):
    if len(yr) != len(mc):
        raise ValueError("stage model lost a paired request")
    rng = Random(283)
    differences = []
    for _ in range(5000):
        ids = [rng.choice(stratum) for stratum in strata for _ in stratum]
        differences.append(p95([yr[i] for i in ids]) - p95([mc[i] for i in ids]))
    differences.sort()
    return {
        "p50_ms": round(median(yr) / 1e6, 3),
        "p95_ms": round(p95(yr) / 1e6, 3),
        "p95_delta_ci_ms": [round(differences[i] / 1e6, 3) for i in (125, 4874)],
        "faster_pairs": sum(a < b for a, b in zip(yr, mc)),
    }


def phases(root):
    original = StringIO()
    with redirect_stdout(original):
        data = runpy.run_path(str(root / "reduce.py"))
    if original.getvalue() != (root / "summary.json").read_text():
        raise ValueError("trace reducer output does not match the recorded summary")
    groups, pairs, traces = (data[key] for key in ("groups", "paired", "traces"))
    overlap = data["overlap"]
    result = {}
    for phase in ("first_wave", "reused_context"):
        rows = sorted(groups["yr", phase], key=lambda row: row["trial"])
        yr = [row["operation_ns"] for row in rows]
        mc = [pairs[row["trial"], phase, "mc"]["operation_ns"] for row in rows]
        strata = {}
        exposed_prepare = []
        models = {"observed": yr, "instant_prepare": [], "instant_sdk": [],
                  "instant_publication_wal": [], "instant_exposed_wal": []}
        for index, row in enumerate(rows):
            trial = row["trial"]
            sample = pairs[trial, phase, "yr"]
            peer = pairs[trial, phase, "mc"]
            begin, end = (sample[key] for key in ("operation_start_unix_ns", "operation_end_unix_ns"))
            strata.setdefault((sample["endpoint_id"], begin < peer["operation_start_unix_ns"]), []).append(index)
            stages = traces[sample["diagnostic_sdk_pid"], sample["diagnostic_request_sequence"]]
            (_, admitted, _), = stages["overlap.admission"]
            ready = max((stop for _, stop, _ in stages["overlap.prepare"]), default=admitted)
            visible = max(0, ready - admitted)
            exposed_prepare.append(visible)
            # Manifest publication can overlap buffer preparation. Count the interval once.
            spans = [(admitted, ready)] if visible else []
            spans.extend((start, stop) for name in ("overlap.payload_publish", "overlap.fallback",
                                                   "native.manifest_put") for start, stop, _ in stages[name])
            total = row["operation_ns"]
            models["instant_prepare"].append(total - visible)
            models["instant_sdk"].append(total - overlap((begin, end), spans))
            models["instant_publication_wal"].append(total - row["publish_fdatasync_ns"])
            models["instant_exposed_wal"].append(row["operation_minus_wal_exposed_model_ns"])
        if sorted(map(len, strata.values())) != [6] * 8 or any(min(values) <= 0 for values in models.values()):
            raise ValueError("unexpected endpoint balance or duration")
        result[phase] = {
            "mooncake_p95_ms": round(p95(mc) / 1e6, 3),
            "prepare_exposed_requests": sum(x > 0 for x in exposed_prepare),
            "prepare_exposed_p95_ms": round(p95(exposed_prepare) / 1e6, 3),
            "scenarios": {name: compare(values, mc, strata.values()) for name, values in models.items()},
        }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace_directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(phases(args.trace_directory.resolve()), indent=2))

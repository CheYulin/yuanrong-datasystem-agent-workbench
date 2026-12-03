"""Estimate C1 Put headroom from the observed parallel payload and manifest paths."""

import argparse
from collections import defaultdict
from contextlib import redirect_stdout
from io import StringIO
import json
from math import ceil
from pathlib import Path
from random import Random
import runpy


def rank(values, q):
    return sorted(values)[ceil(len(values) * q) - 1]


def span(trace, stage):
    (start, end, _), = trace[stage]
    return start, end


def request_model(yr, mc, trace):
    admission_start, admitted = span(trace, "overlap.admission")
    ready_start, ready = span(trace, "overlap.prepare")
    gate, _ = span(trace, "overlap.release_gate")
    payload_start, payload = span(trace, "overlap.payload_publish")
    manifest_start, manifest = span(trace, "native.manifest_put")
    catalog_start, _ = span(trace, "publish")
    assert admitted <= gate <= manifest_start < manifest <= catalog_start
    assert ready_start < ready <= payload_start < payload <= catalog_start
    assert gate <= payload_start
    join = max(manifest, payload)
    preparation_exposed = max(ready - gate, 0)
    # Preserve the measured time between readiness and payload dispatch, and
    # preserve the downstream SQL path. The gate is the start of close().
    faster_payload = payload - preparation_exposed
    no_payload_put = faster_payload - (payload - payload_start)

    def save_from_admission(fraction):
        shortened = round((admitted - admission_start) * fraction)
        earlier_gate = gate - shortened
        payload_advance = max(gate, ready) - max(earlier_gate, ready)
        return join - max(manifest - shortened, payload - payload_advance)

    return {
        "yr_ns": yr["operation_ns"],
        "mc_ns": mc["operation_ns"],
        "after_gate_prepare_ns": preparation_exposed,
        "manifest_only_tail_ns": max(manifest - payload, 0),
        "join_to_catalog_ns": catalog_start - join,
        "admission_half_ns": save_from_admission(.5),
        "admission_zero_ns": save_from_admission(1),
        "manifest_zero_ns": join - max(manifest_start, payload),
        "prepare_zero_ns": join - max(manifest, faster_payload),
        "manifest_and_prepare_zero_ns": join - max(manifest_start, faster_payload),
        "both_sdk_puts_and_prepare_zero_ns": join - max(manifest_start, no_payload_put),
    }


def reduce_phase(phase, evidence):
    groups = defaultdict(list)
    observations = []
    paired, traces = evidence["paired"], evidence["traces"]
    for trial in range(48):
        yr, mc = (paired[trial, phase, backend] for backend in ("yr", "mc"))
        group = yr["endpoint_id"], yr["operation_start_unix_ns"] < mc["operation_start_unix_ns"]
        groups[group].append(trial)
        token = yr["diagnostic_sdk_pid"], yr["diagnostic_request_sequence"]
        observations.append(request_model(yr, mc, traces[token]))
    assert sorted(map(len, groups.values())) == [6] * 8
    rng = Random(299)
    draws = [[i for group in sorted(groups) for i in rng.choices(groups[group], k=len(groups[group]))]
             for _ in range(5000)]
    peer = [r["mc_ns"] for r in observations]
    peer_draws = [rank([peer[i] for i in draw], .95) for draw in draws]

    def ms(ns):
        return round(ns / 1e6, 3)

    def adjusted(field):
        saved = [r[field] if field else 0 for r in observations]
        yr = [r["yr_ns"] - n for r, n in zip(observations, saved)]
        assert min(yr) > 0 and min(saved) >= 0
        effects = [rank([yr[i] for i in draw], .95) - p95 for draw, p95 in zip(draws, peer_draws)]
        return {
            "yr_p95_ms": ms(rank(yr, .95)),
            "paired_gap_p95_ci_ms": [ms(rank(effects, q)) for q in (.025, .975)],
            "requests_saving_time": sum(n > 0 for n in saved),
        }

    return {
        "mooncake_p95_ms": ms(rank(peer, .95)),
        "after_gate_prepare_count": sum(r["after_gate_prepare_ns"] > 0 for r in observations),
        "manifest_finishes_last_count": sum(r["manifest_only_tail_ns"] > 0 for r in observations),
        "manifest_only_tail_p95_ms": ms(rank([r["manifest_only_tail_ns"] for r in observations], .95)),
        "join_to_catalog_p95_ms": ms(rank([r["join_to_catalog_ns"] for r in observations], .95)),
        "current": adjusted(None),
        **{field.removesuffix("_ns"): adjusted(field) for field in (
            "admission_half_ns", "admission_zero_ns", "manifest_zero_ns", "prepare_zero_ns", "manifest_and_prepare_zero_ns",
            "both_sdk_puts_and_prepare_zero_ns",
        )},
    }


def replay(root):
    stdout = StringIO()
    with redirect_stdout(stdout):
        evidence = runpy.run_path(str(root / "reduce.py"))
    assert stdout.getvalue() == (root / "summary.json").read_text()
    assert evidence["out"]["status"] == "PASS"
    assert evidence["out"]["verified_samples"] == 192
    return {
        "verified_samples": 192,
        "phases": {phase: reduce_phase(phase, evidence) for phase in ("first_wave", "reused_context")},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace_directories", nargs="+", type=Path)
    args = parser.parse_args()
    print(json.dumps({root.name: replay(root.resolve()) for root in args.trace_directories}, indent=2))

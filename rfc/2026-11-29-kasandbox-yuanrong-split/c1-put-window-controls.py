"""Audit the C1 Put provider order and Mooncake control in two KAS experiments."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
from statistics import median


PHASES = ("first_wave", "reused_context")
ENDPOINTS = ("mc1", "mc2", "mc3", "mc4")


def json_rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def stats(values):
    p95 = sorted(values)[ceil(.95 * len(values)) - 1]
    return {"p50": round(median(values) / 1e6, 3), "p95": round(p95 / 1e6, 3)}


def audit_window(directory, samples_name, receipt, balanced):
    samples = directory / samples_name
    build = json.loads((samples / "build.json").read_bytes())
    config = json.loads((samples / "config.json").read_bytes())
    endpoints = (directory / "endpoints.private.json").read_bytes()
    assert config["endpoint_config_sha256"] == sha256(endpoints).hexdigest()
    assert build["binary_sha256"] == receipt["binary_sha256"]
    assert build["kas_binding"]["git_head"] == receipt["source"]
    assert config["payload_sha256"] == receipt["config_identity"]
    assert config["instances"] == receipt["instances"] == 4
    assert config["compression"] == config["optional_payload_checksum"] == "none"
    assert config["seed"] == 258 and config["blob_kib"] == 4096
    assert bool(config.get("provider_order")) == balanced
    for profile in json.loads(endpoints):
        if profile["backend"] == "mc":
            assert profile["env"]["MOONCAKE_PROTOCOL"] == "tcp"
            assert profile["env"]["MOONCAKE_LOCAL_BUFFER_SIZE"] == "134217728"
    raw = samples / "samples.jsonl"
    assert sha256(raw.read_bytes()).hexdigest() == receipt["sample_sha256"]
    trials = config["trials"]
    records = {}
    for r in json_rows(raw):
        if (r.get("event"), r.get("case"), r.get("global_concurrency")) != ("sample", "blob_put", 1):
            continue
        key = (r["trial"], r["reader_phase"], r["backend"])
        assert r["ok"] and r["logical_bytes"] == 4 << 20 and key not in records
        records[key] = r
    assert len(records) == 4 * trials
    phases = {}
    for phase in PHASES:
        order = Counter()
        values, readback, first16 = [], [], []
        for trial in range(trials):
            mc, yr = (records[trial, phase, backend] for backend in ("mc", "yr"))
            assert (mc["id"], mc["offset"]) == (yr["id"], yr["offset"])
            assert mc["endpoint_id"] == ENDPOINTS[trial % 4]
            mc_first = mc["operation_start_unix_ns"] < yr["operation_start_unix_ns"]
            assert mc_first == ((trial + (trial // 4 if balanced else 0)) % 2 == 0)
            order[mc["endpoint_id"], mc_first] += 1
            values.append(mc["operation_ns"])
            readback.append(mc["validation_io_ns"])
            if trial < 16:
                first16.append(mc["operation_ns"])
        phases[phase] = {
            "put_ms": stats(values),
            "put_first_16_trials_ms": stats(first16),
            "validation_readback_ms": stats(readback),
            "endpoint_order": {name: [order[name, True], order[name, False]] for name in ENDPOINTS},
        }
    return {
        "client_affinity": config["client_cpu_affinity"],
        "payload_sha256": config["payload_sha256"],
        "paired_samples": len(records),
        "phases": phases,
    }


def audit(formal, diagnostic):
    current = json_rows(formal / "matrix/windows.jsonl")
    experiment = json_rows(diagnostic / "bench/windows.jsonl")
    assert len(current) == 6 and len(experiment) == 4
    rows = {}
    for i in (3, 4):
        name = f"scale284-{i}"
        rows[name] = audit_window(formal / name, "samples", current[i - 1], True)
    for i in range(1, 5):
        name = f"perf301-{i}"
        window = experiment[i - 1]
        (receipt,) = window["measurements"]
        assert window["variant"] == ("baseline" if i in (1, 4) else "candidate")
        rows[name] = audit_window(diagnostic / name, "samples-4096", receipt, False)
    assert len({row["payload_sha256"] for row in rows.values()}) == 1
    assert len({tuple(row["client_affinity"]) for row in rows.values()}) == 1
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("formal", type=Path)
    parser.add_argument("diagnostic", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.formal, args.diagnostic), indent=2))

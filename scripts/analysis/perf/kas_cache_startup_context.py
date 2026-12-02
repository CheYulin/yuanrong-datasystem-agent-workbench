"""Attribute client-start and first-wave latency from the verified cache windows."""

from hashlib import sha256
from pathlib import Path
from statistics import median
import argparse
import json
import runpy
from collections import defaultdict


READY_STAGES = ("factory_ns", "input_generate_ns", "input_hash_ns", "input_file_ns", "handles_ns")


def last_ready(path, expected_hash, startup):
    """Use the endpoint whose ready event completes each observed group."""
    observed, latest, selected = defaultdict(dict), {}, {}
    with path.open() as source:
        for row in map(json.loads, source):
            if row["event"] not in ("ready", "group_startup", "sample") or row.get("case") != "blob_put":
                continue
            group = (row["backend"], row["global_concurrency"], row["trial"])
            assert group in startup and row["instances"] == row["client_endpoint_processes"] == 4
            if row["event"] == "sample":
                if row["reader_phase"] == "first_wave":
                    assert row["ok"] and group in latest and group not in selected
                    selected[group] = row["endpoint_id"]
                continue
            if row["event"] == "ready":
                assert row["action"] == "worker" and row["payload_sha256"] == expected_hash
                assert row["endpoint_id"] not in observed[group] and group not in latest
                observed[group][row["endpoint_id"]] = [row[field] for field in READY_STAGES]
            else:
                assert row["wall_ns"] == startup[group] and len(observed[group]) == 4
                stages = next(reversed(observed[group].values()))
                assert all(value >= 0 for value in stages) and sum(stages) <= startup[group]
                latest[group] = dict(factory=stages[0], benchmark_input=sum(stages[1:4]), handles=stages[4],
                                     remaining=startup[group]-sum(stages), input_hash=stages[2])
    assert set(latest) == set(observed) == set(startup) == set(selected)
    for group, endpoint in selected.items():
        latest[group]["selected_factory"] = observed[group][endpoint][0]
    return latest


def measure(root):
    assert (root / "terminal").read_text().strip() == "verify=0"
    for line in (root / "results.sha256").read_text().splitlines():
        digest, name = line.split()
        assert sha256((root / name).read_bytes()).hexdigest() == digest
    reduced = json.loads((root / "summary.json").read_bytes())
    assert reduced["status"] == "PASS" and reduced["samples"] == 13056
    assert reduced["source"] == {
        "baseline": "5990416b55b10f6ac549c231580e5a59a81be527",
        "prewarm": "38444389fc488fc7150e31b3dcb676b907101f75",
    }
    loader = runpy.run_path(str(root / "reduce.py"))
    windows = [json.loads(line) for line in (root / "windows.jsonl").read_text().splitlines()]
    assert len(windows) == len(loader["CONFIGS"]) == 4
    process = [loader["read_window"](i, window, variant, order)[4096]
               for i, (window, (variant, order)) in enumerate(zip(windows, loader["CONFIGS"]), 1)]
    ready = [last_ready(root.parent / f"perf230-{i}/samples-4096/samples.jsonl",
                        proof["config_identity"], startup)
             for i, (proof, _, _, startup) in enumerate(process, 1)]
    count = loader["TRIALS"]
    quantile95 = loader["quantile95"]
    groups = (("yuanrong_baseline", "yr", (0, 3)),
              ("yuanrong_prewarm", "yr", (1, 2)),
              ("mooncake_baseline_windows", "mc", (0, 3)),
              ("mooncake_prewarm_windows", "mc", (1, 2)))
    selected, = [r for r in reduced["rows"] if r["blob_kib"] == 4096 and r["phase"] == "first_wave"]
    samples = {k: [] for k in ("startup", "api", "startup_plus_first_wave")}
    table = {}
    ready_table, selected_factory = {}, {}
    for name, side, indices in groups:
        current = {metric: [] for metric in samples}
        preparation = defaultdict(list)
        for index in indices:
            _, api, waves, startup = process[index]
            for trial in range(count):
                tag = (side, 1, trial, "first_wave")
                api_ms, = api[tag]
                init_ns = startup[tag[:-1]]
                wait_ns = waves[tag]["operation_wait_ns"]
                assert 0 < api_ms <= wait_ns / 1e6
                current["startup"].append(init_ns / 1e6)
                current["api"].append(api_ms)
                current["startup_plus_first_wave"].append((init_ns + wait_ns) / 1e6)
                for stage, elapsed in ready[index][tag[:-1]].items():
                    preparation[stage].append(elapsed/1e6)
        table[name] = {metric: loader["stats"](values) for metric, values in current.items()}
        selected_factory[name] = loader["stats"](preparation.pop("selected_factory"))
        ready_table[name] = {stage: loader["stats"](values) for stage, values in preparation.items()}
        assert table[name]["api"] == selected["groups"][name]["latency_ms"]
        assert table[name]["startup_plus_first_wave"] == selected["groups"][name]["startup_plus_api_wave_ms"]
        for metric, values in current.items():
            samples[metric].append([[value] for value in values])
    intervals = {metric: loader["contrast"](*values, (("p50", median), ("p95", quantile95)))
                 for metric, values in samples.items()}
    return {"status": "PASS", "pairs_per_arm": 2*count, "source": reduced["source"],
            "window_sha256": reduced["windows_sha256"], "groups": table, "paired_95_ms": intervals,
            "last_ready_endpoint_ms": ready_table, "selected_endpoint_factory_ms": selected_factory}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("proof", type=Path)
    print(json.dumps(measure(parser.parse_args().proof), indent=2))

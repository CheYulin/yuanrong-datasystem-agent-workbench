"""Attribute client-start and first-wave latency from the verified cache windows."""

from hashlib import sha256
from pathlib import Path
from statistics import median
import argparse
import json
import runpy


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
    count = loader["TRIALS"]
    quantile95 = loader["quantile95"]
    groups = (("yuanrong_baseline", "yr", (0, 3)),
              ("yuanrong_prewarm", "yr", (1, 2)),
              ("mooncake_baseline_windows", "mc", (0, 3)),
              ("mooncake_prewarm_windows", "mc", (1, 2)))
    selected, = [r for r in reduced["rows"] if r["blob_kib"] == 4096 and r["phase"] == "first_wave"]
    samples = {k: [] for k in ("startup", "api", "startup_plus_first_wave")}
    table = {}
    for name, side, indices in groups:
        current = {metric: [] for metric in samples}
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
        table[name] = {metric: loader["stats"](values) for metric, values in current.items()}
        assert table[name]["api"] == selected["groups"][name]["latency_ms"]
        assert table[name]["startup_plus_first_wave"] == selected["groups"][name]["startup_plus_api_wave_ms"]
        for metric, values in current.items():
            samples[metric].append([[value] for value in values])
    intervals = {metric: loader["contrast"](*values, (("p50", median), ("p95", quantile95)))
                 for metric, values in samples.items()}
    return {"status": "PASS", "pairs_per_arm": 2*count, "source": reduced["source"],
            "window_sha256": reduced["windows_sha256"], "groups": table, "paired_95_ms": intervals}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("proof", type=Path)
    print(json.dumps(measure(parser.parse_args().proof), indent=2))

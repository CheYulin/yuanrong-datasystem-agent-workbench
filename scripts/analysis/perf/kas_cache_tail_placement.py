"""Verify whether the 4 MiB candidate's tail repeats across windows and endpoints."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
from statistics import median


def p95(values):
    return sorted(values)[ceil(.95*len(values))-1]


def analyze(bench):
    assert (bench / "terminal").read_text().strip() == "verify=0"
    raw = (bench / "windows.jsonl").read_bytes()
    windows = list(map(json.loads, raw.splitlines()))
    assert [w["variant"] for w in windows] == ["baseline", "prewarm", "prewarm", "baseline"]
    source = "38444389fc488fc7150e31b3dcb676b907101f75"
    requests = {}
    for index in (2, 3):
        measurement, = [m for m in windows[index-1]["measurements"] if m["blob_kib"] == 4096]
        assert measurement["source"] == source and measurement["instances"] == 4
        path = bench.parent / f"perf230-{index}/samples-4096/samples.jsonl"
        payload = path.read_bytes()
        assert sha256(payload).hexdigest() == measurement["sample_sha256"]
        for row in map(json.loads, payload.splitlines()):
            if row["event"] != "sample":
                continue
            assert row["ok"] and row["logical_bytes"] == 4 << 20 and row["global_concurrency"] == 1
            key = index, row["backend"], row["reader_phase"], row["trial"]
            assert key not in requests
            requests[key] = row
    assert len(requests) == 384

    result = []
    for phase in ("first_wave", "reused_context"):
        reference = p95([row["operation_ns"] for key, row in requests.items() if key[1:3] == ("mc", phase)])
        for index in (2, 3):
            yr, mc = ([requests[index, side, phase, trial] for trial in range(48)] for side in ("yr", "mc"))
            order, differences = Counter(), []
            for a, b in zip(yr, mc):
                assert a["endpoint_id"].removeprefix("yr") == b["endpoint_id"].removeprefix("mc")
                if a["operation_start_unix_ns"] < b["operation_start_unix_ns"]:
                    assert a["operation_end_unix_ns"] <= b["operation_start_unix_ns"]
                    order["yr_first"] += 1
                else:
                    assert b["operation_end_unix_ns"] <= a["operation_start_unix_ns"]
                    order["mc_first"] += 1
                differences.append(a["operation_ns"]-b["operation_ns"])
            assert order == {"yr_first": 24, "mc_first": 24}
            endpoint_ids = ("yr1", "yr2", "yr3", "yr4")
            assert Counter(row["endpoint_id"] for row in yr) == dict.fromkeys(endpoint_ids, 12)
            counts = dict.fromkeys(endpoint_ids, 0)
            for row in yr:
                if row["operation_ns"] > reference:
                    counts[row["endpoint_id"]] += 1
            result.append(dict(phase=phase, window=index, mc_pooled_p95_ms=reference/1e6,
                yuanrong_p95_ms=p95([r["operation_ns"] for r in yr])/1e6,
                mooncake_p95_ms=p95([r["operation_ns"] for r in mc])/1e6,
                yuanrong_above_pooled_mooncake_p95_by_client_endpoint=counts,
                paired_median_delta_ms=median(differences)/1e6,
                yuanrong_slower_requests=sum(delta > 0 for delta in differences), provider_order=dict(order)))
    return dict(status="PASS", window_sha256=sha256(raw).hexdigest(), source=source, rows=result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bench", type=Path)
    print(json.dumps(analyze(parser.parse_args().bench), indent=2))

"""Compare observed single-concurrency Put and reserved-slot latency."""

import argparse
import json
from math import ceil
from pathlib import Path
from random import Random
from statistics import median


STAGES = ("lease", "sdk", "catalog_publish", "unlock")


def p95(values):
    return sorted(values)[ceil(.95 * len(values)) - 1]


def ms(ns):
    return round(ns / 1e6, 3)


def distribution(values):
    return {"p50": ms(median(values)), "p95": ms(p95(values))}


def estimate(path):
    pairs, refills = {}, {}
    for line in path.read_text().splitlines():
        if line.startswith("KAS309 pair "):
            index, stock, reserved, *stages = map(int, line.split()[2:])
            assert index not in pairs and len(stages) == len(STAGES) and sum(stages) == reserved
            pairs[index] = stock, reserved, stages
        elif line.startswith("KAS309 refill "):
            index, count, ns = map(int, line.split()[2:])
            assert count == 8 and index not in refills
            refills[index] = ns
    assert set(pairs) == set(range(48)) and set(refills) == set(range(6))
    stock = [pairs[i][0] for i in range(48)]
    reserved = [pairs[i][1] for i in range(48)]
    blocking_refill = [ns + (refills[i // 8] if i % 8 == 0 else 0)
                       for i, ns in enumerate(reserved)]
    rng = Random(309)
    draws = [[block*8 + i for block in rng.choices(range(6), k=6) for i in range(8)]
             for _ in range(8000)]

    def paired_p95_interval(values):
        deltas = sorted(p95([values[i] for i in draw]) - p95([stock[i] for i in draw])
                        for draw in draws)
        return [ms(deltas[199]), ms(deltas[7799])]

    return {
        "verified_pairs": len(pairs),
        "stock": distribution(stock),
        "reserved": distribution(reserved),
        "refill_on_empty_model": distribution(blocking_refill),
        "p95_delta_block_ci_ms": paired_p95_interval(reserved),
        "p95_delta_with_refill_block_ci_ms": paired_p95_interval(blocking_refill),
        "refill_batch": distribution(list(refills.values())),
        "amortized_refill_ms": ms(sum(refills.values()) / len(pairs)),
        "stages": {name: distribution([pairs[i][2][index] for i in range(48)])
                   for index, name in enumerate(STAGES)},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("probe_log", type=Path)
    args = parser.parse_args()
    print(json.dumps(estimate(args.probe_log), indent=2))

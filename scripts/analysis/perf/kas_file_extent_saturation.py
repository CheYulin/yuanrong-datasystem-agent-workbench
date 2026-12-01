"""Reduce the owned KAS file-write capacity diagnostic and verify teardown."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re


EXTENT = "fresh_extent_unavailable"
STAT = re.compile(r"total size limit:(\d+), total physical memory usage:(\d+),"
                  r" total real memory usage:(\d+), total memory usage:(\d+), try alloc size:(\d+)")
TRACE = re.compile(r"traceId: ([a-f\d-]{36})")


def read(path):
    return json.loads(path.read_bytes())


def reduce(scope, workers):
    assert (scope.parent / "bench/terminal").read_text().strip() == "window_1=1"
    assert read(scope / "backend-exit.json") == {
        "status": "PASS", "backend_controllers_gone": 2, "data_roles_gone": 10, "postgres_gone": True}
    cgroup = read(scope / "client-memory-16384.json")
    assert cgroup["limit_bytes"] == 20 << 30 and cgroup["oom"] == cgroup["oom_kill"] == 0
    data = scope / "samples-16384"
    build = read(data / "build.json")
    assert build["kas_binding"]["module_linked"]
    config = read(data / "config.json")
    assert (config["data_mib"], config["concurrency"], config["cases"], config["trials"], config["instances"]) == (
        16, [8], ["seekable_store_file"], 48, 4)
    assert config["compression"] == config["optional_payload_checksum"] == "none"

    raw = (data / "samples.jsonl").read_bytes()
    lines = raw.splitlines()
    if not raw.endswith(b"\n"):
        lines.pop()
    samples = [row for row in map(json.loads, lines) if row["event"] == "sample"]
    assert len(samples) == len({(s["backend"], s["id"]) for s in samples})
    assert all(not s["ok"] or s["logical_bytes"] == 16 << 20 for s in samples)
    extent = [s for s in samples if not s["ok"] and EXTENT in s.get("error", "")]
    assert extent and all(s["backend"] == "yr" for s in extent)
    per_side = {b: {name: sum(s["backend"] == b and s["ok"] is ok for s in samples)
                    for name, ok in (("validated", True), ("failed", False))}
                for b in ("yr", "mc")}
    summary = data / "summary.json"
    if summary.is_file():
        result = read(summary)
        assert result["recorded_samples"] == len(samples)
        assert result["succeeded"] == sum(side["validated"] for side in per_side.values())
        assert result["failed"] == sum(side["failed"] for side in per_side.values())

    roles = {}
    for index in range(4):
        role = f"yr{index + 1}"
        log = (workers / f"worker-{index}/logs/datasystem_worker.INFO.log").read_bytes()
        text = log.decode(errors="replace")
        limit, physical, allocated, logical, request = next(
            tuple(map(int, m.groups())) for m in STAT.finditer(text) if int(m[5]) == (4 << 20) + 64)
        assert limit == 3 << 30 and 0 < logical < allocated <= physical < limit
        traces = {trace for row in extent if row["endpoint_id"] == role
                  for trace in TRACE.findall(row["error"])}
        assert traces
        matched = set(re.findall(r"\b[a-f\d-]{36}\b", text)).intersection(traces)
        assert matched
        roles[role] = {"capacity_bytes": limit, "physical_bytes": physical, "allocator_bytes": allocated,
                       "logical_bytes": logical, "request_bytes": request, "correlated_traces": len(matched),
                       "log_sha256": sha256(log).hexdigest()}

    return {"source": build["kas_binding"]["git_head"], "binary_sha256": build["binary_sha256"],
            "planned": 2 * config["trials"] * 2 * config["concurrency"][0],
            "expected_file_bytes_per_store": config["trials"] * 2 * config["concurrency"][0] * (16 << 20),
            "complete_driver_summary": summary.is_file(), "samples": per_side,
            "first_extent_failure_trial_zero_based": min(s["trial"] for s in extent),
            "extent_failures_by_endpoint": dict(Counter(s["endpoint_id"] for s in extent)),
            "client_memory": cgroup, "workers": roles, "samples_sha256": sha256(raw).hexdigest()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scope", type=Path)
    parser.add_argument("workers", type=Path)
    args = parser.parse_args()
    print(json.dumps(reduce(args.scope, args.workers), indent=2, sort_keys=True))

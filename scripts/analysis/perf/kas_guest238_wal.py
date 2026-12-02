"""Match PostgreSQL WAL waits to pgx calls in the candidate Guest replay."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from kas_guest178_wal import anchor, catalog_intervals, phases


def occupied(intervals):
    total = previous = 0
    for start, end in sorted(intervals):
        total += max(0, end - max(start, previous))
        previous = max(previous, end)
    return total


def query_phases(stages, events):
    admission = stages.get("pgx.batch", [])
    publish_windows = stages.get("publish", [])
    publish = [(lo, hi, pid) for lo, hi, pid in stages.get("pgx.query", [])
               if any(start <= lo < hi <= end for start, end, _ in publish_windows)]
    result = {}
    for stage, calls in (("admission", admission), ("publish", publish)):
        result[stage] = [dict(pid=pid, **phases((lo, hi), pid, events, occupied)) for lo, hi, pid in calls]
    return result


def report(run, probe):
    assert (run / "terminal").read_text().strip() == "bench=0 cleanup=0"
    assert (run / "controller-terminal").read_text().strip() == "verify=0"
    assert (probe / "terminal").read_text().strip() == "controller=0 probe=0"
    assert not re.search(r"\b(?:lost|dropped|error)\b", (probe / "errors.log").read_text(), re.I)
    for folder, name in ((run, "results.sha256"), (probe, "attached.sha256")):
        for line in (folder / name).read_text().splitlines():
            digest, path = line.split()
            assert sha256((folder / path).read_bytes()).hexdigest() == digest
    before, early = anchor(map(int, (probe / "clock-before").read_text().split()))
    after, late = anchor(map(int, (probe / "clock-after").read_text().split()))
    offset = (before + after) // 2
    tolerance = max(abs(before - offset) + early, abs(after - offset) + late)
    assert tolerance <= 1_000_000
    event_data = (probe / "events.log").read_bytes()
    assert event_data.endswith(b"\n")
    ready, events = catalog_intervals(event_data, offset)
    stages_data = (run / "summary-stages.json").read_bytes()
    stages = json.loads(stages_data)
    assert stages["status"] == "PASS" and stages["pairs"] == 8 and stages["verified_4mib_reads"] == 48
    uploads = {(row["pair"], row["provider"]): row for row in json.loads((run / "upload-phases.json").read_bytes())["rows"]}
    pairs, earlier = [], []
    for row in stages["rows"]:
        if row["provider"] != "yuanrong":
            continue
        pair = row["pair"]
        upload = uploads[pair, "yuanrong"]
        assert upload["sync_upload_ns"] == row["sync_upload_ns"]
        if upload["upload_interval_unix_ns"][0] < ready + tolerance:
            earlier.append(pair)
            continue
        intervals = upload["artifact_intervals_unix_ns"]
        assert set(intervals) == set(row["artifacts"])
        last = max(intervals, key=lambda name: intervals[name][1])
        catalog = {name: query_phases(artifact["stages"], events) for name, artifact in row["artifacts"].items()}
        assert catalog[last]["admission"] and catalog[last]["publish"]
        pairs.append(dict(pair=pair, last_artifact=last, yuanrong_upload_ns=row["sync_upload_ns"],
                          mooncake_upload_ns=uploads[pair, "mooncake"]["sync_upload_ns"], catalog=catalog))
    assert len(pairs) + len(earlier) == 8 and pairs
    return dict(status="PASS", before_probe=earlier, covered_pairs=len(pairs), rows=pairs,
                uncertainty_ns=tolerance, kernel_sha256=sha256(event_data).hexdigest(),
                stages_sha256=sha256(stages_data).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("probe", type=Path)
    args = parser.parse_args()
    print(json.dumps(report(args.run, args.probe), indent=2, sort_keys=True))

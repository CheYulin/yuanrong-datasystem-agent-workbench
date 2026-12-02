"""Independently check the committed prefix of a running Guest replay."""

from hashlib import sha256
from pathlib import Path
import argparse
import json


def read(root, name):
    return json.loads((root / name).read_bytes())


def check(root):
    summary = read(root, "summary.json")
    revisions = {"baseline": "5990416b55b10f6ac549c231580e5a59a81be527",
                 "borrowed": "38444389fc488fc7150e31b3dcb676b907101f75"}
    assert summary["kas_by_variant"] == revisions
    assert summary["pairs_planned"] == 40 and summary["objects"] == 24
    assert summary["status"] in ("RUNNING", "PASS")
    count = summary.get("pairs_complete", 0)
    assert 1 <= count <= summary["pairs_planned"]
    assert summary["file_bytes"] == 4 << 20
    digest = summary["file_sha256"]
    assert len(digest) == 64
    source_files = {"baseline": "current", "borrowed": "release"}
    hashes = {}
    for line in (root / "orchestrators/artifacts.sha256").read_text().splitlines():
        hash_value, name = line.split()
        hashes[name] = hash_value
    for arm, directory in source_files.items():
        assert hashes[f"{directory}/orchestrator"] == summary["orchestrator_sha256_by_variant"][arm]
        assert sha256((revisions[arm]+"\n").encode()).hexdigest() == hashes[f"{directory}/kas-head"]

    phase_names = ("fresh_frontend", "reused_frontend_new_vm")
    summary_rows = {(r["pair"], r["provider"], r["phase"]): r for r in summary["rows"]}
    writes = {(r["pair"], r["provider"]): r for r in summary["snapshot_write"]}
    generations = set()
    reads = 0
    for pair in range(1, count+1):
        expected_arm = ("baseline", "borrowed", "borrowed", "baseline")[(pair-1)%4]
        assert summary["variant_by_pair"][str(pair)] == expected_arm
        providers = ("yuanrong", "mooncake") if pair%2 else ("mooncake", "yuanrong")
        for position, side in enumerate(providers, 1):
            suffix = {"yuanrong": "yr", "mooncake": "mc"}[side]
            name = f"gion231-{pair:02d}-{suffix}"
            original = read(root, f"{name}-restore.json")
            assert len(original) == 2 and {r["phase"] for r in original} == set(phase_names)
            for row in original:
                recorded = summary_rows[pair, side, row["phase"]]
                assert all(recorded[key] == value for key, value in row.items() if key != "owned_id")
                assert recorded["variant"] == expected_arm and recorded["order_position"] == position
                assert recorded["orchestrator_sha256"] == summary["orchestrator_sha256_by_variant"][expected_arm]
            cold, = read(root, f"{name}-write-verify.json")
            written = read(root, f"{name}-written.json")
            measured = writes[pair, side]
            assert measured["variant"] == expected_arm and measured["order_position"] == position
            assert measured["orchestrator_sha256"] == summary["orchestrator_sha256_by_variant"][expected_arm]
            assert written["logical_bytes"] == measured["logical_file_bytes"] == summary["file_bytes"]
            assert written["sha256"] == digest and written["source_cleanup"] and measured["snapshot_cleanup"]
            assert written["snapshot_id"] not in generations and written["snapshot_ns"] == measured["snapshot_ns"]
            generations.add(written["snapshot_id"])
            assert cold["complete_ns"] == measured["cold_restore_ns"] and measured["byte_correct"]
            for row in (*original, cold):
                assert row["bytes"] == summary["file_bytes"] and row["sha256"] == digest
                assert row["correct"] and row["cleanup"]
                assert row["complete_ns"] == sum(row[key] for key in ("create_ns", "connect_ns", "file_read_ns"))
                reads += 1
            # The current pair's last cache is reclaimed by the next frontend switch.
            if pair < count:
                assert read(root, f"{name}-cache-reclaim.json")["profile"] == name
                cache_name = f"gion231-{pair:02d}-verify-{suffix}"
                assert read(root, f"{cache_name}-cache-reclaim.json")["profile"] == cache_name
    assert reads == count*6 and len(generations) == count*2
    return {"status": "PASS", "completed_pairs": count, "verified_4mib_reads": reads, "checked_snapshots": 2*count}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    print(json.dumps(check(parser.parse_args().run), indent=2))

#!/usr/bin/bash
set -euo pipefail

cd /home/worktrees/kyrmeta29/guest176-prefetch-cold
export PYTHONPATH=/home/worktrees/kyrmeta29/gpair6
runtime=/home/worktrees/kas-owned-yr-guest-20261129/run-01/runtime
test "$(cat terminal)" = 'bench=0 cleanup=0'
test "$(cat controller-terminal)" = reduce=0
sha256sum --status -c scripts.sha256
sha256sum --status -c results.sha256
sha256sum --status -c observer.sha256
python3 -B trace_upload.py . "$runtime/data" spans.jsonl | cmp - upload-phases.json
python3 -B compare-core.py | cmp - comparison.json

python3 -B - "$runtime/state" <<'PY'
from hashlib import sha256
import json
from pathlib import Path
import sys


state = Path(sys.argv[1])
raw = Path("summary.json").read_bytes()
summary = json.loads(raw)
comparison = json.loads(Path("comparison.json").read_bytes())
assert comparison["summary_sha256"] == sha256(raw).hexdigest()
maps = json.loads(Path("shared-memfd-observation.json").read_bytes())
assert maps["status"] == "PASS" and maps["witnesses"].keys() == summary["kas_by_variant"].keys()
for arm, witness in maps["witnesses"].items():
    assert witness["kas"] == summary["kas_by_variant"][arm] and witness["shared_memfd_files"]
    assert witness["elf_sha256"] == summary["orchestrator_sha256_by_variant"][arm]

receipts = []
scopes = set()
providers = {"yuanrong": "yr", "mooncake": "mc"}
for row in summary["snapshot_write"]:
    suffix = providers[row["provider"]]
    source = f"gion176-{row['pair']:02d}-{suffix}"
    cold = f"gion176-{row['pair']:02d}-verify-{suffix}"
    ready_raw = (state / f"{cold}-last-ready.json").read_bytes()
    ready = json.loads(ready_raw)
    assert sha256(ready_raw).hexdigest() == row["cold_ready_sha256"]
    assert ready["name"] == cold and ready["provider"] == row["provider"]
    assert ready["cacheWasEmptyBeforeStart"] and ready["emptyBefore"]["cache"]
    assert ready["templateCacheFs"] == "xfs" and ready["trialProfileMount"] == "/home"
    reclaimed = json.loads(Path(f"{cold}-cache-reclaim.json").read_bytes())
    assert reclaimed["profile"] == cold and reclaimed["scope_id"] == ready["scopeID"]
    scopes.add(reclaimed["scope_id"])
    assert reclaimed["cache_allocated_bytes"] > 0
    restored, = json.loads(Path(f"{source}-write-verify.json").read_bytes())
    written = json.loads(Path(f"{source}-written.json").read_bytes())
    assert restored["phase"] == "written_snapshot_readback" and restored["correct"] and restored["cleanup"]
    assert restored["sha256"] == written["sha256"] == summary["file_sha256"]
    assert restored["bytes"] == written["logical_bytes"] == summary["file_bytes"]
    assert restored["complete_ns"] == row["cold_restore_ns"] == sum(
        restored[stage] for stage in ("create_ns", "connect_ns", "file_read_ns")
    )
    receipts.append({"pair": row["pair"], "provider": row["provider"], "variant": row["variant"],
                     "ready_sha256": row["cold_ready_sha256"], "file_sha256": restored["sha256"],
                     "bytes": restored["bytes"], "elapsed_ns": restored["complete_ns"],
                     "fetched_metadata": row["fetched_metadata"]})

assert len(scopes) == len(receipts) == comparison["cold_snapshots"] == 2 * summary["pairs_complete"]
print(json.dumps({"status": "PASS", "summary_sha256": comparison["summary_sha256"],
                  "cold_readbacks": receipts}, indent=2, sort_keys=True))
PY

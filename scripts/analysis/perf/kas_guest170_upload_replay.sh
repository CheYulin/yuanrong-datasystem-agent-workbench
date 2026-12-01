#!/bin/bash
set -euo pipefail
scope=/home/worktrees/kyrmeta29/guest170-upload-spans
logs=/home/worktrees/kas-owned-yr-guest-20261129/run-01/runtime/data
cd "$scope"
export PYTHONPATH=/home/worktrees/kyrmeta29/gpair6
flags=()
if [[ "${1:-}" == --allow-completed-prefix ]]; then
    flags+=("$1")
else
    test "$(cat terminal)" = 'bench=0 cleanup=0'
    sha256sum -c scripts.sha256 >&2
fi
python3 -B - "$scope" "$logs" "$scope/spans.jsonl" "${flags[@]}" <<'PY'
from pathlib import Path
import json
import sys

source = Path("trace_upload.py").read_text()
start = source.index('        finish = member(spans, "checkpoint-sync-upload-finish")')
end = source.index('        artifacts =', start)
source = source[:start] + source[end:]
field = '            "upload_mode": mode,\n            "upload_finish_ns": duration(finish),'
assert source.count(field) == 1
source = source.replace(field, '            "upload_mode": mode,', 1)
helpers = {"__name__": "trace_replay"}
exec(compile(source, "trace_upload.py without unavailable finish name", "exec"), helpers)
directory, logs, traces = map(Path, sys.argv[1:4])
rows = helpers["read_samples"](directory, logs, traces, "--allow-completed-prefix" in sys.argv[4:])
print(json.dumps(rows, indent=2, sort_keys=True))
PY

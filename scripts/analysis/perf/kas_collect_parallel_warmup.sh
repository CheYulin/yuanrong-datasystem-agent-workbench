#!/usr/bin/env bash
# Collect the completed Guest or cache inputs for the parallel warmup report.
set -euo pipefail
umask 077

kind=${1-}
run=${2-}
proof=${3-}
if [[ $# != 3 || ( "$kind" != guest && "$kind" != cache ) ]]; then
    printf 'Usage: %s {guest|cache} RUN_DIR NEW_PROOF_DIR\n' "$0" >&2
    exit 2
fi

analysis=$(cd -- "$(dirname -- "$0")" && pwd)
run=$(cd -- "$run" && pwd)
proof=$(realpath -m -- "$proof")
if [[ -e "$proof" || -L "$proof" ]]; then
    printf 'Proof directory already exists: %s\n' "$proof" >&2
    exit 1
fi

if [[ "$kind" == guest ]]; then
    if [[ ! -f "$run/controller-terminal" || "$(<"$run/controller-terminal")" != reduce=0 ||
          ! -f "$run/terminal" || "$(<"$run/terminal")" != 'bench=0 cleanup=0' ]]; then
        printf 'Guest controller has not completed validation and cleanup.\n' >&2
        exit 1
    fi
else
    if [[ ! -f "$run/bench/terminal" || "$(<"$run/bench/terminal")" != verify=0 ]]; then
        printf 'Cache controller has not completed all four windows.\n' >&2
        exit 1
    fi
fi

stage=$(mktemp -d -- "$(dirname -- "$proof")/.warmup-proof.XXXXXX")
trap 'if [[ -d "$stage" ]]; then printf "Unpublished work is in %s\n" "$stage" >&2; fi' EXIT

if [[ "$kind" == guest ]]; then
    logs=/home/worktrees/kas-owned-yr-guest-20261129/run-01/runtime/data
    export PYTHONPATH=/home/worktrees/kyrmeta29/gpair6
    (
        cd "$run"
        sha256sum -c scripts.sha256
        sha256sum -c results.sha256
        python3 -B compare-core.py | cmp - comparison.json
        python3 -B verify-http-phases.py | cmp - http-phases.json
        cp -- terminal controller-terminal results.sha256 summary.json comparison.json upload-phases.json \
            backend-exit.json http-phases.json shared-memfd-observation.json gion201-*-write-verify.json "$stage/"
    )
    cold="$analysis/kas_guest_cold_create_context.py"
    python3 -B "$cold" "$run" "$logs" --http-tails > "$stage/http-tail-context.json"
    python3 -B "$analysis/kas_guest174_device_context.py" "$run" "$logs" \
        --profile-prefix gion201 --firecracker-dirty > "$stage/device-context.json"
    python3 -B "$cold" "$run" "$logs" --profile-prefix gion201 > "$stage/cold-create-context.json"
    python3 -B "$analysis/kas_guest_checkpoint_controls.py" "$stage/summary.json" "$stage/upload-phases.json" > "$stage/control-phases.json"
    python3 -B "$analysis/kas_admission_overlap_report.py" guest-http "$stage" > "$stage/guest-http.html"
else
    mkdir -- "$stage/bench"
    (
        cd "$run/bench"
        sha256sum -c scripts.sha256
        sha256sum -c results.sha256
        python3 -B reduce.py | cmp - summary.json
        cp -- terminal results.sha256 windows.jsonl summary.json "$stage/bench/"
    )
    for window in {1..4}; do
        name="warmup202-$window"
        mkdir -- "$stage/$name"
        for size in 32 4096 16384; do
            cp -- "$run/$name/client-memory-$size.json" "$stage/$name/"
        done
    done
    python3 -B "$analysis/kas_admission_overlap_report.py" cache-warmup "$stage" > "$stage/cache-warmup.html"
fi

(
    cd "$stage"
    find . -type f ! -name proof.sha256 -print0 | sort -z | xargs -0 sha256sum > proof.sha256
    sha256sum --quiet -c proof.sha256
)
mv -T --no-clobber -- "$stage" "$proof"
test ! -e "$stage"
printf 'Verified %s proof: %s\n' "$kind" "$proof"

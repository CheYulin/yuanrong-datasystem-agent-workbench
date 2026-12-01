"""Wait for an owned synchronous Checkpoint to reach the trace receiver."""

import argparse
import json
from pathlib import Path
from time import monotonic, sleep

from log_phases import owns, rpc_blocks, time_ns


V3_ARTIFACTS = ("memfile-header", "rootfs-header", "memfile-body", "rootfs-body", "snapfile", "metadata")
REQUIRED = frozenset(
    (
        "sandbox-checkpoint",
        "sandbox-snapshot",
        "checkpoint-control-resume",
        "checkpoint-control-prefetch",
        "checkpoint-control-envd-upgrade",
        "checkpoint-sync-upload",
        "checkpoint-sync-upload-finish",
        "checkpoint-upload-mode-v3",
    )
    + tuple(f"checkpoint-upload-{artifact}" for artifact in V3_ARTIFACTS)
)


def wait_for_checkpoint(trace_file, rpc_log, written, offset, timeout):
    assert offset >= 0 and timeout > 0
    source = json.loads(written.read_bytes())
    block, = rpc_blocks(rpc_log.read_text().splitlines(), "Checkpoint")
    assert owns(block, source["source_id"])
    start = time_ns(block[0]) - 5_000_000
    end = time_ns(block[-1]) + 5_000_000
    deadline = monotonic() + timeout
    received = {}
    with trace_file.open("rb") as stream:
        if offset:
            stream.seek(offset - 1)
            if stream.read(1) != b"\n":
                stream.readline()
        while monotonic() < deadline:
            position = stream.tell()
            line = stream.readline()
            if not line.endswith(b"\n"):
                stream.seek(position)
                sleep(.05)
                continue
            span = json.loads(line)
            if span["name"] not in REQUIRED or not start <= span["start_ns"] < span["end_ns"] <= end:
                continue
            if span["status"] == 2:
                raise RuntimeError(f"failed Checkpoint span: {span['name']}")
            names = received.setdefault(span["trace"], set())
            names.add(span["name"])
            if names == REQUIRED:
                return {"status": "PASS", "trace": span["trace"], "receiver_offset": stream.tell(),
                        "required_spans": sorted(names)}
    raise TimeoutError("receiver did not record a complete owned Checkpoint before the deadline")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace_file", type=Path)
    parser.add_argument("rpc_log", type=Path)
    parser.add_argument("written", type=Path)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--timeout", type=float, default=20)
    args = parser.parse_args()
    receipt = wait_for_checkpoint(args.trace_file, args.rpc_log, args.written, args.offset, args.timeout)
    print(json.dumps(receipt, sort_keys=True))

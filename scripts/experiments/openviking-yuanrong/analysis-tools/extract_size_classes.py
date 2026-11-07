#!/usr/bin/env python3
"""Count actual read-model size_bytes classes without inferring key roles."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pipeline-root", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    root = a.pipeline_root
    validation = json.loads((root / "pipeline.validation.json").read_text())
    result = {"rows": [], "limitations": ["Actual read-model size_bytes classes; no key-role or callback/application identity is inferred. SDK GET is a mixed population, including ownership checks and state reads."]}
    for run, checks in validation["runs"].items():
        assert checks["bottleneck"]["valid"] is True
        checkpoint = json.loads((root / "runs" / run / "pipeline.checkpoint.json").read_text())
        path = root / checkpoint["result"]["run"]["analysis_json"]
        with path.open() as stream:
            model = json.load(stream)
        sizes = Counter("missing" if "size_bytes" not in row else "null" if row["size_bytes"] is None else str(row["size_bytes"]) for row in model["traces"])
        result["rows"].append({"run": run, "read_trace_count": len(model["traces"]), "size_bytes_counts": dict(sorted(sizes.items())),
                               "source": str(path), "checkpoint_model_sha256": checkpoint["artifacts"][checkpoint["result"]["run"]["analysis_json"]]})
    with a.output.open("x") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()

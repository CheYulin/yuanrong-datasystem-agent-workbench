#!/usr/bin/env python3
"""Link the strict patched result to its separately retained original failed result."""
import argparse
import hashlib
import json
from pathlib import Path


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--original-summary", type=Path, required=True)
    p.add_argument("--sealed-summary", type=Path, required=True)
    p.add_argument("--size-classes", type=Path)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    old = json.loads(a.original_summary.read_text())
    new = json.loads(a.sealed_summary.read_text())
    assert old["pipeline_valid"] is False and not old["sealed_pipeline"]
    assert new["pipeline_valid"] is True and new["sealed_pipeline"] and new["suite_status"] == "valid"
    assert old["rows"] == new["rows"], "Normalized analytical values differ; retain and investigate rather than linking as equal"
    new["original_official_pipeline"] = {"pipeline_valid": False, "suite_status": old["suite_status"],
                                         "suite_validation": old["suite_validation"],
                                         "pipeline_validation_sha256": old["pipeline_validation_sha256"],
                                         "source": old["source"]}
    new["normalized_rows_identical_to_original_validated_models"] = True
    new["derivation"] = {"strict_sealed_summary_sha256": hashlib.sha256(a.sealed_summary.read_bytes()).hexdigest(),
                          "original_partial_summary_sha256": hashlib.sha256(a.original_summary.read_bytes()).hexdigest(),
                          "operation": "Unchanged strict sealed rows plus explicit original-failure provenance; no numeric values recomputed or replaced"}
    if a.size_classes:
        sizes = json.loads(a.size_classes.read_text())
        trace_counts = {row["run"]: row["samples"] for row in new["rows"] if row["operation"] == "DS_KV_CLIENT_GET" and row["phase"] == "client_access.trace_max"}
        for row in sizes["rows"]:
            assert sum(row["size_bytes_counts"].values()) == row["read_trace_count"] == trace_counts.get(row["run"], 0)
        new["SDK_GET_size_classes"] = sizes
        new["derivation"]["SDK_GET_size_classes_sha256"] = hashlib.sha256(a.size_classes.read_bytes()).hexdigest()
        new["limitations"].extend(sizes["limitations"])
    with a.output.open("x") as stream:
        json.dump(new, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()

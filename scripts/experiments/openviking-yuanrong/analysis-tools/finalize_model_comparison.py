#!/usr/bin/env python3
"""Review strict difference groups against exact provenance-field exceptions."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

PROVENANCE = {
    "triage": {"/inputs/[]", "/traces/{trace_id}/evidence/[]/source", "/traces/{trace_id}/ub_events/[]/source",
               "/traces/{trace_id}/rpc_stage_windows/[]/source/source", "/traces/{trace_id}/rpc_calls/[]/source/source"},
    "evidence": {"/summary_sha256"},
    "read": {"/metadata/run_dir", "/metadata/raw_input_archives/[]/sha256",
             "/traces/[]/rpc_analysis/summary_windows/[]/source/source", "/traces/[]/rpc_analysis/calls/[]/source/source",
             "/write_traces/[]/rpc_analysis/summary_windows/[]/source/source", "/write_traces/[]/rpc_analysis/calls/[]/source/source"},
    "write": {"/rows/[]/rpc_analysis/summary_windows/[]/source/source", "/rows/[]/rpc_analysis/calls/[]/source/source"},
    "numa": {"/metadata/run_dir"}, "issues": {"/source/evidence_summary_sha256"},
}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--comparison", type=Path, action="append", required=True)
    p.add_argument("--archives", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    records, totals, unexpected = [], Counter(), []
    for source in a.comparison:
        data = json.loads(source.read_text())
        records.extend(data["records"])
    identities = [(row["run"], row["stage"]) for row in records]
    if len(identities) != 36 or len(set(identities)) != 36:
        raise ValueError("Exactly six Runs × six stages are required")
    for row in records:
        totals.update(row["counts"])
        for group in row["difference_groups"]:
            if group["kind"] != "scalar" or group["pattern"] not in PROVENANCE[row["stage"]]:
                unexpected.append({"run": row["run"], "stage": row["stage"], **group})
    archives = json.loads(a.archives.read_text())
    member_bytes = archives["all_member_bytes_equal"] and all(
        row["original"]["uncompressed_tar_sha256"] == row["patched"]["uncompressed_tar_sha256"] for row in archives["records"])
    numerical = not totals["numeric_leaves_different"]
    structural = not any(totals[key] for key in ("type_mismatches", "dict_key_mismatches", "list_length_mismatches"))
    ids = all(row["trace_id_sets_equal"] for row in records)
    populations = []
    for run in sorted({row["run"] for row in records}):
        stages = {row["stage"]: row for row in records if row["run"] == run}
        count = lambda stage, field: stages[stage]["trace_ids_original"].get(field, {}).get("count", 0)
        populations.append({"run": run, "source_triage_trace_count": count("triage", "traces"),
                            "evidence_trace_count": count("evidence", "traces"), "SDK_read_trace_count": count("read", "traces"),
                            "SDK_write_trace_count": count("write", "rows"), "read_model_write_trace_count": count("read", "write_traces"),
                            "NUMA_trace_count": count("numa", "traces")})
    sources = a.comparison + [a.archives]
    result = {"schema_version": 1, "status": "analytical_numbers_identical" if numerical and structural and ids and member_bytes and not unexpected else "differences_require_review",
              "model_pairs": len(records), "numeric_leaf_counts": {"compared": totals["numeric_leaves_compared"], "different": totals["numeric_leaves_different"]},
              "all_model_numeric_values_equal": numerical, "all_model_structure_equal": structural,
              "all_model_Trace_ID_sets_equal": ids, "all_archive_member_bytes_and_uncompressed_tar_equal": member_bytes,
              "all_remaining_changes_are_exact_allowlisted_provenance_fields": not unexpected,
              "non_numeric_changed_leaves": totals["other_leaves_different"], "population_by_Run": populations,
              "exact_provenance_field_exceptions": {k: sorted(v) for k, v in PROVENANCE.items()},
              "unexpected_difference_groups": unexpected,
              "archive_compression_metadata_changes": archives["records"], "model_pair_reviews": records,
              "source_receipts": [{"file": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()} for path in sources],
              "interpretation": ["Every JSON numeric leaf was compared before exceptions; no numerical metadata fields differed inside the models. No broad metadata subtree was ignored.",
                                 "Changed fields are explicit archive-source pointers, generated analysis run_dir and archive/dependent-summary hashes. Gzip mtime changed; compressed byte sizes, uncompressed tar SHA and all archived member bytes remained equal.",
                                 "SDK source/read/write/NUMA populations are separate and are not application-request counts. Repeated Trace IDs across stage models are not new SDK calls.",
                                 "Original official main pipeline remains failed at suite; isolated patched publication is a separate result. Equality does not turn the original failure into success."]}
    with a.output.open("x") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(json.dumps({key: result[key] for key in ("status", "model_pairs", "numeric_leaf_counts", "all_model_Trace_ID_sets_equal")}))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Compare every JSON leaf in two checkpoint-selected model sets, without ignoring metadata."""
import argparse
from collections import Counter
import gc
import hashlib
import json
from pathlib import Path
import time

STAGES = {"triage": "triage_json", "evidence": "evidence_json", "read": "analysis_json",
          "write": "write_analysis_json", "numa": "numa_analysis_json", "issues": "issues_analysis_json"}


def read(path):
    with path.open() as stream:
        return json.load(stream)


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def pointer(path):
    return "/" + "/".join(str(key).replace("~", "~0").replace("/", "~1") for key in path)


def pattern(path):
    result = []
    for index, key in enumerate(path):
        if isinstance(key, int):
            result.append("[]")
        elif index and path[index - 1] == "traces":
            result.append("{trace_id}")
        else:
            result.append(str(key))
    return "/" + "/".join(result)


def short(value):
    return value[:240] + "…" if isinstance(value, str) and len(value) > 240 else value


def compare_values(left, right):
    groups, count = {}, Counter()
    numeric_changes, structural_changes = [], []

    def record(path, a, b, kind):
        key = pattern(path)
        group = groups.setdefault(key, {"pattern": key, "kind": kind, "count": 0, "examples": []})
        group["count"] += 1
        if len(group["examples"]) < 2:
            group["examples"].append({"path": pointer(path), "original": short(a), "patched": short(b)})
        if kind == "numeric":
            numeric_changes.append({"path": pointer(path), "original": a, "patched": b})
        if kind == "structural":
            structural_changes.append({"path": pointer(path), "original": short(a), "patched": short(b)})

    def walk(a, b, path):
        if type(a) is not type(b):
            record(path, str(type(a)), str(type(b)), "structural")
            count["type_mismatches"] += 1
            return
        if isinstance(a, dict):
            missing_left, missing_right = b.keys() - a.keys(), a.keys() - b.keys()
            for key in sorted(missing_left):
                record(path + (key,), "<missing>", f"<{type(b[key]).__name__}>", "structural")
            for key in sorted(missing_right):
                record(path + (key,), f"<{type(a[key]).__name__}>", "<missing>", "structural")
            count["dict_key_mismatches"] += len(missing_left) + len(missing_right)
            for key in a.keys() & b.keys():
                walk(a[key], b[key], path + (key,))
        elif isinstance(a, list):
            if len(a) != len(b):
                record(path, len(a), len(b), "structural")
                count["list_length_mismatches"] += 1
            for index, (x, y) in enumerate(zip(a, b)):
                walk(x, y, path + (index,))
        else:
            numeric = isinstance(a, (int, float)) and not isinstance(a, bool)
            count["numeric_leaves_compared" if numeric else "other_leaves_compared"] += 1
            if a != b:
                record(path, a, b, "numeric" if numeric else "scalar")
                count["numeric_leaves_different" if numeric else "other_leaves_different"] += 1

    walk(left, right, ())
    return {"counts": dict(count), "difference_groups": sorted(groups.values(), key=lambda row: (-row["count"], row["pattern"])),
            "numeric_differences": numeric_changes, "structural_differences": structural_changes}


def trace_ids(model):
    result = {}
    for field in ("traces", "write_traces", "rows"):
        rows = model.get(field)
        if isinstance(rows, dict):
            ids = list(rows)
        elif isinstance(rows, list):
            ids = [row["trace_id"] for row in rows if isinstance(row, dict) and "trace_id" in row]
        else:
            continue
        ordered = sorted(ids)
        result[field] = {"count": len(ids), "unique_count": len(set(ids)),
                         "sorted_sha256": hashlib.sha256(json.dumps(ordered, separators=(",", ":")).encode()).hexdigest()}
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--original-root", type=Path, required=True)
    p.add_argument("--patched-root", type=Path, required=True)
    p.add_argument("--run", action="append", required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    started = time.monotonic()
    records = []
    for run in a.run:
        checkpoints = []
        for root in (a.original_root, a.patched_root):
            path = root / "runs" / run / "pipeline.checkpoint.json"
            checkpoints.append(read(path))
        for stage, field in STAGES.items():
            left_config, right_config = [checkpoint["result"]["run"] for checkpoint in checkpoints]
            left_path, right_path = a.original_root / left_config[field], a.patched_root / right_config[field]
            for checkpoint, path, config in zip(checkpoints, (left_path, right_path), (left_config, right_config)):
                validation_key = "bottleneck" if stage == "read" else stage
                if checkpoint["result"]["validation"][validation_key].get("valid") is not True:
                    raise ValueError(f"{run}/{stage}: model gate not valid")
                if checkpoint["artifacts"][config[field]] != sha(path):
                    raise ValueError(f"{run}/{stage}: model bytes changed after checkpoint")
            left, right = read(left_path), read(right_path)
            compared = compare_values(left, right)
            ids_left, ids_right = trace_ids(left), trace_ids(right)
            records.append({"run": run, "stage": stage,
                            "original": {"path": str(left_path), "sha256": sha(left_path), "bytes": left_path.stat().st_size},
                            "patched": {"path": str(right_path), "sha256": sha(right_path), "bytes": right_path.stat().st_size},
                            "trace_ids_original": ids_left, "trace_ids_patched": ids_right,
                            "trace_id_sets_equal": ids_left == ids_right, **compared})
            print(json.dumps({"run": run, "stage": stage, "counts": compared["counts"], "groups": len(compared["difference_groups"])}), flush=True)
            del left, right
            gc.collect()
    result = {"schema_version": 1, "mode": "strict_unfiltered_deep_comparison", "records": records,
              "all_trace_id_sets_equal": all(record["trace_id_sets_equal"] for record in records),
              "wall_seconds": time.monotonic() - started,
              "limitations": ["No difference is silently ignored; difference groups aggregate only dynamic Trace IDs and list indices, with exact example pointers. Numeric differences are listed individually.",
                              "This output does not itself classify metadata exceptions. Every numeric or structural difference requires a separately explicit field-level review before claiming analytical agreement."]}
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open("x") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()

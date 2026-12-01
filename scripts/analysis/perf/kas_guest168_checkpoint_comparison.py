"""Match bare-build Checkpoint spans against the completed Guest requests."""

from collections import defaultdict
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys


ROOT = Path(sys.argv[1])
LOGS = Path(sys.argv[2])
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / "gpair6"))

from log_phases import owns, rpc_blocks, stage, time_ns
from trace_upload import duration, member


def sha(name):
    return sha256((ROOT / name).read_bytes()).hexdigest()


def read(name):
    return json.loads((ROOT / name).read_bytes())


def verify_run(summary, core):
    assert (ROOT / "terminal").read_text().strip() == "bench=0 cleanup=0"
    assert (ROOT / "controller-terminal").read_text().strip() == "reduce=1"
    assert summary["status"] == "PASS" and summary["kas_by_variant"] == core.REVISIONS
    assert summary["pairs_planned"] == summary["pairs_complete"] == core.P == 16
    assert summary["original_config_preserved"] and summary["original_provider_idle"]
    assert summary["reclaimed_trial_caches"] == 32 and not summary["cache_reclaim_errors"]
    assert set(summary["cache_medium_by_pair"].values()) == {"xfs"}
    assert (summary["objects"], summary["verified_raw_bytes"], summary["file_bytes"]) == (24, 1817165233, 4 << 20)
    assert summary["artifact_manifest_sha256"] == read("previous-windows.json")["fixed_input_sha256"]
    assert read("backend-exit.json") == {
        "status": "PASS", "backend_controllers_gone": 2, "data_roles_gone": 4, "postgres_gone": True
    }
    assert read("catalog-plan-proof.json") == {"plan_cache_mode": "force_generic_plan", "synchronous_commit": "on"}
    assert summary["catalog_plan"] == "force_generic_plan"
    assert summary["pgx_query_exec_mode"] == "cache_statement" and summary["pool_min_idle_conns"] == 2
    assert summary["yr_client_fd_prewarm"] == 0 and summary["trial_profile_mount"] == "/home"
    build = Path("/home/worktrees/kas-guest-catalog-build167")
    receipt = (build / "artifacts.sha256").read_bytes()
    assert sha256(receipt).hexdigest() == summary["artifact_receipt_sha256"]
    pins = dict(reversed(line.split()) for line in receipt.decode().splitlines())
    assert summary["orchestrator_sha256_by_variant"] == {
        "baseline": pins["current/orchestrator"], "borrowed": pins["release/orchestrator"]
    }
    assert {mode: {int(pair) for pair, found in summary["variant_by_pair"].items() if mode == found}
            for mode in core.COHORTS} == {mode: set(indices) for mode, indices in core.COHORTS.items()}
    rows = summary["rows"]
    writes = summary["snapshot_write"]
    assert len(rows) == 64 and len(writes) == 32
    assert all(r["orchestrator_sha256"] == summary["orchestrator_sha256_by_variant"][r["variant"]] for r in rows + writes)
    assert all(r["correct"] and r["cleanup"] and r["bytes"] == core.MIB and r["sha256"] == summary["file_sha256"]
               and r["complete_ns"] == r["create_ns"] + r["connect_ns"] + r["file_read_ns"] for r in rows)
    assert all(w["byte_correct"] and w["snapshot_cleanup"] and w["logical_file_bytes"] == core.MIB for w in writes)
    fresh = [r for r in rows if r["phase"] == "fresh_frontend"]
    reused = [r for r in rows if r["phase"] == "reused_frontend_new_vm"]
    assert len(fresh) == len(reused) == 32
    assert all(r["start_plus_read_ns"] == r["frontend_start_ns"] + r["complete_ns"] for r in fresh)
    witness = {(r["pair"], r["provider"]): r["fresh_ready_sha256"] for r in fresh}
    assert len(witness) == len(set(witness.values())) == 32
    assert all(r["fresh_ready_sha256"] == witness[r["pair"], r["provider"]] for r in reused)
    maps = read("shared-memfd-observation.json")
    assert maps["status"] == "PASS" and set(maps["witnesses"]) == set(core.REVISIONS)
    for arm, proof in maps["witnesses"].items():
        assert proof["kas"] == core.REVISIONS[arm] and len(proof["shared_memfd_files"]) == 16
        assert proof["elf_sha256"] == summary["orchestrator_sha256_by_variant"][arm]
    return fresh, reused, writes


def checkpoints(writes):
    traces = defaultdict(list)
    digest = sha256()
    with (ROOT / "spans.jsonl").open("rb") as source:
        for line in source:
            digest.update(line)
            span = json.loads(line)
            traces[span["trace"]].append(span)
    roots = [span for spans in traces.values() for span in spans if span["name"] == "sandbox-checkpoint"]
    assert len(roots) == len(writes)
    seen = set()
    rows = []
    for write in writes:
        pair, provider = write["pair"], write["provider"]
        profile = f"gion168-{pair:02d}-" + {"yuanrong": "yr", "mooncake": "mc"}[provider]
        profile_meta = read(f"{profile}-written.json")
        logs = (LOGS / profile / "logs" / "orchestrator.log").read_bytes()
        block, = rpc_blocks(logs.decode().splitlines(), "Checkpoint")
        assert owns(block, profile_meta["source_id"])
        lower, upper = time_ns(block[0]) - 5_000_000, time_ns(block[-1]) + 5_000_000
        root, = (s for s in roots if lower <= s["start_ns"] < s["end_ns"] <= upper)
        assert root["trace"] not in seen
        seen.add(root["trace"])
        spans = traces[root["trace"]]
        pause = member(spans, "sandbox-snapshot")
        fc = member(spans, "create-snapshot-fc")
        load = member(spans, "load-snapshot")
        ready, _ = stage(block, "wait envd ready cost")
        envd = time_ns(ready)
        assert (root["start_ns"] <= pause["start_ns"] <= fc["start_ns"] < fc["end_ns"] <= pause["end_ns"]
                <= load["start_ns"] < load["end_ns"] <= envd <= root["end_ns"])
        assert all(s["name"] != "checkpoint-sync-upload" for s in spans)
        stages = {
            "outside_handler_ns": write["snapshot_ns"] - duration(root),
            "before_snapshot_ns": pause["start_ns"] - root["start_ns"],
            "firecracker_api_ns": duration(fc),
            "snapshot_other_ns": duration(pause) - duration(fc),
            "resume_to_envd_ns": envd - pause["end_ns"],
            "envd_to_handler_end_ns": root["end_ns"] - envd,
        }
        assert min(stages.values()) >= 0 and sum(stages.values()) == write["snapshot_ns"]
        rows.append({"pair": pair, "provider": provider, "order_position": write["order_position"],
                     "total_ns": write["snapshot_ns"], **stages, "orchestrator_log_sha256": sha256(logs).hexdigest()})
    return digest.hexdigest(), rows


def main():
    spec = spec_from_file_location("run_comparison", ROOT / "compare-core.py")
    core = module_from_spec(spec)
    spec.loader.exec_module(core)
    summary = read("summary.json")
    fresh, reused, writes = verify_run(summary, core)
    trace, rows = checkpoints(writes)
    comparisons = [
        core.check_timing(fresh, ("frontend_start_ns", "complete_ns", "start_plus_read_ns"), "fresh_frontend"),
        core.check_timing(reused, ("complete_ns",), "reused_frontend_new_vm"),
        core.check_timing(writes, ("snapshot_ns",), "snapshot_write"),
    ]
    print(json.dumps({
        "status": "PASS", "pairs": 16, "restores": 64, "snapshots": 32, "source": core.REVISIONS,
        "summary_sha256": sha("summary.json"), "trace_file_sha256": trace,
        "checkpoint_rows": rows, "comparisons": comparisons, "sync_upload_span_count": 0,
    }, indent=2))


if __name__ == "__main__":
    main()

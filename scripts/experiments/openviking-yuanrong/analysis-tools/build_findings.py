#!/usr/bin/env python3
"""Combine the six completed formal repeats and their independent measurements."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import statistics

from review_callbacks import analyze


def load(path):
    return json.loads(path.read_text())


def build(root):
    runs, app_rows, correctness, diagnostic_rows, sources = [], [], [], [], []
    for mode in ("off", "dynamic"):
        for repeat in (1, 2, 3):
            name = f"perf02-{mode}-r{repeat:02d}"
            run_root = root / "analysis-inputs" / name
            review = analyze(run_root)
            review.update(mode=mode, repeat=repeat)
            runs.append(review)
            work = run_root / "workload"
            summary = load(work / "summary.json")
            app_rows.extend({"run": name, "mode": mode, "repeat": repeat, **row} for row in summary["rows"])
            mutations = load(work / "mutation-checks.json")
            acceptance = load(work / "cache-acceptance.json")
            correctness.append({"run": name, "application_attempts": summary["total_attempts"],
                                "application_errors": summary["errors"], "stable_query_mismatches": summary["mismatches"],
                                "strict_mutations": [{"check": row["check"], "status": row["status"]} for row in mutations],
                                "cache_acceptance_valid": acceptance.get("valid"),
                                "telemetry": load(run_root / "monitor/monitor.receipt.json")})
            for p in sorted((work / "mutation-mismatches").glob("*.json")):
                diagnostic = load(p)
                diagnostic_rows.append({"run": name, **{key: diagnostic.get(key) for key in ("operation", "strict_immediate_check", "polls", "converged_after_ns")}})
            for p in sorted(run_root.rglob("*.json")):
                sources.append({"run": name, "file": str(p.relative_to(run_root)), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()})
    rankings = []
    for concurrency in (1, 4, 16):
        observed = []
        for run in runs:
            if run["mode"] != "dynamic":
                continue
            cohort = next(row for row in run["cohorts"] if row["phase"] == "warm" and row["concurrency_setting"] == concurrency)
            if len(cohort["callbacks"]) != 1 or cohort["callbacks"][0]["operation"] != "hget":
                raise ValueError("Unexpected callback mix; review before applying hget interpretation")
            callback = cohort["callbacks"][0]
            phases = callback["phase_means_us"]
            observed.append({"run": run["run"], "callbacks": callback["callbacks"],
                             "mean_duration_us": callback["mean_duration_us"],
                             "ranked_phases": [{"phase": k, "mean_us": v,
                                                "share_of_summed_callback_duration": callback["phase_share_of_summed_callback_duration"][k]}
                                               for k, v in sorted(phases.items(), key=lambda item: -(item[1] or 0))]})
        rankings.append({"concurrency_setting": concurrency, "repeats": observed,
                         "dominant_consistent_across_repeats": len({r["ranked_phases"][0]["phase"] for r in observed}) == 1,
                         "mean_duration_repeat_min_us": min(r["mean_duration_us"] for r in observed),
                         "mean_duration_repeat_max_us": max(r["mean_duration_us"] for r in observed)})
    repeat_latency = []
    grouped = defaultdict(list)
    for row in app_rows:
        if row["phase"] == "warm":
            grouped[row["mode"], row["concurrency"], row["operation"]].append(row)
    for (mode, concurrency, operation), rows in sorted(grouped.items()):
        repeat_latency.append({"mode": mode, "concurrency": concurrency, "operation": operation,
                               "samples_per_repeat": [r["successes"] for r in rows],
                               "p50_ms_per_repeat": [r["p50_ms"] for r in rows],
                               "p99_ms_per_repeat": [r["p99_ms"] for r in rows],
                               "median_of_repeat_p50_ms": statistics.median(r["p50_ms"] for r in rows),
                               "median_of_repeat_p99_ms": statistics.median(r["p99_ms"] for r in rows),
                               "tail_support": "weak: only100successfulcalls per operation in eachrepeat" if concurrency == 1 else "finite fixed-count sample; no confidence interval estimated"})
    historical = load(root / "reference-tools/evidence/f1-reproduction.json")
    http = load(root / "http-evidence/http-summary.json")
    result = {"schema_version": 1, "status": "executed_with_findings", "matrix": "perf02", "repeats_per_mode": 3,
            "scope": {"corpus": "512Markdownfiles×4096bytes across16groups plus empty/binary fixtures",
                      "topology": "single host, local filesystem content, currentOVbinding + experimental serialized whole-state dynamicplugin + samehostDS0.10.1",
                      "tracing": "full configured Trace+VLOG+provider audit enabled", "exclusive_hardware": False,
                      "product_peak_or_general_superiority_claim": False,
                      "versions": {"openviking": "b8e88959f3ab437b4d08514eceaa7221cca470dc", "datasystem": "5693607ffadabd4a450e3bceca93ee7373d8defd"}},
            "top_findings": [
                {"id": "current-http-e2e", "state": "observed", "text": "真实当前OV服务完成19个文件路由请求与3步上传/parse/embed/index/find，模型API为确定性本地fixture；不作模型质量或性能比较。", "filesystem_requests": http["filesystem"]["requests"], "semantic_requests": http["semantic"]["requests"], "retrieved_resources": http["semantic"]["retrieved_resources"]},
                {"id": "historical-f1", "state": "observed_strict_failure", "text": "历史参考分支两binding同namespace：writer经RAGFS递归删除后磁盘文件与目录均不存在，reader仍返回old-v1。与当前主干查询异步失效分开。", "source_sha": historical["source_sha"], "backend_file_absent": historical["backend_file_absent"], "backend_dir_absent": historical["backend_dir_absent"], "strict_validation": historical["strict_validation_status"]},
                {"id": "current-strict-mutation", "state": "observed_strict_failure", "text": "三个dynamic重复均有tree/ls写后立即查询不一致；诊断轮询随后收敛，原严格失败保留。稳定查询10510次/Run零运行错误与零mismatch不能覆盖写后一致性门禁。", "diagnostics": diagnostic_rows},
                {"id": "prototype-bottleneck", "state": "observed_and_source_backed", "text": "三个重复均在c1以整状态decode为主，c4/c16以本地Provider锁等待为主。暖查询hget每次获取owner和398272-byte整状态再解析；这是本实验适配器的结构成本，不是DataSystem通用性能上限。"},
            ],
            "correctness": correctness, "callback_phase_rankings": rankings, "run_reviews": runs,
            "application_latency_rows": app_rows, "repeat_latency_summary": repeat_latency,
            "sdk_phase_pipeline_status": "pending official sealed publication; no SDK phase values substituted",
            "limitations": [
                "Only perf02's six terminal runs count as formal repeats; interrupted perf01 is retained separately and excluded.",
                "Mutation checks and their diagnostic polls are outside the stable-query latency population. Later convergence does not turn strict immediate failure into pass; convergence timestamps include poll delay and query time, not pure invalidation latency.",
                "Cold is namespace first-touch through sequential query types, not five independently cold requests; oracle has already read content and OS page cache was not flushed.",
                "Each warm operation has100/400/1600 successes per repeat at configuredc1/4/16. P99 atn100 has roughlyone tail observation; repeatedP99 medians are not pooledP99 and no tail confidence bound is established.",
                "Application duration_ns includes binding argument/result conversion and GIL reacquisition; it is not pure Rust/SDK time. Per-cohort interval overlap is measured, but request intervals can overlap while waiting. Configured threadcount and CPUquota do not prove simultaneous CPU execution or exclusive hardware.",
                "lock_wait_us includes entry wallclock/pid/tid bookkeeping before acquiring the mutex; label entry/lockwait rather than purekernelwait.",
                "Phase shares divide summed callback phases by summed callback duration for the samecallback population. They never divide by applicationP50/P99. Callback audit excludes its laterJSONflush.",
                "Warmhget unconditionally issues exactly2SDKGet calls by currentplugin source; positive timer-scope counts elsewhere omit providercreate/close and untimedHealthCheck. SDK API calls, RPCs, traces, callbacks and applicationcalls are distinct denominators.",
                "Resource deltas cover only sampled portions insidecohorts; sampledmemory.current is not acohortpeak. Unrelated host workloads were not stopped.",
                "Currentwarmquery results compare localbackendRAGFS against thisspecificremoteKVadapter on thisspecificcorpus. Do not infer DataSystem general superiority/inferiority, production cost, distributedHA or DFS behavior.",
                "HTTP modelsfixture establishes routing/contracts only; tokenusage placeholders and deterministicvectors provide no RAG/modelquality evidence.",
            ], "sources": sources}
    sdk_path = root / "analysis-output/sdk-observed-phases-v2.json"
    if sdk_path.is_file():
        sdk = load(sdk_path)
        result["sdk_phase_pipeline_status"] = "original pipeline failed suite; all6Run stage models validated; explicit partial stage extraction available"
        result["sdk_phase_summary"] = {"file": sdk_path.name, "sha256": hashlib.sha256(sdk_path.read_bytes()).hexdigest(),
                                       "rows": len(sdk["rows"]), "pipeline_valid": sdk["pipeline_valid"],
                                       "suite_status": sdk["suite_status"], "source": sdk["source"]}
        ledger = []
        for repeat in (1, 2, 3):
            run = f"perf02-dynamic-r{repeat:02d}"
            with (root / "analysis-inputs" / run / "workload/provider-callbacks.jsonl").open() as stream:
                callbacks = [json.loads(line) for line in stream if line.strip()]
            owner = sum(r["owner_get_us"] > 0 for r in callbacks)
            state = sum(r["state_get_us"] > 0 for r in callbacks)
            sets = sum(r["state_set_us"] > 0 for r in callbacks)
            measured = {r["operation"]: r for r in sdk["rows"] if r["run"] == run and r["phase"] == "client_access.trace_max"}
            ledger.append({"run": run, "audited_callback_count": len(callbacks),
                           "callback_timed_owner_Get": owner, "callback_timed_state_Get": state,
                           "create_untimed_Get_from_source": 3, "close_untimed_Get_from_source": 1,
                           "expected_total_Get_from_source_and_audit": owner + state + 4,
                           "observed_Get_Traces": measured["DS_KV_CLIENT_GET"]["samples"],
                           "callback_timed_state_Set": sets, "create_owner_NX_Set_from_source": 1,
                           "expected_total_Set_from_source_and_audit": sets + 1,
                           "observed_Set_Traces": measured["DS_KV_CLIENT_SET"]["samples"],
                           "close_Delete_from_source": 1, "observed_Delete_Traces": measured["DS_KV_CLIENT_DELETE"]["samples"],
                           "Get_trace_p50_us": measured["DS_KV_CLIENT_GET"]["p50_us"],
                           "Get_trace_p99_us": measured["DS_KV_CLIENT_GET"]["p99_us"],
                           "Set_trace_p50_us": measured["DS_KV_CLIENT_SET"]["p50_us"],
                           "Set_trace_p99_us": measured["DS_KV_CLIENT_SET"]["p99_us"]})
        result["sdk_access_ledger"] = ledger
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--lab-root", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    result = build(a.lab_root)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open("x") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    print(json.dumps({"output": str(a.output), "runs": len(result["run_reviews"]), "status": result["status"]}))


if __name__ == "__main__":
    main()

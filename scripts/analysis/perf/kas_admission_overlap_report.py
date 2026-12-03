"""Render verified Guest, cache, and catalog fragments for the KAS review report."""

import argparse
from collections import Counter, defaultdict
from contextlib import redirect_stdout
from hashlib import sha256
from html import escape
from html.parser import HTMLParser
from io import StringIO
import json
from math import ceil
from pathlib import Path
from random import Random
from statistics import median


BASE = "95078042fb73e32c2ac8e1b2c6b09a27d0c08dff"
HEAD = "f24ce0d5aea2464662d838c3fed4480e7906f673"
POOL = "11f6f36de8968cc1b332d7b4d28c745b87764f83"
PARALLEL_WARMUP = "539af5ff2ebff829fbacb951d95f195946b178c0"
PUBLICATION_LOCK = "610861b6b52aaa644b60c3c124ae39cf6005b3ab"
REBASE_BASE = "5990416b55b10f6ac549c231580e5a59a81be527"
REBASE_PERF = "38444389fc488fc7150e31b3dcb676b907101f75"
PUBLISH_RELEASE = "96a23147e8cadc6a66cfa5454fcc3eae2b28c065"
FILE_INVENTORY = "4e76a6e1f5e5aa2193704af7dbca9d80beea95b9"
TWO_PARTS = "6e2c55b70da1e8d750b3757e70d5c2c739500a3b"
RANGE_OPEN_BATCH = "24844c5371fd8aaa732e388500d23a5b1f78ffeb"
SIDES = ("yuanrong", "mooncake")
ARMS = ("baseline", "borrowed")
GUEST_CASES = (
    ("前端启动至完整读回", "fresh_frontend", "start_plus_read_ns"),
    ("复用前端恢复至完整读回", "reused_frontend_new_vm", "complete_ns"),
    ("快照 API", "snapshot_write", "snapshot_ns"),
    ("同步上传", "snapshot_write", "upload_ns"),
    ("新快照空缓存读回", "snapshot_write", "cold_restore_ns"),
)
CACHE_CASES = (
    (32, 8, "32 KiB 整读 · 并发 8"),
    (4096, 1, "4 MiB 写入 · 并发 1"),
    (16384, 8, "16 MiB 文件写入 · 并发 8"),
)
STAGES = (
    ("snapshot_prepare_ns", "编排器快照准备"),
    ("wait_for_envd_ns", "等待 envd"),
    ("prefetch_read_ns", "读取预取记录"),
    ("local_metadata_ns", "前端本地元数据更新"),
    ("sync_upload_ns", "适配层及后端同步上传"),
    ("upload_finish_ns", "通知上传完成"),
)
CREATE_STAGES = (
    ("complete_ns", "空缓存恢复总耗时"),
    ("rpc_ns", "编排器 Create RPC"),
    ("rootfs_path_ns", "取得 NBD rootfs 路径"),
    ("load_snapshot_ns", "Firecracker 载入快照"),
    ("ready_after_mmds_ns", "MMDS 设置完成至 envd 就绪"),
)
READINESS_SPANS = (
    ("chunk.fetch", "就绪前的分块读取覆盖"),
    ("read", "就绪前的缓存读取覆盖"),
)
HTTP_READ_CASES = (
    ("fresh_frontend", "新前端恢复"),
    ("reused_frontend_new_vm", "复用前端恢复"),
    ("written_snapshot_readback", "新快照空缓存恢复"),
)
HTTP_READ_STAGES = (
    ("file_read_ns", "文件请求总耗时"),
    ("request_setup_ns", "准备请求"),
    ("response_header_wait_ns", "等待响应头"),
    ("response_body_and_sdk_return_ns", "响应体至 SDK 返回"),
)
PHASE_NAMES = dict(STAGES, outside_handler_ns="Checkpoint handler 外", resume_before_or_after_wait_ns="恢复其他流程",
                   envd_upgrade_ns="envd 升级", inline_metadata_ns="内联预取记录更新",
                   preupload_other_ns="上传前其余流程", postupload_other_ns="上传后其余流程")


def read(root, file):
    return json.loads((root / file).read_bytes())


def verify(root, *receipts):
    for receipt in receipts:
        for line in (root / receipt).read_text().splitlines():
            digest, name = line.split()
            assert sha256((root / name).read_bytes()).hexdigest() == digest


def paired(pair, higher=False):
    yr, mc = pair
    color = "" if yr == mc else "split-ok" if (yr > mc) == higher else "split-bad"
    return f'<span class="{color}">{yr:,.2f}</span> / {mc:,.2f}'


def table(columns, rows):
    heads = "".join(f'<th scope="col">{escape(c)}</th>' for c in columns)
    body = "".join(f'<tr><th scope="row">{escape(name)}</th>'
                   + "".join(f"<td>{cell}</td>" for cell in values) + "</tr>" for name, *values in rows)
    return f'<div class="split-scroll" tabindex="0"><table><thead><tr>{heads}</tr></thead><tbody>{body}</tbody></table></div>'


def chart(anchor, data, default, revisions=(BASE, HEAD), names=("基线", "候选"), *, category_labels=None):
    options = "".join(f'<option{" selected" if name == default else ""}>{escape(name)}</option>' for name in data)
    categories = json.dumps(category_labels or [f"{r[:7]} {name}" for r, name in zip(revisions, names)],
                            ensure_ascii=False)
    return f'''<div class="split-controls"><label for="{anchor}-case">场景</label><select id="{anchor}-case">{options}</select>
<label for="{anchor}-metric">指标</label><select id="{anchor}-metric"></select></div>
<figure><div class="split-chart" id="{anchor}-chart" style="height:320px" role="img" aria-label="元戎与同组 Mooncake 对比"></div>
<figcaption>元戎较快标绿，较慢标红。配对数和时延见下表。</figcaption></figure>
<script>
(() => {{
  const id={json.dumps(anchor)}, data={json.dumps(data, ensure_ascii=False)};
  function init() {{
    const node=document.getElementById(id+'-chart');
    const scene=document.getElementById(id+'-case'), metric=document.getElementById(id+'-metric');
    if (!window.echarts) {{ node.textContent='数据见表。'; return; }}
    const view=echarts.init(node);
    function draw() {{
      const {{pairs,unit,higher}}=data[scene.value][metric.value];
      const series=['元戎','Mooncake'].map((name,i)=>({{name,type:'bar',data:pairs.map(([y,m])=>({{
        value:i ? m : y,
        itemStyle:{{color:i ? '#a8b4c4' : y===m ? '#64748b' : (y>m)===higher ? '#15803d' : '#b91c1c'}}
      }}))}}));
      view.setOption({{legend:{{}},grid:{{top:45,left:80,right:18,bottom:37}},
        tooltip:{{trigger:'axis',valueFormatter:v=>v.toFixed(2)+' '+unit}},
        xAxis:{{type:'category',data:{categories}}},
        yAxis:{{type:'value',name:unit}},series}},true);
    }}
    function choose() {{
      const labels=Object.keys(data[scene.value]), previous=metric.value;
      metric.replaceChildren(...labels.map(label=>new Option(label,label)));
      const defaultLabel=labels.includes('p95') ? 'p95' : labels[0];
      metric.value=labels.includes(previous) ? previous : defaultLabel;
      draw();
    }}
    choose(); scene.addEventListener('change',choose); metric.addEventListener('change',draw);
    if (window.ResizeObserver) new ResizeObserver(()=>view.resize()).observe(node);
    else window.addEventListener('resize',()=>view.resize());
  }}
  if (document.readyState==='complete') init(); else window.addEventListener('load',init,{{once:true}});
}})();
</script>'''


def series(pairs, unit="ms", higher=False):
    return {"pairs": pairs, "unit": unit, "higher": higher}


def firecracker_report(root):
    assert (root / "terminal").read_text().strip() == "bench=0 cleanup=0"
    assert (root / "controller-terminal").read_text().strip() == "reduce=0"
    verify(root, "results.sha256", "security-preflight.sha256")
    summary_digest = sha256((root / "summary.json").read_bytes()).hexdigest()
    guest = read(root, "comparison.json")
    dirty = read(root, "dirty-phases.json")
    http = read(root, "http-phases.json")
    assert all(r["status"] == "PASS" and r["summary_sha256"] == summary_digest for r in (guest, dirty, http))
    assert guest["pairs"] == dirty["pairs"] == 16 and guest["restores"] == 64
    assert guest["snapshots"] == guest["cold_snapshots"] == dirty["requests"] == 32 and http["readbacks"] == 96
    assert guest["source"] == dict.fromkeys(ARMS, PARALLEL_WARMUP)
    fc = read(root, "firecracker-assets.json")
    assert guest["firecracker_sha256_by_variant"] == {arm: fc[arm]["sha256"] for arm in ARMS}
    assert len(set(guest["firecracker_sha256_by_variant"].values())) == 2
    witness = read(root, "shared-memfd-observation.json")
    assert witness["status"] == "PASS" and set(witness["witnesses"]) == set(ARMS)
    assert read(root, "security-preflight.json")["thread_classes"] == ["api", "vcpu", "vmm"]

    comparisons = {r["case"]: r for r in guest["comparisons"]}
    phases = (
        ("Firecracker 读取脏页", "dirty_ns"), ("编排器快照准备", "prepare_ns"),
        ("VMM 创建快照", "vmm_create_ns"), ("内存差量导出", "memory_export_ns"),
        ("rootfs 差量导出", "rootfs_export_ns"),
    )
    comparisons["snapshot_preparation"] = dirty["timings"]
    data, tables = {}, []
    for cases in (GUEST_CASES, tuple((label, "snapshot_preparation", key) for label, key in phases)):
        rows = []
        for label, case, key in cases:
            block = comparisons[case]
            arms = [block["cohorts"][arm][key] for arm in ARMS]
            assert all(arm[side]["n"] == 8 for arm in arms for side in SIDES)
            intervals = [arm["paired_ratio_bootstrap_95"] for arm in arms]
            effect = block["ratio_of_paired_ratios"][key]
            values = {metric: [[arm[side][f"{metric}_ms"] for side in SIDES] for arm in arms]
                      for metric in ("p50", "p95", "max")}
            data[label] = {metric: series(pairs) for metric, pairs in values.items()}
            rows.append((label, *(paired(pair) for metric in ("p50", "p95") for pair in values[metric]),
                         *(f"[{lo:.3f}, {hi:.3f}]" for lo, hi in intervals),
                         f'{effect["estimate"]:.3f} [{effect["ci95"][0]:.3f}, {effect["ci95"][1]:.3f}]'))
        tables.append(table(("场景", "原版 p50（ms）", "批量版 p50（ms）", "原版 p95（ms）", "批量版 p95（ms）",
                             "原版元戎/Mooncake 配对区间", "批量版元戎/Mooncake 配对区间", "批量版相对原版的比值变化"), rows))

    anchor = "candidate-firecracker-dirty-batch"
    print(f'''<section aria-labelledby="{anchor}">
<h4 id="{anchor}">Firecracker 批量读脏页的 Guest 端到端对照</h4>
<p>16 对按原版、批量版、批量版、原版重复四组。每对两边使用相同的 Firecracker 和 <code>539af5f</code> 编排器。元戎与 Mooncake 各 1 个数据实例和 12 GiB 容量，使用同一组 24 个输入制品、XFS 缓存，元戎目录保持 8 条空闲连接及同步提交。</p>
<p>64 次原制品恢复和 32 次新快照空缓存读回均逐字节正确。实际 Firecracker 由宿主 PID、设备号、inode 和构建摘要验证，两档元戎都取得共享 memfd 证据。</p>
{chart(anchor, data, "快照 API", ("80183d8", "8b5f3e1"), ("原版", "批量版"))}
<p>表内时延为元戎 / Mooncake。各档只有 8 对，经验 p95 与最大值相同。最后一列按四个实验组重采样，衡量元戎相对同组 Mooncake 的时延比如何随 Firecracker 版本变化。低于 1 表示元戎相对改善。</p>
{tables[0]}
<details><summary>Firecracker 与编排器快照准备分段</summary>
{tables[1]}
<p>脏页扫描位于快照准备内。各阶段按其本身样本计算分位数。</p>
</details>
</section>''')


def guest_p95_effects(summary, upload, draws=10000):
    count = summary["pairs_complete"]
    assert count >= 4 and count % 4 == 0
    order = [summary["variant_by_pair"][str(i)] for i in range(1, count + 1)]
    assert order == ["baseline", "borrowed", "borrowed", "baseline"] * (count // 4)
    blocks = [tuple(range(i+1, i+5)) for i in range(0, count, 4)]
    rng = Random(190)
    resampled = [rng.choices(blocks, k=len(blocks)) for _ in range(draws)]

    def rank(values, percentile):
        return sorted(values)[ceil(percentile * len(values)) - 1]

    def effects(indexed, block_order):
        gaps = []
        for positions in ((0, 3), (1, 2)):
            ids = [block[position] for block in block_order for position in positions]
            yr, mc = (rank([indexed[pair, side] for pair in ids], .95) for side in SIDES)
            gaps.append((yr-mc)/1e6)
        baseline, candidate = gaps
        return candidate, candidate - baseline

    results = {}
    for label, case, field in GUEST_CASES:
        if field == "upload_ns":
            source, field = upload["rows"], "sync_upload_ns"
        elif case == "snapshot_write":
            source = summary["snapshot_write"]
        else:
            source = [row for row in summary["rows"] if row["phase"] == case]
        indexed = {(r["pair"], r["provider"]): r[field] for r in source if r["pair"] <= count}
        assert len(indexed) == 2 * count
        observed = effects(indexed, blocks)
        distributions = zip(*(effects(indexed, sample) for sample in resampled))
        results[label] = {name: (point, rank(values, .025), rank(values, .975))
                          for name, point, values in zip(("candidate", "change"), observed, distributions)}
    return results


def guest_input(root):
    assert (root / "terminal").read_text().strip() == "bench=0 cleanup=0"
    assert (root / "controller-terminal").read_text().strip() == "reduce=0"
    verify(root, "results.sha256", "independent-results.sha256")
    results, controls, summary, cold, maps, upload = (
        read(root, name) for name in ("comparison.json", "control-phases.json", "summary.json",
                                      "cold-replay.json", "shared-memfd-observation.json", "upload-phases.json"))
    assert results["status"] == controls["status"] == cold["status"] == maps["status"] == "PASS"
    assert results["source"] == controls["source"] == dict(zip(ARMS, (BASE, HEAD)))
    assert results["summary_sha256"] == controls["summary_sha256"] == cold["summary_sha256"]
    assert results["summary_sha256"] == sha256((root / "summary.json").read_bytes()).hexdigest()
    assert controls["upload_phases_sha256"] == sha256((root / "upload-phases.json").read_bytes()).hexdigest()
    assert results["pairs"] == controls["pairs"] == 40 and results["restores"] == summary["reclaimed_trial_caches"] == 160
    assert results["snapshots"] == results["cold_snapshots"] == len(cold["cold_readbacks"]) == 80
    assert summary["file_bytes"] == 4 << 20 and summary["objects"] == 24 and results["inline_prefetch_reads"] == 0
    assert set(maps["witnesses"]) == set(ARMS)
    for arm, witness in maps["witnesses"].items():
        assert witness["kas"] == results["source"][arm] and witness["shared_memfd_files"]
        assert witness["elf_sha256"] == summary["orchestrator_sha256_by_variant"][arm]
    config = read(root, "live-config.json")
    assert config["status"] == "PASS" and config["run"] == "gion190"
    assert config["ready_sha256"] == sha256((root / "ready.json").read_bytes()).hexdigest()
    assert config["catalog_plan"] == results["plan_proof"] and config["yr_client_fd_prewarm"] == 0
    device = read(root, "device-context.json")
    assert device["pairs"] == 40 and len(device["rows"]) == 80
    assert device["summary_sha256"] == results["summary_sha256"] and device["trace_sha256"] == upload["trace_file_sha256"]
    cold_rows = cold["cold_readbacks"]
    assert all(sum(row["stages_ns"].values()) == row["elapsed_ns"] for row in cold_rows)
    create = read(root, "cold-create-context.json")
    assert create["run_status"] == "PASS" and create["variant"] == "borrowed"
    assert create["summary_sha256"] == results["summary_sha256"] and create["trace_sha256"] == upload["trace_file_sha256"]
    creates = {(r["pair"], r["provider"]): r for r in create["cold_creates"]}
    assert len(create["cold_creates"]) == len(creates) == len(cold_rows)
    for receipt in cold_rows:
        row = creates[receipt["pair"], receipt["provider"]]
        assert row["variant"] == receipt["variant"] and row["complete_ns"] == receipt["elapsed_ns"]
        assert row["create_ns"] == receipt["stages_ns"]["create_ns"]
    for side in SIDES:
        row = creates[create["pair"], side]
        assert row["variant"] == create["variant"]
        assert all(row[key] == value for key, value in create["rows"][side].items())
    reused = read(root, "reused-file-trace-context.json")
    assert reused["summary_sha256"] == results["summary_sha256"] and len(reused["pairs"]) == 2
    expected = {(r["pair"], r["provider"]): r for r in summary["rows"]
                if r["phase"] == "reused_frontend_new_vm" and r["variant"] == "borrowed"}
    slow_reads = {(r["pair"], r["provider"]): r for r in reused["rows"]}
    assert len(reused["rows"]) == len(slow_reads) == 4
    assert set(slow_reads) == {(p, side) for p in reused["pairs"] for side in SIDES}
    for key, row in slow_reads.items():
        assert all(row[field] == expected[key][field] for field in ("create_ns", "file_read_ns"))
        assert 0 <= row["cache_span_union_ns"] <= row["post_create_pre_delete_ns"]
    native = read(root, "native-buffer-verification.json")
    assert native["status"] == "PASS" and native["source"] == HEAD
    assert native["bytes"] == summary["file_bytes"] == 4 << 20
    return results, controls, summary, maps, upload, config, device, cold_rows, create, reused, native


def cold_create_metrics(create):
    outlier = [create["rows"][side] for side in SIDES]
    records = [[[row for row in create["cold_creates"] if row["variant"] == arm and row["provider"] == side]
                for side in SIDES] for arm in ARMS]
    assert all(len(rows) == 20 for group in records for rows in group)
    charts, table_rows, coverage = {}, [], []
    span_fields = dict(READINESS_SPANS)
    for field, label in CREATE_STAGES + READINESS_SPANS:
        is_span = field in span_fields

        def milliseconds(row):
            value = row["spans"].get(field, {}).get("in_readiness_ns", 0) if is_span else row[field]
            return value / 1e6

        groups = [[sorted(map(milliseconds, rows)) for rows in group] for group in records]
        metrics = {"p50": series([[median(v) for v in group] for group in groups]),
                   "p95": series([[v[ceil(.95 * len(v)) - 1] for v in group] for group in groups])}
        if field != "complete_ns":
            charts[f"空缓存 · {label}"] = metrics
        table_rows.append((label, *(paired(metrics[q]["pairs"][i]) for i in range(2) for q in ("p50", "p95")),
                           paired(list(map(milliseconds, outlier)))))
        if is_span:
            coverage.append((label, *(" / ".join(str(sum(v > 0 for v in samples)) for samples in group)
                                      for group in groups)))
    return charts, table_rows, coverage


def guest_topology(config, shared):
    yr, mc = (config["deployment"][side] for side in ("yr", "mc"))
    assert set(yr["roles"]) == {"coordinator", "worker-0"} and set(mc["roles"]) == {"master", "pool-0"}
    assert yr["capacity_bytes"] == mc["capacity_bytes"] == 12 << 30
    return f'''<figure aria-label="天梯同节点 Guest 读写部署">
<div class="split-layers">
<div class="split-layer"><strong>Guest ×1</strong>Firecracker 恢复虚机，envd 读回 4 MiB 校验文件。</div>
<div class="split-layer"><strong>编排器 ×1</strong>写入快照制品。恢复时从对应后端按范围读取，填入该前端的 XFS mmap 缓存。</div>
<div class="split-layer"><strong>元戎 worker ×1</strong>编排器 SDK 经本机 UDS 使用共享缓冲区。Coordinator ×1 管理数据路由，PostgreSQL ×1 持久化目录。</div>
<div class="split-layer"><strong>Mooncake pool ×1</strong>同台主机上使用 Store TCP 路径。Master ×1 管理载荷位置。</div>
</div>
<figcaption>天梯裸机各后端轮流运行，每侧载荷容量 12 GiB。元戎基线与候选分别观察到 {shared[0]} 和 {shared[1]} 个设备号、inode 及偏移区间匹配的 memfd 映射。</figcaption>
</figure>'''


def guest_report(results, controls, summary, maps, upload, config, device, cold_rows, create, reused_context, native):
    anchor = "candidate-guest-admission-overlap"
    by_case = {row["case"]: row for row in results["comparisons"]}
    data, rows = {}, []
    p95_effects = guest_p95_effects(summary, upload)
    for label, case, field in GUEST_CASES:
        arms = [by_case[case]["cohorts"][arm][field] for arm in ARMS]
        data[label] = {q: series([[arm[p][q + "_ms"] for p in SIDES] for arm in arms]) for q in ("p50", "p95")}
        pairs = [paired(data[label][q]["pairs"][i]) for i in range(2) for q in ("p50", "p95")]
        low, high = arms[1]["paired_ratio_bootstrap_95"]
        diff, low95, high95 = p95_effects[label]["candidate"]
        change, change_low, change_high = p95_effects[label]["change"]
        assert abs(diff - (data[label]["p95"]["pairs"][1][0] - data[label]["p95"]["pairs"][1][1])) < .001
        assert abs(change - diff + (data[label]["p95"]["pairs"][0][0] - data[label]["p95"]["pairs"][0][1])) < .001
        rows.append((label, *pairs, f'{arms[1]["median_paired_ratio"]:.3f} [{low:.3f}, {high:.3f}]',
                     f"[{low95:+,.2f}, {high95:+,.2f}]", f"{change:+,.2f} [{change_low:+,.2f}, {change_high:+,.2f}]"))
    candidate = controls["cohorts"]["borrowed"]
    phase_rows = [(label, *(paired([candidate["values"][p][key][q + "_ns"] / 1e6 for p in SIDES])
                             for q in ("p50", "p95"))) for key, label in STAGES]
    reused = [r for r in summary["rows"] if r["phase"] == "reused_frontend_new_vm"]
    restored = [{**r, **r["stages_ns"]} for r in cold_rows]
    for prefix, readings in (("复用前端", reused), ("新快照空缓存", restored)):
        for key, label in (("create_ns", "启动 Guest"), ("connect_ns", "建连"), ("file_read_ns", "文件读回")):
            values = [sorted(r[key] / 1e6 for r in readings if r["variant"] == "borrowed"
                             and r["provider"] == p) for p in SIDES]
            assert all(len(v) == 20 for v in values)
            phase_rows.append((f"{prefix} · {label}", paired([median(v) for v in values]),
                               paired([v[ceil(.95 * len(v)) - 1] for v in values])))
    slow_request = max(candidate["paired"], key=lambda row: row["delta_ns"]["total_ns"])
    slow_stages = sorted(PHASE_NAMES.keys() & slow_request["delta_ns"].keys(),
                         key=lambda key: (-slow_request["delta_ns"][key], key))[:3]
    contributors = [
        (PHASE_NAMES[key], paired([slow_request[p][key] / 1e6 for p in SIDES]),
         f'{slow_request["delta_ns"][key]/1e6:+,.2f}') for key in slow_stages]
    worst_upload = max(candidate["paired"], key=lambda row: row["delta_ns"]["sync_upload_ns"])
    device_rows = {(row["pair"], row["provider"]): row for row in device["rows"]}
    device_table = []
    for pair, stage, title in (
        (slow_request["pair"], "preparation", "快照准备"),
        (slow_request["pair"], "local_metadata", "本地元数据更新"),
        (slow_request["pair"], "upload", "同步上传"),
        (worst_upload["pair"], "upload", "上传差值最大的试次"),
    ):
        context = [device_rows[pair, provider].get(stage, {}) for provider in SIDES]
        columns = [" / ".join(f'{row[key]:.2f}{unit}' if key in row else "—" for row in context)
                   for key, unit in (("util_pct", "%"), ("write_await_ms", " ms"))]
        device_table.append((f"第 {pair} 对 · {title}", *columns))
    attempts = {r["provider"]: r for r in upload["rows"] if r["pair"] == worst_upload["pair"]}
    artifacts = []
    for provider in SIDES:
        intervals = attempts[provider]["artifact_intervals_unix_ns"]
        name, (start, end) = max(intervals.items(), key=lambda item: item[1][1])
        artifacts.append(f"<code>{escape(name)}</code> {(end-start)/1e6:,.2f} ms")
    create_charts, create_table, coverage = cold_create_metrics(create)
    data.update(create_charts)
    slow_reads = {(r["pair"], r["provider"]): r for r in reused_context["rows"]}
    slow_read_table = [(f"第 {pair} 对", *(paired([slow_reads[pair, b][field]/1e6 for b in SIDES]) for field in (
        "file_read_ns", "post_create_pre_delete_ns", "cache_span_union_ns"))) for pair in reused_context["pairs"]]
    shared = [len(maps["witnesses"][arm]["shared_memfd_files"]) for arm in ARMS]
    yr, mc = (config["deployment"][side] for side in ("yr", "mc"))
    y, m = yr["settings"], mc["settings"]
    pg = config["postgres"]
    assert y["COMPRESS_ENABLED"] == m["COMPRESS_ENABLED"] == "false"
    assert y["YR_ENABLE_LOCAL_CACHE"] == yr["worker_options"]["--ipc_through_shared_memory"] == "true"
    assert y["YR_ENABLE_CROSS_NODE_CONNECTION"] == "false" and y["YR_PART_CHECKSUM"] == "none"
    assert pg["fsync"] == pg["synchronous_commit"] == pg["full_page_writes"] == "on"
    assert yr["cgroups"]["yuanrong"] == mc["cgroups"]["mooncake"]
    aggregate = yr["cgroups"]["yuanrong"]
    cpu, period = map(int, aggregate["cpu.max"].split())
    pg_cpu, pg_period = map(int, yr["cgroups"]["catalog"]["cpu.max"].split())
    assert pg_period == period
    configuration = [
        ("每侧服务资源", f'{cpu/period:g} CPU / {int(aggregate["memory.max"])/(1<<30):g} GiB，NUMA '
         f'{escape(aggregate["cpuset.mems.effective"])}；PostgreSQL 占 {pg_cpu/period:g} CPU'),
        ("文件系统", f'{escape(config["mount"])} · {escape(config["filesystem"].upper())}'),
        ("两侧压缩", "关闭"),
        ("元戎本地路径", f'共享内存 IPC 开启；跨节点关闭；写入模式 {escape(y["YR_WRITE_MODE"])}；可选分片校验关闭'),
        ("Mooncake", f'{escape(m["MOONCAKE_PROTOCOL"])} 协议；分片缓存 {escape(m["MOONCAKE_CHUNK_CACHE_MB"])} MiB；'
         f'本地缓冲 {int(m["MOONCAKE_LOCAL_BUFFER_SIZE"])//(1<<20)} MiB'),
        ("PostgreSQL", f'同步提交、fsync 和 full-page writes 开启；{escape(pg["wal_sync_method"])}；'
         f'WAL 段 {escape(pg["wal_segment_size"])}；checkpoint {escape(pg["checkpoint_timeout"])}；'
         f'commit_delay {escape(pg["commit_delay"])}'),
    ]
    print(f'''<section aria-labelledby="{anchor}">
<h4 id="{anchor}">共享缓冲区预填充的 Guest 对照</h4>
<p>ABBA 40 对，固定 24 份制品。160 次恢复与 80 次独立前端空缓存回读均通过 4 MiB 内容校验。目录采用两条空闲连接和通用计划，FD 预扩容及 inline 预取元数据关闭。</p>
{guest_topology(config, shared)}
<details><summary>主路径上的复制边界</summary>
<p>文件写入的完整分片走 SDK 缓冲区时，文件数据直接读到 worker 共享映射，省去 Go 中转复制。候选在目录登记意图期间准备首分片，提交确认后才发布。小分片及缓冲不可用时可回退。<a href="#candidate-direct-file-shm">文件直写地址取证</a>。</p>
<p>独立探针使用候选 <code>{native["source"][:7]}</code> 与 1 个实际 worker。文件直接读入 {native["bytes"] >> 20} MiB 的 SDK 回调缓冲。另一个客户端确认发布前和取消后查不到该键，发布后读到同设备、inode 和偏移的缓冲区，整块 SHA-256 一致。</p>
<p>读取可以在同步回调中消费 SDK 共享视图。Guest 渐进恢复仍将数据写入自己的 mmap，按 16 KiB 消费时适配层也可保留 4 MiB 分片中转缓冲区。Guest 的文件读回时间单列。</p>
</details>
<details><summary>运行时对照配置</summary>{table(("配置","实测值"),configuration)}</details>
{chart(anchor,data,"快照 API")}
{table(("场景（ms）","基线 p50","基线 p95","候选 p50","候选 p95","候选配对比中位数及 95% 区间","候选 p95 差值 95% 区间（ms）","p95 差值变化及 95% 区间（ms）"),rows)}
<p>p95 差值为各版元戎减同窗 Mooncake。差值变化为候选差值减基线差值。区间按完整 ABBA 块重抽样，保留请求配对及两侧顺序。区间跨零时，本轮尾部差异仍不确定。</p>
<details><summary>候选读写分段和慢上传样本</summary>
{table(("阶段","元戎 / Mooncake p50（ms）","元戎 / Mooncake p95（ms）"),phase_rows)}
<p>候选的快照 API 差值在第 {slow_request["pair"]} 对最大，整体耗时 {paired([slow_request[p]["total_ns"]/1e6 for p in SIDES])} ms。表内按同一对请求的阶段差值排序。</p>
{table(("阶段","元戎 / Mooncake（ms）","差值（ms）"),contributors)}
<p>同步上传的差值在第 {worst_upload["pair"]} 对最大，耗时 {paired([worst_upload[p]["sync_upload_ns"]/1e6 for p in SIDES])} ms。最后完成的制品为元戎 {artifacts[0]}、Mooncake {artifacts[1]}。制品跨度含本地取数、适配层及后端，底层 WAL 与 SDK 的独立测量见<a href="#candidate-guest-storage-wal">前次分段诊断</a>。各阶段分位数独立计算。</p>
{table(("阶段","整盘利用率 · 元戎 / Mooncake","整盘写等待 · 元戎 / Mooncake"),device_table)}
<p>整盘指标来自 {escape(device["sampling"])}，按采样区间与阶段的重叠时长加权。它反映该阶段的磁盘负载，适配层与 WAL 的归因依据独立的请求跨度。</p>
</details>
<details><summary>空缓存恢复分段与第 {create["pair"]} 对慢样本</summary>
{table(("阶段（元戎 / Mooncake，ms）","基线 p50","基线 p95","候选 p50","候选 p95","差值最大的一对"),create_table)}
<p>覆盖按就绪区间内成功跨度的时间并集计算，无匹配跨度时该次覆盖记为 0。分块读取包含本地 mmap 缓存、适配层和后端范围读取，与等待 envd 的阶段重叠；各行分位数独立计算。</p>
{table(("观测到覆盖的次数（元戎 / Mooncake）","基线，每侧 20 次","候选，每侧 20 次"),coverage)}
</details>
<details><summary>复用前端的两次慢读</summary>
{table(("试次","Guest 文件读回（ms）","Create 结束至 Delete 开始（ms）","该窗口缓存读取覆盖（ms）"),slow_read_table)}
<p>按同对 Guest 文件读回差值取最大的两对，并在日志中用 Guest 标识匹配 Create 和 Delete。覆盖统计仅含已上报的缓存和范围读取跨度。Guest 文件请求、网络传输及尚未分段的时间留在完整读回指标内。</p>
</details>
</section>''')


def cache_input(root, kind):
    bench = root / "bench"
    assert (bench / "terminal").read_text().strip() == "verify=0"
    verify(bench, "results.sha256")
    report = read(bench, "summary.json")
    assert report["status"] == "PASS" and report["samples"] == 13056 and report["windows"] == 4
    baseline, candidate, min_idle, prefix = {
        "cache": (BASE, HEAD, 2, "overlap191"),
        "cache-warmup": (HEAD, PARALLEL_WARMUP, 8, "warmup202"),
        "cache-publication": (PARALLEL_WARMUP, PUBLICATION_LOCK, 8, "publish214"),
        "cache-rebase": (REBASE_BASE, REBASE_PERF, 8, "perf230"),
        "cache-publish-release": (REBASE_PERF, PUBLISH_RELEASE, 8, "perf242"),
    }[kind]
    assert report["source"] == {"baseline": baseline, "prewarm": candidate}
    assert report["pool_min_idle_by_variant"] == {"baseline": min_idle, "prewarm": min_idle}
    window_bytes = (bench / "windows.jsonl").read_bytes()
    assert report["windows_sha256"] == sha256(window_bytes).hexdigest()
    if kind in ("cache-publication", "cache-rebase", "cache-publish-release"):
        windows = [json.loads(row) for row in window_bytes.splitlines()]
        assert [w["variant"] for w in windows] == ["baseline", "prewarm", "prewarm", "baseline"]
        for window in windows:
            assert {m["source"] for m in window["measurements"]} == {report["source"][window["variant"]]}
            assert len(window["measurements"]) == len(CACHE_CASES)
            for sample in window["measurements"]:
                assert sample["instances"] == 4 and sample["fd_prewarm_client"] == 0
                assert sample["settings"]["sync_method"] == "fdatasync"
                assert all(sample["settings"][key] == "on" for key in ("fsync", "full_page_writes", "commit"))
    for window in range(1, 5):
        for size, _, _ in CACHE_CASES:
            mem = read(root / f"{prefix}-{window}", f"client-memory-{size}.json")
            assert mem["oom_kill"] == 0 and mem["limit_bytes"] == (20 if size == 16384 else 8) << 30
    return report


def cache_report(report):
    sources = report["source"]
    anchor, title, context = {
        HEAD: ("candidate-catalog-admission-overlap", "共享缓冲区预填充的缓存四窗结果", ""),
        PARALLEL_WARMUP: ("candidate-cache-parallel-warmup", "目录并行预热的缓存四窗结果",
                          "<p>两版都固定 8 条空闲连接，对照串行和并行准备目录计划。</p>\n"),
        PUBLICATION_LOCK: ("candidate-cache-publication-lock", "目录发布行锁的缓存四窗结果",
                           "<p>两版都固定 8 条空闲连接。候选由最终 UPDATE 获取上传行锁。"
                           "4 MiB 首波写入候选 p50 较低，p95 仍较高。按 202 的同配置历史结果，"
                           "元戎基线首波 p95 曾为 15.89 ms，比较时需考虑四窗之间的波动。</p>\n"),
        REBASE_PERF: ("candidate-cache-community-rebase", "社区主线重放后的缓存四窗",
                      "<p>两版从固定提交分别构建。每个窗口保留同窗 Mooncake 对照。"
                      "两版均运行在 XFS，目录使用 8 条空闲连接和 fdatasync。</p>\n"),
        PUBLISH_RELEASE: ("candidate-cache-batched-publication", "目录发布与解锁合批的缓存四窗",
                          "<p>候选在同步提交确认后释放写租约。基线与候选保持相同 XFS、8 条空闲目录连接和 fdatasync。"
                          "各窗保留同窗 Mooncake。</p>\n"),
    }[sources["prewarm"]]
    reports = {(r["blob_kib"], r["concurrency"], r["phase"]): r for r in report["rows"]}
    assert len(reports) == 6
    groups = (("yuanrong_baseline", "mooncake_baseline_windows"), ("yuanrong_prewarm", "mooncake_prewarm_windows"))
    rows, data = [], {}
    for size, concurrency, name in CACHE_CASES:
        for phase, label in (("first_wave", "首波"), ("reused_context", "复用")):
            row = reports[size, concurrency, phase]
            stats = row["groups"]
            assert all(stats[g]["latency_ms"]["n"] == 96 * concurrency and
                       stats[g]["throughput_mib_s"]["n"] == 96 for pair in groups for g in pair)
            scene = f"{name} · {label}"
            data[scene] = {q: series([[stats[g]["latency_ms"][q] for g in group] for group in groups])
                           for q in ("p50", "p95", "p99")}
            throughputs = [[stats[g]["throughput_mib_s"]["p50"] for g in group] for group in groups]
            data[scene]["吞吐 p50"] = series(throughputs, "MiB/s", True)
            low, high = row["call_latency_paired_95_ms"]["direct_minus_concurrent_mooncake"]["p95"]
            rows.append((scene, paired(data[scene]["p95"]["pairs"][0]), paired(data[scene]["p50"]["pairs"][1]),
                         paired(data[scene]["p95"]["pairs"][1]), f"[{low:+.2f}, {high:+.2f}]", paired(throughputs[1], True)))
    default = ("4 MiB 写入 · 并发 1 · 首波" if sources["prewarm"] in (PUBLICATION_LOCK, REBASE_PERF, PUBLISH_RELEASE)
               else "16 MiB 文件写入 · 并发 8 · 首波")
    print(f'''<section aria-labelledby="{anchor}">
<h4 id="{anchor}">{title}</h4>
<p>两版各两窗，每窗每场景 48 对，共 13,056 次字节校验。两侧各 4 数据实例、12 GiB、8 CPU、24 GiB，元戎另有 Coordinator 和目录，目录占 2 CPU。压缩、可选载荷校验和 FD 预热均关闭，目录保留同步提交和通用计划。</p>
{context}<p>16 MiB 用例每 8 对试次读回完成后，两侧同样清理该批写入，清理不计入 API 时延。每批每侧新增 2 GiB 逻辑数据。接近容量上限时的分配失败另行记录。</p>
{chart(anchor,data,default,(sources["baseline"],sources["prewarm"]))}
{table(("场景","基线 p95（ms）","候选 p50（ms）","候选 p95（ms）","候选减同窗 Mooncake p95 差值 95% 区间（ms）","候选吞吐 p50（MiB/s）"),rows)}
</section>''')


def cache_two_parts_report(root):
    bench = root / "bench"
    assert (bench / "terminal").read_text().strip() == "verify=0"
    verify(bench, "scripts.sha256", "results.sha256")
    report = read(bench, "summary.json")
    sources = report["source"]
    assert sources == {"baseline": FILE_INVENTORY, "candidate": TWO_PARTS}
    assert report["status"] == "PASS" and report["samples"] == 7680 and report["windows"] == 4
    receipt = (bench / "windows.jsonl").read_bytes()
    assert sha256(receipt).hexdigest() == report["windows_sha256"]
    windows = [json.loads(line) for line in receipt.splitlines()]
    assert [w["variant"] for w in windows] == ["baseline", "candidate", "candidate", "baseline"]
    cases = ((4096, 1, "4 MiB Put"), (16384, 8, "16 MiB 文件写"), (83968, 1, "82 MiB 文件写"))
    for index, window in enumerate(windows, 1):
        path = root / f"perf286-{index}"
        assert read(path, "backend-exit.json") == dict(status="PASS", backend_controllers_gone=2,
                                                        data_roles_gone=10, postgres_gone=True)
        assert sorted(m["blob_kib"] for m in window["measurements"]) == [size for size, _, _ in cases]
        for m in window["measurements"]:
            assert m["source"] == sources[window["variant"]] and m["instances"] == 4
            assert m["fd_prewarm_client"] == 0 and m["pool_min_idle_conns"] == 8
            assert m["settings"]["sync_method"] == "fdatasync"
            assert all(m["settings"][key] == "on" for key in ("fsync", "full_page_writes", "commit"))
            samples = path / f'samples-{m["blob_kib"]}'
            assert sha256((samples / "samples.jsonl").read_bytes()).hexdigest() == m["sample_sha256"]
            cfg = read(samples, "config.json")
            assert cfg["provider_order"] == "balanced_endpoint_rotation"
            assert cfg["compression"] == cfg["optional_payload_checksum"] == "none"
    groups = (("yuanrong_baseline", "mooncake_baseline_windows"),
              ("yuanrong_candidate", "mooncake_candidate_windows"))
    records = {(r["blob_kib"], r["concurrency"], r["phase"]): r for r in report["rows"]}
    assert len(records) == 6
    data, rows = {}, []
    for size, concurrency, name in cases:
        for phase, label in (("first_wave", "首波"), ("reused_context", "复用")):
            record = records[size, concurrency, phase]
            g = record["groups"]
            scene = f"{name} · 并发 {concurrency} · {label}"
            data[scene] = {q: series([[g[s]["latency_ms"][q] for s in pair] for pair in groups])
                           for q in ("p50", "p95", "p99")}
            throughput = [[g[s]["throughput_mib_s"]["p50"] for s in pair] for pair in groups]
            data[scene]["吞吐 p50"] = series(throughput, "MiB/s", True)
            intervals = record["call_latency_paired_95_ms"]
            a, b = intervals["direct_minus_baseline"]["p95"]
            c, d = intervals["relative_change_vs_mooncake"]["p95"]
            rows.append((scene, *(paired(v) for v in data[scene]["p95"]["pairs"]),
                         f"[{a:+.2f}, {b:+.2f}]", f"[{c:+.2f}, {d:+.2f}]"))
    anchor = "candidate-cache-balanced-two-parts"
    print(f'''<section aria-labelledby="{anchor}">
<h4 id="{anchor}">双分片预填的平衡四窗对照</h4>
<p>基线 <code>{sources["baseline"][:7]}</code> 预填一个完整文件分片，候选 <code>{sources["candidate"][:7]}</code> 最多预填两个，均在目录意图提交确认后发布。目录仍可初始登记 32 片。4 MiB Put 使用原有内存接口。</p>
<p>两侧各 4 数据实例、8 CPU、24 GiB 和 12 GiB 载荷容量。目录保留同步提交和 fdatasync，关闭压缩、可选载荷校验和 FD 预热。7,680 次写后读回均通过，按端点和实际执行顺序配对。</p>
{chart(anchor, data, "16 MiB 文件写 · 并发 8 · 复用", (sources["baseline"], sources["candidate"]))}
{table(("场景", "基线 p95 · 元戎 / Mooncake（ms）", "候选 p95 · 元戎 / Mooncake（ms）", "候选减基线元戎 p95 95% 区间（ms）", "扣除同期 Mooncake 变化的 95% 区间（ms）"), rows)}
</section>''')


def guest_two_parts_input(root, controls_root):
    assert (root / "terminal").read_text().strip() == "bench=0 cleanup=0"
    assert (root / "controller-terminal").read_text().strip() == "verify=0"
    assert (root / "comparison/terminal").read_text().strip() == "verify=0"
    assert (controls_root / "terminal").read_text().strip() == "verify=0"
    verify(root, "results.sha256", "comparison/results.sha256")
    verify(controls_root, "results.sha256")
    summary, report, shared, ready, cleanup = (read(root, name) for name in (
        "summary.json", "comparison/summary.json", "shared-memfd-observation.json",
        "ready.json", "backend-exit.json"))
    controls = read(controls_root, "controls.json")
    sources = {"baseline": FILE_INVENTORY, "borrowed": TWO_PARTS}
    assert summary["status"] == report["status"] == shared["status"] == controls["status"] == "PASS"
    assert summary["kas_by_variant"] == controls["source"] == sources
    assert report["pairs"] == summary["pairs_complete"] == summary["pairs_planned"] == controls["pairs"] == 40
    assert report["verified_reads"] == 240 and report["snapshots"] == 80
    assert summary["file_bytes"] == 4 << 20 and summary["objects"] == 24
    assert summary["original_config_preserved"] and summary["original_provider_idle"]
    assert summary["reclaimed_trial_caches"] == 160 and not summary["cache_reclaim_errors"]
    assert ready["status"] == "READY" and ready["instances"] == 1 and ready["capacity_gib_per_side"] == 12
    assert cleanup == dict(status="PASS", backend_controllers_gone=2, data_roles_gone=4, postgres_gone=True)
    assert sha256((root / "summary.json").read_bytes()).hexdigest() == controls["summary_sha256"]
    assert sha256((root / "upload-phases.json").read_bytes()).hexdigest() == controls["upload_phases_sha256"]
    for arm in ARMS:
        witness = shared["witnesses"][arm]
        assert witness["kas"] == sources[arm]
        assert witness["elf_sha256"] == summary["orchestrator_sha256_by_variant"][arm]
        files = witness["shared_memfd_files"]
        assert len(files) == len({(tuple(f["device"]), f["inode"]) for f in files}) == 16
        assert all(any(v["bytes"] >= 4 << 20 for v in f["overlaps"]) for f in files)
    return report, controls


def range_open_batch_input(root):
    bench = root / "bench"
    assert (bench / "terminal").read_text().strip() == "verify=0"
    verify(bench, "scripts.sha256", "results.sha256")
    report = read(bench, "summary.json")
    assert report["status"] == "PASS" and report["samples"] == 10368
    assert report["source"] == {"baseline": FILE_INVENTORY, "candidate": RANGE_OPEN_BATCH}
    order = ["baseline", "candidate", "candidate", "baseline"]
    windows = [json.loads(line) for line in (bench / "windows.jsonl").read_text().splitlines()]
    assert report["windows"] == [w["variant"] for w in windows] == order
    for index, window in enumerate(windows, 1):
        directory = root / f"range292-{index}"
        assert window["source"] == report["source"][window["variant"]]
        assert window["instances"] == 4 and window["samples"] == 2592
        assert window["catalog_plan"] == {"plan_cache_mode": "force_generic_plan", "synchronous_commit": "on"}
        assert window["pool_min_idle_conns"] == 8 and window["query_exec_mode"] == "cache_statement"
        assert window["caps"] == {"total_cpu": 8, "catalog_cpu": 2, "native_cpu": 6}
        cfg = read(directory / "samples", "config.json")
        assert cfg["compression"] == cfg["optional_payload_checksum"] == "none"
        assert cfg["provider_order"] == "balanced_endpoint_rotation"
        assert read(directory, "backend-exit.json") == dict(status="PASS", backend_controllers_gone=2,
                                                            data_roles_gone=10, postgres_gone=True)
        assert sha256((directory / "samples/samples.jsonl").read_bytes()).hexdigest() == window["sample_sha256"]
    return report


def range_open_batch_report(report):
    names = {"range_4k": "4 KiB 范围读", "range_4m": "4 MiB 范围读", "blob_put": "4 MiB Put"}
    phase_names = {"first_wave": "首波", "reused_context": "复用"}
    data, rows, stages = {}, [], []
    for row in report["rows"]:
        key, concurrency, phase = (row[k] for k in ("case", "concurrency", "phase"))
        scene = f"{names[key]} · 并发 {concurrency} · {phase_names[phase]}"
        assert scene not in data
        values = [[row["groups"][arm][side] for side in ("yr", "mc")] for arm in ("baseline", "candidate")]
        assert all(r["latency_ms"]["n"] == 48 * concurrency for version in values for r in version)
        data[scene] = {q: series([[r["latency_ms"][q] for r in arm] for arm in values])
                       for q in ("p50", "p95", "p99")}
        data[scene]["吞吐 p50"] = series([[r["throughput_mib_s"]["p50"] for r in arm] for arm in values],
                                         "MiB/s", True)
        diff = row["delta_ci95_ms"]["p95"]
        intervals = [f"[{lo:+.2f}, {hi:+.2f}]" for lo, hi in (
            diff["candidate_minus_baseline_yr"], diff["candidate_yr_minus_mooncake"],
            diff["effect_vs_same_window_mooncake"])]
        rows.append((scene, *(paired(x) for x in data[scene]["p95"]["pairs"]), *intervals))
        if key.startswith("range_"):
            for stage, label in (("open", "打开 p50"), ("read", "读取 p50")):
                groups = [[r["last_request_wave_stage_ms"][stage] for r in arm] for arm in values]
                assert all(r["n"] == 48 for arm in groups for r in arm)
                data[scene][label] = series([[r["p50"] for r in arm] for arm in groups])
            stages.append((scene, *(paired(pair) for label in ("打开 p50", "读取 p50")
                                    for pair in data[scene][label]["pairs"])))
    assert len(rows) == 12 and len(stages) == 8
    anchor = "candidate-cache-range-open-batch"
    print(f'''<section aria-labelledby="{anchor}">
<h4 id="{anchor}">范围读打开阶段的目录合批对照</h4>
<p>基线 <code>{FILE_INVENTORY[:7]}</code> 与候选 <code>{RANGE_OPEN_BATCH[:7]}</code> 四窗各 24 对。两侧各 4 个数据实例，固定每侧 8 CPU、24 GiB 与 12 GiB 载荷容量。候选在已有预准备且使用 Read Committed 的路径，将共享目录租约与 generation 查询放进同一个批次，两条语句依次执行。</p>
<p>两侧关闭压缩和可选载荷校验，元戎保留同步目录提交。共 10,368 次内容校验通过，4 MiB Put 用于观察写路径的同期波动。</p>
{chart(anchor, data, "4 MiB 范围读 · 并发 8 · 复用", (FILE_INVENTORY, RANGE_OPEN_BATCH))}
{table(("场景", "基线 p95", "候选 p95", "元戎候选减基线 p95 95% 区间",
        "候选元戎减 Mooncake p95 95% 区间", "扣除同期 Mooncake 变化的 p95 差值 95% 区间"), rows)}
<details><summary>每波最后完成请求的范围读分段</summary>
{table(("场景", "基线打开 p50", "候选打开 p50", "基线读取 p50", "候选读取 p50"), stages)}
<p>打开包含目录租约、generation 查询和 manifest，读取包含实际的数据传输及复制。单位为 ms，每格为元戎 / 同窗 Mooncake。</p>
</details>
</section>''')


def guest_two_parts_report(report, controls):
    cases = (
        ("first_read", "冷启动至首读"), ("reuse_read", "复用前端读回"),
        ("snapshot", "快照 API"), ("snapshot_prepare", "快照准备"),
        ("synchronous_upload", "同步上传"), ("memfile", "内存正文上传"),
        ("written_readback", "新快照读回"),
    )
    data, rows = {}, []
    for key, label in cases:
        measured = report["metrics"][key]
        values = [[measured[arm][side] for side in SIDES] for arm in ARMS]
        assert all(point["n"] == 20 for version in values for point in version)
        data[label] = {q: series([[r[field] / 1e6 for r in version] for version in values])
                       for q, field in (("p50", "median_ns"), ("p95", "p95_ns"))}
        boot = measured["paired_p95_block_bootstrap"]
        assert boot["unit"] == "ns" and boot["blocks"] == 10
        intervals = [f"[{lo / 1e6:+,.2f}, {hi / 1e6:+,.2f}]"
                     for lo, hi in (boot["ci95_candidate"], boot["ci95_effect"])]
        rows.append((label, *(paired(pair) for q in ("p50", "p95") for pair in data[label][q]["pairs"]),
                     *intervals))
    anchor = "candidate-guest-balanced-two-parts"
    stages = controls["cohorts"]["borrowed"]["paired"]
    output = []
    for label, metric in (("快照 API", "total_ns"), ("同步上传", "sync_upload_ns")):
        tail = max(stages, key=lambda r: r["delta_ns"][metric])
        fields = [key for key in PHASE_NAMES if key in tail["delta_ns"]]
        assert set(fields) == set(tail["delta_ns"]) - {"total_ns"}
        assert sum(tail["delta_ns"][key] for key in fields) == tail["delta_ns"]["total_ns"]
        output.append((label, tail["pair"], [
            (PHASE_NAMES.get(key, "快照 API"), paired([tail[side][key] / 1e6 for side in SIDES]),
             f'{tail["delta_ns"][key] / 1e6:+,.2f}') for key in ("total_ns", *fields)]))
    details = "\n".join(
        f'<details><summary>{name}差值最大的试次 · 第 {pair} 对</summary>'
        + table(("阶段（ms）", "元戎 / Mooncake", "元戎减 Mooncake"), stage_rows)
        + "</details>" for name, pair, stage_rows in output)
    print(f'''<section aria-labelledby="{anchor}">
<h4 id="{anchor}">双分片预填的 Guest 端到端复验</h4>
<p>两侧同节点部署，各 1 个数据实例和 12 GiB 载荷容量。元戎使用 1 worker、1 Coordinator 和 1 PostgreSQL，Mooncake 使用 1 pool 和 1 Master。固定 24 个制品，40 对按四对一组交替测试两版，组内平衡后端先后顺序。</p>
<p>通过 240 次 4 MiB 内容校验、80 次快照和 160 次缓存回收。两版的编排器与 worker 各核对 16 个共享 memfd 文件，均覆盖至少 4 MiB 重叠区间。范围读向调用方缓冲区交付数据时仍有复制。</p>
{chart(anchor, data, "同步上传", (FILE_INVENTORY, TWO_PARTS))}
{table(("场景", "基线 p50", "候选 p50", "基线 p95", "候选 p95",
        "候选减同窗 Mooncake p95 的 95% 区间", "扣除同期 Mooncake 变化的候选差值 95% 区间"), rows)}
<p>表中单位为 ms，每格为元戎 / 同窗 Mooncake。七个场景分别按四对一组重采样，区间覆盖各自的 p95 差值。</p>
{details}
<p>分段在同一个 Checkpoint 请求内相加。同步上传包含多个并行制品，目录和 SDK 的具体开销见<a href="#candidate-cache-put-balanced-stages">缓存写入分段</a>。同一候选的缓存读写对照见<a href="#candidate-cache-balanced-two-parts">双分片缓存四窗</a>。</p>
</section>''')


def cache_startup_report(proof):
    report = json.loads(proof.read_bytes())
    assert report["status"] == "PASS" and report["pairs_per_arm"] == 96
    assert report["source"] == {"baseline": REBASE_BASE, "prewarm": REBASE_PERF}
    groups = (("yuanrong_baseline", "mooncake_baseline_windows"), ("yuanrong_prewarm", "mooncake_prewarm_windows"))
    names = {"startup": "客户端组启动", "api": "首波写入 API", "startup_plus_first_wave": "启动至首波完成"}
    data, rows = {}, []
    for metric, label in names.items():
        values = [[report["groups"][group][metric] for group in arm] for arm in groups]
        assert all(metrics["n"] == 96 for arm in values for metrics in arm)
        data[label] = {q: series([[v[q] for v in arm] for arm in values]) for q in ("p50", "p95")}
        lower, upper = report["paired_95_ms"][metric]["direct_minus_concurrent_mooncake"]["p95"]
        rows.append((label, paired(data[label]["p95"]["pairs"][0]), paired(data[label]["p50"]["pairs"][1]),
                     paired(data[label]["p95"]["pairs"][1]), f"[{lower:+,.2f}, {upper:+,.2f}]"))
    ready = [report["last_ready_endpoint_ms"][group] for group in groups[1]]
    preparation = []
    for field, label in (("factory", "后端 Provider 初始化"), ("benchmark_input", "验证器载荷准备"),
                         ("input_hash", "载荷准备内的 SHA-256"), ("handles", "创建对象句柄"),
                         ("remaining", "组启动剩余时间")):
        assert all(side[field]["n"] == 96 for side in ready)
        preparation.append((label, *(paired([side[field][q] for side in ready]) for q in ("p50", "p95"))))
    selected = [report["selected_endpoint_factory_ms"][group] for group in groups[1]]
    assert all(side["n"] == 96 for side in selected)
    selected_p50 = paired([side["p50"] for side in selected])
    selected_p95 = paired([side["p95"] for side in selected])
    anchor = "candidate-cache-client-startup"
    print(f'''<section aria-labelledby="{anchor}">
<h4 id="{anchor}">4 MiB 单并发的客户端启动与首波写入</h4>
<p>与最新缓存四窗使用相同请求。两侧每窗部署四个数据实例，单并发每波使用一个。客户端组启动包含验证器启动、连接及就绪等待。完整首波在每对样本内相加客户端组启动与写入波次结束前的等待，再取分位数。</p>
{chart(anchor,data,"启动至首波完成",(REBASE_BASE,REBASE_PERF))}
{table(("场景（ms）","基线 p95","候选 p50","候选 p95","候选元戎减 Mooncake p95 差值 95% 区间"),rows)}
<p>每格为元戎 / 同窗 Mooncake。启动至首波完成包含客户端创建开销。首波 API 在当前客户端组就绪后计时。</p>
<details><summary>客户端就绪前的初始化分段</summary>
<p>每组取控制器最后收到 Ready 的端点。组启动剩余时间包含进程启动、组调度与控制器接收等未独立计时的部分。各行分别计算分位数。</p>
{table(("候选初始化阶段（ms）","p50 元戎 / Mooncake","p95 元戎 / Mooncake"),preparation)}
<p>实际承载单并发请求的客户端端点，Provider 初始化 p50 为 {selected_p50} ms，p95 为 {selected_p95} ms。整个客户端组的计时包含等待四个端点就绪。</p>
<p>两侧验证器都在计时 API 之前生成相同载荷、计算 SHA-256 并落入临时输入文件。此处的 SHA-256 来自验证器，后端写入配置中的可选载荷校验关闭。</p>
</details>
</section>''')


def guest_rebase_input(root, revisions=(REBASE_BASE, REBASE_PERF)):
    """Verify the actual paired Guest runs and both live shared mappings."""
    assert (root / "terminal").read_text().strip() == "bench=0 cleanup=0"
    assert (root / "controller-terminal").read_text().strip() == "reduce=0"
    verify(root, "results.sha256", "scripts.sha256")
    artifact = root / "orchestrators"
    verify(artifact, "artifacts.sha256")
    result, summary, upload, maps, ready = (
        read(root, name) for name in ("comparison.json", "summary.json", "upload-phases.json",
                                      "shared-memfd-observation.json", "ready.json"))
    assert result["status"] == summary["status"] == maps["status"] == "PASS"
    assert result["source"] == summary["kas_by_variant"] == dict(zip(ARMS, revisions))
    assert result["summary_sha256"] == sha256((root / "summary.json").read_bytes()).hexdigest()
    assert result["artifact_receipt_sha256"] == sha256((artifact / "artifacts.sha256").read_bytes()).hexdigest()
    assert (result["pairs"], result["restores"], result["cold_snapshots"]) == (40, 160, 80)
    assert summary["pairs_complete"] == summary["pairs_planned"] == result["pairs"]
    assert summary["objects"] == 24 and summary["file_bytes"] == 4 << 20
    assert summary["reclaimed_trial_caches"] == 160 and not summary["cache_reclaim_errors"]
    assert summary["original_config_preserved"] and summary["original_provider_idle"]
    assert ready["instances"] == 1 and ready["capacity_gib_per_side"] == 12
    assert read(root, "backend-exit.json") == dict(status="PASS", backend_controllers_gone=2,
                                                data_roles_gone=4, postgres_gone=True)
    assert summary["pool_min_idle_conns"] == 8 and summary["yr_client_fd_prewarm"] == 0
    assert result["plan_proof"] == dict(plan_cache_mode="force_generic_plan", synchronous_commit="on")
    assert set(maps["witnesses"]) == set(ARMS)
    for arm in ARMS:
        witness = maps["witnesses"][arm]
        assert witness["kas"] == result["source"][arm]
        assert witness["elf_sha256"] == summary["orchestrator_sha256_by_variant"][arm]
        assert summary["variant_by_pair"][str(witness["pair"])] == arm
        assert any(region["bytes"] >= 4 << 20 for item in witness["shared_memfd_files"]
                   for region in item["overlaps"])
    return result, summary, upload, maps["witnesses"]


def rebase_device_input(root, result, upload):
    assert (root / "device-terminal").read_text().strip() == "verify=0"
    verify(root, "device-inputs.sha256", "device-results.sha256")
    device = read(root, "device-context.json")
    assert device["pairs"] == result["pairs"] == 40
    assert device["summary_sha256"] == result["summary_sha256"]
    assert device["trace_sha256"] == upload["trace_file_sha256"]
    assert device["device_sha256"] == sha256((root / "device-iostat.log").read_bytes()).hexdigest()
    return device


def guest_rebase_tail(device, upload, upload_anchor="candidate-guest-upload-tail-pairs"):
    by_pair = {(r["pair"], r["provider"]): r for r in device["rows"]}
    uploads = {(row["pair"], row["provider"]): row for row in upload["rows"]}
    assert len(by_pair) == len(device["rows"]) == len(upload["rows"]) == 2 * device["pairs"]
    for row in upload["rows"]:
        context = by_pair[row["pair"], row["provider"]]
        assert context["snapshot_ns"] == row["sdk_total_ns"]
        assert context["preparation"]["duration_ns"] == row["snapshot_preparation_ns"]
        start, end = row["upload_interval_unix_ns"]
        assert [context["upload"]["start_ns"], context["upload"]["end_ns"]] == [start, end]
    candidates = [r["pair"] for r in by_pair.values()
                  if r["provider"] == "yuanrong" and r["variant"] == "borrowed"]
    assert candidates
    pair = max(candidates, key=lambda n: by_pair[n, SIDES[0]]["snapshot_ns"] - by_pair[n, SIDES[1]]["snapshot_ns"])
    rows = []
    for key, label in (("preparation", "编排器准备"), ("local_metadata", "本地元数据"),
                       ("upload", "适配层及后端上传")):
        stage = [by_pair[pair, side].get(key) for side in SIDES]
        durations = paired([r["duration_ns"]/1e6 for r in stage]) if all(stage) else " / ".join(
            f'{r["duration_ns"]/1e6:,.2f}' if r else "—" for r in stage)
        metrics = [" / ".join(f"{r[value]:,.2f}" if r and r["coverage"] == 1 else "—" for r in stage)
                   for value in ("util_pct", "write_await_ms")]
        rows.append((label, durations, *metrics))
    total = paired([by_pair[pair, side]["snapshot_ns"]/1e6 for side in SIDES])
    upload_tails = sorted(candidates, key=lambda n: uploads[n, SIDES[0]]["sync_upload_ns"]
                          - uploads[n, SIDES[1]]["sync_upload_ns"], reverse=True)[:5]
    upload_rows = []
    for trial in upload_tails:
        stages = [uploads[trial, side] for side in SIDES]
        context = [by_pair[trial, side]["upload"] for side in SIDES]
        metrics = [" / ".join(f"{r[field]:,.2f}" if r["coverage"] == 1 else "—" for r in context)
                   for field in ("util_pct", "write_await_ms")]
        upload_rows.append((str(trial), paired([r["sync_upload_ns"]/1e6 for r in stages]),
                            *(paired([r["artifacts_ns"][kind]/1e6 for r in stages])
                              for kind in ("memfile-body", "rootfs-body", "metadata", "rootfs-header")), *metrics))
    return f'''<details><summary>候选快照差值最大的一对</summary>
<p>第 {pair} 对快照 API 为 {total} ms。表中每格为元戎 / Mooncake。整盘数据来自同时间窗的一秒采样，覆盖不足的格留空。</p>
{table(("阶段","耗时（ms）","整盘利用率（%）","整盘写等待（ms）"),rows)}
{table(("编排器准备子阶段","耗时（ms）","前一段到本段的间隔（ms）"),prepare_rows(by_pair,pair))}
<p>整盘采样表征与请求重叠的设备活动。上传跨度包含适配层与存储后端，目录同步单独取证。<a href="#candidate-cache-wal-scheduler-wait">目录 WAL 分段</a></p>
</details>
<details id="{upload_anchor}"><summary>同步上传差值最大的五对</summary>
{table(("试次", "同步上传（ms）", "内存正文（ms）", "rootfs 正文（ms）", "元数据（ms）", "rootfs 头部（ms）", "整盘利用率（%）", "整盘写等待（ms）"), upload_rows)}
<p>每格为元戎 / Mooncake。制品并发上传，表中各列会重叠。整盘一秒采样记录同窗活动，制品跨度还包含适配层、目录和后端调用。</p>
</details>'''


def guest_rebase_read_phases(root, summary, coverage=None, profile_prefix="gion231"):
    records = {(row["pair"], row["provider"], row["phase"]): row for row in summary["rows"]}
    suffixes = dict(zip(SIDES, ("yr", "mc")))
    for written in summary["snapshot_write"]:
        pair, side = written["pair"], written["provider"]
        restored, = read(root, f"{profile_prefix}-{pair:02d}-{suffixes[side]}-write-verify.json")
        assert restored["phase"] == "written_snapshot_readback"
        assert restored["complete_ns"] == written["cold_restore_ns"] and written["byte_correct"]
        records[pair, side, restored["phase"]] = {**restored, "variant": written["variant"]}

    pairs = range(1, summary["pairs_complete"] + 1)
    assert len(records) == len(summary["rows"]) + len(summary["snapshot_write"])
    assert set(records) == {(pair, side, case) for pair in pairs for side in SIDES for case, _ in HTTP_READ_CASES}
    fields = [key for key, _ in HTTP_READ_STAGES]
    for (pair, _, _), row in records.items():
        assert row["correct"] and row["cleanup"] and row["bytes"] == summary["file_bytes"]
        assert row["sha256"] == summary["file_sha256"] and row["variant"] == summary["variant_by_pair"][str(pair)]
        http = row["file_http"]
        assert set(http) == set(fields) and all(http[key] >= 0 for key in fields)
        assert 0 < sum(http[key] for key in fields[1:]) == http[fields[0]] <= row["file_read_ns"]

    selected = [pair for pair in pairs if summary["variant_by_pair"][str(pair)] == "borrowed"]
    spans = {}
    if coverage is not None:
        spans = {(row["pair"], row["provider"], row["phase"]): row for row in coverage["rows"]}
        assert len(spans) == len(coverage["rows"]) == 6 * len(selected)
        assert set(spans) == {key for key in records if key[0] in selected}
        for key, row in spans.items():
            assert row["file_http"] == records[key]["file_http"]
            assert 0 <= row["cache_span_union_ns"] <= row["post_create_pre_delete_ns"]
    stages, tails = [], []
    for case, label in HTTP_READ_CASES:
        def difference(pair, key):
            yr, mc = (records[pair, side, case]["file_http"][key] for side in SIDES)
            return (yr - mc) / 1e6

        tail = max(selected, key=lambda pair: difference(pair, fields[0]))
        tail_row = (label, str(tail), *(f"{difference(tail, key):+,.2f}" for key in fields))
        if spans:
            tail_row += (" / ".join(f'{spans[tail, side, case]["cache_span_union_ns"]/1e6:,.2f}' for side in SIDES),)
        tails.append(tail_row)
        for key, stage in HTTP_READ_STAGES:
            samples = [sorted(records[pair, side, case]["file_http"][key] / 1e6 for pair in selected) for side in SIDES]
            stages.append((f"{label} · {stage}", paired([median(group) for group in samples]),
                           paired([group[ceil(.95 * len(group)) - 1] for group in samples])))
    return stages, tails


def guest_rebase_report(result, summary, upload, witnesses, device=None, read_phases=None):
    revisions = tuple(result["source"][arm] for arm in ARMS)
    anchor, title = {
        REBASE_PERF: ("candidate-guest-perf-rebase", "社区主线重放后的 Guest 端到端对照"),
        PUBLISH_RELEASE: ("candidate-guest-batched-publication", "目录发布与解锁合批的 Guest 端到端对照"),
    }[revisions[1]]
    cases = {row["case"]: row["cohorts"] for row in result["comparisons"]}
    effects = guest_p95_effects(summary, upload)
    data, rows = {}, []
    for label, case, field in GUEST_CASES:
        arms = [cases[case][arm][field] for arm in ARMS]
        assert all(arm[side]["n"] == 20 for arm in arms for side in SIDES)
        data[label] = {q: series([[arm[side][q + "_ms"] for side in SIDES] for arm in arms])
                       for q in ("p50", "p95")}
        yr, mc = data[label]["p95"]["pairs"][1]
        delta, lower, upper = effects[label]["candidate"]
        assert abs(delta - yr + mc) < .001
        rows.append((label, *(paired(data[label][q]["pairs"][i]) for i in range(2) for q in ("p50", "p95")),
                     f"[{lower:+,.2f}, {upper:+,.2f}]"))
    active = [r for r in upload["rows"] if summary["variant_by_pair"][str(r["pair"])] == "borrowed"]
    assert len(active) == 40
    stages = (("snapshot_preparation_ns", "编排器快照准备"), ("firecracker_snapshot_api_ns", "Firecracker 创建快照"),
              ("sync_upload_ns", "适配层及后端同步上传"), ("upload_finish_ns", "通知上传完成"))
    stage_rows = []
    for key, label in stages:
        samples = [sorted(r[key] / 1e6 for r in active if r["provider"] == side) for side in SIDES]
        assert all(len(values) == 20 for values in samples)
        stage_rows.append((label, paired([median(values) for values in samples]),
                           paired([values[ceil(.95 * len(values)) - 1] for values in samples])))
    maps = [len(witnesses[arm]["shared_memfd_files"]) for arm in ARMS]
    upload_anchor = "candidate-guest-upload-tail-pairs" if revisions[1] == REBASE_PERF else f"{anchor}-upload-tail-pairs"
    tail = guest_rebase_tail(device, upload, upload_anchor) if device is not None else ""
    reads = ""
    if read_phases is not None:
        stages, tails = read_phases
        has_spans = len(tails[0]) == 7
        tail_headers = ("读回场景", "试次", "文件请求 Δ", "准备 Δ", "响应头 Δ", "响应体与 SDK 返回 Δ")
        if has_spans:
            tail_headers += ("缓存读取覆盖 · 元戎 / Mooncake",)
        scope = "缓存覆盖按同一 Guest 的 Create 返回至 Delete 开始之间的已上报读取跨度取并集。" if has_spans else ""
        read_id = "candidate-guest-rebase-read-phases" if revisions[1] == REBASE_PERF else f"{anchor}-read-phases"
        reads = f'''<details id="{read_id}">
<summary>Guest 文件读回的 HTTP 分段</summary>
{table(("候选读回阶段（ms）", "p50 元戎 / Mooncake", "p95 元戎 / Mooncake"), stages)}
{table(tail_headers, tails)}
<p>第二张表选取各场景中单对文件请求差值最大的一对，单位为 ms，正值表示元戎耗时更多。响应头等待和响应体包含 Guest 文件服务、传输以及下游分块读取，同一段可覆盖多项操作。{scope}</p>
</details>'''
    print(f'''<section aria-labelledby="{anchor}">
<h4 id="{anchor}">{title}</h4>
<p>40 对交替试次，两版各 20 对。同一对使用同一编排器、Firecracker 和输入制品。每个后端部署 1 个 12 GiB 数据实例，元戎另外部署 Coordinator 和 PostgreSQL 各 1 个。目录使用同步提交和 8 条空闲连接。两版分别观测到 {maps[0]} 和 {maps[1]} 个匹配的共享 memfd，240 次 4 MiB 读回均通过内容校验。</p>
<p>本地读取使用 SDK 借用缓冲时，数据来自 worker 与 SDK 的共享映射。<code>ReadAt</code> 将所需范围复制到调用方缓冲区。满足本地缓存条件的 4 MiB 文件分片可直接读入 SDK 可写缓冲区，目录确认登记后才发布。Guest 的虚机、文件服务和传输另计。</p>
{chart(anchor,data,"复用前端恢复至完整读回",revisions)}
{table(("场景（ms）","基线 p50","基线 p95","候选 p50","候选 p95","候选减 Mooncake p95 差值 95% 区间"),rows)}
<p>每格为元戎 / 同窗 Mooncake。区间对完整 ABBA 块重抽样，保持后端配对与先后顺序。Firecracker 创建快照包含于编排器准备，阶段分位数独立计算。</p>
{table(("候选快照分段（ms）","p50 元戎 / Mooncake","p95 元戎 / Mooncake"),stage_rows)}
{reads}
{tail}
</section>''')


def guest_upload_wal_report(root, probe):
    assert (root / "terminal").read_text().strip() == "bench=0 cleanup=0"
    assert (root / "controller-terminal").read_text().strip() == "verify=0"
    assert (probe / "reduction-terminal").read_text().strip() == "verify=0"
    verify(root, "results.sha256")
    verify(probe, "reduction-results.sha256")
    phases = read(probe, "wal-phases.json")
    assert phases["status"] == "PASS"
    assert phases["stages_sha256"] == sha256((root / "summary-stages.json").read_bytes()).hexdigest()
    assert phases["kernel_sha256"] == sha256((probe / "events.log").read_bytes()).hexdigest()
    stages = read(root, "summary-stages.json")
    assert stages["diagnostic_only"] and stages["verified_4mib_reads"] == 48 and stages["snapshot_count"] == 16
    observed = {row["pair"]: row for row in phases["rows"]}
    assert len(observed) == phases["covered_pairs"]
    assert not set(observed).intersection(phases["before_probe"])
    pairs = sorted(set(observed) | set(phases["before_probe"]))
    assert pairs == list(range(1, 9))
    uploads = {(row["pair"], row["provider"]): row for row in stages["rows"]}
    assert len(uploads) == 16

    durations = [[uploads[pair, side]["sync_upload_ns"] / 1e6 for side in SIDES] for pair in pairs]
    upload_rows = [(f"第 {pair} 对", paired(durations[pair-1]), "覆盖" if pair in observed else "—") for pair in pairs]
    sql_rows = []
    for pair, row in observed.items():
        assert [row[f"{side}_upload_ns"] / 1e6 for side in SIDES] == durations[pair-1]
        name = row["last_artifact"]
        for stage, label in (("admission", "初始登记"), ("publish", "发布")):
            calls = row["catalog"][name][stage]
            assert calls
            fields = ("wall_ns", "wal_lock_ns", "wal_fdatasync_ns", "peer_fdatasync_during_wait_ns", "sql_executor_ns")
            sql_rows.append((f"第 {pair} 对 · {name} · {label}",
                             *(f'{sum(r.get(key,0) for r in calls)/1e6:,.2f}' for key in fields)))
    anchor = "candidate-guest-rebase-upload-wal"
    categories = [f"第 {pair} 对" for pair in pairs]
    data = {"同步上传": {"耗时": series(durations)}}
    print(f'''<section aria-labelledby="{anchor}">
<h4 id="{anchor}">Guest 同步上传的目录 SQL 与 WAL 等待</h4>
<p>候选 <code>{REBASE_PERF[:7]}</code> 的诊断构建在两侧各 1 个数据实例上运行 8 对。48 次 4 MiB 读回和 16 个快照通过。WAL 探针覆盖元戎的 {len(observed)} 对，按请求、制品和 PostgreSQL 连接 PID 对齐。正式时延见<a href="#candidate-guest-perf-rebase">40 对对照</a>。</p>
{chart(anchor,data,"同步上传",category_labels=categories)}
{table(("试次", "同步上传 · 元戎 / Mooncake（ms）", "元戎 WAL 探针"), upload_rows)}
<details><summary>元戎每对最后完成的制品</summary>
{table(("制品与阶段（ms）", "SQL 墙钟", "WAL 锁等待", "本连接刷盘", "锁等待与其他连接刷盘重叠", "SQL 执行"), sql_rows)}
<p>其他连接刷盘重叠时间包含在 WAL 锁等待内。多个制品并发，各制品的目录耗时不能直接相加。</p>
</details>
</section>''')


SCALE_DISPATCH_CASES = {
    "blob_put": "4 MiB Put",
    "range_4m": "4 MiB 范围读",
    "seekable_store_file": "16 MiB 文件写入",
}


def check_scale_wave_dispatch(raw, instances):
    samples = defaultdict(Counter)
    waves = Counter()
    for line in raw.splitlines():
        row = json.loads(line)
        if not (row.get("case") in SCALE_DISPATCH_CASES
                and row.get("global_concurrency") == 8 and row.get("reader_phase") == "reused_context"):
            continue
        key = row["case"], row["backend"], row["trial"]
        if row["event"] == "sample":
            assert row["ok"]
            samples[key][row["endpoint_id"]] += 1
        elif row["event"] == "wave":
            assert row["attempted"] == row["succeeded"] == 8 and row["active_endpoints"] == instances
            waves[key] += 1
    expected = {(case, side, trial) for case in SCALE_DISPATCH_CASES
                for side in ("yr", "mc") for trial in range(16)}
    assert samples.keys() == waves.keys() == expected and set(waves.values()) == {1}
    for (_, side, _), counts in samples.items():
        assert counts == {f"{side}{i}": 8 // instances for i in range(1, instances + 1)}
    return len(expected)


def scale_rebase_input(root, inventory=False, *, balanced=False):
    bench = root / "matrix"
    assert (bench / "terminal").read_text().strip() == "reduce=0"
    if not inventory:
        assert (bench / "queue-terminal").read_text().strip() == "verify=0"
    revision, profile = (FILE_INVENTORY, "scale273") if inventory else (REBASE_PERF, "scale234")
    samples_per_window = 3456 if balanced else 2592
    if balanced:
        assert inventory
        profile = "scale284"
    verify(bench, "results.sha256", "scripts.sha256")
    report, receipt = (read(bench, p) for p in ("paired-summary.json", "run-receipt.json"))
    assert report["status"] == receipt["status"] == "PASS"
    assert report["samples"] == receipt["samples"] == 6 * samples_per_window
    assert report["receipt_sha256"] == sha256((bench / "run-receipt.json").read_bytes()).hexdigest()
    windows = receipt["windows"]
    assert [r["instances"] for r in windows] == [1, 2, 4, 4, 2, 1]
    assert len({r["binary_sha256"] for r in windows}) == 1
    dispatch_waves = 0
    for index, window in enumerate(windows, 1):
        directory = root / f"{profile}-{index}"
        n = window["instances"]
        assert window["source"] == revision and window["samples"] == samples_per_window
        if balanced:
            assert window["harness_revision"] == "d3c27b580786ab937c947c0d8a27fdb5fd7dc2a7"
            config = read(directory / "samples", "config.json")
            assert config["provider_order"] == "balanced_endpoint_rotation"
            assert config["trials"] == 16 and config["instances"] == n
        assert window["roles"]["yuanrong"] == dict(worker=n, coordinator=1, catalog=1)
        assert window["roles"]["mooncake"] == dict(standalonePool=n, master=1, embeddedHTTPMetadata=1)
        assert window["caps"] == dict(total_cpu=8, catalog_cpu=2, native_cpu=6)
        assert window["catalog_mount"] == ["/home", "/dev/mapper/cs-home", "xfs"]
        assert window["pool_min_idle_conns"] == 8 and window["fd_prewarm_client"] == 0
        assert window["settings"]["sync_method"] == "fdatasync"
        assert all(window["settings"][key] == "on" for key in ("fsync", "full_page_writes", "commit"))
        raw = (directory / "samples/samples.jsonl").read_bytes()
        assert sha256(raw).hexdigest() == window["sample_sha256"]
        if balanced:
            dispatch_waves += check_scale_wave_dispatch(raw, n)
        assert read(directory, "backend-exit.json") == dict(status="PASS", backend_controllers_gone=2,
                                                            data_roles_gone=2*n+2, postgres_gone=True)
    if balanced:
        report["dispatch_waves"] = dispatch_waves
    return report


def scale_resource_table(root, *, balanced=False):
    scope = root / "matrix/resource-observation"
    assert (scope / "terminal").read_text().strip() == "verify=0"
    verify(scope, "inputs.sha256", "results.sha256")
    report = read(scope, "summary.json")
    assert report["status"] == "PASS" and report["diagnostic_only"]
    assert sha256((scope / "samples.jsonl").read_bytes()).hexdigest() == report["samples_sha256"]
    windows = [(4, 4), (5, 2), (6, 1)]
    if balanced:
        windows = [(1, 1), (2, 2), (3, 4), *windows]
    assert [(r["window"], r["instances"]) for r in report["rows"]] == windows
    rows = []
    for row in report["rows"]:
        roles = row["roles"]
        assert {role: v["cpu_quota_cores"] for role, v in roles.items()} == {
            "yr": 8, "catalog": 2, "yr_services": 6, "mc": 8, "client": 8,
        }
        pg = roles["catalog"]
        rows.append((f'第 {row["window"]} 窗 · {row["instances"]} 实例',
                     f'{pg["coverage"]:.1%}',
                     f'{pg["mean_cores"]:.2f} / {pg["cpu_quota_cores"]:g}',
                     f'{pg["throttled_period_fraction"]:.1%}',
                     *(f'{roles[role]["mean_cores"]:.2f}' for role in ("yr_services", "mc", "client")),
                     f'{row["device"]["approximate_sda_busy_pct"]:.1f}%'))
    label = "六窗的 CPU 与磁盘采样" if balanced else "反向三窗的 CPU 与磁盘采样"
    partial_coverage = "" if balanced else "第 4 窗从中途开始采样。"
    return f'''
<details><summary>{label}</summary>
{table(("窗口", "目录覆盖率", "目录 CPU 均值 / 额度", "目录节流周期", "元戎服务平均核数", "Mooncake 平均核数", "客户端平均核数", "整盘活跃占比"), rows)}
<p>每秒读取 cgroup 和设备计数。{partial_coverage}均值覆盖每窗的多种负载和校验流程，单个请求的等待仍由逐请求分段判定。</p>
</details>'''


def scale_rebase_report(report, inventory=False, resource_table="", *, balanced=False):
    revision, anchor = (FILE_INVENTORY, "candidate-cache-scale-inventory") if inventory else (REBASE_PERF, "candidate-cache-scale-rebase")
    trials = 16 if balanced else 12
    title = "同一性能候选的 1、2、4 实例缓存对照"
    order_note = ""
    if balanced:
        anchor = "candidate-cache-scale-balanced"
        title = "平衡执行顺序的 1、2、4 实例缓存对照"
        order_note = "<p>每窗 16 对试次。每个实例均覆盖两种先跑顺序，按实际操作时间戳和端点核对，保留全部慢请求。</p>"
    case_names = {"blob_put": "4 MiB Put", "blob_write_to": "整读", "range_4k": "4 KiB 范围读",
                  "range_4m": "4 MiB 范围读", "seekable_size": "Size", "seekable_store_file": "16 MiB 文件写入"}
    phases = {"first_wave": "首波", "reused_context": "复用"}
    instances = (1, 2, 4)
    records = {(r["case"], r["concurrency"], r["phase"], r["instances"]): r for r in report["rows"]}
    assert len(records) == 72
    data, latency_rows, throughput_rows = {}, [], []
    for case, label in case_names.items():
        for concurrency in (1, 8):
            for phase, phase_label in phases.items():
                name = f"{label} · 并发 {concurrency} · {phase_label}"
                rows = [records[case, concurrency, phase, n] for n in instances]
                data[name] = {stat: series([[row[side]["latency_ms"][stat] for side in SIDES] for row in rows])
                              for stat in ("p50", "p95", "p99")}
                if case != "seekable_size":
                    throughput = [[row[side]["throughput_mib_s"]["p50"] for side in SIDES] for row in rows]
                    data[name]["吞吐 p50"] = series(throughput, "MiB/s", True)
                    if concurrency == 8 and phase == "reused_context":
                        throughput_rows.append((label, *(paired(pair, True) for pair in throughput)))
                if (concurrency == 8 and phase == "reused_context") or (
                        not inventory and case == "blob_put" and concurrency == 1):
                    latency_rows.append((name, *(paired(pair) for pair in data[name]["p95"]["pairs"])))
    endpoint_rows = []
    for sample in report["put_endpoint_distribution"]:
        if sample["concurrency"] != 8 or sample["phase"] != "reused_context":
            continue
        counts = sample["requests_by_endpoint"]
        assert len(counts) == sample["instances"] and sum(counts.values()) == 8 * trials
        side = {"yr": "元戎", "mc": "Mooncake"}[sample["backend"]]
        endpoint_rows.append((f'第 {sample["window"]} 窗 · {side}', str(sample["instances"]),
                              " / ".join(f"{escape(key)} {value}" for key, value in sorted(counts.items()))))
    assert len(endpoint_rows) == 12
    scaling = ""
    if balanced:
        changes = []
        for case, label in SCALE_DISPATCH_CASES.items():
            one, four = (records[case, 8, "reused_context", n] for n in (1, 4))
            changes.append((label, *(f'{four[side]["throughput_mib_s"]["p50"] / one[side]["throughput_mib_s"]["p50"] - 1:+.1%}'
                                      for side in SIDES)))
        scaling = f'''
<h5 id="candidate-cache-scale-dispatch">分流后的吞吐变化</h5>
<p>逐波核对下表三个场景的 {report["dispatch_waves"]} 个复用并发波次。两侧在 1、2、4 实例时，每波每个客户端端点分别实际发出 8、4、2 个请求。总 CPU、容量和全局并发固定，这组数据衡量固定资源下的分流效果。</p>
{table(("并发 8 复用 · 4 实例相对 1 实例的吞吐 p50", "元戎", "Mooncake"), changes)}
<p>元戎始终使用一个 PostgreSQL 目录，Mooncake 始终使用一个 Master。逐波分流确认客户端用到了所有端点。整窗 CPU 和磁盘采样覆盖多种负载，识别单个场景的吞吐限制还需要该场景的分段数据。</p>'''
    scalar = ""
    if inventory:
        scalar_rows = []
        for n in instances:
            for phase, label in phases.items():
                row = records["blob_put", 1, phase, n]
                latency = [row[side]["latency_ms"] for side in SIDES]
                assert all(r["n"] == 2 * trials for r in latency)
                lo, hi = row["yuanrong_minus_mooncake_95_ms"]["p95"]
                scalar_rows.append((f"{n} 实例 · {label}", paired([r["p50"] for r in latency]),
                                    paired([r["p95"] for r in latency]), f"[{lo:+.2f}, {hi:+.2f}]"))
        scalar = "\n" + table(("4 MiB 单并发 Put（ms）", "p50 · 元戎 / Mooncake", "p95 · 元戎 / Mooncake",
                                "元戎减 Mooncake p95 的 95% 区间"), scalar_rows)
        strata = "窗口、端点轮换及后端执行顺序" if balanced else "窗口及后端执行顺序"
        scalar += f"\n<p>每档每侧每波 {2 * trials} 次。差值按{strata}分层重采样，保留全部慢请求。</p>"
    print(f'''<section aria-labelledby="{anchor}">
<h4 id="{anchor}">{title}</h4>
<p>{revision[:7]} 同一验证器 ELF 按 1、2、4、4、2、1 实例运行。每侧固定 8 CPU、24 GiB 服务内存和 12 GiB 载荷容量。每窗按实例数重部署，元戎另启 Coordinator 和 PostgreSQL 各 1 个，Mooncake 使用 1 个 Master。{report["samples"]:,} 次内容与长度校验通过。</p>{order_note}
{chart(anchor,data,"4 MiB Put · 并发 8 · 复用",category_labels=("1 实例","2 实例","4 实例"))}
{table(("API p95（ms）","1 实例","2 实例","4 实例"),latency_rows)}
{table(("并发 8 复用吞吐 p50（MiB/s）","1 实例","2 实例","4 实例"),throughput_rows)}{scaling}{scalar}
<details><summary>并发 8 复用 Put 的客户端请求分布</summary>
<p>每行是实际采样请求的目标端点计数。元戎 Coordinator 和目录开销、服务端内部路由和磁盘等待需结合分段记录解读。</p>
{table(("窗口与后端","实际实例数","端点及请求数"),endpoint_rows)}
</details>{resource_table}
</section>''')


def inventory_pressure_report(root):
    assert (root / "terminal").read_text().strip() == "verify=0"
    assert not (root / "pressure.dat").exists()
    verify(root, "results.sha256", "exposure.sha256")
    report, exposure = read(root, "summary.json"), read(root, "exposure.json")
    assert report["status"] == "PASS" and report["samples"] == 768 and report["windows"] == 4
    assert report["source"] == dict(baseline=REBASE_PERF, candidate=FILE_INVENTORY)
    raw = (root / "windows.jsonl").read_bytes()
    assert sha256(raw).hexdigest() == report["windows_sha256"]
    windows = [json.loads(line) for line in raw.splitlines()]
    assert [w["variant"] for w in windows] == ["baseline", "candidate", "candidate", "baseline"]
    assert [w["window"] for w in exposure["windows"]] == [1, 2, 3, 4]
    rates, pressure_rows = [], []
    for index, (window, pressure) in enumerate(zip(windows, exposure["windows"]), 1):
        measure, = window["measurements"]
        assert measure["samples"] == 192 and measure["instances"] == 4
        assert measure["source"] == report["source"][window["variant"]]
        assert pressure["priority"] == "idle" and pressure["block_kib"] == 1024
        assert set(pressure["providers"]) == {"yr", "mc"}
        assert all(r["measured_groups"] == 48 for r in pressure["providers"].values())
        rate_pair = [pressure["providers"][side]["mean_mib_s"] for side in ("yr", "mc")]
        rates.extend(rate_pair)
        wal = measure["wal_delta"]
        pressure_rows.append((f'{index} · {measure["source"][:7]}',
                              f"{rate_pair[0]:.2f} / {rate_pair[1]:.2f}",
                              str(wal["sync_calls"]), f'{wal["sync_ms"]:.2f}'))
    matched = min(rates) >= 35 and max(rates) <= 42 and max(rates) - min(rates) <= 3
    assert exposure["status"] == ("PASS" if matched else "UNMATCHED_EXPOSURE")

    groups = (("yuanrong_baseline", "mooncake_baseline_windows"),
              ("yuanrong_candidate", "mooncake_candidate_windows"))
    phases = {"first_wave": "首波", "reused_context": "复用"}
    assert [r["phase"] for r in report["rows"]] == list(phases)
    data, rows = {}, []
    for row in report["rows"]:
        assert (row["blob_kib"], row["concurrency"]) == (83968, 1)
        assert all(row["groups"][g]["latency_ms"]["n"] == 96 for group in groups for g in group)
        label = phases[row["phase"]]
        data[label] = {
            q: series([[row["groups"][g]["latency_ms"][q] for g in group] for group in groups])
            for q in ("p50", "p95", "p99")
        }
        data[label]["吞吐 p50"] = series(
            [[row["groups"][g]["throughput_mib_s"]["p50"] for g in group] for group in groups], "MiB/s", True)
        ci = row["call_latency_paired_95_ms"]
        rows.append((label, *(paired(pair) for q in ("p50", "p95") for pair in data[label][q]["pairs"]),
                     *(f"[{lo:+.2f}, {hi:+.2f}]" for lo, hi in
                       (ci[key]["p95"] for key in ("direct_minus_concurrent_mooncake", "direct_minus_baseline")))))
    anchor = "candidate-cache-inventory-pressure"
    status = ("两侧实际写入暴露通过速率匹配。" if matched else
              "实际写入暴露超出匹配阈值，这轮时延用于诊断。")
    print(f'''<section aria-labelledby="{anchor}">
<h4 id="{anchor}">82 MiB 单并发文件写的同盘压力对照</h4>
<p>两侧每窗各 4 个存储实例，依次运行 {REBASE_PERF[:7]}、{FILE_INVENTORY[:7]}、{FILE_INVENTORY[:7]}、{REBASE_PERF[:7]}。768 次写后字节校验通过。每侧使用同一文件，关闭压缩和可选载荷校验。元戎目录保持同步提交和 fdatasync。</p>
<p>背景进程以 idle 优先级、1 MiB 块向同一 XFS 上的独立文件直接写入。按两侧实际 API 计时组核对，预设范围为 35–42 MiB/s，组均值跨度上限为 3 MiB/s。{status}</p>
{chart(anchor, data, "复用", (REBASE_PERF, FILE_INVENTORY))}
{table(("波次", "基线 p50", "候选 p50", "基线 p95", "候选 p95", "候选减 Mooncake p95 差值 95% 区间", "候选减基线元戎 p95 差值 95% 区间"), rows)}
{table(("窗口", "背景写入 · 元戎 / Mooncake（MiB/s）", "元戎 WAL 同步次数", "元戎 WAL 累计等待（ms）"), pressure_rows)}
<p>时延表单位为 ms，每格为元戎 / 同窗 Mooncake。WAL 取整个测量窗差值，包含窗内清理，不能直接作为单个 API 的分段耗时。</p>
</section>''')


def range_input(root, revisions, read_batch_kib=16):
    assert (root / "terminal").read_text().strip() == "verify=0"
    verify(root, "results.sha256")
    report = read(root, "summary.json")
    assert report["status"] == "PASS" and report["samples"] == 6144
    assert (report["instances"], report["global_concurrency"], report["range_kib"]) == (1, 8, 4096)
    assert report["read_batch_kib"] == read_batch_kib
    windows = [json.loads(line) for line in (root / "windows.jsonl").read_bytes().splitlines()]
    assert windows == report["windows"] and [w["revision"] for w in windows] == revisions
    return report


def progressive_report(root, by_batch=False):
    if by_batch:
        revisions = (PARALLEL_WARMUP, PARALLEL_WARMUP)
        report = range_input(root, [PARALLEL_WARMUP] * 4, [16, 4096])
        windows = report["windows"]
        assert [w["read_batch_kib"] for w in windows] == [16, 4096, 4096, 16]
        assert all(w["pool_min_idle_conns"] == 8 and w["samples"] == 1536 for w in windows)
        for key in ("payload_sha256", "driver_sha256", "runtime_sha256", "binary_sha256"):
            assert len({w[key] for w in windows}) == 1
        names = ("16 KiB", "4 MiB")
        anchor, title = "candidate-range-read-batch", "4 MiB 范围读取的批量大小对照"
        arms = (("yuanrong_batch16", "mooncake_batch16"), ("yuanrong_batch4096", "mooncake_batch4096"))
        batching = "两侧每窗使用相同批量，顺序为 16 KiB / 4 MiB / 4 MiB / 16 KiB。"
        detail = "两档固定同一候选及 8 条空闲连接。4 MiB 批量允许元戎对齐分片直接填目标缓冲。"
    else:
        revisions = (HEAD, POOL)
        report = range_input(root, [HEAD, POOL, POOL, HEAD])
        names = ("基线", "候选")
        anchor, title = "candidate-progressive-range-pool", "小批次范围读复用分片缓冲"
        arms = (("yuanrong_baseline", "mooncake_baseline"), ("yuanrong_pooled", "mooncake_pooled"))
        batching = "每个 4 MiB 范围按 16 KiB 批次读入目标。"
        detail = "候选复用 Go 分片缓冲池，保留原有目录租约与 SDK 读取。"
    labels = {"first_wave": "新客户端首波", "reused_context": "同进程复用"}
    stages = (("reader_open_ns", "打开 reader"), ("reader_read_ns", "读取载荷"), ("reader_close_ns", "关闭 reader"))
    data, rows, phase_rows = {}, [], []
    for row in report["rows"]:
        label, groups = labels[row["phase"]], row["groups"]
        assert all(groups[g]["operation_ms"]["n"] == 768 for pair in arms for g in pair)
        plot = {q: series([[groups[g]["operation_ms"][q] for g in pair] for pair in arms]) for q in ("p50", "p95", "p99")}
        plot["吞吐 p50"] = series([[groups[g]["throughput_mib_s"]["p50"] for g in pair] for pair in arms], "MiB/s", True)
        for field, name in stages:
            plot[f"{name} p95"] = series([[groups[g]["stages_ms"][field]["p95"] for g in pair] for pair in arms])
            phase_rows.append((f"{label} · {name}", paired(plot[f"{name} p95"]["pairs"][0]),
                               paired(plot[f"{name} p95"]["pairs"][1])))
        data[label] = plot
        effects = row["latency_paired_95_ms"]
        intervals = [effects[k]["p95"] for k in (
            "direct_minus_baseline", "direct_minus_concurrent_mooncake", "relative_change_vs_mooncake")]
        rows.append((label, paired(plot["p95"]["pairs"][0]), paired(plot["p50"]["pairs"][1]),
                     paired(plot["p95"]["pairs"][1]), *(f"[{lo:+.2f}, {hi:+.2f}]" for lo, hi in intervals),
                     paired(plot["吞吐 p50"]["pairs"][1], True)))
    assert set(data) == set(labels.values())
    decision = ""
    if not by_batch and all(row["latency_paired_95_ms"]["direct_minus_baseline"]["p95"][0] > 0 for row in report["rows"]):
        decision = "<p>两种场景的候选 p95 均高于元戎基线，配对区间均高于零。候选保留独立分支。</p>"
    baseline, candidate = names
    print(f'''<section aria-labelledby="{anchor}">
<h4 id="{anchor}">{title}</h4>
<p>每侧 1 个数据实例、12 GiB、8 CPU、24 GiB。目录占 1 CPU，使用通用计划和同步提交，压缩及可选校验关闭。四窗各 48 对，全部 6,144 次读回核对完整字节。每波并发 8，从 64 MiB 输入选取八个对齐范围。{batching}</p>
<p>{detail}下表记录公共范围读接口，Guest 的 mmap 与恢复时延见<a href="#candidate-guest-admission-overlap">端到端对照</a>。</p>
{decision}
{chart(anchor,data,"同进程复用",revisions,names)}
{table(("场景",f"{baseline} p95（ms）",f"{candidate} p50（ms）",f"{candidate} p95（ms）",f"{candidate}减{baseline} p95 区间",f"{candidate}减 Mooncake p95 区间","校正 Mooncake 后的 p95 变化区间",f"{candidate}吞吐 p50（MiB/s）"),rows)}
<details><summary>范围读三个阶段</summary>
{table(("阶段",f"{baseline} p95（ms）",f"{candidate} p95（ms）"),phase_rows)}
<p>读阶段覆盖 SDK 交付和目标缓冲区复制。打开与关闭 reader 覆盖目录租约及适配层工作。各阶段 p95 分开计算。</p>
</details>
</section>''')


def warmup_report(root, idle_root):
    idle = range_input(idle_root, [HEAD] * 4)
    parallel = range_input(root, [HEAD, PARALLEL_WARMUP, PARALLEL_WARMUP, HEAD])
    assert [w["pool_min_idle_conns"] for w in idle["windows"]] == [2, 8, 8, 2]
    assert all(w["pool_min_idle_conns"] == 8 for w in parallel["windows"])
    groups = ((("yuanrong_idle2", "mooncake_idle2"), ("yuanrong_idle8", "mooncake_idle8")),
              (("yuanrong_serial", "mooncake_serial"), ("yuanrong_parallel", "mooncake_parallel")))
    anchor = "candidate-catalog-parallel-warmup"
    data, tables = {}, []
    for report, arms in zip((idle, parallel), groups):
        waves = {r["phase"]: r for r in report["rows"]}
        first, reused = (waves[p] for p in ("first_wave", "reused_context"))
        fields = (
            ("客户端启动", first, "startup_ms"),
            ("首波打开 reader", first, "reader_open_ns"),
            ("首波 API", first, "operation_ms"),
            ("客户端启动加首波", first, "startup_plus_first_wave_ms"),
            ("复用 API", reused, "operation_ms"),
        )
        rows = []
        for label, wave, field in fields:
            target = wave["groups"]
            if field == "reader_open_ns":
                values = [[target[g]["stages_ms"][field] for g in side] for side in arms]
            else:
                values = [[target[g][field] for g in side] for side in arms]
            assert all(x["n"] == (96 if field.startswith("startup") else 768) for arm in values for x in arm)
            measures = {q: series([[x[q] for x in arm] for arm in values]) for q in ("p50", "p95")}
            if report is parallel:
                data[label] = measures
            confidence_key = {"operation_ms": "latency_paired_95_ms",
                              "startup_plus_first_wave_ms": "startup_plus_first_wave_paired_95_ms"}.get(field)
            intervals = []
            for key in ("direct_minus_baseline", "direct_minus_concurrent_mooncake"):
                if confidence_key:
                    lo, hi = wave[confidence_key][key]["p95"]
                    intervals.append(f"[{lo:+.2f}, {hi:+.2f}]")
                else:
                    intervals.append("—")
            rows.append((label, *(paired(pair) for pair in measures["p95"]["pairs"]), *intervals))
        tables.append(rows)

    interval_headers = ("候选减元戎基线 95% 区间", "候选减同窗 Mooncake 95% 区间")
    serial_p50, parallel_p50 = (point[0] for point in data["客户端启动加首波"]["p50"]["pairs"])
    first = next(r for r in parallel["rows"] if r["phase"] == "first_wave")
    low, high = first["startup_plus_first_wave_paired_95_ms"]["direct_minus_baseline"]["p50"]
    print(f'''<section aria-labelledby="{anchor}">
<h4 id="{anchor}">目录连接预热与首波读回</h4>
<p>天梯每侧 1 个数据实例、12 GiB、8 CPU、24 GiB。目录占 1 CPU，连接上限为 16。4 MiB 对齐范围按 16 KiB 批次读取，每波并发 8。每组四窗均有 6,144 次字节校验通过。</p>
<h5>2 条与 8 条空闲连接</h5>
<p>两版固定同一 <code>{HEAD[:7]}</code>，Mooncake 使用同一配置随窗运行。</p>
{table(("阶段 · p95（ms）","2 条 · 元戎 / Mooncake","8 条 · 元戎 / Mooncake",*interval_headers),tables[0])}
<h5>串行与并行准备目录计划</h5>
<p>两版均使用 8 条空闲连接。候选每条连接独立准备计划，最多并行 8 条。</p>
<p>元戎启动加首波的 p50 为串行 {serial_p50:,.2f} ms、并行 {parallel_p50:,.2f} ms，配对差值 95% 区间 [{low:+.2f}, {high:+.2f}] ms。</p>
{chart(anchor,data,"客户端启动加首波",(HEAD,PARALLEL_WARMUP))}
{table(("阶段 · p95（ms）","串行 · 元戎 / Mooncake","并行 · 元戎 / Mooncake",*interval_headers),tables[1])}
<p>客户端启动加首波在每次试次内求和后统计分位数。Guest 的前端启动、虚机及文件读回见<a href="#candidate-guest-admission-overlap">端到端对照</a>。</p>
</section>''')


def guest_http_input(root):
    assert (root / "terminal").read_text().strip() == "bench=0 cleanup=0"
    assert (root / "controller-terminal").read_text().strip() == "reduce=0"
    assert {name for _, name in map(str.split, (root / "results.sha256").read_text().splitlines())} == {
        "summary.json", "comparison.json", "upload-phases.json", "backend-exit.json", "http-phases.json",
    }
    verify(root, "results.sha256")
    results, summary, upload, http, maps = (read(root, name) for name in (
        "comparison.json", "summary.json", "upload-phases.json", "http-phases.json", "shared-memfd-observation.json"))
    assert results["status"] == summary["status"] == http["status"] == "PASS"
    assert results["source"] == summary["kas_by_variant"] == dict(zip(ARMS, (HEAD, PARALLEL_WARMUP)))
    assert results["summary_sha256"] == http["summary_sha256"] == sha256((root / "summary.json").read_bytes()).hexdigest()
    assert results["pairs"] == summary["pairs_complete"] == summary["pairs_planned"] == 40
    assert summary["pool_min_idle_conns"] == 8 and summary["file_bytes"] == 4 << 20
    assert results["restores"] == summary["reclaimed_trial_caches"] == len(summary["rows"]) == 160
    assert results["snapshots"] == results["cold_snapshots"] == len(summary["snapshot_write"]) == 80
    count = results["pairs"]
    suffixes = dict(zip(SIDES, ("yr", "mc")))
    records = {(r["pair"], r["provider"], r["phase"]): r for r in summary["rows"]}
    for written in summary["snapshot_write"]:
        pair, side = written["pair"], written["provider"]
        suffix = suffixes[side]
        (restored,) = read(root, f"gion201-{pair:02d}-{suffix}-write-verify.json")
        assert restored["phase"] == "written_snapshot_readback" and restored["complete_ns"] == written["cold_restore_ns"]
        records[pair, side, restored["phase"]] = {**restored, "variant": written["variant"]}
    assert http["readbacks"] == len(records) == 240
    groups = {(r["variant"], r["provider"], r["phase"]): r for r in http["rows"]}
    assert len(http["rows"]) == len(groups) == 12
    fields = [key for key, _ in HTTP_READ_STAGES]
    assert set(records) == {(pair, side, case) for pair in range(1, count + 1) for side in SIDES for case, _ in HTTP_READ_CASES}
    for (pair, _, _), row in records.items():
        assert row["correct"] and row["cleanup"] and row["bytes"] == summary["file_bytes"]
        assert row["sha256"] == summary["file_sha256"] and row["variant"] == summary["variant_by_pair"][str(pair)]
        sample = row["file_http"]
        assert set(sample) == set(fields) and all(sample[k] >= 0 for k in fields)
        assert 0 < sum(sample[k] for k in fields[1:]) == sample[fields[0]] <= row["file_read_ns"]
    for arm in ARMS:
        for side in SIDES:
            for case, _ in HTTP_READ_CASES:
                group = groups[arm, side, case]
                selected = [r["file_http"] for (_, s, c), r in records.items() if r["variant"] == arm and s == side and c == case]
                assert len(selected) == group["readings"] == 20
                for key in fields:
                    values = sorted(s[key] for s in selected)
                    assert group["measurements"][key] == {"p50_ns": median(values), "p95_ns": values[ceil(.95 * len(values)) - 1]}
    assert maps["status"] == "PASS" and set(maps["witnesses"]) == set(ARMS)
    for arm, witness in maps["witnesses"].items():
        assert witness["kas"] == results["source"][arm]
        assert witness["elf_sha256"] == summary["orchestrator_sha256_by_variant"][arm]
        row = records[witness["pair"], "yuanrong", "fresh_frontend"]
        assert row["variant"] == arm and witness["ready_sha256"] == row["fresh_ready_sha256"]
        assert any(span["bytes"] >= 4 << 20 for card in witness["shared_memfd_files"] for span in card["overlaps"])
    tail_context, device, create, controls = (read(root, name) for name in (
        "http-tail-context.json", "device-context.json", "cold-create-context.json", "control-phases.json"))
    assert tail_context["status"] == controls["status"] == create["run_status"] == "PASS"
    assert tail_context["pairs"] == device["pairs"] == controls["pairs"] == count
    for detail in (tail_context, device, create):
        assert detail["summary_sha256"] == results["summary_sha256"] and detail["trace_sha256"] == upload["trace_file_sha256"]
    assert controls["summary_sha256"] == results["summary_sha256"] and controls["source"] == results["source"]
    assert controls["upload_phases_sha256"] == sha256((root / "upload-phases.json").read_bytes()).hexdigest()
    assert len(create["cold_creates"]) == 80 and create["variant"] == "borrowed"
    creates = {(r["pair"], r["provider"]): r for r in create["cold_creates"]}
    assert len(creates) == 80
    for (pair, side), row in creates.items():
        actual = records[pair, side, "written_snapshot_readback"]
        assert all(row[k] == actual[k] for k in ("variant", "create_ns", "complete_ns"))
    for side in SIDES:
        row = creates[create["pair"], side]
        assert row["variant"] == "borrowed" and all(row[key] == value for key, value in create["rows"][side].items())
    tails = {(r["phase"], r["provider"]): r for r in tail_context["rows"]}
    assert len(tail_context["rows"]) == len(tails) == 6
    devices = {(r["pair"], r["provider"]): r for r in device["rows"]}
    snapshots = {(r["pair"], r["provider"]): r["snapshot_ns"] for r in summary["snapshot_write"]}
    assert len(device["rows"]) == len(devices) == len(upload["rows"]) == 80
    assert {key: row["snapshot_ns"] for key, row in devices.items()} == snapshots
    for r in upload["rows"]:
        device_row = devices[r["pair"], r["provider"]]
        sample = device_row["upload"]
        assert [sample["start_ns"], sample["end_ns"]] == r["upload_interval_unix_ns"]
        assert sample["duration_ns"] == r["sync_upload_ns"]
        timeline = device_row["preparation_timeline"]
        prep = sum(s["duration_ns"] + s["prior_gap_ns"] for s in timeline["stages"].values())
        assert prep + timeline["after_rootfs_export_ns"] == device_row["preparation"]["duration_ns"] == r["snapshot_preparation_ns"]
        dirty = timeline.get("firecracker_dirty_memory_ns")
        assert dirty is None or 0 < dirty <= timeline["stages"]["memory"]["prior_gap_ns"]
    return results, summary, upload, groups, records, maps["witnesses"], tails, devices, create, controls


def guest_correlated_report(root):
    """Verify the fixed diagnostic run and chart nested per-request spans."""
    assert (root / "diagnostic-terminal").read_text().strip() == "verify=0"
    assert (root / "run-terminal").read_text().strip() == "bench=0 cleanup=0"
    verify(root, "diagnostic-results.sha256")
    result, summary, maps = (read(root, path) for path in
                             ("correlation-summary.json", "summary.json", "shared-memfd-observation.json"))
    assert result["status"] == summary["status"] == maps["status"] == "PASS"
    assert result["diagnostic_only"] and result["readbacks"] == 24
    assert result["summary_sha256"] == sha256((root / "summary.json").read_bytes()).hexdigest()
    assert result["source"] == summary["kas_by_variant"]["baseline"] == PARALLEL_WARMUP
    assert result["runtime"] == (root / "runtime-head").read_text().strip()
    assert summary["pool_min_idle_conns"] == 8 and summary["file_bytes"] == 4 << 20
    assert summary["objects"] == 24 and summary["pairs_complete"] == summary["pairs_planned"] == 4
    assert summary["reclaimed_trial_caches"] == 16 and not summary["cache_reclaim_errors"]
    assert summary["original_config_preserved"] and summary["original_provider_idle"]
    witness = maps["witnesses"]["baseline"]
    assert witness["kas"] == PARALLEL_WARMUP
    assert witness["elf_sha256"] == summary["orchestrator_sha256_by_variant"]["baseline"]
    assert any(span["bytes"] >= 4 << 20 for card in witness["shared_memfd_files"] for span in card["overlaps"])

    guest_receipts = [json.loads(row) for row in (root / "guest-envd.jsonl").read_text().splitlines()]
    guests = {r["file_timing_id"]: r["serve_after_open_ns"] for r in guest_receipts}
    assert len(guest_receipts) == len(guests) == 24
    samples = list(summary["rows"])
    for row in summary["snapshot_write"]:
        suffix = {"yuanrong": "yr", "mooncake": "mc"}[row["provider"]]
        sample, = read(root, f'gion216-{row["pair"]:02d}-{suffix}-write-verify.json')
        assert row["byte_correct"] and row["snapshot_cleanup"]
        assert row["cold_restore_ns"] == sample["complete_ns"]
        samples.append(sample | {key: row[key] for key in ("pair", "provider")})
    assert len(samples) == 24
    sample_groups = {}
    for sample in samples:
        assert sample["correct"] and sample["cleanup"] and sample["bytes"] == summary["file_bytes"]
        assert sample["sha256"] == summary["file_sha256"]
        assert sample["vmm_execution"]["sha256"] == summary["firecracker_sha256_by_variant"]["baseline"]
        sdk = sample["file_http"]
        body = sdk["response_completion_ns"]
        assert guests.pop(sdk["file_timing_id"]) == body["envd_serve_after_open_ns"]
        key = sample["phase"], sample["provider"]
        values = {k: v for k, v in sdk.items() if k.endswith("_ns") and isinstance(v, int)}
        assert values["file_read_ns"] == sum(v for k, v in values.items() if k != "file_read_ns")
        sample_groups.setdefault(key, []).append((sample["pair"], values | sdk["proxy_timing_ns"] | body))
    assert not guests
    groups = {(r["phase"], r["provider"]): r["metrics"] for r in result["rows"]}
    assert len(groups) == len(sample_groups) == 6
    for key, samples in sample_groups.items():
        assert len(samples) == 4 and {pair for pair, _ in samples} == set(range(1, 5))
        for metric, aggregates in groups[key].items():
            values = [row[metric] for _, row in samples]
            assert aggregates == {"p50_ms": median(values) / 1e6, "max_ms": max(values) / 1e6}

    measurements = (
        ("SDK 文件读取", "file_read_ns"),
        ("SDK 等响应头", "response_header_wait_ns"),
        ("SDK 响应体至返回", "response_body_and_sdk_return_ns"),
        ("Guest 代理等上游首字节", "kas_sandbox_upstream_headers"),
        ("envd 进入处理至 open 前", "kas_envd_before_open"),
        ("envd open", "kas_envd_open"),
        ("envd 打开后处理至返回", "envd_serve_after_open_ns"),
        ("Guest 代理转发响应", "sandbox_response_forward_ns"),
        ("客户端代理转发响应", "client_response_forward_ns"),
    )
    labels = dict(HTTP_READ_CASES)
    data, rows = {}, []
    for title, metric in measurements:
        data[title] = {}
        cells = []
        for phase, label in labels.items():
            stats = [[groups[phase, side][metric][stat] for side in SIDES] for stat in ("p50_ms", "max_ms")]
            data[title][label] = series(stats)
            cells.append(paired(stats[0]) + "<br>" + paired(stats[1]))
        rows.append((title, *cells))

    anchor = "candidate-guest-correlated-http"
    cold = data["SDK 文件读取"]["新快照空缓存恢复"]["pairs"][0]
    headers = data["SDK 等响应头"]["新快照空缓存恢复"]["pairs"][0]
    before_open = data["envd 进入处理至 open 前"]["新快照空缓存恢复"]["pairs"][0]
    print(f'''<section aria-labelledby="{anchor}">
<h4 id="{anchor}">Guest 文件读取三层分段</h4>
<p>每侧一个 12 GiB 数据实例，元戎另启 Coordinator 和 PostgreSQL，目录保留 8 条空闲连接和同步提交。两侧固定同一 Firecracker 和编排器，使用 envd 0.8.2 诊断构建。4 对请求各包含三类 4 MiB 文件读取，24 次字节校验及同请求 UUID 关联均通过。元戎 SDK 与 worker 的共享 memfd 由映射交集确认。</p>
<p>新快照空缓存读回时，元戎 / Mooncake 的文件请求 p50 为 {paired(cold)} ms，等响应头为 {paired(headers)} ms，envd 在 open 前为 {paired(before_open)} ms。两个代理的响应转发耗时相近。envd 的前置处理包含用户查询、路径解析和 stat，仍需分别计时。</p>
<p>envd、两级代理及 SDK 的时间窗相互交叠，各段的 p50 也来自各自排序。表中每格上行为 p50，下行为最大值，单位 ms。此轮带探针，用于分段归因。</p>
{chart(anchor, data, "SDK 文件读取", category_labels=("p50", "最大值"))}
{table(("阶段", *labels.values()), rows)}
</section>''')


def put_4mib_windows(root, variants):
    """Verify that paired 4 MiB windows executed the same client binary."""
    assert (root / "terminal").read_text().strip() == "verify=0"
    verify(root, "results.sha256")
    report = read(root, "summary.json")
    raw = (root / "windows.jsonl").read_bytes()
    assert report["windows_sha256"] == sha256(raw).hexdigest()
    assert report["status"] == "PASS" and report["samples"] == 768 and report["windows"] == 4
    assert report["source"] == dict.fromkeys(variants, PUBLICATION_LOCK)
    assert report["pool_min_idle_by_variant"] == dict.fromkeys(variants, 8)
    windows = [json.loads(line) for line in raw.splitlines()]
    assert [w["variant"] for w in windows] == [variants[0], variants[1], variants[1], variants[0]]
    binaries = set()
    for window in windows:
        w, = window["measurements"]
        assert w["source"] == PUBLICATION_LOCK and w["samples"] == 192 and w["instances"] == 4
        assert w["blob_kib"] == 4096 and w["pool_min_idle_conns"] == 8
        assert all(w["settings"][k] == "on" for k in ("fsync", "commit", "full_page_writes"))
        binaries.add(w["binary_sha256"])
    assert len(binaries) == 1
    return windows, {r["phase"]: r for r in report["rows"]}


def put_4mib_latency_rows(rows, variants):
    phases = {"first_wave": "4 MiB 写入 · 并发 1 · 首波", "reused_context": "4 MiB 写入 · 并发 1 · 复用"}
    assert set(rows) == set(phases)
    table_rows, data = [], {}
    for phase, label in phases.items():
        row = rows[phase]
        assert row["blob_kib"] == 4096 and row["concurrency"] == 1
        groups = row["groups"]
        stages = [[groups[f"yuanrong_{method}"]["latency_ms"],
                   groups[f"mooncake_{method}_windows"]["latency_ms"]] for method in variants]
        assert all(stat["n"] == 96 for pair in stages for stat in pair)
        data[label] = {q: series([[stat[q] for stat in pair] for pair in stages]) for q in ("p50", "p95", "p99")}
        base, other = data[label]["p95"]["pairs"]
        low, high = row["call_latency_paired_95_ms"]["direct_minus_concurrent_mooncake"]["p95"]
        own_low, own_high = row["call_latency_paired_95_ms"]["direct_minus_baseline"]["p95"]
        table_rows.append((label, paired(base), paired(other), f"[{low:+.2f}, {high:+.2f}]",
                           f"[{own_low:+.2f}, {own_high:+.2f}]"))
    return phases, table_rows, data


def wal_sync_report(root):
    """Render the same-source WAL synchronization comparison."""
    methods = ("fdatasync", "open_datasync")
    windows, rows = put_4mib_windows(root, methods)
    wal_rows = []
    for index, window in enumerate(windows, start=1):
        w, = window["measurements"]
        assert w["settings"]["sync_method"] == window["variant"]
        wal = w["wal_delta"]
        wal_rows.append((f"第 {index} 窗 · {window['variant']}", str(wal["write_calls"]), str(wal["sync_calls"]),
                         f"{wal['write_ms']:.2f}", f"{wal['sync_ms']:.2f}"))
    phases, table_rows, data = put_4mib_latency_rows(rows, methods)
    for scene in data.values():
        assert all(yr > mc for yr, mc in scene["p95"]["pairs"])
    assert all(yr < mc for yr, mc in data[phases["first_wave"]]["p50"]["pairs"])
    for row in rows.values():
        low, high = row["call_latency_paired_95_ms"]["direct_minus_baseline"]["p95"]
        assert low <= 0 <= high
    anchor = "candidate-cache-wal-sync-method"
    print(f'''<section aria-labelledby="{anchor}">
<h4 id="{anchor}">4 MiB 写入的 WAL 同步方法对照</h4>
<p>四窗使用同一 610861b 客户端 ELF，顺序为 fdatasync、open_datasync、open_datasync、fdatasync。两侧各部署四个数据实例，单并发每波使用一个实例。元戎目录保持同步提交、fsync 和完整页写入。768 次写后读回通过。</p>
<p>图与表中的 Mooncake 都来自同窗。差值为 open_datasync 元戎减同窗 Mooncake，及 open_datasync 元戎减 fdatasync 元戎，单位 ms。结果适用于本机 XFS 和存储设备配置。</p>
<p>两种方法的元戎 p95 差值区间在首波与复用场景均跨零，本轮保留 fdatasync。两种设置下的元戎写入 p95 均高于同窗 Mooncake，首波 p50 均低于同窗 Mooncake。</p>
{chart(anchor, data, phases["first_wave"], category_labels=methods)}
{table(("场景", "fdatasync p95 · 元戎 / Mooncake", "open_datasync p95 · 元戎 / Mooncake",
        "open_datasync 同窗差 95% 区间", "元戎两种同步方法 p95 差 95% 区间"), table_rows)}
<details><summary>每窗 PostgreSQL WAL 计数</summary>
<p>这是 PostgreSQL 每窗的累积时间。同步时间为 0 的两个窗口也记录了 WAL 写入耗时，两个字段需一起读。</p>
{table(("窗口", "写入次数", "同步次数", "写入累计（ms）", "同步累计（ms）"), wal_rows)}
</details>
</section>''')


def upload_fk_report(root):
    """Render the experiment that removes the redundant namespace constraint."""
    variants = ("with_fk", "without_fk")
    windows, rows = put_4mib_windows(root, variants)
    for window in windows:
        w, = window["measurements"]
        assert w["settings"] == windows[0]["measurements"][0]["settings"]
        assert w["settings"]["sync_method"] == "fdatasync"
        assert w["schema_proof"] == {
            "uploads_namespace_fk": window["variant"] == "with_fk",
            "uploads_object_fk": True,
            "object_namespace_fk": True,
            "current_upload_fk": True,
        }
    phases, table_rows, data = put_4mib_latency_rows(rows, variants)
    first = rows["first_wave"]["call_latency_paired_95_ms"]["direct_minus_baseline"]
    reused = rows["reused_context"]["call_latency_paired_95_ms"]["direct_minus_baseline"]
    first_low, first_high = first["p95"]
    tail_low, tail_high = reused["p99"]
    assert first_high < 0 and reused["p95"][0] <= 0 <= reused["p95"][1] and tail_low > 0
    anchor = "candidate-cache-upload-namespace-fk"
    print(f'''<section aria-labelledby="{anchor}">
<h4 id="{anchor}">4 MiB 写入的目录外键对照</h4>
<p>四窗固定同一个 610861b 客户端 ELF，两侧各部署四个实例。仅在候选的独立测试库移除上传表到命名空间的直接外键。上传到对象的复合外键、对象到命名空间的外键和已发布上传指针外键保留。每窗验证有效上传能登记、跨命名空间上传被复合外键拒绝，四窗合计通过 768 次写后读回校验。</p>
<p>所有窗口保留同步提交、fdatasync、fsync 和完整页写入。Mooncake 取同窗数据，差值按候选元戎减对照端计算。</p>
<p>移除外键后，元戎首波 p95 降低，配对 95% 区间为 {first_low:+.2f} 至 {first_high:+.2f} ms。复用 p95 的区间跨零，复用 p99 的区间为 {tail_low:+.2f} 至 {tail_high:+.2f} ms。综合两种场景，保留现有约束。</p>
{chart(anchor, data, phases["first_wave"], category_labels=("保留", "移除冗余外键"))}
{table(("场景", "保留 p95（ms）", "移除 p95（ms）", "候选减同窗 Mooncake 95% 区间（ms）",
        "候选减元戎基线 95% 区间（ms）"), table_rows)}
</section>''')


def xfs_wal_report(root, inventory=False):
    """Render the exact replay candidate's traced WAL sync stages."""
    assert (root / "terminal").read_text().strip() == "verify=0"
    verify(root, "results.sha256")
    source = read(root, "summary.json")
    revision = FILE_INVENTORY if inventory else REBASE_PERF
    assert source["status"] == "PASS" and source["source"] == revision and source["diagnostic_only"]
    assert source["verified_samples"] == 192 and 0 <= source["clock_uncertainty_ns"] < 1_000_000
    groups = {(row["backend"], row["phase"]): row["milliseconds"] for row in source["groups"]}
    assert set(groups) == {(backend, phase) for backend in ("yr", "mc") for phase in ("first_wave", "reused_context")}
    stages = (("", "阶段总耗时"), ("_fdatasync", "WAL fdatasync"), ("_xfs_data_wait", "XFS 文件回写等待"),
              ("_xfs_log_lsn", "XFS 日志提交"), ("_xfs_block_flush", "块设备刷新调用"),
              ("_offcpu_runnable", "等待 CPU 调度"))
    rows = []
    for stage, label in (("overlap.admission", "登记"), ("publish", "发布")):
        if not inventory:
            for phase in ("first_wave", "reused_context"):
                yr = groups["yr", phase]
                sync = yr[stage + "_fdatasync"]["p95"]
                assert 0 < .9 * sync <= yr[stage + "_xfs_data_wait"]["p95"] <= sync
        for suffix, phase_label in stages:
            values = [groups["yr", phase][stage + suffix] for phase in ("first_wave", "reused_context")]
            rows.append((f"{label} · {phase_label}", *(f'{row[q]:.3f}' for row in values for q in ("p50", "p95"))))
    anchor = "candidate-cache-xfs-wal-rebase"
    formal = "candidate-cache-community-rebase"
    detail = ""
    explanation = "登记和发布的 WAL 同步时间主要落在 XFS 文件回写等待。探针中的日志提交、块设备刷新调用和等待 CPU 调度占比很小。"
    if inventory:
        anchor = "candidate-cache-inventory-c1-wal"
        formal = "candidate-inventory-formal"
        explanation = "WAL 同步和内核子阶段按同一 PostgreSQL 连接 PID 与 API 窗口匹配。"
        details = (
            ("yr", "operation", "元戎 Put"),
            ("mc", "operation", "Mooncake Put"),
            ("yr", "sdk_buffer_prepare", "元戎 SDK 缓冲准备"),
            ("yr", "sdk_publish_union", "元戎 SDK 载荷与清单发布区间并集"),
            ("mc", "mc.key_lock", "Mooncake 锁"),
            ("mc", "mc.lookup", "Mooncake 查找"),
            ("mc", "mc.payload_put", "Mooncake 载荷写入"),
        )
        detail = "\n" + table(("阶段（ms）", "首波 p50", "首波 p95", "复用 p50", "复用 p95"), [
            (label, *(f'{groups[side, phase][key][q]:.3f}'
                      for phase in ("first_wave", "reused_context") for q in ("p50", "p95")))
            for side, key, label in details
        ])
    print(f'''<section aria-labelledby="{anchor}">
<h4 id="{anchor}">单并发 4 MiB 写入的 WAL 与 XFS 分解</h4>
<p>候选 <code>{revision[:7]}</code>。双方各 4 个数据实例，单并发，每侧首波和复用各 48 次，共 192 次写后校验通过。目录位于 <code>/home</code> XFS，保留同步提交、<code>fdatasync</code>、<code>fsync</code> 和完整页写入。</p>{detail}
{table(("元戎阶段（ms）", "首波 p50", "首波 p95", "复用 p50", "复用 p95"), rows)}
<p>{explanation}各阶段分位数独立统计，嵌套阶段会重叠。探针运行用于定位，正式延迟见<a href="#{formal}">同配置四窗</a>。</p>
</section>''')


def catalog_flush_report(root):
    """Compare per-request SQL and SDK spans in the instrumented 4 MiB run."""
    assert (root / "terminal").read_text().strip() == "verify=0"
    verify(root, "results.sha256")
    receipt, summary = (read(root, name) for name in ("window.jsonl", "summary.json"))
    assert receipt["source"] == summary["source"] == PUBLICATION_LOCK
    assert summary["status"] == "PASS" and summary["diagnostic_only"]
    assert receipt["samples"] == summary["verified_samples"] == 192
    assert receipt["instances"] == 4 and receipt["pool_min_idle_conns"] == 8
    assert receipt["settings"]["commit"] == "on" and receipt["settings"]["sync_method"] == "fdatasync"
    assert summary["matched_fdatasync"] > 0
    groups = {(r["backend"], r["phase"]): r["milliseconds"] for r in summary["groups"]}
    cases = {"first_wave": "首波", "reused_context": "复用"}
    assert set(groups) == {(side, phase) for side in ("yr", "mc") for phase in cases}
    overview = []
    for phase, label in cases.items():
        overview.append((label, *(paired([groups[side, phase]["operation"][stat] for side in ("yr", "mc")])
                                  for stat in ("p50", "p95", "max"))))

    stages = (
        ("目录准入", "overlap.admission"),
        ("目录准入内的 WAL 刷盘", "overlap.admission_fdatasync"),
        ("SDK 共享缓冲准备", "sdk_buffer_prepare"),
        ("SDK 载荷与 manifest 发布", "sdk_publish_union"),
        ("目录发布", "publish"),
        ("目录发布内的 WAL 刷盘", "publish_fdatasync"),
        ("目录解锁", "close"),
    )
    breakdown = [(title, *(f'{groups["yr", phase][stage][stat]:.2f}'
                           for phase in cases for stat in ("p50", "p95"))) for title, stage in stages]
    tail = summary["slow_cold"][0]
    assert tail["operation_ns"] / 1e6 == groups["yr", "first_wave"]["operation"]["max"]
    tail_times = [tail[stage] / 1e6 for stage in ("operation_ns", "overlap.admission_ns",
                  "overlap.admission_fdatasync_ns", "sdk_buffer_prepare_ns")]
    total, admission, flush, prepare = tail_times
    anchor = "candidate-cache-c1-wal-phases"
    print(f'''<section aria-labelledby="{anchor}">
<h4 id="{anchor}">4 MiB 单并发写入的目录、WAL 和 SDK 分段</h4>
<p>两侧各部署四个数据实例，单并发请求每波使用一个实例。元戎目录使用 8 条空闲连接、通用计划、同步提交和 fdatasync。同一请求的 PostgreSQL PID 与 WAL 刷盘区间关联，192 次写后读回校验通过，匹配 {summary["matched_fdatasync"]} 次刷盘。该轮带探针，正式性能用上面的无探针四窗结果。</p>
{table(("元戎 / Mooncake", "p50（ms）", "p95（ms）", "最大值（ms）"), overview)}
{table(("元戎分段（ms）", "首波 p50", "首波 p95", "复用 p50", "复用 p95"), breakdown)}
<p>候选最慢首波请求为 {total:.2f} ms，同一请求准入 {admission:.2f} ms，包含 {flush:.2f} ms WAL 刷盘，SDK 缓冲准备为 {prepare:.2f} ms。缓冲准备与准入有交叠，刷盘包含在目录阶段内。首波的准入尾延迟在发布行锁改动后仍可见。</p>
</section>''')


def guest_metadata_overlap_report(root):
    """Render exact paired measurements from both metadata write schedules."""
    assert (root / "diagnostic-terminal").read_text().strip() == "verify=0"
    assert (root / "run-terminal").read_text().strip() == "bench=0 cleanup=0"
    verify(root, "diagnostic-results.sha256", "overlap-results.sha256")
    run, result, coverage, correlation = (read(root, name) for name in (
        "summary.json", "overlap-summary.json", "shared-memfd-observation.json", "correlation-summary.json",
    ))
    assert run["status"] == result["status"] == coverage["status"] == correlation["status"] == "PASS"
    assert run["pairs_complete"] == run["pairs_planned"] == result["pairs"] == 8
    assert run["reclaimed_trial_caches"] == 32 and not run["cache_reclaim_errors"]
    assert correlation["readbacks"] == 48 and correlation["diagnostic_only"]
    assert correlation["summary_sha256"] == sha256((root / "summary.json").read_bytes()).hexdigest()
    arms = ("baseline", "overlap")
    sequence = [run["variant_by_pair"][str(pair)] for pair in range(1, 9)]
    assert sequence == ["baseline", "overlap", "overlap", "baseline"] * 2
    assert run["kas_by_variant"] == dict.fromkeys(arms, PARALLEL_WARMUP)
    for digest_field in ("orchestrator_sha256_by_variant", "firecracker_sha256_by_variant"):
        assert set(run[digest_field]) == set(arms) and len(set(run[digest_field].values())) == 1
    assert set(coverage["witnesses"]) == set(arms)
    for arm in arms:
        witness = coverage["witnesses"][arm]
        assert witness["kas"] == PARALLEL_WARMUP and sequence[witness["pair"]-1] == arm
        assert witness["elf_sha256"] == run["orchestrator_sha256_by_variant"][arm]
        assert any(region["bytes"] >= 4 << 20
                   for obj in witness["shared_memfd_files"] for region in obj["overlaps"])

    cases = (
        ("前端启动至完整读回", "start_plus_read_ns", "fresh_frontend"),
        ("复用前端恢复至完整读回", "complete_ns", "reused_frontend_new_vm"),
        ("新快照空缓存读回", "cold_restore_ns", None),
        ("快照 API", "snapshot_ns", None),
        ("编排器快照准备", "prepare_ns", None),
        ("Firecracker 创建快照", "vmm_ns", None),
        ("处理 rootfs 差量", "rootfs_ns", None),
        ("本地元数据写入", "metadata_ns", None),
        ("rootfs 处理结束至准备完成", "after_rootfs_ns", None),
    )
    request_keys = {(pair, side) for pair in range(1, 9) for side in SIDES}
    by_snapshot = {(r["pair"], r["provider"]): r for r in result["rows"]}
    assert len(result["rows"]) == len(by_snapshot) == len(request_keys) and set(by_snapshot) == request_keys
    original_snapshots = run["snapshot_write"]
    assert len(original_snapshots) == len(request_keys)
    assert {(row["pair"], row["provider"]) for row in original_snapshots} == request_keys
    for item in original_snapshots:
        trace = by_snapshot[item["pair"], item["provider"]]
        assert item["byte_correct"] and item["snapshot_cleanup"]
        assert all(item[k] == trace[k] for k in ("variant", "snapshot_ns", "cold_restore_ns"))
    chart_data, display_rows = {}, []
    for label, key, phase in cases:
        measurements = run["rows"] if phase else result["rows"]
        selected = [row for row in measurements if not phase or row["phase"] == phase]
        assert len(selected) == len(request_keys)
        assert {(row["pair"], row["provider"]) for row in selected} == request_keys
        assert all(row["variant"] == sequence[row["pair"]-1] for row in selected)
        data = {}
        for metric, calculate in (("p50", median), ("最大值", max)):
            stat = [[calculate([row[key] for row in selected if row["variant"] == arm and row["provider"] == side])
                     / 1e6 for side in SIDES] for arm in arms]
            data[metric] = series(stat)
        chart_data[label] = data
        display_rows.append((label, *(paired(pair) for metric in data.values() for pair in metric["pairs"])))

    for arm in arms:
        for side in SIDES:
            times = [r["overlap_ns"] for r in result["rows"] if r["variant"] == arm and r["provider"] == side]
            assert len(times) == 4
            assert result["groups"][arm][side]["overlap_ns"]["p50_ms"] == median(times) / 1e6
            if arm == "baseline":
                assert all(time == 0 for time in times)
    yr_coverage, mc_coverage = (result["groups"]["overlap"][side]["overlap_ns"]["p50_ms"] for side in SIDES)
    snapshot_timing = chart_data["快照 API"]
    prepare_timing = chart_data["编排器快照准备"]["p50"]["pairs"]
    post_rootfs = chart_data["rootfs 处理结束至准备完成"]["p50"]["pairs"]
    assert all(a < b for a, b in zip(*snapshot_timing["最大值"]["pairs"]))
    assert prepare_timing[0][0] < prepare_timing[1][0]
    assert post_rootfs[0][0] > post_rootfs[1][0]
    anchor = "candidate-metadata-write-overlap"
    print(f'''<section aria-labelledby="{anchor}">
<h4 id="{anchor}">本地元数据写入与快照准备并行</h4>
<p>同一编排器、Firecracker 和后端配置下，串行、并行、并行、串行重复两组。每侧一个 12 GiB 数据实例，元戎另启 Coordinator 和 PostgreSQL。48 次字节校验与同一 UUID 三层日志关联通过，两档均取得元戎共享 memfd 收据。</p>
<p>候选提前开始元数据写入，快照发布与错误清理均等待写入完成。同步落盘保留。并行组本地元数据写入与 Firecracker、内存及 rootfs 阶段的实际重叠 p50 为元戎 {yr_coverage:.2f} ms、Mooncake {mc_coverage:.2f} ms。</p>
<p>元戎 rootfs 结束至准备完成 p50 由 {post_rootfs[0][0]:.2f} ms 降至 {post_rootfs[1][0]:.2f} ms。元戎准备总耗时 p50 上升，两侧快照 API 最大值也上升。本次每档四对，保留串行默认值。</p>
{chart(anchor, chart_data, "快照 API", category_labels=("串行", "并行"))}
{table(("阶段", "串行 p50（ms）", "并行 p50（ms）", "串行最大值（ms）", "并行最大值（ms）"), display_rows)}
</section>''')


def guest_snapshot_detail_report(root):
    """Render the additional envd and snapshot timings from the verified trace."""
    assert (root / "diagnostic-terminal").read_text().strip() == "verify=0"
    assert (root / "run-terminal").read_text().strip() == "bench=0 cleanup=0"
    verify(root, "snapshot-detail.sha256", "diagnostic-results.sha256")
    snapshot = read(root, "snapshot-detail.json")
    correlation = read(root, "correlation-summary.json")
    assert snapshot["status"] == correlation["status"] == "PASS"
    assert correlation["diagnostic_only"] and correlation["readbacks"] == 24 and snapshot["pairs"] == 4
    assert correlation["source"] == PARALLEL_WARMUP
    assert snapshot["trace_sha256"] == sha256((root / "spans.jsonl").read_bytes()).hexdigest()
    rows = snapshot["rows"]
    assert len(rows) == 8
    stages = (
        ("快照 API", "snapshot_ns"), ("编排器快照准备", "preparation_ns"),
        ("Firecracker 创建快照", "create_vmm_ns"), ("导出内存差量", "memory_export_ns"),
        ("处理 rootfs 差量", "rootfs_process_ns"), ("本地元数据写入", "local_metadata_ns"),
        ("envd 进入处理至 open 前", "before_open_ns"), ("envd 用户查询", "user_lookup_ns"),
        ("envd 路径解析", "path_resolution_ns"), ("envd stat", "stat_ns"),
    )
    data, cells = {}, []
    for title, key in stages:
        vals = [[snapshot["groups"][side][key][metric] for side in SIDES] for metric in ("p50_ms", "max_ms")]
        for side_index, side in enumerate(SIDES):
            subset = [row for row in rows if row["provider"] == side]
            assert {row["pair"] for row in subset} == {1, 2, 3, 4}
            assert (vals[0][side_index], vals[1][side_index]) == (
                median(row[key] for row in subset) / 1e6, max(row[key] for row in subset) / 1e6,
            )
        data[title] = {"时延": series(vals)}
        cells.append((title, paired(vals[0]), paired(vals[1])))
    cold = {r["provider"]: r["metrics"]["file_read_ns"]["p50_ms"] for r in correlation["rows"]
            if r["phase"] == "written_snapshot_readback"}
    yr_tail, mc_tail = (max((row for row in rows if row["provider"] == side),
                            key=lambda row: row["snapshot_ns"]) for side in SIDES)
    anchor = "candidate-guest-snapshot-detail"
    print(f'''<section aria-labelledby="{anchor}">
<h4 id="{anchor}">Guest 冷读与快照准备细分</h4>
<p>延续三层诊断的配置和 4 对请求。24 次字节校验、同请求 UUID 关联及共享 memfd 核对通过。新快照空缓存文件请求 p50 为 {paired([cold[side] for side in SIDES])} ms。envd 在 open 前为 {paired(data["envd 进入处理至 open 前"]["时延"]["pairs"][0])} ms，此轮快慢方向与上一轮相反。</p>
<p>元戎第 {yr_tail["pair"]} 对的快照 API 用时 {yr_tail["snapshot_ns"]/1e6:,.2f} ms，其中本地元数据写入 {yr_tail["local_metadata_ns"]/1e6:,.2f} ms。Mooncake 第 {mc_tail["pair"]} 对 API 用时 {mc_tail["snapshot_ns"]/1e6:,.2f} ms，其中 Firecracker 创建快照 {mc_tail["create_vmm_ns"]/1e6:,.2f} ms。本地元数据跨度包含序列化、写入和同步落盘，Firecracker 跨度包含创建接口等待。</p>
<p>各阶段的最大值可能来自不同试次。envd 的子阶段包含在 open 前；Firecracker、内存、rootfs 和元数据在快照准备之内。</p>
{chart(anchor, data, "本地元数据写入", category_labels=("p50", "最大值"))}
{table(("阶段", "元戎 / Mooncake p50（ms）", "元戎 / Mooncake 最大值（ms）"), cells)}
</section>''')


def prepare_rows(devices, pair):
    samples = [devices[pair, side] for side in SIDES]
    timelines = [sample["preparation_timeline"] for sample in samples]
    rows = []
    for key, caption in (("create_fc", "Firecracker 创建快照"), ("memory", "导出内存差量"), ("export_rootfs", "导出 rootfs 差量")):
        stages = [item["stages"][key] for item in timelines]
        rows.append((caption, paired([item["duration_ns"] / 1e6 for item in stages]),
                     paired([item["prior_gap_ns"] / 1e6 for item in stages])))
    rows.append(("rootfs 导出后至准备结束", paired([item["after_rootfs_export_ns"] / 1e6 for item in timelines]), "—"))
    dirty = [item.get("firecracker_dirty_memory_ns") for item in timelines]
    if any(value is not None for value in dirty):
        duration = (" / ".join("—" if value is None else f"{value/1e6:,.2f}" for value in dirty)
                    if None in dirty else paired([value / 1e6 for value in dirty]))
        rows.insert(1, ("Firecracker 读取脏页（计入内存导出前间隔）", duration, "—"))
    return rows


def dirty_tail_rows(devices, candidate, snapshot_tail):
    rows = []
    gaps = {}
    for pair in candidate:
        samples = [devices[pair, side] for side in SIDES]
        dirty = [sample["preparation_timeline"].get("firecracker_dirty_memory_ns") for sample in samples]
        if None not in dirty:
            gaps[pair] = dirty[0] - dirty[1]
    dirty_tail = max(gaps, key=gaps.get) if gaps else snapshot_tail
    pairs = (snapshot_tail, dirty_tail) if dirty_tail != snapshot_tail and gaps[dirty_tail] > 0 else (snapshot_tail,)
    for pair in pairs:
        samples = [devices[pair, side] for side in SIDES]
        dirty = [sample["preparation_timeline"].get("firecracker_dirty_memory_ns") for sample in samples]
        disk = " / ".join(f'{sample["preparation"]["util_pct"]:.1f}' if sample["preparation"]["coverage"] == 1 else "—"
                          for sample in samples)
        rows.append((f"第 {pair} 对", paired([sample["snapshot_ns"] / 1e6 for sample in samples]),
                     paired([sample["preparation"]["duration_ns"] / 1e6 for sample in samples]),
                     paired([sample["upload"]["duration_ns"] / 1e6 for sample in samples]),
                     paired([value / 1e6 for value in dirty]) if None not in dirty else "—", disk))
    return rows


def guest_http_report(results, summary, upload, groups, records, witnesses, tail_context, devices, create, controls):
    anchor = "candidate-guest-parallel-warmup"
    data, e2e, phases, tails = {}, [], [], []
    comparisons = {row["case"]: row["cohorts"] for row in results["comparisons"]}
    effects = guest_p95_effects(summary, upload)
    for label, case, field in GUEST_CASES:
        values = comparisons[case]
        data[label] = {q: series([[values[arm][field][side][q + "_ms"] for side in SIDES] for arm in ARMS])
                       for q in ("p50", "p95")}
        gap, low, high = effects[label]["candidate"]
        yr, mc = data[label]["p95"]["pairs"][1]
        assert abs(gap - (yr - mc)) < .001
        e2e.append((label, *(paired(data[label][q]["pairs"][i]) for i in range(2) for q in ("p50", "p95")),
                    f"[{low:+,.2f}, {high:+,.2f}]"))
    candidate = sorted(int(pair) for pair, arm in summary["variant_by_pair"].items() if arm == "borrowed")
    for case, label in HTTP_READ_CASES:
        def difference(pair):
            yr, mc = (records[pair, side, case]["file_http"]["file_read_ns"] for side in SIDES)
            return yr - mc

        tail = max(candidate, key=difference)
        breakdown = []
        for key, stage in HTTP_READ_STAGES:
            name = f"{label} · {stage}"
            stage_groups = [[groups[arm, side, case]["measurements"][key] for side in SIDES] for arm in ARMS]
            data[name] = {q: series([[s[q + "_ns"] / 1e6 for s in group] for group in stage_groups]) for q in ("p50", "p95")}
            phases.append((name, *(paired(data[name][q]["pairs"][i]) for i in range(2) for q in ("p50", "p95"))))
            yr, mc = (records[tail, side, case]["file_http"][key] for side in SIDES)
            breakdown.append(f"{(yr - mc) / 1e6:+,.2f}")
        contexts = [tail_context[case, side] for side in SIDES]
        for side, context in zip(SIDES, contexts):
            assert context["pair"] == tail and context["file_http"] == records[tail, side, case]["file_http"]
            assert 0 <= context["cache_span_union_ns"] <= context["post_create_pre_delete_ns"]
        coverage = " / ".join(f'{context["cache_span_union_ns"]/1e6:,.2f}' for context in contexts)
        tails.append((label, str(tail), *breakdown, coverage))
    uploads = {(r["pair"], r["provider"]): r for r in upload["rows"]}
    worst = max(candidate, key=lambda n: uploads[n, "yuanrong"]["sync_upload_ns"] - uploads[n, "mooncake"]["sync_upload_ns"])
    upload_details = []
    for side, label in zip(SIDES, ("元戎", "Mooncake")):
        row = uploads[worst, side]
        name, interval = max(row["artifact_intervals_unix_ns"].items(), key=lambda item: item[1][1])
        sample = devices[worst, side]["upload"]
        disk = [f'{sample[k]:,.2f}' for k in ("util_pct", "write_await_ms")] if sample["coverage"] == 1 else ["—", "—"]
        upload_details.append((label, f'{row["sync_upload_ns"]/1e6:,.2f}',
                               f'<code>{escape(name)}</code> · {(interval[1]-interval[0])/1e6:,.2f}', *disk))
    headers = ("串行 p50", "串行 p95", "并行 p50", "并行 p95")
    serial_maps, parallel_maps = (len(witnesses[arm]["shared_memfd_files"]) for arm in ARMS)
    create_charts, create_rows, _ = cold_create_metrics(create)
    data.update(create_charts)
    writes = [controls["cohorts"][arm]["values"] for arm in ARMS]
    checkpoint_rows = [(label, *(paired([group[side][key][q + "_ns"] / 1e6 for side in SIDES])
                                  for group in writes for q in ("p50", "p95"))) for key, label in STAGES]
    snapshot_pair, = [r for r in controls["cohorts"]["borrowed"]["paired"] if r["pair"] == worst]
    upload_breakdown = [(label, paired([snapshot_pair[side][key] / 1e6 for side in SIDES]))
                        for key, label in (("total_ns", "快照 API"), *STAGES)]
    checkpoint_tail = max(controls["cohorts"]["borrowed"]["paired"], key=lambda r: r["delta_ns"]["total_ns"])
    tail_pair = checkpoint_tail["pair"]
    prepare_detail = prepare_rows(devices, tail_pair)
    tail_details = dirty_tail_rows(devices, candidate, tail_pair)
    print(f'''<section aria-labelledby="{anchor}">
<h4 id="{anchor}">目录并行预热的 Guest 端到端复验</h4>
<p>天梯共 40 对，每版 20 对。两版均用 8 条空闲连接，每侧 1 个数据实例和 12 GiB 载荷容量。160 次原制品恢复和 80 次空 XFS 缓存的新快照恢复均通过 4 MiB 字节校验。</p>
{chart(anchor,data,"复用前端恢复至完整读回",(HEAD,PARALLEL_WARMUP))}
{table(("场景（ms）",*headers,"并行候选 p95 元戎减 Mooncake 95% 区间"),e2e)}
<details><summary>新快照空缓存恢复的 Create 分段</summary>
{table(("阶段（ms）",*headers,f"第 {create['pair']} 对 · 元戎 / Mooncake"),create_rows)}
</details>
<h5>Guest 文件 HTTP 请求分段</h5>
<p>响应头等待包含连接、TLS、重试及服务端返回响应头之前的工作。响应体阶段覆盖传输、读取和 SDK 返回。各阶段按试次分别计算 p50、p95。</p>
{table(("HTTP 阶段（ms）",*headers),phases)}
<p>下表选取并行组里每个场景文件请求差值最大的一对。三段差值在同一对内加总为总差值。最后一列是同一 Guest 在 Create 结束至 Delete 开始窗口内的缓存和范围读取跨度并集。</p>
{table(("元戎减 Mooncake（ms）","试次","文件请求总耗时","准备请求","等待响应头","响应体至 SDK 返回","缓存跨度覆盖（元戎 / Mooncake）"),tails)}
<h5>同步上传差值最大的试次</h5>
<p>并行组第 {worst} 对的最晚完成制品及磁盘状态如下。磁盘值来自该阶段覆盖的 sda 一秒采样。</p>
{table(("后端","同步上传（ms）","最后完成制品及耗时（ms）","sda 使用率（%）","sda 写入等待（ms）"),upload_details)}
<details><summary>快照 API 的编排与上传分段</summary>
{table(("阶段（ms）",*headers),checkpoint_rows)}
{table((f"第 {worst} 对 · 阶段（ms）","元戎 / Mooncake"),upload_breakdown)}
<p>并行组快照 API 差值最大的是第 {tail_pair} 对。准备阶段按 Firecracker、内存、rootfs 三个跨度拆解。间隔表示前一跨度结束至当前跨度开始，第一项从快照准备开始计时。</p>
{table((f"第 {tail_pair} 对 · 快照准备（ms）","阶段耗时（元戎 / Mooncake）","阶段前间隔（元戎 / Mooncake）"),prepare_detail)}
<p>下表列出快照 API 差值最大的一对。如果脏页读取元戎慢于 Mooncake 且差值最大的是另一对，也一并列出。设备使用率来自快照准备区间内的一秒采样。脏页读取已计入准备阶段。数值按元戎 / Mooncake 排列。</p>
{table(("试次","快照 API（ms）","快照准备（ms）","同步上传（ms）","Firecracker 读取脏页（ms）","准备阶段 sda 使用率（%）"),tail_details)}
</details>
<p>目录准入、SDK 写入和 WAL 锁等待的精细归因见<a href="#candidate-guest-storage-wal">同次上传分段</a>。</p>
<p>本轮串行和并行组分别核对了 {serial_maps} 和 {parallel_maps} 个元戎 worker 与编排器 SDK 的共享 memfd，匹配设备号、inode 和偏移区间。部署角色及缓存复制边界见<a href="#candidate-guest-admission-overlap">同节点部署图</a>。</p>
</section>''')


def pr_summary(guest_root, cache_root):
    results, summary, upload, *_ = guest_http_input(guest_root)
    cache = cache_input(cache_root, "cache-warmup")
    comparisons = {r["case"]: r["cohorts"]["borrowed"] for r in results["comparisons"]}
    effects = guest_p95_effects(summary, upload)
    lines = [f"#### 并行目录预热候选 `{PARALLEL_WARMUP[:7]}`", "",
             "天梯 Guest 每侧 1 实例、12 GiB，40 对均通过校验。缓存每侧 4 实例，四窗 13,056 次校验通过。两版均用 8 条空闲目录连接，开启同步提交。", "",
             "| 场景 | 元戎 p50/p95 ms | Mooncake p50/p95 ms | p95 差 95% 区间 ms |",
             "| --- | ---: | ---: | ---: |"]

    def add(label, values, interval):
        lo, hi = interval
        yr, mc = [f"{p50:.2f}/{p95:.2f}" for p50, p95 in values]
        lines.append(f"| {label} | {yr} | {mc} | [{lo:+.2f}, {hi:+.2f}] |")

    for label, case, field in GUEST_CASES:
        stat = comparisons[case][field]
        gap, lo, hi = effects[label]["candidate"]
        assert abs(gap - (stat[SIDES[0]]["p95_ms"] - stat[SIDES[1]]["p95_ms"])) < .001
        add(label, [(stat[side]["p50_ms"], stat[side]["p95_ms"]) for side in SIDES], (lo, hi))
    cases = {(size, concurrency): label for size, concurrency, label in CACHE_CASES}
    phases = {"first_wave": "首波", "reused_context": "复用"}
    actual_cases = {(r["blob_kib"], r["concurrency"], r["phase"]) for r in cache["rows"]}
    assert len(cache["rows"]) == len(actual_cases) and actual_cases == {(*case, phase) for case in cases for phase in phases}
    for row in cache["rows"]:
        label = cases[row["blob_kib"], row["concurrency"]] + " · " + phases[row["phase"]]
        groups = row["groups"]
        values = [groups[key]["latency_ms"] for key in ("yuanrong_prewarm", "mooncake_prewarm_windows")]
        add(label, [(stat["p50"], stat["p95"]) for stat in values],
            row["call_latency_paired_95_ms"]["direct_minus_concurrent_mooncake"]["p95"])
    page = "https://yche.me/ops/kasandbox-pr258-split-20261129.html"
    lines += ["", f"[Guest、分段和共享内存]({page}#candidate-guest-parallel-warmup) · "
                  f"[缓存与吞吐]({page}#candidate-cache-parallel-warmup) · "
                  f"[前一候选的 Guest]({page}#candidate-guest-admission-overlap) · "
                  f"[前一候选的缓存]({page}#candidate-catalog-admission-overlap)"]
    print("\n".join(lines))


def rebase_pr_summary(cache, guest=None):
    """Format the current candidate's paired latency evidence for the PR."""
    page = "https://yche.me/ops/kasandbox-pr258-split-20261129.html"
    candidate = cache["source"]["prewarm"]
    cache_section, guest_section = {
        REBASE_PERF: ("candidate-cache-community-rebase", "candidate-guest-perf-rebase"),
        PUBLISH_RELEASE: ("candidate-cache-batched-publication", "candidate-guest-batched-publication"),
    }[candidate]
    lines = [f"#### 主线性能候选 `{candidate[:7]}`", "",
             "缓存每侧 4 实例，同配置四窗 13,056 次字节校验通过。目录使用 8 条空闲连接和同步提交。"]
    if guest is not None:
        lines.append("Guest 每侧 1 实例，40 对端到端试次、240 次 4 MiB 读回均正确，两版均观察到共享 memfd。")
    lines += ["", "| 场景 | 元戎 p50/p95 ms | Mooncake p50/p95 ms | p95 差 95% 区间 ms |",
              "| --- | ---: | ---: | ---: |"]

    def add(name, yr, mc, interval):
        low, high = interval
        lines.append(f"| {name} | {yr[0]:.2f}/{yr[1]:.2f} | {mc[0]:.2f}/{mc[1]:.2f} | [{low:+.2f}, {high:+.2f}] |")

    if guest is not None:
        result, summary, upload, _ = guest
        assert result["source"] == dict(baseline=cache["source"]["baseline"], borrowed=candidate)
        cohorts = {row["case"]: row["cohorts"]["borrowed"] for row in result["comparisons"]}
        effects = guest_p95_effects(summary, upload)
        for label, case, field in GUEST_CASES:
            statistics = cohorts[case][field]
            values = [(statistics[side]["p50_ms"], statistics[side]["p95_ms"]) for side in SIDES]
            delta, lo, hi = effects[label]["candidate"]
            assert abs(delta - values[0][1] + values[1][1]) < .001
            add(label, *values, (lo, hi))
    rows = {(r["blob_kib"], r["concurrency"], r["phase"]): r for r in cache["rows"]}
    assert len(rows) == 6
    for size, concurrency, case in CACHE_CASES:
        for phase, phase_label in (("first_wave", "首波"), ("reused_context", "复用")):
            row = rows[size, concurrency, phase]
            vals = [row["groups"][group]["latency_ms"] for group in ("yuanrong_prewarm", "mooncake_prewarm_windows")]
            add(f"{case} · {phase_label}", *((v["p50"], v["p95"]) for v in vals),
                row["call_latency_paired_95_ms"]["direct_minus_concurrent_mooncake"]["p95"])
    lines += ["", f"[缓存四窗与吞吐]({page}#{cache_section})"]
    if guest is not None:
        lines[-1] += f" · [Guest 与分段]({page}#{guest_section})"
    print("\n".join(lines))


class PageIndex(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.ids = []
        self.anchors = []
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if "id" in attributes:
            self.ids.append(attributes["id"])
        href = attributes.get("href")
        if tag == "a" and href and href.startswith("#"):
            self.anchors.append(href[1:])


def warmup_page(page, guest_root, cache_root):
    text = page.read_text(encoding="utf-8")
    base_anchor = "candidate-catalog-parallel-warmup"
    sections = [
        ("candidate-guest-parallel-warmup", "目录并行预热 Guest 复验", guest_http_report, guest_http_input(guest_root)),
    ]
    if cache_root is not None:
        sections.append(("candidate-cache-parallel-warmup", "目录并行预热缓存对照",
                         cache_report, (cache_input(cache_root, "cache-warmup"),)))
    existing = PageIndex(text)
    ids = set(existing.ids)
    count = len(existing.ids)
    start_tag = f'<section aria-labelledby="{base_anchor}">'
    nav = f'<a href="#{base_anchor}">目录预热与首波读回</a>'
    assert text.count(start_tag) == text.count(nav) == 1
    insertion = text.index("</section>", text.index(start_tag)) + len("</section>")
    for anchor, label, render, inputs in sections:
        output = StringIO()
        with redirect_stdout(output):
            render(*inputs)
        fragment = output.getvalue().rstrip()
        assert fragment.startswith(f'<section aria-labelledby="{anchor}">') and fragment.endswith("</section>")
        index = PageIndex(fragment)
        assert len(index.ids) == len(set(index.ids)) == 4 and anchor in index.ids
        assert set(index.anchors) <= ids
        link = f'<a href="#{anchor}">{label}</a>'
        addition = "\n" + fragment
        if anchor in ids:
            assert set(index.ids) <= ids
            assert text.startswith(addition, insertion), f"{anchor} differs from the verified receipt"
            assert text.count(link) == 1 and f"{nav} · {link}" in text
        else:
            assert ids.isdisjoint(index.ids)
            text = text[:insertion] + addition + text[insertion:]
            text = text.replace(nav, f"{nav} · {link}", 1)
            ids.update(index.ids)
            count += len(index.ids)
        # Navigation is before the sections and may have moved the insertion point.
        start = f'<section aria-labelledby="{anchor}">'
        assert text.count(start) == 1
        insertion = text.index(start) + len(fragment)
        nav = link
    index = PageIndex(text)
    assert set(index.ids) == ids and len(index.ids) == count
    assert all(index.anchors.count(anchor) == 1 for anchor, *_ in sections)
    print(text, end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("guest", "guest-http", "guest-correlated-http", "guest-snapshot-detail",
                                         "guest-metadata-overlap", "guest-firecracker", "guest-rebase",
                                         "guest-publish-release", "guest-upload-wal", "cache", "cache-warmup",
                                         "cache-publication", "cache-rebase", "cache-publish-release", "cache-startup",
                                         "cache-scale-rebase", "cache-scale-inventory", "cache-scale-balanced", "cache-inventory-pressure",
                                         "cache-two-parts", "guest-two-parts", "cache-range-open-batch",
                                         "cache-c1-wal", "cache-wal-sync", "cache-xfs-wal-rebase", "cache-xfs-wal-inventory",
                                         "cache-upload-fk", "progressive", "range-batch", "warmup", "pr-summary",
                                         "pr-rebase-summary", "pr-publish-release-summary", "warmup-page"))
    parser.add_argument("proof", type=Path)
    parser.add_argument("--idle-proof", type=Path)
    parser.add_argument("--cache-proof", type=Path)
    parser.add_argument("--guest-proof", type=Path)
    parser.add_argument("--guest-read-context", type=Path)
    parser.add_argument("--guest-controls", type=Path)
    parser.add_argument("--wal-proof", type=Path)
    parser.add_argument("--site-page", type=Path)
    args = parser.parse_args()
    if args.kind == "guest":
        guest_report(*guest_input(args.proof))
    elif args.kind == "guest-http":
        guest_http_report(*guest_http_input(args.proof))
    elif args.kind == "guest-correlated-http":
        guest_correlated_report(args.proof)
    elif args.kind == "guest-metadata-overlap":
        guest_metadata_overlap_report(args.proof)
    elif args.kind == "guest-snapshot-detail":
        guest_snapshot_detail_report(args.proof)
    elif args.kind == "guest-firecracker":
        firecracker_report(args.proof)
    elif args.kind in ("guest-rebase", "guest-publish-release"):
        revised = args.kind == "guest-publish-release"
        revisions = (REBASE_PERF, PUBLISH_RELEASE) if revised else (REBASE_BASE, REBASE_PERF)
        profile = "gion244" if revised else "gion231"
        guest = guest_rebase_input(args.proof, revisions)
        coverage = None
        if args.guest_read_context is not None:
            coverage = json.loads(args.guest_read_context.read_bytes())
            assert coverage["status"] == "PASS" and coverage["pairs"] == guest[0]["pairs"]
            assert coverage["summary_sha256"] == guest[0]["summary_sha256"]
            assert coverage["trace_sha256"] == guest[2]["trace_file_sha256"]
        guest_rebase_report(*guest, rebase_device_input(args.proof, guest[0], guest[2]),
                            guest_rebase_read_phases(args.proof, guest[1], coverage, profile))
    elif args.kind in ("cache-scale-rebase", "cache-scale-inventory", "cache-scale-balanced"):
        balanced = args.kind == "cache-scale-balanced"
        inventory = args.kind != "cache-scale-rebase"
        observation = args.proof / "matrix/resource-observation/terminal"
        resources = ""
        if inventory and observation.is_file() and observation.read_text().strip() == "verify=0":
            resources = scale_resource_table(args.proof, balanced=balanced)
        report = scale_rebase_input(args.proof, inventory, balanced=balanced)
        scale_rebase_report(report, inventory, resources, balanced=balanced)
    elif args.kind == "cache-two-parts":
        cache_two_parts_report(args.proof)
    elif args.kind == "cache-range-open-batch":
        range_open_batch_report(range_open_batch_input(args.proof))
    elif args.kind == "guest-two-parts":
        if args.guest_controls is None:
            parser.error("--guest-controls is required for guest-two-parts")
        guest_two_parts_report(*guest_two_parts_input(args.proof, args.guest_controls))
    elif args.kind == "cache-inventory-pressure":
        inventory_pressure_report(args.proof)
    elif args.kind == "guest-upload-wal":
        if args.wal_proof is None:
            parser.error("--wal-proof is required for guest-upload-wal")
        guest_upload_wal_report(args.proof, args.wal_proof)
    elif args.kind == "cache-startup":
        cache_startup_report(args.proof)
    elif args.kind == "cache-upload-fk":
        upload_fk_report(args.proof)
    elif args.kind == "cache-wal-sync":
        wal_sync_report(args.proof)
    elif args.kind in ("cache-xfs-wal-rebase", "cache-xfs-wal-inventory"):
        xfs_wal_report(args.proof, args.kind == "cache-xfs-wal-inventory")
    elif args.kind == "cache-c1-wal":
        catalog_flush_report(args.proof)
    elif args.kind in ("cache", "cache-warmup", "cache-publication", "cache-rebase", "cache-publish-release"):
        cache_report(cache_input(args.proof, args.kind))
    elif args.kind in ("progressive", "range-batch"):
        progressive_report(args.proof, by_batch=args.kind == "range-batch")
    elif args.kind == "pr-summary":
        if args.cache_proof is None:
            parser.error("--cache-proof is required for pr-summary")
        pr_summary(args.proof, args.cache_proof)
    elif args.kind in ("pr-rebase-summary", "pr-publish-release-summary"):
        revised = args.kind == "pr-publish-release-summary"
        cache_kind = "cache-publish-release" if revised else "cache-rebase"
        revisions = (REBASE_PERF, PUBLISH_RELEASE) if revised else (REBASE_BASE, REBASE_PERF)
        rebase_pr_summary(cache_input(args.proof, cache_kind),
                          guest_rebase_input(args.guest_proof, revisions) if args.guest_proof else None)
    elif args.kind == "warmup-page":
        if args.site_page is None:
            parser.error("--site-page is required for warmup-page")
        warmup_page(args.site_page, args.proof, args.cache_proof)
    elif args.idle_proof is not None:
        warmup_report(args.proof, args.idle_proof)
    else:
        parser.error("--idle-proof is required for warmup")

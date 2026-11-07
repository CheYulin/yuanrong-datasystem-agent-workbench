# OpenViking × Yuanrong 的 Trace 复现指导

此脚本仅封装已经完成的实验日志采集快照与上游 Trace 分析，不创建业务流量、不补造日志、不切换运行时、不发布网页。构建/工作负载脚本和浏览器验收由实验主流程执行。

## 1. 已核实的工具版本与要求

- 本轮已从官方 DataSystem `master` 浅克隆并核对 `5693607ffadabd4a450e3bceca93ee7373d8defd`（2026-11-06，合入 !2693）。原始父提交为 `e01cbd102eed17ea5488dca21f3234d2e29884b7`。
- [PR2485](https://gitcode.com/openeuler/yuanrong-datasystem/merge_requests/2485) 已在 2026-10-08 合入。原最终 squash 提交为 `74fe5fbdc732d454c6ff5dcaa883a8dbc8a066d0`；PR 的可变来源分支此后发生变化，不用其当前 head 替代最新主干。
- 对应 [RFC1176：读写独立归因](https://gitcode.com/openeuler/yuanrong-datasystem/issues/1176)、[RFC1284：模块化与流水线](https://gitcode.com/openeuler/yuanrong-datasystem/issues/1284) 均为 closed。
- 统一入口为 `python3 scripts/ds_trace_analysis.py`，完整能力由 `.skills/ds-trace-analysis-pipeline/` 规定。源文档为 `docs/source_zh_cn/appendix/trace_analysis_usage.md`。
- 当前源码中 `--help`、`pipeline --help`、`triage run --help`、`package --help` 已执行成功。这里只证明接口可用，尚不证明业务实验已经完成。
- Trace 运行依赖 Python >= 3.9 与标准库；构建 Trace 独立 wheel 另需 setuptools >= 61、wheel >= 0.40。不要用仓库根产品 SDK 的 setup.py 安装 Trace 工具。

```bash
python3 scripts/ds_trace_analysis.py --help
python3 scripts/ds_trace_analysis.py pipeline --help
python3 scripts/ds_trace_analysis.py package --help
```

`run_trace_pipeline.py` 要求源 checkout 保留 `.git` 以记录实际分析器 revision。若使用 wheel，改用上游 `ds-trace-analysis` 入口；wheel 构建脚本会从干净 checkout 写入 `_build_info.json`。runtime/build revision 与 analyzer revision 必须分别记录，不从其中一个推断另一个。

## 2. 采集布局与开关

每次独立执行（本轮为 mode × repeat）使用唯一 Run ID。perf02 中同一执行依次运行 concurrency1/4/16，三者是同一逻辑 Run 内的独立时间窗口/cohort，保留顺序和共享暖缓存，不拆成三个新的 Run。正式 benchmark 与高日志诊断采集分开记录，注明详细日志开销。保存整个输入目录，至少包括 SDK access、SDK INFO、Worker access 与 INFO、业务请求结果、部署/配置、CPU/IO/内存监测。日志在停止写入后归档，避免轮转中间态。

```text
<run-root>/
  client/<client-instance>/ds_client_access*.log*
  client/<client-instance>/ds_client*.INFO*.log*
  worker/<worker-instance>/datasystem_worker*.log*
  application/requests.jsonl
  metadata/runtime-and-config.json
  monitor/<cpu-io-memory-files>
```

Client 进程在任何 SDK 初始化前设置（不是事后给已经启动的进程设置）：

```bash
export DATASYSTEM_CLIENT_LOG_DIR=<run-root>/client/client0
export DATASYSTEM_LOG_MONITOR_ENABLE=true
export DATASYSTEM_MIN_LOG_LEVEL=0
export DATASYSTEM_LOG_V=1
export DATASYSTEM_PERF_TRACE_LOG=true
export DATASYSTEM_MAX_LOG_FILE_NUM=0
```

Worker 根据该版本实际 CLI/配置机制设置：

```text
--log_monitor=true --v=1 --enable_perf_trace_log=true
--slow_log_process_slower_than=1 --slow_log_rpc_slower_than=1
--request_sample_rate=1 --access_sample_rate=1 --diagnostic_sample_rate=1
--max_log_file_num=0
```

这些标志只应作用于本轮专用 Worker/Client，不能改动同机其他服务。采集前记录有效配置，采集后检查 access、RPC/phase 记录是否真实存在。`max_log_file_num=0` 意为不按文件数淘汰，需监测日志盘容量。

特别注意：Client `client_slow_log_process_slower_than` 默认 2000us、`client_slow_log_rpc_slower_than` 默认 5000us；`0` 是关闭，不是全采。`DATASYSTEM_PERF_TRACE_LOG=true` 与 VLOG1 有助于 RPC/相关细节，但并不覆盖上述 Client latencySummary 门限。若部署 SDK 支持在初始化前设置这两个 flag，可设为 1us 并记录有效值；当前 public `KVClientConfig::Builder` 不含这两个 setter，不要假定上述 env 已自动降低它们。无法设定时，在报告中保留 sub-ms phase 未观测边界。本轮实际 experimental Provider 使用公开 KVClient::UpdateConfig，在 Init 之后、业务操作之前将两个门限都设为1us，调用失败会阻止 Provider 创建；trace_threshold_us=1 写入每个 effective-provider-params.json。实际 smoke 已观测1599条 GET/SET latencySummary；正式分析应读取全量覆盖计数，未出现的其他字段仍保持未观测。这里 generic env 警告不表示本轮仍使用默认2ms/5ms门限。

源码证据：

- `src/datasystem/common/log/logging.h`：Client env 名称。
- `src/datasystem/common/log/logging.cpp`：日志初始化、采样默认值、perf flag。
- `src/datasystem/common/flags/common_flag_define.cpp`：四项慢日志门限，0 关闭。
- `src/datasystem/common/log/latency_phase.cpp`：GetClient/ServerLatencyTraceConfig、EmitClientLatencySummary 的总耗时及 phase 双门限。
- `src/datasystem/client/kv_cache/kv_client.cpp`：单/多 Get 均记录 `DS_KV_CLIENT_GET`；Set 为 `DS_KV_CLIENT_SET`，部分 batch 为 `DS_KV_CLIENT_MSET`。

## 3. 手动执行封装脚本

脚本放在 agent-workbench；原始日志、快照和输出应在 Git 仓库外。`--source-head` 是实际构建/解释本轮日志的已核实源码 SHA；不要直接拿分析器版本冒充部署版本。以下仅在运行时确实构建自此 SHA 时使用这个值。

```bash
python3 <agent-workbench>/run_trace_pipeline.py \
  --analyzer-source <latest-datasystem-checkout> \
  --source-head 5693607ffadabd4a450e3bceca93ee7373d8defd \
  --source-base e01cbd102eed17ea5488dca21f3234d2e29884b7 \
  --run tree-c1=<logs>/tree-c1 \
  --run grep-c8=<logs>/grep-c8 \
  --work-dir <artifacts>/trace-analysis \
  --jobs 1 --preflight-only
```

检查预检 stdout/stderr，再在同一目录运行同一命令，移除 `--preflight-only` 并加 `--resume`。`--resume` 是对已创建快照/manifest 的显式复用；输入/归档变化会拒绝继续，应创建新目录或新逻辑 Run。

脚本先校验路径、Run ID 与源码 SHA，确认工作目录和输入树互不包含；快照全部常规文件，记录逐文件 SHA/字节数并复核采集中未变化。内部 symlink 别名不重复归档，其目标常规文件仍在包内；逃逸到 Run 外的 symlink 会拒绝，需先把目标实际日志复制进来。已经提供 tar/tar.gz 的 Run 会复制并校验完整包。随后生成 manifest，执行官方 preflight，再调用官方 pipeline。默认 jobs=1；不配置 auto，因为后者要求八阶段实测内存估计，不能猜测。

`work-dir` 下的 `archives/` 是受 receipt 保护的输入快照，`attempts/<UTC>/` 保留每次 stdout、stderr、命令、耗时和 wrapper receipt，`pipeline.manifest.json` 保存 Run/源版本/PR/issue 引用。`report/` 是原始上游输出，`trace-audit.json` 汇总阶段门禁和已观测缺证据理由。

封装不修改已封存的 publication。失败后先看最新 attempt stderr，再在相同参数下 `--resume`；不要删掉整个输出重跑。独立新实验使用新 ID 与新 work-dir，不能把多次业务执行混成一个 Run。

## 4. 官方等价命令

封装生成的 manifest 每个 Run 的 `inputs` 与 `input_archive` 都指向完整日志归档，不按单 Trace 拆包；`top=0` 表示全量已采集数据。`source_head`、`source_base` 均必填，`pr` 为整数 2485，不是 URL。

```bash
python3 <ds-source>/scripts/ds_trace_analysis.py pipeline \
  --manifest <work-dir>/pipeline.manifest.json --preflight-only
python3 <ds-source>/scripts/ds_trace_analysis.py pipeline \
  --manifest <work-dir>/pipeline.manifest.json \
  --output <work-dir>/report --jobs 1 --resume
```

完整 raw Client/Worker 日志可以直接输入 preflight、Triage 与每 Run 的读/写/Evidence/NUMA/issues 阶段；但本轮真实执行发现，此 revision 的 suite 发布还要求原始归档的成员文件名带有 Trace ID 与固定 GET 时延桶。普通原始日志文件名不满足该契约，所有模型通过之后仍会在 suite.py:269 因 unmatched Trace IDs 失败。详见下文真实失败记录。不能将成功请求放入 core 目录来绕过，这会被套件错误归到“错误采样（无时延桶）”。若确需 core/time 子集，最新 collector 的 `--max-traces=0` 会报错，默认96会对每 filter 随机采样；全量采集必须设置大于实际 Trace 总数的明确正整数并复核选中总量。collector 目前支持的自定义桶也不自动等同于 suite 所识别的固定桶。

```bash
python3 <ds-source>/scripts/perf_analyze/trace_collector.py \
  --type all-core --collected-dir <absolute-client-dir> \
  --logs-dir <absolute-worker-dir> --output-dir <absolute-collect-dir> \
  --max-traces 1000000 --jobs 4
python3 <ds-source>/scripts/perf_analyze/trace_collector.py \
  --type time-buckets --ops DS_KV_CLIENT_GET,DS_KV_CLIENT_SET,DS_KV_CLIENT_MSET \
  --ranges 0,1000 1000,5000 5000 \
  --collected-dir <absolute-client-dir> --logs-dir <absolute-worker-dir> \
  --output-dir <absolute-collect-dir> --max-traces 1000000 --jobs 4
```

同一 Run 的 all-core/time 进入同一个 Run。Collector 的路径默认相对于脚本目录，跨目录自动化必须用绝对路径。Triage 接受目录/归档，但完整 pipeline 拒绝把一份独立 Trace 文件当一个 cohort。tar 默认预算为 10,000 members、总展开 1GiB、单 member 512MiB，超限由 preflight 报错，不能默默少读。

## 5. 核验与解释边界

必须逐项检查：

1. `report/pipeline.validation.json` 对应本次 attempt，所有 Run 的 triage/evidence/bottleneck/write/numa/issues 均 valid。
2. 其 `suite.analysis` 指向的实际 publication 与其中的 `publication.validation.json`，不能只看旧 root compatibility manifest。
3. 每 Run 的 `evidence.json`、`bottleneck.analysis.json`、`write.refined.analysis.json`、`numa.analysis.json`、`issues.analysis.json`、`run.summary.json` 与各 provenance/execution 记录。
4. 页面中的未采集/缺 Worker/unknown/重试未重建均保留为 null/未观测，不能填零。SDK batch请求数、key 数、Provider callback 次数与业务请求数不是同一分母。GET 与 SET 分别分析；控制操作不能当字节传输。
5. `network_residual_us` 是 RPC通信/框架残差，不是纯网络 RTT。只在同进程/同调用计时域内求差，不对跨主机单调时钟直接相减。相近时间或同 key 不足以证明精确请求关联。
6. 热查询命中后可能不再访问 Yuanrong SDK；仅有 SDK latency 不能证明 OpenViking 端到端收益。需结合应用整轮 goodput/P50/P99、Provider callback、缓存命中/回源与 CPU/IO 监控。

`trace-audit.json` 仅作结构门禁；`complete=true` 只表示 wrapper 的分析生成步骤完成。仍需真实浏览器在桌面/窄屏滚动并交互，调用 `ReportRegistry.audit({requireComplete:true,checkLayout:true})`，核对所有四类 Run 页、筛选、Trace 点、下载、导航及横向溢出。它不替代业务端到端验证或故障验收。

离线打包必须在模型与浏览器验收后执行：

```bash
python3 <ds-source>/scripts/ds_trace_analysis.py package \
  --root <work-dir>/report --output <artifacts>/trace-offline \
  --entry index.html --zip <artifacts>/trace-offline.zip
```

若入口只包含动态依赖，按官方 `package --help` 加实际 suite manifest 或额外 `--entry`，不要猜测 sealed publication 路径。解压到干净目录，再验证相对链接与交互；CRC/hash 本身不能证明网页可用。公开报告使用脱敏后的结果与来源说明，原始私有日志保留在实验工作目录。

## 本轮真实计时口径补充

应用 operations.jsonl 中 duration_ns 是 Python 调用原生 binding 前至返回的区间，包含调用参数/结果转换、返回时重新取得GIL等绑定开销；其后 canonical/hash 验证与写记录不计入该延迟，但会消耗CPU/GIL并影响混合 cohort wall/goodput。end_monotonic_ns 在验证后记录；计算应用调用区间重叠时必须使用 start_monotonic_ns + duration_ns，不可把验证后 end 当作调用结束。Provider callback audit 则有自身实际 start/end、pid/tid及 lock_wait_us。两类区间与SDK Trace是不同层，不直接合并为同一预算。

## 本轮官方流水线真实失败记录

perf02 的六个完整日志归档共162个常规文件、470688724字节；均来自停止写入后的逻辑 Run，未按耗时/成功与否抽样。原始 wrapper attempt 为 `20261106T160510.957702Z`，官方流水线实际执行719.483026秒，以退出码1终止。36个 Run 阶段门禁全部通过；套件发布失败为 `run perf02-dynamic-r01 has 17923 unmatched Trace IDs`。原始失败 attempt、归档与模型保持不变。

源码原因在 `scripts/trace_analysis/suite.py:68-91`：`_archive_trace_bands` 只扫描 tar header 的成员名字，通过 `trace_member_id` 与固定 `GET_5000_7000` 等桶名建映射；不读取 raw access/INFO 的 Trace ID。`build_suite` 在259-269行对未匹配的读模型 Trace 全部拒绝。这与 preflight 接受普通 raw log tar 的输入范围不同。本轮 SDK Get 存在大量低于5ms的请求，也不能编造其对应固定桶。

因此本轮应把“官方流水线已实际运行、各 Run 模型有效、suite 发布失败”分别呈现，不能报告 frozen main 全流水线通过。若另做面向完整 raw log 的索引或修正展示，必须独立版本、列明适配代码及实际分桶依据，且保留官方失败，不覆盖 `pipeline.validation.json` 为 true。恢复同一官方命令不会修复这个确定性的输入契约缺口；不要无原因重复约12分钟解析。

## 独立分析兼容补丁的重放

为完整交付，另建 `analysis-patched/datasystem`，基线仍为5693607。补丁 `raw-suite-compat.patch` 的 SHA256 为 `4bbb81194fba10b36a00007e710f8fe6e1efbb88e2b8873478a195e97595a75c`。这是分析器的 Python 分类/展示/校验补丁；冻结的运行时 DataSystem、C++ SDK、Provider与所有原始实验数据不变。

补丁要求每 Run 明确 `input_layout=raw_logs`。从已有 Triage evidence 中复用官方 ACCESS_RE，读取实际 DS_KV_CLIENT_GET 根操作的状态与微秒时延；成功低于5ms、5–7ms、7–10ms、10–20ms、>20ms，以及根错误、未观测均保留。不同根事件即使状态/时延相同也不合并；完全重复日志只算一次。根缺失或歧义时分位数为null，不能使用模型fallback0填充。每个读取模型 Trace ID 恰好归一档，写入/控制流仍使用各自独立模型。根 SDK NotFound 可能是期望缓存未命中，不等于应用错误。

兼容模式保留 legacy classified_traces 的归档成员匹配与 unmatched guard，不根据失败自动切换布局。交付校验会从 Triage 事实重算分类、逐Trace provenance、分位数、overview和layout。已有200条精选 evidence 上限仍存在；若根日志不在精选记录中就显示未观测，不回填。所选88个回归用例在本地通过；独立评审也跑通16个新增用例；远端实际88个通过11.22秒。

本轮选择新输出目录完整冷生成，未重写旧阶段缓存或 provenance。命令等价为：

```bash
python3 <agent-workbench>/run_trace_pipeline.py \
  --analyzer-source <root>/analysis-patched/datasystem \
  --analyzer-patch-sha256 4bbb81194fba10b36a00007e710f8fe6e1efbb88e2b8873478a195e97595a75c \
  --input-layout raw_logs \
  --source-head 5693607ffadabd4a450e3bceca93ee7373d8defd \
  --source-base e01cbd102eed17ea5488dca21f3234d2e29884b7 \
  --run perf02-off-r01=<complete-run-dir> \
  --run perf02-dynamic-r01=<complete-run-dir> \
  --work-dir /var/tmp/ovyr-trace-perf02-patched --jobs 1
```

实际 driver `run_patched_trace.py` 自动提供六个已封存 Run，先跑回归再执行流水线，保存每步完整 stdout/stderr/argv/耗时。其 terminal status、实际 publication验证、browserQA应分别核对；代码修正或测试成功不能代替真实完整分析完成。

本轮真实完整生成已于 `20261106T163521.708380Z` attempt 执行：preflight退出0、2.333231秒；六Run完整pipeline退出0、911.569804秒。36个Run阶段和suite均valid；sealed generation为 `e7b407f55510423dad6d1c0dedcd117e`。这只证明独立补丁版本的结构/模型交付通过，页面交互仍由单独browserQA验收。官方未修改版本719.483026秒后的suite失败记录保留。

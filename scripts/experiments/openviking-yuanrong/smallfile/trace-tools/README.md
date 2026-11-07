# 小文件 KV Trace 工具

本目录准备独立实验和分析输入，不启动工作负载、不改变 DataSystem、Redis 或旧 OV 证据。`collection-profiles.json` 是源码核实的建议；最终实际 launcher/有效 flags 回执优先。`pipeline_runner.py` 与 `extract_trace_summary.py` 从前一轮已审工具复制，前者只增加通用标题和 Run metadata，后者只改业务术语。

1. 将每个实际执行填入 `run-spec.example.json`。同一个 Run 只包含一次 backend/route/GET-or-SET/size/concurrency/repeat 执行；performance 和 diagnostic 分开。只有已停止写入、记录退出码的 YR diagnostic 才进入 DS 流水线。Redis 与 Trace-off 被显式记为 N/A。
2. `summary.json`、完整 `operations.ndjson`、完整 Client/Worker/Coordinator 日志必须来自真实运行。日志目录不能跨 Run 共用；同一 Run 内保留准备、测量、后验与清理的完整日志。用调用前缀精确选出测量子集，不丢弃其他证据。
3. 先准备完整快照与命令计划。这里不会执行分析：

```bash
python3 smallfile_trace.py prepare --spec /path/to/runs.json \
  --output /path/to/new-trace-inputs --work-dir /path/to/new-trace-analysis \
  --analyzer-source /path/to/analysis-patched/datasystem \
  --analyzer-patch-sha256 e41541c7a9c1afc98680d794bd646eb75ea8688ee2583cda1b2deaaf3d0fce7e
python3 smallfile_trace.py execute --plan /path/to/new-trace-inputs/plan.json --stage preflight
python3 smallfile_trace.py execute --plan /path/to/new-trace-inputs/plan.json --stage pipeline --resume
```

`prepare` 对全部普通文件做前后 SHA256 快照，记录内部软链别名但仅打包其原始文件一次；拒绝外部软链、特殊文件、跨 Run 重叠日志目录。`execute` 校验冻结输入后调用统一 `pipeline`，默认 jobs1、top0、raw_logs；保存每次 stdout/stderr/退出码。单独 preflight 后全流程须 `--resume`，不能覆盖前次目录。失败保留，用同一冻结计划恢复；输入变化则建立新计划。`DATASYSTEM_PERF_TRACE_LOG` 必须在进程 exec 前设置，不能在 C++ main 内用 setenv 再假定已生效。

4. 仅完整 sealed pipeline 通过后抽取和关联：

```bash
python3 extract_trace_summary.py --pipeline-root /path/to/new-trace-analysis/report --output /path/to/sdk-phases.json
python3 smallfile_trace.py join --spec /path/to/runs.json --plan /path/to/new-trace-inputs/plan.json \
  --pipeline-root /path/to/new-trace-analysis/report \
  --analyzer-source /path/to/analysis-patched/datasystem --output /path/to/measured-call-joins.json
```

关联使用官方 `ACCESS_RE` 读取已验证 Triage evidence，不另写日志正则。应用前缀不是完整 TraceID；全 ID 是 `<prefix>;<12hex>`。前缀必须每 Run、每测量调用唯一；缺失/多义根与负 gap 均保留，不能时间相近强行拼接。`GET` access status 会将 `NotFound` 转成0，因此业务以真实 API status、payload 校验和总 error/mismatch 为准。

阶段统计有不同分母：应用 API call、SDK 根 access、累积 latencySummary、单个 RPC event、URMA WR。原始阶段可以嵌套，不直接相加；SDK exclusive budget 的算术闭合不是完整 CPU/网络因果闭合。Redis 没有 DS 阶段，不能填0并做同名内部阶段优劣比较。

公开交付只取审核过的报告、标准化数据和工具源码；完整原始日志/配置私有保存。最终还需 ReportRegistry、真实筛选/Trace点击/下载和1440/900/390布局验收；结构通过不代表浏览器通过。

补丁从固定源码 HEAD 应用到独立分析器，保留无 Worker 身份与缺时间事件。运行 SDK 使用原始构建。

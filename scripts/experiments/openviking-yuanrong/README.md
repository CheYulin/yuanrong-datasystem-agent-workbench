# OpenViking × Yuanrong 实验源码与手动复现

实验开始：2026-11-06；报告发布：2026-11-07。精确版本见 `versions.json`。本目录是必要辅助脚本与实验适配器源码；源码克隆、工具链、运行配置、凭据、日志、二进制和实验结果保留在独立实验目录，不写入本仓库。

从 [`manual-tools/manual-repro.md`](manual-tools/manual-repro.md) 按步骤操作。它逐项区分本次实际执行、保留的失败、后续增加的重放保护和未验证的范围。构建与运行前设置独立 `LAB_ROOT`、`SCRIPT_ROOT`，不要覆盖已有实验或共享缓存。

| 路径 | 作用与边界 |
|---|---|
| `fetch_sources.py` / `versions.json` | 固定三仓提交；既有源码必须同版且 tracked clean，不自动 reset |
| `lab.py` / `build-datasystem.sh` | 调用官方构建，独立 Cargo target、依赖缓存 overlay、jobs 配额、逐次日志和回执 |
| `reference-tools/` | 历史内置 DsClient Provider 的原码 native 测试、三份有效 Cargo.lock、共享 namespace 删除复现 |
| `plugin/` | 当前 OV 动态 C ABI 的实验适配器；公开 KVClient、单宿主机排他 namespace、整状态单 KV 提交；不是私仓二进制 |
| `runtime-tools/` | 仅管理本任务 systemd unit、端口和 PID，保留运行/停止证据 |
| `http-tools/` | 真实服务文件路由与上传/解析/索引/find；模型 API 为确定性 fixture |
| `workload-tools/` | 固定 corpus、cache-off oracle、三轮 off/dynamic×c1/4/16、变更门禁及进程/CPU/IO/cgroup 监控 |
| `trace-tools/` | 完整 Run 日志快照、官方主干 pipeline 封装、显式 raw_logs 分析兼容补丁、完整报告与浏览器验收 |
| `analysis-tools/` | 读取已完成模型与 callback；独立数值比较、覆盖/样本分母审计，不替代官方 parser |
| `report-tools/` | 六章 ECharts 报告、图例、居中图注、响应式浏览器检查 |
| `manual-tools/` | 手动指南、允许清单源码包、锁定运行依赖；拒绝凭据/运行配置/日志进入下载包 |
| `publish-tools/` | 当前站点快照/CAS、精确索引与关联、完整文件校验、定向 Git 记录；无自动 push |

本轮通过构建、80 项真实 SDK 合约、13 项历史测试（其中2项真实 Worker 集成）、22 个真实 HTTP 请求和 63,060 次归一化稳定操作校验。严格变更门禁保留负结果：历史分支删除后 reader 仍返回旧值；当前 dynamic 三轮的 tree/ls 写后立即查询不一致，后续诊断轮询才匹配。生产 HA、跨宿主机所有权/恢复和产品峰值性能没有得到本实验验证。

分析必须保留两次结果：原样 DataSystem 主干 pipeline 的36个模型门禁通过但 suite 失败；在隔离分析器上应用具名 raw_logs 兼容补丁后，完整 pipeline/suite 成功。SDK/Worker、原始实验输入均未因此改动。补丁与88项选择性回归在 `trace-tools/patches/` 中说明。

正式报告：<https://yche.me/perf/openviking-yuanrong-e2e-20261106.html>。完整 Trace 页面从报告第5章进入；下载包及其 SHA256 从第6章进入。

最终交付补充：公网首页验收采用可见卡片标题与旧页实际正文定位。此前006原样包和失败回执保留；最终完整源包收录该验收修订及小范围交付工具，实验SDK/Provider/Workload/Trace数值不变。

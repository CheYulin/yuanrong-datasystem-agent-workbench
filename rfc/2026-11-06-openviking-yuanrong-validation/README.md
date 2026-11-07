# OpenViking × Yuanrong 构建、端到端与 Trace 复现

实验开始 2026-11-06；报告发布 2026-11-07。本记录将原参考分支与当前主干的实验适配器分别验收，保留负结果；执行结果以具名回执、文件哈希和固定源码为准。

- 报告：<https://yche.me/perf/openviking-yuanrong-e2e-20261106.html>
- 手动指南：<https://yche.me/perf/openviking-yuanrong-e2e-20261106/manual-repro.md>
- 完整 Trace：<https://yche.me/perf/openviking-yuanrong-e2e-20261106/trace-report/index.html>
- 脚本源码与解释：[scripts/experiments/openviking-yuanrong](../../scripts/experiments/openviking-yuanrong/README.md)

## 1. 版本、场地与路径

| 对象 | 本轮固定版本 |
|---|---|
| 当前官方 OpenViking | `b8e88959f3ab437b4d08514eceaa7221cca470dc` |
| 用户给出的 ragfs-add-cache | `ebd3e08d30dbfc41a3b4dc804ddcffa6df1ca292`；PR2520 后续分支 |
| DataSystem 主干 | `5693607ffadabd4a450e3bceca93ee7373d8defd`，0.10.1 |
| 历史公开 SDK | `2ff37e2f7c5fb45f3feea7c3fb969b8f84b920d6`，rc44；复用已验证二进制，不修改其源码/缓存 |
| 分析主线 | PR2485，issues1176/1284；使用上述固定主干内分析器 |
| 分析兼容补丁 | `4bbb81194fba10b36a00007e710f8fe6e1efbb88e2b8873478a195e97595a75c` |

实验机 `tiantiyun-80c128g:/home/worktrees/ov-yuanrong-20261106`。产品源码目录命名 `datasystem`；独立分析副本 `analysis-patched/datasystem`。日志与原始证据不写入本仓。正式性能采用 cgroup CPU/内存限制，但未独占宿主机、未绑核；已有其他任务进程保留。

## 2. 两条真实构建与接入路径

历史公开分支以 Rust feature 把 `DsClient` bridge 编入 binding，成功 native 增量构建141.546s；原 Provider/sys16文件哈希一致。13项 Rust 测试通过，其中2项显式开启 `OPENVIKING_RUN_YUANRONG_INTEGRATION=true` 并连接真实 Worker，其余为单元/Fake测试。三份有效 Cargo.lock 与校验清单已固化；`--offline --locked` graph检查通过，锁未变化。

当前主干走 `openviking_cache_provider_v1` C ABI 外部 `.so`。最新 DataSystem 删除了 `DsClient` 聚合入口，因此本轮使用公开 `KVClient` 自建实验插件。未获得原私仓 `.so`，不能声称本实验等同原私仓产品。当前 OV 后端 wheel 真正编译 Rust CLI、RAGFS PyO3 和 C++ vectorengine，709.086s；Studio 前端跳过。DataSystem 官方日志450s（编译安装418s），GNU wrapper墙钟460.79s。GCC15编译以 `-include cstdint -include algorithm`、GNU17兼容，不改固定产品源码。

动态插件用单宿主机排他 namespace、Owner检查、整状态单 KV 原子提交与进程内互斥锁实现当前 Hash/ZSET/TTL/三个脚本协议。真实 SDK/Worker 合约80断言通过，Host分配遗留0。插件不是分布式文件系统，也未实现生产多宿主机所有权和恢复。

## 3. 端到端与一致性

真实安装 wheel、RAGFS、本地正式内容、当前 so 和真实 Worker 完成19个文件路由请求，另3步上传/解析/embedding/索引/find请求通过，返回2条目标资源。模型 API 是确定性本地 fixture（66 embedding、10 chat调用）；不评估模型质量、生产模型性能或token成本。

正式 off/dynamic×3重复，每Run10510次稳定操作，共63060次：零运行错误，零声明归一化范围内的结果差异。文件字节精确；目录列表排序且忽略mtime/分配大小/额外字段，不证明原始返回顺序完全相同。所有Run记录 pidstat/iostat/dstat 和 cgroup CPU/内存/IO。

负结果保留：历史分支两 binding 共享 namespace，writer 经 RAGFS 递归删除后磁盘内容已不存在，reader仍返回 `old-v1`。当前 dynamic 三个重复各有 tree/ls 写后立即查询不一致，诊断轮询83–206ms后匹配；该值包含等待/查询且从发现不一致开始，不是精确失效时延。没有Redis控制组，不能把当前现象单独归因上游或Provider。稳定校验通过不覆盖严格变更门禁。

## 4. 性能与 Trace

固定512×4096B Markdown、16组及空/二进制样本，同一binding线程并发1/4/16，完整诊断日志/audit开启。cold为新namespace首序列，OS页缓存可能被oracle预热。调用计时不含后续digest校验，cohort goodput包含校验和其他操作，不是产品峰值QPS。

三个重复均显示整状态/串行化成本：暖hget每次两次SDK GET（Owner与398272B整状态），c1状态解码/校验/过期扫描占callback总duration的64.3%–65.8%；c16入口/锁等待占79.2%–81.8%。这些是实验适配器callback内部比例，不能当作应用时延占比，不能据此判断DataSystem上限。c16采样client约2核、Worker约0.21核，采样范围无cgroup节流。read字节直接走backend，CacheFS缓存的是ls/stat/tree/glob/grep查询结果。

原样主干 pipeline 的36个Run模型门禁通过，但suite按归档文件名找慢GET桶，报 `17923 unmatched Trace IDs`，719.483s失败。原结果保留。隔离分析副本增加显式 `raw_logs` 契约，按既有SDK GET根事件分类，保留5ms以下、错误、未知/歧义；旧桶模式严格门禁不变。88项选择性回归通过。相同输入重新全量分析911.570s，pipeline/suite有效，sealed publication `e7b407f55510423dad6d1c0dedcd117e`。

独立比对36个模型的14,447,040个数值叶子完全相同，Trace集合相同；六份归档解压后的tar及成员字节相同（gzip时间戳变化单独披露）。最终153行SDK阶段统计来自有效sealed publication，并保留原版失败出处。SDK GET混合Owner/整状态读取，不等同文件请求；未观测值不补零，RPC绝对deadline不当作duration，阶段P99不相加。

## 5. 复现、变更与回滚边界

完整逐步命令、脚本流程、工具链安装/版本、构建兼容、旧SDK来源、Cargo锁、真实合约、HTTP fixture、新namespace、正式矩阵、监控、原版失败/隔离补丁、报告/下载验证见手动指南。源码包按允许清单生成，包含插件、三份锁、分析补丁/测试/上游notice及所有必要脚本；不含live凭据、运行配置、原始HTTP请求响应、日志、bytecode、克隆或二进制。后续为重放增加的安全保护未伪称在计时阶段已执行。

所有权、借用内存、Host分配释放、互斥、原子脚本、写入不确定后的poison行为已在设计与合约中记录。生产多宿主机仲裁、崩溃恢复、故障注入、HA、独立多客户端扩展、跨机RDMA/URMA及真实模型质量没有得到本轮验证。后续优化先拆分缓存key/减少序列化并定义跨key原子与失效协议，再做同资源Redis对照；不凭KV接口自动推导QueueFS/PathLock/DFS能力。

仅停止本任务回执中的unit/PID，保留原始日志及失败证据；异常写入换新namespace，不抢占旧Owner。发布采用新目录与索引CAS/定向备份，已有两个研究页只补关联；大Trace报告保留完整模型与可校验无损快照，不将原始日志发布。完整Trace公开展示还包含overview长版本号换行、read模板空数据分支与write档位/Worker身份范围修正；原失败QA保留，所有内嵌数值与registry契约不变。网页校验/提交回执及最终文件SHA由发布包保存。

## 最终交付与验收

[最终完整源包](https://yche.me/perf/openviking-yuanrong-e2e-20261106/validation/reproducible-scripts-final.tar.gz) · [验收摘要与命令](https://yche.me/perf/openviking-yuanrong-e2e-20261106/validation/verification.json) · [验收补充说明](https://yche.me/perf/openviking-yuanrong-e2e-20261106/validation/README.md)。原006冻结包保留，最终包SHA `8cb6807fe7c5f2ec96275413d00a5707086461f6f5c8ce98da0e2d5eb3d668aa`。

主报告8图/6章、完整Trace25页/75宽度、首页与两旧页实际搜索/点击均通过公网检查；最终139份公开交付文件通过完整基线与变更增量的SHA验证。最终源包实际点击下载匹配820210字节及上述SHA。源码的61项Python语法文件、Shell/Node语法、所有包内及嵌套哈希清单在干净解压目录通过。

本次公开补充仅修订首页验收定位和交付/说明工具；初始实验包及SDK/Provider/Workload/Trace数据保留。完整Trace与data.json/data.js字节未改。所有前置失败回执保留。实测命令与源代码、资源/模型/一致性边界见手动指南和公开验收摘要。

## 小文件基准与接口耗时关联

- [小文件基准源码与手动复现](../../scripts/experiments/openviking-yuanrong/smallfile/README.md)包含 Redis、Valkey、Dragonfly 和 DataSystem 两种亲和模式的构建、矩阵驱动及 Trace 分析脚本。
- [接口与端到端耗时复算](../../scripts/experiments/openviking-yuanrong/relationship/README.md)使用授权取得的冻结 perf02 输入，按同一 Run 复算 SDK、Provider 和绑定层的耗时关系，并单独记录 HTTP 同窗证据。

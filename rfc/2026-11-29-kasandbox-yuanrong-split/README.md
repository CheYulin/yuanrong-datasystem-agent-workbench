# KASandbox 元戎存储接入拆分与可复现性能验证

Status: In-Progress

## 当前实现与验证

- [KAS Draft PR #300](https://gitcode.com/openeuler/KASandbox/pull/300) 的源提交为 `54e5d8b`，相对社区基线 `199dcfb` 保留 27 个提交和 29 个变更文件。顶层独立模块 `storage-yr/` 占 22 个文件，部署和 Helm 占 5 个文件，其余是仓库说明及测试入口。#299 的部署变更已并入。薄 consumer 及基准工具保留在验证工作区，构建用外置 modfile 绑定此模块。[职责及文件统计](reproduce-current-core.md#当前文件范围)
- 正式提交的 `storage-yr` 树与单测、Guest 功能、1/2/4 实例和 40 对 Guest 验证所用的树一致。四实例并发 8 时，复用的 4 MiB Put、4 MiB 整读和 16 MiB 文件写 p95 优于同窗 Mooncake。Guest 全量功能通过 116/116，快照 API p95 为元戎 1,755.74 ms、Mooncake 1,824.90 ms，同步上传 p95 为 212.91 / 102.00 ms。[缓存矩阵](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-rebased-cache-n124) [Guest 配对](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-borrowed-blob)
- 首分片预填充 `f24ce0d` 和范围读缓冲复用 `11f6f36` 保留独立提交及 yche 分支，均沿用 PR 内现有路径。190 的 40 对 Guest 与 191 的 13,056 次缓存校验均通过，原生 SDK 已核对 4 MiB 读写共享同一文件区间。候选同步上传 p95 为元戎 210.87 ms、Mooncake 129.70 ms。195 的 6,144 次范围读校验通过，缓冲复用使首波和复用 p95 均上升。[复跑入口和候选结果](reproduce-current-core.md#与首分片预填充组合的-kas-候选)
- 并行目录预热 `539af5f` 沿用相同 29 个路径。4 MiB 范围首波 API p95 为元戎 17.46 ms、同窗 Mooncake 32.04 ms。真实 Guest 功能验证为 116/116。两版都实测确认了 worker 与编排器 SDK 映射的 16 个共享 memfd。[已发布的范围读对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-catalog-parallel-warmup) [配对、分段与复验入口](reproduce-current-core.md)

- 目录发布行锁候选 `610861b` 单文件改动。四实例无探针四窗完成 13,056 次读回，元戎 / Mooncake 的 4 MiB 单并发首波写入 p95 为 17.65 / 15.60 ms，16 MiB 八并发首波为 37.82 / 107.91 ms。WAL 对照另完成 768 次读回并保留 `fdatasync`；该轮首波 15.98 / 15.35 ms，复用 11.27 / 10.04 ms。[缓存四窗](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-publication-lock) [WAL 四窗](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-wal-sync-method)
- 已在独立 worktree 将 PR 源提交重放到社区 `66ed085`，预览提交 `5990416`，保留 27 个提交和相同 29 个路径。独立模块 `storage-yr` 的树为 `9e5b335ac4f16cfc25611a15ed85964d7b08fe99`，与 PR 的 `54e5d8b` 一致。重放版已通过天梯单测、真实 PostgreSQL 和 SDK race、16 项 Helm 断言与两份 DaemonSet 严格 dry-run。同一编排器 ELF 配合修正后的验证器通过 116/116 项 Guest 验证。[重放与验证器收据](reproduce-current-core.md#社区主线重放预览)
- 最新性能候选 `3844438` 已推送到 yche 分支，仍为 29 个变更文件。候选编排器通过 116/116 项 Guest 验证，实际观察到 SDK 与本机 worker 的 16 个共享 memfd 匹配。SDK 和 worker 共享同一缓冲区，`ReadAt` 仍将数据复制到调用方缓冲区。候选保留同步目录提交。[源码、构建与验证清单](reproduce-current-core.md#性能候选重放)

| `3844438` 的正式对照 | 元戎 | 同窗 Mooncake |
| --- | ---: | ---: |
| 四实例，32 KiB 并发 8 首波整读 p95 | 3.25 ms | 4.84 ms |
| 四实例，4 MiB 单并发首波 Put p95 | 15.76 ms | 15.32 ms |
| 四实例，16 MiB 并发 8 复用文件写 p95 | 29.11 ms | 86.11 ms |
| 单实例，Guest 同步上传 p95 | 301.30 ms | 148.71 ms |

四窗缓存矩阵完成 13,056 次内容校验。独立的 1/2/4 实例复验完成 15,552 次校验，4 MiB 并发 8 复用 Put 吞吐分别为 1,943 / 2,152 / 2,279 MiB/s，相同配置的 Mooncake 为 1,584 / 1,681 / 1,823 MiB/s。双版本 Guest 共 40 对、240 次 4 MiB 读回与 80 个快照。表中同步上传数据取候选版，同盘压力对照单独记录。[缓存配置和归约](reproduce-current-core.md#124-实例复验) [Guest 配对及分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-perf-rebase)

## 2026-11-29 的拆分和验证记录（历史）

- **核心留在 KASandbox 顶层 `storage-yr/`**，独立 module 为 `gitcode.com/openeuler/KASandbox/storage-yr`；当时 [KAS Draft PR #300](https://gitcode.com/openeuler/KASandbox/pull/300) 已推至 yche，提交 `08c0494` 含 29 文件、7 个提交，`storage-yr/` 与 `a7e152f` 相同。以受测 `b037a54` 核心为底稿，只改归属/import，保留原提交。
- **runtime 只保留薄接入。** 当前 18 路径、无内置 core 的消费候选仅在本地/实验验证，尚未发布；e2b 的 [#109](https://gitcode.com/src-openeuler/e2b-infra/pull/109)、[#111](https://gitcode.com/src-openeuler/e2b-infra/pull/111)、[#112](https://gitcode.com/src-openeuler/e2b-infra/pull/112)、[#113](https://gitcode.com/src-openeuler/e2b-infra/pull/113) 留作历史草案，非当前主实现。部署 [KAS #299](https://gitcode.com/openeuler/KASandbox/pull/299) 已关闭，5 个文件和两个提交的内容并入 #300。整合版通过 16 项 Helm 配置断言。天梯 Kubernetes v1.35.10 节点 Ready，Orchestrator 和 template-manager 的元戎 DaemonSet 通过 API Server 的严格 dry-run。实际 Pod 运行与 IPC 挂载仍需验证。
- **95b 三个验证门已通过，分开记数：** 官方 run-ut race/readonly 为 38 通过、14 PG 默认跳过（18.527 秒）；独立库真实 PG 为 14/14 通过、0 跳过（11.154 秒）；DS-only yuanrong native 为 8 通过、1 unsupported 专用测试预期跳过（5.190 秒），retained ELF 的 ldd-r / 匹配 SDK 检查通过。Linux/arm64、CGO=0 的 readonly go-list 得到 221 依赖，只证明静态解析，不是 arm64 运行验证。
- **实际 Go 1.25.4 三门补验已通过：** `a7e152f` 只将 go directive 与 KAS 的 1.25.4 对齐，核心 20 文件与 `95b8d42` 完全一致；官方 race 38 通过（14 PG 默认跳过），独立真实 PG14/14，以及 native ABI / 生命周期均通过。下面线上 smoke 的实际 toolchain 仍为 Go1.26.5，分开记录，不相互替代。
- **薄 consumer 组合验证通过：** shared 19 项、cfg / localupload 26 项通过；consumer-02 以独立 orchestrator 外置 modfile、GOWORK=off / readonly 实际选择 KAS a7，module / package owner 核对和双 tag make 构建均通过，orchestrator / clean-nfs-cache / fc-netns-exec 三个产物齐全。consumer-01 的 workspace 整图遇到既有 ugorji 歧义，02 独立构建解决，未借此升级依赖。
- **当前 adapter smoke-03 通过：** 16 计划 / 16 记录 / 16 成功，17.065 秒；实际使用 KAS a7 的 buffer + catalog 核心，YR / MC 两侧 setup 完整读回及逐样本完整字节校验通过。这是 adapter smoke，不是 Guest 端到端或正式性能矩阵。
- [smoke-03 脱敏收据](evidence/kas-owned-smoke-a7e152f.sanitized.json)记录完整源码 / 产物指纹、实际 1/1 后端部署、逐样本校验和分开计时；实际 smoke toolchain 为 Go 1.26.5，不替代上面 Go 1.25.4 的分项验证。原始 SDK/endpoint 日志仍在仓库外。
- **当前 a7 单次 SHM 已通过：** 新进程 C1/raw/off0/4MiB 的唯一源区间，在 SDK / worker 同一 shared memfd 文件区间前后匹配，worker FD/stat 覆盖，完整字节校验通过；1 entry / 1 getter / 1 exit、无 lost/unmatched/depth 残留，tracer 已正常清退。[脱敏收据](evidence/kas-owned-shm-pointer-a7e152f.sanitized.json)。已确认 worker 与 SDK 共享映射。ReadAt 随后复制到 Go 目标缓冲区。
- **短 Blob.Put A/B 只作诊断：** 两 variant 各 432/432、总计 864/864 字节正确；C1 first_wave 每请求 median（n12）YR 37.166→34.328ms，候选 MC 15.135ms；中位数略降但尾部劣化，尚未达到不劣化目标。[脱敏收据](evidence/kas-owned-ab-blob-put.sanitized.json)保留全部长尾及未证明归因。
- **部署准备补记：** 已使用 exact569 SDK 的 dscli 对现有 N1 做只读查询并通过；6 个 topology plan 已在节点校验通过。新服务仍未启动，这不算新拓扑运行或扩容通过。
- 固定核心 `a7e152f` 的真实 Guest 功能全量复跑为 116/116。双后端完成 20 对同制品恢复与快照写入，80 次同制品恢复和 40 次新快照读回全部校验通过。同步快照的元戎 p95 为 10,382.43 ms，Mooncake 为 1,884.73 ms。参见[计时口径与快照日志](guest-paired-io.md)。
- **四实例读写合并候选 `8fd714b` 已推 yche 分支，PR 保持 `08c0494`。** 7,200 配对样本全部正确，候选的复用整流读、范围读和 16 MiB 文件写快于同期 Mooncake。4 MiB Put 的 p50/p95 为 24.04/54.22 ms，Mooncake 为 13.51/17.29 ms。SDK 分段测到复用写中复制阶段 p50/p95 为 6.179/16.497 ms。见[缓存读写与 SDK 分段](provider-bench/README.md#读写合并候选的四实例复跑)。
- 本次 1/2/4 实例缓存对照共 8,640 个逐字节校验通过的样本。全局并发 8 时元戎范围读保持优势，4 MiB Put 吞吐随实例数下降。详见[当前缓存矩阵](provider-bench/README.md#当前-pr-的-124-实例结果)。
- 旧性能、14 源指针 SHM 证明与 15 Put 分段诊断均来自**迁移前的等价核心**；它们保留为机制/历史证据，不挪作 KAS #300 新产物的正式性能或端到端通过结论。新版仍未证明优于 Mooncake 或严格不劣化。


## 可复跑入口与证据边界

- [当前固定归档 + 薄接入最小复建](reproduce-current-core.md)：已静态组合并对账真实 consumer-02；列清外置 modfile、SDK 和尚未公开的交付输入，不声称本轮重新编译。
- [provider-bench/README.md](provider-bench/README.md)：公开 factory/API、公平非 IO 配置、外置构建与逐样本正确性协议。当前组合必须携带 --kas-root；旧默认入口只用于复跑历史内置核心。
- [diagnostics/README.md](diagnostics/README.md) 与 [Put 协议](diagnostics/put-protocol.md)：迁移前的定点 C/C++ 探针与安全清退条件，代码只含占位符；不自动 attach，不采 keys/payload 或 Go uretprobe。重新使用前核对实际 ELF/SDK/ABI。
- 原始结果、endpoint、DSN、日志、maps/FD/裸指针及生成 modfile 均放在仓库外。本目录仅保留代码、脱敏事实与摘要，不提交运行产物。

## 目标与完成证据

| 要求 | 验收证据 | 当前状态 |
| --- | --- | --- |
| 按当前社区边界拆分 PR，保留原提交 | KAS 原 PR `31bc202` 保留。KAS #300 包含独立核心和部署，18 路径薄 consumer 与验证材料单独维护 | #300 草稿保留 27 个提交 |
| 模块职责清楚并减少文件数 | 独立 SDK、SQL 目录和存储 API，保留兼容、持久化及生命周期测试 | #300 共 29 个路径，其中核心模块 22 个 |
| 性能可复现且优于 Mooncake | 固定源码、构建与输入，独立正确性、SHM 证明、配对延迟/吞吐矩阵及可执行复跑入口 | 候选的高并发缓存读写已有优势。4 MiB 单并发首波 Put 和 Guest 同步上传的 p95 仍有差距 |
| 本机共享内存路径真实生效 | 实际 SDK 与 worker 的 FD/mmap backing object 对账 | 已取得读写地址级证据，候选 190 的基线和候选各匹配 16 个共享映射 |

## 早期 e2b 内置核心方案：源码边界（历史）

KASandbox master `ae9f39b` 已移出编排栈；原 PR 不能通过恢复已删除 packages 来 rebase。
实际产品构建位于 `src-openeuler/e2b-infra`，本轮固定包仓 `5674da0`、runtime tag `2026.30` (`f32ee8a`)。
先按 spec 顺序应用标准 Patch0–42，形成基线 `e9ae55e`；该基线属于既有发行补丁，不计入元戎新增改动规模。
原 PR 和已发布的 11 月 12 日实验全部保留，旧结果仅为历史证据，不能作为迁移后版本的通过结论。

## 核心职责与早期提交边界

| 层 | 拥有的行为 | 不负责的行为 |
| --- | --- | --- |
| native | SDK 连接、受控 SHM view、RLatch/panic 退出顺序、取消及 Close drain | 文件布局、SQL 发布事务 |
| catalog | namespace、generation、持久 intent、事务发布、原子 detach 与未知结果清理 | 数据载荷、Guest 生命周期 |
| file | manifest、分片/流式上传、范围读取、格式兼容及有界缓存 | SDK 实现、编排服务注册 |
| provider adapter | 当前 runtime Blob/Seekable/压缩框架、错误和指标映射、签名上传 | 复制分片事务实现 |
| packaging/deploy | 标准及 Android 树补丁、可选 native 构建、依赖与配置透传 | 把旧编排源码重新放回 KAS |
| verification | 版本/输入/资源证明、真实 API/Guest 正确性、分段诊断、配对统计与报告 | 产品默认热路径观测开销 |

早期方案曾将核心放入 runtime shared module，避免 GOWORK=off 下跨模块 replace 不传递；当前已改为 KAS 顶层独立 module，并由薄 consumer 与外置验证 modfile 显式绑定。
性能探针、迁移工具、通用修复和长篇分析不混入最初的 provider 接入。
补丁文件数与展开后的生产/测试文件数同时报告，不能用一个大 patch 隐藏实际规模。

## 风险与不变量

- SDK Buffer 必须在 owner 与 RLatch 有效时同步消费；Go panic 先返回 C++ 释放锁，再向外展开。
- inflight/Close 以及 reader 生命周期屏障必须保留。
- 持久 intent 先于 PUT，全部 parts 完成后再事务发布；未知结果必须保留清理记录。
- 保持原 manifest 1–4 数据兼容及 checksum=none 的公平配置能力。
- 新 runtime 的压缩配置必须检查实际消费路径；不能只设置一个未被使用的环境变量。
- 冷 reader、backend 驻留、host page cache 的边界分别记录；不把它们混称全冷。
- API/Guest 首结果为端到端端点；全文件 SHA 两侧放在相同计时边界之外。
- 构造器预热计入独立启动成本，不能把移出计时窗口的成本声称为完全消失。
- 不通过缓存可变 current pointer 或单 SQL CTE 锁后读来省 catalog 往返，避免破坏删除并发的快照语义。

## 验证次序

1. 仅在指定远程节点构建与运行：普通/原生构建、race、catalog/reader/上传边界回归。
2. 对两 backend 使用相同压缩/checksum、输入和资源；重建当前版本 canonical 模板/快照并独立逐对象读回。
3. 先完成 SDK/worker SHM 及真实 Firecracker/Guest 正确性诊断，再冻结正式协议。
4. 先诊断 startup、PG Acquire/新连/lock/Resolve/unlock、manifest、native Get 与消费、cache fill，按证据单独提交优化。
5. 复跑适配层与真实端到端模板/快照冷暖对照，并验证 1/2/4 实例的真实工作分布与并发；诊断 trace 与正式采样分离。
6. 同时报告配对区间、尾延迟、吞吐、失败分母及资源成本。不得从 n=1 或 CI 跨 1 推出普遍优化或优于 Mooncake。
7. 发布可操作复跑入口、源码/产物哈希、职责图及 ECharts 报告，保留原始失败与旧版本记录。

## 历史性能线索（未作当前版结论）

旧版本每次范围读包含 catalog Acquire/lock、Resolve、unlock；manifest 缓存不省这些 SQL 往返。
Size/Exists/WriteTo 未复用 manifest cache，WriteTo 还会生成整块 Go 临时副本。
初始化通常在 Ready 前，但首次并行 Fetch 可能触发额外 PG 连接建立；需分别测量启动、首并发和稳态。
这些是待证伪的优化假设，尚无迁移后性能结论。


## 早期 e2b 内置核心的拆分与验证（历史）

原 PR `31bc202` 相对分叉点 `7e8d1b8` 为 96 文件、+11212/-269，原分支不改写。
主线 `ae9f39b` 已核对远端仍为最新；`400e701` 删除编排栈的决定不由本特性恢复。

| 变更 | 当前真实范围 | 状态 |
| --- | --- | --- |
| native 基础 | 一个补丁 + spec；展开 5 实现 / 1 测试 | 已推送 fork 并创建[社区 PR #109](https://gitcode.com/src-openeuler/e2b-infra/pull/109) |
| catalog | 一个补丁 + spec；展开 3 实现 / 1 测试及最小模块元数据 | 独立 commit `efd2a74`；真实 PG 门待执行 |
| file | 一个补丁 + spec；展开 6 实现 / 3 测试 / 1 README 及 checksum 元数据 | 独立 commit `cc9ee4a`；核心默认 race 已通过 |
| runtime adapter | 两实现 / 两测试，必要 URL、factory、metrics、HTTP 与配置 hook | 原生及 orchestrator 闭包验证中 |
| KAS 部署 | `.env`、values、两个服务模板、README，共 5 文件 +245 行 | commit `472ca90`；远程 16 次完整 Helm 渲染含 6 次预期失败通过 |

每个后续补丁严格以前一段为基线，顺序应用后的 20 个核心文件及 shared mod/sum 与受测源码逐字节匹配。
这一历史方案最初为 36 文件，补齐 orchestrator 元数据后最终为 38 文件（22 实现 / 10 测试 / 2 文档 / 4 依赖），对应 [source-scope.json](source-scope.json)；它不是当前 KAS #300 的 24 文件或薄 consumer 18 路径统计。
补丁仓累计范围与每段增量分别报告；前置 PR 尚未合入时，指向 master 的后续 PR 可能包含前置提交，不能把累计 diff 冒充增量。

| 验证门 | 实际结果与边界 |
| --- | --- |
| native 默认 race | 9 顶层通过 |
| native 真实 SDK race/ABI | 8 顶层通过，1 unsupported 专用测试预期跳过；匹配 SDK loader 无缺失；不代表真实 worker IO |
| core/default 05 | 38 顶层通过，14 个真实 PostgreSQL 门明确跳过，0 失败；26.251 秒 |
| parent 05 | 17 顶层通过、2 失败；阻塞 PipeWriter 在取消/Close 时丢终止原因，保留失败证据 |
| parent 06 | 原 19 顶层全部通过，8.694 秒；Write 失败合并锁内保存的终止错误，不改变 Close 等 consumer 的顺序 |
| orchestrator 06 | 尚未执行任何 case，readonly 报缺模块元数据；外部 modfile 仅解析必要差异，禁止全仓 tidy/升级 |
| KAS Helm 03 | 16 次渲染通过；Local/MC 与基线逐文档相同；YR 两类服务共享 CM/Secret、同路径 UDS 和固定镜像；未实际启动 DaemonSet |
| Mooncake SDK | 官方同版本完整源码重建，通过 19/19 C ABI 和 loader 检查，未复用来源不明旧 archives；未启动新性能样本 |

固定 DataSystem `5693607` 的默认本地通路为 UDS + `SCM_RIGHTS` + memfd `MAP_SHARED`。
跨容器须共享 worker 返回的 UDS 绝对路径并满足 UID/GID/目录/socket 权限；无需共享 `/dev/shm`、hostIPC 或为 SHM 新开 hostPID。
这只是部署和源码条件；新版真正的同 backing object、冷读相关性、API/Firecracker/Guest 正确性、1/2/4 实例性能仍待新记录。

旧 11 月 12 日端到端结果只保留为[历史证据](https://yche.me/ops/kasandbox-image-cache-e2e-20261112.html)，不据此宣布新版本优于 Mooncake。

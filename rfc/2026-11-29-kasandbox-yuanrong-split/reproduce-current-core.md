# PR #300 的源码与复现入口

PR #300 草稿源已快进至 `b2dda45ae60bffc688a62da19aa50991833a6034`，社区基线为 `2f77ac287946fa319c72ec143b50f38a685dd6e5`。GitCode PR head 和 yche 源分支均已回读确认。相对社区共 29 路径、37 个提交，包括 22 个 `storage-yr` 模块文件、5 个部署与 Helm 文件，以及根目录文档和测试入口。原源 `54e5d8b` 保留在祖先中。完整源码树 `9274c2c58ca59e9342f565642ee17dff649a49a8` 与正式受测 `4e76a6e` 逐字节一致，PR 描述已同步并保留单并发 Put 待优化项。 [草稿 PR #300](https://gitcode.com/openeuler/KASandbox/pull/300)

| 位置 | 运行职责 |
| --- | --- |
| `storage-yr/catalog` | PostgreSQL 目录、版本发布、租约、失败回收与 schema |
| `storage-yr/native` | YuanRong SDK 和 C ABI，管理本地共享缓冲区、FD 和 latch |
| `storage-yr` 其余文件 | 缓存接口、对象格式、读写及分片行为 |
| `deploy`、`helm` | 部署和配套配置 |
| 薄接入 | Consumer 的 provider 选择和接口适配。构建时外置 modfile 绑定 KAS 模块 |

### 社区主线重放预览

早期 PR 源 `54e5d8b92e9e257e8e579bb8863637a0527358c9` 基于社区 `199dcfb`。社区 master 更新到 `66ed08500ab259b4b813c4c10f297eb5d595a89d` 后，在独立 worktree 运行 `git rebase --rebase-merges --onto 66ed085 199dcfb`，得到 `5990416b55b10f6ac549c231580e5a59a81be527`。24 个非合并提交的 range-diff 全等，重新生成 3 个合并，仍为 27 个提交。变更路径与 PR 的 29 项逐一相同，`storage-yr/` 树 ID、Helm、`deploy/.env` 及官方单测入口均与 PR 源一致。部署 README 自动合入上游用户指南链接。

223 在 `/home/worktrees/kas-pr300-rebase-223` 完成并通过官方 `run-ut.sh -p storage-yr`、真实 PostgreSQL 目录 race、原生 SDK race、16 个 Helm 配置断言和两份 DaemonSet 的服务端严格 dry-run。针对上游校验器增加下载读取期间本地文件被创建、显式覆盖及全新文件三种入口验证。源码 bundle SHA-256 为 `66e3acfe29f7cc4f7679f52e571de67cc95654dee713945222c7907dbe3bde8a`，门禁等待同机缓存实验进程及其服务退出后启动，校验独立执行。当前输入清单 SHA-256 为 `249e4c0abf12c765fddaba3a9d6479815d36cab2854177caba7e28c8dfb5429a`。终态为 `verify=0 cleanup=0`，`evidence.sha256` 全部通过复核。[个人 fork 重放分支](https://gitcode.com/yche-huawei/KASandbox/tree/codex/yuanrong-pr300-rebase-66ed085)

224 在 223 门禁通过后，在 `/home/worktrees/kas-guest-rebase-build224` 使用固定 consumer 和 SDK 构建，外置 modfile 精确选择 `5990416:storage-yr`，核对 module owner、链接和运行中 ELF。在 `/home/worktrees/kas-full-guest224` 从同一固定提交运行最新 `start.sh --skip-install test-e2e --all`，使用 E2B SDK 2.50.0、一个元戎 worker、独立目录和真实 Firecracker。验证当前上游的套件、资源回收及原前端恢复。构建和 Guest 输入清单 SHA-256 分别为 `3e63c69681e4b624fd102301d286154b53c9872f0704c25ff6465c3a8e4609bc` 与 `29de38357721f1b7630561c03004ca02f0015e9084ba3bc22de5cb09d4c8030b`。

224 完整执行 116 项，113 项通过、3 项失败。PRC-010 与 PRC-011 恢复后在 `/tmp` 读不到标记；PRC-015 使用原数据面对象发起命令时返回 Sandbox not found。LSB-005 元数据查询本轮通过。实际捕获 71 个 Firecracker 进程及 16 个 SDK / worker 共享 memfd 匹配。53 项登记资源全部清理，配额和原前端恢复。控制器终态 `run=1 cleanup=0`。原始结果在 224 的 `suite/results/20261202-140004-c682d1/result.json`，核对清单在 228 的 `stock-evidence.sha256`。

226 将验证器修复独立记录为 `9391b77532872777cc73c6f22aca2356e31df4b1`，只改两份测试文件。保留 116 个用例标识，优先使用 Sandbox v1 的 `autoResume.enabled`，保留旧模式回退。filesystem 恢复使用 `/var/tmp` 并验证精确内容，LSB-005 移到 120 秒 fixture 创建之后。独立验证通过，覆盖请求 payload、marker 缺陷回归和用例顺序。228 使用该验证器和 224 **同一 ELF** 再跑 `start.sh --skip-install test-e2e --all`，核对三项失败各自的终态、完整清理和共享映射。228 输入清单 SHA-256 为 `e134dba25bf7671c772dfbd8f2cb52b7ba6ce096dd4d07cfaca3759852ed4742`。[验证器分支](https://gitcode.com/yche-huawei/KASandbox/tree/codex/guest-validator-sandbox-v1-dec02)

228 终态为 `verify=0 cleanup=0`。116 项全部通过，PRC-010、PRC-011、PRC-015 和 LSB-005 均通过。ELF SHA-256 为 `336c6e9676d3f44e565cea9e5947c5df7fb1dd0857d1ba1aefd7a425bf65a918`，与 224 一致。观察到 73 个真实 Firecracker 进程和 16 个 SDK / worker 共享 memfd 匹配，53 项资源全部清理，原前端恢复。结果清单 SHA-256 为 `a2c8c4af11866262597d1e1cb77043530169d57a87c29ee0117ba0e756d81641`。[验证报告](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-community-rebase)

天梯 Kubernetes 运行前核对 kubelet 的 stats summary 和 configz。此次 `DiskPressure=True` 时，kubelet 的 imagefs 与 nodefs 指标均对应 `/home`，可用 46,573,535,232 / 419,368,136,704 字节。当前配置 imagefs 阈值 15%，按当时读数还需约 15.2 GiB。根分区同时剩约 1.1 GiB。旧验证 Deployment 仍有新的驱逐事件。本轮原生 Guest 验证使用独立进程和 `/home` 工作区，继续定期回收本轮缓存。

2026-12-03 复查时，kubelet 的 `nodefs` 与 `imagefs` 同为 `/home`，可用 35,970,260,992 / 419,368,136,704 字节。达到 15% 空闲需释放约 25.1 GiB。根分区剩约 956 MiB。旧验证 Deployment 为 0/1 可用，所有 45 个声明的 `hostPath` 都存在，当前 SDK 位于 `/home/worktrees/kyrmeta29/ds569-retained-20261130`。此次核对为只读，未重跑 Kubernetes 用例。[驱逐排查与复查命令](https://yche.me/ops/kasandbox-kubernetes-runbook-20261112.html#disk-pressure)

236 已验证 41 个此前授权的历史 `gion6-*` 前端 cache，分配大小合计 13,537,603,584 字节。逐项核对退出收据、设备和 inode、进程资源、挂载、loop 设备及打开文件。清理仅涵盖这些可重建缓存，按脚本等待当前性能及诊断进程都退出再执行，输入清单 SHA-256 为 `ba03f97b32148de1b5b39488bcc8f22570711e8b8bcb58cfd26e31251fc1cb08`。实际释放量以操作后 df 为准，随后重查 kubelet 指标及节点状态。

### 独立模块校验项

模块校验候选以独立核心审查分支为基线。核心审查分支为 `dca808e`，部署分支 `8c7a814` 仍精确重放正式验证树。最新检查中，正式工作树的 16 行 `storage-yr/go.sum` 能跑官方只读测试，但完整 `go list -mod=readonly -m all` 因 pgpassfile 所需的 `testify v1.3.0/go.mod` 缺失退出。

候选 `d4c72b1` 只补原模块的两个已有文件，规范化结果是 +1 行间接要求与 +20 行校验项，所有已有版本保持原值。Go 的依赖链为 `blake3 → cpuid → golang.org/x/sys/unix`。其余增加项用于校验上游测试依赖和完整模块图。天梯上读出完整模块图、离线 `go mod tidy -diff` 返回 0、Linux amd64 普通及元戎原生构建图和 Linux arm64 普通构建图均逐项一致，Linux arm64 非 CGO 构建通过。官方单测入口、15 项 PostgreSQL race 与元戎 SDK tag race 均通过。天梯收据 `/home/worktrees/kas-module-lock300.v2BaK8aI` 的 `test-terminal` 为 `verify=0 cleanup=0`，测试清单摘要 `1e68e29852ec59f5cef0cea101e5ce37b0a96e099ad6a33e0cce45c9808a55aa`。该补丁保留在独立的个人 fork 分支。 [候选提交](https://gitcode.com/yche-huawei/KASandbox/commit/d4c72b1ce0a9b88044c0f0d0058e009fd3c367ad)

### 性能候选重放

将 `610861b` 的性能提交重放到 `5990416`，得到 `38444389fc488fc7150e31b3dcb676b907101f75`。7 个非合并补丁全等，保留合并提交。相对 5990416 修改 7 个已有 `storage-yr` 文件，相对社区基线仍为同一组 29 个文件。最终 `storage-yr` 树 `fe60744af6727fc16634ed5cfba25ac0d04cbd45` 与 610861b 相同。227 官方单测、15 个真实 PostgreSQL race 用例和原生 SDK 模块 race 全部通过，结果清单 SHA-256 为 `dfc4f19ac636768b52dee0503cb88c1eddf7d379f8fce526d837be6df3b53e21`。229 等 228 环境恢复后从候选精确源码重新链接同一个消费端，报告中继续注明已有性能数据对应的原始 610861b 构建。[性能重放分支](https://gitcode.com/yche-huawei/KASandbox/tree/codex/yuanrong-pr300-perf-rebase-66ed085)

229 构建输入清单 SHA-256 为 `8052e0d30d39dd55553b28f73dce6975668e57e84eaa4a6d74ddbfbeca53c32e`。230 在 `/home/worktrees/kas-cache-perf-rebase230/bench` 等待 229 和 Guest 环境恢复，再依次测量 `5990416 / 3844438 / 3844438 / 5990416`。每窗两侧各四个数据实例，固定资源、载荷、目录配置，保留同窗 Mooncake。32 KiB C8 整读、4 MiB C1 Put、16 MiB C8 文件写的首波和复用共计划 13,056 次内容校验。结果按同窗配对并归约，避免把已发布的旧构建统计当成这轮实测。控制脚本清单 SHA-256 为 `8f4bb8dcacc98d2a3a15e81e68e48f0de8363824bf88789fba243734d33e794d`。

230 终态 `verify=0`，四窗 13,056 次内容校验均正确，结果清单 SHA-256 为 `b10a68fb2cf92e0b4a61969f7e565839cc31763abb8380fa369098cbd3aab7f3`。候选元戎 / 同窗 Mooncake 的 32 KiB C8 首波整读 p95 为 3.25 / 4.84 ms，16 MiB C8 首波及复用写分别为 35.66 / 105.24 ms 和 29.11 / 86.11 ms。4 MiB C1 首波候选 p50 为 12.09 / 14.54 ms，p95 为 15.76 / 15.32 ms，差值 95% 区间 [+0.13, +2.50] ms，仍有首波尾延迟差距。复用 p95 为 10.77 / 9.79 ms，区间 [−0.63, +1.68] ms，本轮无法确认差异方向。[最新缓存四窗](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-community-rebase)

230 的 4 MiB 冷客户端按每个样本累加客户端组启动与首波完成等待，再计算分位数。候选元戎 / Mooncake 的启动 p95 为 402.27 / 905.60 ms，启动至首波完成 p50 为 319.95 / 548.27 ms，p95 为 415.83 / 917.09 ms，p95 配对差 95% 区间为 [−539.17, −399.36] ms。API 在客户端组就绪后计时，仍以 15.76 / 15.32 ms 与 [+0.13, +2.50] ms 对照。启动计时含程序启动和连接等等待。[客户端启动图表](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-client-startup) [原始窗口复算](../../scripts/analysis/perf/kas_cache_startup_context.py) [子阶段收据](evidence/cache230-startup.json)

客户端启动分段按每组控制器最后收到 Ready 的端点取值。候选元戎 / Mooncake 的 Provider 初始化 p50 为 130.18 / 312.05 ms，p95 为 191.39 / 686.61 ms。本轮两侧的验证器输入准备 p50 为 101.17 / 101.44 ms，其中 SHA-256 p50 为 48.57 / 46.07 ms，计在 API 就绪之前。剩余组启动 p95 为 80.25 / 79.64 ms，覆盖进程启动、组调度及未分段部分。各段单独取分位数，完整首波以逐样本加总后的统计为准。扩展收据 SHA-256 为 `9304210d6f20caa442d1531fe04b40e64c3ca3279fbd8132736458ca4483e0a4`。

单并发首波从原始请求取实际发起端点，再在同窗端点 Ready 事件内取 Provider 初始化。该端点 p50 为元戎 / Mooncake 125.94 / 96.02 ms，p95 为 189.77 / 629.60 ms。组控制器等待四个端点就绪，完整启动不能直接外推为只初始化一个端点的结果。234 保留实际单实例的组就绪与首波计时。

230 的 4 MiB 首波按候选窗拆开，第 2、3 窗的元戎 / Mooncake p95 分别为 16.00 / 15.32 ms 和 15.62 / 15.00 ms。每窗两侧先后顺序各占 24 对，四个客户端端点分别处理 12 次。两窗超过合并 Mooncake p95 的元戎请求分别为 6 和 4 次，均分布在三个客户端端点。各窗的逐请求差值中位数为 −1.11、−1.73 ms。端点取自发起该请求的客户端，后端物理处理线程仍需分段取证。[端点分布](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-tail-endpoints) [复算脚本](../../scripts/analysis/perf/kas_cache_tail_placement.py)

231 在 `/home/worktrees/kyrmeta29/guest231-perf-rebase` 等待 228、229 与 230 的终态和结果清单。使用 224、229 各自校验的 ELF，同一对的元戎和 Mooncake 使用同一个 ELF。计划按十组 ABBA 进行 40 对，各 20 对，交替后端先后。两侧各一个 12 GiB 数据实例、同一 Firecracker、同一 24 个输入制品、XFS 冷缓存，元戎保留同步目录提交和 8 条目录空闲连接。每对测两个后端的冷启动、复用编排器的新 Guest 读回、快照创建和空缓存读回，共 240 次 4 MiB 内容校验。两版都在运行中验证 SDK 与 worker 的共享 memfd、占用范围和执行 ELF。完成后独立复算 `compare-core.py`，校验 `results.sha256`、后端退出和原前端恢复。脚本清单 SHA-256 为 `80b4746337b970c844e2eac07d0819b3946bc24be128f2571f3a070828082e9a`。

231 已启动并核对两侧 24 个制品。原观察器比较 `/proc/PID/exe` 与产物目录中的符号链接文本，在首次实际元戎运行时退出。独立观察器改为比较解析后的路径，继续核对 PID 起始时间、设备号、inode、ELF SHA-256 和共享映射偏移。原控制器继续采样。恢复归约在主控制器退出后检查 40 对、160 份缓存回收、原前端恢复、两侧进程退出及两版共享映射，然后复算。初始控制器终态与恢复收据一并保留。恢复输入清单 SHA-256 为 `8c8001422f7c8996fd9efe8c62a609ee2443d6d436f79ee3f466c0749f3b41ed`。

231 第 2 对的 `3844438` 编排器已被修正观察器匹配到 16 个共享 memfd。后续四个等待进程通过命令、工作目录、PID 起始时间和无运行产物检查确认尚未启动测试，原等待日志已归档。232 等待 231 的独立归约收据通过后再执行，233 至 235 依次等待。232 的等待脚本清单 SHA-256 为 `751153f3018bf3801cc4728e285f54c0c88914698cc2188ef511055526b64cc9`。

运行中可用 `kas_guest_rebase_prefix.py` 对已提交配对逐一核对实际 ELF、顺序、原制品与新快照的字节回读和已结束配对的缓存回收。前三对 18 次 4 MiB 读回、6 个独立快照已通过此检查。阶段性检查只确认正确性与口径，性能统计在 40 对及清理收据齐全后生成。[运行中核对脚本](../../scripts/analysis/perf/kas_guest_rebase_prefix.py)

231 的独立设备归约已排队。它在结果封存后，用相同请求的 Checkpoint、编排器准备、元数据及同步上传跨度和天梯 `sda` 一秒采样求交。报告选候选元戎减 Mooncake 快照耗时差值最大的一对，分开显示本地准备、适配层与后端上传及设备活动。前四对的八份跨度与上传归约完全对齐。基线和候选的两份共享映射见证已通过，映射文件 SHA-256 为 `5485807cbc87a159af4c1da69a16b7418d775374352607c25f87246647252e10`。设备归约输入清单 SHA-256 为 `3567056966b82380ac86917a8f27e299e247ffac7816f8a338dd8e3f4fdb2e47`。

229 构建终态为 `verify=0`，候选编排器 ELF SHA-256 为 `e39ea1393f180576593bf11859db50a8eddc0bba991d6fb014629feab4532455`，产物清单 SHA-256 为 `cf3e92abcb0388e433bbbf72057003b40b03fa264eb37834dec9f392630224f6`。232 已在 `/home/worktrees/kas-full-guest232` 排队，等待 231 清理并恢复原前端后，以 229 的 ELF 和 226 的验证器执行全量。用例、共享内存、Firecracker、配额与环境恢复校验和 228 相同，输入清单 SHA-256 为 `b59b52a00033439b825fade0323df6243d2f520e72608064698441aec2f2a670`。

#### 本轮完成收据

| 验证 | 结果 | 清单 SHA-256 |
| --- | --- | --- |
| 231 配对 Guest | `bench=0 cleanup=0`、`reduce=0`，40 对、240 次 4 MiB 读回、80 个快照通过。两版各 16 个共享 memfd 匹配，160 份试次缓存回收，原前端恢复。 | `1dfeb200e0266765f817a4601a7415a4e1b275d5d3cf45ddb0fa1f9396b8883c` |
| 232 候选版全量 | `verify=0 cleanup=0`，精确候选 ELF 配合 `9391b77` 通过 116/116。观测 73 个 Firecracker 进程、16 个共享 memfd 匹配，53 项资源清理，配额和原前端恢复。 | `275941b1b822630a42cd22f7a8726003a899de97443245f50cfcce4771a441c0` |
| 233 单并发写入探针 | `verify=0`，48 对共 192 次写后校验通过。登记 WAL 同步 p95 6.519 ms，其中 XFS 回写等待 p95 6.502 ms。发布阶段对应 3.621 和 3.608 ms。 | `548d8c27b2c18330fe74bfc5c32d042c69cbc523eb887fbd93f4ee389550196d` |

在各自运行目录执行 `sha256sum -c results.sha256`，232 使用 `evidence.sha256`。231 另核 `device-results.sha256` 和 `http-cache-correlation.sha256`，分别固定磁盘采样归约和 Guest 读回的缓存跨度。233 的 `cache-xfs-wal-rebase` 渲染入口核对完整探针清单。 [Guest 性能分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-perf-rebase) · [全量验证](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-community-rebase) · [WAL 与 XFS](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-xfs-wal-rebase)

231 候选版同步上传 p95 为元戎 301.30 ms、Mooncake 148.71 ms，配对差值区间为 [+76.14, +205.20] ms。差距最大的两对中，元戎的多个制品并发变慢，整盘利用率分别为 26.8% 和 37.9%。233 的单并发取证能定位目录 WAL 等待，Guest 并发上传需要同一请求的目录和 SDK 跨度才能归因。 [五对上传分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-upload-tail-pairs)

### 4 MiB 目录同步时的线程等待

在 218 的 192 次写后读回原始收据上复算。此前的 API、目录和 WAL 归约逐字节一致。用同一 PostgreSQL PID 和 SQL 窗口关联 `XLogFlush` 内的 `fdatasync`，再按同线程的 `sched_switch` 区间求交。将可运行但被抢占的状态 256 与状态 0 一起计为可运行等待，状态 2 计为不可中断等待。96 个元戎请求各有准入和发布两个目录阶段。

| 场景及阶段 | WAL 同步 p95（ms） | 同步内不可中断等待 p95（ms） | 同步内可运行等待 p95（ms） |
| --- | ---: | ---: | ---: |
| 首波准入 | 6.42 | 6.33 | 0.00 |
| 首波发布 | 2.90 | 2.83 | 0.00 |
| 复用准入 | 3.65 | 3.44 | 0.00 |
| 复用发布 | 4.81 | 4.75 | 0.00 |

本轮同步调用的尾部主要由不可中断等待构成，可运行等待接近零。不可中断等待发生在 PostgreSQL 的同步调用内，字段不足以进一步区分 XFS、设备队列和设备服务时间。各列各自取 p95。对应的是 `610861b` 的诊断窗口，正式配对结果继续取 230 的无插桩数据。[复算入口](../../scripts/analysis/perf/kas_wal_scheduler_wait.py) [完整收据](evidence/wal218-scheduler-wait.json)

233 已在 `/home/worktrees/kas-c1-xfs-phases233` 排队，等待 232 清理和前端恢复后执行。在精确候选 `3844438` 上复用单并发 4 MiB 的 48 对、192 次内容校验，并记录 PostgreSQL 同线程进入 XFS、数据等待、XFS 日志强制写入和块层显式 flush 的子跨度。先验证目标内核符号和探针附着，之后只在该试验数据库的 WAL 同步窗口计时。子阶段可嵌套，异步设备工作也可能由其他线程执行。结果单列为诊断数据，不并入 230 的正式计时。输入清单 SHA-256 为 `aa0a520718a5fecc689ec8d4fd6713c0a80277f6fb50eae2ea8f152e38680ba9`。[WAL 调度等待表](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-wal-scheduler-wait)

233 已在独立预检目录从精确 `3844438` 源码生成并核验七份 trace overlay 输入及副本摘要，源码 worktree 干净。预检清单 SHA-256 为 `4ba9f00557e7ca55e4fb45bff81052186f6a3ab5936fc9c0732ada5f51b5ad30`。正式探针附着在其他性能试次结束后运行。

### 发布提交与解锁的往返对照

235 的探针在 `/home/worktrees/kas-publish-unlock235` 已离线构建。它从精确 `3844438` 导出真实发布、解锁 SQL 和 schema，在独立 PostgreSQL、同步提交、`fdatasync` 与通用计划下对照串行两次调用和一个 pgx Batch。批次按 `BEGIN → 发布 → COMMIT → 解锁` 执行。96 对交替试次在计时前提交完整登记，计时后由另一连接核对两把锁和已发布指针，并额外核对不完整清单从未发布。走私有 Unix socket，结果只刻画目录发布加解锁开销。控制器等待正式压测退出，输入清单 SHA-256 为 `c7b6d4e77a1955bdc106fce56cf96fb44c9a0f11bfe07dc183c228d32bb4cb21`。是否值得做产品候选，以该实测收益及失败、取消语义的后续验证为准。

235 先在天梯 CPU 79、私有 Unix socket 和 tmpfs 上以相同探针二进制完成快速协议校验。192 次发布及两个不完整登记负例全部通过，第二连接的指针与两把锁均符合预期。串行 / 批次 p50 为 0.246 / 0.237 ms，p95 为 0.277 / 0.267 ms，p95 配对差 95% 区间为 [−0.034, +0.020] ms。这一结果反映内存盘上的协议开销，XFS 对照仍独立等待。临时实例已退出并回收。结果清单 SHA-256 为 `c21ea936ef68437802a3d73e1282071fdad9e4dd4a189e29ff1b1f571533304b`。

### 1、2、4 实例复验

234 已在 `/home/worktrees/kas-cache-scale-rebase234/matrix` 排队，等待 232 完成及 233 退出，并确认两轮都完成后端清理。精确源码 `3844438`、同一个验证器 ELF，按 1、2、4、4、2、1 实际重部署。两侧各保持 8 CPU、24 GiB 服务内存、12 GiB 载荷容量和同一客户端内存上限，元戎目录固定 2 CPU、8 条空闲连接、XFS、`fdatasync` 与同步提交。整组覆盖 Put、整读、4 KiB 与 4 MiB 范围读、Size、16 MiB 文件写，两个并发、首波与复用，共计划 15,552 次内容或长度校验。

每窗校验真实进程角色、端点数量、实际请求端点和后端退出收据。缓存写入分布按窗、后端、并发和首波／复用独立汇总。归约器以历史六窗原始样本验证了端点计数和波次边界。新测输入清单 SHA-256 为 `6b42e7e6ea2abd616551c4eaef17b7161cd8eb917edcac55286441a8cec9732d`。新测完成后用 `cache-scale-rebase` 入口生成 ECharts 与吞吐、p95、端点分布表。

234 终态 `reduce=0`、队列 `verify=0`，六窗 15,552 次校验全部通过，结果清单 SHA-256 为 `c8f6be7c456e4430f6c7b8cb1091c42c5686a6b36e20eabd99b62147e11226d7`。并发 8 复用 4 MiB Put 里，元戎 1／2／4 实例吞吐 p50 为 1,943.00／2,152.46／2,279.25 MiB/s，Mooncake 为 1,584.23／1,681.40／1,823.46 MiB/s。四实例每侧客户端端点每窗各承接 24 次请求。增加实例时两侧总资源固定，吞吐依赖 API 与并发配置。 [扩容对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-scale-rebase)

235 的 XFS 对照在执行探针前终止。`psql` 拒绝在 libpq DSN 中直接指定 `plan_cache_mode`，独立数据库已退出。239 使用同一个探针 ELF，`psql` 用 `PGOPTIONS` 设置通用计划，pgx 继续使用已校验的会话参数。239 等待 Guest 上传分段 238 退出后重测，输入清单 SHA-256 为 `47523265f45caa13568c8b9a8ac62ccbb589e59333334131073701df28f225d1`。

236 终态 `verify=0`，回收 41 个历史 `gion6-*` 缓存，`/home` 可用量从 41,372,454,912 字节增加到 54,910,038,016 字节。根分区属于另一逻辑卷。回收后节点仍报告 `DiskPressure=True`。

238 在 `/home/worktrees/kyrmeta29/guest238-upload-stages` 运行带探针的 `3844438`，8 对、48 次 4 MiB 读回、16 个快照通过，测得 96 个制品。WAL 探针覆盖第 2 至第 8 对。第 6 对同步上传为元戎 175.50 ms、Mooncake 80.73 ms。最后完成的内存正文登记 SQL 耗时 83.07 ms，WAL 锁等待 74.04 ms，其中 73.75 ms 与另一连接刷盘重叠。设备、连接 PID 和时钟归约清单 SHA-256 为 `a45f7113e95784b53128099290d8ff7e34ce2698974a1014f4f822c78e683ba9`，探针目录为 `/home/worktrees/kyrmeta29/guest238-pg-wal`。 [逐对分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-rebase-upload-wal)

复算 238 的八对原始制品跨度，元戎每对最后完成的都是 `memfile-body`。计算上限时分别用每个制品的完成时间减去本制品内部整个 `native.manifest_put` 跨度，再对六个制品取最晚完成时间。这个估算假定其余阶段不变，也将与数据并行的清单时间全部计作可省。八对可省时间为 0.295–0.689 ms，其余制品单次清单写入最长为 3.764 ms。归约输入 `summary-stages.json` SHA-256 为 `aa6dbb756b2e69f1335469ffe2fb25ff0110eff2378ef329ba66a50dee98fdea`，使用同目录 `upload-phases.json` 校验六个制品的起止、名称和完成顺序。该估算不覆盖间接调度效应。

| 238 配对 | 同步上传，元戎 / Mooncake | 最晚制品目录准入 / 发布 | 准入结束至首次已记录 SDK 写入 | 最晚制品清单写入 |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 202.15 / 78.80 ms | 115.43 / 37.50 ms | 40.68 ms | 0.47 ms |
| 6 | 175.50 / 80.73 ms | 83.73 / 15.48 ms | 66.13 ms | 0.69 ms |
| 8 | 157.87 / 74.82 ms | 83.05 / 26.83 ms | 39.12 ms | 0.64 ms |

目录准入与发布已覆盖三对中最大的已计时开销。清单入库会影响格式和兼容协议，而以上观测中清单本身占用不到 1 ms。现阶段优先补测准入后的未观测区间。259 在 `/home/worktrees/kas-guest-upload-buffer-phases259` 准备同源码、同 runtime 的诊断构建。对首片和后续分片分别计文件读入共享内存与回退 Go 缓冲区，另外记 SDK 共享缓冲准备、准入门和发布。输入清单 SHA-256 为 `098ed78720ee6992929d0303f74844a4e9e5b46ab2a50da0e0a4d69e6cafbf9b`。构建等待 258 缓存窗口结束。新增跨度仅用于诊断。SDK 准备含文件读取回调，按时间重叠归约。

259 编排器构建通过。产物清单 SHA-256 为 `068065937cb61747501141b834262603cebcba599250b0984f8930d228509f7f`。260 在 `/home/worktrees/kyrmeta29/guest260-upload-buffer-stages` 用该产物完成 24 个固定制品在两侧的逐一读回，然后开始八对真实 Guest。每侧一个 12 GiB 数据实例，计划核对 48 次 4 MiB 内容、16 个新快照和 32 份试次缓存。控制器输入清单 SHA-256 为 `41d14b3d59aa31010e52fcbd5bf5c03d261933fed7f18a9c379ee31d7d2c0fef`，分段独立归约输入清单为 `5e39d007a7403d48720b367d6b02cb435a5a7644f9724b8940bad0a11d6e94c9`。

260 第 2 对走完新快照的独立回读，元戎与 Mooncake 的同步上传分别为 224.55 与 74.00 ms。元戎最晚制品是内存正文，首段准入 84.67 ms，准入之后首次 `pgx.query` 73.84 ms，最终发布 53.88 ms。按执行顺序与源码对账，中间查询是紧随最初 16 个分片之后的其余分片登记。20 个完整分片通过 SDK 共享缓冲区发布，最后一片走 Go 回退。准入结束至发布开始 84.76 ms，其中记录到的源文件读取区间并集 21.35 ms。后续批登记与早期分片读取部分重叠，数值不能累加。首个样本首片读取 8.53 ms，与初始登记重叠。

260 终态为 `verify=0`、`bench=0 cleanup=0`，48 次 4 MiB 读回、16 个快照、96 份制品跨度、32 份试次缓存回收和原前端恢复均通过。三套归约逐字节复算一致。八对中每次最后完成的仍是内存正文，20 个完整分片通过 SDK 共享缓冲发布，最后一片回退到 Go 缓冲。三对元戎同步上传超过 200 ms 的样本如下：

| 配对 | 元戎 / Mooncake 同步上传 | 准入至发布的读取区间并集 | 后续分片登记 SQL |
| ---: | ---: | ---: | ---: |
| 2 | 224.55 / 74.00 ms | 21.35 ms | 73.84 ms |
| 6 | 276.38 / 69.60 ms | 21.56 ms | 53.81 ms |
| 8 | 228.28 / 199.17 ms | 32.43 ms | 99.29 ms |

其余五对的额外登记耗时 7.66–10.18 ms。该时间是 pgx 请求墙钟，覆盖数据库执行、提交等待与响应，受同机磁盘负载影响。读取与登记并行，按同请求时间窗区分。结果和文件阶段清单 SHA-256 分别为 `f3073e18dbf271ef82bf22993ea1c9b155b22223305a2810265ee2eefbb4aef0`、`040ff041766f0500d83b4678d858fe0d71b439db5a96361f9f814756c815ba54`。[Guest 分片登记与共享缓冲分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-file-inventory-tail)

基于该证据，保留两个独立候选，均从 `a3cf555` 开始，只改原有文件。两轮产品验证保持现有持久化配置、内容校验和共享内存路径。

| 候选 | 改动及预计覆盖 | 运行证据 |
| --- | --- | --- |
| `56ee52b` | `StoreFile` 最多提前填充两个完整分片。共用准入确认门，未知结果时取消并等待所有缓冲区释放。两处文件。 | 261 官方单测、专项 admission race、真实 PostgreSQL 与 SDK race。262 编排器构建。263 以 `3844438 / 56ee52b / 56ee52b / 3844438` 四窗对照 32 KiB 读、4 MiB Put 和 16 MiB 文件写。 |
| `4e76a6e` | PostgreSQL 支持在 known file 首次同步登记最多 32 份分片 intent。后续 batch 与流式路径仍使用 16，其他 catalog 实现可以沿用原限额。五处文件。 | 264 保留早期 21 分片的回归和真实 PostgreSQL 的 32 分片发布验证。265 编排器构建。266 在同一对内用同一 ELF 切换元戎和真实 Mooncake，按 ABBA 两组跑八对，验证 24 个固定制品、48 次 4 MiB 读回和 16 个新快照。 |

261、263、264 的输入清单和 266 的 replay 输入清单 SHA-256 依次为 `060159d211a1f5b7aee6ce109b4f4bef0a322400a00240ee8c55e6ea5a1596a5`、`49a876ef60b1c61f7bf42b891d64d9e6981047bc108007cab1a18cb7213a79d1`、`417e561b5dc323f4bd5a7f948d0b43fb1fdaec10bc660eb3f2ef02917473d963` 和 `866c083a3a647a5defb8cf9e816b0103e470883a1417e1c943eee6e24b9e6a7a`。各轮串行执行，阶段终态与校验清单均独立保留。[开两份共享缓冲的分支](https://gitcode.com/yche-huawei/KASandbox/tree/codex/yuanrong-two-part-admission) [扩大首次登记的分支](https://gitcode.com/yche-huawei/KASandbox/tree/codex/yuanrong-initial-file-inventory)

双分片候选首次编译发现局部变量名冲突，首次登记候选的测试缺少格式化包 import。两处均以独立提交修正，首次及后续等待失败的收据放在各自的 `attempt-1/` 与 `attempt-2/`。复验先跑 264–266，再跑 261–263，避免同一盘上的工作负载相互影响。

264 最新 `4e76a6e` 的官方单测、五遍 21 分片专项、15 项真实 PostgreSQL race、native SDK race 通过，终态 `verify=0 cleanup=0`。结果清单 SHA-256 为 `57f98311608a5d2320c4e1ba3fa00a5979be4b8fe5f93a300dbbdbe410a45501`。265 编排器发布构建通过，产物清单 SHA-256 为 `b7d1ee80ce39746b0cf1a3c4511c96307b5d5df246c7e89feb6fbdf370624b4d`。

266 用同一编排器 ELF 对照每一对的两个真实后端。基线 ELF SHA-256 为 `e39ea1393f180576593bf11859db50a8eddc0bba991d6fb014629feab4532455`，候选为 `ba24f1a2935eba536a6f0d1f0c4d6fa78d46e8a259ee3e90eaa6240ac8dfd090`。先完成双方 24 个固定制品的全量镜像读回。归约从实际 Checkpoint 根跨度匹配同步上传及六份制品，分开汇总候选与基线的中位数、最大值及同窗元戎减 Mooncake。每版四对，统计不以 p95 宣称不劣化。独立归约脚本与 live memfd 匹配脚本的输入清单 SHA-256 分别为 `6da41045aff859167191d6ab28b8411da995972b439973c9e9fc1921d8c7fcd7` 和 `dfa5ef9c318495e02b5e9f4c8bd32814be2cd320ac2325561882fb3ba55e48db`。实际测量与共享内存收据见下。[PR #300 性能对照与进展](https://gitcode.com/openeuler/KASandbox/pull/300#与-mooncake-store-的性能对照及进展)

266 的 8 对均完成，48 次 4 MiB 字节读回、16 个快照和 32 份试次缓存清理通过。原前端恢复，临时服务和 PostgreSQL 已退出，两版分别匹配 SDK 与 worker 的 16 个共享 memfd。主结果、独立对照和共享内存收据 SHA-256 分别为 `1bcbd99602ce9803d463e4e000d8d8cffeab5c1e11be055abb3a8eea7622d9d5`、`56bf3b5a2f5a22d314f4d3943c50714fba124a3121a0fae4b9063cecb8fcffce`、`036a1ec781d651119cd3fe88352cdf42dfb465e537817ad1328fde0d6e4a8a01`。在运行目录核对 `results.sha256`、`comparison/results.sha256` 并执行 `PYTHONPATH=/home/worktrees/kyrmeta29/gpair6 python3 -B comparison/reduce.py | cmp - comparison/summary.json`。

| 每版四对，单位 ms | 基线元戎 / Mooncake | 候选元戎 / Mooncake |
| --- | ---: | ---: |
| 同步上传中位数 | 102.38 / 89.35 | 46.97 / 94.85 |
| 同步上传最大值 | 405.82 / 132.11 | 167.12 / 135.69 |
| 快照 API 中位数 | 1,911.72 / 1,557.12 | 1,160.32 / 1,656.79 |
| 快照 API 最大值 | 2,931.33 / 10,321.10 | 5,114.94 / 2,584.79 |
| 新前端启动至完整读回中位数 | 5,806.42 / 5,603.07 | 5,802.55 / 5,643.14 |

候选第 7 对为最慢上传，同窗元戎 / Mooncake 为 167.12 / 70.90 ms。五份元戎制品的结束时刻相距不到 0.4 ms，最后完成的是 rootfs 正文。该次快照 API 的元戎 / Mooncake 结果为 5,114.94 / 2,122.23 ms，本地元数据阶段为 3,678.69 / 10.67 ms，准备为 538.52 / 1,393.27 ms。上传窗口整盘采样利用率约 85.86% / 2.80%，采样涵盖宿主其他 I/O，无法单独归因到 PostgreSQL。四对中候选同步上传快于同期 Mooncake 三次。扩大样本前保留上述慢例。[复验图和分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-initial-inventory-abba)

261 修正后的官方单测、专项 race、真实 PostgreSQL 和 SDK race 已通过，262 编排器构建通过。263 正跑双分片缓存四窗。267 待 263 退出后对 `4e76a6e` 与 `3844438` 复跑 32 KiB C8 读、4 MiB C1 Put、16 MiB C8 和 82 MiB C1 文件写，预计 13,824 次校验。82 MiB 跨过 16 个分片上限。268 复用 `9391b77` 验证器执行 `start.sh --skip-install test-e2e --all`，从同一候选 ELF 运行 116 项并检查共享映射、Firecracker、资源和原前端恢复。269 通过功能门后做十组 ABBA，40 对共计划 240 次 4 MiB 读回、80 个快照。p95 差按整组 ABBA 重采样，保留同期 Mooncake 对照。267–269 控制输入清单 SHA-256 为 `f365f0fec147907a9665a9f1c4b026437ebe2a620a2178d68019eed1e452bb25`、`9ae9f8e4be24802917d23ded1b558007453ea6e38dd41eceebbadceaa7653209`、`9df7c9819558b86ce8a8a726aab3a936049d82d30b435c75951962a4c424fecc`。

267–269 均已结束，主和独立归约终态均为 `verify=0`。267 四窗 13,824 次校验。268 同一 ELF 跑完最新验证器 116/116，53 项资源全部清理，SDK/worker 16 个 memfd 匹配。269 的 40 对通过 240 次 4 MiB 内容校验与 80 个快照，160 份试次缓存清理，基线和候选各匹配 16 个 memfd，原前端恢复。267 结果、268 证据、269 主结果与独立归约清单 SHA-256 依次为 `c676a77377e9030f748e35d302c4302702a515442255059ca92904c836f46986`、`e0bc2d694a29338a92ad78c95cd19160c8e2c7a97e8f12be4c9389fe063f7709`、`39473e0475e95d2045c46598763b579339d705b0429c08731a307ce363f5e03f` 和 `c446420fd3cc4b51f620d4f1c03fe4c74f08af279b0638a6a8c1c9c8393157fc`。269 共享映射 SHA-256 为 `3da6866af725f454c99378863e572335e1c76ea8f99becb7ab2d6c9acfc7f2a8`。

在天梯核对已封存的正式结果可执行下列命令。缓存清单固定四窗与归约输出。完整 Guest 清单固定 `test-pass.json`、清理和共享映射证据。最后一段用原试次记录复算配对结果，成功时 `cmp` 无输出。

```bash
ssh tiantiyun-80c128g 'bash -se -o pipefail' <<'AUDIT'
base=/home/worktrees
kas="$base/kas-pr300-initial-file-inventory264/KASandbox"
test "$(git -C "$kas" rev-parse HEAD^{tree})" = 9274c2c58ca59e9342f565642ee17dff649a49a8

cd "$base/kas-cache-initial-file-inventory267/bench"
test "$(cat terminal)" = verify=0
sha256sum -c results.sha256
python3 -B -c 'import json; r=json.load(open("summary.json")); assert r["samples"]==13824; print(r["source"])'

cd "$base/kas-full-guest268-initial-inventory"
test "$(cat terminal)" = 'verify=0 cleanup=0'
sha256sum -c evidence.sha256
python3 -B -c 'import json; s=json.load(open("test-pass.json")); m=json.load(open("shared-memfd-observation.json")); assert s["counts"]=={"PASS":116,"FAIL":0,"BLOCKED":0,"SKIPPED":0} and s["cleaned"]==53; assert m["local_cache"] and not m["cross_node"] and len(m["matches"])==16 and s["binary"]==m["orchestrator_sha256"]; print(s["counts"],m["proof"])'

cd "$base/kyrmeta29/guest269-initial-file-inventory-formal"
test "$(cat terminal)" = 'bench=0 cleanup=0'
test "$(cat controller-terminal)" = verify=0
test "$(cat comparison/terminal)" = verify=0
sha256sum -c results.sha256 comparison/inputs.sha256 comparison/shm-inputs.sha256 comparison/results.sha256
PYTHONPATH="$base/kyrmeta29/gpair6" python3 -B comparison/reduce.py | cmp - comparison/summary.json
AUDIT
```

| 候选 `4e76a6e` | 元戎 p50 / p95 ms | 同期 Mooncake p50 / p95 ms | p95 差的 95% 区间 ms |
| --- | ---: | ---: | ---: |
| Guest 前端启动至首读回 | 5,735.02 / 6,002.29 | 5,755.67 / 6,322.32 | [−539.32, +115.04] |
| Guest 复用前端至读回 | 1,329.66 / 1,417.35 | 1,368.74 / 1,534.56 | [−312.78, +289.13] |
| Guest 快照 API | 1,150.96 / 2,512.46 | 1,256.11 / 4,047.24 | [−2,135.14, −177.26] |
| Guest 同步上传 | 45.14 / 238.99 | 88.35 / 191.18 | [−202.25, +134.57] |
| 缓存 32 KiB C8 首波整读 | 2.64 / 3.32 | 3.30 / 5.07 | [−13.20, −1.38] |
| 缓存 4 MiB C1 复用 Put | 8.50 / 10.89 | 8.90 / 10.21 | [−0.30, +2.20] |
| 缓存 16 MiB C8 复用文件写 | 22.74 / 28.43 | 70.80 / 90.47 | [−66.46, −46.81] |
| 缓存 82 MiB C1 复用文件写 | 27.18 / 32.46 | 56.29 / 89.31 | [−91.40, −47.27] |

269 同步上传元戎在 18/20 对更快。两次慢例分别是第 26 对 286.40 / 74.78 ms（最后完成 rootfs 正文），第 39 对 238.99 / 94.66 ms（最后完成内存正文）。对应同步上传窗口的整盘利用率为 84.9% / 19.3% 和 96.7% / 3.2%，第 39 对元戎最后五份制品完成跨度为 0.51 ms。该采样覆盖全盘，不能据此把等待直接归到事务。快照 API p95 在候选窗口优于同组 Mooncake，跨轮的相对收益区间仍跨零。267 的 82 MiB 写入相对原候选的首波与复用 p95 变化区间均跨零。

263 的 13,056 次校验通过，清单 SHA-256 为 `0b1c73df0371d24ed0a5e6858705f48048b4953147c09a25a0b8f22fb1ced925`。双分片预填使 16 MiB C8 复用文件写 p95 从 29.70 降到 26.53 ms，配对差 [−5.77, −1.79] ms。4 MiB C1 的 p95 在扣除同期 Mooncake 改变后，首波区间 [+7.50, +32.77] ms，复用 [+1.54, +5.32] ms。双分片继续保留独立候选。[正式端到端与缓存数据](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-inventory-formal)

270 基于 `4e76a6e` 构建隔离诊断 ELF，复用 259 的 SDK、文件读取和 pgx 观测，并明确记录初次登记之后的单次或批量登记。该覆盖不进入产品代码。构建通过，输入与产物清单 SHA-256 分别为 `e4178b936df2b2d2708515e37b7fce028a715ef9e12b4d6f7b50f4212c966a2a`、`76fe8ec8f37908831ae8f55c5e6cec2b55f32ca09da1c9bc29ea39232a46d7ec`。

271 在 `/home/worktrees/kyrmeta29/guest271-inventory-diagnostic` 执行同编排器、同制品的八对诊断，计划 48 次内容读回与 16 个快照。首对通过，上传元戎 / Mooncake 为 44.81 / 70.45 ms。最后完成的元戎内存正文读了 21 片，20 片直接入 SDK 共享缓冲，末片用 Go 缓冲，命中一次准入、一次发布、零次后续登记。分片读取区间并集 25.93 ms，SDK 共享缓冲发布区间并集 7.57 ms，两个区间可能重叠。正式样本仍以 269 为准。

独立归约按实际 Checkpoint 收据匹配每个制品，核对超过原 16 分片上限的读入次数及是否仍有后续登记。另在首对后增加一秒一次的同盘与 cgroup 计数采集，覆盖 PostgreSQL、编排器、后端和宿主服务。按实际上传窗口求交；分层计数可重叠，且首对可能缺少覆盖。PID 退出后，归约固定原始收据和汇总。控制、登记归约、磁盘采集与归约清单 SHA-256 分别为 `8fc7f49dfccd5ef23ddf75e464dc49ca18622d2e375023c59cd8f1989fd357ed`、`95c2028242e5ee7b89a3c3ec8867572de39586c00eddce37c804384168d71ac7`、`b409d537702b425d63a23650bc2bb51e3c9c84da0c27ff8f8d0c84a15e4cfa66`。

271 第二对也已完整读回。两对内存正文均为 21 片，后续登记统计为零。同步上传元戎 / Mooncake 依次为 44.81 / 70.45 ms 和 38.13 / 85.62 ms，仍是诊断前缀。 第三、四对继续通过，元戎 / Mooncake 同步上传为 39.89 / 266.48 ms 和 64.70 / 92.31 ms。四份元戎内存正文均 21 片，后续登记为零。第三对 Mooncake 上传所在的一秒，整盘采样利用率为 96.4%；按时间求交估算，设备写入 13.56 MiB，编排器前端 cgroup 的 `/home` 逻辑卷写入为 12.97 MiB。第四对元戎对应 53.4%、2.94 MiB、2.71 MiB。相邻采样区间的增量按重叠时间分摊，物理盘与逻辑卷不累加。该观察能表征同窗写入来源，缺少单请求 I/O 因果关联。前缀收据 SHA-256 为 `f9cc1ec593b0d67f2f043815438b81afaa78c3b73290701cc81c63ac0592868d`。

271 的八对终态为 `bench=0 cleanup=0`，控制器、登记归约和磁盘归约均为 `verify=0`。48 次 4 MiB 内容校验、16 个快照及 32 次缓存回收全部通过。八次元戎内存正文均为 21 个分片，后续登记合计零。上传中位数为元戎 44.05 ms、Mooncake 89.39 ms。第 6 对为 222.69 / 93.70 ms，元戎最后完成的 rootfs 正文读取并集为 138.76 ms，准入 116.32 ms、发布 77.70 ms，SDK 共享缓冲发布 0.88 ms。读取和准入重叠。并行的内存正文也出现 116.26 ms 准入和 77.54 ms 发布。第 6 对的设备利用率为 64.1% / 60.2%，前端 cgroup 的 `/home` 逻辑卷写入估算为 12.47 / 6.39 MiB。采样粒度一秒，无法关联到单次 WAL 刷盘。主清单、分段清单和磁盘清单 SHA-256 分别为 `220f7b2b9864e24e6f73ecdc8590c04abde61bbe8e6bf2212d12e28b94784518`、`0081808a7868bd2871e65e4b59752a3ae3790327e2bfcf6ab59caf5d6b3ecd5f`、`45d84d0df9f21e04b7195294076f00682f8f9cbf2e12a7f10cd7c0128ee86656`。两份归约均逐字节复算一致。[Guest 长尾诊断](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-inventory-diagnostic)

272 在 `/home/worktrees/kas-cache-inventory-write-pressure272/bench` 排队。待 271 的后端退出和原前端恢复后，以 `3844438 / 4e76a6e / 4e76a6e / 3844438` 四窗跑四实例 82 MiB 单并发文件写，首波与复用各 48 对/窗，计划 768 次字节读回。每窗采用相同的 1 MiB、idle 类别、40 MiB/s 上限，后台直接写入独立的 192 MiB XFS 文件。用两侧实际计时组核对暴露，均在 35–42 MiB/s 且最大组均值差不超过 3 MiB/s 才归为速率匹配，正确性结果单独保留。文件写入清理沿用 267 的每八对间隔，源内容、SDK 与同步提交均相同。Go 临时编译和生成文件位于 `/home`，根分区预检保留 512 MiB。封存脚本 SHA-256 为 `419741b265a9341b67404326c145688402f1ffb65be3845fb319c98f61d87412`。已核对验证器和有界写入封装的源文件指纹及参数解析。 用 267 四窗的 82 MiB 样本独立复算，归约的两个波次及配对区间逐项相同，归约预检输出 SHA-256 为 `f67eb32a2ce2f0179ecd6703e82a1662f9d0298a292a8be662da847ad9eeb60d`。

272 第一窗完成 192 次内容验证及后端退出校验，仍是 `3844438` 基线。按两侧各 48 个实际 API 组复算，背景写入为元戎 40.63 MiB/s、Mooncake 39.67 MiB/s。82 MiB C1 文件写 p95 首波为 86.31 / 91.75 ms、复用为 68.65 / 90.44 ms。四窗暴露和候选效果以完整归约为准。

273 在 `/home/worktrees/kas-cache-inventory-scale273/matrix` 排队。输入固定为 `4e76a6e`，源码树 `9274c2c58ca59e9342f565642ee17dff649a49a8` 与保留原提交的快进候选 `b2dda45` 相同。沿用 234 的公开 API 验证器与 1／2／4／4／2／1 六次重部署，每侧总资源为 8 CPU、24 GiB 和 12 GiB 数据容量。覆盖 4 MiB Put、4 MiB 整读、4 KiB 与 4 MiB 范围读、Size、16 MiB 文件写，两个并发档位、首波和复用，共计划 15,552 次内容或长度校验。两侧关闭压缩和可选载荷校验，元戎目录为 8 条空闲连接、同步提交和 `fdatasync`。脚本按窗口核对实际可用角色、端点和退出收据。输入清单 SHA-256 为 `06a4cbd730610196ea2a636c8c278f0e9439964c6a53edc8cfb9a5c09157b22b`。控制器等待 272 退出、校验结果清单和确认无残留压力文件后启动。完成后核对 `terminal`、执行 `sha256sum -c results.sha256`，再执行 `python3 -B reduce.py | cmp - paired-summary.json`。

272 第一候选窗也完成 192 次写后内容验证和后端退出。按实际计时组复算，元戎 / Mooncake 背景写入 39.75 / 39.72 MiB/s，文件写首波 p95 为 45.28 / 105.68 ms、复用为 42.08 / 79.98 ms。整窗元戎 WAL 同步从基线第一窗的 446 次降至首个候选窗的 351 次，累计同步等待从 3,134.13 降至 1,879.70 ms。计数覆盖整个测量区间，包括每 8 对后的清理。四窗归约完成前，这两窗只作为进度。

272 四窗终态 `verify=0`。768 次写后字节校验通过，八组实测后台写入 39.43–40.63 MiB/s，匹配判定 `PASS`。元戎首波 p95 从 74.22 降至 46.54 ms，复用从 68.47 降至 43.43 ms。同期 Mooncake p95 分别从 91.75 到 100.51 ms、从 97.17 到 89.82 ms。候选减基线元戎的 p95 差值区间首波为 [−45.70, −12.96] ms、复用为 [−34.04, −4.50] ms。复用 p99 为 129.92 / 128.10 ms，区间跨零。四窗元戎 WAL 同步次数为 446、351、336、439。总计 885 / 687 次，包含窗内清理。结果与暴露清单 SHA-256 分别为 `dcc88fae2907ce22dfcc6db4d78b9bf2be3c1fd064e79bc768b859e32d0e566f`、`f6e2a6b904784f0275fb3c6ce79ec7dc013f566e811030a6505bbbc0d92beaec`。压力文件已回收，273 已启动第一窗。[匹配压力下的文件写图表](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-inventory-pressure)

273 第 1 窗完成 2,592 次校验，两个存储后端及 PostgreSQL 已退出。第 2 窗启动前在动态端口区间内遇到本地绑定冲突，终态 `window_2=1`，未创建该窗的后端。原日志、脚本和退出收据留在 `attempt-port-conflict273`。保留第 1 窗，剩余五窗改用五组互不重叠、位于动态范围之外的本机端口，预检完成后由 `matrix/resume.sh` 从第 2 窗继续。续跑输入清单 SHA-256 为 `885dee5f2aacc1182617cde44dfc82c1e6138527278f85a1d6fdf99cf1e13282`，第 1 窗清单 SHA-256 为 `8b640fc99dcaaaf152957332dbe2b184465e03303ffa58f62597c09c6e28abb8`。

273 续跑的双实例窗已通过，前两窗共 5,184 次校验并完成后端退出核对。第 3 窗开始四实例采样。扩容曲线使用六窗全部通过后的配对归约。

273 的 `matrix/resource-observation` 从第 4 窗中途开始，以一秒间隔读取反向 4／2／1 三窗的目录、服务、Mooncake 和客户端 cgroup CPU 用量、限流及 `sda` 活跃时间。观测只读，独立于正式归约。最终按各窗实际测量时间和计数器有效区间核对覆盖率，第 4 窗预期仅部分覆盖。这组统计包含测量窗内的客户端准备、校验及清理，用于解释固定 CPU 预算下的吞吐。正式性能不从这些资源计数推算。输入清单 SHA-256 为 `d2d5a48e9a9f347454fd94e76e439bad3a122c36db408c22ed94fd710af52c14`。六窗结束后可在该目录核对 `sha256sum -c results.sha256`，再执行 `python3 -B reduce.py | cmp - summary.json`。

第 3、4 窗均通过后，四实例 C8 复用 Put 每侧 192 次，吞吐中位数为 2,361.24 / 1,705.35 MiB/s，p95 为 15.20 / 22.10 ms。C1 复用每侧 24 次，p95 为 18.95 / 9.45 ms。元戎最慢两次位于第 3 窗第 2、4 个零基试次，分别为 109.95 / 8.61 ms 和 18.95 / 9.45 ms，经两个不同客户端端点发起。第 4 窗元戎 C1 复用最大 9.76 ms。资源观测晚于这批 Put，不能归因该长尾。它覆盖第 4 窗约 61% 的测量时间，覆盖段内目录 2 核额度平均用 0.27 核，约 7.6% 的额度周期有节流，整盘利用率约 3.2%。保留全部请求，由 274 独立诊断每次准入和发布。

第 5 窗退出后，前五窗累计 12,960 次校验。双实例两窗 C8 复用 4 MiB Put 共 192 个样本/侧，中位吞吐为元戎 2,218.42、Mooncake 1,520.33 MiB/s，p95 为 15.15 / 25.38 ms。双实例 C1 复用 p95 仍为 11.03 / 9.40 ms。第 5 窗的目录计数完整覆盖，2 核额度平均使用 0.18 核，约 2.8% 的额度周期有节流。该统计覆盖整窗，不能与第 4 窗的部分时段直接比较。

273 六窗终态 `reduce=0`，资源归约终态 `verify=0`。15,552 次校验通过。检查主、观测及第 1 窗保留清单后，从样本分别复算，结果逐字节一致。主结果与资源清单 SHA-256 为 `f7e01154806568e67c5c29a44eb5815896d23779ab7c7e2f6f2633f47b42ddbe` 和 `1b281d5f257b73b54754375789fd00f2c8ea606cc32d0ee5f12c2d91049ead1a`。并发 8 复用 4 MiB Put 的元戎吞吐随 1／2／4 实例为 2,193.95／2,218.42／2,361.24 MiB/s，Mooncake 为 1,562.19／1,520.33／1,705.35 MiB/s。单并发复用的 p95 依次为 9.28 / 8.86、11.03 / 9.40、18.95 / 9.45 ms，差值区间分别为 [+0.15, +0.77]、[−1.45, +2.24]、[+3.94, +100.99] ms。每档每侧 24 次单并发复用样本。[六窗时延、吞吐与资源采样](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-scale-inventory)

274 在 `/home/worktrees/kas-c1-xfs-inventory274` 排队。对 `4e76a6e` 的六文件外部编译覆盖已生成并校验，产品工作树未修改。沿用 233 的四实例、4 MiB 单并发 Put、48 对和每次写后读回。按同一请求及 PostgreSQL 连接 PID 核对目录准入、发布、解锁和 WAL 同步子阶段，同时记录 SDK 缓冲与发布、Mooncake 的锁、查找和数据写入。输入及覆盖清单 SHA-256 为 `e51908bf450f1c72d81fc5b54e58445c1f684154edd1e85a3eef3e429caf6baf`、`b1d2cf7e48f577904d9048b68c8450c944f6951caa549dcc62114a00eae80ee8`。在 273 退出且结果清单核对通过后启动。诊断通过后，在运行目录执行 `sha256sum -c results.sha256` 和 `python3 -B reduce.py | cmp - summary.json`，再从工作台调用以下渲染入口。

274 终态 `verify=0`，192 次写后读回正确，匹配到 236 次 WAL 同步，归约逐字节一致。结果清单 SHA-256 为 `9af4bfc1749b7dd6b2f153059c873d2974f5e2b40444bb72377161a5d68ab0c5`。诊断窗首波 p95 为元戎 37.52 ms、Mooncake 15.56 ms，复用为 12.23 / 10.46 ms。最慢元戎首波 71.91 ms，准入与发布分别 34.44 / 34.93 ms，其中 WAL 同步 29.30 / 32.35 ms、XFS 文件回写等待 29.28 / 32.33 ms、SDK 发布区间并集 1.82 ms。另一个 39.08 ms 首波的准入、发布 WAL 同步为 10.80 和 17.59 ms，均匹配到同线程 XFS 等待。此诊断未复现 273 的 109.95 ms 个例。[同请求分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-inventory-c1-wal)

另从 274 原始关联记录复算分位数敏感性。逐请求扣除整个 SDK 发布区间后，元戎首波／复用 p95 为 36.73／10.91 ms，仍高于同期 Mooncake 15.56／10.46 ms。若理想化扣除准入和发布中的全部非 WAL SQL 墙钟与整个解锁阶段，首波／复用 p95 为 12.36／7.15 ms。上述扣减假定其余阶段保持原时序，仅用于估算改善上界。决定首波 p95 的零基试次 40 耗时 37.52 ms，准入执行器跨度 25.19 ms，准入与发布的 WAL 同步合计 4.70 ms，共享缓冲准备 30.29 ms。执行器和共享缓冲准备有重叠，执行器跨度含等待。

278 在 `/home/worktrees/kas-cache-put-admission-order278/bench` 用同一 `4e76a6e` 外部覆盖 ELF 做四窗。唯一切换是 4 MiB 单分片 Put 的同一 SDK 准备函数在目录准入期间启动，或在同步提交确认后启动。两侧每窗各四实例，保持同步提交、校验、无压缩和相同请求种子。每窗 192 次写后字节校验，计划 768 次，按同窗 Mooncake 和基线对照。构建收据必须记录覆盖，再由归约核对四窗 ELF 相同。产品 worktree 保持同一源码。预检清单 SHA-256 为 `b0d00b20102a873d1128fb71e778c389e41cd67eb28a7c8d40646c733184d921`。

278 前两窗 384 次写后读回成功，ELF SHA-256 均为 `3f64ac842a76aeef93e50b7d5db86c6e1fbfd032ab41dbbce19b45a207da435a`。准入期间准备的元戎／Mooncake 首波 p95 为 15.85／15.08 ms，复用为 10.51／9.60 ms。提交后准备的首波为 20.57／15.19 ms，复用为 14.61／9.72 ms。两窗各有 261 次目录 WAL 同步。独立 `behavior-check` 在四窗结束后执行新旧两种时序的五轮 race 回归，涵盖正常读回、未知提交结果及不确定的载荷或清单写入。输入清单 SHA-256 为 `6c0954c888df27fbcfca23e3893469c74c2d078d958584812a1224f91b476e4b`。

278 四窗及五轮两种时序的 race 回归终态均为 `verify=0`。768 次读回通过，四窗 ELF 相同。准入期间准备的元戎／Mooncake 首波及复用 p95 为 15.70／15.25 ms、10.27／10.19 ms。提交确认后准备为 20.71／15.40 ms、14.60／10.08 ms。以元戎自身配对，延后准备的 p95 增幅区间为首波 [+1.09, +5.72] ms、复用 [+1.83, +4.97] ms。现有重叠方式相对同期 Mooncake 的差值区间为首波 [+0.08, +4.35] ms、复用 [−0.75, +2.59] ms。四窗 WAL 同步次数为 261、261、261、260。保留目录准入与当前缓冲准备的重叠。结果及行为回归清单 SHA-256 为 `2eeffcdbb5e5b2cb888174216975d2dd3cbbe198e3dd9f4e7091597b80d87913`、`dd6311c29453c38f8fca726087d6ba6530e969bbf07f5cc03935aa1721b184d8`。[四窗对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-put-admission-order)

279 在 `/home/worktrees/kas-cache-put-cpu-placement279/bench` 使用 `4e76a6e` 正常构建的公开 API 验证器。仍测四实例、4 MiB 单并发、首波和复用，计划每窗 192 次内容校验。元戎两种设置均用 8 个不同物理核上的逻辑 CPU，目录及服务配额分别为 2、6 核。基线共享同一组 CPU，候选将当前的 2／6 个 CPU 按 cgroup 分开。Mooncake 和客户端资源一致。每窗校验实际 `cpuset.cpus.effective` 和进程亲和性收据，四窗顺序共享、分配、分配、共享。输入清单 SHA-256 为 `5fb680fedda6aeb1f421eed068688792630a4b9fc6b48610eca5d24d41ca391b`。四窗共 768 次写后全量字节校验，`verify=0`。所有窗 ELF 为 `285427b8815597c3ccec7ef1a1b420385b3505675319c2ca5678fed760ff464d`。`results.sha256` 自身 SHA-256 为 `1fd266805902d1623af8b87b5761ab75807e6cd39c597883f3466fde598aa34f`。独立重算结果逐字节一致。

| 4 MiB C1 Put | 共享 CPU p50／p95 · 元戎／Mooncake（ms） | 分开绑核 p50／p95 · 元戎／Mooncake（ms） | 分开减共享的元戎 p95 差值 95% 区间（ms） |
| --- | --- | --- | --- |
| 首波 | 12.12／15.96 · 14.48／15.33 | 12.00／16.70 · 14.57／15.36 | [−0.82, +4.07] |
| 复用 | 8.86／10.03 · 8.67／10.47 | 8.98／10.95 · 8.66／9.73 | [−0.47, +1.42] |

四窗目录 WAL 同步为 262、261、262、262 次。清退后读取保留的独立 cgroup，目录限流期数依次为 38/568、0/612、0/603、43/569，覆盖 cgroup 整个生命周期。原附加探针因内核未暴露该 cgroup 的 `cpu.pressure` 退出。恢复版只读取配额、亲和性与 `cpu.stat`，结果清单 SHA-256 为 `d772bc6925dd048929db98951c8d56e60d811fc0ede8fcf9ceae0a3c8d4f26f1`。两种方案的元戎 p95 差值区间均包含零，分开绑核的首波比同窗 Mooncake 高 [+0.11, +4.57] ms。保留现有 CPU 配置。

Guest 同盘归因预检。构建 265 的消费端源码 `e9ae55e` 中，`sealCacheToDiff` 将 rootfs 差分落到 `DefaultCacheDir`，`ExportToDiffWithMetadata` 调用 `copy_file_range`，跨文件系统失败会退回普通复制。用天梯 `/home` XFS 和私有临时目录下的 `/dev/shm` tmpfs 探测 1 MiB，逐字节核对。XFS 到 XFS 观察到共享 extent，跨文件系统双向均返回 `EXDEV`，tmpfs 内部虽通过字节校验，但 `FICLONE` 返回 `ENOTSUP`。因此单边移动 rootfs 暂存目录会同时改变复制路径，无法用来单独归因同盘争用。这轮没有改变 Guest 挂载或跑端到端。

281 在天梯 `/home/worktrees/kas-c1-tail-reduction281` 复算 267、273、278、279 中精确 `4e76a6e`、四实例、4 MiB C1、现有方式的 8 个窗口。逐窗核对结果清单和原始样本哈希，按相同试次、偏移和实例编号配对，每个阶段 312 对。所有 Mooncake 先跑的试次只选 `yr1/yr3`，所有元戎先跑的只选 `yr2/yr4`，两侧实例编号一致。原验证器按试次奇偶切换顺序，同时四实例 C1 由试次对四取模选择实例，导致两项变量完全绑定。已有汇总仍是实测数据，不能用于归因顺序或个别实例。

八窗探索性合并的首波 p95 为 16.92/21.31 ms，逐一去掉单窗后的元戎减 Mooncake p95 差值为 −5.17 至 +1.68 ms。复用为 11.20/10.21 ms，去单窗差值为 +0.02 至 +1.57 ms，元戎更慢的实际配对为 157/312。按原顺序切组的复用差值为 −0.14 和 +2.20 ms，两组命中不同实例。这些范围是对窗口敏感性的描述，非置信区间。归约和实例核查清单 SHA-256 分别为 `ac403dc64e7527ad92e70dcad0ae3f47e796b1d2e77131649b0fdcf331e17bf5`、`1262c7985f7e4847448c88d44a787fe3b9b80bb3c21610f93607e15845189670`。

282 在 `/home/worktrees/kas-cache-put-endpoint-order282/bench` 以相同源码、Go 压测二进制、载荷和持久化配置做原顺序／平衡顺序／平衡顺序／原顺序。只改 Python 控制器的两侧执行顺序，实例仍按原规则选择，每连续八个试次让每个实例各先跑一次，两个阶段共享同一顺序。每窗每侧每阶段 48 次写后读回，共 768 次。第一轮启动前缺少已用工具目录的引用，修复后重新预检，首轮收据保存在 `attempt-1`。旧顺序第一窗完成后，第二窗的测试控制器因隔离路径错误在采样前退出，保留 `attempt-2`，目录和 SDK 已清退。恢复时保留第一窗，从第二窗继续，运行脚本清单 SHA-256 为 `3fab84c0407530ed600898cff087a70b08b7acd1ce5002148a454dcb76fe6061`。独立归约从原始操作时间戳、实例和字节校验结果逐项核对。

验证分支 `codex/yuanrong-kas-validation` 的 `d3c27b5` 处理了通用入口。实例轮换周期取 `instances / gcd(instances, concurrency)`，偶数周期每轮翻转先跑后端，奇数周期保持逐试次交替。天梯遍历 1、2、4 实例与 1–256 并发的 768 种排程组合，完整轮换内每个实例对应的先跑顺序次数相同，4 实例 C1 的 48 个顺序与本次对照相同。复现入口只改验证分支的 Python 控制器。

282 四窗完成 768 次写后字节核对，控制器和独立归约均为 `verify=0`。每个平衡窗两个阶段各自确认每个实例的两种顺序都是 6 对。校验器 ELF 和载荷在四窗一致。主结果与独立配对清单 SHA-256 分别为 `f3fc4eb8fc0e61cf36420e025781a98fddb09f151ad610133bf4e1e8d20c12da` 和 `900b92d6ba92522f47756e1dfe506e3707eff2ae7aab8e0e124f67b500b9402b`，独立重算逐字节一致。

| 4 MiB C1 Put | 旧顺序 p95 · 元戎／Mooncake（ms） | 平衡顺序 p95 · 元戎／Mooncake（ms） | 平衡顺序配对 p95 差值 95% 区间（ms） |
| --- | --- | --- | --- |
| 首波 | 16.63／15.57 | 16.10／15.47 | [−0.22, +2.80] |
| 复用 | 10.55／10.14 | 11.33／9.76 | [+0.12, +2.68] |

平衡顺序中首波 p50 11.64/14.58 ms，复用 p50 8.75/8.56 ms。平衡顺序按窗口、实例及先跑方配对子抽样，复用两类顺序的 p95 为 11.33/9.28 与 10.57/9.96 ms。复用尾延迟差距在修正后仍可观察到。后端执行顺序分组是描述性结果，单凭这轮不能解释时延来源。

283 在 `/home/worktrees/kas-c1-balanced-trace283` 对同一产品源码使用 `d3c27b5` 的平衡顺序入口复跑 48 对带跨度的 4 MiB C1 双阶段。按同一 API 请求匹配目录准入、发布、共享缓冲准备和 WAL 刷盘，另计算与缓冲准备重叠后的可见 WAL 等待上界。输入和 overlay 清单 SHA-256 分别为 `4798ae4e8ad3017c4a02bd32a46aec3ca01b83cf65d643f61c1cf3bf2ba6dc9b`、`31267329dcf71dc43ad6c2fecda5bc1fe3ebb232ab05b670ffaeca4abd875065`。

283 终态 `verify=0`，192 次完整读回和每实例每顺序 6 对核对通过，匹配 237 个 PostgreSQL WAL fdatasync 事件，时间对齐不确定度 1.216 μs。结果清单 SHA-256 为 `73fd704db7e6bdec6a4a1f8d91a415a403c118b595d4ea518ea50bc82353133a`，独立重算逐字节一致。带插桩首波 p95 为元戎/Mooncake 19.91/15.63 ms，复用 12.67/11.13 ms，正式对照仍取 282。元戎复用 p95 对应第 40 对 `yr1`，Mooncake 先跑。同一元戎请求中目录准入 4.52 ms，其中 fdatasync 2.34 ms，目录发布 6.59 ms，其中 fdatasync 4.38 ms，SDK 发布墙钟并集 1.12 ms。首波 p95 试次是 `yr3` 且元戎先跑，准入 fdatasync 为 8.03 ms，发布为 2.78 ms，SDK 发布 1.18 ms。两个 p95 试次均有两次目录持久化等待。

将准入缩减限定在与共享缓冲准备重叠后仍暴露的时间，再扣除同步发布段内测到的 WAL 等待，只做样本内的理想上界估算。首波及复用的剩余元戎 p95 为 11.62、8.25 ms。这既未关闭同步提交，也不代表可实现的性能收益。两套顺序平衡结果都指向目录刷盘的可见成本，设备队列的根因仍须结合实际 I/O 采样。

283 细分计时中，复用 p95 对应试次的准入和发布分别匹配 2.326、4.364 ms 的 XFS 数据回写等待，fdatasync 为 2.339、4.378 ms，发布显式块设备 flush 为 0.004 ms。首波 p95 试次对应的两段数据回写等待为 8.011、2.767 ms。这里只定位到 XFS 文件数据等待，无法凭这些区间区分内核块队列等待与物理设备服务时间。

复用 283 的封存数据做阶段归零估算。先复算原归约并逐字节核对，再以同一请求扣除已确认的时间区间，发布和缓冲准备的重叠只算一次。配对重采样保持四个端点与两种先后顺序的原有样本数。首波 48 次共享缓冲准备全部被准入覆盖，复用只有 7 次露出准入区间，露出时间 p95 为 0.382 ms。首波元戎实测 p95 为 19.914 ms，同窗 Mooncake 为 15.633 ms。假设 SDK 准备与发布用时降至零，元戎首波 p95 仍为 18.435 ms，配对差 95% 区间 [1.071, 5.088] ms。仅令发布 WAL 等待归零时为 16.755 ms，差值区间 [0.154, 3.973] ms。两次目录 WAL 可见等待均归零的估算 p95 为首波 11.621 ms、复用 8.253 ms。估算固定其余阶段，并保留原运行的持久性配置。结果在天梯独立运行两次，输出逐字节相同，SHA-256 为 `8965683c337205b3e50924c5417b5216932464405397e54f13240b824dee5b79`。

```bash
ssh tiantiyun-80c128g 'cd /home/worktrees/kas-c1-balanced-trace283 && sha256sum --quiet -c results.sha256 && python3 -B - .' \
  < rfc/2026-11-29-kasandbox-yuanrong-split/c1-critical-path.py
```

284 在 `/home/worktrees/kas-cache-balanced-scale284/matrix` 以验证器 `d3c27b5` 跑六窗 `1,2,4,4,2,1`。每窗 16 对，保证完整的端点和先后顺序轮换。6 个场景、并发 1/8、首波和复用，两侧总计计划 20,736 条。保持原持久化、同节点 IPC、无载荷校验和压缩、每侧 8 CPU、24 GiB、12 GiB 缓存、连接及随机载荷不变。首窗 3,456 条均通过，独立归约核对了时间窗、请求编号、输入偏移、实际实例和顺序。首窗 ELF `285427b8815597c3ccec7ef1a1b420385b3505675319c2ca5678fed760ff464d`。主输入、资源采样清单 SHA-256 分别为 `492be51196066714277b56fc0aee9ad835099c6349d66d407833e649203fd0d7`、`b34f6c034ec8c7b6ff0ff302fa2000580b0663ffe99c72ac8417af9d22e174ff`。

284 六窗结束，`reduce=0`，资源采样 `verify=0`。20,736 次全部校验成功。主结果及资源清单 SHA-256 为 `7e091ab1ce1abe290e933bd8e2da90f21d138618cc13c309b36c197cdc03a2a2`、`a22507596789896f52cd3b4b71144e5f4376d1737dae8bdc72da3c4406c6a50c`。两套归约逐字节重算一致。并发 8 复用 4 MiB Put 的元戎/Mooncake 吞吐 p50，1、2、4 实例分别为 2076.11/1539.50、2090.68/1594.96、2294.38/1723.03 MiB/s。四实例的复用 4 MiB 范围读 p95 为 6.24/29.71 ms，16 MiB 文件写 p95 为 31.85/95.67 ms。四实例 4 MiB C1 首波 p95 为 16.15/15.45 ms，区间 [−5.65, +1.57] ms，复用为 10.29/9.29 ms，差值区间 [+0.27, +3.75] ms。两实例并发 8 Put 和部分单并发结果保留异常尾样本。ECharts 使用 `cache-scale-balanced` 渲染，两侧配置与校验和旧窗口分别保留。[完整 1、2、4 实例对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-scale-balanced)

284 按实际样本再次核对 4 MiB Put、4 MiB 范围读、16 MiB 文件写的 576 个并发 8 复用波次，覆盖两侧、六窗、各 16 对。1、2、4 实例每波每个端点分别收到 8、4、2 个请求。4 实例相对 1 实例，元戎／Mooncake 的吞吐 p50 变化依次为 Put +10.5%／+11.9%、范围读 −6.1%／+31.9%、文件写 +1.6%／+53.3%。每侧总 CPU、容量和并发固定，元戎目录和 Mooncake Master 仍各单实例。分流结果以原始客户端目标端点为准，整窗资源采样覆盖多个场景。[逐波分流与吞吐](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-scale-dispatch)

284 的复用并发 8、4 MiB 范围读进一步按每波最后完成的请求拆分。每档每侧有 32 波，波次计时逐项等于最早请求开始到最后请求完成的跨度。元戎 1／2／4 实例的波次 p50 为 5.94／6.90／6.33 ms，最后请求的打开阶段 p50 为 2.54／1.17／3.50 ms，读取阶段 p50 为 2.88／4.47／2.72 ms。打开阶段覆盖目录租约、generation 解析与 manifest 访问，分段各自取分位数。四实例优先验证打开路径，两实例的额外读取时间仍待细分。

候选 `31f7dfc1002db3506fd128d4c2d3f853bc564d62` 只修改 4 个既有文件。范围读打开时把共享目录锁与 generation 解析发到同一个 pgx 批次，分别执行两条 SQL，仅在已有预准备并使用 Read Committed 的路径启用。新增回归让读取先等独占锁，独占会话在放锁前摘除对象，读结果应为缺失且释放租约。天梯工作树 `/home/worktrees/kas-range-open-batch291.GSwyKC` 已核对候选提交与存储树，回归进程排在 Guest 和 SDK 探针之后，依次执行官方单测、真实 PostgreSQL race、目标用例五轮和启用原生 SDK 的联合 race。输入清单 SHA-256 为 `e6beb4814b1a1cabbfb1b1c49568dc946cdaab55f85c382743bf365da17b322b`。吞吐是否改善需另测。[候选分支](https://gitcode.com/yche-huawei/KASandbox/tree/codex/yuanrong-pr300-range-open-batch) [PostgreSQL Read Committed](https://www.postgresql.org/docs/16/transaction-iso.html#XACT-READ-COMMITTED)

292 在 `/home/worktrees/kas-range-open-batch292/bench` 等待 291 正确性验证和清理成功后启动。使用 284 验证器 `d3c27b5` 按 `4e76a6e → 31f7dfc → 31f7dfc → 4e76a6e` 测四窗，每窗两侧各 4 个数据实例、24 对，保持每侧 8 CPU、24 GiB 服务内存、12 GiB 载荷容量和同步目录配置。测 4 KiB 和 4 MiB 范围读，保留 4 MiB Put 作为对照；并发 1／8，首波和复用均覆盖。计划校验 10,368 条并逐窗核对对端顺序、端点、输入偏移和二进制绑定。范围读取每波最后完成的请求拆分分发、打开、读取和关闭。归约已用 284 两个封存的四实例窗口验证分段边界和零差配对。运行输入清单 SHA-256 为 `5f48dfef3153d644ee711484506b7fed7372605cf469bd231a81af2cbe40e319`。

291 首次官方单测编译报错，测试变量遮蔽了 `session` 类型。修正提交 `24844c5` 已推送，产品运行路径与 `31f7dfc` 相同。独立重跑目录 `/home/worktrees/kas-range-open-batch291-retry.pPhGuX/verify` 终态为 `verify=0 cleanup=0`，官方单测、真实 PostgreSQL race、目标用例五轮和启用 SDK 的联合 race 通过。292 的第二窗因本机端口被占用，在启动后端前退出。保留原试次后，在 `/home/worktrees/kas-range-open-batch292-retry/bench` 用临时端口范围外的端口从第一窗重跑。输入清单 SHA-256 为 `c10160b3fd446e9edee2072d346d6b2c00e15c2f6a0240e673a005167a87c169`。

292 重跑的前两窗各通过 2,592 条校验。4 MiB C8 复用范围读首个基线窗 p95 为元戎／Mooncake 6.266／30.025 ms，首个候选窗为 6.231／32.691 ms。元戎每波最后完成请求的打开阶段 p50 为 3.565→3.401 ms。单窗数据仅供诊断，采用建议以四窗结果为准。四窗完成并校验后，`cache-range-open-batch` 渲染同窗两后端的 p50、p95、p99、吞吐与范围读分段。天梯自动预览输入清单 SHA-256 为 `ae96bfadcd04aaa8dfb724a461cce7e87bf3000d31fe1c2226ba8e8f2584db58`。

294 在 `/home/worktrees/kas-sdk-mcreate-parallel294` 等待 292 退出及自有 cgroup 清空。289 比较的是串行申请，因此用两个完整 4 MiB 分片，比较已有并行路径的两次同时 Create 与一次 MCreate。并行 Create 使用预先启动的线程，轮换两个实验臂的试次顺序。48 对预计验证 192 个发布后读回、每块 worker 共享 memfd 以及两个取消分片的不可见。仅计缓冲申请，后续发布仍逐块完成。输入清单 SHA-256 为 `164796e0945beef23ff1688bad3c786d2a17cd114e711ede2f78585dd979839a`。

294 终态 `verify=0`。两次并发 Create／MCreate 的 p50 为 0.4952／0.2811 ms，p95 为 0.5915／0.3598 ms。48 对的配对中位差为 −0.2096 ms，按试次先后顺序分层重采样区间 [−0.2203, −0.1939] ms。192 次 4 MiB 分片发布后读回与两个取消分片的不可见检查通过，并核对实际 worker 共享映射。结果清单 SHA-256 为 `ae69e3e66d8fff638452e0a7fcfa8e25ac38ccb188b311254e5b5f69b12d8366`。该收益只覆盖 SDK 缓冲申请，端到端文件写需要结合目录准入重叠判断。

292 端口修正后的前三窗各通过 2,592 条。第四窗有两个 Mooncake 并发 Put 客户端收到 SIGSEGV，涉及 16 个未通过的样本；后端和 PostgreSQL 完成回收。失败样本保留在 `bench/failed-window-4`。独立补跑第四窗前锁定前三窗清单，并使用同一基线提交、资源、载荷和执行顺序。更换第四窗的自有资源标识与端口；运行清单 SHA-256 更新为 `5c2da2af6eb90f1c421d0c97c375b03e7080701c7e4815331fb413c8d2b3ab97`。

292 补跑后四窗归约与预览均为 `verify=0`，10,368 条内容校验通过，独立复算逐字节相同。4 MiB C8 复用范围读元戎 p95 为 6.428→6.224 ms，同窗 Mooncake 为 30.227→33.312 ms。元戎每波最后请求的打开 p50 为 3.568→3.324 ms，读取为 2.697→2.734 ms。4 KiB C8 复用的元戎 p95 为 1.951→1.738 ms。两项扣除同期 Mooncake 变化的区间均跨零，保留独立候选。C1 复用 4 MiB Put 候选 p95 为元戎／Mooncake 11.071／9.651 ms，单并发写尾尚未通过验收。结果清单 SHA-256 为 `9a69395225e8357ada7198ab5d93115e22a3db556489e0c46b67316716110538`，预览文件 SHA-256 为 `1c5803fcabbca868f9456307203919933fcd29317f502c0faa9d76100d220e20`。[四窗与分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-range-open-batch)

284 正式缓存与 288 Guest 使用 Mooncake `719735896c86b56fabec6cf3e825fb2ea640597a` 的同一 Master 构建。构建来源收据的 Git tree 为 `ea3f528e1bc393f6dbc9f75660c175c001f8f0fe`，Master 的 ELF SHA-256 为 `236559804513a299a5d489afb67b79c1433a3985bc92cfc98117b3581b53a2e8`。核对两轮 launcher 和 288 自有 cgroup 中实际 Master 的命令行，均未传 `config_path`、`enable_ha`、`enable_oplog`、`enable_snapshot` 或 `enable_snapshot_restore`，沿用禁用默认值，并显式关闭磁盘 offload 和驱逐。元戎的 `NONE_L2_CACHE` 只描述载荷存储，目录准入和发布仍分别等 PostgreSQL 同步提交。两轮可用于比较实际部署模式和相同工作负载下的性能，目录持久性口径存在差异。[Mooncake 默认配置](https://github.com/kvcache-ai/Mooncake/blob/719735896c86b56fabec6cf3e825fb2ea640597a/mooncake-store/src/master.cpp#L304-L369)

同一 Mooncake 提交的 `PutEnd` 先让对象可读，再在启用 OpLog 时提交到写入队列并返回；该分支不等待 durable prefix。开启 HA OpLog 或周期快照因此不能直接等同于元戎的逐操作同步目录提交。现有对照不通过更改这些模式来追求相同分数。[PutEnd 发布顺序](https://github.com/kvcache-ai/Mooncake/blob/719735896c86b56fabec6cf3e825fb2ea640597a/mooncake-store/src/master_service.cpp#L4646-L4660) [OpLog 入队实现](https://github.com/kvcache-ai/Mooncake/blob/719735896c86b56fabec6cf3e825fb2ea640597a/mooncake-store/src/master_service.cpp#L13145-L13178)

311 在天梯实际检查已封存的正式 Mooncake Master。其 CMake 配置为 `STORE_USE_ETCD=OFF`，对独立 etcd 启用 HA 时返回 `UNAVAILABLE_IN_CURRENT_MODE`，因此不能只改启动参数开启 OpLog。用同一源码 `7197358` 在独立 worktree 构建 `STORE_USE_ETCD=ON` 的 Master，沿用已验证的客户端和 pool。编译结束后补齐独立构建的共享库搜索路径并核对实际链接。正式产物不变。

一个本机 etcd 和一个 Mooncake pool。8 次 4 MiB 写后逐字节读回通过，其中 4 次暂停该实验自己的 etcd 进程 500 ms。每次都在暂停确认后发 Put。Put 确认早于 etcd 恢复至少 493.21 ms，独立客户端完整读回早于恢复至少 484.10 ms。恢复后，etcd 的 `durable_prefix` 及包含当前对象键的批记录才出现新 revision。所有临时服务已退出。这组数据实证了确认与持久化的顺序，延迟表仍沿用正式配置。

天梯 `/home/worktrees/kas-mooncake-oplog311` 的 `build-terminal` 及 `ha-run/terminal` 都为 `verify=0`。构建与运行清单 SHA-256 为 `54b1e8735d7a227a25aad9e24dde6ffa63a3b73d0ca22d57ebb4307f9f789fd1` 和 `d946a57da49a69644715c5cd276e8671ee940ee24e7daa70197ae5cfd8cbd6c1`。对 `ha-build.sha256` 及 `ha-run/results.sha256` 分别在对应工作目录执行 `sha256sum -c` 可核对，前次失败收据保留。[Mooncake OpLog 运行验证](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-mooncake-oplog-ack)

312 在天梯用 Helm 3.22.0 渲染 PR `b2dda45` 的 orchestrator 与 template-manager 模板。Mooncake 在 PR 和社区基线 `2f77ac2` 的渲染结果逐字节一致。元戎 Kubernetes 组合核对两套 DaemonSet 的 tag 镜像、ConfigMap/Secret 引用、节点 IP 与同路径 IPC hostPath。缺少 ConfigMap 或配置 IPC 根目录时拒绝渲染，切到 Nomad 时这两个元戎模板不输出 Kubernetes 资源。

集群当前无 `e2b` namespace。把两份渲染后的 DaemonSet 的 namespace 改为已有的 `kas-yr-validation` 后，真实 API server 的服务端 dry-run 通过，并确认没有创建 DaemonSet。收据在天梯 `/home/worktrees/kas-helm-render312.jTDNEw`，`render=0`、`api_dry_run=0`，清单 SHA-256 为 `ee81c38056f228d6926bfe95b110c4fdf835809704fedc8a4c316cc7eca27432`。这轮覆盖模板与 API 校验。运行态仍有 DiskPressure，旧验证 Deployment 为 0/1。kubelet 报告 imagefs 与 nodefs 均落在 `/home`，按 15% imagefs 硬阈值计算还差约 39.4 GiB，压力恢复窗口为 5 分钟。新的 Pod 就绪与 Pod 内共享内存读写仍待验证。

285 在 `/home/worktrees/kas-c1-wal-device285` 排在 284 收据完成后启动，持久性和 283 的平衡顺序一致。使用 WAL 文件的 inode 和前后均稳定的物理 extent，将自有 WAL fdatasync 对到 `sda` 的请求入队、派发和完成，排除合并或重叠产生的歧义并报告匹配覆盖率。该诊断用于判断延迟发生在 XFS 提交路径、块队列或设备服务。只采样，不切换磁盘调度器。输入清单 SHA-256 为 `828849bc615449859cbaf76601f08a1582706ebc5eeb3a53b0999901d31a4e2f`。

285 完成 192 次内容校验，匹配 192 个 API 目录阶段 WAL 同步及其物理请求，均有入队、派发和完成匹配。稳定 WAL extent 上识别 260 笔完成的写请求。按同一同步调用计算，块请求派发到完成的区间并集占比中位数 95.12%，入队到派发占 1.16%。最慢的首波准入同步为 8.580 ms，其中派发到完成 8.419 ms、宿主入队 0.036 ms。指标覆盖宿主可见的 `sda` 服务时间，不能拆分虚拟设备以下的耗时。结果清单 SHA-256 为 `04bfb2bd4f070c97342076a43c15086cec2197f142dcfa0e83fd9f929e59283e`，归约逐字节重算一致。

从 285 的封存跨度独立复算，192 次成功匹配的目录同步各对应恰好一笔块设备写入。模型只按比例缩短宿主可见设备的派发至完成区间，其他阶段固定，并扣除与共享缓冲准备重叠的部分。设备服务时间减少一半时，首波／复用的元戎 p95 为 16.46／10.15 ms，同窗 Mooncake 为 15.13／9.80 ms。缩短 75% 时估算为 14.03／9.14 ms，95% 配对差值区间仍跨零。两次独立复算逐字节相同，SHA-256 为 `27be46426e9ae54b8f568ae0eb3d2348471fea476fa5ae4da3382664253f4d10`。

```bash
ssh tiantiyun-80c128g 'cd /home/worktrees/kas-c1-wal-device285 && sha256sum --quiet -c results.sha256 && python3 -B - .'   < rfc/2026-11-29-kasandbox-yuanrong-split/c1-device-headroom.py
```

单独缩短设备服务时间的验收边界也可由同一份模型确定。将宿主可见服务区间全部归零后，首波／复用 p95 为 12.435／8.543 ms，配对差值 95% 区间为 [−4.328, +3.770] 和 [−4.008, +2.098] ms。模型对同一抽样索引逐步缩短设备耗时；每份样本的 p95 差值只会随缩短比例增加而降低。因此在这个诊断窗口的模型内，单独更换 WAL 介质至多改善点估计，达到不劣化仍需降低其他阶段的尾延迟或扩大正式同窗证据。[结果与设备归因](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-put-device-headroom-limit)

设备时间归零后，首波估算仍最慢的第 7 对中，元戎 21.01 ms、同窗 Mooncake 13.63 ms，元戎 SDK 缓冲准备 13.22 ms、目录准入 12.64 ms，两段重叠；准入 SQL 执行区间 6.71 ms。第 41 对 SDK 准备为 4.88 ms，目录准入 11.99 ms，其内执行区间 5.39 ms。296 在 `/home/worktrees/kas-c1-executor-detail296` 复用 285 的源码、运行配置和 48 对平衡顺序，额外区分索引冲突检查、索引插入、外键检查、堆页选取、关系扩展和 WAL 记录插入。探针按试次 PostgreSQL 实例和 SQL 时间边界归因，嵌套区间不能相加。预检已通过，输入清单 SHA-256 为 `365a83e27164f40ad9eba2975a0839562f4fd9522a456ca963f6c62811915c1f`。

296 已完成 192 次内容校验，终态 `verify=0`，索引插入的准入内 p95 为首波 0.581 ms、复用 0.493 ms。初版外键探针只覆盖 ExecutorRun，后续在 297 补齐 ExecutorFinish，并分别计量 ExecutorStart／Run／Finish／End。297 的 192 次读回和 192 次目录同步同设备匹配均通过。元戎首波／复用准入的 SQL 执行 p50 为 4.754／1.853 ms，其中外键检查区间 p50 为 2.708／0.749 ms；同次准入 fdatasync 区间 p50 为 2.810／2.417 ms。首波对应 API p95 的第 27 个零基试次中，外键检查 2.711 ms、准入 fdatasync 6.355 ms。报告用这组带探针数据解释分段，正式对照使用无插桩结果。296、297 结果清单 SHA-256 分别为 `d5e9c9f788fd3c9ddcec7d1882768ffa5e654db4835405a5d223fc2fa04d9888`、`ac754a2ef3b6d19d8fde31509a17670f1e737d01bc4e7cde3cb59997ccc69c19`；297 输入清单为 `519184e986b6a775b3b02bf206080e7eafaaf6691517bca675c9e5829fec9bd1`。298 隔离诊断在同一正式树 `4e76a6e` 上，以 PostgreSQL 16.15、单连接池和 48 对交替顺序实测连接预热。基线执行现有 statement plan 预热；候选额外执行准入和发布 SQL，随后回滚并在同一连接释放 advisory lock。两组都保持 fsync、full_page_writes、同步提交和 fdatasync。独立连接核验 192 次实际提交的对象指针、摘要及分片元数据，候选 48 次预热全部无残留行和锁。此次没有搬运缓存数据，实测范围是目录。

首笔目录写入 p50 / p95 从 7.069 / 8.246 降至 6.297 / 8.249 ms，连接启动加预热加首笔的合计从 23.853 / 26.466 升到 25.160 / 28.118 ms。48 对 bootstrap 给出的合计 p95 差值是 +1.652 ms，95% 区间 [−0.215, +5.228] ms。继续保留现有连接预热。天梯收据目录为 `/home/worktrees/kas-catalog-ri-warm298`，包含 probe.go、run.sh、catalog.log 和 evidence.sha256；`terminal` 为 `verify=0 cleanup=0`，逐项摘要均已核对。catalog.log SHA-256 为 `cfcd92f69308224c07baa9f73911bf7516d3446ce23e57e27df36a7788d1513d`。[连接预热对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-put-ri-prewarm)

#### 单分片 Put 的 SDK 和准入时延预算

299 从 283、285、297 三窗复算 576 次已经校验的写后读回，对每笔请求关联目录放行、SDK 缓冲准备、载荷提交、清单写入与目录发布。首波 144 笔元戎请求有 143 笔在放行前完成了 SDK 缓冲准备。清单与载荷在同一放行信号后并行提交，取两个结束时刻的最大值，再推算后续目录发布的最早时间。仅将清单 SDK 写入视为零成本，首波 p95 在三个窗口预计改善 0.22–0.81 ms。连同 SDK 载荷提交和准备都视为零成本后，首波 p95 仍为 18.46／18.61／17.88 ms，同窗 Mooncake 为 15.63／15.13／15.29 ms。

若将整个在线准入区间缩短一半，同时保留并行缓冲准备和后续流程，首波 p95 估算为 13.77／14.75／13.20 ms，复用为 10.92／12.01／11.05 ms；后两窗复用仍高于同窗 Mooncake 的 9.80／9.81 ms。模拟只重放时序，没有改变写入或提交语义。同步 WAL 只是在线准入的一部分；即使首波有空间，复用仍需继续检查独立的发布提交。

远端 `/home/worktrees/kas-c1-admission-headroom299` 终态为 `verify=0`，两次重放逐字节相同。结果清单 SHA-256 为 `898f1357e9a2efa1e379c2143460f0b2cefb9aaf4c90ade65e6f83a8af24194d`。在天梯按下列命令复算。[分段复算](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-put-publish-headroom)

```bash
ssh tiantiyun-80c128g 'cd /home/worktrees/kas-c1-admission-headroom299 && sha256sum --quiet -c evidence.sha256 && python3 -B - ../kas-c1-balanced-trace283 ../kas-c1-wal-device285 ../kas-c1-executor-finish297 | cmp - summary.json' < rfc/2026-11-29-kasandbox-yuanrong-split/c1-put-publish-headroom.py
```


286 把旧版双分片预填 `03750a2`、`56ee52b` 顺序移到完整候选 `909f1cc`，得到 `6e2c55b` 和存储树 `dfc25e21600ef0e1ef3de8bb547159769ec3d072`。差异仅 `upload.go` 与 `upload_test.go`，保留 32 分片初始登记和原有两个持久提交。双分片共享同一提交门，仍限制为两个完整分片和配置并行度。天梯候选收据在 `/home/worktrees/kas-cache-balanced-two-parts286/verify`，输入清单 SHA-256 `c658905e9e18a06339b66f35d664a24a78f18bb2e05f0b10b8bfab7fc73bc245`。官方单测、三类专项 race、15 项独立 PostgreSQL race，以及启用 SDK 和 PostgreSQL 的联合 race 均通过。收据为 `verify=0 cleanup=0`，结果清单 SHA-256 `6ca9200fdb7260954f02627e772254930d222e26e9f7ec37a038dfad7812cbf2`。候选推至 `yche/codex/yuanrong-pr300-balanced-two-parts`。

基准在 `/home/worktrees/kas-cache-balanced-two-parts286/bench` 开始。使用相同规则的四窗 `4e76a6e/6e2c55b/6e2c55b/4e76a6e`，每侧四实例、8 CPU、24 GiB、12 GiB，保留目录持久化。4 MiB C1 Put、16 MiB C8 文件写入、82 MiB C1 文件写入为三个独立场景，共规划 7,680 次写后校验。第一轮预检遇到已有端口占用，尚未启动服务。保留失败收据后换用空闲端口，预检覆盖实际 worker 和 pool 端口。运行清单 SHA-256 `43f5ab93c33937548d89c03360c7d789c64891b19eb33edbcd183cac4bf01c57`。性能结论仍待四窗配对。

286 首个基线窗口通过 1,920 次写后内容校验。独立复算逐样本核对观测到的端点与顺序，并与 267 的两个同产品候选窗口比对输入指纹、原生环境、关闭压缩及可选载荷校验、持久提交、目录连接及资源配置。新窗口复用 p95 元戎/Mooncake 为 4 MiB C1 9.59/9.74 ms、16 MiB C8 26.54/90.30 ms、82 MiB C1 28.41/95.15 ms。这是单个基线窗，双分片效果仍以四窗归约为准。 复算目录 `/home/worktrees/kas-cache-balanced-two-parts286/replay-observation`，结果清单 SHA-256 `cdc0a9cececf5de07c8f60c9f980c1379c8c1083ff386a3b44b676654b4f8b37`。

286 终态 `verify=0`，四窗 7,680 次写后读回全部通过。结果清单 SHA-256 `2b245e20f6c0026ba4b6ce7c89fea7d528218fa0e675b1a7eebc18761dc49e36`，独立复算逐字节一致。16 MiB 复用元戎 p50 22.36→21.02 ms，配对差值区间 [−1.99, −0.71] ms；p95 26.76→26.42 ms，区间 [−2.58, +1.38] ms。首波 p50 28.13→26.05 ms，区间 [−2.90, −1.40] ms。82 MiB 首波 p50 30.23→31.20 ms，区间 [+0.05, +1.88] ms，复用 p95 32.92→32.19 ms，区间跨零。4 MiB C1 复用 p95 为基线 10.45/9.66、候选 11.06/9.68 ms，两版相对差的区间跨零。继续保留独立候选。[四窗 ECharts 对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-balanced-two-parts)复算目录 `/home/worktrees/kas-cache-balanced-two-parts286/replay-observation`，结果清单 SHA-256 `cdc0a9cececf5de07c8f60c9f980c1379c8c1083ff386a3b44b676654b4f8b37`。

287 在 `/home/worktrees/kas-guest-balanced-two-parts-build287` 等 286 退出和结果校验后，使用相同 runtime、原生 SDK、编排器 overlay 构建 `6e2c55b`。基线沿用 265 的正式 `4e76a6e` 编排器，候选构建校验模块绑定、依赖归属、动态链接和源码工作区。候选构建输入清单 SHA-256 为 `c51661b5bdd213010a1d82522396fb76ca5c4967d79ce8974b1e8e9ebdcb9253`。 287 终态 `verify=0`。编排器 SHA-256 为 `ea9ea731786d574b871a0e0ae8f96ddc8d7bd554c831788a1a7edac6e87e2e02`，产物清单 SHA-256 为 `c3c09126a5858fc20520c136d8253d1dd3247f743702eb661414354bc7957591`。

288 在 `/home/worktrees/kyrmeta29/guest288-balanced-two-parts` 排在 287 构建后。保持真实 Guest、SDK 及固定 24 个制品，每侧 1 个数据实例，元戎为 1 worker + 1 Coordinator + PostgreSQL，Mooncake 为 1 pool + 1 Master。四对为一块，版本 ABBA、两侧交替先跑，共 40 对，计划核对 240 次内容读回、80 个快照、160 个缓存回收及两版实际 worker 与编排器的共享 memfd。前端以当前空闲配置发车，最终恢复其原配置及就绪状态。运行、复用工具和独立归约清单 SHA-256 分别为 `fe7ea319baf1bb72c2175d892a8cf0a537986556e9605a3639f7210ac18fc4c3`、`e276d215e5d9d490bf393e05b8cb989f1917d3762c5c74093ec69e26cc827c76`、`47db521779f06547cbd7b5074392da2b5c7619bb1989cde835e5d5a7b021d80b`。 288 已启动，双方完成 24 份制品核对。前两对及其字节读回已通过。基线和候选分别在第 1、2 对观测到 16 个匹配的共享 memfd 文件，双方每个见证均关联具体编排器 ELF，并至少包含一个 4 MiB 重叠区间。共享内存见证 SHA-256 为 `a92d350bf91a2c5dca8f36c3a1998307465065db99592551a9503246b72e0c67`，40 对正式性能仍在运行。

288 的独立前缀归约完成 18 对、108 次 4 MiB 字节校验和 36 次快照闭环。每版 9 对。双分片候选的元戎／同期 Mooncake 中位数为冷启动首读 5820.55／5859.34 ms、复用前端读回 1310.45／1348.71 ms、快照 API 1183.58／1465.65 ms、同步上传 40.93／78.72 ms。基线同期同步上传为 44.43／76.72 ms。前缀用于排查读写流程，p95 及是否启用候选以正式 40 对为准。

289 在 `/home/worktrees/kas-sdk-mcreate-probe289` 依赖 288 的自有后端清理及前端恢复收据，避免干扰 Guest 测量。已装 SDK 公开声明和动态库符号均提供 `MCreate`；其批量 `MSet` 部分成功可返回 K_OK 且不给失败键，保留逐分片 `Set`。探针准备比较 4 MiB 与 2 MiB 两个缓冲的批量与逐个申请、同节点 memfd、逐分片发布前不可见及取消后不可见，计划 96 次全量读回。输入清单 SHA-256 为 `0393ee8564ce3cfa800d8d61542158d51de685adaf569d1b3b0776ccc02a003d`。

逐请求分段控制器位于天梯 `/home/worktrees/kas-guest288-request-stages.r4GSE4`。先用 269 的 40 对封存跨度核对阶段拆分，再等待 288 正式归约和 289 探针退出。它复核两份 288 结果清单，将 SDK 快照时间按准备、envd 就绪等待、本地元数据写入、同步上传和其他控制阶段拆分，核对同一请求的上传和快照时间与正式归约一致。输入清单 SHA-256 为 `02c327cbed651cc1735ff6e12b70f74f2a0595221fc5f2f3c3956e1f26f0c3ff`。输出 `controls.json` 只有通过逐字节复算和 80 个请求交叉核对后才发布到该目录。

288 已完成 40 对，`bench=0 cleanup=0`，主控制器、性能归约、逐请求归约和预览均为 `verify=0`。240 次 4 MiB 读回、80 次快照与 160 次缓存回收均通过。双分片候选元戎／Mooncake 的 p50 / p95（ms）为复用读回 1330.08 / 1645.86 对 1349.99 / 1414.74，快照 API 1132.62 / 2116.63 对 1447.33 / 10163.90，同步上传 43.28 / 203.01 对 78.84 / 221.56。基线元戎同步上传为 44.86 / 173.54。扣除同期 Mooncake 变化后，七项 p95 差值区间均跨零，继续独立保留双分片候选。第 15 对快照 API 的元戎－Mooncake 差值为 +8714.47 ms，其中编排器快照准备 +9607.58 ms，同次同步上传 −129.09 ms。主结果、比较和控制阶段清单 SHA-256 分别为 `be059597bf2b1db84eb974358bdd99196b7b696999fed622f1b34c5c4eb60218`、`5163bb23783ff28751def3b76875affcc46e3bc662fb501f53cd01795235fc99`、`3f47283ebec05e9f8eb51fa5eacf082b32bb02d91cf4ad9297e9cb1b2ffde00e`。正式预览 SHA-256 为 `1de3cda4d76781f5fe77d09b3e1d3d5af7219f149bad5815ef4bd6e4f98df121`，已更新站点与 PR #300。[Guest 完整对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-balanced-two-parts)

289 终态 `verify=0`。4 MiB 和 2 MiB 缓冲的串行 Create 与 MCreate p50 为 0.4754／0.2793 ms，p95 为 0.593／0.353 ms。24 对申请的配对中位差为 −0.1907 ms，重采样区间 [−0.2160, −0.1724] ms。96 个逐分片发布后的字节读回、同节点映射检查、两个取消分片的不可见检查及后端清理通过。结果清单 SHA-256 为 `35200ffee59117fab81d9a8894e8a4ba2aa3b3a3c5e97abbf0ebdc06f1c98b44`。

同目录下 `report-preview` 已排队等待正式分段，输入清单 SHA-256 为 `f7a9c41f5af0e2af6f8c98cebbb2f3d056e034bc25a6c1833c2413f3c66c6e6f`。`guest-two-parts` 核对 40 对、240 次读回、160 次缓存回收、两份共享映射见证和分段输入摘要后，生成七个 ECharts 场景及快照 API、同步上传各自差值最大的同请求分段。已以 269 正式结果验收图表数据与分段渲染。288 的站点与 PR 更新以最终清单为准。

```bash
ssh tiantiyun-80c128g 'python3 -B - guest-two-parts /home/worktrees/kyrmeta29/guest288-balanced-two-parts --guest-controls /home/worktrees/kas-guest288-request-stages.r4GSE4' \
  < scripts/analysis/perf/kas_admission_overlap_report.py
```

```bash
ssh tiantiyun-80c128g 'python3 -B - cache-xfs-wal-inventory /home/worktrees/kas-c1-xfs-inventory274' \
  < scripts/analysis/perf/kas_admission_overlap_report.py
```

以最新已验证社区提交 `2f77ac2` 和保留历史的候选 `b2dda45` 拆出两层评审，两条分支均推至 `yche`。核心 `codex/yuanrong-pr300-core-only`（`da9ce37`）相对社区 24 个文件，+9,005/−3，只含独立模块和仓库入口。部署 `codex/yuanrong-pr300-deployment`（`909f1cc`）相对核心五个文件、+245，保留 #299 的内容。两层叠加得到 Git tree `9274c2c58ca59e9342f565642ee17dff649a49a8`，与 `4e76a6e` 完全一致。核心的模块和测试入口分别为 `3cda33fc7ba0d93d5986bfd0e46c67cb2e657474`、`8969dbc1ac190f9a0c6316c2bd7dec4a2ef97ffc`。原源提交保留在快进历史中，拆分分支用于分层检视。

分层评审优先使用两条清理过提交历史的分支。核心 [`dca808e`](https://gitcode.com/yche-huawei/KASandbox/tree/codex/yuanrong-pr300-core-review-series) 保留 32 个提交，提交历史无 `deploy/` 变更。部署 [`8c7a814`](https://gitcode.com/yche-huawei/KASandbox/tree/codex/yuanrong-pr300-deployment-review-series) 在核心之上保留配置和目录初始化说明两个提交。核心树等于 `da9ce37^{tree}`，叠加部署后的树等于 `4e76a6e^{tree}`。两条分支已推至 `yche`，原提交和分支仍可查阅。

280 在天梯 `/home/worktrees/kas300-core-deployment-split280` 按两候选实际 checkout。核心官方单测和 15 项真实 PostgreSQL 目录 race 通过，启用 SDK 标签且带 PostgreSQL 的联合 race 三包均通过，唯一跳过项是专测未启用原生支持的分支。部署通过 16 项离线 Helm 断言，验证 Local 和 Mooncake 渲染不变以及 YuanRong 两个 DaemonSet 的配置。首轮 PostgreSQL 初始化因隔离目录缺少测试用户的遍历权限失败，收据保留在 `attempt-1`，授权仅遍历后复跑通过。核心结果清单、Helm 结果和联合清单 SHA-256 分别为 `82cad46d078ef6e9c5e120868060b151f1c000f3a49bb288bba98a8fdfe2fb33`、`92bf3091510c7187a65c8531ac5dd2f740108b9131959855dec6715a576d84a2`、`2f1d0dcfc94ba824eba99f9c85e7429d1be39344b23b67f08d8ea280049f154f`。未重装 Kubernetes 或复跑同树的 Guest 和性能矩阵。

PR #300 描述已更新并重载核对，最新一版使用 284 的 20,736 条完整 1、2、4 实例对照。正式表单列受测 `4e76a6e` 和源码树一致的 PR 源 `b2dda45`，涵盖 Guest、整读、Put、文件写与同盘压力，保留两项 p95 待确认以及复用 p99 的结果。原 PR 源提交 `54e5d8b` 的报告与历史扩容矩阵通过链接保留。[PR #300](https://gitcode.com/openeuler/KASandbox/pull/300)

在 272 的 `bench` 目录独立执行 `python3 -B reduce.py | cmp - summary.json` 和 `python3 -B pressure-balance.py | cmp - exposure.json`，两份结果逐字节一致。随后从 workbench 使用下列入口生成两个 HTML 章节，分别核对压力暴露与实际实例数。

```bash
ssh tiantiyun-80c128g 'python3 -B - cache-inventory-pressure /home/worktrees/kas-cache-inventory-write-pressure272/bench' \
  < scripts/analysis/perf/kas_admission_overlap_report.py
ssh tiantiyun-80c128g 'python3 -B - cache-scale-inventory /home/worktrees/kas-cache-inventory-scale273' \
  < scripts/analysis/perf/kas_admission_overlap_report.py
```

239 的 XFS 发布和解锁对照通过 192 次发布和两个不完整清单负例。两次调用和合批 p95 分别为 5.490 和 3.644 ms，配对差 95% 区间为 [−2.003, −0.983] ms。240 用精确目录接口比较 `commit_delay=0` 与 `1 ms`，1,248 次发布可由另一连接读到。六并发中位数从 15.482 降至 14.349 ms，p95 的配对区间跨零。继续使用原配置。结果清单 SHA-256 分别为 `6f285372209c5697a2b83e76d41dfa8dc5e33e1991b0935b09c40e6d77229cab` 与 `2de81a7b26da6ee333d5f72c6632cd7b0c358d33450a34b2fa4e568755f22e41`。

新候选 `96a23147e8cadc6a66cfa5454fcc3eae2b28c065` 在已预热的通用计划路径，将发布 SQL、同步 COMMIT 和两把写租约的释放放进一个批次。缺失提交确认时保留未知结果语义。确认提交后如解锁失败，丢弃连接。相对 `3844438` 只涉及三个已有路径，相对社区仍为 29 个文件。241 的同字节候选通过官方单测、15 项真实 PostgreSQL race 和原生 SDK race，结果清单 SHA-256 为 `475c2fe92e162cd0b72d0f25dda3d1ac5e80af458ac4b53d7e9bc6b7d8b1c23d`。 [个人 fork 候选分支](https://gitcode.com/yche-huawei/KASandbox/tree/codex/yuanrong-publish-release-batch)

242 已在 `/home/worktrees/kas-cache-publish-release242/bench` 启动独立四窗，顺序为 `3844438 / 96a2314 / 96a2314 / 3844438`。243 验证并构建同一候选的 Orchestrator。244 按 40 对验证 Guest 性能、共享 memfd 和读回，245 复跑同一构建的 116 项用例。四轮依次执行。正式结果从各轮终态和校验清单归约。

242 终态 `verify=0`，13,056 次字节校验通过，清单 SHA-256 为 `3775f7b67bd5e19d6df6ef5f27db1bc857d159e7b6243cc044808281af5e57e9`。候选四窗的 4 MiB 单并发首波 p95 为元戎 16.30 ms、同窗 Mooncake 15.32 ms，配对差区间 [+0.398, +2.935] ms。复用为 10.91 与 9.27 ms，区间 [+0.736, +2.928] ms。候选相对基线元戎的 p95 差区间均跨零。本轮保留 `3844438` 作为候选，`96a2314` 分支保留该实验的记录。 [四窗对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-batched-publication)

243 构建通过。244 在启动任何服务前读取尚未写入的 243 终态，提前退出，245 因 244 未完成而退出。两轮均未进入 Guest 采样。本轮缓存结果不支持启用合批，已有 Guest 正式比较和 116 项全量用例对应 `3844438`。

#### 246 目录 WAL 压缩对照

在天梯 `/home/worktrees/kas-catalog-wal-compression246-retry`，用精确 `3844438` 的目录接口对比 `wal_compression=off` 和 `lz4`。PostgreSQL 16.15 使用独立的 XFS 数据目录和 Unix socket。两组均为 `fsync=on`、`synchronous_commit=on`、`full_page_writes=on`、`wal_sync_method=fdatasync`、`commit_delay=0`。单并发 48 对，六并发 96 对，每四对按 ABBA 交替顺序。先测登记、发布和解锁的总完成时间，再从另一连接核对发布指针，并按 WAL 插入 LSN 差求出每轮的 WAL 字节数。

| 并发 | 关闭压缩 p95 | LZ4 p95 | LZ4 减关闭的配对 95% 区间 | 关闭与 LZ4 的 WAL 总字节 |
| --- | ---: | ---: | ---: | ---: |
| 1 | 8.85 ms | 10.19 ms | [−0.13, +2.24] ms | 98,776 / 97,488 |
| 6 | 18.33 ms | 17.92 ms | [−1.34, +9.33] ms | 1,434,464 / 1,433,112 |

1,248 次目录发布校验通过，终态 `verify=0 cleanup=0`。WAL 字节分别只减少 1.30% 和 0.09%，尾延迟差异区间均跨零，继续使用现有配置。这轮覆盖目录元数据和写入租约，端到端 Mooncake 对照和共享内存证据仍来自 230 至 233。首次配置断言把 `off` 当作整型，未采样即退出，独立目录修正断言后完成。复算时在重试目录执行 `sha256sum -c inputs.sha256`、`sha256sum -c results.sha256`、`python3 -B reduce.py | cmp - summary.json`。结果清单 SHA-256 为 `a29cce42e79b41849fc8f5af63384709a31917110ed68e7d2223c82e091a6fb7`。[PostgreSQL 16 WAL 设置](https://www.postgresql.org/docs/16/runtime-config-wal.html)

230 完成后，`cache-rebase` 生成 ECharts，`pr-rebase-summary` 从相同已验证收据生成 PR 的六行缓存对照。231 完成并校验后，向后者传入 `--guest-proof /home/worktrees/kyrmeta29/guest231-perf-rebase`，生成同时覆盖五项端到端和六项缓存读写的表格。使用历史完整收据验证了两个模式的渲染。

### 4 MiB 单并发写入外键对照

在 `/home/worktrees/kas-cache-upload-fk222/bench` 使用同一个 `610861b` ELF 做四窗交替对照。两侧各部署四个实例，每波使用一个实例。PostgreSQL 使用同步提交、fdatasync、fsync 和完整页写入。候选库仅去除上传表到命名空间的直接外键，保留复合外键链。每窗执行正常上传与跨命名空间拒绝探针，四窗共 768 次写后读回通过，清单 SHA-256 为 `a06aff522c0f1fa2127264c6fe456d50e513ec3d4f54dd1cd1ea28019cdf1855`。

| 场景 | 保留外键 p95 元戎 / Mooncake（ms） | 移除外键 p95 元戎 / Mooncake（ms） |
| --- | ---: | ---: |
| 首波 | 15.88 / 15.52 | 15.45 / 15.68 |
| 复用 | 10.05 / 9.64 | 9.85 / 10.57 |

移除外键的元戎首波 p95 配对差值 95% 区间为 −1.57 到 −0.16 ms，复用 p95 区间为 −0.85 到 +2.77 ms，复用 p99 区间为 +0.16 到 +2.64 ms。保留现有约束。[可交互图表](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-upload-namespace-fk)

#### 247 同盘写入和 PostgreSQL I/O 优先级

在天梯 `/home/worktrees/kas-catalog-io-priority247-retry` 复用 `3844438` 的目录压测。数据库和测试写入文件均在 `/home` 的 XFS，底层为同一块 `/dev/sda`，宿主机调度器为 `mq-deadline`。数据库保留同步提交和 `fdatasync`。先运行无测试写入窗口，再由独立进程向预分配的 192 MiB 文件循环发起 1 MiB 直接写，实测 37.43 MiB/s。在每个窗口内，使用两组目录连接按配对顺序交替采样，分别固定 best-effort 优先级 4 和 0，前后核对各组 8 个后端的 PID 与优先级。

| 同盘测试写入 | 并发 | 优先级 4 p95 | 优先级 0 p95 | 优先级 0 减 4 的配对 95% 区间 |
| --- | ---: | ---: | ---: | ---: |
| 无 | 1 | 8.87 ms | 9.59 ms | [−1.40, +2.71] ms |
| 无 | 6 | 18.60 ms | 19.40 ms | [−44.94, +3.67] ms |
| 有 | 1 | 55.67 ms | 58.25 ms | [−86.40, +4.90] ms |
| 有 | 6 | 93.18 ms | 98.64 ms | [−8.80, +38.41] ms |

优先级 4 的单并发登记和发布 p95 分别由 4.08 / 3.79 ms 升至 30.14 / 29.60 ms，解锁由 0.17 升至 0.21 ms。两个顺序运行的窗口显示同盘写入条件下出现与 Guest 相似的提交长尾，真实 Guest 的写入来源仍需按请求追踪。窗口内的配对对照没有测到调整 best-effort 数值的收益，宿主机调度器与部署参数保持原值。Linux 上游的 `mq-deadline` 按类别维护队列，进程优先级读回只确认设置成功。[Linux 调度器源码](https://linux.googlesource.com/linux/kernel/git/torvalds/linux.git/+/1c915d6007fab5b87a8c2516dfd37dd614875f9c/block/mq-deadline.c)

两个窗口合计 2,496 次发布由独立连接核对，终态 `verify=0 cleanup=0`。首次空文件就绪标记被误用为非空检查，在压力轮采样前退出；改正后独立复跑。按 246 的命令在 247 重试目录核对输入、结果和归约，结果清单 SHA-256 为 `67186700ab01aa4a5b14117122150b95c6a5824690e5dfcc056baf604330a483`。

#### 275–277 WAL 直接 I/O 诊断

274 将写入长尾定位到 `fdatasync` 内的 XFS 回写等待。天梯 PostgreSQL 16.15 支持 `debug_io_direct=wal`，这是开发诊断参数。275–277 只在独立 XFS 实例测试。使用 `4e76a6e` 的目录 API，保留 `fsync=on`、`full_page_writes=on`、`synchronous_commit=on` 和 `fdatasync`，按缓冲、直接、直接、缓冲四窗比较。每窗使用新建实例，先检查 WAL 写描述符是否实际打开 `O_DIRECT`，再测准入、发布和解锁。另一连接核对已发布指针，正常重启后再次核对行数。测试只测目录，包含固定的模拟载荷准备间隔。[PostgreSQL 16 开发参数](https://www.postgresql.org/docs/16/runtime-config-developer.html) [WAL 文件打开与同步实现](https://github.com/postgres/postgres/blob/REL_16_STABLE/src/backend/access/transam/xlog.c)

275 在 `/home/worktrees/kas-catalog-wal-direct275` 完成 2,496 次正式发布，重启后核对 2,608 行（含热身）。空闲盘单并发 p95 四窗为 9.62、8.71、9.46、9.13 ms，六并发为 17.26、17.13、17.34、17.77 ms。单并发两组对照方向不同。结果清单 SHA-256 为 `fccf5bcd6dfdfaa79897badf496716d443a6c4ee559e6670920941bdcf98ff65`。

276 在 `/home/worktrees/kas-catalog-wal-direct-pressure276` 加入同盘、idle 类、1 MiB 块的直接写入。四窗正确性通过，单并发 p95 为 37.57、29.31、31.49、54.01 ms。实际后台写入为 37.49、39.55、34.00、34.64 MiB/s，归约为 `UNMATCHED_EXPOSURE`。该轮时延只用于诊断。结果清单 SHA-256 为 `b9ff73d7dba6e49c5949cb5de1b3e7ad7ee0f69a231a688c97176000291cd14d`。277 将上限降至 30 MiB/s，预设实际速率 27–32 MiB/s、跨窗差不超过 2 MiB/s。277 输入清单 SHA-256 为 `0e7a1417be1bcc235fe5f740873300f757ccfb2a9bfd55b2772b6db4d5e7699f`。

277 在 `/home/worktrees/kas-catalog-wal-direct-paced277` 终态为 `verify=0 cleanup=0`。实际写入 29.80–29.93 MiB/s，压力匹配 `PASS`，2,496 次测量发布和 2,608 次重启后检查通过。单并发缓冲／直接／直接／缓冲四窗 p95 为 16.76／19.57／20.97／21.59 ms，六并发为 25.41／28.10／50.14／31.61 ms。匹配条件下直接 I/O 未稳定降低 p95，保留现有 WAL 模式。探针与暴露均逐字节复算，结果清单 SHA-256 为 `a2cafb0e12681aadb029d96a460a91f3117a07b68287e7cae0f148c2de5cab1d`。

在每轮目录复算时使用 `sha256sum -c inputs.sha256 results.sha256` 和 `python3 -B reduce.py | cmp - summary.json`。含压力的轮次另执行 `python3 -B exposure.py | cmp - exposure.json`。

#### 248–249 Guest 块设备归因

天梯使用 `3844438` 的诊断编排器、两侧各一个 12 GiB 数据实例，以及 24 个固定制品。探针并行记录 PostgreSQL 的 WAL 等待、XFS inode 和 `sda` 请求的入队、派发、完成。用 WAL 文件的 XFS 分配范围及 LVM 线性映射换算实际扇区，验证实验前后范围一致。物理请求按设备、扇区、长度和操作匹配，剔除重复或无法匹配的事件。

248 首个元戎快照有六条制品跨度日志，但 OTLP 客户端误连 43718，采集器实际固定监听 43717。本轮退出后已恢复原前端并清理后端。仅从编排器日志与内核收据复算首个快照，最长已匹配的同库 WAL 同步为 6.85 ms。其中物理 WAL 请求从派发到完成为 6.77 ms，入队到派发为 0.019 ms。同一时间段有三笔位于 `/home` 的编排器预读与其重叠。该单次观测区分了排队和设备服务时间，无法由重叠本身确定预读导致了刷盘延迟。原始部分收据位于 `/home/worktrees/kyrmeta29/guest248-io-attribution/prefix`，缺少 OTLP 和 Mooncake 配对。

249 在 `/home/worktrees/kyrmeta29/guest249-io-attribution` 复跑四对，启动前验证 43717 的监听进程确为本轮采集器，块设备和 WAL 探针就绪后才启动 Guest。终态为 `completed=0`、`bench=0 cleanup=0`，24 次 4 MiB 读回、8 个快照和 48 个制品跨度通过。元戎同步上传四次为 38.28–45.60 ms，Mooncake 为 60.59–74.22 ms。这四对没有复现正式 40 对中的最慢样本。

逐对最长 WAL 同步为 6.645、7.825、6.902、8.821 ms。对应物理请求派发至完成为 6.502、7.694、6.859、8.680 ms，入队至派发为 0.027、0.034、0.013、0.031 ms。第 3、4 对的最慢同步分别重叠 3、7 笔已匹配到 rootfs inode 的预读。第 4 对还记录到同盘 etcd 请求。WAL 设备与预读重叠无法直接量化因果贡献。Guest、物理请求、预读来源三份清单 SHA-256 依次为 `05b90404a797a46de961a9fa6d195ec006e42ee67473664b3712d9b0c826f927`、`c006989eaa7e5fdc996446d940981e12d0dbb5a5d2d26da2b05a93081d881241`、`2afd952bd9d04e5a2dccaae1de64cf505bb823aa143b86b31f8b93ca4725df19`。[Guest 物理设备归因](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-disk-io)

250 在 `/home/worktrees/kas-catalog-readahead250` 用相同候选目录，按空闲 / 默认预读 / 关闭预读 / 关闭预读 / 默认预读 / 空闲六窗测试。后台只读 384 MiB 隔离文件，按 128 KiB 调用推进，四个读取窗口均为 63.97–64.00 MiB/s。两侧目录连接均保持 best-effort 4 和同步提交。默认与关闭预读的六并发 p95 分别为 20.90、19.54 ms 和 18.56、18.99 ms，单并发分别为 9.77、10.84 ms 和 9.90、10.97 ms。7,488 次发布校验通过，终态 `verify=0 cleanup=0`，结果清单 SHA-256 为 `35cd6833163e89b6734b5afd59a63a8496460e0b7b7680db1b8d48306b930937`。该隔离读模式结果不支持直接在 Guest 或 PR 中更改预读默认。

251 用精确 `3844438` 的 KAS 源码、原有薄接入和共同诊断插桩构建一个 ELF。唯一新增实验文件是运行时 `block/cache.go` 的外部构建覆盖。在文件映射完成后由 `KAS_DIAG_ROOTFS_READAHEAD` 为本轮 rootfs 本地映射选择默认行为或 `MADV_RANDOM`，并记录系统调用结果和 inode。KAS 源码、部署和两侧后端保持同一配置。ELF 构建和依赖定位通过。

252 在 `/home/worktrees/kyrmeta29/guest252-rootfs-advice` 按默认、随机、随机、默认重复两组，每对元戎和 Mooncake 使用同一个 ELF 和同一档设置。覆盖 48 次完整 4 MiB 读回、16 个快照以及启动、复用和快照后的读取。运行中从 `/proc` 验证执行文件和生效环境，再将 rootfs inode 与内核预读见证关联。结果须核对 `controller-terminal`、`results.sha256`、`advice-results.sha256` 及实际命中映射。脚本清单 SHA-256 为 `afb97a4836e65b0120205fd7317656de62e421865a327c706c487a6a67984c35`。

252 的前两对快照均已完整读回。首对采用默认设置，元戎和 Mooncake 的快照 API 分别为 6,267.63 / 1,152.91 ms，同步上传为 126.83 / 77.33 ms。Firecracker 生成快照为 2,936.08 / 91.67 ms，本地元数据为 1,119.76 / 9.44 ms。Checkpoint 内两侧的 `sda` 加权利用率分别为 95.53% / 6.38%，该样本的磁盘负载差异应保留。阶段收据 SHA-256 为 `0272b5cf3c6a752b1f0144e9d4845d208fe34ffa1a7e2a001cd18c90be5bba3f`。

第二对 `MADV_RANDOM` 在两侧各 5 个目标映射应用成功，但同步上传区间同 inode 仍各有 62 笔块层预读提交。内核栈捕获 rootfs 预读经 `pread64 → xfs_file_buffered_read → filemap_get_pages` 触发。用户态栈确认命中 KAS `readUploadPart`（首分片与后续分片）和 Mooncake `StoreFile → storeChunks`。这些路径分别打开实际上传文件，映射建议与文件描述符建议独立。首个内核栈脚本的字符串筛选未通过 BPF 验证器，缩短读取后启动成功。前两对前缀收据 SHA-256 为 `fc40fd103c8b2422fb62f410b37f355bc3994a2919e79687b6bd9f5091e4a564`。[Linux madvise 文档](https://man7.org/linux/man-pages/man2/madvise.2.html) · [Linux fadvise 文档](https://man7.org/linux/man-pages/man2/posix_fadvise.2.html)

253 仅在外部构建覆盖中，于两侧已有的 `StoreFile` 打开 rootfs 后选择默认或 `FADV_RANDOM`。保留相同 ELF、工作树、目录提交语义和两侧业务配置。构建等待 252 终态、环境恢复与上述两条实际调用栈证据。254 在 `/home/worktrees/kyrmeta29/guest254-rootfs-fadvise` 等待构建，通过后按默认、随机、随机、默认重复两组运行真实 Guest，并核对 fd 建议成功与实际块层请求。构建及验证脚本输入清单 SHA-256 分别为 `db7c2c0a67642e9e70d3cbabde14408e3026162f46f8f85253958e208dd1662f`、`8b9f0e5912af8f9f0d98eda055ec1dd39c1eb1a02a77b83e22be552872735670`。

252 终态 `completed=0`，48 次 4 MiB 读回和 16 个快照全部通过，两个设置各验证了 8 次映射。元戎在同步上传窗口内的目标 inode 块层预读中位数由 37 笔、约 10.21 MiB 变为 64 笔、约 10.60 MiB。Mooncake 对应为 41 笔、约 10.36 MiB 和 62 笔、约 10.57 MiB。映射建议未减少实际上传读入的预读。默认组元戎 / Mooncake 同步上传中位数为 48.41 / 77.55 ms，随机组为 39.05 / 146.91 ms。每种设置仅四对，宿主机磁盘负载随试次变化。随机组第 6 对元戎的快照 API 为 14.65 s，快照准备耗时 13.77 s，期间磁盘加权利用率 91.68%，同步上传只有 40.53 ms。该处快照准备包含一个未命名长跨度，尚不能给出更细归因。完整 Guest、建议与块层归约三份清单依次为 `84797b9ec04a17ac5ffbee54fda21e85dbd6f189b33c1a0228e1a80c07811b10`、`01284eb492865dc1012d911c2766a94ea15129927b6e77cbf7375feb0a70f3fa`、`b33a70666fbb7cf870b195ecdea611f7b1c26a69c0f0fe86532b466e9951b57f`。

253 的 ELF 和依赖核对已通过。254 已启动，端口属于本轮 OTLP 采集器，块设备探针就绪。其独立归约在 `exposure` 目录按同步上传窗口和调用方记录的 inode 统计实际预读，避免把一整个 Guest 生命周期的读入当作同步上传读入。

已从 252 第 6 对的父子跨度及精确运行时源码定位未命名跨度。它对应 `process-rootfs`，总计 10,745.33 ms。子跨度 `cow-export` 为 730.03 ms，结束后到 rootfs 处理返回还有 10,015.09 ms。这个区间包含 `CloseToDiff` 的文件同步与映射，以及 rootfs header 构建。相邻两端 11.04 秒的累计块设备计数差为 452.66 MiB 写入，已采样的服务与后端 cgroup 只覆盖其中少量流量。该跑次缺少逐文件同步记录，不能把剩余时间全部记为 `fsync`。

254 的随机设置已在首对随机设置组的实际 fd 上应用成功，两侧字节读回均通过。初步块层记录仍有 `RA` 标志。上游 Linux 的同步读取缺失缓存页的路径也可用带该标志的读取来满足显式需求，所以用文件模式位与 lookahead 参数判断是否仍存在超前读，不能只比较 `RA` 数。254 运行途中已附加只读探针，以同一文件 inode 和请求跨度核对这两项，同时采集本地 XFS 文件同步。前两对收据 SHA-256 为 `f6dbdc4b44a6ebb1abf051a4b7ecbedd35eee87936ccb5ab2f4797ce978da7e1`。[Linux 5.14 预读实现](https://kernel.googlesource.com/pub/scm/linux/kernel/git/torvalds/linux/+/refs/tags/v5.14-rc5/mm/readahead.c)

254 终态 `completed=0`、`bench=0 cleanup=0`，48 次 4 MiB 读回与 16 个快照通过。两侧全部实际上传 fd 的建议调用成功，后半程探针复核了同步上传窗口的 `FMODE_RANDOM`。默认与随机组的元戎同步上传 p50 / 最大值分别为 150.87 / 268.35 ms 和 171.34 / 300.83 ms，Mooncake 分别为 80.04 / 158.76 ms 和 69.86 / 77.37 ms。元戎的目标 inode 读入字节中位数为 10,821,632 / 10,842,112。在四对每组的规模下，保留默认配置。验证、建议、读入、内核阶段清单 SHA-256 依次为 `ea7fa0556e2db6bb16f55ea163e76c0b5c0572acc1fe981403ec2dc122d5eb80`、`ffbf41aa63448a3f1eefd1e39e06ed1c5fd6beecc9d399b6b8a903e1d97f5a6e`、`45ce89eb563f60f1d8e9b3e17021b2131c230b4ee825b4d91642763da0202f6f`、`f88bfeee8a9045257dd2c50b099902136ddca75d2bdf8243fb83d0d12bb8cfd5`。

254 第 8 对元戎快照 API 耗时 8,009.15 ms，快照准备 5,863.35 ms，同步上传 256.96 ms。同请求直接捕获到 COW 导出后的 rootfs 文件同步 1,190.63 ms，以及本地 metadata 文件同步 3,398.37 ms。metadata 的同步事件按同一 Checkpoint 与文件名匹配，其中部分不落在标名的 `checkpoint-control-local-metadata` 区间。按请求归约的文件收据 SHA-256 为 `15fe35f073b3e791cdaa1b0deba3b977ce9fdfba5b10d13c06572e74ea7f3b28`。

#### 255 在匹配写入压力下复测 4 MiB 单并发 Put

`/home/worktrees/kas-c1-device-pressure255/bench` 复用已有公共存储验证器和精确 `3844438`，按无额外写入 / 同盘写入 / 同盘写入 / 无额外写入做四窗。每窗实际部署四个元戎 worker 和四个 Mooncake pool，每侧 12 GiB。元戎目录占 2 CPU、8 条空闲连接，保持 `fdatasync`、同步提交、fsync 和完整页写入。两侧不压缩、不启用可选载荷校验。每窗 48 次交替先后顺序的配对试验，首波和复用均写新 key，预计 768 次字节读回。

写入窗口使用 /home 上独立预分配的 192 MiB 文件，1 MiB 直接写并控制速率上限 40 MiB/s。写入进程在两侧准备完成后、首个计时组前启动，覆盖同窗的两侧请求。外部脚本按实际组区间与写入计数复核暴露，不改产品代码、挂载与设备调度配置。运行结束后回收该专用文件。

四窗 `verify=0`，768 次校验通过。写入窗口按每侧实际计时组估计的写入速率为元戎 39.56 / 39.94 MiB/s，Mooncake 39.19 / 39.83 MiB/s。首波 p95 在无额外写入时为元戎 / Mooncake 16.41 / 15.55 ms，同盘写入时为 53.78 / 15.51 ms。复用 p95 分别为 11.23 / 9.90 ms 和 53.76 / 9.71 ms。扣除同期 Mooncake 的变化，元戎 p95 增幅的配对 95% 区间为首波 [+30.67, +44.61] ms、复用 [+36.76, +49.85] ms。

四窗的 WAL 同步分别为 261、260、262、262 次，累计时间为 764.24、2,510.33、1,540.94、720.70 ms。新增时延与同步等待变长一致。两侧正式空载和端到端证据仍按原矩阵独立保留。复算 `python3 -B reduce.py | cmp - summary.json` 与 `python3 -B pressure-balance.py | cmp - pressure-balance.json` 均一致，控制器和写入进程退出，专用文件已回收。两份结果清单 SHA-256 为 `329f5b6ed775bb5292af78fc9a70491899802dcdd1b94874fdf1bcd4800dbfd6` 与 `c6231fd085835f5a2018bb1312101523fa9a459669442b77ed9b62251821a80d`。[同盘写入压力对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-same-device-pressure)

#### 256 后台写入的 I/O 调度类别

天梯 `/home/worktrees/kas-c1-background-priority256/bench` 使用 255 的同一候选、校验器、四实例部署、容量和 PostgreSQL 参数。四窗的自有测试写入进程分别使用 `ionice -c2 -n4`、`ionice -c3`、`ionice -c3`、`ionice -c2 -n4`。确认实际进程类别，宿主机保留 `mq-deadline`。两侧计时组的背景速率为 39.48–40.31 MiB/s，全部 768 次读回通过，终态 `verify=0`。

| 4 MiB 单并发 Put p95 | 后台 best-effort，元戎 / Mooncake | 后台 idle，元戎 / Mooncake | 元戎自身变化的配对 95% 区间 |
| --- | ---: | ---: | ---: |
| 首波 | 50.74 / 15.47 ms | 42.17 / 15.50 ms | [−33.37, +6.70] ms |
| 复用 | 49.91 / 9.81 ms | 18.68 / 9.76 ms | [−36.22, −3.51] ms |

低优先级背景写入缓解了复用 Put 的尾延迟。首波差异区间跨零，idle 窗口中两项相对 Mooncake 的 p95 差仍显著为正。该办法要求可对竞争写入进程单独设置类别，生产环境和 PR 配置保持原样。四窗 WAL 同步次数 262、262、264、260，累计耗时 2,463、1,101、1,116、872 ms，也保留了窗口间差异。两套归约复算一致，写入文件已回收。结果与实际压力清单 SHA-256 分别为 `00f9a5e5566782b43d938359750b2c5aaee19b64a59e132dd421f8655e8e1402` 和 `633c8f884fc4e13bfb79a6cdadbac4d6bfd5ca3f4a1d238ae763ff2655cd3b65`。[后台写入类别对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-background-priority)

#### 257 后台直接写入块大小和实际写入速率

`/home/worktrees/kas-c1-background-write-size257/bench` 复用相同 `3844438`、公开 API 验证器、四实例部署和持久化参数。后台写入固定 `ionice -c3` 与 40 MiB/s 限速上限，按 1 MiB / 64 KiB / 64 KiB / 1 MiB 执行四窗。每窗 48 对，两侧均逐样本做字节读回。四窗 768 次读回通过，收据为 `verify=0` 和 `done=0`。

| 4 MiB 单并发 Put p95 | 1 MiB 后台写，元戎 / Mooncake | 64 KiB 后台写，元戎 / Mooncake | 64 KiB 组元戎减 Mooncake 的配对 95% 区间 |
| --- | ---: | ---: | ---: |
| 首波 | 31.34 / 15.94 ms | 14.46 / 15.79 ms | [−2.87, −0.16] ms |
| 复用 | 39.31 / 9.52 ms | 10.15 / 10.14 ms | [−2.38, +1.17] ms |

按两侧实际计时组核对，1 MiB 写入为 39.96–40.02 MiB/s，64 KiB 写入为 21.96–22.43 MiB/s。单个同步直接写入进程在 64 KiB 下未达到设定上限。四窗 WAL 同步次数分别为 263、262、261、260，累计等待为 1,244.98、643.61、649.80、835.71 ms。该对照混合了块大小与实际速率。下一轮应在两档都能达到的限速下验证暴露等价，再比较块大小。复用组 Mooncake 有一个 128.90 ms 最大值，表内 p95 保留，样本未剔除。

脚本和两份结果校验通过，时延与写入暴露独立归约逐字节一致，专用写入文件已回收。结果与写入暴露清单 SHA-256 分别为 `551361dba6f9c4db45dfb4ee7665edec36db39199f69c95eabd75135750a85c5` 和 `098d76bf7b5779badf83ef0038d1efccd83489b47b61ef3492073ee377e5954b`。[后台写入块大小对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-background-write-size)

#### 258 在相同实际速率下复核块大小

`/home/worktrees/kas-c1-background-write-rate258/bench` 保留 257 的源码、配置、四实例及 ABBA 窗口，只把后台限速改为两个块大小都能达到的 20 MiB/s。按每侧实际计时组估计写入速率为 19.64–20.01 MiB/s，满足事先设定的 19–21 MiB/s 验收区间。控制器与压力复核终态为 `verify=0` 和 `done=0`，768 次字节读回通过。

| 4 MiB 单并发 Put p95 | 1 MiB 后台写，元戎 / Mooncake | 64 KiB 后台写，元戎 / Mooncake | 64 KiB 组元戎减 Mooncake 的配对 95% 区间 |
| --- | ---: | ---: | ---: |
| 首波 | 22.91 / 15.52 ms | 13.67 / 15.22 ms | [−2.51, −0.70] ms |
| 复用 | 13.88 / 9.66 ms | 11.36 / 9.56 ms | [+1.27, +2.49] ms |

等速率时小块组元戎自身 p95 的配对变化为首波 [−20.60, −5.12] ms、复用 [−8.90, −1.56] ms。扣除 Mooncake 同期变化后，首波相对差改善 [−19.98, −3.70] ms，复用区间 [−8.64, +0.04] ms 跨零。四窗 WAL 同步次数分别为 263、263、260、261，累计 870.80、669.23、647.14、772.24 ms。这是受控直接写负载下的结果，仍需覆盖真实 Guest 与复用 Put 的差距。没有调整产品配置。

两份归约逐字节复算一致，后台文件已回收。脚本、结果和实际压力清单 SHA-256 分别为 `2f095d2df04ba036f5b377ca1f6276ccaa2e6c85a3332441cab374d4c956c33d`、`1d7674b7c1d0371178236e0f9dc0837b52a0e8de85ac678bf61da332a6aa9902`、`382f723205eee317f8f08704f2d14b77e6cf4cca051943a1ddf1a3b44be3a500`。[同速率块大小对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-equal-write-rate)

### 单分片描述符内联

独立候选 `5b75407` 只修改 PR 已有的 6 个文件。对启用 `YR_INLINE_SINGLE_PART_MANIFEST`、关闭可选载荷校验、无自定义 metadata、走共享缓冲准入的单分片 4 MiB Put，省掉 SDK 描述符对象写入。读端用 PostgreSQL 的 generation 和布局重建固定 JSON 并校验目录中的 SHA-256，旧格式读取保留。两次目录同步提交及原来清理意图不变。此前的程序版本不能读取内联格式，候选默认关闭，PR #300 沿用现有格式。候选官方单测、15 项 PostgreSQL race 与原生 SDK race 通过。[个人 fork 候选](https://gitcode.com/yche-huawei/KASandbox/commit/5b754071f739a217879209ad06cafed718e47e4b)

301 用四实例、全局并发 1、相同 ELF 和 A–B–B–A 完成 768 次写后逐字节读回。四窗 PostgreSQL 在同步提交、fsync、full_page_writes 与 fdatasync 下运行。通过 `uploads(object_id,namespace_id)` 与 `objects(id,namespace_id)` 关联并匹配工作负载生成的 `/writes/` 路径，确认四窗的计时对象内联数为 0、96、96、0。修正统计前，在已结束的独立数据库复查到 96 个计时对象及 4 个准备对象。保留首个有效基线窗，失败扫描、端口和路径预检收据留在各 attempt 目录。

| 4 MiB Put | 元戎原实现 p50 / p95（ms） | 元戎内联 p50 / p95（ms） | Mooncake 同期 p50 / p95（ms） | 内联减原实现的 p95 差值 95% 区间（ms） |
| --- | ---: | ---: | ---: | ---: |
| 首波 | 12.29 / 15.64 | 11.77 / 15.83 | 22.64 / 24.22 | [−0.89, +0.56] |
| 复用 | 8.93 / 10.68 | 9.09 / 10.44 | 12.63 / 13.20 | [−1.80, +1.38] |

同窗 Mooncake 慢于正式六窗，候选和原实现的 p95 差值区间均跨零。保留独立候选。天梯目录为 `/home/worktrees/kas-inline-manifest301-bench-retry2/bench`，终态 `verify=0`。在该目录执行 `sha256sum -c inputs.sha256 results.sha256` 与 `python3 -B reduce.py | cmp - summary.json` 可复算。输入清单为 `86060a043fb190f6aeadf443fcc540a763322977ae14c4f616733b67cc7d0dcd`，结果清单为 `b78b0d7051e68ed26f7bac42462f4539980e9022c733698296d683817b901fac`，汇总为 `ffc8eb82870c3f5b95708b754a4fa84f3a8cb4f64343148cf4bc3a123562d3fb`。[四窗对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-inline-descriptor)

302 核对 284 和 301 的原始收据及 endpoint 配置摘要。两轮均为四实例、同载荷与客户端绑核，Mooncake 为 TCP、128 MiB 本地缓冲。旧调度在 301 将先跑方和端点绑定，`mc1/mc3` 始终先跑且 `mc2/mc4` 始终后跑。Mooncake 自第二窗起首波 p50 约为 22.5–22.8 ms，最后一个关闭内联的基线窗也同样慢；比对前 16 对、各端点及计时外读回均见差异。旧窗口可复核实测，无法隔离端点顺序或把跨窗差异归到元戎候选。天梯 `/home/worktrees/kas-c1-window-controls302` 的核对清单为 `6ce04db728948e36135a0c56392061319cbcfa2e69482727a5dac1aa485a7306`。

303 沿用候选原 ELF 并换回正式调度器 `d3c27b5`，四窗每窗 24 对，每个端点两侧各先跑 3 次，归约按窗口、端点、先跑方分层。384 次读回和实际格式计数均通过，序列为 0、48、48、0。元戎首波 p95 从 16.33 到 15.29 ms、复用从 12.04 到 11.44 ms，两项配对差区间均跨零。Mooncake 四窗首波 p95 为 24.27、23.80、15.47、15.18 ms，慢窗出现在两种设置。采样窗中 Mooncake cgroup 无限流、选定 CPU 的 steal 和回环接口丢包计数均为 0；PostgreSQL 在四窗分别有 17、14、14、18 个限流周期。这些累计计数无法解释某个请求的时延。天梯 `/home/worktrees/kas-inline-manifest-balanced303/bench` 的结果清单为 `0d5f4cfba3fe05a92b0a9827bfd28f9ef973e7466867bd5d4810b4e14ebd80c4`，终态 `verify=0`，`python3 -B reduce.py | cmp - summary.json` 可复算。候选仍独立保留。[平衡顺序复跑](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-balanced-controls)

复算 302 的逐窗核对，先校验正式矩阵与内联首轮的 `results.sha256`，再执行：

```bash
ssh tiantiyun-80c128g 'cd /home/worktrees/kas-c1-window-controls302 && sha256sum --quiet -c evidence.sha256 && python3 -B - /home/worktrees/kas-cache-balanced-scale284 /home/worktrees/kas-inline-manifest301-bench-retry2 | cmp - summary.json' < rfc/2026-11-29-kasandbox-yuanrong-split/c1-put-window-controls.py
```

### 两种固定 CPU 配额的四窗对照

304 使用 PR 的同树 `4e76a6e`、同一未插桩 ELF、同一平衡顺序验证器，隔离比较目录加原生服务的 2+6、3+5、3+5、2+6 CPU 分配。两个后端每窗各四个数据实例，总预算仍是 8 CPU、24 GiB、12 GiB 载荷容量。每窗测 4 MiB Put 的全局并发 1 和 8、首波和复用，目录保留同步提交、fsync、完整页写和 fdatasync。2,304 次写后逐字节正确。

| 元戎指标 | 2+6 CPU | 3+5 CPU | 说明 |
| --- | ---: | ---: | --- |
| 单并发首波 p95 | 15.62 ms | 15.51 ms | 配对差 [−1.36, +0.05] ms |
| 单并发复用 p95 | 11.01 ms | 9.73 ms | 配对差 [−2.65, −0.30] ms；扣同期 Mooncake 变化后 [−2.62, −0.15] ms |
| 并发 8 首波吞吐 p50 | 1,836.32 MiB/s | 1,766.25 MiB/s | −3.8% |
| 并发 8 复用吞吐 p50 | 2,366.99 MiB/s | 2,224.53 MiB/s | −6.0%；候选同期 Mooncake 为 1,364.18 MiB/s |
| 并发 8 复用 p95 | 16.26 ms | 17.29 ms | 配对差 [−0.75, +3.02] ms |

目录四窗限流周期为 23／0／0／22，两个 3 CPU 窗口的累计限流时长为 0 和 5.8 ms。配额读回和限流计数覆盖整段验证，不能独立归因请求。固定配额提前把 CPU 从原生服务分给目录，单并发尾延迟获益与并发吞吐取舍同时出现，保留现有默认。候选同期 Mooncake 单并发复用 p95 13.09 ms，正式六窗四实例为 9.29 ms。天梯 `/home/worktrees/kas-catalog-quota304/bench` 的 `terminal` 为 `verify=0`，输入清单 `aaa19a4ba652843f0977bcac6a86a0685da7ddbd3f88aac423a011be0dbdbe0b`，结果清单 `e921e09274c663056a605e95385eedae2218b28a48d2d716779aa8e627446c9d`。[CPU 配额对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-catalog-quota)

### 固定 2+6 预算的目录 CPU 突发

305 在与 PR 同树的 `4e76a6e` 上保持目录 2 核、原生服务 6 核和父 cgroup 8 核，只在两组候选窗口将目录的 `cpu.max.burst` 从 0 调至 100,000 µs。共 2,304 次写后读回正确，四窗实际限流期为 14、5、0、23，候选触发 26 和 23 个突发周期。目录仍为同步提交、fsync、fdatasync 和完整页写。

| 4 MiB Put | 元戎默认 | 元戎突发 | 候选同期 Mooncake |
| --- | ---: | ---: | ---: |
| 单并发首波 p95（ms） | 21.99 | 15.65 | 15.35 |
| 单并发复用 p95（ms） | 14.68 | 10.75 | 9.45 |
| 并发 8 复用 p95（ms） | 17.57 | 16.70 | 26.05 |
| 并发 8 复用吞吐 p50（MiB/s） | 2,259.19 | 2,278.60 | 1,562.94 |

首波元戎自身 p95 配对差为 [−37.20, −0.01] ms，但 Mooncake 首波 p95 同期从 25.10 降至 15.35 ms。扣除该变化后区间为 [+0.75, +106.12] ms。单并发复用元戎自身配对差为 [−39.42, +1.01] ms。因此只确认减少了已观测的限流，继续用默认配置。天梯 `/home/worktrees/kas-catalog-burst305/bench` 结果清单为 `3ab35c7843b9c95659b149ea26cd391c80a750093b5e48fe41798ac5f60655d8`。[目录突发四窗](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-catalog-burst)

### 固定 2+6 预算的目录调度周期

306 用同一正式树和调度验证器对比目录周期 100／20／20／100 ms，配额分别为每周期 200／40／40／200 ms 的 CPU 时间。目录仍占等效 2 核，原生服务保持 6 核，突发值均为 0，目录持久化设置与 305 相同。四窗 2,304 次写后逐字节读回通过。

| 4 MiB Put | 元戎 100 ms 周期 p95（ms） | 元戎 20 ms 周期 p95（ms） | 候选同期 Mooncake p95（ms） |
| --- | ---: | ---: | ---: |
| 单并发首波 | 15.46 | 15.41 | 15.12 |
| 单并发复用 | 11.08 | 10.30 | 9.72 |
| 并发 8 首波 | 22.60 | 20.95 | 31.57 |
| 并发 8 复用 | 17.11 | 16.76 | 23.22 |

四项元戎 p95 的配对区间均跨零，单并发复用为 [−2.18, +0.98] ms；并发 8 复用吞吐 p50 从 2,257.02 到 2,278.78 MiB/s。目录限流发生比例依次为 20/381、422/996、380/963、22/378，较短周期仍有较多限流。PR 使用 100 ms 默认周期。天梯 `/home/worktrees/kas-catalog-period306/bench` 终态 `verify=0`，结果清单为 `e6f11608e217a770fe8b2f9188d8f43b5a94009b8d0be0e24d1ee38a7e5db235`。[配额周期对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-catalog-period) · [Linux cgroup CPU 配置](https://docs.kernel.org/admin-guide/cgroup-v2.html#cpu-interface-files)

### 目录限流对应客户端启动阶段

307 使用与 PR 同树的 `4e76a6e`、正式调度器、四实例和 2+6 CPU，以每窗 16 对测 4 MiB Put 的并发 1 和 8。两侧共 576 次写后逐字节正确。目录配额周期 100 ms、突发关闭，保持同步提交和原有缓存配置。为区分阶段，在验证器输出中补充客户端启动与校验的绝对边界；BPF 按该目录 cgroup 的 inode 过滤调度器事件，配对同一 CFS runqueue 的限流起止。首次控制器放置在外部目录时触发输出路径预检，修正真实源码根后独立重跑，原控制器正常清退。

工作负载测量边界内，260 个事件配对为 130 个 runqueue 限流区间，单调钟转换误差上界约 1.65 µs。各 runqueue 并集 1,114.16 ms 全部与 32 次元戎客户端组启动中的 23 次相交。首波与复用合计 288 笔元戎 Put、其后读回校验以及同期 Mooncake 阶段均无重叠。PG 的 cgroup 计数同时增加 23 个限流周期。逐 runqueue 相加与 cgroup 累计统计口径不同，分别为 6,016.66 和 5,692.70 ms。本次证据说明 CPU 配额影响了这个窗口的客户端启动，无法用它解释已经就绪后的单并发写入差距。

天梯 `/home/worktrees/kas-catalog-sched307-retry/bench` 终态 `verify=0`。探针只用于诊断，没有改变正式对照。分段结果可独立复算，清单 `d4614c6f3f4816e2738e06d7dd8d029e9e517d7206f089c56ebe0f9bdb28840f`。[目录限流阶段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-catalog-throttle-stages)

```bash
ssh tiantiyun-80c128g 'cd /home/worktrees/kas-catalog-sched307-retry/bench && sha256sum --quiet -c inputs.sha256 results.sha256 && python3 -B - .. | cmp - final-reduction/phase-summary.json' < rfc/2026-11-29-kasandbox-yuanrong-split/c1-catalog-throttle-stages.py
```

### 预留写入记录的进程崩溃实验

308 在天梯重新部署独立 PostgreSQL 与真实元戎 SDK/worker，使用 PR 同树 `4e76a6e` 的原生库。单独的诊断 schema 先同步提交一条可定位载荷的预留记录。客户端持有记录的 advisory lock、写入 4 MiB 载荷，然后以一个目录事务更新记录状态和当前对象指针。固定在两个时点发送 SIGKILL。

- SDK 已确认载荷写入、目录发布前杀客户端。独立读端前后均读到旧版本。恢复端只能在进程退出释放锁后取回预留记录，按记录中的 key 删除孤儿载荷，复查 SDK 返回不存在。
- 目录提交已确认后杀客户端。独立读端前后均从 SDK 视图完整读回已发布的 4 MiB 新版本，恢复端看到记录为已发布且未回收。

两项通过，独立服务均清退。目录保留同步提交、fsync 和完整页写。该实验使用专用 schema 和载荷 key，覆盖单对象指针、已确认 SDK 写入和进程崩溃。将预留方案接入 PR 仍须解决旧格式读回、同路径并发写与删除、SDK 写入结果未知，以及预留不足时的补池。暂无性能结论。天梯 `/home/worktrees/kas-ticket-recovery308/check` 的 `terminal` 为 `verify=0 cleanup=0`，`sha256sum -c proof.sha256` 可复核探针、脚本、源码标识和输出，清单 SHA-256 为 `aa094ec679456cdfe893e4c4d9cd09f5fdbd63993110ca6b703792abb95618fc`。[进程崩溃实验](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-ticket-recovery)

### 预留写入记录的单并发时延

309 在天梯使用同一个真实元戎 SDK 客户端、worker 和 PostgreSQL，同 `4e76a6e` 的公开 `Store.Put` 比较原型。48 对交替顺序，96 次 4 MiB 载荷完整读回。两路都执行载荷和描述符的 SDK 写入，关闭可选载荷校验，保留同步提交、fsync、完整页写、fdatasync。原型使用诊断 schema，在计时前每次同步预留 8 个独立标识。计时段包括取得路径与预留记录锁、SDK 写入、一次目录事务发布和解锁。

| 4 MiB 单并发 | p50（ms） | p95（ms） |
| --- | ---: | ---: |
| 现有 Store.Put | 8.40 | 9.49 |
| 原型，池中已有预留记录 | 8.27 | 9.08 |
| 原型，将当批补池时长计入池耗尽的请求 | 8.36 | 11.58 |

原型已有记录相对现有 Put 的 p95 变化区间为 [−2.70, +0.51] ms。单批 8 项补池 p50 为 2.98 ms，平均每项摊销 0.41 ms。将这个同步操作计入每批第一笔请求，模型的 p95 变化区间为 [+1.18, +2.53] ms。原型分段 p50 为租约 0.26、SDK 4.97、目录发布 2.84、解锁 0.23 ms。提前登记改变了重叠关系；现有实现的 SDK 准备已经可以与目录准入并行，这解释了去掉一次在线提交为何没有等额收回时延。

此对照是同节点单客户端的技术探针，尚未通过真实编排入口、混合版本和完整并发语义验证。天梯 `/home/worktrees/kas-ticket-latency309/check` 终态为 `verify=0 cleanup=0`，原始收据清单为 `bed96a75bb58d7d7ce7896d87e6911636469738ea206b0feba08d5b92fce12f4`，归约清单为 `84b59ca8d10164e256ee40da5403ad92176887403c3065274c6be1f806cda3a7`。两次复算字节相同。[预留记录时延对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-ticket-latency)

### 预留池后台补充

316 和 317 在天梯复用 309 的同一 SDK、真实 worker、独立 PostgreSQL、同步提交及两次 SDK 写入。原型在池剩 4 条时用独立数据库连接同步提交下一批 8 条预留，再让请求使用这些已经持久化的标识。两轮各 48 次现有 Put 和 48 次原型写，合计 192 次 4 MiB 逐字节读回通过。

316 交替测两路并逐次读回，现有／原型 p95 为 10.784／10.206 ms，原型包含等待池的开销。分块重采样的 p95 差值区间为 [−6.153, −0.247] ms。5 次后台补充各与一笔原型写重叠，没有与同期现有 Put 重叠。首次填池单独耗时 6.532 ms。

317 先连续执行原型 48 次，再执行现有 Put 48 次，所有读回放到计时之后。原型 48 次共 410.12 ms，5 批补充在各批首条记录使用前已经完成，提前量为 29.27–33.31 ms。请求端等待通道的最大墙钟为 5.3 µs，首次填池为 6.048 ms。两组运行顺序固定，此轮用于验证连续 C1 压力下的池耗尽风险。当前原型仍在诊断 schema 中，未覆盖高并发、多客户端、混合版本和 SDK 结果未知时的防重复消费，PR 正式对照沿用原数据。

316 的原始日志把行尾写成字面转义，计数步骤退出 1，Go 用例本身通过，服务全部回收。保留原始输出后，归约按实际分隔符解析并逐字节复算一致，证据清单 SHA-256 为 `085a982b46311cf1ddda38002c1ba5726248f2939b8e33eb8236020c4481203a`。317 修正日志格式，终态 `verify=0 cleanup=0`，汇总重算一致，证据清单 SHA-256 为 `fb0dd5e9cf2f5dd8c48e1da02102afd341923da8e1f6cf688f823a248ea56dfb`。天梯收据分别在 `/home/worktrees/kas-ticket-async316/check` 和 `/home/worktrees/kas-ticket-burst317/check`。[预留池补充对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-ticket-async-refill)

318、319 将原型扩为四个真实 worker、单进程八个 SDK 客户端，各有独立数据库会话。每窗先同步填 16 条，后台每次同步补 8 条，按低水位 `4 / 16 / 16 / 4` 把各 128 笔写入发完再读回。两轮共 1,024 次 4 MiB 字节和描述符校验通过，另用独立数据库连接核对每条当前指针及一次性票据使用。低水位 4 在 512 笔中有 13 笔领取时池为空，最大等池 2.535 ms。低水位 16 的 512 笔零空池，领取最大 0.017 ms。

318 的高水位两窗 Put p95 为 48.986、11.439 ms。319 带 SDK 与目录分段，四窗 Put p95 为 17.042、14.582、12.514、11.800 ms。319 每窗从 p95 排名起共 7 笔慢请求，合计 14 笔以 SDK 为最长阶段、14 笔以目录发布为最长阶段。高水位第二窗的 p95 请求 14.582 ms，其中 SDK 3.584 ms、目录发布 10.982 ms、等池 0.002 ms。17/28 笔慢请求与后台补充有时间重叠，此证据不能量化因果。高水位消除了这两轮的空池，尾延迟仍需按 SDK 和目录分段继续验证。

两轮均为 `verify=0 cleanup=0`，输入与结果清单通过，归约逐字节复算一致。天梯目录为 `/home/worktrees/kas-ticket-multiclient318/check` 与 `/home/worktrees/kas-ticket-multiclient319/check`，证据清单 SHA-256 依次为 `de44994469e861f7ab0bb53ccd3e5e5fd0b9bb309a1d0d44a8dfa590ec070678` 与 `3f38c842f5336d9b691e04030d432651f297449f42dc203dae8259ea9ac7f76b`。原型本轮是单进程共享池、不同路径。多进程、同路径冲突和异常恢复需独立验证。[并发补池及阶段耗时](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-ticket-concurrent-refill)

### 将补池合入目录发布事务

320–322 对照独立后台补池与合并补池。后者在一条 SQL 中发布当前对象并补 8 条记录，收到同步提交确认后才交付新记录。两侧维持低水位 16 与现有两个 SDK 写入。四个 worker，单并发使用一个客户端，并发 8 使用八个客户端。三轮共 2,304 次 4 MiB 逐字节和描述符校验通过，无空池。合并组每轮四次用重复 Generation 触发事务失败，验证对象指针、已发布标记和新预留记录均未部分落库。

321、322 在每窗做相同 SDK 预热，分别按 B/A/A/B 与 A/B/B/A 运行，读取同一隔离 PostgreSQL 的 `pg_stat_wal`。单并发每 64 笔的实际 WAL 同步在四组配对中均从 70 次降至 64 次。并发 8 每 128 笔的 WAL 同步分别为 67→74、65→59、77→61、63→62，独立写事务则每窗从 142 降至 128。

两轮单并发的逐窗 p95 差值为 +1.570、−1.554、−22.628、−1.498 ms，方向未在每个配对中复现。最大差值对应后台首窗 p95 31.204 ms，其中同一请求 SDK 26.125 ms、目录发布 4.999 ms。并发 8 四对分别为 +1.178、−0.068、−2.294、+0.274 ms，合并 p95 13.437 ms，后台为 13.034 ms。320 的合并先导窗还出现 40.811 ms 单并发写，其中目录发布 35.285 ms。保留后台补池作为诊断基线。正式 PR 仍用其原有目录，当前实测不覆盖可上线替换或同窗 Mooncake 对照。

天梯收据分别位于 `/home/worktrees/kas-ticket-commit320/check`、`/home/worktrees/kas-ticket-commit321/check`、`/home/worktrees/kas-ticket-commit322/check`，均为 `verify=0 cleanup=0`。两次预热对照经 `compare.py` 逐字节重算一致，322 证据清单覆盖合并归约与 321 清单，SHA-256 为 `09a226082964347a769f1a47585b579e113f8b132084e159566345add73cb0d6`。[发布与补池合并对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-ticket-commit-refill)

### 4 MiB 载荷与小描述符的 SDK 批量申请

313 用 PR `b2dda45` 的无载荷校验格式构造 170 字节描述符，在天梯沿用相同 SDK 和一个真实元戎 worker。现有方式单独 `Create` 4 MiB，再并行 `Set(Buffer)` 和 `Set(StringView)`。候选一次 `MCreate` 申请载荷和描述符，随后仍用两次独立 `Set(Buffer)`。48 对交替顺序，正式 SDK 路径和候选共计 192 次独立客户端字节对比通过。候选 48 个描述符与所有载荷都匹配 worker 共享 memfd。发布前及放弃预分配后检查 key 不可见。

准备 p95 为现有／候选 3.814／3.808 ms，发布 p95 为 0.682／0.608 ms，逐请求合计的 p50 为 1.450／1.495 ms、p95 为 4.626／4.265 ms。合计 p95 的配对差区间为 [−0.494, +0.367] ms，现有单并发端到端差距仍需优化。此诊断计时只覆盖 SDK 准备和发布，未纳入同步目录提交或两阶段重叠。保留现有 PR 路径。

首次预检沿用了旧启动器的根路径，在启动服务前退出。修正后，天梯 `/home/worktrees/kas-sdk-mixed313-retry` 的终态为 `verify=0` 和 `startup=0 probe=0 cleanup=0`。输入、结果、证据清单均可核验，归约逐字节复算一致。证据清单 SHA-256 为 `4b4d7e625e92bd527c9f2e5204d217bef6d695363d3f53f6f616708df677c8e0`。[混合批量申请结果](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-sdk-mixed-mcreate)

### 复用已有目录命名空间

315 基于 PR `b2dda45` 把目录 `Open` 的命名空间查找与缺失时注册放进一条 SQL。已有命名空间跳过 `INSERT`，两次同步 Put 提交和数据格式保持原样。首次并发注册如果输掉唯一键竞争，在新语句快照查找已提交 ID。候选只改目录实现和对应回归两个已有路径，独立分支为 `codex/yuanrong-pr300-catalog-namespace-open`，提交 `9f5e057`。

天梯 PostgreSQL 16.15 上，真实数据库与 SDK 标签的模块 race 均通过。并发首建测试先确认等待另一个事务提交，再核对复用同一 ID，独立重复 10 轮通过。四窗按 A/B/B/A 在同一 PostgreSQL 重开已有命名空间，各 48 次，使用 8 条空闲连接和通用计划。基线两个窗口各使序列推进 48 次，候选均为 0。`Open` 合并窗口 p50/p95 为 23.193/27.357 → 22.468/27.315 ms，按窗口内重采样的 p50 和 p95 差值区间分别为 [−1.926, +1.473]、[−1.288, +0.688] ms。这个实验计量连接初始化，不包含 Put。候选保留独立分支。

天梯 `/home/worktrees/kas-catalog-namespace315` 的常规和原生 race 终态均为 `verify=0 cleanup=0`，结果复算逐字节一致。结果和原生清单 SHA-256 分别为 `980baf1fd702d9cc4db3820fedcc7f18800ee11b2e57803590258fef23b8f49c` 和 `7caaffa267518986a5286d58533228315e9ab6fb2207e0ba86c060c484a2c401`。[目录初始化验证](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-catalog-namespace-open)

### 公共 Put 的共享缓冲填充与目录分段

323、324 使用 PR 同树 `4e76a6e` 的公开 `Store.Put`、四个 worker，同侧各窗测 64 笔单并发和 128 笔并发 8，分别按并行／串行／串行／并行和相反顺序。只在诊断工作树切换已有并行预触页和 SDK `MemoryCopy`，两侧都申请同一种共享缓冲并保留两次目录同步提交。1,536 笔均由独立客户端逐字节读回。按真实载荷 key 将每笔 API 与 native Create、fill、Set 对齐。323 首次构建的探针包装未正确写入，修正后重新构建并在服务启动后完成四窗。

四个并行单并发窗的填充 p95 为 1.801–3.993 ms，四个串行窗为 6.485–8.973 ms。并行模式保留 C1 优势，C8 受原有并行槽限制，仍有一部分请求走 SDK 回退路径。323 首个并行 C1 窗，辅助线程的预触页 p95 为 3.219 ms、memcpy 为 0.359 ms、开始运行前等待为 0.199 ms，主线程预触页 p95 为 3.243 ms。以上各项单独取分位数。Create 和 SDK Set 在这些 C1 窗的 p95 分别为 0.625–0.721、1.078–1.206 ms。

324 给同请求加目录时序。并行 C8 一窗的 p95 请求为 44.444 ms，其中目录发布 38.141 ms、准入 5.236 ms、放行后的 SDK 关键段 0.758 ms。串行 C8 另一窗的 p95 请求为 32.483 ms，其中目录准入 26.299 ms、发布 4.731 ms、放行后 SDK 1.171 ms。缓冲创建与填充可和准入重叠，不能把单阶段时延直接拆加。两轮没有改动正式源码或正式 Mooncake 矩阵。

天梯收据位于 `/home/worktrees/kas-sdk-copy323/check` 和 `/home/worktrees/kas-sdk-copy324/check`，均为 `verify=0 cleanup=0`。归约逐字节重放一致，证据清单 SHA-256 分别为 `8305fd5e364b0e7cae57abfa9ef3fc971106d579ebe951deb86d403fe42fc10c` 和 `451153dcc517da3b4e582b3bb0c14308fcc9be4b10b577628e883342949e50d6`。[公开 Put 的 SDK 与目录分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-put-copy-phases)

### 在发布事务内转移写租约

325 从 PR 同树提取实际目录 SQL。在一个隐式同步事务内发布对象，将对象独占锁与命名空间共享锁转为事务持有，再释放原会话锁，省掉发布后的独立解锁请求。独立连接在提交前尝试对象读锁和命名空间删除锁均失败，提交后看到新指针并可取得两把锁。回滚时保留旧状态且无锁泄漏。不完整库存仍保持会话租约以便正常清理。96 组均以六种顺序平衡比较。现有串行、旧的批量提交、事务锁方案的目录 p95 分别为 5.154、6.044、4.174 ms。新方案相对串行差值区间为 [−4.110, +0.839] ms。

326 在四个真实 worker 上以 A/B/B/A、B/A/A/B 比较公开 4 MiB Put，SDK 和两次同步目录提交保持一致。1,536 次独立客户端逐字节读回通过。单并发四个配对的 p95 差值均为负，依次为 −6.846、−0.886、−0.497、−3.039 ms。合并样本 p95 为原路径 12.202 ms、事务锁方案 10.555 ms。并发 8 的逐窗差值为 +45.415、−55.571、−35.889、+31.361 ms，尾延迟仍需同窗复验。本轮比较两个元戎路径，未重跑同期 Mooncake。

327 将候选整理为独立 KASandbox 提交 `3f36ace`，只改三个已有文件。真实 PostgreSQL 普通和原生 SDK race 均通过，终态均为 `verify=0 cleanup=0`。测试覆盖不完整库存可重试、成功后结束写租约以及新连接能在旧会话归还前读取提交结果。325、326、327 的证据清单 SHA-256 分别为 `a21a36d350203c611448c5a3fa0ef4c6ac7f52d8fdd5089535aab1950a99112a`、`fed713d9313f0d561d9d06e3a754da65d048eb0e7a69985b28b48bd453f4d5f3`、`3606c575dda60a131f01a5cd7f3f4aa59094e680eaabe1216716111cd1d5822a`。正式 PR 仍保留原路径，独立候选需要同窗 Mooncake 与 Guest 复验。[候选提交](https://gitcode.com/yche-huawei/KASandbox/commit/3f36ace) [同节点验证](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-catalog-transaction-lease)

328 通过仓库公开验证入口，在四实例下按 `b2dda45 / 3f36ace / 3f36ace / b2dda45` 比较两种元戎和各自同窗 Mooncake。各侧固定 8 CPU、24 GiB 服务内存与 12 GiB 缓存容量。保持本机 IPC、无压缩和无可选载荷校验，元戎目录 2 CPU、8 条空闲连接、XFS 和同步提交。3,456 次 4 MiB 字节校验通过，端点顺序与每窗资源已核对。

| 4 MiB Put | 元戎基线 p95 | 元戎候选 p95 | 同窗 Mooncake p95 | 候选减同窗 Mooncake 的 p95 配对区间 |
| --- | ---: | ---: | ---: | ---: |
| C1 首波 | 15.33 ms | 18.13 ms | 15.38 ms | [+1.30, +17.35] ms |
| C1 复用 | 10.27 ms | 12.32 ms | 9.78 ms | [−1.99, +9.02] ms |
| C8 首波 | 21.74 ms | 24.59 ms | 31.87 ms | [−9.98, −2.98] ms |
| C8 复用 | 15.92 ms | 17.72 ms | 24.21 ms | [−10.66, +7.47] ms |

C1 首波两个候选窗的元戎 p95 分别为 17.78、19.55 ms，基线窗为 14.65、15.33 ms。扣除 Mooncake 同期变化的候选减基线区间为 [+1.48, +17.23] ms，保留 PR 原路径。C8 复用吞吐 p50 为基线元戎、候选元戎、同期 Mooncake 2,304.2、2,380.5、1,658.2 MiB/s。候选新增发布语句没有加入这版的空闲连接计划预热，是否解释首波退化需另测。天梯目录 `/home/worktrees/kas-formal-handoff328/bench` 终态为 `verify=0`，归约逐字节重放一致。结果清单 SHA-256 为 `7b1aaab8557a66c374f2125860be13ede6f2bd6726302e0ca76adc890603bd49`。[同窗 Mooncake 对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-catalog-transaction-lease-formal)

329 用候选 `3f36ace` 构建并核对编排器实际模块绑定，ELF SHA-256 为 `915e2a90a8b73a322f7dd2d1e5a3c60640c5e96cf723e8d1498d0a2a7d3fba32`。330 用同一 ELF、仓库验证器 `9391b77` 和固定 E2B SDK 2.50.0 跑 `start.sh --skip-install test-e2e --all`。116/116 全部通过，53 项资源清理，观测 72 个 Firecracker 进程和 16 个 worker 与编排器 SDK 的共享 memfd 匹配。原前端、配置和编排 ELF 已恢复，候选后端和独立 PostgreSQL 已退出。构建、全量验收分别在天梯 `/home/worktrees/kas-guest-handoff-build329` 和 `/home/worktrees/kas-full-guest330-handoff`。330 终态为 `verify=0 cleanup=0`，证据清单 SHA-256 为 `70cbeba083a3e5e1cf8cea872e80da714dcf58f9f3174631c2f140de4c396134`。功能运行未采集正式 Guest 双后端性能。

331 在候选 `91fbfb1` 将发布并转移写租约的语句加入已有连接计划预热。只改两个已有文件。真实 PostgreSQL 使用 `EXPLAIN` 生成通用计划，验证连接准备 7 条语句、没有 advisory lock、命名空间没有对象。专项 race 重复 10 次通过，普通和原生 SDK race 均通过。候选推送到原独立分支，保留 `3f36ace` 提交。天梯 `/home/worktrees/kas-warm-handoff331` 的常规、原生收据清单 SHA-256 分别为 `2805e2f45542bc6059e0a3ce78d4c827dc706377b812c2017f6de57da0ec5992`、`5c26753e24db9f12fd623bf191a9f04584d176f34cad2869d2d96f2ef02d75d8`。

332 沿用 328 的四实例、公共入口、连接和持久性配置，按 PR 基线、未预热、预热、预热、未预热、PR 基线六窗重部署。两侧共 5,184 次 4 MiB 字节校验通过。归约逐字节复算一致。p95 如下，单位为 ms，Mooncake 取预热候选同窗。

| 4 MiB Put | 元戎 PR 基线 | 元戎未预热 | 元戎预热后 | 同窗 Mooncake | 预热元戎减同期 Mooncake 区间 |
| --- | ---: | ---: | ---: | ---: | ---: |
| C1 首波 | 16.88 | 17.82 | 15.89 | 15.77 | [−13.48, +12.29] |
| C1 复用 | 10.31 | 10.28 | 10.18 | 9.99 | [−15.82, +19.76] |
| C8 首波 | 21.26 | 23.63 | 21.25 | 29.79 | [−21.13, −5.41] |
| C8 复用 | 17.11 | 16.97 | 15.77 | 21.53 | [−7.32, −3.81] |

单并发启动至就绪加首波的 p95 为 PR 基线 389.77、未预热 391.36、预热 408.94、同期 Mooncake 713.14 ms。扣除 Mooncake 同期变化后，C1 首波预热减未预热的 p95 差值区间为 [−16.23, +9.36] ms。C8 复用吞吐 p50 为候选 2,305.9 MiB/s、同窗 Mooncake 1,792.1 MiB/s。单并发点估计接近，区间仍不足以验收不劣化，PR 保留 `b2dda45`。天梯 `/home/worktrees/kas-warm-handoff332/bench` 终态 `verify=0`，结果清单 SHA-256 为 `3a56e04422396703b3d211752565249b516960b0d03818766c4bc45b8c66b005`。[发布计划预热六窗](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-catalog-transaction-lease-warm)

### 333 单并发八窗复验

基线为 `b2dda45`，发布计划预热候选为 `91fbfb1`。八次独立重部署，按基线、候选、候选、基线、候选、基线、基线、候选运行。每侧都是 4 个数据实例、8 CPU、24 GiB 服务内存与 12 GiB 缓存容量。元戎保留 XFS WAL、同步提交和 8 条空闲目录连接。两侧共 1,536 次 4 MiB 写后逐字节读回通过。每版每侧每阶段有 192 条样本。

| 4 MiB Put p95（ms） | 元戎 PR 基线 | 同窗 Mooncake | 预热元戎 | 同窗 Mooncake | 候选减同窗 Mooncake 的 95% 区间 | 候选相对 PR 的调整后 95% 区间 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| C1 首波 | 16.35 | 15.64 | 15.95 | 15.36 | [−3.70, +1.64] | [−4.99, +6.28] |
| C1 复用 | 10.36 | 10.24 | 10.89 | 9.85 | [−1.60, +1.78] | [−1.22, +9.05] |

基线元戎 / 同窗 Mooncake / 预热元戎 / 同窗 Mooncake 的启动至就绪加首 Put p95 分别为 400.42 / 813.58 / 401.58 / 764.21 ms。同时报告候选减候选同窗 Mooncake，以及扣除 Mooncake 同期变化后候选减 PR 基线的 95% 配对区间。按部署窗配对，再在窗内按端点和执行顺序分层重采样。两档均有 3 个候选窗的元戎 p95 落后，首波与复用的合并差值分别为 +0.59 和 +1.03 ms，两个 95% 区间均跨零。候选仍未通过单并发不劣化验收。正式 PR 源为 `b2dda45`。天梯 `/home/worktrees/kas-warm-c1-333/bench` 终态 `verify=0`，输入和结果清单已核验，归约逐字节复算一致。结果清单 SHA-256 为 `634781269b6326fd77ea1534e42fc141c37cdb9fe824dee4bac550d06dd2929c`，汇总 SHA-256 为 `d3f0cdf9248fa6665f4e5d59272532afc93f430280b4f65807a19393198d1c5b`。[单并发复验](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-catalog-transaction-lease-eight-windows)

四个候选窗的 PostgreSQL 分别执行 260、264、261、261 次 WAL 同步，共 1,046 次、累计 2,980.95 ms。四个基线窗共 1,043 次、2,955.28 ms。这是整个采样窗计数，包含准备和读回相关背景活动，只用于确认目录写入负载相当。首波 Put p50 为候选 12.05 ms、同窗 Mooncake 14.47 ms；复用 p50 为 8.62 / 8.61 ms。差距集中在尾部，仍沿用已有逐请求诊断定位目录同步和共享缓冲准备。

站点提交 `4048082` 已发布汇总和逐窗 ECharts。公网新增章节 SHA-256 为 `fe287efcbcb169d553299d44e75c51569abfa31345a911281f31c723ee329d06`。Chrome 在 1440、900 和 390 像素下均通过首波、复用切换与红绿核对。

334 构建 `91fbfb1` 的实际编排器 ELF，SHA-256 为 `b45574355b2b70ec37b8077454ac68a6a6f7d4026adf65153c422730266a7a28`。335 用该 ELF、仓库验证器 `9391b77` 和 E2B SDK 2.50.0 跑完 `start.sh --skip-install test-e2e --all`，116/116 通过，53 项资源清理完成。捕获 68 个实际运行 Firecracker 进程、16 个 worker 与编排器 SDK 的共享 memfd 匹配。原前端已恢复，隔离的后端及 PostgreSQL 已退出。这轮是功能与共享内存验证。天梯工作目录分别为 `/home/worktrees/kas-warm-guest-build334` 和 `/home/worktrees/kas-full-guest335-warm`。335 的终态为 `verify=0 cleanup=0`，含原始验证结果的证据清单 SHA-256 为 `8a19d33958baf304d28bf5991d591d2f98918f0646717631f48a81e6558b89d9`。

### 单独改变 WAL 介质的性能上限

310 使用 PR 同树 `4e76a6e`、同一 ELF 和正式端点平衡调度器。四窗以 XFS／tmpfs／tmpfs／XFS 放置 PostgreSQL 的 `pg_wal`，实际挂载逐窗核对。PostgreSQL 数据目录保持 `/home` XFS，两侧各 4 个数据实例和 8 CPU / 24 GiB / 12 GiB，目录仍为 2 CPU。同步提交、fsync、完整页写、fdatasync 和其他工作负载参数相同，共 2,304 次写后逐字节正确。tmpfs 是易失介质，该对照用于隔离介质成本。

| 4 MiB Put p95（ms） | 元戎 WAL 在 XFS | 元戎 WAL 在 tmpfs | 候选同期 Mooncake |
| --- | ---: | ---: | ---: |
| 单并发首波 | 15.68 | 8.42 | 15.23 |
| 单并发复用 | 10.07 | 7.29 | 9.56 |
| 并发 8 首波 | 22.19 | 13.05 | 28.90 |
| 并发 8 复用 | 16.84 | 9.40 | 23.72 |

WAL 同步累计耗时逐窗为 783.49、1.68、1.78、743.42 ms，对应 277、639、637、274 次调用。元戎自身首波 C1 p95 变化区间为 [−9.57, −7.02] ms、复用为 [−3.39, −1.56] ms。扣除同期 Mooncake 的跨窗波动后，配对区间均跨零。并发 8 复用吞吐 p50 为 2,277.14 → 3,595.21 MiB/s。该实验将在线同步 I/O 的改善上限落实到实际 Put，正式 PR 仍采用 XFS 持久 WAL。天梯仅看到一块有容量的宿主块设备 `sda`，根、`/home` 两逻辑卷共用该设备，暂无独立持久介质的等价复跑。

天梯 `/home/worktrees/kas-wal-media310/bench` 的主终态 `verify=0`，结果清单 SHA-256 为 `ecda2327c8e44634d62975001a7e1a473da841b5e11a72df49a747915f621560`，`summary.json` 为 `977ea83e56074d708cd77e922b4cc6a682ac3aceded81923cd95881ea3a17857`。两份临时 WAL 目录与后端均已清退。[WAL 介质对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-wal-medium)

### PR 源分支的快进记录

以 PR #300 的原源 `54e5d8b` 新建独立分支，先合并社区 `2f77ac2` 得到 `f69be72`，再逐一引入九个性能与验证提交并记录原提交。结果 `b2dda45ae60bffc688a62da19aa50991833a6034` 已推送到 yche 的独立分支。原 PR 源提交和社区主线均为其祖先。已普通快进 `codex/yuanrong-core-kas`，GitCode `refs/merge-requests/300/head` 已同步。

候选的完整源码树 `9274c2c58ca59e9342f565642ee17dff649a49a8` 与实测 `4e76a6e` 相同，`git diff --exit-code 4e76a6e b2dda45` 通过。社区基线上的评审仍是 29 个文件、+9,250 / −3 行。相对合并后的 PR，功能和验证只改七个既有文件、+536 / −71 行，分别涉及目录及其验证、native SDK、文件上传及其验证。同步上传与单并发复用 Put 的尾延迟仍待验收。[yche 快进候选](https://gitcode.com/yche-huawei/KASandbox/tree/codex/yuanrong-pr300-inventory-fast-forward) [已发布的文件职责](https://yche.me/ops/kasandbox-pr258-split-20261129.html#inventory-fast-forward)

用 `git diff --numstat f69be72..b2dda45` 可复核性能增量。目录两文件 +171 / −51 行，SDK 两文件 +33 / −13 行，文件上传一文件 +77 / −4 行，两个测试文件 +255 / −3 行。沿 `StoreFile`、`AcquireWithParts`、`PutWithBufferAfterCommit`、`Publish` 检视首次登记、缓冲发布和 generation 切换。差异中的 schema、Go 依赖和部署路径集合为空。[七个文件的职责](https://yche.me/ops/kasandbox-pr258-split-20261129.html#inventory-candidate-review)

### 社区主线 49bebbb 上的分层评审

核心 `3b3e4f1` 合入最新社区主线 `49bebbb`，保留旧核心系列 `dca808e` 的历史。部署 `77dd17e` 在其上逐个重放两条部署提交，保留来源记录。核心相对主线仍改 24 个文件，部署相对核心改 5 个文件。合并树为 `546e298ed8d6bc034ac9a1a660f8f6660d53dc59`，与 PR 源 `b2dda45` 在全部 29 个 PR 路径逐字节一致。社区主线的另外 19 个文件由上游提交带入。PR 源仍是原实测提交，此评审栈尚未全量复跑。[核心层](https://gitcode.com/yche-huawei/KASandbox/tree/codex/yuanrong-pr300-core-49bebbb) [部署层](https://gitcode.com/yche-huawei/KASandbox/tree/codex/yuanrong-pr300-deployment-49bebbb)

核对社区主线与最近运行的 116 项验证器 `9391b77`，全量入口仍是 `start.sh --skip-install test-e2e --all`。验证器另含两处本地文件的修正，覆盖暂停恢复参数与过期前查询测试资源。已有 116 项收据对应带这两处修正的验证器。

基于同一社区主线准备了独立验证器分支 `e5a48ff`，逐个保留前述三条夹具修正，只改验证器两个文件。已核对整个 `e2b-scripts` 子树与 116/116 实跑的 `9391b77` 一致。此分支用于在新主线上复现同一验收入口，等待天梯恢复连接后执行。[验证器分支](https://gitcode.com/yche-huawei/KASandbox/tree/codex/yuanrong-pr300-validator-49bebbb)

### 提前执行发布 SQL 的收益上限复算

使用 297 的同请求跨度。以 SDK 放行为起点，取载荷和描述符两个确认的较晚时间。假设目录发布的非提交部分可以与这段重叠，保留两次同步提交和所有 SDK 确认，同时忽略显式拆分事务可能新增的往返。按实际端点与先跑顺序分层重采样，比较模型 p95 与同窗 Mooncake。该复算用于决定是否值得另做事务原型，目前没有复算结果。

```bash
ssh tiantiyun-80c128g 'set -e; cd /home/worktrees/kas-c1-executor-finish297; test "$(cat terminal)" = verify=0; sha256sum --quiet -c results.sha256; python3 -B - .' < rfc/2026-11-29-kasandbox-yuanrong-split/c1-put-publication-overlap-bound.py
```

用已保存的 249 Guest 分段汇总补做同一类上限检查。四对、24 次读回、8 个快照和 48 个制品的原收据为 PASS。元戎四次均由 `memfile-body` 最后完成，同步上传分别为 45.595、40.610、38.276、44.176 ms。按每个制品实际 `close` 结束时刻，分别减去 `native.manifest_put` 和 `publish` 中较短的一段，再取六个制品中最晚结束的时刻。假设该段可以完全重叠，上传可省 0.331–0.571 ms；相同模型下把整个目录发布归零，可省 2.639–4.887 ms。前者支持降低此方向的 Guest 优化优先级，后者仅用于估算，包含实际仍需保留的同步提交。四对属于带探针窗口，单并发缓存和正式 Guest 40 对继续使用各自原始成绩。复算输入 `summary-stages.json` SHA-256 为 `6fece1bb6f5ee58385944ff5de36506cb3d169c59b982c8fbfdffbc96a30089f`。[Guest 分段与设备归因](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-disk-io)

## 当前文件范围

原 #258 的 `31bc202` 以 `7e8d1b8` 为基线，涉及 96 个文件，其中 `packages/` 68 个、`tests/` 16 个、`migrate-tool/` 7 个、`docs/` 1 个和根目录 4 个。#300 按更新后的社区基线保留独立模块、部署和单测入口。编排器的薄接入和性能验证在各自工作区维护。

以社区 `199dcfb` 为基线，用 `git diff --numstat` 统计 PR `54e5d8b`、首分片候选 `f24ce0d` 和并行预热候选 `539af5f`。三版的路径集合完全一致。

| 职责 | 文件数 | PR 增加行 | 首分片候选增加行 | 并行预热候选增加行 |
| --- | ---: | ---: | ---: | ---: |
| 事务、锁和 schema | 3 | 1,186 | 1,282 | 1,297 |
| SDK 及 C ABI | 5 | 1,341 | 1,361 | 1,361 |
| 文件 API、读写、分片和格式 | 6 | 2,140 | 2,206 | 2,206 |
| 模块测试 | 5 | 3,726 | 3,939 | 3,943 |
| 模块 README、go.mod、go.sum | 3 | 132 | 132 | 132 |
| #299 合入的部署说明、环境和 Helm | 5 | 245 | 245 | 245 |
| 仓库说明与单测入口 | 2 | 15 | 15 | 15 |
| **合计** | **29** | **8,785** | **9,180** | **9,199** |

三版各删除 3 行单测入口逻辑。两个候选相对 PR 各变更 7 个已有文件，分别位于事务目录、SDK 写缓冲、文件上传和对应测试。并行预热相对首分片候选净增 19 行，集中在连接计划预热和相应测试。模块内的 16 行 `storage-yr/go.sum` 用于独立依赖校验。Consumer 继续通过外置 modfile 绑定 KAS 独立模块，产品 `packages/` 路径差异为零。

社区主线更新至 `2f77ac2` 后，独立 worktree 将候选重放为 `a3cf5551c591eace7bf3ff51d56bc994b94a5f5d`。上游只动 `cri-multiplex` 的四个文件。两版相对各自基线的二进制 diff 逐字节相同，31 个非合并补丁 range-diff 等价，合计保留 35 个提交。候选模块树仍为 `fe60744af6727fc16634ed5cfba25ac0d04cbd45`。现有性能收据仍标注实际构建的 `3844438`。[最新 yche 重放分支](https://gitcode.com/yche-huawei/KASandbox/tree/codex/yuanrong-pr300-perf-rebase-2f77ac2)

性能重放版 `66ed085...3844438` 共 29 个路径、+9,200 / −3 行。相比 `5990416`，七个性能提交加一个同步合并只修改七个已有文件，+477 / −62 行。

| 职责 | 文件 | 相对重放基线增 / 删 |
| --- | --- | ---: |
| 持久目录 | `catalog/postgres.go`、`catalog/session.go` | +158 / −46 |
| SDK 共享缓冲 | `native/backend.go`、`native/native.go` | +33 / −13 |
| 文件写入 | `upload.go` | +69 / −3 |
| 回归测试 | `catalog/catalog_test.go`、`upload_test.go` | +217 / 0 |

两版的 `storage-yr/go.mod` 和 `storage-yr/go.sum` 逐字相同。16 条摘要分别对应 8 个直接或传递依赖的模块内容与 go.mod。验证器给消费端外置 modfile 加本地路径替换，用于精确绑定待测 worktree。

从 KASandbox 仓核对审查范围和正式验证归属。以下四个 Git tree 应相同，返回 `9e5b335ac4f16cfc25611a15ed85964d7b08fe99`。

```bash
git ls-remote yche refs/heads/codex/yuanrong-core-kas
git diff --name-only 7e8d1b8...31bc202
git diff --name-only 199dcfb...54e5d8b
git rev-parse 54e5d8b:storage-yr 0b3eaf5:storage-yr 3dbdafa:storage-yr 3bd5a27:storage-yr
```

| 验证 | Git 来源 | 读取收据 |
| --- | --- | --- |
| 单测、真实 PostgreSQL、SDK race、部署 | `0b3eaf5` | 天梯 `/home/worktrees/kyrmeta29/rebase118` |
| 1/2/4 实例缓存读写 | `0b3eaf5` | 天梯 `/var/tmp/kas-scale124/matrix-retry` |
| 40 对 Guest 性能 | `3dbdafa` | 天梯 `/home/worktrees/kyrmeta29/guest119-root-xfs` |
| Guest 功能 116/116、资源回收 53/53 | `3bd5a27` | 天梯 `/var/tmp/kas-full-guest137` |
| 冷读/冷写扩大样本候选 | `54e5d8b`、`5ac7deb` | 天梯 `/var/tmp/kas-idle-target164/bench` |
| 目录解锁预生成候选 | `5ac7deb`、`f624235` | 天梯 `/home/worktrees/kas-warm-unlock166/bench` |
| 目录解锁候选 Guest | `54e5d8b`、`f624235` | 天梯 `/home/worktrees/kyrmeta29/guest168-catalog-unlock` |
| 写入准入合批缓存四窗 | `f624235`、`9507804` | 天梯 `/home/worktrees/kas-catalog-admission172/bench` |
| 写入准入合批 Guest 40 对 | `f624235`、`9507804` | 天梯 `/home/worktrees/kyrmeta29/guest174-batched-admission` |

正式四实例缓存对照中，并发 8 复用的 4 MiB Put p95 元戎 / Mooncake 为 15.82 / 22.73 ms，4 MiB 整读为 14.42 / 32.42 ms，16 MiB 文件写为 36.40 / 107.63 ms。正式 Guest 复用编排器恢复 p95 为 1,452.45 / 1,463.93 ms，快照 API 为 1,755.74 / 1,824.90 ms，同步上传为 212.91 / 102.00 ms。冷写、复用结果与候选阶段划分见 [缓存正式矩阵](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-rebased-cache-n124) 和 [Guest 正式配对](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-borrowed-blob)。

## 复算扩大样本的原始读写数据

下面入口只读取现有收据。它先校验结果清单，再由归约器逐窗核对原始样本哈希、四份后端退出收据、字节验证及配对顺序，按每窗和后端先后顺序分层复算。终态为 `verify=0`，复算产物与正式汇总应逐字节一致。

```bash
ssh tiantiyun-80c128g 'bash -s' <<'REMOTE'
set -euo pipefail
cd /var/tmp/kas-idle-target164/bench
test "$(cat terminal)" = verify=0
sha256sum -c scripts.sha256
sha256sum -c results.sha256
python3 -B reduce.py | cmp - summary.json
REMOTE
```

重新采样使用新的运行目录与两个同资源后端。扩大样本窗用已固定的验证入口 `b2accdd5da8089286258a155acec013a9d1edd07` 和现有固定 driver 包装器，以每窗 48 对、种子 258、16 MiB 校验输入跑 `blob_write_to` 的 32 KiB / C8 与 `blob_put` 的 4 MiB / C1。每侧配置 4 个数据实例、12 GiB 载荷容量和 8 CPU / 24 GiB 额度，元戎目录占 2 CPU。采用两条空闲目录连接、通用计划、`cache_statement` 和同步持久化，FD 预扩容为 0，关闭压缩与可选载荷校验。各窗的端点、二进制、样本参数和回收收据从该试次 `window.json`、两个结果目录的 `build.json` 与 `config.json` 核对。每个窗都记录首波 API、客户端启动加首波和连接复用。完整步骤与数据见 [扩大样本对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-idle-targeted-parity) 和 [验证记录](provider-bench/README.md)。

复算写入准入合批四窗时，把上面的运行目录替换为 `/home/worktrees/kas-catalog-admission172/bench`。保留 `f624235 / 9507804 / 9507804 / f624235` 顺序，配置与样本规模相同。预期汇总 SHA-256 为 `7d569dc3e5569ee615cb4a6a708fe8f403abe83ae2b2081e59f1fd161ce477b2`。[目录写入准入合批](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-catalog-batched-admission)

## 复算 Guest 端到端分段

本轮每侧一个数据实例及 12 GiB 载荷容量，以 `54e5d8b / f624235 / f624235 / 54e5d8b` 为一块，重复四块，交替两个存储后端的先后。固定 24 个输入制品与 4 MiB Guest 校验文件，元戎同步提交开启、2 条空闲目录连接、`force_generic_plan`、`cache_statement`、客户端 FD 预扩容 0。两版使用同一消费端，外置 modfile 绑定各自的 KAS 模块。裸构建采集了通用跨度，原上传归约收据为 `reduce=1`。从工作台根目录运行独立归约，直接读取天梯上的原始数据。

```bash
run=/home/worktrees/kyrmeta29/guest168-catalog-unlock
logs=/home/worktrees/kas-owned-yr-guest-20261129/run-01/runtime/data
proof=$(mktemp -d)
ssh tiantiyun-80c128g "cd '$run' && sha256sum -c scripts.sha256"
ssh tiantiyun-80c128g "python3 -B - '$run' '$logs'" \
  < scripts/analysis/perf/kas_guest168_checkpoint_comparison.py > "$proof/checkpoint-comparison.json"
scp "tiantiyun-80c128g:$run/summary.json" "$proof/"
python3 -B scripts/analysis/perf/kas_guest_request_phases.py --checkpoint-only "$proof" > "$proof/request-phases.json"
shasum -a 256 "$proof/"{checkpoint-comparison,request-phases}.json
```

归约产物 SHA-256 分别应为 `b99e2dcbd48ad16987ee1691537c03f0325cdef705a141f739231ba147ed6e6d` 与 `618303ec6d16ad4d043b9d48b2e2ef6610a962c27cf3fb3cadbf46279881a3dc`。按组号和后端匹配，校验同一请求的阶段加总。envd 就绪至 handler 返回覆盖上传及前端控制流程。配置、校验范围和读写数据见 [Guest 独立复验](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-unlock-plans)。

同步上传补测使用相同的两版 KAS 模块和同一套编排器上传跨度。每版 4 对，统计按版本和后端分组。采集器保留同步上传和六个制品的名称，省略了单独完成通知的名称。复算保留顺序、读回、范围、原始跨度及唯一 Checkpoint 匹配校验。

```bash
run=/home/worktrees/kyrmeta29/guest170-upload-spans
proof=$(mktemp -d)
ssh tiantiyun-80c128g '/usr/bin/bash -s' \
  < scripts/analysis/perf/kas_guest170_upload_replay.sh > "$proof/upload-phases.json"
scp "tiantiyun-80c128g:$run/summary.json" "$proof/"
python3 -B scripts/analysis/perf/kas_guest_request_phases.py "$proof" > "$proof/request-phases.json"
shasum -a 256 "$proof/"{upload-phases,request-phases}.json
```

复算固定 JSON 字段顺序。制品跨度 SHA-256 为 `aac6c31bb4e593ce74f6024718d6275a27f100085c331c1f2313a3206ae48fd6`，逐请求阶段归约为 `c18d9b1071473c46f11e6130575c308bf71923844c88d912f09ec4c532f8af70`。两次独立复算逐字节一致，与发布前归约的时序和统计相同。[同步上传补测](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-upload-spans)

准入合批的 40 对 Guest 全部完成，`f624235` 和 `9507804` 分别 20 对。每侧 1 个数据实例和 12 GiB，固定 24 个制品及 XFS 缓存。160 次恢复、80 次新快照回读、80 个试次缓存回收均通过，两版元戎的共享 memfd 映射均通过。下列命令从工作台根目录执行，两个主归约的输出应逐字节一致。

```bash
run=/home/worktrees/kyrmeta29/guest174-batched-admission
logs=/home/worktrees/kas-owned-yr-guest-20261129/run-01/runtime/data
proof=$(mktemp -d)
ssh tiantiyun-80c128g "cd '$run' && /usr/bin/bash -s -- '$logs'" <<'REMOTE'
set -euo pipefail
export PYTHONPATH=/home/worktrees/kyrmeta29/gpair6
test "$(cat terminal)" = 'bench=0 cleanup=0'
test "$(cat controller-terminal)" = reduce=0
sha256sum -c scripts.sha256
sha256sum -c results.sha256
sha256sum -c observer.sha256
python3 -B trace_upload.py . "$1" spans.jsonl | cmp - upload-phases.json
python3 -B compare-core.py | cmp - comparison.json
REMOTE
scp "tiantiyun-80c128g:$run/summary.json" "tiantiyun-80c128g:$run/upload-phases.json" "$proof/"
python3 -B scripts/analysis/perf/kas_guest_checkpoint_controls.py "$proof/summary.json" "$proof/upload-phases.json" > "$proof/control-phases.json"
ssh tiantiyun-80c128g "PYTHONPATH=/home/worktrees/kyrmeta29/gpair6 python3 -B - '$run' '$logs'" < scripts/analysis/perf/kas_guest174_device_context.py > "$proof/device-context.json"
shasum -a 256 "$proof/"{control-phases,device-context}.json
```

独立阶段收据 SHA-256 为 `fc582a96d7e548584c21772dbd5567651adf5ebac871ff0e9e86f6a6ba92b93e`，设备上下文为 `37ca5cbed3b0de1b0f5d221abef424b86e0747906639d830d8f17dfbc628ccd0`。`9507804` 与同期 Mooncake 的 p95（ms）为复用前端读回 1,541.81 / 1,639.17，快照 API 4,495.28 / 5,948.59，同步上传 376.42 / 210.59。上传 p50 为 49.16 / 88.42 ms。两版快照 API 的配对中位数比之比 1.017，95% 区间为 [0.754, 1.404]。

第 10 对中，元戎快照 API 多 3,403.82 ms，其中快照准备多 1,495.70 ms，本地元数据更新多 1,280.92 ms，同步上传多 284.05 ms。第 18 对是候选两侧上传 p95，元戎最后完成内存数据体，Mooncake 最后完成根文件系统数据体。整盘 `sda` 计数按实际时间重叠加权，分辨率为 1 秒。[部署、配对数据与分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-batched-admission)

### 复算预取元数据冷回读候选

两版都绑定 `9507804`。唯一开关控制同步写快照时把预取提示直接交给上传逻辑。两条路径使用相同的对象 key、写入选项和 `Blob.Put` 入口。直接路径将序列化结果交给 `Blob.Put`，原路径从本地元数据文件读取后再落同一入口。每版 8 对，任一后端的最近秩 p95 取本版该后端的最大值。实验使用中位数、原始配对及分段判断性能，32 次冷回读用于验证结果正确性。

```bash
run=/home/worktrees/kyrmeta29/guest176-prefetch-cold
proof=$(mktemp -d)
ssh tiantiyun-80c128g '/usr/bin/bash -s' \
  < scripts/analysis/perf/kas_guest176_cold_replay.sh > "$proof/cold-replay.json"
scp "tiantiyun-80c128g:$run/summary.json" "tiantiyun-80c128g:$run/upload-phases.json" "$proof/"
python3 -B scripts/analysis/perf/kas_guest_checkpoint_controls.py "$proof/summary.json" "$proof/upload-phases.json" > "$proof/control-phases.json"
shasum -a 256 "$proof/"{cold-replay,control-phases}.json
```

复算要求双后端退出和编排器恢复收据齐全、两版元戎的共享内存观察通过。每次快照用独立 XFS 空缓存就绪收据与对应的回收记录核对作用域，再把快照写入的 4 MiB 文件与实际恢复 SHA-256 核对。汇总单列冷回读时延，区分本地元数据更新、直接上传和回退。直接路径还要求从后端取回非空的预取块映射。

第 1 对元戎的 RPC 成功且冷回读正确。接收器记录了部分准备跨度，缺少该请求的 Checkpoint 根及上传跨度。需要单独复核正确性时，在上方 SSH 的 `/usr/bin/bash -s` 后加 `-- --correctness-only`。该入口核对完整功能收据，分段指标仍走独立归约。

有跨度缺失时，仍可从完整功能收据复算 16 对端到端时延。下列入口复用冻结的配对统计，并按实际收到的跨度单列同步上传和元数据阶段的样本数。试次运行期间可去除 `--complete`，独立核对已完成的冷回读记录和 trace 覆盖。

```bash
runtime=/home/worktrees/kas-owned-yr-guest-20261129/run-01/runtime
ssh tiantiyun-80c128g "PYTHONPATH=/home/worktrees/kyrmeta29/gpair6 python3 -B - '$run' '$runtime' --complete" \
  < scripts/analysis/perf/kas_guest176_control_audit.py > "$proof/e2e-with-trace-coverage.json"
```

176 完成 16 对、64 次原制品恢复、32 次空缓存回读、64 个试次缓存回收。两版共享 memfd 收据通过。终态为 `bench=0 cleanup=0`，原分段归约记录 `reduce=1`。独立归约复算了全部端到端时延，接收器共保留 26 个 Checkpoint 根。冷回读收据 SHA-256 为 `9ee657493869ea4d949da8fce2d631e3855e60024441a1b42ec56d831156b9da`，端到端与覆盖率为 `e76ef89458ce72af93e03b7ba1df4487796d38715caf5ea65a20563a9da7902f`。

直传组的元戎 / 同组 Mooncake 快照 API p50 为 1,399.41 / 1,145.34 ms，空缓存回读 p50 为 1,073.88 / 1,012.14 ms。收到的元戎元数据阶段中位数由本地更新 10.983 ms（5 次）降至直传 0.704 ms（7 次）。快照 API 配对中位数比之比为 1.112，95% 区间 [0.761, 1.227]。[冷回读实验与分段覆盖](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-prefetch-inline-cold)

后续试次在写入请求发起前记下 `spans.jsonl` 的字节偏移。快照 API 返回并写出快照收据后，调用 `scripts/analysis/perf/kas_guest_wait_checkpoint.py`，传入接收文件、该试次编排器日志、快照写入收据和偏移。它按源 sandbox 及 RPC 时间窗等候 14 个同 trace 的关键跨度，再切换到冷前端。等待在快照 API 和冷读取的计时区间之外。第 2 对两个后端的真实记录通过此核对，第 1 对元戎缺失的记录触发超时。第 2 对两侧都走直传并回读了 4 MiB，元戎和 Mooncake 分别取回 3,466 和 3,516 个预取块。

### 同次上传的文件、目录与 SDK 时延

40 对正式试验的第 14 和第 18 对从原始 trace 复核。同步上传之下保留了六个制品跨度。较早的实验曾在一个内存体上传中测得目录准入 81.11 ms，其中 WAL 锁等待 71.93 ms。该样本使用较早的 KAS 提交。[较早试验的逐请求归因](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-catalog-sdk-stages)

诊断构建沿用 `9507804` 和当前冷回读的两份编排器构建，补采两侧文件读取、上传槽和写入跨度。元戎还采目录取连接、准入提交、共享缓冲区准备、回调填充、SDK 发布和目录发布。Mooncake 采旧对象处理、分片写入和元数据发布。

天梯构建目录为 `/home/worktrees/kas-guest-storage-build177`，输入清单 SHA-256 为 `d2a16257d5dea145d921a58882f7219ff2809bdc744fc13f31aebdefc8836ac3`。采样目录为 `/home/worktrees/kyrmeta29/guest178-storage-boundaries`，脚本清单 SHA-256 为 `039749da6f2cfe75070921e4ce70d42b46cf237eec3dedc482019992c9ff2345`。两个控制器依序等待 176 完整功能、资源回收以及诊断构建验收，再开始 16 对诊断。每次切前端前验证六个制品和 Checkpoint 根已进入接收器。使用相同 24 个输入制品和 XFS 缓存，每侧一个数据实例及 12 GiB。

完成后用 `sha256sum -c results.sha256` 校验汇总，再以 `python3 -B reduce_storage.py . | cmp - storage-phases.json` 复算。它将各阶段按父子关系归到实际制品。并发分片的时间算区间并集，SDK 准备中的回调填充按同一父跨度扣除。各阶段仍可并行，解读时结合完成顺序。诊断延迟单列，正式对照仍采用 40 对无该探针的收据。

诊断构建通过并启动。第 1 对两侧的收据都在切前端前捕获了完整 Checkpoint 关键跨度。同步上传元戎 / Mooncake 为 203.30 / 74.27 ms，内存数据体为 203.02 / 74.02 ms。元戎内存数据体中，目录取连接 0.29 ms、准入 63.93 ms、发布 58.89 ms，取数分片的区间并集为 23.62 ms。这是带探针的一对请求，目录阶段还包含数据库执行、等待与提交确认。

`/home/worktrees/kyrmeta29/guest178-pg-wal` 记录临时 PostgreSQL 的 `XLogFlush`、WAL 锁等待、同线程 `fdatasync` 和 SQL 执行。附着清单列出启动票据与同名进程的 `/proc` 身份。归约按连接 PID、制品父子关系和单调时钟对齐。覆盖从第 4 对开始，第 1–3 对保留原来的目录跨度。第 5 对根文件系统体准入 15.01 ms，其中 WAL 锁等待 5.25 ms，共有 5.08 ms 与另一 PostgreSQL 进程的 WAL `fdatasync` 重叠。该对整体同步上传为 43.01 ms。

第 6 对从同一请求的原始跨度复核，两侧同步上传为元戎 267.15 ms、Mooncake 125.93 ms。元戎内存数据体最后完成，耗时 266.80 ms。准入 117.19 ms 中 WAL 锁等待 109.44 ms，和另一 PostgreSQL 进程的 `fdatasync` 重叠 109.13 ms。发布 54.92 ms 中，41.29 ms 在等待 WAL 锁，9.95 ms 在本连接执行 `fdatasync`。这些是带探针的逐请求时间。天梯根卷与 `/home` 由同一块 `sda` 提供空间。

178 完成 16 对。64 次原制品恢复、32 次新快照空缓存回读和 64 个试次缓存回收通过，两版元戎共享 memfd 通过。全部 32 次快照均有关键跨度，WAL 探针覆盖后 13 对。第 11 对同步上传为元戎 / Mooncake 434.62 / 70.07 ms。元戎内存体准入 262.97 ms，其中 WAL 锁等待 254.44 ms、SQL 执行 2.22 ms。发布段另等 WAL 锁 45.07 ms。独立复算的存储分段 SHA-256 为 `6efdf6d1d45efa6dffe0ca957634b20142358131edc28bb2a743b94888e65864`，WAL 分段为 `1598fe68260da0813ddd273308bd6676319d4cea0d1e36399fea26356f0c8138`。[逐试次图表与分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-storage-wal)

复算 `9507804` 的 8 对时，以 `storage-phases.json` 中元戎最后完成的制品取 `stage_union_ns["kas-sdk-put"]`。该值包含这个制品的全部 SDK Put，按墙钟并集统计，中位数 9.90 ms。将其从同对同步上传差值扣除，仍有 4 对元戎较慢。第 11 对从 +364.55 ms 降为 +349.83 ms，而同一制品的准入和发布共等待 WAL 锁 299.51 ms。这是固定其余区间的估算。针对 manifest Put 做并行化的潜在收益小于该试次的目录等待。

```bash
run=/home/worktrees/kyrmeta29/guest178-storage-boundaries
probe=/home/worktrees/kyrmeta29/guest178-pg-wal
ssh tiantiyun-80c128g "cd '$probe' && sha256sum -c attached.sha256"
ssh tiantiyun-80c128g "python3 -B - '$run' '$probe' --complete" \
  < scripts/analysis/perf/kas_guest178_wal.py
```

### 与首分片预填充组合的 KAS 候选

候选 `f24ce0d` 基于已测 `9507804`，单独保留 `ebe843b` 的首分片优化。目录同步登记意图时，文件上传可将首个完整的 4 MiB 分片读进共享 SDK 缓冲区。只有收到目录提交确认后才发布数据。变更涉及当前 PR 内的 4 个已有文件，PR 路径总数仍为 29。候选已推送独立分支。[候选源码](https://gitcode.com/yche-huawei/KASandbox/tree/codex/yuanrong-pr300-admission-overlap)

天梯 `/home/worktrees/kas-admission-overlap179` 核对源码清单，模块 race、真实 PostgreSQL 与实际 SDK 标签验证均通过。首分片专项验证覆盖正常发布、提交应答丢失与缓冲不可用时回退。终态为 `verify=0 cleanup=0`。输入清单 SHA-256 为 `5277f9cd6740763956528efc0992d937039e3aabdf98da32d57faa8af41729a8`，结果清单为 `4bc189a6ab2a78bd059cefae64323921eb3b817c9db7169da72b63cda331cb8e`。

初轮 `/home/worktrees/kas-admission-overlap180/bench` 首窗整读和 Put 共 1,728 次读回通过。16 MiB 文件用例同时把 Blob 参数设为 16 MiB，驱动在入口校验中拒绝。保留 `window_1=1` 和后端退出收据。后续未构建的 181 和 182 保留前置校验的终态。

修正轮 `/home/worktrees/kas-admission-overlap183/bench` 用 `--data-mib 16` 控制文件大小，把独立的 Blob 参数保持在 4 MiB 上限内。实际 16 MiB 文件请求进入计时后，两侧客户端均在 8 GiB 客户端 cgroup 触发 OOM。回收收据通过，`client-memory-16384.json` 记录 `oom_kill=88`，保留该轮 `window_1=1` 和原始样本，后续 184 和 185 停在依赖校验。

`/home/worktrees/kas-admission-overlap186/bench` 对两侧文件用例统一给 20 GiB 客户端额度，其余两个用例仍为 8 GiB。复算逐场景校验额度和 OOM 计数。完整重跑 `9507804 / f24ce0d / f24ce0d / 9507804`，每窗同资源部署 4 个数据实例并使用 `/home` XFS。每窗每场景 48 对，覆盖 32 KiB C8 整读、4 MiB C1 Put 和 16 MiB C8 文件写的首波与复用，预计校验 13,056 次。两侧关闭压缩和可选载荷校验，目录保持同步提交、`fdatasync`、通用计划及两条空闲连接。清单 SHA-256 为 `ba72fd4013a54a24e45d3308b262dbf40aa1e3b37537ad90ec979da9997e87eb`。

矩阵后运行 `/home/worktrees/kyrmeta29/guest188-admission-overlap` 的 40 对端到端复验，基线和候选各 20 对。两版共用一份消费者覆盖配置，本地预取元数据更新均开启。每侧一个数据实例与 12 GiB。每次新快照分别换独立前端和空 XFS 缓存恢复，附带本节点 `memfd` 映射收据。构建输入清单 SHA-256 为 `e070c0e7d56819432ddc33be70b851d635c5c5466fc15e41b97fa6879e7f0029`，运行清单为 `6bdce9ffedd363e7f6b515aa8c835b2dc4dfa51e92892dbf8f8c5046e7beb8f1`。

### 16 MiB 写入驻留量与复验顺序

186 的首窗使用 `9507804`。16 MiB C8 文件场景在第 37 轮（从 0 开始编号）首次出现 `fresh_extent_unavailable`，四个元戎 worker 均受影响。四者的共享内存物理占用均为约 3.219 GB，配额 3.221 GB，逻辑用量约 2.56 GB，失败申请为 4,194,368 字节。20 GiB 客户端 cgroup 同期 `oom_kill=0`。原驱动每次向新 key 写入，同一批用例结束才删除。按计划完整执行 48 轮 × 2 波 × 8 个 16 MiB 请求会写入每侧 12 GiB 逻辑数据，另有准备数据和其他用例驻留量。保留该轮作为临近满载的诊断，正式时延统计以完整通过字节读回的窗口为准。

186 至文件用例的 1,150 秒上限停止。原始记录保留元戎 606 次读回通过和 130 次分配失败，以及 Mooncake 752 次读回通过。两侧各计划 768 次，未记录的请求没有补计，Mooncake 通过的是逐次即时读回。四个 worker 的物理占用为配额的 99.9435%–99.9439%，客户端与 worker 共匹配 396 个分配失败 trace ID。独立复算 SHA-256 为 `1984b2d6ca657eb33dbb7169d1e51acbeafd8c54853be01865a4be6b2aef24d9`。传入 `/home/worktrees/kas-admission-overlap186/overlap186-1` 和 `/home/kr186/w1861n4/yr-n4/yuanrong` 可重算。[容量诊断复算脚本](../../scripts/analysis/perf/kas_file_extent_saturation.py)

新的 `/home/worktrees/kyrmeta29/guest190-admission-overlap` 在 186 退出后核对 PostgreSQL、10 个数据角色、2 个控制进程和客户端 cgroup 已回收，再由 build189 启动 40 对端到端复验。版本、字节校验和开启的分段采集与原计划一致，两版均关闭 inline 预取元数据。构建输入和运行清单 SHA-256 分别为 `44f886b1b05730c1d57f66bb24e4eea27666b1804dfd203e461e0ea932dd03a6` 和 `d9532be52d6d97ad8e5e7c5283b7c7a7a5ff5cda18221e441a52fc140fde24c5`。

Guest190 运行中核对了两侧服务 cgroup、有效配置和 PostgreSQL 设置。两侧各 8 CPU、24 GiB、NUMA 0，元戎的目录占 1 CPU。两侧关闭压缩，元戎开启本地共享内存 IPC、关闭跨节点和可选分片校验，Mooncake 使用 TCP、关闭分片缓存并设置 128 MiB 本地缓冲区。PostgreSQL 的同步提交、fsync、full-page writes、WAL 预置和复用均开启，使用 fdatasync、16 MiB 段、5 分钟 checkpoint，commit_delay 为 0。191 缓存四窗的元戎目录预算为 2 CPU。Guest 配置收据 SHA-256 为 `964b5785a81bd14e4afb730881f2971b6cfdb4790a27838f3c1fb9eb6b20cb7c`。[运行时配置收据](evidence/guest190-live-config.public.json)

190 已完成 40 对，终态为 `bench=0 cleanup=0` 和 `reduce=0`。160 次原制品恢复、80 次新快照读回及 160 次缓存回收全部通过。独立复算核对了 80 个不同的空 XFS 缓存凭据及 4 MiB 文件内容。两版元戎各确认 16 个共享 memfd 映射。主汇总 SHA-256 为 `787beeaf01e0475961b71683dfcd59fa4596365723a1c6cefad8afbf2d042db7`，空缓存读回复算为 `f6b14cbcf9991f6efbc0683950ac5d69b5d0bf31c99c25a217fec87ebeb641e1`。

| Guest 场景 | `f24ce0d` 元戎 p50 / p95（ms） | 同窗 Mooncake p50 / p95（ms） | p95 差值 95% 区间（ms） |
| --- | ---: | ---: | ---: |
| 前端启动至完整读回 | 5,596.17 / 5,989.46 | 5,738.18 / 6,161.77 | [−447.90, +216.84] |
| 复用前端恢复至完整读回 | 1,340.34 / 1,585.80 | 1,321.65 / 1,407.95 | [−108.88, +317.05] |
| 快照 API | 1,187.76 / 2,270.56 | 1,246.77 / 2,542.42 | [−950.02, +5,372.25] |
| 同步上传 | 47.12 / 210.87 | 76.60 / 129.70 | [−2.45, +137.76] |
| 新快照空缓存读回 | 1,035.67 / 1,214.22 | 1,028.28 / 1,157.16 | [−83.04, +463.81] |

复用前端的 Guest 创建 p95 为元戎 / Mooncake 770.76 / 799.84 ms，Guest 文件读回为 832.47 / 655.09 ms。新快照空缓存的对应值为 496.23 / 496.65 ms 和 774.25 / 739.03 ms。文件读回计入 Guest 文件请求与传输。同步上传差值最大的第 18 对为 247.26 / 74.43 ms。候选相对基线的同窗上传 p95 差距变化为 −38.60 ms，95% 区间 [−140.69, +98.76] ms。各阶段分别计算分位数。控制流程复算 SHA-256 为 `9619e7be406f36163e81cf01635fe2342fcf096c4267eb3291aee20077883c31`。

191 在 Guest190 完成后重跑全部四窗，保持实例数、容量、输入、校验和 13,056 次样本目标。仅在 16 MiB 用例的每 8 对试次后，两侧都通过公共接口清理本批已完成读回的 `writes/` 前缀，保留预置读取对象。单批新写入为每侧 2 GiB 逻辑数据。原有 Go 驱动、两个客户端波次和写入计时边界延续使用，清理由归约器核对在上一批验证完成后和下一批计时开始前执行。清单 SHA-256 为 `b2efcc671d1ffdfd0f2429434c0a6700b03ce591fed45271df6951fd9a39d3e3`，范围在 `/home/worktrees/kas-admission-overlap191/bench`。[配对清理控制脚本](../../scripts/analysis/perf/kas_bounded_file_bench.py)

191 的控制器在开始计时前检查 Guest190 和候选单测退出收据、两个 KAS worktree 的提交及干净状态、此前矩阵的退出收据和本轮输入哈希。完整跑次退出后，可复用固定入口从原始样本逐窗复算。

191 四窗终态为 `verify=0`。13,056 次校验和四份后端退出收据均通过，三种场景的客户端均无 OOM。候选元戎 / 同窗 Mooncake 的首波 p95 分别为 32 KiB 并发 8 整读 3.23 / 4.81 ms，4 MiB 并发 1 Put 16.28 / 15.40 ms，16 MiB 并发 8 文件写 35.12 / 103.29 ms。复用波分别为 1.85 / 2.02 ms、10.93 / 10.02 ms 和 28.16 / 88.34 ms。整读和文件写的 p95 差值区间均低于零，Put 两波区间跨零。汇总 SHA-256 为 `e4356bdd8e93b23d862aa2779975314b62daba658ed24a35c8219f4b13347a57`，四窗清单为 `c69c9b84f89cbe5b4428b0b4fef5588f0e5fae71a83065ec123f2c47bb66c1cc`。[缓存对照和吞吐](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-catalog-admission-overlap)

```bash
ssh tiantiyun-80c128g 'bash -s' <<'REMOTE'
set -euo pipefail
cd /home/worktrees/kas-admission-overlap191/bench
test "$(cat terminal)" = verify=0
sha256sum -c scripts.sha256
sha256sum -c results.sha256
python3 -B reduce.py | cmp - summary.json
REMOTE
```

186 的客户端进程已退出，原 cgroup 在退出回收时仍留空，导致 189、190 和 191 的初次等待结束。确认退出收据、`populated 0` 和空进程列表后，只移除该轮空 cgroup 并重启三个依赖项。各范围的 `attempt-01/` 保留首次等待记录。191 将退出记录的安装提前到等待 Guest 之前，输入及计时路径未改。

报告使用 `kas_admission_overlap_report.py guest|cache PROOF_DIR` 读入独立复算的收据。Guest 章节核对版本、80 次空缓存读回、部署角色和两版共享映射，并在部署图下说明 SDK 共享内存与 Guest mmap 之间的复制边界。每版先计算元戎与同窗 Mooncake 的 p95 差值，再用完整 ABBA 块重抽样估计两版差值的变化。缓存章节核对四窗哈希及每场景客户端内存收据，图表同时显示 p95 和吞吐。[报告生成器](../../scripts/analysis/perf/kas_admission_overlap_report.py)

冷恢复复算通过已校验 Guest 标识匹配每个 Create RPC，并用不重叠的 RPC 窗口归属跨度。候选第 10 对中，MMDS 设置完成至 envd 就绪为元戎 / Mooncake 609 / 251 ms。该区间内的分块读取跨度并集为 282.29 / 54.79 ms，完整 Create RPC 内为 478.42 / 107.10 ms。正式发布时分别统计两版的 p50、p95 和观测到覆盖的请求数，同时展示候选冷恢复差值最大的一对。分块读取跨度包含本地 mmap 缓存、适配层和后端范围读取，并可与等待 envd 重叠。

190 结束后，从工作台根目录读取天梯收据并独立复算全部 80 条冷恢复。归约后的 `summary_sha256` 和 `trace_sha256` 分别与主汇总和上传跨度清单核对。

复用前端的文件读回差值最大的两对是第 14 和第 34 对。第 14 对为元戎 1,031.56 ms、Mooncake 617.15 ms。在对应 Guest 的 Create 结束至 Delete 开始窗口，两侧均无已上报的缓存读取跨度。第 34 对的读回是 832.47 / 592.62 ms，窗口内缓存及范围读取时间并集为 45.11 / 0 ms。该窗口还包含 Guest 文件请求和传输，当前日志没有单独区分这些阶段。带 `--reused-file` 的复算按 Guest 标识匹配 RPC，读取前后 Checkpoint 偏移之间的跨度以包含延迟上报。复算 SHA-256 为 `92dc59752645ad33f6271419b2ea354d15d4661c696f2b2d77cfaae599d7f80e`。

Guest 文件 HTTP 探针在正常的 `sandbox.files.read(..., format="bytes")` 上临时加入两条 HTTPX hook，分别记请求准备、等待响应头和收到响应头后至 SDK 返回。实际 E2B 2.50.0 使用 HTTPX 0.29.0 和 Pyqwest 0.10.0，保留原连接池、重试和完整字节校验。连接、TLS、重试及 envd 端处理仍合计在响应头等待内。天梯回环夹具用独立的响应头和响应体延迟核对边界、三段加总、4 KiB 字节一致及 404 异常后的 hook 回收，收据 SHA-256 为 `df80b6dffb5fd99cf2966e284c66a769f5abb9fb49058531e909779e221a33cb`。诊断副本在每条读回收据中附带 `file_http`，原 Guest 正式结果沿用 190 的无该探针样本。[HTTP 阶段探针](../../scripts/analysis/perf/kas_guest_file_http_phases.py)

```bash
run=/home/worktrees/kyrmeta29/guest190-admission-overlap
logs=/home/worktrees/kas-owned-yr-guest-20261129/run-01/runtime/data
ssh tiantiyun-80c128g "cd '$run' && test \"\$(cat controller-terminal)\" = reduce=0 && sha256sum -c results.sha256"
ssh tiantiyun-80c128g "PYTHONPATH=/home/worktrees/kyrmeta29/gpair6 python3 -B - '$run' '$logs'" \
  < scripts/analysis/perf/kas_guest_cold_create_context.py > cold-create-context.json
ssh tiantiyun-80c128g "PYTHONPATH=/home/worktrees/kyrmeta29/gpair6 python3 -B - '$run' '$logs' --reused-file" \
  < scripts/analysis/perf/kas_guest_cold_create_context.py > reused-file-trace-context.json
```

192 使用独立的一实例服务和候选 `f24ce0d` 的原生 SDK 调用。探针核对写入回调的 4 MiB 缓冲落在 worker 的共享映射中。另一个客户端确认发布前和取消后不可读，提交后读回的地址指向相同设备、inode 及偏移区间，整块 SHA-256 一致。终态为 `verify=0`、`startup=0 probe=0 cleanup=0`。输入清单 SHA-256 为 `f1d81261f6802f1d67d2ae944d904317cd6266cbac33f9901ef687f02dacdfc5`，探针结果为 `87d43e562793a9a4919dd4cd4a5eaeaad49aab52f9954dfd5b1bb48dce48a2d4`，运行目录 `/home/worktrees/kas-native-shm192`。[原生共享缓冲区探针](../../scripts/analysis/perf/kas_native_shared_buffer_probe.go)

冷恢复在消费端渐进填充 4 MiB mmap 缓存分块，读取批次的默认下限是 16 KiB。两侧读取小批次时均可保留整分片中转缓冲。被测 Mooncake 用池复用，`f24ce0d` 为每个元戎范围 reader 分配。独立候选 `11f6f36` 复用已有的 Go 分片池，完整分片缓冲区在 reader 结束时归还，尾分片继续按需分配。两份已有文件包含实现和关闭生命周期验证，整个 PR 路径数仍为 29。目录租约和 SDK 数据复制边界保持不变。天梯 `/home/worktrees/kas-range-part-pool193` 待 192 完成后执行仓库、PostgreSQL 和原生 SDK race，输入清单 SHA-256 为 `40e88a39387120d82e41488fa8779eb6c5fd5a2005b5257185394c219ee2c02a`。[独立候选](https://gitcode.com/yche-huawei/KASandbox/tree/codex/yuanrong-pr300-range-part-pool)

194 在 193 回归通过后，以同一公共 `OpenRangeReader` 入口对照 `f24ce0d / 11f6f36 / 11f6f36 / f24ce0d`。每侧每窗一个数据实例、12 GiB 容量、8 CPU 和 24 GiB 内存，元戎目录占 1 CPU。每波从同一 64 MiB 输入选八个不同对齐位置，每个 4 MiB 范围分 16 KiB 读入目标，保留首波和进程内复用两种样本。四窗各 48 对，预计通过 6,144 次完整字节核对。分别记录打开 reader、读取、关闭以及波次吞吐，输入清单 SHA-256 为 `4e88157f92b0f767eaa1df2d0d66dc4ddf8f8865600439bb209fedb1114f7828`。这是分块范围读的控制实验，Guest 的 mmap 缓存和恢复路径由 190 单独测量。

194 的终态归约逐窗核对请求对齐、字节数、线程并发、阶段记录和退出收据。归约夹具验证了配对 p95 区间，也验证了即使样本哈希与收据相符，未对齐的请求仍会被拒绝。网页由 `kas_admission_overlap_report.py progressive PROOF_DIR` 生成，读入独立复算一致的结果清单，显示延迟、吞吐和打开、读取、关闭三段。

193 的仓库单测、真实 PostgreSQL 及 native SDK 通过，终态 `verify=0 cleanup=0`。194 首窗在计时前退出。单连接计划检查先读到了供 pgxpool 使用的 `pool_min_idle_conns`，未成功连接。两侧后端均回收。195 在新目录 `/home/worktrees/kas-range-part-pool195` 保留原四窗输入和计时路径，按已通过的 191 顺序先核对计划，再写入客户端连接池参数。输入清单 SHA-256 为 `3d721a4e6fb67ef6db68c248c72bcb3e163b61a9b6b582e175a5656ea149c1dc`。

195 四窗终态 `verify=0`，逐窗核对全部 6,144 次字节读回、无 OOM 和后端退出。独立核对每个试次的两波、两侧和四窗使用同一组八个不同偏移，布局 SHA-256 为 `a68043923c790193b4c61d13071920988ba6b6c4f6ab0e509bce7c4d96f115b8`，主汇总为 `bd0463cba8a234646849593ca5f6f7b83b34eb120e4b21187061f1f788686378`。三个 API 子阶段之和在每条操作内，差值最大约 89 µs。

| 4 MiB 范围读 · 16 KiB 批次 | 元戎基线 p95（ms） | 元戎缓冲复用 p95（ms） | 候选同窗 Mooncake p95（ms） | 候选减基线 95% 区间（ms） |
| --- | ---: | ---: | ---: | ---: |
| 首波 | 35.18 | 39.12 | 30.91 | [+1.62, +7.66] |
| 同进程复用 | 9.67 | 13.35 | 23.58 | [+2.36, +5.50] |

元戎读取阶段 p95 首波由 6.74 升至 11.37 ms，复用由 8.34 升至 11.88 ms。首波打开 reader 的 p95 为基线 29.98 ms、候选 32.68 ms、候选同窗 Mooncake 21.75 ms。单独看 API 子阶段，打开是首波的主要耗时。缓冲复用候选继续保留独立分支，后续定位冷启动的目录和元数据路径。[范围读分段与吞吐](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-progressive-range-pool)

范围读章节已发布至网站提交 `910615c`。部署文件 SHA-256 为 `388695f5dd4182acc3e2759c733268a0f02b7df42768eb91f4501ecd2fd1e23e`，公网章节与发布文件一致。浏览器已核对首波及读取阶段切换，PR #300 描述已同步四窗结果。

196 在同一台天梯重新部署四窗，两版均使用 `f24ce0d`，元戎目录空闲连接按 `2 / 8 / 8 / 2`，上限 16。沿用 195 的单实例并发 8、64 MiB 输入及 4 MiB 对齐偏移，读取批次仍为 16 KiB。Mooncake 两组使用同一配置。除了分段 API 时延，还独立统计客户端启动和从发送首波到全部 API 返回的等待时间，并计算两者之和。试验路径 `/home/worktrees/kas-range-catalog-idle196`，输入清单 SHA-256 为 `7cb67d1fd19fdb75718aeb29149af68ce571a8f93e25148d83af045236129828`。

196 四窗 `verify=0`，6,144 次读回全部通过，主汇总 SHA-256 为 `03ff4be73125579f1094874cfe074de106f1b0bcc9e376bab144e1ad760684ee`。2 → 8 条空闲连接让元戎首波 API p95 从 35.56 降至 17.45 ms，打开 reader 从 29.62 降至 8.04 ms，8 条连接同窗 Mooncake 的 API p95 为 31.68 ms。元戎首波候选减基线 p95 差值区间 [−20.50, −14.42] ms。复用 API p95 为 10.26 → 10.32 ms。客户端启动加首波 p95 为 873.02 → 939.77 ms，差值区间 [−265.20, +348.58] ms。完整 Guest 的启动与读回仍由端到端跑次计量。

候选 `539af5f` 只改两个已有目录文件。每条连接独立准备计划，最多 8 条同时准备，等全部准备完成才归还连接。197 在真实 PostgreSQL 和 native SDK 下通过仓库及 race 套件，专项核对 8 条连接各自的通用计划、锁与空目录。终态为 `verify=0 cleanup=0`，结果清单 SHA-256 `7a2b97a08c9dfdb3d69ba5208081b16d51cdf6d2cc400b7466e4f94c1bdbd002`。198 用 8 条空闲连接对照两版串行和并行准备，记录启动与首波。运行目录 `/home/worktrees/kas-range-parallel-warmup198`，脚本清单 SHA-256 为 `2b5aba8b715a249bbfa264c9b35afc279ac7887efd0166b77e5a01327ec678e4`。

198 四窗 `verify=0`，6,144 次字节校验通过。启动加首波的元戎 p50 为串行 638.71 ms、并行 612.05 ms，差值 95% 区间 [−32.58, −20.93] ms。p95 为 677.86 / 691.36 ms，差值区间 [−306.78, +277.89] ms。并行候选的首波 API p95 为 17.46 ms、同窗 Mooncake 32.04 ms，复用 API p95 为 9.90 / 24.78 ms，启动加首波 p95 为 691.36 / 980.24 ms。主汇总 SHA-256 为 `f2ae2e166bc3c49713f7f47cd233d5bf87d58c88fa82ad04a50081f92e9637c2`。[目录预热与首波读回](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-catalog-parallel-warmup)

198 的网页提交为 `04b38bfa3c9716b102db168544d7ac6a4dd9a40a`，部署文件 SHA-256 为 `8dc120f754f9353bc4a5cce536494ee54a3d8ee520c7d043e414e4201fea75d0`。已核对公网章节正文及交互图表。

PR #300 已补充 198 的首波和复用范围读数据及 6,144 次正确读回。正文从 19,750 增至 19,948 个 UTF-16 单元，保存后重新加载核对了数值和链接。[PR #300](https://gitcode.com/openeuler/KASandbox/pull/300)

199 从同一编排器工作树分别链接 `f24ce0d` 和 `539af5f`，核对 Go 模块归属、运行时依赖和实际 ELF，终态为 `verify=0`。构建目录为 `/home/worktrees/kas-guest-parallel-build199`，输入清单 SHA-256 为 `e123ab0101206b9a8cc19205748d410ff04162e576514e84767d941a46b679da`。

Guest 对照沿用 190 的 40 对协议，两版均用 8 条空闲连接，保留 24 个制品和每侧一个数据实例，按试次保留模板缓存介质记录。每次 4 MiB 回读记录请求准备、等待响应头、读取响应体至 SDK 返回，同时检查字节、新快照空缓存回读、清理和共享映射。200 的切换脚本仍引用旧前端名，计时前遇到已监听端口，0 对完成。原前端继续运行，临时后端及 PostgreSQL 退出。200 的日志保存在 `/home/worktrees/kyrmeta29/guest200-catalog-warmup`。

201 复用 199 已校验的产物，在预检和切换流程使用同一个已验证的当前前端标识。控制器在 `/home/worktrees/kyrmeta29/guest201-catalog-warmup` 启动，脚本清单 SHA-256 为 `db03ed962069161bea0ec267d019f6534ce46e78015c4306ddc5920a217e9c91`，共享映射观察器清单为 `e040b1f58713ae5a79cc0463ed835fa171f15b681b1082f67db362187ae80208`。

201 的实时共享映射收据已为 `PASS`。串行版第 4 对和并行版第 2 对均匹配到 16 个元戎 worker 与编排器 SDK 的 memfd。记录同时核对实际运行 ELF、设备号、inode 及重叠范围。

201 完整终态为 `bench=0 cleanup=0` 和 `reduce=0`。40 对、160 次原制品恢复和 80 次新快照空缓存恢复均通过，160 次试验缓存回收，临时服务控制器、数据角色和 PostgreSQL 已退出。独立复算通过，汇总 SHA-256 为 `f380d4ad29a808d6062c94b5217eb93f90b8b70cf09a637328818a95c8f6bb7c`，收据清单为 `d976f7bd08fa17fb19eab9c164dfb4f0fddbf2addeee99799ef964ff9571f797`。

| 并行候选 `539af5f` | 元戎 p50 / p95（ms） | 同窗 Mooncake p50 / p95（ms） | p95 差值 95% 区间（ms） |
| --- | ---: | ---: | ---: |
| 前端启动至完整读回 | 5,821.03 / 5,954.56 | 5,688.32 / 6,200.04 | [−483.85, +63.37] |
| 复用前端恢复至完整读回 | 1,336.47 / 1,744.01 | 1,365.61 / 1,619.71 | [−316.21, +359.92] |
| 快照 API | 1,292.49 / 2,427.43 | 1,407.87 / 3,489.29 | [−1,741.57, +764.72] |
| 同步上传 | 45.84 / 246.04 | 81.40 / 205.87 | [−42.94, +101.87] |
| 新快照空缓存读回 | 1,049.77 / 1,544.11 | 1,064.57 / 1,316.18 | [−205.31, +494.96] |

五项 p95 配对区间均跨零。报告已上线，站点工作树提交 `981861bd525566986f3b4c3c49cd01a7fc76fca7`，部署源文件 SHA-256 为 `e747f2db7a86f93fe9729d217b56f5069330d63cbc14019a794c696c59243a10`。公网响应与生成结果的 Guest 章节逐字节一致，章节 SHA-256 为 `9bbf40a7222ab18ad1f878c2915be13fe76ce9948038d89c3d49ff4d5395a7ef`。浏览器检查快照 p95 切换及 1,440、900、390 像素布局。202 已启动首窗，PR 的合并性能表待完整缓存结果。[完整 Guest 对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-parallel-warmup)

201 结束后，在天梯复算分段报告。汇总按三种恢复方式检查 240 次读回的文件内容、四项 HTTP 时长、按试次发布的快照对应关系，以及两版实际运行 ELF 与 memfd 共享范围。对每组先独立计算分位数，对长尾再在同一试次内拆解三段差值。端到端 p95 的区间按完整四对块重抽样。

```bash
host=tiantiyun-80c128g
proof_root=$(ssh "$host" 'mktemp -d /home/worktrees/kas-collect-parallel-warmup.XXXXXX')
scp scripts/analysis/perf/kas_{collect_parallel_warmup.sh,guest_cold_create_context.py,guest174_device_context.py,guest_checkpoint_controls.py,guest_request_phases.py,admission_overlap_report.py} "$host:$proof_root/"
ssh "$host" "nice -n 19 ionice -c3 bash '$proof_root/kas_collect_parallel_warmup.sh' guest /home/worktrees/kyrmeta29/guest201-catalog-warmup '$proof_root/guest'"
```

入口校验终态和文件清单，复算对照和 HTTP 汇总，再生成四份阶段收据及 HTML。成功后目录才会出现，`proof.sha256` 可用于传输后核对。

HTTP 长尾使用实际读回对应的 Guest 标识和有序 Create RPC 匹配。缓存覆盖取 Create 结束至 Delete 开始区间内已记录的范围读和缓存跨度并集。新快照的 Create 分段另按冷前端的 RPC 和 envd 就绪区间归约。上传分段按同一 Checkpoint RPC 对齐，磁盘指标来自覆盖该次上传的 sda 一秒采样。

在 201 的终态收据上给 `kas_guest_cold_create_context.py` 传 `--http-tails --all-pairs`，可核对并行候选 20 对、三种恢复场景的 120 条读回。该输出额外匹配 MMDS 设置后至 envd 就绪的区间和其中已记录的读取跨度。实际收据为天梯 `/home/worktrees/kas-collect-parallel-warmup.aqNE5C/guest-http-phases-all.json`，SHA-256 `2af42f61e97f5ceaeb0a283781c6801d5922d98043b4ef2fbf524497ab7cbd41`。原网页使用的默认输出复算一致。

复用前端的元戎 p95 对应第 10 对。按同一对看，端到端元戎 / Mooncake 为 1,744.01 / 1,394.90 ms，SDK Create 为 957.66 / 664.85 ms，MMDS 后等待 envd 为 859.00 / 565.00 ms。两侧该等待区间都没有记录到缓存读跨度，快照加载为 17.79 / 17.77 ms。第 18 对则多耗 399.62 ms，其中响应体至 SDK 返回多 284.80 ms。复用场景的这两个慢样本落在不同阶段。

新快照空缓存恢复的元戎 p95 对应第 11 对。同一对端到端为 1,544.11 / 1,001.50 ms，SDK Create 为 360.43 / 384.93 ms，等待响应头为 299.66 / 291.69 ms，响应体至 SDK 返回为 874.47 / 319.25 ms。Create 后已观察到的缓存与范围读跨度并集为 80.29 / 0 ms。当前追踪覆盖的范围不能细分响应体内的 Guest 文件读取、代理转发与 SDK 消费，复验需分别计时。

201 第 6 对的快照 API 为元戎 / Mooncake 2,163.09 / 1,038.39 ms。逐项归约得到编排器快照准备 974.23 / 452.15 ms、等待 envd 683.22 / 426.74 ms、本地元数据更新 130.61 / 9.29 ms、同步上传 162.94 / 63.17 ms。两侧最后完成的制品均为内存数据体，实际耗时 162.61 / 63.00 ms。同步上传覆盖的一秒内，sda 使用率为 94.9% / 11.1%。这组逐请求数据保留在正式分位数之外单列。

第 11 对再次出现上传前长尾。快照 API 多耗时 991.78 ms，其中快照准备多出 901.37 ms、同步上传多出 75.64 ms。快照准备内，Firecracker 创建快照为元戎 / Mooncake 193.55 / 106.07 ms，内存差量导出 247.27 / 85.16 ms，rootfs 差量导出 295.04 / 117.57 ms。此外 Firecracker 创建返回至内存导出开始多出 252.94 ms，rootfs 导出结束至准备返回多出 217.68 ms。快照准备覆盖的 sda 使用率为 89.8% / 43.3%，数据来自一秒设备采样。

在第 11 对的内存导出前间隔内，实际 `get dirty memory` VMM 调用为元戎 / Mooncake 350.041 / 106.394 ms。归约在相同 Checkpoint 中匹配输出并核对时间边界，前 13 对的 26 个请求均能匹配。部署中的 Firecracker 源树 `80183d8` 按 `mincore` 的驻留位逐页调用 `pread`，并且 `MemBackendConfig` 会拒绝未知字段，尚不支持 `use_sync_wp`。

将运行中汇总固定在第 26 对后，52 次 Checkpoint 都匹配到脏页读取日志和准备阶段边界。串行组第 12 对快照 API 为元戎 / Mooncake 3,766.35 / 1,239.00 ms，准备 1,721.00 / 461.47 ms，同步上传 254.51 / 74.42 ms。其中 Firecracker 创建快照 832.60 / 95.40 ms，脏页读取 116.77 / 116.19 ms。第 24 对的快照准备为 1,298.22 / 427.37 ms，rootfs 导出为 460.65 / 117.83 ms，脏页读取为 115.63 / 107.00 ms。准备阶段的一秒设备采样中，sda 使用率在这两对分别为 91.8% / 2.8% 和 96.0% / 8.7%。这些逐请求差异覆盖不同阶段，需用 206 的同后端 A/B 核对批量读取能降低的端到端时延。

并行组第 10 对的新快照冷读回为 1,737.23 / 1,070.12 ms，Create 仅为 423.65 / 424.84 ms。文件 HTTP 请求为 1,307.36 / 639.37 ms，其中等待响应头相差 +531.97 ms，响应体至 SDK 返回相差 +136.00 ms。对应 Create 结束至 Delete 开始窗口内，已采集的缓存与范围读取跨度并集为 68.10 / 0.00 ms。该覆盖仅统计已记录的跨度。现有探针把连接、TLS、重试和 envd 响应头前处理合计计时，下一步应在此边界内测量，才能区分代理转发和 Guest 文件处理。

运行中诊断输入固定在天梯 `/home/tmp/kas201-prefix-diag.0YaSF8`。汇总、设备关联、HTTP 长尾和第 10 对冷 Create 收据的 SHA-256 分别为 `5780117091ea928b842e1ea23e8267f000df850663363e2be3c220062ec9429a`、`a5cc4a57f5f00712a8ffe88534284a97a3d37e5542bd80f01ee7c9a599cf05da`、`d46d9c15a0c0c29d632f34b8a44ca4341ad64bc159ae7b792b8f5bd1abf4fa4d` 和 `2e55883248d6f96564e7236f4a7b6aee204446b267940cace8f34efef2b9b461`。正式结果依赖 201 的完整终态收据。

为复验第 10 对的 HTTP 长尾，独立 runtime 提交 `5c24b334f56f3ca9e113469574dae9a9d1cd1d15` 从 199 的 `e9ae55e` 增加了可选 `Server-Timing`。在隔离部署的客户端代理和编排器代理上分别设 `KAS_LAB_FILE_PROXY_TIMING=client` 和 `KAS_LAB_FILE_PROXY_TIMING=sandbox`。envd 诊断二进制用 `-ldflags='-X github.com/e2b-dev/infra/packages/envd/internal/api.labFileReadTiming=1'` 构建。两侧用同一组诊断二进制、相同的并行预热配置和 4 MiB 新快照，SDK 调用 `measure_file_read(filesystem, path, include_proxy_timing=True)` 并校验完整字节。

探针只对 envd 的 `GET /files` 记录每层代理取连接、发送请求及收到上游首字节的耗时。envd 分别记录进入处理函数至调用 `os.Open`，以及打开文件的耗时。外层上游等待包含内层阶段，统计时分别列出。envd 打开文件后的响应准备和 Guest 读页可能继续占用内层上游等待。探针校验八项指标齐全且唯一，原四项 SDK 计时保持原口径。

天梯用 Go overlay 在精确运行时源码上通过两层代理回环、25 ms 已知服务端延迟、文件字节与非文件请求测试。收据在 `/home/tmp/kas-file-proxy-timing-proof.duYIAw`，清单 SHA-256 为 `2ac5f0c8856d4b8a939fd2b2321e3cafbc27b9e1417238a134fef998f0ecfbf1`。E2B 2.50.0 回环测试同时验证了已知响应头和响应体延迟、八项计时解析、缺失和重复指标的拒绝，以及 SDK hook 回收。完整 Guest 复验需要实际部署这组诊断二进制。

诊断 runtime `dda8376420d9e7230221ed565b73b618fcb5d0db` 补充了流量架构及探针配置，并将 envd 提升到 `0.8.1`。天梯在 `/home/worktrees/kas-guest-http-timing207.IJxl5R` 排队构建，原 Guest 源树和 199 产物由 Go overlay 只读复用。输入清单已通过预检，SHA-256 为 `238f8d42632fd5ac02278444715048f9db400950af9c10a4ca31ff680b182155`。构建等待现有 Guest、缓存、范围读和 Firecracker 控制器退出，完成时检查 `terminal=verify=0`、`artifacts.sha256`、元戎 Go 模块归属和三个诊断 ELF。

现有模板内的 envd 为 `0.8.0`。单独替换前端二进制不会更新恢复出来的 Guest。诊断配置应同时设置 `HOST_ENVD_PATH` 为已校验的 `products/envd` 和 `ENVD_UPGRADE_TARGET=promoted`，用真实 Guest 的八项 `Server-Timing` 及 envd 升级日志确认成功。此复验应在 Create 结束后采集同样的 4 MiB 文件请求。两边使用相同的诊断 ELF 和升级设置，正式恢复分位数沿用无升级的对照。

第 11 对冷读的主要差值发生在响应头之后。诊断 runtime `f86a0e8ca13fe34d949cdfa1f34aa7d459e78b0c` 将 envd 提升为 `0.8.2`，用响应头中的 `X-KAS-File-Timing-ID` 关联同一请求的 Guest、编排器代理、客户端代理和 SDK。Guest 计打开文件后至发送处理返回，两层代理分别计解析上游响应头至转发处理返回，SDK 保留原有响应体至调用返回时长。各层区间可重叠，并包含本层感受到的回压。诊断沿用原下载内容与响应帧格式。

天梯已通过两层代理延迟回环（重复五次）、envd 真实文件字节、普通请求无诊断头及 E2B 2.50.0 兼容性测试。SDK 收据在诊断模式下记录唯一响应 ID，并拒绝重复或无效 ID。三项日志清单位于 `/home/tmp/kas-http-body-proof.xc8sXy`，SHA-256 为 `943b79a1c86a8b17e31ddc1aa446e4ff449795c1c0e6cc85df210d4bfd0e69f5`。207 仍使用已固定的 `0.8.1` 构建收据，两侧真实 Guest 的响应体对账需使用 `0.8.2` 诊断构建。

202 在 `/home/worktrees/kas-cache-parallel-warmup202/bench` 等待 201 完成读回、共享映射核对及后端回收，再以 `f24ce0d / 539af5f / 539af5f / f24ce0d` 做缓存四窗。两版都用 8 条空闲连接。沿用 191 的四实例、12 GiB 总载荷、每场景 48 对、相同输入和限定驻留的清理规则。验证 32 KiB C8 整读、4 MiB C1 Put、16 MiB C8 文件写的首波和复用，计划 13,056 次字节校验。脚本清单 SHA-256 为 `21ff60d838f88b9f9f10ad0e16974801921e46b71725cd4fa745ac134862915e`。

将已完成 191 中两窗 `f24ce0d` 的 4 MiB C1 Put 原始样本分别与窗口清单核对。首波 p50 元戎 / Mooncake 分别为 12.22 / 14.36 和 12.12 / 14.49 ms。复用 p50 分别为 8.94 / 8.52 和 8.63 / 8.06 ms，两窗均落后。全量首波 p95 16.28 / 15.40 ms、复用 p95 10.93 / 10.02 ms，配对区间均跨零，复用 p50 配对区间为 [+0.15,+0.64] ms。每窗的 PostgreSQL 同步调用平均约 2.8 ms，按窗口采集。逐请求归因需匹配同一后端 PID、SQL 时段和实际 WAL 事件。复算 SHA-256 为 `881ff88b91aff57047f353c7dad3868791445bb15a195b89fc1f095ef52dad53`。

天梯 `/home/worktrees/kas-c1-put-phases.73efYE` 已为精确 `539af5f` 生成外部 Go overlay。其目录探针同时覆盖 pgx 批量准入和普通发布、解锁，并保留 SDK 共享缓冲准备、载荷发布及 Mooncake 写入阶段。原 KAS 工作树保持干净。普通和 SDK 标签的模块编译通过。独立 PostgreSQL 烟测实测同一后端 PID 对应一次准入 batch、一次发布和一次解锁，并成功解析已发布 generation，数据库已退出。overlay 清单 SHA-256 为 `d211ce7873872d835de31f2353a2853f3e321de9edf48b51f10ec9e61c0d9375`，烟测日志为 `2f7b01658548bab2c56ba95907fe5b7feb9dc44415d4d166baab20fe9be2404f`。当前候选的逐请求时延需在同资源完整 Put 场景下采集。

209 在该目录通过精确 KAS/验证器源码与哈希预检，PostgreSQL 跟踪程序通过 `bpftrace --dry-run`。控制器等待现有正式跑次及诊断构建退出，再测每侧四实例、8 条空闲目录连接、`/home` XFS、同步提交和 fdatasync 下的 48 对单并发 4 MiB Put。首波与复用共计划 192 次写后字节校验。归约按同一请求的 PostgreSQL PID 匹配准入、发布、解锁及 WAL flush 内的同线程同步调用，同期记录 SDK 缓冲准备、载荷和 manifest 发布。输入清单 SHA-256 为 `bcbd1a38bb3110350385101017fa0ce0862f481abcdd8aae5defe8263759d4d2`。本轮分段用于归因，缓存性能对照使用 202 的无插桩数据。

202 成功后复用同一入口。它检查四窗哈希，复算统计，并收集每窗口和场景的内存限额及 OOM 收据。基线为同配置的串行版本，每个候选窗保留同窗 Mooncake。

```bash
ssh "$host" "nice -n 19 ionice -c3 bash '$proof_root/kas_collect_parallel_warmup.sh' cache /home/worktrees/kas-cache-parallel-warmup202 '$proof_root/cache'"
```

201 与 202 都通过后，用同一组完整收据生成网页和 PR 表格。先在 `xqyun-32c32g` 的 `/home/worktrees/kas-yr-split-report-20261129` 核对工作树干净，以及 `ops/kasandbox-pr258-split-20261129.html` 与线上文件逐字节相同。

```bash
scp -3 xqyun-32c32g:/home/worktrees/kas-yr-split-report-20261129/ops/kasandbox-pr258-split-20261129.html "$host:$proof_root/site-current.html"
ssh "$host" "cd '$proof_root' && (cd guest && sha256sum -c proof.sha256) && (cd cache && sha256sum -c proof.sha256) &&
  python3 -B kas_admission_overlap_report.py warmup-page guest --cache-proof cache --site-page site-current.html > site-preview.tmp &&
  mv site-preview.tmp site-preview.html &&
  python3 -B kas_admission_overlap_report.py pr-summary guest --cache-proof cache > pr-summary.tmp &&
  mv pr-summary.tmp pr-summary.md"
```

实际收据控制器在天梯 `/home/worktrees/kas-collect-parallel-warmup.aqNE5C`。它等待两组控制器分别退出，生成 `guest/`、`cache/` 和 `pr-summary.md`。脚本清单 SHA-256 为 `bd064de0a3c9f89e6d97fa7907adf0f7957235fe2973f58d138a8ebcea7e4188`。复用这一目录时，先等待 `terminal` 为 `verify=0` 并核对 `results.sha256`，再预览网页。

已经独立验收的 Guest 章节可先用 `warmup-page guest --site-page site-current.html` 生成。复用收据目录时先验证 `guest/proof.sha256`。缓存通过后，以更新后的现网文件为输入再加 `--cache-proof cache`。生成器要求已有 Guest 章节与收据复算内容逐字相同，并核对导航顺序。PR 性能表继续等两组收据。

按 `wb-html-publish` 流程从同一站点工作树发布 `site-preview.html`。确认线上文件与预览哈希一致，`candidate-guest-parallel-warmup` 与 `candidate-cache-parallel-warmup` 可定位且 ECharts 可切换指标后，再把 `pr-summary.md` 中五项 Guest 和六项缓存 p50/p95、同窗 p95 配对差值区间及上轮复验链接写入 PR 描述。

201 与 202 已合并发布于站点提交 `2096ace9e07d76330ecdbaf351c1712ba54cc042`，部署文件 SHA-256 为 `aea162663d07a9182ba385848019886a8790f978500f99501c0efe4dc745ce72`。公网两个章节分别与生成文件逐字节比对。控制器的 `results.sha256` 自身 SHA-256 为 `872eeaf794d7e39d5d297f7274d8e205567d2e29be793c7ab436d9a63cea10ea`。四窗 13,056 次校验通过。4 MiB 单并发首波写入 p95 为元戎 15.89 ms、Mooncake 15.06 ms，配对差的 95% 区间为 [0.03, 2.21] ms。11 项对照已保存至 PR 并重新加载核对。[Guest 分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-parallel-warmup) [缓存矩阵](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-parallel-warmup) [PR #300](https://gitcode.com/openeuler/KASandbox/pull/300)

单并发写入分段在天梯 `/home/worktrees/kas-c1-put-phases.73efYE` 复跑。补齐原验证器的固定依赖，以独立 `w210n4` 隔离失败的准备步骤。两侧各四实例，元戎 8 条目录空闲连接、同步提交及 `fdatasync`。`terminal=verify=0`，192 次 4 MiB 读回通过，关联到 236 次 PostgreSQL WAL 刷盘。`sha256sum -c results.sha256` 通过，`python3 -B reduce.py | cmp - summary.json` 一致，`summary.json` SHA-256 为 `e3d6163c60c5d37c489017271bc4002109f5929295f27e6f486a89a5bc31516d`。带探针首波 p95 为元戎 19.684 ms、Mooncake 15.246 ms。元戎首波目录准入与发布 p95 分别为 12.323、5.459 ms，SDK 缓冲准备为 5.125 ms，并与准入重叠。第 8 次元戎首波请求耗时 182.801 ms，同请求准入与发布分别包含 107.592 和 64.601 ms 的 WAL 刷盘，合计 172.193 ms。第 17 次也观察到 30.461 ms 的共享缓冲准备。这组带探针数据独立于 202 的正式性能统计。

同一批收据按请求关联共享区准备、目录放行、载荷发布和 manifest 完成。48 笔元戎首波中只有 1 笔在放行后仍有准备，复用时有 10 笔。固定其他跨度，只扣除放行后仍在准备且阻塞请求返回的部分，模型 p95 保持首波 19.684 ms、复用 13.963 ms，同窗 Mooncake 为 15.246 / 10.328 ms。首波单请求最大可节省 4.492 ms，复用为 3.170 ms。两次同步目录提交仍处在关键路径。`python3 -B prepare-bound.py | cmp - prepare-bound.json` 可在原目录复算，汇总 SHA-256 为 `0549858c2244b757445e66446c533ffb7c0919c8ae7e71d3c85e5571521c1c6a`。

准备阶段收益上限已发布，站点提交 `f556df445fa40daa41ac0f789389fecffffe7efe`，部署文件 SHA-256 为 `53dcb110e505dd9df350b0b9e4116339aadbc953653890bfab6126ae46fb093f`。浏览器展开后核对模型和实测两行 p95。[逐请求模型](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-c1-put-prepare-bound-539)

发布阶段候选 `610861b` 基于 `539af5f`，只修改既有 `catalog/session.go`。对象写租约串行化库存检查与同对象登记、回滚，最终 `UPDATE` 获取上传行锁并复核 staging 和对象归属。登记分片、同步提交及原子切换指针保留原有协议。天梯 `/home/worktrees/kas-publish-row-lock213.RLQWnt` 排队验证真实 PostgreSQL 的目录回归和模块 race，输入清单 SHA-256 为 `a217257755e2dab212c9c306d9213cb5011f8cac913eb1fb6c08ef6f327ee96d`。候选性能有待独立配对。

213 回归后在同一独立数据库运行 `run-publication-wal.sh`。从两个固定提交取真实发布语句，在相同的目录对象锁、4 MiB 单分片库存和同步设置下交替执行 20 对，核对 40 个已发布指针。`EXPLAIN (ANALYZE, WAL)` 报告语句执行、WAL 记录、字节及完整页镜像。该口径不含 COMMIT 和刷盘墙钟，不能替代客户端配对。输入清单 SHA-256 为 `6e679627f792e16a7c9c2e18bf387d08219ecf2b8190dd7bd219f455c9831aec`，终态与结果清单分别为 `wal-terminal` 和 `wal-results.sha256`。

213 的模块 race 回归与 PostgreSQL WAL 核对均为 `verify=0`。40 次发布全部核对已发布指针。基线 / 候选的 WAL 中位数为 3 / 2 条、250 / 199 字节，语句执行中位数为 0.389 / 0.446 ms。候选有 1 次完整页镜像，基线无。已校验 WAL 结果清单，SHA-256 为 `5eb0f3ad0ac81e77a97576459f6defee850728c00e215d29a7b4ef11412ddec4`。

214 在 `/home/worktrees/kas-cache-publish-row-lock214/bench` 运行四窗 `539af5f / 610861b / 610861b / 539af5f`。沿用 202 的 32 KiB C8 Blob.WriteTo、4 MiB C1 Put、16 MiB C8 seekable file 的首波和复用窗口，两侧各四个数据实例，目录保留 8 条空闲连接。13,056 次校验通过，终态为 `verify=0`。输入清单 SHA-256 为 `7ba534e223b77865a2e87c957f8dc73ca059ddb91170502e89389f9f5ef7d0d6`，结果清单 SHA-256 为 `e4fefe2697ce9b5a9682d7bd84846af4a40b419f53633f188064cf0cf6283955`，从全部原始样本复算得到同一 JSON。4 MiB C1 首波写入 p50 为候选 13.07 ms、同窗 Mooncake 14.41 ms，p95 为 17.65 / 15.60 ms，差值 95% 区间 [+0.29, +3.02] ms。本轮元戎两基线窗 p95 为 42.21 ms，202 同配置基线为 15.89 ms，基线波动较大。16 MiB C8 首波写入 p95 为 37.82 / 107.91 ms。对比见站点提交 `a399165d8bf767ab3efac5cde4ba4f624a27036d` 和 PR 描述。站点章节 SHA-256 为 `54fdfd75b5adddef45eb2e6183a6ab9794feab08c5c54e6fcb6d9766b45a13c3`。[缓存四窗](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-publication-lock) [PR #300](https://gitcode.com/openeuler/KASandbox/pull/300)

217 复用 210 的同请求计时与 PID/WAL 对齐，在 `/home/worktrees/kas-c1-put-phases217` 固定 `610861b`。每侧四实例，4 MiB C1 Put 48 对的首波和复用共 192 次读回校验。分别关联准入、SDK 缓冲准备和载荷发布、目录发布、WAL 刷盘与解锁，用于解释 214 的 p95 差异。控制器等待 215 的进程退出，输入清单 SHA-256 为 `f34c4c515e8ff6ffd88b2ffecd7c71b7be92da0de90dd4540dbbf4616efbbcb9`。

217 首次在 PostgreSQL 启动前因专属临时目录不可穿越退出，保存原收据后，使用 `w218n4` 和仅允许穿越的上层目录权限复跑。终态 `verify=0`，192 次读回通过，同请求关联到 237 次 WAL 刷盘。首波 p95 为候选 20.58 ms、同窗 Mooncake 15.76 ms。元戎准入 p95 13.55 ms，其中 WAL 刷盘 p95 6.42 ms，发布 p95 5.43 ms，其中 WAL 刷盘 p95 2.90 ms。最慢请求 30.72 ms，准入 16.16 ms，包含 5.71 ms 刷盘，重叠的 SDK 缓冲准备为 14.06 ms。完整样本复算逐字节一致。输入清单 SHA-256 为 `c25cc1f6eabcbe9de88cbaca50f1cd80ddf1b2d3de444905676d7c5bd00c9cf2`，结果清单 SHA-256 为 `4e15df1b69e2726a0d9ccc7c36096719eb2713f71b242ca369c29ccc6bec6555`。报告生成入口为 `cache-c1-wal`，站点提交 `be2f83d0ee1bf66463d83222fd6cb0dea13252bc`。[4 MiB 写入分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-c1-wal-phases)

220 用相同 `610861b` ELF 及同一 4 MiB C1 Put 输入，在 `/home/worktrees/kas-cache-wal-sync220/bench` 对照 `fdatasync / open_datasync / open_datasync / fdatasync`。四窗各有同窗 Mooncake 数据，核对候选与基线的 ELF、载荷、CPU、持久化配置和两侧四实例一致。保持同步提交、fsync、full-page writes，WAL 写入同步方式是唯一配置变量。首波及复用预计 768 次校验。控制器在 219 完成并核对收据后启动，清单 SHA-256 为 `5ca04700525df997cb2edd2a0762e7b5229b7f47bca6ee4d9674c27b597f8576`。

220 四窗全部通过。现有配置 `fdatasync` 的首波 p95 为元戎 / 同窗 Mooncake 15.98 / 15.35 ms，`open_datasync` 为 17.67 / 16.13 ms。复用 p95 分别为 11.27 / 10.04 ms 与 10.87 / 9.77 ms。元戎 `open_datasync - fdatasync` 的 p95 配对差值区间首波为 [-2.72, +2.30] ms，复用为 [-3.27, +0.98] ms。本轮保留 `fdatasync`。768 次写后读回均正确，原始样本归约与结果文件逐字节一致。结果清单 SHA-256 为 `7a6d0a85e91eda5de46082652499f8f9df9f2a182421b2eecce98ee82299f0df`，发布生成器入口 `cache-wal-sync`，站点提交 `2ccd756093e169a335e76f8d9b2b5c43c88e779b`。PR 描述已核对两种首波 p95。[WAL 四窗](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cache-wal-sync-method)

222 在 `/home/worktrees/kas-cache-upload-fk222/bench` 复用 220 的同一 `610861b` ELF、4 MiB C1 数据和四窗顺序。两档都使用同步提交、fdatasync、fsync、完整页写入与每侧四实例。候选只在新建的实验 PostgreSQL 中移除 `uploads.namespace_id` 到 `namespaces` 的直接外键。上传仍经 `(object_id, namespace_id)` 约束到对象，对象再约束到命名空间，保留 current_upload 的复合外键。每窗先检查已经验证的约束，试写正确命名空间，确认跨命名空间上传被复合外键拒绝，之后回滚探针，再执行首波和复用 768 次写后读回。控制器等待 221，输入清单 SHA-256 为 `9a3231738b00502273c4fa3721f7d9db96a0ff865e5acde1a6716fcb25823604`。

222 首窗在采样前退出，原因是约束探针默认连到管理库 `postgres`，目录 schema 位于应用数据库。首窗释放收据通过，原日志保留在 `attempt-postgres-database/`。使用新服务标识 `w2251` 至 `w2254`，按实际目录 DSN 取数据库名，探针和候选 DDL 均在同一测试应用库执行，WAL 统计仍使用原口径。重试输入清单 SHA-256 为 `232b7188ed1f01fc77b5a68cb77f0f38acf6bbf4b1dcee90403820278c02a71e`。

在启动 222 前，用 218 原始请求计算固定其他阶段的敏感性。把可影响关键路径的 SDK 缓冲准备扣除后，元戎首波与复用 p95 均无变化。扣除整个解锁阶段的 p95 改善上界分别约 0.40 / 0.43 ms。单独扣除准入 WAL 同步时，首波 p95 为 13.35 ms；单独扣除发布 WAL 同步时，复用 p95 为 10.59 ms。此处为解释尾时延的逐请求算术，真实同步及持久性继续开启。收据目录为 222 的 `bench`，`critical-path-bounds.sha256` 的 SHA-256 为 `fa91a2220039622fe98869a63e6becf3c55ef64a409b97325145f03605eaedd5`。

203 在 `/home/worktrees/kas-range-read-batch203` 等待缓存四窗退出并校验结果。沿用 198 的 4 MiB 对齐范围、一实例、并发 8、64 MiB 固定输入和 8 条目录空闲连接。只变更公共 range reader 的目标切片大小，顺序为 16 / 4,096 / 4,096 / 16 KiB，两侧每窗使用同一读取批量。两侧分别记录 reader 打开、读取、关闭、波次及完整字节校验，按样本核对实际批量和偏移，并核对四窗使用同一个 `539af5f` 验证器产物。输入清单 SHA-256 为 `ac61f78ba1e3e5a22b13ff2dcdbcab1a3d26d55b69125ad933d8632561b5ed35`。这轮计量公共 API 的目标缓冲填充成本，单独保留 Guest 的 XFS mmap、渐进唤醒和实际读回结果。

203 成功后，在天梯运行目录执行 `sha256sum -c inputs.sha256`、`sha256sum -c results.sha256` 和 `python3 -B range194-reduce.py | cmp - summary.json`。将 `terminal`、`results.sha256`、`summary.json` 和 `windows.jsonl` 拷至 `PROOF_DIR`，用 `python3 -B scripts/analysis/perf/kas_admission_overlap_report.py range-batch PROOF_DIR` 生成带分段、吞吐和配对区间的图表。

203 的两份清单通过校验，复算输出与 `summary.json` 逐字节相同，6,144 次读回均正确。使用 16 KiB / 4 MiB 批量时，首波 API p95 为元戎 18.21 / 9.76 ms、Mooncake 31.38 / 27.60 ms。复用 p95 为元戎 10.28 / 6.72 ms、Mooncake 28.31 / 29.43 ms。`summary.json` SHA-256 为 `68803b0bd3c4a2e52400eeb85b95d76482f1b7d8f3266ee5e999ae6b8b8ec4eb`。

204 在 `/home/worktrees/kas-full-guest204` 等待性能控制器退出并核对后端资源回收。沿用 137 的官方 `start.sh test-e2e --all`、E2B SDK 2.50.0 和验证器 `3bd5a27`，编排器则固定为 build199 的 `539af5f`，存储树为 `e3f4f3260ab279fef5a3acf79eecd4d10876c20d`，ELF SHA-256 为 `962935202027636058eba9d5941488f1c7369a6bfef04b6b0f88ba5a0a68120f`。新启一个元戎 worker、一个 Coordinator 和独立 PostgreSQL，使用 12 GiB 载荷额度、8 条目录空闲连接、同步提交和本机共享内存。核对 116 项用例、真实 Firecracker 与内核、实际共享 memfd、资源清理、配额和原前端恢复。输入清单 SHA-256 为 `9f6745bb9896d7ed6cbc22e0155028f981cf28e957224ddea494563227d27c46`。终态以 `terminal`、`evidence.sha256` 和 `backend-exit.json` 为准。

204 终态为 `verify=0 cleanup=0`。官方 Guest 116 项全部通过，53 项资源已清理，原前端恢复、独立后端退出以及编排器与 worker 的共享 memfd 设备号、inode 和文件偏移匹配均有收据。`evidence.sha256` 校验通过，清单自身 SHA-256 为 `71f76694d21bf74a00313a8b11c6f487475b13c9032ddf290b5af62a2deac49a`。

205 在社区基线的独立 worktree 提交 `8b5f3e1`，变更 Firecracker 的两个已有文件。保持驻留页、present 和 write-protected 判断，连续驻留页每次最多读取 512 个 pagemap 项，较大 guest 页仍逐页检查首个 host 页。天梯 CPU 79 上对同一 64 MiB 映射做 12 次交替读，逐次核对完整位图。16,384 个连续驻留页的标量 / 批量中位数为 87.5603 / 0.3963 ms，间隔驻留的 964 页为 3.2993 / 3.1437 ms。Rust 回归覆盖批量边界、稀疏页与跨 host 页步长。探针清单位于 `/home/worktrees/kas-fc-batched-pagemap205/probe/receipts.sha256`，SHA-256 为 `c1c722143809fbdd2d59d4292babb6574e44e480dee58329a98897b4ce42488f`。完整 Firecracker 离线构建及库测试在 204 结束后启动，输入清单 SHA-256 为 `028ddcfca8a5a8d5d889114fda5109aaeab074108091404fe775ff50e136812f`。微基准只计页表扫描，真实 Guest 仍需同配置 A/B。

206 已在 `/home/worktrees/kyrmeta29/guest206-fc-pagemap` 等待 205 构建验收。按原版、批量版、批量版、原版的顺序重复四组，共 16 对，复用 201 的 24 个输入制品、XFS、每侧一个 12 GiB 数据后端和目录 8 条空闲连接。两侧都使用同一个 `539af5f` 编排器 ELF，同一对切换相同 Firecracker 版本。快照前和文件回读计时后，按 Guest API socket、宿主机 PID/startTicks、设备号及 inode 验证实际 Firecracker，计划覆盖 32 次快照和 96 次文件读回。该取证已在当前天梯运行中的原版 Guest 上命中。归约单列 Firecracker 读脏页、编排器快照准备、同步上传与冷恢复，并检查两档元戎共享 memfd。候选 `8b5f3e1` 已推至个人 fork 并回读分支 SHA。[Firecracker 候选分支](https://gitcode.com/yche-huawei/KASandbox/tree/codex/firecracker-batch-dirty-pagemap)

206 脚本清单 SHA-256 为 `be8af83fab32e0e1172008f45784850cecf7ed3a52aad1ebddff7eea0c976273`，共享映射观察器清单为 `754eebe1a9ffd283d9fdf0200f769f9d4e9f4a5d1924819cf745f2a4d5732b6c`。结束后检查 `controller-terminal` 为 `reduce=0`，执行 `sha256sum -c results.sha256`。在运行目录使用 `PYTHONPATH=/home/worktrees/kyrmeta29/gpair6 python3 -B compare-dirty.py | cmp - dirty-phases.json` 重算阶段对照，`comparison.json` 保留端到端配对结果。

205 的离线构建补上同一 RPM 的 libclang 22 和资源头路径，构建缓存放在天梯 tmpfs，源码提交不变。发布构建、脏页位图 Rust 回归及动态依赖检查通过。`results.sha256` 自身 SHA-256 为 `83e46b71cf059da0979d53cf08247e791d050b05bbd98f2e308722efb4f9d272`。206 启动前解码两侧已有 GNU 诊断构建的 seccomp 输出，按 API、vCPU、VMM 三类逐指令比对一致，规范化 SHA-256 为 `797b76cd5b8160aebd585605706abd972f3fb4bec9ff00176d70f1772586e8e6`。这轮使用原实验的隔离配置。

完成 206 后用 `python3 -B scripts/analysis/perf/kas_admission_overlap_report.py guest-firecracker PROOF_DIR` 生成 ECharts 标题、端到端及快照准备表。生成器同时核对终态、结果和过滤器清单、实际 Firecracker 两套摘要、两档共享 memfd 证据和 96 份 HTTP 读回。每档 8 对，p95 等于最大样本，解读需参考 p50 和配对区间。

206 实测完成 16 对、64 次原制品恢复和 32 次空缓存读回，两档均取得元戎共享 memfd 的收据。脏页读取 p50 从元戎 / Mooncake 115.06 / 113.92 ms 降至 23.12 / 24.86 ms。批量版新快照空缓存读回 p95 为 1,199.66 / 1,139.46 ms。Mooncake 批量版最慢一次快照请求为 27,316.13 ms，其中编排器准备 25,131.38 ms，同步上传 90.03 ms，读取脏页 25.122 ms。准备期间 rootfs 导出后到准备返回为 21,382.69 ms，设备采样 sda 使用率 97.90%、平均写请求等待 122.11 ms。设备采样覆盖同一时段，当前取证粒度无法分配给具体文件操作。结果和渲染清单的 SHA-256 分别为 `1253726911fcd5edbfa8e74b74e475284dbf807900ac4d73e316f8c486c25bea`、`3d314d8c7281b817fa7ddd1d7b1ddb2bd8b6c7f347d8aadca2bc60c210f7496c`。站点提交 `ec35b0d7c5fd4da9eedce04beb25891e3b25be43`，已复算公网章节 SHA-256。[端到端与快照分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-firecracker-dirty-batch)

`/home/worktrees/kas-guest-http-correlation212.cpbl8J` 在 206 与图表复算退出后构建 envd 0.8.2、客户端代理和编排器。构建输入固定 runtime `f86a0e8` 及 199 的 KAS `539af5f`，沿用 207 隔离 Go overlay。输入清单 SHA-256 为 `d344b9ea796f27d8ba3b641df31cb70b1ac6dba61dd60340f1fba1e029d4a478`。关联器只接收与 SDK 收据同一个 UUID 的三条完成日志，保留 envd、编排器代理和客户端代理的独立跨度。E2B SDK 2.50.0 环境已通过关联、跨请求隔离、缺失和重复记录、无效角色与时长校验。真实 Guest 仍需同一测试读回三层日志并核对字节。

envd 通过宿主编排器的 `/logs` 投递 JSON。隔离前端设置 `LOGS_COLLECTOR_ADDRESS` 为 `kas_guest_envd_timing_receiver.py PORT RECEIPTS` 输出的本机地址，接收器记录请求 ID、Guest ID 和 `serve_after_open_ns`。代理完成事件分别从前端 `proxy.log` 和 `orchestrator.log` 读取，解析器校验日志角色。天梯回环通过有效和无效请求、只保留诊断字段、JSON 与 Zap 控制台格式和三层关联。两侧先在 Guest 存活时收齐同一请求，再执行环境清理。

212 的 `run-correlated.sh` 在 206 完成和构建校验后运行四对。每侧固定上述诊断 ELF、同一原版 Firecracker、1 个数据实例和 12 GiB 容量，沿用 24 个输入对象、XFS 空模板缓存、8 条目录空闲连接和同步提交。文件读回计时结束后再等待同一 UUID 的三层日志，检查 envd 日志的 Guest ID 后清理。已在天梯验证延迟投递、错 Guest 和缺失日志三种情况。控制器清单 SHA-256 为 `989973cd953dc9b0b67aaf0df42f7c228112e990c86e67668a07f4a57cd35de8`，Guest 读回脚本清单为 `005da1e57f1e77e6a6b51a415762de7e93299acb5dffff5fff61fc5a1161466a`。结束后要求 `diagnostic-terminal=verify=0`、24 次完整读回、16 次缓存回收及 `diagnostic-results.sha256`。分组只报中位数和最大值。

212 构建结果已通过校验，产物清单 SHA-256 为 `0a2eb0f95e2df4bb2183f2148b5d2757b3b6a673307f6973bbf2e79c706992bf`。首次预检等待 43719，固定版本的遥测接收器实际监听 43717。失败记录保留在 `preflight-port-43719/`，控制器预检和编排器的 OTLP 地址统一为 `127.0.0.1:43717`，并用同一二进制验证监听。控制器和诊断输入清单的 SHA-256 分别为 `3fcfd2e5f2c03c86020695a1cbade0a6f2bef2b3e9a3d1a4d2e419644f0a43ba`、`32ad67620da0f259a6a96a2ea5f0a3bccd6b5d388fffab0ce1d18f44c5013414`。重试由 `run-after-214.sh` 等待 214 控制器及后端退出后启动。

212 重试恢复了原有前端并清理后端，首个 Guest 未返回 envd 的两项 header。API 日志确认通过固定模板快照制品创建时请求仍是 `snapshot=false` 且使用 envd 0.8.0，因此标准 Create 入口跳过仅对 resume 启用的在线升级。215 在 `/home/worktrees/kas-guest-http-correlation215` 启用诊断构建覆盖，沿用相同 `maybeUpgradeEnvd` 版本与身份检查；诊断链接标记只作用于实验 ELF。前两次后端预检因临时路径和已占用的 cgroup 名失败，记录分别在 `attempt-startup-path/` 与 `attempt-occupied-cgroup/`。已校验构建产物，产物清单 SHA-256 为 `8ed55b1f2ca210b9e569344a6ede85ad553e33028cf74802eab1305a79473a54`，现用 `gion216` 资源名，控制器和诊断输入清单 SHA-256 为 `64cac41da9e2935874f898c927a413c91167506ea770e09205304e49e2cea675` 与 `64c5c0b7f3e9db25d584c9346760ab9dbd3f1c4bf3504583173fa3dc2dc493fc`。首个元戎试次三次读回通过，完整对比按 24 份收据验收。

215 的 24 次 4 MiB 字节校验、UUID 三层日志关联、共享 memfd、后端退出、原前端恢复均通过。四对完成时，缓存清理脚本还要求旧 profile 前缀，16 次清理由独立的 `recovered-cache-reclaim/reclaim.py` 在核对进程退出、路径 inode、挂载和收据后完成。原始失败汇总和恢复收据均进入校验清单，终态 `verify=0`，结果清单 SHA-256 为 `338938c267cc088caaa2bdd6b1043626c880cc941783472bf4cf52acd0b833ab`。新快照空缓存读回的 SDK 文件读取 p50 为元戎 / Mooncake 655.22 / 650.51 ms，等待响应头 339.54 / 328.86 ms，envd 进入处理到 open 前 53.60 / 27.89 ms。SDK、代理和 envd 计时相互交叠。报告生成入口为 `guest-correlated-http`，站点提交 `32fad8402e583eba48be47e882bd21778fef84e8`。图表初次加载固定寻找 p95，已用场景的首个有效选项作为兜底。修正提交 `f0161d20e2a6d0f8b001ff84067eedecd919ec09` 已在浏览器验证默认渲染及场景切换。已将写入和 Guest 分段同步至 PR 描述。[Guest 三层分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-correlated-http) [PR #300](https://gitcode.com/openeuler/KASandbox/pull/300)

219 在 `/home/worktrees/kas-guest-http-correlation219` 复用 215 的固定配置与实验入口。envd 额外计量用户查询、路径解析和 stat，编排器记录 rootfs 处理、元数据文件写入及原地恢复的独立跨度。诊断构建、输入与收据分别固定在独立目录，构建输入 SHA-256 为 `9a8af79c5267b7e2129757b805544b87a39a97c670004e4fa19a95c4010a975b`，诊断输入为 `1fe8c08ed4ecf78680de803ba8fa92b34a34e2fceef252d78623d331d6a1aa32`。

219 完成四对、24 次字节校验、UUID 关联、共享 memfd 核对和 16 份缓存回收，控制器 `verify=0`。独立归约核对四个直接子跨度的父 ID、时间边界与完整性，运算结果逐字节一致。元戎 / Mooncake 复跑冷读文件请求 p50 为 683.33 / 674.53 ms，envd 在 open 前为 27.97 / 35.35 ms。元戎第 3 对的快照 API 为 6,785.24 ms，其中本地元数据写入 3,761.56 ms。Mooncake 第 2 对 API 为 15,611.52 ms，其中 Firecracker 创建快照 12,682.17 ms。诊断和细分清单 SHA-256 分别为 `41a557662e0d9936dda0d796d41c6b5e07e97c1caa5ae2da29b22fa14212860e` 和 `89ba811c9fbfd5fa52ed186f58971315093ef6d32378b758bb6534ea8f87e2e3`。报告入口 `guest-snapshot-detail`，站点提交 `4a34aac673f547446283102e93c8778d0ee456f9`，已核对公网页和 PR 描述。[冷读与快照准备](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-snapshot-detail)

221 在 `/home/worktrees/kas-guest-metadata-overlap221` 排队构建与运行。诊断控制以相同 KAS `539af5f`、编排器 ELF 和 Firecracker，按两组 ABBA 做 8 对，逐次通过宿主机实际进程环境确认重叠开关，计划 48 次字节校验与两档共享内存收据。诊断候选在元数据字段固定后启动原有写入与同步，返回前和清理前都等待写入结果。完成后以父跨度关联 VMM、内存、rootfs 和元数据，计算同请求实际覆盖长度。构建输入 SHA-256 为 `6bf0547e332ae11e1dda97b59fb68510eb0e24cc4e552db6c97df5facca6d38d`，诊断输入为 `9f09ac286a8b9e452016c4c843c478a1b1ea7b398102646ab3811e368f96ae9e`，后置归约脚本为 `0bfa3b0140d0f11a3af207ebb05946ee618b3667348a70d8058fa5cad2e6e4ac`。归约保留因调度延迟而没有实际重叠的试次。已用前两对收据确认两档共享 memfd，基线无交集，候选第 2 对两侧均观察到写入和快照准备交叠。构建产物清单 SHA-256 为 `24ccfeaf07b00560085d2f882813cb80f2950ac721c177859982b1f2279ba0a2`。

221 的八对全部完成，48 次字节校验、32 份缓存清理、两档共享 memfd 和三层日志关联通过。并行组元戎 / Mooncake 的实际重叠 p50 为 66.86 / 16.03 ms，元戎 rootfs 处理结束至准备完成 p50 由 151.34 降至 0.03 ms。元戎快照准备 p50 由 1,406.84 升至 1,488.21 ms。快照 API p50 串行为 3,398.18 / 1,902.31 ms，并行为 3,107.26 / 2,239.13 ms；最大值串行为 7,847.76 / 4,903.16 ms，并行为 9,009.42 / 10,777.98 ms。每档四对，本轮保留串行。独立归约逐字节一致，结果清单 SHA-256 为 `be828eb64127c151b2bc217758d0807dbe0bc417601a0a6ecdf83ddf7ffd616e`。报告入口 `guest-metadata-overlap`，站点提交 `c9cc997faa731005c426d68f0ddaf90e437ab0a6`，已核对公网页和 PR 描述。[快照并行对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-metadata-write-overlap)

190 和 191 已发布至同一报告，网站提交 `2d992b9`，部署文件 SHA-256 为 `cf21bae3dc6c2babb603db7285ade49ca3ba5b177faad762a8e2390f57a52d31`。公网两节正文与发布文件逐字节相同。PR #300 的描述已同步候选的 Guest 五项与缓存六项数据，保留 PR 同树数据、116/116 验证及历史来源。[PR #300](https://gitcode.com/openeuler/KASandbox/pull/300) [Guest 端到端及共享内存](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-admission-overlap) [缓存矩阵](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-catalog-admission-overlap)

## 早期归档与薄接入静态复建

本次只做本机实验目录的静态组合，未运行 Go、构建或服务。固定归档与薄补丁得到的源码指纹，与已通过的 consumer-02 / smoke-03 完全一致；这不冒充一次新的“归档组合编译通过”。

| 固定输入 | 值 |
| --- | --- |
| KAS 提交 | a7e152ff1e2dd4aa2ff6a356ce3e53d19164f208 |
| KAS archive SHA-256 | a2f7a923a16f9715e46b0dae9f3de30dd01e5e4fa9dc3918673b62d487e951c8 |
| 归档范围 | LICENSE + storage-yr，共 23 文件；含 schema.sql、go.mod、go.sum |
| runtime 基线 | e9ae55e8da6c01dcd60e6d863821ac0598e339d4 |
| 18 路径 thin patch SHA-256 | 07e93159c6aca3f094a54d0c340ae6ac2fd315fd5c8972bd31ecb68fb8f682a3 |
| KAS module / thin storage 指纹 | 331d57a81eb17e5b557d738a1e8b7812cb768f029801a73e907d96a541657fcb / 4abdf004bb7d7c735f5fef4a3b569c6a83f1893a4085aa5fa0bac807ba5e1ce5 |

静态结果见 [组合核对收据](evidence/archive-thin-static-a7e152f.json)。真实 consumer-02 的 module-owner、package-owners、双 tag make 三步 rc=0，三个产物齐全；本次只对照其已保存的 modfile 和源码，没有重跑它。

## 必须先备齐的输入

- RUNTIME_GIT 必须已有 e9 基线：它是 2026.30/f32ee8 加发行包的标准 Patch0–42，不是裸上游 tag。社区复建应从固定包仓 5674da0 的原有准备步骤得到同一树，不能假设上游能直接 fetch 此本地组合 commit。
- KAS_ARCHIVE 为上表带 LICENSE 的源码归档；THIN_PATCH 为上表 18 路径补丁。目前薄补丁仍是本地/实验附件，尚未作为社区集成版本发布。
- Go 1.26.5 用于这个 runtime；KAS module 的 go 1.25.4 不能降低消费方的工具链要求。还需 C/C++ 编译器、固定 MC/DS SDK 的 headers、libraries 及其传递动态库，和既有 Go module payload/cache 或依赖下载能力。
- SDK 参考身份：libmooncake_store.so SHA fc3c5542009af247ffccd50ca51f67f0c6168b93a4d15f73de1cdad42d89a015；libdatasystem.so SHA 8f9900b31244e22d7a9fde27c2a51abddd8a2894337eeabe0b6ba43d3785a98c。不能只复制两个 .so 后省掉 include、libmooncake_common 或 DS service/lib。
- 所有路径变量须为绝对路径，WORK_ROOT 为仓库外的新目录。以下是供指定 Linux/amd64 验证节点执行的命令，本轮没有执行其中的 Go/make/ldd。构建不需要服务 endpoint 或 DSN。

## 固定源码与模块绑定

在已有 KAS Git checkout 中生成归档可使用前文的 git archive / gzip -n 命令。消费端校验输入后，新建 runtime worktree，KAS 归档解压到其旁边；不改原产品 checkout：

```bash
set -eu
mkdir "$WORK_ROOT"
printf '%s  %s\n' a2f7a923a16f9715e46b0dae9f3de30dd01e5e4fa9dc3918673b62d487e951c8 "$KAS_ARCHIVE" | sha256sum -c -
printf '%s  %s\n' 07e93159c6aca3f094a54d0c340ae6ac2fd315fd5c8972bd31ecb68fb8f682a3 "$THIN_PATCH" | sha256sum -c -
git -C "$RUNTIME_GIT" worktree add --detach "$WORK_ROOT/runtime" e9ae55e8da6c01dcd60e6d863821ac0598e339d4
git -C "$WORK_ROOT/runtime" apply --check "$THIN_PATCH"
git -C "$WORK_ROOT/runtime" apply "$THIN_PATCH"
mkdir "$WORK_ROOT/kas" "$WORK_ROOT/build"
tar -xzf "$KAS_ARCHIVE" -C "$WORK_ROOT/kas"

export PATH="$GO_1_26_5/bin:$PATH"
export GOWORK=off GOTOOLCHAIN=local
ORCH="$WORK_ROOT/runtime/packages/orchestrator"
MODFILE="$WORK_ROOT/build/orchestrator.mod"
CANON=gitcode.com/openeuler/KASandbox/storage-yr
cp "$ORCH/go.mod" "$MODFILE"
cp "$ORCH/go.sum" "$WORK_ROOT/build/orchestrator.sum"
(
  cd "$ORCH"
  GOFLAGS= go mod edit "-modfile=$MODFILE" \
    "-require=$CANON@v0.0.0" "-replace=$CANON=$WORK_ROOT/kas/storage-yr" \
    "-replace=github.com/e2b-dev/infra/packages/shared@v0.0.0=$WORK_ROOT/runtime/packages/shared" \
    "-replace=github.com/e2b-dev/infra/packages/clickhouse@v0.0.0=$WORK_ROOT/runtime/packages/clickhouse"
)
```

上述正是 consumer-02 的最小 metadata 差异：临时 require + KAS absolute replace，以及两个已有 local replace 重锚；其他 pins 不变，临时 .sum 直接复制产品 .sum，其 SHA 为 35798410526d9c53297f8ed174ee20ecba8b4ab5d777c5c926813008e78bb62e。没有缺少第三份 go.sum，也不需要 tidy。canonical v0.0.0 仅在外置 modfile 中作本地绑定，不能当成已经发布的 module 版本。

## SDK 环境、归属检查与构建

MC_PREFIX、DS_PREFIX、CC、CXX、CXX_RUNTIME_LIB 均由匹配的 SDK/工具链安装提供。DS_PREFIX 的布局与现有 consumer-02 一致；若 SDK 打包布局变化，按实际安装映射 include/lib，不能把下列路径当默认系统依赖。

```bash
set -eu
export CC CXX
export CGO_CFLAGS="-I$MC_PREFIX/include -I$DS_PREFIX/cpp/include"
export CGO_CXXFLAGS="$CGO_CFLAGS"
export CGO_LDFLAGS="-L$MC_PREFIX/lib -L$DS_PREFIX/cpp/lib -L$DS_PREFIX/datasystem/service/lib -lmooncake_store -lmooncake_common -lstdc++"
export LD_LIBRARY_PATH="$MC_PREFIX/lib:$DS_PREFIX/cpp/lib:$DS_PREFIX/datasystem/service/lib:$CXX_RUNTIME_LIB"
export GOFLAGS="-mod=readonly -modfile=$MODFILE -p=8 -tags=yuanrong,mooncake"
(
  cd "$ORCH"
  go list -m -json "$CANON" > "$WORK_ROOT/build/module-owner.json"
  go list -deps -json . > "$WORK_ROOT/build/package-owners.json"
  python3 - "$WORK_ROOT/build" "$WORK_ROOT/kas/storage-yr" <<'PYOWNER'
import json, sys
from pathlib import Path
root, core = Path(sys.argv[1]), Path(sys.argv[2]).resolve()
canon = "gitcode.com/openeuler/KASandbox/storage-yr"
module = json.loads((root/"module-owner.json").read_text())
assert module["Path"] == canon and Path(module["Replace"]["Dir"]).resolve() == core
raw = (root/"package-owners.json").read_text(); rows = []; decoder = json.JSONDecoder()
while raw.strip():
    raw = raw.lstrip(); value, used = decoder.raw_decode(raw); rows.append(value); raw = raw[used:]
owned = [v for v in rows if v.get("ImportPath", "").startswith(canon)]
assert len(owned) == 3 and all(Path(v["Dir"]).resolve().is_relative_to(core) for v in owned)
assert not any("/pkg/storage/yuanrong" in v.get("ImportPath", "") for v in rows)
PYOWNER
  make build BUILD_ARCH=amd64
  ldd -r bin/orchestrator > "$WORK_ROOT/build/orchestrator.ldd.txt"
  ldd -r bin/clean-nfs-cache > "$WORK_ROOT/build/clean-nfs-cache.ldd.txt"
)
```

构建前必须核对 module-owner 的 Replace.Dir 为本次 archive/storage-yr，三个 KAS package 的 Dir 均在其下、无旧 pkg/storage/yuanrong；检查失败就停止。两个 loader 输出不得有 missing/undefined；fc-netns-exec 是静态产物。外置 modfile 的 GOWORK=off 解决原 workspace 整图 ugorji 歧义，不用升级依赖规避它。SDK compiler/runtime 与 Go module payload 不由 KAS 源归档提供。

公开 API bench 的既有入口也可使用归档目录，命令见 [provider-bench](provider-bench/README.md)：--kas-root 指向 WORK_ROOT/kas，--output 为另一新外部目录。归档没有 .git，build.json 的 git_head / diff 可以为 null；用已校验 archive SHA + module_source_sha256 记录来源，不伪造 HEAD。它已有 require/replace/Replace.Dir 与只读检查，无需往 runtime 拷测试代码。

## 早期 24 路径提案的关联审查记录

保留 #300 的 24 文件核心范围。在描述中关联固定 SHA 的 18 路径薄补丁、本文复建命令和脱敏收据即可先让社区审查调用关系；薄补丁应作为可公开下载的审阅附件或已发布的配套提交，不能只给私有 /tmp 路径。当前还缺这个公开附件以及将固定 KAS archive 作为包仓 Source 明确预置的发布步骤，尚未宣称完成 RPM 发布。本轮不另开 PR，不把核心复制回 runtime，也不变更现有历史草稿。

当前验证收据：[smoke-03](evidence/kas-owned-smoke-a7e152f.sanitized.json)、[a7 单次 SHM](evidence/kas-owned-shm-pointer-a7e152f.sanitized.json)、[短 Blob.Put A/B](evidence/kas-owned-ab-blob-put.sanitized.json)。SHM 只确认 worker↔SDK 的实际源区间，ReadAt 仍复制；A/B 正确性 864/864，中位数略降但尾部劣化、未达目标。Guest 与正式性能矩阵仍待完成。


## 附录：当前正确性进展与正式验证最小缺口

后续独立 guest-build-01 已在指定节点用固定 a7 带 LICENSE 归档 + thin/e9 完成 API、client-proxy、envd、orchestrator 四入口构建，orchestrator loader 正确解析两 SDK；API 源码最新 migration 为 20260826075153。这里只证明构建，不代表已执行数据库迁移或 Guest 通过。

本轮已确认 origin/master 仍为 ae9f39b；7e8d1b8 是旧本地 master，不能把它当新上游要求 rebase。这里没有改 ref、rebase 或产品源码。下面几组使用不同候选/产物，不合并为“最终组合全通过”。

| 已有事实 | 实际边界与收据 |
| --- | --- |
| A2：3 路径（2 生产、1 测试） | race 17 顶层 / 48 pass events；借用默认与强制复制回退各 4/4，分别只有 2 YR + 2 MC 控制样本。[收据](evidence/a2-correctness.public.json) |
| A2 的真实 N2 | C8、1 trial、Blob.Put + 4MiB range、两波共 64/64 全字节正确。每 backend 的两个 endpoint 各 16 份；4 个业务 group 各 2 SDK client 均 exit0，prepare/cleanup 的 8 个 oneshot 另记。[收据](evidence/n2-a2-readiness.public.json) |
| N2 的真实服务/资源 | 就绪时 YR=1 Coordinator+2 workers+1 PG；MC=1 Master（内置 HTTP）+2 pools、2 个 6GiB segment。两侧各总 8CPU / 24GiB、NUMA0；YR services 7CPU + PG 1CPU。读回后这套临时 N2 和独立 PG 已清退，不能说当前仍部署 N2。源 receipt / topology proof / close 的 SHA 保存在上一收据。 |
| 后续补记：A2 的 N4 读回 | 同 A2 / 9495… ELF，C8、1 trial、相同两 case，64/64 全字节正确；各 endpoint 8 份。4 group × 4 SDK 均 exit0，另 8 prepare + 8 cleanup oneshot；post-exec 八核 mask、GOMAXPROCS=8 和 runner0 已取证。服务真实数量/清退仍由 rdy-n4-01 收据独立证明，不从 client instances=4 推定。[收据](evidence/n4-a2-readback.sanitized.json)；仍非性能结果。 |
| N2 客户端 CPU | 只有 taskset 请求 mask；post-exec 实际 mask 未取证。服务器 cgroup 已核实不等于客户端隔离已证，不能据此给正式性能结论。 |
| A3：2 功能生产文件 | 另 1 个生产路径只改注释，加 2 测试路径，总计 5。isolated 新 PG 1/1、既有 PG 15/15、critical race 18/18（50 pass events），不含 A2。[收据](evidence/a3-isolated-correctness.public.json) |
| A7 / A0+A1 的分段点测 | 两 profile 共 8/8 字节正确。A01 目录客户端路径首/复用约 20.1 / 12.9ms，是 instrumented C1 单点；包括网络/SQL/提交响应，不等于 WAL 纯耗时，不是 A2/A3 或正式性能。[收据](evidence/put-phases-a7-a01.public.json) |

正式 N1/2/4 最少还需：

1. 固定同一最终源码/ELF、SDK、thin 补丁和输入，关联其组合正确性、PG/ABI 门；不把 A2 与 isolated A3 各自通过相加。原 a7 作为独立基线保留。
2. 每个 N 独立部署一次同集群服务，实际确认 1 Coordinator+N workers / 1 Master+N pools 及 N segments、PG 与服务 PID/产物身份、ready/health、UDS 访问和资源。既有计划固定每侧总 payload=12GiB，按 N 为 12/6/3GiB；N1/2/4 计划不冒充完整矩阵，N2/N4 的少量读回也不替代正式性能。保持总 8CPU/24GiB 的策略并记录真实分配，实例数不预示线性吞吐。
3. 用 ready barrier 在 post-exec 后核实每个 SDK client 的实际 CPU/NUMA/内存归属，再发请求；补齐 frontend 独立资源约束。明确新进程首读、同进程复用、后端驻留与 first-touch，不称全冷。
4. 先补本次 N2 尚未覆盖的 Blob.WriteTo、4KiB range、Seekable.StoreFile/metadata，以及共同压缩分帧正确性。若最终产物变化或声称 N2/N4 全部通路都使用 SHM，独立核其实际 getter→对应 worker backing；探针不进正式采样。
5. 再按 N1/2/4 × global C1/C8、同一试次/配对规则跑公共 API 矩阵。C1 每波只有一个活跃 endpoint；C8 才能观察跨实例分工。保留原始逐样本、所有失败/长尾、启动与校验成本，按 case/wave 给延迟、尾延迟、吞吐、资源及配对区间；不从短测中位数或客户端 fanout 宣称不劣化。

Guest 最小闭环还缺：可用 KVM、与当前 runtime 匹配的 Firecracker/kernel/envd/template 输入，以及当前 Orchestrator 的真实存储配置和运行。用当前 YR / MC 各自生成模板与快照，create→Guest 内写读确定性数据→pause/snapshot→停止原 VM→新 VM resume 后完整校验→清理；把 host provider 的实际对象读取关联到这次恢复，不能用直接启动本地 rootfs 绕过存储层。先做单 Guest 正确性，再做同输入端到端性能。StorageProvider 矩阵和直接 Guest smoke 本身不要求 K8s；如果声称 KAS 的 Kubernetes/CRI 用户流程通过，还需从该真实入口再验证，而不能用 SDK smoke 替代。

这些缺口未完成前，结论仍是“功能与机制证据增加，正式性能、Guest E2E 及相对 Mooncake 不劣化尚未达成”。本轮仅整理静态附录和既有脱敏数据，没有启动服务、构建或探针。

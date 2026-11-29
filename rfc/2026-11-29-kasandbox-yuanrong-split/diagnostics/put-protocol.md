# 第 15 轮：4 MiB Put 的三个诊断视角

版本边界：本协议及下面结果来自迁移前等价核心；当前 KAS #300 尚无正式性能结论。模板只用于显式授权的独立诊断，不自动执行。

协议已获 root 批准；此文件记录设计，不把第 12 轮 smoke 的小样本耗时当正式劣化幅度。当前源码/SDK/后端冻结，不先改产品。lab 唯一管理 client/业务；module agent 唯一管理 tracer；native agent 唯一管理私有 PG 的 GUC/observer。

## 相同业务与隔离闸门

先 YR，后 MC；各一个全新 client、新 prefix、C1、Blob.Put 4 MiB、同确定性输入、none 压缩、YR_PART_CHECKSUM=none，不请求可选 payload SHA。生成数据、factory、fixture 准备在窗外；只诊断一次操作，不做正式矩阵或 probe-off/on 扩展。构造/预热成本另存，不能宣称全流程已快。

YR 在 ready 暂停后，必须同时有 tracer 的 `probe-ready.json` 和 PG observer 的 `pg-ready.json` 才 GO；MC 独立窗口不混 PG。state/gate 均带 `targetPid/targetStartTicks`，每次核验 proc identity、exe/SDK SHA 和真实 loaded path；不得复用旧 PID/gate。operation_done 暂停，tracer SIGINT/wait/detach 后写 `probe-stopped.json`，YR 同时等待 native 的成熟 `pg-snapshot-done.json`，才 validate/cleanup。记录控制器 realtime/monotonic anchors；不把不同钟域直接相减。

## 原生边界与已验证 ABI

使用 `native-put-spans.bt.in`：每个进程只挂一个真实 C 函数的 entry/return，记录 tid/depth、单次 inclusive wall、裸 scalar size、独立 kernel count。BEGIN/END 不属于业务 span。

| 后端 | NATIVE_ELF / SYMBOL | SIZE_EXPR 的依据 |
| --- | --- | --- |
| YR | 当前 bench / `kas_yr_put` | `arg5` 即 R9。bridge.h 返回大型 kas_yr_status，hidden sret 占 RDI，handle=RSI，16B key=RDX/RCX，data=R8，size=R9；已核对实际 prologue 将 R9 保存并传入 Guard lambda |
| MC | fresh libmooncake_store.so / `mooncake_store_put` | `arg3` 即 RCX。实际 store_c.h:69 与 store_c.cpp:147 都是 int(store,key,value,size,config)，无 sret；实际 prologue 用 RCX 做 value==null 时 size>0 检查并保存到R12 |

ELF11/12 SHA `49562de551c4d3aeb23158ff95fe625cd3e37e2283d1ff6d51582bf315f285af`；fresh MC SHA `fc3c5542009af247ffccd50ca51f67f0c6168b93a4d15f73de1cdad42d89a015`；MC header SHA `126db84d70108ed10df51553325f221e8f97572eb8ead52130609c3e5c5d9b4c`。变更后重新核对，不猜源码参数序。只采 size，不采 key/data/config/sret 指针。

由观察到的 size 区分 4 MiB 与小 descriptor，不按调用顺序猜标签。源码预期 YR payload+descriptor、MC 4 MiB small Blob 一次 put，但不硬编码次数；重试/额外调用必须保留。MC 还可能做 remove/get_size，未挂这些边界不能算它们无耗时。

解析 entry/exit 配对，kernel counts 与事件一致、unmatched=0、结束 depth 空、stderr 无 lost/map 错误，清退和正确性/cleanup 成功才接收。inclusive span 有嵌套/重叠时不得直接相加，另算区间 union；失配/丢事件单列，不挑成功事件。

## PG WAL 差分由 native 独占采集

实际 PG16.15、fdatasync，fsync/synchronous_commit/full_page_writes 均 on。只开诊断 `track_wal_io_timing`，global reload 覆盖 WALwriter，新 client startup options 确保自身启用；仅在 observer SET 不会启用其他 backend。保持 durability，不 reset stats；结束后由 native 恢复 GUC 并留收据。

observer 用独立 postgres 数据库，不把自己的只读事务计到目标数据库；autocommit、stats_fetch_consistency=none/clear snapshot，记录 stats_reset。A 在准备后等待 idle 稳定；operation_done 后保存 B0，再约 1.2/2.2 秒及有界后续快照，直到 WAL vector 稳定。观察 session 不能 force 其他 backend 的 stats flush；未成熟、重置、背景写入/检点/自动维护均单列。

最小向量：`wal_records, wal_fpi, wal_bytes, wal_buffers_full, wal_write, wal_sync, wal_write_time, wal_sync_time, stats_reset`。真实同步次数列为 wal_sync。统计是 cluster-wide，时间为 ms；fdatasync 时看 write/sync 两项；其他 sync_method 可能把同步计入 write_time，零 sync_time 不等于无同步成本。参考 [PG16统计视图](https://www.postgresql.org/docs/16/monitoring-stats.html#MONITORING-PG-STAT-WAL-VIEW) 与 [运行时统计](https://www.postgresql.org/docs/16/runtime-config-statistics.html#GUC-TRACK-WAL-IO-TIMING)。

execute-duration 日志不保证包含 extended-protocol Sync 的提交 WAL 等待，不能代表完整 SQL RPC；xact_commit 还包含 SELECT 隐式事务，也不等于 durable commit 数。日志若启用须关闭参数值输出，不输出 DSN/payload，原始 PG/SDK 日志只留私有结果目录。

## 结果解释与停止条件

分别给出 API wall、C inclusive/union、WAL 成熟差分三个视角及观察开销边界；SQL execute/WAL/native 可能重叠，不堆叠为一个“耗时组成”饼图。API 扣掉 native 后仍包括连接池、网络、driver、分配/拷贝、摘要和调度，不能直接叫适配层。WAL差分也不能直接从 API 扣除。

若 wal_sync 数较多但 sync_time 远小于差距，就否定“fsync 吞掉主要差距”的假设；若 native payload span 已占大部，则下一步再拆 SDK allocation/copy/Publish。n1 只用于定位量级，既不宣布根因已证实，也不宣布相对 MC 不劣化；根因和优化需后续复核。业务失败、探针失败、统计污染和校验失败均保留，停止后不遗留 tracer/GUC/对象。

## 该历史诊断的实际结果与限制

YR02 与 MC 各一次独立 C1 / 4 MiB Put，输入相同；逐字节读回、client 退出、cleanup 与源码/后端身份检查通过。YR API 为 37.072062 ms，两个原生 put span（4 MiB payload 与 170 B descriptor）的 union 为 8.589879 ms；MC API 为 16.558467 ms，单个 4 MiB native put 为 9.511394 ms。这是带探针的 n=1 诊断，不是正式胜负或回归幅度。API 减去已观察 native 的差值仍不能直接归给适配层或 PG。

原始 YR 首轮因 gate 的 startTicks 字符串 / 整数规范不一致，在业务 Put 发出前失败；0 native 调用和原收据保留，另建 YR02，未覆盖原失败。YR02 / MC 的 kernel 计数与 entry/exit 完全一致，unmatched=0、无 lost/map 错误；tracer 均 SIGINT / wait exit0 并已清退。

PG WAL 差分标为 **COUNTER_COMPLETENESS_UNPROVEN**：2.2 秒窗口内统计表仅增加 50 B / 1 record、1 sync / 2.273 ms，但 insert/flush LSN 实际增加 47,024 B，明显未完整发布。PG16.15 的 producer idle flush 可能等待 10 秒；observer clear_snapshot 不能 force 目标 backend 发布。不能把 2.273 ms 当作完整目标 WAL 成本，也不能据此排除 durable commit 等待；结束后的 cleanup 增量不能回填这次 Put。参见 [PG16.15 pgstat.c](https://github.com/postgres/postgres/blob/REL_16_15/src/backend/utils/activity/pgstat.c)。

业务和 observer 均正常退出，私有 PG 的 track_wal_io_timing 已恢复原 off，fsync / full_page_writes / synchronous_commit 全程 on。没有继续跑新样本；原始失败、raw spans 和私有安全收据均保留在仓库外。

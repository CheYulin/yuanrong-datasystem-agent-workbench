# 第 14 轮：只证明本次范围读的数据源

版本边界：本节是迁移前等价核心的历史诊断；不复用本节现场地址或旧 ELF 作为当前证明。当前 KAS a7 已另行完成同协议单次 4MiB 证明，见[当前脱敏收据](../evidence/kas-owned-shm-pointer-a7e152f.sanitized.json)。

状态：第 14 轮已实际 attach、正常 SIGINT/wait 清退并完成源区间闭环。lab 唯一管理 client/业务闸门，module agent 唯一管理获 root 授权的 tracer，native agent 独占后端。第 12 轮功能 smoke、13 共同 memfd 映射不替代本轮 source pointer；原 13 的 `FAIL_OR_UNPROVEN` 保留。

## 已核对的前提

指定验证节点已有 bpftrace 0.24.2、perf 5.14、bpftool 7.4；内核 5.14 的 BPF/UPROBE_EVENTS/BTF 开启，tracefs 可读，当前 UID=0。这些是初始只读核对；第 14 轮随后实际 attach/退出成功，才确认本次权限可用。**`bpftrace --dry-run` 会实际 attach，不能用于本阶段的“只读检查”。**

bench11/12 SHA-256 为 `49562de551c4d3aeb23158ff95fe625cd3e37e2283d1ff6d51582bf315f285af`，是非 PIE EXEC，保留 `kas_yr_read_buffer_at` 等 13 个 C 符号。实际反汇编确认：

1. read_at 的 VisitBuffer lambda 真正调用 `kas_yr_get_buffer`，未内联消失。
2. 受 `Buffer::CopyDataWithRLatch` 保护的消费 lambda 在 `0x1ae8863` 调用 `_ZN10datasystem6Buffer13ImmutableDataEv@plt`，将 RAX 保存后传给 read_at callback。
3. SDK 导出该 getter，实际 tail-jump 到 MutableData；它返回裸指针，native C 栈的 uretprobe 可观察 RAX。
4. read_at callback 真正调用 memcpy，对应 `memcpy(dst, data + offset, length)`。本轮固定 raw、offset=0、length=4 MiB，使 getter 结果就是该复制源的起点。

read_at 返回大 `kas_yr_status`，实测有隐藏 sret：RDI=sret、RSI=handle、RDX/RCX=16B key、R8=dst、R9=length，offset/expected 在栈。模板**不读这些参数**；只在 read_at 的 TID/depth 作用域内读取 native getter 的 retval，不读字符串、key、payload 或 Go 栈。若 ELF/SHA/调用链变更，重新核对，不复用这些地址判断。

## lab 控制的最小步骤

- 只启动一个全新 bench worker，case=`range_4m`、raw、offset=0、C1；准备对象、factory、完整输入校验都在探针前。等待 controller 的 `WAITING_FOR_PROBE_READY`。
- 从私有 `state.json` 读取 `sdk.pid/startTicks`；再次核对 `/proc/PID/stat`、exe SHA/dev/inode、已加载 DS 的 SHA/dev/inode。把 `@@PID@@/@@BENCH_ELF@@/@@DS_SO@@` 渲染到仓库外 `.bt`；PID 必须为正整数，两个路径必须是已核对的绝对 ELF 路径，不接受换行/冒号/空格。禁止把环境变量、DSN 或原始 SDK/PG 日志写入本目录。
- root 确认 tracer 唯一 owner 后，**仅由该 owner** 执行 `bpftrace -p "$PID" "$EXTERNAL_BT"`，另存 stdout/stderr。收到本次 `probe_ready` 且 tracer 存活、无 attach 错误后，写 `probe-ready.json`，顶层必须含真实 `targetPid/targetStartTicks`，再放行一次读。
- 收到 `operation_done`，controller 停在 `WAITING_FOR_PROBE_STOP`。先对照前后 maps/worker FD stat 和探针事件，仅向已核对 startTicks 的 tracer PID 发送 SIGINT，再 wait/reap 确认退出与 detach；不 kill 业务进程，不使用全局 pkill。保存退出状态和末尾事件，写同一身份的 `probe-stopped.json`。随后才 validate/cleanup。不要让校验读回或正式性能采样混进探针窗口。
- 模板只输出少量 JSON 事件、独立 kernel 计数 summary 与结束时的 depth map；要求同一 TID 的一个 entry/exit、depth=1、一个非零 source_pointer、getters=1，无 unmatched return，结束 depth map 为空。summary 的 entries/exits/getters 须与逐事件数量完全一致；stderr 的 lost/dropped/map allocation/attach 错误必须单列，summary 缺失或非空 depth 均不通过。任一不满足就保留 UNPROVEN，不能从多个候选地址中挑一个符合预期的。

## 成功条件与解释

用裸地址 `src` 查 SDK 的 `r...s` shared mapping，要求 `[src, src+4194304)` 完整覆盖；按 `map.file_offset + (src-map.start)` 计算实际 backing-file 区间。该 dev/inode 和同一文件区间须同时在 worker shared map 覆盖，并与 worker FD 的 `fstat` 一致；SDK/worker PID startTicks、ELF 与 DS identity 前后保持一致。实际 API 读必须成功，停探针后的逐字节校验也必须通过。

共同 memfd 可以在 ready 前预映射，读窗口新增 mmap=0 不构成失败，也不单独构成通过。只有上述 payload 源区间闭环后，才能说明本次 SDK 读取实际消费了 worker 的共享 backing；仍存在 C memcpy 到调用方 buffer，不能称全链零拷贝。裸地址、maps、FD 与完整原始收据只留私有外部目录，公开页面仅给脱敏结论。

若 getter 无法 attach/事件缺失，先报告原因；备选才是限定同一 read_at C 栈的 libc memcpy，核对该实际 ELF/IFUNC 实现后只采 4 MiB 的 dst/src/length，不猜 wrapper 参数。

## 本轮实际结果

一次新进程首读，raw/off0/4 MiB，entry/getter/exit 各 1，kernel summary 同为 1/1/1、unmatched=0，无 lost/map 错误、无未清退 depth；tracer exit0 并已消失。唯一源区间完整落在 SDK/worker 前后相同 dev/inode/file-offset 的 shared memfd 与 worker FD/stat 中，4 MiB 逐字节校验通过，业务进程 rc0、cleanup 与源/worker 身份稳定。

初次后处理误从 STOP state 取 ready-only `readBytes`，在成功 detach 后报 KeyError；原收据保留，使用既有 `byteCorrectnessSample.logical_bytes` 离线恢复，未重跑或覆盖失败历史。私有证据名为 `module14-pointer-analysis.json` 与独立 `lab-pointer-coverage.json`；裸地址、maps、FD 和日志不进本仓。此结论只覆盖本次 payload 源共享 backing，不是 VM/性能或全链零拷贝通过。

## 随后的时延诊断（本轮不做）

YR 可在 GetBuffer、read_at/visit_buffer、CopyDataWithRLatch 分段；MC fresh lib 经 nm 确认的热候选是 `mooncake_store_put/get_into`（另有 put_from、batch_*，按真实绑定选）。C/C++ span 是包含嵌套调用的墙时，不能叠加；outer−Get 也只叫“含 latch/消费/检查/释放的剩余段”，不能直接叫 memcpy 时间。Go/PGX 禁止 uretprobe。PG 只用独占诊断实例的 statement-duration 或现有 trace；关闭参数值记录，按 app/connection 与单请求窗口关联，API 扣除后的残余仍含连接池、网络、调度、driver 和适配层，不能猜成某一方。

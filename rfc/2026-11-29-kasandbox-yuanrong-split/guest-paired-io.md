# Guest 同制品读写对照

使用 KASandbox [#300](https://gitcode.com/openeuler/KASandbox/pull/300) 核心 `a7e152f`、薄适配 `e9ae55e8` 加 18 路径、验证器 `15d709d`、E2B SDK 2.50.0、定制 Firecracker 1.12.1 和内核 6.1.158。天梯宿主运行一套 API、client-proxy 和 Orchestrator，一次连接一个后端。元戎后端为 1 Coordinator、1 worker、1 独立 PostgreSQL 目录，Mooncake 为 1 Master（含 HTTP）和 1 个 pool。两侧额定载荷容量各 12 GiB，后端预算各为 8 CPU 和 24 GiB。

## 输入与正确性

用 OCI 镜像 digest `sha256:afc0b52b8ae0ffbb50c8542b51a7796f6cb8f3e1453d0d02912d65a55bda13f6` 生成一次 Local 模板及快照。原始清单共 24 个对象、1,817,165,233 字节，清单 SHA-256 为 `ee1a4c0756de49d55f8059b14fd2d251907375b45e34435fce285ddba5220764`。两侧独立写入并全量读回，按清单验证长度和 SHA-256。Guest 文件为固定的 4 MiB 测试输入，读取校验及资源清理由计时外执行。

两边关闭压缩。元戎开启本地共享内存、禁止跨节点、关闭二级缓存和可选载荷校验，PG 池上限 16，保留同步提交、fsync 和 full page writes。Mooncake 分片缓存为 0、GET 并发上限 8、TCP 传输。模板和快照对象在计时前已驻留在两侧存储。新前端表示前端进程和应用缓存目录为空，复用前端用同一个 Orchestrator 和缓存再起一台新 VM。

## 计时与分段

- 恢复至完整读回为 SDK Create、连接及登记、完整文件读回三段的连续计时。SHA-256 核对发生在上报读回时间之后。
- 每次以同一模板起源 VM，在 Guest 写入同一文件并执行 sync 后开始计同步 Snapshot。从调用到返回包括 VMM 快照、恢复和同步上传等流程。完成后由另一台新 VM 恢复并完整读回文件，再删除本轮生成的快照。
- 同制品对照验证恢复路径，两个后端各自产生的新快照具有相同的 Guest 文件内容。快照内部还包括机器状态及文件系统制品，其物理字节量可不同。
- 比较按相邻两次组成一对，奇数对元戎先跑，偶数对 Mooncake 先跑。每个后端、每对都重新启动前端并校验缓存为空。预定 20 对，统一保留成功及失败记录。p50 取中位数，p95 取 nearest rank，配对中位数比值按运行顺序分层重采样。

## 单次烟测的快照长延迟

上轮客户端 Snapshot 返回耗时为元戎 1,124.358 ms、Mooncake 5,397.698 ms。相应 Orchestrator Checkpoint RPC 为 1,095.763 / 4,638.743 ms，Firecracker 日志中的 `create full snapshot` 动作为 65.787 / 3,613.474 ms。VMM 阶段的差值为 3,547.687 ms，约占客户端差值的 83%。VMM 内部等待与底层取页各占多少仍需单独取证。后续配对任务的第一对 VMM 阶段为 83.534 / 77.874 ms，烟测的秒级差值未在该对出现。

天梯保留两份原始 Orchestrator 日志 SHA-256，分别为元戎 `8e6e027079e4c7d8dfb5f73cc85e28fa6ab0152de077bf59c8bf25180bdf8a1e`、Mooncake `2eba26298496651967c138afa86fc4085233c7eff350ff7bf6e8285a5f9e2f63`。采样关联使用每个测试进程独有的前端日志，通过 owned sandbox ID 核对 Create 和 Checkpoint RPC，再提取对应的 VMM 和 envd 记录。应用内部阶段可重叠。

[公开对照与分段图](https://yche.me/ops/kasandbox-pr258-split-20261129.html#current-guest-paired-io)

## Kubernetes 配置门

#300 整合提交 `08c0494` 的 16 项 Helm 断言已通过。从有效元戎配置的渲染输出选取 Orchestrator 和 template-manager 两份 DaemonSet，将 namespace 设为现有部署验证命名空间，使用天梯的 Kubernetes v1.35.10 调用 `kubectl create --dry-run=server --validate=strict`。API Server 接受两份 DaemonSet，验证命名空间中的 DaemonSet 列表仍为空。该结果覆盖 API 校验，实际 Pod 启动与节点 IPC 权限需要另测。

渲染 SHA-256 为 `82a4601f2e2b96f0c16f7201d5027eb37be704b2790928b3dc0c2d74279766b6`，送审 YAML SHA-256 为 `bcf0cfa08eea188ae8d625c2f8e74d1a18a82b58c18e0a9d732ae4ee37a25b87`。

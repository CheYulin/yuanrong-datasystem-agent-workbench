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

## 20 对 Guest 实测

两侧都用清单内的同一批 24 个对象。共完成 80 次同制品恢复、40 次新快照同步写入，每次在同一前端另起 VM 读回，全部核对 4 MiB 文件长度及 SHA-256。两侧临时后端退出，原配置恢复，VM 和 NBD 空闲。

| 场景 | 元戎 p50 / p95 · ms | Mooncake p50 / p95 · ms | 元戎较快次数 |
| --- | ---: | ---: | ---: |
| 新前端恢复并完整读回 | 1,437.97 / 1,526.78 | 1,514.24 / 2,721.85 | 13/20 |
| 复用前端、另起 VM 并完整读回 | 1,048.96 / 1,099.12 | 1,039.67 / 1,120.59 | 9/20 |
| 同步 Snapshot 返回 | 1,412.33 / 10,382.43 | 1,191.64 / 1,884.73 | 8/20 |

三个场景的配对中位数比值 95% 区间均跨 1。同步快照的元戎 p95 为 Mooncake 的 5.5 倍，长尾集中在第 10 和第 12 对。元戎 Checkpoint RPC 分别耗时 11,845.52 和 10,027.66 ms。相对同期 Mooncake，进入恢复阶段前多耗时 6,426 和 8,389 ms。第 10 对还在 envd 就绪后多等 4,136 ms。该窗口覆盖同步上传和返回前控制面。两次窗口的相邻前端就绪记录均无新增 CPU 配额节流或 OOM。VMM 制品处理、适配层和宿主调度还要靠专项取证拆分。

天梯运行目录为 `/home/worktrees/kyrmeta29/gpair6`。通过现场固定输入身份和后端退出校验后，可在该目录复算。

```sh
python3 summarize.py summary.json canonical-inventory.json backend-exit.json
python3 log_phases.py . /home/worktrees/kas-owned-yr-guest-20261129/run-01/runtime/data
```

样本收据 SHA-256 为 `dfa1d4ce6b9d93e7f7f28baac14ee3bc2b310caf409a23bdbe1627982b14d7a7`，分布为 `246b12cc0854197fdc5bbcd41d22031c8929a17b0f0ad557ea75e37180cffc87`，日志分段为 `8cad4472f9e80484a52a19b1abea0461ae35ffcc5e7ad09911c73f612d4b5e20`。[二十对图表与逐阶段统计](https://yche.me/ops/kasandbox-pr258-split-20261129.html#current-guest-formal)

## 独立同步上传诊断

另起一组单实例部署，用添加阶段观测的 Orchestrator 跑 2 对。共 4 次新快照成功发布且独立恢复读回。按原 VM 和 Checkpoint 时间窗匹配每个同步上传及六个制品跨度。

| 阶段 | 第 1 对 · 元戎 / Mooncake ms | 第 2 对 · 元戎 / Mooncake ms |
| --- | ---: | ---: |
| envd 就绪至开始同步上传 | 2,242.48 / 17.12 | 14.37 / 13.49 |
| 同步上传 | 398.65 / 67.47 | 74.17 / 75.51 |

第一对元戎 Checkpoint handler 为 3,691.01 ms。上传前开销占该对差距的大部分。第二对两侧上传耗时接近。独立插桩在 `/home/worktrees/kyrmeta29/gpair7`，分段输出 SHA-256 为 `46046a81c181d6a0cb7fdf9c92c5c9de074351e5321a45e50a9588e50703c142`。正式对照中的两次 10 秒级长尾未在本诊断出现。

## Kubernetes 配置门

#300 整合提交 `08c0494` 的 16 项 Helm 断言已通过。从有效元戎配置的渲染输出选取 Orchestrator 和 template-manager 两份 DaemonSet，将 namespace 设为现有部署验证命名空间，使用天梯的 Kubernetes v1.35.10 调用 `kubectl create --dry-run=server --validate=strict`。API Server 接受两份 DaemonSet，验证命名空间中的 DaemonSet 列表仍为空。该结果覆盖 API 校验。节点解除磁盘压力后，`kube18` 和 `kube23` 两个单 Pod 实验均创建并启动了容器，但在读回之前以 139 退出，两次均已核对 Pod 清理且临时后端退出。随后 `kube29` 用包含依赖的本地镜像通过加载阶段。改用临时 Secret 注入目录 DSN 后，`kube31` 的借用回调交付完整且逐字节一致的 4 MiB，宿主检查未在该指针处找到与 worker 对应的 memfd。随后 `kube32` 将 SDK 日志与回调地址对齐。Pod 内可见同路径的 Unix socket，连接 errno 13，SDK 日志记录回退 TCP 并以 `shm enable: 0` 注册。回调地址落在匿名私有映射。SELinux 记录的两个进程类型分别为 `container_t` 和 `unconfined_t`。同节点和成功读回都无法替代实际 memfd 映射核对。两轮 Pod、Secret 和临时后端均已清理。

渲染 SHA-256 为 `82a4601f2e2b96f0c16f7201d5027eb37be704b2790928b3dc0c2d74279766b6`，送审 YAML SHA-256 为 `bcf0cfa08eea188ae8d625c2f8e74d1a18a82b58c18e0a9d732ae4ee37a25b87`。

## 六对快照的上传前控制流程

天梯 `/home/worktrees/kyrmeta29/gpair8` 固定当前核心 `a7e152f`、薄适配 `e9ae55e8` 与专项诊断覆盖层。使用同一 24 对象清单，完成 12 次新快照及 24 次同制品恢复。双方退出后恢复原配置。诊断报告每侧的中位数和最大值。

| 阶段 · ms | 元戎 p50 / max | Mooncake p50 / max |
| --- | ---: | ---: |
| SDK Snapshot | 1,178.83 / 1,969.05 | 1,435.76 / 1,858.98 |
| Firecracker Pause | 464.77 / 1,184.66 | 473.09 / 1,129.97 |
| rootfs CoW 导出 | 168.93 / 420.55 | 176.46 / 423.99 |
| envd 就绪至开始上传 | 13.55 / 17.63 | 12.40 / 374.97 |
| 本地元数据文件 fsync | 6.60 / 10.03 | 5.07 / 364.97 |
| 同步上传 | 68.53 / 76.93 | 69.52 / 75.57 |

Mooncake 的单次 374.97 ms 上传前等待中，364.97 ms 为前端本地元数据文件 fsync。当轮最慢的元戎请求中，暂停占 1,184.66 ms，rootfs CoW 导出占 420.55 ms，上传占 68.61 ms。此前 20 对中的 10 秒级元戎长尾本轮未复现。

`summary.json` SHA-256 为 `f5fd99035e69c9e6b466111bb0fa9d636341b750bbb57d14f48163281d23697d`，`control-phases.json` 为 `40f53529943f209655f70a1b3bcdda4dfca0dd0c29677b276192372c28bed6fc`，`upload-phases.json` 为 `2c33ff5b596ce089e1d78c97414f831d86254fd3000082e4a4e4bb57f6ec07da`。[公开控制流程分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#current-guest-control-phases)

## 独立前端读回验证器修正

天梯 `gcold14` 完成固定清单镜像校验，并在元戎新快照发布后停掉写入前端、启动空缓存前端。SDK 完成首次文件读取，验证器在 `first_file_read_validation` 记录 ValueError。E2B SDK 2.50.0 的 `Filesystem.read(..., format="bytes")` 返回 `bytearray`，当时验证器的类型条件只接受 `bytes`。该次不能作读回正确性的结论。元戎此次登记的两台 VM 和一个快照均已清理，后端进程退出，原前端配置恢复。

KASandbox 验证分支 `d7d5138` 接受两种二进制容器并保留内容逐字节比较。在天梯用实际安装的 SDK 响应转换路径验证原样数据通过、单字节变更和非二进制输入拒绝。运行目录 `/home/worktrees/kyrmeta29/guest16` 中的 `sdk-binary-check.log` SHA-256 为 `1622fe74a7bca621fc64d823eafe10b116b57ae3036165ed838c6546b072bffa`。先前失败记录 `/home/worktrees/kyrmeta29/gcold14/summary.json` 为 `b3448381443042a90a974891656eddb430366904090384ac3f8659fe6ad50692`。复跑仍使用真实 SDK 2.50.0，`bench snapshot-dirty --io-profile file-4m --io-reader-gates` 的 `--config` 使用 TOML。

### 空缓存新前端复跑通过

天梯目录 `/home/worktrees/kyrmeta29/guest16`。源验证器工作树固定 `d7d5138`。元戎和 Mooncake 各验证一次，后端分别为 1 worker 或 1 pool，当前 KAS 核心与 PR `08c0494` 的存储模块一致。固定清单 24 个对象全量镜像校验先通过。在各自写入前端同步发布新快照，停掉该前端，核对进程退出后启用空缓存的新进程。验证器核对快照 ID、运行 ID 等闸门字段和新前端收据，再从该快照创建新的 VM。首次及复用均逐字节核对固定输入 4,194,304 字节，预期 SHA-256 为 `784cfe93dc8098c9664955c35078a94b033645914072ad394e9683b6411d9e83`。

| 阶段 · 单次 ms | 元戎 | Mooncake |
| --- | ---: | ---: |
| SDK Snapshot | 1,183.982 | 1,252.425 |
| 新 VM 的 SDK Create | 380.941 | 356.619 |
| SDK 连接至新 VM 路由 | 5.515 | 4.943 |
| 首次完整文件读取 | 726.744 | 669.675 |
| SDK 恢复调用到首次完整读回 | 1,113.564 | 1,031.694 |
| 复用同一 VM 完整读取 | 235.228 | 208.597 |

两侧账本各核销两台 VM 和一个快照，未知身份为 0。整轮恢复原前端且核对空闲，临时后端退出。终止收据 `bench=0 cleanup=0`。汇总 SHA-256 为 `d4751365c4aabcef18b9e37e64e8339fc8ebf0db27f0e02bdf47b3f9e431713f`，元戎和 Mooncake 验证器结果分别为 `ac4acf151d04bfe9c3e8739d70a1b847c63a4ab459d72f120cd719c71da5ad55`、`38d8a076549ca36e33cf6f90a13ddeeaf3dedb74b1e68623920f3492bc9d8b7c`。这一对验证的是丢弃前端缓存后的读回。存储后端在切换期间持续运行。[公开步骤和阶段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#current-guest-fresh-frontend)

## 候选 e2d4e98 的 20 对 Guest 验证

天梯 `/home/worktrees/kyrmeta29/guest35` 使用同一 Orchestrator ELF，KAS 固定 `e2d4e98`，runtime 固定 `e9ae55e`，验证器固定 `d7d5138`。两侧分别为 1 worker 和 1 pool。交替顺序跑 20 对。24 个制品共 1,817,165,233 字节，均在两侧全量核对。80 次恢复和 40 次新快照同步写入后读回完整 4 MiB，通过正确性闸门。退出收据为 `bench=0 cleanup=0`，原前端已恢复且空闲。

| 场景 · p50 / p95 ms | 元戎 | Mooncake | 配对中位数比值及 95% 区间 |
| --- | ---: | ---: | ---: |
| 新前端恢复至完整读回 | 1,490.722 / 1,564.405 | 1,485.343 / 1,607.426 | 1.0131 [0.9788, 1.0419] |
| 复用前端另起 VM 恢复至完整读回 | 1,071.891 / 1,201.169 | 1,069.362 / 1,128.556 | 1.0004 [0.9816, 1.0149] |
| 快照同步发布 | 1,151.513 / 7,505.399 | 1,134.410 / 1,889.437 | 1.0039 [0.8735, 1.2395] |

第 5 和第 15 对快照总差距为 +7,161.806 和 +6,374.689 ms。VMM 快照生成到进入恢复建文件的差距为 +3,924 和 +4,484 ms，分别占两对差距的大部分。第 5 对在 envd 就绪到 RPC 返回还多 2,572 ms，第 15 对在该窗口少 26 ms。该窗口覆盖同步上传和控制流程。两次长尾都在统计内。新的专项诊断使用与六对控制流程相同的采集覆盖层。

`summary.json` SHA-256 为 `0ba264fe484dcc561ac403cd911153aafcc8bd1cee35fb14a505f60754765281`，`formal-summary.json` 为 `1613994e31bc746a8a22266fe6bbde1564bf9be052b0c3cf34bde95f4dc7d0f0`，`formal-log-phases.json` 为 `02034ebf6b4c78509ec88e291747641d090b3793079872c9ae293a5edeb2c507`，`checkpoint-tail-formal.json` 为 `dc2c21a05c4e4aca5ffc177c698dcfa84d8d27f8c90b15cbee922c38e24f33c6`。[端到端图表与分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-formal)

## Kubernetes 同 Pod 双容器共享内存

天梯 `kube40` 固定 PR `08c0494`。1 个 KAS 探针和 1 个 worker 在同一 Pod 中分别运行，容器 PID 和 mount 命名空间不同。以 `emptyDir` 共享 `/ipc/uds`，`hostPID=false`、`hostIPC=false`、`hostNetwork=true`。worker 共享区 512 MiB。临时宿主环境包含 1 个 Coordinator、1 个 PostgreSQL、1 个辅助 worker。探针指定 Pod 内 worker。

在完整 4,194,304 字节的借用回调内，分别从 Kubernetes 容器身份定位宿主 PID，验证客户端指针与 worker 映射的设备号、inode 和文件偏移一致，并核对 worker FD 覆盖该区间。放行回调后逐字节校验通过。Pod、临时 Secret、宿主后端和 PostgreSQL 均已清理。宿主 worker 的既有 UDS 权限问题仍留档。

镜像 tag 为 `localhost/kasandbox/shm-probe:20261130-k40`，CRI image ID 为 `sha256:7ad57ecab0f8701479cf1cd2ce58de4edccfcda102cded13af046d6e1bb64357`。镜像启动前在其根文件系统执行 loader `--list`，确认补充的 `libbsd.so.0` 与 `libmd.so.0` 可解析。`pod-proof.json` SHA-256 为 `63eb853868efc3878dc1f6f6bd37a0f2b63a30d281d23061228f7c5e6555d293`，`backend-exit.json` 为 `fa82b614f106d08794168ecec0c0225c97ffa9a9106676221049b16d0618908a`。[部署视图和取证范围](https://yche.me/ops/kasandbox-pr258-split-20261129.html#kube-pod-shm-proof)

`k211n1` 在磁盘压力解除后复验候选 `539af5f`。在已验收的容器镜像中替换由此提交构建的 `readback`，SDK 动态库与候选 Guest 使用的版本 SHA-256 相同。Kubernetes 回读两个容器实际 image ID 均为 `sha256:cd72750be54be2928d2a0024ffebba4758fd2ffe18a39ddf4d9e993311c83c43`。4 MiB 写后读回正确，借用地址和 worker 共享同一 memfd 文件区间。Pod、临时 Secret 和后端已清理。天梯 `/home/worktrees/kas-pod-current539.SoBGUJ` 的 `pod-results.sha256` 校验通过，`pod-proof.json` SHA-256 为 `a1960f7cc187617d8e16ef9d8f3bafb7c20040cf036bf2922dcc28e49eca64d3`。

站点提交 `5dc0dd1ae73da3a9d9de83b198eee633d1d7f483` 同步该取证、四窗范围读批量对照和带探针的写入分段。部署文件 SHA-256 为 `c8053c0c35ce960d0da19b0178417dfc031f69ed8e67a97ea853d324000b1de2`。线上验证了 ECharts 的首波 p95 与吞吐切换。[Pod 复验](https://yche.me/ops/kasandbox-pr258-split-20261129.html#kube-pod-shm-proof-539) [范围读](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-range-read-batch) [写入分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-c1-put-wal-539)

旧测试 Deployment 的唯一缺失 hostPath `sdk` 已从旧构建路径修正到已验证的保留 SDK。修复及回滚补丁保存在天梯 `/home/worktrees/kas-k8s-sdk-repair.KosBP3`，服务端 dry-run 只变更该路径。旧 Deployment 仍需其原先固定的 CentOS 镜像。节点本地无此镜像，Quay 对该摘要返回 `MANIFEST_UNKNOWN`。`k211n1` 使用独立 Pod 和本地固定镜像完成。

## 候选 Guest 的本地元数据落盘

天梯 `guest38` 固定 `e2d4e98`，复用早期三处已验证的追踪覆盖层。6 对交替完成，24 次恢复与 12 次新快照读回全通过，原前端已恢复。第 1 对元戎 Snapshot 耗时 8,920.119 ms。Orchestrator 从 envd 就绪至同步上传前耗时 7,755.714 ms，实际本地元数据文件 fsync 为 7,735.584 ms，目录 fsync 为 16.750 ms。该次同步上传为 54.186 ms。6 对的同步上传中位数为元戎 54.697 ms、Mooncake 60.807 ms。第 3 对 Mooncake 的 4,390.945 ms 慢样本主要出现在进入恢复前，快照准备为 3,257.863 ms。这轮单独提供了上传前本地落盘造成长尾的证据。正式 20 对的第 5 和第 15 对仍需在相同时序中复现细分阶段。

`upload-phases.json` SHA-256 为 `7797672c4c4aa9afb301d7de8d611607ce56261d0404424921064b67b4eebf81`，`control-phases.json` 为 `ea0ef2b4e3d11c9e33d126dfabc5959abf41fba7d796d781a09c12f56d22ae8c`，`summary.json` 为 `f23296cd44f831562ba1835e5e237ec8f4208e4f1dc6e8f92b522581484b2d4a`。[快照长尾取证](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-local-fsync)

## 隔离模板缓存介质的 12 对 Guest 对照

天梯目录为 /home/worktrees/kyrmeta29/guest45-template-medium。Orchestrator 固定 runtime e9ae55e、候选 KAS 2538b30，沿用三处分段覆盖层。两侧读取同一套 24 个制品，元戎 1 worker、1 Coordinator、1 PostgreSQL，Mooncake 1 pool、1 Master，数据容量各 12 GiB。XFS、tmpfs、tmpfs、XFS 循环三次，每种介质各 6 对，两种先后顺序各 3 对。仅替换 TEMPLATE_CACHE_DIR，tmpfs 使用前端私有挂载命名空间和 32 MiB 上限。两侧的后端及 WAL 介质保持原样。

12 对的 48 次恢复和 24 次新快照完整读回通过，验证了 24 个前端实际的缓存介质并核对收据 SHA-256。原前端配置已恢复且前端空闲。临时两侧控制进程、4 个数据角色及 PostgreSQL 均退出。原始收据记录 bench=0 cleanup=0。

| 场景 · p50 / 最大值 ms | XFS 元戎 | XFS Mooncake | tmpfs 元戎 | tmpfs Mooncake |
| --- | ---: | ---: | ---: | ---: |
| 新前端恢复至完整读回 | 1454.59 / 1797.88 | 1475.77 / 3226.39 | 1522.09 / 1718.01 | 1462.52 / 1531.65 |
| 复用前端，新 VM 恢复至完整读回 | 1078.23 / 1146.52 | 1093.69 / 1129.05 | 1110.28 / 1145.86 | 1098.47 / 1152.52 |
| 快照同步发布 | 1122.67 / 3178.62 | 1483.19 / 7620.81 | 1090.76 / 4133.96 | 1165.44 / 1494.52 |
| 本地元数据文件 fsync | 8.332 / 1530.553 | 8.894 / 106.557 | 0.003 / 0.003 | 0.003 / 0.003 |
| 同步上传 | 58.161 / 207.734 | 66.713 / 72.697 | 58.004 / 525.655 | 62.260 / 118.167 |

元戎在 XFS 上第 1 对的最慢快照包含 1530.553 ms 文件 fsync 和 375.236 ms 目录 fsync。tmpfs 上第 11 对的最慢快照包含 2410.570 ms Firecracker 暂停和 525.655 ms 同步上传，其中 rootfs 数据体跨度 525.481 ms。后端与适配层的同步上传阶段可以并发传各制品，且与本地模板 metadata 的同步是不同操作。第 5 对 Mooncake 的最慢快照在 XFS 上，Firecracker 暂停 6553.127 ms。两种介质均只有 6 对，整体尾延迟仍未达到可比性验收。

在验证目录执行 python3 compare-medium.py 可重算分组。medium-results.json SHA-256 为 be12ee17adcdbac93d4b742d33f7c3493312920902fb6186260aaa08f3b36e7b，control-phases.json 为 b115ecc5e5b7ab5bc7eb792926d22f66497a822648ad4ec2662a6ef1e40db27c，summary.json 为 f583003ab75568c0a09c2060d007e774a42bbedaf1558528f1d426c985937d8d。[分组图表和关键配置](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-template-medium)

## 组合候选与同制品验证的磁盘回收

天梯 `/home/worktrees/kyrmeta29/guest61-combined` 链接 `c82f920`，两侧各 1 个存储实例，使用相同 XFS 本地模板缓存方式、同一 Orchestrator ELF 和同一套 24 个制品。两侧镜像逐对象读回均通过。前 3 对共 12 次恢复与 6 次新快照完整读回正确。第 4 对前因为 `/home` 可用空间低于 35 GiB 保护线而结束，退出状态为 `bench=1 cleanup=0`。原配置保留且前端恢复空闲。整轮未进入正式性能推断。

6 个实验前端停止后分别保留约 0.67 GiB 的可重建前端缓存。根据相同 run scope 的 launch、last-ready 与退出收据核对 cache 路径及 inode，并确认进程退出和没有 cache 子挂载后，只回收这 6 个实验 cache。配置、快照校验和分段日志保留，恢复出 4.05 GiB。收据位于该验证目录的 `cache-reclaim.json`。

`/home/worktrees/kyrmeta29/guest63-combined` 用同一二进制重新从第 1 对开始，计划 20 对。下一前端开始前回收上一个已退出的实验 cache，原前端和持久制品继续使用各自路径。完整结果要求 80 次恢复、40 次新快照写入及读回、40 份前端 cache 回收收据和原前端恢复。缓存删除发生在计时窗口外。

## 组合候选 c82f920 的 20 对 Guest 验证

天梯 `/home/worktrees/kyrmeta29/guest63-combined` 使用同一 Orchestrator ELF `ff06cce38bc58c8365d666d660ca70c3fdff541c37144273366af99e7108abf6`、KAS `c82f920`、验证器 `d7d5138` 和固定的 XFS 本地模板缓存。元戎 1 worker、1 Coordinator 和 1 PostgreSQL，Mooncake 1 pool 和 1 Master。两边各 12 GiB，24 个制品共 1,817,165,233 字节。20 对中 80 次恢复、40 次新快照完整读回均通过 4 MiB 字节校验。40 个已退出实验前端的 cache 在计时窗口外逐个回收，无错误。原配置保留且原前端恢复空闲，临时后端及 PostgreSQL 均退出。退出收据为 `bench=0 cleanup=0`、`reduce=0`。

| 场景 · p50 / p95 ms | 元戎 | Mooncake | 元戎耗时 / Mooncake 配对比值中位数及 95% 区间 |
| --- | ---: | ---: | ---: |
| 新前端恢复至完整读回 | 1,421.51 / 1,705.60 | 1,444.69 / 1,557.20 | 0.997 [0.967, 1.010] |
| 复用前端，新 VM 恢复至完整读回 | 1,070.97 / 1,148.74 | 1,088.96 / 1,132.32 | 0.992 [0.971, 1.016] |
| 同步快照发布 | 1,042.07 / 1,338.22 | 1,033.78 / 1,306.36 | 0.980 [0.968, 1.025] |
| 快照同步上传段 | 51.12 / 55.20 | 62.91 / 71.19 | — |

元戎快照总差值最大的第 1 对为 1,369.326 / 1,025.650 ms。Firecracker 暂停 701.199 / 357.409 ms，其内 rootfs 导出 351.392 / 110.353 ms。同步上传为 48.925 / 62.913 ms。元戎快照 p95 对应第 18 对，该次元戎 / Mooncake 的快照为 1,338.216 / 1,106.241 ms。上传前本地模板 metadata 文件 fsync 为 104.203 / 8.316 ms，同步上传为 162.363 / 57.184 ms。该次上传中 rootfs 数据体为 161.583 / 30.099 ms，内存数据体为 144.663 / 57.011 ms。制品上传并行，跨度不能相加。同步上传覆盖适配层与后端调用，以及这一窗口内的等待。

`aggregate.json` SHA-256 为 `f086c10189b275fd5d5a76eda63918ce0ead48a529f7ce80e429d96ac8a59bf4`，`report-phases.json` 为 `448a4347d682092845e09b2bd953c825b3cd2741e41892af8820bfb2687f95da`，`backend-exit.json` 为 `6c5b700fb40c4a35c5962c46fed66595618eaba781b83be64ea072f8d9e5d19c`。在原目录运行 `python3 -B publish-data.py` 可核对正式收据、同提交四实例缓存矩阵、逐阶段样本覆盖及配对图表输入。[端到端与分段图表](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-c82-formal)

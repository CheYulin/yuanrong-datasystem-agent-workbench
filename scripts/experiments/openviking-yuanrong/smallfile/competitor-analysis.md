# 小文件字节缓存：竞品选择、OV 边界与公平测量

研究日期：2026-11-07（Asia/Shanghai）。本文件是来源分析和实验建议；本 agent 没有启动服务或运行性能负载。官方性能数字不作为本机实测结果。版本、归档摘要和逐条来源见 `sources.json`。

## 1. 实跑对手与“领先”的含义

建议以 **Dragonfly v2.1** 作为多核执行架构的主对手，同时实跑 **Redis 8.10.3** 和 **Valkey 9.1.3**。三者可复用同一个 C++ hiredis 原始 RESP GET/SET 驱动，降低客户端和编码差异；它们分别代表多核分片内存服务、当前 Redis 生态基线，以及持续优化 I/O 和内存布局的开放分支。“领先”在此是候选技术路线，胜负必须由本次数据决定。

| 对象 | 固定版本与 commit | 在本题的角色 | 能力边界 |
|---|---|---|---|
| Dragonfly | v2.1 · `1bfc6b18e0e48a9a98c730c25c6c8e788eaf2d85` | 首选多核原始字节 KV 对手 | RESP 兼容不等于完整 Redis 行为兼容；GET/SET 通过也不能替代 OV 的 Lua/Hash/ZSET 合约验收 |
| Redis | 8.10.3 · `1a2574ce1551d3de6e0b4a56756c0fdbc6659e4f` | 用户要求的直接基线 | 使用当前 I/O 模型，不把 Redis 6/7 的配置经验直接套到 8.x |
| Valkey | 9.1.3 · `29173b67508b2de4c0f0ed551f3b47cf19fc3ca8` | 小对象内存布局与 I/O 改进的第三条路线 | 官方短字符串布局收益不能直接折算成 4KiB 文件的收益 |
| Mooncake Store | v0.3.14 · `e1ea5d31bb5e46ff2df9f90e7c2fbaf52fcdee8c` | 后续跨机对象/推理 KV 扩展对照 | 官方将其定位为 LLM 分布式 KV cache；对象生命周期和传输 API 与可变小文件/RESP 不同，本轮不以 Transfer Engine 吞吐替代 Store GET/PUT |
| JuiceFS | v1.4.2 · `46af7afa9f819b8c9ddafd475fb828d22fe9dd17` | 正式文件底座及文件系统层对照 | FUSE、元数据、对象存储、页缓存/块缓存共同参与；不能把其 open/read/close 与纯 GET 的差距归为 KV 引擎差距 |

版本依据：[Dragonfly release](https://github.com/dragonflydb/dragonfly/releases/tag/v2.1)、[Redis release](https://github.com/redis/redis/releases/tag/8.10.3)、[Valkey release](https://github.com/valkey-io/valkey/releases/tag/9.1.3)、[Mooncake release](https://github.com/kvcache-ai/Mooncake/releases/tag/v0.3.14)、[JuiceFS release](https://github.com/juicedata/juicefs/releases/tag/v1.4.2)。

Dragonfly 官方描述的是多线程 shared-nothing 架构；Valkey 9.1 官方说明了 I/O 模型和字符串布局改进；Redis 8 官方说明了新的 I/O 线程实现。这些解释了为什么值得测，不能证明谁在本机更快。尤其 Valkey 的短字符串优化取决于 key、expiry、value 的合计布局，不能宣称所有文件节省相同比例内存。[Dragonfly 架构](https://www.dragonflydb.io/docs)、[Valkey 9.1](https://valkey.io/blog/valkey-9-1-delivers-improvements-in-security-performance-and-more/)、[Valkey 内存布局](https://valkey.io/blog/9.1-memory-efficiency/)、[Redis 8 I/O](https://redis.io/blog/redis-8-ga/)。

商业来源也应固定版本：Dragonfly 从 v2.1 改为 DSAL，不能沿用之前的 BUSL 名称；其许可文本区分非生产使用和聚合生产 vCPU 条件。Valkey 的固定源码 COPYING 标明 BSD-3-Clause；Redis 8 的官方说明提供多种许可选择。这里只记录来源，不推导商业再分发权利，也不在实验包中镜像竞品二进制。[Dragonfly v2.1 LICENSE](https://github.com/dragonflydb/dragonfly/blob/1bfc6b18e0e48a9a98c730c25c6c8e788eaf2d85/LICENSE.md)、[Valkey COPYING](https://github.com/valkey-io/valkey/blob/29173b67508b2de4c0f0ed551f3b47cf19fc3ca8/COPYING)、[Redis 8 发布说明](https://redis.io/docs/latest/operate/oss_and_stack/stack-with-enterprise/release-notes/redisce/redisos-8.0-release-notes/)。

## 2. 下载、固定与启动配置

| 产物 | 固定下载 URL | SHA256 / 证据 |
|---|---|---|
| Dragonfly x86_64 官方二进制 tar | `https://github.com/dragonflydb/dragonfly/releases/download/v2.1/dragonfly-x86_64.tar.gz` | `99c4abdfb0f08de9b228e6bea943ba549e7432ac58386279d6ae08b845f31ae5`；GitHub 官方 release asset digest，18,038,213 B |
| Redis 固定 commit 源码 | `https://codeload.github.com/redis/redis/tar.gz/1a2574ce1551d3de6e0b4a56756c0fdbc6659e4f` | `cf308dd2f387daa8e0a5dae3c53421dbc8b975d75c3a3a58bfa835643e5f3b6f`；本次下载实算，4,784,078 B |
| Valkey 固定 commit 源码 | `https://codeload.github.com/valkey-io/valkey/tar.gz/29173b67508b2de4c0f0ed551f3b47cf19fc3ca8` | `5843fed6935cdba01776a99b3925a3b1a202cd1f17dbcef9ab5c6a5852dbc9cc`；本次下载实算，4,444,126 B |

下载后先校验 SHA256，再记录实际二进制 SHA256、`--version`、编译器、构建参数、库依赖及退出码。源码归档摘要是本次固定下载的实算值，不能冒充上游签名；Dragonfly 的预期摘要来自官方 release API。不要用 `latest` URL 静默刷新。

每个服务使用新 runtime 和独立 systemd unit，服务总预算为指定 8 个 CPU、CPUQuota=800%、MemoryMax=16G，数据库 maxmemory=4GiB。I/O 线程数不是总线程数；后台线程也计入该 cgroup。

Dragonfly 基础参数（默认尝试 native io_uring，以实际 INFO 为准）：

```text
--bind=127.0.0.1 --port=33853
--proactor_threads=8 --num_shards=8 --proactor_affinity_mode=off
--maxmemory=4294967296 --cache_mode=false
--aof=false --dbfilename= --snapshot_cron=
--dir=<本次新空runtime> --force_epoll=false --epoll_file_threads=1
```

已核对固定源码：`dfly_main.cc` 的 `force_epoll`；`main_service.cc` 的 shard 数选择；`server_family.cc` 的 AOF/快照参数；`detail/save_stages_controller.cc` 允许空快照文件名。空目录避免加载旧数据，空文件名也避免退出保存。`--io-backend=uring` 是 lifecycle 默认请求，`--io-backend=epoll` 才显式启用 epoll control。上游在 io_uring 不可用时会自动退 epoll，因此脚本还强制核对 `INFO server.multiplexing_api` 的实际 `iouring`/`epoll`；不匹配便保存失败和诊断并停止本次自有 unit，绝不把退化运行当 native 通过。官方 flags 文档提供配置语义；实际 `--helpfull`/启动日志/INFO 仍需归档。[固定入口](https://github.com/dragonflydb/dragonfly/blob/1bfc6b18e0e48a9a98c730c25c6c8e788eaf2d85/src/server/dfly_main.cc#L96)、[flags](https://www.dragonflydb.io/docs/managing-dragonfly/flags)。

Redis/Valkey 使用 `--bind 127.0.0.1 --save '' --appendonly no --maxmemory 4294967296 --maxmemory-policy noeviction --io-threads 8`，前台运行并使用新空目录。**两固定版本的 `io-threads-do-reads` 均已被列为废弃配置；Valkey 配置还明确说它没有效果。** 读写 I/O 使用当前 `io-threads` 模型，不能把旧参数是否写了 yes 当作实际启用证据。生命周期工具只读采集 INFO 和精确 CONFIG GET，空回复/不支持保持“未观测”，不补默认值。[Redis 固定配置](https://github.com/redis/redis/blob/1a2574ce1551d3de6e0b4a56756c0fdbc6659e4f/redis.conf)、[Valkey 固定配置](https://github.com/valkey-io/valkey/blob/29173b67508b2de4c0f0ed551f3b47cf19fc3ca8/valkey.conf)。

## 3. 当前 OV 缓存了什么

本次再次查询官方 main，仍为 `b8e88959f3ab437b4d08514eceaa7221cca470dc`，与已构建实验快照一致。

```text
当前 OV b8e8895
  read(path, offset, size) ───────────────────────────→ backend.read
  read_dir/ls、stat、tree、glob、grep → QueryCache → backend query
                                    Hash/ZSET + 3 个原子脚本

历史 ragfs-add-cache ebd3e08
  合策略的完整文件 read(offset=0,size=0)
      → generation 检查 + 文件 bytes envelope → KV
      → miss 时读 backend，随后填充
  range read / 不合策略对象 → backend
```

当前 `wrapper.rs:653–655` 的 `read` 直接回源；`read_dir` 和 `stat` 分别在 695、727 附近进入 `get_or_fill_query`，后续还有 grep/tree/glob。`get_or_fill_query` 对查询结果做序列化/反序列化和填充。这不是“所有 read 自动经过动态 so 的小文件字节缓存”。把原始 KV GET 跑快，不能直接宣称当前 OV 文件 read 已提速。[当前 read](https://github.com/volcengine/OpenViking/blob/b8e88959f3ab437b4d08514eceaa7221cca470dc/crates/ragfs/src/cache/wrapper.rs#L653)、[QueryCache](https://github.com/volcengine/OpenViking/blob/b8e88959f3ab437b4d08514eceaa7221cca470dc/crates/ragfs/src/cache/wrapper.rs#L384)。

历史分支的 `read` 在 1397 行开始探测文件 bytes cache，只有完整文件读才走该路径；默认策略上限 1MiB。它可用来研究字节缓存集成成本，但必须标明历史版本，不能与当前 QueryCache 冒充同一实现。[历史 read](https://github.com/tuofang/OpenViking/blob/ebd3e08d30dbfc41a3b4dc804ddcffa6df1ca292/crates/ragfs/src/cache/wrapper.rs#L1397)、[历史策略](https://github.com/tuofang/OpenViking/blob/ebd3e08d30dbfc41a3b4dc804ddcffa6df1ca292/crates/ragfs/src/cache/policy.rs#L168)。此前该固定历史版本已有 writer 经 RAGFS 递归删除后另一个 reader 仍读旧 bytes 的严格失败回执；本轮不把它改为通过，也没有重新测试恢复或多 writer。

## 4. 应分开测的三层

| 层次 | 本轮应测 | 不能据此宣称 |
|---|---|---|
| 原生 KV 字节层 | DS KVClient 原始 Set/Get vs 相同 hiredis 的 Redis/Valkey/Dragonfly GET/SET；同 key/value/并发/预算 | 已满足 OV 目录语义、缓存失效、HA 或存储持久化 |
| OV 当前 QueryCache 层 | cache-off、原生 Redis provider、本次实验 YR provider；ls/stat/tree/glob/grep；命中、回源、查询结果大小与写后严格一致性 | 原始小文件 bytes GET 的性能等于这里的查询性能 |
| 文件字节缓存集成层 | 明确历史分支，或将来独立实现的当前版本 byte-cache 扩展；读完整/切片/空文件/二进制/变更/跨 reader | 换一个当前动态 so 就已经给 main.read 加了字节缓存 |

现有 YR 动态 so 为保守正确性端口：单宿主机排他 owner、一个 namespace 的整状态 JSON/hex 单 KV 提交、互斥串行。其耗时包含 owner GET、整状态 GET、JSON 解码/TTL 扫描、可能的整状态编码/SET。**它测量的是这个实验适配设计的成本，不是 DataSystem 引擎上限。** 原生按对象 Set/Get 不应携带这层全记录序列化；未来可按对象/bucket 分片、版本 fencing 与批量 API 设计，再独立验证正确性。不能通过移除原子性或多 writer guard 来“优化”对比。

## 5. CPU、传输与测量公平性

1. **资源预算相同。** 服务与客户端分开 cgroup/cpuset；三 RESP 服务逐个运行，保持相同服务 8CPU/16G、4GiB 数据预算。DS 的 Worker、Coordinator/etcd/辅助进程使用量须另列并纳入总成本，不遗漏控制面。记下 CPU 拓扑、NUMA、cpuset、quota、内存事件和后台干扰；不得把同宿主机有其他任务称为硬件独占。
2. **传输差异公开。** 本机 DS 即便控制 RPC 是 TCP，payload 仍可能通过 SHM。建议主表准确命名“DS 本机原生/可能 SHM”与“RESP loopback TCP”，这是部署路径比较。真正 TCP 对齐需要第二物理机或源码确认且运行验证的禁 SHM 模式。换成宿主机 IP、容器或 `transport=tcp` 本身不证明 payload 没走共享内存。
3. **返回所有权对齐。** 主基线用 DS `Get(key, std::string&)` 和 hiredis 返回字节；DS `ReadOnlyBuffer` 的低拷贝能力另列，并计入读取/校验和 release 生命周期，不能拿仅返回 handle 的时延代替读取 payload。固定 SDK 源码还确认 SetParam 默认 `NONE_L2_CACHE`、TTL=0；显式记录这些设定。[固定 SDK 接口](https://gitcode.com/openeuler/yuanrong-datasystem/blob/5693607ffadabd4a450e3bceca93ee7373d8defd/include/datasystem/kv_client.h#L52)。
4. **相同字节与客户端。** 用相同长度 key 和预生成、含 NUL 的确定性 payload；GET 检查长度和完整内容。RESP 用二进制安全 argv 长度，禁用 decode/JSON/base64。每线程一连接/独立 SDK client 的策略保持可比，并披露 DS 是否实际共享一个线程安全 client。
5. **相同调度和预热。** 建议主矩阵 512B/4KiB/16KiB/64KiB，少量 0B/1MiB 正确性边界；数千 key、同 seed、同访问分布，工作集先小于 cap，确认 evicted=0。冷填充、warmup、正式 warm 各自独立。新 namespace 不是 OS 冷页缓存。
6. **并发与 pipeline 分列。** 先用 pipeline=1 的 c1/c4/c16/c64；pipeline=16/64 作为另一个队列深度实验。不得以 Redis 的 1024 个 outstanding 请求对比 DS 64 个然后只写“并发64”；批量 P99 不除以 batch size，MGet 与独立 GET/pipeline 也不混成一个指标。
7. **吞吐只算成功。** success goodput=正确成功对象数/整个采样窗口秒，错误、超时、内容不匹配另计；成功请求 P50/P99 与失败率一起给。定时区间内校验、时钟和客户端处理是否计入 wall time 必须说明，客户端 CPU 若饱和须标注生成器瓶颈。
8. **性能采样与诊断分开。** 基线关闭逐请求 audit/VLOG/详细 Trace，统一 telemetry；另跑小规模诊断 case。Valkey/Dragonfly 忙轮询会消耗 idle CPU，不能只凭 CPU 高认定吞吐饱和；报告成功对象/CPU 秒。内存用 cgroup memory/PSS 辅助，避免把同一 SHM 在多进程 RSS 中重复相加。
9. **确认承诺相同。** 三 RESP 持久化关闭；DS 使用内存 cache 写入模式。这里只是内存 ack，未测 fsync、replica quorum、重启恢复与故障切换，不做这些能力的性能结论。容量压力/淘汰/TTL/断连另做 correctness case，不混入基本命中吞吐。

## 6. 与业务竞争力的连接

如果正式内容已经在本机 OS page cache，给每个小文件再加一次网络 KV 往返可能增加成本；需要用实际应用路径确认是否还有可节省的回源。更值得验证的是：远端 DFS/对象存储的高延迟小读、多个 Agent 进程共享稳定热集、频繁读取 L0/L1/L2 内容、跨进程内容复用，以及同容量下的 hit rate 和 CPU 成本。[JuiceFS 缓存层](https://juicefs.com/docs/community/guide/cache/)说明其自身已有 kernel/client/local-cache 多级路径，因此不能忽略正式文件底座的 warm cache。

未来字节缓存可将 key 设计为 tenant + 规范 URI + 内容版本，value 直接保存 bytes，并保持 backend 为权威源；原子版本/失效和失败回源是必需验收。业务指标应包含端到端任务/查询 P99、回源次数/字节、命中率、并发扩展、内存每有效文件、CPU/有效读、变更可见性和失败回源时间。原始 GET 的优势只是必要输入，尚不能回答最终 RAG 质量、Agent 效果或商业收入。

## 7. 本次交付状态

- 竞品来源、版本、下载摘要、源代码边界：已核对。
- `competitor-tools/lifecycle.py`：已编写并做语法检查；不因这份文档宣称服务已启动。
- C++ benchmark 和真实资源/性能/错误回执：由主任务执行；本文件没有填入未观测的结果。
- Mooncake/JuiceFS：本轮只做角色与后续场景定义，没有以未运行对象宣称输赢。

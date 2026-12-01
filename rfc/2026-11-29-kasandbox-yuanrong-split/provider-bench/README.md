# 当前 runtime StorageProvider 公平微基准

状态：`--kas-root` 已通过本地 AST / 8 个纯 fixture 检查，以及指定验证节点的当前 KAS a7 + 薄 consumer 实际组合。smoke-03 为 16 计划 / 16 记录 / 16 成功、17.065 秒，双后端 setup 和逐样本完整字节正确，使用当前 KAS buffer + catalog；它只覆盖 adapter smoke。当前 a7 单次 per-read SHM 源区间已另行确认；Guest 和正式性能矩阵仍待验证。历史内置核心入口保留，但不沿用旧产物作为新组合证明。

[当前 smoke-03 脱敏收据](../evidence/kas-owned-smoke-a7e152f.sanitized.json)绑定输入协议、源码与实际 ELF 指纹，保留每个样本 / setup 的分段计时及完整字节校验；实际 toolchain 为 Go 1.26.5。收据 SHA-256 为 724a37b993961aee3b9b6d4059aef4a06920c0349f6c7d557561e088f7c41758。

固定归档与薄接入的源码/SDK/外置 modfile 准备见 [最小复建](../reproduce-current-core.md)；归档无 Git HEAD 时使用 archive SHA + 源指纹记录来源。

只有三个文件：`main.go` 使用产品公开 factory/API；`run.py` 负责外部构建、独立 endpoint 客户端进程和 wave 调度；本文说明边界。它不部署服务、不改产品、不新增产品 Go module/replace、不执行 tidy/升级依赖。

## 构建与运行

在现有 runtime shared 模块目录作为 cwd，控制器复制当前 `go.mod/go.sum` 到外部输出目录，以 `GOWORK=off`、`-mod=readonly`、`-modfile` 和 `mooncake,yuanrong` tags 构建。主模块仍是选中的 shared module，self import 直接指向该 runtime；仅将**已有**相对本地 replace 重定位到实际绝对路径，保留版本与其他 replace。不会另建模块后依赖 replace 的传递性。已有 replace 若指向 runtime 以外则停止，需先人工核对，不自动补依赖。

按既有 native 构建步骤准备 `CGO_CFLAGS/CGO_CXXFLAGS/CGO_LDFLAGS`、动态库搜索路径及兼容 SDK；这些变量继承当前环境。输出目录须在两个仓库之外且尚不存在。先只构建：

```bash
python3 rfc/2026-11-29-kasandbox-yuanrong-split/provider-bench/run.py \
  --runtime-root "$RUNTIME_ROOT" --output "$RESULT_ROOT/build-gate" --build-only
```

控制器失败立即退出，不自动 tidy，不覆盖产品 mod/sum；构建前后核对它们的 SHA。保留 `build.json/build.log`，构建失败由该门定位，不能沿用旧 binary 继续测试。

当前 KAS 核心位于顶层 `storage-yr/`、runtime 仅薄接入时，显式绑定两个独立 checkout；测试入口始终在 workbench，不复制到 runtime：

```bash
python3 rfc/2026-11-29-kasandbox-yuanrong-split/provider-bench/run.py \
  --runtime-root "$RUNTIME_ROOT" --kas-root "$KAS_ROOT" \
  --output "$RESULT_ROOT/kas-consumer-build" --build-only
```

`--kas-root` 只接受声明 `gitcode.com/openeuler/KASandbox/storage-yr` 的 `<root>/storage-yr`；外部 modfile 显式 require（保留已有版本，否则仅该临时文件用 v0.0.0）并 absolute replace，先移除该模块已有的版本限定 replace，其他依赖替换规则不放宽。以同一外部 modfile 的 `go list -m -json` 核对实际 `Replace.Dir`，失败不 tidy/升级。`build.json` 记录 KAS 目录/HEAD/模块 diff 与源码指纹、真实选择；源码与两仓 mod/sum 在构建前后核对。输出拒绝落进任一产品仓。省略 `--kas-root` 保留历史内置核心入口；新正式运行也须携带此参数，不能把未绑定 KAS 的产物称为当前组合。


当前 GitCode 的 canonical 子模块 go-get 元数据指向不存在的嵌套仓库，实际访问为 403；保留 canonical import，RPM 预置可使用固定 KAS 提交的源码归档，不依赖自动发现。归档命令为：

```bash
git archive --format=tar a7e152ff1e2dd4aa2ff6a356ce3e53d19164f208 LICENSE storage-yr | gzip -n > "$EXTERNAL_ARCHIVE"
```

重复生成的 SHA-256 为 a2f7a923a16f9715e46b0dae9f3de30dd01e5e4fa9dc3918673b62d487e951c8，23 个文件；它已生成，但尚未作为 RPM 发布，也不把归档产物提交到本仓。

将私有 endpoint JSON 放在仓库外；以下为结构示意，尖括号需替换为实际配置。完整 1/2/4 矩阵需各 4 项：

```json
[
  {"backend":"mc","id":"mc1","url":"mooncake://bench","env":{
    "MOONCAKE_MASTER_ADDR":"<master-1>:<port>",
    "MOONCAKE_METADATA_SERVER":"<metadata-url>",
    "MOONCAKE_LOCAL_HOSTNAME":"<client-address>",
    "MOONCAKE_PROTOCOL":"tcp","MOONCAKE_CHUNK_CACHE_MB":"0"
  }},
  {"backend":"yr","id":"yr1","url":"yr://bench","env":{
    "YR_WORKER_ADDRESS":"<worker-1>:<port>",
    "YR_CATALOG_DSN_FILE":"<private-dsn-file>",
    "YR_WRITE_MODE":"<explicit-retention-profile>","YR_PART_CHECKSUM":"none"
  }}
]
```

每项显式提供该后端所需的全部环境，包括认证文件、容量、连接/并发配置；控制器清除继承的 `YR_*`/`MOONCAKE_*`，再应用每项 env，避免 endpoint 配置串用。不能在仓库提交私有地址/凭据。结果目录是私有原始证据，日志可能包含 SDK 自身输出，发布报告时筛选。

```bash
python3 rfc/2026-11-29-kasandbox-yuanrong-split/provider-bench/run.py \
  --runtime-root "$RUNTIME_ROOT" --kas-root "$KAS_ROOT" --output "$RESULT_ROOT/raw-none" \
  --endpoints "$PRIVATE_ENDPOINTS" --instances "$N" --concurrency 1 8 \
  --trials 5 --compression none

# 单独复跑共同压缩；同一组所有非 IO 参数一致。
python3 rfc/2026-11-29-kasandbox-yuanrong-split/provider-bench/run.py \
  --runtime-root "$RUNTIME_ROOT" --kas-root "$KAS_ROOT" --output "$RESULT_ROOT/mixed-zstd" \
  --endpoints "$PRIVATE_ENDPOINTS" --instances "$N" --concurrency 1 8 \
  --trials 5 --compression zstd --level 2 --frame-kib 2048 --encode-workers 1 \
  --cases blob_put blob_write_to range_4k range_4m seekable_store_file
```

**正式部署扩容对照每次只运行一个 N（1/2/4）：先由外部控制器将后端 worker/pool 重部署为 N，保存真实进程/资源 manifest，再设置 `N=1`（或 2/4）运行上述命令。**不能保持 4 个 server 常驻、只切换客户端选中数就宣称测到了 server 扩容。`--instances` 本身只控制 client endpoint fanout；多值矩阵仅是固定部署下的客户端 fanout 实验，必须单列标签。

首轮可用 `--instances 1 --concurrency 1 --trials 1` 做入口 smoke；该样本数只能发现入口/正确性问题。`--build-only` 不需要 endpoint 文件。

## 测量协议与标签

- 固定 SplitMix64 字节序列，默认 64 MiB seekable、4 MiB Blob、seed=258；mixed 为交替零页/伪随机页，另有 `--corpus random`。两侧同一输入 SHA，生成、整文件 SHA、临时文件写入单列 setup；文件随后是 host page cache 暖态，不称冷 mmap。
- `storage.ParseStorageURL` → `storage.NewProvider` → `Blob.Put/WriteTo`、`Seekable.StoreFile/OpenRangeReader`。不调用 child native API，不绕适配层。Blob 保持原始存储，两侧 Blob Put 均不消费压缩配置；共同压缩只用于 Seekable StoreFile。Zstd 使用产品 `EncoderLevel` 1–4（默认/示例 2），不是低级库默认 0；LZ4 实际固定 Fast、内部并发 1，runtime 忽略 cfg.Level，`effective_codec` 单列真实参数。
- 不请求 `WithChecksumSHA256`；YR 强制 `YR_PART_CHECKSUM=none`，MC 原始流程无该可选整载荷 SHA。**共同压缩框架自身始终计算 SHA-256**，保留在两侧 StoreFile 计时内；none 也保留 YR 格式需要的 descriptor/catalog digest，不能宣称完全无 hash。
- 准备阶段为每 endpoint 写入同一输入并完整读回、校验逻辑 Size/字节，同时保存公共 FrameTable。准备进程随后退出。准备时 SDK/client/metadata cache 的预热不跨客户端进程，但后端数据已驻留；不称全冷。
- 每个 `(实例数, 全局并发, case, trial, backend)` 新开一组客户端进程，每独立 endpoint 一个进程。第一波标 `first_wave`；同组第二波复用 provider/Blob/Seekable 句柄，标 `reused_context`。`first_request_in_process` 只标真正的每进程第一条请求；并发第一波中的其他请求可能与它共用 SDK 初始化/缓存。每次范围读都创建、关闭新的公共 RangeReader，不复用不可 rewind 的 stream。
- 范围在 4 KiB 对齐页随机选择，长度为 4 KiB/4 MiB；同 trial/并发槽在 MC/YR、实例数和两波之间完全相同。压缩 API 要求 frame 起点且每 reader 返回单帧，入口用公共 `LocateUncompressed` 对齐，逐帧完整解码、截取并拼接请求范围。额外获取、解码及复制在操作计时内，两侧同配方。
- 全局并发固定 1/8，由外部控制器轮询分发到 endpoint 进程；实例数不乘以并发。第一波和第二波使用相同分配，trial 轮换起始 endpoint。并发 1 时一个 wave 只有一个活跃 endpoint，不能期待 4 实例自动增加单请求吞吐；`active_endpoints` 给出实际参与数量。
- endpoint 数只表示客户端进程 fanout，不证明 worker/server 数。YR 显式选择不同的本机 `YR_WORKER_ADDRESS` 以检查同节点通路；MC 每项显式提供 Master，**允许多个客户端共享同一 Master**，client ID/TE 地址按实际 profile 区分。同 cluster 的 N 个 YR workers / N 个 MC pools 扩容由外部控制器部署，图中的 server 实例数只取真实 manifest；实验者另存 Coordinator/Master、CPU/内存与共置证据。若测多个独立 cluster，必须另标拓扑，不与同 cluster 扩容混比。

## 计时、正确性与结果

每波先收齐所有 `operation_done`，再统一发 validate 请求；校验读回不会与同波计时操作重叠。每条最终 `sample` 有操作成功且逐字节一致后才 `ok=true`。Blob 写和 StoreFile 的读回单列 `validation_io_ns`；比较单列 `validation_check_ns`。不在热路径额外全量 SHA。校验仍会预热后端/进程缓存，属于第二波上下文的一部分。

`operation_ns` 包含公开 API、适配层、真实 backend I/O；Blob 写/StoreFile 包含该对象句柄创建。预分配接收 buffer 单列 `buffer_alloc_ns`；压缩范围每帧分配/拼接在操作内。公开 RangeReader 分段额外记录 open/read/close；source/decompress 来自可用 ReadStats，缺失时是 0，不能当作“证明无耗时”，不能把这些重叠计数全部相加。

`factory_ns`、输入准备、句柄创建、group_startup、group_lifetime 都保留。`sample_ns` 包括分配、控制器校验 barrier 等待和校验；`operation_span_throughput_Bps` 只用于同一 host 时钟下该 wave 的操作跨度，成功不足整波时为 null，不是部署启动或端到端工作流吞吐。正式性能图须同时展示单独启动/校验成本，不能从排除它们的 IO 指标推出全流程更快。

输出均在外部目录：

- `config.json/build.json`：输入、共同压缩、非敏感 native 关键配置、实例标签、源码/模块/产物 SHA、真实构建命令。
- `samples.jsonl`：所有 ready/setup、operation_done、最终逐样本 sample、wave、cleanup 与失败事件；保留错误字符串、尝试总数与实例分配。
- `summary.json`：计划/记录/成功/失败分母和各组成功样本 median/p95。成功样本分位数不能掩盖失败率；缺记录或失败导致非零退出。setup 全失败时记录不足分母，不能出通过结论。
- 外部 frame table、stderr/stdout 原始 SDK 日志、binary/mod/sum/build log；不提交这些产物。

配对 MC/YR 的 trial 交替执行次序，减少单调漂移；summary 只给描述统计，不自动判定显著胜出。是否可比/不劣化还需配对区间、资源/错误率、真实 SHM 证明及 API/Firecracker/Guest E2E，均不由本微基准替代。


## 当前 PR 的 1/2/4 实例结果

天梯使用 KASandbox 验证器 `15d709d` 的 `e2b-scripts/storage-provider-bench/run.py`，核心固定为 `a7e152f`，thin runtime 基线 `e9ae55e8`。每规模实际重启服务，核对元戎 1 Coordinator、N workers、1 PostgreSQL 与 Mooncake 1 Master、N pools。保持每侧总预算 8 CPU、24 GiB 和 12 GiB 载荷容量，客户端固定另外八个核。两侧关闭压缩与可选校验，元戎启用本地共享内存、关闭跨节点，Mooncake 关闭分片缓存。

每组设置 `--instances N --concurrency 1 8 --trials 20 --cases blob_put blob_write_to range_4k range_4m --data-mib 16 --blob-kib 4096 --seed 258 --compression none`。每次先用新客户端测首波，再复用进程。元戎和 Mooncake 按试次轮换先后。整个矩阵 8,640 个样本均按期望输入校验，启动和校验独立计时。三套后端进程和 PostgreSQL 均确认退出。

| 实例数 | 4 MiB 范围读 p50 · 元戎 / Mooncake ms | 4 MiB Put p50 · 元戎 / Mooncake ms | 4 MiB Put p95 · 元戎 / Mooncake ms | Put 吞吐 · 元戎 / Mooncake MiB/s |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 5.43 / 29.89 | 34.35 / 16.41 | 44.93 / 33.62 | 843.2 / 1,590.6 |
| 2 | 6.09 / 26.64 | 36.95 / 17.47 | 63.71 / 23.76 | 795.4 / 1,609.0 |
| 4 | 4.89 / 22.72 | 42.47 / 17.81 | 187.89 / 23.80 | 703.6 / 1,458.7 |

上表为全局并发 8 和复用客户端，每侧每项 160 次。吞吐以每个并发波的实际交付字节与请求跨度计算，再对 20 波取中位数。两波写均使用各自的新 key。四实例元戎复用写的 23 个 ≥150 ms 样本集中于三个波次，每个慢波均涉及四个端点。该矩阵固定了总资源并共用一个目录，尚无同请求 SQL、SDK 与调度跟踪可分解慢波。

结果存于天梯 `/home/worktrees/kyrmeta29/gscale6/matrix`，`summary.json` SHA-256 为 `802828743f9beac8b95044eb33fa5e90cad8cac4831bb5d337c951c8577929e6`，`statistics.json` 为 `09ac61d4ebceecaebed08c57233da03c3f1a34d0f9aa15ef4b57bbd5ba55490c`。双实例和四实例各有一次启动前端口冲突，留下错误收据，正式样本来自重新选端口后的完整执行。[ECharts 和阶段数据](https://yche.me/ops/kasandbox-pr258-split-20261129.html#current-cache-n124)

### 单分片上传候选

候选 `e79025b` 让内存中的单分片和 manifest 在意图持久化后并行写入。目录仍等待两次写入成功才发布。天梯 59 项 race 通过，包含 15 项真实 PostgreSQL。独立单实例 A–B–B–A 以 `b1787f9` 为基线，共 1,152 个样本正确。复用客户端全局并发 8 的元戎 p50 从 22.162 到 20.037 ms，p95 从 57.678 到 178.837 ms。候选窗口同期 Mooncake 为 15.532 / 23.603 ms。基于尾延迟，该候选保留在实验分支。原始收据位于天梯 `/home/worktrees/kyrmeta29/overlap8`，汇总 SHA-256 为 `db4ccb5957e440838e25997fe7c9f4556c708fd1bedba1afc1d47f8b18ec12eb`。

同一 WAL 文件系统使用 PostgreSQL 16.15 的 `pg_test_fsync -s 2` 独立测量，单次 8 KiB 写入时 `fdatasync` 为 2.882 ms、`open_datasync` 为 2.528 ms，两次 8 KiB 写入时分别为 2.772 和 5.878 ms。目录仍采用原来的 `fdatasync`。微测与目录事务时间分开记。[PostgreSQL 测试口径](https://www.postgresql.org/docs/16/pgtestfsync.html)

### 四实例 4 MiB Put 的 WAL 追踪

天梯独立重跑当前 PR 的四实例写入。全局并发 8、20 个配对试次，每次有首波和复用客户端两波，合计 640 次成功且逐字节读回正确。诊断覆盖层记录元戎 Go 适配层 SQL 和 SDK 写入跨度。按同一 PostgreSQL 会话 PID 匹配目录进程 cgroup 内的 `XLogFlush` 和 `fdatasync`，核对单调时钟偏移漂移小于 0.5 ms。各阶段可能嵌套。

| 阶段 · p50 / p95 ms | 首波 | 复用客户端 |
| --- | ---: | ---: |
| 元戎 Put | 48.969 / 145.737 | 35.751 / 97.417 |
| Mooncake Put | 21.745 / 34.740 | 16.052 / 27.401 |
| 元戎目录查询 | 30.715 / 92.339 | 23.383 / 56.728 |
| 元戎目录内 WAL flush | 15.904 / 41.674 | 17.107 / 50.039 |
| 同一会话 PID 的 fdatasync | 4.906 / 12.311 | 2.335 / 10.410 |
| 元戎 SDK 写载荷 | 9.199 / 12.319 | 9.151 / 13.725 |

第 15 个试次中，最慢元戎首波请求耗时 373.543 ms，目录查询 345.037 ms，期间 WAL flush 328.602 ms，当事会话无 fdatasync，SDK 写入 10.048 ms。最慢复用请求为 303.802 ms，目录查询 290.643 ms，WAL flush 284.562 ms，同 PID 的 fdatasync 46.853 ms，SDK 写入 9.740 ms。直接证据定位到共享目录内的 WAL 路径。同一会话的系统调用耗时只覆盖部分等待，会话间同步和宿主调度还需分解。

在天梯 `/home/worktrees/kyrmeta29/puttrace9` 可用 `python3 analyze.py trace` 重算。后端均已退出。`trace/analysis.json` SHA-256 为 `04530bc7eef6b1d4dc4212572fc9643cd06d2d06d746d609495916acef0caae5`，`trace/timing.json` 为 `df8352afd71099b591563e0f706108a165673d412c841ffa5ebc6bdc020562fb`。[公开四实例写入分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#current-cache-wal)

重放同一追踪时，将其他 PID 的 fdatasync 限定在各自的 XLogFlush 内。总计 599 个 fdatasync，577 个符合此条件。最慢首波请求的 328.602 ms WAL 区间，与其他会话的 8 次调用重叠 327.673 ms。最慢复用波请求的 284.562 ms WAL 区间，与其他会话的 7 次调用重叠 236.586 ms。重叠区间取并集。该追踪使用元戎总预算 8 CPU，目录子组 1 CPU、服务子组 7 CPU。目录在测量期间的 `nr_throttled` 增加 13，`throttled_usec` 增加 904,195，元戎服务、Mooncake 和客户端各自均无增量。这些计数不对应单个请求。

在同一天梯目录运行 `python3 replay-peer-fsync.py` 可复算，`trace/peer-fsync.json` SHA-256 为 `046eca96f5290481a42e332c2353599aa0868ae5e3bdd5023f23f62c3a557eab`。[重叠证据与部署配额](https://yche.me/ops/kasandbox-pr258-split-20261129.html#current-cache-wal-quota)

### 目录写入合并与元数据缓存的 A–B–B–A

天梯以当前 PR `08c0494` 为 A，以保留 11 个独立提交的合并候选 `5027b84` 为 B。实部署 1、4 个元戎 worker / Mooncake pool，CPU、内存、容量和输入保持一致。每个阶段、版本轮次及场景做 6 个交替后端试次。全局并发 1 和 8，分别测首波、复用波。实际发出 4,320 次，全部正确，两个实例规模的后端均已退出。合并候选的 60 个 race 用例通过，其中 16 个使用真实 PostgreSQL。

| 场景 · 并发 8 复用，p50 / p95 ms | 元戎 A | 元戎 B | B 窗口 Mooncake |
| --- | ---: | ---: | ---: |
| 1 实例 Size | 2.126 / 2.885 | 0.561 / 1.251 | 0.003 / 0.006 |
| 1 实例 4 MiB 范围读 | 6.311 / 11.417 | 6.333 / 7.928 | 39.417 / 54.907 |
| 1 实例 4 MiB Put | 33.469 / 131.835 | 26.650 / 257.553 | 15.043 / 23.494 |
| 4 实例 4 MiB 范围读 | 5.653 / 7.223 | 4.414 / 6.536 | 22.307 / 33.338 |
| 4 实例 4 MiB Put | 34.764 / 124.270 | 24.587 / 499.902 | 15.008 / 27.923 |

元戎单实例 B 的两个运行窗口各有一个 4 MiB Put 慢波，8 和 7 次请求 ≥150 ms。四实例 B 仅第一个窗口出现两个慢波，7 和 8 次请求 ≥150 ms，单次最大为 503.32 ms。所有 A 窗口均无此类样本。实验候选保留，其写入变更暂不推入 PR。元数据缓存单独取 `1565c6d`，与 PR 相比仅改动 7 个已有文件，整体 29 个文件。该版本通过 54 个 race 用例，其中 14 个使用真实 PostgreSQL。它与前述 B 的性能须分别衡量。

天梯原始证据位于 `/home/worktrees/kyrmeta29/release10`，`screen.json` SHA-256 为 `ded4b7f6ce1d3a27551c2da70a51be8e698fa0c595c74f2de5dcf32716aebb18`。独立缓存候选的测试收据为 `/home/worktrees/kyrmeta29/meta13/postgres-summary.json`，SHA-256 `754666b61b6601032f831585f586d6f277136b488e53f0118fcfffe8a2a0708c`。[配对图表和口径](https://yche.me/ops/kasandbox-pr258-split-20261129.html#current-consolidated-screen)

### 独立元数据缓存的 A–B–B–A

以当前 PR `08c0494` 为 A，以 `1565c6d` 为 B。该 B 只变更元数据和读路径，上传、发布及 native 文件与 A 相同。使用同一复跑入口、实例部署和每个试次的输入，再分别测 1、4 实例的 Size、4 MiB 范围读和 4 MiB Put。4 个轮次 × 2 个部署 × 3 个入口 × 6 个试次 × 2 个后端 × 2 波 × (1+8) 并发，总计 5,184/5,184 正确。两个规模的临时后端都通过退出检查。

| 场景 · 并发 8 复用，p50 / p95 ms | 元戎 A | 元戎 B | B 窗口 Mooncake |
| --- | ---: | ---: | ---: |
| 1 实例 Size | 2.071 / 3.058 | 0.563 / 0.803 | 0.002 / 0.005 |
| 1 实例 4 MiB 范围读 | 6.272 / 7.820 | 5.657 / 7.300 | 30.041 / 48.746 |
| 1 实例 4 MiB Put | 32.435 / 168.660 | 32.580 / 228.197 | 17.763 / 46.030 |
| 4 实例 Size | 1.731 / 2.446 | 0.678 / 0.860 | 0.004 / 0.006 |
| 4 实例 4 MiB 范围读 | 5.057 / 6.924 | 4.388 / 6.826 | 20.947 / 29.867 |
| 4 实例 4 MiB Put | 35.823 / 63.390 | 34.956 / 68.149 | 14.647 / 19.013 |

`metadata-wave-pairs.py` 按相邻 AB 和 BA 轮次匹配相同试次，在每个顺序中重采样整个并发波。两个规模的 B 在 Size 波次中位数均 12/12 快于 A。Put 的 B–A p95 差值区间分别为 [−102.30, 191.19] ms 与 [−27.12, 28.76] ms，样本不足以支持写尾无劣化。出于写入和 Guest 证据的总体边界，B 作为独立分支推送至 `yche/codex/yuanrong-pr300-metadata-only`。主 PR 仍为 A。

天梯 `/home/worktrees/kyrmeta29/meta13` 中的 `screen.json` SHA-256 为 `b6c058db2835c0ebe7652da571ad864a449bdea9679cba8853540f5598f307e4`，分层重采样输出 `pairs.json` 为 `73694ac89e11a0ce6c6dc5ad93f6ee7d1ec981c73b8952f9a627bac6b3264f64`。[独立缓存对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#current-metadata-only-screen)

### 写入阶段与目录 CPU 复测

在 `puttrace9` 执行 `python3 replay-request-phases.py`，将同一会话 WAL flush 的重叠窗口分派到各自的 Go 阶段。四实例并发 8 复用客户端时，上传意图登记 p50/p95 为 4.716/10.677 ms，分片意图登记为 5.314/9.266 ms，发布为 6.169/11.536 ms。最慢复用请求依次花费 108.71、91.93、56.82 ms，阶段内部与 WAL flush 的重叠分别为 107.61、90.91、54.95 ms。该请求的适配层载荷准备为 2.90 ms，SDK 写载荷 9.28 ms，写 manifest 0.48 ms。分析输出 `trace/request-phases.json` SHA-256 为 `3b4c65ebad367d27603862202b80f291b5767ce9b768d64d74bd8aae392e6afd`。

对象行插入是命名空间锁完成和对象查找开始之间的唯一 pgx 查询。按同一会话及取证窗口补齐该阶段，首波 p50/p95 为 7.650/18.427 ms，复用为 5.283/31.971 ms。复用的 WAL 重叠为 4.649/31.222 ms。此前 303.802 ms 的最慢复用写中，这一额外阶段占 31.853 ms，其中 31.103 ms 与 WAL 重叠。无须把查找时间当作插入时间。在原目录执行 `python3 replay-object-insert.py`，输出 SHA-256 为 `2988b07e82f06a0383a9cc6fd05d74ece14f188cac3f48b1bdf3806d0176f7ca`。

天梯 `budget15` 对相同的 `08c0494` 及相同四实例作 A–B–B–A，每侧总预算保持 8 CPU、24 GiB，A 给目录 1 CPU、服务 7 CPU，B 切为 2+6，Mooncake 始终 8 CPU。并发 8 下首波与复用波分别测 4 MiB Put 和 4 MiB 范围读，每轮 20 个配对试次。共 5,120/5,120 通过校验，后端均已退出。按每侧每配置每波 320 个样本汇总。

| 场景 · p50 / p95 / p99 ms | 元戎 A | Mooncake A | 元戎 B | Mooncake B |
| --- | ---: | ---: | ---: | ---: |
| 4 MiB Put 首波 | 48.11 / 444.54 / 1,194.06 | 21.98 / 33.96 / 39.03 | 44.24 / 351.08 / 388.67 | 21.70 / 32.75 / 37.44 |
| 4 MiB Put 复用 | 34.56 / 61.57 / 336.04 | 15.85 / 24.66 / 385.67 | 33.30 / 45.88 / 413.44 | 13.82 / 20.50 / 44.46 |
| 4 MiB 范围读复用 | 5.10 / 7.56 / 19.13 | 22.76 / 31.11 / 36.03 | 4.51 / 6.71 / 7.00 | 22.31 / 31.87 / 36.12 |

A 的两个窗口目录节流周期分别为 12、13，B 均为 0。Warm Put 吞吐约 842→885 MiB/s，≥150 ms 的元戎样本从 8 增到 16。对整波分层重采样，复用 Put p95 B−A 的 95% 区间为 [−293.82, 359.58] ms，p99 为 [−293.96, 359.61] ms。B 消除本轮节流，仍出现数百毫秒慢波。核对 `/home/worktrees/kyrmeta29/budget15/quota-summary.json` SHA-256 `983ad1ad033456586cbf8b5b6eebd512f08a8082eccbea5d8a790a1e7b133e8e` 后，可用 `python3 summarize-quota.py` 复算，`aggregate.json` 为 `adb7d38792d3aa36c04bcb56ee05907512c226783a4ac2e0cfe8707ca896fb95`。[CPU 配额对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#current-catalog-cpu-ab)

### WAL 写锁与调度

独立诊断 `wal12` 完成 640/640 次 4 MiB 写入及正确性验证。在安装的 PostgreSQL 16 二进制中，`XLogFlush` 调用 `LWLockAcquireOrWait` 来取得 WAL 写锁。在该调用返回等待路径时记录区间，并在同一会话对齐 WAL flush 和内核调度。复用客户端时元戎 Put p50/p95 为 35.070/70.160 ms，Mooncake 为 16.475/22.894 ms，元戎锁等待 p50/p95 为 14.586/42.112 ms。

- 最慢元戎首波 Put 为 480.925 ms。WAL flush 437.684 ms，其中锁等待 402.979 ms，其他会话在其 WAL flush 期间执行的 fdatasync 与该 WAL 窗口并集重叠 402.097 ms。就绪等待 CPU 为 0.042 ms，SDK 写入 10.521 ms。
- 最慢元戎复用 Put 为 534.670 ms。WAL flush 511.737 ms，锁等待 501.640 ms，与其他会话 fdatasync 重叠 411.886 ms，就绪等待 CPU 为 0.039 ms，SDK 写入 10.690 ms。另一复用请求无同 PID fdatasync，仍等待写锁 513.302 ms。

这些时段有嵌套。该证据说明请求的直接等待是 WAL 写锁，其持有人为何刷盘较慢仍要结合其他进程和宿主。天梯 `/home/worktrees/kyrmeta29/wal12` 可执行 `python3 analyze.py trace` 和 `python3 replay-peer-fsync.py`。分析 SHA-256 分别为 `721ebe27b807f97034c08607d53202f444ec249629ab482c8ef91fb4a1596ef0`、`10d2afd67d871effe08c5fa19fb3bd33bf75801d0f5e372f6abf4bb2a747d983`。[WAL 写锁与 CPU 分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#current-cache-wal-lock)

### 写入代码与同步组提交的分离对照

天梯 `write17` 固定四实例、每侧 8 CPU 和 24 GiB。元戎目录与服务 CPU 分配为 2+6。按 A–B–C–C–B–A 依次运行。A 是当前 PR `08c0494`，B 为只合并首批写入意图并去掉 Go 载荷复制的 `b91b051`，C 使用同一代码将 PostgreSQL `commit_delay` 从 0 改为 1,400 微秒。三组均设 `commit_siblings=1`，保留 fdatasync、同步提交、fsync 和 full-page writes。每段的每个公开接口跑 10 个交替后端试次，测 C1/C8 的首波和复用波。原始样本 4,320/4,320 正确，临时后端退出。B 的 55 项 race 测试通过，含 14 个真实 PostgreSQL 用例。

| 四实例、并发 8、复用 | A 当前 PR | B 仅代码 | C 代码 + 组提交 |
| --- | ---: | ---: | ---: |
| 元戎 4 MiB Put p50 / p95 · ms | 34.731 / 78.430 | 25.565 / 34.229 | 24.580 / 30.347 |
| Mooncake 4 MiB Put p50 / p95 · ms | 14.549 / 19.855 | 13.471 / 18.002 | 13.652 / 17.052 |
| Put 吞吐 · 元戎 / Mooncake MiB/s | 856.6 / 1,847.3 | 1,155.4 / 1,916.3 | 1,168.3 / 2,006.7 |
| 范围读 p95 · 元戎 / Mooncake ms | 6.927 / 29.590 | 13.960 / 30.159 | 6.691 / 32.277 |
| 目录 WAL 同步次数 · 两个完整观测窗口 | 842 | 683 | 532 |

对 20 组并发波按顺序分层重采样，元戎复用 Put p95 B−A 的 95% 区间为 [−50.08, −7.19] ms，C−B 为 [−16.85, 2.44] ms。写入代码的收益在本次可复现，附加组提交对延迟的影响仍有不确定性。C1 复用 Put 的元戎 p50 为 28.17→21.72→21.34 ms，仍高于同期 Mooncake 的 8.19 / 8.27 / 8.68 ms。节点在测量窗口有 Kubernetes 磁盘压力和后台写入，未获得与个别请求的关联。

`/home/worktrees/kyrmeta29/write17/group-commit.json` SHA-256 为 `9995df5c28072fb329e3fba7f752c65526796575628a76933dc89789aa4cd072`。在原目录执行 `python3 summarize-write17.py`，汇总 SHA-256 为 `97f06ab98e474860d38c8ab3826ae63a01d2f007783a943c91ef7d0a0e21d07d`。候选已推到 `yche/codex/yuanrong-pr300-write-screen`。[调参对照及部署记录](https://yche.me/ops/kasandbox-pr258-split-20261129.html#current-write-commit-screen)

### 读写合并候选的四实例复跑

天梯 `rw19` 按 A–B–B–A 对比 `08c0494` 与 `8fd714b`。每侧部署四个存储实例、12 GiB 载荷容量、8 CPU、24 GiB 服务内存。元戎目录与 SDK 服务分别限 2 和 6 CPU。保留同步提交与 fdatasync，关闭压缩和可选载荷校验。每轮固定五类请求、十个试次、并发 1/8 及首波和复用。7,200/7,200 完成正确性校验。读写样本逐字节比对，写后读回在计时区间外。Size 校验返回长度。候选 57 项 race 通过，其中 15 项使用真实 PostgreSQL。两侧临时部署均已退出。

| 四实例并发 8 复用，p50 / p95 / p99 ms | 元戎 A | 元戎 B | B 窗口 Mooncake |
| --- | ---: | ---: | ---: |
| 4 MiB Blob.Put | 34.41 / 893.76 / 1,038.72 | 24.04 / 54.22 / 55.72 | 13.51 / 17.29 / 17.96 |
| 4 MiB Blob.WriteTo | 10.02 / 12.73 / 14.98 | 8.97 / 12.09 / 13.00 | 12.11 / 19.67 / 21.89 |
| 4 MiB 范围读 | 4.38 / 6.68 / 7.29 | 5.02 / 7.08 / 7.35 | 21.36 / 31.03 / 34.01 |
| 16 MiB 文件 Store | 52.95 / 59.67 / 61.13 | 46.53 / 52.92 / 54.54 | 66.64 / 85.09 / 88.30 |
| Size | 1.674 / 2.318 / 12.831 | 0.683 / 0.894 / 0.975 | 0.004 / 0.006 / 0.022 |

复用 Put 中位数 B−A 的 95% 区间为 [−11.81, −7.73] ms，p95 区间为 [−1,009.12, 15.82] ms。A 窗口 Mooncake 同样出现慢波。四个完整窗口累计目录 WAL 同步由 1,661 降至 1,359。B 的 4 MiB Put 吞吐为 1,204 MiB/s，Mooncake 为 1,987 MiB/s。B 只改动 PR 已有的 11 个文件，整体仍为 29 个文件。六个优化提交保留在 `yche/codex/yuanrong-pr300-read-write`。同一版本的真实 Guest 性能需单独复跑。

在 `/home/worktrees/kyrmeta29/rw19` 运行 `python3 summarize-combined.py` 可复算四腿汇总。原始组合收据 `combined.json` SHA-256 为 `15333846dfe1d165652d721443820a0e5913edc5bba8e7fb9dfc54bb01402d87`，汇总 `aggregate.json` 为 `5f798d567fb14d6e57919e533b8d0518ba7e1451b7f4054a49deae6261ea8396`。[配对图表](https://yche.me/ops/kasandbox-pr258-split-20261129.html#current-read-write-abba)

### SDK 本地共享内存写入四阶段

天梯 `sdk20` 固定 `08c0494`、四实例、并发 8。通过同一请求的 Go SDK 窗口、原生线程和时钟偏移对齐 192 次元戎 4 MiB 写入。384 个 API 样本全部完成正确性验证。每波 96 个元戎样本，单位 ms。

| 阶段 | 首波 p50 / p95 | 复用 p50 / p95 |
| --- | ---: | ---: |
| worker 分配共享缓冲区 | 0.563 / 1.290 | 0.653 / 1.888 |
| SDK 映射缓冲区 | 0.009 / 0.049 | 0.008 / 0.022 |
| SDK 复制载荷至共享缓冲区 | 6.583 / 37.656 | 6.179 / 16.497 |
| worker 发布 | 0.770 / 2.130 | 0.875 / 1.326 |
| SDK 写载荷总耗时 | 8.076 / 42.135 | 7.811 / 19.677 |

复制阶段计墙钟，缺页与调度影响包含在内。这批写入使用共享内存交付，仍从调用方缓冲区复制到共享区一次。双客户端夹具在创建缓冲区、写入及丢弃后都看到对象不存在。显式发布后另一客户端读回 4 MiB 并逐字节比对通过。此检查覆盖提前准备缓冲区的可见性，存储的持久意图仍必须先于 SDK 发布。

脚本及本次产物在 `/home/worktrees/kyrmeta29/sdk20`。可用 `measure.py`、`prepare-probes.py`、`probe-create.cpp` 和同目录探针对照复跑。复用时须先部署一个新的隔离范围并核对 SDK ELF。脱敏数值收据 `sdk-phases.json` SHA-256 为 `c8b40dd47b0ac58ae29c41ea69b009eab4d174d83ad417974d5fd26b10fd58f0`。[SDK 分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#current-sdk-local-put-phases)

同一版本在节点解除磁盘压力后另取 384 个 API 样本，匹配 192 次写入。首波复制墙钟 p50/p95 为 7.499/10.155 ms，线程离 CPU 为 0/0.033 ms。复用为 6.929/8.596 ms，其中线程在 CPU 上 p50 6.847 ms，离 CPU p50/p95 为 0.003/0.225 ms。两波缺页次数的 p50 和 p95 均为 1,025。当前取证计入探针开销，且未区分缺页落在输入或共享页。探针的 112 条警告均为删除未建立的离 CPU 计数项，未检测到丢失事件，调用数和四层区间全部核对通过。天梯 `/home/worktrees/kyrmeta29/copy24/copy-cpu-faults.json` SHA-256 为 `6e597464dd7a5ba8dea17daaeb26eb3a06b5c7df671ef7950dde8ab377223322`。

天梯 `copy28` 按 SDK 内实际复制函数的源和目标地址范围，核对调用线程的每次页故障。192 次 4 MiB 写入中，每次均为目标共享缓冲区 1,025 个、源 0、其他地址 0。修正前的 `copy26` 因 C++ 隐藏返回指针导致范围识别失败，保留原始记录。修正版按固定 ELF 反汇编和内核 BTF 核对参数，192 次均匹配 Go 调用区间，无观测丢事件。证据 `copy-fault-addresses.json` SHA-256 `0eaa9303107bec3589bd8cf97924efa0d85ef6851218b2f3e9bc80b280a5812a`。

天梯 `prefault27-retry` 对四 worker 分配固定资源，按单步 Set、两段式 Create/Copy/Set、复制前用 MADV_POPULATE_WRITE、反序返回原配置，共 648 次写入逐字节正确。并发 8 的两段式基线为 3.481/4.347 ms，预填充为 3.864/4.629 ms。预填充的 p50 为 0.296 ms，含在总耗时。持续复用客户端时两段式基线复制的缺页 p95 已为 1，这个分组用于衡量热页额外成本。收据 `prefault.json` SHA-256 `ea0bbbf4c437238363784201556973927f2cac9efe1d47f43a6428896cd8f22b`。

### 对象行与首批写入意图一次提交

`e7ccee6` 将对象行和首批上传意图放进同一个同步提交。目录确认意图持久化后，适配层才调用 SDK 发布。候选通过 59 项 race 测试，其中 16 项连接真实 PostgreSQL。首次配对只完成 A，随后构建因为历史 SDK 路径缺失而中止。使用完整 SHA-256 匹配的 SDK、worker 和 coordinator 重建隔离的依赖目录，`ldd -r` 全部通过。初次不完整的运行保留在 `admit21`。

`admit22` 在 `DiskPressure=False` 后执行完整 A–B–B–A，A 为 `8fd714b`，4,320/4,320 样本正确，两侧临时实例均已退出。四实例并发 8 复用，p50/p95 单位 ms。

| 场景 | 元戎 A | 元戎 B | 同期 Mooncake |
| --- | ---: | ---: | ---: |
| 4 MiB Blob.Put | 25.423 / 36.057 | 20.541 / 140.008 | 13.567 / 16.330 |
| 4 MiB 范围读 | 4.622 / 6.964 | 4.378 / 6.633 | 21.420 / 30.132 |
| 16 MiB 文件 Store | 49.003 / 60.333 | 42.742 / 47.394 | 67.544 / 82.358 |

WAL 同步次数由 1,373 降至 1,021。复用 Put 中位数 B−A 的 95% 区间为 [−7.00, −2.45] ms，p95 区间为 [−13.38, 159.37] ms。B 的 7 个 ≥150 ms 样本集中在一轮。B 的 Put 吞吐为 1,359.27 MiB/s，仍低于同期 Mooncake 的 2,100.75 MiB/s。

`/home/worktrees/kyrmeta29/admit22/admission.json` SHA-256 为 `487f759afd56c2e7ba12654c0e7ff721f593d4ec7ff8b887c6a66e994e46a645`。在该目录执行 `python3 summarize-admission.py` 可复算，结果 SHA-256 为 `ea156bec077d41cde8671adbc3c2827d077090382b2d68fdc2e2374c53d0ce82`。[读写对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#current-object-admission-abba)

### worker 启动时预填充共享区

`worker-populate30` 固定 KAS `e7ccee6`、同 SDK 和四实例。按 A–B–B–A 每轮重新部署。唯一的 A/B 配置差值是元戎 `--shared_memory_populate`。都显式传入 `--arena_per_tenant=1` 和 `--enable_fallocate=false`。2,592/2,592 完成正确性校验。下面每格 96 个并发 8、复用样本，单位 ms。

| 场景 | 元戎默认 p50 / p95 | 元戎预填充 p50 / p95 | 同期 Mooncake p50 / p95 |
| --- | ---: | ---: | ---: |
| 4 MiB Put | 22.137 / 31.584 | 20.539 / 24.444 | 18.992 / 24.781 |
| 4 MiB 范围读 | 4.251 / 6.524 | 6.406 / 14.620 | 24.765 / 32.636 |
| 16 MiB 文件 Store | 46.031 / 52.813 | 44.816 / 52.565 | 84.168 / 1,440.216 |

Put 吞吐为元戎默认 1,269.44、预填充 1,424.09、同期 Mooncake 1,516.68 MiB/s。复用 Put 的 p95 B−A 的 95% 区间为 [−10.08, −1.58] ms，首波区间 [−3.43, 1.67] ms。就绪时元戎 cgroup 内存由 0.56 GiB 升至约 12.62 GiB，部署时间从约 29 秒升至 37 秒。范围读尾延迟上升，保留默认配置。收据 `worker-populate.json` SHA-256 为 `779830344aceb46f9e000f40d1558bb8c78251b014f9da3200b5259422087335`，用同目录 `summarize.py` 复算的 `aggregate.json` SHA-256 为 `87a0b989cf07c1f108e27274a224d0ce607e164d623f328befe1cdf1c1426961`。

### 共享缓冲区准备与目录提交并行

天梯 `overlap33` 以 `e7ccee6` 为 A，`e2d4e98` 为 B，固定四实例、8 CPU、24 GiB 和每侧 12 GiB 载荷。元戎目录/服务限 2/6 CPU，PostgreSQL 同步提交和 fdatasync，关闭两侧压缩及可选载荷校验。4,320/4,320 正确。候选允许 4 MiB 单分片在目录事务期间准备 SDK 缓冲，提交确认后才发布，单客户端未发布载荷上限 64 MiB。60 项 race 通过，含 16 项真实 PostgreSQL，带元戎标签的 native race 通过。

| 并发 8 复用 · p50/p95 ms | 元戎 A | 元戎 B | B 窗口 Mooncake |
| --- | ---: | ---: | ---: |
| 4 MiB Put | 21.569 / 26.071 | 16.521 / 21.000 | 13.141 / 17.223 |
| 4 MiB 范围读 | 4.427 / 6.640 | 4.582 / 6.788 | 22.531 / 31.942 |
| 16 MiB 文件 Store | 44.509 / 51.636 | 43.683 / 48.846 | 62.425 / 90.726 |

Put 吞吐从 1,321.36 提升到 1,663.20 MiB/s，同期 Mooncake 为 2,001.25 MiB/s。复用 Put p50/p95 的 B−A 差值 95% 区间分别为 [−6.44, −2.53] 和 [−6.50, −3.53] ms。首波的 p95 仍有长尾，差值区间跨零。临时目录及数据端进程已退出。

`admission.json` SHA-256 为 `7007cf6218fdc26b939b926187dda8720b72a637d6e299fc08e9129ec3e6be1e`。在 `/home/worktrees/kyrmeta29/overlap33` 运行 `python3 summarize.py` 可复算，汇总 SHA-256 为 `24be410c933ffe603091c6994183e5b93b54aba3b7404863ebfa12f90125af4d`。[配对结果](https://yche.me/ops/kasandbox-pr258-split-20261129.html#current-write-preparation-overlap)

### Guest 对照的校验与快照长尾分段

`gion35` 使用同一 Orchestrator ELF 对照两个后端。它由 runtime `e9ae55e` 和 KAS `e2d4e98` 构建，应用层在两侧显式使用 `COMPRESS_ENABLED=false`。同版本的两个未压缩 `StoreFile` 分支都不计算整文件载荷 SHA-256。启用压缩时，两边才进入同一个计算 SHA-256 的压缩上传函数。元戎另外设置 `YR_PART_CHECKSUM=none`。目录绑定使用的 manifest SHA-256 和 Guest 读回正确性校验继续保留。[对照配置](https://yche.me/ops/kasandbox-pr258-split-20261129.html#current-comparison-checksums)

在天梯 `/home/worktrees/kyrmeta29/guest35` 执行以下命令。只有完成计划的配对回合且运行成功才生成正式分段。每对通过 SDK 样本与日志关联同一个快照 RPC，保留两个后端的日志 SHA-256。日志间隔用来划分快照生成、进入恢复、envd 就绪和 RPC 返回这几个窗口。就绪至返回包含同步上传和其他控制流程，不能当作存储调用本身。

```sh
python3 checkpoint-tail.py .   /home/worktrees/kas-owned-yr-guest-20261129/run-01/runtime/data
```

`checkpoint-tail.py` SHA-256 为 `283d48b28716cb2bee78cf73b1950823780cddc8032ebaca9cb1d1bd2f047734`。

### 候选四实例 Put 剩余耗时

天梯 `overlap39` 固定 `e2d4e98`、4 实例、并发 8 与 2+6 CPU。640 次正确写入，元戎 320 次均走共享缓冲区准备路径。复用 Put p50/p95 为元戎 17.088/22.657 ms，Mooncake 16.491/25.042 ms。元戎的目录意图确认、SDK 准备、SDK 载荷发布、SDK manifest 写、目录 generation 发布 p50 依次为 8.550、5.561、0.863、0.730、5.643 ms。准备 p50 中有 5.508 ms 与意图确认并行。目录 SQL 合计 14.930/20.407 ms。

同请求最慢复用 Put 为 282.436 ms。按 SDK PID、请求序号和 PostgreSQL 会话 PID 关联，267.498 ms 在其 WAL flush 中，267.081 ms 与另外会话的 4 次 fdatasync 重叠。首波最慢 Put 为 365.879 ms，WAL 345.751 ms、其他会话 fdatasync 重叠 345.240 ms。两个后端、客户端和目录无新增 CPU 额度节流。该轮为分段诊断，配对性能采用无插桩 `overlap33`。

`analysis.json` SHA-256 为 `ab4511e1eb253ff11d18d7264fd57a06376293d4a717eaea6f009123942e8c98`，`trace/wal.jsonl` 为 `7be73d6e2d31a056d8707992418c76f4fd143f80f938ce0d801b6aa728e4c2df`，`trace/results/samples.jsonl` 为 `7ec4c63cedae88d8b0d2757975bf5e16d7355e02b8c3b2b9f7fc4fe2c8813a70`。两个控制器、10 个数据角色和 PostgreSQL 均退出。[写入分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-write-wal)

### 同句目录登记的四轮对照

天梯 `admission41` 按 A–B–B–A 对照 `e2d4e98` 与 `2538b30`。每侧 4 个实例、8 CPU、24 GiB、12 GiB 载荷容量，目录与原生服务分配 2/6 CPU。两边关闭压缩及可选载荷校验，目录同步提交和 fdatasync 保持开启。4,320/4,320 正确。Go 1.25.4 的 60 项 race 测试全部通过，其中 16 项使用真实 PostgreSQL，带元戎标签的 native race 也通过。两个新增候选提交只修改原 PR 的 3 个目录文件。

| 并发 8 复用 · p50 / p95 ms | 元戎 A | 元戎 B | B 窗口 Mooncake |
| --- | ---: | ---: | ---: |
| 4 MiB Put | 15.848 / 22.727 | 16.215 / 20.398 | 13.858 / 18.055 |
| 4 MiB 范围读 | 4.471 / 6.717 | 4.937 / 6.868 | 21.863 / 30.536 |
| 16 MiB 文件写 | 44.225 / 51.937 | 45.472 / 57.736 | 69.860 / 78.239 |

复用 Put 的候选−基线配对 95% 区间为 p50 [−2.13, 2.17] ms、p95 [−3.51, 2.25] ms。候选 C8 首波 Put 的 p99 为 397.891 ms，8 次慢请求来自同一波。候选复用文件写有另一个 8 请求慢波，p99 为 400.592 ms，同期 Mooncake 为 79.466 ms。两个完整窗口 WAL 同步次数 A 1,019、B 966，总耗时 A 2.920 s、B 4.351 s。候选保留在独立分支。

`aggregate.json` SHA-256 为 `a6db66747a585e6e2b855b024cd4e2696762e1cf80e2cdd1614fb3157eda2fec`，`admission.json` 为 `54826cd1271808ba6da94af7eba917c003719dd3a16167440834ec1c5c85ba6f`。[四轮结果](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-joint-admission)

## 同一候选的 WAL 同步方式对照

天梯 /home/worktrees/kyrmeta29/wal46 使用同一 e2d4e98，顺序为 fdatasync、open_datasync、open_datasync、fdatasync。两侧 4 个数据实例，各 12 GiB 数据容量、8 CPU、24 GiB 内存。元戎端 PostgreSQL 占总预算内 2 CPU。同步提交、fsync 和 full_page_writes 保持开启。4,320 个样本全部通过，数据角色和临时 PostgreSQL 退出。读写每个并发 1 的统计有 20 次，并发 8 有 160 次。

复用客户端的 4 MiB Put 在并发 1 下 p50 / p95 为 13.81 / 17.54 → 13.00 / 15.08 ms，同期 Mooncake 为 7.92 / 18.64 ms。并发 8 为 15.36 / 19.42 → 16.49 / 22.73 ms，Mooncake 为 13.05 / 16.23 ms。第三轮的第 5 个复用波次，8 个元戎并发请求均超过 150 ms，合并后 p99 为 380.02 ms。对应的 p95 差值配对区间为 [−0.68, 362.11] ms。四实例并发 8 的 4 MiB 范围读及 16 MiB 文件写两种设置均优于各自同轮 Mooncake。

A 两窗口共 1,022 次单独的 WAL 同步。B 将同步计入写调用，额外同步数为 0，写调用用时分别为 1,357.472 和 1,405.835 ms。现有遥测不能按请求分配 W46 的 WAL 写等待。这 8 个慢请求均在北京时间 03:38:56.008 发起，在 03:38:56.384–03:38:56.388 返回。PostgreSQL 日志的定时 checkpoint 覆盖 03:38:24.105–03:40:49.017，累计同步阶段 14 ms，记录证实时间重叠，缺少请求对应的刷盘归因。该对照尚不足以支持采用 open_datasync 提升并发 8 写入。

在验证目录执行 python3 summarize.py 可重算。wal-methods.json SHA-256 为 191ac934fb81b2ea2b2d40ff57b03a3736ac7e636bd864c875e01a059e46c5fb，aggregate.json 为 8a94be6e342dc068e018b7b61a9662efb62963e22738346d9334be241138960f，backend-exit.json 为 0001589848adca57ca2d637270da5555b9471ef29002bdd37f6608d7c5603d82。[四轮对照与关键配置](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-wal-sync-method)

## 写会话合并解锁的四轮对照

候选 ef9eeb1 基于 e2d4e98，只修改 catalog/session.go 和 catalog/catalog_test.go。在普通写会话关闭时，CASE 表达式确认对象锁由同一连接释放以后才解命名空间共享锁。异常连接从池中丢弃。两次持久目录写、fdatasync、SDK 版本和共享内存数据路径保持原语义。61 项 race 测试通过，其中 17 项使用真实 PostgreSQL，另通过原生 SDK race 测试。功能收据 postgres-summary.json SHA-256 为 5d52361ef03638b2294abca1422fabad03b83e865687ab07b3317273c2280c3f。

在天梯 /home/worktrees/kyrmeta29/unlock47 运行，四实例、每侧 12 GiB、8 CPU、24 GiB，元戎 2 CPU 给 PostgreSQL。A–B–B–A 共 4,320 个样本正确。复用 4 MiB Put 并发 1 的元戎 p50 / p95 13.85 / 16.65 → 12.56 / 15.30 ms，Mooncake 为 7.92 / 9.33 ms。并发 8 为 16.30 / 21.83 → 16.59 / 20.55 ms，Mooncake 为 13.59 / 20.42 ms。首波并发 8 的候选 p99 达 343.83 ms，Mooncake 为 76.33 ms。

第 3 轮的 8 个慢请求发生在 03:55:19.991–03:55:20.338。该目录的 timed checkpoint 日志为 03:54:40.688–03:57:02.050，记录独立同步阶段为 37 ms。慢波与 checkpoint 时间重叠，现有数据不能确定请求被哪个阶段阻塞。

在该目录运行 python3 summarize.py 重算。aggregate.json SHA-256 为 6bf51101e317a475cd614d739b36627cc845a25712abc75ddf04d12ee84ae5f1，admission.json 为 390b3ddaf552632f2074660c5615d875a78dfd48dd67ef53d41d70333cdd1422，后端及 PG 的退出收据为 0001589848adca57ca2d637270da5555b9471ef29002bdd37f6608d7c5603d82。[部署与性能对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-catalog-unlock)

四实例单并发另取 /home/worktrees/kyrmeta29/close-trace48 的独立插桩。A、B 每边各 80 个正确样本，两侧均为首波 20 和复用 20。A、B 复用时 Close 的 p50/p95 分别为 0.447/0.509 和 0.277/0.315 ms。B 复用 SDK 准备为 9.410/9.756 ms，意图确认后剩余等待为 5.569/6.677 ms，目录发布为 4.664/5.756 ms。目录发布内的 WAL flush 为 2.729/3.656 ms。B 窗口端到端 p50/p95 为元戎 16.481/18.011 ms、Mooncake 8.443/9.339 ms。准备与意图登记并行，分位数不能直接相加。

  close-phases.json SHA-256 为 09f8d9e0aea7b71aaa661e4e0f7f347c798aa05bd76e3221cffbac0df0fdb87c。在原目录执行 python3 reduce.py 可校验两个确切链接版本、退出收据和阶段计数。两个诊断窗口中的临时后端与 PostgreSQL 均已退出。[单并发分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-catalog-unlock-phases)

## 4 MiB 共享缓冲的原生复制方式

天梯 sdkcopy49 和 sdksplit50 都链接归档 SDK SHA-256 8f9900b31244e22d7a9fde27c2a51abddd8a2894337eeabe0b6ba43d3785a98c。用相同 C++ Create → MemoryCopy → Set 序列，先后顺序 A–B–B–A，交替执行单并发与并发 8。每组 1,116 次 4 MiB 写入完整读回，全部逐字节正确。采集同一请求的 worker Create、SHM 映射查找以及复制耗时。两组均在结束后停止临时后端和 PostgreSQL。

sdkcopy49 的两个配置均固定 2 个 SDK 复制线程，仅把 CLIENT_MEMCOPY_PARALLEL_THRESHOLD 由 33554432 调到 1048576。复用并发 1 的 copy p50 / p95 从 2.417 / 8.622 降到 1.301 / 3.281 ms，并发 8 从 1.964 / 8.146 降到 1.623 / 5.349 ms。KAS 的借用源指针开关与此 SDK 阈值关联。检查所测 SDK 的任务提交源码后保留这项保护，因为异常提交不保证全部已入队任务都被当前调用等待。

sdksplit50 固定 33554432，调用方最多启动两个辅助线程，每次预备写把共享缓冲区分为两段并在返回前等待。沿用 WLatch / UnWLatch 的缓冲版本与所有权检查。单并发复用样本中 60/60 走分段路径，参与对比的原生写 p50 / p95 从 3.973 / 10.355 降到 3.342 / 5.020 ms。并发 8 为 3.683 / 10.015 → 3.731 / 8.373 ms，129/480 个复用样本实际分段。该微测未加载 KAS Go 适配层或目录持久路径。

sdkcopy49 的 sdk-copy-comparison.json SHA-256 为 ef9e635ba6599a6699877ef87bd0a3dffd53663f61978e7b40e12fef5b309ca0，sdksplit50 的 sdk-split-comparison.json 为 991ee4781b98c4c9184554108678a1aaa6c7581dd374aacb08e5cba6cc87a00b。[共享缓冲复制阶段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#sdk-local-copy-modes)

## KAS 共享缓冲区分段复制的四轮对照

候选 a31a8c5 基于 ef9eeb1，仅在既有 CGo bridge 写路径为 4 MiB 的本地预备对象分两段复制。用 SDK WLatch / UnWLatch 保持缓冲区状态检查，两段均完成后返回，输入 Go 指针不跨 CGo 调用。进程最多启用 2 个辅助线程，超过名额时保持串行。61 项 race 测试含 17 项真实 PostgreSQL，原生 SDK race 另通过。

天梯 copy51 的 A–B–B–A 四实例实验共有 4,320 个正确样本，两侧数据容量 12 GiB、8 CPU、24 GiB，元戎目录持久设置保持同步提交和 fdatasync。复用 4 MiB Put 的并发 1 p50 由 13.96 降到 11.20 ms，Mooncake 7.78 ms。并发 8 p95 由 22.08 降到 19.76 ms，Mooncake 16.92 ms。两个改善对应 B−A 的 95% 区间 [−4.27, −1.95] 和 [−3.90, −0.42] ms。候选第 3 窗口首波有 5 个 Put 超过 150 ms，并发 8 首波 p99 为 346.08 ms。

aggregate.json SHA-256 为 b6e2aca88166e638efa5d01066fba54d9a380a59208aec5a5426d122d325a122，admission.json 为 dd65e79be425d24ccbcbfd77ae77e8f208ff260fe741139d4dddc035c6f6c87e。重算使用 python3 summarize.py。所有临时后端和 PostgreSQL 均退出。[完整缓存读写对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-joined-shm-copy)

天梯 copytrace52 给实际 KAS 构建加诊断覆盖层与 SDK uprobes。两个版本共 864 个正确样本，各 216 个元戎 Put。第一版按单个 Go 请求时间窗口找 worker Create，遇到同进程 goroutine 的重叠，随后改为在每个进程的请求波次内按原生线程配对。该映射匹配全部 432 次元戎准备写，候选 216 次均为分段复制。复用单并发串行复制 p50 8.922 ms，候选含写锁阶段 4.897 ms，SDK 准备 p50 为 9.704 → 5.659 ms。复用并发 8 的准备 p50 / p95 为 5.654 / 9.433 → 6.131 / 8.360 ms。actual-copy-phases.json SHA-256 为 b5df336946118609ac51e0788dc519322f2f35bc604a4cc4d4b844f791eb92a7，reduction-terminal 为 trace_reduction=0。两侧临时后端均退出，独立 API 性能仍以无插桩实验为准。[实际写路径分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-joined-shm-copy-phases)

## 同一 KAS 的 checkpoint 与 WAL 等待对照

天梯 catalog53 固定 a31a8c5，用四实例、等容量和 CPU 预算，按 30min、30s、30s、30min 切换仅作用于临时 PostgreSQL 的 checkpoint_timeout。持久化采用同步提交、fsync、full_page_writes 和 fdatasync。四轮 5,184 个样本全部正确，1,728 个 Put。两个低频窗口无 checkpoint，两个高频窗口各开始 4 次、5 次，186 个元戎 Put 与 checkpoint 重叠。高频 WAL 数据量合计 17.00 MB，低频合计 5.78 MB。

探针在 XLogFlush 内记录 PostgreSQL 16.15 的 LWLockAcquireOrWait。目标二进制的反汇编中，该函数在 XLogFlush 仅调用一次，参数为 WALWriteLock。Go pgx 查询日志包含实际 PG 后端 PID，用两端时钟锚点关联。单并发低频最慢复用 Put 为 194.399 ms，本会话两段 fdatasync 81.675 与 104.747 ms。高频最慢单并发首波为 287.225 ms，本会话刷盘 81.340 与 190.278 ms。并发 8 高频最大首波 43.464 ms，登记等待 WAL 写锁 13.197 ms，13.102 ms 与其他会话 fdatasync 重叠，直接观测的 checkpoint pwrite64 仅重叠 0.021 ms。后者是 syscall 重叠，不代表块层内部排队。

低频 / 高频并发 8 元戎复用 p95 为 19.427 / 20.532 ms，Mooncake 为 23.701 / 20.230 ms。切换频率没有消除长尾。checkpoint 持续区间用 PG 日志与探针对账，begin 打印和 entry 保存是两次时钟读数，去重后 PID 与相邻进入时钟误差小于 10 µs。checkpoint-comparison.json SHA-256 为 e01049e4cfeed680e025425f4d2483b51a058b0f85e4a6036f960894038c3186，checkpoint-phases.json 为 e2100f9fab1d28cd41d7176a402dac7bc19fc8bb801e18f05d030af40f9a397e。在原目录执行 python3 reduce.py 可复算，临时 PostgreSQL 已退出。[阶段与对照图表](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-checkpoint-wal)

## 目录表 HOT 更新与 WAL 写量

天梯 `/home/worktrees/kyrmeta29/catalog54` 固定 `a31a8c5`，在同一四实例部署中依次用四个独立空数据库测试 `objects` 与 `uploads` 的 `fillfactor` 100、75、75、100。全程保持同步提交、`fdatasync`、`fsync`、`full_page_writes`，两个后端的资源及输入一致，四轮无 checkpoint。4,320 个样本全部读回正确，数据进程和临时 PostgreSQL 已退出。

100 到 75 时，两个窗口 WAL 总字节为 4,535,908 → 3,908,950，减少 13.8%。`objects` 的 HOT 更新为 1,242/1,472 → 1,472/1,472。单并发复用 4 MiB Put p50 / p95 为 12.28 / 14.68 → 10.97 / 13.13 ms，同期 Mooncake 8.41 / 9.19 ms。并发 8 为 16.37 / 20.43 → 15.73 / 19.69 ms，同期 Mooncake 13.06 / 16.71 ms。候选相对基线仅单并发复用 p50 的 95% 区间落在零以下。产品表布局沿用默认值。

`admission.json` SHA-256 为 `f5dab54ddaec72d170b791ff0d718ada8533a010bcf30423ab765881d2358991`，`aggregate.json` 为 `968b5ab7985dbf69be1c2b554c0a6601a3292ca2c3f4a3bd911ea39e0dd21fa1`。在原目录用 `python3 summarize.py` 复算。[配对数据与 ECharts](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-catalog-fillfactor)

## WAL 扇区与块设备时间

天梯 `/home/worktrees/kyrmeta29/catalog55` 固定同一构建，与四实例 Mooncake 共 1,296 次正确 4 MiB Put。窗口内无 checkpoint。Linux 块层探针的兼容写法为直接使用字符串字段 `args.rwbs`。以设备、扇区、长度、请求类型匹配 issue 和 complete，排除无法唯一匹配的 65 个零扇区记录。4,162 个有效块请求中的 767 个同步写完全落入实验结束后核对的 WAL 文件物理扇区。对照用设备映射与分区偏移由 `wal-extent-receipt.txt` 保留。

710 个 `XLogFlush` 内可关联到同会话的 `fdatasync`，p50 / p95 为 2.406 / 5.184 ms。最慢一笔刷盘 8.300 ms，其中 8.174 ms 与同 WAL 文件物理区间内写请求的 issue → complete 重叠，可见的写入队时间合计 0.033 ms。该轮没有复现上一轮单并发 194–287 ms Put 长尾，设备上最长的 168.896 ms 请求落在 WAL 外且和目录的 fdatasync 无重叠。

在原目录可复算并检查收据。

```sh
python3 reduce-device.py | cmp - device-phases.json
python3 reduce-extents.py | cmp - wal-device-extents.json
```

`device-phases.json` SHA-256 为 `bf7e36ab9f754503be0a9d2758160a6bc7c28cd2dfe3e950c2e1bffd1eeb0ba5`，`wal-device-extents.json` 为 `8eef0d96a5b50278b48f693f0b30ac8a3884b45a3006fd621828c73d3749b061`。临时后端和 PostgreSQL 均退出。[设备取证](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-catalog-block-device)

### 扩展追踪的 OOM 前诊断

天梯 `/home/worktrees/kyrmeta29/catalog56` 把 144 次每配置试验放在同一 8 GiB 客户端 cgroup。该轮记录 5,184 个样本，4,008 个成功，1,176 个失败。内核日志确认客户端 cgroup 有 159 次 OOM kill。首次 OOM 的 cgroup 统计包含约 7.16 GiB shmem 和 0.81 GiB anon。两个后端、临时 PostgreSQL 和客户端 cgroup 均已退出。该轮整体未通过验收。

在首个 OOM 约 446 秒前，元戎同一单并发试次的首波和复用请求分别耗时 154.552 / 177.054 ms，均读回正确。同一 PG PID 在登记、发布中各调用一次 `fdatasync`。首波用时 63.293 / 76.272 ms，复用为 85.132 / 84.524 ms。四次刷盘期间均有 `/home` 上该 WAL 文件之外的设备写入。复用登记的 WAL 请求约在刷盘开始后 44.344 ms 才下发，随后 40.702 ms 完成。已匹配到的所有写入队窗口合计 0.090 ms。根分区与 swap 写入未与这四次重叠。请求关联使用同一会话 PID 和 Go 阶段时间，校准来自同一机器同一启动的 journal 时间锚点，与上轮时间偏移差 2.016 µs。

PostgreSQL 关闭后重用了 WAL 段名。用 inode、大小、创建时间以及所有物理区间复核，旧文件映射可在新段名下完整找回。在原目录运行 `python3 reduce-rejected-early.py | cmp - rejected-early-evidence.json` 复算。证据 SHA-256 为 `3777d2e52aff7d861fb65263162347dc986dbfb764d25ad8157b3f25b8b7b9b9`。[同盘尾延迟区间](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-catalog-shared-device-tail)

## 组合候选的四实例 API 配对

天梯 `/home/worktrees/kyrmeta29/joint57` 固定两边各 4 个数据实例、12 GiB 载荷容量、8 CPU / 24 GiB，元戎目录占 2 CPU。A 为 `a31a8c5`，B 为 `c82f920`。B 保留两段共享缓冲复制，合入单语句目录登记。相对 A 只改 `catalog/postgres.go`、`catalog/session.go` 和 `catalog/catalog_test.go`。在 Go 1.25.4 下 61 项 race 通过，其中 17 项真实 PostgreSQL，原生 SDK 标签 race 另通过。全轮保持同步提交和 `fdatasync`，两侧压缩与可选载荷校验关闭。

A–B–B–A 四窗各 1,080 个样本，共 4,320 / 4,320 全部正确。目录及 10 个数据角色、2 个后端控制进程均退出。并发 8 复用 4 MiB Put 的 p50 / p95 为基线 14.42 / 17.99、候选 14.31 / 16.92、B 窗口 Mooncake 14.57 / 19.89 ms。候选吞吐 2,066 MiB/s，同期 Mooncake 1,997 MiB/s。候选相对基线的复用 p95 配对区间为 [−2.60, +1.52] ms。并发 1 复用 Put 仍为 10.48 / 12.85 对 8.12 / 9.59 ms。候选第 3 窗口第 6 个并发 8 首波有 7 笔超过 150 ms，该格 p99 为 174.55 / 76.64 ms。第 2 窗口第 7 个并发 8 文件写复用波有两笔超过 150 ms，合并格 p99 为 168.58 / 92.84 ms。

`python3 summarize.py | cmp - aggregate.json` 可重算。汇总 SHA-256 为 `7b429815ecd74589d87ac4d90a6214465153aaaec3a5e9ab5051c76e19b11ba4`，`admission.json` 为 `51ca15822bbe1671aa6a2616dcd246114a7e26e6910e208db3f7e250a8e4d30c`，`postgres-summary.json` 为 `b39c2924a7d415a429750b11ebae17e973ed321f044a74e7b2465580e402d8ff`。各窗主机 I/O 和 swap 计数收录在 `admission.json`。本轮完成缓存 API 验证，Guest 按报告中的对应构建独立核对。[配对结果及历史端到端](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-copy-and-admission)

## Worker 预填充与客户端 cgroup 计费

天梯 `/home/worktrees/kyrmeta29/populate58` 固定 `c82f920`，按默认、预填充、预填充、默认依次各新部署 4 个 worker 和 4 个 pool。每侧 8 CPU、24 GiB 服务内存、12 GiB 载荷容量，目录占 2 CPU。客户端 cgroup 限 8 GiB。两组元戎都设 `--arena_per_tenant=1`、`--enable_fallocate=false`，只切换 `--shared_memory_populate`。4,320/4,320 样本读回正确，四窗无客户端 OOM，四组临时后端和目录均退出。

每个窗口从 `memory.stat` 以 0.5 秒间隔采样客户端 shmem，另外核对内核 `memory.peak` 和 `memory.events`。默认、预填充的客户端 shmem 采样峰值分别为 3.59、0 GiB，总占用峰值为 5.07–5.14 对 1.47–1.60 GiB。服务组就绪占用从约 0.53 升至 12.58 GiB，就绪耗时从 28.10–28.27 升到 35.24–35.82 秒。

并发 8 复用 4 MiB Put p50 / p95 为元戎默认 15.19 / 19.32 ms、预填充 14.57 / 17.60 ms、同期 Mooncake 15.46 / 28.90 ms。元戎预填充减默认的 p95 在分层配对的 95% 区间为 [−4.16, +0.62] ms。单并发复用的 p95 为默认 24.42、预填充 118.61、同期 Mooncake 9.79 ms。预填充给共享页计费换了归属，实验没有观察到稳定的延迟改善。部署保持原默认。

`worker-populate.json` SHA-256 为 `687d050f15f686508e232dc44bb9d2dfef76c0d07104cfee08939b6922d9473a`，`aggregate.json` 为 `b9b289abf7003a65015160dc7ae62b81b5caf9fb35c184bf7aef04e33a9655de`。在原目录运行 `python3 summarize.py | cmp - aggregate.json` 可复算。[内存归属和延迟](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-populate-charge)

## 同一物理盘上的 WAL 换卷

天梯 `/home/worktrees/kyrmeta29/wal-volume60` 固定 `c82f920`，两侧各 4 个数据实例、8 CPU、24 GiB 服务内存和 12 GiB 载荷容量，元戎目录占 2 CPU。四窗依次用 `/home`、根卷、根卷、`/home`，仅新建目录的 WAL 文件位置不同。根卷用 `initdb --waldir`，PG 数据目录在 `/home`，两个逻辑卷均为 XFS 且共用 SATA SSD。`fdatasync`、`fsync`、同步提交和全页写保持开启。4,320 个正确读回，四窗后端和 PostgreSQL 均已退出。

并发 8 首波 4 MiB Put 的原卷 / 根卷 p95 为 40.87 / 35.90 ms，根卷窗口同期 Mooncake 28.37 ms。并发 8 复用 p95 为 19.47 / 20.35 ms，根卷同期 Mooncake 22.23 ms。两格根卷减原卷的配对差值区间分别为 [−59.03, +4.51] ms、[−24.87, +3.66] ms。根卷单并发复用 p50 / p95 为 12.44 / 95.80 ms，同期 Mooncake 8.78 / 9.02 ms。原卷的并发 8 复用吞吐 1,977 MiB/s，根卷 1,786 MiB/s，根卷窗口 Mooncake 1,692 MiB/s。正式部署沿用原卷。

`wal-volume.json` SHA-256 为 `91aa219d3b0fc0a36e3ea05c8a28d300ffa6a8e640c69efad3427d0302acbeb8`，`aggregate.json` 为 `570b3342601dca0c2e88baae5f80d557d17120a3271c722768f20edf1f20dc0d`。在原目录运行 `python3 summarize.py | cmp - aggregate.json` 可复算。[挂载与性能对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-wal-volume-placement)

## 单分片载荷和 manifest 并行

天梯 `/home/worktrees/kyrmeta29/manifest62` 以 `c82f920` 为 A、`26af8de` 为 B。两侧各 4 个数据实例、8 CPU、24 GiB 服务内存和 12 GiB 载荷容量，目录占元戎 2 CPU。四窗 A–B–B–A 保持同步提交和 `fdatasync`，关闭压缩与可选载荷校验。4,320 个样本全部读回正确，数据进程及 PostgreSQL 已退出。

B 只改两个文件。目录已持久确认时才启动两路 SDK 写入，两路均成功到达后才能切换 generation。回归覆盖串行、并行、确认丢失和两路各自的未知结果。61 项 race 通过，其中 17 项真实 PostgreSQL，原生 SDK 标签测试通过。

单并发复用 4 MiB Put p50/p95 为 A 12.11 / 92.97 ms、B 10.08 / 11.28 ms、同期 Mooncake 7.89 / 9.60 ms。B 相对 A 的 p50 差值区间 [−3.39, −0.81] ms，B 相对同期 Mooncake 为 [+1.66, +2.83] ms。并发 8 复用 p50/p95 为 B 13.95 / 21.03 ms、Mooncake 13.92 / 20.13 ms。同一第 3 窗的复用波次有 8 个 YR 请求超过 150 ms，B 的 p99 为 394.34 ms，Mooncake 为 44.16 ms。保留独立候选。

`aggregate.json` SHA-256 为 `646c3caefef8dbf961f013df2666451f3a4cf3e5b47917f26179cc163a6f3a8b`，`admission.json` 为 `4df24f01db0be9c4e7a1819a5de69b84a4fce9a8fe2095c1358d2735b1c01602`，`paired-mooncake.json` 为 `95d5ddabaf7466a1df29d3befc24bd7c64f1d3fba962f8afa88688c37412e122`。两份汇总分别用 `python3 summarize.py` 和 `python3 paired-mooncake.py .` 重算。同期配对区间在每个窗口内按执行先后分层重采样。[缓存性能与功能验证](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-parallel-manifest)

### 并发热写慢波的时间对账

第 3 窗第 5 个试次从 05:59:05.102699 到 05:59:05.497124（UTC+8）。4 个元戎端点的 8 个请求分别耗时 392.398–394.389 ms，发起时刻相差 0.080 ms，返回时刻相差 1.947 ms，全部读回正确。同试次 Mooncake 在 05:59:06.583347 开始，耗时 9.192–15.142 ms。

PostgreSQL 的定时 checkpoint 从 05:58:31.944 到 06:00:53.935，记录的写阶段 141.959 s、同步阶段 15 ms。慢波后约 21 ms 有一份 SDK 周期汇总，其中 Create 和 Publish RPC 最大值 2.236 与 1.391 ms。周期汇总未记录请求和进程 ID。这里确认了慢波跨端点以及与 checkpoint 的时间重叠，等待归属需要逐请求追踪。

证据收据位于天梯 `/home/worktrees/kyrmeta29/manifest62/tail-trial-3-5.json`，SHA-256 为 `eb7b3e71e74cff6b9c9455bda67d656cff5df83dd805f12a2bfc6da69f5f8ab7`，内部记录 API 样本、PG 日志和 SDK 周期日志的校验值。

### 逐请求核对并行、首次建连和 WAL 等待

天梯 `/home/worktrees/kyrmeta29/manifest64-trace` 对 `c82f920` 与 `26af8de` 做四窗分段。两侧各 4 个数据实例、12 GiB 载荷容量、8 CPU / 24 GiB，元戎目录占 2 CPU。PostgreSQL 保持 5 分钟 checkpoint、同步提交、fsync 和 fdatasync。临时 Go 诊断层核对源路径和提交，BPF 以 pgx 的后端 PID 匹配同请求的 `XLogFlush`、`LWLockAcquireOrWait` 和 `fdatasync`。全部 3,456 个样本读回正确，临时后端和 PostgreSQL 已退出。

元戎 1,728 个样本都走共享缓冲区准备路径。并行版载荷发布与 manifest 写区间有 818/864 次相交，串行版为 0/864。并发 1 复用时，确认后至两路写完的 p50 / p95 从 2.688 / 4.212 降至 1.310 / 1.533 ms。并发 8 首波的并行版目录登记为 19.168 / 26.552 ms，其中实际建连为 3.442 / 15.070 ms。在复用波没有观察到重新建连。该轮测量用于阶段归因，API 验收见无探针对照。

并行版第 3 窗第 22 个试次的首波有 8 个慢请求，耗时 210.105–217.763 ms。最慢样本登记 207.185 ms，其中 WAL 写锁等待 182.992 ms，记录到的其他会话 fdatasync 与该段重叠 4.510 ms，确认后至两路写完为 0.879 ms。此波与一个在观测窗口末仍运行的 checkpoint 相交，现有探针只定位到了锁等待。另有一笔 171.309 ms 的单并发首波，本会话登记和发布的 fdatasync 分别为 56.688 和 99.509 ms。

`phases.json` SHA-256 为 `4ede14a28400c1d9973b764aa60bb29cb9cc6d784be46b454ac2e924d626d8d1`，`manifest-timing.json` 为 `ab73516d4673af38c13f79f10688d9df2f0cbe866d75f649a2fa616bbd46fdfb`。在原目录运行 `python3 -B reduce.py | cmp - phases.json` 可重算。[短写阶段图表和读写结果](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-manifest-phases)

### 两条空闲目录连接的首波对照

天梯 `/home/worktrees/kyrmeta29/pool65-cold` 固定 `26af8de`，保持两个后端的实例数、预算、输入和持久化配置。四窗按默认、`pool_min_idle_conns=2`、`2`、默认轮换，唯一变化是元戎的 PostgreSQL DSN 参数。3,456 个样本全部读回正确，临时后端和 PostgreSQL 均退出。

| 4 MiB Put · p50 / p95 ms | 元戎默认 | 元戎预热 | 同期 Mooncake |
| --- | ---: | ---: | ---: |
| 并发 8 首波 | 26.06 / 32.91 | 23.65 / 27.03 | 19.07 / 25.39 |
| 并发 1 首波 | 18.36 / 21.95 | 20.94 / 25.25 | 14.28 / 14.94 |
| 并发 1 复用 | 10.66 / 12.15 | 10.02 / 22.32 | 7.94 / 9.73 |

并发 8 首波登记阶段的建连由 4.982 / 15.505 ms 变为计时区间内无建连。按窗口及后端先后顺序配对，并发 8 首波 p95 差值为 −5.88 ms，95% 区间 [−6.71, −5.24] ms。客户端启动至就绪 p50 变化 −2.64 ms，区间 [−5.27, +6.65] ms。启动与首波两个计时窗口相加的 p50 变化 −7.29 ms，区间 [−10.99, −2.28] ms，合计不含派发空隙与校验。并发 1 首波 p50 增加 2.58 ms，区间 [+0.87, +3.80] ms。保留默认设置。

单并发两组的计时区间均未观察到重新建连。两条空闲连接组最慢的两个复用 Put 是 72.57 和 58.40 ms，其中同一个请求的登记与发布分别同步 36.32 + 26.40 ms、19.64 + 32.56 ms。两个请求均无 checkpoint 区间重叠，保留的 WAL 段出生记录也未落入请求区间。该组的复用 p95 受普通提交刷盘拖累。单并发首波的中位差则主要落在登记内，空闲连接组与默认组的本会话登记 `fdatasync` 中位数分别为 2.77 和 2.72 ms。这些分段不支持把两类劣化归到同一个瓶颈。

`pool-comparison.json` SHA-256 为 `2012bd3ff87567b7b616ccafac780100cfc861145fb221481452ab0915ec8867`，`phases.json` 为 `7fb670b51fd75de3a2de0c020f97dcf631f01cc8dc293d16411418f734db1d17`，`startup-comparison.json` 为 `76fc945160b3003e56868e6d9c44c601626aec7e9d999eed68daba2914a026a5`，`paired-pool.json` 为 `8209762bd4587d831cc3a1a946d5f1e9a12a66b2110c6679eb2f7744c3d6ef12`。

### 四轮并发慢波与新 WAL 段出生时间

W46、W47、W62 和 W64 的四个并发慢波都各有 8 个正确请求。四轮 PostgreSQL 的第二段 WAL 文件在对应慢波发起后约 7.73、8.17、5.36、10.20 ms 出生，出生时刻落在每个对应请求的区间内。各段文件的 inode 和 16 MiB 已分配字节来自不同的临时目录。W64 的 `pg_waldump` 还能核对首批事务提交从之前的段跨入 `0/0200...`。这给出了新段创建的直接时间证据，尚需独立分离填零、文件同步和同会话 WAL 写锁等待。原收据 SHA-256 为 `5a6407504b9c6a25c29fca0d5cb3aa5224b38aef804c024eec03a94e05e14099`，在 `manifest64-trace` 运行 `python3 -B segment-birth-crosscheck.py | cmp - wal-segment-birth-crosscheck.json` 复算。

### 控制 16 MiB WAL 换段及新段文件同步

天梯 `/home/worktrees/kyrmeta29/wal-init66` 固定 `26af8de`、四实例、同步提交、`fdatasync` 和 WAL 回收。四窗按 `wal_init_zero=on/off/off/on` 切换。每窗在 3 个首波前用非事务 WAL 记录将目录推进至下一个缺失 16 MiB 段前 1,832 字节。未核对旧段填充的刷盘位置。补充 syscall 探针从第三窗后半段开始记录。1,024 个样本全部正确，临时后端和 PostgreSQL 已退出。入选的 12 次均在实际 Put 区间内创建了目标段。

| 受控换段，每组 6 波，p50 / 最大值 ms | 填零 | 稀疏初始化 |
| --- | ---: | ---: |
| PostgreSQL 新段初始化 | 234.04 / 384.48 | 6.90 / 128.75 |
| 元戎各波最慢 Put | 403.26 / 545.39 | 239.34 / 526.59 |
| 同窗 Mooncake 各波最慢 Put | 24.74 / 32.93 | 20.77 / 29.00 |

3 个同时有系统调用取证的填零样本中，写 16 MiB 零耗时 12.92–13.31 ms。初始化中同一 PID 的 `fsync` 累计 169.47–198.65 ms，覆盖 92.5%–93.7% 的初始化时间。1 个稀疏样本的初始化为 6.32 ms，文件同步共 6.00 ms。两组的并发等待均覆盖实际新段初始化。稀疏配置仍有慢波，其中一例初始化 6.32 ms，而目录登记 232.67 ms。下一轮将核对预置 WAL 已在首波前刷盘，以分开受控注入的影响和后端实际剩余延迟。实验参数未改产品默认设置。

`rollover-run.json` SHA-256 为 `96dcf8848dd8366cae6a7075a1fa00092b395204e65e46c50b08d5f3376f3eb4`，`rollover-phases.json` 为 `7cd3373cd9010693843d743a66947ad7b17d25e9a2aecb05945c2829110fe246`，`segment-fsync.json` 为 `dda84053b7b00e7fc65f3412ef903acdb468ce435d750e33c7eddf495db34fd8`。[PostgreSQL 16 WAL 配置](https://www.postgresql.org/docs/16/runtime-config-wal.html)

### 提前刷盘后复现新段同步开销

天梯 `/home/worktrees/kyrmeta29/wal-init67-clean` 沿用上一轮 16 MiB 受控换段和四窗设置，WAL 填充走事务提交。12 个起跑收据逐一核对旧段 flush LSN 与 insert LSN 相同，目标文件仍未创建。四窗 1,024 个样本全部正确，各组 6 个首波换段都匹配到实际 Put 和新段的同进程 `fsync`。临时服务、PostgreSQL 和探针均退出。

填零 / 稀疏初始化的 p50 分别为 237.45 / 9.74 ms，其中新段同进程 `fsync` 为 222.99 / 9.32 ms，填零本身为 13.54 / 0 ms。每波最慢元戎 Put 的中位数由 264.82 降到 40.70 ms，最大值由 297.43 降到 52.05 ms。稀疏组同期 Mooncake 为 22.67 / 27.35 ms。填零组最久的 254.19 ms 新段初始化覆盖了该波同伴的 WAL 写锁等待。候选保留为隔离目录实验，普通缓存读写需独立无探针复测。

`rollover-run.json` SHA-256 为 `c6c26d752e6450be6801b962d471465dfa5cab2c607f03eac35c17856300a28a`，`rollover-phases.json` 为 `46da03b9ec76dd45c739934ab0c7cca86b75ad6e3d71e1b2041514021bb9dae6`。在原目录执行 `python3 -B reduce66.py | cmp - rollover-phases.json` 重算。[交互图表和口径](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-wal-segment-init)

### 四个无探针窗口的普通负载对照

天梯 `/home/worktrees/kyrmeta29/wal68-formal` 固定 `26af8de`，每窗各 4 个元戎 worker、1 个 Coordinator、1 个 PostgreSQL，以及 4 个 Mooncake pool、1 个 Master。每侧 8 CPU、24 GiB 内存、12 GiB 载荷容量，目录限 2 CPU。四窗切换 `wal_init_zero=on/off/off/on`，其余保持同步提交、`fsync`、全页写、`fdatasync`、WAL 回收、5 分钟 checkpoint。关闭压缩和可选载荷校验。并发 1/8，分别测首波和复用波，14 对试次。全部 6,048 个样本读回正确，四组临时后端和 PostgreSQL 已退出。每窗 WAL 前进约 3 MiB，无一跨过 16 MiB 段边界。

| 缓存入口 · p50 / p95 / p99，ms | 元戎填零 | 元戎稀疏 | 同期 Mooncake |
| --- | ---: | ---: | ---: |
| 4 MiB Put · 并发 1 首波 | 19.86 / 25.49 / 143.58 | 17.41 / 22.00 / 96.41 | 14.31 / 16.13 / 23.65 |
| 4 MiB Put · 并发 1 复用 | 11.15 / 13.90 / 164.04 | 10.92 / 12.38 / 114.91 | 8.92 / 9.84 / 13.10 |
| 4 MiB Put · 并发 8 首波 | 26.30 / 34.45 / 108.48 | 25.83 / 33.89 / 36.63 | 21.90 / 27.45 / 28.24 |
| 4 MiB Put · 并发 8 复用 | 14.90 / 20.17 / 34.84 | 15.11 / 20.95 / 24.51 | 16.49 / 22.90 / 25.16 |
| 4 MiB 范围读 · 并发 1 复用 | 4.01 / 4.37 / 4.49 | 3.97 / 4.47 / 21.77 | 12.88 / 13.32 / 14.15 |
| 4 MiB 范围读 · 并发 8 复用 | 4.30 / 6.50 / 6.75 | 4.30 / 6.64 / 6.90 | 20.40 / 29.63 / 30.64 |
| 16 MiB 文件写 · 并发 1 复用 | 23.78 / 26.01 / 45.35 | 24.32 / 26.11 / 29.85 | 19.61 / 22.36 / 24.48 |
| 16 MiB 文件写 · 并发 8 复用 | 46.57 / 53.17 / 201.60 | 45.88 / 51.32 / 53.94 | 70.55 / 81.80 / 86.10 |

并发 8 复用 Put 吞吐为元戎 1,947 MiB/s、Mooncake 1,615 MiB/s。同期 p50 配对差的 95% 区间为 [−2.43, −0.63] ms，p95 / p99 差值区间跨零。首波 Put p95 差为 +6.45 ms，区间 [+5.67, +7.40] ms。填零组第 1 窗第 12 试次的 8 个元戎复用文件写为 168.36–206.40 ms。稀疏组第 2 窗第 0 试次有 114.91 ms 的单并发复用 Put。第 3 窗第 11 试次单并发范围读首波和复用为 29.87 / 21.77 ms。单并发每格仅 28 个样本，p99 对应最大值。无探针窗口仅可定位到 API 与试次，不能归因这些尾延迟。保留目录默认设置。

在原目录运行 `python3 -B compare-windows.py | cmp - paired-summary.json` 复算。 `rollup.json` SHA-256 为 `7f24bdeaf3867b8c69e98f53f7f5ba92883549ddb4f116182cbcdfc9e19247e0`， `paired-summary.json` 为 `4a03bdef9deeca3d0755e3d1228440053af8e757dc48350e176341ce4c1b6229`。[结果和交互图表](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-wal-ordinary)

### 首波 API 与客户端就绪的计时边界

天梯 `/home/worktrees/kyrmeta29/pgx70-formal` 首窗使用 `26af8de` 和 pgx 默认 `cache_statement`。四实例、两侧同预算，六个缓存入口的 3,024 个样本全部读回正确，首窗临时后端与 PostgreSQL 已退出。先用同一个窗口的 Put 样本对照各计时边界，在该目录执行 `python3 -B summarize-first-window.py | cmp - first-window-startup.json` 复算。两种查询模式的配对效果待四窗齐全。

| 4 MiB Put，元戎 / Mooncake p50，ms | 并发 1 | 并发 8 |
| --- | ---: | ---: |
| 每客户端 Provider factory | 232.39 / 85.26 | 236.43 / 193.25 |
| 从发起四个客户端到全部就绪 | 412.02 / 362.94 | 415.45 / 483.19 |
| 从发起客户端到就绪 + 首波派发到操作完成 | 432.78 / 376.83 | 446.48 / 514.92 |
| 首波 API 调用 | 17.69 / 14.62 | 26.27 / 22.47 |

factory 含 SDK 和目录初始化。组就绪还含进程启动、预生成并校验输入以及创建读写句柄。最后一行按单请求报 API 时间，第三行按整波报两个实际计时区间之和，校验单独进行。并发 1 也启动四个客户端，只有一个接收 API 操作。Provider 初始化按客户端统计，组就绪按整组统计，两者中位数之差没有对应的阶段。

`first-window-startup.json` SHA-256 为 `c225386e32a2041563694658bf25599935925b30bb47f5ef082736e13d0a6835`。外置启动分段在 `/home/worktrees/kyrmeta29/startup72`，使用同一公开 factory 和源码，分别记录 SDK 建连与目录配置、建池、首次数据库连接及持久性检查、校验 schema、登记及解析命名空间。

### pgx 查询模式与六入口四窗结果

天梯 `/home/worktrees/kyrmeta29/pgx70-formal` 使用 `26af8de`、相同二进制、两侧 4 个数据实例和同资源预算。四窗只切换 `default_query_exec_mode=cache_statement/exec/exec/cache_statement`。六入口、并发 1/8、首波和复用共 12,096 个样本全部校验通过。读写核对内容，Size 核对长度。四个后端组的临时进程均退出，四窗均未到达下一个 16 MiB WAL 段。保持同步提交、`fsync`、全页写和 `fdatasync`，关闭压缩和可选载荷校验。

| 默认窗口 p50 / p95，ms | 元戎 | 同期 Mooncake |
| --- | ---: | ---: |
| 4 MiB Put · 并发 1 复用 | 11.02 / 13.86 | 8.65 / 9.72 |
| 4 MiB Put · 并发 8 首波 | 25.71 / 33.52 | 23.13 / 29.93 |
| 4 MiB Put · 并发 8 复用 | 14.96 / 18.90 | 16.47 / 25.06 |
| 4 MiB Blob.WriteTo · 并发 8 复用 | 10.00 / 11.40 | 12.17 / 18.21 |
| 4 KiB 范围读 · 并发 8 复用 | 1.60 / 2.36 | 9.62 / 14.24 |
| 4 MiB 范围读 · 并发 8 复用 | 4.37 / 6.65 | 22.80 / 30.29 |
| Size · 并发 8 复用 | 0.643 / 0.871 | 0.003 / 0.005 |
| 16 MiB 文件写 · 并发 8 复用 | 46.34 / 52.03 | 75.46 / 84.16 |

默认窗口并发 8 复用 Put 吞吐为 2,011 / 1,551 MiB/s。切换 `exec` 后，并发 8 首波 Put p95 从 33.52 变为 33.35 ms，差值 95% 区间 [−1.10, +1.95] ms。单并发复用 Put p50 从 11.02 升到 12.00 ms，差值区间 [+0.07, +1.52] ms。该格 p95 为 13.86 → 169.87 ms。保留默认查询模式。

默认窗口客户端组就绪与首波派发到完成的两个区间按试次相加。并发 8 元戎 / Mooncake 中位数为 445.67 / 510.51 ms，单并发为 435.30 / 381.64 ms。校验另计。这个对照使用缓存 API 验证器，真实 Guest 由独立实验记录。

在原目录运行 `python3 -B reduce.py | cmp - paired-summary.json` 复算。 `run-receipt.json` SHA-256 为 `2908271e12298dfb0eb473d7d25e506153af8a7d5b138786438cc20b55d7a5a3`，`paired-summary.json` 为 `d83b17664cce4ca3c7d7c6f9742abaeee5190a0197edda611806eb679de2330c`。[可交互六入口矩阵](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-pgx-mode)

候选 `259e180` 另在天梯 `/home/worktrees/kyrmeta29/admission71` 通过 `cache_statement` 与 `exec` 两组各 62 项 race 测试，每组含 18 项真实 PostgreSQL，用例覆盖命名空间互斥、取消、未知提交和并发新对象。带原生 SDK 标签的 race 通过。仅修改两个既有 catalog 文件，相对社区基线仍为 29 个文件。正确性收据 `validation.json` SHA-256 为 `64e798f07e0476b8aec338a115e395ecff197c9be4073f4ee76a14b397919def`。[候选分支](https://gitcode.com/yche-huawei/KASandbox/tree/codex%2Fyuanrong-pr300-admission-lock)

### 公开 Provider 初始化的分段取证

天梯 `/home/worktrees/kyrmeta29/startup72` 固定同一 `26af8de` 和 pgx 默认模式。使用外置 Go overlay，只在实际公开 factory 的已有调用边界记录计时。两侧各四个数据实例，测 4 MiB Put 和范围读的首波、复用、并发 1/8，各 12 对。864 个样本全部按内容校验，临时后端已退出。每个场景、后端和并发组合记录 48 个客户端初始化和 12 个整组就绪。

| 4 MiB Put，毫秒 p50 / p95 | 并发 1 | 并发 8 |
| --- | ---: | ---: |
| 元戎 Provider 初始化 | 235.31 / 514.43 | 236.74 / 297.34 |
| 元戎 SDK 建连 | 220.60 / 468.89 | 219.54 / 258.61 |
| 元戎 PostgreSQL 目录初始化 | 15.42 / 37.26 | 16.12 / 41.25 |
| 首次 PG 连接与持久性检查 | 12.37 / 26.96 | 12.78 / 23.78 |
| Mooncake Provider 初始化 | 84.54 / 298.29 | 190.77 / 413.56 |
| 整组就绪，元戎 / Mooncake p50 | 417.24 / 358.62 | 417.43 / 515.31 |

元戎自身初始化的最大阶段为 SDK 建连。目录内最大的阶段是首次连接和持久性检查，schema 验证、命名空间登记和解析的中位数各约 0.4–1.3 ms。若目录操作与 SDK 建连完全重叠，本轮逐客户端的可重叠时间中位数仅约 15–16 ms。整组就绪还包含进程和公共验证输入准备，端到端 Guest 需单独测量。收据 SHA-256 为 `207e4907a18cb891facd8b4cf0611b2414051e00d8c25ca894aea85f8d217a84`，可执行 `python3 -B reduce.py | cmp - startup-phases.json` 复算。

### SDK 内部启动、短写和 Guest 复跑

- `sdk75-startup` 在 `tiantiyun-80c128g` 完成同一 `26af8de` 的四实例诊断。432 次公开 API 读回通过，96 个元戎进程的探针阶段与 API 样本匹配，并发 1/8 各 48 个。收据为 `reduce=0`，`sdk-startup-phases.json` SHA-256 为 `180570b994b3541b3bc141a5a1b4d741d4a04977985e253a1352e211a883ffa0`。
- 并发 1 的 SDK 建连和初始化中位数为 220.63 ms，FD 表预扩容 132.58 ms、同步 Set/Get 预热 64.15 ms、连接 worker 13.72 ms。目录初始化为 15.21 ms。并发 8 的同步预热 p95 为 303.16 ms，最慢三个 SDK Init 的同步预热为 303.16–440.16 ms。使用每笔总时延扣除同一次预热，剩余 SDK Init p95 为 187.22 ms。
- `5693607ff` 的 `PreExpandFdPoolOnce` 每进程打开并关闭最多 5,000 个 `/dev/null` FD。其已支持的设置为 `DATASYSTEM_FD_POOL_PREWARM_SIZE`。`fd79-formal` 在 Guest 后测试客户端专用 5,000/0，服务端环境一致。计划完成写入、范围读和文件写三个场景的 5,184 个四窗配对样本。
- `91c758b` 在 tiantiyun 的定向竞态验证通过，保留 19 个测试及子测试的输出。新增覆盖小对象的并行写入、意图丢失和载荷未知结果。验证证据 SHA-256 为 `d757458889018cdd64da05d890e9f5e1565100143e2e6e412d4d160dc9ce56f1`。提交已单独推送到 `yche/codex/yuanrong-pr300-small-blob-overlap`。`small77-formal` 按 4/32/192 KiB 与 4 MiB 作配对比较。
- `guest73-manifest` 结束于第 16 对前端切换。独立脚本的 35 GiB 防护触发时，15 个完整配对的 60 次恢复和 30 次快照写入及读回已通过。31 个已退出前端的临时缓存均回收，最大单个占用 831 MiB。原前端已恢复为空闲，两个存储后端及 PostgreSQL 都已退出。该轮保留正确性和分段诊断。
- 独立验证的空间检查根据实测用量调整为 8 GiB，Kubelet 配置保持原样。`guest78-manifest` 以完全相同的 Orchestrator 二进制、固定制品、XFS 和各侧一个实例从头复跑 20 个配对。已验证的报告生成器包含四个独立 Checkpoint 区间及六个制品加覆盖并集。历史 Guest 缓存留待用户审核。
- 启动分段更新到 PR #300 和报告。站点提交 `7cb4bfd`。 [ECharts 与证据表](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-sdk-native-init)

### 启动优化、Guest 和共享内存复验结果

- `admission74-formal` 验证 12,096 个无插桩样本，SHA-256 `365832505fd2a4e4d95d55f39ca9b1d25c9bc2d6aee555d799faf4f3a9067d2e`。候选 `259e180` 的并发 1 复用 Put p95 改善区间跨零，p50 仍比同期 Mooncake 慢 2.71 ms。保留 `26af8de`。`small77-formal` 验证 6,912 个样本，SHA-256 `67bef84d40c32c1593c6421208420689064f5c5b925c7f6452cb81b1d0082e58`。候选 `91c758b` 并发 8 首波 4 KiB p95 从 34.14 增至 256.46 ms，候选留在实验分支。
- `guest78-manifest` 的同源码复跑通过 20 对、80 次恢复和 40 次同步快照读回，前端与后端退出一致。发布证据 SHA-256 `36e97f49f21957b78eb92e074e4244ba0660abc7ef6826e00bc1260f2e6a890f`。新前端恢复至完整读回 1639.42/1724.15 对 1693.88/1950.03 ms，配对比 0.967 [0.945,0.984]。同版本缓存入口和可复现命令已加到报告。
- `fd79-formal` 四实例共 5,184 个正确样本，SHA-256 `80df0806056283e9c8f87dceca56f59337d20025f33cfe0bd28313616bf8ccd9`。SDK 客户端 FD 表预扩容 5,000/0 是唯一配置变量。并发 1 的启动加首波 Put p50 432.13 → 289.50 ms，候选同窗 Mooncake 376.99 ms。
- `guest80-client-fd` 共 40 对，160 次恢复和 80 次新快照读回正确，SHA-256 `5f53717af8db8ef14c485f0ab02ba63e455bc13d0ecf1766be7f9f50c9bbd0e7`。关闭预扩容后，前端启动加完整读回 5434.59/5904.83 ms，同窗 Mooncake 5515.49/5892.72 ms。配对比值相对默认的比例为 0.947 [0.933,0.963]。
- `warm81-trace` 共 160 次内容读回正确，SHA-256 `ba7891a565d90e31633f538d3a63735bb567a6584e027002ae72923140bd6371`。实际 FD0 的并发 1 复用 Put 11.10/13.13 对 8.57/9.74 ms。元戎目录准入和发布 p50 4.47/4.21 ms，各有约 2.39 ms 同会话 fdatasync。5.45 ms 的共享缓冲区准备与准入重叠。该轮用于诊断，性能取无探针轮。
- `shm82-standalone` 在精确 `26af8de` 和 FD0 配置上逐字节读回 4 MiB。独立写入和读取进程经实际 worker，读端回调与 worker 的 memfd 文件区间匹配，绑定元数据正确。退出收据通过，SHA-256 `fecb848830b1233167e1cff35240e9848ea257ca7dac325a2bb8ad5d28694f0d`。同 Pod 证明为 PR 核心 `08c0494` 的独立验证。
- [PR #300](https://gitcode.com/openeuler/KASandbox/pull/300) 的源码仍为 29 个文件、7 个提交。说明已更新当前同版本端到端/缓存以及共享内存。报告提交 `a772f8b`， [同版本 ECharts](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-client-fd)。

### 单并发 Put 的后续对照

- `falloc83-formal` 对同一 `26af8de`、客户端 FD0 做四窗对照。仅切换 worker `enable_fallocate=false/true`，预填充固定关闭。每侧各四个数据实例，采用已有 CPU、内存、容量与目录持久性约束。预计 6,912 个正确样本，额外记录客户端、元戎、Mooncake 三个 cgroup 的内存峰值和 OOM 计数。
- `catalog84-transport` 使用同一路径的 PostgreSQL，预建 socket 供对照。固定 DS SDK 和 worker 默认值、客户端 FD0、`cache_statement` 与全量持久配置。只将业务目录连接切为同机 Unix socket。前置 pgx 探针从实际服务查询 `inet_client_addr` 验证生效。
- `c3cfabf` 保持单文件候选，改动限定已有的 4 MiB 并行共享缓冲复制。两个目标区间按页分开，分别先用 `MADV_POPULATE_WRITE` 触发缺页，再完成 memcpy。保留正常复制路径。天梯先运行 `shm85-fault-batch` 原生竞态测试、调用返回值和 4 MiB memfd 字节实证，通过后由 `fault86-formal` 跑 6,912 个正式样本。候选位于独立 worktree，先以准确性能确认后再评估是否纳入。

### worker fallocate 四窗结果

- 天梯 `falloc83-formal` 四窗全部完成，6,912 次读回正确，无 OOM kill。汇总 SHA-256 `80175c69002bb4e3c4fb22e78b794000860b61b572ae580a01f79d07077e65f9`，四窗收据 `73e4496e17842217cbe300e4b77d81eb3f1199084a4b1967f7d003a3a64aaafc`，四窗均没有 WAL segment transition。客户端 cgroup 峰值从 7.17–7.20 GiB 降至 1.49–1.50 GiB，元戎服务 cgroup 从 0.67–0.68 GiB 升至 7.81 GiB。各峰值单独记录。
- 并发 1 复用 4 MiB Put 的元戎 p50 从 11.02 升至 12.91 ms，同期 Mooncake 8.85 ms。元戎候选减默认的配对 95% 区间 [+1.58,+2.41] ms。并发 8 的 16 MiB 文件写入 p50 从 46.66 降到 42.26 ms，对基线配对区间 [−5.37,−3.21] ms。裸机性能对照仍选默认关闭。[四窗数据](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-worker-fallocate)
- `warm81-trace/copy-overlap-model.json` SHA-256 `df60f045442d16bfac404ac951df7c61c35eb5cf8e703a45608a98489e9265ca`。固定其他区间、模拟把准入后剩余的载荷准备时间降为零，首波 40 笔均无可消除等待，复用 Put 的模型 p50 从实测 11.10 降为 10.20 ms，同轮 Mooncake 为 8.57 ms。
- Mooncake 固定版的默认单 Master 关闭 HA、OpLog 和周期快照。其 HA 内存 PutEnd 按入队后确认，批量日志后台持久化。元戎的同步意图与发布确认继续按严格时点执行。[写入确认来源](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-store-ack-semantics)

### 目录传输、客户端批量准备与 PostgreSQL 规划

- `catalog84-transport` 四窗 6,912 个样本全部正确。原始执行收据 SHA-256 `ff84b806e1c61609e39189b880635c77cfd35a329a178ff6642e6c7fc058de4c`，修正汇总代码的导入后重算为 `39ee6681fb1adb50cdea2cf9e9c3426537a020f4f76c2bab779d05c6db97bdf9`。单并发复用 4 MiB Put p50/p95 为 TCP 11.141/97.466、Unix socket 11.028/17.634、Unix socket 同窗 Mooncake 9.051/10.341 ms。p50、p95 的 Unix socket 减 TCP 配对区间均含 0。并发 8 复用 Put 的 p95 候选减基线区间为 [+0.204,+19.139] ms。本轮性能配置保留 TCP。
- `shm85-fault-batch` 原生竞态测试通过。候选 `c3cfabf` 上两次 `MADV_POPULATE_WRITE` 调用成功。独立写进程到读进程的 4 MiB 字节及 memfd 区间一致，收据 SHA-256 `0185a0fc0aabd6f7a7ec0b0cdf661c4b5853ad903d089ea8621050daaafe6feb`。
- `fault86-formal` 四窗 6,912 个样本正确，汇总 SHA-256 `b4b20cd998de15594ddfd3d2496b1b84cc494d8528a3ae75fc2bc2df9e0b8542`。单并发复用 Put p50 10.98 → 10.11 ms，候选同窗 Mooncake 8.37 ms；p95 14.14 → 50.96 ms。并发 8 复用文件写 p50 从 45.77 升到 47.22 ms，区间 [+0.35,+2.35] ms。候选保留独立分支。
- `catalog87-executor` 160 次读回正确，SHA-256 `cc99e9459ba8c60a255164bdd9dd96ae963ff3773382263016d87b8bf5254cdd`。执行器原符号无实际事件，仅发布规划、提交和 WAL 归因。复用目录准入/发布的 PG 规划 p50 为 0.595/0.720 ms，提交为 2.706/2.521 ms，WAL flush 为 2.656/2.474 ms。
- `catalog88-plan` 冻结 `26af8de` 与已有配置，只切换 `auto` 与 `force_generic_plan`。随后 `catalog89-plan-trace` 使用 PostgreSQL 实际标准执行入口和 Portal 补测。报告源码更新至 `3ee24c5`。[配置与分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-catalog-server-phases)

### 通用计划四窗与当前部署复跑

- `catalog88-plan` 的四窗 6,912 个样本全部正确。仅改变 pgx DSN 的 `plan_cache_mode`，保留 TCP、FD0、`cache_statement`、`fsync`、全页写和同步 `fdatasync`。配对汇总 SHA-256 `1b3e585fc80786e96e706c5a943171cc2f0573740b3985dde961c23ed3b81798`，运行收据 `1ae0700dc33445eed20702aa2c6e8f8ed9bcdd1e1243155626f0c7836eeac9de`。
- 单并发复用 4 MiB Put 的 p50 从 11.032 降至 10.188 ms，配置差值的配对 95% 区间为 [−1.257, −0.151] ms。同期 Mooncake 为 8.710 ms。并发 8 复用 Put 从 15.216/18.438 降至 13.257/16.955 ms，同窗 Mooncake 16.287/24.179 ms。并发 8 复用 4 MiB 范围读的元戎 p95 从 6.684 增至 8.134 ms，同窗 Mooncake 36.854 ms。[四窗 ECharts](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-catalog-generic-plan)
- `catalog89-plan-trace` 的执行器探针已启动，但自检误查管理数据库中的产品表，正式窗尚未执行。两侧临时进程与 PostgreSQL 的退出收据齐全。`catalog92-plan-trace` 的自检改用管理数据库的 `pg_catalog.pg_database`，排在扩容复跑之后。
- `scale90-formal` 保留原始记录。控制器的单窗汇总将实例数字面量误写为 4。`scale90-verified` 从真实部署角色、endpoint 数、请求日志与关闭收据独立核对规模。先完成的前三窗已按 1、2、4 实例逐窗复验，各含 2,592 个样本。六窗结束后才合并统计。
- `guest91-catalog-plan` 固定同一 Orchestrator、同一 24 个制品和 FD0，按 `auto / force_generic_plan / force_generic_plan / auto` 切换目录连接，计划运行 40 对。其后 `catalog93-layout` 在固定通用计划下比较目录表 fillfactor 100/75，记录 HOT 更新及 WAL 字节数。两个实验均有独立进程句柄，按顺序运行。

### 26af8de 的 1、2、4 实例结果

- 天梯 `scale90-verified` 校验六窗 15,552 个样本、六份进程关闭收据和固定构建，实测顺序 1、2、4、4、2、1。运行收据 SHA-256 `a6286709d6c682cbd61aca288a397871302a5097a8acb7755440ecb383d7c19c`，汇总 `3b2335b7c6ea02dcdf8a1bbeae1caca30e7822b2ecb42bcea4a415afeada5eee`，端点与读写阶段归因 `9d098edc0bbc65648acacb038de2452fd96623eac2ac5b57edae816a11195d93`。六窗均无 WAL 换段。保留全部慢请求。
- 并发 8 复用耗用固定波次字节数。1、2、4 实例的 4 MiB Put 吞吐，元戎 1764.3 / 2092.9 / 1939.0，Mooncake 1578.0 / 1642.6 / 1635.9 MiB/s。元戎一波 p50 18.14 / 15.29 / 16.51 ms。两段镜像顺序的 4 对 1 实例比值为 1.01 和 1.20。四实例复用 Put p50/p95，元戎 14.96/19.24，Mooncake 15.98/22.83 ms。
- 4 MiB 范围读吞吐，元戎 4058.4 / 3900.1 / 4636.9，Mooncake 753.1 / 967.5 / 1074.2 MiB/s。四实例相对单实例的元戎打开 / 读取 p50 从 2.215 / 3.714 降至 1.038 / 2.893 ms。并发 8 的所有复用波次向每个端点分别落 8、4、2 笔请求。固定总 8 CPU 的元戎侧保留一个 2 CPU PostgreSQL，端点数量增加时目录未扩容。
- 单并发复用 4 MiB Put 的元戎 p50 在三种规模均落后，配对 95% 区间均在零以上。四实例元戎 10.93/111.93，Mooncake 9.09/11.01 ms。Kubernetes 节点验证时记录磁盘压力，实际缓存对照在同机裸机完成。
- 执行器修正实验 `catalog92-plan-trace` 完成 320 次正确 4 MiB Put。标准 executor 和 Portal 均观测到事件。汇总 SHA-256 `7a990dd1c393f7664ec9eb7a7b57cf50c59e6cd64e4779b942c39e049d16219b`，运行收据 `efa80e9a3f94d48e5789ca3f1ed66de9feafc0ad1e1434e893231589bea83868`。复用准入/发布规划 p50 从 0.684/0.747 降到 0/0 ms，通用计划首波仍有规划。通用计划最慢复用 Put 为 166.614 ms，同一请求的两次 fdatasync 为 57.283/103.282 ms，合计 160.565 ms。两窗无 checkpoint。[目录逐阶段取证](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-catalog-plan-executor)
- 站点提交 `2b48ae2` 含扩容交互图表、每侧实例计数及目录分段。已实测图表切换和 Size 吞吐禁用。`guest91-catalog-plan` 已在实际连接核验 auto 与 force_generic_plan 均为同步提交，镜像读回 24 个固定对象，共 1,817,165,233 字节，并开始 40 对正式窗口。[最新扩容对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-scale-n124-fd0)

### 编译产物与 WAL 的同盘竞争

- `catalog92-plan-trace/device-attribution-v2.json` SHA-256 `9553930afb14649abe3d92aea2272d8fd3d70cdfd8881370dd41c18568b4f03f`。四组首波/复用最慢样本中的八段同步均有同会话 WAL 扇区数据写。通用计划 166.614 ms 的复用 Put 中，准入和发布从 fdatasync 开始到对应 WAL 块请求下发分别为 31.042/39.658 ms，随后从下发到完成为 26.216/63.587 ms。观测到的入队到下发仅 0.029/0.023 ms。其他 `/home` 数据写覆盖了两个同步区间。
- `/home` 同时活动的 62 个唯一扇区区间全部匹配两个新 `provider-bench` ELF 文件的 FIEMAP，两个文件分别覆盖 30 和 32 个目标。每个文件 76,207,600 字节，入选请求开始比可执行文件最后写入晚 5.70–6.00 秒。扫描范围限于本轮验证和部署目录，WAL 分配区间作为阳性核对。完整文件见证 SHA-256 `536741ac1365ad968680c94a2353809853126a9025133440922064190055b27e`，目标扇区收据 `7577cb3a1584994c9b2fb75da55b6d835f47e2a719602bf6e5042c1151f9f467`。
- KASandbox 验证分支 `b2accdd` 在 Go 编译后、启动两侧测试客户端前 `fsync` 可执行文件，并记录 `binary_fsync_ns`。仅修改 `e2b-scripts/storage-provider-bench/run.py`，提交已推送 `yche/codex/yuanrong-kas-validation`。天梯独立验证 worktree 的 CLI 和 Linux 只读 FD 同步测试均通过。
- Guest 复跑继续使用已固定的 Orchestrator。其后 `bench94-writeback` 固定 `26af8de`、通用计划、同步提交与相同可执行哈希，按原版/修正/修正/原版测单并发，四窗各 96 个样本。随后的 `catalog93-layout` 两组都改用 `b2accdd`，将编译回写移出计时，再隔离比较 fillfactor。旧窗口结果保留。站点提交 `29def28`。[同盘归因与验证修复](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-catalog-build-io)
- `scale90-verified/puts-after-build.json` SHA-256 `1be4bb51b1b00849f8b96c5246848b5e86b71acd2b94fd49af7b2c546073327a`。按各窗匹配构建记录、样本原始 SHA 和 ELF 最后写入时间。W90 的 7/72 笔 ≥50 ms 元戎单并发复用 Put 均在最后写入后 8 秒内，其中 6 笔在 5–8 秒。W88 的两笔 ≥50 ms（共 64 笔）也在 8 秒内。旧性能统计未删除样本。报告 `aaed8c9` 已发布。
- `catalog92-plan-trace/copy-overlap-bounds.json` SHA-256 `8fb3429dfeddaac6cc8a8e6e47325240f7ace699afbd19d0da947321baa37b33`。按逐请求测得的 gate 与两路 native 写入，在其他阶段固定的模型中移除门后余下的共享缓冲准备。两种计划的首波都没有可移除时延。通用计划 40 笔复用中 34 笔可受益，p50 从观测的 10.317 变为模型 9.304 ms，同窗实测 Mooncake 为 8.072 ms。
- PR #300 正文已同步已完成的 `26af8de` Guest、1/2/4 实例缓存矩阵、通用计划和构建回写证据。验证提交仍在 `codex/yuanrong-kas-validation`。`scale95-verified-build` 串在目录布局对照之后，以同一产品二进制、相同输入和原 1/2/4 拓扑，使用 `b2accdd` 复跑六入口。两个控制脚本已启动，等待上游关闭收据。

### 批量缺页准备的复查和同条件重测

- `fault86-formal/puts-after-build.json` SHA-256 `217cf0af7f80275faf5a2ddbda0ebe98189b8f5464d1dcab5a06d299c347e2ab`。两组最大复用短写均约在 ELF 最后写入后 5.7 秒。批量准备组还出现 50.956 ms 的复用短写，开始于 16.989 秒。16 MiB StoreFile 在至少 139 秒后执行，走普通分片上传，`c3cfabf` 的直接改动位于 4 MiB 内存 Put 准备入口。
- `fault86-formal/relative-wave-timing.json` SHA-256 `6907cc2ec05f3c3d0407eda86f07c51556cf3cb54901a4bbb28a1602ec91697a`。将每波请求中位数按同一试次 Mooncake 归一，镜像两段按执行顺序分层重采样。批量准备改动的相对比值在单并发 4 MiB Put 为 0.983 [0.857, 1.077]，并发 8 的 16 MiB StoreFile 为 1.005 [0.915, 1.049]。绝对量保留在原对照。站点提交 `d03614f` 补充此证据。[批量缺页准备](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-copy-fault-batch)
- `fault96-synced` 已在天梯启动控制器与汇总等待进程。扩容复跑退出后，固定 `b2accdd` 验证入口、通用计划、FD0、四实例和同步提交，重新对照 `26af8de`/`c3cfabf`。保留 4 MiB Put、4 MiB 范围读和 16 MiB 文件写，预计 6,912 个样本。Guest p50/p95 和快照分段的报告渲染已用已完成 40 对的阶段字段与分位数核对，等待新运行的完整收据。
- 修正后的缓存对照固定 Go 驱动 `main.go` 的实际路径。原验证器 `go build` 使用绝对源文件名且未开启 `-trimpath`，所以仅把 Python 控制器换至新工作树会改变构建输入路径。`run-with-pinned-bench-driver.py` 核对新旧 `main.go` 字节相同，保留各自的 Python 控制器源码哈希，两侧从同一 Go 驱动路径构建。四组排队控制器已重新启动，Guest 连续运行。天梯已用同一 XFS 文件系统上的已退出 ELF 确认只读 FD 能调用 fsync。实际 A/B 仍由二进制 SHA-256 和 `binary_fsync_ns` 收据把关。
- `catalog92-plan-trace/publication-overlap-model.json` SHA-256 `e17013b6d32951b32f3920d128909d13c82ab1ad14d2240fdda4403746303c40`。在现有四实例通用计划插桩里，按真实同会话 WAL 关联发布事务提交。复用提交前的 SQL 区间 p50 0.937 ms。保持现有提交耗时且暂忽略额外事务往返，提前执行发布 SQL 的上界将复用 Put p50 从 10.317 降到 9.387 ms。再隐藏剩余 SDK 缓冲准备的联合上界为 8.439/14.463 ms，同窗 Mooncake 实测 8.072/9.131 ms。此处是由实测阶段计算的上界，先验证无编译回写的读写对照。

### 计划模式 Guest 正式结果与计时前同步的对照

- `guest91-catalog-plan` 完成 40 对、160 次恢复、80 次新快照逐字节读回。两种模式真实会话均开启同步提交。80 份实验缓存收据均完成回收，原前端恢复为空闲，两侧临时后端退出。运行汇总 SHA-256 `d108b5fe9c742e50f68a3ac89594d51a08142ba9ed84401b5220667ef1d7155f`，配对汇总 `f47609e84f13855d56c4a7b4c5ad00f8e7c1b5b676c1ba279c0a0578e9afa6de`，阶段 `8bb0d04a91e28b513695452d6a7e751d1a7a87446b16b1341644e42dd4b0108a`。
- 通用计划同窗启动加读回 5785.54/6305.92 对 5792.50/6336.21 ms，复用恢复 1346.79/1501.30 对 1392.36/1822.87 ms，同步快照 1208.66/1726.83 对 1270.27/4678.66 ms。三项配对区间跨 1。同步上传 59.66/173.54 对 78.58/141.01 ms，配对比 0.744 [0.687,0.910]，尾延迟仍高。通用计划端到端相对自动计划的效应区间均跨 1。报告提交 `78cedce`，浏览器已验证端到端与阶段切换。[Guest 图表](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-catalog-plan)
- `bench94-writeback` 四窗 384 个样本全部正确，同二进制 `2bbcd425...`、通用计划和 FD0。两个 B 窗的验证用可执行文件 fsync 为 471.924/457.160 ms，在客户端启动前完成。元戎复用 4 MiB Put 原入口 10.08/11.04 ms，同步后 10.17/10.95 ms，实际同期 Mooncake 8.78/9.97 ms。B−A p95 配对区间 [−0.29,+0.42] ms。B−MC p50 区间 [+1.10,+1.68] ms，p95 区间 [+0.35,+1.66] ms。该轮全组最长 51.98 ms。报告提交 `cad8b85`，配对汇总 SHA-256 `133bea0a59b718968c32e15df5e9d931758f6d9554e9bae4ac1164b02bd61e5c`，运行证明 `802e251d01390469c07aa5b088d134ee7f2510f5402f2ea8b31f63e7ab8b8595`。[短写图表](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-benchmark-executable-sync)
- PR #300 正文已保存且回读新 Guest 与修正后短写数据，保留旧 1/2/4 矩阵，并注明不同配置窗口来源。产品 PR 仍为 `08c0494`。目录布局对照在短写退出后运行，扩容、批量缺页复测依次等待。

### 修正验证入口后的目录 HOT 更新与短写

- `catalog93-layout` 在天梯固定 `26af8de`、验证入口 `b2accdd`、相同压测 ELF、FD0、通用计划和同步提交。四次空库重部署依次设置 `objects` 与 `uploads` 的 `fillfactor` 为 100、75、75、100。两边各四个数据端点和同资源预算。6,912 个样本全部通过。Put 写后读回和 4 MiB 范围读逐字节核对，Size 核对逻辑长度。四组临时后端和 PostgreSQL 均退出，均未跨 WAL 段。运行收据 SHA-256 `d1009c38ab558c4ad303323598e4d062ff3c461ebfd176323bb1a2df8ee11fdc`，配对汇总 `d62efee974f4c637920080a5d3d7552f6b101641a2f4d9c6c6c83f674d597b11`。原目录可运行 `python3 -B reduce.py | cmp - paired-summary.json`。
- 布局 100 / 75 的两窗合计，`objects` HOT 更新占比 88.1% / 100%，`uploads` 为 89.4% / 99.9%。WAL 从 3,051,192 降为 2,829,624 B（−7.3%），两表本体从 1,220,608 增为 1,556,480 B（+27.5%）。布局 75 的 C1 复用 Put 为 10.17/13.03 ms，同窗 Mooncake 9.08/13.01 ms，p50 差值区间 [+0.50,+1.37] ms。布局 100 的同项为 10.04/11.60 对 8.66/9.57 ms。两种布局的 C8 复用 Put 均低于各自同窗 Mooncake；四个 Put 格的布局差值 p50/p95 区间均跨 0。
- 元戎范围读在四格均快于同窗 Mooncake；布局 75 下并发 1 的复用 p95 由 3.96 增至 9.32 ms，并发 8 则由 10.37 降至 6.54 ms。两格相对 Mooncake 的布局差值区间均跨 0。Size 仍有目录往返，保留默认布局。报告提交 `ca49a31`，线上 ECharts 已验证并发与分位切换。[目录表布局对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-catalog-fillfactor-synced)

### 修正压测计时后的 1/2/4 实例矩阵

- 天梯 `scale95-verified-build` 的 1、2、4、4、2、1 六窗全部通过，合计 15,552 个样本。每侧各 8 CPU、24 GiB 服务内存、12 GiB 载荷容量。PG 占元戎 2 CPU，固定自动计划、同步提交、fdatasync；元戎 FD 预扩容为 0，两边关闭压缩和可选 payload 校验。验证提交 `b2accdd` 在启动客户端前同步同一 ELF（857–1822 ms）。产品核为 `26af8de`，ELF、输入、实际部署角色和旧轮逐窗一致。六窗后端已退出，无跨 WAL 段。Kubernetes 在比较期间仍记录磁盘压力，性能测试使用同宿主机的隔离进程。
- C8 复用 4 MiB Put 的 1/2/4 实例吞吐是元戎 1,820/2,001/1,919，Mooncake 1,561/1,644/1,690 MiB/s。元戎 N4/N1 在两次镜像顺序分别为 0.98×/1.08×。N4 p50/p95 为 14.82/17.66 对 16.62/21.04 ms。4 MiB 范围读为 4.55/7.13 对 22.61/32.71，16 MiB 文件写为 46.91/54.33 对 73.04/91.27 ms。
- C1 复用 Put 在 1/2/4 实例的元戎中位数分别高 2.69/3.07/2.15 ms，p50/p95 配对区间均高于 0。N4 为 10.57/12.15 对 8.42/9.41 ms。同规模 C1 复用文件写为 24.13/26.07 对 20.85/24.26 ms。N4 复用 Size p50（C1/C8）仍为 0.733/0.659 ms，同窗 Mooncake 均为 0.003 ms。元戎 Size 暖路径保留 generation 核验。
- 核对 ELF 最后写入时间后，原轮 C1 Put 的 ≥50 ms 为首波 6/72、复用 7/72，均落在 8 秒内。修正后分别为 0/72、0/72，最大 24.08/13.96 ms。跨轮只描述复现情况，孤立效应参考先前同二进制四窗。运行收据 SHA-256 `4563dc586e9f53d4d0a44fa9dc1e81059cac98213dbd8f241bc566316a41436e`，配对 `fc49f6ed47d0fe4e0c1837c805710ef36858b0cc8f53faefc5fe83ea31712fc5`，分段与实际端点 `1022384cb9c85b619c82beb4719ca5ec0fff3a9f054ba49255df1c0d4fc774f6`，新旧尾延迟核对 `b25355e7fcd2368363ef934e9370e56b0d0a840f8d48046559e0160a07a266f7`。
- 报告提交 `edbab2d`，线上图表已核对入口切换、Size 吞吐禁用及首页缓存摘要。PR #300 正文已替换为此轮缓存矩阵，Guest 表及旧矩阵的可追溯依据保留。[最新扩容矩阵](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-scale-n124-synced-build)
- `fault96-synced` 已开始。其后 `wal97-method-synced` 会在独立四窗中比较 fdatasync/open_datasync/open_datasync/fdatasync，固定 `26af8de`、同 ELF、`b2accdd`、FD0、通用计划和同步提交。只改每轮临时目录实例的 WAL 同步方式。控制器先核对前序的结束回执及各部署进程的退出证据。

### 修正计时后的共享页批量准备

- 天梯 `fault96-synced` 四窗以 `26af8de/c3cfabf/c3cfabf/26af8de` 运行，验证入口 `b2accdd`，固定每侧 4 个数据实例、8 CPU、24 GiB 内存、12 GiB 载荷容量、客户端 FD0、通用计划、同步提交和 fdatasync。每个版本的两窗 ELF 哈希相同，ELF 同步完成后才启动客户端。6,912 个读写样本逐字节校验通过，后端和 PostgreSQL 均已退出，未跨 WAL 段。运行收据 SHA-256 `a3c4f3403ae35434ebe81f4c8aa467bf4ef79be9d8632ccc755cfaa5f1670aae`，配对 `ac51aee68d1ef8671d03207c05443c6edcb749fab26dba96032388630f63877f`。
- 4 MiB 单并发复用 Put 的元戎基线、候选、同窗 Mooncake p50/p95 为 10.15/11.33、9.08/11.80、8.96/13.12 ms。候选减基线 p50 区间 [−1.59,−0.64] ms，p95 区间 [−2.00,+4.02] ms。候选减同窗 Mooncake p50 区间 [−0.40,+0.55] ms、p95 [−3.45,+5.58] ms。候选的单并发复用最大 15.36 ms，旧轮 50.96 ms 未重现。首波 p50 为 19.43 对 14.87 ms，差值区间 [3.05,5.91] ms。
- 4 MiB Put C8 复用候选为 13.10/16.44 对 15.80/21.80 ms。首波为 26.41/35.92 对 20.88/28.35 ms。C8 复用范围读为 4.20/6.68 对 22.35/34.18 ms。C8 复用文件写为 45.86/53.20 对 73.54/89.36 ms。文件写绝对变化区间均跨零，以同窗 Mooncake 校正后 p50 优势收窄 0.92 至 7.22 ms。C1 文件写的 p50 仍比同窗慢 1.76 ms。
- `c3cfabf` 仅改已有 native bridge 的 4 MiB 内存 Put。独立功能收据 `shm85-fault-batch/shared-proof.json` SHA-256 `0185a0fc0aabd6f7a7ec0b0cdf661c4b5853ad903d089ea8621050daaafe6feb`，两次页准备调用成功，worker 和读取进程中的 memfd 文件区间相同，全部 4 MiB 内容匹配。报告提交 `073d82b`。线上 ECharts 验证文件写与 p95 切换，PR #300 最新说明已更新。[共享页批量准备四窗](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-copy-fault-batch-synced)
- `wal97-method-synced` 已开始。另启动 `guest98-prefault-build` 等待 WAL 实验结束后为基线和候选链接 Orchestrator。构建脚本核对已有 runtime 差异及存储树哈希、三份诊断覆盖文件、Go 版本、锁定的 mod/sum 和精确 KAS module 目录。只写实验工作目录，先获得两份已同步的二进制和动态链接收据，再进入真实 Guest 对照。

### 修正计时后的 WAL 同步方式和 Guest 候选构建

- 天梯 `wal97-method-synced` 用 `26af8de`、验证入口 `b2accdd` 和同一 ELF 进行四次四实例重部署。只切换 `fdatasync/open_datasync/open_datasync/fdatasync`。通用计划、FD0、同步提交、fsync、全页写、12 GiB 载荷容量、8 CPU / 24 GiB 固定。4 MiB Put 写后读回和 4 MiB 范围读逐字节校验，Size 核对逻辑长度。6,912 个样本全部通过，后端和目录进程均退出，未跨 WAL 段。运行收据 SHA-256 `445aac7839e0d6218fc81642acff3b2e11e487566c22ea2e262f57ac2533a3e1`，配对 `ad1b394f14554d674e1a2fc7333951807facaa11981b6adabd6ba311b0ee6327`。
- 单并发复用 Put 从 10.16/11.93 变为 9.83/11.93 ms，两者 p50 差值区间 [−0.61,+0.20] ms。同窗 Mooncake 8.60/9.75 ms。并发 8 复用 p95 从 16.86 升到 18.71 ms，差值区间 [+0.15,+9.34] ms。相对 Mooncake 的差值变化区间 [+2.89,+14.23] ms。fdatasync 两窗统计 733 次单独同步，累计 1954.42 ms；open_datasync 把同步等待计入写调用，单独同步为 0、写累计 2191.89 ms。保留 fdatasync。报告提交 `9634797`，线上核对 Size 和 p95 切换。[WAL 对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-wal-sync-method-synced)
- `guest98-prefault-build` 两个 Orchestrator 在天梯构建和动态链接通过。baseline/prefault ELF SHA-256 为 `a2ecf54183ee50bc6d2f611eff4514d61e709a24d5c0bacd6db0cf764e47ec7f` 和 `a0b284c63f557dcf77191d1f6d75a1cf0bfb52d40752c44459d9579fb671c100`，收据 `c6136da03fcf65f4ffeaf26c766d7e93b73543cd69f94ad18dfa34f60a41de82`。Go 构建信息仅有输出路径和 storage-yr 的 replace 路径不同。相对上一轮归档，重建的两侧都显式写入相同的 `main.commitSHA` 链接参数，因此基线的二进制哈希不同。只据本轮的组内比较评估候选效果。
- `guest98-prefault-guest` 已开始独立运行。在相同 24 个制品、XFS、1 个数据实例、FD0 和通用计划下，按 A–B–B–A 交替基线与候选，40 对，每种 20 对。每对元戎和 Mooncake 使用同一 ELF；记录运行中进程可执行文件哈希，逐字节核对恢复和新快照。前端启动模板与汇总器已用隔离夹具验证，正式结果等待控制器收据。

### 单并发文件写的剩余耗时

- `fault96-synced` 固定通用计划的四实例结果中，16 MiB 文件写的单并发复用 p50 为元戎 22.07、Mooncake 20.30 ms。该调用走 `uploadKnown`，源文件通过 `ReadAt` 进分片临时缓冲之后再调用 SDK。4 MiB 内存 Put 的共享页准备不覆盖这条路径。同期 Mooncake 使用预先定义的分片缓冲池，读取后经本地 SDK 包装交付。当前代码比较只能定位边界，尚未量出各边界对差值的贡献。
- 天梯 `file99-phases` 等待 `guest98-prefault-guest` 原前端恢复、临时后端退出及两份终态收据后运行。四实例、同 `c3cfabf`、FD0、通用计划和同步提交，使用现有修正时间的验证入口。两侧只给公开 `StoreFile` 增加外部观测。每请求关联源读取、分片缓冲、后端数据写、manifest 和目录提交，汇总以同请求区间并集处理并行阶段。共安排 576 个预期逐字节校验的样本。覆盖清单 SHA-256 `c5807560e807835dee9b6093db2b30598519d4f0e94aa9b73c9a1591f2f3f707`，生成及合成汇总夹具通过，实测等终态。
- Guest 在 17:20 已完成 6/40 对，24 次恢复和 12 次新快照读回通过。每条已完成记录均核对实际生效的编排器哈希、版本分块和目录通用计划。当前数值为进度校验。

### Guest 对照的宿主机共享映射

- 天梯 `guest98-prefault-guest` 第 12 对基线 `26af8de` 和第 10 对候选 `c3cfabf` 的运行进程均加载了 DataSystem SDK。同节点 Orchestrator 与 worker 每次均有 16 个设备号、inode 和映射区间相符的 `memfd` 文件。也核对了 worker 对应 FD、FD 预扩容为 0、关闭跨节点连接、进程 ELF 哈希和同次前端就绪收据。两对各自两次恢复和一次独立新快照读回均正确。观测 SHA-256 `6e90cf5ade052f992457c78919823b62d55898e8012d554e7ef62aedee1df41e`。运行时观测覆盖 Orchestrator/SDK 与 worker 的共享映射，4 MiB 源地址和逐字节读回有独立收据。发布提交 `f7ed8c9`，公开页已回读两条记录。[Guest 实机映射](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-live-shm)
- 已完成前缀中的第 1 对基线快照端到端为元戎 9777.09、Mooncake 1047.43 ms。同一请求的快照准备为 4456.40/479.12 ms，本地模板元数据文件 fsync 为 4056.61/9.61 ms，存储同步上传为 80.43/69.86 ms。该对中较大的差值在进入后端上传前。第 6 对候选的存储同步上传为 211.60/70.65 ms，需要与完整配对和上传子阶段一起判断。
- 17:35 的已完成前缀为 16/40 对。64 次恢复、32 次独立新快照读回全部正确，32 个临时试验缓存均有回收记录。当前保留正式 40 对终态和独立文件分段两项验证。
- 17:41 核对前缀已完成 20/40 对，80 次恢复和 40 次独立快照读回正确，40 个临时缓存均有回收记录。另有第 14 对候选的慢样本，端到端为元戎 2501.61、Mooncake 1176.56 ms，同步上传为 798.26/78.04 ms，内存数据体上传区间为 797.31/77.65 ms。原始代码确认快照的内存和 rootfs 数据体均走 `UploadFramed -> OpenSeekable -> StoreFile`，相关区间也含制品就绪等待。当前 4 MiB 共享页批量准备入口为内存 `Put`。正式图表准备了两组各自同期的 Mooncake 系列，以各组元戎结果逐项标色，基于已有完整收据的夹具通过端到端、分段和 p50/p95 切换检查。单样本归因保留到完整收据后一并对外说明。
- 已把前 22 对 Checkpoint 的同请求阶段与 `sda` 的 1 秒采样关联，两种版本各 11 对。候选第 14 对上传段的 `sda` 利用率为元戎 86.47%、Mooncake 4.90%，候选 11 对上传期间的利用率中位数为 40.40%/4.90%。基线第 1 对模板映射段为 97.70%/18.10%，随后上传段为 5.72%/18.10%。天梯的根分区和 `/home` 位于同一 `sda`，该计数覆盖所有使用者。两侧按交替顺序执行，观测可描述测试时段的差异，单凭设备统计无法分配到进程。正式图表准备使用同次 40 对的真实收据，补充阶段对应的负载背景。
- 已在 GitCode 核对 PR #300 正文为 19,960 字符。正式摘要只替换性能章节开头，前后的审查范围、验证和历史章节原文保留。摘要生成器从完成的 Guest 收据、同步计时的 6,912 样本短读写收据及 15,552 样本扩容收据取值，含 4 行 Guest、7 行缓存、配对区间和 1/2/4 实例吞吐。用既有完整夹具验证表结构、缓存实际数值和长度。独立候选 `c3cfabf`、基线 `26af8de` 和 PR HEAD `08c0494` 均在 `yche`，上游 `master` 仍是 `ae9f39b0`，三条线相对上游的 29 个文件路径一致。17:50 完成 26/40 对，104 次恢复和 52 次新快照读回全部正确。线上正文等待本次完整收据再更新。

### 文件分片直接写入同节点共享缓冲区

- 独立 worktree `/Users/yche/.codex/worktrees/kasandbox-yuanrong-file-shm/KASandbox` 从 `c3cfabf` 分出候选 `345b67b`。仅变更原 PR 已有的 6 个文件，其中 1 个测试文件。SDK 随已验证版本交付的 `kv_client.h` 说明 `Create` 产出共享缓冲区、`Set(buffer)` 发布，且遇到未知结果应保留现有回收协议。
- `StoreFile` 的完整 4 MiB 分片采用 `ReadAt` 直接填充 SDK 提供的可写缓冲区，原来是读到 Go 临时切片，再拷贝到 SDK 缓冲区。按原配置从同一份数据计算分片信息，发布后仍沿用现有事务。尾分片、兼容路径和无可用共享缓冲的情况继续使用常规写入。进入填充后发生短读、取消或发布出错均按原上传失败协议处理。新增测试覆盖 SHA-256 启用时的直接读回、正常回退、短文件保留旧代。
- 天梯 `file100-direct-shm` 已核对 bundle，独立 worktree 是 `345b67b87ea428befff607443b21f1dcd1374e34`。控制器 PID `3418959`。普通与 `-tags yuanrong` 的 race 测试排在文件分段实测后，防止编译写回干扰运行中的时延。gofmt 与 diff 检查已完成。真实性能和 `pread64` 目标地址是否与独立读回、worker 的同一 memfd 区域一致仍待验证。17:57，Guest 完成 31/40 对，124 次恢复和 62 次新快照读回通过。
- `file101-shm-proof` 已在天梯排队等待 `file100` 的普通与 native-tag race 测试结束。实测用公开 `StoreFile` 写 16 MiB、另一进程 `WriteRangeTo` 读回，用 `strace` 锁定指定文件的四次完整 `pread64`，按文件偏移比对写入目标与读进程所借用的 memfd 地址。另查 worker 的同设备、inode、文件偏移以及持有 FD，逐字节核对全量数据。来源保证为候选 `345b67b`。解析夹具覆盖完整四分片并拒绝重复读，脚本清单 SHA-256 `cc976988beba0427e8eeba1b7043d4f0d90c3d86f6afeaba065ee0d0f02f8edf`，控制器 PID `3426013`。
- `file102-synced` 已启动控制器和汇总等待进程，PID `3429093/3429094`。确认上述共享内存取证及临时后端退出后，按 `c3cfabf / 345b67b / 345b67b / c3cfabf` 复用验证入口 `b2accdd`，测四实例、C1/C8 首波及复用下 16 MiB 文件写、4 MiB Put、4 MiB 范围读，共 6,912 个预期读回。Ms 用窗口整体重抽样比较 p50/p95 和同窗 Mooncake 差值。各窗均固定同步提交、目录通用计划、FD0、压缩和附加载荷校验关闭。18:05 Guest 已完成 36/40 对，144 次恢复与 72 次新快照读回全部通过。

### 40 对 Guest 终态与 16 MiB 文件写实证

- `guest98-prefault-guest` 终态 `bench=0 cleanup=0`、`reduce=0`，全部 160 次恢复与 80 次新快照独立读回正确，80 个临时缓存已回收，原前端恢复并处于空闲，临时角色和 PostgreSQL 均退出。对照收据 SHA-256 `41ddb9c6e828e51bd0471cfec20fd9fe84509815affb901dc6e4e646ee126972`。
- 候选 `c3cfabf` 启动加读回 p50/p95 为元戎 5674.58/6203.16、同期 Mooncake 5671.31/6190.42 ms。复用恢复为 1320.98/1877.61 对 1317.48/1409.36，快照发布 1226.74/2501.61 对 1189.99/2088.87，同步上传 58.69/296.01 对 74.02/99.92。前三项同窗及相对基线变化的配对区间均跨 1。最大差值第 19 对快照准备为 1447.48/459.09 ms，上传 296.01/65.47 ms；设备同期利用率 93.6%/3.5%。报告 `f07ee48`，PR #300 性能摘要已更新，原历史章节仍可见。 [端到端、快照阶段与设备背景](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-shm-prefault)
- 文件直写 `345b67b` 的无标签和实际 SDK 标签 race 测试均通过。`file101-shm-proof` 终态 PASS，4 次 4 MiB `pread64` 的真实目的地址与独立进程 `WriteRangeTo` 借用、同节点 worker 持有的 memfd 设备 / inode / 文件偏移全部吻合。16 MiB 逐字节完整读回，数据 SHA-256 `3e6258352ea1968d47fd4a617dd0c29cffb628d4fbe32e0c008e33591f19442e`，证据 SHA-256 `629a5e064040b5f0e9a770989f461c51c727e7c1ffa08bd9d1e55ac94a78f10d`。已推到 `yche/codex/yuanrong-pr300-direct-file-shm`，相对上游仍为 29 个文件路径。报告 `8a0929d`。 [文件直写共享内存实证](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-direct-file-shm)
- `file99-phases` 编译发现 Mooncake 插桩丢了 goroutine 的 `return`。实验未产生样本，临时后端已退出。修正并隔离重建诊断覆盖，`file99-return-retry` 清单 SHA-256 `0340f6d739e09bd10e5f7bd1beb90c1e5049708c97a5db65b34b83686b79836c`，PID `3485561` 等待无探针对照结束，原失败日志保留。`file102-synced` 正式四窗已启动，18:19 第一窗结束，其余继续执行。
- `file102` 前两窗独立核对样本哈希和后端退出。共 3456 次正确。第 1 窗 `c3cfabf` 的 16 MiB 文件写 C1 复用为元戎 21.38/26.49、同期 Mooncake 19.92/24.45 ms。第 2 窗 `345b67b` 为 18.39/20.46、19.58/24.03 ms。第 2 窗 C8 复用文件写为 30.05/34.79 对 70.97/93.00 ms。首波、Put 和范围读仍按完整四窗统计后判断。已用历史完整夹具验证报告 ECharts 和配对表的渲染结构，正式数据等待终态。
- `guest103-direct-build` 使用 `c3cfabf` 和 `345b67b`，沿用上一轮实际 Orchestrator 源码、Go 版本、模块锁和三个诊断覆盖。控制器 PID `3531088`，等待无探针四窗和文件分段验证退出后构建，避免构建 I/O 进入它们的计时窗口。`guest103-direct-guest` 控制器 PID `3541012`，固定上一轮 24 个制品、XFS、各 1 数据实例、FD0、同步提交和通用计划，目标 40 对和同样的 160/80 次读回。构建及 Guest 脚本清单分别为 `8a3061ed4bcf7b9cfd7accb3a8500850625f90e5eaeaef4053e03f37a7cdf3a6` 与 `ef59dca8669c84b15d904098c5375726daba902b12c2fbb64bd7952b404faabf`。

### 文件直写四窗和基线阶段归因

- `file102-synced` 已完成 `verify=0 / reduce=0`。6,912 个样本全量读回，四窗后端均已退出，未跨 WAL 段。正式收据 SHA-256 `e956909eea66d73e8f1474f9ef968e23dfe26b0c69855bdb5a346d113098a487`，配对汇总 `e3a3299f4045dd34faa3f6106cf25730dc5371ca0b8f6a309f5282ff1fe0ffb8`。16 MiB 文件 C1 复用基线/候选/同窗 Mooncake 的 p50/p95 为 21.56/23.45、18.31/20.46、19.81/22.96 ms。C8 复用为 44.31/51.20、30.03/34.82、70.48/92.72 ms。候选相对 Mooncake 的复用 p95 配对区间为 [−4.22,−1.41] 和 [−63.03,−47.25] ms。C1 首波相对同窗的差值区间跨零。C8 复用范围读 4.08/6.56 对 20.79/32.46 ms。
- C1 复用 4 MiB Put 的元戎 p50 从 8.75 升到 9.13 ms，差值区间 [+0.12,+0.58]，同期 Mooncake 8.46 ms。两档首波 Put 中位数仍较高。C8 复用 Put 的 p99 为 109.28 对 24.42 ms，元戎 70.74–123.97 ms 的 8 个请求全部落在第 3 窗同一波，发起时间跨度 29.00 ms，尚未归因到单个阶段。报告提交 `46c5fef`，PR #300 已保存四窗及回归数字并确认 Guest 历史表仍在。 [文件写四窗](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-direct-file-synced)
- `file99-return-retry` 已完成 576 个样本，诊断结果 SHA-256 `86f897e53bd39b21385338bf673e76ae317ffd9ef522859648225854be000f32`。基线 C1 复用完整操作 21.77/20.80 ms，SDK 分片写 10.86/18.61 ms，元戎还执行目录登记 4.06 ms、发布 3.52 ms，数据均为 p50。C8 复用获取分片缓冲为 7.38/0.54 ms，源读取 6.16/21.81 ms，SDK 分片写 25.25/63.62 ms。并行阶段按区间并集统计，登记、发布和 PostgreSQL 查询区间可重叠。报告提交 `47bd62b`，线上 ECharts 两块图表已核对场景及 p95 切换。 [同请求分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-direct-file-phases)
- `guest103-direct-build` 终态 `verify=0`，构建收据 SHA-256 `74d6b4b9c5d4c821d57347b307e4ea047d4b5ca38c35c03c46a63d8df556f356`。两侧运行前已读回全量固定制品（24 件，共 1,817,165,233 bytes）。18:36 `guest103-direct-guest` 完成第一对，4 次恢复和 2 次独立新快照读回均正确。PIDs `3541012/3638032` 在运行。

### 4 MiB Put 剩余差距的同条件分段

- Guest 复跑的 `c3cfabf` 编排器 SHA-256 为 `a0b284c63f557dcf77191d1f6d75a1cf0bfb52d40752c44459d9579fb671c100`，与上一轮同一候选的 ELF 逐字节一致。直写候选 `345b67b` 的编排器 SHA-256 为 `524709aadf11f70d00f6dce1eaba801aac1af5461a80b29419e8aa11d4532fe0`。
- `guest103` 现场映射收据 SHA-256 `cd35fc8636403a3168e6f4e25291bec20bc3d53bd0077e25996aebc49c87e17a`。第 8 对基线和第 10 对直写各观察到 16 个编排器与同节点 worker 同时共享映射的 memfd，映射设备号、inode、文件区间和 worker 打开的对应 FD 一致。两对的 ELF 及前端就绪收据与读回记录匹配，两次 Guest 恢复和一份新快照逐字节检查均通过。完整性能结论等 40 对收尾。
- 12 对已完成样本的快照追踪收据包含原始 trace 前缀哈希 `01dc8f3c237d6b04a5f19db47934c092d32d6e284beb309c727c7a643be6a6f0`。文件直写组第 2 对的快照总耗时为 7634.58 / 1002.17 ms，制品准备为 4909.30 / 417.33 ms，就绪至开始上传为 1104.24 / 11.46 ms，同步上传为 498.51 / 71.44 ms，均为元戎 / Mooncake。制品准备时宿主 `sda` 利用率 94.48% / 4.11%，写请求平均等待 103.24 / 3.30 ms。设备采样覆盖同盘全部进程。此处只记录慢样本发生在哪些阶段。
- Guest 报告加入 `Sandbox.create`、Guest 连接、4 MiB 读回三个区间，以及快照准备、fsync、同步上传和两次同 ELF 的复现表。ECharts 三个视图及 p50/p95 的同窗颜色逻辑已用夹具验证，发布前还要核对 40 对终态、映射收据与构建清单。
- 第 2 对里，`cow-export` 返回到准备结束是 3,521.57 / 10.58 ms。已核对固定 runtime `e9ae55e` 的 `pauseProcessRootfs`，这个区间包含 `LocalDiffFile.CloseToDiff` 的 `File.Sync`、本地差分收尾和元数据生成。原始应用追踪没有对第 2 对的这些调用分别计时。第 20 对另用只匹配两份编排器 ELF 设备号和 inode 的内核探针，匹配同一受控 Checkpoint PID。元戎 / Mooncake 的 rootfs 差分文件 fsync 为 67.07 / 4.40 ms，分别占导出后区间 111.66 / 9.05 ms。探针日志前缀 SHA-256 `b5cda202c48a860c666e595fd893a01c8947e4cdcb25e46dbdf36e9a14bf1dfd`。收尾报告将同时列出应用区间和探针覆盖到的系统调用。
- 24 对的 96 次读回通过 Guest ID、SDK 记录、Create RPC 和 trace ID 逐条匹配，归约收据 SHA-256 `19bd609382d3c4fa7392d5398482a930a325c0be6cb513d5db1c48b6aee88bef`。直写候选组首次恢复的 4 次模板 Blob 读取区间并集 p50/p95 为元戎 31.47/34.17、Mooncake 10.81/22.13 ms。复用前端组两侧均为 0 次。首次恢复时 NBD 设备就绪 p50 为 32.51/23.84 ms，UFFD socket 就绪为 10.52/10.37 ms，等待 envd 为 821.36/810.54 ms。初始化与日志可重叠。模板 Blob span 从共享缓存包装器取样，包含缓存和后端读取。未把没有请求归属的异步范围读计入 Create。报告增加首次和复用恢复两个内部阶段视图。
- 按输入及覆盖文件 SHA-256 复核 Put 的四窗各 7 份插桩文件、覆盖清单与运行入口。相同候选的两窗覆盖源码逐字节一致。
- `guest103` 第 25 对完成 100 次恢复和 50 次新快照的字节校验后，前端停止脚本遇到 cgroup 已空而 supervisor 尚可见的退出窗口，恢复路径又撞到已有日志名。原任务收据保留 `bench=1 cleanup=0` 与 `run=1`，临时后端和 PostgreSQL 退出收据通过。归档的 25 对读路径追踪 SHA-256 `bb3fc4f22013e0b65039a1860a774c6945266f247e9d358e5fa50b310139fc46`。已恢复原元戎前端并核对其 ELF、配置哈希和 VM/NBD 空闲。旧数据未动。下一次 Guest 编排补齐进程退出等待、幂等的就绪收据读取和重试日志命名，已用现有脚本检查语法与 PID 状态判定。
- `put104` 的等待器因前序返回失败退出，各测量窗尚未启动。独立核对 Guest 清理、原前端恢复、四套覆盖文件后，从原四窗参数重新启动 Put 序列。新控制器 `3689853`，执行脚本 SHA-256 `9cb782a5038d9663e140534f842b0e5ea452cb6406f47f3b9789355c56c9b06b`，初始失败收据保留。
- 四窗终态 `reduce=0`，2,304 个 4 MiB Put 均成功并读回校验，后端与目录均退出。分段收据 SHA-256 `95fef8c0c65cbae1df33a3e4ae1ab5e6636c1207851fe3567b087a59bff56422`，客户端 SQL 区间再分段收据 `cb5aff344e10ac2b50e8d853718af64205110b697f4083cbf777d1e90f53b53c`。直写组的 p50/p95（元戎对同窗 Mooncake，ms）C1 首波 17.65/22.27 对 14.58/16.08，C1 复用 8.90/10.73 对 8.48/9.54，C8 首波 25.46/33.17 对 22.66/32.22，C8 复用 13.25/15.49 对 15.93/23.28。基线第 1 窗 C8 复用最慢 86.12 ms，准入 SQL 74.19 ms。直写第 2 窗 C1 首波最慢 147.84 ms，准入/发布 SQL 63.02/62.67 ms。四窗统计 352–359 次 WAL 同步且未跨段。末窗内核探针只捕获到退出时的文件同步，未用于给这两个长尾下 WAL 结论。
- 网页 `0c67498` 新增四窗分段与 ECharts，线上 p50/p95 切换确认。PR #300 正文已更新归因结论和 25 对 Guest 中断状态，候选代码仍在独立分支。[四窗分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-short-put-phases)
- `guest105-direct-guest` 已使用固定 `c3cfabf`/`345b67b` ELF、相同 SDK、24 个制品、XFS、同节点各一数据实例及原配对轮换顺序重开 40 对。只更新退出等待、就绪记录保留与控制日志冲突处理。控制器 `3758042`，脚本清单 SHA-256 `8ddc48556610368859a488918b9ba7a15c458e2682adca752341dca460b5b00c`。
- `put104` 的 1,152 个元戎请求都记录到两条准入 SQL。直写候选 C1 首波 p50 的命名空间锁为 0.773 ms，首批持久化意图为 8.740 ms，发布为 5.661 ms。C1 复用分别为 0.257、3.166、3.038 ms，两组准入 SQL 外时间均约 0.1 ms。C8 首波准入 SQL 外 p50 为 6.464 ms。收据 SHA-256 `874e54c03f6573182b28093aebcf660ce6c2e0964d81021bcbeb6cc6344da9fe`。按各窗记录的 WAL LSN 用 `pg_waldump` 复核，全页镜像各为 162,760 B，占 11.04%–11.63%。
- `guest105` 第 2 对文件直写、第 4 对基线分别核对到 16 个客户端和 worker 匹配的同节点共享 memfd，映射收据 `70956ff51be6669466aebde08032ec88c1398b06ad291bce98fd5c5229def764`。就绪收据、实际 ELF、两次恢复和新快照读回逐项匹配。按目录 cgroup 复用已验证的 `XLogFlush`、WAL 锁与 `fdatasync` 探针。首批覆盖的第 2/3/4 对同窗元戎上传为 40.27/114.42/135.01 ms，其中 `fdatasync` 的重叠区间并集为 28.92/107.07/116.87 ms。聚合收据 SHA-256 `244d3ced08d59755511d67e7408448815b95d9a1968abb36c13735d107b918a7`，事件只能按实际目录和上传时间归属，不能映射到单个分片。
- 复核旧版 `catalog92-plan-trace` 的通用计划 40 组元戎单并发。首波准入 p50 11.59 ms，其中规划 3.55、执行器 3.97、提交 3.13、同会话 fdatasync 2.76 ms，提交与同步嵌套。复用准入 p50 4.10 ms，规划 0、执行器 0.98、提交 2.48、同会话 fdatasync 2.35 ms。用于定位旧版首波的 CPU 与同步开销，新版 `put104` 只证明了客户端 SQL 边界。
- 读路径候选 `3dbdafa053c23397617157bf145a8e84c032d4af` 基于 `345b67b`。Guest 的 Blob 缓存整对象读取使用 `bytes.Buffer`，此路径复用已有共享读缓冲区，直接拷入目标 buffer，少一个 Go 载荷副本。一般 writer 沿用原接口路径。更改仅涉及 `storage-yr/read.go` 和已有测试，覆盖跨分片整对象读回、旧版本校验及损坏分片。天梯 gofmt 通过，已核对两份源码哈希。单测控制器 `3778190` 等待 Guest 收尾，届时独立运行无标签与 SDK 标签的 race 测试，避免编译回写影响 Guest 数据。
- `blob107-formal` 控制器 `3785779` 已排队，等待 Guest 完整终态和单测收据。按 `345b67b / 3dbdafa / 3dbdafa / 345b67b` 固定资源运行现有无插桩验证入口，重复比较 32 KiB 和 4 MiB 的 `Blob.WriteTo`。每窗两侧各 4 个数据实例，C1/C8 首波和复用、各 16 个试次，两种大小合计 4,608 个样本。后两窗反转大小顺序。32 KiB 贴近输入模板的短对象，实际短对象范围 757 B–187,704 B。依赖文件清单 SHA-256 `1dc4705d20fd5aa89cbd601e9985f1f73317142a457dfb1c155c81412fca2ce7`，运行脚本 `b703cc1fccaa499f6d230184018f2786cb9e7416a5df45855b4e7bc9049821d1`。候选通过 Git bundle 固定提交，待测试时从同库建独立 worktree。
- `guest105` 目录探针已结束，匹配 10 次正确读回的 Guest 上传。WAL 同步与上传重叠占比中位数 69.43%，其中重叠最长的是第 7 对，118.16 / 127.83 ms。10 次对应区间均未覆盖 checkpoint。原始日志 SHA-256 `5c7332fc09d84315fb8c7c8deeec3251e00fb85a5c81a3ee379849fcbd104597`，联结 `f6c1e7f5fef86a4da6e9abc51cb28d9efb8c91fd2fc8edcbb2d950cb52a8c033`。设备日志的两个重复秒级时间戳已按歧义整秒排除，设备区间聚合仅使用完整覆盖的配对。
- 单分片目录准入候选 `7fbf05eb1e6fdbebb2749bbed5ba0979283397fd` 独立基于 `345b67b`。单分片登记仍在同一隐式事务里记录对象、上传与完整意图，PG 参数由三组数组改为三个标量。批量路径、同步提交、错误回退和 schema 沿用原实现。生产只改 `storage-yr/catalog/postgres.go`，另将已有 PostgreSQL 的锁、回滚、并发冲突用例扩充为单分片及批量子用例。go fmt 已在天梯核对，源码 SHA-256 `414620b1e85472a379600ade217c393164e4a0e4f74a166b936a68c200891857` 和 `f26ab6ecaa9a002af26dbcb7526c06ec77aa939afb324ee95581cfd061ec7da9`，未发布性能结论。
- 真实 PostgreSQL 16.15 目录 race 测试控制器 `3797561` 等待前序退出证明，使用只监听私有 Unix socket 的临时数据库，脚本 SHA-256 `82ad32af4b52a2e74608040c1417df697f4ff80613fdf2d751c462ff2ccbf0e0`。测试成功并清理后，`put109-scalar` 控制器 `3805957` 执行无插桩基线/候选/候选/基线四窗，按同一4实例部署、C1/C8 首波及复用比较同期 Mooncake，共 2,304 个 4 MiB 样本，另比较客户端启动加首波。脚本清单 SHA-256 `7fd39c6baeda41b8b5a57aefd50c0c068dd20bdda78d3985667d93e5ed7bf52f`。Guest 和两项读路径工作仍是独立证据。
- 在天梯的另一 NUMA 节点、临时内存文件系统和私有 Unix socket 上，对两份源码抽取出的登记语句执行 PostgreSQL 16.15 实际验证。通用计划从 17 节点和估算成本 9.28 降为 15 节点和 8.47，原 `unnest` 节点估算 10 行。两条语句各写入一个完整 4 MiB 分片登记，标量分片被约束拒绝返回 `23514`，对象、上传和分片三处均无该请求残留。临时数据库已正常退出，收据 SHA-256 `1d1970ded4bdab1cd0c94e458ceff9230c6dfadc142a2fb5e2d60f5285e057ab`。性能看持久盘四窗。
- `guest105` 第 25 对的两侧正常关闭，已越过前次退出竞态。取两轮前 25 对中相同的 12 对文件直写，编排器 ELF、输入和配置逐项一致。元戎前端启动加首次读回 p50 从 5,714.58 变为 5,633.61 ms，复用从 1,343.43 变为 1,354.40 ms，同步上传从 44.05 变为 102.80 ms。两轮较后、无本轮目录探针的 6 对直写上传 p50 为 105.15 和 105.40 ms。收据 SHA-256 `af5e192762fae9c10287c1fcb67f18014c2ffa8dcbaae5d9a2299b542b9f4337`。完整报告已准备共同 25 对的复现表，量化候选仍以本轮全量 40 对为准。

- `put104-phases` 已在天梯启动控制器 `3649530`，脚本收据 SHA-256 `3dbc42163da1c4bfffc2b2cece4d66e9e2b82124e76d16ab705c09241e343a86`。等待 `guest103` 恢复原前端、退出临时后端并生成完成收据。以 `c3cfabf / 345b67b / 345b67b / c3cfabf` 固定四实例、FD0、通用计划、同步提交和现有验证入口，预期 2304 个读回。两腿相同版本使用同一份插桩源文件绝对路径。
- 每请求分别记录适配层入口、目录登记和 pgx 调用、SDK 准备、放行、载荷发布、manifest 和目录发布。分析准备与登记、载荷和 manifest 的实际区间并集。Mooncake 记录同一入口的 key 锁、查找及 SDK 写入。阶段提取已用历史实测的 16 个元戎请求核对 API 边界及实际准备路径，两版 Mooncake 覆盖保留返回码。文件候选与基线的内存 Put 路由一致，当前准备代码的共用方式有改动，等待分段定位差异。
- 18:43 `guest103-direct-guest` 已完成 6/40 对，24 次恢复与 12 次新快照独立读回正确，基线和直写各完成 3 对。逐样本的运行 ELF 哈希对应选定版本，当前无缓存回收错误。

### 文件直写 Guest 终态与单分片 SQL 四窗

- `guest105-direct-guest` 终态 `bench=0 cleanup=0`、`reduce=0`。40 对共 160 次恢复和 80 次新快照独立读回均正确，80 个临时缓存已回收，原前端原配置恢复并处于空闲，临时进程均退出。原始汇总 SHA-256 `5f83d5b409014fa842a96c16b2db41712471c7286bc275705428812023fb5614`，配对汇总 `f065cd2b8047e046d7f999d4d2dbac2321a735e97135bc6d62076b6c8eab4c99`，160 个 Create RPC 还原阶段收据 `bbd6ebba92b0576562a007bf67f339aa72da06d2b9de8c528c788134b14a9abb`。两版真实编排器和元戎 worker 共享文件映射的收据为 `70956ff51be6669466aebde08032ec88c1398b06ad291bce98fd5c5229def764`。
- `345b67b` 端到端 p50/p95（ms）按元戎 / 同窗 Mooncake 排列。启动加首次完整读回 5623.59/6098.43 对 5706.08/6273.72，复用前端 1374.81/1865.95 对 1345.39/1498.66，快照同步发布 1393.11/2176.24 对 1190.59/2033.00，同步上传 102.80/237.20 对 75.96/91.78。快照和上传对 Mooncake 的配对比值区间含 1，使用各自同窗 Mooncake 归一化后，候选相对基线的配对比值区间分别为 [1.037, 1.622] 和 [1.087, 2.175]。暂留独立候选。报告提交 `a00f0dd`，线上内容 SHA-256 `d3697c562c1a2c6db0c01658e70fbe1a4b8d68a01ad694b19ece05d4b4a3c2de`，已查验 ECharts 快照写入 p95、绿红标记与 PR #300 保存结果。 [部署、映射及操作分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-direct-file)
- 第 27 对的慢快照在制品准备和上传均有放大。准备 952.20/492.58 ms，本地元数据文件 fsync 114.49/4.59 ms，存储同步上传 272.86/65.68 ms，其中内存数据体上传 272.41/65.36 ms。快照本地盘与目录 PostgreSQL 所用的根、home LVM 物理盘同为 `sda`，该对上传时段主盘利用率 96.2%/2.9%。以双方上传时段主盘利用率均低于 20% 作事后筛选，文件直写组仅有 3 对，上传中位数 40.77/76.42 ms。全样本延迟保留原值，低负载子集用于设计下一轮固定设备负载的验证。
- `scalar108-unit` 在隔离的 PostgreSQL 16.15 执行真实回滚、并发身份和锁的单分片及批量 race 测试，终态 `verify=0 cleanup=0`，日志 SHA-256 `1b146034b463c2cab97877b14a34e0d85fee92543655e637ed3ae1482efe4ca3`。`put109-scalar` 无插桩四窗 `reduce=0`，2,304 个读回正确，无 WAL 段切换。候选与同窗 Mooncake 的 C1 首波 18.14/22.81 对 14.10/15.11 ms，C1 复用 8.62/9.73 对 8.49/11.65，C8 首波 25.73/33.34 对 21.90/31.83，C8 复用 13.04/15.82 对 15.65/24.06。C1 首波 p50 的同窗差值区间为 [2.68, 5.97] ms，冷写差距仍存在。配对汇总 `2e8cd9247442e23e7ddc5329a1646ffc527124c68cbeec3745ac200e1f5dd75a`，运行收据 `e28ebd35db5574b1e44ec3dc9f37a914ba0e24297d79238c642d72089e518b96`。
- `blob106-unit` 无标签和实际 SDK 标签 race 测试 `verify=0`。原 `blob107-formal` 等单测收据时提前退出，未启动后端。在单测终态及四个 `put109` 后端全部退出后，以原脚本、同一 bundle 重启，控制器 PID `3990274`。源文件哈希已通过，第一窗完成，首轮 `await_units=1` 终态、PID 和日志另存。
- `scale110-file-shm` 已通过天梯预检并排队，控制器 PID `4033625`。固定 `345b67b`、通用计划、FD0、同步提交及原验证入口，规模顺序 1/2/4/4/2/1，每侧 8 CPU、24 GiB 服务内存、12 GiB 载荷容量，六入口共 15,552 个读回。等整对象读实验四窗完成和临时后端退出后才启动，避免并发计时。运行清单 SHA-256 `9a00a55ce857b83a7afaa385217179321affd91748b2a3204ec6047d38f832ff`，归约清单 `f87feb4ab909d7115f557c110a75ae7be8c22e6d689ee9b7bfbeafcddc2c85a8`。
- 社区上游从 `ae9f39b` 更新到 `934e2af`，净变化位于 5 个 AgentEnv 文件。将 PR #300 的 `08c0494` 在独立 worktree rebase 到 `934e2af`，得到 `b5bde938d9938f4dea4931873a8ff8ac1075ace9`。七个提交的 `range-diff` 均为等号，仍为 29 个文件，`git diff --check` 通过。已核对 GitCode fork 的 `yche/codex/yuanrong-pr300-rebased-master` 和 `yche/codex/yuanrong-pr300-scalar-intent` 分别指向 `b5bde93` 和 `7fbf05e`。PR 来源分支仍为 `08c0494`，rebase 分支尚未执行独立运行验证。

### 整对象读、实例复跑和 rebase 验证

- `blob107-formal` 终态 `reduce=0`，两档 4,608 次完整校验通过，全部后端退出，八档均未切换 WAL 段。32 KiB 并发 8 首波元戎候选 / Mooncake p50/p95 为 12.78/22.04 对 3.34/4.76 ms。4 MiB 并发 8 复用的元戎基线、候选、同期 Mooncake 分别为 8.30/11.44、4.89/7.29、12.64/18.85 ms。候选 `3dbdafa` 已推送 `yche/codex/yuanrong-pr300-blob-read-buffer`。配对汇总 SHA-256 `82223efbd5daf259254883472f17fc46438279aa75358cfe03e53855cafcfeb5`，窗口 `834193aba58492d5cbc59a47a07f40e87071bd16d7abca8b81bbdd26e47971fc`，报告提交 `07546c7`，PR 已核对实际保存。 [正式整读与 Put 四窗](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-blob-read-and-scalar-put)
- `scale110-file-shm` 六窗已完成 `verify=0 / reduce=0`，15,552 次校验通过，无 WAL 段切换。固定 8 CPU、24 GiB 内存和 12 GiB 载荷预算并改变每侧实际数据实例数。1/2/4 并发 8 复用 Put 吞吐 p50 元戎为 1,953/2,143/2,237 MiB/s，Mooncake 为 1,582/1,513/1,662。16 MiB 文件写为 3,484/3,615/3,738 对 1,354/1,466/1,663 MiB/s。吞吐提升分别为 14.6%、7.3%，每侧总 CPU、容量和控制面数不随 worker 扩大。配对汇总 SHA-256 `e76561f051abd9703efca58cca9169fa388fd56375ece3c7bd536925eb00623d`，运行收据 `7ee82c10f9579e8a19c2fea4987d3c97d6fa788d1034e0ae93c65da29ec48c32`。
- `rebase111` 最终 `verify=0 cleanup=0`。天梯 worktree 落在 `b5bde93`。遇到缺少 Git 上游合并历史时换完整 bundle，保留原失败收据。Go 1.25.4 官方 storage-yr 入口、真实 PostgreSQL 16.15 catalog race（16 个通过项，零跳过）、实际 YuanRong SDK 标签 race、16 项 Helm 断言及两份 DaemonSet 严格服务端 dry-run 均通过。PostgreSQL 私有 Unix socket 的目录访问权限修复后只补跑其余门，保留先前 Helm 和官方单测收据。6 项证据清单 SHA-256 `566a250f31901239fd5e6f151874553880d98f7a74360cddfdd8b59a1d57a330`。
- `blob112-read-phases` 终态 `reduce=0`，576 个请求通过完整校验并对应到 PID 与请求序号。32 KiB 并发 8 首波 API p50 12.54 对 3.34 ms。元戎目录准入 5.164 ms、连接池获取 4.355 ms、建连 4.306 ms 三者嵌套，目录解析另为 2.679 ms。借用载荷视图 0.452 ms，对端 SDK GetInto 1.613 ms。C1 首波目录解析 2.642 ms，复用 0.249 ms。汇总 SHA-256 `5af0256e340168425699d2c3ae9c186b4e3b362595b8e16e07cf98d96915c843`，窗口 `b3d41d2c39176ac5abad64b817c36ee051a4062d37dd9abba6b448b52d413427`。
- `catalog113-read-ready` 用同一 `3dbdafa`，按 A–B–B–A 比较默认 cache_statement/0 最小空闲连接和备用 exec/2 最小空闲连接。四窗各自对照相同资源和同期 Mooncake，覆盖 32 KiB 整读与 4 MiB Put，分别比较 API 与启动加首波，防止把时延移到建连。控制器 PID `216000`，脚本清单 `5e65ec66c3264d56dec2699dab1a8a7628094aa902db950c4b4bba37b0131a21`。

### 目录配置终态与读租约合批

- `catalog113-read-ready` 终态 `reduce=0`，四窗 4,608 次逐字节校验通过，八档均无 WAL 段切换。32 KiB 并发 8 首波的 API p50/p95 从 12.86/22.08 降到 5.71/7.25 ms，同窗 Mooncake 为 3.35/5.29 ms。客户端启动加首波为 298.25/316.72 → 288.72/348.89 ms，同窗 Mooncake 为 493.36/910.79 ms。32 KiB 并发 1 首波 API 从 5.97/6.40 上升到 6.84/7.58 ms，复用也变慢。4 MiB Put 并发 8 首波 21.58/29.34 对 22.52/29.48 ms，并发 1 首波 19.43/22.34 对 13.77/15.74 ms。保留原默认配置。汇总 SHA-256 `7ddc6481c4b46ac1b7f329520fdaf155c3577bde207421dafee483929a4b6b30`，窗口 `5372aed84b1fb92512edb4bc854f0b75cafd5a8f3e76c11528db6ff6dbb38d4e`。报告发布提交 `833a4d6`，ECharts 启动加首波视图和 PR #300 已人工核对。 [目录连接与首波](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-catalog-cold-read-ready)
- `94faea4` 是独立合批候选。整对象 `WriteTo` 的命名空间共享锁和当前代解析使用同一 pgx Batch。显式 READ COMMITTED 保证锁等待结束后的解析使用新快照，取得的会话锁继续保护载荷读取，缺失对象也释放锁。复用现有 Catalog 锁、扫描和 manifest 逻辑，修改四个已有文件，累计仍为 29 个文件。Go 1.26.5 的仓库 race 和实际 SDK race 均在真实 PostgreSQL 16.15 上验证，隔离测试覆盖默认 REPEATABLE READ 会话中读等待排它锁、当前指针提交后只看到新状态，以及缺失场景释放锁。前序 `batch114-unit` 为 `verify=0 cleanup=0`，证据清单 SHA-256 `5cebd5750d0b403edbcdf9782b54d1ddbdaed4f59eb513693f11aaba79c71513`。已核对 `yche/codex/yuanrong-pr300-read-catalog-batch` 指向 `94faea41bc929b5fced4d8735f3b52e5d5127930`。
- `batch115-read-lease` 控制器 `341736`。按 `3dbdafa / 94faea4 / 94faea4 / 3dbdafa` 实际四实例对照 32 KiB、4 MiB 整读，各侧固定 cache_statement、最小空闲连接 0 和同步提交。首窗已完成，四窗将比较相同客户端配置下的 API 和启动加首波。运行清单 SHA-256 `6609d923c29de4d76efeca6dfb822db1c4021da7bd0d0506c16e84be82cb2402`。

### 整读合批终态及借用读 Guest 重跑

- `batch115-read-lease` 终态 `reduce=0`，4,608 次整对象逐字节校验正确，八档无 WAL 段切换，四窗后端退出。32 KiB 并发 8 首波 API p50/p95 为元戎基线 12.79/21.93、合批 13.48/21.63、同窗 Mooncake 3.41/5.11 ms。元戎启动加首波为 296.21/338.66 → 307.93/342.77 ms。同窗调整后的首波 p50 和 p95 区间均跨零。4 MiB 并发 8 复用为 4.89/7.49 → 4.72/11.98 ms，同窗 Mooncake 12.51/19.85 ms。所有元戎超过 20 ms 的该类样本集中在两波，第二窗试次 14 有 2 个，第三窗试次 4 有 8 个，第三窗最大 131.86 ms。此次无阶段追踪，无法将尾时延归到目录、SDK 或宿主机调度。合批保留独立分支。汇总 SHA-256 `6034397125c1fdc8b64ae67a9808f45a823b4feac27984fe1f4e2cac82824ec3`，窗口 `5458e3e2e9acef620e84fc3114c8e2bdad0d404c473e00a0a26686d666e2a803`。报告提交 `25f227b`，已核对 p95 ECharts 和 PR 保存结果。 [目录合批对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-batched-blob-read)
- `catalog116-idle-only` 控制器 `419438`，首窗完成。沿用 `catalog113` 的同一二进制、相同实例、32 KiB 整读和 4 MiB Put，查询模式均固定 cache_statement，只改元戎最小空闲连接 0→2。报告仍包含启动加首波，避免把延迟移出 API 后误作总收益。清单 SHA-256 `4f6922d6f2835ef4f69170456e5a044bbe57a6a5724f074a2f9ebadc6c3f7ad1`。
- 已启动 `guest117-borrowed-build` / `guest117-borrowed-guest` 控制器 `471825/471832`，依次等待独立连接池四窗结束与编排器构建。两侧固定读写配置和旧试验的薄适配、工具链、24 个制品、XFS、共享内存及 FD0。比较 `345b67b` 与仅调整两份已有文件的 `3dbdafa`，且基线 ELF 必须与 `guest105` 文件直写臂相同。继续使用完整 40 对和原 160 次恢复、80 次快照读回。已读核对现有前端进程身份和原配置哈希。构建脚本 `0339fa75dd13826b059da2c0f4d62e715f2286b65903e2c13379f4e166e5343e`，Guest 清单 `142364bd5dd836b8a29c0d30cdcc67d296e409a1c1424438d1e29f4058944bd0`。同文件共享映射观察器 `489787` 等待本次具体后端和前端就绪。

### 空闲连接单变量与借用读上游候选

- `catalog116-idle-only` 终态 `reduce=0`。同一 `3dbdafa` 编译产物，固定 cache_statement、FD0、通用计划、同步提交和每侧四个数据实例。4,608 次逐字节校验通过，八档无 WAL 段切换。32 KiB 并发 8 首波 API p50/p95 为元戎 12.94/21.86 → 6.09/7.13 ms，同窗 Mooncake 3.36/4.74 ms。元戎启动加首波 294.58/347.96 → 297.59/354.79 ms。并发 1 首波为 5.77/6.34 → 7.01/8.25 ms，同窗 2.90/3.85 ms。4 MiB 单并发冷 Put 为 18.05/25.27 → 19.75/163.82 ms，同窗 14.50/15.83 ms。Put 窗口 WAL 平均同步耗时依次为 2.77、5.02、6.38、4.14 ms，合窗数据未将异常归到单请求。默认保留原值。汇总 SHA-256 `59172239bc3b560bc88904ec9a68f903fe75a92cfd81158e031d7c00fe048dc8`，窗口 `522443a78667adc2fc8e7d5aea0c7bbf232eb97d84cf0f8d7bc9bfc4a9d53eec`。报告提交 `3b3db28`，已核对启动加首波 p95 图表与 PR #300 保存结果。 [空闲连接单变量](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-catalog-idle-only)
- 将 `3dbdafa` 在独立 worktree 以 `--rebase-merges` rebase 到社区 `934e2af`，得到 `0b3eaf5343f49bf00fb6a4d17c86e6dec8e26e3b`。保留 25 个提交，存储、Helm、部署、README 及单测入口与待验证版本逐字节一致，完整结果树与 upstream merge projection `b2647902` 相同，相对社区仍为 29 个文件。已核对 `yche/codex/yuanrong-pr300-borrowed-rebased` 指向 `0b3eaf5`。该分支等端到端数据，现阶段单独保留。
- `guest117-borrowed-build` 已通过 `verify=0`。基线 ELF SHA-256 为 `524709aadf11f70d00f6dce1eaba801aac1af5461a80b29419e8aa11d4532fe0`，与前序 Guest 直写臂完全一致。借用整读 ELF 为 `59745fc53ab7561641390cf2fc6eddfe8a9b65f982b41440dc3dc3a8cd00d5f2`。两侧取回全部 24 个输入制品并校验，实际开始 40 对 Guest 样本采集。完整结果仍以两侧新快照逐字节读回、共享映射证据和清理终态为准。
- `guest117` 共享映射观察器以 `observe=0` 结束。基线第 1 对、借用读第 2 对分别确认编排器与同节点 worker 共享 16 个 memfd，文件设备号、inode、FD 与映射区间匹配。两侧证据分别关联实际 ELF、前端就绪收据及对应两次元戎恢复和新快照读回。证据 SHA-256 `a8d679d39ea1fb281e3f2ebdcf92d211c89638b7d70859aaa2fa7effc621bc58`。01:26 已完成 2/40 对，8 次恢复和 4 次快照读回校验通过。收据下载、设备分段和报告渲染入口已在本地准备，等待完整终态。
- 对 `guest117` 首 4 个完整配对实际运行恢复日志与设备匹配，16 次恢复逐条关联到 Create RPC 和 trace ID。每侧首次恢复各有四次模板 Blob 读取，复用前端的新 VM 轮次无此类读取。分段收据 SHA-256 `c94b7108c090c8a6a49ab2c0948a31cb11a49e868911bbfcf7e3ca691e27ce79`，设备匹配 `fc6856c22c6400d0be4d776f7b76ff3ca4ae6043f8ac40e9ef18348e2ff514af`。01:35 已完成 8/40 对，32 次恢复和 16 次快照读回通过，已回收 15 份临时缓存，当前无缓存回收错误。
- `rebase118` 已排队，控制器 PID `613292`。独立 worktree 使用完整 Git bundle 固定 `0b3eaf5343f49bf00fb6a4d17c86e6dec8e26e3b`。等待 Guest 控制器退出、临时后端关闭及原前端恢复后，运行官方单测入口、真实 PostgreSQL、带 SDK race、16 项 Helm 断言及两份 DaemonSet 服务端严格 dry-run。脚本 SHA-256 为 `7f2a9d3e739eacc4e2e0395d6b8eb6575b90dd49c578db82b8b49b581356d058`，源码 bundle 为 `5020f7c35cf259e2f40c59a6f4d6d16a370b8abb7c189ac9b7490a190e363f59`。29 个文件的实际分布为 native 6、catalog 4、storage-yr 顶层 12、部署与 Helm 5、仓库 README 和单测入口 2。
- 六入口扩容报告已补充精确复跑命令，固定已确认在个人 fork 的验证器 `b2accdd` 和核心 `345b67b`、runtime 薄接入补丁、CPU、目录 DSN、12 个试次与六窗实际实例顺序。在天梯曾执行的第 3 窗为 2,592 个通过，失败和退出错误为 0，实际产物的模块绑定正确且有可执行文件 fsync 收据。验证器 `main.go` 与实际编译输入 SHA-256 均为 `823bfc273dea180d5891b39a31d2e494ad58031c0eda4eb39df2b3bb1a37da87`。报告发布提交 `3c1a05d`，线上命令已核对。 [扩容复跑命令](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-direct-file-scale-reproduce)

### 借用整读前 12 对调用链

- 首 12 个完整配对的 48 次正确恢复均能匹配 Create RPC 和唯一 trace。候选每侧 6 个样本，元戎 / 同窗 Mooncake 的首次模板 Blob 区间并集中位数为 31.62 / 7.41 ms，就绪后首次完整读回为 1779.44 / 1901.30 ms。复用前端再起 VM 为 1353.45 / 1327.58 ms，未观察到模板 Blob 调用。已核对薄适配的调用路径，整对象本地缓存未命中时把 `*bytes.Buffer` 原样传给 `Store.WriteTo`。当前模板阶段 spans 覆盖缓存检查和写目标的整体时段，无法判定每个 span 的实际缓存命中与否。恢复收据 SHA-256 `37d232967a5ff612819289d06d988cc2bee084d3da311e7750308b9d3b48a1b4`。
- 同 12 对的 24 次快照各自匹配 Checkpoint 调用。候选组快照同步发布中位数为 1125.07 / 1228.06 ms，同步上传为 43.66 / 81.32 ms，内存数据体上传为 43.48 / 76.57 ms。文件直写基线组本轮同步上传为 42.38 / 74.33 ms，上一轮同一 ELF 的完整基线对照为 102.80 / 75.96 ms。本轮两个版本的 SDK 写入实现一致，设备统计为整盘指标。留待完整配对与尾时延后确认复现。上传收据 SHA-256 `0917d1eff62942874e3305dca0517d045008f1fd32fbab5ab3c1166ba1ca031b`，设备区间收据 `2dbc13c62e8bfb46ee5cae07b8b2ece54ca28ee5c4a3ab90e90172aac91ff35d`。
- 发布脚本已固定现网页的 Git 提交与线上内容哈希。用上一轮完整收据构造本地渲染夹具，检查 ECharts 数据与颜色、页面锚点、插入重放和非成功终态拦截。正式页面等待 `guest117` 完成。

### 分区空间中断及同配置复跑

- `guest117` 在第 16 对启动前触发 `/home` 的 8 GiB 空间保护。终态 `run=1`、`bench=1 cleanup=0`。此前 15 对的 60 次恢复和 30 次新快照读回均通过，30 份临时缓存回收完毕。已核对原前端及配置恢复、两个临时控制器与四个后端角色及 PostgreSQL 全部退出。终止轮的前缀单独保留。
- `rebase118` 对精确提交 `0b3eaf5` 通过 `verify=0 cleanup=0`。官方单测、真实 PostgreSQL 16.15 的 19 个顶层目录用例、带 SDK 的三个 Go package race、16 个 Helm 断言及两份 DaemonSet 严格服务端 dry-run 均通过。验收清单 SHA-256 `297fe26d5312b28a3bf360047af3c756a1a094d11675079c56c40fc81647ddba`。
- `guest119-root-xfs` 复用同一对编排器 ELF，独立启动原定 40 对。两侧统一把试验前端和模板缓存放到 `/var/tmp/kas-guest119-profiles` 的根分区 XFS，继续在实际挂载点执行 8 GiB 检查。目录与两个实例的原始启动配置分别按收据核对。旧试验目录保留，原前端恢复路径保持。控制器 PID `655495`，共享映射观察器 PID `655496`，运行清单 SHA-256 `284ea700f0ad4827c4ec7c87b1efe1cec067df1f17f87853819dc27b28129acd`。报告公布时将标明 XFS 分区变更，40 对统计只取本轮新配对。

### 小请求的目录时延下界

- 32 KiB 整读继续采用 `blob112` 的同一插桩窗，每侧首波并发 8 共 64 个请求，32 次实际建连。逐条拿掉当前请求内的 `pgx.connect` 区间，按相同样本重新计算得到 5.20 / 8.27 ms。实测元戎 12.54 / 21.82 ms，同窗 Mooncake 3.34 / 4.72 ms。拿掉整个载荷和写目标阶段后仍为 11.91 / 21.28 ms。以上两组扣除固定其余阶段，仅用来估算优先级。288 条有效诊断样本的归约 SHA-256 `5dce43dc0edd9e8d624d37043a311cc885442d10d74f20e68d5d319fe3631b0e`。
- `put104` 的候选 C1 首波 32 笔 4 MiB Put 全部在目录准入前准备好共享缓冲。准入、发布和解锁的 SQL 每请求求和，p50/p95 为 15.73 / 20.24 ms，已经高于同窗 Mooncake 端到端的 14.58 / 16.08 ms。SDK 载荷和描述符发布跨度并集为 1.51 / 1.77 ms。本轮可见的差距需要缩短目录同步关键路径。报告提交 `7e4a298`，已在线验证 p50/p95 切换和颜色。 [小请求分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-short-cache-budget)
- `guest119` 观察器终态 `observe=0`，基线第 1 对和候选第 2 对各确认 16 个同节点 memfd。SHA-256 `9929743fd1cd643d9a2dace164f0a7cd98d5884306b3e9084d54fa10c39c0648`。两对的 ELF、就绪收据、元戎恢复和新快照读回已对应。02:02 已完成 6/40 对，24 次恢复和 12 次快照读回均正确。

### 省去冷连接的目录语句预准备

- 独立候选 `61d8779` 从 `94faea4` 补充 PostgreSQL 扩展协议单次批量发送。命名空间会话锁和当前版本 SELECT 使用绑定参数，读事务显式 READ COMMITTED，仍在取得锁后以新语句快照查版本。仅确认 COMMIT 和结果流关闭后才认定连接持有可归还的锁。复用已有真实 PostgreSQL 并发 detach 用例，并加入带单引号、反斜杠和 UTF-8 的对象路径。相对合批候选只动两份现有目录文件。写入事务和 pgx 池配置没有随着试验切换。
- 天梯 `/var/tmp/kas-read-pipeline120` 控制器 `682072/682074` 已排队。确认 `guest119` 的实际临时后端退出、原前端恢复和 80 份缓存清理后，执行官方 Go 单测、真实 PostgreSQL 与 SDK race。通过后按 `3dbdafa / 61d8779 / 61d8779 / 3dbdafa` 对照，固定每侧 4 数据实例、32 KiB 和 4 MiB、C1/C8、FD0、通用计划、同步提交、cache_statement 和空闲连接数 0。4,608 个正确读回为本轮预期。单测输入清单 SHA-256 `1e3a72a35a84ef0d5d4e6323b3e7e21542ed0c93765d79ef9128655d2896407c`，ABBA 脚本清单 `b3773553341f30783917f4667a09f561ed1121b18b5500388e6a3e25081a96c5`。排队时 Guest 10/40 对，40 次恢复与 20 次新快照读回正确。

### 根分区 Guest 前 12 对的分段

- `guest119` 首 12 个完整配对匹配 48 个独立 Create RPC 和 24 个 Checkpoint。候选组各 6 对首次恢复的模板 Blob 区间并集 p50 为元戎 29.67、同窗 Mooncake 7.28 ms，复用前端两侧均未调用该阶段。快照同步发布 p50 为 1395.34 / 1202.50 ms，同步上传为 43.50 / 71.97 ms，上传前本地元数据文件 fsync 为 123.75 / 9.87 ms。以配对差计算，中位数为总耗时 +235.45 ms、envd 就绪到开始上传 +155.65 ms、文件 fsync +113.89 ms、同步上传 −27.12 ms。第 11 对同步上传 318.38 / 71.39 ms，文件 fsync 166.14 / 10.10 ms；上传设备时段的整盘利用率 91.8% / 3.5%。差距涉及本地文件与上传两个区间。设备计数没有归到单个进程。本节是小样本诊断，正式结果用完整 40 对。
- 恢复、上传、设备收据 SHA-256 依次为 `ab11298ca4eec8367737800bf170153f99bece21e6210c25535d53974d912331`、`84570a8c031dfaf4c96a58b8881dcb36f985cf2286264494c7f1922fe693f053`、`a31b7dbc97a1aaa2fbbd41cb119292a054293776571349c28c2e156230dd6aad`。02:14 已完成 15/40 对，60 次恢复和 30 次快照读回正确，无临时缓存回收错误。主线和个人 fork 已核对为 `934e2af`、PR 源 `08c0494`、rebase 候选 `0b3eaf5`。
- 相同 `put104` 的 32 个 C1 首波请求逐条扣除命名空间加锁 SQL 后，模型 p50/p95 仍为 16.92 / 21.53 ms。如果仅扣除 manifest 编码和摘要，则为 17.56 / 22.16 ms。同窗 Mooncake 为 14.58 / 16.08 ms。证据把应优先处理的范围收窄到目录准入、提交和发布。
- 站点首屏和 PR 摘要现在由同份完整 Guest 收据和已通过的 `file102`、`blob107`、`scale110` 生成，逐行列出实际受测版本。使用本地夹具验证表格、历史内容保留、实际线上 HTML 插入、重复插入拦截。正式发布仍由完整 Guest 校验门控制。

### PR 摘要和无强推更新预检

- 从 GitCode 编辑器读取当前 PR #300 的完整原稿（19,977 个 UTF-16 单元），关闭编辑器且未保存。原稿 SHA-256 `cdc868fbc49727eaf74877b0ab4fc21fbfab43ae227833c889e4801dd09e9d97`。已验证本地夹具仅替换标题“同一候选的 Guest 与缓存验证”下的性能摘要。九行表格加历史证据链接后共 19,666 字符，其余正文逐字节保持。上线前从编辑器复核当前原稿，完整 Guest 收据生成真实数值后再更新。
- 本地 `codex/yuanrong-pr300-fast-forward-preview` 指向 `f0aca3ed893c2819efac86e2b2a5e2b10423c6c9`。它保有当前源头 `08c0494` 和所有性能候选 commits，第二父提交为社区 `934e2af`。文件树 `b2647902` 与精确验证过的 `0b3eaf5` 完全一致，相对社区仍为 29 个文件。`git push --dry-run` 确认为普通快进，未对 PR 分支执行真实推送。预览共有 26 个主线外提交，包含用于接入当前社区主线的合并提交。
- 用户所需的 `/home` 只读历史占用盘点已排队。天梯脚本 `/var/tmp/kas-home-inventory-20261201/run.sh` SHA-256 `b5765c6fcfaae3045b6f30d7604f0a43a219f53d7d99847bd04de09139d1765f`，PID `699506`。等当前 Guest 与缓存四窗的计时进程结束，再按实际分配块数和最近文件修改日期扫描三层，跳过 `/home` 下嵌套挂载，不删除数据。

### 快照总时延的逐请求拆分

- 根卷试验的前 20 对全部匹配 SDK、编排器 Checkpoint、制品准备、envd 和同步上传。用实际时间戳切成 7 个互不重叠的区间。各次的区间和都等于 SDK 总耗时，同一对的各阶段差值和也都等于端到端差值。归约 SHA-256 `66fb64861a5d610d00de43e2e9e220ff389cdbb76ba33cc1efa9d779e57ce21a`。候选组 10 对的端到端快照差值中位数为 +196.76 ms。对内最大差值为第 11 对 +515.79 ms，其中 envd 就绪到开始上传 +197.13 ms，适配层与后端上传 +246.99 ms，制品准备 +25.00 ms。上传差值在这 10 对的中位数为 −29.59 ms。正式报告新增同请求分段图和该轮最大配对差值表。
- 固定编排器源码的 `templateCache.UpdateMetadata` 先把预取映射写回本地文件，同一份 `snapshot.Metafile` 同时交给模板缓存和上传器。该操作中的文件与目录 fsync 属于本地路径。以当前样本做上限模型，将两边文件和目录 fsync 用时逐请求置零，候选快照配对差值中位数由 +196.76 降至 +24.50 ms。仅把本地元数据更新理想地与整段上传重叠，仍为 +162.00 ms。这两种是说明优先级的模型，完整 40 对仍采用原语义。
- 02:29 已核对当前控制器实际存活，完成 24/40 对、96 次恢复和 48 次新快照验读。两项缓存候选控制器和只读盘点仍在等待。完整报告夹具已检查每个阶段有设备收据时正确展示，设备收据缺失时保留原来的端到端和已观测分段图。

### 精确 rebase 候选的六入口扩容

- 已在天梯 `/var/tmp/kas-scale122/matrix` 排队 `0b3eaf5` 同提交的六窗矩阵，控制器 PID `716602`。实际来源为 `rebase118/KASandbox`，已经通过单测、真实 PG、SDK race、Helm 和服务端 dry-run。该矩阵补足文件直写旧版 `345b67b` 与整读 `3dbdafa` 各自独立性能轮次之间的源码差异。以各侧 8 CPU、24 GiB、12 GiB 固定预算按 `1/2/4/4/2/1` 重部署，使用 `b2accdd` 的六入口及 12 试次，C1/C8、首波和复用。FD0、通用计划、同步提交、`cache_statement`、压缩关闭、可选载荷校验关闭。每窗 2,592 次预期读回，六窗合计 15,552。
- 为避免共享磁盘计时受干扰，顺序为 Guest → 首读候选回归和四窗 → `/home` 只读盘点 → 精确 rebase 缓存六窗。每次确认先前进程退出与后端退出收据。新版矩阵在根卷放客户端输出。脚本清单 SHA-256 `2f180c9f9775617455f08a126890f2384449944e1b99b4cdc926de04236492df`。取证收集与 ECharts 生成已用历史实测收据的本地夹具核对，验证六入口、四场景和三实际规模覆盖。02:33 Guest 已完成 27/40 对，108 次恢复、54 次快照读回正确，缓存回收零错误。

### Guest 实际配置与部署收据

- 从 `gion119` 的实际进程取得四份配置证据。第 30 对元戎候选、第 31 对 Mooncake 候选、第 32 对元戎和 Mooncake 基线，共四组，逐组匹配 ELF、前端就绪哈希、两次正确恢复和新快照读回。两侧均为 `COMPRESS_ENABLED=false`。元戎两版均是 `YR_PART_CHECKSUM=none`、本地缓存开启、跨节点关闭、`NONE_L2_CACHE`、FD0、目录池 16。Mooncake 两版均为分片缓存 0、GET 并发上限 8。读数只取公开配置白名单。控制器 `728576` 终态 `observe=0`，脚本 `0cc8dcf2938face92966ef9eef5106710112a10e4cbf751b725b62a8125971d0`，实际收据 SHA-256 `430bc3d7a8f41b6bd32c2d9735d74ac035bbd601f8aa47c4a31bf22de84ceceb`。
- 报告的部署图改从 `ready.json` 的实际角色和容量渲染，元戎 1 worker、1 Coordinator、1 PostgreSQL，Mooncake 1 pool、1 Master 和内置 HTTP 元数据。已把真实配置收据绑定器放入终态采集，夹具能拒绝错误的就绪哈希。02:41 已核实 32/40 对。

### 40 对 Guest 终态与发布

- `guest119-root-xfs` 终态 `reduce=0`、`bench=0 cleanup=0`。40 个完整配对中，160 次 Guest 恢复和 80 次新快照读回均逐字节校验 4 MiB。已核对 80 份临时缓存回收、两个控制器和四个数据角色退出、测试 PostgreSQL 退出，以及原前端按原配置重新就绪。第 27 对候选 Mooncake 首次恢复缺 `load-snapshot` span。Firecracker 加载子项只使用两侧都有该 span 的 19 对，整体恢复、其余阶段和读回仍用全部匹配样本。
- 借用共享缓冲区组的元戎 / Mooncake p50/p95 为复用恢复 1332.67/1452.45 与 1357.23/1463.93 ms，快照发布 1300.70/1755.74 与 1374.57/1824.90 ms，同步上传 43.50/212.91 与 78.36/102.00 ms。同步上传 p95 差为 +110.91 ms，按完整 ABBA 块重采样的区间为 +38.28 到 +233.47 ms。单存储阶段仍有尾延迟劣化。Guest 汇总 SHA-256 `c26f4a117ff3f1a2ce9c9a0d2c9aa9b4b219c823f061c5a87b4153bad7629d0b`，配对对照 `db870d82ccd5d369bbe7c6e72dc11b76cc2ffe9afe33d9d52c6a83a1bad56fc9`。
- 报告发布提交 `cfa1fed`，线上 HTML SHA-256 `e76c393c148321fd7365ce3338965784ff833d7dfb53c0b23bf5599d902143ce`。浏览器核对部署、配置、p95 ECharts 和历史段落。[端到端对照报告](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-borrowed-blob)
- PR #300 保存后重载核对新九行表格和历史段落。除性能摘要目标段落外，其余保存前原文已核对一致。新稿为 19,734 个 UTF-16 单元，SHA-256 `6d5828ca7738efde1ed02cc7f3128461c108eb8a4f0a20e7b51f2fbcac2e5bed`。[PR #300](https://gitcode.com/openeuler/KASandbox/pull/300)

### 最新缓存复验状态

- 首读管线候选 `61d8779` 独立通过单测、真实 PostgreSQL 与 SDK race，`unit/terminal` 为 `verify=0 cleanup=0`。首次计时控制器因窗口入口相对路径写错在启动后端前退出，终态 `window_1=2`，没有性能样本。修正生成器并保留原失败收据。重试目录 `/var/tmp/kas-read-pipeline120/bench-retry` 的脚本清单 SHA-256 `585d8a899c47d305eb5f497b2094f5dc70a5b4062842cfcd0ef351ceadb27600`，控制器 `810628` 在六窗矩阵后运行，要求已启动的矩阵各后端出具退出收据。
- `/home` 容量盘点完成，`verify=0`。精确 rebase 六窗矩阵已开始，首个单实例窗完成，第二个双实例窗运行中。独立 K8s 验证仍受 `/home` 的驱逐阈值限制，根卷临时输出与 standalone 复验继续使用原安排。

### Guest 上传尾延迟的 WAL 复验

- 将 `guest119` 的 80 个同步上传区间与同次 trace 的六个制品跨度逐条匹配。借用组元戎最慢四对为第 11、19、34、6 对，分别用时 318.38、212.91、204.27、198.00 ms。四个小制品的完成时间在各对内只相差 0.124、0.088、0.319、0.580 ms，最晚小制品距该次上传起点分别 273.88、181.24、182.49、150.65 ms。第 6 对上传窗口的整盘平均利用率约 3%，其余三对约 88–94%。应用层轨迹支持调查公共等待，整盘利用率无法给各事务归因。归约 SHA-256 `3a8bb463b638ed2fbb1236992d1494268f8b709d4ac4c1b391721ccba59dedf0`。
- `guest123-wal-timing` 保留 `guest119` 的两份 ELF、真实 SDK、同步目录配置、XFS 与实例拓扑，按 ABBA 复跑 16 对。只在窗口所属 PostgreSQL 中记录 `XLogFlush`、WAL 锁等待和 `fdatasync`，对齐同一 Checkpoint 和六个制品的实际开始、结束时间。按覆盖时间的并集归约，避免重复计算重叠事务。用合成夹具验证时钟对齐、相交区间和探针丢事件拒绝。脚本清单 `33c5bae276e1d784740894fc2b78e5e0e76624bba094c591b80b399d9566c25f`，PID `903596` 等待精确矩阵和首读管线四窗的退出收据。
- 探针预检使用的 bpftrace 0.24 调试选项实际启动探针，已立即停止。在保守时间段 03:11:02—03:11:29 内，`scale122` 第二个四实例窗的并发 1 有 46 次 4 KiB、20 次 4 MiB 范围读计时与探针可能重叠。保留原始样本及校验，正式性能改用重跑。脚本已移除该预检用法。`scale124` 精确重跑全六窗，脚本清单 `24dc75592adc58807a44fdf95fef5935aa4286c6069932643eadd7c735137dc1`，PID `931100` 等待 Guest 诊断及探针退出。
- 报告添加四次长尾的应用层实测段。线上已核对表格四条、p95 ECharts 以及页头原发布时间 2026-11-29、修订 2026-12-01。发布提交 `13fe78c`，线上 HTML SHA-256 `7d2b136f81647e4bab6ee21ed337af47e9798353e8041f5b5745df3159ef1962`。[Guest 分段报告](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-borrowed-blob)
- 工作区和天梯各自复核 Guest 候选 `3dbdafa` 与精确 rebase `0b3eaf5` 的 `storage-yr/` 同为树 `9e5b335ac4f16cfc25611a15ed85964d7b08fe99`，构建来源逐项保留。03:21，初次矩阵前五窗通过 12,960 次用例校验，第六个单实例窗正在运行。对照收集器已支持独立收取 `scale124` 的两个终态、六份后端退出收据、同构建证明及性能汇总。
- 初次矩阵 6/6 窗共 15,552 次校验通过，含 12,960 次逐字节读写和 2,592 次 Size 长度核对，逐窗确认无客户退出错误和后端清理错误。性能归约仍为 `reduce=1`，因为归约器错误地要求读取控制器在退出时才写的终态。原始收据保留。源生成器和仍在队列中的 `scale124` 归约器已改为直接核对运行收据、同一窗口清单、源/二进制、样本哈希和后端退出状态。已核对排队控制器，并保留修复前的脚本。修复后清单 SHA-256 `cda7f9f0fb45a028b4fce590209c645f5bb155dae45398ac8482d486ba179376`。

### 候选开发视图与首读四窗

- 从 SSH 远端确认社区 `master=934e2af`、PR 源 `08c0494`、个人候选 `0b3eaf5`。把原 PR 和候选各自与相应的社区基线比较，二者路径集合相同且都有 29 个文件。候选对社区 +8,785 / −3 行，其余部分同比原 PR 净增 738 行，测试净增 1,107 行。产品代码增量按 SDK/目录/文件层分为 +315/+233/+190 行。部署、构建和 README 的计数相同。候选 25 个提交，快进预览和候选全树一致。归约 SHA-256 `a3c3069995de5051aa4757535d9c47ecf16cee8cf1248f23642ddabb303f0bab`。
- 公开报告提交 `ac30149`、线上 HTML SHA-256 `1d7e2290fc284af75df89d0d734d6cb6e0a2b33c8def73038293659b434c4297`。在浏览器展开候选分项，核对七行、候选分支链接及原依赖说明。[检查文件职责](https://yche.me/ops/kasandbox-pr258-split-20261129.html#current-development-view)
- 03:31，`61d8779` 实际 ABBA 已完成前两窗，两种对象大小各 576 次，四个子窗共 2,304 次逐字节正确，已确认两个窗的后端清理。第二个候选窗口先测 4 MiB，已通过该子窗的 576 次校验，正在做 32 KiB。两项后续控制器仍存活等待。已准备读取实际终态、单测及窗口哈希的证据收集器和 ECharts 渲染，用旧实验数据构造的独立夹具验证 14 个表格行与 4 个唯一元素 ID。正式数值等 4/4 完整收据。
- `61d8779` 四窗终态 `reduce=0`、`verify=0`，4,608 次整对象逐字节通过，临时后端清理完成，八个计时窗无 WAL 段切换。32 KiB 并发 8 首波 p50/p95 从 12.88/21.90 变为 12.73/21.06 ms，同窗 Mooncake 3.39/4.95 ms。扣除同窗 Mooncake 变化后，p95 变化 95% 区间 [−16.09,+27.61] ms。4 MiB 并发 8 复用候选与同窗 Mooncake 为 6.77/14.13 对 14.54/30.00 ms。4 MiB 并发 8 启动加首波 p95 从 429.86 到 572.62 ms，同窗 Mooncake 831.69 ms。候选保持独立，短对象差距未解决。汇总 SHA-256 `9a3f7f40a06480a4d2e9802a1d9787b1bbd489a7aae2c6757ab5be290ff50cda`，窗口 `d99b248b49d9933f9e1a4af2869e01a355ca0a89fc3cd566769b1513032015ee`。
- 线上图表提交 `e7e924a`，HTML SHA-256 `718e961d1ba7af5d0ef6ae7897c4d66735d6ebd6c193c5ef6837759e0a5fc8c9`。浏览器核对 API、启动加首波、p95 和可见四系列。PR #300 在最新摘要加一段，保存前核对原文 SHA-256 `6d5828ca7738efde1ed02cc7f3128461c108eb8a4f0a20e7b51f2fbcac2e5bed`。新稿 19,998 UTF-16 单元，`b76b46eeb846460e0b0734431f088beddb6aa184f49f910502dddc9ddbcd991a`，重载后核对新段、链接和已有端到端结果。[流水线对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-pipelined-blob-read) · [PR #300](https://gitcode.com/openeuler/KASandbox/pull/300)

### 无探针扩容重跑和最新版完整 Guest

- `guest123` 后端启动正常，bpftrace 0.24.2 在字符串缓冲区生成时退出，任何 Guest 样本启动前终止，`bench=1 cleanup=0`，退出清单核对。修正探针以 `pg_wal` 目录 inode 匹配 `fdatasync`，取消字符串取证，记录进程身份和 inode。独立 `guest126-wal-timing` 控制器 `1144728`，SHA-256 `a418b9f0f8e7ebaa4404211f9017d677962069abca09a74211609ccc51632c3e`，排在正式扩容之后。
- `scale124` 首次控制器缺三条验证路径链接，窗口进入前退出且未启动任何 backend。修正源生成器，保留终态和脚本。`scale124/matrix-retry` 控制器 `1140574` 已开始，SHA-256 `4e66dd309b45b1afd0b595651233ad245423869156060fbc2548652dc19b6043`。截至 03:43 第一个单实例窗的 2,592 次校验通过，两个控制器、4 个角色和 PG 已退出。此轮在 WAL 探针前独立计时。
- 最新完整 Guest 的独立验证 worktree `codex/yuanrong-pr300-full-guest-validation` 为 `3bd5a27`，从 `0b3eaf5` 仅恢复既有四个验证器文件的 Sandbox v1 修正，共 +25 / −10 行，`storage-yr/` 树仍为 `9e5b335ac4f16cfc25611a15ed85964d7b08fe99`。将实际使用同存储树的已验 ELF 和现有官方 `start.sh test-e2e --all`，逐项检查 116 个结果、用例创建资源清理及原前端恢复。验证走专用团队原有配额保护。运行脚本和单提交 bundle 已通过天梯校验，控制器 `1144751` 等待 WAL 诊断和扩容后端退出，输入 SHA-256 `1d464b848433317472165f4f6c1b79275cf4faa90b6b1bc86b7fd40c47abe031`。实际执行尚未开始。

### 反向扩容窗口及首读认证拆分

- `scale124/matrix-retry` 前三个窗 7,776 个校验通过，实际规模依次 1、2、4。并发 8 复用 4 MiB Put 的元戎 p95 为 140.99 / 15.50 / 15.36 ms，同窗 Mooncake 为 27.50 / 22.20 / 23.16 ms。期间元戎 PostgreSQL 整窗 WAL 同步平均为 18.47 / 3.41 / 5.57 ms。反向三窗仍在运行，整窗计数不能归到单请求或独立估计扩实例的因果效果。
- 最新扩容章和网站、PR 首屏替换已用历史夹具验证。正式校验覆盖 `scale124` 两个终态、各窗清理、同一 ELF、确切 0b3 源码和全部样本哈希。报告将列出六窗 WAL、1/2/4 实例、p95 同窗差及试次重采样区间；首屏和 PR 都从同一个候选收据刷新四项缓存结果，保留 Guest 与短对象候选记录。夹具使用线上源码版本 `e7e924a` 和上一版 PR 原文验证，输出仍在 20,000 UTF-16 单元内。
- 仅替换仍在等待的完整 Guest 控制器为 `1303955`，新清单 SHA-256 `713cfe269390136eb53850372b397908c6e19c12c2ea43028e21a72a5c151fe7`。它仍等待前置探针和后端退出并核对收据；只要原前端身份、实际 ELF、配置摘要和状态核对通过，就允许独立执行功能验证。探针归约完成状态不再作为功能测试的依赖。
- 旧 TCP/Unix socket 窗的 PostgreSQL 16 使用同一 SCRAM。新增天梯 `/var/tmp/kas-catalog-auth127` 探针，只在独立 tmpfs PostgreSQL 与私有 Unix socket 对比 SCRAM 和操作系统身份 peer 认证。两组同一服务，等权限，固定同步提交、fsync 与 full-page writes。运行前要求不匹配 OS 身份、错误密码均被拒绝。使用真实 pgx v5.10.0，ABBA 分别测并发 1/8 的建连与首次查询，预期 720 次。控制器 `1226042` 在所有 Guest 和扩容任务结束后启动，输入清单 SHA-256 `303a0fb8fea6d465bcbaa33fbacc5f67a32b6b18ff8232166aa3db9639c614b9`。

### 六窗扩容结果和节点容量复查

- 候选源码 `0b3eaf5` 的 `scale124/matrix-retry` 按 1、2、4、4、2、1 实例完成。归约 `reduce=0`，核对 `verify=0`。六份后端退出收据完整，15,552 次校验全过，含 12,960 次逐字节核对和 2,592 次 Size 长度核对。两侧同客户端 ELF、8 CPU、24 GiB 内存和 12 GiB 数据容量。元戎目录占 2 CPU，使用同步 `fdatasync`，两侧关闭压缩和可选载荷校验。运行收据 SHA-256 `0cfeeb602ef6002b2692af8034e360b274d14c38ed02fa1ca369e618f3974abd`，配对结果 `52d53c7f3bbba1c1d3aefd508a8ff5828663772d53b08f7a65a03da18c10efa4`，逐窗结果 `4b87b1771fa1890c8ea64e13cedb6c48be3e89700d24c8d5554d030a31b63e15`。
- 四实例并发 8 复用，元戎和 Mooncake 依次比较，4 MiB Put p95 为 15.82 对 22.73 ms，整读 14.42 对 32.42 ms，范围读 6.29 对 29.86 ms，16 MiB 文件写 36.40 对 107.63 ms。并发 1 冷 4 MiB Put p95 仍为 67.32 对 15.70 ms，配对差的 95% 区间为 [+5.48,+66.08] ms。并发 8 复用 4 MiB Put 的 1/2/4 实例吞吐为 1,889/2,142/2,215 对 1,537/1,636/1,791 MiB/s。
- 两个单实例窗的同场景 Put p95 分别为 140.99 对 27.50 ms 及 20.21 对 33.29 ms。对应整窗元戎 WAL 单次同步均值为 18.47、2.74 ms。保留两个窗口。整窗计数描述同向变化，无法定位单个长尾请求的刷盘耗时。
- 网站提交 `cfd60d0`，线上 HTML SHA-256 `6ccc4bd5e290efa676b95da46d62f69f62bad1b629bc970f995487ffbe4e4cf9`，浏览器核对实际吞吐图和六窗表。PR #300 描述同步刷新四项缓存指标，保留 Guest 与首读结论。保存后重载核对，正文 19,904 UTF-16 单元，SHA-256 `be7762bf2b9c770b2b3131ed90fb0b9d0d84b44308163919fdfeafa449be6e92`。[1/2/4 实例对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-rebased-cache-n124) · [PR #300](https://gitcode.com/openeuler/KASandbox/pull/300)
- 12 月 1 日 04:12 根卷可用 31 GiB。kubelet Summary API 报告 nodefs、imageFs 和 containerFs 各为总 419,368,136,704 字节、可用 3,922,149,376 字节，与 `/home` 数据一致。镜像文件系统硬阈值为 15%，目前到该阈值约差 55 GiB，条件 `DiskPressure=True` 且旧 Deployment 为 0/1。02:55 的只读盘点收据 SHA-256 `078dcd71d036010b10a970302f5003290d3eaa2e36f57a002670d64f86b7a97b`。最近修改超过 30 天且各至少 1 GiB 的 18 个目录合计 52.99 GiB。04:13 在进程的 cwd、root、exe、打开文件及主机挂载点中未发现这些路径。另有 4.72 GiB 的 `kas-e2e-parity-20261112` 被 Redis 进程引用。只读取证，目录和集群配置均未改动。

### 同一上传内的 WAL 等待与短请求连接池复测

- `guest126` 临时 PostgreSQL 实际查询为 `wal_sync_method=fdatasync`、`synchronous_commit=on`、`fsync=on`、`full_page_writes=on`。原探针有 `XLogFlush` 和锁等待记录。其 `vfs_fsync_range` 挂点截至首 10 对未记录到 WAL 的 fdatasync。保留原探针和运行脚本。第 7 对前挂同 postmaster 范围的两种同步系统调用 tracepoint，按相同 PID、TID 和外层 `XLogFlush` 时间区间匹配成功调用。前 6 对将 syscall 分量记作未知。
- 首 10 对通过 40 次恢复与 20 次新快照读回。第 8 对元戎 / Mooncake 同步上传为 278.26 / 78.90 ms。该次元戎与 WAL flush 的交集为 260.26 ms，与同线程已确认的 fdatasync 重叠 164.72 ms，与等待 WAL 锁重叠 244.96 ms。交叠阶段不相加。同一对两段上传的 sda 整盘利用率为 94.8% / 2.0%，这是 1 秒整盘样本，无法识别写入来源。第 10 对借用整读组同步上传为 140.23 / 69.26 ms，元戎与 fdatasync 重叠 117.63 ms。已收集前缀 SHA-256 `931cb03b49363e07f38b59a5b00e63ea12f0257d3e899eaea9e8d80127dd68f5`，设备前缀 `9a57fdd02fb48d571a68e563f1dc4b0d9a445364b416634a43461bb472eb615b`。正式图表待 16 对及还原收据。
- `pool128` 使用精确 `0b3eaf5` 和同一无探针正式验证器，四个重部署窗只改变元戎客户端 `pool_min_idle_conns=0/2/2/0`。保持每侧 4 数据实例、同资源、FD0、`force_generic_plan`、同步 `fdatasync`、压缩和载荷校验关闭。分别执行 32 KiB 整读与 4 MiB Put 的 C1/C8 首波和连接复用波，另核对进程组启动加首波耗时。四窗共计划 4,608 次字节校验。控制器 `1416417` 等待当前 Guest 诊断、完整 116 用例和认证微测关闭。脚本清单 SHA-256 `7cf3e63f8e403c9574730a016481975320318632a5fc7ca9a2ec571a23d47baf`。
- `guest126` 收尾为 `bench=0 cleanup=0`，两份探针均为 `controller=0 probe=0`。16 对的 64 次恢复与 32 次快照读回全部正确。原归约器遇到 bpftrace 的尾部空行后退出，原始采集保留。独立归约去除尾部空行并核对原始哈希、同线程 `XLogFlush`、时钟、32 个 Checkpoint 和后端退出。捕获 1,697 个 flush、287 个锁等待、70 个同线程成功的 WAL fdatasync。10 对有完整 syscall 覆盖，误差上界 0.881 微秒。第 14 对元戎 / Mooncake 上传 299.17 / 115.34 ms，元戎有 213.34 ms 在已观测的 WAL flush 之外。归约 `76a057d5f63f4f4040ca4321ecbe81c73589b4876d0b8620018c0dab80797c8d`，设备 `6c3450e4657aa723b59abb20f3fb6ef6a7d22fdaa0bfbd950b14d94b9e3cf00b`。
- 报告提交 `84363a7`，线上 HTML SHA-256 `d2594d878549f1a2ce48761db6c64ff29941c9d53561b8c89331553ec0943577`。浏览器核对 ECharts、16 对分段和两条诊断请求的 12 个制品。PR #300 最新摘要重载确认原 40 对 p95、4 MiB 冷写及新插桩数字，正文 19,955 UTF-16 单元，SHA-256 `9afceb129426ca3b256ca1e7a4df00c3fc78d364f54790b7183294c129893642`。[同请求分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-wal-overlap) · [PR #300](https://gitcode.com/openeuler/KASandbox/pull/300)
- `auth127` 终态 `verify=0 cleanup=0`。720 次同 Unix socket 首次连接与查询通过。SCRAM / peer 建连 p50/p95（ms）在 C1 为 7.19/12.04 对 2.21/2.36，C8 为 13.26/19.75 对 7.27/12.00。本地微测用于拆分认证开销，产品认证配置未改。结果 SHA-256 `4da84c5b00e49a9ae2ded56faeeeace46e0b63d5941d4b9ba2678729c7f1b963`。
- `full125` 用精确 `3bd5a27` 验证器和匹配模块启动，但模板自动准备在原长期 worker `35501` 返回 `fresh_extent_unavailable`，116 个用例尚未开始，收据 `run=1`。原前端 ELF 与配置已恢复，验证配额恢复为 20，验证 cgroup 为空。新 `full129` 在相同节点、从同一 bundle 使用同一入口，接入独立空的 12 GiB 元戎 worker、Coordinator 和 catalog。排在 `pool128` 后，控制器 `1466707`，脚本清单 `18011409a4666a25d12f666d34929ccf8470d6bb65c2e41991e5389e9bca3d8e`。旧共享内存 worker 和 Kubernetes 配置保留。

### 连接池正式结果、完整套件和 SDK 成对读取候选

- `pool128` 四窗 `verify=0`，4,608 个样本逐字节通过，四组后端和 PostgreSQL 退出，八个子窗未跨 WAL 段。C8 首波 32 KiB 整读，元戎 0 → 2 条空闲连接的 p50/p95 从 13.67/22.21 → 6.16/8.09 ms，同窗 Mooncake 3.43/4.86 ms；候选减 Mooncake 的 p95 区间 [+2.44,+4.11] ms。相同试次把客户端启动加进来，p50 从 292.79 降到 282.34 ms，变化区间 [−14.27,−5.59] ms，p95 从 351.65 到 364.98 ms，变化区间跨零。4 MiB Put 首波 C8 预热为 21.93/26.92，同窗 21.53/28.70 ms，p95 差区间跨零。C1 写入 p50 从 18.12 增至 19.35 ms，差值区间 [+0.28,+2.88] ms。产品暂用默认连接池设置。
- 配对汇总 SHA-256 `c056cd5a07ffaa897b318396dd0278e521b0e12026bb0d07c5064515a3c9c4df`，启动配对 `c20eb1c6cb70da096433c18a7e173c8e2227f97365074007e6c7e42bf4b521c1`。线上提交 `0e91cbb`，HTML SHA-256 `1107347f9669541f3f59a49e4b0a11cccb602aa42cf1e28e4af4171d7852bcc9`。浏览器核对三视图、p50/p95 切换、颜色和四行分项。PR #300 精确更新冷读行和来源链接，重载确认保留 WAL 和其它行，正文 19,980 UTF-16 单元，SHA-256 `1da031f78bff3dc1cac3edbb6fe4462a41096979316be2a7fad4c727b4717e96`。[冷连接四窗](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-rebased-catalog-pool)
- 原长期 worker 的 04:34:55 资源样本显示已映射物理量为 12,884,897,792 / 12,884,901,888 字节，余 4 KiB，用户对象逻辑载荷约 9.62 GiB，之前 10 秒的 fresh extent OOM 计数增 162。独立 `full129` 的同一 116 用例已通过模板准备，04:53 至少 13/116，`TP-001` base image 与 `TP-002` inline Dockerfile 都完成。04:51:30 新 worker 的内存占用约 2.70 GiB，日志无同类失败。只读观察器 `1501433` 核对候选 ELF、封闭节点连接及编排器和同节点 worker 的 16 个同设备/inode/文件偏移共享 memfd 映射。
- 针对 32 KiB 冷读余差，KASandbox 独立 worktree 的 `4fda0d1` 在已持有目录租约且无校验载荷、单分片、非空、缓存未命中的整读中，用同一 SDK Get 向量读取清单与载荷。先校验清单身份、摘要和布局，再从第二个 SDK 缓冲区写目标。各自持有 read latch，部分缺失回退既有逐键错误路径。这是实验提交，改动六个现有文件，整个 PR 仍为 29 个路径。真实 PG、SDK 单测控制器 `1571770`，输入 SHA-256 `29798e41a55d2c4fc836de51069b74e652115d9acce90c6844f95e03a443a88b`。通过后 `1571790` 在相同 2 条空闲连接下走 ABBA 对照 32 KiB / 4 MiB 整读，脚本清单 `5e60b49aabd6b01a5842488937a5d2b1e36c1235911630cb8796b9c0ae04c0d2`。
- `full129` 终态 `run=1 cleanup=0`。独立 worker 峰值 5.19 GiB，116 个用例通过 45、失败 10、依赖跳过 61。10 个失败均有 `fork/exec /bin/sh: permission denied`，含创建连接、生命周期、Checkpoint 和进程恢复。37 个登记资源已清理，原前端、配额和临时后端均恢复或退出。16 个同节点映射取证闭环。原始测试结果 SHA-256 `4fd06f220195e6446be12b3947c0bcdd9742ff29b9cdb96513ff3dc26899e948`，公开字段摘要 `6429a906d230b9593dfc9433980c496ca0e2ea700899115ad839558c01646152`。报告提交 `fc7d4e1`、线上 `52169c311ee67a9f0962a1203fd61df04a07870e41652901c350517d9c3c147d`，PR 正文重载核对结果、冷读和原 WAL 行，最新 SHA-256 `c605796318eafeffdda444dc417586b29ee31547345d5320902870108dfa0a18`。[完整 Guest 复验](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-full-suite-recheck)。
- `readpair130` 最初跑过官方 Go 与新回归，但控制器误用了另一个候选新增的目录测试名，未进入 SDK 标签阶段。保留原始终态和测试日志。修正既有目录锁测试名后，`unit-retry` 为 `verify=0 cleanup=0`，官方单测、新增读回/腐坏测试和 SDK 标签下三个实际编译包均通过，包含 15 个真实 PG 的目录顶层用例。测试清单 `647e4b466a1a470b08227b443cb9283db82a4ff17e5bb606eaae0a4d14cfcbf9`。`4fda0d1` 实际推送至 `yche/codex/yuanrong-pr300-read-pair` 并以远端引用核对。`bench-retry` 控制器 `1580963`，清单 `2c78a136b12d684d14b503b7526e89caaa82d0d4c053d23eed66e5bf138e2aa5`，05:02 已完成基线第一窗。
- `exec131` 用 26cfabd6… 原编排器和 59745fc5… 候选编排器在同一空的 12 GiB worker 上依次跑 `SB-001`、`LC-001`、`CPR-006`、`PRC-004` 及依赖。专用验证器通过官方选例入口，在本轮 Sandbox 清理前读取 shell 文件模式、根挂载属性，并分别用 `user` 和 `root` 启动短命令。两组都执行前端还原和清理。控制器 `1607581` 已核实存活且等待四窗退出，清单 `a24325f4b80d2d18bb28048864f16efab3f07e69aca5e0ed28b2e92c83f162fd`。

### 成对读取最终结果及 Guest 根目录权限对照

- `readpair130/bench-retry` 四窗终态 `verify=0`，4,608 次逐字节校验通过，四组后端和 PostgreSQL 退出，八个子窗无 WAL 段切换。32 KiB C8 首波元戎 p50/p95 按基线、一次 SDK 取清单和分片为 5.80/7.17 → 5.75/6.94 ms，候选同期 Mooncake 3.44/4.95 ms。改动自身 p95 差区间 [−0.69,+0.25] ms，候选减 Mooncake [+1.79,+2.38] ms。4 MiB C8 首波 p95 为 12.25 → 12.61，候选同期 Mooncake 27.99 ms。成对读留在独立分支。汇总 `fcf5f7a78663f5985dbb86c43c0e9df2c0a66250981036551ed19c5c9bd5c31d`，逐窗 `6dec8664cc4b1ade888cfec51789a66d8ccea24cc090dcb65cf27bd8801fc72a`。
- 天梯对固定 OCI 顶层的 701 个 tar 项观察到没有设置根目录的 tar 头。现有编排器 `createExport` 用 `MkdirAll(...,0755)` 建层目录，随后 overlayfs 合并并用 `rsync -aH` 保留源根目录模式。天梯隔离 mount namespace 最小复现中，`077` 产生顶层、合并层及复制目标的 `0700`，测试 shell 文件始终 `0755`，普通用户返回 EACCES。仅改为 `022` 三个目录均为 `0755` 且普通用户退出 0。最小复现 SHA-256 `ee3983e671176d6414540ab43d9dab0a05c3c3e0557bcf10af4b87fe173fd9a6`。
- 控制器等性能前置期间已更换为三组 `exec131`。保留旧输入清单与空日志；新控制器 `1688958`，清单 `bbf806a74bd17f6e121d417cd585543854169fe66381ab2645c23efe7ee452bd`。历史编排器在真 Guest 中四项定向用例全部复现，Guest `/` 实际 `0700`，普通用户执行返回 EACCES，root 同命令返回 0。当前候选两组分别使用 `077` 和 `022`。第三组仅改隔离 Orchestrator 子进程的 umask，并通过其 `/proc` 状态核对，外层密钥、控制日志与配置权限仍在私有目录。
- `full132` 使用同一 `3bd5a27` 验证入口和对应 `0b3eaf5` 的存储树新开 12 GiB 后端，待 `022` 组四项及清理通过再跑完整 116 项。控制器 `1700160`，脚本清单 `38b21240685826e66138ddf4722ade4533cbd2a7ff84a622553d5e8e5109df58`。另排队 `catalog133` 验证此前的目录管线 `61d8779` 在双方已固定两条元戎空闲连接时能否缩短冷读，同时核对 4 MiB 和启动加首波。控制器 `1707418` 等完整 Guest 后端退出，清单 `df94c448edf1595ddb0ea30e2d96270767fcdb3d1814bc600b6a39ae63ccc26e`。
- `exec131` 的三组都结束，后端、配额及前端退出或恢复收据通过。历史编排器首次构建基础层，候选的 `077` 和 `022` 两组均命中历史缓存。三组 Guest 根目录都是 `0700`，普通用户 EACCES，root 执行通过，四个定向用例均失败。`full132` 因定向结果未达门槛提前退出，未部署后端。三组公开结果 SHA-256 `8e6c3b01397ce0a0734418b0b919d7d39e05f02478bd486127a864ad9a50defc`。
- 线上 `aed8ba0` 同步成对读四窗与三组 Guest 权限，HTML SHA-256 `d7465c6415779faf337a5f11dabd1373e5da792c0fb2cc3d56c8486ac5e7cafc`。用 Chrome 核对三行权限、32 KiB C8 的 7.17 / 6.94 / 4.95 ms、图表 p50/p95 和视图切换。 [成对读取](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-sdk-paired-read) · [Guest 权限与镜像缓存](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-rootfs-umask)
- `full134` 固定原验证器、候选存储树、SDK 和新 12 GiB worker。只给独立编排器子进程设置 `022`，新环境首建解包 20 层、缓存命中 0 次。`SB-001`、`SB-002`、`LSB-005` 及之后十项通过，最终只有 13 项运行完成。外层控制器在观测 Firecracker 时出现 `FileNotFoundError` 并中断验证器，退出码 −15。已核对配额恢复、验证器 cgroup 为空、16 个同节点共享映射、存储后端退出。原用例结果 SHA-256 `4b2bf88b48eefc9a84d2f278e12053d6acf2a3a12336c5691626c21cc3519e19`，公开摘要 `0409c63e527f2e632a85d3609b599dd849e8945184c89cd22081451ea1f86439`。
- `full135` 的宿主观测器只跳过遍历后消失的 `cgroup.procs`，保留其余异常及 traceback。已验证现存与已删除文件两条路径。KAS 官方 `start.sh test-e2e --all`、校验器 HEAD、存储 ELF、分区及真实部署配置均继承 `full134`。控制器 `1719241` 和观察器 `1719242` 已启动，输入清单 SHA-256 `7445f74cbbd9c4a6909f0f359ff3772acc9f4838c0b8bf27e9296a40c6ba696d`，待 `catalog133` 退出并核对原前端恢复收据再开始。目录管线控制器 `1712424` 已进入第一窗，脚本 SHA-256 `cc6cf2ea5ca6aefaa174076caa08ff4f986c888489093e00c3ddb3caf70f5628`。
- `full134` 中断后，原前端空闲检查超时。已按观测收据核对 3 个 Firecracker PID、启动 tick、cgroup 与 ELF，逐个终止遗留 VM。按该轮 Orchestrator 设备记录清理已无进程持有的 3 个 NBD，核对容量归零、PID 消失和前端 cgroup 为空。原前端以原配置和原 ELF `26cfabd6…` 恢复，确认空闲。原测试目录和结果保留，未清理历史缓存。恢复前端用时 05:30:47–05:30:52。目录管线前两窗共 2,304 次字节校验完成，其实测请求与前端重启无重叠。第一窗期间有 NBD 退出处理，保留这一运行条件。
- 发布更新 `b7e7c84`，线上 HTML SHA-256 `7a04b36a900d3ed4f48e8fb5b827e3e3078de5d50ff63d0c02b6ea274940f061`。Chrome 核对三组权限记录与重建后的 13 项通过。PR #300 保留原整套结果，同时更新 `SB-001` 与复跑状态，重载核对原 4 MiB Put、整读及 WAL 数字。PR 正文 20,000 UTF-16 单元，SHA-256 `8cd31069dbeaaf60509d83cd6b8fdd409da57f511346b8d9391df95f4da7cb74`。 [线上进展](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-rootfs-umask) · [PR #300](https://gitcode.com/openeuler/KASandbox/pull/300)

### 固定两条空闲连接后的目录流水线与冷写分段

- `catalog133` 四窗终态 `verify=0`，4,608 次逐字节核对通过，四份临时后端退出收据有效，八个子窗未跨 WAL 段。两组元戎均固定两条空闲连接。32 KiB C8 首读 p50/p95 为元戎基线 `0b3eaf5` 的 5.76/7.24 → 流水线 `61d8779` 的 5.40/6.59 ms，同窗 Mooncake 3.49/4.88 ms。候选减基线的 p50 区间 [−0.53,−0.21] ms，候选减同期 Mooncake 的 p50 区间 [+1.60,+2.13] ms。4 MiB C8 复用 p95 从 7.09 到 7.43 ms，同窗 Mooncake 为 18.00 ms，候选减基线区间 [+0.24,+0.51] ms。流水线保持独立。汇总 `e02774dd8cfee7b95654af8b17d6b2f0be19327ba691e07986d0b8402726a56d`，逐窗 `55b152b7aa051bc6e8a6dd6e91909ed0c50776545e137d3f8fcb99984c106b43`。
- 线上发布 `d24261b`，HTML SHA-256 `22cd60c22390cc168e70cba561ab4d8414b50e0f175515942144282b8a2f5a00`。Chrome 核对 4 行原始分位数、视图和 p50/p95 切换、红绿及 32 KiB C8 悬浮值。PR 摘要更新为两条空闲连接的对照，重载核对 Guest、冷写和 WAL 旧行。PR 正文 SHA-256 `56822558d1617ce8c98b5001fab276880a9d2087066fdfa089aeaaef36eaaf36`。 [冷读四窗](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-catalog-pipeline-warm-conns) · [PR #300](https://gitcode.com/openeuler/KASandbox/pull/300)
- `full135` 仍在 13 项通过后中断。新增 traceback 定位 Python 3.9 `Path.rglob` 在打开已回收的整个 VM cgroup 目录时抛出 `FileNotFoundError`。仅按本轮收据终止三个遗留 VM，编排器正常收尾，NBD 空闲，配额与原前端恢复，临时后端退出。`full137` 改用 `os.walk` 容忍动态目录消失，VM 观测错误单列并禁止终止官方套件。模拟回收的目录和文件两条路径以及权限错误的非中断路径已验证。控制器 `1849103`，清单 `581bd2b6e4534dba3a1143a7eaa364a6382651f8ace086f4fd8e937bfcaabd55`。独立映射观察器处理启动期间工作目录进入 `KASandbox/e2b-scripts` 后重新启动，PID `1849950`，脚本 SHA-256 `695368ed9fad3da599f5b47b5874d84f053c8cf538c570facb3b5fce49c1e7fc`。05:50 已核对 4 项通过、16 个同节点共享映射。
- `cold-put136` 准备精确 `0b3eaf5` 的四实例单并发 4 MiB Put 分段，共计划 192 次逐字节核对，首波、复用各 48 次/侧。外置 Go overlay 不改源码，按同一请求的 PG PID 和时间匹配 XLogFlush 与线程内 fdatasync，分开记录目录准入、发布和 SDK 数据提交。BPF `--dry-run` 验证可附加。overlay 清单 `65306432e38507725a3c39218281fa9d11f565215253357a4dc75db0e61d19a6`，控制器 `1850177` 的输入清单 `2926eb6322f9c41dd23ca80b54a34f5c573a7fa0cf57cc2bb42c7a1deae1a106`，待功能复验及后端清理后运行。正式对照保留既有无插桩结果。

### 候选存储树的完整 Guest 验收

- `full137` 终态 `verify=0 cleanup=0`。官方 `start.sh test-e2e --all` 全部 116 项通过，0 失败、阻塞或跳过，427.531 秒。`3bd5a27` 的存储树 `9e5b335ac4f16cfc25611a15ed85964d7b08fe99` 与 rebase 候选 `0b3eaf5` 一致。E2B SDK 2.50.0，70 个实测 Firecracker 1.12.1 进程均匹配固定 ELF 和内核 6.1.158。新部署含 1 元戎 worker、1 Coordinator、1 PostgreSQL，worker 共享内存 12 GiB，观测物理峰值 5.66 GiB，编排器与 worker 的 16 个同节点共享 `memfd` 映射核对通过。53/53 项登记资源清理完成，VM 和 NBD 空闲，测试配额和原前端恢复，临时后端与 PG 退出。
- 原始结果 SHA-256 `a381cfce438d0ae0fa98a28205a11754496c6f98437176350cff7d1b928a81bf`，映射 `c92f28111116efbb31fc3ad04609dab3792893ca4ef91384c1de205ae250f17d`，公开摘要 `83790367a7fc73c3a1d7e7b1ac59d567221a5184ace8d1c6b4077f7bc78e0cee`。`cold-put136` 已在此轮临时资源全部退出后开始，PG 探针实际已捕获成功 `fdatasync` 与同线程 `XLogFlush`。192 项合成 fixture 已验证拒绝跨 PID/TID 的关联、失败 syscall 排除以及重叠 span 合并。
- 发布 `950e5c4` 并在 Chrome 核对 116/116、共享内存、资源清理与实际版本。HTML SHA-256 `ee3663317c95147acb5e05c58e513556f19e87a35725d0d20f47c251ca9d03b1`。PR 正文 SHA-256 `e7bf8a76d49392b29bb5da926e4712353d1545dd56c19254916020f8a13ddabc`，重载核对最新功能结果和冷写、整读、短读、WAL 数字。 [完整验收](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-full-suite-recheck) · [PR #300](https://gitcode.com/openeuler/KASandbox/pull/300)

### 当前候选 4 MiB Put 的逐请求冷写分段

- `cold-put136` 终态 `verify=0`，192 次写后读回正确，双后端控制器、10 个数据角色及 PG 退出。四实例单并发，首波每侧 48 次、复用每侧 48 次。插桩首波 p50/p95 元戎 18.23/24.35、Mooncake 14.57/15.92 ms，复用为 8.83/12.06、8.61/10.95 ms。追踪确认 237 次成功的 `fdatasync` 落在同线程 `XLogFlush` 内，时钟误差上界 1.764 微秒。
- 最慢元戎首波请求 55.55 ms。命名空间锁 SQL 8.96 ms、意图登记 21.71 ms、发布 17.24 ms，准入和发布 SQL 合计 47.92 ms。同请求同线程确认的两次刷盘覆盖 6.09 ms，SDK 提交跨度并集 4.75 ms。其余 SQL 时间仍须区分解析、执行、锁等待和上 CPU。首波意图登记 p50/p95 为 9.22/13.18 ms，复用为 3.25/5.45 ms。每个阶段分位数独立计算。逐窗 SHA-256 `e786b0685f3aafb31eb89f4684cc314a49ba0ecfc18c5e1f8e62115a1759aa99`，汇总 `a0c65b4c858c764821440e9422ad8cc3b782f6a4b68139aabe8542bb2163fdf6`，准入拆分 `c3a947394f49553ff177311a60293a2916659a668242c0a3860bf7d1f989e3b6`。
- 线上提交 `af356c3`，HTML SHA-256 `0334785639e80337c555b60867abe86e63bd8c6e1e915cb38de47fdcd48e8115`。Chrome 核对图表颜色、p50/p95 切换和十项阶段表。PR #300 追加分段入口和 SQL 观测，重载核对正式冷写、最新 Guest 116/116 和冷写诊断。PR 正文 SHA-256 `952c272c26e5407f1703c13e5d553e4dfd08c55f9844546f755ac56a912c7d53`。 [冷写分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-cold-put-exact-phases)
- `cold-put138` 复用同一候选、四实例和单并发，新增 PG 解析、计划、执行、提交、重量级锁和 off-CPU。按独立 PG 进程身份与每个请求的 SQL 时间配对，保留各阶段交叠。修正 tracepoint PID 键类型后通过 BPF dry-run，控制器 `1882736` 创建，清单 `cc41900b8d1638a05ac88fc21c8209d06580a5171122a13603cee21284fa575a`，overlay `c7520210f87c3aacd182024ef2366c451b1916e57319697e19a700aed57da521`。
- `cold-put138` 终态 `verify=0`，192 次字节校验全部通过，实际 PG 解析、规划、执行、提交与调度事件按同 PID 归入发起该 SQL 的请求。首波准入 SQL p50 16.98 ms，其中解析 3.03、规划 2.91、执行 5.24、fdatasync 3.91 ms。复用准入 SQL p50 3.80 ms，解析与规划 p50 均 0，执行 0.71、fdatasync 2.32 ms。阶段可能重叠。首波准入和发布均未观察到重量级锁挂起。新一轮最慢 37.69 ms，准入 fdatasync 12.35 ms，前轮 55.55 ms 尾未复现。逐窗 `fd9e88d6eab6c29354620c44248b73ec7e235678a0bf96020aa19adfeb081ddb`，汇总 `152746aca40a0c08b787dda0f95814e75768640ebffeb125cd27d6033ba6e378`。线上 `bca5b40`，HTML SHA-256 `c2b44f152111cdaa76934b274481c82d0b419a1eeb53881e662b4655f691c7bf`，Chrome 核对新表四行。按每个请求的 PG 解析和规划区间并集全部扣除，两段 SQL 的可扣耗时 p50/p95 为 8.44/10.60 ms，元戎乐观估算 17.38/21.65 ms，仍高于该轮 Mooncake 的 14.59/15.60 ms。这是诊断上界，未计提前准备成本。
- 用独立 managed worktree 将单分片标量 SQL 提交 `7fbf05e` 按原范围 cherry-pick 到 `0b3eaf5`，新候选 `70c649b`。只改 `catalog/postgres.go` 和 `catalog_test.go` 两个现有文件，整体仍为 29 路径。天梯 `scalar139` 终态 `verify=0 cleanup=0`，官方单测和实际 SDK race 均通过，真实 PostgreSQL 的单分片、批量、回滚与并发身份测试均通过。测试清单 `4c074fa8bc24ff8715568ebf2c2957cbaa6f9e4850c26a0931976e9f21311086`。远端已核对 `yche/codex/yuanrong-pr300-scalar-rebased` 指向该提交。无探针 `scalar140` 按 `0b3eaf5 / 70c649b / 70c649b / 0b3eaf5` 执行四实例、并发 1 和 8 的首波与复用 Put。每窗 576 个读回，另比较客户端启动加首波。控制器 `1908179` 已启动第一窗双后端，脚本清单 `962aa997bcda8968e993755a204ac8dabe68a7ade93b23ad9f506468fe04e38c`。

### 标量准入四窗与独立发布优化

- `scalar140` 四窗 `verify=0`，2,304 次写后逐字节校验通过，四组双后端均退出，WAL 段切换均为 0。单并发 4 MiB 冷写 p50/p95 是基线元戎 18.11/23.43、标量候选 17.77/22.37、候选同窗 Mooncake 14.43/16.13 ms。候选冷写 p50 高于同窗 Mooncake 的配对差区间 [+2.61,+4.88] ms。并发 8 首波 p95 由 32.09 到 36.53 ms，候选减元戎基线区间 [+0.44,+33.06] ms。并发 8 复用 p95 由 16.98 到 16.58 ms，同窗 Mooncake 为 21.67 ms。完整启动加首波也保留单独结果。标量提交保留为独立候选。
- `scalar140` 逐窗 SHA-256 `66337d9f0e52148beefaea15599f48d01eec2ab13b15b62aa147305e97674509`，正式收据 `35d0975714bc49bd8f7f7a556a2a336bf0d90a67427169ef772ef00b44f0d7fc`，汇总 `a6e6e92cca1af4a67b87f6c560a563c80092184112be0684b8caf24e98778725`。报告发布 `265c80e`，HTML SHA-256 `a67d50a4ecd4827e3b81d07f0668ec98f31434f1a9a3b62e374bb0c43049f867`。Chrome 核对四表行、API/含启动切换和颜色。PR 更新并重载，核对 116/116、67.32 ms 正式冷写与新候选 32.09→36.53 ms。PR 正文 SHA-256 `b53b85246742706936964a610de69d7aba4d969c123f7cb4a775493c38f4ed36`。 [标量四窗](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-scalar-put-rebased) · [PR #300](https://gitcode.com/openeuler/KASandbox/pull/300)
- 从 `0b3eaf5` 独立建立发布库存候选 `fb4caad`，将按目标分组的 LEFT JOIN 改为只对该 upload 的登记分片做关联聚合。保留原有行锁、完整性校验、事务提交与指针切换。只改两个现有文件，整体仍为 29 路径。天梯 `publish141` 终态 `verify=0 cleanup=0`，官方单测、实际 SDK race、空对象成功及多余分片拒绝通过。通用 `EXPLAIN` 对应计划少一个 Sort 和一个 Nested Loop，估计成本 37.54→37.43。验收清单 `eabadf75a62c28750675d6a4f78f637b4e8cdf066d84ff42c891d901f4ed6cc1`，执行计划 `e3b52d33298ff6791ea49068ad37a0cc3e5c6c35fe6d1765f358e0cfdfd77b0f`。已推送到 `yche/codex/yuanrong-pr300-publish-inventory` 并按远端 SHA 核对。
- `publish142` 按 `0b3eaf5 / fb4caad / fb4caad / 0b3eaf5` 跑无探针四窗，对 4 MiB 首波和连接复用分别比较并发 1 和 8，同时记录客户端启动加首波。控制器 `1967300`，脚本清单 `58aaca1297bafc2f662676346b9b7021b269a89a485000c1f3af76b4ff0ad5c2`。06:23 已完成第一基线窗并核对两个后端控制器、十个后端角色和 PostgreSQL 都退出。
- `publish142` 四窗终态 `verify=0`，2,304 次写后逐字节校验通过，四组临时后端和 PostgreSQL 均退出，无 WAL 段切换。单并发 4 MiB 冷写 p50/p95 为基线元戎 18.34/22.81、库存候选 17.85/24.23、候选同窗 Mooncake 14.19/15.23 ms。候选减基线的 p95 区间 [−1.51,+28.04] ms，候选减 Mooncake [+5.92,+34.49] ms。C8 首波 p95 为 34.21→32.56 ms，候选减基线区间 [−3.66,+0.77] ms，候选同窗 Mooncake 29.07 ms。C8 复用 p95 为 15.93→15.74 ms，同窗 Mooncake 22.07 ms。候选保留独立分支。
- `publish142` 汇总 SHA-256 `0454c888f42a851179cfe6127b66bda096b0b4f3870c1597827bb0072a0ca8d2`，四窗收据 `f16f76136056c239c9755fa6165b953ea67485c3f941a31f395ddf09f2badec3`。报告发布 `736e3a4`，HTML SHA-256 `8ffaeb1f2d57d1a5bf841f88900e91c014bae44b2a9f02a90e56ae155a4f67c8`，Chrome 核对图表、API/启动切换和 PR 摘要。PR 正文 SHA-256 `2528c74e8edb8f6986f9436951b22d09f4419aa197194092d7961a6ef5922b62`。[库存查询四窗](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-publish-put-rebased)
- 独立候选 `2f8d229` 提前在首条 PG 连接解析三条写路径语句，保留 SQL、写入锁、库存校验和同步提交。改三个现有路径，整体 29 路径。天梯 `prepare144` 官方单测及 YuanRong SDK race 通过，真实 PostgreSQL 16.15 上确认三条语句已准备，终态 `verify=0 cleanup=0`。首次功能轮次两个测试阶段均通过，格式检查发现两处空格并以独立提交修正。远端 `yche/codex/yuanrong-pr300-prepared-writes` 指向 `2f8d229`。
- 天梯 kubelet 的 nodefs 和 imagefs 同时报告 `/home` 对应的 390.57 GiB 容量、约 0.65 GiB 可用，仍为 DiskPressure。根分区约 9.7 GiB 空闲。将新四窗两侧的运行数据和 PG WAL 一起放到根分区的独立 XFS 路径，旧目录保持。首次重定位在预启动目录因 umask 缺少 traverse 权限退出，清理该轮未启动后端的空 cgroup。重试控制器 `2044181`，脚本清单 `1d4c4ade593e4f1082280e12be947cd239e4bf037bd5d8ad9b931b7ab3553498`。
- `prepared146` 终态 `verify=0`，基线与候选四窗均核对根分区 XFS，2,304 次写后逐字节校验、四个后端退出收据通过，无 WAL 段切换。C1 4 MiB 首波 API p50/p95 为基线元戎 18.83/24.64、预准备元戎 16.27/19.84、同窗 Mooncake 14.26/15.58 ms。候选减基线的 p95 区间 [−45.05,−0.92] ms，候选减 Mooncake 的 p50 区间 [+1.26,+3.78] ms，p95 区间跨零。C8 首波候选 p95 33.59、同期 Mooncake 28.61 ms，复用为 15.74/23.63 ms。C1 客户端启动加首波候选 p95 305.44、同窗 Mooncake 767.77 ms，候选减元戎基线区间 [−255.04,+229.50] ms。候选保留独立，PR 源分支保持已披露的当前版本。
- `prepared146` 四窗收据 SHA-256 `ff74885979f1757f19b5ca6a76dab742d2b420c7c79b535feea586862e6eafa8`，汇总 `1d627a53c1c41581013b88b893b4a52630d71890269eab387679bbc825c54754`。线上 `fe3dc54`，HTML SHA-256 `303c82f7d75af3bbd93c866befb08915b065575d1f14af776f40deee8f218124`。核对 ECharts API/含启动切换，PR 重载核对 19.84/15.58 ms、1/2/4 实例和完整 Guest 行，正文 SHA-256 `7e0af394f731b4946f7fe6471a7a2183508ce3f4623e6f96899f48ff6d6ec54b`。[预准备四窗](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-prepared-put-rebased)
- 检查 SDK 已安装头文件的批量发布接口。共享 Buffer 版 `KVClient::MSet` 在部分成功时可返回 `K_OK`，不给逐键失败列表，无法单独承担目录发布前的完整性确认。返回失败列表的值视图重载单个值限制小于 500 KiB，无法承担本轮 4 MiB 分片。

### PR 源分支快进与同预算复验

- GitCode 社区 `master` 仍为 `934e2af`。将 `yche/codex/yuanrong-core-kas` 从 `08c0494` 普通快进到 `f0aca3ed893c2819efac86e2b2a5e2b10423c6c9`。该提交同时保有旧 PR 和社区主线祖先，文件树 `b2647902f4d625c960fe12efd9966ec52b5176d8` 与已跑单测、真实 PG、SDK race、Helm、严格 dry-run 和扩容矩阵的 `0b3eaf5` 完全一致。Guest 性能用 `3dbdafa`，116/116 完整功能和 53/53 资源回收用带四个验证器文件改动的 `3bd5a27`，两者与 PR 的 `storage-yr` 树一致。
- GitCode 重载确认仍为草稿，相对社区 26 个提交、29 个文件。新正文 19,977 UTF-16 单元，SHA-256 `869879f0b432a9a2b032451f068072a27e663755cbaafa4442a923fdfce8faf2`，保留 Guest、缓存读写与具体受测提交。报告线上 `28aa9ddd04c29c2e1a53dbd1f5878f571831eb0e`，HTML SHA-256 `43dfac0c64697930a1ce0fffd70705cb3e28fb909a31f417bd22aa69c76f3b15`。浏览器核对当前文件角色和 +8,785 / −3 行。按 Git 归约，SDK 与共享内存 6 个文件 +1,578，持久目录 4 个 +2,274，文件读写 10 个 +4,640，构建 3 个 +37/−3，部署 5 个 +245，根入口 1 个 +11。[当前开发视图](https://yche.me/ops/kasandbox-pr258-split-20261129.html#current-development-view) · [PR #300](https://gitcode.com/openeuler/KASandbox/pull/300)
- `shared-budget147` 四窗固定 `2f8d229` 源码和同一 ELF 对照 2+6 / 共享 / 共享 / 2+6。每侧仍为同绑核、总限 8 CPU、24 GiB 服务内存、12 GiB 共享载荷；元戎的两个子组在共享窗由父 cgroup 共同限额，Mooncake 配置相同。根分区 XFS 用于运行目录和 WAL。分别跑 4 MiB Put 与整对象读取，C1/C8、首波和复用，预计 4,608 个正确样本。控制器 `2111582`，清单 SHA-256 `e522853fed038bba9d7f438129e1b47ad0197dc2dea93e8020de1f634b913552`。06:56 前两窗 2,304 次校验完成，父组和叶子组记录的 CPU 节流周期均为 0，后续两窗待完整核对。
- 目录通用计划候选 `f69508a` 从 `2f8d229` 仅改两个已有文件。在连接明确要求 `force_generic_plan` 时，初始化用不带 `ANALYZE` 的 `EXPLAIN EXECUTE` 触发已准备的准入、发布计划。实际写入和同步提交仍在原路径。新增真实 PostgreSQL 回归检查两个 generic plan 计数、没有上传记录或 advisory lock，随后正常写入并解析发布。功能控制器 `2142247` 等四窗结束，清单 SHA-256 `5c5da425517e4093f224407595cda72e6a485665d814d150d0958508088b9723`。
- `shared-budget147` 四窗 `verify=0`，4,608 次逐字节校验通过，四组后端退出，四窗 WAL 段切换和 cgroup 节流均为 0。4 MiB C1 冷 Put p95 按元戎 2+6、元戎共享、共享窗 Mooncake 为 24.62 / 19.68 / 15.41 ms；共享减 2+6 的配对区间 [−20.52,+1.02] ms。C8 冷 Put 为 33.66 / 33.73 / 32.06 ms；C8 复用整读为 7.12 / 7.36 / 19.22 ms。八个固定与共享配额的 p95 区间均跨零。汇总 SHA-256 `135a8ce89862fe7321cb9f74cbf10ccbc5b26161476d059db5807b76c6af52d6`，四窗收据 `2526c28bbeae4b41700e176ac56acdf5f0e298cdad617f538f7dd5b62660a778`。线上 `45d7e65`，HTML SHA-256 `a36b5146a8037c9a1c0e855e74c0b75464c46ae00c1846ad1f3373e16b0f468e`，Chrome 核对读写场景及 p50/p95 切换。[同总 CPU 配额对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-aggregate-cpu-budget)
- `generic-write148` 终态 `verify=0 cleanup=0`，官方单测、真实 PostgreSQL 和 SDK race 均通过，包含 `TestPostgresOpenWarmsGenericWritePlansWithoutExecuting` 与原锁取消回归。结果清单 SHA-256 `88dafc711a995f22806baba74d6cb1fe58c280fc4531cc258acb6fd528266da7`。候选性能四窗 `generic-plans149` 按 `2f8d229 / f69508a / f69508a / 2f8d229` 比较，固定 2+6 核、4 MiB Put 与整对象读及初始化口径。控制器 `2196779`，脚本清单 SHA-256 `5c2c9cd32f5056a13cc03adc29d9891b8cedd4420a170dab15d67275c5af7184`。

### 预生成执行计划结果与文件上传重叠

- `generic-plans149` 四窗 `verify=0`，4,608 次逐字节正确，四个后端退出收据齐全，WAL 段切换和 CPU 节流均为 0。C1 冷 Put p95 为元戎仅预解析 19.51、预生成计划 15.83、候选同窗 Mooncake 15.79 ms。候选减元戎基线的 p95 配对区间 [−4.06,−2.44] ms，候选减 Mooncake 的 p95 区间 [−25.88,+1.06] ms。计入客户端启动后，候选减基线的 p95 区间 [−208.85,+7.70] ms。C8 冷 Put p95 为 33.21/42.20/31.31 ms，候选减基线区间 [+0.62,+168.88] ms。第三窗原始 `trial=6` 的 8 个元戎请求均超过 100 ms，最大 202.37 ms。C8 复用整读 p95 为 7.37/7.22/21.61 ms。计划预生成保留在独立分支，尚未查明 C8 慢样本的具体等待。
- 四窗收据 `5f225e91dc7dbbacae9b5881c8e56dcba213d46711059160dc1756fba1dead05`，汇总 `35804711cce4334a42f2cc839203c9d32c7a346e87d6cad3bea76f88104ad712`。PR 正文 SHA-256 `94c18df729b1d5d09fd895b5c48b46fc68019738aca15ea389f49212ddd10e83`，浏览器重载核对 PR 源 `f0aca3e`、三项实际时延、116/116 Guest 与报告链接。ECharts 已实测场景及 p50/p95 切换。线上报告 `eb8edc7`，HTML SHA-256 `a65dec423e9cae5e643d1a00799faa7f07e1467a9cd912fc63f7c0157348efea`。[执行计划四窗](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-generic-plan-put)
- 离线复算前序 `guest126` 16 对的同步上传，固定原始追踪哈希和时钟对齐，逐对校验 WAL flush 归并加各间隙恰好等于总时长。第 14 对的元戎同步上传 299.17 ms，其中 flush 重叠 85.83 ms，首次 flush 前 15.13 ms，flush 之间合计 197.69 ms，最长间隔 85.38 ms，最后 flush 后 0.52 ms。同窗 Mooncake 上传 115.34 ms。该元戎窗口整盘利用率为 5.54%，间隔内活动没有按请求归因。新归约 `ecea198b1428d698bbdcc5e7a8e4e63678fefeff610de0ce3d06e8d574f88254`。
- 直接从 PR `f0aca3e` 建候选 `ebe843b`，在目录意图提交期间将文件第一个完整的 4 MiB 分片读入已有 SDK 共享缓冲区，放开写 latch 后等待提交确认。目录应答未知时取消并回收缓冲；缓冲不可用沿原路径；确认提交后才可发布数据。改同一 PR 中已有的 4 个文件，总路径数 29。天梯 `file-overlap150` 终态 `verify=0 cleanup=0`，官方、真实 PG 和实际 SDK 标签 race 均通过，定向用例验证正常发布、丢失提交确认及回退。输入清单 `6bce26616a288f126d7eab227aa06e7f80d3de57dce51737ceadc32f39d779f9`，结果清单 `71733bed56e9e0c8a9990e686c5774ad1416f2bde125cce3e871fa286648d8cb`。已推送 `yche/codex/yuanrong-pr300-file-overlap` 并核对远端。
- `file-overlap151` 控制器 `2312809`，运行 SHA-256 `0a7c98bf717f360adab8b12a574bcf6be7ea2ea6588e698ee665f7140f6f8a72`。以精确 PR `f0aca3e` 和 `ebe843b` 对照 16 MiB StoreFile、4 MiB 内存 Put，四实例、并发 1/8、首波与复用。07:15 确认第一窗实际后端就绪并写入正式样本文件。正式留存全四窗汇总，再判断继续做同版本 Guest 对照。
- `file-overlap151` 终态 `verify=0`，四组后端均退出，4,608 次写后逐字节读回通过，无 WAL 段切换。16 MiB 并发 8 文件写入 p95 按当前 PR、重叠候选、候选同窗 Mooncake，首波 50.87/42.10/119.59 ms，复用 36.60/30.88/89.50 ms。两项候选减基线 p95 区间 [−87.30,−4.93] 与 [−7.10,−3.95] ms。单并发冷文件写 p95 为 32.64/32.82/31.16 ms，候选减基线区间 [−0.74,+2.09] ms，候选减 Mooncake 区间 [+0.87,+3.96] ms。内存 Put 并发 8 首波 p95 33.74/33.33/29.42 ms。四窗收据 `2b5388f13edb0825e27dd79cec3b6615281714d0aa17554108ccb4c271a23990`，汇总 `6e67216be39e77c1715259722ad80f697316a18fdb2660f8b606472feef3ff07`。
- 文件结果报告 `1d50ab28fb48718ada8e3283e23231c39558f5e5`，HTML SHA-256 `e7eceb5fb88945e1c7d0fa00cf9f95eb39548375abbcf95140773134e1ceb979`；浏览器核对文件与内存场景、p50/p95 和完整结论。PR 新正文 20,000 UTF-16 单元，SHA-256 `42488b9da698ffdaa80284cbbc78c458ba53eb2511b1ae4d08e0a3529cc7bfe1`。重载核对新文件写入、计划预热、116/116 Guest 与报告链接。[文件分片重叠四窗](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-file-admission-overlap)
- 天梯 `guest152-build` 终态 `verify=0`，两份编排器以精确 PR `f0aca3e` 与 `ebe843b` 构建并通过 `ldd -r`，在外置 Go overlay 加入文件读取、SDK 缓冲准备/提交等待/发布以及带 PostgreSQL PID 的准入和发布跨度。构建输入清单 `eff13f128e29b6636ea02d47e515416fdf6f442f59fb46db92a8184af1b71bd0`。Guest 控制器 `2441592`，脚本清单 `104057bc5ab0a34353519d327b7736f42779dae4a78c40e618abee3a68f88e19`。8 对计划使用同样的快照、同节点双后端与根卷 XFS，按请求匹配六个制品、PostgreSQL PID、执行/锁等待、WAL 和同线程 fdatasync；离线夹具通过 trace 祖先、区间裁剪与同 PID 过滤检查。
- `guest152` 首对运行后确认 PostgreSQL 探针已捕获真实执行、WAL 和同线程 fdatasync，但原 OTLP 接收器白名单过滤了存储阶段。保留该轮快照读回及 WAL 数据，允许原流程正常恢复前端。修正的独立接收器保留存储跨度和通用父子 ID，并有专门的 OTLP 回归，构建控制器 `2482684`，输入清单 `066d11f4520830d3dbf64bb83c0ce6389a303229479480a789c4df1123e313dc`。复验控制器 `2483794`，脚本清单 `888fe6f4a51a4431561e124d75e94fccf5f0df175bcc0cef0472ce2a527a1d6f`，等待首轮读回、临时后端退出及原前端恢复，也等新接收器回归通过后再启动。07:32 首轮已完成 3 对，12 次恢复和 6 次新快照读回正确。
- `guest152` 终态 `bench=0 cleanup=0`、存储归约 `reduce=1`。8 对、32 次恢复及 16 次新快照读回通过，16 个试验缓存均回收，临时后端和 PostgreSQL 退出，原前端及配置恢复。WAL 汇总 `c99403975557222037fef25c336d2d2c5626956762dabe5d8a58736e8262fe19`，含 1,400 次 `XLogFlush`、194 次同线程 `fdatasync`。首个核心目录跨度缺失复现，保留失败收据。校验过六个制品区间，元戎 8/8 对由内存快照体最后完成，Mooncake 6 对内存体、2 对根文件系统体，归约 `d842ede93ece2bce3bc73e1a396e32f26a7e11943e5cd111d146a0aaaa8aabed`。
- 同法检查 `guest126` 的 16 对，元戎 15 对由内存快照体最后完成，Mooncake 有 13 对。第 14 对元戎 299.17 ms 的上传中，内存体跨度 295.92 ms，比次晚制品晚 31.40 ms。按固定消费者源码核对，未启用压缩时内存体经 `UploadFramed`、`yuanrongObject.StoreFile`、`storage-yr.StoreFile`，覆盖文件分片候选。归约 `3eb2de4f49e2be3173528887d8ccec15b0322cdb4b1b16d4b927f811a2fc3d0a`。该跨度包含等待、适配和后端调用，后续由同一 trace 下的细分跨度归因。修正接收器 `verify=0`，真实 OTLP 导入回归确认保留 `kas-*` 及中间父子 ID。
- 07:46 复验控制器 `2483794` 存活，已完成两对、第三对已捕获元戎上传。三个同请求追踪中，内存快照体各有 20 次 SDK 共享缓冲准备和发布。首对基线 154.57 ms 的上传中，内存体目录准入 SQL 81.11 ms，按调用 PID 归入 71.93 ms 的 WAL 锁等待，其中 71.40 ms 与另一 PG 进程的 WAL `fdatasync` 同窗。第二对 `ebe843b` 之内存体、根文件系统体的读文件分别与各自的目录意图重叠 11.03、53.30 ms；内存体目录准入 SQL 85.00 ms，含同 PID WAL 锁等待 39.37 ms、同线程 WAL `fdatasync` 35.73 ms，SDK 发布区间并集 6.39 ms。这是运行中按起始与当前主机时钟对齐的诊断，待结束收据、终止时钟和全轮样本再出正式分布。诊断摘录 SHA-256 `96d60a2f76ab89c0b0e48de21d0985b462720501aec691a615bb39ded6b99e7b`。
- `guest153` 终态 `bench=0 cleanup=0`、`reduce=0`。8 对、32 次恢复、16 次新快照读回通过，16 个缓存回收和原前端恢复。终点时钟对齐误差上界 894 ns，1,394 次 `XLogFlush`、198 次同线程 `fdatasync`、133 次 WAL 锁等待。终态归约校验每个锁等待或同步事件均属于同 PID 的 WAL flush。内存体最后完成为 6/8，三个内存体准入样本的 WAL 锁等待超过 30 ms。第 6 对的内存体等锁 67.44 ms，其中仅 8.67 ms 与其他 PG 会话 `fdatasync` 重叠。数据 SHA-256 `363e3e9847baeaf3ab2519414401afdefad798fb64c10cf42d94ee5edf021fd6`，诊断清单 `0d528930e476931ae9fe202cd4ed703f9c834b23db34328ad77a9c57cb9bfe59`。
- 候选 4 对的内存体、根文件系统体读取与目录准入重叠中位数 7.59 / 33.80 ms。候选元戎 / Mooncake 的复用编排器恢复新 VM p50 1327.21 / 1339.10，快照 API p50 1368.72 / 1275.81，同步上传 p50 93.63 / 99.62 ms。已发布页面 `70ae485d25ac75df43c646d41e2138dbdd443502`，服务器源文件 SHA-256 `c1c028fb46eb5de60b05d11d8fb47e78915459a44ee3ad31b215ec13361f1f7c`。修正文件写入表的两个版本列名，浏览器核对三种 ECharts 视图、8 行明细和 1440/900/390px 的目录与溢出。PR #300 正文重载核对新增结果、正式 40 对与 116/116，源分支 `f0aca3e` 与候选 `ebe843b` 已通过 SSH 核对。[端到端逐请求分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-catalog-sdk-stages)
- 从 `guest153` 精确 trace 匹配 16 个 Checkpoint，以互不重叠的区间核对 SDK 总时间。候选第 2 对完整快照多 91.76 ms，模板获取与 VM 恢复多 114.08 ms；第 6 对多 123.28 ms，本地 prefetch 映射持久化与存储上传分别多 102.72、75.43 ms；第 7 对多 161.87 ms，快照准备与缓存多 302.83 ms，存储上传少 79.07 ms。第 7 对 COW 导出 238.86 / 118.10 ms，导出结束至 Pause 返回 213.01 / 11.84 ms。端到端阶段汇总 SHA-256 `6d4a146782bcb63e23af217ca95e450bb772c2191d9ebe0ffa7cebf98975d8e5`。
- `pool154` 四窗 `verify=0`，固定当前 PR `f0aca3e`、相同 ELF、四实例、空闲目录连接 `2/4/4/2`、总 8 CPU 内目录占 2 CPU 和根卷 XFS。4,608 次逐字节校验、四组临时后端退出，八个子窗均无 WAL 段切换。32 KiB C8 首波 API p95 为元戎两条 7.27、四条 7.48、四条同窗 Mooncake 4.73 ms。候选减基线 p95 区间 [−0.11,+0.62] ms，候选减 Mooncake [+2.54,+3.05] ms。计入启动 p95 为 317.64/287.85/883.12 ms。4 MiB C8 复用 Put p95 为 28.30/15.18/22.23 ms，候选减基线 p95 区间跨零。脚本 `5a83e8fb807583a0334540b9f51e6065bbd696ced04cf28d2c16be3267292639`、四窗 `9042e4e87fe44d598d2c420dc9e01470853177d3b9cfc4a8e41ba411a7f6c06d`、汇总 `0ae69f75e3c47056e1da54fd9b4ad4edd42b36d9ba5a10ed1ee6df2902d7cc2d`。
- 线上报告提交 `77b625fd7b862f56d8a264b3d2e75eb09fd4f258`，服务器源 SHA-256 `40ea1dfcb554d938bf8d39208525beafdd9df6c26e981c2057af0d16552333e0`。Chrome 核对 ECharts 启动与复用、p50/p95 切换及三行快照控制阶段；PR 新标签页复核 32 KiB 首读、启动和 Guest 116/116。[冷读四窗](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-four-idle-catalog-pool)
- `guest155` 构建终态 `verify=0`，在 KASandbox 消费者工作树上固定同一 `ebe843b` 存储模块，Go overlay 仅比较 `Sandbox.Pause` 首份元数据文件串行或与 rootfs 导出并行。两侧保留文件 `fsync`，候选在错误清理、本地恢复和上传前收齐元数据写入结果。两个双标签编排器通过 `ldd -r`，根文件系统导出和失败回收两项既有测试通过。输入 `000dadea85735366d273c69479df68818c172568bdec120b79770b99d6f818ba`、结果清单 `0fe1f075126af428ebfe3200031c11e2c585232208b446f61f6d96f5c15a05fa`。天梯 `/home` 只有 20 KiB 空闲，现有 Guest 控制需在该分区写配置、日志和状态，真实 Guest 复验尚未启动。
- 天梯完整 `guest153` 的 16 个试验缓存回收量为 916,783,104–934,109,184 字节；`/home` 中 16 份试验日志 10,043,392 字节、配置及状态 630,784 字节、控制目录除 trace 外 1,257,472 字节。将本任务已关闭的原始 trace 42,316,911 字节迁至根卷 `/var/tmp/kas-owned-guest153-trace/spans.jsonl`，同步并复核 SHA-256 `78f0da29513160f7ea66ddbab5f9c740e70b1aaed292c355f083b244f874ebdd`，原路径改为可读符号链接。满盘首次无法先建链接，已在归档完整校验后释放原副本并立即恢复路径。`/home` 由 20,480 增至 42,344,448 可用字节。历史 `gion6` 的 41 份 cache 共 29,036,015,616 字节，`gion45` 的 25 份共 17,410,977,792 字节，均位于 `/home` XFS，未发现这些路径下独立挂载。
- `guest155` 采用根卷写 trace，并在各试次回收约 0.9 GiB。原入口因接收器使用独占创建且传入了符号链接，在启动后端前失败。改为传实际根卷文件路径，保留首次输入和失败收据，复验控制器 `2705906`、脚本清单 `c18690610badcd6b2406c9f03edf747dea72d6d50dcbf6d18a4e2f9388936302`。两边都读回 24 个相同制品，10:12 已完成 3 对，12 次恢复和 6 次新快照读回正确，6 个试验缓存回收。第一候选对元戎、Mooncake 的首份元数据写入与 COW 导出重叠 4.97 / 4.83 ms，基线两侧为 0；该数值为逐请求观察，整体差值依赖完整八对。
- 冷读独立 KASandbox worktree `e036cb448c983fb70af0503b00fcf323ca0a0d8d` 从 PR `f0aca3e` 修改三个既有目录文件，整个候选仍为 29 文件。仅在显式配置空闲连接、通用计划和 pgx 语句缓存时，把查询发布指针的 PostgreSQL 通用计划提前到已有的连接准备阶段。保留读取时租约和实际查询，回归验证两个空闲连接的计划、无 advisory lock 及对象不存在语义。真实 PG 与 SDK race 控制器 `2713232` 等 Guest 清理，输入 `10a242f75be9356e5a5e28cd20b9cd727a29c7ba68993a1152a863ac3a5b944f`。四窗控制器 `2716093` 等功能测试，固定双方元戎空闲连接 2、同步持久化以及同一验证入口，含启动加首波的 32 KiB 整读和 4 MiB Put。脚本清单 `df88884ea758b71de77a1335e5e36077b28e6e985466a59de02b12eaae0f4607`。
- `guest155` 终态 `bench=0 cleanup=0`，8 对、32 次恢复、16 次新快照读回通过，16 个缓存回收，原前端恢复。原归约误读 Checkpoint 根跨度可省略的 parent 字段，保留 `reduce=1` 收据，使用校验过的原始 trace 单独归约，元数据和目录的结果都通过。并行候选的四对元戎 / Mooncake，首元数据和 COW 导出重叠 p50 5.49 / 4.74 ms，快照 API p50 1219.17 / 1200.83 ms，复用编排器后恢复新 VM p50 1333.87 / 1336.02 ms，同步上传 p50 113.80 / 85.79 ms。元戎串行到并行的 Pause p50 444.09 → 449.07 ms。结果清单 `67971b01bc10bb5dbc7ff89404f28e2bae5cfdbc1df6b39f414fac8072a3bd7b`；元数据归约 SHA-256 `aa5aa6d4c726afabcbcb189fc87d65d4d1bcb148737d6293f3170acf0bfba92c`。
- 社区主线由 `934e2af` 进至 `199dcfb1b49fd7fa95a0c47e3f29833b7ad26b11`。构建号 1.1.0，验证默认 Firecracker v1.14.4，与天梯实际二进制 `--version` 一致。将 GitCode PR #300 普通快进 `54e5d8b92e9e257e8e579bb8863637a0527358c9`，保留 `f0aca3e` 祖先。对比两次相对主线的 Git 二进制补丁，全部逐字节一致。`storage-yr` 树 `9e5b335ac4f16cfc25611a15ed85964d7b08fe99`，27 个提交和 29 个文件。新增主线的四个文件分别为构建、验证默认和两份文档，修改过的 shell 脚本语法通过。线上报告 `8bf855faab7c1ae072c4b93d6901c95c1cc9a630`，服务器 SHA-256 `9ae609cd1a46ed10e3cffaad37001c16406b24676a8a184a44fc180eafe3c7b1`，Chrome 核对三种阶段切换、六行结果和 PR 重载。[元数据阶段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-initial-metadata-overlap)
- 为保留天梯 `/home` 余量，冷读验证在私有挂载命名空间读取原编译缓存，新对象和元数据写入根卷。检查宿主仍为 XFS，控制脚本 `67e7bca8153b321d0aa1f5c5e2073f378ad3f252f13c96803e60dcf3928761f0`，控制器 `2722699` 和 `2722708`。`read-plan156` 终态 `verify=0 cleanup=0`，官方 Go、真实 PostgreSQL、原生 SDK race 和两条已规划连接回归通过，结果清单 `926d5dd4d6697160fe36b76aff48f9ef94bb1aa3574a066d70d5702276cb7f41`。`e036cb4` 已推送 `yche/codex/yuanrong-pr300-read-plan`。`read-plan157` 前两窗共 2,304 次字节核对完毕，依据上一轮四窗实际约 0.78 GiB 输出，在首窗运行时将下一窗启动空间阈值从 5 GiB 调为 4 GiB，测量入口及参数未变。新脚本清单 `458d44d161fd72e63c8c7f4e72794597c9af88ac4ef59c20df3be0d555d98456`。
- `read-plan157` 四窗终态 `verify=0`，四组后端退出，4,608 次逐字节校验通过，八个子窗无 WAL 段切换。32 KiB C8 首读 p95 为元戎基线、候选及候选同窗 Mooncake 7.47 / 4.21 / 4.79 ms。候选减基线的配对区间 [−3.91, −1.93] ms，候选减 Mooncake [−0.99, +0.16] ms。计入启动后 p95 290.80 / 296.35 / 705.24 ms。4 MiB C1 冷 Put p95 25.11 / 21.20 / 15.69 ms，C8 复用 Put p95 16.16 / 15.41 / 22.21 ms。第 3 窗收尾和第 4 窗期间同盘 `/home` 可用空间由约 12 MiB 增至 39 GiB，候选留在独立分支。结果清单 `5cb2b0cff3849f6537d6e4e7394ca84246c0df0b97064174ed4a0da278f7f99d`，汇总 `58c88d3848089ee39bcd792c85695a0b40ee4bfe2162cea9dae4baa5328e77ca`。
- 线上报告 `e4566e97a81f545e6971531f33119aa8c29bc3ba`，服务器源 SHA-256 `15bedbf1180cfb2262c61e1306137a415d88ae213f2d9d8adfbc48399369e367`。Chrome 核对三种视图、p50/p95 和四行分项表，PR #300 正文重载确认候选结果。天梯 10:36 的 API readyz 已恢复，etcd Running，Kubelet imagefs 和 nodefs 均以 `/home` 为准，可用 38.56/390.57 GiB，镜像卷硬阈值 15%，`DiskPressure=True`，旧验证 Deployment 仍为 0/1。[读计划四窗](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-generic-planned-reads)

### 联合读写计划复验

- 在 KASandbox 独立 worktree 以官方 PR `54e5d8b` 和读计划候选为祖先建立 `5ac7debd014afe12b06bb5d0471f05dd66768b4a`。只改既有的三个目录文件，全部仍为 29 个 PR 路径。仅在显式配置正数空闲连接、通用计划与 pgx 语句缓存时，预生成命名空间共享锁、登记、发布和读取指针的计划。实际查询、锁、共享内存缓冲区及同步持久化按原流程执行。已推送 `yche/codex/yuanrong-pr300-idle-catalog-plans` 并核对远端。
- 天梯 `idle-plans158` 终态 `verify=0 cleanup=0`，核对 PostgreSQL 16.15、fsync/full_page_writes/synchronous_commit 均开启、官方 Go 测试和实际 SDK race 通过。新增用例确认两条空闲连接分别已有四个通用计划，预生成时无 advisory lock 和对象写入，后续实际登记、发布、解析成功。输入清单 `0f4c7a36503fbd9f727349d703b8c3aec12cd1abcecf38cccc9113aeb5fe1c99`、结果清单 `09139e2e5887fbb7e52c54029c0517d7e5c13ad0c7dbe6ecaa4913079b92234b`。
- `idle-plans159` 以精确 `54e5d8b / 5ac7deb / 5ac7deb / 54e5d8b` 对照，两个负载尺寸、C1/C8、首波与复用、启动加首波、四实例，固定 8 CPU 中目录占 2 CPU、2 条空闲目录连接、压缩/校验关闭及 FD0。控制器 `2875587`，脚本清单 `69a8faf50cc06e35d968ef2dbf4b056f88db4ca8d9ee9a360eadb6e03fa87f97`。控制器和监测进程的状态分别核对，单独采集同盘空闲和设备 I/O。
- 重新按原始哈希核对 `generic-plans149` 的 C8 Put。第 3 窗第 6 试次中 8 个元戎请求覆盖全部 4 个端点，起始跨度 0.762 ms，请求时延 191.78–202.37 ms，紧跟着的复用波为 12.09–15.83 ms。保留原正式 p95 42.20 ms。仅作敏感性分析，若同时去掉该试次两侧请求，元戎 p95 为 34.78 ms，Mooncake 仍为 31.31 ms。旧日志没有该波的 SQL、WAL 和 SDK 分段。归约 SHA-256 `c63a3c6c545de78b4b3072276b26431d77c8f7ad941db81c64002005bae7fc65`。
- 联合读写无插桩四窗终态 `verify=0`，4,608 次字节核对、四组后端全部退出、八个子窗无 WAL 段切换。首波 API p95 按基线元戎、候选元戎、候选窗 Mooncake，32 KiB C8 为 7.26 / 4.03 / 4.89 ms，4 MiB C1 为 24.98 / 17.89 / 15.31 ms，4 MiB C8 为 29.04 / 22.17 / 31.64 ms。4 MiB C8 候选减 Mooncake p95 配对区间 [−11.58,−7.11] ms。32 KiB C8 p99 7.82 / 11.59 / 5.95 ms，含启动 p95 290.93 / 468.90 / 805.97 ms。第 2 窗第 9 试次候选客户端启动 450.29 ms、首波 18.60 ms，四客户端验证输入文件准备 72.45–99.31 ms，同窗普通试次约 8 ms。669 个同盘观测中 `/home` 可用约 38.61–38.62 GiB。结果清单 `f5ddb9b1adc38b7d8bcd648f2c98b384471f3c685c06bc39d7908b60ea1f0082`，汇总 `5d521ea4d51cafb8845333233241c7fe5e47ee075b5efcd22cf6aca4c4258084`，主机采样归约 `2255a8bf307b22c7e983d5a2662307430b005f1231412f710961c7b2a1e04086`。
- 独立读诊断 `idle-read161` 终态 `verify=0`，864 次读回通过。32 KiB C8 首波 p95 为元戎 3.49、Mooncake 4.72 ms。元戎目录获取、指针解析、SDK 载荷 p95 为 0.67 / 1.90 / 0.73 ms，连接池获取 0.014 ms，计时区间内无 PG 建连。读诊断最大 3.85 ms，未复现正式计时的 17.66 ms。按精确客户端 ELF、SDK 库、进程启动戳、共享设备 inode 与重叠文件偏移核对，四个 worker 各匹配 16 个 memfd；共享映射 SHA-256 `125ecdc547c0db2d23703152915320b56e5898e87452ba9fd212cabfa39b830e`，诊断结果清单 `d2be8781949b53de987549338ea746baff38166ad1357f3258a838f7f1b5ed80`。
- 独立写诊断 `idle-cold160` 最初因端口未释放退出，换用新端口段后先前的空编译目录阻止重试，保留两次收据并改名空目录。控制器 `3025968` 终态 `verify=0`、探针退出 0、全部后端回收，576 次字节核对、271 次同线程 fdatasync、时钟误差上界 4.796 µs。C1 首波 p95 元戎 / Mooncake 20.58 / 15.28 ms。元戎最慢 C1 的登记 / 发布同线程刷盘 6.15 / 3.55 ms，SDK 发布 1.60 ms。C8 首波 p95 197.999 / 230.988 ms，最慢元戎 198.65 ms 的登记 103.26 ms、发布 91.54 ms、SDK 发布 1.66 ms，两段 WAL 写锁等待 96.83 / 50.25 ms，其中分别与其他 PG 会话的同步刷盘重叠 96.66 / 50.21 ms。独立保存诊断与正式对照。重试输入清单 `71bb46f39ae686cee6847c90c3da111fc22fceb75340d6660870cf19b888af6a`，结果清单 `5b9c41cf854b7c36b2db05455a0a71693b7c1be898c4aee8434725390b2c5e2e`，锁与刷盘求交 `ab71af0b7b55b5220d9b5c4710437ff910a1d3d04d8a3716f886548cbf3e8d40`。
- 正式四窗发布 `8ae53044c5de73a2793adc0b03199f8550702a0d`，写入分段发布 `834715a5faacfa89d612fa711461fe381f9c6225`，线上 HTML SHA-256 `39184a49eba825417c56903541e802b50af7f2ad0956288ce3ffd0b9b084a3b0`。Chrome 核对三种视图、p50/p95/p99、四格对应试次表及两行写锁分段。PR #300 正文重载确认联合候选、原 Guest 结果及当前源 `54e5d8b`。当前候选保留独立，单并发冷写与 32 KiB 首读尾部仍有差距。天梯 Kubernetes 节点仍为 `DiskPressure=True`，旧 Deployment 为 0/1，以上数据采自同节点裸机验证。[联合对照](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-idle-catalog-read-write-plans) · [逐请求冷写](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-catalog-write-wal-tail)

### WAL 物理块层与重点场景复验

- `idle-block162` 原试验跑完端到端请求并回收两个控制器、十个后端角色及 PostgreSQL。当前 SCSI 路径的探针看到了派发和回收，未经过试配的 `blk_mq_end_request` 包装函数。归约另发现一条 Mooncake 句柄创建跨度位于该请求计时边界外 4.659 µs，保留首次收据。复验使用 `blk_update_request` 的末段完成、内核请求对象配对、入队/派发及七段 WAL 扇区映射，并只对实际计入 API 的跨度检查请求边界。
- `idle-block163` 固定 `5ac7deb`、四实例、每侧 8 CPU、元戎目录 2 CPU、两条空闲连接、同步提交及根卷 XFS，终态 `verify=0`，探针退出 0，1,152 次逐字节读回，后端清理通过。Linux 记录 5,501 个派发与最终完成配对，568 个写入落入该 WAL 文件七段扇区内，试验前后文件与逻辑卷映射摘要一致。509 个同线程 `fdatasync` p50/p95 2.326 / 3.701 ms，与 WAL 派发至完成重叠 2.231 / 3.536 ms，派发前可观测排队的重叠 0.023 / 0.038 ms。单并发冷 Put p95 元戎 / Mooncake 19.578 / 15.427 ms，并发 8 为 23.535 / 35.050 ms。最慢 C1 请求 19.828 ms，登记、发布刷盘 2.786 / 6.378 ms，派发到完成分别重叠 2.648 / 6.290 ms。此前约 200 ms 的长尾未复现。本轮输入清单 `92f0b424c505ec1c06596555509b9372c992a00878a3277f581ad50bfb5b9f7d`，结果清单 `31ae2d949dfa91089efd337435763f489d8dafbae3781f545201529e76d280e4`，块层归约 `934c1daa5dd49e0695763393df5f52b170a61106fe89756c246457a35eca437d`。
- 线上块层报告 `8f10449ebaaeff1519d008df8bd5de8238db517e`，HTML SHA-256 `8d7a99e10627cbc2d05ed92f97f3a8c7d23396cb18f7eb54e4ce53e8e2a2fbfd`。Chrome 核对三行物理时延和 PR 重载，保留正式四窗、候选与端到端数据。[块设备分段](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-catalog-wal-block-device)
- 重点无探针复验 `idle-target164` 依次对照 `54e5d8b / 5ac7deb / 5ac7deb / 54e5d8b`。每窗每场景 48 次配对，保留 32 KiB C8 整读和 4 MiB C1 Put 的启动、首波及复用。正式目标 6,912 次逐字节校验，以窗口和后端顺序分层重采样 p50/p95/p99。脚本清单 `2dd78d305c99c18d2e51ba21e5656517816e1f1a631e062383a908f69157114b`，控制器 `3119653`、主机监测 `3119654`。首窗两负载合计 1,728 次校验通过，已核对原始样本哈希和退出收据。
- `idle-target164` 原控制器退出 `verify=0`。四个窗口各 1,728 次逐字节读回，四份后端退出收据齐全。按原始样本逐窗校验 SHA-256，原分层配对程序独立复算与正式汇总逐字节相同。八个子窗均未跨 WAL 段，953 次主机观测中 `/home` 约 38.59–38.60 GiB 空闲。结果清单 `35322d89d5159aeba7a60c9c3563969a31bd01512e5e2aab2afac72f1691a8db`、汇总 `ea29c86b7f28eaceae6e79bd0c56e774a20833160ea5216f8ca594426a722028`、主机归约 `cff1849a439537ebacdcdbad6795203ae3be4fdf51a938a313acbd1f5f3bb72b`。
- 首波 p95 依元戎基线、`5ac7deb`、候选同窗 Mooncake 排列，32 KiB C8 为 7.79 / 3.46 / 4.84 ms，p99 为 9.71 / 3.70 / 16.90 ms。候选减同窗 Mooncake 的 p95 和 p99 配对区间为 [−2.15,−1.22] 和 [−18.47,−1.39] ms。4 MiB C1 p95 为 23.07 / 16.58 / 15.60 ms，候选减同窗 Mooncake [−12.65,+3.98] ms，p50 为 19.16 / 12.93 / 14.57 ms，差值区间 [−2.29,−0.11] ms。该格复用 p95 为 12.10 / 11.06 / 10.20 ms。启动加首波 p95 的候选 / 同窗 Mooncake 为读 304.09 / 799.64、写 343.99 / 917.87 ms。
- 扩大样本报告 `bf8b7a28338d8fa94b4e93d1d98ec4414ab01959`、线上 HTML SHA-256 `7e56087dfce4e4bb77b00aab92f35c4d96c6f3d8b9d37c0b3f633a01d6a95426`。Chrome 核对两个场景、首波/启动/复用、p50/p95/p99 与配对区间，并重载 PR #300 核对 6,912 次读回、早先 4 MiB C8 数值和正式 Guest 端到端记录。[扩大样本四窗](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-idle-targeted-parity)

### 独立候选 f624235 的目录解锁预生成

- `f6242357128bd1625c1eec865568f830e837f596` 基于 `5ac7deb`，在已有通用计划配置下预生成读会话的 namespace 解锁和写会话的两层锁释放计划。两个 SQL 及写锁释放顺序沿用原实现。只改三个既有文件，整个 PR 仍为 29 路径。已推送并核对 `yche/codex/yuanrong-pr300-warm-unlock`。
- 天梯功能轮 `kas-warm-unlock165` 终态 `verify=0 cleanup=0`。官方测试和原生 SDK race 均通过，真实 PostgreSQL 核对两条空闲连接各有六个通用计划、预生成期间无锁和对象写入，以及写入、发布、读取、取消和缺锁时回收连接。独立输入清单 `f7349d3f8c5a9b9615bbd54ccf7c7dde345496f11f156518831fba46f9f71e46`、结果清单 `28f87a4c42f32a301079e9f7ac38e12001f8985a4ef2a4b7e09d4e6fb8b33e36`。
- 独立性能轮 `kas-warm-unlock166` 按 `5ac7deb / f624235 / f624235 / 5ac7deb` 比较同一两档负载，每窗 48 个配对试次。使用独立目录、脚本清单 `3819868dadf2f0fe61dc7557b34583da66f0e04f65161ebebe6ec60ca0094327`、控制器 `3371680` 与主机监测 `3371681`。运行产物和 Go 缓存上层存于 /home，目录数据库及 WAL 保持根卷 XFS 分区。
- `f624235` 独立缓存四窗终态 `verify=0`。每窗 1,728 次逐字节读回、四份退出收据、无 WAL 段切换。校验全部原始哈希，独立复算与正式汇总逐字节一致。首波按 `5ac7deb`、`f624235`、候选同窗 Mooncake 排列。32 KiB C8 p95 为 3.53 / 3.24 / 4.92 ms，p99 3.74 / 6.51 / 21.24 ms；读 p95 候选减基线区间 [−0.43,−0.12] ms，读 p99 区间 [−0.39,+10.92] ms。4 MiB C1 p50 为 12.15 / 11.54 / 14.60 ms，p95 为 17.00 / 15.94 / 15.41 ms，p95 候选减基线 [−2.94,+0.45]、候选减 Mooncake [−5.83,+1.52] ms。复用 C1 写 p95 为 9.86 / 10.11 / 9.79 ms。结果清单 `13e004c9ffdac950c1e88cf2fda26daeea0a7d627ae2484f7c875c97d9137bf6`、汇总 `34dbce0f3d28afcaf0d0c605f49fd8a2d664b0f8ae37df39915eaebd684ebe9a`、主机观测 `9a5d37316321b59b486d4fa561e373437e676674ba71b5056a9baa8314e16857`。
- 独立候选报告 `b4bbffd725e3a672c0c2db2b9f557106f34c58d2`，线上 HTML SHA-256 `26940c202bcc87fbdf4b4718b688d38cdb879e66efef61bdd94bb987857b15d6`。Chrome 核对 ECharts 三种视图与分位数开关。PR #300 正文保存并重载核对 `f624235` 单列、`5ac7deb` 扩样摘要、原始 54e 范围、正式 Guest 和 WAL 结果。[解锁独立复验](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-catalog-unlock-plans)

### 目录解锁候选的 16 对 Guest

- 天梯 `/home/worktrees/kyrmeta29/guest168-catalog-unlock` 按四块比较 `54e5d8b / f624235 / f624235 / 54e5d8b`。每侧一个数据实例、12 GiB，24 个固定制品。64 次恢复、32 次新快照读回均通过 4 MiB 校验，32 个临时缓存回收，原前端恢复且空闲。全套脚本清单为 `9ba53591b6b9267b99230f70982f67fd27ed001f9ecae36b144aa8dfab16f704`。两版各经一次在线取证，各匹配 16 个 worker 和编排器的共享 memfd 映射。取证 SHA-256 `e8af192324df8a947bd5a01a4610355831745a8f55bbeeca2845c01fac84d44a`。
- 候选元戎 / 同窗 Mooncake 的 p50 / p95（ms）。启动加读回 5896.27 / 6138.45 对 5645.56 / 6121.86，复用前端恢复 1337.24 / 1447.12 对 1360.68 / 1767.82，快照 API 1201.33 / 1456.87 对 1116.27 / 1531.11，envd 就绪后至 handler 返回 55.60 / 189.53 对 83.75 / 92.51。每格 8 次，p95 对应最大样本。候选对基线的配对相对比值估计，复用恢复为 0.960 [0.925,0.998]，快照为 0.863 [0.743,1.025]，按四块重采样。
- 快照差值最大的第 11 对，完整 API 元戎多 374.87 ms，生成结束至 envd 就绪多 388.69 ms。envd 就绪后的最大差值出现在第 14 对，为 189.53 / 92.51 ms。裸构建无同步上传子跨度，保留原始 `reduce=1` 收据，使用原 trace 和已匹配的 Checkpoint 日志独立复算。归约清单 SHA-256 `ac21d49317b8045dc40326c507e692ef9a89cd523c4ffffdbe6361e4c1b5f725`。[复算入口](../reproduce-current-core.md#复算-guest-端到端分段)
- 线上报告 `02b4ddd594ad9691e6d35c6efd47bae0021734d3`，HTML SHA-256 `0b89060d18c46dcf5947c2b914318587bf1dd6672077697bcb9f84ec5835dc1f`。浏览器核对场景、分位数和请求分段。PR #300 保存并重载确认候选 Guest 与四窗读写结果均保留。[Guest 端到端复验](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-unlock-plans)
- 上传诊断位于天梯 `/home/worktrees/kyrmeta29/guest170-upload-spans`，计划 8 对。控制器 PID 3812077，脚本清单 `281c0d91f6dc86ad1b6ad12c44a25dbe859ed9ff1c93de949253a48a02e4216f`。两份编排器只加同一个上传跨度 overlay，构建和动态库验证通过，产物清单 `1bb631c641c3690fde42db26ae0d630909c145976ce478cd5d9b81641dc952a1`。头两对已取得同步上传和 V3 六制品跨度。现有采集器省略单独的完成通知跨度名称，保留原运行入口，由同一次原始 trace 独立归约同步上传到返回的间隔。
- 上传补测终态 `bench=0 cleanup=0`，8 对、32 次恢复及 16 次快照回读全部正确，原前端恢复且空闲。固定输入 24 个制品、1,817,165,233 字节。独立归约清单 `f16706a5771bbddef73af226746f2bf6bd4c832ae32ab5744b7c00ce17fbc1e1`。候选元戎 / 同窗 Mooncake 的同步上传 p50 / p95 为 46.74 / 162.97 对 74.24 / 97.43 ms。候选慢请求第 6 对，完整快照差 +442.79 ms，handler 上传前差 +355.24 ms，上传差 +93.18 ms。8 对中，内存体最后完成分别为元戎 6 对、Mooncake 7 对。基线第 1 对的 envd 后、上传前为 1446.11 / 15.16 ms，快照准备为 9938.65 / 7478.81 ms。
- 已发布 `ff353003b32f2a0d9f8ead5528ccc071ed44e28f`，线上 HTML SHA-256 `2617e8087f344dfd8e14ebb60fd397673dfcf8be49f872b3297364b69d0fe6d0`。浏览器核对场景、分位数切换和 PR #300 重载后正文。 [同步上传补测](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-guest-upload-spans)

### 写入准入合批候选 9507804

- 从 `f624235` 新建 KAS 独立 worktree，修改两份既有目录文件，总审查范围仍为 29 路径。仅在允许的现有通用预计划配置和默认 READ COMMITTED 下，把 namespace 锁与写意图登记合批。锁后读取新的语句快照，提交确认前不启动载荷发布。取消获取锁时不能产生写意图，仍可在释放后重试。已推送 `yche/codex/yuanrong-pr300-admission-pipeline`。
- 天梯 `/home/worktrees/kas-catalog-admission171` 的官方 Go 测试、真实 PostgreSQL 和 SDK race 终态 `verify=0 cleanup=0`，输入清单 `3855dbd78e2af1ebee61017c385c32499d1a6d777b4c2dd3c1ab5e8024dc68e2`，结果清单 `19085521b7a95a555b1255dcba2e0cae32ddb21e515f66393e855470a4f7acdc`。
- 天梯 `/home/worktrees/kas-catalog-admission172/bench` 控制器 3835284 已启动四窗 `f624235 / 9507804 / 9507804 / f624235`，继续保持四实例、每侧 8 CPU / 24 GiB / 12 GiB、正数空闲连接 2、FD0 与同步提交。仍用 32 KiB C8 整读、4 MiB C1 Put，每窗 48 对。四窗选择已实际检查可绑定的端口段，脚本清单 `b9258729e81db65df8b0d21fd03a9233266163112db2ce962780df3c0718c0e3`。首窗两侧已运行并产生样本。
- 四窗终态 `verify=0`，6,912 次逐字节读回，四份退出收据齐全，零 WAL 换段。按元戎基线 / 9507804 / 候选同窗 Mooncake，4 MiB C1 冷写 p50 为 12.01 / 11.51 / 14.66 ms，p95 为 16.08 / 16.21 / 15.73 ms，p99 为 20.50 / 25.99 / 31.80 ms。候选减 Mooncake 的 p50 区间 [−3.46,−2.65] ms，p95 区间 [−12.97,+2.62] ms。复用写 p95 为 10.61 / 10.70 / 11.35 ms。32 KiB C8 首读 p95 为 3.24 / 3.24 / 4.77 ms，候选减基线区间 [−0.06,+0.07] ms。候选保留独立。
- 在天梯重新校验脚本、原始波次 SHA 和逐项样本后，完整重新归约与正式汇总逐字节一致。结果清单 `674ee00e0ecc2689e1782ac9c5983318c6590a954bd885dab264701c559bfaa3`，汇总 `7d569dc3e5569ee615cb4a6a708fe8f403abe83ae2b2081e59f1fd161ce477b2`。报告发布 `49381958a4bb2bc84889515576ba3b3823d780fe`，线上 HTML SHA-256 `31b7478cbc503a7724100f58b383b603f0d24d02c695c64770525671c5b8a5f8`，浏览器核对场景、分位数及 PR #300 新摘要。[合批四窗](https://yche.me/ops/kasandbox-pr258-split-20261129.html#candidate-catalog-batched-admission)
- 为 `f624235 / 9507804` 启动 40 对独立 Guest 诊断。两份编排器使用同样的跨度覆盖层，采集器测试与动态库验证通过。天梯构建 `/home/worktrees/kas-guest-checkpoint-build173` 输入 `52ba310b1cecba30135b9da2f8f1a2f3304e27c52c930975ba4debfc1d30978c`，产物 `ae5a93a4d3d09c1b788b91a15e7a3e01b3e0158dcc552bc8a50c94103b3875e2`。运行目录 `/home/worktrees/kyrmeta29/guest174-batched-admission`、控制器 4018192、脚本 `6c60ac57f48acf99489b2b74f93431515639e455901a115c22b61cd98ab713be`。第一对的 4 次恢复与 2 次快照读回通过，基线 worker 与编排器匹配 16 个共享 memfd。新归约精确匹配恢复、WaitForEnvd、同步本地元数据更新、同步上传和完成通知。首对基线的本地元数据更新为元戎 / Mooncake 766.40 / 11.75 ms，完整对照收齐后再比较分位数。
- 共享内存观察完成，两版各匹配同一节点上的 16 个 memfd。早期逐请求和整盘采样已经复算。第 1 对元戎本地元数据更新 766.40 ms，同窗整盘利用率 89.83%，写 I/O 平均等待 73.60 ms。第 3 对 Mooncake 快照准备 6,614.71 ms，整盘利用率 94.13%，其本地元数据更新为 1,191.32 ms。第 5 对元戎同步上传 592.37 ms，整盘利用率约 100%。数据描述时间重叠。独立的 1 Hz 进程 I/O 观察在第 8 对期间上线，观察器 4035373，输入 SHA-256 `b73fab159c58f2f8e2e5b02a10739e6eefd57b27aa949311987c27b50893dc7f`。
- 本地元数据为预取映射重写。源码路径执行临时文件写入和文件 fsync、原子 rename、父目录 fsync。在各制品时长保持不变的模型中，重叠本地更新与另外五个制品可缩短第 1 对元戎耗时 145.92 ms、第 3 对 Mooncake 耗时 120.71 ms。逐请求取 trace 跨度，整盘上下文取 1 秒 `iostat`。 [复算入口](../reproduce-current-core.md#复算-guest-端到端分段)
- 候选第 10 对元戎的快照准备、本地元数据更新、同步上传分别为 1,935.74、1,288.71、368.75 ms，其中整盘利用率分别为 95.54%、95.77%、92.67%。按该对 Checkpoint RPC 日志匹配执行编排器 PID，采样窗最大的写入计数来自该编排器。计数反映每秒进程 I/O，设备阶段仍是整盘统计。第 10 对 Mooncake 对应耗时为 440.04、7.80、84.70 ms。
- 单独准备编排器预取提示上传实验 `/home/worktrees/kas-guest-prefetch-build175`，两侧都绑定 `9507804`，覆盖层源码只差一个实验开关。实验侧从已有预取映射内存覆盖获得同节点视图，把同一 JSON 提交给 Blob 上传；本地文件保留基础快照元数据，进程重启后可能丢失本地预取提示。已有异步路径仍使用原文件。新路径的功能验收包括清空本地缓存后用新前端从后端恢复。构建控制器 4046496 等当前 40 对及归约完成，输入清单 `6fd6d22d060db3cd16928dc8fbe63c2edb5c330b3ee3f254350a3476111725d7`。截至 13 对，原两侧共 52 次恢复和 26 次快照回读通过。
- 预取提示回读入口已排队。天梯 `/home/worktrees/kyrmeta29/guest176-prefetch-cold` 控制器 4057353 在 175 构建成功后运行 16 对。每次新快照写完且确认源 VM 清理后，恢复入口停掉原前端，切换到同后端的独立进程和空 XFS 缓存，逐字节校验 4 MiB。由新 VM 的请求日志关联实际构建 ID，哈希从后端读回的 metadata 文件并验证预取映射字段。实验组确认绕开本地重写的请求必须读回非空映射。元数据核对器使用真实恢复日志及缓存文件验证了归属和哈希，夹具覆盖畸形映射拒绝。脚本清单 `6f0680407171a26878969508b97bc15f701ef7ac1128f4f8a7bb9bd85d384559`。共享内存观察器 4066654 在构建后接入，脚本清单 `16f7cb60611d54657f48d4e3db05c93bcb79be7b7a0955bef65c8affa5ff58e3`。
- 40 对诊断的前 22 对通过段落重新归约。候选第 14 对元戎本地元数据更新比 Mooncake 多 1,591.01 ms，快照准备多 1,305.27 ms。候选已有的 11 对中，本地元数据更新超过 100 ms 的请求为元戎 3 次、Mooncake 6 次，保留完整成对结果，等 40 对齐全再发布分布。
- 天梯 `kas-guest-catalog-build167` 构建终态 `verify=0`。固定同一编排器源码及薄适配文件，分别绑定 54e、5ac、f624 的外置 modfile 并核对三个包的归属，三个不同 ELF 的 loader 均通过。原排队脚本的输入检查把薄适配的四个预期文件当作外部文件，改为记录精确路径与字节哈希。最终构建输入清单 `f87209aaa6cc4ad9369b73a3474d9369064fdf1ebbc34bee5d3bde569c83996b`，产物清单 `63983bd7a8c7b7bc02158064526d399b6c85d0684a0379c2c0a8b98bce4595ac`。`guest168-catalog-unlock` 以 54e / f624 跑独立 16 对，固定单实例、24 个输入制品、两个空闲连接、通用计划、FD0 及 `/home` 独立 XFS 模板缓存。运行脚本 `9ba53591b6b9267b99230f70982f67fd27ed001f9ecae36b144aa8dfab16f704`，控制器 `3559713`，命中共享映射的观察器 `3563890`。两侧临时后端已就绪并核对 1,817,165,233 字节输入。

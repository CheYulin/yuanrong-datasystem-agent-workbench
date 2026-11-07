# OpenViking × Yuanrong 构建、端到端与 Trace 手动复现

本手册复现同一批固定输入和操作，不把一次偶然成功、mock fixture 或静默回源当成完整通过。所有源码、缓存、构建产物和日志放在 Git 仓库外；配套源码放在 agent-workbench 的 `scripts/experiments/openviking-yuanrong/`，专题文档放在 `rfc/2026-11-06-openviking-yuanrong-validation/`。若使用下载的源码包，在空目录解压后先执行 `sha256sum -c SHA256SUMS`，并将 `SCRIPT_ROOT` 设为解压后的 `source/` 绝对路径；若使用workbench checkout，则使用其 `scripts/experiments/openviking-yuanrong/`。首次操作前核对 `versions.json` 和本轮最终回执；后续主干更新应建立新实验，不能覆盖这批证据。

## 1. 两条接入路径与固定版本

| 输入 | 固定版本 | 本轮用途 |
|---|---|---|
| 官方 OpenViking main | `b8e88959f3ab437b4d08514eceaa7221cca470dc` | 实编 Rust binding/CLI、C++ 引擎和 Python wheel；当前 dynamic C ABI、真实 HTTP 服务 |
| tuofang/OpenViking ragfs-add-cache | `ebd3e08d30dbfc41a3b4dc804ddcffa6df1ca292` | [PR2520](https://github.com/volcengine/OpenViking/pull/2520) 后续参考分支，内置 Yuanrong feature 与原始 native 集成测试 |
| 最新 DataSystem main | `5693607ffadabd4a450e3bceca93ee7373d8defd`，VERSION `0.10.1` | 当前 SDK、Coordinator、Worker 与最新 Trace pipeline |
| 历史公共 DataSystem SDK | `2ff37e2f7c5fb45f3feea7c3fb969b8f84b920d6`，`v0.9.2.rc44` | 链接未修改的参考分支；本夜复用既有源码构建产物，另记二进制哈希 |
| Rust / OV Python / DS Python | `1.91.1` / `3.12.12` / `3.11.15` | Cargo、OV wheel/runtime、DS Python wheel 工具链 |

当前 SDK 已删除历史 `datasystem/datasystem.h` / `DsClient` 聚合入口；新适配器使用 `KVClient`。参考分支成功不代表原样兼容最新 SDK。自建 `.so` 是基于公开参考思路的新实验适配，不是原私仓 `.so` 的二进制复刻。它只支持单宿主机、单 owner namespace，用真实 DS KV 的单条状态记录提交实现当前三个 CacheFS 脚本；整状态序列化与本地锁是明确的性能/扩展边界。不要据此声称分布式 HA、跨主机 fencing、DFS 或生产级替代 Redis。

## 2. 主机与源码准备

实际验证机为用户指定的 tiantiyun-80c128g，实验目录为 `/home/worktrees/ov-yuanrong-20261106`。构建资源采用 CPU 配额，不是独占绑定 CPU。首次准备检查 CPU/内存、磁盘与 `/dev/shm`、已有进程和占用端口；只停止本任务身份回执中的 unit，不运行全局 `pkill`，不清理其他实验。

```bash
export LAB_ROOT=/home/worktrees/ov-yuanrong-20261106
export SCRIPT_ROOT=/path/to/agent-workbench/scripts/experiments/openviking-yuanrong
export OV_SHA=b8e88959f3ab437b4d08514eceaa7221cca470dc
export DS_SHA=5693607ffadabd4a450e3bceca93ee7373d8defd
python3 "$SCRIPT_ROOT/fetch_sources.py" --root "$LAB_ROOT" --versions "$SCRIPT_ROOT/versions.json"
```

部分驱动会在任务根查找其子脚本；先从已校验的源码包显式安装这一套公开脚本，避免依赖原实验机残留路径。以下目标必须是本次新任务目录；已有目标先核对身份，不覆盖旧实验源码。

```bash
install -d "$LAB_ROOT/http-tools" "$LAB_ROOT/reference-tools" \
  "$LAB_ROOT/tools/workload" "$LAB_ROOT/tools/trace"
cp "$SCRIPT_ROOT/lifecycle.py" "$LAB_ROOT/lifecycle.py"
cp "$SCRIPT_ROOT/http-tools/"*.py "$LAB_ROOT/http-tools/"
cp "$SCRIPT_ROOT/reference-tools/"*.py "$LAB_ROOT/reference-tools/"
cp "$SCRIPT_ROOT/reference-tools/reference-source-sha256.json" "$LAB_ROOT/reference-tools/"
cp -R "$SCRIPT_ROOT/reference-tools/locks" "$LAB_ROOT/reference-tools/locks"
cp "$SCRIPT_ROOT/workload-tools/"*.py "$LAB_ROOT/tools/workload/"
cp "$SCRIPT_ROOT/trace-tools/"*.py "$LAB_ROOT/tools/trace/"
```

`fetch_sources.py` 只创建不存在的目录，获取固定提交并核对 SHA/tracked clean；已有目录版本不符会拒绝，不自动 reset。实际夜间 OV 使用固定 Git archive 输入，DataSystem 保留 `.git`，源归档哈希及参考 Provider/sys 的 16 个文件哈希另有记录；不要把没有 `.git` 的归档目录说成 Git-clean checkout。手动方式使用上述 Git checkout 后，相同源码门禁仍然成立。

使用真实 CPython 可执行路径创建 venv，并用 `--copies`。本轮曾发现包装符号链接导致 venv 的解释器 home/stdlib 错配，该失败保留，未用其构建结果。

```bash
PYTHON=/home/cache/kvc-fair-20261020/python/cpython-3.12.12-linux-x86_64-gnu/bin/python3.12
"$PYTHON" -m venv --copies "$LAB_ROOT/venv"
export RUSTUP_HOME="$LAB_ROOT/tools/rustup"
export CARGO_HOME="$LAB_ROOT/tools/cargo"
export PATH="$CARGO_HOME/bin:$LAB_ROOT/venv/bin:$PATH"
# 从 Rust 官方下载 rustup-init 到本任务 tools/，校验来源后安装，不改全局工具链：
RUSTUP_HOME="$RUSTUP_HOME" CARGO_HOME="$CARGO_HOME" \
  "$LAB_ROOT/tools/rustup-init" -y --no-modify-path --profile minimal --default-toolchain 1.91.1
python3 "$SCRIPT_ROOT/lab.py" --root "$LAB_ROOT" --stage python-tools
```

源码声明的依赖不随意更新。参考分支 Cargo 会解析 Mooncake optional Git 依赖；网络镜像只改变下载来源，不改变 revision。实际定点镜像为 Mooncake `1352bbec43081e461356aaecf6c70cddd826b455`、pybind11 `58c382a8e3d7081364d2f5c62e7f429f0412743b`、yalantinglibs `6a0e067d9a43492cf8e4e280b531924fbd724dbd`，仓库分别来自 GitHub `kvcache-ai/Mooncake`、`pybind/pybind11`、`alibaba/yalantinglibs`。如上游直连可用无需 mirror；使用本地 bare mirror 时先 fetch 对应 revision，并在任务独立 `tools/gitconfig` 中设置 `[url "file://<mirror>"]` 下的 `insteadOf = <原上游URL>`，不要改全局 Git 配置或产品 Cargo.toml。子模块也保留上游指定提交，不能换为任意最新版本。

## 3. 最新 SDK、OV wheel 与旧参考分支构建

### 最新 DataSystem

```bash
export TASK_ROOT="$LAB_ROOT"
export DS_SOURCE="$LAB_ROOT/datasystem"
export DS_SHA=5693607ffadabd4a450e3bceca93ee7373d8defd
export DS_SHARED_CACHE=/home/cache/kvc-fair-20261020/datasystem-thirdparty
export PYTHON_ROOT=/home/cache/kvc-fair-20261020/python/cpython-3.11.15-linux-x86_64-gnu
export BUILD_JOBS=12
systemd-run --unit=ovyr-manual-ds-build --service-type=exec \
  --property=CPUQuota=1600% --property=MemoryMax=40G --property=TasksMax=4096 \
  /usr/bin/bash "$SCRIPT_ROOT/build-datasystem.sh"
```

需 root 的步骤是任务私有 mount namespace：共享依赖缓存只作为 overlay lower；新写入进入本任务 upper，并仅在该 namespace 内将 merged bind 到旧缓存路径。这样既保留路径相关缓存键，也不修改其他实验的缓存。实际 lower 全部命中，upper 为零；观察到的 mountinfo/cgroup 参数在构建回执中。

脚本先确认固定源码且 tracked clean，再调用官方 `build.sh`。GCC15 原样构建在 19% 失败：`status.h` 使用 `uint32_t` 却未包含 `<cstdint>`。失败证据保留在 `attempt-001-stock-gcc15`。最终构建通过显式 CMake flags `CXX -include cstdint -include algorithm`、`C -std=gnu17` 兼容；不修改冻住的产品源码。只有 `<cstdint>` 缺失在本轮原始失败中直接观察到，`algorithm` 来自既有宿主机编译器包装器配置。正式命令为 Release、`-i on -X off -M off -A off -s off`、Python 开启、12 jobs，Trace 功能在运行时启用。

官方 `build.sh` 的末尾用 `tar --remove-files` 打包服务目录；驱动完成后再解压该新包供运行使用。不能在 tar 完成前记录一次路径存在，就假定最终服务文件仍在。

```bash
python3 "$SCRIPT_ROOT/verify-datasystem-build.py" "$LAB_ROOT"
export DS_SDK="$LAB_ROOT/datasystem/output/cpp"
export LD_LIBRARY_PATH="$DS_SDK/lib:$LAB_ROOT/datasystem/output/datasystem/service/lib:/opt/rh/gcc-toolset-15/root/usr/lib64"
```

本轮 SDK 官方总计 450s，`Build source` 418s，包含兼容配置的 `/usr/bin/time` wall 为 460.79s；三者计时范围不同。安装 SDK/Worker/Coordinator 的哈希与 `ldd` 均检查；未运行产品全量 UT/ST。最终 C++ SDK 位于 `output/cpp/{include,lib}`；服务位于 `output/datasystem/service/`，版本 0.10.1。

### 当前 OV

```bash
python3 "$SCRIPT_ROOT/lab.py" --root "$LAB_ROOT" --stage build-main --jobs 8
```

`lab.py` 固定各阶段环境、cwd、argv、UTC、jobs、日志、退出码、耗时和日志 SHA；main/reference 使用不同 Cargo target 目录。当前 main 走官方 `setup.py bdist_wheel`，实编 Rust CLI、RAGFS binding 和 C++ 引擎。仅设 `OV_SKIP_STUDIO_BUILD=1` 跳过 Studio 前端，不声称网页控制台已构建。构建入口限制 `os.cpu_count` 为 jobs，避免官方 CMake 按宿主机 80 核超配；不改业务源文件。实验包版本固定为 `0.0.0+gb8e8895.lab`，不冒充正式发布版。

当前 main 成功阶段耗时 709.086s；wheel 为 `openviking-0.0.0+gb8e8895.lab-cp310-abi3-linux_x86_64.whl`，SHA256 `793b2bb776d3017a830bf93f533cc1602197334cc7bdf970519c855ce477cd34`。实际 HTTP venv 中的 850 个 OV/CLI Python/native 文件已逐一与 wheel 成员字节核对。

### 未改动的旧参考 Provider

本夜使用既有 rc44 公共 SDK：`/home/worktrees/kvc-batch-modular-20261021-004/datasystem/output/cpp`。它的源码 SHA、实际库哈希单独记录，不能换成最新 SDK 仍称原始验证。新主机需先根据 rc44 源码重建/准备该公共 SDK；这一步未在本夜重复，不能套用最新 SDK 的 450s 作为它的构建时间。

历史 SDK 的完整 acquire 路径也是公开源码，而不是必须获得私仓二进制：在独立 `history/datasystem` 目录固定 checkout，保留其自己的版本、依赖、构建日志和二进制哈希。以下是新机器的源码准备与构建入口，**本轮没有重新执行历史 SDK 全量构建**；它与已验证的最新 SDK 构建证据分开。

```bash
export HIST_ROOT="$LAB_ROOT/history"
mkdir -p "$HIST_ROOT"
git clone --no-checkout https://gitcode.com/openeuler/yuanrong-datasystem.git "$HIST_ROOT/datasystem"
git -C "$HIST_ROOT/datasystem" checkout --detach 2ff37e2f7c5fb45f3feea7c3fb969b8f84b920d6
git -C "$HIST_ROOT/datasystem" rev-parse HEAD
# 先阅读该提交 README/docs 的构建依赖说明，并检查该版本实际支持的 build.sh 参数：
bash "$HIST_ROOT/datasystem/build.sh" -h
# 在独立受限 systemd unit 内，以该提交支持的参数从其源码目录执行：
cd "$HIST_ROOT/datasystem"
bash build.sh -b cmake -r -i on -X off -M off -A off -s off \
  -P "$PYTHON_ROOT" -t off -j6
```

若 pinned 历史 `build.sh -h` 与上述参数有差异，按该提交帮助与 README 调整并记录，不套用最新版本参数作为已验证事实。第三方网络依赖可准备独立缓存，或先审查本包最新 `build-datasystem.sh` 的只读 lower/private overlay 思路，再为历史树单独配置；不能改共享缓存或把新 SDK 文件混入旧 include/lib。GCC15 兼容 flags、历史依赖支持的工具链需要按实际失败审查。最新 `verify-datasystem-build.py` 针对 `0.10.1` 和当前路径/哈希，不能原样验证 rc44。历史 build 成功后按其 `VERSION` 确认打包位置，必要时解压官方产物；记录 SDK/Worker/Coordinator SHA、`ldd`、版本和源码 clean，至少确认 `cpp/include/datasystem/datasystem.h` 存在。将实际新建的 `output/cpp` 赋给 `HIST_SDK`；本轮复用路径仍是上文单独记载的输入。

参考 native binding 是独立 Cargo workspace，初始无自身 lock。直接无锁解析曾选中需要 Rust1.94.1 的新 AWS 依赖，失败保留。成功时以公开分支根 lock 作 seed，Cargo 补全 native workspace；有效结果现已打包，手动复现**直接安装三份已验证的有效 lock**，避免未来重新解析依赖。根 lock SHA `fa09c0aae77e98a3fbbd92bf328b2ee21c467577dd3cbce12bd35f5d5520dd28`；binding lock `1f12cbb19d25c96547fcd5fb53d3ec362b52cb49935326f53b30f35c06c4fd49`；provider lock `f0ebeee128ea2377303e2493938d38cacd2c58a9b596258d3245b5310d124465`。

```bash
REF="$LAB_ROOT/openviking-reference"
HIST_SDK="$HIST_ROOT/datasystem/output/cpp" # 或核验后的本轮既有 rc44 SDK
cd "$SCRIPT_ROOT/reference-tools/locks"
sha256sum -c SHA256SUMS
# 如目标已有解析结果先存证并选择新的复现目录；不要覆盖旧实验。
cp root-workspace.Cargo.lock "$REF/Cargo.lock"
cp binding.Cargo.lock "$REF/crates/ragfs-python-native/Cargo.lock"
cp provider.Cargo.lock "$REF/crates/ragfs-cache-yuanrong/Cargo.lock"
export CARGO_NET_GIT_FETCH_WITH_CLI=true
export GIT_CONFIG_GLOBAL="$LAB_ROOT/tools/gitconfig" # 仅使用本任务确已配置的 mirror 文件
export CARGO_RESOLVER_INCOMPATIBLE_RUST_VERSIONS=fallback
python3 "$SCRIPT_ROOT/lab.py" --root "$LAB_ROOT" --stage build-reference \
  --sdk-root "$HIST_SDK" --jobs 6
```

`lab.py` 的编译输入已有上述有效 lock；最终复现驱动增加 `cargo build --locked`，并核对前后 SHA，拒绝静默重新解析。实际成功的 r4 构建当时未加 `--locked`，其生成的有效 closure 后续已通过 `cargo metadata --offline --locked` 检查且 lock 不变；新 guard 未重新计入本轮141.546s。没有依赖下载缓存时允许按该 lock 首次获取，但不把 `--offline` 失败说成产品编译失败。原 Provider/sys 的 16 个文件保持固定源哈希。成功阶段 141.546s 在既有 Cargo/cache 基础上完成，是增量阶段耗时，不是全新网络/全量依赖成本。原始 seed/resolve 的取证逻辑仍在 `run_native_tests.py`，它要求目标 crate 无既有 lock；安装打包的有效 lock 后用 `reference-tools/README.md` 的直接 `cargo metadata/test --offline --locked` 命令，不能混用为一次无覆盖的首轮操作。

## 4. 当前动态库与真实服务生命周期

```bash
export CC=/opt/rh/gcc-toolset-15/root/usr/bin/gcc
export CXX=/opt/rh/gcc-toolset-15/root/usr/bin/g++
bash "$SCRIPT_ROOT/build-plugin.sh" "$SCRIPT_ROOT/plugin" \
  "$LAB_ROOT/openviking-main" "$DS_SDK" "$LAB_ROOT/plugin-build"
python3 "$SCRIPT_ROOT/lifecycle.py" start --task-root "$LAB_ROOT" --run-id contract-manual-001 \
  --coordinator-port 32711 --worker-port 32731
```

构建器检查当前 ABI 头文件、SDK include/lib、`ldd` 依赖与三方源码哈希；随后 ABI harness 通过 `dlsym` 实际检查导出符号并调用接口。当前 `.so` 通过 `openviking_cache_provider_v1` 导出 API 表。`lifecycle.py` 拒绝已有运行目录和占用端口，启动独立 Coordinator 与一个 Worker，分别限制 4 CPU/4GiB 与 8 CPU/16GiB。仅 loopback；无需 ETCD，明确空 `etcd_address` 与静态单节点 Coordinator。每次保存二进制 SHA、argv、有效 flags、systemd InvocationID/PID/start-ticks 与状态。Worker 使用 1024MiB SHM，URMA/RDMA 关闭。

perf01 曾在完成一个 baseline 后因普通 bind 把 TIME_WAIT 误判为端口忙而中断；保留该失败，不计入正式重复。最终 wrapper 的预检设置 `SO_REUSEADDR`，仍拒绝实际监听者；socket/lifecycle 五项检查通过，且 perf02 每 Run 使用不同端口。源码包应使用最终修正 helper（`lifecycle-fix/lifecycle.py` 的发布副本），不是最初旧版。

当前源码已删除旧 `rpc_thread_num`、`oc_thread_num`、`ready_check_path`；不能直接套旧脚本。Coordinator 等待 active+TCP；Worker 等待 active+TCP+产品 `health_check_path` 文件。本轮 `contract-main-001` 在旧 flag 上失败并保留，修正后新目录 `contract-main-002` 成功，绝不是覆写原失败。

```bash
# 用新的唯一 namespace 生成本地 params JSON。它只含 loopback、超时、路径和实验开关，不含凭据。
python3 - "$LAB_ROOT" <<'PYCONF'
import json,sys
from pathlib import Path
r=Path(sys.argv[1]);p=r/'contract-manual.params.json'
p.write_text(json.dumps({'host':'127.0.0.1','port':32731,'namespace':'ovyr_contract_manual_001','single_host_exclusive':True,'connect_timeout_ms':10000,'request_timeout_ms':5000,'trace_threshold_us':1,'client_log_dir':str(r/'runs/contract-manual-001/client'),'audit_path':str(r/'runs/contract-manual-001/provider-audit.jsonl')},indent=2))
PYCONF
"$LAB_ROOT/plugin-build/provider_contract_test" \
  "$LAB_ROOT/plugin-build/libopenviking_yuanrong_cache.so" "$LAB_ROOT/contract-manual.params.json"
```

实际已完成 80 项 ABI/语义断言，退出零、Host allocation 剩余零。它使用真实 Worker，不是官方仓库 C 测试 fixture。原始测试分配失败、空值、TTL/条件、三个脚本、并发 owner 拒绝等范围见 `plugin/contract_test.cpp`。不要把接口测试扩大为完整多主机原子性或故障恢复结论。

旧参考 native suite 必须开启 `yuanrong-native` 和 `OPENVIKING_RUN_YUANRONG_INTEGRATION=true`，并指向独立历史 Worker（本轮 32733）。`reference-tools/run_native_tests.py` 先核对 16 个原始源文件，seed 专属 crate lock，offline/locked/release 执行并检查必需两个 Worker 集成用例真实出现、没有 skip 字样。已观测 13 个测试通过，其中只有两个是实际 Worker integration，其余含 unit/Fake；不能称全部 13 个都是实机测试。完整 wrapper 82.586s。

## 5. 真实 HTTP 与 parse/embed/index/find

按 `http-tools/README.md` 操作；依赖安装使用独立真实 CPython3.12 `--copies` venv，不复用构建环境作为隐式运行依赖。精确依赖版本在 `runtime-requirements.txt`；其中已删除机器特定的 `openviking @ file:///...` 记录。先校验上述 wheel SHA，再显式安装构建 wheel，最后安装该依赖锁，运行 `pip check`。完整原 freeze 私有证据保留，不把绝对 file URL 当作跨机安装命令。

```bash
"$PYTHON" -m venv --copies "$LAB_ROOT/ov-runtime-venv"
"$LAB_ROOT/ov-runtime-venv/bin/python" -m pip install "$LAB_ROOT"/openviking-main/dist/*.whl
"$LAB_ROOT/ov-runtime-venv/bin/python" -m pip install -r "$SCRIPT_ROOT/manual-tools/runtime-requirements.txt"
"$LAB_ROOT/ov-runtime-venv/bin/python" -m pip check
python3 "$SCRIPT_ROOT/http-tools/start_http.py" start --task-root "$LAB_ROOT" --run-id http-manual-001
RUN_ROOT="$LAB_ROOT/http-e2e/http-manual-001"
"$LAB_ROOT/ov-runtime-venv/bin/python" "$SCRIPT_ROOT/http-tools/bootstrap_account.py" \
  --base-url http://127.0.0.1:32841 --account ovyr_http_lab \
  --root-key-file "$RUN_ROOT/credentials/root.key" --output "$RUN_ROOT/credentials"
"$LAB_ROOT/ov-runtime-venv/bin/python" "$SCRIPT_ROOT/http-tools/run_filesystem.py" \
  --run-root "$RUN_ROOT" --output "$RUN_ROOT/filesystem-routes-002"
"$LAB_ROOT/ov-runtime-venv/bin/python" "$SCRIPT_ROOT/http-tools/semantic_e2e.py" \
  --base-url http://127.0.0.1:32841 --key-file "$RUN_ROOT/credentials/user.key" \
  --output "$RUN_ROOT/semantic-ingest-001"
python3 "$SCRIPT_ROOT/http-tools/start_http.py" stop --task-root "$LAB_ROOT" --run-id http-manual-001
```

服务与 models-only fixture 分别在 32841/32842；前者 8 CPU/8GiB，后者 2 CPU/1GiB。配置继续使用真实本地内容后端、Yuanrong CacheFS、SQLite QueueFS 和 filesystem PathLock。根管理 key 不能访问租户数据 API；必须通过实际 admin API 创建租户/admin key。本轮第一轮 ROOT 访问得到 403，保留后使用租户 key 跑通，不改鉴权实现。

实际 HTTP 结果：19 个文件路由请求通过；另 3 步完成 multipart Markdown 上传、真实解析与 semantic_and_vectors/索引、find/read_content。Semantic processed1、Embedding processed3，错误均零，context_count3；find 返回新导入目标内两项资源。真实 Provider audit10403 回调均 status0；模型 fixture66 次 embedding、10 次 chat，包括资源原因/session 副作用。这些数字是链路观察，不是性能比较。

唯一替代项是外部模型 API：确定性向量/文本回答仅供接口对接，token usage 为 fixture 声明占位值，不用于模型质量、RAG质量或生产 token 成本。存储、解析、索引、服务路由没有替身。原执行服务器用实验 key；后续复现脚本已改为每轮 `secrets.token_urlsafe`、key/config600。原执行的 OV bootstrap 在 SIGTERM 清理后返回143，systemd原标为failed/143，但 Provider ACTIVE marker 清零；新 launcher 明确接受143。上述脚本安全改进未在正式性能实验同时重跑，不能声称字节完全相同的 launcher 版本已二次实测。

## 6. 严格正确性与性能矩阵

先确认构建、HTTP与其他实验已停止；保存实时进程与资源清单。仅一个状态/锁文件不能证明任务还活着或已停止，必须检查相应 systemd unit、PID/start-ticks 或进程句柄。正式矩阵每个 mode/concurrency/repeat 用独立 Run、Worker 状态和 namespace；不要复用启动验证的数据充当冷缓存。

```bash
python3 "$SCRIPT_ROOT/workload-tools/run_matrix.py" --task-root "$LAB_ROOT" \
  --matrix-id perfmanual --source-head "$OV_SHA" --runtime-revision "$DS_SHA" \
  --iterations 100 --repeats 3 --coordinator-port 32911 --worker-port 32931
```

若工作台尚未复制完整 `workload-tools`，先确认固定源码工具集合与 `--help`，不能用不完整包启动。矩阵脚本默认起点仍为 Coordinator/Worker32712/32732；本轮正式 perf02 显式改为32911/32931，六个独立 Run 顺序使用32911..32916与32931..32936，不停止 shared smoke cluster。配额 Coordinator4CPU/4GiB、Worker8CPU/16GiB、Client8CPU/16GiB、monitor1CPU/1GiB；并发1/4/16是同一绑定内线程数。实际监测 pidstat/iostat/dstat 与 cgroup cpu.stat/memory/io，缺工具或失败保留为空/失败，不补造零值。

`workload.py` 使用真实 on-disk corpus 和独立 cache-off binding 作为 oracle。稳定比较保留字节、名称、查询成员关系；只明确归一化 mtime、目录分配 size、extra 等不稳定元数据。必须零运行错误、零严格 mismatch、四类 mutation 检查和动态缓存 acceptance 全部通过，才能记为整体通过。schema/参数错误、路径差异、陈旧结果不能靠重试、丢失败样本、缩减校验范围或改口径变绿；新增规范化需要源码理由并保留旧结果。

冷阶段是 namespace first-touch，不是五个独立冷查询：oracle 已读盘、OS page cache 未清空。warm 前有显式 warmup。goodput 的分母是实际 cohort wall time，包含调用外 harness/校验开销；P99 是成功调用 nearest-rank，样本不足100有警告。失败与严格 mismatch 必须单独计数，不能只展示成功分位数。Provider callback 数、SDK请求数、key数、应用请求数不同；热点 query hit 也可能不再调用 SDK。应用 `duration_ns` 测量完整 binding 调用，含参数/返回转换及 GIL 重新获取，不等于纯 Rust/SDK 执行；`end_monotonic_ns` 还包含后续结果校验，重建请求区间必须用 `start + duration`。详细 Trace+audit 有成本，本实验不是无观测开销的生产上限。

正式 perf02 六个独立 Run 已完成，每 Run10510个稳定/冷/预热应用调用零运行错误、零稳定查询 mismatch；三个dynamic Run 均保留两项严格写后查询失效失败。独立三重复分析在 `analysis-tools`，最终 Trace 验收仍以 pipeline 的最新实际回执为准；本手册不手填页面中的性能图表数值。独立负结果应记为 `executed_with_findings`，不是整批绿灯。查阅页面/机器可读 artifacts 的 status 与分母后再引用结论。

## 7. 最新主干 PR2485 pipeline 与对应 issue

详细命令见 `trace-tools/trace-guide.md`。使用主干内 `scripts/ds_trace_analysis.py`，不是根产品 SDK 的 setup.py，也不是可变 PR 来源分支 head。[PR2485](https://gitcode.com/openeuler/yuanrong-datasystem/merge_requests/2485) 已合入；对应 [1176读写独立归因](https://gitcode.com/openeuler/yuanrong-datasystem/issues/1176) 与 [1284模块化流水线](https://gitcode.com/openeuler/yuanrong-datasystem/issues/1284)。Analyzer 与 runtime revision 分别记录，即便本轮相同也不能互相推断。

Client 在初始化前启用监测/VLOG1/Trace；Worker 启用 slow process/RPC门限1us、request/access/diagnostic采样1，保留完整日志。Client慢日志默认2000/5000us，0代表关闭；自建插件通过实际 `KVClient::UpdateConfig` 将门限降至1us并记录，不能只靠环境变量宣称已降门限。控制面/批量操作与GET/SET分别解释。

停止各 Run 的写入后，再对完整 Client/Worker 日志、应用结果、运行配置、监控做快照。Worker包含其他运行的日志时按实际来源/Run构建输入，不能把HTTP、smoke与正式性能流量混成同一Run。同一Run的all-core/time只是观察切片，不拆成新实验，不把单Trace文件当Run。

```bash
python3 "$SCRIPT_ROOT/trace-tools/run_trace_pipeline.py" \
  --analyzer-source "$LAB_ROOT/datasystem" --source-head "$DS_SHA" \
  --source-base e01cbd102eed17ea5488dca21f3234d2e29884b7 \
  --run off-repeat01=<complete-off-run-logs> --run dynamic-repeat01=<complete-dynamic-run-logs> \
  --work-dir <new-artifact-root>/trace-analysis --jobs 1 --preflight-only
# 核对预检，再以相同参数移除 --preflight-only，加 --resume。
```

本轮已观察到官方原样 pipeline 的集成缺口：六个 Run 的 triage/evidence/read/write/numa/issues 模型门禁均 valid，但 suite 对原始日志归档只按 archive 文件名寻找固定慢 GET 桶，得到 `run perf02-dynamic-r01 has 17923 unmatched Trace IDs`，最终 pipeline 未通过。原失败耗时719.483s（其中suite153.455s），36个Run阶段门禁通过但pipeline未通过；失败和模型完整保留，不能把后续修补结果重命名为“原主干全部通过”。父流程另在 `analysis-patched/datasystem` 建立基于同一5693607的分析器隔离副本修复 suite；不变更 SDK/Worker/业务源码或本轮输入。实际修补流水线驱动为 `trace-tools/run_patched_trace.py`（记录批次固定读取 `artifacts/perf02-trace-inputs/collection.receipt.json`）；完整原始输入必须先由 `collect_matrix_trace.py` 生成并校验，新的逻辑Run也可通过通用wrapper显式传入六个 `--run`。修复 diff 与测试在 `trace-tools/patches/`，SHA `4bbb81194fba10b36a00007e710f8fe6e1efbb88e2b8873478a195e97595a75c`；应用与校验命令见其 README。已通过88项选择性回归，独立复核的新模块16项通过；六Run真实修补流水线已独立执行并封存，耗时911.569804s，36个Run阶段门禁与suite均valid；浏览器/离线/公开发布由主流程另记实际验收。

如需在修复渲染前读取已验证模型，使用明确的部分交付模式：

```bash
python3 "$SCRIPT_ROOT/analysis-tools/extract_trace_summary.py" \
  --pipeline-root /var/tmp/ovyr-trace-perf02/report --allow-validated-stages \
  --output <new-artifact-root>/sdk-observed-phases.json
```

修补后的严格 SDK 提取走正常 valid-publication 门禁，不加 `--allow-validated-stages`。实际封存根为 `/var/tmp/ovyr-trace-perf02-patched/report`；结果单独标注分析器 base SHA 与 patch SHA。最终 V3 仅给严格结果附加原失败历史，要求两批153行归一化数值全部相同，不重写旧失败。

```bash
TRACE_EVIDENCE="$LAB_ROOT/artifacts/trace-manual" # 使用新目录；已有结果不会覆盖
mkdir -p "$TRACE_EVIDENCE"
python3 "$SCRIPT_ROOT/analysis-tools/extract_trace_summary.py" \
  --pipeline-root /var/tmp/ovyr-trace-perf02/report --allow-validated-stages \
  --output "$TRACE_EVIDENCE/sdk-observed-phases-v2.json"
python3 "$SCRIPT_ROOT/analysis-tools/extract_trace_summary.py" \
  --pipeline-root /var/tmp/ovyr-trace-perf02-patched/report \
  --output "$TRACE_EVIDENCE/sdk-observed-phases-patched-sealed.json"
python3 "$SCRIPT_ROOT/analysis-tools/extract_size_classes.py" \
  --pipeline-root /var/tmp/ovyr-trace-perf02-patched/report \
  --output "$TRACE_EVIDENCE/sdk-get-size-classes.json"
python3 "$SCRIPT_ROOT/analysis-tools/link_sdk_history.py" \
  --original-summary "$TRACE_EVIDENCE/sdk-observed-phases-v2.json" \
  --sealed-summary "$TRACE_EVIDENCE/sdk-observed-phases-patched-sealed.json" \
  --size-classes "$TRACE_EVIDENCE/sdk-get-size-classes.json" \
  --output "$TRACE_EVIDENCE/sdk-observed-phases-v3.json"
```

独立逐字段比较六Run×六模型：14,447,040个数值叶节点全部相同，Trace ID集合与结构全部相同；只存在具名的来源路径、生成run_dir和依赖哈希差异。六对归档的解压tar SHA与所有member字节相同，压缩字节数也相同，仅gzip时间戳变更。未整块忽略metadata；比较脚本保留全部差异类别、计数和例子，原始/修补结果仍独立。

SDK GET 是混合观测群：每个dynamic Run17923条，包括64B与398272B等实际size classes；不把该总体P50直接当某个大对象/应用请求时延。当前实验暖查询hget与生命周期调用账本另列，未按时间相近就强行关联。

该模式逐一检查六种模型 validation 与 checkpoint SHA，输出 `pipeline_valid:false`、`suite_status:failed_raw_archive_filename_contract`、`source:validated_run_stage_models_not_sealed_publication`，不修改原门禁。它区分每 Trace access 最大值、每 Trace累计 latencySummary、独立 RPC event 的分母；丢 tick/phase 数与绝对 RPC deadline 不计为时延，派生 residual 标明来源，未观测不填零。

封装只调用上游 pipeline，生成输入哈希、manifest、stdout/stderr与逐次receipt，不另写替代parser。归档变化会拒绝resume，不删除输出重新伪装首次运行。pipeline各阶段validation、实际suite/publication、证据缺失reason及真实浏览器交互均需核对。未采集、无Worker或coverage_unknown保留null/未观测，不填零。跨主机单调时钟不直接相减，`network_residual_us`不是纯RTT。最终离线包用官方`package`命令并在干净解压目录验证相对资源、下载与交互；CRC/hash不能代替浏览器。

### 7.1 完整公开 Trace、展示修正与浏览器验收

公开导出仅移除原始归档下载元数据，保留所有Run、所有数值/Trace及四类完整视图；原始归档仍保留实验机。导出器逐一验证模型数值一致和官方delivery门禁，不抽样替代完整数据。随后独立展示generation仅为overview长版本号增加换行，修复390px溢出；原001保留，模型及其他资产字节不变。首次25页验收另发现read模板在空源下合成零值/空样本、URMA空分支未初始化；002与失败回执保留，003只修六个read HTML的这四处分支。空图使用当前图的scope措辞，五档零值表示Trace计数而非0ms观测；所有内嵌ALL_ROWS/READ_SCOPES与registry代码/契约逐字节不变。003严格验收后另发现write模板把全部低于档位的SET画成占位档位、把空Worker身份合成节点分组；004仅改六个write HTML展示，保留有计时但身份缺失的日志（例如dynamic-r01的643条）。NUMA/triage实际视图不需要展示修补；triage的分块异步筛选以条件等待真实完成验收，不用固定100ms误判。

```bash
PUBLIC_ROOT="$LAB_ROOT/artifacts/public-trace-manual" # 所有目标路径均须不存在
python3 "$SCRIPT_ROOT/trace-tools/export_public_trace.py" \
  --analyzer-source "$LAB_ROOT/analysis-patched/datasystem" \
  --report-root /var/tmp/ovyr-trace-perf02-patched/report \
  --staging "${PUBLIC_ROOT}-staging" --output "${PUBLIC_ROOT}-001" \
  --archive "${PUBLIC_ROOT}-001.tar.gz" --expected-runs 6
python3 "$SCRIPT_ROOT/trace-tools/finalize_public_trace.py" \
  --source "${PUBLIC_ROOT}-001" --source-archive "${PUBLIC_ROOT}-001.tar.gz" \
  --output "${PUBLIC_ROOT}-002" --archive "${PUBLIC_ROOT}-002.tar.gz" \
  --receipt "${PUBLIC_ROOT}-002.receipt.json"
# 003：只修公开read模板空态/档位计数，原分析数值、registry engine/contract逐字节不变。
python3 "$SCRIPT_ROOT/trace-tools/fix_public_empty_read.py" \
  --source "${PUBLIC_ROOT}-002" --source-archive "${PUBLIC_ROOT}-002.tar.gz" \
  --output "${PUBLIC_ROOT}-003" --archive "${PUBLIC_ROOT}-003.tar.gz" \
  --receipt "${PUBLIC_ROOT}-003.receipt.json"
# 004：只修write模板档位范围与未观测Worker身份，MODEL/registry逐字节不变。
python3 "$SCRIPT_ROOT/trace-tools/fix_public_write_scope.py" \
  --source "${PUBLIC_ROOT}-003" --source-archive "${PUBLIC_ROOT}-003.tar.gz" \
  --output "${PUBLIC_ROOT}-004" --archive "${PUBLIC_ROOT}-004.tar.gz" \
  --receipt "${PUBLIC_ROOT}-004.receipt.json"
# 在有Node/Chromium的验收主机：将完整004包复制到新目录并解压，保留相对资源。
# QA工具默认使用本轮WSL安装位置；其他机器显式设置以下两个路径。
export OVYR_PLAYWRIGHT_MODULE=/absolute/path/to/node_modules/playwright-core
export OVYR_CHROME_EXECUTABLE=/absolute/path/to/chrome
node "$SCRIPT_ROOT/trace-tools/validate_trace_public.cjs" \
  --root /absolute/path/to/clean-extracted-004 --output /new/path/trace-browser-qa.json
# 线上部署后以相同完整包为映射来源，额外指定 --base-url https://yche.me/perf/openviking-yuanrong-e2e-20261106/trace-report/
```

25页（overview+六Run×read/write/NUMA/triage）均需在1440/900/390宽度验证：完整组件registry/layout、空结果语义、筛选/reset、Trace点击和实际下载。完整Trace包体积较大，应预先检查磁盘/内存，按原输入全量分析并保留失败回执。网页生成器 `report-tools/generate_report.py --help` 支持 `--trace-bundle`（完整Trace离线包）与 `--bundle`（源码包）独立下载；报告自身可用 `REPORT_URL=... QA_OUTPUT=... node report-tools/validate_report.cjs` 验收八图/六章、图例/caption和PNG，沿用上述浏览器环境变量。发布/索引CAS/无损快照/公开验证/定向commit命令见 `publish-tools/README.md`；只对源码/已处理报告输出操作，不打包live凭据或原始日志。

公开首页/关联验收可用 `node "$SCRIPT_ROOT/publish-tools/validate_public_homepage.cjs" --base-url https://yche.me --output /new/path/homepage-public-qa.json`；它验证1440/390搜索、唯一索引和两旧页实际点击。

## 8. 回滚、打包与证据边界

只用本轮 lifecycle 的 stop，核对unit owner/InvocationID再停；不全局停止Worker、不删其他workspace或共享缓存。异常写入结果/崩溃marker不自动抢owner，换新namespace并保留旧证据。后端内容是事实源；缓存状态可丢弃不代表正式文件可以丢弃。

```bash
python3 "$SCRIPT_ROOT/lifecycle.py" stop --task-root "$LAB_ROOT" --run-id contract-manual-001
python3 "$SCRIPT_ROOT/manual-tools/build_source_bundle.py" \
  --source-root "$SCRIPT_ROOT" --output <artifact-root>/openviking-yuanrong-source.tar.gz
```

源码包按允许清单收集脚本、插件源码/许可证（含命名的 OpenViking 来源 LICENSE/notice）、说明、版本、三份有效 Cargo.lock 与 SHA256SUMS、具名的分析器 patch/回归测试/上游 LICENSE/NOTICE，以及生成的公开占位配置。它不复制任何 live HTTP credentials 字节、raw server config、原始HTTP/admin请求响应、日志、bytecode、源仓克隆、SDK/toolchain或构建输出。运行依赖锁中的本机wheel file URL已去掉，安装wheel另给固定SHA命令。模型/数据库等真实凭据只在本地新生成或从私有文件读取，不嵌入包。

`collect_http_evidence.py` 另生成已经过字节secret scan的特定已执行Run证据allowlist；不能把整个HTTP运行目录或credentials目录打包。源码包和脱敏证据包不是原始Trace全量包；原始采集留在实验机供审计。网页发布和既有站点索引更新由 `publish-tools/` 独立步骤完成，本源码打包器不会连接发布服务器。源码包包含该目录的直接源码文件；baseline、preview、fixture、QA截图及未来任意嵌套输出目录均不能靠文件后缀穿透允许清单。发布前取新站点快照，按具体方案核验并保留回滚资料；主流程负责最终同步、建包、页面与公开验收。


计时字段解释：`lock_wait_us` 标为“入口/锁等待”，包含 callback 入口的墙钟/PID/TID 记账与 mutex 等待，不等于纯内核锁阻塞；`decode_us` 标为“状态解码/过期扫描”，包含状态验证与 TTL 扫描。Provider 分解占比仅针对同一完整字段 callback cohort，不是应用端到端时延占比。

浏览器增量验收只允许本机loopback、相同浏览器环境/严格gate、HTML与完整资产集合逐字节相同的已通过页面；复用来源与具体三宽度/交互证明单列审计，未知/变化页仍实际执行。公网 `--base-url` 验收禁用本机结果复用。默认命令不使用复用，从头完成所有页面。

最终公网验收脚本采用唯一卡片的可见标题链接进行普通点击；旧研究页等待共享导航初始化与真实 `.content-area.ov-main` 可见。006原样包保留此前两次定位失败，最终源包收录修订后的同名工具；搜索/唯一性/真实点击/布局等预期保持。

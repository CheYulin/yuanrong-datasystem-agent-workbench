# 当前 KAS 归档与薄接入的最小复建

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

## 随 KAS #300 关联审查

保留 #300 的 24 文件核心范围。在描述中关联固定 SHA 的 18 路径薄补丁、本文复建命令和脱敏收据即可先让社区审查调用关系；薄补丁应作为可公开下载的审阅附件或已发布的配套提交，不能只给私有 /tmp 路径。当前还缺这个公开附件以及将固定 KAS archive 作为包仓 Source 明确预置的发布步骤，尚未宣称完成 RPM 发布。本轮不另开 PR，不把核心复制回 runtime，也不变更现有历史草稿。

当前验证收据：[smoke-03](evidence/kas-owned-smoke-a7e152f.sanitized.json)、[a7 单次 SHM](evidence/kas-owned-shm-pointer-a7e152f.sanitized.json)、[短 Blob.Put A/B](evidence/kas-owned-ab-blob-put.sanitized.json)。SHM 只确认 worker↔SDK 的实际源区间，ReadAt 仍复制；A/B 正确性 864/864，中位数略降但尾部劣化、未达目标。Guest 与正式性能矩阵仍待完成。

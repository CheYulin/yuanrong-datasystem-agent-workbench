#!/usr/bin/env bash
set -Eeuo pipefail
TASK_ROOT=${TASK_ROOT:-/home/worktrees/ov-yuanrong-20261106}
DS_SOURCE=${DS_SOURCE:-$TASK_ROOT/datasystem}
DS_SHA=${DS_SHA:-5693607ffadabd4a450e3bceca93ee7373d8defd}
DS_SHARED_CACHE=${DS_SHARED_CACHE:-/home/cache/kvc-fair-20261020/datasystem-thirdparty}
PYTHON_ROOT=${PYTHON_ROOT:-/home/cache/kvc-fair-20261020/python/cpython-3.11.15-linux-x86_64-gnu}
BUILD_JOBS=${BUILD_JOBS:-12}
CXX=${CXX:-/opt/rh/gcc-toolset-15/root/usr/bin/g++}
CC=${CC:-/opt/rh/gcc-toolset-15/root/usr/bin/gcc}
BUILD_ATTEMPT=${BUILD_ATTEMPT:-attempt-002-gcc15-headers}
EVIDENCE=$TASK_ROOT/evidence/datasystem-build/$BUILD_ATTEMPT
mkdir -p "$EVIDENCE" "$TASK_ROOT/.run"
if [[ ${1:-} != --inside-namespace ]]; then
  exec >> "$TASK_ROOT/.run/datasystem-build.log" 2>&1
fi
[[ "$BUILD_JOBS" -ge 1 && "$BUILD_JOBS" -le 16 ]]
[[ "$(git -C "$DS_SOURCE" rev-parse HEAD)" == "$DS_SHA" ]]
[[ -z "$(git -C "$DS_SOURCE" status --porcelain --untracked-files=no)" ]]
[[ -x "$PYTHON_ROOT/bin/python3.11" && -x "$CXX" && -x "$CC" ]]
if [[ ${1:-} != --inside-namespace ]]; then
  date -u +%FT%TZ > "$EVIDENCE/started-at.txt"
  git -C "$DS_SOURCE" status --porcelain > "$EVIDENCE/source-status-before.txt"
  printf '%s\n' "$DS_SHA" > "$EVIDENCE/source-sha.txt"
  "$CXX" --version > "$EVIDENCE/compiler-version.txt"
  cmake --version > "$EVIDENCE/cmake-version.txt"
  df -h "$TASK_ROOT" > "$EVIDENCE/disk-before.txt"
  mkdir -p "$TASK_ROOT/thirdparty-upper" "$TASK_ROOT/thirdparty-work" "$TASK_ROOT/thirdparty-merged"
  set +e
  /usr/bin/time -v -o "$EVIDENCE/time.txt" unshare --mount --propagation private /usr/bin/bash "$0" --inside-namespace
  result=$?
  set -e
  printf '%s\n' "$result" > "$EVIDENCE/exit-code"
  date -u +%FT%TZ > "$EVIDENCE/finished-at.txt"
  git -C "$DS_SOURCE" status --porcelain > "$EVIDENCE/source-status-after.txt"
  df -h "$TASK_ROOT" > "$EVIDENCE/disk-after.txt"
  exit "$result"
fi
# Preserve path-dependent cache keys while directing every write into this task's overlay.
mount -t overlay overlay -o "lowerdir=$DS_SHARED_CACHE,upperdir=$TASK_ROOT/thirdparty-upper,workdir=$TASK_ROOT/thirdparty-work" "$TASK_ROOT/thirdparty-merged"
mount --bind "$TASK_ROOT/thirdparty-merged" "$DS_SHARED_CACHE"
export DS_OPENSOURCE_DIR=$DS_SHARED_CACHE
export CXX CC
export PATH="$(dirname "$CXX"):$PATH"
export LD_LIBRARY_PATH="/opt/rh/gcc-toolset-15/root/usr/lib64:${LD_LIBRARY_PATH:-}"
cd "$DS_SOURCE"
if [[ ${DS_COMPAT_INCLUDE_HEADERS:-1} == 1 ]]; then
  printf '%s\n' 'GCC15 compatibility: CXX -include cstdint -include algorithm; C -std=gnu17. Product source unchanged.' > "$EVIDENCE/compiler-compatibility.txt"
  cmake -S "$DS_SOURCE" -B "$DS_SOURCE/build" \
    -DCMAKE_CXX_COMPILER="$CXX" -DCMAKE_C_COMPILER="$CC" \
    -DCMAKE_CXX_FLAGS:STRING="-include cstdint -include algorithm" \
    -DCMAKE_C_FLAGS:STRING="-std=gnu17" \
    -DBUILD_HETERO=off -DBUILD_HETERO_NPU=off -DBUILD_HETERO_GPU=off \
    -DBUILD_WITH_URMA=off -DBUILD_WITH_RDMA=off -DBUILD_PYTHON_API=on \
    -DPython3_ROOT_DIR="$PYTHON_ROOT" -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$DS_SOURCE/output" -DBUILD_THREAD_NUM="$BUILD_JOBS" \
    -DENABLE_STRIP=off
fi
printf '%s\n' 'bash build.sh -b cmake -r -i on -X off -M off -A off -s off -P "$PYTHON_ROOT" -t off -j "$BUILD_JOBS"' > "$EVIDENCE/command.txt"
bash build.sh -b cmake -r -i on -X off -M off -A off -s off -P "$PYTHON_ROOT" -t off -j "$BUILD_JOBS"
tar -xzf "$DS_SOURCE/output/yr-datasystem-v$(cat "$DS_SOURCE/VERSION").tar.gz" -C "$DS_SOURCE/output"
find output -maxdepth 1 -type f -exec sha256sum {} + > "$EVIDENCE/artifact-sha256.txt"
cp build/CMakeCache.txt "$EVIDENCE/CMakeCache.txt"
find output -maxdepth 6 \( -name libdatasystem.so -o -name datasystem_worker -o -name datasystem_worker_bin \) -type f > "$EVIDENCE/runtime-paths.txt"

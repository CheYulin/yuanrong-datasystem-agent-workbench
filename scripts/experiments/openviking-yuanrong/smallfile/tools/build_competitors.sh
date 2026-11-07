#!/usr/bin/env bash
set -euo pipefail
TASK_ROOT=${1:?task root}
BUILD_ROOT=${2:?new owned build directory}
SDK_ROOT=${3:?SDK output cpp directory}
export PATH=/opt/rh/gcc-toolset-15/root/usr/bin:$PATH
export LD_LIBRARY_PATH=/opt/rh/gcc-toolset-15/root/usr/lib64:${LD_LIBRARY_PATH:-}
python3 - "$TASK_ROOT" <<'PY'
import hashlib,json,pathlib,sys
r=pathlib.Path(sys.argv[1]); m=json.loads((r/'software/manifest.json').read_text())
for k,v in m.items():
 p=r/'software'/v['archive']; assert p.stat().st_size==v['bytes']; assert hashlib.sha256(p.read_bytes()).hexdigest()==v['sha256']
print('All official download bytes verified')
PY
mkdir -p "$TASK_ROOT/bin"
for implementation in redis valkey; do
    mkdir "$BUILD_ROOT/$implementation"
    tar -xzf "$TASK_ROOT/software/$implementation.tar.gz" --strip-components=1 -C "$BUILD_ROOT/$implementation"
    extra_flags=()
    if [[ "$implementation" == valkey ]]; then extra_flags+=(SERVER_CFLAGS=-DBSD=0); fi
    make -C "$BUILD_ROOT/$implementation/src" -j8 BUILD_TLS=no MALLOC=jemalloc OPTIMIZATION=-O3 "${extra_flags[@]}" "${implementation}-server" "${implementation}-cli"
    cp "$BUILD_ROOT/$implementation/src/$implementation-server" "$TASK_ROOT/bin/"
    cp "$BUILD_ROOT/$implementation/src/$implementation-cli" "$TASK_ROOT/bin/"
done
mkdir "$BUILD_ROOT/dragonfly"
tar -xzf "$TASK_ROOT/software/dragonfly.tar.gz" -C "$BUILD_ROOT/dragonfly"
cp "$BUILD_ROOT/dragonfly/dragonfly-x86_64" "$TASK_ROOT/bin/dragonfly"
test -x "$TASK_ROOT/bin/dragonfly"
g++ -std=c++20 -O3 -pthread "$TASK_ROOT/tools/byte_bench.cpp" -I"$SDK_ROOT/include" -I"$BUILD_ROOT/redis/deps/hiredis" -L"$SDK_ROOT/lib" -Wl,-rpath,"$SDK_ROOT/lib" -ldatasystem "$BUILD_ROOT/redis/deps/hiredis/libhiredis.a" -o "$TASK_ROOT/bin/byte_bench"
sha256sum "$TASK_ROOT"/bin/* > "$TASK_ROOT/evidence/binary-sha256.txt"
ldd "$TASK_ROOT/bin/byte_bench" > "$TASK_ROOT/evidence/byte-bench-ldd.txt"
"$TASK_ROOT/bin/redis-server" --version
"$TASK_ROOT/bin/valkey-server" --version
"$TASK_ROOT/bin/dragonfly" --version
PYTHONUNBUFFERED=1 python3 - "$TASK_ROOT" "$BUILD_ROOT" "$SDK_ROOT" <<'PY'
import datetime,hashlib,json,pathlib,sys
r=pathlib.Path(sys.argv[1]); print('Build outputs:',str(r/'bin'))
v={'time_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'task_root':str(r),'build_root':sys.argv[2],'sdk_root':sys.argv[3],'binaries':{p.name:{'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}for p in(r/'bin').iterdir()}}
(r/'evidence/build-completed.json').write_text(json.dumps(v,indent=2)+'\n')
PY

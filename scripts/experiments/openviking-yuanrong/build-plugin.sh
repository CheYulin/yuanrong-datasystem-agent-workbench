#!/usr/bin/env bash
set -Eeuo pipefail
if [[ $# -ne 4 ]]; then
  echo 'usage: build-plugin.sh PLUGIN_SOURCE OV_SOURCE SDK_CPP_ROOT BUILD_DIR' >&2
  exit 2
fi
plugin_source=$(realpath "$1")
ov_source=$(realpath "$2")
sdk_root=$(realpath "$3")
build_dir=$(realpath -m "$4")
[[ -f "$plugin_source/provider.cpp" && -f "$sdk_root/include/datasystem/kv_client.h" ]]
[[ -f "$ov_source/crates/ragfs/include/openviking_cache_provider_v1.h" ]]
mkdir -p "$build_dir"
cmake -S "$plugin_source" -B "$build_dir" -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_CXX_COMPILER="${CXX:-g++}" \
  -DDATASYSTEM_INCLUDE_DIR="$sdk_root/include" \
  -DDATASYSTEM_LIBRARY_DIR="$sdk_root/lib" \
  -DOPENVIKING_INCLUDE_DIR="$ov_source/crates/ragfs/include" \
  -DNLOHMANN_INCLUDE_DIR="$plugin_source/vendor"
cmake --build "$build_dir" --parallel 4
sha256sum "$build_dir/libopenviking_yuanrong_cache.so" \
  "$sdk_root/lib/libdatasystem.so" \
  "$ov_source/crates/ragfs/include/openviking_cache_provider_v1.h" > "$build_dir/SHA256SUMS"
ldd "$build_dir/libopenviking_yuanrong_cache.so" > "$build_dir/ldd.txt"
if grep -q 'not found' "$build_dir/ldd.txt"; then
  cat "$build_dir/ldd.txt" >&2
  exit 1
fi

#!/usr/bin/env bash
set -euo pipefail
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
sdk=$(realpath "${WASI_SDK_PATH:?Set WASI_SDK_PATH to WASI SDK 34.0}")
test "$(head -n 1 "$sdk/VERSION")" = 34.0
"$here/shallow_clone.sh"
out="$repo/sat/target/recipe-runs/pyarrow-26.0.1"
mkdir -p "$out"
work=$(mktemp -d "$out/cpp.XXXXXXXX")
printf '%s\n' "$work"
git -C "$here/src/pyarrow" archive HEAD .env LICENSE.txt NOTICE.txt cpp | tar -xf - -C "$work"
patch -d "$work" -p1 < "$here/patches/wasi-signal.patch"
emulation="-D_WASI_EMULATED_SIGNAL -D_WASI_EMULATED_MMAN -D_WASI_EMULATED_PROCESS_CLOCKS"
cmake -S "$work/cpp" -B "$work/build" -G Ninja \
    -DCMAKE_TOOLCHAIN_FILE="$sdk/share/cmake/wasi-sdk-p2.cmake" \
    -DWASI_SDK_PREFIX="$sdk" -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DCMAKE_CXX_FLAGS="$emulation" \
    -DARROW_CPU_FLAG=wasm32 -DARROW_USE_CCACHE=OFF -DARROW_DEPENDENCY_SOURCE=BUNDLED \
    -DARROW_BUILD_SHARED=OFF -DARROW_BUILD_STATIC=ON -DARROW_BUILD_TESTS=OFF \
    -DARROW_ENABLE_THREADING=OFF -DARROW_SIMD_LEVEL=NONE -DARROW_RUNTIME_SIMD_LEVEL=NONE \
    -DARROW_JEMALLOC=OFF -DARROW_MIMALLOC=OFF -DARROW_USE_GLOG=OFF -DARROW_WITH_BACKTRACE=OFF \
    -DARROW_WITH_UTF8PROC=OFF -DARROW_WITH_RE2=OFF -DARROW_IPC=ON -DARROW_COMPUTE=ON \
    -DARROW_CSV=ON -DARROW_JSON=ON -DARROW_FILESYSTEM=ON
cmake --build "$work/build" --parallel "${BUILD_JOBS:-3}"
cmake --install "$work/build" --prefix "${1:-$work/stage}"

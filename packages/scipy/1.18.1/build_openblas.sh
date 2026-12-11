#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
export WASI_SDK_PATH=$(realpath "${WASI_SDK_PATH:?Set WASI_SDK_PATH to WASI SDK 34.0}")
test "$(head -n 1 "$WASI_SDK_PATH/VERSION")" = 34.0
out="$repo/sat/target/recipe-runs/scipy-1.18.1"
mkdir -p "$out"
work=$(mktemp -d "${TMPDIR:-$out}/openblas.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
archive=${1:-"$out/OpenBLAS-0.3.34.tar.gz"}
if [ ! -f "$archive" ]; then
    curl -fL https://github.com/OpenMathLib/OpenBLAS/releases/download/v0.3.34/OpenBLAS-0.3.34.tar.gz -o "$archive.part"
    mv "$archive.part" "$archive"
fi
printf '%s  %s\n' cd7e129868320cc2d033afa920e31202dfe0b8066a5b66661900ccc0f197dfed "$archive" | sha256sum -c -
tar -xzf "$archive" -C "$work"
source="$work/OpenBLAS-0.3.34"
for p in "$here/vendor/openblas/"*.patch; do
    patch -d "$source" -p1 < "$p"
done
cp "$repo/packages/cross/wasi-cc.sh" "$work/wasi-cc.sh"
flags="-O2 -fPIC -ffile-prefix-map=$work=/openblas -D_WASI_EMULATED_SIGNAL -D_WASI_EMULATED_PROCESS_CLOCKS"
flags="$flags -D_WASI_EMULATED_GETPID -D_WASI_EMULATED_MMAN -DNO_SYSV_IPC -include sched.h"
flags="$flags -DARCH_WASM -I$here/vendor/openblas"
openblas_make() {
    make -C "$source" "$@" CC="$work/wasi-cc.sh clang" HOSTCC=cc \
        AR="$WASI_SDK_PATH/bin/llvm-ar" RANLIB="$WASI_SDK_PATH/bin/llvm-ranlib" \
        TARGET=WASM128_GENERIC ARCH=wasm OSNAME=WASI NOFORTRAN=1 C_LAPACK=1 NO_LAPACKE=1 \
        USE_THREAD=0 USE_LOCKING=0 NUM_THREADS=1 NUM_CORES=1 F_COMPILER=GFORTRAN \
        NO_SHARED=1 NO_AFFINITY=1 DYNAMIC_ARCH=0 CFLAGS="$flags"
}
# The two targets append to the same archive, so run them in sequence.
openblas_make -j "${BUILD_JOBS:-4}" libs
openblas_make -j "${BUILD_JOBS:-4}" netlib
openblas_make install PREFIX="$out/openblas"
test -s "$out/openblas/lib/libopenblas.a"
"$WASI_SDK_PATH/bin/wasm-ld" --no-entry --allow-undefined --no-gc-sections --export-all \
    --whole-archive "$out/openblas/lib/libopenblas.a" --no-whole-archive \
    -o "$work/openblas.wasm" > "$out/openblas-link.log" 2>&1
if grep -q 'signature mismatch' "$out/openblas-link.log"; then
    cat "$out/openblas-link.log" >&2
    exit 1
fi

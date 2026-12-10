#!/usr/bin/env bash
# Compiler driver for Meson: `wasi-cc.sh clang|clang++ ARGS...`.
set -euo pipefail
tool=$1
shift
args=()
for arg in "$@"; do
    case $arg in
        # Meson's LLD support always wraps static libraries in an archive group,
        # which wasm-ld does not implement. Archives are searched in order.
        -Wl,--start-group | -Wl,--end-group) ;;
        # The guest is single-threaded; wasi-libc provides the pthread API as
        # stubs. -pthread would make the module import shared memory, which
        # the interpreter's memory is not.
        -pthread) ;;
        # The componentizer resolves CPython and libc symbols when it links the
        # extension modules. Executables keep strict resolution so that Meson's
        # function checks report what the target libc really provides.
        -shared) args+=("$arg" -Wl,--unresolved-symbols=import-dynamic) ;;
        *) args+=("$arg") ;;
    esac
done
exec "$WASI_SDK_PATH/bin/$tool" --target=wasm32-wasip2 "${args[@]}"

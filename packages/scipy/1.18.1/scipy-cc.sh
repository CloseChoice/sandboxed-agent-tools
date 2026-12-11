#!/usr/bin/env bash
set -euo pipefail
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
args=()
previous=
for arg in "$@"; do
    if [[ $previous == -o && $arg == *.cpython-314-wasm32-wasi.so ]]; then
        extension=${arg##*/}
        # The componentizer cannot link an exported WASM exception tag.
        args+=(-Wl,--no-export-dynamic "-Wl,--export=PyInit_${extension%%.*}")
    fi
    case "$arg" in
        *.c | *.cc | *.cpp)
            while read -r suffix header _; do
                case "$suffix" in
                    '' | \#*) continue ;;
                esac
                if [[ $arg == *"$suffix" ]]; then
                    args+=(-include "$here/vendor/scipy/$header")
                fi
            done < "$here/vendor/scipy/scipy_file_includes.txt"
            ;;
    esac
    previous=$arg
done
exec "$repo/packages/cross/wasi-cc.sh" "$1" "${args[@]}" "${@:2}"

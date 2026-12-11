#!/bin/sh
rustc=$1
shift
# PyO3 uses the standard library's unstable WASI OsStr extensions.
case " $* " in
    *" --crate-name pyo3 "*" --target wasm32-wasip2 "*)
        set -- "$@" '-Zcrate-attr=feature(wasip2)'
        ;;
esac
exec "$rustc" "$@"

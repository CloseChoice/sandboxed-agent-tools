#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
out="$repo/sat/target/wasi-ssl"
sat=${SAT_BINARY:-"$repo/sat/target/release/sat"}
export SAT_HOME=${SAT_HOME:-"$out/registry"}
"${SAT_BUILD_PYTHON:-python3.14}" "$here/recipe.py" "$@"
catalog="$out/catalog"
mkdir -p "$catalog/sat-cpython-ssl/3.14.0"
touch "$catalog/generic.txt"
cp "$here/package.wasm" "$catalog/sat-cpython-ssl/3.14.0/package.wasm"
exec "$sat" python-venv install sat-cpython-ssl==3.14.0 \
    --name python-tls --replace --packages-dir "$catalog"

#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
out="$repo/sat/target/recipe-runs/httpx-0.29.0"
catalog="$out/catalog"
sat=${SAT_BINARY:-"$repo/sat/target/release/sat"}
export SAT_HOME=${SAT_HOME:-"$out/registry"}
for package in httpx/0.29.0 anyio/4.16.0 httpcore/1.0.9 pytest/8.4.2; do
    mkdir -p "$catalog/$package"
    python3 "$repo/packages/build.py" "$repo/packages/$package/recipe.toml"
    cp "$repo/packages/$package/package.wasm" "$catalog/$package/package.wasm"
done
cat "$here/generic.txt" "$here/test-requirements.txt" > "$catalog/generic.txt"
pins=$(paste -sd, "$here/test-requirements.txt")
exec "$sat" python-venv install "httpx==0.29.0,$pins" \
    --name httpx-tests --replace --packages-dir "$catalog"

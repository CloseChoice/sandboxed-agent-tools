#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
out="$repo/sat/target/recipe-runs/kiwisolver-1.5.1"
catalog="$out/catalog"
sat=${SAT_BINARY:-"$repo/sat/target/release/sat"}
export SAT_HOME=${SAT_HOME:-"$out/registry"}
mkdir -p "$catalog/kiwisolver/1.5.1" "$catalog/pytest/8.4.2"
python3.14 -m venv "$out/build-python"
"$out/build-python/bin/python" -m pip install wheel==0.45.1
"$out/build-python/bin/python" "$here/recipe.py"
python3 "$repo/packages/build.py" "$repo/packages/pytest/8.4.2/recipe.toml"
cp "$here/package.wasm" "$catalog/kiwisolver/1.5.1/package.wasm"
cp "$repo/packages/pytest/8.4.2/package.wasm" "$catalog/pytest/8.4.2/package.wasm"
cat "$here/test-requirements.txt" > "$catalog/generic.txt"
pins=$(paste -sd, "$here/test-requirements.txt")
exec "$sat" python-venv install "kiwisolver==1.5.1,$pins" \
    --name kiwisolver-tests --replace --packages-dir "$catalog"

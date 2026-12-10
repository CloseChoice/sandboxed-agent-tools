#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
out="$repo/sat/target/recipe-runs/contourpy-1.4.0"
catalog="$out/catalog"
sat=${SAT_BINARY:-"$repo/sat/target/release/sat"}
export SAT_HOME=${SAT_HOME:-"$out/registry"}
mkdir -p "$catalog/contourpy/1.4.0" "$catalog/pytest/8.4.2"
python3.14 -m venv "$out/build-python"
"$out/build-python/bin/python" -m pip install --only-binary=:all: -r "$here/build-requirements.txt"
"$out/build-python/bin/python" "$here/recipe.py"
python3 "$repo/packages/build.py" "$repo/packages/pytest/8.4.2/recipe.toml"
cp "$here/package.wasm" "$catalog/contourpy/1.4.0/package.wasm"
cp "$repo/packages/pytest/8.4.2/package.wasm" "$catalog/pytest/8.4.2/package.wasm"
cat "$here/test-requirements.txt" > "$catalog/generic.txt"
mkdir -p "$catalog/numpy/2.5.5"
cp "$repo/packages/numpy/2.5.5/package.wasm" "$catalog/numpy/2.5.5/"
pins=$(paste -sd, "$here/test-requirements.txt")
exec "$sat" python-venv install "contourpy==1.4.0,numpy==2.5.5,$pins" \
    --name contourpy-tests --replace --packages-dir "$catalog"

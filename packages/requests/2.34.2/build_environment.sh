#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
out="$repo/sat/target/recipe-runs/requests-2.34.2"
catalog="$out/catalog"
sat=${SAT_BINARY:-"$repo/sat/target/release/sat"}
export SAT_HOME=${SAT_HOME:-"$out/registry"}
mkdir -p "$catalog/requests/2.34.2" "$catalog/pytest/8.4.2"
python3 "$repo/packages/build.py" "$here/recipe.toml"
python3 "$repo/packages/build.py" "$repo/packages/pytest/8.4.2/recipe.toml"
cp "$here/package.wasm" "$catalog/requests/2.34.2/package.wasm"
cp "$repo/packages/pytest/8.4.2/package.wasm" "$catalog/pytest/8.4.2/package.wasm"
cat "$here/generic.txt" "$here/test-requirements.txt" > "$catalog/generic.txt"
pins=$(paste -sd, "$here/test-requirements.txt")
exec "$sat" python-venv install "requests==2.34.2,$pins" \
    --name requests-tests --replace --packages-dir "$catalog"

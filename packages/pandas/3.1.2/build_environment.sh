#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
out="$repo/sat/target/recipe-runs/pandas-3.1.2"
catalog="$out/recipe-catalog"
sat=${SAT_BINARY:-"$repo/sat/target/release/sat"}
export SAT_HOME=${SAT_HOME:-"$out/registry"}
mkdir -p "$catalog"
if [ "${1:-}" != --install-only ]; then
    python3.14 -m venv "$out/build-python"
    builder="$out/build-python/bin/python"
    "$builder" -m pip install -r "$repo/packages/cross/requirements.txt"
    for package in numpy/2.5.5 python-dateutil/4.0.0 tzdata/2026.6 pandas/3.1.2; do
        "$builder" "$repo/packages/build.py" "$repo/packages/$package/recipe.toml"
    done
fi
python3 "$repo/packages/build.py" "$repo/packages/pytest/8.4.2/recipe.toml"
for package in numpy/2.5.5 python-dateutil/4.0.0 tzdata/2026.6 pandas/3.1.2 pytest/8.4.2; do
    mkdir -p "$catalog/$package"
    cp "$repo/packages/$package/package.wasm" "$catalog/$package/"
done
cp "$here/test-requirements.txt" "$catalog/generic.txt"
pins=$(paste -sd, "$here/test-requirements.txt")
exec "$sat" python-venv install "pandas==3.1.2,numpy==2.5.5,python-dateutil==4.0.0,tzdata==2026.6,$pins" \
    --name pandas-tests --replace --packages-dir "$catalog"

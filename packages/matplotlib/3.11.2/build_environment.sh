#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
out="$repo/sat/target/recipe-runs/matplotlib-3.11.2"
catalog="$out/catalog"
sat=${SAT_BINARY:-"$repo/sat/target/release/sat"}
export SAT_HOME=${SAT_HOME:-"$out/registry"}
: "${SAT_COMPONENTIZE_PY:?Set SAT_COMPONENTIZE_PY to the exception-enabled builder}"
if [ "${1:-}" != --install-only ]; then
    python3.14 -m venv "$out/build-python"
    builder="$out/build-python/bin/python"
    "$builder" -m pip install --only-binary=:all: -r "$here/build-requirements.txt"
    "$builder" "$here/recipe.py"
fi
mkdir -p "$catalog"
for package in numpy/2.5.5 contourpy/1.4.0 kiwisolver/1.5.1 pillow/13.0.0 matplotlib/3.11.2; do
    mkdir -p "$catalog/$package"
    ln -f "$repo/packages/$package/package.wasm" "$catalog/$package/package.wasm"
done
cp "$here/test-requirements.txt" "$catalog/generic.txt"
pins=$(paste -sd, "$here/test-requirements.txt")
exec "$sat" python-venv install "matplotlib==3.11.2,numpy==2.5.5,contourpy==1.4.0,kiwisolver==1.5.1,pillow==13.0.0,$pins" \
    --name matplotlib-tests --replace --packages-dir "$catalog"

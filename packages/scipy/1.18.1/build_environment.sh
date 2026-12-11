#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
out="$repo/sat/target/recipe-runs/scipy-1.18.1"
catalog="$out/catalog"
sat=${SAT_BINARY:-"$repo/sat/target/release/sat"}
export SAT_HOME=${SAT_HOME:-"$out/registry"}
: "${SAT_COMPONENTIZE_PY:?Set SAT_COMPONENTIZE_PY to the patched builder}"
if [ "${1:-}" != --install-only ]; then
    python3.14 -m venv "$out/builder"
    builder="$out/builder/bin/python"
    "$builder" -m pip install --only-binary=:all: -r "$here/build-requirements.txt"
    "$here/build_openblas.sh"
    "$builder" "$here/recipe.py" "$out/openblas"
fi
mkdir -p "$catalog"
python3 "$repo/packages/build.py" "$repo/packages/pytest/8.4.2/recipe.toml"
for package in numpy/2.5.5 scipy/1.18.1 pytest/8.4.2; do
    mkdir -p "$catalog/$package"
    ln -f "$repo/packages/$package/package.wasm" "$catalog/$package/package.wasm"
done
cp "$here/test-requirements.txt" "$catalog/generic.txt"
pins=$(paste -sd, "$here/test-requirements.txt")
exec "$sat" python-venv install "scipy==1.18.1,numpy==2.5.5,$pins" \
    --name scipy-tests --replace --packages-dir "$catalog"

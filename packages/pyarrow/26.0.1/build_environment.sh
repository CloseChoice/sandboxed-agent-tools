#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
out="$repo/sat/target/recipe-runs/pyarrow-26.0.1"
catalog="$out/catalog"
sat=${SAT_BINARY:-"$repo/sat/target/release/sat"}
export SAT_HOME=${SAT_HOME:-"$out/registry"}
: "${SAT_COMPONENTIZE_PY:?Set SAT_COMPONENTIZE_PY to the patched builder}"
if [ "${1:-}" != --install-only ]; then
    python3.14 -m venv "$out/build-python"
    builder="$out/build-python/bin/python"
    "$builder" -m pip install --only-binary=:all: -r "$here/build-requirements.txt"
    "$here/build_arrow_cpp.sh" "$out/arrow-prefix"
    "$builder" "$here/build_bindings.py" "$out/arrow-prefix"
fi
python3 "$repo/packages/build.py" "$repo/packages/pytest/8.4.2/recipe.toml"
for package in numpy/2.5.5 pytest/8.4.2 pyarrow/26.0.1; do
    mkdir -p "$catalog/$package"
    ln -f "$repo/packages/$package/package.wasm" "$catalog/$package/package.wasm"
done
cp "$here/test-requirements.txt" "$catalog/generic.txt"
pins=$(paste -sd, "$here/test-requirements.txt")
exec "$sat" python-venv install "pyarrow==26.0.1,numpy==2.5.5,$pins" \
    --name pyarrow-tests --replace --packages-dir "$catalog"

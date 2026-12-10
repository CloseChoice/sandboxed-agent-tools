#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
build_python=${BUILD_PYTHON:-python3.14}
if [ "${1:-}" = --install-only ]; then
    shift
    test "$#" -eq 0
else
    if [ ! -x "$here/.venv/bin/python" ]; then
        "$build_python" -m venv "$here/.venv"
    fi
    "$here/.venv/bin/python" -m pip install Cython==3.3.2 ninja==1.13.2 wheel==0.45.1
    "$here/shallow_clone.sh" v2.5.5
    "$here/.venv/bin/python" "$here/recipe.py" "$@"
fi
repo=$(git -C "$here" rev-parse --show-toplevel)
sat=${SAT_BINARY:-"$repo/sat/target/release/sat"}
registry=${SAT_HOME:-"$here/test-registry"}
builder="$here/.componentizer"
if [ -z "${SAT_COMPONENTIZE_PY:-}" ]; then
    if [ ! -x "$builder/bin/componentize-py" ]; then
        python3 -m venv "$builder"
        "$builder/bin/python" -m pip --isolated install --only-binary=:all: componentize-py==0.25.0
    fi
    SAT_COMPONENTIZE_PY="$builder/bin/componentize-py"
fi
export SAT_COMPONENTIZE_PY
export SAT_BINARY="$sat" SAT_HOME="$registry"
if [ -f "$HOME/.codex/skills/sat/scripts/run_sat.py" ]; then
    set -- python3 "$HOME/.codex/skills/sat/scripts/run_sat.py" --
else
    set -- "$sat"
fi
exec "$@" python-venv install 'numpy==2.5.5,pytest==8.4.2,hypothesis==6.140.0' \
    --name upstream-tests --replace --packages-dir "$here/catalog"

#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
out="$repo/sat/target/recipe-runs/pyarrow-26.0.1"
sat=${SAT_BINARY:-"$repo/sat/target/release/sat"}
export SAT_HOME=${SAT_HOME:-"$out/registry"}
"$here/shallow_clone.sh"
mkdir -p "$out"
run=$(mktemp -d "$out/run.XXXXXXXX")
trap 'rm -rf -- "$run/pytest"' EXIT
src="$here/src/pyarrow"
cd "$src/python"
printf '%s\n' "$run/pytest-output.txt"
timeout --signal=INT --kill-after=8s "${PYTEST_TIMEOUT:-180}s" \
    "$sat" pyarrow-tests -m pytest --capture=sys --assert=plain \
    -p no:junitxml -p no:debugging -p no:faulthandler -p no:cacheprovider \
    --basetemp=/tmp/pytest --log-file=/tmp/pytest.log -o addopts= \
    --continue-on-collection-errors --import-mode=importlib \
    "$src/python/pyarrow/tests${PYTEST_MODULE:+/$PYTEST_MODULE}" "$@" -- \
    --read "$src" --write "$run::/tmp" > "$run/pytest-output.txt" 2>&1

#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
out="$repo/sat/target/recipe-runs/httpx-0.29.0"
sat=${SAT_BINARY:-"$repo/sat/target/release/sat"}
export SAT_HOME=${SAT_HOME:-"$out/registry"}
"$here/shallow_clone.sh"
mkdir -p "$out"
run=$(mktemp -d "$out/run.XXXXXXXX")
src="$here/src/httpx"
cd "$src/tests"
printf '%s\n' "$run/pytest-output.txt"
exec timeout --signal=INT --kill-after=8s "${PYTEST_TIMEOUT:-120}s" \
    "$sat" httpx-tests -m pytest --capture=sys --assert=plain \
    --disable-plugin-autoload -p no:junitxml -p no:debugging -p no:faulthandler -p no:cacheprovider \
    --basetemp=/tmp/pytest --log-file=/tmp/pytest.log -o addopts= -o filterwarnings= \
    --continue-on-collection-errors --import-mode=importlib "$src/tests" "$@" -- \
    --read "$src" --write "$run::/tmp" > "$run/pytest-output.txt" 2>&1

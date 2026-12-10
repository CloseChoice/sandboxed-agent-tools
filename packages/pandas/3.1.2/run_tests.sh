#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
out="$repo/sat/target/recipe-runs/pandas-3.1.2"
sat=${SAT_BINARY:-"$repo/sat/target/release/sat"}
export SAT_HOME=${SAT_HOME:-"$out/registry"}
"$here/shallow_clone.sh"
mkdir -p "$out"
run=$(mktemp -d "$out/run.XXXXXXXX")
trap 'rm -rf -- "$run/upstream" "$run/pytest"' EXIT
src="$here/src/pandas"
mkdir "$run/upstream"
cp -R "$src/pandas" "$src/pyproject.toml" "$run/upstream/"
if [ "${1:-}" = --without-doctest ]; then
    shift
    patch -d "$run/upstream" -p1 < "$here/patches/optional-doctest.patch"
fi
cd "$run"
printf '%s\n' "$run/pytest-output.txt"
timeout --signal=INT --kill-after=8s "${PYTEST_TIMEOUT:-120}s" \
    "$sat" pandas-tests -m pytest -c "$run/upstream/pyproject.toml" \
    --capture=sys --assert=plain -p no:debugging -p no:faulthandler -p no:cacheprovider \
    --basetemp="$run/pytest" --log-file="$run/pytest.log" -o addopts= \
    --continue-on-collection-errors --import-mode=importlib "$run/upstream/${PYTEST_TARGET:-pandas/tests}" "$@" -- \
    --write "$run" > "$run/pytest-output.txt" 2>&1

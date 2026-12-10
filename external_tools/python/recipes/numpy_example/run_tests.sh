#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
sat=${SAT_BINARY:-"$repo/sat/target/release/sat"}
registry=${SAT_HOME:-"$here/test-registry"}
exec python3 "$here/run_tests.py" --sat "$sat" --registry "$registry" "$@"

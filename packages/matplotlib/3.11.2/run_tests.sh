#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
out="$repo/sat/target/recipe-runs/matplotlib-3.11.2"
sat=${SAT_BINARY:-"$repo/sat/target/release/sat"}
export SAT_HOME=${SAT_HOME:-"$out/registry"}
"$here/shallow_clone.sh"
mkdir -p "$out"
run=$(mktemp -d "$out/run.XXXXXXXX")
trap 'rm -rf -- "$run/matplotlib" "$run/config" "$run/pytest" "$run/result_images"' EXIT
mkdir "$run/config" "$run/result_images"
python3 - "$here/package.wasm" "$run" <<'PY'
import sys
import zipfile

with zipfile.ZipFile(sys.argv[1]) as wheel:
    for name in wheel.namelist():
        if name.startswith("matplotlib/mpl-data/"):
            wheel.extract(name, sys.argv[2])
PY
src="$here/src/matplotlib"
cd "$run"
printf '%s\n' --capture=sys --assert=plain \
    -p no:junitxml -p no:debugging -p no:faulthandler -p no:cacheprovider \
    --basetemp=/scratch/pytest --log-file=/scratch/pytest.log -o addopts= \
    --continue-on-collection-errors --import-mode=importlib \
    "/upstream/${PYTEST_SCOPE:-lib}" "$@" > "$run/pytest-args.txt"
printf '%s\n' "$run/pytest-output.txt"
timeout --signal=INT --kill-after=8s "${PYTEST_TIMEOUT:-180}s" \
    "$sat" matplotlib-tests -c '
import os
from pathlib import Path

import matplotlib
import pytest

os.environ["MATPLOTLIBDATA"] = "/scratch/matplotlib/mpl-data"
os.environ["MPLCONFIGDIR"] = "/scratch/config"
matplotlib.__path__.append("/upstream/lib/matplotlib")
os.chdir("/scratch")
args = Path("/scratch/pytest-args.txt").read_text().splitlines()
raise SystemExit(pytest.main(args))
' -- --read "$src::/upstream" --write "$run::/scratch" > "$run/pytest-output.txt" 2>&1

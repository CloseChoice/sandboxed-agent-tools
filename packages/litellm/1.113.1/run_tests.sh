#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
out="$repo/sat/target/recipe-runs/litellm-1.113.1"
sat=${SAT_BINARY:-"$repo/sat/target/release/sat"}
export SAT_HOME=${SAT_HOME:-"$out/registry"}
pin=${1:?Pass a package pin from source-builds.txt}
shift
name=${pin%%==*}
version=${pin#*==}
recipe="$repo/packages/$name/$version"
case "$name" in
    fastuuid|markupsafe|pyyaml|rpds-py|tiktoken) tests=tests ;;
    jiter) tests=crates/jiter-python/tests ;;
    pydantic-core) tests=pydantic-core/tests ;;
    regex) tests=regex/tests ;;
    tokenizers) tests=bindings/python/tests ;;
    *) printf 'No upstream test command for %s\n' "$pin" >&2; exit 2 ;;
esac
tests=${PYTEST_SCOPE:-"$tests"}
"$recipe/shallow_clone.sh"
src="$recipe/src/$name"
mkdir -p "$out/$name"
run=$(mktemp -d "$out/$name/run.XXXXXXXX")
cd "$run"
if [ "$name" = regex ]; then
    printf '%s\n' "$run/unittest-output.txt"
    : > "$run/unittest-args.txt"
    if [ "$#" -gt 0 ]; then
        printf '%s\n' "$@" > "$run/unittest-args.txt"
    fi
    exec timeout --signal=INT --kill-after=8s "${PYTEST_TIMEOUT:-180}s" \
        "$sat" litellm-dependency-tests -c '
from pathlib import Path
import importlib.util
import unittest
path = "/upstream/regex/tests/test_regex.py"
spec = importlib.util.spec_from_file_location("regex_upstream_tests", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
args = Path("/tmp/unittest-args.txt").read_text().splitlines()
unittest.main(module=module, argv=[path, *args], verbosity=2)
' -- \
        --read "$src::/upstream" --write "$run::/tmp" > "$run/unittest-output.txt" 2>&1
fi
printf '%s\n' "$run/pytest-output.txt"
if [ "$name" = pyyaml ]; then
    set -- --ignore=/upstream/tests/legacy_tests "$@"
fi
if [ "$name" = pydantic-core ]; then
    set -- -o strict_config=false -o strict_markers=false -o filterwarnings=default "$@"
fi
status=0
printf '%s\n' --capture=sys --assert=plain \
    -p no:junitxml -p no:debugging -p no:faulthandler -p no:cacheprovider \
    --basetemp=/tmp/pytest --log-file=/tmp/pytest.log -o addopts= \
    --continue-on-collection-errors --import-mode=importlib "/upstream/$tests" "$@" \
    > "$run/pytest-args.txt"
printf '%s\n' "$name" > "$run/test-package.txt"
set -- --read "$src::/upstream" --write "$run::/tmp"
if [ "$name" = tiktoken ]; then
    python3 "$recipe/prepare_test_data.py" "$out/tiktoken-cache"
    set -- "$@" --read "$out/tiktoken-cache::/fixtures"
fi
timeout --signal=INT --kill-after=8s "${PYTEST_TIMEOUT:-180}s" \
    "$sat" litellm-dependency-tests -c '
import os
from pathlib import Path
if Path("/tmp/test-package.txt").read_text().strip() == "fastuuid":
    os.environ.setdefault("HYPOTHESIS_PROFILE", "dev")
if Path("/fixtures").is_dir():
    os.environ["TIKTOKEN_CACHE_DIR"] = "/fixtures"
import pytest
os.chdir("/tmp")

class Progress:
    def pytest_runtest_logstart(self, nodeid):
        Path("/tmp/last-test.txt").write_text(nodeid + "\n")

raise SystemExit(pytest.main(Path("/tmp/pytest-args.txt").read_text().splitlines(), plugins=[Progress()]))
' -- \
    "$@" > "$run/pytest-output.txt" 2>&1 || status=$?
if [ "$name" = pyyaml ]; then
    printf '%s\n' "$run/legacy-output.txt"
    timeout --signal=INT --kill-after=8s "${PYTEST_TIMEOUT:-180}s" \
        "$sat" litellm-dependency-tests -c '
import os, runpy, sys
root = "/upstream/tests/legacy_tests"
os.chdir(root)
sys.path.insert(0, root)
runpy.run_path(root + "/test_all.py", run_name="__main__")
' -- --read "$src::/upstream" --write "$run::/tmp" > "$run/legacy-output.txt" 2>&1 || status=$?
fi
exit "$status"

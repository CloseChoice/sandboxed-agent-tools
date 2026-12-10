#!/usr/bin/env bash
set -euo pipefail
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
sat=${SAT_BINARY:-"$repo/sat/target/release/sat"}
output="$repo/sat/target/pytest-8.4.2"
export SAT_HOME=${SAT_HOME:-"$output/registry"}
mkdir -p "$output"
run=$(mktemp -d "$output/run.XXXXXXXX")
"$here/shallow_clone.sh"
cd "$here/src/pytest"

test_module() {
    local module=$1 work=$2 status=0
    shift 2
    mkdir -p "$work"
    printf '%s\n' "$module" > "$work/target.txt"
    timeout --signal=INT --kill-after=8s "${PYTEST_MODULE_TIMEOUT:-20}s" \
        "$sat" pytest-suite -m pytest --capture=sys --assert=plain --disable-plugin-autoload \
        --continue-on-collection-errors -p no:debugging -p no:faulthandler -p no:cacheprovider \
        --basetemp=/tmp/pytest --log-file=/tmp/pytest.log "$module" "$@" -- \
        --read "$PWD" --write "$work::/tmp" > "$work/pytest-output.txt" 2>&1 || status=$?
    printf '%s\n' "$status" > "$work/sat-exit.txt"
    printf '%s exit %s\n' "$module" "$status"
}

if (($#)); then
    target=$1
    shift
    test_module "$target" "$run/000" "$@"
else
    count=0
    while IFS= read -r -d '' module; do
        case "$module" in
            testing/example_scripts/*) continue ;;
            testing/python/*.py|testing/*/test_*.py|testing/*/*_test.py|testing/test_*.py|testing/*_test.py) ;;
            *) continue ;;
        esac
        test_module "$module" "$run/$(printf '%03d' "$count")" &
        count=$((count + 1))
        if ((count % 4 == 0)); then
            wait
        fi
    done < <(git ls-files -z -- testing)
    wait
fi
printf 'Pytest output: %s\n' "$run"
for status_file in "$run"/*/sat-exit.txt; do
    read -r status < "$status_file"
    if [[ "$status" != 0 ]]; then
        exit 1
    fi
done

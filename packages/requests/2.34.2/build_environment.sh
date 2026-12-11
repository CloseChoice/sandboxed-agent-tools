#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
out="$repo/sat/target/recipe-runs/requests-2.34.2"
catalog="$out/catalog"
sat=${SAT_BINARY:-"$repo/sat/target/release/sat"}
python=${SAT_BUILD_PYTHON:-python3}
export SAT_HOME=${SAT_HOME:-"$out/registry"}
for package in requests/2.34.2 pytest/8.4.2 urllib3/2.8.0 sat-cpython-ssl/3.14.0; do
    path="$repo/packages/$package"
    case "$package" in
        sat-cpython-ssl/*)
            if [ ! -f "$path/package.wasm" ]; then
                "$python" "$path/recipe.py"
            fi
            ;;
        *) "$python" "$repo/packages/build.py" "$path/recipe.toml" ;;
    esac
    mkdir -p "$catalog/$package"
    cp "$path/package.wasm" "$path/package.wasm.sha256" "$catalog/$package/"
done
cat "$here/generic.txt" "$here/test-requirements.txt" > "$catalog/generic.txt"
pins=$(paste -sd, "$here/test-requirements.txt")
exec "$sat" python-venv install "requests==2.34.2,sat-cpython-ssl==3.14.0,$pins" \
    --name requests-tests --replace --packages-dir "$catalog"

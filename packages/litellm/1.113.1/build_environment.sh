#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
out="$repo/sat/target/recipe-runs/litellm-1.113.1"
catalog="$out/catalog"
sat=${SAT_BINARY:-"$repo/sat/target/release/sat"}
python=${SAT_BUILD_PYTHON:-python3.14}
export SAT_HOME=${SAT_HOME:-"$out/registry"}
requirements=${1:-$(cat "$here/generic.txt" "$here/source-builds.txt" | paste -sd,)}
case ",$requirements," in
    *,tokenizers==0.23.3,*)
        case ",$requirements," in
            *,tqdm==4.70.1,*) ;;
            *) requirements="$requirements,tqdm==4.70.1" ;;
        esac
        ;;
esac
case ",$requirements," in
    *,tiktoken==0.14.0,*)
        case ",$requirements," in
            *,regex==2026.12.10,*) ;;
            *) requirements="$requirements,regex==2026.12.10" ;;
        esac
        ;;
esac
mkdir -p "$catalog"
cat "$here/generic.txt" "$here/test-requirements.txt" | sort -u > "$catalog/generic.txt"
for package in anyio/4.16.0 fsspec/2026.9.0 httpcore/1.0.9; do
    path="$repo/packages/$package"
    if [ ! -f "$path/package.wasm" ]; then
        "$python" "$repo/packages/build.py" "$path/recipe.toml"
    fi
    mkdir -p "$catalog/$package"
    ln -f "$path/package.wasm" "$catalog/$package/package.wasm"
done
while IFS= read -r pin; do
    name=${pin%%==*}
    version=${pin#*==}
    path="$repo/packages/$name/$version"
    case ",$requirements," in
        *",$pin,"*)
            if [ ! -f "$path/package.wasm" ]; then
                "$python" "$repo/packages/build.py" "$path/recipe.toml"
            fi
            ;;
    esac
    if [ -f "$path/package.wasm" ]; then
        mkdir -p "$catalog/$name/$version"
        ln -f "$path/package.wasm" "$catalog/$name/$version/package.wasm"
    fi
done < "$here/source-builds.txt"
pins=$(paste -sd, "$here/test-requirements.txt")
exec "$sat" python-venv install "$requirements,$pins" \
    --name litellm-dependency-tests --replace --packages-dir "$catalog"

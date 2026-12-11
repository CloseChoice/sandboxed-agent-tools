#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
out="$repo/sat/target/recipe-runs/litellm-1.113.1"
catalog=${SAT_PACKAGE_CATALOG:-"$out/catalog"}
sat=${SAT_BINARY:-"$repo/sat/target/release/sat"}
python=${SAT_BUILD_PYTHON:-python3.14}
export SAT_HOME=${SAT_HOME:-"$out/registry"}
tool=litellm-dependency-tests
if [ "${1:-}" = --sdk ]; then
    tool=litellm-sdk-tests
    shift
fi
rebuild=false
if [ "${1:-}" = --rebuild ]; then
    rebuild=true
    shift
fi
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
if [ "$tool" = litellm-sdk-tests ]; then
    "$python" "$here/recipe.py"
    mkdir -p "$catalog/litellm/1.113.1"
    cp "$here/package.wasm" "$here/package.wasm.sha256" "$catalog/litellm/1.113.1/"
    requirements="litellm==1.113.1,$requirements"
fi
cat "$here/generic.txt" "$here/test-requirements.txt" | sort -u > "$catalog/generic.txt"
ssl_package=sat-cpython-ssl/3.14.0
ssl_path="$repo/packages/$ssl_package"
if $rebuild || [ ! -f "$ssl_path/package.wasm" ]; then
    "$python" "$ssl_path/recipe.py"
fi
mkdir -p "$catalog/$ssl_package"
ln -f "$ssl_path/package.wasm" "$catalog/$ssl_package/package.wasm"
for package in anyio/4.16.0 fsspec/2026.9.0 httpcore/1.0.9; do
    path="$repo/packages/$package"
    if $rebuild || [ ! -f "$path/package.wasm" ]; then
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
            if $rebuild || [ ! -f "$path/package.wasm" ]; then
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
exec "$sat" python-venv install "$requirements,$pins,sat-cpython-ssl==3.14.0" \
    --name "$tool" --replace --packages-dir "$catalog"

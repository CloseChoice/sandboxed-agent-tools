#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
out="$repo/sat/target/componentizer-exceptions"
src="$out/src"
builder="$out/builder"
export WASI_SDK_PATH=$(realpath "${WASI_SDK_PATH:?Set WASI_SDK_PATH to WASI SDK 34.0}")
test "$(head -n 1 "$WASI_SDK_PATH/VERSION")" = 34.0
mkdir -p "$out"
if [ ! -e "$src" ]; then
    git clone --depth 1 --branch v0.25.0 https://github.com/bytecodealliance/componentize-py.git "$src"
fi
test "$(git -C "$src" rev-parse HEAD)" = c0949b19d464f5d70bc1051195a3ae0e6a012df9
for patch in componentize-py-exceptions.patch componentize-py-shared-libraries.patch; do
    if ! git -C "$src" apply --reverse --check "$here/$patch" 2>/dev/null; then
        git -C "$src" apply "$here/$patch"
    fi
done
python3 -m venv "$builder"
"$builder/bin/python" -m pip --isolated install --only-binary=:all: componentize-py==0.25.0
cargo build --manifest-path "$src/Cargo.toml" --locked --release --bin componentize-py
cp "$src/target/release/componentize-py" "$builder/bin/componentize-py"
printf 'export SAT_COMPONENTIZE_PY=%s\n' "$builder/bin/componentize-py"

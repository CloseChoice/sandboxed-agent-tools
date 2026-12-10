#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
tag=${1:-v2.5.5}
revision=afcbc6d21a88a7b59c5bfe115198e24ed51b3dae
if [ "$tag" != v2.5.5 ]; then
    echo "This recipe and its WASI patch target v2.5.5." >&2
    exit 2
fi
src="$here/src/numpy"
if [ ! -e "$src" ]; then
    git clone --depth 1 --branch "$tag" https://github.com/numpy/numpy.git "$src"
fi
test "$(git -C "$src" rev-parse HEAD)" = "$revision"
test "$(git -C "$src" rev-parse "refs/tags/$tag^{commit}")" = "$revision"
test "$(git -C "$src" rev-parse --is-shallow-repository)" = true
test -z "$(git -C "$src" status --porcelain --untracked-files=all)"
git -C "$src" submodule update --init --depth 1

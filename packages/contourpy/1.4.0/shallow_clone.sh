#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
source="$here/src/contourpy"
tag=v1.4.0
revision=ae4126a0ff3e853f538a95a2911171952e8aacff
if [ ! -e "$source" ]; then
    git clone --depth 1 --branch "$tag" https://github.com/contourpy/contourpy.git "$source"
fi
test "$(git -C "$source" rev-parse --is-shallow-repository)" = true
test "$(git -C "$source" rev-parse HEAD)" = "$revision"
test "$(git -C "$source" rev-parse "refs/tags/$tag^{commit}")" = "$revision"
test -z "$(git -C "$source" status --porcelain)"

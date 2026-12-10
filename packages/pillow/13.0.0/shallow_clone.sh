#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
source="$here/src/pillow"
tag=13.0.0
revision=293218ad059d994baf1777d882911bed6a49704a
if [ ! -e "$source" ]; then
    git clone --depth 1 --branch "$tag" https://github.com/python-pillow/Pillow.git "$source"
fi
test "$(git -C "$source" rev-parse --is-shallow-repository)" = true
test "$(git -C "$source" rev-parse HEAD)" = "$revision"
test "$(git -C "$source" rev-parse "refs/tags/$tag^{commit}")" = "$revision"
test -z "$(git -C "$source" status --porcelain)"

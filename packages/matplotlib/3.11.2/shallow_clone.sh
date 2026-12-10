#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
source="$here/src/matplotlib"
tag=v3.11.2
revision=d3ca9172e392048ec242b90e8423e88d1a3000b2
if [ ! -e "$source" ]; then
    git clone --depth 1 --branch "$tag" https://github.com/matplotlib/matplotlib.git "$source"
fi
test "$(git -C "$source" rev-parse --is-shallow-repository)" = true
test "$(git -C "$source" rev-parse HEAD)" = "$revision"
test "$(git -C "$source" rev-parse "refs/tags/$tag^{commit}")" = "$revision"
test -z "$(git -C "$source" status --porcelain)"

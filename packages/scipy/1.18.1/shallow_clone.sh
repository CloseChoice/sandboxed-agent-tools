#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
source="$here/src/scipy"
tag=v1.18.1
revision=e4e854eaa8f18d807cd3496028e257e36caa93cc
if [ ! -e "$source" ]; then
    git clone --depth 1 --branch "$tag" https://github.com/scipy/scipy.git "$source"
fi
test "$(git -C "$source" rev-parse --is-shallow-repository)" = true
test "$(git -C "$source" rev-parse HEAD)" = "$revision"
test "$(git -C "$source" rev-parse "refs/tags/$tag^{commit}")" = "$revision"
test -z "$(git -C "$source" status --porcelain)"

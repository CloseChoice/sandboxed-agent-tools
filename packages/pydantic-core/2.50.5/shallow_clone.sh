#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
source="$here/src/pydantic-core"
tag=v2.14.4
revision=1642a816171707dd8c58da6fff8061a59348402c
if [ ! -e "$source" ]; then
    git clone --depth 1 --branch "$tag" https://github.com/pydantic/pydantic.git "$source"
fi
test "$(git -C "$source" rev-parse --is-shallow-repository)" = true
test "$(git -C "$source" rev-parse HEAD)" = "$revision"
test "$(git -C "$source" rev-parse "refs/tags/$tag^{commit}")" = "$revision"
test -z "$(git -C "$source" status --porcelain)"

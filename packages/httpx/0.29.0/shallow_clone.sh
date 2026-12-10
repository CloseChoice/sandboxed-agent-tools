#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
source="$here/src/httpx"
tag=0.29.0
revision=c894c553dbbc6ecc25843d9ea8159a1e826f01d3
if [ ! -e "$source" ]; then
    git clone --depth 1 --branch "$tag" https://github.com/encode/httpx.git "$source"
fi
test "$(git -C "$source" rev-parse --is-shallow-repository)" = true
test "$(git -C "$source" rev-parse HEAD)" = "$revision"
test "$(git -C "$source" rev-parse "refs/tags/$tag^{commit}")" = "$revision"
test -z "$(git -C "$source" status --porcelain)"

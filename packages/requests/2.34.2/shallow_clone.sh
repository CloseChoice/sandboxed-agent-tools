#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
source="$here/src/requests"
tag=v2.34.2
revision=6e83187b8feb273ed4c6cdab5efd8d54901dfab3
if [ ! -e "$source" ]; then
    git clone --depth 1 --branch "$tag" https://github.com/psf/requests.git "$source"
fi
test "$(git -C "$source" rev-parse --is-shallow-repository)" = true
test "$(git -C "$source" rev-parse HEAD)" = "$revision"
test "$(git -C "$source" rev-parse "refs/tags/$tag^{commit}")" = "$revision"
test -z "$(git -C "$source" status --porcelain)"

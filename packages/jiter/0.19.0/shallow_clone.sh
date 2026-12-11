#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
source="$here/src/jiter"
tag=v0.19.0
revision=ffaf768d349a16b9323d69db038ca4df802c8285
if [ ! -e "$source" ]; then
    git clone --depth 1 --branch "$tag" https://github.com/pydantic/jiter.git "$source"
fi
test "$(git -C "$source" rev-parse --is-shallow-repository)" = true
test "$(git -C "$source" rev-parse HEAD)" = "$revision"
test "$(git -C "$source" rev-parse "refs/tags/$tag^{commit}")" = "$revision"
test -z "$(git -C "$source" status --porcelain)"

#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
source="$here/src/litellm"
tag=v1.113.1
revision=b257ce835f4d3fc73fdc7e6a0f6691262a57ca72
if [ ! -e "$source" ]; then
    git clone --depth 1 --branch "$tag" https://github.com/BerriAI/litellm.git "$source"
fi
test "$(git -C "$source" rev-parse --is-shallow-repository)" = true
test "$(git -C "$source" rev-parse HEAD)" = "$revision"
test "$(git -C "$source" rev-parse "refs/tags/$tag^{commit}")" = "$revision"
test -z "$(git -C "$source" status --porcelain)"

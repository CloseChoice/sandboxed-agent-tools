#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
source="$here/src/pyarrow"
tag=apache-arrow-26.0.1
revision=9e5d6978e9acf372cc989aaaf94e863fe8582c90
if [ ! -e "$source" ]; then
    git clone --depth 1 --branch "$tag" https://github.com/apache/arrow.git "$source"
fi
test "$(git -C "$source" rev-parse --is-shallow-repository)" = true
test "$(git -C "$source" rev-parse HEAD)" = "$revision"
test "$(git -C "$source" rev-parse "refs/tags/$tag^{commit}")" = "$revision"
test -z "$(git -C "$source" status --porcelain)"

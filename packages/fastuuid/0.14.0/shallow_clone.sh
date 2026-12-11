#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
source="$here/src/fastuuid"
tag=0.14.0
revision=0abe2ffab8add1114f74ae8122b21512495e179e
if [ ! -e "$source" ]; then
    git clone --depth 1 --branch "$tag" https://github.com/thedrow/fastuuid.git "$source"
fi
test "$(git -C "$source" rev-parse --is-shallow-repository)" = true
test "$(git -C "$source" rev-parse HEAD)" = "$revision"
test "$(git -C "$source" rev-parse "refs/tags/$tag^{commit}")" = "$revision"
test -z "$(git -C "$source" status --porcelain)"

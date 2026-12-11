#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
source="$here/src/rpds-py"
tag=v2026.9.1
revision=fc7a1853152f23ee056c07fc97bb2a63557553ed
if [ ! -e "$source" ]; then
    git clone --depth 1 --branch "$tag" https://github.com/crate-py/rpds.git "$source"
fi
test "$(git -C "$source" rev-parse --is-shallow-repository)" = true
test "$(git -C "$source" rev-parse HEAD)" = "$revision"
test "$(git -C "$source" rev-parse "refs/tags/$tag^{commit}")" = "$revision"
test -z "$(git -C "$source" status --porcelain)"

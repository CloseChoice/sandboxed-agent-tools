#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
source="$here/src/kiwisolver"
tag=1.5.1
revision=166899b656d8caa3b2444f5ab2464e55a50b9554
if [ ! -e "$source" ]; then
    git clone --depth 1 --branch "$tag" https://github.com/nucleic/kiwi.git "$source"
fi
test "$(git -C "$source" rev-parse --is-shallow-repository)" = true
test "$(git -C "$source" rev-parse HEAD)" = "$revision"
test "$(git -C "$source" rev-parse "refs/tags/$tag^{commit}")" = "$revision"
test -z "$(git -C "$source" status --porcelain)"

#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
source="$here/src/pandas"
tag=v3.1.2
revision=c00460c6f8607524c07f0b506fb232256e1dded2
if [ ! -e "$source" ]; then
    git clone --depth 1 --branch "$tag" https://github.com/pandas-dev/pandas.git "$source"
fi
test "$(git -C "$source" rev-parse --is-shallow-repository)" = true
test "$(git -C "$source" rev-parse HEAD)" = "$revision"
test "$(git -C "$source" rev-parse "refs/tags/$tag^{commit}")" = "$revision"
test -z "$(git -C "$source" status --porcelain)"

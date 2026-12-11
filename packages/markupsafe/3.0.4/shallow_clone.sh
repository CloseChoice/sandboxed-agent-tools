#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
source="$here/src/markupsafe"
tag=3.0.4
revision=ece26078ec168ebac69f02877238e68d4b376c91
if [ ! -e "$source" ]; then
    git clone --depth 1 --branch "$tag" https://github.com/pallets/markupsafe.git "$source"
fi
test "$(git -C "$source" rev-parse --is-shallow-repository)" = true
test "$(git -C "$source" rev-parse HEAD)" = "$revision"
test "$(git -C "$source" rev-parse "refs/tags/$tag^{commit}")" = "$revision"
test -z "$(git -C "$source" status --porcelain)"

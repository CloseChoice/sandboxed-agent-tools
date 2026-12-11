#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
source="$here/src/pyyaml"
tag=6.0.4
revision=575f0e87bcc3b95f4df8da4aaddb0bef4e4553fc
if [ ! -e "$source" ]; then
    git clone --depth 1 --branch "$tag" https://github.com/yaml/pyyaml.git "$source"
fi
test "$(git -C "$source" rev-parse --is-shallow-repository)" = true
test "$(git -C "$source" rev-parse HEAD)" = "$revision"
test "$(git -C "$source" rev-parse "refs/tags/$tag^{commit}")" = "$revision"
test -z "$(git -C "$source" status --porcelain)"

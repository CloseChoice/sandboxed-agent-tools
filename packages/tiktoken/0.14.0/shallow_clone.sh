#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
source="$here/src/tiktoken"
tag=0.14.0
revision=4e71bbe0c078468e00fefbf94b39849389f346e5
if [ ! -e "$source" ]; then
    git clone --depth 1 --branch "$tag" https://github.com/openai/tiktoken.git "$source"
fi
test "$(git -C "$source" rev-parse --is-shallow-repository)" = true
test "$(git -C "$source" rev-parse HEAD)" = "$revision"
test "$(git -C "$source" rev-parse "refs/tags/$tag^{commit}")" = "$revision"
test -z "$(git -C "$source" status --porcelain)"

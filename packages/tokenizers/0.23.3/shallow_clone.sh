#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
source="$here/src/tokenizers"
tag=v0.23.3
revision=301277072263fb3830eb66eec7e47adadf76f1dc
if [ ! -e "$source" ]; then
    git clone --depth 1 --branch "$tag" https://github.com/huggingface/tokenizers.git "$source"
fi
test "$(git -C "$source" rev-parse --is-shallow-repository)" = true
test "$(git -C "$source" rev-parse HEAD)" = "$revision"
test "$(git -C "$source" rev-parse "refs/tags/$tag^{commit}")" = "$revision"
test -z "$(git -C "$source" status --porcelain)"

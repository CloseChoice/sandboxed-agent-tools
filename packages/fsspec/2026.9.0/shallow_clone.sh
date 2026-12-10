#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
source="$here/src/fsspec"
tag=2026.9.0
revision=0f76baaae4a227b085b18e8469e6cc1792a95ade
if [ ! -e "$source" ]; then
    git clone --depth 1 --branch "$tag" https://github.com/fsspec/filesystem_spec.git "$source"
fi
test "$(git -C "$source" rev-parse --is-shallow-repository)" = true
test "$(git -C "$source" rev-parse HEAD)" = "$revision"
test "$(git -C "$source" rev-parse "refs/tags/$tag^{commit}")" = "$revision"
test -z "$(git -C "$source" status --porcelain)"

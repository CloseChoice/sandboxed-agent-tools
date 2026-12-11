#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
source="$here/src/regex"
tag=2026.12.10
revision=a8b727e6ade374db771c0aa3d7e53325f8e7934a
if [ ! -e "$source" ]; then
    git clone --depth 1 --branch "$tag" https://github.com/mrabarnett/mrab-regex.git "$source"
fi
test "$(git -C "$source" rev-parse --is-shallow-repository)" = true
test "$(git -C "$source" rev-parse HEAD)" = "$revision"
test "$(git -C "$source" rev-parse "refs/tags/$tag^{commit}")" = "$revision"
test -z "$(git -C "$source" status --porcelain)"

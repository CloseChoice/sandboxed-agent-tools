#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
source="$here/src/pytest"
if [ ! -e "$source" ]; then
    git clone --depth 1 --branch 8.4.2 https://github.com/pytest-dev/pytest.git "$source"
fi
test "$(git -C "$source" rev-parse --is-shallow-repository)" = true
test "$(git -C "$source" rev-parse HEAD)" = bfae4224fd554d3d7f2c277a4cc092b6ec6af3ae
test "$(git -C "$source" rev-parse 'refs/tags/8.4.2^{commit}')" = bfae4224fd554d3d7f2c277a4cc092b6ec6af3ae
test -z "$(git -C "$source" status --porcelain)"

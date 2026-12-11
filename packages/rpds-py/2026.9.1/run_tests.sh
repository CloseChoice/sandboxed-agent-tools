#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec "$here/../../litellm/1.113.1/run_tests.sh" "rpds-py==2026.9.1" "$@"

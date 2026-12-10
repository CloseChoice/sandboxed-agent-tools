#!/bin/sh
set -eu
# Keep the recipe's src/numpy layout, checking out the guest's exact release tag.
version=${1:?usage: shallow_clone.sh INSTALLED_NUMPY_VERSION [DESTINATION]}
destination=${2:-src/numpy}
tag="v$version"
git clone --depth 1 --single-branch --branch "$tag" https://github.com/numpy/numpy.git "$destination"
test "$(git -C "$destination" rev-parse HEAD)" = "$(git -C "$destination" rev-parse "refs/tags/$tag^{commit}")"
test "$(git -C "$destination" rev-parse --is-shallow-repository)" = true

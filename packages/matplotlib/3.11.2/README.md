# Matplotlib 3.11.2

From the repository root on Ubuntu with CPython 3.14, Git, Ninja,
pkg-config, Rust, a release build of SAT, and WASI SDK 34.0.

```sh
export WASI_SDK_PATH=/path/to/wasi-sdk-34.0
packages/cross/build_componentizer_exceptions.sh
export SAT_COMPONENTIZE_PY="$PWD/sat/target/componentizer-exceptions/builder/bin/componentize-py"
packages/matplotlib/3.11.2/build_environment.sh
packages/matplotlib/3.11.2/run_tests.sh
```

Build the [NumPy](../../numpy/2.5.5/recipe.toml),
[ContourPy](../../contourpy/1.4.0/README.md),
[kiwisolver](../../kiwisolver/1.5.1/README.md), and
[Pillow](../../pillow/13.0.0/README.md) artifacts before installing the test
environment. The runner mounts the packaged font data and tests the pinned
upstream checkout. See the [limitations](limitations.md) and [upstream results](testresults.md).

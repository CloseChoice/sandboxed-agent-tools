# PyArrow 26.0.1

From the repository root on Ubuntu with CPython 3.14, Git, CMake 4.1 or later,
Ninja, Rust, a release build of SAT, and WASI SDK 34.0. Build
`packages/numpy/2.5.5/package.wasm` first.

```sh
export WASI_SDK_PATH=/path/to/wasi-sdk-34.0
packages/cross/build_componentizer_exceptions.sh
export SAT_COMPONENTIZE_PY="$PWD/sat/target/componentizer-exceptions/builder/bin/componentize-py"
packages/pyarrow/26.0.1/build_environment.sh
packages/pyarrow/26.0.1/run_tests.sh
```

The build verifies the pinned Arrow source checkout and packages the compiled
Python modules and their WASI shared library into one PyArrow artifact.

See the [limitations](limitations.md) and [upstream results](testresults.md).

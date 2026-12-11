# SciPy 1.18.1

From the repository root on Ubuntu with CPython 3.14, Git, Make, pkg-config,
Ninja, Rust, a release build of SAT, and WASI SDK 34.0. Build the NumPy
2.5.5 artifact first.

```sh
export WASI_SDK_PATH=/path/to/wasi-sdk-34.0
packages/cross/build_componentizer_exceptions.sh
export SAT_COMPONENTIZE_PY="$PWD/sat/target/componentizer-exceptions/builder/bin/componentize-py"
packages/scipy/1.18.1/build_environment.sh
packages/scipy/1.18.1/run_tests.sh
```

The recipe builds a single-threaded OpenBLAS with C LAPACK before building
SciPy. The test runner fetches the pinned upstream tag and prints the log
path. See the [limitations](limitations.md) and [upstream results](testresults.md).

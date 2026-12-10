# Pillow 13.0.0

From the repository root on Ubuntu with CPython 3.14, Git, CMake, Ninja,
a recent Rust toolchain, a release build of SAT and WASI SDK 34.0.

```sh
export WASI_SDK_PATH=/path/to/wasi-sdk-34.0
packages/cross/build_componentizer_exceptions.sh
export SAT_COMPONENTIZE_PY="$PWD/sat/target/componentizer-exceptions/builder/bin/componentize-py"
packages/pillow/13.0.0/build_environment.sh
packages/pillow/13.0.0/run_tests.sh
```

The recipe builds Pillow, zlib and libjpeg-turbo from pinned archives.
The test runner fetches the pinned upstream tag and prints the log path.
See the [limitations](limitations.md) and [upstream results](testresults.md).

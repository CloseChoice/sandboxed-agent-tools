# ContourPy 1.4.0

From the repository root with CPython 3.14, Git, Make, pkg-config, a host
C compiler, a release build of SAT, and `WASI_SDK_PATH` pointing to WASI
SDK 34.0. Build `packages/numpy/2.5.5/package.wasm` first.
Use the exception-enabled componentizer to assemble the environment.

```sh
packages/cross/build_componentizer_exceptions.sh
export SAT_COMPONENTIZE_PY="$PWD/sat/target/componentizer-exceptions/builder/bin/componentize-py"
packages/contourpy/1.4.0/build_environment.sh
packages/contourpy/1.4.0/run_tests.sh
```

See the [limitations](limitations.md) and [upstream results](testresults.md).

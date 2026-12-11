# kiwisolver 1.5.1
From the repository root with Git, Rust, CPython 3.14 with pip and venv, a
host C compiler, Make, and `WASI_SDK_PATH` pointing to WASI SDK 34.0:
```sh
cargo build --release --locked --manifest-path sat/Cargo.toml
packages/cross/build_componentizer_exceptions.sh
export SAT_COMPONENTIZE_PY="$PWD/sat/target/componentizer-exceptions/builder/bin/componentize-py"
packages/kiwisolver/1.5.1/build_environment.sh
packages/kiwisolver/1.5.1/run_tests.sh
```
The build produces a separate WASI extension artifact for Matplotlib.
See the [limitations](limitations.md) and [upstream results](testresults.md).

# Requests 2.34.2
From the repository root with Git, Rust, and Python 3.11+ with pip and venv:
```sh
cargo build --release --locked --manifest-path sat/Cargo.toml
packages/requests/2.34.2/build_environment.sh
packages/requests/2.34.2/run_tests.sh
```
The wheel recipe builds `package.wasm`. The two pin lists describe the runtime
and test environment. See the [limitations](limitations.md) and
[upstream results](testresults.md).

# HTTPX 0.29.0
From the repository root with Git, Rust, and Python 3.11+ with pip and venv:
```sh
cargo build --release --locked --manifest-path sat/Cargo.toml
packages/httpx/0.29.0/build_environment.sh
packages/httpx/0.29.0/run_tests.sh
```
The wheel and its patched dependencies build separate artifacts. See the [limitations](limitations.md)
and [test status](testresults.md).

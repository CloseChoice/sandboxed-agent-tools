# Requests 2.34.2
Set up the [CPython TLS build tools](../../sat-cpython-ssl/3.14.0/README.md)
through the `SAT_COMPONENTIZE_PY` export. From the repository root:
```sh
cargo build --release --locked --manifest-path sat/Cargo.toml
packages/requests/2.34.2/build_environment.sh
packages/requests/2.34.2/run_tests.sh
python3 packages/requests/2.34.2/test_https.py
```
The scripts build the pinned Requests wheel as `package.wasm`, register
`requests-tests`, and test the pinned upstream checkout and a local HTTPS
fixture. See [limitations](limitations.md) and [test results](testresults.md).

```sh
SAT_HOME="$PWD/sat/target/recipe-runs/requests-2.34.2/registry" \
  sat/target/release/sat python-venv remove --name requests-tests
```

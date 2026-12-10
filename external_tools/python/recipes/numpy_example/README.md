# Reproduce the NumPy v2.5.5 test run

From the repository root, run the following with Git, Python 3.14 with venv and
pip, GNU Make, a host C compiler, and WASI SDK 34.0 installed.
`build_environment.sh` builds the packages and uses `sat python-venv install`
to register `upstream-tests` in `test-registry/`.

```sh
cargo build --release --locked --manifest-path sat/Cargo.toml
cd external_tools/python/recipes/numpy_example
export WASI_SDK_PATH=/absolute/path/to/wasi-sdk-34.0
./build_environment.sh
./run_tests.sh
```

With the artifacts already in `catalog/`, use
`./build_environment.sh --install-only` to recreate the SAT environment.

- `shallow_clone.sh` checks out the pinned tag into `src/numpy`.
- `recipe.py` applies `patches/` to a build copy and writes the NumPy and test package artifacts. The dependency manifest records NumPy’s runtime requirements.
- `run_tests.sh` calls `run_tests.py` to run upstream pytest against the checkout and save logs under `sat/target/numpy-example/`.
- [`testresults.md`](testresults.md) summarizes the reference run.

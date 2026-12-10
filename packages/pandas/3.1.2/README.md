# pandas 3.1.2
From the repository root with the [native build prerequisites](BUILD.md):
```sh
cargo build --release --locked --manifest-path sat/Cargo.toml
packages/pandas/3.1.2/build_environment.sh
packages/pandas/3.1.2/run_tests.sh
```
The build installs the separately built pandas, NumPy, dateutil, and tzdata
artifacts into a SAT venv and adds pytest. Use `--install-only` if those four
artifacts already exist. The runner uses a writable copy of the exact upstream
test checkout inside the invocation's scratch directory.

See [limitations](limitations.md) and [upstream results](testresults.md).

Use `PYTEST_TIMEOUT=75 python3 packages/pandas/3.1.2/run_shards.py` to run
the upstream tests in independent groups with the documented doctest workaround.

# WASI limitations

This build enables the core Arrow library, Compute, IPC, CSV, JSON, Feather,
and local filesystem bindings. It omits Parquet, Dataset, Flight, ORC, cloud
backends, and optional RE2 and utf8proc kernels.

Run `PYTEST_MODULE=test_array.py ./run_tests.sh` to isolate a test file when
a native exception or a timeout stops the suite. Pytest uses Python stream
capture because file-descriptor capture needs `/dev/null`.

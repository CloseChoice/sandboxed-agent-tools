# WASI limitations

The full property-test run reached the runner's deadline in `test_hex`. The upstream benchmark fixture requires CPU-info support through `_ctypes`, which is unavailable in this guest. Use `./run_tests.sh -k 'test_uuid4 and not benchmark'` for a short regression check.

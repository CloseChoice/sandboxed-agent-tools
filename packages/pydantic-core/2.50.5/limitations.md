# WASI limitations

Deep recursion through a Python serializer callback can exhaust the Wasm stack. Set `PYTEST_SCOPE=pydantic-core/tests/validators/test_int.py` to rerun the verified integer validator suite.

# WASI limitations
The built extension solves constraints. Paths that throw a native C++
exception can trap the SAT guest. Use `PYTEST_MODULE=test_constraint.py`
with `run_tests.sh` to isolate a test module.

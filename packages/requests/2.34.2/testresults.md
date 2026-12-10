# Requests 2.34.2 upstream results
The checkout is tag `v2.34.2`, commit
`6e83187b8feb273ed4c6cdab5efd8d54901dfab3`. SAT installed the wheel artifact
with pytest 8.4.2 in CPython 3.14 on WASI SDK 34. The installed package prepared
a request with query parameters in a separate check.

The full pytest run stopped in `tests/conftest.py`: importing `http.server`
fell through to the legacy `BaseHTTPServer` import. A diagnostic run with
`--noconftest` recorded **31 passed and 5 collection errors**. The errors
included missing `ssl`, `pickle`, and `unittest.mock`.

[Full attempt](../../../sat/target/recipe-runs/requests-2.34.2/pytest-cwd.log) ·
[Diagnostic retry](../../../sat/target/recipe-runs/requests-2.34.2/pytest-noconftest.log) ·
[Installation log](../../../sat/target/recipe-runs/requests-2.34.2/install.log)

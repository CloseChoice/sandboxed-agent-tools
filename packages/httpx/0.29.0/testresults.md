# HTTPX 0.29.0 upstream results
The checkout is tag `0.29.0`, commit
`c894c553dbbc6ecc25843d9ea8159a1e826f01d3`. SAT installed the separate HTTPX,
AnyIO and httpcore artifacts into CPython 3.14 on WASI SDK 34. HTTPX
`MockTransport` returned a JSON response inside the guest.

The unpatched dependencies blocked componentization at `_ssl`. With the
patched dependencies, the full pytest run stopped in `tests/conftest.py` at
the missing `asyncio` module. A diagnostic retry without the fixtures and
pytest plugin autoload recorded **266 passed, 145 failed, and 48 errors**.
Failures included missing `ssl`, unavailable fixtures and optional
dependencies, and missing standard-library imports such as `pickle`.

[Install](../../../sat/target/recipe-runs/httpx-0.29.0/install-metadata-guard.log) ·
[Full attempt](../../../sat/target/recipe-runs/httpx-0.29.0/run.4CH4rtjJ/pytest-output.txt) ·
[Diagnostic retry](../../../sat/target/recipe-runs/httpx-0.29.0/run.cD0WhSV3/pytest-output.txt)

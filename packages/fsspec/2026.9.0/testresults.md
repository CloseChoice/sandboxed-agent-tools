# fsspec 2026.9.0 upstream results

The checkout is tag `2026.9.0` at commit
`0f76baaae4a227b085b18e8469e6cc1792a95ade`. SAT installed the patched
artifact and passed an in-memory filesystem round trip.

The full pytest run stopped in `conftest.py` at the missing
`http.server`. With `--noconftest`, the run recorded **14 passed, 25 failed,
7 skipped, and 22 errors**. Failures included unavailable async socket and
thread operations, and missing modules such as `multiprocessing`,
`pickle`, and `unittest.mock`.

[Install](../../../sat/target/recipe-runs/fsspec-2026.9.0/install-patched.log) ·
[Full attempt](../../../sat/target/recipe-runs/fsspec-2026.9.0/pytest-patched.log) ·
[Fixture-free retry](../../../sat/target/recipe-runs/fsspec-2026.9.0/pytest-noconftest.log)

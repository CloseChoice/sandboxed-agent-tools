# PyArrow 26.0.1 upstream results

The standalone PyArrow artifact installed in SAT with NumPy 2.5.5 and pytest
8.4.2 under CPython 3.14 and WASI SDK 34.0. Tests used tag
`apache-arrow-26.0.1`, commit `9e5d6978e9acf372cc989aaaf94e863fe8582c90`.
Compute, CSV, JSON, and IPC round trips passed in a single guest invocation.

The full pytest run reached its 180-second host deadline. Independent runs
against 56 upstream files recorded **1,609 passed, 128 failed, 1,359 skipped,
and 30 errors** in the files that reported totals. The interchange conversion
file reached its 50-second deadline. Two timestamp-related files trapped on
a C++ exception in `TimestampScalar.__repr__`.

- Missing optional functionality caused skips for Parquet, Dataset, Flight,
  and other disabled Arrow features. Compute failures included regex and
  Unicode kernels that need RE2 or utf8proc.
- Some files required unavailable stdlib modules (`bz2`, `ctypes`, and
  `multiprocessing`), NumPy's lazy `_generator` extension, or timezone data.
  Socket tests lacked the required permissions and subprocess tests hit
  WASI's process limitation.
- 51 JSON test failures came from a pytest hook looking for the `trace`
  option after the runner disabled the debugger. The JSON smoke test passed.

[Smoke test](../../../sat/target/recipe-runs/pyarrow-26.0.1/smoke.log) ·
[Full attempt](../../../sat/target/recipe-runs/pyarrow-26.0.1/run.fXAEkfYx/pytest-output.txt) ·
[Module results](../../../sat/target/recipe-runs/pyarrow-26.0.1/per-file/results.md)

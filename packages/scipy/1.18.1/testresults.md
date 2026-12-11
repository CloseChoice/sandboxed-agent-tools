# SciPy 1.18.1 upstream results

The standalone SciPy artifact was built with CPython 3.14, WASI SDK 34.0,
and single-threaded OpenBLAS 0.3.34 with C LAPACK. OpenBLAS passed a
whole-archive link check with zero signature mismatches. SAT installed the
separate SciPy and NumPy artifacts and solved a linear system with the
expected solution `[2, 3]`. A sparse CSR matrix also round-tripped to
its expected dense values.

The upstream checkout was tag `v1.18.1`, commit
`e4e854eaa8f18d807cd3496028e257e36caa93cc`. The full suite stopped while
loading `scipy/conftest.py` because `multiprocessing` is unavailable.

A retry across eight linear-algebra files with
`--noconftest -o filterwarnings=` recorded **1,065 passed, 167 skipped,
1 xfailed and 3 collection errors**. The errors involved
`multiprocessing` and the lazy native modules `_ckdtree` and `_uarray`.
The warnings override lets tests proceed when the disabled JUnit
plugin leaves an unrecognized configuration setting.

[Build log](../../../sat/target/recipe-runs/scipy-1.18.1/standalone-build-ctypes.log) ·
[Linear solve](../../../sat/target/recipe-runs/scipy-1.18.1/smoke-standalone.log) ·
[Sparse matrix](../../../sat/target/recipe-runs/scipy-1.18.1/smoke-sparse-retry.log) ·
[Full attempt](../../../sat/target/recipe-runs/scipy-1.18.1/run.pnGAY6t5/pytest-output.txt) ·
[Linear-algebra files](../../../sat/target/recipe-runs/scipy-1.18.1/linalg-retry-warnings/results.md)

The earlier CPython 3.15 scientific profile reached the full-suite deadline
without a summary. Its upstream `linalg/tests/test_basic.py` run reported
**3,647 passed and 2 skipped**.
[Profile linear algebra](../../../sat/target/recipe-runs/scipy-1.18.1/profile-upstream-path.log)

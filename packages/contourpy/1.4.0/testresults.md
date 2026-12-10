# ContourPy 1.4.0 upstream results

SAT built and installed the standalone ContourPy artifact with NumPy 2.5.5
and pytest 8.4.2 under CPython 3.14 and WASI SDK 34.0. Tests ran against tag
`v1.4.0`, commit `ae4126a0ff3e853f538a95a2911171952e8aacff`. A serial
contour smoke test returned two segments.

The full suite hit a C++ exception in `Mpl2005ContourGenerator` and trapped
before pytest could report totals. Independent runs yielded **49 passed**
across `test_build_config.py` and `test_chunk.py`. Seven further test files
failed collection when their imports reached the missing `concurrent`
standard-library package. Earlier attempts also encountered a missing
`sysconfig`; the updated guest snapshot got past that import.

[Full attempt](../../../sat/target/recipe-runs/contourpy-1.4.0/run.HgIZsCQr/pytest-output.txt) ·
[Build config](../../../sat/target/recipe-runs/contourpy-1.4.0/run.sgKLEpWf/pytest-output.txt) ·
[Chunk tests](../../../sat/target/recipe-runs/contourpy-1.4.0/run.Hgzl8t5U/pytest-output.txt) ·
[Collection example](../../../sat/target/recipe-runs/contourpy-1.4.0/run.EU9sDm4b/pytest-output.txt)

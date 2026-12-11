# ContourPy 1.4.0 upstream results

SAT built and installed the standalone ContourPy artifact with NumPy 2.5.5
and pytest 8.4.2 under CPython 3.14 and WASI SDK 34.0. Tests ran against tag
`v1.4.0`, commit `ae4126a0ff3e853f538a95a2911171952e8aacff`.

The rebuilt extension translated an invalid 1×1 grid into Python
`ValueError`, and the same invocation then generated two serial contour
segments. The original build trapped on this input.

The full upstream rerun finished with **95 passed, 85 failed, 81 skipped
and 12 collection errors**. The test environment lacked Matplotlib and
Pillow for renderer tests and `concurrent` for several test imports.
Codebase checks also hit WASI's subprocess limitation.

[Repaired exception and serial check](../../../sat/target/recipe-runs/cxx-exception-check/probe-eh.log) ·
[Upstream rerun](../../../sat/target/recipe-runs/cxx-exception-check/contourpy/upstream.log) ·
[Original trap](../../../sat/target/recipe-runs/contourpy-1.4.0/exception-check/reproducer-corrected.log)

# Matplotlib 3.11.2 upstream results

The standalone Matplotlib artifact installed with separate NumPy, ContourPy,
kiwisolver, and Pillow artifacts under CPython 3.14 and WASI SDK 34.0. The
upstream checkout was tag `v3.11.2`, commit
`d3ca9172e392048ec242b90e8423e88d1a3000b2`. The build used the pinned
componentize-py 0.25.0 exception patch.

The full suite completed in 337.57 seconds with **5,329 passed, 168
failed, 308 skipped, 28 xfailed, and 28 errors**. Of the 28 errors, 26
occurred during collection and two during backend test setup.

- Missing `unittest.mock`, `xml.etree`, `urllib.request`, and `lxml`
  affected test collection and PDF, PostScript, and SVG tests.
- Date tests could not open the bundled timezone archive. Locale,
  subprocess, thread, and GUI-backend limitations caused other failures
  and skips.
- TeX tests could not create their cache. Seven image-comparison tests
  encountered a nested scratch directory permission error. Some numeric
  and rendering assertions also failed.

Agg raised `ValueError` for an oversized image and then created a valid
image buffer in the same SAT invocation. FreeType raised `AttributeError`
for unknown attributes and its deprecated aliases returned their values
with a warning. Both targeted upstream Agg regression tests passed.

[Full pytest output](../../../sat/target/recipe-runs/matplotlib-3.11.2/run.PKfRp3YN/pytest-output.txt) ·
[Agg regression output](../../../sat/target/recipe-runs/matplotlib-3.11.2/run.Zrl21Bd1/pytest-output.txt) ·
[Agg and FreeType smoke output](../../../sat/target/recipe-runs/matplotlib-3.11.2/retake-smoke-verified.log)

The previous build trapped in Agg. Its file-by-file runs recorded 4,847
passes, with eight files trapping and the 3D axes tests timing out.
[Previous file-by-file results](../../../sat/target/recipe-runs/matplotlib-3.11.2/per-file-scratch/results.md)

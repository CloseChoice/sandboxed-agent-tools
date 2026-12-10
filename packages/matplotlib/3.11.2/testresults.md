# Matplotlib 3.11.2 upstream results

The standalone Matplotlib artifact installed with separate NumPy, ContourPy,
kiwisolver, and Pillow artifacts under CPython 3.14 and WASI SDK 34.0. The
upstream checkout was tag `v3.11.2`, commit
`d3ca9172e392048ec242b90e8423e88d1a3000b2`. Agg rendered a 23,063-byte PNG.

The full pytest run trapped on a C++ exception in `RendererAgg`. Independent
runs covered 104 upstream files. With the longer retry of `test_figure.py`,
the files that reported totals recorded **4,847 passed, 158 failed, 266
skipped, 28 xfailed, and 28 errors**. Eight files trapped without a summary;
the 3D axes file reached its 50-second deadline.

- Collection errors included missing `unittest.mock`, `xml.etree`,
  `urllib.request`, and the optional `lxml` package.
- Tests also encountered unavailable processes and optional backends,
  locale differences, and image-comparison fixture errors.
- Creating the result-image directory before entering WASI resolved the
  nested-directory permission error from the first file-by-file run.

[PNG smoke](../../../sat/target/recipe-runs/matplotlib-3.11.2/smoke-agg.log) ·
[Full attempt](../../../sat/target/recipe-runs/matplotlib-3.11.2/run.O2IYyeor/pytest-output.txt) ·
[Module results](../../../sat/target/recipe-runs/matplotlib-3.11.2/per-file-scratch/results.md) ·
[Figure retry](../../../sat/target/recipe-runs/matplotlib-3.11.2/run.ZkOOLa50/pytest-output.txt)

The earlier CPython 3.15 scientific profile also ran the suite and reported
4,181 passed, 119 failed, 355 skipped, 18 xfailed, and 42 errors.
[Profile output](../../../sat/target/recipe-runs/matplotlib-3.11.2/profile-upstream-path.log)

# Pillow 13.0.0 upstream results

SAT installed the standalone Pillow artifact in `pillow-tests` using
CPython 3.14, WASI SDK 34.0, and the patched componentize-py 0.25.0.
The test suite came from tag `13.0.0`, commit
`293218ad059d994baf1777d882911bed6a49704a`. PNG and JPEG round trips passed.

The full upstream run finished in 37.43 seconds with **3,579 passed,
15 failed, 844 skipped, 3 xfailed and 6 collection errors**. The first
attempt stopped when the test configuration could not import `sysconfig`.
The recipe now snapshots it at startup.

- Missing `mmap`, `filecmp`, `colorsys`, `pickle` and the optional
  `fuzzers` package caused collection or test failures.
- WASI process support blocked all three command-line tests. The image
  parser lacked a PDF handler.
- Four Arrow mmap cases failed their assertions. The remaining failures
  involved JPEG truncation and XMP, empty-path handling, and saving to
  a read-only destination.

[Full pytest output](../../../sat/target/recipe-runs/pillow-13.0.0/run.cw4Tu84n/pytest-output.txt)

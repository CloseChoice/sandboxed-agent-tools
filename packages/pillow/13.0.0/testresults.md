# Pillow 13.0.0 upstream results

SAT installed the standalone Pillow artifact in `pillow-tests` using
CPython 3.14, WASI SDK 34.0, and the patched componentize-py 0.25.0.
The test suite came from tag `13.0.0`, commit
`293218ad059d994baf1777d882911bed6a49704a`. A truncated JPEG raised
`OSError`, and PNG and JPEG round trips passed in the same invocation.

The full upstream run finished in 56.44 seconds with **4,748 passed,
12 failed, 900 skipped, 3 xfailed, and 2 collection errors**. Snapshotting
`colorsys`, `filecmp`, and `pickle` let the IM, image-color, and pickle
test modules run. Adding the upstream `Tests/oss-fuzz` directory to
pytest's import path let it run those tests as well. The original run
had 3,579 passed, 15 failed, 844 skipped, 3 xfailed, and 6 collection errors.

- Missing `mmap` blocked two PDF test files. Four Arrow memory-mapping
  cases failed assertions.
- WASI process support blocked all three command-line tests. The image
  parser test failed because the PDF handler was unavailable.
- Two JPEG tests failed on buffer-size scaling and XMP output. Empty
  paths and saving to read-only destinations accounted for two failures.
- Skips include platform-specific facilities and codecs outside this
  build, such as WebP, TIFF, JPEG 2000, and AVIF.

[Full pytest output](../../../sat/target/recipe-runs/pillow-13.0.0/run.W1VEZSRG/pytest-output.txt) ·
[JPEG and PNG smoke output](../../../sat/target/recipe-runs/pillow-13.0.0/retake-smoke.log)

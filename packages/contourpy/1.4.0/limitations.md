# WASI limitations

Native argument validation raises Python exceptions when the extension is
built with the WASI SDK 34 LLVM bitcode runtimes and assembled with the
exception-enabled componentizer. A 1×1 grid passed directly to
`Mpl2005ContourGenerator` raises `ValueError`.

The test environment covers serial contours. Renderer tests require
Matplotlib and Pillow. Some upstream tests require the guest's `concurrent`
package or the ability to launch subprocesses.

Run the upstream chunk tests separately with
`PYTEST_MODULE=test_chunk.py ./run_tests.sh`.

[Upstream results and logs](testresults.md)

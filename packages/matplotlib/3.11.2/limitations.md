# WASI limitations

Use the Agg backend. The test runner mounts Matplotlib's font and style data
and gives it a writable cache. For a custom invocation, set
`MATPLOTLIBDATA` to the guest path of the mounted `matplotlib/mpl-data`
folder and `MPLCONFIGDIR` to a granted scratch directory before importing
`pyplot`.

C++ exception handling requires WASI SDK 34 and the pinned componentizer
patch. The recipe links the SDK's exception runtime into each extension
and lets pybind11 translate exceptions locally. FreeType's deprecated
attribute aliases are available. Use
`PYTEST_SCOPE=lib/matplotlib/tests/test_ticker.py ./run_tests.sh` to rerun an
upstream file independently.

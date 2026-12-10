# WASI limitations

Use the Agg backend. The test runner mounts Matplotlib's font and style data
and gives it a writable cache. For a custom invocation, set
`MATPLOTLIBDATA` to the guest path of the mounted `matplotlib/mpl-data`
folder and `MPLCONFIGDIR` to a granted scratch directory before importing
`pyplot`.

C++ exceptions in Agg and FreeType can trap the guest. The WASI build omits
FreeType's deprecated attribute aliases. Use
`PYTEST_SCOPE=lib/matplotlib/tests/test_ticker.py ./run_tests.sh` to rerun an
upstream file independently.

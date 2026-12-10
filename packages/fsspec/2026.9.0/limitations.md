# WASI limitations

The recipe keeps fsspec's pure-Python byte slicing available when
`ctypes` is missing. Network test fixtures need `http.server`, and the
async event loop needs socket operations the guest lacks. Pass
`--noconftest` to `run_tests.sh` to collect tests without the fixture module.

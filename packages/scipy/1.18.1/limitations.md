# WASI limitations

This recipe uses single-threaded OpenBLAS and C LAPACK. The test-only
`scipy.special._test_internal` extension requires floating-point rounding
modes unavailable in WASI. The guest has no `_ctypes` extension.

```sh
PYTEST_MODULE=linalg/tests/test_blas.py ./run_tests.sh --noconftest -o filterwarnings=
```

This runs the upstream BLAS file independently of the multiprocessing fixture.

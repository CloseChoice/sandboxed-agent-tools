The SciPy WASI patches, ABI shims and header maps come from
the Apache-2.0 [wasi-python port](https://github.com/ClayGendron/wasi-python/tree/f9bf6782691a0d8fb040c5a85d600d410d06ae8a).
See [LICENSE.wasi-python](LICENSE.wasi-python).

This recipe keeps the LAPACK ABI shims and drops the port's static-build
Python entry-point renames. The floating-point and ctypes patches are local.

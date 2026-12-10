# Build NumPy 1.26.0b1 for SAT from source

Run these commands from the repository root on a build host with Git, a POSIX shell, GNU Make, a host C toolchain, and Python 3.14 with venv and pip. The driver downloads the SDK from GitHub, the two source trees and NumPy’s submodules from GitHub, and the host build wheels from PyPI. Choose a new work directory with several GiB free and a path without spaces.

```sh
work="$PWD/sat/target/numpy-source-build"
python3.14 packages/numpy/1.26.0b1/build_from_source.py "$work" --jobs 4
```

The driver generates the target Python headers, sysconfig data and shared library from CPython, then uses the WASI compiler to build NumPy’s extensions. BLAS and LAPACK discovery are disabled so NumPy uses its bundled linear algebra implementation. The resulting `$work/numpy-wasi.tar.gz` contains the installation tree. The generated catalog at `$work/packages` contains the SAT `numpy/1.26.0b1/package.wasm`, a recipe with the local archive’s SHA-256, license notices, and the generic wheel pins. The release-download recipe in the repository has its own checksum.

## Install and check the rebuilt package

```sh
cargo build --locked --manifest-path sat/Cargo.toml
export SAT_HOME="$work/registry"
sat/target/debug/sat python-venv install 'numpy==1.26.0b1,idna==3.10' \
  --packages-dir "$work/packages" --name numpy-source-demo
sat/target/debug/sat numpy-source-demo /smoke.py -- --read "$PWD/packages/smoke.py::/smoke.py"
```

The smoke test checks the WASI platform, NumPy’s version, array operations, a dot product, a determinant, and idna. Successful output ends with `wasi 1.26.0b1 3 xn--bcher-kva.de`.

## Inputs and attribution

Credit for the original NumPy WASI port goes to Joel Dice and the `dicej/wasi-wheels` contributors. Git history for its NumPy build script also credits Chris Dickinson and Jacob Lee. The `v0.0.2` release tree provides no redistribution license for its build scripts. This repository’s driver implements the build independently. It retrieves NumPy, the CPython fork and the WASI SDK directly. [Original port at the release commit](https://github.com/dicej/wasi-wheels/tree/459eed5098b53e7c2e455ed65b3dc9ef63a21863)

| Input | Exact version used |
|---|---|
| NumPy | [v1.26.0b1 at `7bc18034031f32e5d03bb646c472dabd1623e9d5`](https://github.com/numpy/numpy/tree/7bc18034031f32e5d03bb646c472dabd1623e9d5) and the submodule revisions recorded in that tree |
| Target CPython | [Joel Dice’s CPython fork at `267f0e225186719674344c06ccc3aab68b621ee1`](https://github.com/dicej/cpython/tree/267f0e225186719674344c06ccc3aab68b621ee1), based on Python 3.14.0rc3 |
| Compiler and sysroot | [WASI SDK 27.0](https://github.com/WebAssembly/wasi-sdk/releases/tag/wasi-sdk-27), with per-archive SHA-256 verification |
| Host build tools | Cython 3.0.12 and setuptools 71.1.0, installed into an isolated host venv |

The NumPy checkout retains its BSD license and bundled-library notices. The CPython fork retains its own license. [NumPy license](https://github.com/numpy/numpy/blob/7bc18034031f32e5d03bb646c472dabd1623e9d5/LICENSE.txt) · [CPython license](https://github.com/dicej/cpython/blob/267f0e225186719674344c06ccc3aab68b621ee1/LICENSE)

# Build the pandas packages for SAT

Run from the repository root on a Linux build host with CPython 3.14, Git,
GNU Make, Bash, a host C compiler, and an extracted WASI SDK 34.0. Set
`WASI_SDK_PATH` to the SDK root (the directory with `VERSION` and `bin/clang`).
The four recipes use SHA-256-pinned PyPI downloads. The native recipes also
fetch a digest-pinned snapshot of Joel Dice’s CPython fork to generate target
headers and sysconfig. The host NumPy wheel supplies build tools and Cython
declarations. The pandas C compiler uses headers from the WASI NumPy artifact.

```sh
python3.14 -m venv .venv-wasi-build
. .venv-wasi-build/bin/activate
python -m pip install -r packages/cross/requirements.txt
python packages/build.py packages/numpy/2.5.5/recipe.toml
python packages/build.py packages/python-dateutil/4.0.0/recipe.toml
python packages/build.py packages/tzdata/2026.6/recipe.toml
python packages/build.py packages/pandas/3.1.2/recipe.toml
```

Each version directory receives a `package.wasm`, its `package.wasm.sha256`
and a `<name>_<version>_dependencies.toml` with the upstream requirement ranges
and environment markers. The marker expressions preserve optional extras.
NumPy and pandas contain compiled WASI extensions. The other two packages
embed their upstream universal wheels unchanged, including the timezone data.
Use `--source /path/to/distribution` to reuse a downloaded sdist or wheel.

Use a release build of SAT for the first install. Wasmtime compiles the pandas
component during registration and caches the result for later runs.

```sh
cargo build --release --locked --manifest-path sat/Cargo.toml
sat/target/release/sat python-venv install 'pandas==3.1.2' --packages-dir "$PWD/packages" --name pandas-demo
sat/target/release/sat pandas-demo /smoke.py -- --read "$PWD/packages/pandas/3.1.2/smoke.py::/smoke.py"
```

The port targets single-threaded WASI. NumPy uses its bundled linear algebra
implementation. Pandas runs the CSV parser on one worker by default. Memory-mapped
I/O and ctypes-based raw-pointer interchange require facilities missing from the
guest. A native C++ exception traps the guest. The recipes preserve the
distribution metadata and upstream license files inside each wheel.

[WASI SDK 34](https://github.com/WebAssembly/wasi-sdk/releases/tag/wasi-sdk-34) ·
[Target CPython source](https://github.com/dicej/cpython/tree/0e13686da8bb881b059d35e23c32bcd2e6440099)

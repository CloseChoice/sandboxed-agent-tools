# NumPy v2.5.5 in SAT

This example pins NumPy v2.5.5 to Git commit
`afcbc6d21a88a7b59c5bfe115198e24ed51b3dae`. The build copies the shallow
checkout and applies the WASI patch to the copy. Pytest reads the original
checkout.

From the repository root, build the release SAT host:

```sh
cargo build --release --locked --manifest-path sat/Cargo.toml
cd external_tools/python/recipes/numpy_example
```

The native build uses Python 3.14 with venv and pip, GNU Make, a host C compiler,
Git, and WASI SDK 34.0. Set `WASI_SDK_PATH` to the extracted SDK directory. Set
`BUILD_PYTHON` if Python 3.14 is installed under another name. The shared SAT
cross-build helpers verify a pinned CPython source archive and generate the WASI
headers from it. The NumPy source and its Meson submodule come from the tagged
checkout.

```sh
export WASI_SDK_PATH=/absolute/path/to/wasi-sdk-34.0
./shallow_clone.sh v2.5.5
./build_environment.sh --jobs 4
./run_tests.sh
```

The source checkout stays in `src/numpy`. The build writes `package.wasm`,
`numpy_2.5.5.wasm` with identical bytes, their SHA-256 files, and
`numpy_2.5.5_dependencies.toml`. SAT installs from `catalog/`, which holds one
artifact per package, including pytest, Hypothesis, and their pinned pure-Python
dependencies.

The build script installs the named SAT environment `upstream-tests` in this
example’s `test-registry/`. Use `./build_environment.sh --install-only` to
register it again from the existing artifacts. `run_tests.sh` uses that
installed environment.
Set `SAT_BINARY` to select an existing compatible release host. The runner
attempts each tracked NumPy test module in a separate guest, mounts the tagged tree
read-only, and saves raw pytest and SAT output under the repository’s `sat/target/numpy-example/`. Its
nonzero exit status indicates that at least one group failed or was interrupted.
Each run writes a Markdown index with links to the raw logs. The manually
reviewed `testresults.md` summarizes the reference run.

[WASI SDK 34.0 release](https://github.com/WebAssembly/wasi-sdk/releases/tag/wasi-sdk-34)

# Build a SAT Python environment

See [recipe authoring instructions](instructions.md) to add a package.

For the local package folder, build the NumPy artifact once from the repository root.
The recipe verifies a pinned upstream WASI port containing NumPy 1.26.0b1's CPython
3.14 extensions. The other example package, idna 3.10, comes from a pure-Python wheel.
The recipe builder uses Python 3.11+ and the installer uses host Python with pip.

To compile the NumPy extensions locally, follow the [NumPy source build](numpy/1.26.0b1/BUILD.md).
It creates a separate package catalog from the pinned NumPy and CPython source trees.

```sh
cargo build --locked --manifest-path sat/Cargo.toml
python3 packages/build.py packages/numpy/1.26.0b1/recipe.toml
export SAT_PYTHON_PACKAGES="$PWD/packages"
sat/target/debug/sat python-venv install 'numpy==1.26.0b1,idna==3.10' --name demo
sat/target/debug/sat demo -c 'import numpy as np, idna; print(np.arange(3).sum(), idna.encode("bücher.de"))'
```

`--packages-dir PATH` overrides `SAT_PYTHON_PACKAGES` for one install. Pass exact
pins separated by commas or spaces. Each pin, including a transitive dependency,
uses `NAME/VERSION/package.wasm` when available. `generic.txt` lists the exact
versions SAT may fetch as universal wheels, one per line. A purely Python package
needs only an entry there. The installer evaluates dependency markers for the WASI
guest. If several local versions match a dependency, pin the desired version.

For pandas 3.1.2, build four separate artifacts using the [pandas recipes](pandas/3.1.2/BUILD.md). Installing the pandas pin resolves NumPy, python-dateutil and tzdata from the local folder.

The local artifact is a data-only Wasm module with a `sat.python.wheel.v1` custom
section holding a `cp314-cp314-wasm32_wasi` wheel or a universal Python wheel. The environment builder links
the packaged extensions into a shared interpreter and snapshots Python sources
and package data for lazy imports. Once generated, the local folder can be copied
to another machine running the same builder. Rebuild the artifact with
`--source /path/to/numpy-wasi.tar.gz` to reuse a downloaded input.

Local-folder installs default to public PyPI. For a custom index, or the original
wheel-only workflow without a package folder, configure `SAT_HOME/python-registries.toml`:

```toml
[registries.pypi]
index_url = "https://pypi.org/simple"

[registries.anaconda]
index_url = "https://pypi.anaconda.org/conda-forge/simple"

[registries.company]
index_url_env = "SAT_JFROG_PYPI_URL"
```

The environment variable can contain the complete authenticated HTTPS index URL;
it is read by the host-side download step only. Do not put passwords directly in
the TOML file. Install requirements by passing package specifiers:

```sh
sat python-venv install 'requests==2.32.3' --name python_requests
sat python-venv install 'idna==3.10' --registry company --name python_idna
sat python_requests -c 'import requests; print(requests.__version__)'
```

SAT downloads universal wheels only (`py3-none-any`), installs their files into a
fresh temporary tree, provisions the pinned `componentize-py` 0.25.0 builder in
`SAT_HOME/.cache/python-build-tools` on first use, then runs it. The builder
pre-initializes the Python guest under Wasmtime with the temporary app and package
paths mapped in. Package imports and `.pth` startup hooks therefore run in that
WASI guest; no registry credentials or network are passed to it. SAT validates
the produced component with its normal package loader, registers it under `SAT_HOME/tools/`, and removes
the temporary tree on success or failure. `SAT_BUILD_TMP` selects the temporary
directory; `SAT_PYTHON_BUILD_TIMEOUT_SECS` sets the per-process limit (default
600 seconds); `SAT_COMPONENTIZE_PY` can point to a separately installed pinned
componentize-py 0.25.0 builder. SAT bootstraps its default builder from public
PyPI using an isolated Python environment, without passing package-index
credentials to that bootstrap. The componentize-py version is pinned, but its
transitive Python dependencies are currently resolved by pip at bootstrap time
and are not locked by hashes; those dependencies also run in the host build
process and belong to its trusted supply chain. A host Python 3 installation
with `pip` and `venv` is required; SAT uses it for wheel handling and builder
provisioning, but does not execute the installed package code with host Python.
The generated tool also embeds Python's deny-HTTP policy, so `--allow-http` does
not grant network access to installed packages.

This first implementation intentionally rejects direct package URLs and pip
options, and does not build source distributions or native extensions. It does
not run PEP 517 build backends. It mitigates startup payloads such as malicious
`.pth` files by executing them in the componentizer's WASI initialization guest,
but it does not make the package safe to run: the generated component remains
untrusted and needs narrow runtime grants. Wheel resolution/download still occurs
on the host, so the configured registry is trusted to serve the selected wheel
files. **The pinned componentizer itself currently runs as a host process.** It
receives a clean environment and the staged venv path, but still has the host
user's operating-system authority. A vulnerability in the componentizer or its
host-side dependencies could therefore compromise the host; moving the builder
inside an outer WASI sandbox is a future hardening step. The WASI
pre-initialization is resource-limited by a process timeout, but
SAT does not yet enforce a build memory or disk quota. It caches completed builds
by tool name, sorted requirement strings, registry identity and downloaded wheel
hashes; it still resolves/downloads wheels before checking that cache.

For the tagged NumPy and pytest workflow, see the [NumPy example](../external_tools/python/recipes/numpy_example/README.md).

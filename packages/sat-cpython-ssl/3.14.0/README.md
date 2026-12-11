# CPython 3.14 TLS on WASI

From the repository root on Ubuntu with CPython 3.14, Git, Make, Perl,
OpenSSL, Rust, and WASI SDK 34.0.

```sh
export WASI_SDK_PATH=/path/to/wasi-sdk-34.0
python3.14 -m venv sat/target/wasi-ssl/build-python
sat/target/wasi-ssl/build-python/bin/python -m pip install wheel==0.45.1
export SAT_BUILD_PYTHON="$PWD/sat/target/wasi-ssl/build-python/bin/python"

cargo build --manifest-path sat/Cargo.toml --release --locked
packages/cross/build_componentizer_exceptions.sh
export SAT_COMPONENTIZE_PY="$PWD/sat/target/componentizer-exceptions/builder/bin/componentize-py"

packages/sat-cpython-ssl/3.14.0/build_environment.sh
python3 packages/sat-cpython-ssl/3.14.0/test_tls.py
```

The recipe builds CPython's `_ssl` and matching `ssl.py` against
OpenSSL 3.5.10. It installs the optional package into `python-tls` and
writes a reusable `package.wasm` next to the recipe. It checks both source
archives against pinned SHA-256 digests and includes their upstream licenses.

```sh
export SAT_HOME="$PWD/sat/target/wasi-ssl/registry"
sat/target/release/sat python-tls -c 'import ssl; print(ssl.OPENSSL_VERSION)'
```

Pass `-- --allow-tcp 127.0.0.1:8443` to grant an exact outbound TCP
destination. For IPv6, use brackets around the address. For verified TLS
with a private CA, also grant read access to that CA file and load it with
`SSLContext.load_verify_locations()`.
See [limitations.md](limitations.md) and [testresults.md](testresults.md).

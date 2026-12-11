# LiteLLM 1.113.1 dependencies

From the repository root on Ubuntu with CPython 3.14 and `wheel`, Git,
Make, Perl, OpenSSL, a release build of SAT, and WASI SDK 34.0. Rust recipes use Rust 1.98.1
with `rust-src`.

```sh
export WASI_SDK_PATH=/path/to/wasi-sdk-34.0
rustup component add rust-src --toolchain 1.98.1
packages/cross/build_componentizer_exceptions.sh
export SAT_COMPONENTIZE_PY="$PWD/sat/target/componentizer-exceptions/builder/bin/componentize-py"

packages/litellm/1.113.1/build_environment.sh
python3 packages/litellm/1.113.1/test_https.py
packages/litellm/1.113.1/run_tests.sh fastuuid==0.14.0
packages/litellm/1.113.1/run_tests.sh regex==2026.12.10
```

Pass `--rebuild` to rebuild local artifacts. The build script accepts an
optional comma-separated set of exact pins after that flag.
With no argument it installs the entire dependency environment, including
[native SSL](../../sat-cpython-ssl/3.14.0/README.md). The HTTPS runner creates
a TLS server on loopback and passes each client the exact TCP endpoint and
the fixture's CA certificate. See
[testresults.md](testresults.md) for the install status and test output.
The runner creates a writable scratch directory and prints the log paths.

The pins cover LiteLLM's base SDK on WASI CPython 3.14. The proxy extras
are outside this dependency set. See [direct-dependencies.txt](direct-dependencies.txt)
for the SDK's own requirements. SAT resolves the exact universal wheel pins from
`generic.txt`. Each pin in `source-builds.txt` has its own recipe under
`packages/<name>/<version>/` and can be passed to `run_tests.sh`.

After testing, remove the environment using the registry printed below.

```sh
export SAT_HOME="$PWD/sat/target/recipe-runs/litellm-1.113.1/registry"
sat python-venv remove --name litellm-dependency-tests
```

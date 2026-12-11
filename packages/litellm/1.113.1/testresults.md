# LiteLLM 1.113.1 dependency test results

## SDK source build

The recipe shallow-cloned tag `v1.113.1` at commit
`b257ce835f4d3fc73fdc7e6a0f6691262a57ca72` and used the upstream
`Cargo.lock`. The bridge failed to compile for `wasm32-wasip2`.
Tokio 1.53.0 rejects the required feature set on WASM. The recipe overrides
`rustls-native-certs` 0.8.4 with the vendored WASI fix while retaining the
upstream lockfile. A check with Tokio's unstable WASM features compiled the
certificate loader and then failed in `google-cloud-auth` on
`tokio::process`.

A WASI Preview 2 test under Wasmtime passed five checks covering no
configured CA roots, an explicitly granted PEM file, a colon-separated
directory list, and denied access to a CA file and directory.

The loopback HTTPS fixture accepted an authenticated chat completion request
from the host. The SDK test inside SAT remains blocked by the Rust build,
and the recipe has yet to produce a LiteLLM `package.wasm`.

[WASI recipe build](../../../sat/target/recipe-runs/litellm-1.113.1/native-bridge/sdk-build-with-certs.log) ·
[CA loader checks](../../../sat/target/recipe-runs/litellm-1.113.1/native-bridge/cert-probe.log) ·
[Unstable Tokio diagnostic](../../../sat/target/recipe-runs/litellm-1.113.1/native-bridge/bridge-with-certs-check.log) ·
[Host fixture](../../../sat/target/recipe-runs/litellm-1.113.1/native-bridge/fixture.log)

## Dependency build

SAT installed all 58 pinned SDK dependencies with CPython 3.14 and
WASI SDK 34.0. This run rebuilt the nine source artifacts, the patched
AnyIO, fsspec, and httpcore wheels, and the native OpenSSL package.
The remaining dependencies came from pinned universal wheels.

[Source build status](../../../sat/target/recipe-runs/litellm-1.113.1/ssl-rerun.kq0uEE9x/build-status.txt) · [Environment install](../../../sat/target/recipe-runs/litellm-1.113.1/ssl-rerun.kq0uEE9x/install.log)

## HTTPS flows

The fixture used a generated certificate and one loopback port. Each
client received the exact endpoint through `--allow-tcp` and read access
to the fixture certificate. The request without a grant was denied.

| Flow | Result |
| --- | --- |
| Boto3 S3 | Signed ListBuckets request and parsed XML response passed |
| Botocore | HTTPS GET and JSON response passed |
| HTTPX2 | HTTPS GET and JSON response passed |
| Hugging Face Hub | Authenticated whoami call passed |
| OpenAI | Authenticated models-list call passed |
| aiohttp | The event loop stopped before connecting. Its socket-pair fallback tried to open a listener. |

[HTTPS and grant-check output](../../../sat/target/recipe-runs/litellm-1.113.1/ssl-rerun.kq0uEE9x/https.log)

## Upstream suites

The full source-package suites each had a 120-second deadline.

| Recipe | Result | Log |
| --- | --- | --- |
| FastUUID | Timed out in Hypothesis's UUID hex case. [UUID4 check](../../../sat/target/recipe-runs/litellm-1.113.1/fastuuid/run.aSMh39Nn/pytest-output.txt) passed. | [Output](../../../sat/target/recipe-runs/litellm-1.113.1/fastuuid/run.92hFwCXX/pytest-output.txt) |
| Jiter | 34 passed. The parallel parsing test failed on thread creation. | [Output](../../../sat/target/recipe-runs/litellm-1.113.1/jiter/run.foCpUYRw/pytest-output.txt) |
| MarkupSafe | 78 passed, 1 failed, 1 skipped. The failure removes the snapshotted C extension and tries to import it again. | [Output](../../../sat/target/recipe-runs/litellm-1.113.1/markupsafe/run.MAiAUgO8/pytest-output.txt) |
| Pydantic Core | The recursive serializer exhausted the WASM stack. [Integer validator suite](../../../sat/target/recipe-runs/litellm-1.113.1/pydantic-core/run.VanUQAGs/pytest-output.txt) passed all 239 tests. | [Output](../../../sat/target/recipe-runs/litellm-1.113.1/pydantic-core/run.czYGa9W3/pytest-output.txt) |
| PyYAML | 4 passed and 1 collection error for the optional C loader. The [legacy suite](../../../sat/target/recipe-runs/litellm-1.113.1/pyyaml/run.VqD345eK/legacy-output.txt) reported 1,283 cases with no failures or errors. | [Output](../../../sat/target/recipe-runs/litellm-1.113.1/pyyaml/run.VqD345eK/pytest-output.txt) |
| regex | 104 passed. The shared-iterator test failed on thread creation. | [Output](../../../sat/target/recipe-runs/litellm-1.113.1/regex/run.SvFjv9sI/unittest-output.txt) |
| RPDS | 132 passed. | [Output](../../../sat/target/recipe-runs/litellm-1.113.1/rpds-py/run.Jg6t8ofi/pytest-output.txt) |
| tiktoken | Timed out during randomized byte encoding. The [diagnostic run](../../../sat/target/recipe-runs/litellm-1.113.1/tiktoken/run.69KXUPhE/pytest-output.txt) had 17 passed, 4 failed, and 12 deselected. The failures needed threads or subprocesses. | [Output](../../../sat/target/recipe-runs/litellm-1.113.1/tiktoken/run.0dMcMFUn/pytest-output.txt) |
| Tokenizers | 117 passed, 4 failed, 2 skipped, and 34 errors. Most errors came from the Hub fixture's working-directory assertion. Other issues involved optional dependencies, threads, and remote assets. | [Output](../../../sat/target/recipe-runs/litellm-1.113.1/tokenizers/run.hLjDME82/pytest-output.txt) |

Earlier wheel-only import checks covered 41 dependencies across several SAT environments. [Wheel import log](../../../sat/target/recipe-runs/litellm-1.113.1/pure-patched-imports.log)

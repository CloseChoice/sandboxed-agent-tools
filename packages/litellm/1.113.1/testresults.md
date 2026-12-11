# LiteLLM 1.113.1 dependency test results

The base SDK has 21 direct and 58 total runtime dependencies on CPython
3.14 WASI. The pins came from the PyPI release metadata and were checked
against SAT's target markers. The Hugging Face Hub requirement for
`hf-xet` applies to x86-64 and ARM64, so it is absent on `wasm32`.
[Upstream dependency ranges](https://github.com/BerriAI/litellm/blob/v1.113.1/pyproject.toml#L11-L42)

All nine source recipes produced separate `package.wasm` artifacts. The
other 49 pins have universal wheels. The existing WASI wheel patches for
AnyIO, fsspec, and httpcore were reused at their pinned versions.

| Source recipe | Upstream test result |
| --- | --- |
| [FastUUID](../../fastuuid/0.14.0/testresults.md) | Full run timed out. Targeted UUID4 test passed. |
| [Jiter](../../jiter/0.19.0/testresults.md) | 34 passed, 1 failed |
| [MarkupSafe](../../markupsafe/3.0.4/testresults.md) | 78 passed, 1 failed, 1 skipped |
| [Pydantic Core](../../pydantic-core/2.50.5/testresults.md) | Full run trapped in recursive serialization. 239 integer tests passed. |
| [PyYAML](../../pyyaml/6.0.4/testresults.md) | 4 passed, 1 collection error. Legacy runner reported 1,283 cases without failures or errors. |
| [regex](../../regex/2026.12.10/testresults.md) | 104 passed, 1 error |
| [RPDS](../../rpds-py/2026.9.1/testresults.md) | 132 passed |
| [tiktoken](../../tiktoken/0.14.0/testresults.md) | Full run timed out. Diagnostic run had 17 passed, 4 failed, 12 deselected. |
| [Tokenizers](../../tokenizers/0.23.3/testresults.md) | 77 passed, 3 failed, 2 skipped, 12 collection errors |

A 37-package environment imported every package, including 35 universal
wheel dependencies and the MarkupSafe and PyYAML artifacts.
Separate checks exercised aiohttp, the three JSON Schema packages,
Pydantic, and Pydantic Settings. These are import and smoke checks for the
universal wheels.

The original dependency environment failed during componentization.
Botocore expects the `ssl` module in urllib3. Separate installs of
HTTPX2 and Hugging Face Hub failed on missing `_ssl`. The LiteLLM
package itself was outside this build.

[Full install](../../../sat/target/recipe-runs/litellm-1.113.1/install-full-dependencies.log) ·
[Wheel imports](../../../sat/target/recipe-runs/litellm-1.113.1/pure-patched-imports.log) ·
[JSON Schema](../../../sat/target/recipe-runs/litellm-1.113.1/jsonschema-probe.log) ·
[aiohttp](../../../sat/target/recipe-runs/litellm-1.113.1/aiohttp-probe.log) ·
[Pydantic and tiktoken](../../../sat/target/recipe-runs/litellm-1.113.1/native-smoke.log) ·
[HTTPX2 install](../../../sat/target/recipe-runs/litellm-1.113.1/httpx2-network-install.log) ·
[Hub install](../../../sat/target/recipe-runs/litellm-1.113.1/huggingface-hub-network-install.log)

A later build with the optional native SSL package installed all 58
dependencies and imported Botocore's HTTPS transport, HTTPX2, Hugging Face
Hub, and OpenAI in the guest.
[TLS recipe verification](../../sat-cpython-ssl/3.14.0/testresults.md)

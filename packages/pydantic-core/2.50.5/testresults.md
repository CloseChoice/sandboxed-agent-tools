# pydantic-core 2.50.5 upstream results

The upstream checkout is tag `v2.14.4`, commit `1642a816171707dd8c58da6fff8061a59348402c`. SAT ran its suite on CPython 3.14 and WASI SDK 34.0.

The checkout's `pydantic-core/Cargo.toml` identifies core version 2.50.5. The full run trapped in `test_recursive_call` while a Python serializer repeatedly called back into Rust. The isolated integer validator suite passed **239 tests**. Pydantic and Pydantic Settings also passed a model-validation smoke test.

[pydantic core tracked](../../../sat/target/recipe-runs/litellm-1.113.1/pydantic-core/run.E7zgwqZC/pytest-output.txt) · [pydantic core targeted](../../../sat/target/recipe-runs/litellm-1.113.1/pydantic-core/run.lOcDOJEO/pytest-output.txt) · [native-smoke.log](../../../sat/target/recipe-runs/litellm-1.113.1/native-smoke.log)

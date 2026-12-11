# jiter 0.19.0 upstream results

The upstream checkout is tag `v0.19.0`, commit `ffaf768d349a16b9323d69db038ca4df802c8285`. SAT ran its suite on CPython 3.14 and WASI SDK 34.0.

**34 passed, 1 failed.** The parallel parsing test tried to start a thread. The other upstream cases covered JSON parsing, numeric conversion, error handling, and cache behavior.

[jiter verified](../../../sat/target/recipe-runs/litellm-1.113.1/jiter/run.fucA9hmN/pytest-output.txt)

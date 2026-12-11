# regex 2026.12.10 upstream results

The upstream checkout is tag `2026.12.10`, commit `a8b727e6ade374db771c0aa3d7e53325f8e7934a`. SAT ran its suite on CPython 3.14 and WASI SDK 34.0.

The upstream unittest suite completed with **104 passed and 1 error**. The shared-iterator test tried to start threads. Before the C callback signatures were corrected, WASM trapped in descriptor and no-argument method dispatch.

[unittest-output.txt](../../../sat/target/recipe-runs/litellm-1.113.1/regex/run.QeoEFE74/unittest-output.txt)

# markupsafe 3.0.4 upstream results

The upstream checkout is tag `3.0.4`, commit `ece26078ec168ebac69f02877238e68d4b376c91`. SAT ran its suite on CPython 3.14 and WASI SDK 34.0.

**78 passed, 1 failed, 1 skipped.** The C extension loaded and passed its escaping and unescaping tests. The failure removes the extension from `sys.modules` and then tries to load a fresh module instance, which the component snapshot does not recreate.

[pytest-output.txt](../../../sat/target/recipe-runs/litellm-1.113.1/markupsafe/run.aBqQxKjk/pytest-output.txt)

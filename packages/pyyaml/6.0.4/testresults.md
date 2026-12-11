# pyyaml 6.0.4 upstream results

The upstream checkout is tag `6.0.4`, commit `575f0e87bcc3b95f4df8da4aaddb0bef4e4553fc`. SAT ran its suite on CPython 3.14 and WASI SDK 34.0.

The modern pytest files reported **4 passed and 1 collection error**. The LibYAML recursion tests require `CLoader`. The legacy runner recorded **1,283 cases without failures or errors**, including 12 fixtures it marked skipped.

[pytest-output.txt](../../../sat/target/recipe-runs/litellm-1.113.1/pyyaml/run.yrKYKpNw/pytest-output.txt) · [legacy-output.txt](../../../sat/target/recipe-runs/litellm-1.113.1/pyyaml/run.yrKYKpNw/legacy-output.txt)

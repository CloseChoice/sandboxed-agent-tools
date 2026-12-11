# tokenizers 0.23.3 upstream results

The upstream checkout is tag `v0.23.3`, commit `301277072263fb3830eb66eec7e47adadf76f1dc`. SAT ran its suite on CPython 3.14 and WASI SDK 34.0.

**77 passed, 3 failed, 2 skipped, and 12 collection errors.** The failures tried to start threads. Collection errors involved missing multiprocessing, NumPy, datasets, and Hugging Face Hub. A local WordLevel tokenizer passed single and batch encode smoke checks.

[tokenizers final](../../../sat/target/recipe-runs/litellm-1.113.1/tokenizers/run.FZTqYUyt/pytest-output.txt) · [tokenizers-probe.log](../../../sat/target/recipe-runs/litellm-1.113.1/tokenizers-probe.log)

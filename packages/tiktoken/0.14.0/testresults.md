# tiktoken 0.14.0 upstream results

The upstream checkout is tag `0.14.0`, commit `4e71bbe0c078468e00fefbf94b39849389f346e5`. SAT ran its suite on CPython 3.14 and WASI SDK 34.0.

The full suite hit the deadline during the randomized r50k byte-encoding test. A diagnostic run omitting property tests and two large cases recorded **17 passed, 4 failed, and 12 deselected**. Two failures required threads, and two required subprocesses. All three targeted public-encoding and offset checks passed.

[tiktoken final](../../../sat/target/recipe-runs/litellm-1.113.1/tiktoken/run.mqpBAfVw/pytest-output.txt) · [tiktoken diagnostic](../../../sat/target/recipe-runs/litellm-1.113.1/tiktoken/run.J5GYiYS7/pytest-output.txt) · [tiktoken public](../../../sat/target/recipe-runs/litellm-1.113.1/tiktoken/run.KBEuk1tc/pytest-output.txt)

# NumPy v2.5.5 upstream WASI test results

On December 10, 2026, SAT attempted all **180 tracked NumPy test modules** from
the shallow v2.5.5 checkout at
`afcbc6d21a88a7b59c5bfe115198e24ed51b3dae`. The environment used the NumPy
artifact built from that checkout and pytest 8.4.2 installed from its own
`package.wasm`. Each module ran in a separate guest.

| Recorded outcome | Count |
| --- | ---: |
| Passed | 10,061 |
| Failed | 426 |
| Skipped | 1,401 |
| Expected failure | 13 |
| Unexpected pass | 1 |

Pytest completed successfully in 65 modules. Two collected no runnable tests.
Another 109 returned failures or errors, and four stopped with an internal
`MemoryError`. Pytest summaries reported 75 errors separately from test
failures. The counts above include results emitted before an internal error.

## Failure groups

Counts refer to test modules. A module can appear in more than one group.

| Cause | Observed effects |
| --- | --- |
| Missing standard-library modules | `secrets` appeared in 54 modules, often while importing `numpy.random`. `fileinput` appeared in 35, mostly through `numpy.f2py`. Other missing imports included `_ast_unparse`, `ctypes`, `mmap`, and `pydoc`. |
| Processes and threads | The CPU feature tests attempted subprocess creation and received “WASI does not support processes.” Other modules hit missing `multiprocessing` or `concurrent.futures.thread` imports. |
| Guest memory | 13 modules reported `MemoryError` or NumPy allocation errors. The test guest shares SAT’s 64 MiB linear-memory limit with CPython and its extensions. One test attempted a 95.4 MiB array allocation. |
| Filesystem assumptions | A test attempted to open `/dev/null`, which was absent from the guest. The checkout itself was mounted read-only and pytest temporary files were directed to a writable test directory. |
| Downstream assertions | The public API test reported that `numpy.f2py` and `numpy.random` could not be imported. Their import errors point to the missing modules above. |

[Per-module pytest and SAT output](../../../../sat/target/numpy-example/20261210-204000-568922/modules.md) ·
[Suite progress log](../../../../sat/target/numpy-example/upstream-suite.log) ·
[Clone, build, and registration logs](../../../../sat/target/numpy-example/setup/)

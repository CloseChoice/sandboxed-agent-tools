# pytest 8.4.2 upstream tests on SAT

The test runner used the shallow checkout of tag `8.4.2` at
`bfae4224fd554d3d7f2c277a4cc092b6ec6af3ae`. The reference guest used CPython
3.14.0 on WASI, built with componentize-py 0.25.0 rebuilt against WASI SDK 34.0.
The `pytest-suite` environment included the pinned [test dependencies](test-requirements.txt).
Adding setuptools 80.9.0 stopped componentization because its vendored
`platformdirs` calls `os.getuid()`.

The runner attempted the upstream `testing/` modules individually, with a
20-second timeout per module. It used Python-level capture, plain assertions,
the upstream `pytester` plugin, a read-only source checkout, and a writable
temporary directory per module. Plugin autoload, debugging, faulthandler, and
the cache provider were disabled.

| Run | Passed | Failed | Skipped | Xfailed | Errors | Raw output |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Initial run, 70 summaries from 73 modules | 1,018 | 1,417 | 98 | 7 | 32 | [All modules](../../../sat/target/pytest-8.4.2/run.kHbej669/modules.md) |
| `testing/code/test_excinfo.py` retry | 155 | 19 | 11 | 0 | 0 | [Retry](../../../sat/target/pytest-8.4.2/run.nlazcpaO/modules.md) |
| `testing/python/fixtures.py` retry | 12 | 189 | 2 | 1 | 0 | [Retry](../../../sat/target/pytest-8.4.2/run.rjFPu3KL/modules.md) |
| `testing/test_terminal.py` retry | 34 | 143 | 8 | 0 | 24 | [Retry](../../../sat/target/pytest-8.4.2/run.rdxPo02I/modules.md) |
| **Combined** | **1,219** | **1,768** | **119** | **8** | **56** | |

Three modules hit the initial timeout. The fixtures and terminal modules
completed with a 60-second allowance. The exception-info retry deselected two
tests that call `queue.Queue().get(timeout=0.001)`. One timed out when run
individually. These two cases are outside the totals.

## Failure groups

| Area | Observed behavior |
| --- | --- |
| File descriptor capture | Nested `pytester` sessions often default to FD capture and fail opening `/dev/null`. A separate run of `testing/test_stash.py` with `--capture=fd` and an empty file mounted at `/dev/null` [passed](../../../sat/target/pytest-8.4.2/fd-alias-retry.log). |
| Subprocesses and terminals | Tests that spawn Python for end-to-end CLI or terminal checks encounter `OSError: [Errno 58] wasi does not support processes`. |
| Guest filesystem operations | Some filesystem tests encounter `PermissionError: [Errno 63]` while handling directories or symlinks under the scratch mount. Other tests expect log and cache paths they cannot open. |
| Python modules and APIs | Collection or execution fails in some modules when imports such as `multiprocessing`, `doctest`, or `pickle` are unavailable. Tests depending on setuptools also lack that dependency. |
| Test harness and output expectations | Some tests require specific traceback, debugger, or terminal output. Nested runs that exit early also produce secondary errors such as `Pytest terminal summary report not found`. |

See [reproduction commands](README.md) and [workarounds](limitations.md).

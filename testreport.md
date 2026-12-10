# NumPy v1.26.0b1 upstream pytest report for SAT

On 2026-12-10, SAT attempted all **193 test modules** in NumPy’s tagged package source. Pytest recorded **22,015 distinct collected test IDs** in the WASI guest. **20,401 passed**, **68 failed during the test call**, and **6 had a setup or teardown error**. The first collection attempts encountered errors or traps in 56 modules.

## Results

| Outcome | Distinct test IDs |
|---|---:|
| Passed | 20,401 |
| Failed | 68 |
| Fixture error | 6 |
| Skipped | 1,467 |
| Expected failure | 26 |
| Unexpected pass | 1 |
| Interrupted | 46 |
| No outcome or start recorded | 0 |
| **Total** | **22,015** |

## Collection failures

| First observed blocker | Modules | Example from the tag | Explanation |
|---|---:|---|---|
| `fileinput` | 28 | `numpy/f2py/tests/test_abstract_interface.py` | The upstream f2py parser imports this Python standard-library module. It is missing from this component. |
| `distutils` | 15 | `numpy/distutils/tests/test_build_ext.py` | The legacy numpy.distutils suite imports distutils, which is absent from the guest’s CPython 3.14 environment. |
| `ctypes` | 4 | `numpy/core/tests/test_casting_unittests.py` | The guest has neither ctypes nor its native _ctypes extension. |
| `MemoryError` | 3 | `numpy/core/tests/test_multiarray.py` | Collection exhausted guest memory before pytest could execute the affected tests. |
| `WebAssembly indirect call type mismatch` | 1 | `numpy/core/tests/test_arraymethod.py` | Wasmtime trapped during collection of the module. The trace identifies the trap class but leaves its source-level cause open. |
| `_ast_unparse` | 1 | `numpy/core/tests/test_scalar_methods.py` | The AST unparser needs this standard-library helper, which is missing from the snapshot. |
| `code` | 1 | `numpy/core/tests/test_scalarprint.py` | A module-scope import reaches the standard-library code module, which is missing from the snapshot. |
| `mmap` | 1 | `numpy/core/tests/test_memmap.py` | The memory-mapped array tests require the mmap module, which the guest does not provide. |
| `multiprocessing` | 1 | `numpy/lib/tests/test_io.py` | The I/O tests import multiprocessing at module scope. A guest probe also found no _multiprocessing extension or os.fork. |
| `pytest.PytestRemovedIn9Warning` | 1 | `numpy/typing/tests/test_typing.py` | pytest 8.4.2 warns about a mark on a fixture. The upstream warning policy promotes it to a collection error. |

## Failures and interrupted tests

* **Missing processes and file-descriptor operations.** CPU-feature tests launch a child interpreter with changed environment variables. The guest’s `subprocess` raised `OSError: [Errno 58] wasi does not support processes.` The separate `multiprocessing` import failure occurred during collection of `test_io.py`. Long-double `fromfile` and `tofile` tests raised `OSError: [Errno 58] Not supported` with writable scratch space. Some also raised teardown errors when pytest treated unclosed-file warnings as errors.
* **Memory.** The random-generator Dirichlet test attempted a 458 MiB allocation in a 64 MiB guest. An einsum test failed to allocate 35.2 MiB with the interpreter already resident. All seven pytest internal-error traces included `MemoryError` in the progress hook, so some attempts ended while recording results. Both fuzz tests interrupted by SAT’s execution deadline passed in isolated guests.
* **WebAssembly traps.** Of the 46 collected cases that never returned a pytest result, 44 hit an indirect-call type mismatch. Examples include pickling an array-memory exception and a custom dtype. The other two exhausted the Wasm call stack while testing self-referential and circular object arrays. One further indirect-call trap occurred while collecting `test_arraymethod.py`, before it produced test IDs.
* **Runtime behavior and API differences.** DLPack reference-count checks failed, and the warnings test encountered an AST `Constant` without the expected `s` attribute. Public-API checks found that `numpy.f2py` could not be imported and `numpy.ctypeslib.as_ctypes_type` was unavailable. The array-API entry-point test received `None` where a filesystem path was required. Those assertions identify the observed differences. Their underlying causes are unresolved.

Across all module, resume and isolated invocations, SAT recorded the following host errors.

| SAT diagnostic | Exit | Invocations |
|---|---:|---:|
| WebAssembly indirect call type mismatch | 1 | 45 |
| SAT execution deadline | 1 | 2 |
| WebAssembly call stack exhausted | 1 | 2 |

Of 251 invocations, 7 returned pytest internal-error status 3. The appendix preserves their tracebacks.

## Source and environment

Both the original `demo` and the test-enabled `numpy-pytest` component reported NumPy `1.26.0b1` and Git revision `7bc18034031f32e5d03bb646c472dabd1623e9d5`. The recipe shallow-cloned the matching tag from NumPy. Git reported one commit of history, a clean checkout, and the same commit when resolving `v1.26.0b1^{commit}`. [Upstream tag](https://github.com/numpy/numpy/tree/v1.26.0b1)

The manifest contains the 193 Git-tracked Python files under `numpy/` matching pytest’s `test_*.py` or `*_test.py` patterns. Pytest received absolute paths under the read-only checkout at `/upstream`, including its `pytest.ini`. The runner checked the origin of `numpy.conftest` at session start and compared each collected item’s module filename with its tagged path. Comparing files separately showed that all 193 test modules and `numpy/conftest.py` were byte-identical to their counterparts in the installed artifact.

Pytest ran inside `numpy-pytest`, which contains the demo’s NumPy and idna plus the test dependencies. Imports and native extensions came from the built environment and its installed package files at `/1`. Every invocation had its own writable `/scratch`. The tests received no network grant.

| Component | Version |
|---|---|
| Guest CPython / target | 3.14.0 / wasm32-wasi |
| NumPy / idna | 1.26.0b1 / 3.10 |
| pytest / Hypothesis | 8.4.2 / 6.140.0 |
| pytest dependencies | iniconfig 2.1.0, packaging 25.0, pluggy 1.6.0, Pygments 2.19.2 |
| Hypothesis dependencies | attrs 25.3.0, sortedcontainers 2.4.0 |

The runner used one pytest process per module to bound the effect of guest failures. Each SAT invocation had a 64 MiB Wasm memory limit and a 30-second execution deadline. The runner resumed remaining cases in fresh guests after a mid-module interruption and retried cases interrupted by a deadline or pytest internal error individually when it had a checkpoint. The report counts each pytest node ID once across attempts. A setup or teardown error takes precedence over a recorded call outcome. Modules that stop during collection can contain an unknown number of additional cases.

Pytest used the tag’s warning policy with `--capture=sys`, `--assert=plain`, `--import-mode=importlib`, `--continue-on-collection-errors`, and `--tb=line`. The Hypothesis pytest plugin was loaded explicitly. Automatic plugin discovery, caching, debugging and faulthandler plugins were disabled.

## Reproduce

From the feature worktree, with the local NumPy artifact built and the test-enabled environment registered, run the following command. The runner queries the installed version and invokes the recipe’s shallow-clone script. Supply a fresh path for `--work`.

```bash
python3 packages/numpy/1.26.0b1/run_numpy_suite.py \
  --sat "$PWD/sat/target/debug/sat" \
  --registry "$PWD/sat/target/demo-registry" \
  --env numpy-pytest \
  --work "$PWD/sat/target/numpy-tag-rerun"
```

To reuse a checkout, pass `--source /path/to/clean/shallow/numpy`. The runner checks the installed revision, tag, checkout cleanliness and depth before executing tests. To create the companion in a fresh registry, use the same local catalog and exact package pins. [Generic package recipes](packages/generic.txt) · [NumPy recipe](packages/numpy/1.26.0b1/recipe.toml)

```bash
SAT_HOME="$PWD/sat/target/demo-registry" sat/target/debug/sat python-venv install \
  'numpy==1.26.0b1,idna==3.10,pytest==8.4.2,hypothesis==6.140.0' \
  --packages-dir packages --name numpy-pytest
```

## Captured pytest output

Each section contains the terminal output pytest flushed, including resume and isolated attempts. An interrupted guest may produce only progress dots or an empty output file. The SAT exit and last recorded checkpoint follow those attempts. The in-guest return status appears as `pytest exit code N`. The local [raw run archive](sat/target/numpy-v1.26.0b1-pytest.tar.gz) includes the manifest, source identity, per-attempt status, pytest output, failure details, SAT diagnostics and node-level checkpoints.

<details><summary>numpy/_pyinstaller/test_pyinstaller.py</summary>

**m000**

````text
ss                                                                       [100%]
2 skipped in 0.12s
pytest exit code 0
````

</details>

<details><summary>numpy/array_api/tests/test_array_object.py</summary>

**m001**

````text
........................                                                 [100%]
24 passed in 4.35s
pytest exit code 0
````

</details>

<details><summary>numpy/array_api/tests/test_creation_functions.py</summary>

**m002**

````text
..............                                                           [100%]
14 passed in 0.35s
pytest exit code 0
````

</details>

<details><summary>numpy/array_api/tests/test_data_type_functions.py</summary>

**m003**

````text
.....                                                                    [100%]
5 passed in 0.31s
pytest exit code 0
````

</details>

<details><summary>numpy/array_api/tests/test_elementwise_functions.py</summary>

**m004**

````text
..                                                                       [100%]
2 passed in 0.35s
pytest exit code 0
````

</details>

<details><summary>numpy/array_api/tests/test_indexing_functions.py</summary>

**m005**

````text
....                                                                     [100%]
4 passed in 0.20s
pytest exit code 0
````

</details>

<details><summary>numpy/array_api/tests/test_manipulation_functions.py</summary>

**m006**

````text
...                                                                      [100%]
3 passed in 0.25s
pytest exit code 0
````

</details>

<details><summary>numpy/array_api/tests/test_set_functions.py</summary>

**m007**

````text
..                                                                       [100%]
2 passed in 5.09s
pytest exit code 0
````

</details>

<details><summary>numpy/array_api/tests/test_sorting_functions.py</summary>

**m008**

````text
....                                                                     [100%]
4 passed in 0.21s
pytest exit code 0
````

</details>

<details><summary>numpy/array_api/tests/test_validation.py</summary>

**m009**

````text
...                                                                      [100%]
3 passed in 0.23s
pytest exit code 0
````

</details>

<details><summary>numpy/compat/tests/test_compat.py</summary>

**m010**

````text
.                                                                        [100%]
1 passed in 0.14s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test__exceptions.py</summary>

**m011**

````text

````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/core/tests/test__exceptions.py::TestArrayMemoryError::test_pickling`.

**m011-r001**

````text
..........                                                               [100%]
10 passed, 1 deselected in 0.21s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_abc.py</summary>

**m012**

````text
.....                                                                    [100%]
5 passed in 0.27s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_api.py</summary>

**m013**

````text
..............................................................           [100%]
62 passed in 1.21s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_argparse.py</summary>

**m014**

````text
.....                                                                    [100%]
5 passed in 0.19s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_array_coercion.py</summary>

**m015**

````text
.............................................................x.......... [ 34%]
........................................................................ [ 69%]
...................................................s............         [100%]
206 passed, 1 skipped, 1 xfailed in 0.99s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_array_interface.py</summary>

**m016**

````text
s                                                                        [100%]
1 skipped in 0.22s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_arraymethod.py</summary>

**m017**

````text

````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/core/tests/test_arraymethod.py`.

</details>

<details><summary>numpy/core/tests/test_arrayprint.py</summary>

**m018**

````text
..x............................................................          [100%]
62 passed, 1 xfailed in 5.26s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_casting_floatingpoint_errors.py</summary>

**m019**

````text
ssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssss [ 39%]
ssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssss [ 78%]
sssssssssssssssssssssssssssssssssssssss                                  [100%]
183 skipped in 0.68s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_casting_unittests.py</summary>

**m020**

````text

==================================== ERRORS ====================================
_________ ERROR collecting numpy/core/tests/test_casting_unittests.py __________
ImportError while importing test module '/upstream/numpy/core/tests/test_casting_unittests.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/core/tests/test_casting_unittests.py:13: in <module>
    import ctypes
E   ModuleNotFoundError: No module named 'ctypes'
=========================== short test summary info ============================
ERROR ../upstream/numpy/core/tests/test_casting_unittests.py
1 error in 0.46s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_conversion_utils.py</summary>

**m021**

````text
...........................                                              [100%]
27 passed in 0.32s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_cpu_dispatcher.py</summary>

**m022**

````text
.                                                                        [100%]
1 passed in 0.23s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_cpu_features.py</summary>

**m023**

````text
FFFssssssss                                                              [100%]
=================================== FAILURES ===================================
/python/subprocess.py:827: OSError: [Errno 58] wasi does not support processes.
/python/subprocess.py:827: OSError: [Errno 58] wasi does not support processes.
/python/subprocess.py:827: OSError: [Errno 58] wasi does not support processes.
=========================== short test summary info ============================
FAILED ../upstream/numpy/core/tests/test_cpu_features.py::TestEnvPrivation::test_runtime_feature_selection
FAILED ../upstream/numpy/core/tests/test_cpu_features.py::TestEnvPrivation::test_both_enable_disable_set[feature-feature]
FAILED ../upstream/numpy/core/tests/test_cpu_features.py::TestEnvPrivation::test_both_enable_disable_set[feature-same]
3 failed, 8 skipped in 0.24s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_custom_dtypes.py</summary>

**m024**

````text
.................................
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/core/tests/test_custom_dtypes.py::test_type_pickle`.

**m024-r001**

````text

````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/core/tests/test_custom_dtypes.py::test_is_numeric`.

</details>

<details><summary>numpy/core/tests/test_cython.py</summary>

**m025**

````text
ssssss                                                                   [100%]
6 skipped in 0.24s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_datetime.py</summary>

**m026**

````text
........................................................................ [ 27%]
.
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/core/tests/test_datetime.py::TestDateTime::test_pickle`.

**m026-r001**

````text
..................sss...........sss..................s..............s... [ 38%]
........................................................................ [ 77%]
.............x..........x..x..........x....                              [100%]
175 passed, 8 skipped, 74 deselected, 4 xfailed in 1.01s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_defchararray.py</summary>

**m027**

````text
........................................................................ [ 80%]
.................                                                        [100%]
89 passed in 0.56s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_deprecations.py</summary>

**m028**

````text
.s...............FF....................F...F............................ [ 58%]
...................................................                      [100%]
=================================== FAILURES ===================================
/upstream/numpy/core/tests/test_deprecations.py:329: OSError: [Errno 58] Not supported
/upstream/numpy/core/tests/test_deprecations.py:329: OSError: [Errno 58] Not supported
/1/numpy/core/_internal.py:352: AttributeError: 'NoneType' object has no attribute 'c_void_p'
/1/numpy/core/_internal.py:352: AttributeError: 'NoneType' object has no attribute 'c_void_p'
=========================== short test summary info ============================
FAILED ../upstream/numpy/core/tests/test_deprecations.py::TestFromStringAndFileInvalidData::test_deprecate_unparsable_data_file[,invalid_data]
FAILED ../upstream/numpy/core/tests/test_deprecations.py::TestFromStringAndFileInvalidData::test_deprecate_unparsable_data_file[invalid_sep]
FAILED ../upstream/numpy/core/tests/test_deprecations.py::TestCtypesGetter::test_deprecated[get_as_parameter]
FAILED ../upstream/numpy/core/tests/test_deprecations.py::TestCtypesGetter::test_not_deprecated[_as_parameter_]
4 failed, 118 passed, 1 skipped in 0.75s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_dlpack.py</summary>

**m029**

````text
F..F.......................................................              [100%]
=================================== FAILURES ===================================
/upstream/numpy/core/tests/test_dlpack.py:13: AssertionError
/upstream/numpy/core/tests/test_dlpack.py:36: AssertionError
=========================== short test summary info ============================
FAILED ../upstream/numpy/core/tests/test_dlpack.py::TestDLPack::test_dunder_dlpack_refcount
FAILED ../upstream/numpy/core/tests/test_dlpack.py::TestDLPack::test_from_dlpack_refcount
2 failed, 57 passed in 0.44s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_dtype.py</summary>

**m030**

````text

==================================== ERRORS ====================================
_______________ ERROR collecting numpy/core/tests/test_dtype.py ________________
ImportError while importing test module '/upstream/numpy/core/tests/test_dtype.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/core/tests/test_dtype.py:4: in <module>
    import ctypes
E   ModuleNotFoundError: No module named 'ctypes'
=========================== short test summary info ============================
ERROR ../upstream/numpy/core/tests/test_dtype.py
1 error in 0.56s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_einsum.py</summary>

**m031**

````text
......................F............................................      [100%]
=================================== FAILURES ===================================
/upstream/numpy/core/tests/test_einsum.py:786: numpy.core._exceptions._ArrayMemoryError: Unable to allocate 35.2 MiB for an array with shape (9216000,) and data type int32
=========================== short test summary info ============================
FAILED ../upstream/numpy/core/tests/test_einsum.py::TestEinsum::test_einsum_broadcast
1 failed, 66 passed in 3.18s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_errstate.py</summary>

**m032**

````text
ss..                                                                     [100%]
2 passed, 2 skipped in 0.23s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_extint128.py</summary>

**m033**

````text
.............                                                            [100%]
13 passed in 8.60s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_function_base.py</summary>

**m034**

````text
.....................................                                    [100%]
37 passed in 0.55s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_getlimits.py</summary>

**m035**

````text
................                                                         [100%]
16 passed in 1.11s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_half.py</summary>

**m036**

````text
..........EINTERNALERROR> Traceback (most recent call last):
INTERNALERROR>   File "/1/_pytest/main.py", line 289, in wrap_session
INTERNALERROR>     session.exitstatus = doit(config, session) or 0
INTERNALERROR>                          ~~~~^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/main.py", line 343, in _main
INTERNALERROR>     config.hook.pytest_runtestloop(session=session)
INTERNALERROR>     ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_hooks.py", line 512, in __call__
INTERNALERROR>     return self._hookexec(self.name, self._hookimpls.copy(), kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_manager.py", line 120, in _hookexec
INTERNALERROR>     return self._inner_hookexec(hook_name, methods, kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 167, in _multicall
INTERNALERROR>     raise exception
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>     teardown.throw(exception)
INTERNALERROR>     ~~~~~~~~~~~~~~^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/logging.py", line 801, in pytest_runtestloop
INTERNALERROR>     return (yield)  # Run all the tests.
INTERNALERROR>             ^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>     teardown.throw(exception)
INTERNALERROR>     ~~~~~~~~~~~~~~^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/terminal.py", line 688, in pytest_runtestloop
INTERNALERROR>     result = yield
INTERNALERROR>              ^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 121, in _multicall
INTERNALERROR>     res = hook_impl.function(*args)
INTERNALERROR>   File "/1/_pytest/main.py", line 367, in pytest_runtestloop
INTERNALERROR>     item.config.hook.pytest_runtest_protocol(item=item, nextitem=nextitem)
INTERNALERROR>     ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_hooks.py", line 512, in __call__
INTERNALERROR>     return self._hookexec(self.name, self._hookimpls.copy(), kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_manager.py", line 120, in _hookexec
INTERNALERROR>     return self._inner_hookexec(hook_name, methods, kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 167, in _multicall
INTERNALERROR>     raise exception
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>     teardown.throw(exception)
INTERNALERROR>     ~~~~~~~~~~~~~~^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/warnings.py", line 90, in pytest_runtest_protocol
INTERNALERROR>     return (yield)
INTERNALERROR>             ^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>     teardown.throw(exception)
INTERNALERROR>     ~~~~~~~~~~~~~~^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/assertion/__init__.py", line 192, in pytest_runtest_protocol
INTERNALERROR>     return (yield)
INTERNALERROR>             ^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>     teardown.throw(exception)
INTERNALERROR>     ~~~~~~~~~~~~~~^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/unittest.py", line 475, in pytest_runtest_protocol
INTERNALERROR>     return (yield)
INTERNALERROR>             ^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 121, in _multicall
INTERNALERROR>     res = hook_impl.function(*args)
INTERNALERROR>   File "/1/_pytest/runner.py", line 117, in pytest_runtest_protocol
INTERNALERROR>     runtestprotocol(item, nextitem=nextitem)
INTERNALERROR>     ~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/runner.py", line 130, in runtestprotocol
INTERNALERROR>     rep = call_and_report(item, "setup", log)
INTERNALERROR>   File "/1/_pytest/runner.py", line 250, in call_and_report
INTERNALERROR>     ihook.pytest_runtest_logreport(report=report)
INTERNALERROR>     ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_hooks.py", line 512, in __call__
INTERNALERROR>     return self._hookexec(self.name, self._hookimpls.copy(), kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_manager.py", line 120, in _hookexec
INTERNALERROR>     return self._inner_hookexec(hook_name, methods, kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 167, in _multicall
INTERNALERROR>     raise exception
INTERNALERROR>   File "/1/pluggy/_callers.py", line 121, in _multicall
INTERNALERROR>     res = hook_impl.function(*args)
INTERNALERROR>   File "/runner.py", line 69, in pytest_runtest_logreport
INTERNALERROR>     with open('/scratch/failures.txt','a') as errors:
INTERNALERROR>          ~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR> MemoryError

10 passed, 1 error in 0.34s
pytest exit code 3
````

**m036-r001**

````text
.........FEINTERNALERROR> Traceback (most recent call last):
INTERNALERROR>   File "/1/_pytest/main.py", line 289, in wrap_session
INTERNALERROR>     session.exitstatus = doit(config, session) or 0
INTERNALERROR>                          ~~~~^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/main.py", line 343, in _main
INTERNALERROR>     config.hook.pytest_runtestloop(session=session)
INTERNALERROR>     ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_hooks.py", line 512, in __call__
INTERNALERROR>     return self._hookexec(self.name, self._hookimpls.copy(), kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_manager.py", line 120, in _hookexec
INTERNALERROR>     return self._inner_hookexec(hook_name, methods, kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 167, in _multicall
INTERNALERROR>     raise exception
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>     teardown.throw(exception)
INTERNALERROR>     ~~~~~~~~~~~~~~^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/logging.py", line 801, in pytest_runtestloop
INTERNALERROR>     return (yield)  # Run all the tests.
INTERNALERROR>             ^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>     teardown.throw(exception)
INTERNALERROR>     ~~~~~~~~~~~~~~^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/terminal.py", line 688, in pytest_runtestloop
INTERNALERROR>     result = yield
INTERNALERROR>              ^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 121, in _multicall
INTERNALERROR>     res = hook_impl.function(*args)
INTERNALERROR>   File "/1/_pytest/main.py", line 367, in pytest_runtestloop
INTERNALERROR>     item.config.hook.pytest_runtest_protocol(item=item, nextitem=nextitem)
INTERNALERROR>     ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_hooks.py", line 512, in __call__
INTERNALERROR>     return self._hookexec(self.name, self._hookimpls.copy(), kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_manager.py", line 120, in _hookexec
INTERNALERROR>     return self._inner_hookexec(hook_name, methods, kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 167, in _multicall
INTERNALERROR>     raise exception
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>     teardown.throw(exception)
INTERNALERROR>     ~~~~~~~~~~~~~~^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/warnings.py", line 90, in pytest_runtest_protocol
INTERNALERROR>     return (yield)
INTERNALERROR>             ^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>     teardown.throw(exception)
INTERNALERROR>     ~~~~~~~~~~~~~~^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/assertion/__init__.py", line 192, in pytest_runtest_protocol
INTERNALERROR>     return (yield)
INTERNALERROR>             ^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>     teardown.throw(exception)
INTERNALERROR>     ~~~~~~~~~~~~~~^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/unittest.py", line 475, in pytest_runtest_protocol
INTERNALERROR>     return (yield)
INTERNALERROR>             ^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 121, in _multicall
INTERNALERROR>     res = hook_impl.function(*args)
INTERNALERROR>   File "/1/_pytest/runner.py", line 117, in pytest_runtest_protocol
INTERNALERROR>     runtestprotocol(item, nextitem=nextitem)
INTERNALERROR>     ~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/runner.py", line 130, in runtestprotocol
INTERNALERROR>     rep = call_and_report(item, "setup", log)
INTERNALERROR>   File "/1/_pytest/runner.py", line 250, in call_and_report
INTERNALERROR>     ihook.pytest_runtest_logreport(report=report)
INTERNALERROR>     ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_hooks.py", line 512, in __call__
INTERNALERROR>     return self._hookexec(self.name, self._hookimpls.copy(), kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_manager.py", line 120, in _hookexec
INTERNALERROR>     return self._inner_hookexec(hook_name, methods, kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 167, in _multicall
INTERNALERROR>     raise exception
INTERNALERROR>   File "/1/pluggy/_callers.py", line 121, in _multicall
INTERNALERROR>     res = hook_impl.function(*args)
INTERNALERROR>   File "/runner.py", line 69, in pytest_runtest_logreport
INTERNALERROR>     with open('/scratch/failures.txt','a') as errors:
INTERNALERROR>          ~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR> MemoryError

1 failed, 9 passed, 11 deselected, 1 error in 0.36s
pytest exit code 3
````

**m036-r002**

````text
..........EINTERNALERROR> Traceback (most recent call last):
INTERNALERROR>   File "/1/_pytest/main.py", line 289, in wrap_session
INTERNALERROR>   File "/1/_pytest/main.py", line 343, in _main
INTERNALERROR>   File "/1/pluggy/_hooks.py", line 512, in __call__
INTERNALERROR>   File "/1/pluggy/_manager.py", line 120, in _hookexec
INTERNALERROR>   File "/1/pluggy/_callers.py", line 167, in _multicall
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>   File "/1/_pytest/logging.py", line 801, in pytest_runtestloop
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>   File "/1/_pytest/terminal.py", line 688, in pytest_runtestloop
INTERNALERROR>   File "/1/pluggy/_callers.py", line 121, in _multicall
INTERNALERROR>   File "/1/_pytest/main.py", line 367, in pytest_runtestloop
INTERNALERROR>   File "/1/pluggy/_hooks.py", line 512, in __call__
INTERNALERROR>   File "/1/pluggy/_manager.py", line 120, in _hookexec
INTERNALERROR>   File "/1/pluggy/_callers.py", line 167, in _multicall
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>   File "/1/_pytest/warnings.py", line 90, in pytest_runtest_protocol
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>   File "/1/_pytest/assertion/__init__.py", line 192, in pytest_runtest_protocol
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>   File "/1/_pytest/unittest.py", line 475, in pytest_runtest_protocol
INTERNALERROR>   File "/1/pluggy/_callers.py", line 121, in _multicall
INTERNALERROR>   File "/1/_pytest/runner.py", line 117, in pytest_runtest_protocol
INTERNALERROR>   File "/1/_pytest/runner.py", line 130, in runtestprotocol
INTERNALERROR>   File "/1/_pytest/runner.py", line 250, in call_and_report
INTERNALERROR>   File "/1/pluggy/_hooks.py", line 512, in __call__
INTERNALERROR>   File "/1/pluggy/_manager.py", line 120, in _hookexec
INTERNALERROR>   File "/1/pluggy/_callers.py", line 167, in _multicall
INTERNALERROR>   File "/1/pluggy/_callers.py", line 121, in _multicall
INTERNALERROR>   File "/runner.py", line 66, in pytest_runtest_logreport
INTERNALERROR> MemoryError

10 passed, 22 deselected, 1 error in 0.39s
pytest exit code 3
````

**m036-r003**

````text
..s.                                                                     [100%]
3 passed, 1 skipped, 33 deselected in 0.28s
pytest exit code 0
````

**m036-isolated000**

````text
.                                                                        [100%]
1 passed in 0.27s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_hashtable.py</summary>

**m037**

````text
.........                                                                [100%]
9 passed in 0.23s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_indexerrors.py</summary>

**m038**

````text
........                                                                 [100%]
8 passed in 0.27s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_indexing.py</summary>

**m039**

````text
..................................................s.................FF.. [ 86%]
...........                                                              [100%]
=================================== FAILURES ===================================
/upstream/numpy/core/tests/test_indexing.py:1160: AssertionError:
/upstream/numpy/core/tests/test_indexing.py:1160: AssertionError:
=========================== short test summary info ============================
FAILED ../upstream/numpy/core/tests/test_indexing.py::TestMultiIndexingAutomated::test_multidim
FAILED ../upstream/numpy/core/tests/test_indexing.py::TestMultiIndexingAutomated::test_1d
2 failed, 80 passed, 1 skipped in 0.56s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_item_selection.py</summary>

**m040**

````text
.F...................................................................... [ 27%]
........................................................................ [ 54%]
........................................................................ [ 81%]
..................................................                       [100%]
=================================== FAILURES ===================================
/upstream/numpy/core/tests/test_item_selection.py:59: AssertionError
=========================== short test summary info ============================
FAILED ../upstream/numpy/core/tests/test_item_selection.py::TestTake::test_refcounting
1 failed, 265 passed in 1.04s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_limited_api.py</summary>

**m041**

````text
s                                                                        [100%]
1 skipped in 0.22s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_longdouble.py</summary>

**m042**

````text
.............FEFEFE..F.sss...........s.                                  [100%]
==================================== ERRORS ====================================
____________ ERROR at teardown of TestFileBased.test_fromfile_bogus ____________
E   ResourceWarning: unclosed file <_io.BufferedReader name='/scratch/tmpzx8ik741'>

The above exception was the direct cause of the following exception:
E   pytest.PytestUnraisableExceptionWarning: Exception ignored while finalizing file <_io.FileIO name='/scratch/tmpzx8ik741' mode='rb' closefd=True>: None
___________ ERROR at teardown of TestFileBased.test_fromfile_complex ___________
E   ResourceWarning: unclosed file <_io.BufferedReader name='/scratch/tmp0jr7sljx'>

The above exception was the direct cause of the following exception:
E   pytest.PytestUnraisableExceptionWarning: Exception ignored while finalizing file <_io.FileIO name='/scratch/tmp0jr7sljx' mode='rb' closefd=True>: None
_______________ ERROR at teardown of TestFileBased.test_fromfile _______________
E   ResourceWarning: unclosed file <_io.BufferedReader name='/scratch/tmponx0y7ul'>

The above exception was the direct cause of the following exception:
E   pytest.PytestUnraisableExceptionWarning: Exception ignored while finalizing file <_io.FileIO name='/scratch/tmponx0y7ul' mode='rb' closefd=True>: None
=================================== FAILURES ===================================
/upstream/numpy/core/tests/test_longdouble.py:154: OSError: [Errno 58] Not supported
/upstream/numpy/core/tests/test_longdouble.py:164: OSError: [Errno 58] Not supported
/upstream/numpy/core/tests/test_longdouble.py:245: OSError: [Errno 58] Not supported
/upstream/numpy/core/tests/test_longdouble.py:270: OSError: [Errno 58] Not supported
=========================== short test summary info ============================
FAILED ../upstream/numpy/core/tests/test_longdouble.py::TestFileBased::test_fromfile_bogus
FAILED ../upstream/numpy/core/tests/test_longdouble.py::TestFileBased::test_fromfile_complex
FAILED ../upstream/numpy/core/tests/test_longdouble.py::TestFileBased::test_fromfile
FAILED ../upstream/numpy/core/tests/test_longdouble.py::TestFileBased::test_tofile_roundtrip
ERROR ../upstream/numpy/core/tests/test_longdouble.py::TestFileBased::test_fromfile_bogus
ERROR ../upstream/numpy/core/tests/test_longdouble.py::TestFileBased::test_fromfile_complex
ERROR ../upstream/numpy/core/tests/test_longdouble.py::TestFileBased::test_fromfile
4 failed, 28 passed, 4 skipped, 3 errors in 0.43s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_machar.py</summary>

**m043**

````text
.                                                                        [100%]
1 passed in 0.16s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_mem_overlap.py</summary>

**m044**

````text
....
````

SAT exit 1. SAT execution deadline. Last checkpoint `numpy/core/tests/test_mem_overlap.py::test_may_share_memory_easy_fuzz`.

**m044-r001**

````text
........
````

SAT exit 1. SAT execution deadline. Last checkpoint `numpy/core/tests/test_mem_overlap.py::TestUFunc::test_unary_ufunc_call_fuzz`.

**m044-r002**

````text
FF.........                                                              [100%]
=================================== FAILURES ===================================
/upstream/numpy/core/tests/test_mem_overlap.py:620: numpy.core._exceptions._ArrayMemoryError: Unable to allocate 6.77 MiB for an array with shape (7, 13, 8, 21, 29) and data type complex128
/upstream/numpy/core/tests/test_mem_overlap.py:584: numpy.core._exceptions._ArrayMemoryError: Unable to allocate 866. KiB for an array with shape (7, 13, 8, 21, 29) and data type int16
=========================== short test summary info ============================
FAILED ../upstream/numpy/core/tests/test_mem_overlap.py::TestUFunc::test_unary_ufunc_call_complex_fuzz
FAILED ../upstream/numpy/core/tests/test_mem_overlap.py::TestUFunc::test_binary_ufunc_accumulate_fuzz
2 failed, 9 passed, 14 deselected in 11.05s
pytest exit code 1
````

**m044-isolated000**

````text
.                                                                        [100%]
1 passed in 11.88s
pytest exit code 0
````

**m044-isolated001**

````text
.                                                                        [100%]
1 passed in 27.85s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_mem_policy.py</summary>

**m045**

````text
ssssssssss                                                               [100%]
10 skipped in 0.25s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_memmap.py</summary>

**m046**

````text

==================================== ERRORS ====================================
_______________ ERROR collecting numpy/core/tests/test_memmap.py _______________
ImportError while importing test module '/upstream/numpy/core/tests/test_memmap.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/core/tests/test_memmap.py:3: in <module>
    import mmap
E   ModuleNotFoundError: No module named 'mmap'
=========================== short test summary info ============================
ERROR ../upstream/numpy/core/tests/test_memmap.py
1 error in 0.41s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_multiarray.py</summary>

**m047**

````text

==================================== ERRORS ====================================
_____________ ERROR collecting numpy/core/tests/test_multiarray.py _____________
E   MemoryError
=========================== short test summary info ============================
ERROR ../upstream/numpy/core/tests/test_multiarray.py - MemoryError
1 error in 0.35s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_nditer.py</summary>

**m048**

````text
F..............................F........................................ [  8%]
........................................................................ [ 17%]
........................................................................ [ 26%]
........................................................................ [ 35%]
........................................................................ [ 44%]
........................................................................ [ 53%]
........................................................................ [ 62%]
........................................................................ [ 71%]
........................................................................ [ 80%]
........................................................................ [ 89%]
..................s.....................................F............... [ 98%]
..........EE                                                             [100%]
==================================== ERRORS ====================================
______________________ ERROR at setup of test_debug_print ______________________
E   OSError: [Errno 58] Not supported
____________________ ERROR at teardown of test_debug_print _____________________
E   OSError: [Errno 58] Not supported
=================================== FAILURES ===================================
/upstream/numpy/core/tests/test_nditer.py:70: AssertionError
/upstream/numpy/core/tests/test_nditer.py:1126: AssertionError
/upstream/numpy/core/tests/test_nditer.py:3010: numpy.core._exceptions._ArrayMemoryError: Unable to allocate 3.44 MiB for an array with shape (10, 8192) and data type <U11
=========================== short test summary info ============================
FAILED ../upstream/numpy/core/tests/test_nditer.py::test_iter_refcount - Asse...
FAILED ../upstream/numpy/core/tests/test_nditer.py::test_iter_object_arrays_conversions
FAILED ../upstream/numpy/core/tests/test_nditer.py::test_object_iter_cleanup
ERROR ../upstream/numpy/core/tests/test_nditer.py::test_debug_print - OSError...
ERROR ../upstream/numpy/core/tests/test_nditer.py::test_debug_print - OSError...
3 failed, 798 passed, 1 skipped, 2 errors in 10.69s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_nep50_promotions.py</summary>

**m049**

````text
s...............s...............                                         [100%]
30 passed, 2 skipped in 0.31s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_numeric.py</summary>

**m050**

````text
..............................x...x......................ss.ssssssss.... [  5%]
........................................................................ [ 10%]
........................................................................ [ 15%]
........................................................................ [ 20%]
........................................................................ [ 26%]
........................................................................ [ 31%]
........................................................................ [ 36%]
........................................................................ [ 41%]
........................................................................ [ 47%]
........................................................................ [ 52%]
........................................................................ [ 57%]
........................................................................ [ 62%]
........................................................................ [ 67%]
........................................................................ [ 73%]
........................................................................ [ 78%]
........................................................................ [ 83%]
...............................s........................................ [ 88%]
................................................XFINTERNALERROR> Traceback (most recent call last):
INTERNALERROR>   File "/1/_pytest/main.py", line 289, in wrap_session
INTERNALERROR>     session.exitstatus = doit(config, session) or 0
INTERNALERROR>                          ~~~~^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/main.py", line 343, in _main
INTERNALERROR>     config.hook.pytest_runtestloop(session=session)
INTERNALERROR>     ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_hooks.py", line 512, in __call__
INTERNALERROR>     return self._hookexec(self.name, self._hookimpls.copy(), kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_manager.py", line 120, in _hookexec
INTERNALERROR>     return self._inner_hookexec(hook_name, methods, kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 167, in _multicall
INTERNALERROR>     raise exception
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>     teardown.throw(exception)
INTERNALERROR>     ~~~~~~~~~~~~~~^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/logging.py", line 801, in pytest_runtestloop
INTERNALERROR>     return (yield)  # Run all the tests.
INTERNALERROR>             ^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>     teardown.throw(exception)
INTERNALERROR>     ~~~~~~~~~~~~~~^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/terminal.py", line 688, in pytest_runtestloop
INTERNALERROR>     result = yield
INTERNALERROR>              ^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 121, in _multicall
INTERNALERROR>     res = hook_impl.function(*args)
INTERNALERROR>   File "/1/_pytest/main.py", line 367, in pytest_runtestloop
INTERNALERROR>     item.config.hook.pytest_runtest_protocol(item=item, nextitem=nextitem)
INTERNALERROR>     ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_hooks.py", line 512, in __call__
INTERNALERROR>     return self._hookexec(self.name, self._hookimpls.copy(), kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_manager.py", line 120, in _hookexec
INTERNALERROR>     return self._inner_hookexec(hook_name, methods, kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 167, in _multicall
INTERNALERROR>     raise exception
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>     teardown.throw(exception)
INTERNALERROR>     ~~~~~~~~~~~~~~^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/warnings.py", line 90, in pytest_runtest_protocol
INTERNALERROR>     return (yield)
INTERNALERROR>             ^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>     teardown.throw(exception)
INTERNALERROR>     ~~~~~~~~~~~~~~^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/assertion/__init__.py", line 192, in pytest_runtest_protocol
INTERNALERROR>     return (yield)
INTERNALERROR>             ^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>     teardown.throw(exception)
INTERNALERROR>     ~~~~~~~~~~~~~~^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/unittest.py", line 475, in pytest_runtest_protocol
INTERNALERROR>     return (yield)
INTERNALERROR>             ^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 121, in _multicall
INTERNALERROR>     res = hook_impl.function(*args)
INTERNALERROR>   File "/1/_pytest/runner.py", line 117, in pytest_runtest_protocol
INTERNALERROR>     runtestprotocol(item, nextitem=nextitem)
INTERNALERROR>     ~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/runner.py", line 136, in runtestprotocol
INTERNALERROR>     reports.append(call_and_report(item, "call", log))
INTERNALERROR>                    ~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/runner.py", line 250, in call_and_report
INTERNALERROR>     ihook.pytest_runtest_logreport(report=report)
INTERNALERROR>     ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_hooks.py", line 512, in __call__
INTERNALERROR>     return self._hookexec(self.name, self._hookimpls.copy(), kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_manager.py", line 120, in _hookexec
INTERNALERROR>     return self._inner_hookexec(hook_name, methods, kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 167, in _multicall
INTERNALERROR>     raise exception
INTERNALERROR>   File "/1/pluggy/_callers.py", line 121, in _multicall
INTERNALERROR>     res = hook_impl.function(*args)
INTERNALERROR>   File "/runner.py", line 69, in pytest_runtest_logreport
INTERNALERROR>     with open('/scratch/failures.txt','a') as errors:
INTERNALERROR>          ~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR> MemoryError

1 failed, 1259 passed, 11 skipped, 2 xfailed, 1 xpassed in 10.20s
pytest exit code 3
````

**m050-r001**

````text
........................................................................ [ 69%]
...............................                                          [100%]
103 passed, 1274 deselected in 3.11s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_numerictypes.py</summary>

**m051**

````text
........................................................................ [ 61%]
..............................................                           [100%]
118 passed in 0.64s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_overrides.py</summary>

**m052**

````text
........................................................................ [ 52%]
.............................................FF...................       [100%]
=================================== FAILURES ===================================
/upstream/numpy/core/tests/test_overrides.py:669: OSError: [Errno 58] Not supported
/upstream/numpy/core/tests/test_overrides.py:669: OSError: [Errno 58] Not supported
=========================== short test summary info ============================
FAILED ../upstream/numpy/core/tests/test_overrides.py::TestArrayLike::test_array_like_fromfile[True]
FAILED ../upstream/numpy/core/tests/test_overrides.py::TestArrayLike::test_array_like_fromfile[False]
2 failed, 136 passed in 0.72s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_print.py</summary>

**m053**

````text
......................                                                   [100%]
22 passed in 0.32s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_protocols.py</summary>

**m054**

````text
..                                                                       [100%]
2 passed in 0.22s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_records.py</summary>

**m055**

````text
...................F.....
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/core/tests/test_records.py::TestRecord::test_pickle_1`.

**m055-r001**

````text

````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/core/tests/test_records.py::TestRecord::test_pickle_2`.

**m055-r002**

````text

````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/core/tests/test_records.py::TestRecord::test_pickle_3`.

**m055-r003**

````text

````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/core/tests/test_records.py::TestRecord::test_pickle_void`.

**m055-r004**

````text
............                                                             [100%]
12 passed, 29 deselected in 0.34s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_regression.py</summary>

**m056**

````text
..
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/core/tests/test_regression.py::TestRegression::test_pickle_transposed`.

**m056-r001**

````text
.......
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/core/tests/test_regression.py::TestRegression::test_char_dump`.

**m056-r002**

````text
............................xx
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/core/tests/test_regression.py::TestRegression::test_unpickle_dtype_with_object`.

**m056-r003**

````text
................................................................
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/core/tests/test_regression.py::TestRegression::test_unicode_scalar`.

**m056-r004**

````text
.....................
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/core/tests/test_regression.py::TestRegression::test_dot_alignment_sse2`.

**m056-r005**

````text
..............
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/core/tests/test_regression.py::TestRegression::test_void_scalar_constructor`.

**m056-r006**

````text
..................s..............F.................
````

SAT exit 1. WebAssembly call stack exhausted. Last checkpoint `numpy/core/tests/test_regression.py::TestRegression::test_object_array_self_reference`.

**m056-r007**

````text

````

SAT exit 1. WebAssembly call stack exhausted. Last checkpoint `numpy/core/tests/test_regression.py::TestRegression::test_object_array_circular_reference`.

**m056-r008**

````text
...........
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/core/tests/test_regression.py::TestRegression::test_pickle_string_overwrite`.

**m056-r009**

````text

````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/core/tests/test_regression.py::TestRegression::test_pickle_bytes_overwrite`.

**m056-r010**

````text
....F....................
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/core/tests/test_regression.py::TestRegression::test_pickle_empty_string`.

**m056-r011**

````text
...............
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/core/tests/test_regression.py::TestRegression::test_pickle_module[2-val0]`.

**m056-r012**

````text

````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/core/tests/test_regression.py::TestRegression::test_pickle_module[2-val1]`.

**m056-r013**

````text

````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/core/tests/test_regression.py::TestRegression::test_pickle_module[3-val0]`.

**m056-r014**

````text

````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/core/tests/test_regression.py::TestRegression::test_pickle_module[3-val1]`.

**m056-r015**

````text

````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/core/tests/test_regression.py::TestRegression::test_pickle_module[4-val0]`.

**m056-r016**

````text

````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/core/tests/test_regression.py::TestRegression::test_pickle_module[4-val1]`.

**m056-r017**

````text

````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/core/tests/test_regression.py::TestRegression::test_pickle_module[5-val0]`.

**m056-r018**

````text

````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/core/tests/test_regression.py::TestRegression::test_pickle_module[5-val1]`.

**m056-r019**

````text
..
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/core/tests/test_regression.py::TestRegression::test_pickle_datetime64_array`.

**m056-r020**

````text
..s..s.................................................................. [ 47%]
........................................................................ [ 94%]
.........                                                                [100%]
151 passed, 2 skipped, 262 deselected in 0.83s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_scalar_ctors.py</summary>

**m057**

````text
........................................................................ [ 44%]
........................................................................ [ 88%]
..................                                                       [100%]
162 passed in 0.74s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_scalar_methods.py</summary>

**m058**

````text
....................................................................     [100%]
==================================== ERRORS ====================================
___________ ERROR collecting numpy/core/tests/test_scalar_methods.py ___________
E   NameError: name '_Unparser' is not defined

During handling of the above exception, another exception occurred:
E   ModuleNotFoundError: No module named '_ast_unparse'
=========================== short test summary info ============================
ERROR ../upstream/numpy/core/tests/test_scalar_methods.py::TestClassGetItem
68 passed, 1 error in 0.49s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_scalarbuffer.py</summary>

**m059**

````text
........................................................................ [ 92%]
......                                                                   [100%]
78 passed in 0.49s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_scalarinherit.py</summary>

**m060**

````text
.....                                                                    [100%]
5 passed in 0.25s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_scalarmath.py</summary>

**m061**

````text
....ss..........F..........s............................................ [ 21%]
........................................................................ [ 42%]
..................................................................ssssss [ 63%]
........................................................................ [ 85%]
..................................................                       [100%]
=================================== FAILURES ===================================
/upstream/numpy/core/tests/test_scalarmath.py:334: MemoryError
=========================== short test summary info ============================
FAILED ../upstream/numpy/core/tests/test_scalarmath.py::TestModulus::test_float_modulus_exact
1 failed, 328 passed, 9 skipped in 8.39s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_scalarprint.py</summary>

**m062**

````text

==================================== ERRORS ====================================
____________ ERROR collecting numpy/core/tests/test_scalarprint.py _____________
ImportError while importing test module '/upstream/numpy/core/tests/test_scalarprint.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/core/tests/test_scalarprint.py:4: in <module>
    import code
E   ModuleNotFoundError: No module named 'code'
=========================== short test summary info ============================
ERROR ../upstream/numpy/core/tests/test_scalarprint.py
1 error in 0.42s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_shape_base.py</summary>

**m063**

````text
........................................................................ [ 34%]
........................................................................ [ 68%]
..................................................................       [100%]
210 passed in 0.93s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_simd.py</summary>

**m064**

````text
ssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssss [ 10%]
ssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssss [ 20%]
ssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssss [ 30%]
ssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssss [ 40%]
ssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssss [ 51%]
ssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssss [ 61%]
ssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssss [ 71%]
ssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssss [ 81%]
ssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssss [ 92%]
ssssssssssssssssssssssssssssssssssssssssssssssssssssssss                 [100%]
704 skipped in 1.96s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_simd_module.py</summary>

**m065**

````text
ssssssssssssssssssssssssssssssssssss                                     [100%]
36 skipped in 0.25s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_strings.py</summary>

**m066**

````text
........................................................................ [ 53%]
..............................................................           [100%]
134 passed in 8.09s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_ufunc.py</summary>

**m067**

````text

==================================== ERRORS ====================================
_______________ ERROR collecting numpy/core/tests/test_ufunc.py ________________
ImportError while importing test module '/upstream/numpy/core/tests/test_ufunc.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/core/tests/test_ufunc.py:4: in <module>
    import ctypes as ct
E   ModuleNotFoundError: No module named 'ctypes'
=========================== short test summary info ============================
ERROR ../upstream/numpy/core/tests/test_ufunc.py
1 error in 0.62s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_umath.py</summary>

**m068**

````text
........................................................................ [  1%]
........................................................................ [  3%]
......................................................ssssssssssssssssss [  4%]
ssssssssssssssssssssssssssssssssssssssssssssssssssss.....s......s....sss [  6%]
s.....F.sssssssssssss..sssssssssssssssssssssssssssssssssssssssssssssssss [  7%]
ssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssss [  9%]
sssssssssssssssssssssssssssssssssssssssssssssss.....s................... [ 10%]
........................................................s...........Fsss [ 12%]
sssssssssssssss.........................ssss.ss..ssFs................... [ 13%]
........................................................................ [ 15%]
........................................................................ [ 17%]
........................................................................ [ 18%]
........................................................................ [ 20%]
........................................................................ [ 21%]
........................................................................ [ 23%]
........................................................................ [ 24%]
........................................................................ [ 26%]
........................................................................ [ 27%]
........................................................................ [ 29%]
........................................................................ [ 30%]
........................................................................ [ 32%]
........................................................................ [ 34%]
........................................................................ [ 35%]
........................................................................ [ 37%]
........................................................................ [ 38%]
........................................................................ [ 40%]
........................................................................ [ 41%]
........................................................................ [ 43%]
........................................................................ [ 44%]
........................................................................ [ 46%]
........................................................................ [ 47%]
........................................................................ [ 49%]
........................................................................ [ 51%]
........................................................................ [ 52%]
........................................................................ [ 54%]
........................................................................ [ 55%]
........................................................................ [ 57%]
........................................................................ [ 58%]
........................................................................ [ 60%]
........................................................................ [ 61%]
........................................................................ [ 63%]
........................................................................ [ 65%]
........................................................................ [ 66%]
........................................................................ [ 68%]
........................................................................ [ 69%]
........................................................................ [ 71%]
........................................................................ [ 72%]
........................................................................ [ 74%]
........................................................................ [ 75%]
........................................................................ [ 77%]
........................................................................ [ 78%]
........................................................................ [ 80%]
........................................................................ [ 82%]
........................................................................ [ 83%]
........................................................................ [ 85%]
.........................................................ssssssssssss.FINTERNALERROR> Traceback (most recent call last):
INTERNALERROR>   File "/1/_pytest/main.py", line 289, in wrap_session
INTERNALERROR>     session.exitstatus = doit(config, session) or 0
INTERNALERROR>                          ~~~~^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/main.py", line 343, in _main
INTERNALERROR>     config.hook.pytest_runtestloop(session=session)
INTERNALERROR>     ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_hooks.py", line 512, in __call__
INTERNALERROR>     return self._hookexec(self.name, self._hookimpls.copy(), kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_manager.py", line 120, in _hookexec
INTERNALERROR>     return self._inner_hookexec(hook_name, methods, kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 167, in _multicall
INTERNALERROR>     raise exception
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>     teardown.throw(exception)
INTERNALERROR>     ~~~~~~~~~~~~~~^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/logging.py", line 801, in pytest_runtestloop
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>     teardown.throw(exception)
INTERNALERROR>     ~~~~~~~~~~~~~~^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/terminal.py", line 688, in pytest_runtestloop
INTERNALERROR>     result = yield
INTERNALERROR>              ^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 121, in _multicall
INTERNALERROR>     res = hook_impl.function(*args)
INTERNALERROR>   File "/1/_pytest/main.py", line 367, in pytest_runtestloop
INTERNALERROR>     item.config.hook.pytest_runtest_protocol(item=item, nextitem=nextitem)
INTERNALERROR>     ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_hooks.py", line 512, in __call__
INTERNALERROR>     return self._hookexec(self.name, self._hookimpls.copy(), kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_manager.py", line 120, in _hookexec
INTERNALERROR>     return self._inner_hookexec(hook_name, methods, kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 167, in _multicall
INTERNALERROR>     raise exception
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>     teardown.throw(exception)
INTERNALERROR>     ~~~~~~~~~~~~~~^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/warnings.py", line 90, in pytest_runtest_protocol
INTERNALERROR>     return (yield)
INTERNALERROR>             ^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>     teardown.throw(exception)
INTERNALERROR>     ~~~~~~~~~~~~~~^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/assertion/__init__.py", line 192, in pytest_runtest_protocol
INTERNALERROR>     return (yield)
INTERNALERROR>             ^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>     teardown.throw(exception)
INTERNALERROR>     ~~~~~~~~~~~~~~^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/unittest.py", line 475, in pytest_runtest_protocol
INTERNALERROR>     return (yield)
INTERNALERROR>             ^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 121, in _multicall
INTERNALERROR>     res = hook_impl.function(*args)
INTERNALERROR>   File "/1/_pytest/runner.py", line 117, in pytest_runtest_protocol
INTERNALERROR>     runtestprotocol(item, nextitem=nextitem)
INTERNALERROR>     ~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/runner.py", line 136, in runtestprotocol
INTERNALERROR>     reports.append(call_and_report(item, "call", log))
INTERNALERROR>                    ~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/runner.py", line 250, in call_and_report
INTERNALERROR>     ihook.pytest_runtest_logreport(report=report)
INTERNALERROR>     ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_hooks.py", line 512, in __call__
INTERNALERROR>     return self._hookexec(self.name, self._hookimpls.copy(), kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_manager.py", line 120, in _hookexec
INTERNALERROR>     return self._inner_hookexec(hook_name, methods, kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 167, in _multicall
INTERNALERROR>     raise exception
INTERNALERROR>   File "/1/pluggy/_callers.py", line 121, in _multicall
INTERNALERROR>     res = hook_impl.function(*args)
INTERNALERROR>   File "/runner.py", line 69, in pytest_runtest_logreport
INTERNALERROR>     with open('/scratch/failures.txt','a') as errors:
INTERNALERROR>          ~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR> MemoryError

4 failed, 3729 passed, 298 skipped in 13.42s
pytest exit code 3
````

**m068-r001**

````text
FF...................................................................... [ 11%]
............................................................xxx.xxx..... [ 23%]
........................................................................ [ 34%]
........................................................................ [ 46%]
.........s.............................................................. [ 58%]
........................................................................ [ 69%]
..............................................ssssssssssssss............ [ 81%]
........................................................................ [ 92%]
............................................                             [100%]
=================================== FAILURES ===================================
/upstream/numpy/core/tests/test_umath.py:1967: numpy.core._exceptions._ArrayMemoryError: Unable to allocate 3.81 MiB for an array with shape (1000000,) and data type float32
/upstream/numpy/core/tests/test_umath.py:1976: numpy.core._exceptions._ArrayMemoryError: Unable to allocate 3.81 MiB for an array with shape (1000000,) and data type float32
=========================== short test summary info ============================
FAILED ../upstream/numpy/core/tests/test_umath.py::TestAVXFloat32Transcendental::test_log_float32
FAILED ../upstream/numpy/core/tests/test_umath.py::TestAVXFloat32Transcendental::test_sincos_float32
2 failed, 597 passed, 15 skipped, 4031 deselected, 6 xfailed in 7.70s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_umath_accuracy.py</summary>

**m069**

````text

==================================== ERRORS ====================================
___________ ERROR collecting numpy/core/tests/test_umath_accuracy.py ___________
ImportError while importing test module '/upstream/numpy/core/tests/test_umath_accuracy.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/core/tests/test_umath_accuracy.py:6: in <module>
    from ctypes import c_longlong, c_double, c_float, c_int, cast, pointer, POINTER
E   ModuleNotFoundError: No module named 'ctypes'
=========================== short test summary info ============================
ERROR ../upstream/numpy/core/tests/test_umath_accuracy.py
1 error in 0.40s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_umath_complex.py</summary>

**m070**

````text
.ss.s..s.......s........................................................ [ 21%]
........................................................................ [ 43%]
........................................................................ [ 64%]
........................................................................ [ 86%]
.............................................                            [100%]
328 passed, 5 skipped in 1.32s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_unicode.py</summary>

**m071**

````text
........................................................................ [ 94%]
....                                                                     [100%]
76 passed in 0.53s
pytest exit code 0
````

</details>

<details><summary>numpy/distutils/tests/test_build_ext.py</summary>

**m072**

````text

==================================== ERRORS ====================================
___________ ERROR collecting numpy/distutils/tests/test_build_ext.py ___________
ImportError while importing test module '/upstream/numpy/distutils/tests/test_build_ext.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/upstream/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../upstream/numpy/distutils/tests/test_build_ext.py
1 error in 0.40s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_ccompiler_opt.py</summary>

**m073**

````text

==================================== ERRORS ====================================
_________ ERROR collecting numpy/distutils/tests/test_ccompiler_opt.py _________
ImportError while importing test module '/upstream/numpy/distutils/tests/test_ccompiler_opt.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/upstream/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../upstream/numpy/distutils/tests/test_ccompiler_opt.py
1 error in 0.35s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_ccompiler_opt_conf.py</summary>

**m074**

````text

==================================== ERRORS ====================================
______ ERROR collecting numpy/distutils/tests/test_ccompiler_opt_conf.py _______
ImportError while importing test module '/upstream/numpy/distutils/tests/test_ccompiler_opt_conf.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/upstream/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../upstream/numpy/distutils/tests/test_ccompiler_opt_conf.py
1 error in 0.37s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_exec_command.py</summary>

**m075**

````text

==================================== ERRORS ====================================
_________ ERROR collecting numpy/distutils/tests/test_exec_command.py __________
ImportError while importing test module '/upstream/numpy/distutils/tests/test_exec_command.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/upstream/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../upstream/numpy/distutils/tests/test_exec_command.py
1 error in 0.41s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_fcompiler.py</summary>

**m076**

````text

==================================== ERRORS ====================================
___________ ERROR collecting numpy/distutils/tests/test_fcompiler.py ___________
ImportError while importing test module '/upstream/numpy/distutils/tests/test_fcompiler.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/upstream/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../upstream/numpy/distutils/tests/test_fcompiler.py
1 error in 0.39s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_fcompiler_gnu.py</summary>

**m077**

````text

==================================== ERRORS ====================================
_________ ERROR collecting numpy/distutils/tests/test_fcompiler_gnu.py _________
ImportError while importing test module '/upstream/numpy/distutils/tests/test_fcompiler_gnu.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/upstream/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../upstream/numpy/distutils/tests/test_fcompiler_gnu.py
1 error in 0.35s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_fcompiler_intel.py</summary>

**m078**

````text

==================================== ERRORS ====================================
________ ERROR collecting numpy/distutils/tests/test_fcompiler_intel.py ________
ImportError while importing test module '/upstream/numpy/distutils/tests/test_fcompiler_intel.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/upstream/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../upstream/numpy/distutils/tests/test_fcompiler_intel.py
1 error in 0.38s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_fcompiler_nagfor.py</summary>

**m079**

````text

==================================== ERRORS ====================================
_______ ERROR collecting numpy/distutils/tests/test_fcompiler_nagfor.py ________
ImportError while importing test module '/upstream/numpy/distutils/tests/test_fcompiler_nagfor.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/upstream/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../upstream/numpy/distutils/tests/test_fcompiler_nagfor.py
1 error in 0.43s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_from_template.py</summary>

**m080**

````text

==================================== ERRORS ====================================
_________ ERROR collecting numpy/distutils/tests/test_from_template.py _________
ImportError while importing test module '/upstream/numpy/distutils/tests/test_from_template.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/upstream/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../upstream/numpy/distutils/tests/test_from_template.py
1 error in 0.36s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_log.py</summary>

**m081**

````text

==================================== ERRORS ====================================
______________ ERROR collecting numpy/distutils/tests/test_log.py ______________
ImportError while importing test module '/upstream/numpy/distutils/tests/test_log.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/upstream/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../upstream/numpy/distutils/tests/test_log.py
1 error in 0.39s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_mingw32ccompiler.py</summary>

**m082**

````text

==================================== ERRORS ====================================
_______ ERROR collecting numpy/distutils/tests/test_mingw32ccompiler.py ________
ImportError while importing test module '/upstream/numpy/distutils/tests/test_mingw32ccompiler.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/upstream/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../upstream/numpy/distutils/tests/test_mingw32ccompiler.py
1 error in 0.38s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_misc_util.py</summary>

**m083**

````text

==================================== ERRORS ====================================
___________ ERROR collecting numpy/distutils/tests/test_misc_util.py ___________
ImportError while importing test module '/upstream/numpy/distutils/tests/test_misc_util.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/upstream/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../upstream/numpy/distutils/tests/test_misc_util.py
1 error in 0.36s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_npy_pkg_config.py</summary>

**m084**

````text

==================================== ERRORS ====================================
________ ERROR collecting numpy/distutils/tests/test_npy_pkg_config.py _________
ImportError while importing test module '/upstream/numpy/distutils/tests/test_npy_pkg_config.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/upstream/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../upstream/numpy/distutils/tests/test_npy_pkg_config.py
1 error in 0.39s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_shell_utils.py</summary>

**m085**

````text

==================================== ERRORS ====================================
__________ ERROR collecting numpy/distutils/tests/test_shell_utils.py __________
ImportError while importing test module '/upstream/numpy/distutils/tests/test_shell_utils.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/upstream/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../upstream/numpy/distutils/tests/test_shell_utils.py
1 error in 0.39s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_system_info.py</summary>

**m086**

````text

==================================== ERRORS ====================================
__________ ERROR collecting numpy/distutils/tests/test_system_info.py __________
ImportError while importing test module '/upstream/numpy/distutils/tests/test_system_info.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/upstream/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../upstream/numpy/distutils/tests/test_system_info.py
1 error in 0.37s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_abstract_interface.py</summary>

**m087**

````text

==================================== ERRORS ====================================
_________ ERROR collecting numpy/f2py/tests/test_abstract_interface.py _________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_abstract_interface.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_abstract_interface.py
1 error in 0.59s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_array_from_pyobj.py</summary>

**m088**

````text

==================================== ERRORS ====================================
__________ ERROR collecting numpy/f2py/tests/test_array_from_pyobj.py __________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_array_from_pyobj.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_array_from_pyobj.py
1 error in 0.60s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_assumed_shape.py</summary>

**m089**

````text

==================================== ERRORS ====================================
___________ ERROR collecting numpy/f2py/tests/test_assumed_shape.py ____________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_assumed_shape.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_assumed_shape.py
1 error in 0.59s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_block_docstring.py</summary>

**m090**

````text

==================================== ERRORS ====================================
__________ ERROR collecting numpy/f2py/tests/test_block_docstring.py ___________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_block_docstring.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_block_docstring.py
1 error in 0.60s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_callback.py</summary>

**m091**

````text

==================================== ERRORS ====================================
______________ ERROR collecting numpy/f2py/tests/test_callback.py ______________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_callback.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_callback.py
1 error in 0.60s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_character.py</summary>

**m092**

````text

==================================== ERRORS ====================================
_____________ ERROR collecting numpy/f2py/tests/test_character.py ______________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_character.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_character.py
1 error in 0.58s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_common.py</summary>

**m093**

````text

==================================== ERRORS ====================================
_______________ ERROR collecting numpy/f2py/tests/test_common.py _______________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_common.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_common.py
1 error in 0.62s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_compile_function.py</summary>

**m094**

````text

==================================== ERRORS ====================================
__________ ERROR collecting numpy/f2py/tests/test_compile_function.py __________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_compile_function.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_compile_function.py
1 error in 0.61s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_crackfortran.py</summary>

**m095**

````text

==================================== ERRORS ====================================
____________ ERROR collecting numpy/f2py/tests/test_crackfortran.py ____________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_crackfortran.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_crackfortran.py
1 error in 0.58s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_docs.py</summary>

**m096**

````text

==================================== ERRORS ====================================
________________ ERROR collecting numpy/f2py/tests/test_docs.py ________________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_docs.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_docs.py
1 error in 0.58s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_f2cmap.py</summary>

**m097**

````text

==================================== ERRORS ====================================
_______________ ERROR collecting numpy/f2py/tests/test_f2cmap.py _______________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_f2cmap.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_f2cmap.py
1 error in 0.64s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_f2py2e.py</summary>

**m098**

````text

==================================== ERRORS ====================================
_______________ ERROR collecting numpy/f2py/tests/test_f2py2e.py _______________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_f2py2e.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_f2py2e.py
1 error in 0.64s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_kind.py</summary>

**m099**

````text

==================================== ERRORS ====================================
________________ ERROR collecting numpy/f2py/tests/test_kind.py ________________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_kind.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_kind.py
1 error in 0.60s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_mixed.py</summary>

**m100**

````text

==================================== ERRORS ====================================
_______________ ERROR collecting numpy/f2py/tests/test_mixed.py ________________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_mixed.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_mixed.py
1 error in 0.61s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_module_doc.py</summary>

**m101**

````text

==================================== ERRORS ====================================
_____________ ERROR collecting numpy/f2py/tests/test_module_doc.py _____________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_module_doc.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_module_doc.py
1 error in 0.60s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_parameter.py</summary>

**m102**

````text

==================================== ERRORS ====================================
_____________ ERROR collecting numpy/f2py/tests/test_parameter.py ______________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_parameter.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_parameter.py
1 error in 0.64s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_quoted_character.py</summary>

**m103**

````text

==================================== ERRORS ====================================
__________ ERROR collecting numpy/f2py/tests/test_quoted_character.py __________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_quoted_character.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_quoted_character.py
1 error in 0.64s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_regression.py</summary>

**m104**

````text

==================================== ERRORS ====================================
_____________ ERROR collecting numpy/f2py/tests/test_regression.py _____________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_regression.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_regression.py
1 error in 0.62s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_return_character.py</summary>

**m105**

````text

==================================== ERRORS ====================================
__________ ERROR collecting numpy/f2py/tests/test_return_character.py __________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_return_character.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_return_character.py
1 error in 0.63s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_return_complex.py</summary>

**m106**

````text

==================================== ERRORS ====================================
___________ ERROR collecting numpy/f2py/tests/test_return_complex.py ___________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_return_complex.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_return_complex.py
1 error in 0.63s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_return_integer.py</summary>

**m107**

````text

==================================== ERRORS ====================================
___________ ERROR collecting numpy/f2py/tests/test_return_integer.py ___________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_return_integer.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_return_integer.py
1 error in 0.63s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_return_logical.py</summary>

**m108**

````text

==================================== ERRORS ====================================
___________ ERROR collecting numpy/f2py/tests/test_return_logical.py ___________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_return_logical.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_return_logical.py
1 error in 0.60s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_return_real.py</summary>

**m109**

````text

==================================== ERRORS ====================================
____________ ERROR collecting numpy/f2py/tests/test_return_real.py _____________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_return_real.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_return_real.py
1 error in 0.62s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_semicolon_split.py</summary>

**m110**

````text

==================================== ERRORS ====================================
__________ ERROR collecting numpy/f2py/tests/test_semicolon_split.py ___________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_semicolon_split.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_semicolon_split.py
1 error in 0.61s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_size.py</summary>

**m111**

````text

==================================== ERRORS ====================================
________________ ERROR collecting numpy/f2py/tests/test_size.py ________________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_size.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_size.py
1 error in 0.62s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_string.py</summary>

**m112**

````text

==================================== ERRORS ====================================
_______________ ERROR collecting numpy/f2py/tests/test_string.py _______________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_string.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_string.py
1 error in 0.59s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_symbolic.py</summary>

**m113**

````text

==================================== ERRORS ====================================
______________ ERROR collecting numpy/f2py/tests/test_symbolic.py ______________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_symbolic.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_symbolic.py
1 error in 0.61s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_value_attrspec.py</summary>

**m114**

````text

==================================== ERRORS ====================================
___________ ERROR collecting numpy/f2py/tests/test_value_attrspec.py ___________
ImportError while importing test module '/upstream/numpy/f2py/tests/test_value_attrspec.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/upstream/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/upstream/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../upstream/numpy/f2py/tests/test_value_attrspec.py
1 error in 0.63s
pytest exit code 1
````

</details>

<details><summary>numpy/fft/tests/test_helper.py</summary>

**m115**

````text
........                                                                 [100%]
8 passed in 0.80s
pytest exit code 0
````

</details>

<details><summary>numpy/fft/tests/test_pocketfft.py</summary>

**m116**

````text
........................................................................ [ 90%]
....ssss                                                                 [100%]
76 passed, 4 skipped in 0.83s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test__datasource.py</summary>

**m117**

````text
......s...................                                               [100%]
25 passed, 1 skipped in 0.34s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test__iotools.py</summary>

**m118**

````text
........................                                                 [100%]
24 passed in 0.29s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test__version.py</summary>

**m119**

````text
........                                                                 [100%]
8 passed in 0.21s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test_arraypad.py</summary>

**m120**

````text
........................................................................ [ 11%]
.......x................................................................ [ 23%]
........................................................................ [ 35%]
........................................................................ [ 47%]
........................................................................ [ 59%]
........................................................................ [ 70%]
........................................................................ [ 82%]
........................................................................ [ 94%]
.................................                                        [100%]
608 passed, 1 xfailed in 2.14s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test_arraysetops.py</summary>

**m121**

````text
........................................................................ [ 97%]
..                                                                       [100%]
74 passed in 0.70s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test_arrayterator.py</summary>

**m122**

````text
.                                                                        [100%]
1 passed in 0.20s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test_financial_expired.py</summary>

**m123**

````text
.                                                                        [100%]
1 passed in 0.17s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test_format.py</summary>

**m124**

````text

````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/lib/tests/test_format.py::test_roundtrip`.

**m124-r001**

````text
..Fs.......s.......FsFFF.........ss.F.....                               [100%]
=================================== FAILURES ===================================
/1/numpy/core/numeric.py:192: MemoryError
/1/numpy/lib/format.py:735: MemoryError
/1/numpy/lib/format.py:730: OSError: [Errno 58] Not supported
/1/numpy/lib/format.py:730: OSError: [Errno 58] Not supported
/python/ast.py:46: MemoryError
/1/numpy/lib/format.py:730: OSError: [Errno 58] Not supported
=========================== short test summary info ============================
FAILED ../upstream/numpy/lib/tests/test_format.py::test_long_str - MemoryError
FAILED ../upstream/numpy/lib/tests/test_format.py::test_version_2_0 - MemoryE...
FAILED ../upstream/numpy/lib/tests/test_format.py::test_huge_header[r] - OSEr...
FAILED ../upstream/numpy/lib/tests/test_format.py::test_huge_header[None] - O...
FAILED ../upstream/numpy/lib/tests/test_format.py::test_huge_header_npz - Mem...
FAILED ../upstream/numpy/lib/tests/test_format.py::test_unicode_field_names
6 failed, 31 passed, 5 skipped, 1 deselected in 1.11s
pytest exit code 1
````

</details>

<details><summary>numpy/lib/tests/test_function_base.py</summary>

**m125**

````text
........................................................................ [  7%]
........................................................................ [ 15%]
......................x................................................. [ 23%]
........................................................................ [ 31%]
........................................................................ [ 38%]
........................................................................ [ 46%]
........................................................................ [ 54%]
........................................................................ [ 62%]
........................................................................ [ 69%]
........................................................................ [ 77%]
........................................................................ [ 85%]
........................................................................ [ 93%]
....................................s.........................           [100%]
924 passed, 1 skipped, 1 xfailed in 9.52s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test_histograms.py</summary>

**m126**

````text
.........................s.................................              [100%]
58 passed, 1 skipped in 1.63s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test_index_tricks.py</summary>

**m127**

````text
...............................................                          [100%]
47 passed in 0.39s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test_io.py</summary>

**m128**

````text

==================================== ERRORS ====================================
_________________ ERROR collecting numpy/lib/tests/test_io.py __________________
ImportError while importing test module '/upstream/numpy/lib/tests/test_io.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/upstream/numpy/lib/tests/test_io.py:16: in <module>
    from multiprocessing import Value, get_context
E   ModuleNotFoundError: No module named 'multiprocessing'
=========================== short test summary info ============================
ERROR ../upstream/numpy/lib/tests/test_io.py
1 error in 0.58s
pytest exit code 1
````

</details>

<details><summary>numpy/lib/tests/test_loadtxt.py</summary>

**m129**

````text
........................................................................ [ 25%]
........................................................................ [ 51%]
......................................................................x. [ 76%]
..x.............s.....x......................................F...        [100%]
=================================== FAILURES ===================================
/1/numpy/lib/npyio.py:1054: numpy.core._exceptions._ArrayMemoryError: Unable to allocate 3.89 MiB for an array with shape (60001, 1) and data type <U17
=========================== short test summary info ============================
FAILED ../upstream/numpy/lib/tests/test_loadtxt.py::test_str_dtype_unit_discovery_with_converter
1 failed, 276 passed, 1 skipped, 3 xfailed in 2.25s
pytest exit code 1
````

</details>

<details><summary>numpy/lib/tests/test_mixins.py</summary>

**m130**

````text
...........                                                              [100%]
11 passed in 0.25s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test_nanfunctions.py</summary>

**m131**

````text
.....................ss.ss.ss.ss.ss.ss.ss............................... [  6%]
...........ss.ss.ss.ss.ss.ss.ss......................................... [ 12%]
........................................................................ [ 19%]
........................................................................ [ 25%]
........................................................................ [ 32%]
........................................................................ [ 38%]
........................................................................ [ 45%]
........................................................................ [ 51%]
........................................................................ [ 58%]
........................................................................ [ 64%]
.......................................................................s [ 71%]
s.ss.ss.ss.ss.ss.ss...........................................ss.ss.ss.s [ 77%]
s.ss.ss.ss.......................................ss.ss.ss.ss.ss.ss.ss... [ 84%]
........................................................................ [ 90%]
............................................ss.ss.ss.ss................. [ 97%]
....ss.ss.ss.ss.................                                         [100%]
1026 passed, 86 skipped in 4.73s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test_packbits.py</summary>

**m132**

````text
........................................................................ [ 25%]
........................................................................ [ 51%]
........................................................................ [ 77%]
................................................................         [100%]
280 passed in 2.01s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test_polynomial.py</summary>

**m133**

````text
.....................................                                    [100%]
37 passed in 0.34s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test_recfunctions.py</summary>

**m134**

````text
.........F.........................................                      [100%]
=================================== FAILURES ===================================
/1/numpy/core/memmap.py:212: ModuleNotFoundError: No module named 'mmap'
=========================== short test summary info ============================
FAILED ../upstream/numpy/lib/tests/test_recfunctions.py::TestRecFunctions::test_structured_to_unstructured
1 failed, 50 passed in 0.53s
pytest exit code 1
````

</details>

<details><summary>numpy/lib/tests/test_regression.py</summary>

**m135**

````text
....................F.....F                                              [100%]
=================================== FAILURES ===================================
/upstream/numpy/lib/tests/test_regression.py:166: FileNotFoundError: [Errno 44] No such file or directory: '/dev/null'
/upstream/numpy/lib/tests/test_regression.py:241: FileNotFoundError: [Errno 44] No such file or directory: '/dev/null'
=========================== short test summary info ============================
FAILED ../upstream/numpy/lib/tests/test_regression.py::TestRegression::test_who_with_0dim_array
FAILED ../upstream/numpy/lib/tests/test_regression.py::TestRegression::test_py3_compat
2 failed, 25 passed in 0.41s
pytest exit code 1
````

</details>

<details><summary>numpy/lib/tests/test_shape_base.py</summary>

**m136**

````text
..............................s......................................... [ 94%]
....                                                                     [100%]
75 passed, 1 skipped in 0.49s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test_stride_tricks.py</summary>

**m137**

````text
..........................                                               [100%]
26 passed in 0.35s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test_twodim_base.py</summary>

**m138**

````text
.....................................                                    [100%]
37 passed in 0.36s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test_type_check.py</summary>

**m139**

````text
....................................................                     [100%]
52 passed in 0.36s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test_ufunclike.py</summary>

**m140**

````text
.....                                                                    [100%]
5 passed in 0.20s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test_utils.py</summary>

**m141**

````text
F....FFFF.......F....                                                    [100%]
=================================== FAILURES ===================================
/1/numpy/lib/utils.py:801: ModuleNotFoundError: No module named 'pydoc'
/upstream/numpy/lib/tests/test_utils.py:104: AssertionError: old
/upstream/numpy/lib/tests/test_utils.py:104: AssertionError: old
/upstream/numpy/lib/tests/test_utils.py:104: AssertionError: old
/upstream/numpy/lib/tests/test_utils.py:116: AssertionError
/1/numpy/lib/utils.py:598: ModuleNotFoundError: No module named 'pydoc'
=========================== short test summary info ============================
FAILED ../upstream/numpy/lib/tests/test_utils.py::test_lookfor - ModuleNotFou...
FAILED ../upstream/numpy/lib/tests/test_utils.py::test_deprecate_help_indentation[old_func4-old_func4]
FAILED ../upstream/numpy/lib/tests/test_utils.py::test_deprecate_help_indentation[old_func5-old_func5]
FAILED ../upstream/numpy/lib/tests/test_utils.py::test_deprecate_help_indentation[old_func6-old_func6]
FAILED ../upstream/numpy/lib/tests/test_utils.py::test_deprecate_preserve_whitespace
FAILED ../upstream/numpy/lib/tests/test_utils.py::test_info_method_heading - ...
6 failed, 15 passed in 0.29s
pytest exit code 1
````

</details>

<details><summary>numpy/linalg/tests/test_deprecations.py</summary>

**m142**

````text
.                                                                        [100%]
1 passed in 0.14s
pytest exit code 0
````

</details>

<details><summary>numpy/linalg/tests/test_linalg.py</summary>

**m143**

````text

==================================== ERRORS ====================================
______________ ERROR collecting numpy/linalg/tests/test_linalg.py ______________
E   MemoryError
=========================== short test summary info ============================
ERROR ../upstream/numpy/linalg/tests/test_linalg.py - MemoryError
1 error in 0.54s
pytest exit code 1
````

</details>

<details><summary>numpy/linalg/tests/test_regression.py</summary>

**m144**

````text
.........                                                                [100%]
9 passed in 0.19s
pytest exit code 0
````

</details>

<details><summary>numpy/ma/tests/test_core.py</summary>

**m145**

````text
................................
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/ma/tests/test_core.py::TestMaskedArray::test_pickling`.

**m145-r001**

````text

````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/ma/tests/test_core.py::TestMaskedArray::test_pickling_subbaseclass`.

**m145-r002**

````text
.
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/ma/tests/test_core.py::TestMaskedArray::test_pickling_wstructured`.

**m145-r003**

````text

````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/ma/tests/test_core.py::TestMaskedArray::test_pickling_keepalignment`.

**m145-r004**

````text
........................................................................ [  1%]
........................................................................ [  3%]
........................................................................ [  5%]
........................................................................ [  7%]
........................................................................ [  8%]
........................................................................ [ 10%]
........................................................................ [ 12%]
........................................................................ [ 14%]
........................................................................ [ 16%]
........................................................................ [ 17%]
........................................................................ [ 19%]
........................................................................ [ 21%]
........................................................................ [ 23%]
........................................................................ [ 24%]
........................................................................ [ 26%]
........................................................................ [ 28%]
........................................................................ [ 30%]
........................................................................ [ 32%]
........................................................................ [ 33%]
........................................................................ [ 35%]
........................................................................ [ 37%]
........................................................................ [ 39%]
........................................................................ [ 40%]
........................................................................ [ 42%]
........................................................................ [ 44%]
........................................................................ [ 46%]
........................................................................ [ 48%]
........................................................................ [ 49%]
........................................................................ [ 51%]
........................................................................ [ 53%]
........................................................................ [ 55%]
........................................................................ [ 56%]
........................................................................ [ 58%]
........................................................................ [ 60%]
........................................................................ [ 62%]
........................................................................ [ 64%]
.....................................INTERNALERROR> Traceback (most recent call last):
INTERNALERROR>   File "/1/_pytest/main.py", line 289, in wrap_session
INTERNALERROR>   File "/1/_pytest/main.py", line 343, in _main
INTERNALERROR>   File "/1/pluggy/_hooks.py", line 512, in __call__
INTERNALERROR>   File "/1/pluggy/_manager.py", line 120, in _hookexec
INTERNALERROR>   File "/1/pluggy/_callers.py", line 167, in _multicall
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>   File "/1/_pytest/logging.py", line 801, in pytest_runtestloop
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>   File "/1/_pytest/terminal.py", line 688, in pytest_runtestloop
INTERNALERROR>   File "/1/pluggy/_callers.py", line 121, in _multicall
INTERNALERROR>   File "/1/_pytest/main.py", line 367, in pytest_runtestloop
INTERNALERROR>   File "/1/pluggy/_hooks.py", line 512, in __call__
INTERNALERROR>   File "/1/pluggy/_manager.py", line 120, in _hookexec
INTERNALERROR>   File "/1/pluggy/_callers.py", line 167, in _multicall
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>   File "/1/_pytest/warnings.py", line 90, in pytest_runtest_protocol
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>   File "/1/_pytest/assertion/__init__.py", line 192, in pytest_runtest_protocol
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>   File "/1/_pytest/unittest.py", line 475, in pytest_runtest_protocol
INTERNALERROR>   File "/1/pluggy/_callers.py", line 121, in _multicall
INTERNALERROR>   File "/1/_pytest/runner.py", line 117, in pytest_runtest_protocol
INTERNALERROR>   File "/1/_pytest/runner.py", line 136, in runtestprotocol
INTERNALERROR>   File "/1/_pytest/runner.py", line 250, in call_and_report
INTERNALERROR>   File "/1/pluggy/_hooks.py", line 512, in __call__
INTERNALERROR>   File "/1/pluggy/_manager.py", line 120, in _hookexec
INTERNALERROR>   File "/1/pluggy/_callers.py", line 167, in _multicall
INTERNALERROR>   File "/1/pluggy/_callers.py", line 121, in _multicall
INTERNALERROR>   File "/runner.py", line 66, in pytest_runtest_logreport
INTERNALERROR> MemoryError

2629 passed, 37 deselected in 14.32s
pytest exit code 3
````

**m145-r005**

````text
........................................................................ [  5%]
........................................................................ [ 10%]
........................................................................ [ 15%]
........................................................................ [ 20%]
........................................................................ [ 25%]
........................................................................ [ 30%]
........................................................................ [ 35%]
........................................................................ [ 40%]
........................................................................ [ 45%]
........................................................................ [ 50%]
........................................................................ [ 55%]
........................................................................ [ 60%]
........................................................................ [ 66%]
........................................................................ [ 71%]
..........................s....................s........................ [ 76%]
.............................xx......................................... [ 81%]
........................................................................ [ 86%]
........................................................................ [ 91%]
........................................................................ [ 96%]
..................................................                       [100%]
1414 passed, 2 skipped, 2666 deselected, 2 xfailed in 7.53s
pytest exit code 0
````

**m145-isolated000**

````text
.                                                                        [100%]
1 passed in 0.52s
pytest exit code 0
````

</details>

<details><summary>numpy/ma/tests/test_deprecations.py</summary>

**m146**

````text
....F                                                                    [100%]
=================================== FAILURES ===================================
/upstream/numpy/ma/tests/test_deprecations.py:83: Failed: DID NOT WARN. No warnings of type (<class 'DeprecationWarning'>,) were emitted.
=========================== short test summary info ============================
FAILED ../upstream/numpy/ma/tests/test_deprecations.py::TestFromtextfile::test_fromtextfile_delimitor
1 failed, 4 passed in 0.18s
pytest exit code 1
````

</details>

<details><summary>numpy/ma/tests/test_extras.py</summary>

**m147**

````text
........................................................................ [ 72%]
...........................                                              [100%]
99 passed in 1.24s
pytest exit code 0
````

</details>

<details><summary>numpy/ma/tests/test_mrecords.py</summary>

**m148**

````text
..........
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/ma/tests/test_mrecords.py::TestMRecords::test_pickling`.

**m148-r001**

````text
.............                                                            [100%]
13 passed, 11 deselected in 0.24s
pytest exit code 0
````

</details>

<details><summary>numpy/ma/tests/test_old_ma.py</summary>

**m149**

````text
..................
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/ma/tests/test_old_ma.py::TestMa::test_testPickle`.

**m149-r001**

````text
......................                                                   [100%]
22 passed, 19 deselected in 0.37s
pytest exit code 0
````

</details>

<details><summary>numpy/ma/tests/test_regression.py</summary>

**m150**

````text
..............                                                           [100%]
14 passed in 0.21s
pytest exit code 0
````

</details>

<details><summary>numpy/ma/tests/test_subclassing.py</summary>

**m151**

````text
................                                                         [100%]
16 passed in 0.23s
pytest exit code 0
````

</details>

<details><summary>numpy/matrixlib/tests/test_defmatrix.py</summary>

**m152**

````text
...........................................                              [100%]
43 passed in 0.30s
pytest exit code 0
````

</details>

<details><summary>numpy/matrixlib/tests/test_interaction.py</summary>

**m153**

````text
.......................                                                  [100%]
23 passed in 0.24s
pytest exit code 0
````

</details>

<details><summary>numpy/matrixlib/tests/test_masked_matrix.py</summary>

**m154**

````text
.
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/matrixlib/tests/test_masked_matrix.py::TestMaskedMatrix::test_pickling_subbaseclass`.

**m154-r001**

````text
............                                                             [100%]
12 passed, 2 deselected in 0.21s
pytest exit code 0
````

</details>

<details><summary>numpy/matrixlib/tests/test_matrix_linalg.py</summary>

**m155**

````text

==================================== ERRORS ====================================
_________ ERROR collecting numpy/matrixlib/tests/test_matrix_linalg.py _________
E   MemoryError
=========================== short test summary info ============================
ERROR ../upstream/numpy/matrixlib/tests/test_matrix_linalg.py - MemoryError
1 error in 0.54s
pytest exit code 1
````

</details>

<details><summary>numpy/matrixlib/tests/test_multiarray.py</summary>

**m156**

````text
..                                                                       [100%]
2 passed in 0.15s
pytest exit code 0
````

</details>

<details><summary>numpy/matrixlib/tests/test_numeric.py</summary>

**m157**

````text
..                                                                       [100%]
2 passed in 0.15s
pytest exit code 0
````

</details>

<details><summary>numpy/matrixlib/tests/test_regression.py</summary>

**m158**

````text
....                                                                     [100%]
4 passed in 0.17s
pytest exit code 0
````

</details>

<details><summary>numpy/polynomial/tests/test_chebyshev.py</summary>

**m159**

````text
.........................................                                [100%]
41 passed in 0.47s
pytest exit code 0
````

</details>

<details><summary>numpy/polynomial/tests/test_classes.py</summary>

**m160**

````text
........................................................................ [ 30%]
........................................................................ [ 60%]
........................................................................ [ 91%]
.....................                                                    [100%]
237 passed in 1.46s
pytest exit code 0
````

</details>

<details><summary>numpy/polynomial/tests/test_hermite.py</summary>

**m161**

````text
..................................                                       [100%]
34 passed in 0.44s
pytest exit code 0
````

</details>

<details><summary>numpy/polynomial/tests/test_hermite_e.py</summary>

**m162**

````text
..................................                                       [100%]
34 passed in 0.48s
pytest exit code 0
````

</details>

<details><summary>numpy/polynomial/tests/test_laguerre.py</summary>

**m163**

````text
..................................                                       [100%]
34 passed in 0.49s
pytest exit code 0
````

</details>

<details><summary>numpy/polynomial/tests/test_legendre.py</summary>

**m164**

````text
......................................                                   [100%]
38 passed in 0.46s
pytest exit code 0
````

</details>

<details><summary>numpy/polynomial/tests/test_polynomial.py</summary>

**m165**

````text
.....
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/polynomial/tests/test_polynomial.py::TestConstants::test_pickle`.

**m165-r001**

````text
.............................                                            [100%]
29 passed, 6 deselected in 0.37s
pytest exit code 0
````

</details>

<details><summary>numpy/polynomial/tests/test_polyutils.py</summary>

**m166**

````text
.........                                                                [100%]
9 passed in 0.19s
pytest exit code 0
````

</details>

<details><summary>numpy/polynomial/tests/test_printing.py</summary>

**m167**

````text
........................................................................ [ 96%]
...                                                                      [100%]
75 passed in 0.41s
pytest exit code 0
````

</details>

<details><summary>numpy/polynomial/tests/test_symbol.py</summary>

**m168**

````text
....................................................                     [100%]
52 passed in 0.32s
pytest exit code 0
````

</details>

<details><summary>numpy/random/tests/test_direct.py</summary>

**m169**

````text
..........
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/random/tests/test_direct.py::TestPhilox::test_pickle`.

**m169-r001**

````text
.....sF.........
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/random/tests/test_direct.py::TestPCG64::test_pickle`.

**m169-r002**

````text
.....sF..........
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/random/tests/test_direct.py::TestPCG64DXSM::test_pickle`.

**m169-r003**

````text
.....sF..........
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/random/tests/test_direct.py::TestMT19937::test_pickle`.

**m169-r004**

````text
.....sF..........
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/random/tests/test_direct.py::TestSFC64::test_pickle`.

**m169-r005**

````text
.....sF...                                                               [100%]
=================================== FAILURES ===================================
_common.pyx:158: ModuleNotFoundError: No module named 'ctypes'
=========================== short test summary info ============================
FAILED ../upstream/numpy/random/tests/test_direct.py::TestSFC64::test_ctypes
1 failed, 8 passed, 1 skipped, 82 deselected in 0.27s
pytest exit code 1
````

</details>

<details><summary>numpy/random/tests/test_extending.py</summary>

**m170**

````text
sss                                                                      [100%]
3 skipped in 0.17s
pytest exit code 0
````

</details>

<details><summary>numpy/random/tests/test_generator_mt19937.py</summary>

**m171**

````text
........................................................................ [ 22%]
................FFFF........FINTERNALERROR> Traceback (most recent call last):
INTERNALERROR>   File "/1/_pytest/main.py", line 289, in wrap_session
INTERNALERROR>     session.exitstatus = doit(config, session) or 0
INTERNALERROR>                          ~~~~^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/main.py", line 343, in _main
INTERNALERROR>     config.hook.pytest_runtestloop(session=session)
INTERNALERROR>     ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_hooks.py", line 512, in __call__
INTERNALERROR>     return self._hookexec(self.name, self._hookimpls.copy(), kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_manager.py", line 120, in _hookexec
INTERNALERROR>     return self._inner_hookexec(hook_name, methods, kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 167, in _multicall
INTERNALERROR>     raise exception
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>     teardown.throw(exception)
INTERNALERROR>     ~~~~~~~~~~~~~~^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/logging.py", line 801, in pytest_runtestloop
INTERNALERROR>     return (yield)  # Run all the tests.
INTERNALERROR>             ^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>     teardown.throw(exception)
INTERNALERROR>     ~~~~~~~~~~~~~~^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/terminal.py", line 688, in pytest_runtestloop
INTERNALERROR>     result = yield
INTERNALERROR>              ^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 121, in _multicall
INTERNALERROR>     res = hook_impl.function(*args)
INTERNALERROR>   File "/1/_pytest/main.py", line 367, in pytest_runtestloop
INTERNALERROR>     item.config.hook.pytest_runtest_protocol(item=item, nextitem=nextitem)
INTERNALERROR>     ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_hooks.py", line 512, in __call__
INTERNALERROR>     return self._hookexec(self.name, self._hookimpls.copy(), kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_manager.py", line 120, in _hookexec
INTERNALERROR>     return self._inner_hookexec(hook_name, methods, kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 167, in _multicall
INTERNALERROR>     raise exception
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>     teardown.throw(exception)
INTERNALERROR>     ~~~~~~~~~~~~~~^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/warnings.py", line 90, in pytest_runtest_protocol
INTERNALERROR>     return (yield)
INTERNALERROR>             ^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>     teardown.throw(exception)
INTERNALERROR>     ~~~~~~~~~~~~~~^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/assertion/__init__.py", line 192, in pytest_runtest_protocol
INTERNALERROR>     return (yield)
INTERNALERROR>             ^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 139, in _multicall
INTERNALERROR>     teardown.throw(exception)
INTERNALERROR>     ~~~~~~~~~~~~~~^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/unittest.py", line 475, in pytest_runtest_protocol
INTERNALERROR>     return (yield)
INTERNALERROR>             ^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 121, in _multicall
INTERNALERROR>     res = hook_impl.function(*args)
INTERNALERROR>   File "/1/_pytest/runner.py", line 117, in pytest_runtest_protocol
INTERNALERROR>     runtestprotocol(item, nextitem=nextitem)
INTERNALERROR>     ~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/runner.py", line 136, in runtestprotocol
INTERNALERROR>     reports.append(call_and_report(item, "call", log))
INTERNALERROR>                    ~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/_pytest/runner.py", line 250, in call_and_report
INTERNALERROR>     ihook.pytest_runtest_logreport(report=report)
INTERNALERROR>     ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_hooks.py", line 512, in __call__
INTERNALERROR>     return self._hookexec(self.name, self._hookimpls.copy(), kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_manager.py", line 120, in _hookexec
INTERNALERROR>     return self._inner_hookexec(hook_name, methods, kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 167, in _multicall
INTERNALERROR>     raise exception
INTERNALERROR>   File "/1/pluggy/_callers.py", line 121, in _multicall
INTERNALERROR>     res = hook_impl.function(*args)
INTERNALERROR>   File "/runner.py", line 69, in pytest_runtest_logreport
INTERNALERROR>     with open('/scratch/failures.txt','a') as errors:
INTERNALERROR>          ~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR> MemoryError

5 failed, 96 passed in 1.93s
pytest exit code 3
````

**m171-r001**

````text
.............................................F.......................... [ 33%]
....sss................................................................. [ 66%]
............................................sss........................  [100%]
=================================== FAILURES ===================================
_generator.pyx:4422: numpy.core._exceptions._ArrayMemoryError: Unable to allocate 458. MiB for an array with shape (20000000, 3) and data type float64
=========================== short test summary info ============================
FAILED ../upstream/numpy/random/tests/test_generator_mt19937.py::TestRandomDist::test_dirichlet_moderately_small_alpha
1 failed, 208 passed, 6 skipped, 101 deselected in 1.37s
pytest exit code 1
````

</details>

<details><summary>numpy/random/tests/test_generator_mt19937_regressions.py</summary>

**m172**

````text
...............                                                          [100%]
15 passed in 0.30s
pytest exit code 0
````

</details>

<details><summary>numpy/random/tests/test_random.py</summary>

**m173**

````text
........................................................................ [ 51%]
..............................................................sss....    [100%]
138 passed, 3 skipped in 0.94s
pytest exit code 0
````

</details>

<details><summary>numpy/random/tests/test_randomstate.py</summary>

**m174**

````text
........................
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/random/tests/test_randomstate.py::TestSetState::test_pickle`.

**m174-r001**

````text
........s............................................................... [ 46%]
.....................................................sss............F... [ 93%]
..........                                                               [100%]
=================================== FAILURES ===================================
mtrand.pyx:4377: numpy.core._exceptions._ArrayMemoryError: Unable to allocate 22.9 MiB for an array with shape (1000000, 6) and data type int32
=========================== short test summary info ============================
FAILED ../upstream/numpy/random/tests/test_randomstate.py::test_integer_repeat[multinomial]
1 failed, 149 passed, 4 skipped, 25 deselected in 1.89s
pytest exit code 1
````

</details>

<details><summary>numpy/random/tests/test_randomstate_regression.py</summary>

**m175**

````text
..............s....                                                      [100%]
18 passed, 1 skipped in 0.31s
pytest exit code 0
````

</details>

<details><summary>numpy/random/tests/test_regression.py</summary>

**m176**

````text
...........                                                              [100%]
11 passed in 0.28s
pytest exit code 0
````

</details>

<details><summary>numpy/random/tests/test_seed_sequence.py</summary>

**m177**

````text
..                                                                       [100%]
2 passed in 0.17s
pytest exit code 0
````

</details>

<details><summary>numpy/random/tests/test_smoke.py</summary>

**m178**

````text
.s..................................................
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/random/tests/test_smoke.py::TestMT19937::test_pickle`.

**m178-r001**

````text
........................................................................ [ 14%]
........................................................................ [ 29%]
........................................................................ [ 43%]
..........
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/random/tests/test_smoke.py::TestPhilox::test_pickle`.

**m178-r002**

````text
............ss.................................................
````

SAT exit 1. WebAssembly indirect call type mismatch. Last checkpoint `numpy/random/tests/test_smoke.py::TestSFC64::test_pickle`.

**m178-r003**

````text
........................................................................ [ 35%]
........................................................................ [ 70%]
............................................................             [100%]
204 passed, 344 deselected in 1.26s
pytest exit code 0
````

</details>

<details><summary>numpy/testing/tests/test_utils.py</summary>

**m179**

````text
........................................................................ [ 51%]
...................................................................      [100%]
139 passed in 1.33s
pytest exit code 0
````

</details>

<details><summary>numpy/tests/test__all__.py</summary>

**m180**

````text
.                                                                        [100%]
1 passed in 0.11s
pytest exit code 0
````

</details>

<details><summary>numpy/tests/test_ctypeslib.py</summary>

**m181**

````text
ss.....ssssssssssssssss                                                  [100%]
5 passed, 18 skipped in 0.22s
pytest exit code 0
````

</details>

<details><summary>numpy/tests/test_lazyloading.py</summary>

**m182**

````text
.                                                                        [100%]
1 passed in 0.95s
pytest exit code 0
````

</details>

<details><summary>numpy/tests/test_matlib.py</summary>

**m183**

````text
........                                                                 [100%]
8 passed in 0.17s
pytest exit code 0
````

</details>

<details><summary>numpy/tests/test_numpy_config.py</summary>

**m184**

````text
ssss                                                                     [100%]
4 skipped in 0.10s
pytest exit code 0
````

</details>

<details><summary>numpy/tests/test_numpy_version.py</summary>

**m185**

````text
..                                                                       [100%]
2 passed in 0.14s
pytest exit code 0
````

</details>

<details><summary>numpy/tests/test_public_api.py</summary>

**m186**

````text
.s...sFFFF.....                                                          [100%]
=================================== FAILURES ===================================
/upstream/numpy/tests/test_public_api.py:361: AssertionError: Found unexpected modules: ['numpy.distutils']
/upstream/numpy/tests/test_public_api.py:427: AttributeError: module 'numpy.ctypeslib' has no attribute 'as_ctypes_type'
/upstream/numpy/tests/test_public_api.py:465: AssertionError: Modules in the public API that cannot be imported: ['numpy.f2py']
<frozen posixpath>:77: TypeError: expected str, bytes or os.PathLike object, not NoneType
=========================== short test summary info ============================
FAILED ../upstream/numpy/tests/test_public_api.py::test_all_modules_are_expected
FAILED ../upstream/numpy/tests/test_public_api.py::test_all_modules_are_expected_2
FAILED ../upstream/numpy/tests/test_public_api.py::test_api_importable - Asse...
FAILED ../upstream/numpy/tests/test_public_api.py::test_array_api_entry_point
4 failed, 9 passed, 2 skipped in 0.61s
pytest exit code 1
````

</details>

<details><summary>numpy/tests/test_reloading.py</summary>

**m187**

````text
..s                                                                      [100%]
2 passed, 1 skipped in 0.16s
pytest exit code 0
````

</details>

<details><summary>numpy/tests/test_scripts.py</summary>

**m188**

````text
xxxs                                                                     [100%]
1 skipped, 3 xfailed in 0.17s
pytest exit code 0
````

</details>

<details><summary>numpy/tests/test_warnings.py</summary>

**m189**

````text
F                                                                        [100%]
=================================== FAILURES ===================================
/upstream/numpy/tests/test_warnings.py:35: AttributeError: 'Constant' object has no attribute 's'
=========================== short test summary info ============================
FAILED ../upstream/numpy/tests/test_warnings.py::test_warning_calls - Attribu...
1 failed in 0.11s
pytest exit code 1
````

</details>

<details><summary>numpy/typing/tests/test_isfile.py</summary>

**m190**

````text
F                                                                        [100%]
=================================== FAILURES ===================================
/upstream/numpy/typing/tests/test_isfile.py:32: AssertionError
=========================== short test summary info ============================
FAILED ../upstream/numpy/typing/tests/test_isfile.py::TestIsFile::test_isfile
1 failed in 0.17s
pytest exit code 1
````

</details>

<details><summary>numpy/typing/tests/test_runtime.py</summary>

**m191**

````text
.....................x...                                                [100%]
24 passed, 1 xfailed in 0.17s
pytest exit code 0
````

</details>

<details><summary>numpy/typing/tests/test_typing.py</summary>

**m192**

````text

==================================== ERRORS ====================================
______________ ERROR collecting numpy/typing/tests/test_typing.py ______________
E   pytest.PytestRemovedIn9Warning: Marks applied to fixtures have no effect
    See docs: https://docs.pytest.org/en/stable/deprecations.html#applying-a-mark-to-a-fixture-function
=========================== short test summary info ============================
ERROR ../upstream/numpy/typing/tests/test_typing.py - pytest.PytestRemovedIn9...
1 error in 0.11s
pytest exit code 1
````

</details>

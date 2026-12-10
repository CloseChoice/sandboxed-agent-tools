# NumPy 1.26.0b1 pytest report for SAT

Run on 2026-12-10 on Linux x86-64, using the WASI CPython 3.14 guest from SAT commit `fddfb41`. All **193 upstream test modules** were submitted. **22,015 distinct test IDs** were collected. **20,400 passed**, **71 failed**, and **5 had a setup or teardown error**. Another 56 modules stopped during collection, so the total number of cases in those modules is unknown.

## Results

| Outcome | Distinct collected test IDs |
|---|---:|
| Passed | 20,400 |
| Failed | 71 |
| Skipped | 1,466 |
| Expected failure | 26 |
| Unexpected pass | 1 |
| Setup or teardown error | 5 |
| Interrupted before pytest recorded an outcome | 46 |
| **Total** | **22,015** |

The table counts a node once across retries. A fixture error takes precedence over its call result. The counts include five individual follow-ups that passed in fresh guests. Collection errors are counted by module in the next table. Deselecting previously attempted tests on a retry does not add to the skip count. Every known test ID either produced an outcome or was the active case in a trapped guest.

## What stopped collection

| First observed blocker | Modules | Example | Explanation |
|---|---:|---|---|
| `fileinput` | 28 | `numpy/f2py/tests/test_abstract_interface.py` | Pure-Python stdlib dependency of numpy.f2py.crackfortran; omitted from this snapshot. |
| `distutils` | 15 | `numpy/distutils/tests/test_build_ext.py` | The old numpy.distutils tests import distutils, which is absent from CPython 3.14’s stdlib. |
| `ctypes` | 4 | `numpy/core/tests/test_casting_unittests.py` | The Python wrapper is absent. Adding its stdlib source exposed the missing native _ctypes extension. |
| `MemoryError` | 3 | `numpy/core/tests/test_multiarray.py` | The module exhausted guest memory during collection, before it produced test IDs. |
| `wasm trap: indirect call type mismatch` | 1 | `numpy/core/tests/test_arraymethod.py` | The guest trapped during collection in libpython3.14.so!cfunction_call. The trace establishes a mismatched indirect call; it does not identify a source-level defect. |
| `mmap` | 1 | `numpy/core/tests/test_memmap.py` | The memory-mapped array tests require the mmap module; the WASI guest has no such extension. |
| `_ast_unparse` | 1 | `numpy/core/tests/test_scalar_methods.py` | The AST unparser loads this stdlib helper on first use; it is missing in the snapshot. |
| `code` | 1 | `numpy/core/tests/test_scalarprint.py` | A stdlib import failed before pytest could execute the module. |
| `multiprocessing` | 1 | `numpy/lib/tests/test_io.py` | test_io imports Value and get_context at module scope. The guest also lacks _multiprocessing and os.fork. |
| `pytest fixture-mark deprecation` | 1 | `numpy/typing/tests/test_typing.py` | pytest 8.4.2 warns about a marked fixture. NumPy’s warnings-as-errors configuration promotes the warning to an error. |

The 28 `fileinput` errors share one import path. A diagnostic rerun of `test_block_docstring.py` with read-only stdlib sources from the pinned componentizer advanced through collection and skipped because no C compiler was available. A separate rerun of `test_casting_unittests.py` with the same sources reached `ModuleNotFoundError: No module named '_ctypes'` (the native extension). These diagnostic runs are excluded from the totals.

## Failures after collection

* **Processes and threads.** CPU-feature tests launch a child interpreter with different environment variables. Guest `subprocess` raised `OSError: [Errno 58] wasi does not support processes.` An independent capability probe also found that `threading.Thread.start()` raises `RuntimeError: can't start new thread`. The process errors and the import-time multiprocessing error occur at different stages.
* **Memory and deadlines.** This branch applies a 64 MiB Wasm memory limit and a 30-second execution deadline per invocation. `test_dirichlet_moderately_small_alpha` requested a single 458 MiB allocation. Other failures involved smaller allocations after the heap was already in use. Six pytest sessions exited with internal errors under memory pressure, including failures in the progress hook. Resuming the remaining cases avoids charging those cases an earlier session’s memory use. Both fuzz cases active when their module hit the deadline passed when run alone. See the individual outputs below.
* **Wasm calls and recursion.** Of the 46 collected cases with no final pytest outcome, 44 hit an indirect-call type mismatch and two exhausted the Wasm call stack. Pickling arrays, structured dtypes and random generators recurs among the mismatches. The stack-exhaustion tests are `test_object_array_self_reference` and `test_object_array_circular_reference`. One further mismatch in `test_arraymethod.py` occurred during collection and is counted in the collection table.
* **Filesystem and native APIs.** NumPy file-descriptor operations such as `fromfile` and `tofile` returned `OSError: [Errno 58] Not supported` even with writable scratch space. Separate tests attempted to open `/dev/null`, which was outside the guest mounts. Finalizing some file objects produced resource warnings that the upstream configuration treats as errors.
* **Numerical and Python-version expectations.** The `exp` and `exp2` exception tests expected `FloatingPointError` and observed no exception. Reference-count assertions failed in DLPack and iterator tests. A warnings test expected an AST `Constant.s` attribute. Docstring formatting, indexing and public-API assertions also differed. These are observed behavior differences; the run alone cannot assign each one to NumPy, CPython 3.14 or the WASI port.
* **Package metadata and imports.** The array API entry-point test encountered a path conversion error with a `None` value. The environment exposes metadata from an in-memory ZIP. Diagnostic Hypothesis entry-point discovery also reached `zipfile.Path.__str__` with no filename. Other public-API checks encountered unavailable `numpy.f2py` or ctypes functionality. The module outputs give the particular assertions.

## Environment and method

The existing `demo` contains NumPy and idna. A full-suite attempt on that component with the runner mounted read-only trapped during collection. The reported module runs used `numpy-pytest`, a companion rebuilt with **the same NumPy and idna pins plus the test packages**. NumPy operations and pytest ran inside SAT. The Python process on the host scheduled runs and collected text files.

| Package | Version | Role |
|---|---|---|
| NumPy | 1.26.0b1 | Local CPython 3.14 WASI artifact |
| idna | 3.10 | Original demo dependency |
| pytest | 8.4.2 | Test runner |
| iniconfig / packaging / pluggy / Pygments | 2.1.0 / 25.0 / 1.6.0 / 2.19.2 | pytest dependency wheels |
| Hypothesis | 6.140.0 | Imported by NumPy’s upstream conftest |
| attrs / sortedcontainers | 25.3.0 / 2.4.0 | Hypothesis dependency wheels |

The generic wheel recipes are the exact pins in [packages/generic.txt](packages/generic.txt). The upstream source revision is `7bc18034031f32e5d03bb646c472dabd1623e9d5`. All 193 test module files occur in the local NumPy artifact. The harness restored the package and upstream test fixtures read-only at `/1` and gave each invocation its own writable `/scratch`. The primary results use the test-enabled snapshot’s own stdlib. No network, host site-packages, or external compiler was granted to guest tests.

The runner preserved upstream `pytest.ini` and its warning policy, used `--continue-on-collection-errors --capture=sys --assert=plain --tb=line`, disabled cache, interactive debugging and faulthandler plugins, and loaded the Hypothesis pytest plugin explicitly. Plain assertions avoid rewriting an already snapshotted plugin; they give less assertion detail. A single whole-suite run trapped before completion. Subsequent invocations used one test file per guest, recorded phase outcomes as tests ran, then resumed after interrupted cases in fresh guests.

The 246 module and resume invocations plus five individual retries produced 45 indirect-call traps, two stack-exhaustion traps and two SAT deadline exits. The appendix identifies the command target, exit status, last test and SAT diagnostic for interrupted invocations.

## Reproduce

```bash
# From the feat/python-local-packages worktree
export SAT_HOME="$PWD/sat/target/demo-registry"
SAT="$PWD/sat/target/debug/sat"
# The tested numpy-pytest is registered here. To build it in a fresh registry:
# "$SAT" python-venv install --packages-dir packages \
#   "numpy==1.26.0b1,idna==3.10,pytest==8.4.2,hypothesis==6.140.0" --name numpy-pytest
python3 packages/numpy/1.26.0b1/run_numpy_suite.py \
  --sat "$SAT" --registry "$SAT_HOME" --work "$PWD/sat/target/numpy-suite-rerun"
```

The runner requires a fresh output directory and the built NumPy `package.wasm`. The [NumPy recipe](packages/numpy/1.26.0b1/recipe.toml) pins the input artifact. The optional `--source` argument accepts the previously downloaded upstream source archive and verifies its SHA-256. Timing-sensitive outcomes may vary.

## Captured pytest output

Each section contains the terminal output pytest flushed, including resume attempts. A trap can leave only progress dots or an empty output file. In those cases the SAT status, diagnostic and last checkpoint follow the captured output. The wrapper’s `pytest exit code N` line records the in-guest return value.

<details><summary>numpy/_pyinstaller/test_pyinstaller.py</summary>

**m000**

````text
ss                                                                       [100%]
2 skipped in 0.07s
pytest exit code 0
````

</details>

<details><summary>numpy/array_api/tests/test_array_object.py</summary>

**m001**

````text
........................                                                 [100%]
24 passed in 4.16s
pytest exit code 0
````

</details>

<details><summary>numpy/array_api/tests/test_creation_functions.py</summary>

**m002**

````text
..............                                                           [100%]
14 passed in 0.27s
pytest exit code 0
````

</details>

<details><summary>numpy/array_api/tests/test_data_type_functions.py</summary>

**m003**

````text
.....                                                                    [100%]
5 passed in 0.23s
pytest exit code 0
````

</details>

<details><summary>numpy/array_api/tests/test_elementwise_functions.py</summary>

**m004**

````text
..                                                                       [100%]
2 passed in 0.33s
pytest exit code 0
````

</details>

<details><summary>numpy/array_api/tests/test_indexing_functions.py</summary>

**m005**

````text
....                                                                     [100%]
4 passed in 0.18s
pytest exit code 0
````

</details>

<details><summary>numpy/array_api/tests/test_manipulation_functions.py</summary>

**m006**

````text
...                                                                      [100%]
3 passed in 0.22s
pytest exit code 0
````

</details>

<details><summary>numpy/array_api/tests/test_set_functions.py</summary>

**m007**

````text
..                                                                       [100%]
2 passed in 4.92s
pytest exit code 0
````

</details>

<details><summary>numpy/array_api/tests/test_sorting_functions.py</summary>

**m008**

````text
....                                                                     [100%]
4 passed in 0.19s
pytest exit code 0
````

</details>

<details><summary>numpy/array_api/tests/test_validation.py</summary>

**m009**

````text
...                                                                      [100%]
3 passed in 0.19s
pytest exit code 0
````

</details>

<details><summary>numpy/compat/tests/test_compat.py</summary>

**m010**

````text
.                                                                        [100%]
1 passed in 0.13s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test__exceptions.py</summary>

**m011**

No pytest terminal output was flushed.


SAT exit 1. Last checkpoint: `numpy/core/tests/test__exceptions.py::TestArrayMemoryError::test_pickling`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7542d - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e77f76 - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m011-r001**

````text
..........                                                               [100%]
10 passed, 1 deselected in 0.20s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_abc.py</summary>

**m012**

````text
.....                                                                    [100%]
5 passed in 0.24s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_api.py</summary>

**m013**

````text
..............................................................           [100%]
62 passed in 1.16s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_argparse.py</summary>

**m014**

````text
.....                                                                    [100%]
5 passed in 0.18s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_array_coercion.py</summary>

**m015**

````text
.............................................................x.......... [ 34%]
........................................................................ [ 69%]
...................................................s............         [100%]
206 passed, 1 skipped, 1 xfailed in 0.97s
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

No pytest terminal output was flushed.


SAT exit 1. Last checkpoint: `numpy/core/tests/test_arraymethod.py`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c60a18 - libpython3.14.so!cfunction_call
    1: 0x2bf98f4 - libpython3.14.so!_PyObject_MakeTpCall
    2: 0x2bfa2ce - libpython3.14.so!PyObject_Vectorcall
    3: 0x2d7c7e3 - libpython3.14.so!_PyEval_EvalFrameDefault
    4: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    5: 0x2d6e0f8 - libpython3.14.so!builtin___build_class__
    6: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
    7: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall
    8: 0x2d7c7e3 - libpython3.14.so!_PyEval_EvalFrameDefault
    9: 0x2d73f8d - libpython3.14.so!PyEval_EvalCode
   10: 0x2d6f8a8 - libpython3.14.so!builtin_exec
   11: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   12: 0x2bfa161 - libpython3.14.so!_PyVectorcall_Call
   13: 0x2bfa409 - libpython3.14.so!_PyObject_Call
   14: 0x2bfa4ae - libpython3.14.so!PyObject_Call
   15: 0x2d799c9 - libpython3.14.so!_PyEval_EvalFrameDefault
   16: 0x2d88017 - libpython3.14.so!_PyEval_Vector
   17: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
   18: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
   19: 0x2c0b09b - libpython3.14.so!property_descr_get

Caused by:
    wasm trap: indirect call type mismatch
````

</details>

<details><summary>numpy/core/tests/test_arrayprint.py</summary>

**m018**

````text
..x............................................................          [100%]
62 passed, 1 xfailed in 5.23s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_casting_floatingpoint_errors.py</summary>

**m019**

````text
ssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssss [ 39%]
ssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssss [ 78%]
sssssssssssssssssssssssssssssssssssssss                                  [100%]
183 skipped in 0.69s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_casting_unittests.py</summary>

**m020**

````text

==================================== ERRORS ====================================
_________ ERROR collecting numpy/core/tests/test_casting_unittests.py __________
ImportError while importing test module '/1/numpy/core/tests/test_casting_unittests.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/core/tests/test_casting_unittests.py:13: in <module>
    import ctypes
E   ModuleNotFoundError: No module named 'ctypes'
=========================== short test summary info ============================
ERROR ../1/numpy/core/tests/test_casting_unittests.py
1 error in 0.48s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_conversion_utils.py</summary>

**m021**

````text
...........................                                              [100%]
27 passed in 0.34s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_cpu_dispatcher.py</summary>

**m022**

````text
.                                                                        [100%]
1 passed in 0.21s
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
FAILED ../1/numpy/core/tests/test_cpu_features.py::TestEnvPrivation::test_runtime_feature_selection
FAILED ../1/numpy/core/tests/test_cpu_features.py::TestEnvPrivation::test_both_enable_disable_set[feature-feature]
FAILED ../1/numpy/core/tests/test_cpu_features.py::TestEnvPrivation::test_both_enable_disable_set[feature-same]
3 failed, 8 skipped in 0.24s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_custom_dtypes.py</summary>

**m024**

````text
.................................
````

SAT exit 1. Last checkpoint: `numpy/core/tests/test_custom_dtypes.py::test_type_pickle`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e6ac15 - libpython3.14.so!dump
   11: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   12: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   13: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall
   14: 0x2d7c7e3 - libpython3.14.so!_PyEval_EvalFrameDefault
   15: 0x2d88017 - libpython3.14.so!_PyEval_Vector
   16: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
   17: 0x2bf9a40 - libpython3.14.so!_PyObject_VectorcallDictTstate
   18: 0x2bfa974 - libpython3.14.so!_PyObject_Call_Prepend
   19: 0x2c9c6fb - libpython3.14.so!slot_tp_call

Caused by:
    wasm trap: indirect call type mismatch
````

**m024-r001**

No pytest terminal output was flushed.


SAT exit 1. Last checkpoint: `numpy/core/tests/test_custom_dtypes.py::test_is_numeric`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bf9a40 - libpython3.14.so!_PyObject_VectorcallDictTstate
    8: 0x2bfa974 - libpython3.14.so!_PyObject_Call_Prepend
    9: 0x2c9c6fb - libpython3.14.so!slot_tp_call
   10: 0x2bf98f4 - libpython3.14.so!_PyObject_MakeTpCall
   11: 0x2bfa2ce - libpython3.14.so!PyObject_Vectorcall
   12: 0x2d7a9a7 - libpython3.14.so!_PyEval_EvalFrameDefault
   13: 0x2d88017 - libpython3.14.so!_PyEval_Vector
   14: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
   15: 0x2bf9a40 - libpython3.14.so!_PyObject_VectorcallDictTstate
   16: 0x2bfa974 - libpython3.14.so!_PyObject_Call_Prepend
   17: 0x2c9c6fb - libpython3.14.so!slot_tp_call
   18: 0x2bfa47c - libpython3.14.so!_PyObject_Call
   19: 0x2bfa4ae - libpython3.14.so!PyObject_Call

Caused by:
    wasm trap: indirect call type mismatch
````

</details>

<details><summary>numpy/core/tests/test_cython.py</summary>

**m025**

````text
ssssss                                                                   [100%]
6 skipped in 0.22s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_datetime.py</summary>

**m026**

````text
........................................................................ [ 27%]
.
````

SAT exit 1. Last checkpoint: `numpy/core/tests/test_datetime.py::TestDateTime::test_pickle`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e6ac15 - libpython3.14.so!dump
   13: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   14: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   15: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall
   16: 0x2d7a9a7 - libpython3.14.so!_PyEval_EvalFrameDefault
   17: 0x2d88017 - libpython3.14.so!_PyEval_Vector
   18: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
   19: 0x2bfcd3e - libpython3.14.so!method_vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m026-r001**

````text
..................sss...........sss..................s..............s... [ 38%]
........................................................................ [ 77%]
.............x..........x..x..........x....                              [100%]
175 passed, 8 skipped, 74 deselected, 4 xfailed in 1.10s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_defchararray.py</summary>

**m027**

````text
........................................................................ [ 80%]
.................                                                        [100%]
89 passed in 0.59s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_deprecations.py</summary>

**m028**

````text
.s...............FF....................F...F............................ [ 58%]
...................................................                      [100%]
=================================== FAILURES ===================================
/1/numpy/core/tests/test_deprecations.py:329: OSError: [Errno 58] Not supported
/1/numpy/core/tests/test_deprecations.py:329: OSError: [Errno 58] Not supported
/1/numpy/core/_internal.py:352: AttributeError: 'NoneType' object has no attribute 'c_void_p'
/1/numpy/core/_internal.py:352: AttributeError: 'NoneType' object has no attribute 'c_void_p'
=========================== short test summary info ============================
FAILED ../1/numpy/core/tests/test_deprecations.py::TestFromStringAndFileInvalidData::test_deprecate_unparsable_data_file[,invalid_data]
FAILED ../1/numpy/core/tests/test_deprecations.py::TestFromStringAndFileInvalidData::test_deprecate_unparsable_data_file[invalid_sep]
FAILED ../1/numpy/core/tests/test_deprecations.py::TestCtypesGetter::test_deprecated[get_as_parameter]
FAILED ../1/numpy/core/tests/test_deprecations.py::TestCtypesGetter::test_not_deprecated[_as_parameter_]
4 failed, 118 passed, 1 skipped in 0.77s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_dlpack.py</summary>

**m029**

````text
F..F.......................................................              [100%]
=================================== FAILURES ===================================
/1/numpy/core/tests/test_dlpack.py:13: AssertionError
/1/numpy/core/tests/test_dlpack.py:36: AssertionError
=========================== short test summary info ============================
FAILED ../1/numpy/core/tests/test_dlpack.py::TestDLPack::test_dunder_dlpack_refcount
FAILED ../1/numpy/core/tests/test_dlpack.py::TestDLPack::test_from_dlpack_refcount
2 failed, 57 passed in 0.43s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_dtype.py</summary>

**m030**

````text

==================================== ERRORS ====================================
_______________ ERROR collecting numpy/core/tests/test_dtype.py ________________
ImportError while importing test module '/1/numpy/core/tests/test_dtype.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/core/tests/test_dtype.py:4: in <module>
    import ctypes
E   ModuleNotFoundError: No module named 'ctypes'
=========================== short test summary info ============================
ERROR ../1/numpy/core/tests/test_dtype.py
1 error in 0.49s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_einsum.py</summary>

**m031**

````text
......................F............................................      [100%]
=================================== FAILURES ===================================
/1/numpy/core/tests/test_einsum.py:786: numpy.core._exceptions._ArrayMemoryError: Unable to allocate 35.2 MiB for an array with shape (9216000,) and data type int32
=========================== short test summary info ============================
FAILED ../1/numpy/core/tests/test_einsum.py::TestEinsum::test_einsum_broadcast
1 failed, 66 passed in 3.15s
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
13 passed in 8.49s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_function_base.py</summary>

**m034**

````text
.....................................                                    [100%]
37 passed in 0.53s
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
INTERNALERROR>   File "<string>", line 36, in pytest_runtest_logreport
INTERNALERROR> MemoryError

10 passed, 1 error in 0.31s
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
INTERNALERROR>   File "<string>", line 45, in pytest_runtest_logreport
INTERNALERROR> MemoryError

1 failed, 9 passed, 11 deselected, 1 error in 0.44s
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
INTERNALERROR>   File "<string>", line 42, in pytest_runtest_logreport
INTERNALERROR> MemoryError

10 passed, 22 deselected, 1 error in 0.37s
pytest exit code 3
````

**m036-r003**

````text
..s.                                                                     [100%]
3 passed, 1 skipped, 33 deselected in 0.23s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_hashtable.py</summary>

**m037**

````text
.........                                                                [100%]
9 passed in 0.19s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_indexerrors.py</summary>

**m038**

````text
........                                                                 [100%]
8 passed in 0.21s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_indexing.py</summary>

**m039**

````text
..................................................s.................FF.. [ 86%]
...........                                                              [100%]
=================================== FAILURES ===================================
/1/numpy/core/tests/test_indexing.py:1160: AssertionError:
/1/numpy/core/tests/test_indexing.py:1160: AssertionError:
=========================== short test summary info ============================
FAILED ../1/numpy/core/tests/test_indexing.py::TestMultiIndexingAutomated::test_multidim
FAILED ../1/numpy/core/tests/test_indexing.py::TestMultiIndexingAutomated::test_1d
2 failed, 80 passed, 1 skipped in 0.48s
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
/1/numpy/core/tests/test_item_selection.py:59: AssertionError
=========================== short test summary info ============================
FAILED ../1/numpy/core/tests/test_item_selection.py::TestTake::test_refcounting
1 failed, 265 passed in 1.03s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_limited_api.py</summary>

**m041**

````text
s                                                                        [100%]
1 skipped in 0.20s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_longdouble.py</summary>

**m042**

````text
.............FEFEFE..F.sss...........s.                                  [100%]
==================================== ERRORS ====================================
____________ ERROR at teardown of TestFileBased.test_fromfile_bogus ____________
E   ResourceWarning: unclosed file <_io.BufferedReader name='/scratch/tmpk24m264l'>

The above exception was the direct cause of the following exception:
E   pytest.PytestUnraisableExceptionWarning: Exception ignored while finalizing file <_io.FileIO name='/scratch/tmpk24m264l' mode='rb' closefd=True>: None
___________ ERROR at teardown of TestFileBased.test_fromfile_complex ___________
E   ResourceWarning: unclosed file <_io.BufferedReader name='/scratch/tmpe5nvglm_'>

The above exception was the direct cause of the following exception:
E   pytest.PytestUnraisableExceptionWarning: Exception ignored while finalizing file <_io.FileIO name='/scratch/tmpe5nvglm_' mode='rb' closefd=True>: None
_______________ ERROR at teardown of TestFileBased.test_fromfile _______________
E   ResourceWarning: unclosed file <_io.BufferedReader name='/scratch/tmphir9h843'>

The above exception was the direct cause of the following exception:
E   pytest.PytestUnraisableExceptionWarning: Exception ignored while finalizing file <_io.FileIO name='/scratch/tmphir9h843' mode='rb' closefd=True>: None
=================================== FAILURES ===================================
/1/numpy/core/tests/test_longdouble.py:154: OSError: [Errno 58] Not supported
/1/numpy/core/tests/test_longdouble.py:164: OSError: [Errno 58] Not supported
/1/numpy/core/tests/test_longdouble.py:245: OSError: [Errno 58] Not supported
/1/numpy/core/tests/test_longdouble.py:270: OSError: [Errno 58] Not supported
=========================== short test summary info ============================
FAILED ../1/numpy/core/tests/test_longdouble.py::TestFileBased::test_fromfile_bogus
FAILED ../1/numpy/core/tests/test_longdouble.py::TestFileBased::test_fromfile_complex
FAILED ../1/numpy/core/tests/test_longdouble.py::TestFileBased::test_fromfile
FAILED ../1/numpy/core/tests/test_longdouble.py::TestFileBased::test_tofile_roundtrip
ERROR ../1/numpy/core/tests/test_longdouble.py::TestFileBased::test_fromfile_bogus
ERROR ../1/numpy/core/tests/test_longdouble.py::TestFileBased::test_fromfile_complex
ERROR ../1/numpy/core/tests/test_longdouble.py::TestFileBased::test_fromfile
4 failed, 28 passed, 4 skipped, 3 errors in 0.38s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_machar.py</summary>

**m043**

````text
.                                                                        [100%]
1 passed in 0.15s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_mem_overlap.py</summary>

**m044**

````text
....
````

SAT exit 1. Last checkpoint: `numpy/core/tests/test_mem_overlap.py::test_may_share_memory_easy_fuzz`.

````text
Error: tool exceeded 30 seconds

Caused by:
    deadline has elapsed
````

**m044-r001**

````text
........
````

SAT exit 1. Last checkpoint: `numpy/core/tests/test_mem_overlap.py::TestUFunc::test_unary_ufunc_call_fuzz`.

````text
Error: tool exceeded 30 seconds

Caused by:
    deadline has elapsed
````

**m044-r002**

````text
FFFF.F.....                                                              [100%]
=================================== FAILURES ===================================
/1/numpy/core/tests/test_mem_overlap.py:620: numpy.core._exceptions._ArrayMemoryError: Unable to allocate 6.77 MiB for an array with shape (7, 13, 8, 21, 29) and data type complex128
/1/numpy/core/tests/test_mem_overlap.py:584: numpy.core._exceptions._ArrayMemoryError: Unable to allocate 866. KiB for an array with shape (7, 13, 8, 21, 29) and data type int16
_bounded_integers.pyx:1434: numpy.core._exceptions._ArrayMemoryError: Unable to allocate 1.69 MiB for an array with shape (7, 13, 8, 21, 29) and data type int32
_bounded_integers.pyx:1434: numpy.core._exceptions._ArrayMemoryError: Unable to allocate 1.69 MiB for an array with shape (7, 13, 8, 21, 29) and data type int32
_common.pyx:307: numpy.core._exceptions._ArrayMemoryError: Unable to allocate 3.38 MiB for an array with shape (7, 13, 8, 21, 29) and data type float64
=========================== short test summary info ============================
FAILED ../1/numpy/core/tests/test_mem_overlap.py::TestUFunc::test_unary_ufunc_call_complex_fuzz
FAILED ../1/numpy/core/tests/test_mem_overlap.py::TestUFunc::test_binary_ufunc_accumulate_fuzz
FAILED ../1/numpy/core/tests/test_mem_overlap.py::TestUFunc::test_binary_ufunc_reduce_fuzz
FAILED ../1/numpy/core/tests/test_mem_overlap.py::TestUFunc::test_binary_ufunc_reduceat_fuzz
FAILED ../1/numpy/core/tests/test_mem_overlap.py::TestUFunc::test_unary_gufunc_fuzz
5 failed, 6 passed, 14 deselected in 9.32s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_mem_policy.py</summary>

**m045**

````text
ssssssssss                                                               [100%]
10 skipped in 0.23s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_memmap.py</summary>

**m046**

````text

==================================== ERRORS ====================================
_______________ ERROR collecting numpy/core/tests/test_memmap.py _______________
ImportError while importing test module '/1/numpy/core/tests/test_memmap.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/core/tests/test_memmap.py:3: in <module>
    import mmap
E   ModuleNotFoundError: No module named 'mmap'
=========================== short test summary info ============================
ERROR ../1/numpy/core/tests/test_memmap.py
1 error in 0.35s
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
ERROR ../1/numpy/core/tests/test_multiarray.py - MemoryError
1 error in 0.31s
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
/1/numpy/core/tests/test_nditer.py:70: AssertionError
/1/numpy/core/tests/test_nditer.py:1126: AssertionError
/1/numpy/core/tests/test_nditer.py:3010: numpy.core._exceptions._ArrayMemoryError: Unable to allocate 3.44 MiB for an array with shape (10, 8192) and data type <U11
=========================== short test summary info ============================
FAILED ../1/numpy/core/tests/test_nditer.py::test_iter_refcount - AssertionError
FAILED ../1/numpy/core/tests/test_nditer.py::test_iter_object_arrays_conversions
FAILED ../1/numpy/core/tests/test_nditer.py::test_object_iter_cleanup - numpy...
ERROR ../1/numpy/core/tests/test_nditer.py::test_debug_print - OSError: [Errn...
ERROR ../1/numpy/core/tests/test_nditer.py::test_debug_print - OSError: [Errn...
3 failed, 798 passed, 1 skipped, 2 errors in 10.32s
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
................................................XF...................... [ 94%]
........................................................................ [ 99%]
.........                                                                [100%]
=================================== FAILURES ===================================
/1/hypothesis/internal/lambda_sources.py:362: MemoryError
=========================== short test summary info ============================
FAILED ../1/numpy/core/tests/test_numeric.py::TestClip::test_clip_property - ...
1 failed, 1362 passed, 11 skipped, 2 xfailed, 1 xpassed in 12.41s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_numerictypes.py</summary>

**m051**

````text
........................................................................ [ 61%]
..............................................                           [100%]
118 passed in 0.58s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_overrides.py</summary>

**m052**

````text
........................................................................ [ 52%]
.............................................FF...................       [100%]
=================================== FAILURES ===================================
/1/numpy/core/tests/test_overrides.py:669: OSError: [Errno 58] Not supported
/1/numpy/core/tests/test_overrides.py:669: OSError: [Errno 58] Not supported
=========================== short test summary info ============================
FAILED ../1/numpy/core/tests/test_overrides.py::TestArrayLike::test_array_like_fromfile[True]
FAILED ../1/numpy/core/tests/test_overrides.py::TestArrayLike::test_array_like_fromfile[False]
2 failed, 136 passed in 0.69s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_print.py</summary>

**m053**

````text
......................                                                   [100%]
22 passed in 0.27s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_protocols.py</summary>

**m054**

````text
..                                                                       [100%]
2 passed in 0.18s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_records.py</summary>

**m055**

````text
...................F.....
````

SAT exit 1. Last checkpoint: `numpy/core/tests/test_records.py::TestRecord::test_pickle_1`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e780ae - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m055-r001**

No pytest terminal output was flushed.


SAT exit 1. Last checkpoint: `numpy/core/tests/test_records.py::TestRecord::test_pickle_2`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e780ae - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m055-r002**

No pytest terminal output was flushed.


SAT exit 1. Last checkpoint: `numpy/core/tests/test_records.py::TestRecord::test_pickle_3`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7542d - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e77f76 - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m055-r003**

No pytest terminal output was flushed.


SAT exit 1. Last checkpoint: `numpy/core/tests/test_records.py::TestRecord::test_pickle_void`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7542d - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e77f76 - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m055-r004**

````text
............                                                             [100%]
12 passed, 29 deselected in 0.31s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_regression.py</summary>

**m056**

````text
..
````

SAT exit 1. Last checkpoint: `numpy/core/tests/test_regression.py::TestRegression::test_pickle_transposed`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e780ae - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6a705 - libpython3.14.so!_pickle_dump
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m056-r001**

````text
.......
````

SAT exit 1. Last checkpoint: `numpy/core/tests/test_regression.py::TestRegression::test_char_dump`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e780ae - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6a705 - libpython3.14.so!_pickle_dump
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m056-r002**

````text
............................xx
````

SAT exit 1. Last checkpoint: `numpy/core/tests/test_regression.py::TestRegression::test_unpickle_dtype_with_object`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e6ac15 - libpython3.14.so!dump
   13: 0x2e6a705 - libpython3.14.so!_pickle_dump
   14: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   15: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall
   16: 0x2d7a9a7 - libpython3.14.so!_PyEval_EvalFrameDefault
   17: 0x2d88017 - libpython3.14.so!_PyEval_Vector
   18: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
   19: 0x2bfcd3e - libpython3.14.so!method_vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m056-r003**

````text
................................................................
````

SAT exit 1. Last checkpoint: `numpy/core/tests/test_regression.py::TestRegression::test_unicode_scalar`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7542d - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e77f76 - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m056-r004**

````text
.....................
````

SAT exit 1. Last checkpoint: `numpy/core/tests/test_regression.py::TestRegression::test_dot_alignment_sse2`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e780ae - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m056-r005**

````text
..............
````

SAT exit 1. Last checkpoint: `numpy/core/tests/test_regression.py::TestRegression::test_void_scalar_constructor`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e780ae - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m056-r006**

````text
..................s..............F.................
````

SAT exit 1. Last checkpoint: `numpy/core/tests/test_regression.py::TestRegression::test_object_array_self_reference`.

````text
Error: error while executing at wasm backtrace:
    0: _multiarray_umath.cpython-314-wasm32-wasi.so!array_int
    1: 0x2bdca1c - libpython3.14.so!PyNumber_Long
    2: 0x3aba65e - _multiarray_umath.cpython-314-wasm32-wasi.so!array_int
    3: 0x2bdca1c - libpython3.14.so!PyNumber_Long
    4: 0x3aba65e - _multiarray_umath.cpython-314-wasm32-wasi.so!array_int
    5: 0x2bdca1c - libpython3.14.so!PyNumber_Long
    6: 0x3aba65e - _multiarray_umath.cpython-314-wasm32-wasi.so!array_int
    7: 0x2bdca1c - libpython3.14.so!PyNumber_Long
    8: 0x3aba65e - _multiarray_umath.cpython-314-wasm32-wasi.so!array_int
    9: 0x2bdca1c - libpython3.14.so!PyNumber_Long
   10: 0x3aba65e - _multiarray_umath.cpython-314-wasm32-wasi.so!array_int
   11: 0x2bdca1c - libpython3.14.so!PyNumber_Long
   12: 0x3aba65e - _multiarray_umath.cpython-314-wasm32-wasi.so!array_int
   13: 0x2bdca1c - libpython3.14.so!PyNumber_Long
   14: 0x3aba65e - _multiarray_umath.cpython-314-wasm32-wasi.so!array_int
   15: 0x2bdca1c - libpython3.14.so!PyNumber_Long
   16: 0x3aba65e - _multiarray_umath.cpython-314-wasm32-wasi.so!array_int
   17: 0x2bdca1c - libpython3.14.so!PyNumber_Long
   18: 0x3aba65e - _multiarray_umath.cpython-314-wasm32-wasi.so!array_int
   19: 0x2bdca1c - libpython3.14.so!PyNumber_Long

Caused by:
    wasm trap: call stack exhausted
````

**m056-r007**

No pytest terminal output was flushed.


SAT exit 1. Last checkpoint: `numpy/core/tests/test_regression.py::TestRegression::test_object_array_circular_reference`.

````text
Error: error while executing at wasm backtrace:
    0: _multiarray_umath.cpython-314-wasm32-wasi.so!array_int
    1: 0x2bdca1c - libpython3.14.so!PyNumber_Long
    2: 0x3aba65e - _multiarray_umath.cpython-314-wasm32-wasi.so!array_int
    3: 0x2bdca1c - libpython3.14.so!PyNumber_Long
    4: 0x3aba65e - _multiarray_umath.cpython-314-wasm32-wasi.so!array_int
    5: 0x2bdca1c - libpython3.14.so!PyNumber_Long
    6: 0x3aba65e - _multiarray_umath.cpython-314-wasm32-wasi.so!array_int
    7: 0x2bdca1c - libpython3.14.so!PyNumber_Long
    8: 0x3aba65e - _multiarray_umath.cpython-314-wasm32-wasi.so!array_int
    9: 0x2bdca1c - libpython3.14.so!PyNumber_Long
   10: 0x3aba65e - _multiarray_umath.cpython-314-wasm32-wasi.so!array_int
   11: 0x2bdca1c - libpython3.14.so!PyNumber_Long
   12: 0x3aba65e - _multiarray_umath.cpython-314-wasm32-wasi.so!array_int
   13: 0x2bdca1c - libpython3.14.so!PyNumber_Long
   14: 0x3aba65e - _multiarray_umath.cpython-314-wasm32-wasi.so!array_int
   15: 0x2bdca1c - libpython3.14.so!PyNumber_Long
   16: 0x3aba65e - _multiarray_umath.cpython-314-wasm32-wasi.so!array_int
   17: 0x2bdca1c - libpython3.14.so!PyNumber_Long
   18: 0x3aba65e - _multiarray_umath.cpython-314-wasm32-wasi.so!array_int
   19: 0x2bdca1c - libpython3.14.so!PyNumber_Long

Caused by:
    wasm trap: call stack exhausted
````

**m056-r008**

````text
...........
````

SAT exit 1. Last checkpoint: `numpy/core/tests/test_regression.py::TestRegression::test_pickle_string_overwrite`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e780ae - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m056-r009**

No pytest terminal output was flushed.


SAT exit 1. Last checkpoint: `numpy/core/tests/test_regression.py::TestRegression::test_pickle_bytes_overwrite`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e780ae - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m056-r010**

````text
....F....................
````

SAT exit 1. Last checkpoint: `numpy/core/tests/test_regression.py::TestRegression::test_pickle_empty_string`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7542d - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e77f76 - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m056-r011**

````text
...............
````

SAT exit 1. Last checkpoint: `numpy/core/tests/test_regression.py::TestRegression::test_pickle_module[2-val0]`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e780ae - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m056-r012**

No pytest terminal output was flushed.


SAT exit 1. Last checkpoint: `numpy/core/tests/test_regression.py::TestRegression::test_pickle_module[2-val1]`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7542d - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e77f76 - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m056-r013**

No pytest terminal output was flushed.


SAT exit 1. Last checkpoint: `numpy/core/tests/test_regression.py::TestRegression::test_pickle_module[3-val0]`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e780ae - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m056-r014**

No pytest terminal output was flushed.


SAT exit 1. Last checkpoint: `numpy/core/tests/test_regression.py::TestRegression::test_pickle_module[3-val1]`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7542d - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e77f76 - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m056-r015**

No pytest terminal output was flushed.


SAT exit 1. Last checkpoint: `numpy/core/tests/test_regression.py::TestRegression::test_pickle_module[4-val0]`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e780ae - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m056-r016**

No pytest terminal output was flushed.


SAT exit 1. Last checkpoint: `numpy/core/tests/test_regression.py::TestRegression::test_pickle_module[4-val1]`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7542d - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e77f76 - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m056-r017**

No pytest terminal output was flushed.


SAT exit 1. Last checkpoint: `numpy/core/tests/test_regression.py::TestRegression::test_pickle_module[5-val0]`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e77f76 - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m056-r018**

No pytest terminal output was flushed.


SAT exit 1. Last checkpoint: `numpy/core/tests/test_regression.py::TestRegression::test_pickle_module[5-val1]`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7542d - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e77f76 - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m056-r019**

````text
..
````

SAT exit 1. Last checkpoint: `numpy/core/tests/test_regression.py::TestRegression::test_pickle_datetime64_array`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e780ae - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m056-r020**

````text
..s..s.................................................................. [ 47%]
........................................................................ [ 94%]
.........                                                                [100%]
151 passed, 2 skipped, 262 deselected in 0.80s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_scalar_ctors.py</summary>

**m057**

````text
........................................................................ [ 44%]
........................................................................ [ 88%]
..................                                                       [100%]
162 passed in 0.85s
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
ERROR ../1/numpy/core/tests/test_scalar_methods.py::TestClassGetItem - Module...
68 passed, 1 error in 0.52s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_scalarbuffer.py</summary>

**m059**

````text
........................................................................ [ 92%]
......                                                                   [100%]
78 passed in 0.51s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_scalarinherit.py</summary>

**m060**

````text
.....                                                                    [100%]
5 passed in 0.24s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_scalarmath.py</summary>

**m061**

````text
....s...........F..........s............................................ [ 21%]
........................................................................ [ 42%]
..................................................................ssssss [ 63%]
........................................................................ [ 85%]
..................................................                       [100%]
=================================== FAILURES ===================================
/1/numpy/core/tests/test_scalarmath.py:334: MemoryError
=========================== short test summary info ============================
FAILED ../1/numpy/core/tests/test_scalarmath.py::TestModulus::test_float_modulus_exact
1 failed, 329 passed, 8 skipped in 9.07s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_scalarprint.py</summary>

**m062**

````text

==================================== ERRORS ====================================
____________ ERROR collecting numpy/core/tests/test_scalarprint.py _____________
ImportError while importing test module '/1/numpy/core/tests/test_scalarprint.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/core/tests/test_scalarprint.py:4: in <module>
    import code
E   ModuleNotFoundError: No module named 'code'
=========================== short test summary info ============================
ERROR ../1/numpy/core/tests/test_scalarprint.py
1 error in 0.48s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_shape_base.py</summary>

**m063**

````text
........................................................................ [ 34%]
........................................................................ [ 68%]
..................................................................       [100%]
210 passed in 1.02s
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
704 skipped in 2.15s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_simd_module.py</summary>

**m065**

````text
ssssssssssssssssssssssssssssssssssss                                     [100%]
36 skipped in 0.26s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_strings.py</summary>

**m066**

````text
........................................................................ [ 53%]
..............................................................           [100%]
134 passed in 8.20s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_ufunc.py</summary>

**m067**

````text

==================================== ERRORS ====================================
_______________ ERROR collecting numpy/core/tests/test_ufunc.py ________________
ImportError while importing test module '/1/numpy/core/tests/test_ufunc.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/core/tests/test_ufunc.py:4: in <module>
    import ctypes as ct
E   ModuleNotFoundError: No module named 'ctypes'
=========================== short test summary info ============================
ERROR ../1/numpy/core/tests/test_ufunc.py
1 error in 0.67s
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
INTERNALERROR>   File "<string>", line 45, in pytest_runtest_logreport
INTERNALERROR> MemoryError

4 failed, 3729 passed, 298 skipped in 13.97s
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
/1/numpy/core/tests/test_umath.py:1967: numpy.core._exceptions._ArrayMemoryError: Unable to allocate 3.81 MiB for an array with shape (1000000,) and data type float32
/1/numpy/core/tests/test_umath.py:1976: numpy.core._exceptions._ArrayMemoryError: Unable to allocate 3.81 MiB for an array with shape (1000000,) and data type float32
=========================== short test summary info ============================
FAILED ../1/numpy/core/tests/test_umath.py::TestAVXFloat32Transcendental::test_log_float32
FAILED ../1/numpy/core/tests/test_umath.py::TestAVXFloat32Transcendental::test_sincos_float32
2 failed, 597 passed, 15 skipped, 4031 deselected, 6 xfailed in 9.25s
pytest exit code 1
````

</details>

<details><summary>numpy/core/tests/test_umath_accuracy.py</summary>

**m069**

````text

==================================== ERRORS ====================================
___________ ERROR collecting numpy/core/tests/test_umath_accuracy.py ___________
ImportError while importing test module '/1/numpy/core/tests/test_umath_accuracy.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/core/tests/test_umath_accuracy.py:6: in <module>
    from ctypes import c_longlong, c_double, c_float, c_int, cast, pointer, POINTER
E   ModuleNotFoundError: No module named 'ctypes'
=========================== short test summary info ============================
ERROR ../1/numpy/core/tests/test_umath_accuracy.py
1 error in 0.43s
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
328 passed, 5 skipped in 1.36s
pytest exit code 0
````

</details>

<details><summary>numpy/core/tests/test_unicode.py</summary>

**m071**

````text
........................................................................ [ 94%]
....                                                                     [100%]
76 passed in 0.52s
pytest exit code 0
````

</details>

<details><summary>numpy/distutils/tests/test_build_ext.py</summary>

**m072**

````text

==================================== ERRORS ====================================
___________ ERROR collecting numpy/distutils/tests/test_build_ext.py ___________
ImportError while importing test module '/1/numpy/distutils/tests/test_build_ext.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/1/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../1/numpy/distutils/tests/test_build_ext.py
1 error in 0.39s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_ccompiler_opt.py</summary>

**m073**

````text

==================================== ERRORS ====================================
_________ ERROR collecting numpy/distutils/tests/test_ccompiler_opt.py _________
ImportError while importing test module '/1/numpy/distutils/tests/test_ccompiler_opt.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/1/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../1/numpy/distutils/tests/test_ccompiler_opt.py
1 error in 0.37s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_ccompiler_opt_conf.py</summary>

**m074**

````text

==================================== ERRORS ====================================
______ ERROR collecting numpy/distutils/tests/test_ccompiler_opt_conf.py _______
ImportError while importing test module '/1/numpy/distutils/tests/test_ccompiler_opt_conf.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/1/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../1/numpy/distutils/tests/test_ccompiler_opt_conf.py
1 error in 0.37s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_exec_command.py</summary>

**m075**

````text

==================================== ERRORS ====================================
_________ ERROR collecting numpy/distutils/tests/test_exec_command.py __________
ImportError while importing test module '/1/numpy/distutils/tests/test_exec_command.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/1/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../1/numpy/distutils/tests/test_exec_command.py
1 error in 0.37s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_fcompiler.py</summary>

**m076**

````text

==================================== ERRORS ====================================
___________ ERROR collecting numpy/distutils/tests/test_fcompiler.py ___________
ImportError while importing test module '/1/numpy/distutils/tests/test_fcompiler.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/1/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../1/numpy/distutils/tests/test_fcompiler.py
1 error in 0.36s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_fcompiler_gnu.py</summary>

**m077**

````text

==================================== ERRORS ====================================
_________ ERROR collecting numpy/distutils/tests/test_fcompiler_gnu.py _________
ImportError while importing test module '/1/numpy/distutils/tests/test_fcompiler_gnu.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/1/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../1/numpy/distutils/tests/test_fcompiler_gnu.py
1 error in 0.39s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_fcompiler_intel.py</summary>

**m078**

````text

==================================== ERRORS ====================================
________ ERROR collecting numpy/distutils/tests/test_fcompiler_intel.py ________
ImportError while importing test module '/1/numpy/distutils/tests/test_fcompiler_intel.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/1/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../1/numpy/distutils/tests/test_fcompiler_intel.py
1 error in 0.36s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_fcompiler_nagfor.py</summary>

**m079**

````text

==================================== ERRORS ====================================
_______ ERROR collecting numpy/distutils/tests/test_fcompiler_nagfor.py ________
ImportError while importing test module '/1/numpy/distutils/tests/test_fcompiler_nagfor.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/1/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../1/numpy/distutils/tests/test_fcompiler_nagfor.py
1 error in 0.36s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_from_template.py</summary>

**m080**

````text

==================================== ERRORS ====================================
_________ ERROR collecting numpy/distutils/tests/test_from_template.py _________
ImportError while importing test module '/1/numpy/distutils/tests/test_from_template.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/1/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../1/numpy/distutils/tests/test_from_template.py
1 error in 0.37s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_log.py</summary>

**m081**

````text

==================================== ERRORS ====================================
______________ ERROR collecting numpy/distutils/tests/test_log.py ______________
ImportError while importing test module '/1/numpy/distutils/tests/test_log.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/1/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../1/numpy/distutils/tests/test_log.py
1 error in 0.36s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_mingw32ccompiler.py</summary>

**m082**

````text

==================================== ERRORS ====================================
_______ ERROR collecting numpy/distutils/tests/test_mingw32ccompiler.py ________
ImportError while importing test module '/1/numpy/distutils/tests/test_mingw32ccompiler.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/1/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../1/numpy/distutils/tests/test_mingw32ccompiler.py
1 error in 0.40s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_misc_util.py</summary>

**m083**

````text

==================================== ERRORS ====================================
___________ ERROR collecting numpy/distutils/tests/test_misc_util.py ___________
ImportError while importing test module '/1/numpy/distutils/tests/test_misc_util.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/1/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../1/numpy/distutils/tests/test_misc_util.py
1 error in 0.39s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_npy_pkg_config.py</summary>

**m084**

````text

==================================== ERRORS ====================================
________ ERROR collecting numpy/distutils/tests/test_npy_pkg_config.py _________
ImportError while importing test module '/1/numpy/distutils/tests/test_npy_pkg_config.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/1/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../1/numpy/distutils/tests/test_npy_pkg_config.py
1 error in 0.39s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_shell_utils.py</summary>

**m085**

````text

==================================== ERRORS ====================================
__________ ERROR collecting numpy/distutils/tests/test_shell_utils.py __________
ImportError while importing test module '/1/numpy/distutils/tests/test_shell_utils.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/1/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../1/numpy/distutils/tests/test_shell_utils.py
1 error in 0.37s
pytest exit code 1
````

</details>

<details><summary>numpy/distutils/tests/test_system_info.py</summary>

**m086**

````text

==================================== ERRORS ====================================
__________ ERROR collecting numpy/distutils/tests/test_system_info.py __________
ImportError while importing test module '/1/numpy/distutils/tests/test_system_info.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/distutils/__init__.py:26: in <module>
    from . import ccompiler
/1/numpy/distutils/ccompiler.py:10: in <module>
    from distutils import ccompiler
E   ModuleNotFoundError: No module named 'distutils'
=========================== short test summary info ============================
ERROR ../1/numpy/distutils/tests/test_system_info.py
1 error in 0.35s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_abstract_interface.py</summary>

**m087**

````text

==================================== ERRORS ====================================
_________ ERROR collecting numpy/f2py/tests/test_abstract_interface.py _________
ImportError while importing test module '/1/numpy/f2py/tests/test_abstract_interface.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_abstract_interface.py
1 error in 0.57s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_array_from_pyobj.py</summary>

**m088**

````text

==================================== ERRORS ====================================
__________ ERROR collecting numpy/f2py/tests/test_array_from_pyobj.py __________
ImportError while importing test module '/1/numpy/f2py/tests/test_array_from_pyobj.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_array_from_pyobj.py
1 error in 0.59s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_assumed_shape.py</summary>

**m089**

````text

==================================== ERRORS ====================================
___________ ERROR collecting numpy/f2py/tests/test_assumed_shape.py ____________
ImportError while importing test module '/1/numpy/f2py/tests/test_assumed_shape.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_assumed_shape.py
1 error in 0.58s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_block_docstring.py</summary>

**m090**

````text

==================================== ERRORS ====================================
__________ ERROR collecting numpy/f2py/tests/test_block_docstring.py ___________
ImportError while importing test module '/1/numpy/f2py/tests/test_block_docstring.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_block_docstring.py
1 error in 0.62s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_callback.py</summary>

**m091**

````text

==================================== ERRORS ====================================
______________ ERROR collecting numpy/f2py/tests/test_callback.py ______________
ImportError while importing test module '/1/numpy/f2py/tests/test_callback.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_callback.py
1 error in 0.59s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_character.py</summary>

**m092**

````text

==================================== ERRORS ====================================
_____________ ERROR collecting numpy/f2py/tests/test_character.py ______________
ImportError while importing test module '/1/numpy/f2py/tests/test_character.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_character.py
1 error in 0.59s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_common.py</summary>

**m093**

````text

==================================== ERRORS ====================================
_______________ ERROR collecting numpy/f2py/tests/test_common.py _______________
ImportError while importing test module '/1/numpy/f2py/tests/test_common.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_common.py
1 error in 0.59s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_compile_function.py</summary>

**m094**

````text

==================================== ERRORS ====================================
__________ ERROR collecting numpy/f2py/tests/test_compile_function.py __________
ImportError while importing test module '/1/numpy/f2py/tests/test_compile_function.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_compile_function.py
1 error in 0.62s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_crackfortran.py</summary>

**m095**

````text

==================================== ERRORS ====================================
____________ ERROR collecting numpy/f2py/tests/test_crackfortran.py ____________
ImportError while importing test module '/1/numpy/f2py/tests/test_crackfortran.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_crackfortran.py
1 error in 0.63s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_docs.py</summary>

**m096**

````text

==================================== ERRORS ====================================
________________ ERROR collecting numpy/f2py/tests/test_docs.py ________________
ImportError while importing test module '/1/numpy/f2py/tests/test_docs.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_docs.py
1 error in 0.57s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_f2cmap.py</summary>

**m097**

````text

==================================== ERRORS ====================================
_______________ ERROR collecting numpy/f2py/tests/test_f2cmap.py _______________
ImportError while importing test module '/1/numpy/f2py/tests/test_f2cmap.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_f2cmap.py
1 error in 0.57s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_f2py2e.py</summary>

**m098**

````text

==================================== ERRORS ====================================
_______________ ERROR collecting numpy/f2py/tests/test_f2py2e.py _______________
ImportError while importing test module '/1/numpy/f2py/tests/test_f2py2e.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_f2py2e.py
1 error in 0.58s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_kind.py</summary>

**m099**

````text

==================================== ERRORS ====================================
________________ ERROR collecting numpy/f2py/tests/test_kind.py ________________
ImportError while importing test module '/1/numpy/f2py/tests/test_kind.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_kind.py
1 error in 0.57s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_mixed.py</summary>

**m100**

````text

==================================== ERRORS ====================================
_______________ ERROR collecting numpy/f2py/tests/test_mixed.py ________________
ImportError while importing test module '/1/numpy/f2py/tests/test_mixed.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_mixed.py
1 error in 0.54s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_module_doc.py</summary>

**m101**

````text

==================================== ERRORS ====================================
_____________ ERROR collecting numpy/f2py/tests/test_module_doc.py _____________
ImportError while importing test module '/1/numpy/f2py/tests/test_module_doc.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_module_doc.py
1 error in 0.56s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_parameter.py</summary>

**m102**

````text

==================================== ERRORS ====================================
_____________ ERROR collecting numpy/f2py/tests/test_parameter.py ______________
ImportError while importing test module '/1/numpy/f2py/tests/test_parameter.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_parameter.py
1 error in 0.58s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_quoted_character.py</summary>

**m103**

````text

==================================== ERRORS ====================================
__________ ERROR collecting numpy/f2py/tests/test_quoted_character.py __________
ImportError while importing test module '/1/numpy/f2py/tests/test_quoted_character.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_quoted_character.py
1 error in 0.60s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_regression.py</summary>

**m104**

````text

==================================== ERRORS ====================================
_____________ ERROR collecting numpy/f2py/tests/test_regression.py _____________
ImportError while importing test module '/1/numpy/f2py/tests/test_regression.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_regression.py
1 error in 0.60s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_return_character.py</summary>

**m105**

````text

==================================== ERRORS ====================================
__________ ERROR collecting numpy/f2py/tests/test_return_character.py __________
ImportError while importing test module '/1/numpy/f2py/tests/test_return_character.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_return_character.py
1 error in 0.62s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_return_complex.py</summary>

**m106**

````text

==================================== ERRORS ====================================
___________ ERROR collecting numpy/f2py/tests/test_return_complex.py ___________
ImportError while importing test module '/1/numpy/f2py/tests/test_return_complex.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_return_complex.py
1 error in 0.61s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_return_integer.py</summary>

**m107**

````text

==================================== ERRORS ====================================
___________ ERROR collecting numpy/f2py/tests/test_return_integer.py ___________
ImportError while importing test module '/1/numpy/f2py/tests/test_return_integer.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_return_integer.py
1 error in 0.60s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_return_logical.py</summary>

**m108**

````text

==================================== ERRORS ====================================
___________ ERROR collecting numpy/f2py/tests/test_return_logical.py ___________
ImportError while importing test module '/1/numpy/f2py/tests/test_return_logical.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_return_logical.py
1 error in 0.56s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_return_real.py</summary>

**m109**

````text

==================================== ERRORS ====================================
____________ ERROR collecting numpy/f2py/tests/test_return_real.py _____________
ImportError while importing test module '/1/numpy/f2py/tests/test_return_real.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_return_real.py
1 error in 0.57s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_semicolon_split.py</summary>

**m110**

````text

==================================== ERRORS ====================================
__________ ERROR collecting numpy/f2py/tests/test_semicolon_split.py ___________
ImportError while importing test module '/1/numpy/f2py/tests/test_semicolon_split.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_semicolon_split.py
1 error in 0.63s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_size.py</summary>

**m111**

````text

==================================== ERRORS ====================================
________________ ERROR collecting numpy/f2py/tests/test_size.py ________________
ImportError while importing test module '/1/numpy/f2py/tests/test_size.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_size.py
1 error in 0.62s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_string.py</summary>

**m112**

````text

==================================== ERRORS ====================================
_______________ ERROR collecting numpy/f2py/tests/test_string.py _______________
ImportError while importing test module '/1/numpy/f2py/tests/test_string.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_string.py
1 error in 0.61s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_symbolic.py</summary>

**m113**

````text

==================================== ERRORS ====================================
______________ ERROR collecting numpy/f2py/tests/test_symbolic.py ______________
ImportError while importing test module '/1/numpy/f2py/tests/test_symbolic.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_symbolic.py
1 error in 0.61s
pytest exit code 1
````

</details>

<details><summary>numpy/f2py/tests/test_value_attrspec.py</summary>

**m114**

````text

==================================== ERRORS ====================================
___________ ERROR collecting numpy/f2py/tests/test_value_attrspec.py ___________
ImportError while importing test module '/1/numpy/f2py/tests/test_value_attrspec.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/f2py/__init__.py:11: in <module>
    from . import f2py2e
/1/numpy/f2py/f2py2e.py:23: in <module>
    from . import crackfortran
/1/numpy/f2py/crackfortran.py:144: in <module>
    import fileinput
E   ModuleNotFoundError: No module named 'fileinput'
=========================== short test summary info ============================
ERROR ../1/numpy/f2py/tests/test_value_attrspec.py
1 error in 0.60s
pytest exit code 1
````

</details>

<details><summary>numpy/fft/tests/test_helper.py</summary>

**m115**

````text
........                                                                 [100%]
8 passed in 0.78s
pytest exit code 0
````

</details>

<details><summary>numpy/fft/tests/test_pocketfft.py</summary>

**m116**

````text
........................................................................ [ 90%]
....ssss                                                                 [100%]
76 passed, 4 skipped in 0.87s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test__datasource.py</summary>

**m117**

````text
......s...................                                               [100%]
25 passed, 1 skipped in 0.28s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test__iotools.py</summary>

**m118**

````text
........................                                                 [100%]
24 passed in 0.25s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test__version.py</summary>

**m119**

````text
........                                                                 [100%]
8 passed in 0.18s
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
608 passed, 1 xfailed in 2.06s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test_arraysetops.py</summary>

**m121**

````text
........................................................................ [ 97%]
..                                                                       [100%]
74 passed in 0.58s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test_arrayterator.py</summary>

**m122**

````text
.                                                                        [100%]
1 passed in 0.16s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test_financial_expired.py</summary>

**m123**

````text
.                                                                        [100%]
1 passed in 0.11s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test_format.py</summary>

**m124**

No pytest terminal output was flushed.


SAT exit 1. Last checkpoint: `numpy/lib/tests/test_format.py::test_roundtrip`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e780ae - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6a705 - libpython3.14.so!_pickle_dump
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa1aa - libpython3.14.so!_PyVectorcall_Call

Caused by:
    wasm trap: indirect call type mismatch
````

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
FAILED ../1/numpy/lib/tests/test_format.py::test_long_str - MemoryError
FAILED ../1/numpy/lib/tests/test_format.py::test_version_2_0 - MemoryError
FAILED ../1/numpy/lib/tests/test_format.py::test_huge_header[r] - OSError: [E...
FAILED ../1/numpy/lib/tests/test_format.py::test_huge_header[None] - OSError:...
FAILED ../1/numpy/lib/tests/test_format.py::test_huge_header_npz - MemoryError
FAILED ../1/numpy/lib/tests/test_format.py::test_unicode_field_names - OSErro...
6 failed, 31 passed, 5 skipped, 1 deselected in 1.33s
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
924 passed, 1 skipped, 1 xfailed in 9.66s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test_histograms.py</summary>

**m126**

````text
.........................s.................................              [100%]
58 passed, 1 skipped in 1.59s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test_index_tricks.py</summary>

**m127**

````text
...............................................                          [100%]
47 passed in 0.35s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test_io.py</summary>

**m128**

````text

==================================== ERRORS ====================================
_________________ ERROR collecting numpy/lib/tests/test_io.py __________________
ImportError while importing test module '/1/numpy/lib/tests/test_io.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/lib/tests/test_io.py:16: in <module>
    from multiprocessing import Value, get_context
E   ModuleNotFoundError: No module named 'multiprocessing'
=========================== short test summary info ============================
ERROR ../1/numpy/lib/tests/test_io.py
1 error in 0.59s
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
FAILED ../1/numpy/lib/tests/test_loadtxt.py::test_str_dtype_unit_discovery_with_converter
1 failed, 276 passed, 1 skipped, 3 xfailed in 2.35s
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
1026 passed, 86 skipped in 4.76s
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
37 passed in 0.37s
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
FAILED ../1/numpy/lib/tests/test_recfunctions.py::TestRecFunctions::test_structured_to_unstructured
1 failed, 50 passed in 0.56s
pytest exit code 1
````

</details>

<details><summary>numpy/lib/tests/test_regression.py</summary>

**m135**

````text
....................F.....F                                              [100%]
=================================== FAILURES ===================================
/1/numpy/lib/tests/test_regression.py:166: FileNotFoundError: [Errno 44] No such file or directory: '/dev/null'
/1/numpy/lib/tests/test_regression.py:241: FileNotFoundError: [Errno 44] No such file or directory: '/dev/null'
=========================== short test summary info ============================
FAILED ../1/numpy/lib/tests/test_regression.py::TestRegression::test_who_with_0dim_array
FAILED ../1/numpy/lib/tests/test_regression.py::TestRegression::test_py3_compat
2 failed, 25 passed in 0.43s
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
26 passed in 0.36s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test_twodim_base.py</summary>

**m138**

````text
.....................................                                    [100%]
37 passed in 0.34s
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
5 passed in 0.19s
pytest exit code 0
````

</details>

<details><summary>numpy/lib/tests/test_utils.py</summary>

**m141**

````text
F....FFFF.......F....                                                    [100%]
=================================== FAILURES ===================================
/1/numpy/lib/utils.py:801: ModuleNotFoundError: No module named 'pydoc'
/1/numpy/lib/tests/test_utils.py:104: AssertionError: old
/1/numpy/lib/tests/test_utils.py:104: AssertionError: old
/1/numpy/lib/tests/test_utils.py:104: AssertionError: old
/1/numpy/lib/tests/test_utils.py:116: AssertionError
/1/numpy/lib/utils.py:598: ModuleNotFoundError: No module named 'pydoc'
=========================== short test summary info ============================
FAILED ../1/numpy/lib/tests/test_utils.py::test_lookfor - ModuleNotFoundError...
FAILED ../1/numpy/lib/tests/test_utils.py::test_deprecate_help_indentation[old_func4-old_func4]
FAILED ../1/numpy/lib/tests/test_utils.py::test_deprecate_help_indentation[old_func5-old_func5]
FAILED ../1/numpy/lib/tests/test_utils.py::test_deprecate_help_indentation[old_func6-old_func6]
FAILED ../1/numpy/lib/tests/test_utils.py::test_deprecate_preserve_whitespace
FAILED ../1/numpy/lib/tests/test_utils.py::test_info_method_heading - ModuleN...
6 failed, 15 passed in 0.28s
pytest exit code 1
````

</details>

<details><summary>numpy/linalg/tests/test_deprecations.py</summary>

**m142**

````text
.                                                                        [100%]
1 passed in 0.13s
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
ERROR ../1/numpy/linalg/tests/test_linalg.py - MemoryError
1 error in 0.67s
pytest exit code 1
````

</details>

<details><summary>numpy/linalg/tests/test_regression.py</summary>

**m144**

````text
.........                                                                [100%]
9 passed in 0.22s
pytest exit code 0
````

</details>

<details><summary>numpy/ma/tests/test_core.py</summary>

**m145**

````text
................................
````

SAT exit 1. Last checkpoint: `numpy/ma/tests/test_core.py::TestMaskedArray::test_pickling`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e780ae - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m145-r001**

No pytest terminal output was flushed.


SAT exit 1. Last checkpoint: `numpy/ma/tests/test_core.py::TestMaskedArray::test_pickling_subbaseclass`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e780ae - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m145-r002**

````text
.
````

SAT exit 1. Last checkpoint: `numpy/ma/tests/test_core.py::TestMaskedArray::test_pickling_wstructured`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e780ae - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m145-r003**

No pytest terminal output was flushed.


SAT exit 1. Last checkpoint: `numpy/ma/tests/test_core.py::TestMaskedArray::test_pickling_keepalignment`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e780ae - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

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
INTERNALERROR>   File "<string>", line 42, in pytest_runtest_logreport
INTERNALERROR> MemoryError

2629 passed, 37 deselected in 18.30s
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
1414 passed, 2 skipped, 2666 deselected, 2 xfailed in 7.39s
pytest exit code 0
````

</details>

<details><summary>numpy/ma/tests/test_deprecations.py</summary>

**m146**

````text
....F                                                                    [100%]
=================================== FAILURES ===================================
/1/numpy/ma/tests/test_deprecations.py:83: Failed: DID NOT WARN. No warnings of type (<class 'DeprecationWarning'>,) were emitted.
=========================== short test summary info ============================
FAILED ../1/numpy/ma/tests/test_deprecations.py::TestFromtextfile::test_fromtextfile_delimitor
1 failed, 4 passed in 0.18s
pytest exit code 1
````

</details>

<details><summary>numpy/ma/tests/test_extras.py</summary>

**m147**

````text
........................................................................ [ 72%]
...........................                                              [100%]
99 passed in 1.23s
pytest exit code 0
````

</details>

<details><summary>numpy/ma/tests/test_mrecords.py</summary>

**m148**

````text
..........
````

SAT exit 1. Last checkpoint: `numpy/ma/tests/test_mrecords.py::TestMRecords::test_pickling`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e780ae - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m148-r001**

````text
.............                                                            [100%]
13 passed, 11 deselected in 0.28s
pytest exit code 0
````

</details>

<details><summary>numpy/ma/tests/test_old_ma.py</summary>

**m149**

````text
..................
````

SAT exit 1. Last checkpoint: `numpy/ma/tests/test_old_ma.py::TestMa::test_testPickle`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e780ae - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m149-r001**

````text
......................                                                   [100%]
22 passed, 19 deselected in 0.46s
pytest exit code 0
````

</details>

<details><summary>numpy/ma/tests/test_regression.py</summary>

**m150**

````text
..............                                                           [100%]
14 passed in 0.19s
pytest exit code 0
````

</details>

<details><summary>numpy/ma/tests/test_subclassing.py</summary>

**m151**

````text
................                                                         [100%]
16 passed in 0.21s
pytest exit code 0
````

</details>

<details><summary>numpy/matrixlib/tests/test_defmatrix.py</summary>

**m152**

````text
...........................................                              [100%]
43 passed in 0.29s
pytest exit code 0
````

</details>

<details><summary>numpy/matrixlib/tests/test_interaction.py</summary>

**m153**

````text
.......................                                                  [100%]
23 passed in 0.23s
pytest exit code 0
````

</details>

<details><summary>numpy/matrixlib/tests/test_masked_matrix.py</summary>

**m154**

````text
.
````

SAT exit 1. Last checkpoint: `numpy/matrixlib/tests/test_masked_matrix.py::TestMaskedMatrix::test_pickling_subbaseclass`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e780ae - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e6ac15 - libpython3.14.so!dump
   17: 0x2e6b1e2 - libpython3.14.so!_pickle_dumps
   18: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   19: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall

Caused by:
    wasm trap: indirect call type mismatch
````

**m154-r001**

````text
............                                                             [100%]
12 passed, 2 deselected in 0.20s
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
ERROR ../1/numpy/matrixlib/tests/test_matrix_linalg.py - MemoryError
1 error in 0.52s
pytest exit code 1
````

</details>

<details><summary>numpy/matrixlib/tests/test_multiarray.py</summary>

**m156**

````text
..                                                                       [100%]
2 passed in 0.13s
pytest exit code 0
````

</details>

<details><summary>numpy/matrixlib/tests/test_numeric.py</summary>

**m157**

````text
..                                                                       [100%]
2 passed in 0.13s
pytest exit code 0
````

</details>

<details><summary>numpy/matrixlib/tests/test_regression.py</summary>

**m158**

````text
....                                                                     [100%]
4 passed in 0.14s
pytest exit code 0
````

</details>

<details><summary>numpy/polynomial/tests/test_chebyshev.py</summary>

**m159**

````text
.........................................                                [100%]
41 passed in 0.45s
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
237 passed in 1.52s
pytest exit code 0
````

</details>

<details><summary>numpy/polynomial/tests/test_hermite.py</summary>

**m161**

````text
..................................                                       [100%]
34 passed in 0.43s
pytest exit code 0
````

</details>

<details><summary>numpy/polynomial/tests/test_hermite_e.py</summary>

**m162**

````text
..................................                                       [100%]
34 passed in 0.45s
pytest exit code 0
````

</details>

<details><summary>numpy/polynomial/tests/test_laguerre.py</summary>

**m163**

````text
..................................                                       [100%]
34 passed in 0.42s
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

SAT exit 1. Last checkpoint: `numpy/polynomial/tests/test_polynomial.py::TestConstants::test_pickle`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e77f76 - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e73e27 - libpython3.14.so!save_dict
   17: 0x2e728e2 - libpython3.14.so!save
   18: 0x2e780ae - libpython3.14.so!save_reduce
   19: 0x2e72c3a - libpython3.14.so!save

Caused by:
    wasm trap: indirect call type mismatch
````

**m165-r001**

````text
.............................                                            [100%]
29 passed, 6 deselected in 0.45s
pytest exit code 0
````

</details>

<details><summary>numpy/polynomial/tests/test_polyutils.py</summary>

**m166**

````text
.........                                                                [100%]
9 passed in 0.16s
pytest exit code 0
````

</details>

<details><summary>numpy/polynomial/tests/test_printing.py</summary>

**m167**

````text
........................................................................ [ 96%]
...                                                                      [100%]
75 passed in 0.46s
pytest exit code 0
````

</details>

<details><summary>numpy/polynomial/tests/test_symbol.py</summary>

**m168**

````text
....................................................                     [100%]
52 passed in 0.39s
pytest exit code 0
````

</details>

<details><summary>numpy/random/tests/test_direct.py</summary>

**m169**

````text
..........
````

SAT exit 1. Last checkpoint: `numpy/random/tests/test_direct.py::TestPhilox::test_pickle`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e77f76 - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e73e27 - libpython3.14.so!save_dict
   17: 0x2e728e2 - libpython3.14.so!save
   18: 0x2e73e27 - libpython3.14.so!save_dict
   19: 0x2e728e2 - libpython3.14.so!save

Caused by:
    wasm trap: indirect call type mismatch
````

**m169-r001**

````text
.....sF.........
````

SAT exit 1. Last checkpoint: `numpy/random/tests/test_direct.py::TestPCG64::test_pickle`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e77f76 - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e7585e - libpython3.14.so!save_tuple
   17: 0x2e7296a - libpython3.14.so!save
   18: 0x2e780ae - libpython3.14.so!save_reduce
   19: 0x2e72c3a - libpython3.14.so!save

Caused by:
    wasm trap: indirect call type mismatch
````

**m169-r002**

````text
.....sF..........
````

SAT exit 1. Last checkpoint: `numpy/random/tests/test_direct.py::TestPCG64DXSM::test_pickle`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e77f76 - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e7585e - libpython3.14.so!save_tuple
   17: 0x2e7296a - libpython3.14.so!save
   18: 0x2e780ae - libpython3.14.so!save_reduce
   19: 0x2e72c3a - libpython3.14.so!save

Caused by:
    wasm trap: indirect call type mismatch
````

**m169-r003**

````text
.....sF..........
````

SAT exit 1. Last checkpoint: `numpy/random/tests/test_direct.py::TestMT19937::test_pickle`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e77f76 - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e73e27 - libpython3.14.so!save_dict
   17: 0x2e728e2 - libpython3.14.so!save
   18: 0x2e73e27 - libpython3.14.so!save_dict
   19: 0x2e728e2 - libpython3.14.so!save

Caused by:
    wasm trap: indirect call type mismatch
````

**m169-r004**

````text
.....sF..........
````

SAT exit 1. Last checkpoint: `numpy/random/tests/test_direct.py::TestSFC64::test_pickle`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e77f76 - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e740aa - libpython3.14.so!save_dict
   17: 0x2e728e2 - libpython3.14.so!save
   18: 0x2e73e27 - libpython3.14.so!save_dict
   19: 0x2e728e2 - libpython3.14.so!save

Caused by:
    wasm trap: indirect call type mismatch
````

**m169-r005**

````text
.....sF...                                                               [100%]
=================================== FAILURES ===================================
_common.pyx:158: ModuleNotFoundError: No module named 'ctypes'
=========================== short test summary info ============================
FAILED ../1/numpy/random/tests/test_direct.py::TestSFC64::test_ctypes - Modul...
1 failed, 8 passed, 1 skipped, 82 deselected in 0.22s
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
INTERNALERROR>   File "<string>", line 45, in pytest_runtest_logreport
INTERNALERROR> MemoryError

5 failed, 96 passed in 2.38s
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
FAILED ../1/numpy/random/tests/test_generator_mt19937.py::TestRandomDist::test_dirichlet_moderately_small_alpha
1 failed, 208 passed, 6 skipped, 101 deselected in 1.34s
pytest exit code 1
````

</details>

<details><summary>numpy/random/tests/test_generator_mt19937_regressions.py</summary>

**m172**

````text
...............                                                          [100%]
15 passed in 0.32s
pytest exit code 0
````

</details>

<details><summary>numpy/random/tests/test_random.py</summary>

**m173**

````text
........................................................................ [ 51%]
..............................................................sss....    [100%]
138 passed, 3 skipped in 1.00s
pytest exit code 0
````

</details>

<details><summary>numpy/random/tests/test_randomstate.py</summary>

**m174**

````text
........................
````

SAT exit 1. Last checkpoint: `numpy/random/tests/test_randomstate.py::TestSetState::test_pickle`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e77f76 - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e73e27 - libpython3.14.so!save_dict
   17: 0x2e728e2 - libpython3.14.so!save
   18: 0x2e73e27 - libpython3.14.so!save_dict
   19: 0x2e728e2 - libpython3.14.so!save

Caused by:
    wasm trap: indirect call type mismatch
````

**m174-r001**

````text
........s............................................................... [ 46%]
.....................................................sss............F... [ 93%]
..........                                                               [100%]
=================================== FAILURES ===================================
mtrand.pyx:4377: numpy.core._exceptions._ArrayMemoryError: Unable to allocate 22.9 MiB for an array with shape (1000000, 6) and data type int32
=========================== short test summary info ============================
FAILED ../1/numpy/random/tests/test_randomstate.py::test_integer_repeat[multinomial]
1 failed, 149 passed, 4 skipped, 25 deselected in 2.29s
pytest exit code 1
````

</details>

<details><summary>numpy/random/tests/test_randomstate_regression.py</summary>

**m175**

````text
..............s....                                                      [100%]
18 passed, 1 skipped in 0.36s
pytest exit code 0
````

</details>

<details><summary>numpy/random/tests/test_regression.py</summary>

**m176**

````text
...........                                                              [100%]
11 passed in 0.33s
pytest exit code 0
````

</details>

<details><summary>numpy/random/tests/test_seed_sequence.py</summary>

**m177**

````text
..                                                                       [100%]
2 passed in 0.21s
pytest exit code 0
````

</details>

<details><summary>numpy/random/tests/test_smoke.py</summary>

**m178**

````text
.s..................................................
````

SAT exit 1. Last checkpoint: `numpy/random/tests/test_smoke.py::TestMT19937::test_pickle`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e77f76 - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e73e27 - libpython3.14.so!save_dict
   17: 0x2e728e2 - libpython3.14.so!save
   18: 0x2e73e27 - libpython3.14.so!save_dict
   19: 0x2e728e2 - libpython3.14.so!save

Caused by:
    wasm trap: indirect call type mismatch
````

**m178-r001**

````text
........................................................................ [ 14%]
........................................................................ [ 29%]
........................................................................ [ 43%]
..........
````

SAT exit 1. Last checkpoint: `numpy/random/tests/test_smoke.py::TestPhilox::test_pickle`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e77f76 - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e73e27 - libpython3.14.so!save_dict
   17: 0x2e728e2 - libpython3.14.so!save
   18: 0x2e73e27 - libpython3.14.so!save_dict
   19: 0x2e728e2 - libpython3.14.so!save

Caused by:
    wasm trap: indirect call type mismatch
````

**m178-r002**

````text
............ss.................................................
````

SAT exit 1. Last checkpoint: `numpy/random/tests/test_smoke.py::TestSFC64::test_pickle`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c08fd9 - libpython3.14.so!getset_get
    1: 0x2c9427d - libpython3.14.so!_Py_type_getattro_impl
    2: 0x2c94479 - libpython3.14.so!_Py_type_getattro
    3: 0x2c67904 - libpython3.14.so!PyObject_GetAttr
    4: 0x2d82cfd - libpython3.14.so!_PyEval_EvalFrameDefault
    5: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    6: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
    7: 0x2bfa556 - libpython3.14.so!PyObject_CallOneArg
    8: 0x2e76187 - libpython3.14.so!_Pickle_FastCall
    9: 0x2e72af3 - libpython3.14.so!save
   10: 0x2e77f3b - libpython3.14.so!save_reduce
   11: 0x2e72c3a - libpython3.14.so!save
   12: 0x2e7585e - libpython3.14.so!save_tuple
   13: 0x2e7296a - libpython3.14.so!save
   14: 0x2e77f76 - libpython3.14.so!save_reduce
   15: 0x2e72c3a - libpython3.14.so!save
   16: 0x2e740aa - libpython3.14.so!save_dict
   17: 0x2e728e2 - libpython3.14.so!save
   18: 0x2e73e27 - libpython3.14.so!save_dict
   19: 0x2e728e2 - libpython3.14.so!save

Caused by:
    wasm trap: indirect call type mismatch
````

**m178-r003**

````text
........................................................................ [ 35%]
........................................................................ [ 70%]
............................................................             [100%]
204 passed, 344 deselected in 1.13s
pytest exit code 0
````

</details>

<details><summary>numpy/testing/tests/test_utils.py</summary>

**m179**

````text
........................................................................ [ 51%]
...................................................................      [100%]
139 passed in 1.59s
pytest exit code 0
````

</details>

<details><summary>numpy/tests/test__all__.py</summary>

**m180**

````text
.                                                                        [100%]
1 passed in 0.10s
pytest exit code 0
````

</details>

<details><summary>numpy/tests/test_ctypeslib.py</summary>

**m181**

````text
ss.....ssssssssssssssss                                                  [100%]
5 passed, 18 skipped in 0.23s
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
8 passed in 0.16s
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
2 passed in 0.16s
pytest exit code 0
````

</details>

<details><summary>numpy/tests/test_public_api.py</summary>

**m186**

````text
.s...sFFFF.....                                                          [100%]
=================================== FAILURES ===================================
/1/numpy/tests/test_public_api.py:361: AssertionError: Found unexpected modules: ['numpy.distutils']
/1/numpy/tests/test_public_api.py:427: AttributeError: module 'numpy.ctypeslib' has no attribute 'as_ctypes_type'
/1/numpy/tests/test_public_api.py:465: AssertionError: Modules in the public API that cannot be imported: ['numpy.f2py']
<frozen posixpath>:77: TypeError: expected str, bytes or os.PathLike object, not NoneType
=========================== short test summary info ============================
FAILED ../1/numpy/tests/test_public_api.py::test_all_modules_are_expected - A...
FAILED ../1/numpy/tests/test_public_api.py::test_all_modules_are_expected_2
FAILED ../1/numpy/tests/test_public_api.py::test_api_importable - AssertionEr...
FAILED ../1/numpy/tests/test_public_api.py::test_array_api_entry_point - Type...
4 failed, 9 passed, 2 skipped in 0.94s
pytest exit code 1
````

</details>

<details><summary>numpy/tests/test_reloading.py</summary>

**m187**

````text
..s                                                                      [100%]
2 passed, 1 skipped in 0.22s
pytest exit code 0
````

</details>

<details><summary>numpy/tests/test_scripts.py</summary>

**m188**

````text
xxxs                                                                     [100%]
1 skipped, 3 xfailed in 0.22s
pytest exit code 0
````

</details>

<details><summary>numpy/tests/test_warnings.py</summary>

**m189**

````text
F                                                                        [100%]
=================================== FAILURES ===================================
/1/numpy/tests/test_warnings.py:35: AttributeError: 'Constant' object has no attribute 's'
=========================== short test summary info ============================
FAILED ../1/numpy/tests/test_warnings.py::test_warning_calls - AttributeError...
1 failed in 0.16s
pytest exit code 1
````

</details>

<details><summary>numpy/typing/tests/test_isfile.py</summary>

**m190**

````text
F                                                                        [100%]
=================================== FAILURES ===================================
/1/numpy/typing/tests/test_isfile.py:32: AssertionError
=========================== short test summary info ============================
FAILED ../1/numpy/typing/tests/test_isfile.py::TestIsFile::test_isfile - Asse...
1 failed in 0.21s
pytest exit code 1
````

</details>

<details><summary>numpy/typing/tests/test_runtime.py</summary>

**m191**

````text
.....................x...                                                [100%]
24 passed, 1 xfailed in 0.19s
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
ERROR ../1/numpy/typing/tests/test_typing.py - pytest.PytestRemovedIn9Warning...
1 error in 0.10s
pytest exit code 1
````

</details>

### Individual retries

**numpy/core/tests/test_mem_overlap.py::test_may_share_memory_easy_fuzz**

````text
.                                                                        [100%]
1 passed in 27.43s
pytest exit code 0
````

**numpy/core/tests/test_mem_overlap.py::TestUFunc::test_unary_ufunc_call_fuzz**

````text
.                                                                        [100%]
1 passed in 11.56s
pytest exit code 0
````

**numpy/core/tests/test_half.py::TestHalf::test_half_conversion_rounding[float32-up-down]**

````text
.                                                                        [100%]
1 passed in 0.24s
pytest exit code 0
````

**numpy/core/tests/test_half.py::TestHalf::test_half_ufuncs**

````text
.                                                                        [100%]
1 passed in 0.26s
pytest exit code 0
````

**numpy/ma/tests/test_core.py::TestMaskedArrayArithmetic::test_comparisons_for_numeric[ge-None-F-h]**

````text
.                                                                        [100%]
1 passed in 0.48s
pytest exit code 0
````

### Diagnostic output excluded from the totals

<details><summary>Original demo, whole-suite collection</summary>

**full-original**

No pytest terminal output was flushed.


SAT exit 1. Last checkpoint: `no recorded test or collector`.

````text
Error: error while executing at wasm backtrace:
    0: 0x1b907d4 - libpython3.14.so!cfunction_call
    1: 0x1b296b0 - libpython3.14.so!_PyObject_MakeTpCall
    2: 0x1b2a08a - libpython3.14.so!PyObject_Vectorcall
    3: 0x1cac59f - libpython3.14.so!_PyEval_EvalFrameDefault
    4: 0x1cb7dd3 - libpython3.14.so!_PyEval_Vector
    5: 0x1c9deb4 - libpython3.14.so!builtin___build_class__
    6: 0x1b8fe1f - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
    7: 0x1b2a09f - libpython3.14.so!PyObject_Vectorcall
    8: 0x1cac59f - libpython3.14.so!_PyEval_EvalFrameDefault
    9: 0x1ca3d49 - libpython3.14.so!PyEval_EvalCode
   10: 0x1c9f664 - libpython3.14.so!builtin_exec
   11: 0x1b8fe1f - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   12: 0x1b29f1d - libpython3.14.so!_PyVectorcall_Call
   13: 0x1b2a1c5 - libpython3.14.so!_PyObject_Call
   14: 0x1b2a26a - libpython3.14.so!PyObject_Call
   15: 0x1ca9785 - libpython3.14.so!_PyEval_EvalFrameDefault
   16: 0x1cb7dd3 - libpython3.14.so!_PyEval_Vector
   17: 0x1b2a43f - libpython3.14.so!_PyFunction_Vectorcall
   18: 0x1b297fc - libpython3.14.so!_PyObject_VectorcallDictTstate
   19: 0x1b2a730 - libpython3.14.so!_PyObject_Call_Prepend

Caused by:
    wasm trap: indirect call type mismatch
````

</details>

<details><summary>Test-enabled companion, initial debugging-plugin import</summary>

**full-native**

````text
INTERNALERROR> Traceback (most recent call last):
INTERNALERROR>   File "/1/_pytest/main.py", line 285, in wrap_session
INTERNALERROR>     config._do_configure()
INTERNALERROR>     ~~~~~~~~~~~~~~~~~~~~^^
INTERNALERROR>   File "/1/_pytest/config/__init__.py", line 1119, in _do_configure
INTERNALERROR>     self.hook.pytest_configure.call_historic(kwargs=dict(config=self))
INTERNALERROR>     ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_hooks.py", line 534, in call_historic
INTERNALERROR>     res = self._hookexec(self.name, self._hookimpls.copy(), kwargs, False)
INTERNALERROR>   File "/1/pluggy/_manager.py", line 120, in _hookexec
INTERNALERROR>     return self._inner_hookexec(hook_name, methods, kwargs, firstresult)
INTERNALERROR>            ~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
INTERNALERROR>   File "/1/pluggy/_callers.py", line 167, in _multicall
INTERNALERROR>     raise exception
INTERNALERROR>   File "/1/pluggy/_callers.py", line 121, in _multicall
INTERNALERROR>     res = hook_impl.function(*args)
INTERNALERROR>   File "/1/_pytest/debugging.py", line 66, in pytest_configure
INTERNALERROR>     import pdb
INTERNALERROR> ModuleNotFoundError: No module named 'pdb'
pytest exit code 3
````

</details>

<details><summary>Test-enabled companion, whole-suite collection</summary>

**full-native2**

No pytest terminal output was flushed.


SAT exit 1. Last checkpoint: `no recorded test or collector`.

````text
Error: error while executing at wasm backtrace:
    0: 0x2c60a18 - libpython3.14.so!cfunction_call
    1: 0x2bf98f4 - libpython3.14.so!_PyObject_MakeTpCall
    2: 0x2bfa2ce - libpython3.14.so!PyObject_Vectorcall
    3: 0x2d7c7e3 - libpython3.14.so!_PyEval_EvalFrameDefault
    4: 0x2d88017 - libpython3.14.so!_PyEval_Vector
    5: 0x2d6e0f8 - libpython3.14.so!builtin___build_class__
    6: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
    7: 0x2bfa2e3 - libpython3.14.so!PyObject_Vectorcall
    8: 0x2d7c7e3 - libpython3.14.so!_PyEval_EvalFrameDefault
    9: 0x2d73f8d - libpython3.14.so!PyEval_EvalCode
   10: 0x2d6f8a8 - libpython3.14.so!builtin_exec
   11: 0x2c60063 - libpython3.14.so!cfunction_vectorcall_FASTCALL_KEYWORDS
   12: 0x2bfa161 - libpython3.14.so!_PyVectorcall_Call
   13: 0x2bfa409 - libpython3.14.so!_PyObject_Call
   14: 0x2bfa4ae - libpython3.14.so!PyObject_Call
   15: 0x2d799c9 - libpython3.14.so!_PyEval_EvalFrameDefault
   16: 0x2d88017 - libpython3.14.so!_PyEval_Vector
   17: 0x2bfa683 - libpython3.14.so!_PyFunction_Vectorcall
   18: 0x2bf9a40 - libpython3.14.so!_PyObject_VectorcallDictTstate
   19: 0x2bfa974 - libpython3.14.so!_PyObject_Call_Prepend

Caused by:
    wasm trap: indirect call type mismatch
````

</details>

<details><summary>F2PY after mounting guest stdlib sources</summary>

**diagnose-f2py-reason**

````text
s                                                                        [100%]
=========================== short test summary info ============================
SKIPPED [1] ../1/numpy/f2py/tests/test_block_docstring.py:11: No C compiler available
1 skipped in 0.62s
pytest exit code 0
````

</details>

<details><summary>ctypes after mounting guest stdlib sources</summary>

**diagnose-ctypes**

````text

==================================== ERRORS ====================================
_________ ERROR collecting numpy/core/tests/test_casting_unittests.py __________
ImportError while importing test module '/1/numpy/core/tests/test_casting_unittests.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/python/importlib/__init__.py:88: in import_module
    ???
/1/numpy/core/tests/test_casting_unittests.py:13: in <module>
    import ctypes
/stdlib/ctypes/__init__.py:8: in <module>
    from _ctypes import Union, Structure, Array
E   ModuleNotFoundError: No module named '_ctypes'
=========================== short test summary info ============================
ERROR ../1/numpy/core/tests/test_casting_unittests.py
1 error in 0.55s
pytest exit code 1
````

</details>

**Capability probe in the test-enabled guest**

````text
multiprocessing ModuleNotFoundError No module named 'multiprocessing'
_multiprocessing ModuleNotFoundError No module named '_multiprocessing'
ctypes ModuleNotFoundError No module named 'ctypes'
_ctypes ModuleNotFoundError No module named '_ctypes'
mmap ModuleNotFoundError No module named 'mmap'
distutils ModuleNotFoundError No module named 'distutils'
fileinput ModuleNotFoundError No module named 'fileinput'
_ast_unparse ModuleNotFoundError No module named '_ast_unparse'
code ModuleNotFoundError No module named 'code'
pdb ModuleNotFoundError No module named 'pdb'
subprocess imported
scipy ModuleNotFoundError No module named 'scipy'
mypy ModuleNotFoundError No module named 'mypy'
os.fork False
thread.start RuntimeError can't start new thread
````

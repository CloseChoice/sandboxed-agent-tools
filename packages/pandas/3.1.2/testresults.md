# pandas 3.1.2 upstream results
SAT installed pandas, NumPy, dateutil, tzdata and the pinned test dependencies
in a CPython 3.14 environment built with WASI SDK 34. Tests came from tag
`v3.1.2`, commit `c00460c6f8607524c07f0b506fb232256e1dded2`.

The read-only source mount blocked pytest from opening configuration or
fixture files. Using the scratch copy reached the upstream session hook,
which stopped on the missing `doctest` module. A diagnostic retry that
skipped that hook collected **194,584 cases**, with **18 collection errors**
and **55 skips** before a pytest configuration error. A retry retaining the
JUnit plugin then reached the 180-second host deadline without a final
pytest summary. The upstream series count module passed **2 tests** with
the doctest workaround.

A run across all **47 upstream test groups** recorded **104,337 passed,
14 failed, 11,758 skipped, 174 xfailed, and 6 errors** in the 42 groups
that printed summaries. Four groups timed out (arithmetic, extension,
groupby, and I/O). The frame group hit an internal pytest error while
rendering source through the missing `_ast_unparse` module. Other groups
reported missing `ctypes`, `tracemalloc`, `lzma`, `bz2`, and `pydoc`.
Each group had an independent 75-second deadline.

[Group results and raw logs](../../../sat/target/recipe-runs/pandas-3.1.2/shards.md)

Splitting the five unfinished groups into 98 smaller groups yielded
**54,452 passed, 246 failed, 11,436 skipped, 472 xfailed and 59 errors**
across the groups that printed summaries. The PyTables tests lacked the
optional `tables` dependency.

After adding `ast.unparse` to the guest's build-time initialization, the
22 frame groups and the timed-out datetime arithmetic file finished with
**25,945 passed, 17 failed, 2,095 skipped, 47 xfailed and 2 collection
errors**. The frame API and Arrow interface files still could not import
`pydoc` and `ctypes`, respectively. The datetime file passed 11,687 tests.

[Smaller groups](../../../sat/target/recipe-runs/pandas-3.1.2/retry-depth2/shards.md) ·
[Frame and datetime retry](../../../sat/target/recipe-runs/pandas-3.1.2/retry-ast/shards.md)

[Install](../../../sat/target/recipe-runs/pandas-3.1.2/install-offline.log) ·
[Collection result](../../../sat/target/recipe-runs/pandas-3.1.2/run.V7Su9cko/pytest-output.txt) ·
[Full retry](../../../sat/target/recipe-runs/pandas-3.1.2/run.2qxSOJrg/pytest-output.txt) ·
[Series count](../../../sat/target/recipe-runs/pandas-3.1.2/run.iSwAIluz/pytest-output.txt)

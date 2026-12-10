# Add a SAT Python package recipe

Put each recipe in `packages/<name>/<version>/`. Keep the README short and start
with the commands to build the named SAT environment and rerun the tests on
a fresh Ubuntu checkout.

```text
packages/<name>/<version>/
  README.md                 Build and test commands, with toolchain prerequisites
  recipe.toml or recipe.py  Pinned build inputs and package build steps
  patches/                 WASI patches, if needed
  vendor/                  Licensed and attributed build code, if needed
  shallow_clone.sh         Fetch and verify the exact upstream tag and commit
  build_environment.sh     Build the artifacts and register a SAT Python venv
  run_tests.sh             Run the upstream suite and save pytest output
  test-requirements.txt    Exact pins for test tools and their dependencies
  limitations.md           Brief WASI limitations and working flags or workarounds
  testresults.md           Test totals, grouped failures, and links to the logs
```

## Build and install

- For a universal PyPI wheel that SAT can install on demand, add one
  `name==version` line to the local catalog's `generic.txt`. When a separate
  artifact is useful, use `recipe.toml` with `format = "wheel"`, the wheel URL,
  and its SHA-256, as in the [pytest recipe](pytest/8.4.2/recipe.toml).
  Run the upstream suite and write `testresults.md` for wheel recipes too.
- For a native extension, pin the upstream source, WASI SDK, Python ABI,
  and build tools. Build from the verified checkout and apply patches to a
  build copy. Check in the build inputs, patches, and any needed vendored
  code with its license and attribution. Use configurable tool paths.
- Stage each built package and each built dependency once at
  `<catalog>/<name>/<version>/package.wasm` with its checksum. List exact
  versions of wheel-only dependencies in `<catalog>/generic.txt`, including
  transitive dependencies as needed. Keep an empty `generic.txt` if all pins
  are supplied as artifacts. The catalog is a local folder.

```sh
sat python-venv install 'package==version,pytest==8.4.2' \
    --name package-tests --packages-dir "$catalog"
```

## Run and report

Run the full test suite from the pinned upstream checkout with
`sat package-tests -m pytest`. Grant read access to the checkout and write
access to a scratch directory. Keep the checkout and raw logs locally, with
logs under `sat/target/<name>/`. Check in the scripts and report so another
machine can reproduce the run using the repo and pinned inputs alone.

Record the tag and commit, toolchain, pytest totals, and any tests that
could not finish. Group failures by observed cause, such as a missing
dependency, an unsupported WASI operation, or an assertion failure.
Document verified workarounds in `limitations.md`, for example
`--capture=sys` when FD capture is unavailable.

After the full run is finished and `testresults.md` is written, remove the
temporary test environment using the same `SAT_HOME` as installation:

```sh
sat python-venv remove --name package-tests
```

Remove disposable build and scratch directories after saving the logs.
Keep the checked-out source, raw logs, and reports for reproduction.

See the [NumPy source-build example](../external_tools/python/recipes/numpy_example/README.md)
and the [pytest wheel example](pytest/8.4.2/README.md).

Commit all necessary files after each successful recipe building.

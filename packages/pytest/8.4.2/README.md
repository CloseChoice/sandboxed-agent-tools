# Reproduce the pytest 8.4.2 test run

From the repository root, with Git, Rust, and host Python 3.11 or newer with pip and venv:

```bash
cargo build --release --locked --manifest-path sat/Cargo.toml
recipe=packages/pytest/8.4.2
python3 packages/build.py "$recipe/recipe.toml"
out="$PWD/sat/target/pytest-8.4.2"
catalog="$out/recipe-catalog"
mkdir -p "$catalog/pytest/8.4.2"
cp "$recipe/package.wasm" "$catalog/pytest/8.4.2/"
cp "$recipe/test-requirements.txt" "$catalog/generic.txt"
python3 -m venv "$out/builder"
"$out/builder/bin/python" -m pip install --only-binary=:all: componentize-py==0.25.0
export SAT_COMPONENTIZE_PY="$out/builder/bin/componentize-py"
requirements=$(paste -sd, "$recipe/test-requirements.txt")
export SAT_HOME="$out/registry"
sat/target/release/sat python-venv install "pytest==8.4.2,$requirements" \
    --name pytest-suite --replace --packages-dir "$catalog"
"$recipe/run_tests.sh"
```

`recipe.toml` pins the wheel that produces `package.wasm`. The test runner calls
`shallow_clone.sh` to check out the upstream tag, then saves each module's output
under `sat/target/pytest-8.4.2/`. To use the same SDK as the reference run,
point `SAT_COMPONENTIZE_PY` at a componentize-py 0.25.0 build linked with
WASI SDK 34.0. See [results](testresults.md) and
[workarounds](limitations.md).

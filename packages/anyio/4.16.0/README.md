# anyio 4.16.0

From the repository root, run `python3 packages/build.py packages/anyio/4.16.0/recipe.toml`.
Defers raw guest TLS imports so HTTP-independent APIs load in WASI. It also disables Python subinterpreter imports on WASI.
See the [HTTPX environment results](../../httpx/0.29.0/testresults.md).

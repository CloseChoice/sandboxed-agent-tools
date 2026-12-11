# urllib3 2.8.0

`python3 packages/build.py packages/urllib3/2.8.0/recipe.toml` builds
`package.wasm` from the pinned PyPI wheel.

On WASI, the patch uses the socket module's IPv6 support flag. Probing by
binding `::1` during import can leave a stale WASI network handle in the
component snapshot. The host still checks each outbound connection.
The [Requests recipe](../../requests/2.34.2/README.md) exercises the result.

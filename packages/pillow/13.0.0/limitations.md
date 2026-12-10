# WASI limitations

This build enables zlib and JPEG. Use `--capture=sys` for pytest and
`PYTEST_MODULE=test_file_jpeg.py` to rerun an individual file. Tests using
`mmap` or child processes require WASI capabilities unavailable in SAT.
The pinned componentizer patch enables WASM exception handling during
pre-initialization for libjpeg-turbo's error callbacks.

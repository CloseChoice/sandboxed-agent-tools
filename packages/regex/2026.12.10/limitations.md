# WASI limitations

Shared-iterator tests that create multiple native threads fail on the single-threaded SAT guest. The build aligns its C getter and no-argument callback signatures with CPython's function pointer types.

# WASI limitations

The recipe compiles Rust's standard library as position-independent code. Whole-program optimization keeps Rust's unused WASI imports out of the extension.

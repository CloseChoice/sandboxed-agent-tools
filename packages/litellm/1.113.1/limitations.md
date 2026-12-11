# LiteLLM SDK on WASI

The v1.113.1 Rust bridge pulls in Tokio with networking and a multithreaded
runtime through its required dependencies. Turning off the bridge's default
features still leaves both enabled, and Tokio rejects that feature set on
WASM. A WASI build needs a reduced bridge that uses compatible runtime features.

The [vendored `rustls-native-certs`](vendor/README.md) loads certificates on
WASI from `SSL_CERT_FILE` or the colon-separated `SSL_CERT_DIR`. The runtime
must grant read access to those paths. The loader returns no roots when
neither variable specifies a location.

With Tokio's unstable WASM features enabled for diagnostics, the build passes
the certificate crate and fails in `google-cloud-auth` at `tokio::process`,
which is unavailable on WASI.

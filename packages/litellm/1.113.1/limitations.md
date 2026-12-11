# LiteLLM SDK on WASI

The v1.113.1 Rust bridge pulls in Tokio with networking and a multithreaded
runtime through its required dependencies. Turning off the bridge's default
features still leaves both enabled, and Tokio rejects that feature set on
WASM. A WASI build needs a reduced bridge that uses compatible runtime features.

The locked graph also uses `rustls-native-certs`, which has no WASI platform
loader. SAT's working Python TLS tests pass a CA bundle explicitly.

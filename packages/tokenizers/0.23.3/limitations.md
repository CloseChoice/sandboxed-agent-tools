# WASI limitations

This build supports local synchronous tokenization. The Tokio-based Python methods are disabled on WASI, parallelism is disabled, and the recipe uses upstream's Rust suffix array implementation. Hub-based loading requires a separate compatible Hub client.

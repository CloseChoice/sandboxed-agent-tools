# WASI limitations

The test runner caches six public vocabularies after verifying the upstream hashes. The WASI recipe registers the bundled encoding plugin even when the snapshot cannot enumerate its namespace. Use `num_threads=1` for batch encoding in SAT.

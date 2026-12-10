# WASI limitations
The upstream session hook imports `doctest`, which is missing from this
guest. Use `./run_tests.sh --without-doctest` to skip that hook in the test
copy. Set `PYTEST_TARGET` to a checkout-relative test module to investigate
individual failures. The scratch copy gives pytest a writable test directory
while preserving the verified checkout.

# WASI limitations
The upstream fixtures expect `http.server`, SSL and a local HTTP server.
Use `./run_tests.sh --noconftest` to see which upstream tests can run without
those fixtures. The plain wheel environment can prepare requests. The
[separate SAT HTTP profile](../../../external_tools/python/recipes/http-clients/README.md)
uses the host-managed transport for authorized network requests.

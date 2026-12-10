# WASI limitations
The AnyIO and httpcore recipes defer raw TLS imports so HTTPX can use
`MockTransport`. Raw TLS still requires the guest's missing `_ssl` module.
The upstream network fixtures also require `asyncio` and TLS test tooling.
Use `./run_tests.sh --noconftest` for a diagnostic run without those fixtures.
For authorized network requests, see the
[separate SAT HTTP profile](../../../external_tools/python/recipes/http-clients/README.md).

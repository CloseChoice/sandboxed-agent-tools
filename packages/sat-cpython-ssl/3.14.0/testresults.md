# CPython 3.14 TLS verification

The standalone recipe rebuilt and installed CPython's `_ssl` with
OpenSSL 3.5.10 and WASI SDK 34.0. The Python guest negotiated **TLS 1.3**
with a loopback server and exchanged application data. The guest trusted
only the test certificate supplied through its read grant.

| Check | Result |
| --- | --- |
| TCP endpoint granted | TLS handshake and data exchange succeeded |
| No grant | Socket access denied |
| HTTP hostname grant only | Raw TCP access denied |
| TCP grant for a different port | Connection denied |
| Incorrect TLS hostname | Certificate verification failed |
| Attempt to listen with an outbound grant | Listening denied |

SAT's host library suite passed 28 tests, including TCP argument validation.
A separate component build with all 58 pinned LiteLLM SDK dependencies and
the SSL package succeeded. The guest imported Botocore's HTTPS transport,
HTTPX2, Hugging Face Hub, and OpenAI. These import checks used no outbound
network calls.

[Recipe build](../../../sat/target/wasi-ssl/recipe-build.log) ·
[Loopback checks](../../../sat/target/wasi-ssl/test-tls-rebuilt.log) ·
[Rust tests](../../../sat/target/wasi-ssl/sat-tests-loopback.log) ·
[LiteLLM dependency imports](../../../sat/target/wasi-ssl/litellm-imports.log)

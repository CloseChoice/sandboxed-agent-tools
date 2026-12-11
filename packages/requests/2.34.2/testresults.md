# Requests 2.34.2 upstream results

SAT ran the upstream `tests/` directory from tag `v2.34.2`, commit
`6e83187b8feb273ed4c6cdab5efd8d54901dfab3`, with pytest 8.4.2 on
CPython 3.14.0, WASI SDK 34, and OpenSSL 3.5.10. All 633 cases collected.

| Passed | Failed | Skipped | Expected failures | Setup errors |
| ---: | ---: | ---: | ---: | ---: |
| 384 | 30 | 15 | 1 | 203 |

- 203 setup errors came from the missing `pytest-httpbin` fixture provider
  (199 HTTP, 4 HTTPS). Upstream's fixtures require a server in the guest.
- 25 failures occurred when the upstream test server tried to start a thread.
- 4 timeout tests targeted `10.255.255.1:80`. SAT denied that ungranted
  connection before Requests could observe a timeout.
- 1 `netrc` test returned no credentials from its temporary file.

The separate host fixture passed certificate-verified HTTPS, rejection of
an untrusted certificate, and denial of a connection without a TCP grant.
The rebuilt Python passed pickle round-trips, `unittest.mock` and
`sat python -m unittest` discovery.

[Pytest output](../../../sat/target/recipe-runs/requests-2.34.2/run.nQmUZ71S/pytest-readable.txt) ·
[Raw SAT output](../../../sat/target/recipe-runs/requests-2.34.2/run.nQmUZ71S/pytest-output.txt) ·
[HTTPS checks](../../../sat/target/recipe-runs/requests-2.34.2/https-explicit-ca.log) ·
[Python checks](../../../sat/target/recipe-runs/requests-2.34.2/base-python-tests.log)

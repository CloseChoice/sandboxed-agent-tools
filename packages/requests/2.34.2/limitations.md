# WASI limitations

- The upstream `httpbin` fixtures require a server and threads in the guest.
  Run the upstream tests with `./run_tests.sh` and use `test_https.py` for
  network tests against a server running on the host.
- Grant the exact outbound IP and port with `-- --allow-tcp 127.0.0.1:PORT`.
  Raw TCP connections use numeric addresses. SAT disables guest DNS lookup.
- Requests' default Certifi bundle path points into the component snapshot.
  Grant read access to a PEM CA bundle and pass its guest path as
  `verify="/path/to/ca.pem"` for certificate-verified HTTPS.

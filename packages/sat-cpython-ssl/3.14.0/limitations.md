# WASI limitations

TCP grants apply to one invocation. They match the destination IP and port.
TCP listeners, UDP, and guest DNS lookups remain unavailable. For TLS with
a DNS certificate, connect to the granted IP address and pass the DNS name
as `server_hostname` for SNI and certificate verification.

SAT's HTTP permissions still govern host-mediated HTTP and HTTPS. A raw TCP
grant gives the guest a byte stream to the specified endpoint.

This optional build uses the single-threaded OpenSSL configuration and the
CPython 3.14 ABI from the pinned SAT componentizer. Supply trust roots
explicitly, such as a CA file granted for reading. Adding this package does
not install the host's trust store in the guest.

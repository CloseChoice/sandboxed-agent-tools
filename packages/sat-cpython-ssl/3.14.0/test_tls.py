"""Exercise the native SSL module and SAT's TCP permission against loopback."""

import os
from pathlib import Path
import socket
import ssl
import subprocess
import tempfile
import threading

RECIPE = Path(__file__).resolve().parent
REPO = RECIPE.parents[2]
OUT = REPO / "sat/target/wasi-ssl"
SAT = os.environ.get("SAT_BINARY", str(REPO / "sat/target/release/sat"))

CLIENT = """
import socket, ssl

def connect(port, name="localhost"):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_verify_locations("/fixture/cert.pem")
    with socket.create_connection(("127.0.0.1", port), timeout=5) as raw:
        with context.wrap_socket(raw, server_hostname=name) as connection:
            connection.sendall(b"ping")
            data = b""
            while len(data) < 4:
                chunk = connection.recv(4 - len(data))
                if not chunk:
                    break
                data += chunk
            assert data == b"pong", data
            print(connection.version())
"""


def run_guest(fixtures, name, code, *permissions):
    env = dict(os.environ, SAT_HOME=os.environ.get("SAT_HOME", str(OUT / "registry")))
    certificate = fixtures / "cert.pem"
    run = subprocess.run(
        [SAT, "python-tls", "-c", code, "--", "--read", f"{certificate}::/fixture/cert.pem",
         *permissions],
        env=env, text=True, capture_output=True, timeout=20,
    )
    print(f"{name}: {run.returncode}", flush=True)
    print(run.stdout + run.stderr, end="", flush=True)
    run.check_returncode()


def test_loopback(fixtures):
    cert = fixtures / "cert.pem"
    key = fixtures / "key.pem"
    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
         "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
         "-keyout", key, "-out", cert],
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True,
    )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)

    with socket.socket() as listener, socket.socket() as other:
        listener.bind(("127.0.0.1", 0))
        other.bind(("127.0.0.1", 0))
        listener.listen()
        listener.settimeout(8)
        port = listener.getsockname()[1]
        granted = ("--allow-tcp", f"127.0.0.1:{port}")
        denied = CLIENT + f"""
try:
    connect({port})
except PermissionError:
    print("socket access correctly denied")
else:
    raise AssertionError("connection succeeded without its TCP grant")
"""
        run_guest(fixtures, "default deny", denied)
        run_guest(fixtures, "HTTP grant gives no raw TCP access", denied, "--allow-http", "localhost")
        run_guest(fixtures, "wrong destination port", denied,
                  "--allow-tcp", f"127.0.0.1:{other.getsockname()[1]}")

        outcomes = []

        def serve():
            for _ in range(2):
                try:
                    raw, _ = listener.accept()
                    with raw:
                        raw.settimeout(8)
                        with context.wrap_socket(raw, server_side=True) as conn:
                            assert conn.recv(4) == b"ping"
                            conn.sendall(b"pong")
                            outcomes.append("exchanged data")
                except ssl.SSLError as exc:
                    outcomes.append(exc.reason)

        server = threading.Thread(target=serve, daemon=True)
        server.start()
        try:
            run_guest(fixtures, "verified TLS", CLIENT + f"connect({port})", *granted)
            wrong_name = CLIENT + f"""
try:
    connect({port}, "wrong.example")
except ssl.SSLCertVerificationError as exc:
    assert "hostname mismatch" in str(exc).lower(), exc
    print("hostname verification correctly rejected the certificate")
else:
    raise AssertionError("accepted a certificate for the wrong hostname")
"""
            run_guest(fixtures, "certificate hostname mismatch", wrong_name, *granted)
        finally:
            server.join(timeout=9)
        assert len(outcomes) == 2 and outcomes[0] == "exchanged data", outcomes
        assert outcomes[1] in {"SSLV3_ALERT_BAD_CERTIFICATE", "SSLV3_ALERT_CERTIFICATE_UNKNOWN"}, outcomes

        run_guest(fixtures, "listener denied with outbound grant", """
import socket
with socket.socket() as listener:
    try:
        listener.bind(("0.0.0.0", 0))
        listener.listen()
    except PermissionError:
        print("TCP listening correctly denied")
    else:
        raise AssertionError("outbound TCP grant enabled listening")
""", *granted)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as work:
        test_loopback(Path(work))

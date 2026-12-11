"""Verify Requests HTTPS and outbound TCP permissions against a host fixture."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import ssl
import subprocess
import tempfile
from threading import Thread

REPO = Path(__file__).resolve().parents[3]
OUT = REPO / "sat/target/recipe-runs/requests-2.34.2"
SAT = os.environ.get("SAT_BINARY", str(REPO / "sat/target/release/sat"))

CLIENT = """
with requests.Session() as session:
    session.trust_env = False
    try:
        response = session.get(URL, params={"value": "a b"}, verify=VERIFY, timeout=5)
        response.raise_for_status()
    except EXPECTED as error:
        if EXPECTED is requests.exceptions.SSLError:
            assert "CERTIFICATE_VERIFY_FAILED" in str(error), error
        else:
            assert "Permission denied" in str(error), error
    else:
        assert EXPECTED == (), "request succeeded when it should have failed"
        assert response.json() == {"ok": True}
"""


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path != "/probe?value=a+b":
            self.send_error(404)
            return
        body = b'{"ok": true}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run_guest(label, cert, port, verify, expected, *permissions):
    code = (
        f"import requests\nURL = 'https://127.0.0.1:{port}/probe'\n"
        f"VERIFY = {verify!r}\nEXPECTED = {expected}\n" + CLIENT
    )
    subprocess.run(
        [SAT, "requests-tests", "-c", code, "--",
         "--read", f"{cert}::/fixture/ca.pem", *permissions],
        env=dict(os.environ, SAT_HOME=os.environ.get("SAT_HOME", str(OUT / "registry"))),
        check=True, timeout=25,
    )
    print(f"{label} passed", flush=True)


def make_certificate(cert, key):
    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
         "-subj", "/CN=127.0.0.1", "-addext", "subjectAltName=IP:127.0.0.1",
         "-keyout", key, "-out", cert],
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True,
    )


def run_https(work):
    cert, key = work / "ca.pem", work / "key.pem"
    other_ca = work / "other-ca.pem"
    make_certificate(cert, key)
    make_certificate(other_ca, work / "other-key.pem")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    with ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server:
        server.socket = context.wrap_socket(server.socket, server_side=True)
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            port = server.server_port
            grant = ("--allow-tcp", f"127.0.0.1:{port}")
            run_guest("Default deny", cert, port, "/fixture/ca.pem",
                      "requests.exceptions.ConnectionError")
            run_guest("Verified HTTPS", cert, port, "/fixture/ca.pem", "()", *grant)
            run_guest("Untrusted certificate rejected", other_ca, port, "/fixture/ca.pem",
                      "requests.exceptions.SSLError", *grant)
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as work:
        run_https(Path(work))

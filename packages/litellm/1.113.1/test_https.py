"""Run LiteLLM dependency clients against a loopback TLS fixture."""

from http.server import BaseHTTPRequestHandler, HTTPServer
import argparse
import json
import os
from pathlib import Path
import ssl
import subprocess
import tempfile
from threading import Thread

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
OUT = REPO / "sat/target/recipe-runs/litellm-1.113.1"
SAT = os.environ.get("SAT_BINARY", str(REPO / "sat/target/release/sat"))

CLIENTS = {
    "Boto3 S3": """
import os
from importlib.resources import files
from pathlib import Path
import boto3
import botocore
from botocore.config import Config

# Botocore reads model data through filesystem paths.
resources = files(botocore).joinpath("data")
scratch = Path("/scratch")
model = "s3/2006-03-01"
for name in ("_retry.json", "endpoints.json", "partitions.json",
             "sdk-default-configuration.json", f"{model}/service-2.json.gz",
             f"{model}/service-2.sdk-extras.json", f"{model}/endpoint-rule-set-1.json.gz"):
    (scratch / name).write_bytes(resources.joinpath(*name.split("/")).read_bytes())
os.environ["AWS_DATA_PATH"] = str(scratch)
client = boto3.client("s3", endpoint_url=URL, region_name="us-east-1", verify=CA,
                      aws_access_key_id="fixture-key", aws_secret_access_key="fixture-secret",
                      config=Config(retries={"max_attempts": 0}))
try:
    assert [bucket["Name"] for bucket in client.list_buckets()["Buckets"]] == ["sat-fixture"]
finally:
    client.close()
""",
    "Botocore": """
from botocore.awsrequest import AWSRequest
from botocore.httpsession import URLLib3Session
session = URLLib3Session(verify=CA, timeout=5)
try:
    response = session.send(AWSRequest(method="GET", url=URL + "/probe").prepare())
    assert response.status_code == 200 and response.content == b'{"ok": true}'
finally:
    session.close()
""",
    "HTTPX2": """
import httpx2
with httpx2.Client(verify=context, trust_env=False, timeout=5) as client:
    assert client.get(URL + "/probe").json() == {"ok": True}
""",
    "Hugging Face Hub": """
import httpx2
from huggingface_hub import HfApi, set_client_factory
set_client_factory(lambda: httpx2.Client(verify=context, trust_env=False, timeout=5))
assert HfApi(endpoint=URL).whoami(token="fixture-token")["name"] == "sat-fixture"
""",
    "OpenAI": """
import httpx2
from openai import OpenAI
with OpenAI(base_url=URL + "/v1", api_key="fixture-token", max_retries=0,
            http_client=httpx2.Client(verify=context, trust_env=False, timeout=5)) as client:
    assert [model.id for model in client.models.list()] == ["fixture-model"]
""",
    "aiohttp": """
import asyncio
import aiohttp

async def fetch():
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as client:
        async with client.get(URL + "/probe", ssl=context) as response:
            assert await response.json() == {"ok": True}

asyncio.run(fetch())
""",
}

COMPLETION = """
import os
os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"

import httpx2
import litellm
from openai import OpenAI

with OpenAI(base_url=URL + "/v1", api_key="fixture-token", max_retries=0,
            http_client=httpx2.Client(verify=context, trust_env=False, timeout=5)) as client:
    response = litellm.completion(
        model="openai/gpt-4o-mini",
        messages=[{"role": "user", "content": "Hello"}],
        api_base=URL + "/v1",
        client=client,
        num_retries=0,
    )
    assert response.choices[0].message.content == "Hello from SAT"
"""


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        authorization = self.headers.get("Authorization", "")
        if self.path == "/" and authorization.startswith("AWS4-HMAC-SHA256 Credential=fixture-key/"):
            self.respond(b"<ListAllMyBucketsResult><Buckets><Bucket><Name>sat-fixture</Name>"
                         b"</Bucket></Buckets></ListAllMyBucketsResult>", "application/xml")
            return
        if self.path == "/probe":
            response = {"ok": True}
        elif authorization != "Bearer fixture-token":
            self.send_error(401)
            return
        elif self.path == "/api/whoami-v2":
            response = {"name": "sat-fixture", "type": "user"}
        elif self.path == "/v1/models":
            response = {"object": "list", "data": [
                {"id": "fixture-model", "object": "model", "created": 0, "owned_by": "fixture"}
            ]}
        else:
            self.send_error(404)
            return
        self.respond(json.dumps(response).encode(), "application/json")

    def do_POST(self):
        if self.path != "/v1/chat/completions":
            self.send_error(404)
            return
        if self.headers.get("Authorization") != "Bearer fixture-token":
            self.send_error(401)
            return
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if request.get("model") != "gpt-4o-mini" or request.get("messages") != [
            {"role": "user", "content": "Hello"},
        ]:
            self.send_error(400)
            return
        response = {
            "id": "chatcmpl-fixture", "object": "chat.completion", "created": 0,
            "model": "gpt-4o-mini",
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": "Hello from SAT"}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 3, "total_tokens": 4},
        }
        self.respond(json.dumps(response).encode(), "application/json")

    def respond(self, body, content_type):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def guest(label, code, cert, *permissions, tool="litellm-dependency-tests"):
    command = ["timeout", "--signal=INT", "--kill-after=3s", "20s",
               SAT, tool, "-c", code, "--",
               "--read", f"{cert}::/fixture/ca.pem", *permissions]
    result = subprocess.run(
        command, env=dict(os.environ, SAT_HOME=os.environ.get("SAT_HOME", str(OUT / "registry"))),
        capture_output=True, text=True,
    )
    status = {0: "passed", 124: "timed out"}.get(result.returncode, "failed")
    print(f"{label}: {status}", flush=True)
    print(result.stdout + result.stderr, end="", flush=True)
    return result.returncode == 0


def run_tests(work, sdk=False):
    cert, key = work / "ca.pem", work / "private.pem"
    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
         "-subj", "/CN=127.0.0.1", "-addext", "subjectAltName=IP:127.0.0.1",
         "-keyout", key, "-out", cert],
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True,
    )
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.load_cert_chain(cert, key)
    with HTTPServer(("127.0.0.1", 0), Fixture) as server:
        server.socket = server_context.wrap_socket(server.socket, server_side=True)
        port = server.server_port
        server_thread = Thread(target=server.serve_forever, daemon=True)
        server_thread.start()
        try:
            denied = f"""
import socket
try:
    socket.create_connection(("127.0.0.1", {port}), timeout=5)
except PermissionError:
    pass
else:
    raise AssertionError("connected without a TCP grant")
"""
            tool = "litellm-sdk-tests" if sdk else "litellm-dependency-tests"
            passed = guest("Default deny", denied, cert, tool=tool)
            setup = f"""
import ssl
URL = "https://127.0.0.1:{port}"
CA = "/fixture/ca.pem"
context = ssl.create_default_context(cafile=CA)
"""
            clients = {"LiteLLM completion": COMPLETION} if sdk else CLIENTS
            for label, code in clients.items():
                permissions = ["--allow-tcp", f"127.0.0.1:{port}"]
                if label == "Boto3 S3":
                    scratch = work / "scratch"
                    (scratch / "s3/2006-03-01").mkdir(parents=True)
                    permissions.extend(["--write", f"{scratch}::/scratch"])
                passed = guest(label, setup + code, cert, *permissions, tool=tool) and passed
            return passed
        finally:
            server.shutdown()
            server_thread.join()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", action="store_true", help="test litellm.completion")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as directory:
        raise SystemExit(0 if run_tests(Path(directory), sdk=args.sdk) else 1)

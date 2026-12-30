"""Exercise the real component, including host-enforced capability boundaries."""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
LOGGER = Path.home() / ".codex/skills/sat/scripts/run_sat.py"


def check_console(invoke):
    assert "In [1]:" in invoke("python")  # EOF without a command
    output = invoke("python", data=b"""x = 21
def twice(n):
    return n * 2

twice(x)
_ + 1
Out[3]
In[1]
1 / 0
if !
x
name = input("Name? ")
Ada
name
exit()
print("unreachable")
""")
    for fragment in ("   ...:", "Out[3]: 42", "Out[4]: 43", "Out[5]: 42",
                     "Out[6]: 'x = 21'", "Out[9]: 21", "Name? ", "Out[11]: 'Ada'"):
        assert fragment in output, output
    assert "unreachable" not in output
    assert "Out[1]:" not in output
    session = invoke("python", data=b"""def area(width, height=2):
    'Area of a rectangle.'
    return width * height

area?
area??
%time area(6)
%timeit area(3)
%who
%history
{'numbers': list(range(50))}
""")
    for fragment in ("Signature: area(width, height=2)", "Area of a rectangle.",
                     "Source:\n", "return width * height", "Wall time:", "per loop",
                     "4: %time area(6)", "Out[8]:\n"):
        assert fragment in session, session
    assert invoke("python", "-c", "import sys; print(sys.stdin.read())",
                  data=b"private").strip() == ""


def check(sat, require_native=False):
    with tempfile.TemporaryDirectory(prefix="sat-python-") as temporary:
        project = Path(temporary)
        env = dict(os.environ, SAT_HOME=str(project / "registry"), SAT_PYTHON_SECRET="must-not-leak", SAT_BINARY=str(sat))

        def invoke(*args, ok=True, data=b""):
            prefix = [sys.executable, str(LOGGER), "--"] if LOGGER.exists() else [str(sat)]
            result = subprocess.run([*prefix, *map(str, args)], cwd=project, env=env,
                                    input=data, capture_output=True, timeout=180)
            assert (result.returncode == 0) == ok, (args, result.stdout, result.stderr)
            assert b"must-not-leak" not in result.stdout + result.stderr
            return (result.stdout if ok else result.stderr).decode()

        def run(code, *grants, ok=True):
            return invoke("python", "-c", code, *(["--", *grants] if grants else []), ok=ok)

        invoke("register", ROOT / "dist/python.tar", data=b"[]\n" * 5 + b"unset\n")
        assert "code" in invoke("python", "--help")
        check_console(invoke)
        subprocess.run([sys.executable, str(TESTS / "test_script_cli.py"), "-v"],
                       env=dict(env, SAT_TEST_PYTHON_VENV=""), check=True)
        invoke("python", "script.py", "-c", "pass", ok=False)
        assert run("print(1 + 2)").strip() == "3"
        assert "stdlib and waits passed" in run((TESTS / "guest_stdlib.py").read_text())
        home = project / "scratch"
        home.mkdir()
        run("""
from pathlib import Path
assert Path.home() == Path("/home/sat") == Path("~").expanduser()
nested = Path.home() / "a" / "b"
try:
    (nested / "missing").read_bytes()
except FileNotFoundError:
    pass
else:
    raise AssertionError("missing parent should raise FileNotFoundError")
nested.mkdir(parents=True)
assert nested.is_dir()
""", "--write", f"{home}::/home/sat")
        assert (home / "a" / "b").is_dir()
        message = run("import os, sys; print('first'); print('last', file=sys.stderr); os.abort()", ok=False)
        assert "first\nlast\n" in message and "wasm" in message, message
        (project / "sat_module_probe.py").write_text(
            "import json, sys\nprint(json.dumps(sys.argv[1:]))\n"
        )
        output = invoke(
            "python", "-m", "sat_module_probe", "--help", "--json", "-q",
            "--", "--read", project,
        )
        assert json.loads(output) == ["--help", "--json", "-q"]
        (project / "test_sat_unittest.py").write_text(
            "from unittest import TestCase\n\n"
            "class ExampleTest(TestCase):\n"
            "    def test_value(self):\n"
            "        self.assertEqual(1 + 2, 3)\n"
        )
        output = invoke("python", "-m", "unittest", "-q", "--", "--read", project)
        assert "Ran 1 test" in output and "OK" in output, output
        # Both test runners look up sys.modules['__main__'] for inline code.
        output = run('''
import doctest, unittest
def answer():
    """
    >>> answer()
    42
    """
    return 42
assert doctest.testmod().attempted == 1
class Inline(unittest.TestCase):
    def test_answer(self):
        self.assertEqual(answer(), 42)
unittest.main()
''')
        assert "Ran 1 test" in output and "OK" in output, output
        examples = project / "examples.txt"
        examples.write_text(">>> 6 * 7\n42\n")
        output = invoke("python", "-m", "doctest", "-v", examples, "--", "--read", examples)
        assert "1 passed" in output, output
        examples.write_text(">>> 6 * 7\n41\n")
        assert "Failed example" in invoke("python", "-m", "doctest", examples,
                                          "--", "--read", examples, ok=False)
        fixture = project / "sample.pickle"
        fixture.write_bytes(b"I42\n.")
        assert "STOP" in invoke("python", "-m", "pickletools", fixture, "--", "--read", fixture)
        first = invoke("python", "-m", "uuid", "-u", "uuid4")
        assert first != invoke("python", "-m", "uuid", "-u", "uuid4")
        assert run("import sys; print(sys.platform)").strip() == "wasi"
        assert run("import sys; print(sys.version_info[:2])").strip() == "(3, 14)"
        run("raise ValueError('expected')", ok=False)
        run("raise SystemExit(2)", ok=False)
        run("raise SystemExit(0)")
        assert "True" in run("import os; print('SAT_PYTHON_SECRET' not in os.environ)")
        assert json.loads(invoke("python", "-c", "print('hello')", "--json")) == "hello\n"
        assert "stdlib helpers passed" in run(r'''
import collections, configparser, difflib, heapq, html.parser, importlib.abc
import importlib.machinery, pkgutil, shlex, sys, sysconfig

assert collections.Counter('aba').most_common(1) == [('a', 2)]
assert heapq.nsmallest(2, [4, 1, 3]) == [1, 3]
diff = list(difflib.unified_diff(['old'], ['new'], lineterm=''))
assert diff[-2:] == ['-old', '+new']
assert pkgutil.resolve_name('html:escape') is html.escape
assert html.unescape('&copy;') == '©'
class TextParser(html.parser.HTMLParser):
    def handle_data(self, data):
        self.text = data
parser = TextParser()
parser.feed('<b>a &amp; b</b>')
assert parser.text == 'a & b'
args = ['echo', 'two words', "it's"]
assert shlex.split(shlex.join(args)) == args
config = configparser.ConfigParser()
config.read_string(b'\xef\xbb\xbf[test]\nvalue = 42'.decode('utf-8-sig'))
assert config.getint('test', 'value') == 42
assert issubclass(importlib.machinery.SourceFileLoader, importlib.abc.SourceLoader)
assert sysconfig.get_platform().startswith('wasi')
assert sysconfig.get_config_var('MULTIARCH') == sys.implementation._multiarch == 'wasm32-wasi'
assert sysconfig.get_path('stdlib').startswith(sys.prefix + '/')
print('stdlib helpers passed')
''')
        assert "stdlib passed" in run('''
import collections, csv, datetime, decimal, fractions, hashlib, io, json, logging
import pickletools, uuid
import math, pathlib, pickle, re, sqlite3, statistics, tarfile, tomllib, unittest, zipfile
from unittest.mock import patch
assert collections.Counter('aba')['a'] == 2
assert next(csv.reader(['"a,b",c'])) == ['a,b', 'c']
assert datetime.datetime.strptime('2026-11-14', '%Y-%m-%d').day == 14
assert decimal.Decimal('0.1') + decimal.Decimal('0.2') == decimal.Decimal('0.3')
assert fractions.Fraction(1, 2) + fractions.Fraction(1, 3) == fractions.Fraction(5, 6)
assert hashlib.sha256(b'abc').hexdigest().startswith('ba7816bf')
assert json.loads(json.dumps({'hello': 'world'}))['hello'] == 'world'
assert math.sqrt(81) == 9 and statistics.mean([2, 4]) == 3
payload = {'bytes': b'wasm', 'values': [1, None]}
for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
    assert pickle.loads(pickletools.optimize(pickle.dumps(payload, protocol))) == payload
assert uuid.UUID(str(uuid.uuid4())).version == 4
assert uuid.uuid5(uuid.NAMESPACE_DNS, 'python.org').hex == '886313e13b8a53729b900c9aee199e5d'
class WasmTest(unittest.TestCase):
    @patch('math.sqrt', return_value=3)
    def test_patch(self, mock):
        self.assertEqual(math.sqrt(81), 3)
        mock.assert_called_once_with(81)
        with self.assertLogs('sat.stdlib') as logs:
            logging.getLogger('sat.stdlib').warning('captured')
        self.assertEqual(logs.output, ['WARNING:sat.stdlib:captured'])
result = unittest.TextTestRunner(stream=io.StringIO()).run(
    unittest.defaultTestLoader.loadTestsFromTestCase(WasmTest)
)
assert result.testsRun == 1 and result.wasSuccessful()
assert math.sqrt(81) == 9
assert re.findall(r'\\d+', 'x12') == ['12']
assert tomllib.loads('n = 3')['n'] == 3
db = sqlite3.connect(':memory:')
assert db.execute('select 1 + 2').fetchone()[0] == 3
for archive in ('zip', 'tar'):
    data = io.BytesIO()
    if archive == 'zip':
        with zipfile.ZipFile(data, 'w', compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr('hello.txt', 'hello')
        data.seek(0)
        with zipfile.ZipFile(data) as z:
            assert z.read('hello.txt') == b'hello'
    else:
        with tarfile.open(fileobj=data, mode='w:gz') as t:
            entry = tarfile.TarInfo('hello.txt')
            entry.size = 5
            t.addfile(entry, io.BytesIO(b'hello'))
        data.seek(0)
        with tarfile.open(fileobj=data, mode='r:gz') as t:
            assert t.extractfile('hello.txt').read() == b'hello'
print('stdlib passed')
''')
        source = project / "input.txt"
        source.write_text("granted input")
        if require_native or run("import sys; print('_bz2' in sys.modules)").strip() == "True":
            assert "native passed" in run(f'''
import bz2, lzma, mmap, ssl
import ctypes, ctypes.util, errno, fcntl, hashlib, os, _hashlib, _multiprocessing
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
assert os.getuid() == os.geteuid() == os.getgid() == os.getegid() == 1000
assert ctypes.pointer(ctypes.c_int(42)).contents.value == 42
ctypes.pythonapi.Py_GetVersion.restype = ctypes.c_char_p
assert ctypes.pythonapi.Py_GetVersion().startswith(b"3.14")
try:
    ctypes.CDLL("libc.so")
except OSError:
    pass
else:
    raise AssertionError("host library loaded")
import pwd, grp, termios, pty, resource, multiprocessing.pool
assert pwd.getpwuid(os.getuid()).pw_dir == "/home/sat"
assert grp.getgrnam("sat").gr_gid == os.getgid()
assert len(pwd.getpwall()) == len(grp.getgrall()) == 1
for action in (lambda: termios.tcgetattr(0), pty.openpty,
               lambda: resource.getrlimit(resource.RLIMIT_NOFILE)):
    try:
        action()
    except OSError as exc:
        assert exc.errno in (errno.ENOSYS, errno.ENOTTY)
    else:
        raise AssertionError("unexpected host capability")
assert _hashlib.pbkdf2_hmac("sha1", b"password", b"salt", 1).hex() == "0c60c80f961f0e71f3a9b524af6012062fe037a6"
with open({str(source)!r}, "rb") as stream:
    assert isinstance(fcntl.fcntl(stream, fcntl.F_GETFL), int)
    try:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        assert exc.errno == errno.ENOSYS
    else:
        raise AssertionError("WASI cannot promise an exclusive file lock")
data = b"round trip" * 100
for codec in (bz2, lzma):
    assert codec.decompress(codec.compress(data)) == data
with mmap.mmap(-1, 16) as buf:
    buf.write(b"hello")
    assert buf[:5] == b"hello"
    buf.flush()
with open({str(source)!r}, "rb") as file:
    with mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as buf:
        assert buf[:] == b"granted input"
    with mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_COPY) as buf:
        buf[0] = 65
        assert buf[0] == 65
    try:
        mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_WRITE)
    except NotImplementedError:
        pass
    else:
        raise AssertionError("writable shared mapping accepted")
context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
assert context.get_ciphers()
print("native passed")
''', "--read", source)
            assert source.read_text() == "granted input"
        if require_native:
            # Exercise TLS without granting any sockets or using the host trust store.
            cert, key = project / "cert.pem", project / "key.pem"
            subprocess.run([
                "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
                "-keyout", key, "-out", cert,
            ], capture_output=True, check=True)
            tls = run(f'''
CERT = {str(cert)!r}
KEY = {str(key)!r}
import ssl
client = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
client.load_verify_locations(CERT)
server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
server.load_cert_chain(CERT, KEY)

def exchange(name):
    to_client = ssl.MemoryBIO()
    to_server = ssl.MemoryBIO()
    c = client.wrap_bio(to_client, to_server, server_hostname=name)
    s = server.wrap_bio(to_server, to_client, server_side=True)
    for _ in range(10):
        for peer in (c, s):
            try:
                peer.do_handshake()
            except ssl.SSLWantReadError:
                pass
        if c.version() and s.version():
            break
    assert c.version() == s.version() == "TLSv1.3"
    c.write(b"ping")
    assert s.read() == b"ping"
    print("verified", c.version())

exchange("localhost")
try:
    exchange("wrong.invalid")
except ssl.SSLCertVerificationError:
    print("hostname mismatch rejected")
else:
    raise AssertionError("incorrect TLS hostname accepted")
''', "--read", cert, "--read", key)
            assert "verified TLSv1.3" in tls and "hostname mismatch rejected" in tls, tls
        outside = project / "secret.txt"
        outside.write_text("ungranted input")
        destination = project / "output.txt"
        run(f"open({str(source)!r}).read()", ok=False)
        assert "granted input" in run(f"print(open({str(source)!r}).read())", "--read", source)
        run(f"open({str(outside)!r}).read()", "--read", source, ok=False)
        run(f"open({str(source)!r}, 'w').write('overwrite')", "--read", source, ok=False)
        run(f"open({str(destination)!r}, 'w').write('denied')", ok=False)
        destination.touch()
        run(f"open({str(destination)!r}, 'w').write('allowed')", "--write", destination)
        assert destination.read_text() == "allowed" and source.read_text() == "granted input"
        script = project / "script.py"
        script.write_text("print(__name__)\n")
        invoke("python", script, ok=False)
        assert "__main__" in invoke("python", script, "--", "--read", script)
        run_path = f"import runpy; runpy.run_path({str(script)!r})"
        run(run_path, ok=False)
        assert "<run_path>" in run(run_path, "--read", script)
        if os.name != "nt":
            link = project / "escape.txt"
            link.symlink_to(outside)
            run(f"open({str(link)!r}).read()", "--read", source, ok=False)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            run(f"import socket; socket.create_connection(('127.0.0.1', {listener.getsockname()[1]}))", ok=False)
        subprocess.run([sys.executable, str(TESTS / "test_xml.py"), "--sat", str(sat)],
                       env=env, check=True)
    print("python: execution, stdlib/XML, file grants, read-only access, environment and network isolation passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sat", type=Path, default=ROOT.parents[1] / "sat/target/debug/sat")
    parser.add_argument("--skip-build", action="store_true")
    parser.add_argument("--require-native", action="store_true")
    args = parser.parse_args()
    if not args.skip_build:
        subprocess.run(["bash", str(ROOT / "package.sh")], check=True)
    check(args.sat.resolve(), args.require_native)

"""Integration checks for a SAT binary with the Python tool registered."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

LOGGER = Path.home() / ".codex/skills/sat/scripts/run_sat.py"
PRELUDE = """
import errno, os, tempfile
from pathlib import Path
def refused(action):
    try:
        action()
    except PermissionError:
        return
    raise AssertionError("unexpected access")
"""


class GuestTempTests(unittest.TestCase):
    def run_guest(self, code, *grants, warning=False):
        command = ([sys.executable, str(LOGGER), "--"] if LOGGER.exists()
                   else [os.environ.get("SAT_BINARY", "sat")])
        command += ["python", "-c", PRELUDE + code]
        if grants:
            command += ["--", *grants]
        result = subprocess.run(command, capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr.count("--read /tmp::/host_tmp"), int(warning))
        if warning:
            self.assertIn("read-only", result.stderr)

    def test_isolation(self):
        with tempfile.TemporaryDirectory() as folder:
            name = Path(folder).name
            self.run_guest(f"""
assert Path('/').is_dir() and 'tmp' in os.listdir('/')
assert not os.access('/', os.W_OK)
assert not Path('/tmp/{name}').exists()
assert tempfile.gettempdir() == '/tmp'
with tempfile.TemporaryDirectory() as d:
    assert Path(d).parent == Path('/tmp')
p = Path('/tmp/{name}')
p.mkdir()
(p / 'data').write_text('private')
(p / 'data').rename(p / 'moved')
assert (p / 'moved').read_text() == 'private'
""")
            self.assertEqual(list(Path(folder).iterdir()), [])
            self.run_guest(f"assert not Path('/tmp/{name}').exists()")

    def test_explicit_mount(self):
        with tempfile.TemporaryDirectory() as folder:
            host = Path(folder) / "data"
            host.write_text("unchanged")
            self.run_guest("""
assert Path('/tmp/data').read_text() == 'unchanged'
refused(lambda: Path('/tmp/data').write_text('bad'))
refused(lambda: Path('/tmp/new').touch())
""", "--read", f"{folder}::/tmp", warning=True)
            self.assertEqual(host.read_text(), "unchanged")
            self.assertFalse((host.parent / "new").exists())
            self.run_guest("Path('/tmp/data').write_text('saved')", "--write", f"{folder}::/tmp")
            self.assertEqual(host.read_text(), "saved")

    def test_redirect_and_nested_grants(self):
        with tempfile.TemporaryDirectory() as folder:
            host = Path(folder) / "data"
            host.write_text("unchanged")
            self.run_guest("""
Path('/tmp/data').write_text('private')
assert Path('/host_tmp/data').read_text() == 'unchanged'
refused(lambda: Path('/host_tmp/data').write_text('bad'))
""", "--read", f"{folder}::/host_tmp")
            self.run_guest("""
assert Path('/tmp/input').read_text() == 'unchanged'
refused(lambda: Path('/tmp/input').write_text('bad'))
Path('/tmp/result').touch()
Path('/tmp/out/saved').write_text('saved')
try:
    Path('/tmp/out/data').rename('/tmp/moved')
except OSError as exc:
    assert exc.errno == errno.EXDEV, exc
else:
    raise AssertionError('host file moved into scratch')
""", "--read", f"{host}::/tmp/input", "--write", f"{folder}::/tmp/out")
            self.assertEqual(host.read_text(), "unchanged")
            self.assertEqual((host.parent / "saved").read_text(), "saved")
            self.assertFalse((host.parent / "result").exists())

    @unittest.skipUnless(os.name == "posix" and not Path("/tmp").is_symlink(), "requires real /tmp")
    def test_host_tmp(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as folder:
            host = Path(folder) / "probe"
            host.write_text("unchanged")
            self.run_guest(f"""
assert Path('{host}').read_text() == 'unchanged'
refused(lambda: Path('{host}').write_text('bad'))
""", "--read", "/tmp", warning=True)
            self.run_guest(f"""
Path('/tmp/probe').write_text('private')
assert Path('/host_tmp/{host.parent.name}/probe').read_text() == 'unchanged'
assert not any(p.name.startswith('.sat-guest-tmp-') for p in Path('/host_tmp').iterdir())
""", "--read", "/tmp::/host_tmp")
            self.assertEqual(host.read_text(), "unchanged")


if __name__ == "__main__":
    unittest.main()

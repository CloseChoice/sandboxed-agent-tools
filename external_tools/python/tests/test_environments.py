"""Verify the shipped Python profile also works in generated environments."""
import argparse
from pathlib import Path
import runpy
import zipfile


def fixture(folder):
    # This is a local synthetic wheel. No index or third-party code is used.
    files = {
        "profile_check/__init__.py": (
            "import sys, ssl, mmap, xml.etree.ElementTree\n"
            "assert sys.platform == 'wasi'\n"
            "BUILD_PATH = __file__\n"
            "import socket\n"
            "assert socket.gethostname() == 'sat'\n"
            "try:\n"
            "    socket.getaddrinfo('snapshot.invalid', 443)\n"
            "except PermissionError:\n"
            "    pass\n"
            "else:\n"
            "    raise AssertionError('snapshot DNS probe reached WASI')\n"
            "from pathlib import Path\n"
            "assert not Path('/0/sources.zip').exists()\n"
            "from . import late\n"
        ),
        "profile_check/late.py": "VALUE = 42\ndef nested(): return lambda: 42\n",
        "profile_check/on_demand.py": "VALUE = 73\n",
        "profile_check/subdir/blob.bin": bytes(range(256)) * 300,
        "sat_namespace/nested/late.py": "VALUE = 51\n",
        "profile_check/data.txt": "embedded",
        "profile_check.pth": "import socket_probe\n",
        "socket_probe.py": (
            "import socket, sys\n"
            "try:\n"
            "    socket.socket(socket.AF_INET6, socket.SOCK_STREAM)\n"
            "except PermissionError as exc:\n"
            "    assert 'snapshot' in str(exc)\n"
            "    sys._test_hook = sys.platform\n"
        ),
    }
    folder.mkdir()
    write_wheel(folder, "profile_check", files)
    write_wheel(folder, "namespace_check", {
        "sat_namespace/other/plugin.py": "def run(): return 123\n",
        "namespace_check-1.0.dist-info/entry_points.txt":
            "[sat.test]\nprobe = sat_namespace.other.plugin:run\n",
    })


def write_wheel(folder, project, files, *, requires=None):
    dist = f"{project}-1.0.dist-info/"
    files[dist + "METADATA"] = f"Metadata-Version: 2.1\nName: {project}\nVersion: 1.0\n"
    if requires:
        files[dist + "METADATA"] += f"Requires-Dist: {requires}\n"
    files[dist + "WHEEL"] = "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    files[dist + "RECORD"] = "".join(name + ",,\n" for name in [*files, dist + "RECORD"])
    with zipfile.ZipFile(folder / f"{project}-1.0-py3-none-any.whl", "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)


PROFILE = """
import bz2, lzma, mmap, ssl, sys, os, xml.etree.ElementTree as ET
assert sys.platform == "wasi"
assert os.getenv("HOME") == "/home/sat"
assert ssl.OPENSSL_VERSION
import ctypes, fcntl, _hashlib, _multiprocessing, timeit, secrets, webbrowser
import colorsys, logging.config, plistlib, string.templatelib, wsgiref.handlers
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
assert os.geteuid() == 1000
assert ctypes.c_int(27).value == 27
from email.policy import HTTP
from zoneinfo import ZoneInfo
assert HTTP.linesep == chr(13) + chr(10)
assert ET.fromstring("<sat/>").tag == "sat"
for codec in (bz2, lzma):
    assert codec.decompress(codec.compress(b"test")) == b"test"
"""


def deferred_imports(invoke, project):
    wheels = project / "deferred"
    wheels.mkdir()
    # The import names deliberately differ from the distribution names.
    write_wheel(wheels, "helper_dist", {
        "optional_gui/__init__.py":
            "from . import partial\n"
            "import sys\n"
            "if getattr(sys, 'attempted_gui', False): raise AssertionError('retried import')\n"
            "sys.attempted_gui = True\n"
            "import missing_gui_toolkit\n",
        "optional_gui/partial.py": "VALUE = 1\n",
        "usable_helper.py": "VALUE = 42\n",
    })
    write_wheel(wheels, "app_dist", {"real_app.py": "VALUE = 7\n"}, requires="helper-dist==1.0")
    args = ["python-venv", "install", "--name", "mixed", "--wheels-dir", wheels]
    warning = ("warning: could not import optional_gui (helper-dist==1.0): "
               "ModuleNotFoundError: No module named 'missing_gui_toolkit'")
    cache = project / "registry/.cache/python-venv"
    for flags in [(), ("--replace",)]:
        diagnostics = invoke(*args, "app-dist==1.0", *flags, stderr=True)
        assert diagnostics.count(warning) == 1, diagnostics
        assert "could not import usable_helper" not in diagnostics
        builds = {p.name: p.stat().st_mtime_ns for p in cache.glob("*.wasm")}
        if not flags:
            first = builds
        else:
            assert first and first == builds, "expected cached environment"
    invoke("mixed", "-c", """
import real_app, usable_helper, sys
assert real_app.VALUE + usable_helper.VALUE == 49
assert "optional_gui.partial" not in sys.modules
for _ in range(2):
    try:
        import optional_gui
    except ModuleNotFoundError as e:
        assert e.name == 'missing_gui_toolkit', e
    else:
        raise AssertionError("broken import succeeded")
""")
    # A requested wheel can expose both an optional module and usable code.
    explicit = "app-dist==1.0,helper-dist==1.0"
    invoke(*args, explicit, "--replace", "--defer-import", "typo",
           expect_error="not a top-level module")
    for _ in range(2):
        diagnostic = invoke(*args, explicit, "--replace", "--defer-import", "optional_gui", stderr=True)
        assert "could not import optional_gui" in diagnostic and "missing_gui_toolkit" in diagnostic
        invoke("mixed", "-c", "import usable_helper; assert usable_helper.VALUE == 42")
    # Same resolved wheels and name. A cached lenient environment must not
    # satisfy a new explicit request for the broken distribution.
    invoke(*args, explicit, "--replace",
           expect_error="missing_gui_toolkit")
    invoke("mixed", "-c", "import real_app; assert real_app.VALUE == 7")
    write_wheel(wheels, "needs_gui", {"needs_it.py": "import optional_gui\n"},
                requires="helper-dist==1.0")
    invoke(*args, "needs-gui==1.0", "--replace", expect_error="missing_gui_toolkit")


def install(invoke, project):
    invoke("python-venv", "install", "--name", "base")
    invoke("base", "-c", PROFILE + "assert not hasattr(sys, '_test_hook')\n")
    folder = project / "wheels"
    fixture(folder)
    diagnostics = invoke("python-venv", "install", "namespace-check==1.0", "--name", "plugins",
                         "--wheels-dir", folder, stderr=True)
    assert "warning: could not import" not in diagnostics, diagnostics
    invoke("plugins", "-c", """
import sys
from importlib.metadata import entry_points
probe, = entry_points(group="sat.test")
assert "sat_namespace.other.plugin" not in sys.modules
assert probe.load()() == 123
""")
    args = ["python-venv", "install", "profile-check==1.0", "namespace-check==1.0", "--name", "python",
            "--wheels-dir", folder]
    invoke(*args)
    probe = Path(__file__).with_name("guest_stdlib.py").read_text()
    assert "stdlib and waits passed" in invoke("python", "-c", probe)
    assert "ok" in invoke("python", "-c", PROFILE + """
import profile_check, importlib.resources, importlib.metadata, pkgutil
from pathlib import Path
# A stale WASI network resource traps the guest on the first lookup.
import socket
for _ in range(2):
    try:
        socket.getaddrinfo("after.invalid", 443)
    except socket.gaierror:
        pass
    else:
        raise AssertionError("ungranted DNS lookup succeeded")
assert profile_check.late.VALUE == 42
assert profile_check.late.nested().__code__.co_filename == profile_check.late.__file__
from sat_namespace.other import plugin
assert plugin.run() == 123
assert sys._test_hook == 'wasi'
assert importlib.resources.files(profile_check).joinpath("data.txt").read_text() == "embedded"
root = Path("/sat-packages/profile_check")
assert Path(profile_check.__file__) == root / "__init__.py"
cached = Path(profile_check.BUILD_PATH)
assert cached.samefile(root / "__init__.py")
from sat_namespace.nested import late
assert late.VALUE == 51
assert importlib.resources.files(profile_check) == root
assert importlib.metadata.version("profile-check") == "1.0"
assert pkgutil.get_data("profile_check", "data.txt") == b"embedded"
assert "profile_check.on_demand" not in sys.modules
from profile_check import on_demand
assert on_demand.VALUE == 73
assert sorted(p.name for p in root.iterdir()) == [
    "__init__.py", "data.txt", "late.py", "on_demand.py", "subdir"]
blob = root / "subdir/blob.bin"
assert blob.is_file() and blob.stat().st_size == 76800
with open(blob, "rb", buffering=0) as raw:
    assert len(raw.read(76800)) == 76800
with open(blob, "rb") as stream:
    stream.seek(65535)
    assert stream.read(3) == bytes([255, 0, 1])
    stream.seek(0)
    assert stream.read() == bytes(range(256)) * 300
assert not (root / "missing").exists()
for action in (
    lambda: cached.write_bytes(b"x"), lambda: blob.write_bytes(b"x"), lambda: blob.open("a"), blob.unlink,
    lambda: blob.rename(root / "renamed"), lambda: (root / "new").mkdir(),
    lambda: (root / "new").touch(), lambda: os.utime(blob, (1, 1)),
):
    try:
        action()
    except OSError:
        pass
    else:
        raise AssertionError(action)
assert blob.read_bytes() == bytes(range(256)) * 300
print("ok")
""")
    big = project / "large"
    big.write_bytes(bytes(range(256)) * 1024)
    invoke("python", "-c", """
with open("/large", "rb", buffering=0) as raw:
    assert len(raw.read(262144)) == 262144
""", "--", "--read", f"{big}::/large")
    for mount in ["/sat-packages", "/1/profile_check", "/python", "/python/email"]:
        invoke("python", "-c", "pass", "--", "--write", f"{folder}::{mount}",
               expect_error="overlaps the read-only package mount")
    invoke("python", "-c", """
from pathlib import Path
assert Path("/sat-packages/profile_check/data.txt").read_text() == "embedded"
Path("/11/out").write_text("ok")
""", "--", "--write", f"{folder}::/11")
    assert (folder / "out").read_text() == "ok"
    (folder / "out").unlink()
    cache = project / "registry/.cache/python-venv"
    before = {p.name: p.stat().st_mtime_ns for p in cache.glob("*.wasm")}
    assert len(before) == 3, before
    invoke(*args, "--replace")
    assert before == {p.name: p.stat().st_mtime_ns for p in cache.glob("*.wasm")}
    deferred_imports(invoke, project)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sat", type=Path, required=True)
    args = parser.parse_args()
    check = runpy.run_path(str(Path(__file__).with_name("test_http.py")))["check"]
    check(args.sat.resolve(), install)

"""Verify the shipped Python profile also works in generated environments."""
import argparse
from pathlib import Path
import runpy
import zipfile


def fixture(folder):
    # This is a local synthetic wheel. No index or third-party code is used.
    dist = "profile_check-1.0.dist-info/"
    files = {
        "profile_check/__init__.py": (
            "import sys, ssl, mmap, xml.etree.ElementTree\n"
            "assert sys.platform == 'wasi'\n"
            "BUILD_PATH = __file__\n"
            "from . import late\n"
        ),
        "profile_check/late.py": "VALUE = 42\n",
        "profile_check/on_demand.py": "VALUE = 73\n",
        "profile_check/subdir/blob.bin": bytes(range(256)) * 300,
        "sat_namespace/nested/late.py": "VALUE = 51\n",
        "profile_check/data.txt": "embedded",
        "profile_check.pth": "import sys; sys._test_hook = sys.platform\n",
        dist + "METADATA": "Metadata-Version: 2.1\nName: profile-check\nVersion: 1.0\n",
        dist + "WHEEL": "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
    }
    files[dist + "RECORD"] = "".join(name + ",,\n" for name in [*files, dist + "RECORD"])
    folder.mkdir()
    with zipfile.ZipFile(folder / "profile_check-1.0-py3-none-any.whl", "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)


PROFILE = """
import bz2, lzma, mmap, ssl, sys, os, xml.etree.ElementTree as ET
assert sys.platform == "wasi"
assert os.getenv("HOME") == "/home/sat"
assert ssl.OPENSSL_VERSION
assert ET.fromstring("<sat/>").tag == "sat"
for codec in (bz2, lzma):
    assert codec.decompress(codec.compress(b"test")) == b"test"
"""


def install(invoke, project):
    invoke("python-venv", "install", "--name", "base")
    invoke("base", "-c", PROFILE + "assert not hasattr(sys, '_test_hook')\n")
    folder = project / "wheels"
    fixture(folder)
    args = ["python-venv", "install", "profile-check==1.0", "--name", "python",
            "--wheels-dir", folder]
    invoke(*args)
    assert "ok" in invoke("python", "-c", PROFILE + """
import profile_check, importlib.resources, importlib.metadata, pkgutil
from pathlib import Path
assert profile_check.late.VALUE == 42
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
    for mount in ["/sat-packages", "/1/profile_check"]:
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
    assert len(before) == 2, before
    invoke(*args, "--replace")
    assert before == {p.name: p.stat().st_mtime_ns for p in cache.glob("*.wasm")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sat", type=Path, required=True)
    args = parser.parse_args()
    check = runpy.run_path(str(Path(__file__).with_name("test_http.py")))["check"]
    check(args.sat.resolve(), install)

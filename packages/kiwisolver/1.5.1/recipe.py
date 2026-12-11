"""Build the kiwisolver extension against SAT's CPython 3.14 WASI ABI."""
import hashlib
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
PACKAGES = HERE.parents[1]
sys.path.insert(0, str(PACKAGES))
from build import write_package
from meson_recipe import cross_file, cxx_exception_flags, installed_wheel


def fetch(url, digest, path):
    urllib.request.urlretrieve(url, path)
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError(f"Digest mismatch for {path.name}")
    return path


def build(work):
    if sys.version_info[:2] != (3, 14):
        raise ValueError("Use the CPython 3.14 build environment")
    sdk = Path(os.environ["WASI_SDK_PATH"]).resolve()
    if (sdk / "VERSION").read_text().splitlines()[0] != "34.0":
        raise ValueError("This recipe requires WASI SDK 34.0")
    env = dict(os.environ, WASI_SDK_PATH=str(sdk))
    spec = tomllib.loads((HERE / "recipe.toml").read_text())
    with tarfile.open(fetch(spec["source"], spec["sha256"], work / "source.tar.gz")) as archive:
        archive.extractall(work, filter="data")
    with zipfile.ZipFile(fetch(spec["cppy"], spec["cppy-sha256"], work / "cppy.whl")) as archive:
        archive.extractall(work / "cppy")
    source = work / f"kiwisolver-{spec['version']}"
    for patch in sorted((HERE / "patches").glob("*.patch")):
        subprocess.run(["git", "apply", patch], cwd=source, check=True)
    cpp_flags, link_flags = cxx_exception_flags(sdk, "_cext")
    cross_file(work, sdk, env, cxx_options=(cpp_flags, link_flags))
    include = work / "prefix/include/python3.14"
    tool = [PACKAGES / "cross/wasi-cc.sh", "clang++"]
    target = work / "site/kiwisolver"
    shutil.copytree(source / "py/kiwisolver", target)
    extension = target / "_cext.cpython-314-wasm32-wasi.so"
    subprocess.run([
        *tool, "-std=c++11", "-DNDEBUG", "-O2", "-fPIC", "-fvisibility=hidden", "-shared", *cpp_flags,
        "-I", include, "-I", source, "-I", work / "cppy/cppy/include",
        *sorted((source / "py/src").glob("*.cpp")), *link_flags,
        "-o", extension,
    ], env=env, check=True)
    wheel = installed_wheel(source, target, work)
    write_package(HERE / "package.wasm", wheel.read_bytes())


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        build(Path(temp))

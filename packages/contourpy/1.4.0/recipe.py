"""Build the pinned ContourPy release for SAT's CPython 3.14 WASI ABI."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import urllib.request

import pybind11

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from build import write_package
from meson_recipe import cross_file, cxx_exception_flags, installed_wheel


def build(work):
    if sys.version_info[:2] != (3, 14):
        raise ValueError("Use the CPython 3.14 build environment")
    sdk = Path(os.environ["WASI_SDK_PATH"]).resolve()
    if (sdk / "VERSION").read_text().splitlines()[0] != "34.0":
        raise ValueError("This recipe requires WASI SDK 34.0")
    spec = tomllib.loads((HERE / "recipe.toml").read_text())
    archive = work / "source.tar.gz"
    urllib.request.urlretrieve(spec["source"], archive)
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != spec["sha256"]:
            raise ValueError("ContourPy source digest mismatch")
    with tarfile.open(archive) as source:
        source.extractall(work, filter="data")
    env = dict(os.environ, WASI_SDK_PATH=str(sdk),
               PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"],
               PKG_CONFIG_PATH=str(Path(pybind11.__file__).parent / "share/pkgconfig"))
    cross = cross_file(work, sdk, env, cxx_options=cxx_exception_flags(sdk, "_contourpy"))
    include = work / "prefix/include/python3.14"
    settings = cross.read_text().replace("[binaries]\n", "[binaries]\npkg-config = 'pkg-config'\n")
    settings = settings.replace("'clang++']", f"'clang++', '-I{include}']")
    cross.write_text(settings)
    tree = work / f"contourpy-{spec['version']}"
    build_dir, stage = work / "build", work / "stage"
    meson = [sys.executable, "-m", "mesonbuild.mesonmain"]
    subprocess.run([*meson, "setup", build_dir, "--cross-file", cross,
                    "--prefix=/", "--buildtype=release", "--wrap-mode=nodownload",
                    "-Dwerror=false", "-Db_lto=false", "-Dpython.bytecompile=-1",
                    "-Dpython.platlibdir=/site", "-Dpython.purelibdir=/site"],
                   cwd=tree, env=env, check=True)
    subprocess.run([*meson, "compile", "-C", build_dir, "-j", "3"], env=env, check=True)
    subprocess.run([*meson, "install", "-C", build_dir, "--no-rebuild", "--destdir", stage],
                   env=env, check=True)
    output = installed_wheel(tree, stage / "site/contourpy", work)
    write_package(HERE / "package.wasm", output.read_bytes())


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        build(Path(temp))

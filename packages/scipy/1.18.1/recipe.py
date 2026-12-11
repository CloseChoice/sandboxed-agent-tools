"""Build the pinned SciPy release and its native extensions for SAT."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import urllib.request
import zipfile

import numpy
import pybind11

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from build import write_package
from meson_recipe import cross_file, installed_wheel, numpy_headers


def build(work, openblas, archive, cpython_source):
    sdk = Path(os.environ["WASI_SDK_PATH"]).resolve()
    if sys.version_info[:2] != (3, 14) or (sdk / "VERSION").read_text().splitlines()[0] != "34.0":
        raise ValueError("use CPython 3.14 and WASI SDK 34.0")
    spec = tomllib.loads((HERE / "recipe.toml").read_text())
    stem = f"scipy-{spec['version']}"
    if archive is None:
        archive = work / f"{stem}.tar.gz"
        urllib.request.urlretrieve(spec["source"], archive)
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != spec["sha256"]:
            raise ValueError("SciPy source digest mismatch")
    with tarfile.open(archive) as source:
        source.extractall(work, filter="data")
    tree = work / stem
    vendor = HERE / "vendor/scipy"
    for patch in sorted(vendor.glob("*.patch")):
        subprocess.run(["git", "apply", patch], cwd=tree, check=True)
    env = dict(os.environ, WASI_SDK_PATH=str(sdk), CCACHE_DISABLE="1",
               MESON_RSP_THRESHOLD="1000000",
               PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"],
               PKG_CONFIG_LIBDIR=os.pathsep.join(map(str, (openblas / "lib/pkgconfig",
                   work / "numpy/_core/lib/pkgconfig",
                   Path(pybind11.__file__).parent / "share/pkgconfig"))))
    cross = cross_file(work, sdk, env, archive=cpython_source)
    numpy_include = numpy_headers(HERE.parents[1], "2.5.5", work)
    with zipfile.ZipFile(HERE.parents[1] / "numpy/2.5.5/package.wasm") as wheel:
        for path in ("numpy/_core/lib/libnpymath.a", "numpy/_core/lib/pkgconfig/numpy.pc"):
            wheel.extract(path, work)
    shutil.copytree(Path(numpy.__file__).parent / "f2py/src", work / "numpy/f2py/src")
    include = work / "prefix/include/python3.14"
    settings = cross.read_text().replace(str(HERE.parents[1] / "cross/wasi-cc.sh"),
                                         str(HERE / "scipy-cc.sh"))
    settings = settings.replace("[binaries]\n", "[binaries]\npkg-config = 'pkg-config'\n")
    for driver in ("clang", "clang++"):
        settings = settings.replace(f"'{driver}']", f"'{driver}', '-I{include}']")
    cpu = ["-fPIC", "-include", str(vendor / "scipy_rename.h"),
           "-D_WASI_EMULATED_SIGNAL", "-D_WASI_EMULATED_PROCESS_CLOCKS", "-D_WASI_EMULATED_MMAN",
           "-D_WASI_EMULATED_GETPID", "-DNPY_NO_SIGNAL", "-mllvm", "-wasm-enable-sjlj",
           "-mllvm", "-wasm-use-legacy-eh=false"]
    cpp = [*cpu, "-Xclang", "-target-feature", "-Xclang", "+exception-handling",
           "-DDUCC0_NO_LOWLEVEL_THREADING", "-DHIGHS_NO_DEFAULT_THREADS",
           "-DBOOST_MATH_PROMOTE_DOUBLE_POLICY=false"]
    shims = work / "lapack-shims.o"
    subprocess.run([sdk / "bin/clang", "--target=wasm32-wasip2", "-fPIC",
                    "-O2", "-c", vendor / "scipy_lapack_shims.c", "-o", shims], check=True)
    libs = sdk / "share/wasi-sysroot/lib/wasm32-wasip2"
    runtime = [str(shims), str(libs / "libsetjmp.a"),
               *(str(libs / f"libwasi-emulated-{name}.a")
                 for name in ("signal", "mman", "getpid", "process-clocks"))]
    settings = settings.replace("c_args = ['-fPIC']", f"c_args = {[*cpu, '-fwasm-exceptions']!r}\nc_link_args = {runtime!r}")
    settings = settings.replace("cpp_args = ['-fPIC']", f"cpp_args = {cpp!r}")
    settings = settings.replace("cpp_link_args = [", f"cpp_link_args = {runtime!r} + [")
    settings = settings.replace("[properties]\n", f"[properties]\nnumpy-include-dir = '{numpy_include}'\n")
    cross.write_text(settings)
    build_dir, stage = work / "build", work / "stage"
    meson = [sys.executable, "-m", "mesonbuild.mesonmain"]
    subprocess.run([*meson, "setup", build_dir, "--cross-file", cross,
                    "--prefix=/", "--buildtype=release", "--wrap-mode=nodownload",
                    "-Db_ndebug=if-release", "-D_without-fortran=true", "-Duse-pythran=false",
                    "-Dblas=openblas", "-Dlapack=openblas", "-Dpython.bytecompile=-1",
                    "-Dpython.platlibdir=/site", "-Dpython.purelibdir=/site"],
                   cwd=tree, env=env, check=True)
    subprocess.run([*meson, "compile", "-C", build_dir, "-j", env.get("BUILD_JOBS", "4")],
                   env=env, check=True)
    subprocess.run([*meson, "install", "-C", build_dir, "--no-rebuild", "--destdir", stage],
                   env=env, check=True)
    site = stage / "site"
    startup = site / "sat-scipy.pth"
    startup.write_text((HERE / startup.name).read_text())
    output = installed_wheel(tree, site / "scipy", work, extra_paths=(startup,))
    write_package(HERE / "package.wasm", output.read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("openblas", type=Path, help="OpenBLAS WASI install prefix")
    parser.add_argument("--archive", type=Path, help="Reuse the checksum-pinned SciPy archive")
    parser.add_argument("--cpython-source", type=Path, help="Reuse the checksum-pinned CPython archive")
    parser.add_argument("--scratch", type=Path, help="Parent directory for the temporary build")
    parser.add_argument("--keep-build", action="store_true", help="Keep the build directory")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=args.scratch, delete=not args.keep_build) as temp:
        if args.keep_build:
            print(f"Build directory: {temp}", flush=True)
        build(Path(temp), args.openblas.resolve(), args.archive, args.cpython_source)

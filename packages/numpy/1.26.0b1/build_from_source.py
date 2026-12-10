"""Compile NumPy for SAT's CPython 3.14 WASI environment into a separate local catalog."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile
import tomllib
import urllib.request

HERE = Path(__file__).resolve().parent
PACKAGES = HERE.parents[1]
NUMPY = "7bc18034031f32e5d03bb646c472dabd1623e9d5"
CPYTHON = "267f0e225186719674344c06ccc3aab68b621ee1"
SDK_HASHES = {
    "x86_64-linux": "b7d4d944c88503e4f21d84af07ac293e3440b1b6210bfd7fe78e0afd92c23bc2",
    "arm64-linux": "4cf4c553c4640e63e780442146f87d83fdff5737f988c06a6e3b2f0228e37665",
    "x86_64-macos": "163dfd47f989b1a682744c1ae1f0e09a83ff5c4bbac9dcd8546909ab54cda5a1",
    "arm64-macos": "055c3dc2766772c38e71a05d353e35c322c7b2c6458a36a26a836f9808a550f8",
}


def run(args, cwd, env=None):
    subprocess.run(args, cwd=cwd, env=env, check=True)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def sources(work, host):
    sdk = work / f"wasi-sdk-27.0-{host}"
    archive = work / (sdk.name + ".tar.gz")
    urllib.request.urlretrieve(
        f"https://github.com/WebAssembly/wasi-sdk/releases/download/wasi-sdk-27/{archive.name}", archive)
    if digest(archive) != SDK_HASHES[host]:
        raise ValueError(f"WASI SDK checksum mismatch for {archive.name}")
    with tarfile.open(archive) as sdk_tar:
        sdk_tar.extractall(work, filter="data")
    archive.unlink()

    cpython = work / "cpython"
    run(["git", "init", "--quiet", cpython], work)
    run(["git", "fetch", "--depth=1", "https://github.com/dicej/cpython.git", CPYTHON], cpython)
    run(["git", "checkout", "--detach", CPYTHON], cpython)
    numpy = work / "numpy"
    run(["sh", HERE / "shallow_clone.sh", HERE.name, numpy], work)
    if subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=numpy, text=True).strip() != NUMPY:
        raise ValueError("the NumPy release tag does not match the pinned commit")
    run(["git", "submodule", "update", "--init", "--depth", "1"], numpy)
    return sdk, cpython, numpy


def build_python_abi(work, sdk, cpython, jobs):
    target = work / "python-target"
    target.mkdir()
    prefix = work / "target-prefix"
    wasm = cpython / "Tools/wasm"
    env = dict(os.environ, WASI_SDK_PATH=str(sdk), CONFIG_SITE=str(wasm / "wasi/config.site-wasm32-wasi"),
               CFLAGS="-O2 -g0 -fPIC", CCACHE_DISABLE="1")
    build = subprocess.check_output([cpython / "config.guess"], text=True).strip()
    run([wasm / "wasi-env", cpython / "configure", f"--build={build}", "--host=wasm32-unknown-wasip2",
         f"--with-build-python={sys.executable}", f"--prefix={prefix}", "--enable-wasm-dynamic-linking",
         "--disable-test-modules"], target, env)
    # Use CPython's configured built-in modules and libraries for this target.
    (target / "sat.mk").write_text(
        "include Makefile\n"
        "libpython-sat: $(LIBRARY_OBJS)\n"
        "\t$(CC) -shared -o libpython3.14.so $(LIBRARY_OBJS) $(MODLIBS) $(LIBS)\n")
    run(["make", f"-j{jobs}", "-f", "sat.mk", "inclinstall", "pybuilddir.txt", "libpython-sat"], target, env)
    config_dir = target / (target / "pybuilddir.txt").read_text().strip()
    return prefix / "include/python3.14", config_dir, target / "libpython3.14.so"


def build_numpy(work, sdk, numpy, headers, config_dir, library, jobs):
    env_dir = work / "host-tools"
    run([sys.executable, "-m", "venv", env_dir], work)
    python = env_dir / "bin/python"
    run([python, "-m", "pip", "--isolated", "install", "--index-url", "https://pypi.org/simple",
         "--only-binary=:all:", "Cython==3.0.12", "setuptools==71.1.0"], work)
    clang = sdk / "bin/wasm32-wasip2-clang"
    flags = f"-fPIC -I{headers}"
    sysconfig, = config_dir.glob("_sysconfigdata_*.py")
    env = dict(os.environ, PATH=str(python.parent) + os.pathsep + os.environ["PATH"],
               CC=str(clang), CXX=str(clang) + "++", AR=str(sdk / "bin/llvm-ar"),
               RANLIB=str(sdk / "bin/llvm-ranlib"), LDSHARED=f"{clang} -shared",
               CFLAGS=flags + " -D__EMSCRIPTEN__=1 -DNPY_NO_SIGNAL", CXXFLAGS=flags,
               LDFLAGS=f"-shared {library}", PYTHONPATH=str(config_dir),
               _PYTHON_HOST_PLATFORM="wasi-wasm32", _PYTHON_SYSCONFIGDATA_NAME=sysconfig.stem,
               NPY_DISABLE_SVML="1", NPY_BLAS_ORDER="", NPY_LAPACK_ORDER="")
    dest = work / "numpy-build"
    run([python, "setup.py", "build", "--build-base", dest, "--disable-optimization", "-j", str(jobs)],
        numpy, env)
    tree, = dest.glob("lib.*/numpy")
    if not (tree / "core/_multiarray_umath.cpython-314-wasm32-wasi.so").is_file():
        raise ValueError("NumPy build is missing the WASI core extension")
    archive = work / "numpy-wasi.tar.gz"
    with tarfile.open(archive, "w:gz") as out:
        out.add(tree, arcname="numpy")
    return archive


def package_archive(work, archive):
    metadata = tomllib.loads((HERE / "recipe.toml").read_text())
    catalog = work / "packages"
    folder = catalog / metadata["name"] / metadata["version"]
    folder.mkdir(parents=True)
    shutil.copyfile(PACKAGES / "generic.txt", catalog / "generic.txt")
    numpy = work / "numpy"
    notices = [numpy / "LICENSE.txt", numpy / "LICENSES_bundled.txt",
               numpy / "numpy/linalg/lapack_lite/LICENSE.txt",
               numpy / "numpy/core/include/numpy/libdivide/LICENSE.txt",
               numpy / "numpy/ma/LICENSE", *sorted((numpy / "numpy/random").rglob("LICENSE.md"))]
    with (folder / "LICENSE.txt").open("w") as out:
        print("WASI port: Joel Dice and the dicej/wasi-wheels contributors (v0.0.2).\n", file=out)
        for notice in notices:
            print(notice.relative_to(numpy), notice.read_text(), sep="\n", file=out)
        dragon4 = (numpy / "numpy/core/src/multiarray/dragon4.c").read_text()
        print("Dragon4", dragon4[:dragon4.index("*/") + 2], sep="\n", file=out)
    metadata.update(sha256=digest(archive), source=archive.as_uri())
    recipe = folder / "recipe.toml"
    recipe.write_text("# Locally compiled NumPy archive\n" +
                      "".join(f"{key} = {json.dumps(value)}\n" for key, value in metadata.items()))
    run([sys.executable, PACKAGES / "build.py", recipe, "--source", archive], work)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path, help="new directory for sources, build outputs and the local catalog")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    work = args.work.resolve()
    system = {"Darwin": "macos", "Linux": "linux"}.get(platform.system())
    arch = {"aarch64": "arm64"}.get(platform.machine(), platform.machine())
    host = f"{arch}-{system}"
    if sys.version_info[:2] != (3, 14) or host not in SDK_HASHES:
        parser.error("use host Python 3.14 on Linux or macOS (x86_64 or arm64)")
    if args.jobs < 1 or any(c.isspace() for c in str(work)):
        parser.error("use a positive job count and a work path without whitespace for the native build tools")
    work.mkdir(parents=True, exist_ok=False)
    sdk, cpython, numpy = sources(work, host)
    headers, config, library = build_python_abi(work, sdk, cpython, args.jobs)
    archive = build_numpy(work, sdk, numpy, headers, config, library, args.jobs)
    package_archive(work, archive)


if __name__ == "__main__":
    main()

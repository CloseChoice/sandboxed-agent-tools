"""Build CPython's native SSL module for SAT's pinned WASI Python."""

import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

from wheel.wheelfile import WheelFile

HERE = Path(__file__).resolve().parent
PACKAGES = HERE.parents[1]
sys.path.insert(0, str(PACKAGES))
from build import write_package
from meson_recipe import CPYTHON, TAG, cross_file

OPENSSL = "openssl-3.5.10"
OPENSSL_SHA256 = "809c73022dfbda5dc7c6c6908cb838d59cbbace61c02f4e6b5cbf0b3c456ca03"


def build_extension(work, sdk, jobs, openssl_archive, cpython_archive):
    env = dict(os.environ, WASI_SDK_PATH=str(sdk))
    if openssl_archive is None:
        openssl_archive = work / f"{OPENSSL}.tar.gz"
        url = f"https://github.com/openssl/openssl/releases/download/{OPENSSL}/{OPENSSL}.tar.gz"
        urllib.request.urlretrieve(url, openssl_archive)
    with openssl_archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != OPENSSL_SHA256:
            raise ValueError("unexpected OpenSSL source digest")
    with tarfile.open(openssl_archive) as source:
        source.extractall(work, filter="data")
    openssl = work / OPENSSL
    cc = sdk / "bin/wasm32-wasip2-clang"
    flags = [
        "-DOPENSSL_NO_UNIX_SOCK",
        "-D_WASI_EMULATED_SIGNAL", "-D_WASI_EMULATED_MMAN",
        "-D_WASI_EMULATED_GETPID", "-D_WASI_EMULATED_PROCESS_CLOCKS",
    ]
    openssl_env = dict(env, CC=str(cc), AR=str(sdk / "bin/llvm-ar"),
                       RANLIB=str(sdk / "bin/llvm-ranlib"))
    subprocess.run(
        ["./Configure", "gcc", "no-shared", "no-threads", "no-asm", "no-dso",
         "no-module", "no-tests", "no-ui-console", "no-quic", "no-engine",
         "-fPIC", *flags, "--prefix=/openssl"],
        cwd=openssl, env=openssl_env, check=True,
    )
    subprocess.run(["make", "-j", jobs, "build_generated"], cwd=openssl, check=True)
    subprocess.run(["make", "-j", jobs, "libssl.a", "libcrypto.a"], cwd=openssl, check=True)

    cross_file(work, sdk, env, archive=cpython_archive)
    cpython = work / f"cpython-{CPYTHON}"
    patch = HERE / "patches/single-threaded-wasi.patch"
    subprocess.run(["git", "apply", patch], cwd=cpython, check=True)
    module = work / "_ssl.cpython-314-wasm32-wasi.so"
    driver = PACKAGES / "cross/wasi-cc.sh"
    include = [cpython / "Include", cpython / "Include/internal",
               work / "prefix/include/python3.14", openssl / "include"]
    syslib = sdk / "share/wasi-sysroot/lib/wasm32-wasip2"
    subprocess.run(
        [driver, "clang", "-O2", "-fPIC", "-shared", *flags,
         *(f"-I{path}" for path in include),
         "-Wl,--no-entry,--no-export-dynamic,--export=PyInit__ssl",
         cpython / "Modules/_ssl.c", openssl / "libssl.a", openssl / "libcrypto.a",
         *(syslib / f"libwasi-emulated-{lib}.a"
           for lib in ("signal", "mman", "getpid", "process-clocks")),
         "-o", module],
        env=env, check=True,
    )
    return cpython, openssl, module


def package(work, cpython, openssl, module):
    dist = "sat_cpython_ssl-3.14.0"
    wheel = work / f"{dist}-{TAG}.whl"
    with WheelFile(wheel, "w") as archive:
        archive.write(module, module.name)
        archive.write(cpython / "Lib/ssl.py", "ssl.py")
        archive.write(cpython / "LICENSE", f"{dist}.dist-info/licenses/CPython-LICENSE")
        archive.write(openssl / "LICENSE.txt", f"{dist}.dist-info/licenses/OpenSSL-LICENSE.txt")
        archive.writestr("sat-cpython-ssl.pth", "import ssl\n")
        archive.writestr(f"{dist}.dist-info/METADATA", (
            "Metadata-Version: 2.1\nName: sat-cpython-ssl\nVersion: 3.14.0\n"
        ))
        archive.writestr(f"{dist}.dist-info/WHEEL", (
            f"Wheel-Version: 1.0\nRoot-Is-Purelib: false\nTag: {TAG}\n"
        ))
    write_package(HERE / "package.wasm", wheel.read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--openssl-source", type=Path)
    parser.add_argument("--cpython-source", type=Path)
    parser.add_argument("--jobs", default="4")
    args = parser.parse_args()
    sdk = Path(os.environ["WASI_SDK_PATH"]).resolve()
    if sys.version_info[:2] != (3, 14) or (sdk / "VERSION").read_text().splitlines()[0] != "34.0":
        parser.error("build with CPython 3.14 and WASI SDK 34.0")
    with tempfile.TemporaryDirectory() as work:
        inputs = build_extension(Path(work), sdk, args.jobs, args.openssl_source, args.cpython_source)
        package(Path(work), *inputs)

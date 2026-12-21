"""Cross-compile the native stdlib additions for the release Python component."""
import argparse
import hashlib
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parent
PACKAGES = ROOT.parents[1] / "packages"
SSL_RECIPE = PACKAGES / "sat-cpython-ssl/3.14.0/recipe.py"
SUFFIX = ".cpython-314-wasm32-wasi.so"


def unpack(work, sources, url, digest):
    archive = (sources or work) / url.rsplit("/", 1)[1]
    if sources is None:
        urllib.request.urlretrieve(url, archive)
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError(f"unexpected source digest for {archive.name}")
    with tarfile.open(archive) as source:
        source.extractall(work, filter="data")
    return work / archive.name.removesuffix(".tar.gz")


def build(work, sdk, jobs, sources):
    # Reuse the TLS recipe's pinned CPython tree, generated headers and OpenSSL.
    tls = runpy.run_path(str(SSL_RECIPE))
    openssl = sources / f"{tls['OPENSSL']}.tar.gz" if sources else None
    cpython = sources / f"cpython-{tls['CPYTHON']}.tar.gz" if sources else None
    src, _, ssl_module = tls["build_extension"](work, sdk, jobs, openssl, cpython)
    out = work / "native"
    out.mkdir()
    shutil.copyfile(ssl_module, out / ssl_module.name)
    shutil.copyfile(src / "Lib/ssl.py", out / "ssl.py")

    def extension(name, *args):
        subprocess.run([
            PACKAGES / "cross/wasi-cc.sh", "clang", "-O2", "-fPIC", "-shared",
            "-DPy_BUILD_CORE_MODULE", f"-I{src}/Include", f"-I{src}/Include/internal",
            f"-I{work}/prefix/include/python3.14",
            f"-Wl,--no-entry,--no-export-dynamic,--export=PyInit_{name}",
            *args, "-o", out / (name + SUFFIX),
        ], check=True, env=dict(os.environ, WASI_SDK_PATH=str(sdk)))

    subprocess.run(["git", "apply", ROOT / "mmap-wasi.patch"], cwd=src, check=True)
    extension("mmap", "-D_WASI_EMULATED_MMAN", src / "Modules/mmapmodule.c", "-lwasi-emulated-mman")

    bz = unpack(work, sources, "https://sourceware.org/pub/bzip2/bzip2-1.0.8.tar.gz",
                "ab5a03176ee106d3f0fa90e381da478ddae405918153cca248e682cd0c4a2269")
    files = ("blocksort", "huffman", "crctable", "randtable", "compress", "decompress", "bzlib")
    extension("_bz2", f"-I{bz}", src / "Modules/_bz2module.c", *(bz / f"{f}.c" for f in files))

    xz = unpack(work, sources, "https://github.com/tukaani-project/xz/releases/download/v5.8.4/xz-5.8.4.tar.gz",
                "0014c7886930454fe8bd4228665b51af55eeae560ea135c9c4cd33f55b2591d9")
    env = dict(os.environ, CC=str(sdk / "bin/wasm32-wasip2-clang"), AR=str(sdk / "bin/llvm-ar"),
               RANLIB=str(sdk / "bin/llvm-ranlib"), CFLAGS="-O2 -fPIC")
    subprocess.run([
        "./configure", "--host=wasm32-unknown-wasip2", "--disable-shared", "--enable-static",
        "--disable-threads", "--disable-xz", "--disable-xzdec", "--disable-lzmadec",
        "--disable-lzmainfo", "--disable-lzma-links", "--disable-scripts", "--disable-doc",
        "--disable-nls", "--disable-rpath", "--disable-sandbox",
    ], cwd=xz, env=env, check=True)
    subprocess.run(["make", "-j", jobs, "-C", "src/liblzma"], cwd=xz, check=True)
    extension("_lzma", f"-I{xz}/src/liblzma/api", src / "Modules/_lzmamodule.c",
              xz / "src/liblzma/.libs/liblzma.a")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path, help="directory of pinned archives for offline builds")
    parser.add_argument("--jobs", default="4")
    args = parser.parse_args()
    sdk = Path(os.environ["WASI_SDK_PATH"]).resolve()
    if sys.version_info[:2] != (3, 14) or (sdk / "VERSION").read_text().splitlines()[0] != "34.0":
        parser.error("build with CPython 3.14 and WASI SDK 34.0")
    target = ROOT / "target/native"
    target.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        native = build(Path(work), sdk, args.jobs, args.sources)
        shutil.copytree(native, target, dirs_exist_ok=True)

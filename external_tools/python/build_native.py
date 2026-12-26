"""Cross-compile the native stdlib additions for the release Python component."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parent
CPYTHON = "0e13686da8bb881b059d35e23c32bcd2e6440099"
CPYTHON_SHA256 = "8d42591ce8bed8a873ff7165fea6dfa46309ca32bd5cd8d5fc1b639d59c49a2f"
OPENSSL = "openssl-3.5.10"
OPENSSL_SHA256 = "809c73022dfbda5dc7c6c6908cb838d59cbbace61c02f4e6b5cbf0b3c456ca03"
SUFFIX = ".cpython-314-wasm32-wasi.so"


def unpack(work, sources, url, digest, filename=None):
    archive = (sources or work) / (filename or url.rsplit("/", 1)[1])
    if sources is None:
        urllib.request.urlretrieve(url, archive)
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError(f"unexpected source digest for {archive.name}")
    with tarfile.open(archive) as source:
        source.extractall(work, filter="data")
    return work / archive.name.removesuffix(".tar.gz")


def prepare_cpython(work, sources, sdk):
    src = unpack(work, sources, f"https://codeload.github.com/dicej/cpython/tar.gz/{CPYTHON}",
                 CPYTHON_SHA256, f"cpython-{CPYTHON}.tar.gz")
    subprocess.run(["git", "apply", ROOT / "ssl-wasi.patch", ROOT / "mmap-wasi.patch"],
                   cwd=src, check=True)
    target = work / "config"
    target.mkdir()
    env = dict(os.environ, WASI_SDK_PATH=str(sdk), CCACHE_DISABLE="1",
               CONFIG_SITE=str(src / "Tools/wasm/wasi/config.site-wasm32-wasi"),
               CFLAGS="--target=wasm32-wasip2 -fPIC", LDFLAGS="--target=wasm32-wasip2")
    guess = subprocess.check_output([src / "config.guess"], text=True).strip()
    subprocess.run([
        src / "Tools/wasm/wasi-env", src / "configure", "--host=wasm32-unknown-wasip2",
        f"--build={guess}", f"--with-build-python={sys.executable}", f"--prefix={work / 'prefix'}",
        "--disable-test-modules", "--enable-ipv6",
    ], cwd=target, env=env, check=True)
    subprocess.run(["make", "inclinstall"], cwd=target, env=env, check=True)
    return src


def build_ssl(work, sources, sdk, jobs, src, extension):
    openssl = unpack(work, sources,
                     f"https://github.com/openssl/openssl/releases/download/{OPENSSL}/{OPENSSL}.tar.gz",
                     OPENSSL_SHA256)
    cc = sdk / "bin/wasm32-wasip2-clang"
    flags = [
        "-DOPENSSL_NO_UNIX_SOCK",
        "-D_WASI_EMULATED_SIGNAL", "-D_WASI_EMULATED_MMAN",
        "-D_WASI_EMULATED_GETPID", "-D_WASI_EMULATED_PROCESS_CLOCKS",
    ]
    openssl_env = dict(os.environ, CC=str(cc), AR=str(sdk / "bin/llvm-ar"),
                       RANLIB=str(sdk / "bin/llvm-ranlib"))
    subprocess.run(
        ["./Configure", "gcc", "no-shared", "no-threads", "no-asm", "no-dso",
         "no-module", "no-tests", "no-ui-console", "no-quic", "no-engine",
         "-fPIC", *flags, "--prefix=/openssl"],
        cwd=openssl, env=openssl_env, check=True,
    )
    subprocess.run(["make", "-j", jobs, "build_generated"], cwd=openssl, check=True)
    subprocess.run(["make", "-j", jobs, "libssl.a", "libcrypto.a"], cwd=openssl, check=True)

    syslib = sdk / "share/wasi-sysroot/lib/wasm32-wasip2"
    extension("_ssl", *flags, f"-I{openssl}/include", src / "Modules/_ssl.c",
              openssl / "libssl.a", openssl / "libcrypto.a",
              *(syslib / f"libwasi-emulated-{lib}.a"
                for lib in ("signal", "mman", "getpid", "process-clocks")))

    extension("_hashlib", *flags, f"-I{openssl}/include", src / "Modules/_hashopenssl.c",
              openssl / "libcrypto.a",
              *(syslib / f"libwasi-emulated-{lib}.a"
                for lib in ("signal", "mman", "getpid", "process-clocks")))


def build_compat(work, src, extension):
    # Reuse the bounded WASI calling convention from the SAT ctypes recipe.
    support = ROOT / "wasi"
    with (work / "signatures.h").open("wb") as stream:
        subprocess.run([sys.executable, "-I", support / "signatures.py"], stdout=stream, check=True)
    extension("_ctypes", f"-I{work}", f"-I{support}", "-DPy_BUILD_CORE_MODULE",
              "-DHAVE_FFI_PREP_CIF_VAR=1", "-DHAVE_FFI_PREP_CLOSURE_LOC=1",
              "-DHAVE_FFI_CLOSURE_ALLOC=1", "-Ddlopen=sat_dlopen", "-Ddlsym=sat_dlsym",
              "-Ddlclose=sat_dlclose", "-Ddlerror=sat_dlerror", support / "ffi.c", support / "dl.c",
              *(src / "Modules/_ctypes" / (f + ".c")
                for f in ("_ctypes", "callbacks", "callproc", "cfield", "stgdict")))
    extension("_multiprocessing", "-DPOSIX_SEMAPHORES_NOT_ENABLED",
              src / "Modules/_multiprocessing/multiprocessing.c")
    extension("fcntl", "-DHAVE_FLOCK", "-include", support / "locks.h", src / "Modules/fcntlmodule.c")


def extension_builder(sdk, src, prefix, out):
    def extension(name, *args):
        subprocess.run([
            sdk / "bin/wasm32-wasip2-clang", "-O2", "-fPIC", "-shared",
            "-Wl,--unresolved-symbols=import-dynamic", f"-I{src}/Include", f"-I{src}/Include/internal",
            f"-I{prefix}/include/python3.14",
            f"-Wl,--no-entry,--no-export-dynamic,--export=PyInit_{name}",
            *args, "-o", out / (name + SUFFIX),
        ], check=True)

    return extension


def build(work, sdk, jobs, sources):
    src = prepare_cpython(work, sources, sdk)
    out = work / "native"
    out.mkdir()
    shutil.copyfile(src / "Lib/ssl.py", out / "ssl.py")

    extension = extension_builder(sdk, src, work / "prefix", out)
    build_compat(work, src, extension)
    build_ssl(work, sources, sdk, jobs, src, extension)
    extension("mmap", "-DPy_BUILD_CORE_MODULE", "-D_WASI_EMULATED_MMAN",
              src / "Modules/mmapmodule.c", "-lwasi-emulated-mman")

    bz = unpack(work, sources, "https://sourceware.org/pub/bzip2/bzip2-1.0.8.tar.gz",
                "ab5a03176ee106d3f0fa90e381da478ddae405918153cca248e682cd0c4a2269")
    files = ("blocksort", "huffman", "crctable", "randtable", "compress", "decompress", "bzlib")
    extension("_bz2", "-DPy_BUILD_CORE_MODULE", f"-I{bz}", src / "Modules/_bz2module.c",
              *(bz / f"{f}.c" for f in files))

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
    extension("_lzma", "-DPy_BUILD_CORE_MODULE", f"-I{xz}/src/liblzma/api", src / "Modules/_lzmamodule.c",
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

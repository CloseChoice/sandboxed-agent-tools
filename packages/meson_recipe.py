"""Build the pinned Meson sdists for the SAT CPython 3.14 WASI target."""
from email.parser import BytesParser
import hashlib
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tarfile
import urllib.request
import zipfile

from wheel.wheelfile import WheelFile

ROOT = Path(__file__).resolve().parent
CPYTHON = "0e13686da8bb881b059d35e23c32bcd2e6440099"
CPYTHON_SHA256 = "8d42591ce8bed8a873ff7165fea6dfa46309ca32bd5cd8d5fc1b639d59c49a2f"
TAG = "cp314-cp314-wasm32_wasi"


def cxx_exception_flags(sdk, module=None):
    # SDK 34's native EH archives are not PIC. LLD can generate PIC from
    # the SDK's matching LLVM bitcode archives when linking a shared module.
    runtimes = sdk / "share/wasi-sysroot/lib/wasm32-wasip2/eh/llvm-lto"
    runtime, = runtimes.iterdir()
    builtins = subprocess.check_output(
        [sdk / "bin/clang", "--target=wasm32-wasip2", "--print-libgcc-file-name"],
        text=True,
    ).strip()
    compile_flags = ["-fwasm-exceptions", "-flto", "-mllvm", "-wasm-use-legacy-eh=false"]
    link_flags = [
        "-nostdlib", "-fuse-ld=lld",
        "-Wl,--no-entry,--no-export-dynamic",
        # LLD's LTO backend needs explicit EH settings to retain Clang's handlers.
        "-Wl,-mllvm,-wasm-enable-eh,-mllvm,-exception-model=wasm",
        "-Wl,-mllvm,-wasm-use-legacy-eh=false",
        *(str(runtime / library) for library in ("libc++.a", "libc++abi.a", "libunwind.a")),
        # LTO can introduce this compiler helper after archive resolution.
        "-Wl,--undefined=__multi3", builtins,
    ]
    if module is not None:
        link_flags.append(f"-Wl,--export=PyInit_{module}")
    return compile_flags, link_flags


def cross_file(work, sdk, env, archive=None, *, cxx_options=None):
    if archive is None:
        archive = work / "cpython.tar.gz"
        urllib.request.urlretrieve(f"https://codeload.github.com/dicej/cpython/tar.gz/{CPYTHON}", archive)
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != CPYTHON_SHA256:
            raise ValueError("unexpected CPython source digest")
    with tarfile.open(archive) as source:
        source.extractall(work, filter="data")
    cpython = work / f"cpython-{CPYTHON}"
    target = work / "config"
    target.mkdir()
    prefix = work / "prefix"
    config_site = cpython / "Tools/wasm/wasi/config.site-wasm32-wasi"
    cfg_env = dict(env, CONFIG_SITE=str(config_site), CFLAGS="--target=wasm32-wasip2 -fPIC", LDFLAGS="--target=wasm32-wasip2", CCACHE_DISABLE="1")
    guess = subprocess.check_output([cpython / "config.guess"], text=True).strip()
    subprocess.run([cpython / "Tools/wasm/wasi-env", cpython / "configure", "--host=wasm32-unknown-wasip2",
                    f"--build={guess}", f"--with-build-python={sys.executable}", f"--prefix={prefix}",
                    "--disable-test-modules", "--enable-ipv6"], cwd=target, env=cfg_env, check=True)
    subprocess.run(["make", "pybuilddir.txt", "inclinstall"], cwd=target, env=cfg_env, check=True)
    config_dir = target / (target / "pybuilddir.txt").read_text().strip()
    sysconfig, = config_dir.glob("_sysconfigdata_*.py")
    python = work / "target-python"
    python.write_text("#!/bin/sh\n"
                      f"export _PYTHON_SYSCONFIGDATA_NAME={sysconfig.stem}\n"
                      f"export PYTHONPATH={shlex.quote(str(config_dir))}\"${{PYTHONPATH:+:$PYTHONPATH}}\"\n"
                      f"exec {shlex.quote(sys.executable)} \"$@\"\n")
    python.chmod(0o755)
    cc = ROOT / "cross/wasi-cc.sh"
    if cxx_options is None:
        runtime = work / "cxx-throw.o"
        subprocess.run([cc, "clang", "-fPIC", "-O2", "-c", ROOT / "cross/cxx-throw.c", "-o", runtime],
                       check=True, env=env)
        cpp_flags, cpp_link_flags = [], [str(runtime)]
    else:
        cpp_flags, cpp_link_flags = cxx_options
    cross = work / "wasi.cross"
    cross.write_text(f"""[binaries]
c = ['{cc}', 'clang']
cpp = ['{cc}', 'clang++']
c_ld = 'lld'
cpp_ld = 'lld'
ar = '{sdk}/bin/llvm-ar'
ranlib = '{sdk}/bin/llvm-ranlib'
strip = '{sdk}/bin/llvm-strip'
python = '{python}'
cython = '{Path(sys.executable).parent}/cython'
[built-in options]
c_args = ['-fPIC']
cpp_args = {['-fPIC', *cpp_flags]!r}
cpp_link_args = {cpp_link_flags!r}
[host_machine]
system = 'wasi'
cpu_family = 'wasm32'
cpu = 'wasm32'
endian = 'little'
[properties]
needs_exe_wrapper = true
skip_sanity_check = true
longdouble_format = 'IEEE_QUAD_LE'
""")
    return cross


def numpy_headers(catalog, version, work):
    artifact = catalog / "numpy" / version / "package.wasm"
    if not artifact.is_file():
        raise ValueError(f"build the NumPy {version} recipe first: {artifact}")
    with zipfile.ZipFile(artifact) as wheel:
        for path in wheel.namelist():
            if path.startswith("numpy/_core/include/") and path.endswith(".h"):
                wheel.extract(path, work)
    headers = work / "numpy/_core/include"
    if not (headers / "numpy/_numpyconfig.h").is_file():
        raise ValueError("NumPy package lacks generated target headers")
    return headers


def installed_wheel(source, tree, work, extra_paths=(), *, pure=False, root=None):
    metadata = (source / "PKG-INFO").read_bytes()
    info = BytesParser().parsebytes(metadata)
    name = re.sub(r"[-_.]+", "_", info["Name"].lower())
    stem = f"{name}-{info['Version']}"
    dist = f"{stem}.dist-info"
    tag = "py3-none-any" if pure else TAG
    root = root if root is not None else tree.parent
    outfile = work / f"{stem}-{tag}.whl"
    extensions = list(tree.rglob("*.so"))
    if pure and extensions:
        raise ValueError("pure Python build contains native extensions")
    if not pure and not extensions:
        raise ValueError("native build produced no extension modules")
    for so in extensions:
        with so.open("rb") as data:
            if data.read(8) != b"\0asm\x01\0\0\0" or not so.name.endswith(".cpython-314-wasm32-wasi.so"):
                raise ValueError(f"unexpected native extension: {so}")
    with WheelFile(outfile, "w") as wheel:
        for file in sorted([*tree.rglob("*"), *extra_paths]):
            if file.is_file() and "__pycache__" not in file.parts:
                wheel.write(file, file.relative_to(root).as_posix())
        wheel.writestr(dist + "/METADATA", metadata)
        wheel.writestr(dist + "/WHEEL", f"Wheel-Version: 1.0\nGenerator: sat\n"
                       f"Root-Is-Purelib: {str(pure).lower()}\nTag: {tag}\n")
        for path in info.get_all("License-File", []):
            wheel.write(source / path, f"{dist}/licenses/{path}")
    return outfile


def build_wheel(recipe_path, recipe, archive, work):
    if sys.version_info[:2] != (3, 14):
        raise ValueError("use a Python 3.14 build environment for WASI native recipes")
    sdk = Path(os.environ["WASI_SDK_PATH"]).resolve()
    if (sdk / "VERSION").read_text().splitlines()[0] != "34.0":
        raise ValueError("this recipe requires WASI SDK 34.0")
    env = dict(os.environ, WASI_SDK_PATH=str(sdk), MESON_RSP_THRESHOLD="1000000",
               PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"])
    with tarfile.open(archive) as sdist:
        sdist.extractall(work, filter="data")
    source = work / f"{recipe['name']}-{recipe['version']}"
    subprocess.run(["git", "apply", recipe_path.parent / recipe["patch"]], cwd=source, check=True)
    cross = cross_file(work, sdk, env)
    if "numpy-headers" in recipe:
        include = numpy_headers(recipe_path.parents[2], recipe["numpy-headers"], work / "headers")
        with cross.open("a") as out:
            print(f"numpy_include = '{include}'", file=out)
    meson = [sys.executable, source / recipe["meson"]] if "meson" in recipe else ["meson"]
    build, stage = work / "build", work / "stage"
    subprocess.run([*meson, "setup", build, "--cross-file", cross, "--prefix=/", "--buildtype=release",
                    "--wrap-mode=nodownload", "-Dpython.platlibdir=/site", "-Dpython.purelibdir=/site",
                    *recipe.get("options", [])], cwd=source, env=env, check=True)
    subprocess.run([*meson, "compile", "-C", build, "-j", "4"], cwd=source, env=env, check=True)
    subprocess.run([*meson, "install", "-C", build, "--no-rebuild", "--destdir", stage],
                   cwd=source, env=env, check=True)
    return installed_wheel(source, stage / "site" / recipe["name"], work)

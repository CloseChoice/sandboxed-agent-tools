"""Build the pinned Matplotlib release for SAT's CPython 3.14 WASI ABI."""
import argparse
from configparser import ConfigParser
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

import pybind11

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from build import write_package
from meson_recipe import cross_file, installed_wheel


def acquire(url, checksum, archive, downloads, cached_name=None):
    if downloads is None:
        urllib.request.urlretrieve(url, archive)
    else:
        shutil.copyfile(downloads / (cached_name or archive.name), archive)
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != checksum:
            raise ValueError(f"{archive.name} digest mismatch")


def cache_wrap_sources(tree, downloads):
    subprojects = tree / "subprojects"
    cache = subprojects / "packagecache"
    cache.mkdir()
    for wrap in sorted(subprojects.glob("*.wrap")):
        parser = ConfigParser(interpolation=None)
        parser.read(wrap)
        source = parser["wrap-file"]
        filename = source["source_filename"]
        cached = {"qhull-8.0.2.tgz": "qhull-8.0.2.tar.gz",
                  "sheenbidi-3.0.0.tar.gz": "SheenBidi-3.0.0.tar.gz"}.get(filename)
        acquire(source["source_url"], source["source_hash"], cache / filename, downloads, cached)


def build(work, downloads, headers, cpython_source):
    if sys.version_info[:2] != (3, 14):
        raise ValueError("use CPython 3.14 to build Matplotlib")
    sdk = Path(os.environ["WASI_SDK_PATH"]).resolve()
    if (sdk / "VERSION").read_text().splitlines()[0] != "34.0":
        raise ValueError("this recipe requires WASI SDK 34.0")
    spec = tomllib.loads((HERE / "recipe.toml").read_text())
    stem = f"matplotlib-{spec['version']}"
    archive = work / (stem + ".tar.gz")
    acquire(spec["source"], spec["sha256"], archive, downloads)
    with tarfile.open(archive) as source:
        source.extractall(work, filter="data")
    tree = work / stem
    for patch in sorted((HERE / "patches").glob("*.patch")):
        subprocess.run(["git", "apply", patch], cwd=tree, check=True)
    cache_wrap_sources(tree, downloads)
    env = dict(os.environ, WASI_SDK_PATH=str(sdk),
               SETUPTOOLS_SCM_PRETEND_VERSION_FOR_MATPLOTLIB=spec["version"],
               PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"],
               PKG_CONFIG_PATH=str(Path(pybind11.__file__).parent / "share/pkgconfig"))
    cross = cross_file(work, sdk, env, archive=cpython_source)
    include = headers or work / "prefix/include/python3.14"
    settings = cross.read_text().replace("[binaries]\n", "[binaries]\npkg-config = 'pkg-config'\n")
    for driver in ("clang", "clang++"):
        settings = settings.replace(f"'{driver}']", f"'{driver}', '-I{include}']")
    settings = settings.replace("c_args = ['-fPIC']",
                                "c_args = ['-fPIC', '-fwasm-exceptions', '-mllvm', "
                                "'-wasm-enable-sjlj', '-mllvm', '-wasm-use-legacy-eh=false', "
                                "'-D_WASI_EMULATED_PROCESS_CLOCKS']")
    # HarfBuzz includes FreeType's setjmp header. Enable the target feature and
    # SJLJ without also generating C++ unwind calls for the Python extensions.
    settings = settings.replace("cpp_args = ['-fPIC']",
                                "cpp_args = ['-fPIC', '-Xclang', '-target-feature', "
                                "'-Xclang', '+exception-handling', '-mllvm', "
                                "'-wasm-enable-sjlj', '-mllvm', '-wasm-use-legacy-eh=false', "
                                "'-D_WASI_EMULATED_MMAN']")
    libs = sdk / "share/wasi-sysroot/lib/wasm32-wasip2"
    settings = settings.replace("cpp_link_args = [", "cpp_link_args = ["
        f"'{libs}/libsetjmp.a', '{libs}/libwasi-emulated-process-clocks.a', ")
    cross.write_text(settings)
    build_dir, stage = work / "build", work / "stage"
    meson = [sys.executable, "-m", "mesonbuild.mesonmain"]
    subprocess.run([*meson, "setup", build_dir, "--cross-file", cross,
                    "--prefix=/", "--buildtype=release", "--wrap-mode=nodownload",
                    "-Db_lto=false", "-Dmacosx=false", "-DrcParams-backend=Agg",
                    "-Dpython.bytecompile=-1", "-Dpython.platlibdir=/site", "-Dpython.purelibdir=/site"],
                   cwd=tree, env=env, check=True)
    subprocess.run([*meson, "compile", "-C", build_dir, "-j", "2"], env=env, check=True)
    subprocess.run([*meson, "install", "-C", build_dir, "--no-rebuild", "--destdir", stage],
                   env=env, check=True)
    site = stage / "site"
    startup = site / "sat-matplotlib.pth"
    startup.write_text((HERE / startup.name).read_text())
    extra = [startup, site / "pylab.py", *(site / "mpl_toolkits").rglob("*")]
    output = installed_wheel(tree, site / "matplotlib", work, extra_paths=extra)
    write_package(HERE / "package.wasm", output.read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--downloads", type=Path, help="Reuse a directory with the pinned archives")
    parser.add_argument("--headers", type=Path, help="Reuse CPython 3.14 WASI headers from cross_file")
    parser.add_argument("--cpython-source", type=Path, help="Reuse the checksum-pinned CPython archive")
    parser.add_argument("--scratch", type=Path, help="Parent directory for the temporary build")
    parser.add_argument("--keep-build", action="store_true", help="Keep the build directory")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=args.scratch, delete=not args.keep_build) as temp:
        if args.keep_build:
            print(f"Build directory: {temp}", flush=True)
        build(Path(temp), args.downloads, args.headers, args.cpython_source)

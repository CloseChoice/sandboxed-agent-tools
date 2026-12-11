"""Build Pillow's core, PNG, and JPEG extensions for SAT CPython 3.14."""
import argparse
import ast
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

HERE = Path(__file__).resolve().parent
PACKAGES = HERE.parents[1]
sys.path.insert(0, str(PACKAGES))
from build import write_package
from meson_recipe import cross_file, installed_wheel


def extract(name, pin, work, downloads):
    stem = f"{name}-{pin['version']}"
    filename = stem + ".tar.gz"
    archive = (downloads or work) / filename
    if downloads is None:
        urllib.request.urlretrieve(pin["source"], archive)
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != pin["sha256"]:
            raise ValueError(f"{filename} digest mismatch")
    with tarfile.open(archive) as source:
        source.extractall(work, filter="data")
    return work / stem


def static_lib(source, sdk, work, env, flags, options):
    directory = work / (source.name + "-build")
    subprocess.run([
        "cmake", "-S", source, "-B", directory, "-G", "Ninja",
        f"-DCMAKE_TOOLCHAIN_FILE={sdk}/share/cmake/wasi-sdk-p2.cmake",
        f"-DWASI_SDK_PREFIX={sdk}", "-DCMAKE_BUILD_TYPE=Release",
        "-DCMAKE_POSITION_INDEPENDENT_CODE=ON", f"-DCMAKE_C_FLAGS={' '.join(flags)}",
        *options,
    ], env=env, check=True)
    subprocess.run(["cmake", "--build", directory, "--parallel", "3"], env=env, check=True)
    return directory


def imaging_sources(source):
    parsed = ast.parse((source / "setup.py").read_text())
    assignments = {}
    for node in parsed.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            name = getattr(node.targets[0], "id", None)
            if name in {"_IMAGING", "_LIB_IMAGING"}:
                assignments[name] = ast.literal_eval(node.value)
    return (
        [source / "src/_imaging.c"]
        + [source / f"src/{name}.c" for name in assignments["_IMAGING"]]
        + [source / f"src/libImaging/{name}.c" for name in assignments["_LIB_IMAGING"]]
        + [source / "src/libImaging/Mode.c"]
    )


def build(work, downloads, headers):
    if sys.version_info[:2] != (3, 14):
        raise ValueError("use CPython 3.14 to build Pillow")
    sdk = Path(os.environ["WASI_SDK_PATH"]).resolve()
    if (sdk / "VERSION").read_text().splitlines()[0] != "34.0":
        raise ValueError("this recipe requires WASI SDK 34.0")
    env = dict(os.environ, WASI_SDK_PATH=str(sdk))
    spec = tomllib.loads((HERE / "recipe.toml").read_text())
    source = extract("pillow", spec, work, downloads)
    zlib = extract("zlib", spec["zlib"], work, downloads)
    jpeg = extract("libjpeg-turbo", spec["libjpeg-turbo"], work, downloads)
    subprocess.run(["git", "apply", HERE / "patches/wasi-callbacks.patch"],
                   cwd=source, check=True)
    if headers is None:
        cross_file(work, sdk, env)
        headers = work / "prefix/include/python3.14"
    eh = ["-fwasm-exceptions", "-mllvm", "-wasm-enable-sjlj", "-mllvm",
          "-wasm-use-legacy-eh=false"]
    zbuild = static_lib(zlib, sdk, work, env, [], [
        "-DZLIB_BUILD_TESTING=OFF", "-DZLIB_BUILD_SHARED=OFF",
        "-DZLIB_BUILD_MINIZIP=OFF",
    ])
    jbuild = static_lib(jpeg, sdk, work, env, eh, [
        "-DENABLE_SHARED=OFF", "-DWITH_SIMD=OFF", "-DWITH_TURBOJPEG=OFF",
        "-DWITH_TESTS=OFF", "-DWITH_TOOLS=OFF",
    ])
    zarchive, = zbuild.glob("libz*.a")
    jarchive, = jbuild.glob("libjpeg.a")
    target = work / "site/PIL"
    shutil.copytree(source / "src/PIL", target)
    cc = [PACKAGES / "cross/wasi-cc.sh", "clang", "-O2", "-fPIC", "-DNDEBUG", *eh,
          "-I", headers, "-I", source / "src/libImaging", "-I", zlib, "-I", zbuild,
          "-I", jpeg / "src", "-I", jbuild, "-DHAVE_LIBZ", "-DHAVE_LIBJPEG",
          f'-DPILLOW_VERSION="{spec["version"]}"']
    setjmp = sdk / "share/wasi-sysroot/lib/wasm32-wasip2/libsetjmp.a"
    for module, sources, libraries in (
        ("_imaging", imaging_sources(source), [zarchive, jarchive]),
        ("_imagingmath", [source / "src/_imagingmath.c", source / "src/libImaging/Mode.c"], []),
        ("_imagingmorph", [source / "src/_imagingmorph.c", source / "src/libImaging/Mode.c"], []),
    ):
        extension = target / f"{module}.cpython-314-wasm32-wasi.so"
        subprocess.run([*cc, "-shared", *sources, *libraries, setjmp,
                        "-Wl,--no-export-dynamic", f"-Wl,--export=PyInit_{module}", "-o", extension],
                       env=env, check=True)
    startup = target.parent / "sat_pillow.pth"
    startup.write_text("import PIL.Image, PIL.PngImagePlugin, PIL.JpegImagePlugin, "
                       "PIL._imagingmath, PIL._imagingmorph, colorsys, filecmp, pickle, sysconfig; "
                       "sysconfig.get_config_var('Py_GIL_DISABLED')\n")
    wheel = installed_wheel(source, target, work, extra_paths=[startup])
    write_package(HERE / "package.wasm", wheel.read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--downloads", type=Path, help="Reuse a directory with the pinned archives")
    parser.add_argument("--headers", type=Path, help="Reuse CPython 3.14 WASI headers from cross_file")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        build(Path(temp), args.downloads, args.headers)

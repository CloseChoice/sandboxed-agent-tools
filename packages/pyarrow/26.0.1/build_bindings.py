"""Build the Python bindings against the C++ Arrow WASI installation."""
import argparse
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

from build_package import HERE, build as package_bindings
from meson_recipe import cross_file, numpy_headers


def build(arrow, work):
    sdk = Path(os.environ["WASI_SDK_PATH"]).resolve()
    if sys.version_info[:2] != (3, 14) or (sdk / "VERSION").read_text().splitlines()[0] != "34.0":
        raise ValueError("use CPython 3.14 and WASI SDK 34.0")
    env = dict(os.environ, WASI_SDK_PATH=str(sdk), CCACHE_DISABLE="1",
               PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"])
    cross_file(work, sdk, env)
    numpy = numpy_headers(HERE.parents[1], "2.5.5", work)
    emulation = ("signal", "mman", "process-clocks")
    flags = shlex.join([f"-I{arrow / 'include'}",
                        *(f"-D_WASI_EMULATED_{name.upper().replace('-', '_')}" for name in emulation)])
    sysroot_lib = sdk / "share/wasi-sysroot/lib/wasm32-wasip2"
    linker = shlex.join(["-Wl,--unresolved-symbols=import-dynamic", str(work / "cxx-throw.o"),
                          *(str(sysroot_lib / f"libwasi-emulated-{name}.a") for name in emulation)])
    madvise = work / "wasi-madvise.o"
    subprocess.run([sdk / "bin/clang", "--target=wasm32-wasip2", "-fPIC", "-O2",
                    "-c", HERE / "wasi-madvise.c", "-o", madvise], check=True)
    arrow_exports = (HERE / "arrow-exports.txt").read_text().splitlines()
    shared = linker + " " + shlex.join([str(madvise), *(f"-Wl,--export={name}" for name in arrow_exports)])
    source = HERE / "src/pyarrow/python"
    build_dir = work / "bindings"
    subprocess.run([
        "cmake", "-S", source, "-B", build_dir, "-G", "Ninja",
        f"-DCMAKE_TOOLCHAIN_FILE={sdk / 'share/cmake/wasi-sdk-p2.cmake'}",
        f"-DWASI_SDK_PREFIX={sdk}", "-DCMAKE_BUILD_TYPE=Release",
        "-DCMAKE_POLICY_DEFAULT_CMP0190=OLD", "-DCCACHE_FOUND=CCACHE_FOUND-NOTFOUND",
        "-DARROW_CPU_FLAG=wasm32", "-DARROW_SIMD_LEVEL=NONE", "-DARROW_RUNTIME_SIMD_LEVEL=NONE",
        f"-DPython3_EXECUTABLE={sys.executable}",
        f"-DPython3_INCLUDE_DIR={work / 'prefix/include/python3.14'}",
        f"-DPython3_NumPy_INCLUDE_DIR={numpy}", f"-DPYARROW_CPP_HOME={arrow}",
        f"-DCMAKE_CXX_FLAGS={flags}", f"-DCMAKE_SHARED_LINKER_FLAGS={shared}",
        f"-DCMAKE_MODULE_LINKER_FLAGS={linker}",
    ], env=env, check=True)
    subprocess.run(["cmake", "--build", build_dir, "--parallel", env.get("BUILD_JOBS", "3")],
                   env=env, check=True)
    package_bindings(build_dir / "release", work, None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arrow", type=Path, help="Arrow C++ WASI install prefix")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        build(args.arrow.resolve(), Path(temp))

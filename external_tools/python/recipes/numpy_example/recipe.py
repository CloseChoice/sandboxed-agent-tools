"""Cross-compile the pinned NumPy checkout for SAT and package the test wheels."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / "packages"))
from build import write_package
from meson_recipe import cross_file, installed_wheel

VERSION = "2.5.5"
REVISION = "afcbc6d21a88a7b59c5bfe115198e24ed51b3dae"
TEST_PACKAGES = {
    "pytest": "8.4.2", "hypothesis": "6.140.0", "attrs": "25.3.0",
    "iniconfig": "2.1.0", "packaging": "25.0", "pluggy": "1.6.0",
    "pygments": "2.19.2", "sortedcontainers": "2.4.0",
}
CATALOG = HERE / "catalog"


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def build_numpy(work, jobs):
    checkout = HERE / "src/numpy"
    revision = subprocess.check_output(["git", "-C", checkout, "rev-parse", "HEAD"], text=True).strip()
    if revision != REVISION or subprocess.check_output(
        ["git", "-C", checkout, "status", "--porcelain"], text=True
    ).strip():
        raise ValueError(f"Expected clean NumPy v{VERSION} at {REVISION}")
    sdk = Path(os.environ["WASI_SDK_PATH"]).resolve()
    if (sdk / "VERSION").read_text().splitlines()[0] != "34.0":
        raise ValueError("This NumPy build requires WASI SDK 34.0")
    env = dict(os.environ, WASI_SDK_PATH=str(sdk), MESON_RSP_THRESHOLD="1000000",
               PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"])
    source = shutil.copytree(checkout, work / "numpy", symlinks=True)
    run("git", "apply", HERE / "patches/numpy-wasi.patch", cwd=source)
    cross = cross_file(work, sdk, env)
    meson = [sys.executable, source / "vendored-meson/meson/meson.py"]
    build, stage = work / "build", work / "stage"
    run(*meson, "setup", build, "--cross-file", cross, "--prefix=/", "--buildtype=release",
        "--wrap-mode=nodownload", "-Dpython.platlibdir=/site", "-Dpython.purelibdir=/site",
        "-Dblas=none", "-Dlapack=none", "-Ddisable-threading=true", "-Ddisable-optimization=true",
        "-Ddisable-svml=true", cwd=source, env=env)
    run(*meson, "compile", "-C", build, "-j", str(jobs), cwd=source, env=env)
    run(*meson, "install", "-C", build, "--no-rebuild", "--destdir", stage, cwd=source, env=env)
    # A Git checkout lacks the generated PKG-INFO shipped in an sdist.
    (source / "PKG-INFO").write_text(
        f"Metadata-Version: 2.4\nName: numpy\nVersion: {VERSION}\n"
        "Requires-Python: >=3.12\nLicense-File: LICENSE.txt\n"
    )
    wheel = installed_wheel(source, stage / "site/numpy", work)
    output = package("numpy", VERSION, wheel)
    shutil.copyfile(output, HERE / "package.wasm")
    shutil.copyfile(output, HERE / f"numpy_{VERSION}.wasm")
    for destination in [HERE / "package.wasm.sha256", HERE / f"numpy_{VERSION}.wasm.sha256"]:
        shutil.copyfile(output.with_suffix(".wasm.sha256"), destination)
    shutil.copyfile(output.with_name(f"numpy_{VERSION}_dependencies.toml"),
                    HERE / f"numpy_{VERSION}_dependencies.toml")


def package(name, version, wheel):
    output = CATALOG / name / version / "package.wasm"
    output.parent.mkdir(parents=True, exist_ok=True)
    write_package(output, wheel.read_bytes())
    return output


def build_test_packages(work):
    run(sys.executable, "-m", "pip", "--isolated", "download",
        "--only-binary=:all:", "--no-deps", "--dest", work,
        *(f"{name}=={version}" for name, version in TEST_PACKAGES.items()))
    for name, version in TEST_PACKAGES.items():
        wheel, = work.glob(f"{name.replace('-', '_')}-{version}-*.whl")
        package(name, version, wheel)
    (CATALOG / "generic.txt").write_text("")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--test-wheels-only", action="store_true")
    parser.add_argument("--numpy-only", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        if not args.test_wheels_only:
            build_numpy(work, args.jobs)
        if not args.numpy_only:
            build_test_packages(work)

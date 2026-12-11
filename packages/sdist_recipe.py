"""Build a source release with a Python package tree and an optional C extension."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

from meson_recipe import cross_file, installed_wheel


def build_wheel(recipe_path, recipe, archive, work):
    with tarfile.open(archive) as source:
        source.extractall(work, filter="data")
    tree, = (entry for entry in work.iterdir() if entry.is_dir())
    locked = recipe_path.with_name("Cargo.lock")
    if locked.is_file():
        shutil.copyfile(locked, tree / "Cargo.lock")
    for patch in sorted(recipe_path.parent.glob("patches/*.patch")):
        subprocess.run(["git", "apply", patch], cwd=tree, check=True)
    site = work / "site"
    site.mkdir()
    stage = site
    if "package-path" in recipe:
        package = tree / recipe["package-path"]
        stage = site / package.name
        shutil.copytree(package, stage)
    for path in recipe.get("extra-paths", []):
        source = tree / path
        if source.is_dir():
            shutil.copytree(source, site / source.name)
        else:
            shutil.copyfile(source, site / source.name)
    if "startup-imports" in recipe:
        pth = site / f"sat-{recipe['name']}.pth"
        pth.write_text("import " + ", ".join(recipe["startup-imports"]) + "\n")
    if "extension-module" not in recipe:
        return installed_wheel(tree, site, work, pure=True, root=site)

    if sys.version_info[:2] != (3, 14):
        raise ValueError("use CPython 3.14 to build WASI extensions")
    sdk = Path(os.environ["WASI_SDK_PATH"]).resolve()
    if (sdk / "VERSION").read_text().splitlines()[0] != "34.0":
        raise ValueError("these recipes require WASI SDK 34.0")
    module = recipe["extension-module"]
    extension = stage / f"{module}.cpython-314-wasm32-wasi.so"
    if "cargo-manifest" in recipe:
        build_rust(recipe, tree, work, sdk, extension)
    else:
        build_c(recipe, tree, work, sdk, module, extension)
    return installed_wheel(tree, site, work, root=site)


def build_c(recipe, tree, work, sdk, module, extension):
    env = dict(os.environ, WASI_SDK_PATH=str(sdk))
    if "WASI_PYTHON_HEADERS" in env:
        headers = Path(env["WASI_PYTHON_HEADERS"]).resolve()
    else:
        abi = work / "python-abi"
        abi.mkdir()
        cross_file(abi, sdk, env)
        headers = abi / "prefix/include/python3.14"
    driver = Path(__file__).with_name("cross") / "wasi-cc.sh"
    subprocess.run(
        [driver, "clang", "-O2", "-fPIC", "-shared", f"-I{headers}",
         f"-Wl,--no-entry,--no-export-dynamic,--export=PyInit_{module}",
         *(tree / path for path in recipe["c-sources"]),
         "-o", extension],
        check=True,
        env=env,
    )


def build_rust(recipe, tree, work, sdk, extension):
    # Rust's distributed standard library is non-PIC. Build it from rust-src
    # with the same relocation model as the extension.
    target = Path(os.environ.get("CARGO_TARGET_DIR", work / "target")).resolve()
    target_libs = sdk / "share/wasi-sysroot/lib/wasm32-wasip2"
    flags = [
        "-Zunstable-options", "-C", "relocation-model=pic",
        "-C", "link-self-contained=no", "-C", "linker-flavor=wasm-lld",
        "-C", "link-arg=--experimental-pic", "-C", "link-arg=-shared",
        "-C", "link-arg=--no-export-dynamic",
        "-C", "link-arg=--unresolved-symbols=import-dynamic",
        "-C", f"link-arg=-L{target_libs}",
    ]
    env = dict(
        os.environ,
        CARGO_TARGET_DIR=str(target),
        CARGO_PROFILE_RELEASE_LTO="fat",
        CARGO_PROFILE_RELEASE_CODEGEN_UNITS="1",
        CARGO_TARGET_WASM32_WASIP2_LINKER=str(sdk / "bin/wasm-ld"),
        CARGO_ENCODED_RUSTFLAGS="\x1f".join(flags),
        CC_wasm32_wasip2=str(sdk / "bin/wasm32-wasip2-clang"),
        CXX_wasm32_wasip2=str(sdk / "bin/wasm32-wasip2-clang++"),
        AR_wasm32_wasip2=str(sdk / "bin/llvm-ar"),
        CFLAGS_wasm32_wasip2="-fPIC",
        CXXFLAGS_wasm32_wasip2="-fPIC",
        PYO3_CROSS="1",
        PYO3_CROSS_PYTHON_VERSION="3.14",
        PYO3_BUILD_EXTENSION_MODULE="1",
        RUSTC_BOOTSTRAP="1",
    )
    if recipe.get("pyo3-wasip2-feature"):
        env["RUSTC_WRAPPER"] = str(Path(__file__).with_name("cross") / "rustc-wasip2.sh")
    command = [
        "cargo", f"+{recipe['rust-version']}", "build", "--locked", "--release",
        "--target", "wasm32-wasip2", "-Z", "build-std=std,panic_abort", "-j", "2",
        "--manifest-path", str(tree / recipe["cargo-manifest"]),
    ]
    if recipe.get("cargo-features"):
        command.extend(["--features", ",".join(recipe["cargo-features"])])
    subprocess.run(command, cwd=tree, env=env, check=True)
    output = target / "wasm32-wasip2/release" / recipe["cargo-wasm"]
    shutil.copyfile(output, extension)

"""Build LiteLLM's WASI package from the pinned upstream checkout."""

from email.message import EmailMessage
from email.policy import default
import json
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from build import write_package
from meson_recipe import installed_wheel
from sdist_recipe import build_rust


def build(source, work, sdk):
    tree = work / "source"
    with subprocess.Popen(["git", "archive", "HEAD"], cwd=source, stdout=subprocess.PIPE) as archive:
        with tarfile.open(fileobj=archive.stdout, mode="r|") as files:
            files.extractall(tree, filter="data")
        if archive.wait():
            raise RuntimeError("could not archive the pinned LiteLLM checkout")
    for patch in sorted(HERE.glob("patches/*.patch")):
        subprocess.run(["git", "apply", patch], cwd=tree, check=True)

    # Override the source of the locked crate without changing its dependencies.
    cargo = tree / ".cargo"
    cargo.mkdir()
    certs = HERE / "vendor/rustls-native-certs"
    (cargo / "config.toml").write_text(f"paths = [{json.dumps(str(certs))}]\n")

    settings = tomllib.loads((tree / "pyproject.toml").read_text())
    project = settings["project"]
    maturin = settings["tool"]["maturin"]
    stage = work / "site" / "litellm"
    stage.mkdir(parents=True)
    module = Path(*maturin["module-name"].split("."))
    extension = work / "site" / module.with_suffix(".cpython-314-wasm32-wasi.so")
    native = work / extension.name
    build_rust(
        {
            "rust-version": "1.98.1",
            "cargo-manifest": maturin["manifest-path"],
            "cargo-features": maturin["features"],
            "cargo-wasm": "_native.wasm",
            "pyo3-wasip2-feature": True,
        },
        tree, work, sdk, native,
    )
    shutil.copytree(tree / "litellm", stage, dirs_exist_ok=True)
    for entry in maturin["exclude"]:
        if isinstance(entry, dict):
            if entry["format"] != "wheel":
                continue
            entry = entry["path"]
        for path in sorted((work / "site").glob(entry), reverse=True):
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
    shutil.move(native, extension)

    metadata = EmailMessage(policy=default.clone(max_line_length=0))
    metadata["Metadata-Version"] = "2.4"
    metadata["Name"] = project["name"]
    metadata["Version"] = project["version"]
    metadata["Summary"] = project["description"]
    metadata["Requires-Python"] = project["requires-python"]
    metadata["License-Expression"] = project["license"]
    for path in project["license-files"]:
        metadata["License-File"] = path
    for requirement in project["dependencies"]:
        metadata["Requires-Dist"] = requirement
    (tree / "PKG-INFO").write_bytes(metadata.as_bytes())
    wheel = installed_wheel(tree, stage, work)
    write_package(HERE / "package.wasm", wheel.read_bytes())


if __name__ == "__main__":
    sdk = Path(os.environ["WASI_SDK_PATH"]).resolve()
    if sys.version_info[:2] != (3, 14) or (sdk / "VERSION").read_text().splitlines()[0] != "34.0":
        raise SystemExit("build with CPython 3.14 and WASI SDK 34.0")
    os.environ["SQLX_OFFLINE"] = "true"
    subprocess.run([HERE / "shallow_clone.sh"], check=True)
    with tempfile.TemporaryDirectory(prefix="sat-litellm-") as directory:
        build(HERE / "src/litellm", Path(directory), sdk)

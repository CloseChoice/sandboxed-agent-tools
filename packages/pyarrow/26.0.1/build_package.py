"""Package the WASI PyArrow bindings and their Arrow shared library."""
import argparse
import hashlib
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile
import tomllib
import urllib.request

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from build import write_package
from meson_recipe import installed_wheel


def build(bindings, work, archive):
    spec = tomllib.loads((HERE / "recipe.toml").read_text())
    stem = f"pyarrow-{spec['version']}"
    if archive is None:
        archive = work / f"{stem}.tar.gz"
        urllib.request.urlretrieve(spec["source"], archive)
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != spec["sha256"]:
            raise ValueError("PyArrow sdist digest mismatch")
    with tarfile.open(archive) as source:
        source.extractall(work, filter="data")
    source = work / stem
    site = work / "site"
    tree = site / "pyarrow"
    shutil.copytree(source / "pyarrow", tree,
                    ignore=shutil.ignore_patterns("*.pyx", "*.pxd", "*.pxi", "src", "__pycache__"))
    library = bindings / "libarrow_python.so"
    if library.read_bytes()[:8] != b"\0asm\x01\0\0\0":
        raise ValueError("expected WASM libarrow_python.so")
    support = site / "sat-native" / library.name
    support.parent.mkdir()
    shutil.copyfile(library, support)
    for name in ("lib", "_compute", "_csv", "_feather", "_fs", "_json", "_pyarrow_cpp_tests"):
        extension, = bindings.glob(f"{name}.cpython-314-*.so")
        shutil.copyfile(extension, tree / f"{name}.cpython-314-wasm32-wasi.so")
    startup = site / "sat-pyarrow.pth"
    startup.write_text("import pyarrow; import pyarrow.compute; import pyarrow.csv; "
                       "import pyarrow.feather; import pyarrow.fs; import pyarrow.json\n")
    output = installed_wheel(source, tree, work, extra_paths=(support, startup))
    write_package(HERE / "package.wasm", output.read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bindings", type=Path, help="CMake release directory")
    parser.add_argument("--archive", type=Path, help="Reuse the checksum-pinned sdist")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        build(args.bindings, Path(temp), args.archive)

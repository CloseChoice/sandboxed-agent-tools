"""Package a pinned WASI installation tree as a wheel inside a Wasm custom section."""
import argparse
import base64
import csv
from email.parser import BytesParser
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import tarfile
import tempfile
import tomllib
import urllib.request
import zipfile


def uleb(value):
    encoded = bytearray()
    while value >= 128:
        encoded.append((value & 127) | 128)
        value >>= 7
    encoded.append(value)
    return bytes(encoded)


def build(recipe_path, source=None):
    recipe = tomllib.loads(recipe_path.read_text())
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        if source is None:
            source = work / "download"
            urllib.request.urlretrieve(recipe["source"], source)
        with source.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != recipe["sha256"]:
                raise ValueError("source archive digest differs from recipe")
        kind = recipe.get("format", "install-tree")
        if kind == "meson-sdist":
            from meson_recipe import build_wheel
            wheel = build_wheel(recipe_path.resolve(), recipe, source, work)
            content = wheel.read_bytes()
        elif kind == "package-sdist":
            from sdist_recipe import build_wheel
            content = build_wheel(recipe_path.resolve(), recipe, source, work).read_bytes()
        elif kind == "wheel":
            content = patch_wheel(recipe_path, recipe, source, work) if "patch" in recipe else source.read_bytes()
        elif kind == "install-tree":
            content = tree_wheel(recipe_path, recipe, source)
        else:
            raise ValueError(f"unknown recipe format: {kind}")
    write_package(recipe_path.with_name("package.wasm"), content)


def patch_wheel(recipe_path, recipe, archive, work):
    import subprocess

    tree = work / "wheel"
    with zipfile.ZipFile(archive) as source:
        record, = (name for name in source.namelist() if name.endswith(".dist-info/RECORD"))
        source.extractall(tree)
    (tree / record).unlink()
    subprocess.run(["git", "apply", recipe_path.resolve().parent / recipe["patch"]],
                   check=True, cwd=tree)
    with io.BytesIO() as data:
        records = io.StringIO(newline="")
        writer = csv.writer(records, lineterminator="\n")
        with zipfile.ZipFile(data, "w") as wheel:
            for path in sorted(p for p in tree.rglob("*") if p.is_file()):
                name = path.relative_to(tree).as_posix()
                value = path.read_bytes()
                digest = base64.urlsafe_b64encode(hashlib.sha256(value).digest()).rstrip(b"=")
                writer.writerow((name, "sha256=" + digest.decode(), len(value)))
                wheel.writestr(zipfile.ZipInfo(name), value, compress_type=zipfile.ZIP_DEFLATED)
            writer.writerow((record, "", ""))
            wheel.writestr(zipfile.ZipInfo(record), records.getvalue().encode())
        return data.getvalue()


def tree_wheel(recipe_path, recipe, source):
    name, version, tag = (recipe[k] for k in ("name", "version", "tag"))
    dist = f"{name}-{version}.dist-info"
    with tarfile.open(source, "r:gz") as archive, io.BytesIO() as data:
        with zipfile.ZipFile(data, "w") as wheel:
            records = io.StringIO(newline="")
            writer = csv.writer(records)
            def write(path, content):
                entry = zipfile.ZipInfo(path)
                entry.compress_type = zipfile.ZIP_DEFLATED
                wheel.writestr(entry, content)
                digest = base64.urlsafe_b64encode(hashlib.sha256(content).digest()).rstrip(b"=")
                writer.writerow([path, "sha256=" + digest.decode(), len(content)])

            for member in sorted(archive.getmembers(), key=lambda m: m.name):
                if member.isdir():
                    continue
                path = PurePosixPath(member.name)
                if not member.isfile() or path.is_absolute() or ".." in path.parts:
                    raise ValueError(f"unexpected archive entry {member.name!r}")
                write(str(path), archive.extractfile(member).read())
            write(dist + "/LICENSE.txt", recipe_path.with_name("LICENSE.txt").read_bytes())
            metadata = f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n"
            for requirement in recipe["requires"]:
                metadata += f"Requires-Dist: {requirement}\n"
            write(dist + "/METADATA", metadata.encode())
            write(dist + "/WHEEL", f"Wheel-Version: 1.0\nGenerator: sat\nRoot-Is-Purelib: false\nTag: {tag}\n".encode())
            writer.writerow([dist + "/RECORD", "", ""])
            wheel.writestr(zipfile.ZipInfo(dist + "/RECORD"), records.getvalue().encode())

        return data.getvalue()


def write_package(output, content):
    label = b"sat.python.wheel.v1"
    payload = uleb(len(label)) + label + content
    artifact = b"\0asm\x01\0\0\0\0" + uleb(len(payload)) + payload
    with zipfile.ZipFile(io.BytesIO(content)) as wheel:
        metadata_file, = (path for path in wheel.namelist() if path.endswith(".dist-info/METADATA"))
        metadata = BytesParser().parsebytes(wheel.read(metadata_file))
    name, version = output.parent.parent.name, output.parent.name
    dependencies = metadata.get_all("Requires-Dist", [])
    manifest = "requires = [\n" + "".join(f"  {json.dumps(dep)},\n" for dep in dependencies) + "]\n"
    write_atomic(output.with_name(f"{name}_{version}_dependencies.toml"), manifest.encode())
    write_atomic(output.with_suffix(".wasm.sha256"), (hashlib.sha256(artifact).hexdigest() + "\n").encode())
    write_atomic(output, artifact)
    print(output)


def write_atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as pending:
        pending.write(data)
    Path(pending.name).replace(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recipe", type=Path)
    parser.add_argument("--source", type=Path, help="already downloaded source archive")
    args = parser.parse_args()
    build(args.recipe, args.source)

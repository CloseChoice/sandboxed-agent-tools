"""Package a pinned WASI installation tree as a wheel inside a Wasm custom section."""
import argparse
import base64
import csv
import hashlib
import io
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
    name, version, tag = (recipe[k] for k in ("name", "version", "tag"))
    with tempfile.TemporaryDirectory() as temp:
        if source is None:
            source = Path(temp) / "source.tar.gz"
            urllib.request.urlretrieve(recipe["source"], source)
        with source.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != recipe["sha256"]:
                raise ValueError("source archive digest differs from recipe")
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

            label = b"sat.python.wheel.v1"
            payload = uleb(len(label)) + label + data.getvalue()
            artifact = b"\0asm\x01\0\0\0\0" + uleb(len(payload)) + payload
    output = recipe_path.with_name("package.wasm")
    with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as pending:
        pending.write(artifact)
    Path(pending.name).replace(output)
    print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recipe", type=Path)
    parser.add_argument("--source", type=Path, help="already downloaded source archive")
    args = parser.parse_args()
    build(args.recipe, args.source)

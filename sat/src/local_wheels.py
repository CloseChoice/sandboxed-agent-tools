"""Trusted staging step for the CPython 3.14 local package folder."""
import os
from collections import defaultdict, deque
from email.parser import BytesParser
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import zipfile

from pip._vendor.packaging.requirements import Requirement
from pip._vendor.packaging.utils import canonicalize_name, parse_wheel_filename
from pip._vendor.packaging.version import Version


TARGET = "cp314-cp314-wasm32_wasi"
MARKERS = {
    "implementation_name": "cpython", "implementation_version": "3.14.0",
    "os_name": "posix", "platform_machine": "wasm32", "platform_release": "",
    "platform_system": "WASI", "platform_version": "", "platform_python_implementation": "CPython",
    "python_full_version": "3.14.0", "python_version": "3.14", "sys_platform": "wasi",
}


def exact_pin(text):
    req = Requirement(text.strip())
    specs = list(req.specifier)
    if (len(specs) != 1 or specs[0].operator != "==" or "*" in specs[0].version
            or req.url or req.marker or req.extras):
        raise ValueError(f"expected an exact package==version pin, got {text!r}")
    return canonicalize_name(req.name), Version(specs[0].version)


def read_uleb(stream):
    value = 0
    for shift in range(0, 35, 7):
        byte = stream.read(1)
        if not byte:
            break
        value |= (byte[0] & 127) << shift
        if byte[0] < 128 and value <= 0xffffffff:
            return value
    raise ValueError("invalid Wasm section length")


def unpack_artifact(artifact, wheel):
    # A data-only core module with exactly one versioned custom section.
    with artifact.open("rb") as stream:
        if stream.read(9) != b"\0asm\x01\0\0\0\0":
            raise ValueError(f"invalid SAT package header: {artifact}")
        size = read_uleb(stream)
        if size != artifact.stat().st_size - stream.tell():
            raise ValueError(f"invalid SAT package length: {artifact}")
        label = b"sat.python.wheel.v1"
        if read_uleb(stream) != len(label) or stream.read(len(label)) != label:
            raise ValueError(f"unknown SAT package format: {artifact}")
        with wheel.open("xb") as target:
            shutil.copyfileobj(stream, target)


def local_wheel(artifact, wheels, name, version):
    stem = f"{name.replace('-', '_')}-{version}"
    wheel = wheels / f"{stem}-{TARGET}.whl"
    unpack_artifact(artifact, wheel)
    with zipfile.ZipFile(wheel) as archive:
        info = BytesParser().parsebytes(archive.read(f"{stem}.dist-info/WHEEL"))
    if info["Root-Is-Purelib"].lower() != "true":
        return wheel, True
    tags = set(info.get_all("Tag", []))
    if tags == {"py3-none-any"}:
        tag = "py3-none-any"
    elif tags == {"py2-none-any", "py3-none-any"}:
        tag = "py2.py3-none-any"
    else:
        raise ValueError(f"unsupported pure Python wheel tags: {tags}")
    return wheel.rename(wheels / f"{stem}-{tag}.whl"), False


def metadata(wheel, name, version, native):
    project, release, _, tags = parse_wheel_filename(wheel.name)
    if (project, release) != (name, version):
        raise ValueError(f"wheel identity mismatch: {wheel.name}")
    dist = f"{name.replace('-', '_')}-{version}.dist-info/"
    with zipfile.ZipFile(wheel) as archive:
        seen = set()
        for path in archive.namelist():
            parts = PurePosixPath(path)
            if (parts.is_absolute() or ".." in parts.parts or "\\" in path or ":" in path
                    or parts in seen):
                raise ValueError(f"invalid or duplicate wheel path: {path!r}")
            seen.add(parts)
            if path.endswith((".so", ".pyd")):
                with archive.open(path) as library:
                    if not native or library.read(8) != b"\0asm\x01\0\0\0":
                        raise ValueError(f"expected a WASI extension: {path!r}")
        message = BytesParser().parsebytes(archive.read(dist + "METADATA"))
        info = BytesParser().parsebytes(archive.read(dist + "WHEEL"))
    if canonicalize_name(message["Name"]) != name or Version(message["Version"]) != version:
        raise ValueError(f"wheel metadata mismatch: {wheel.name}")
    declared = info.get_all("Tag", [])
    if native and declared != [TARGET]:
        raise ValueError(f"incompatible WASI wheel tags: {declared}")
    if not native and (info["Root-Is-Purelib"].lower() != "true" or
                       any(t.platform != "any" or t.abi != "none" for t in tags)):
        raise ValueError(f"generic package needs a pure-Python wheel: {wheel.name}")
    return [Requirement(text) for text in message.get_all("Requires-Dist", [])]


def bundle_sources(wheels, destination):
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as out:
        for wheel in sorted(wheels.glob("*.whl")):
            with zipfile.ZipFile(wheel) as archive:
                for entry in archive.infolist():
                    path = entry.filename
                    if entry.is_dir() or path.endswith((".so", ".pyc")):
                        continue
                    root, _, rest = path.partition("/")
                    if root.endswith(".data"):
                        scheme, _, path = rest.partition("/")
                        if scheme not in {"purelib", "platlib"}:
                            continue
                    if path in out.NameToInfo:
                        raise ValueError(f"multiple wheels provide {path}")
                    out.writestr(zipfile.ZipInfo(path), archive.read(entry),
                                 compress_type=zipfile.ZIP_DEFLATED)


def stage(folder, wheels, requested):
    pins = {}
    for arg in requested:
        for text in arg.split(","):
            name, version = exact_pin(text)
            if pins.setdefault(name, version) != version:
                raise ValueError(f"conflicting pins for {name}")

    generic = defaultdict(set)
    for line in (folder / "generic.txt").read_text().splitlines():
        text = line.partition("#")[0].strip()
        if text:
            name, version = exact_pin(text)
            generic[name].add(version)

    needed = deque(Requirement(f"{n}=={v}") for n, v in pins.items())
    chosen = {}
    dependencies = {}
    expanded = set()
    while needed:
        requirement = needed.popleft()
        if requirement.url:
            raise ValueError("local packages cannot request direct dependency URLs")
        name = canonicalize_name(requirement.name)
        local = {Version(p.parent.name): p for p in (folder / name).glob("*/package.wasm")}
        available = set(generic[name])
        available.update(local)
        if name in pins:
            available.intersection_update({pins[name]})
        versions = [v for v in available if requirement.specifier.contains(v, prereleases=True)]
        if len(versions) != 1:
            raise ValueError(f"{requirement}: expected one supported version, found {sorted(versions)}; "
                             "check generic.txt and built packages, or specify an exact pin")
        version = versions[0]
        if chosen.setdefault(name, version) != version:
            raise ValueError(f"conflicting dependencies for {name}")
        if name not in dependencies:
            if version in local:
                wheel, native = local_wheel(local[version], wheels, name, version)
            else:
                native = False
                before = set(wheels.iterdir())
                subprocess.run([sys.executable, "-I", "-m", "pip", "--isolated", "download",
                                "--no-deps", "--only-binary=:all:", "--platform", "any",
                                "--implementation", "py", "--python-version", "3.14", "--abi", "none",
                                "--dest", str(wheels), "--index-url", os.environ["SAT_WHEEL_INDEX"],
                                *[arg for url in os.environ["SAT_WHEEL_EXTRA"].splitlines()
                                  for arg in ("--extra-index-url", url)], f"{name}=={version}"], check=True)
                wheel, = set(wheels.iterdir()) - before
            dependencies[name] = metadata(wheel, name, version, native)
        for extra in {""} | requirement.extras:
            if (name, extra) in expanded:
                continue
            expanded.add((name, extra))
            for dep in dependencies[name]:
                if not dep.marker or dep.marker.evaluate(dict(MARKERS, extra=extra)):
                    needed.append(dep)


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--bundle-only":
        bundle_sources(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        folder, wheels, sources = map(Path, sys.argv[1:4])
        stage(folder, wheels, sys.argv[4:])
        bundle_sources(wheels, sources)

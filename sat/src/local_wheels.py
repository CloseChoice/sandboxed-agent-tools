"""Trusted staging step for CPython 3.14 WASI wheels."""
import csv
import io
import json
import os
from collections import defaultdict, deque
from email.parser import BytesParser
from pathlib import Path
import stat
import shutil
import subprocess
import sys
import zipfile

from pip._vendor.packaging.requirements import Requirement
from pip._vendor.packaging.utils import canonicalize_name, parse_wheel_filename
from pip._vendor.packaging.version import Version


TARGET = "cp314-cp314-wasip2_sdk34_wasm32"
LEGACY_TARGET = "cp314-cp314-wasm32_wasi"
NUMPY_SDK27 = "cp314-cp314-wasip2_sdk27_wasm32"
MARKERS = {
    "implementation_name": "cpython", "implementation_version": "3.14.0",
    "os_name": "posix", "platform_machine": "wasm32", "platform_release": "",
    "platform_system": "WASI", "platform_version": "", "platform_python_implementation": "CPython",
    "python_full_version": "3.14.0", "python_version": "3.14", "sys_platform": "wasi",
}


MIB = 1024 * 1024
MAX_WHEEL = 512 * MIB
MAX_METADATA = 8 * MIB


def check_entries(archive):
    """Bound package data before any member is read or handed to pip."""
    if len(archive.infolist()) > 65536:
        raise ValueError("too many wheel entries")
    seen = set()
    remaining = 1024 * MIB
    for entry in archive.infolist():
        path = entry.filename
        parts = path.removesuffix("/").split("/")
        if (entry.orig_filename != path or "\\" in path or ":" in path
                or any(part in {"", ".", ".."} or part.endswith((" ", "."))
                       for part in parts)
                or any(ord(char) < 32 or ord(char) == 127 for char in path)):
            raise ValueError(f"invalid wheel path: {path!r}")
        kind = stat.S_IFMT(entry.external_attr >> 16)
        if kind not in {0, stat.S_IFDIR if entry.is_dir() else stat.S_IFREG}:
            raise ValueError(f"unsupported wheel member: {path!r}")
        if entry.flag_bits & 1:
            raise ValueError("encrypted wheels are unsupported")
        key = path.removesuffix("/")
        if key in seen:
            raise ValueError(f"duplicate wheel path: {path!r}")
        seen.add(key)
        remaining -= entry.file_size
        limit = MAX_METADATA if path.endswith((".dist-info/WHEEL", ".dist-info/METADATA")) else 256 * MIB
        if entry.file_size > limit or remaining < 0:
            raise ValueError("wheel contents exceed size limits")


def check_wheel_file(path):
    if not path.is_file() or path.stat().st_size > MAX_WHEEL:
        raise ValueError("expected a regular wheel or package up to 512 MiB")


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
    check_wheel_file(artifact)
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


def dist_info(archive, name, version):
    """Use the archive's original spelling, but require one matching distribution."""
    roots = {item.split("/", 1)[0] for item in archive.namelist()
             if "/" in item and item.split("/", 1)[0].endswith(".dist-info")}
    if len(roots) != 1:
        raise ValueError("expected exactly one wheel dist-info directory")
    root, = roots
    project, sep, release = root.removesuffix(".dist-info").rpartition("-")
    if (not sep or canonicalize_name(project) != canonicalize_name(name)
            or Version(release) != version):
        raise ValueError("wheel dist-info identity mismatch")
    return root + "/"


def local_wheel(artifact, wheels, name, version):
    stem = f"{name.replace('-', '_')}-{version}"
    wheel = wheels / f"{stem}.whl"
    unpack_artifact(artifact, wheel)
    with zipfile.ZipFile(wheel) as archive:
        check_entries(archive)
        dist = dist_info(archive, name, version)
        info = BytesParser().parsebytes(archive.read(dist + "WHEEL"))
    native = info["Root-Is-Purelib"].lower() != "true"
    tags = info.get_all("Tag", [])
    if native:
        supported = {TARGET, LEGACY_TARGET}
        if name == "numpy" and version == Version("1.26.0b1"):
            supported.add(NUMPY_SDK27)
        if len(tags) != 1 or tags[0] not in supported:
            raise ValueError(f"incompatible WASI wheel tags: {tags}")
        tag = tags[0]
    elif tags == ["py3-none-any"]:
        tag = "py3-none-any"
    elif set(tags) == {"py2-none-any", "py3-none-any"}:
        tag = "py2.py3-none-any"
    else:
        raise ValueError(f"unsupported pure Python wheel tags: {tags}")
    return wheel.rename(wheels / f"{stem}-{tag}.whl"), native


def metadata(wheel, name, version, native):
    project, release, _, tags = parse_wheel_filename(wheel.name)
    if (project, release) != (name, version):
        raise ValueError(f"wheel identity mismatch: {wheel.name}")
    check_wheel_file(wheel)
    with zipfile.ZipFile(wheel) as archive:
        check_entries(archive)
        dist = dist_info(archive, name, version)
        for path in archive.namelist():
            if native and path.lower().endswith((".so", ".pyd")):
                with archive.open(path) as library:
                    if library.read(8) != b"\0asm\x01\0\0\0":
                        raise ValueError(f"expected a WASI extension: {path!r}")
        message = BytesParser().parsebytes(archive.read(dist + "METADATA"))
        info = BytesParser().parsebytes(archive.read(dist + "WHEEL"))
    if canonicalize_name(message["Name"]) != name or Version(message["Version"]) != version:
        raise ValueError(f"wheel metadata mismatch: {wheel.name}")
    declared = info.get_all("Tag", [])
    if native and (info["Root-Is-Purelib"].lower() != "false" or
                   len(declared) != 1 or set(declared) != {str(t) for t in tags}):
        raise ValueError(f"incompatible WASI wheel tags: {declared}")
    if not native and (info["Root-Is-Purelib"].lower() != "true" or
                       any(t.platform != "any" or t.abi != "none" for t in tags) or
                       any(not tag.endswith("-none-any") for tag in declared)):
        raise ValueError(f"generic package needs a pure-Python wheel: {wheel.name}")
    return [Requirement(text) for text in message.get_all("Requires-Dist", [])]


def validate_registry_wheels(wheels):
    for wheel in wheels.iterdir():
        name, version, _, tags = parse_wheel_filename(wheel.name)
        native = any(t.platform != "any" for t in tags)
        if native and {str(t) for t in tags} != {TARGET}:
            raise ValueError(f"incompatible WASI wheel tags: {wheel.name}")
        metadata(wheel, name, version, native)


def foreign_binary(path):
    name = path.rsplit("/", 1)[-1].lower()
    if name.endswith((".so", ".pyd", ".dll", ".dylib", ".exe")):
        return True
    _, marker, version = name.rpartition(".so.")
    return bool(marker) and all(part.isdecimal() for part in version.split("."))


def filter_pure_wheel(wheel):
    """Strip foreign helpers from the disposable copy before pip and bundling."""
    _, _, _, tags = parse_wheel_filename(wheel.name)
    if any(tag.platform != "any" or tag.abi != "none" for tag in tags):
        return
    with zipfile.ZipFile(wheel) as source:
        # metadata() checked paths, sizes, identity and purelib before this.
        drop = {name for name in source.namelist() if foreign_binary(name)}
        if not drop:
            return
        drop.update(name for name in source.namelist()
                    if name.endswith((".dist-info/RECORD.jws", ".dist-info/RECORD.p7s")))
        temporary = wheel.with_suffix(".filtered")
        with zipfile.ZipFile(temporary, "x", compression=zipfile.ZIP_DEFLATED) as target:
            for entry in source.infolist():
                path = entry.filename
                if path in drop:
                    continue
                if path.endswith(".dist-info/RECORD"):
                    rows = csv.reader(io.StringIO(source.read(entry).decode("utf-8"), newline=""))
                    record = io.StringIO(newline="")
                    csv.writer(record).writerows(row for row in rows if row and row[0] not in drop)
                    target.writestr(path, record.getvalue())
                else:
                    with source.open(entry) as src, target.open(path, "w") as dst:
                        shutil.copyfileobj(src, dst)
    temporary.replace(wheel)


def bundle_sources(wheels, destination, requested):
    # Distribution names need not match import names. Derive ownership from
    # actual wheel members, before pip merges the distributions into one site.
    required = set()
    owners = {}
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as out:
        for wheel in sorted(wheels.glob("*.whl")):
            filter_pure_wheel(wheel)
            project, version, _, _ = parse_wheel_filename(wheel.name)
            with zipfile.ZipFile(wheel) as archive:
                for entry in archive.infolist():
                    path = entry.filename
                    if entry.is_dir() or path.endswith(".pyc"):
                        continue
                    root, _, rest = path.partition("/")
                    if root.endswith(".data"):
                        scheme, _, path = rest.partition("/")
                        if scheme not in {"purelib", "platlib"}:
                            continue
                    root, _, rest = path.partition("/")
                    module = None
                    if rest == "__init__.py" or (rest.startswith("__init__.") and rest.endswith(".so")):
                        module = root
                    elif not rest and root.endswith((".py", ".so", ".pyd")):
                        module = root.partition(".")[0]
                    if module and module.isascii() and module.isidentifier():
                        if project in requested:
                            required.add(module)
                        else:
                            owners[module] = f"{project}=={version}"
                    if path.endswith(".so"):
                        continue
                    if path in out.NameToInfo:
                        raise ValueError(f"multiple wheels provide {path}")
                    out.writestr(zipfile.ZipInfo(path), archive.read(entry),
                                 compress_type=zipfile.ZIP_DEFLATED)
    destination.with_name("owners.json").write_text(json.dumps(owners), encoding="utf-8")
    destination.with_suffix(".json").write_text(json.dumps(sorted(required)), encoding="utf-8")


def stage(folder, wheels, requested, *, wheel_only=False):
    pins = {}
    for arg in requested:
        for text in arg.split(","):
            name, version = exact_pin(text)
            if pins.setdefault(name, version) != version:
                raise ValueError(f"conflicting pins for {name}")

    generic = defaultdict(set)
    local_files = defaultdict(dict)
    if wheel_only:
        for path in folder.glob("*.whl"):
            project, version, _, tags = parse_wheel_filename(path.name)
            native = any(t.platform != "any" for t in tags)
            if native and {str(t) for t in tags} != {TARGET}:
                continue
            if version in local_files[project]:
                raise ValueError(f"multiple wheels for {project}=={version}")
            local_files[project][version] = (path, native)
    for line in [] if wheel_only else (folder / "generic.txt").read_text().splitlines():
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
        local = local_files[name] if wheel_only else {
            Version(p.parent.name): p for p in (folder / name).glob("*/package.wasm")
        }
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
            if wheel_only:
                path, native = local[version]
                wheel = wheels / path.name
                check_wheel_file(path)
                shutil.copyfile(path, wheel)
            elif version in local:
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
    return set(pins)


if __name__ == "__main__":
    if sys.argv[1] == "--wheels-dir":
        folder, wheels, sources = map(Path, sys.argv[2:5])
        requested = stage(folder, wheels, sys.argv[5:], wheel_only=True)
    elif sys.argv[1] == "--registry":
        wheels, sources = map(Path, sys.argv[2:4])
        validate_registry_wheels(wheels)
        requested = {canonicalize_name(Requirement(arg).name) for arg in sys.argv[4:]}
    else:
        folder, wheels, sources = map(Path, sys.argv[1:4])
        requested = stage(folder, wheels, sys.argv[4:])
    bundle_sources(wheels, sources, requested)

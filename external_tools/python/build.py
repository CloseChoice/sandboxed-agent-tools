"""Build the pinned WASI CPython component; execution remains inside SAT."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import venv

ROOT = Path(__file__).resolve().parent
PROFILE = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))
BUILDER = PROFILE["componentize_py"]
TARGET = ROOT / "target"


def native_files():
    native = TARGET / "native"
    if not native.exists():
        return {}
    expected = set(PROFILE["native"])
    if {path.name for path in native.iterdir()} != expected:
        raise ValueError("unexpected native stdlib files; rerun build_native.py in a clean target")
    return {name: hashlib.sha256((native / name).read_bytes()).hexdigest()
            for name in sorted(expected)}


def stage_component(stage, componentize, output, *, site=None, modules=()):
    """Prepare a fresh import root. Only WASI Python executes package imports."""
    source = (ROOT / "app.py").read_text(encoding="utf-8")
    shutil.copyfile(ROOT / "sat_http.py", stage / "sat_http.py")
    extensions = native_files()
    if extensions:
        shutil.copyfile(ROOT / "native_app.py", stage / "native_app.py")
        for name in extensions:
            # Older recipes explicitly supply a sat-cpython-* extension.
            # componentize-py scans both roots and cannot link it twice.
            if site is not None and name.endswith(".so") and (site / name).is_file():
                continue
            shutil.copyfile(TARGET / "native" / name, stage / name)
    if site is not None:
        if not all(name.isascii() and name.isidentifier() for name in modules):
            raise ValueError("invalid guest import name")
        source += f"""
# Process .pth hooks in the guest only, after the standard library is ready.
import site as _sat_site
for _sat_path in list(sys.path):
    if _sat_path and os.path.isdir(_sat_path):
        _sat_site.addsitedir(_sat_path)
import importlib as _sat_importlib
for _sat_name in {list(modules)!r}:
    _sat_importlib.import_module(_sat_name)
import sat_package_resources
sat_package_resources.install()
"""
    (stage / "app.py").write_text(source, encoding="utf-8")
    return [
        str(componentize), "-d", str(ROOT / "wit"), "-w", "python-tool",
        "componentize", "-p", ".", "native_app" if extensions else "app", "-o", str(output),
    ]


def component_env(venv_root):
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP")
           if k in os.environ}
    env["VIRTUAL_ENV"] = str(venv_root)
    return env


def build():
    TARGET.mkdir(exist_ok=True)
    builder = TARGET / "builder"
    executables = builder / ("Scripts" if os.name == "nt" else "bin")
    python = executables / ("python.exe" if os.name == "nt" else "python")
    if not python.exists():
        venv.EnvBuilder(with_pip=True).create(builder)
    version = subprocess.run(
        [str(python), "-c", "import importlib.metadata; print(importlib.metadata.version('componentize-py'))"],
        capture_output=True, text=True, check=False,
    )
    if version.returncode or version.stdout.strip() != BUILDER:
        subprocess.run([str(python), "-m", "pip", "install", f"componentize-py=={BUILDER}"], check=True)
    extensions = native_files()
    spec = {
        "profile": PROFILE,
        "extensions": extensions,
        "builder": f"componentize-py=={BUILDER}",
        "host_python": subprocess.check_output([str(python), "--version"], text=True).strip(),
        "sources": {str(path.relative_to(ROOT)): path.read_text()
                    for path in [ROOT / "app.py", ROOT / "sat_http.py", ROOT / "build.py",
                                 ROOT / "native_app.py",
                                 *sorted((ROOT / "wit").rglob("*"))]
                    if path.is_file()},
    }
    fingerprint = hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()
    output = TARGET / "python.wasm"
    record = TARGET / "build.json"
    try:
        cached = json.loads(record.read_text())
    except (OSError, ValueError):
        cached = {}
    if (output.exists() and cached.get("spec") == fingerprint
            and cached.get("sha256") == hashlib.sha256(output.read_bytes()).hexdigest()):
        print("Reusing verified Python component.", flush=True)
        return output
    componentize = executables / ("componentize-py.exe" if os.name == "nt" else "componentize-py")
    # componentize-py scans import roots recursively for shared libraries.
    # Exclude downloaded sources and stale target artifacts.
    with tempfile.TemporaryDirectory(dir=TARGET) as temporary:
        stage = Path(temporary)
        pending = stage / "python.wasm"
        cmd = stage_component(stage, componentize, pending)
        subprocess.run(cmd, cwd=stage, env=component_env(builder), check=True)
        pending.replace(output)
    record.write_text(json.dumps({
        "spec": fingerprint, "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
    }))
    return output


if __name__ == "__main__":
    if sys.argv[1:2] == ["--componentize"]:
        # SAT launches this trusted, embedded script under -I with a minimal
        # environment. The wheel directory is never a host import path.
        exe, root, site, output = map(Path, sys.argv[2:])
        modules = json.loads((ROOT / "modules.json").read_text(encoding="utf-8"))
        args = stage_component(Path.cwd(), exe, output,
                               site=site if modules is not None else None, modules=modules)
        # Keep the componentizer under the host's original build timeout.
        os.execve(exe, args, component_env(root))
    elif len(sys.argv) == 1:
        build()
    else:
        raise SystemExit("usage: build.py")

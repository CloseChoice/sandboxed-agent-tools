"""Build the pinned WASI CPython component; execution remains inside SAT."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import venv

ROOT = Path(__file__).resolve().parent
BUILDER = "0.25.0"
TARGET = ROOT / "target"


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
    # Release builds stage a complete set of native WASI extensions first.
    native = TARGET / "native"
    extensions = {}
    if native.is_dir():
        expected = {"ssl.py", *(f"{mod}.cpython-314-wasm32-wasi.so"
                                for mod in ("_bz2", "_lzma", "_ssl", "mmap"))}
        if {path.name for path in native.iterdir()} != expected:
            raise ValueError("unexpected native stdlib files; rerun build_native.py in a clean target")
        extensions = {name: hashlib.sha256((native / name).read_bytes()).hexdigest()
                      for name in expected}
    spec = {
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
    # Exclude other recipes, downloaded sources and stale target artifacts.
    with tempfile.TemporaryDirectory(dir=TARGET) as temporary:
        stage = Path(temporary)
        for name in ("app.py", "sat_http.py"):
            shutil.copyfile(ROOT / name, stage / name)
        if extensions:
            shutil.copyfile(ROOT / "native_app.py", stage / "native_app.py")
            for name in sorted(extensions):
                shutil.copyfile(native / name, stage / name)
        pending = stage / "python.wasm"
        subprocess.run([
            str(componentize), "-d", str(ROOT / "wit"), "-w", "python-tool",
            "componentize", "-p", ".", "native_app" if extensions else "app", "-o", str(pending),
        ], cwd=stage, env=dict(os.environ, VIRTUAL_ENV=str(builder)), check=True)
        pending.replace(output)
    record.write_text(json.dumps({
        "spec": fingerprint, "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
    }))
    return output


if __name__ == "__main__":
    build()

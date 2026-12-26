"""Exercise symbol isolation with two trusted, locally compiled test extensions."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile


def check(args):
    with tempfile.TemporaryDirectory(prefix="sat-symbols-") as tmp:
        root = Path(tmp)
        env = dict(os.environ, SAT_HOME=str(root / "registry"), SAT_BINARY=str(args.sat.resolve()))
        logger = Path.home() / ".codex/skills/sat/scripts/run_sat.py"
        prefix = [sys.executable, str(logger), "--"] if logger.exists() else [env["SAT_BINARY"]]

        def invoke(*command):
            subprocess.run([*prefix, *command], cwd=root, env=env, check=True, timeout=360)

        wheels = root / "wheels"
        wheels.mkdir()
        tag = "cp314-cp314-wasip2_sdk34_wasm32"
        with zipfile.ZipFile(wheels / f"scoped-1.0-{tag}.whl", "w") as archive:
            for name, signature, value in [("left", "int", 11), ("right", "double", 22)]:
                source = root / f"{name}.c"
                source.write_text(f"""
#include <Python.h>
__attribute__((noinline)) {signature} marker({signature} n) {{ return n + {value}; }}
static PyObject *value(PyObject *self, PyObject *args) {{
    return PyLong_FromLong((long)marker(1));
}}
static PyMethodDef methods[] = {{{{"value", value, METH_NOARGS, NULL}}, {{NULL}}}};
static struct PyModuleDef module = {{PyModuleDef_HEAD_INIT, "{name}", NULL, -1, methods}};
PyMODINIT_FUNC PyInit_{name}(void) {{ return PyModule_Create(&module); }}
""")
                dest = root / f"{name}.cpython-314-wasm32-wasi.so"
                subprocess.run([
                    args.sdk / "bin/wasm32-wasip2-clang", "-fPIC", "-shared", "-O2",
                    "-Wl,--unresolved-symbols=import-dynamic,--no-export-dynamic",
                    f"-Wl,--export=PyInit_{name},--export=marker",
                    f"-I{args.source}/Include", f"-I{args.prefix}/include/python3.14",
                    source, "-o", dest,
                ], check=True)
                archive.write(dest, dest.name)
            dist = "scoped-1.0.dist-info/"
            archive.writestr(dist + "top_level.txt", "left\nright\n")
            archive.writestr(dist + "METADATA", "Metadata-Version: 2.1\nName: scoped\nVersion: 1.0\n")
            archive.writestr(dist + "WHEEL", f"Wheel-Version: 1.0\nRoot-Is-Purelib: false\nTag: {tag}\n")
            archive.writestr(dist + "RECORD", "".join(f"{p},,\n" for p in [*archive.namelist(), dist + "RECORD"]))

        invoke("python-venv", "install", "scoped==1.0", "--name", "symbols", "--wheels-dir", str(wheels))
        invoke("symbols", "-c", "import left, right; assert (left.value(), right.value()) == (12, 23)")
        print("Both extensions called their own marker")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("sat", "sdk", "source", "prefix"):
        parser.add_argument("--" + name, type=Path, required=True)
    check(parser.parse_args())

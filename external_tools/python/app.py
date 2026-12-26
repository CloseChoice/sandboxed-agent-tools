"""CPython runs inside Wasm. Output capture is presentation, not the sandbox."""
import contextlib
import io
import os
import runpy
import sys
import sysconfig
import traceback
import types
import zipfile

os.environ["HOME"] = "/home/sat"
import sat_posix

sysconfig.get_config_vars()


# Capture the componentizer's own WASI distribution, never the build host's
# Python. FileFinder can then use its original paths for late imports, package
# data and source inspection. Do this before executing any wheel startup code.
def _archive_stdlib():
    def fail(error):
        raise error

    root = "/python"
    with zipfile.ZipFile("/0/.sat-stdlib.zip", "w") as archive:
        for directory, dirs, files in os.walk(root, onerror=fail):
            dirs[:] = sorted(d for d in dirs if d not in ("__pycache__", "site-packages"))
            for name in sorted(files):
                if name.endswith((".pyc", ".pyo", ".so", ".a")):
                    continue
                path = os.path.join(directory, name)
                with open(path, "rb") as source:
                    info = zipfile.ZipInfo(os.path.relpath(path, root))
                    archive.writestr(info, source.read(), zipfile.ZIP_DEFLATED, compresslevel=1)
        if "threading.py" not in archive.NameToInfo:
            raise RuntimeError("missing WASI standard library in /python")


sys.dont_write_bytecode = True
_archive_stdlib()

import sat_http
sat_http.install()

import wit_world
from componentize_py_types import Err


class _CapturedOutput(io.StringIO):
    """Keep normal result semantics and mirror a bounded prefix for native traps."""

    _remaining = 8 * 1024 * 1024

    def write(self, text):
        count = super().write(text)
        if count and self._remaining:
            data = text[:self._remaining].encode("utf-8", "replace")
            chunk = data[:self._remaining]
            self._remaining -= len(chunk)
            if not self._remaining:
                chunk += b"\n[SAT trap output limit reached]\n"
            try:
                view = memoryview(chunk)
                while view:
                    sent = os.write(1, view)
                    if not sent:
                        break
                    view = view[sent:]
            except OSError:
                # A closed diagnostic pipe must not change Python's return value.
                self._remaining = 0
        return count


class WitWorld(wit_world.WitWorld):
    def run(
        self, code: str | None, script: str | None, module: list[str] | None
    ) -> str:
        output = _CapturedOutput()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            try:
                if sum(value is not None for value in (code, script, module)) != 1:
                    raise ValueError("provide exactly one of -c, -m or a script path")
                # Presentation/path setup only; the host enforces file grants.
                if "PWD" in os.environ:
                    os.chdir(os.environ["PWD"])
                if module is not None:
                    if not module or not module[0]:
                        raise ValueError("provide a module name after -m")
                    if "PWD" in os.environ:
                        sys.path.insert(0, os.getcwd())
                    sys.argv = module
                    runpy.run_module(module[0], run_name="__main__", alter_sys=True)
                    return output.getvalue()
                # unittest.main() and doctest.testmod() discover the executing module.
                main = types.ModuleType("__main__")
                sys.modules["__main__"] = main
                namespace = vars(main)
                if script is not None:
                    filename = script
                    namespace["__file__"] = script
                    sys.argv = [script]
                    # Compile bytes so Python source encoding declarations work.
                    with open(script, "rb") as source:
                        code = source.read()
                else:
                    filename = "<string>"
                    sys.argv = ["-c"]
                exec(compile(code, filename, "exec"), namespace)
            except SystemExit as error:
                if error.code not in (None, 0):
                    raise Err(output.getvalue() + f"SystemExit: {error.code}")
            except BaseException:
                raise Err(output.getvalue() + traceback.format_exc())
        return output.getvalue()

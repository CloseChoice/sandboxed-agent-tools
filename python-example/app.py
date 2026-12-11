"""CPython runs inside Wasm. Output capture is presentation, not the sandbox."""
import contextlib
import io
import traceback

# componentize-py snapshots imports at build time. The portable stdlib profile
# is exercised through WASI in test_stdlib.py; importing alone is insufficient
# for modules with lazy dependencies.
import argparse
import ast
import collections
import csv
import datetime
import decimal
import filecmp
import fractions
import functools
import hashlib
import itertools
import json
import math
import os
import pathlib
import pickle
import random
import re
import runpy
import shutil
import socket
import sqlite3
import statistics
import sys
import sysconfig
import tarfile
import tomllib
import unittest
import unittest._log
import unittest.mock
import zipfile

# Lazy dependencies used by the profile's supported operations.
import _strptime
import encodings.cp437
import gzip
import http.server
import locale

# pytest uses ast.unparse() to label test parameters. Load its lazy helper
# while the build-time standard library is still mounted.
ast.unparse(ast.parse("0"))
sysconfig.get_config_var("Py_GIL_DISABLED")

import wit_world
from componentize_py_types import Err


class WitWorld(wit_world.WitWorld):
    def run(
        self, code: str | None, script: str | None, module: list[str] | None
    ) -> str:
        output = io.StringIO()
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
                    if module[0] == "unittest":
                        # The snapshot contains the library. Call its CLI directly.
                        unittest.main(module=None)
                    else:
                        runpy.run_module(module[0], run_name="__main__", alter_sys=True)
                    return output.getvalue()
                namespace = {"__name__": "__main__"}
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

"""CPython runs inside Wasm. Output capture is presentation, not the sandbox."""
import contextlib
import io
import traceback

# componentize-py snapshots imports at build time. The portable stdlib profile
# is exercised through WASI in tests/test_stdlib.py and tests/test_xml.py
# because some modules load their dependencies lazily.
import argparse
# Wheel submodules may import these after the builder unmounts the stdlib.
import asyncio
import contextvars
import colorsys
import concurrent.futures.thread
import email.mime.application
import logging.config
import plistlib
import secrets
import string.templatelib
import timeit
import unittest.async_case
import webbrowser
import wsgiref.handlers
import wsgiref.simple_server
import wsgiref.validate
import email.generator
import email.policy
import email.mime.multipart
import email.mime.text
import logging.handlers
import platform
import zoneinfo
import collections
import configparser
import csv
import datetime
import decimal
import difflib
import doctest
import filecmp
import fractions
import functools
import hashlib
import heapq
import html.parser
import importlib.abc
import importlib.util
import itertools
import json
import math
import os

os.environ["HOME"] = "/home/sat"


import sat_posix
import pathlib
import pickle
import pickletools
import pkgutil
import random
import re
import runpy
import shlex
import shutil
import socket
import sqlite3
import statistics
import sys
import sysconfig
import tarfile
import tomllib
import types
import unittest
import unittest._log
import unittest.mock
import uuid
import zipfile

# XML parsers and lazy DOM/SAX drivers must be reachable in the snapshot too.
import xml.etree.ElementTree
import xml.etree.ElementInclude
import xml.etree.cElementTree
import xml.dom.minidom
import xml.dom.expatbuilder
import xml.dom.pulldom
import xml.dom.xmlbuilder
import xml.sax
import xml.sax.expatreader
import xml.parsers.expat
# urllib loads this lazily for XML file-URI references.
import mimetypes

# Lazy dependencies used by the profile's supported operations.
import _ast_unparse
import _strptime
import encodings.cp437
import encodings.ascii
import encodings.latin_1
import encodings.raw_unicode_escape
import encodings.unicode_escape
import encodings.utf_8_sig
import encodings.utf_16
import encodings.utf_16_be
import encodings.utf_16_le
import gzip
import http.server
import locale

# Load CPython's target-specific configuration before the snapshot drops
# access to the build-time standard library.
sysconfig.get_config_vars()

import encodings.idna
import sat_http
sat_http.install()

import wit_world
from componentize_py_types import Err


# runpy cannot reopen stdlib sources after componentization. Save the actual
# CLI code while the files are available, without executing unittest's CLI.
def _entrypoint(name):
    spec = importlib.util.find_spec(name)
    return spec, spec.loader.get_code(name)


_ENTRYPOINTS = {name: _entrypoint(name) for name in (
    "unittest.__main__", "doctest", "pickletools", "uuid",
)}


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
                    name = "unittest.__main__" if module[0] == "unittest" else module[0]
                    if name in _ENTRYPOINTS:
                        spec, code = _ENTRYPOINTS[name]
                        runpy._run_module_code(code, mod_name="__main__", mod_spec=spec)
                    else:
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

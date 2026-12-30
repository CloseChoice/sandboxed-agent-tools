"""Compare SAT script, -c and -m execution with the host Python interpreter.

Run with a registered Python tool using python3 test_script_cli.py -v.
SAT_BINARY selects the CLI and SAT_TEST_PYTHON_VENV selects a named tool.
Use SAT_STRICT_PYTHON_CLI=1 to see full diffs for known compatibility gaps.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

LOGGER = Path.home() / ".codex/skills/sat/scripts/run_sat.py"
SAT = Path(os.environ.get("SAT_BINARY") or shutil.which("sat") or "sat").resolve()
COMMAND = [sys.executable, str(LOGGER), "--"] if LOGGER.exists() else [str(SAT)]
TOOL = os.environ.get("SAT_TEST_PYTHON_VENV") or "python"

ARGV = "import json, sys\nprint(json.dumps(sys.argv))\n"
ARGS = ("input file", "", "café", "--count", "-2", "--help", "--json", "--", "-x")
SIBLING = """\
import json
try:
    import sat_sibling
except ModuleNotFoundError as error:
    print(json.dumps({"missing": error.name}))
else:
    print(json.dumps(sat_sibling.VALUE))
"""
EXPLICIT_SIBLING = "import os, sys\nsys.path.insert(0, os.path.dirname(__file__))\n" + SIBLING
PACKAGE = """\
import json
from sat_local import VALUE
print(json.dumps(VALUE))
"""


def known_gap(test):
    if os.environ.get("SAT_STRICT_PYTHON_CLI") == "1":
        return test
    return unittest.expectedFailure(test)


class ScriptCLI(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="sat-cli-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.project = self.root / "sample project"
        self.project.mkdir()
        self.script = self.project / "main.py"
        self.script.write_text(ARGV)
        (self.project / "sat_sibling.py").write_text("VALUE = 'sibling'\n")
        package = self.project / "sat_local"
        package.mkdir()
        (package / "__init__.py").write_text("from .values import VALUE\n")
        (package / "values.py").write_text("VALUE = 'package'\n")
        (package / "__main__.py").write_text("from .values import VALUE\n" + ARGV)

    def native(self, *args, cwd=None):
        # Ignore host PYTHONPATH and site customization, retain normal path lookup.
        result = subprocess.run([sys.executable, "-E", "-S", "-B", *args],
                                cwd=cwd or self.project, capture_output=True,
                                text=True, timeout=30, check=True)
        return json.loads(result.stdout)

    def guest(self, *args, read=None, cwd=None):
        result = subprocess.run(
            [*COMMAND, TOOL, *args, "--", "--read", read or self.project],
            cwd=cwd or self.project, input="", text=True, capture_output=True,
            env=dict(os.environ, SAT_BINARY=str(SAT)), timeout=120,
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        try:
            return json.loads(result.stdout)
        except json.JSONDecodeError:
            self.fail(f"Expected JSON from guest, got {result.stdout!r}")

    def compare(self, *args, cwd=None, read=None):
        expected = self.native(*args, cwd=cwd)
        self.assertEqual(self.guest(*args, cwd=cwd, read=read), expected)

    def test_script_argv_without_arguments(self):
        self.compare(self.script)

    @known_gap
    def test_relative_script_path(self):
        self.compare("main.py")

    @known_gap
    def test_script_positional_argument(self):
        self.compare(self.script, "input.csv", cwd=self.root)

    @known_gap
    def test_script_mixed_arguments(self):
        self.compare(self.script, *ARGS)

    @known_gap
    def test_script_option_after_path(self):
        self.compare(self.script, "--help")

    @known_gap
    def test_code_arguments(self):
        self.compare("-c", ARGV, *ARGS)

    @known_gap
    def test_code_positional_argument(self):
        self.compare("-c", ARGV, "input.csv")

    def test_code_argv_without_arguments(self):
        self.compare("-c", ARGV)

    def test_module_with_sibling_and_options(self):
        self.script.write_text(
            "import json, sys, sat_sibling\n"
            "print(json.dumps([sat_sibling.VALUE, sys.argv]))\n"
        )
        self.compare("-m", "main", "input.csv", "--read", "data", "--verbose")

    def test_module_arguments(self):
        self.compare("-m", "main", *ARGS)

    def test_package_main_arguments_and_relative_import(self):
        self.compare("-m", "sat_local", *ARGS)

    @known_gap
    def test_script_sibling_from_current_directory(self):
        self.script.write_text(SIBLING)
        self.compare(self.script)

    @known_gap
    def test_script_sibling_from_another_directory(self):
        self.script.write_text(SIBLING)
        (self.root / "sat_sibling.py").write_text("VALUE = 'wrong directory'\n")
        self.compare(self.script, cwd=self.root, read=self.root)

    @known_gap
    def test_script_sibling_from_remapped_directory(self):
        self.script.write_text(SIBLING)
        expected = self.native(self.script, cwd=self.root)
        actual = self.guest("/project/main.py", read=f"{self.project}::/project", cwd=self.root)
        self.assertEqual(actual, expected)

    @known_gap
    def test_script_imports_local_package_with_relative_import(self):
        self.script.write_text(PACKAGE)
        self.compare(self.script, cwd=self.root)

    def test_module_sibling(self):
        self.script.write_text(SIBLING)
        self.compare("-m", "main")

    @known_gap
    def test_code_sibling(self):
        self.compare("-c", SIBLING)

    def test_explicit_import_path_with_directory_grant(self):
        self.script.write_text(EXPLICIT_SIBLING)
        self.compare(self.script)

    def test_file_grant_does_not_expose_sibling(self):
        self.script.write_text(EXPLICIT_SIBLING)
        self.assertEqual(self.native(self.script), "sibling")
        self.assertEqual(self.guest(self.script, read=self.script), {"missing": "sat_sibling"})


if __name__ == "__main__":
    unittest.main()

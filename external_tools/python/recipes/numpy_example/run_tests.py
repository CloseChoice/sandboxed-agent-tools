"""Run the pinned NumPy suite in SAT and retain the output of each test group."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import os
from pathlib import Path
import re
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent
LOGGER = Path.home() / ".codex/skills/sat/scripts/run_sat.py"


GUEST_SETUP = """import contextlib
import collections
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import traceback

os.chdir("/scratch")
os.environ.update(TMPDIR="/scratch", HOME="/scratch",
                  PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", HYPOTHESIS_NO_PLUGINS="1")
tempfile.tempdir = "/scratch"
sys.dont_write_bytecode = True

# Surface the already linked extensions to CPython's import machinery.
class NumpyExtensions:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith("numpy."):
            parent = fullname.rpartition(".")[0].replace(".", "/")
            spec = importlib.machinery.PathFinder.find_spec(fullname, ["/1/" + parent])
            if spec is not None and isinstance(spec.loader, importlib.machinery.ExtensionFileLoader):
                return spec
        return None


sys.meta_path.insert(0, NumpyExtensions())
# Pytest's importlib mode otherwise creates lazy package parents from the test
# checkout. Import the installed package first so only tests come from Git.
with open("/scratch/bootstrap.txt", "w") as log:
    for name in ("_core", "_pyinstaller", "fft", "lib", "linalg", "ma", "matrixlib",
                 "polynomial", "random", "testing", "typing", "f2py"):
        try:
            importlib.import_module("numpy." + name)
        except Exception:
            traceback.print_exc(file=log)


class UpstreamTests:
    def find_spec(self, fullname, path=None, target=None):
        parts = fullname.split(".")
        leaf = parts[-1]
        if parts[0] != "numpy" or not (
            "tests" in parts or leaf == "conftest" or leaf.startswith("test_")
            or leaf.endswith("_test")
        ):
            return None
        base = Path("/upstream").joinpath(*parts)
        for source in (base / "__init__.py", base.with_suffix(".py")):
            if source.is_file():
                return importlib.util.spec_from_file_location(fullname, source)
        return None


sys.meta_path.insert(0, UpstreamTests())
with open("/scratch/pytest.txt", "w", buffering=1) as output:
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
        try:
            from importlib.metadata import version
            actual = version("numpy")
            if actual != "2.5.5":
                raise RuntimeError(f"Expected NumPy 2.5.5, found {actual}")
            import pytest

            outcomes = collections.Counter()

            class SourceCheck:
                def pytest_runtest_logreport(self, report):
                    if report.when == "call" or report.outcome != "passed":
                        outcome = report.outcome
                        if hasattr(report, "wasxfail"):
                            outcome = "xfailed" if outcome == "skipped" else "xpassed"
                        outcomes[report.when, outcome] += 1
                        with open("/scratch/outcomes.txt", "w") as counts:
                            for (phase, outcome), total in sorted(outcomes.items()):
                                print(phase, outcome, total, file=counts)

                def pytest_itemcollected(self, item):
                    if item.module.__file__ != str(item.path) or not item.path.is_relative_to("/upstream"):
                        raise RuntimeError(f"Unexpected test origin {item.module.__file__}")

            rc = pytest.main([
                "-c", "/upstream/pytest.ini", "-o", "addopts=", "-q",
                "--tb=short", "--color=no", "--assert=plain",
                "--capture=sys", "--import-mode=importlib", "--continue-on-collection-errors",
                "-p", "no:debugging", "-p", "no:faulthandler", "-p", "no:cacheprovider",
                "-p", "_hypothesis_pytestplugin", "--basetemp=/scratch/basetemp", "--log-file=/scratch/pytest.log",
                *targets,
            ], plugins=[SourceCheck()])
            print(f"pytest exit code {int(rc)}")
        except Exception:
            traceback.print_exc()
            print("pytest runner failed")
"""


def test_targets(source):
    tracked = subprocess.check_output(
        ["git", "-C", source, "ls-files", "-z", "--", "numpy"], text=True
    )
    tests = [Path(name) for name in tracked.split("\0") if name]
    tests = [path for path in tests if path.match("test_*.py") or path.match("*_test.py")]
    return [("/upstream/" + path.as_posix(),) for path in tests]


def run_group(args, source, env, work, index, targets):
    output = work / f"{index:03d}"
    output.mkdir()
    code = f"targets={targets!r}\n" + GUEST_SETUP
    cmd = [sys.executable, str(LOGGER), "--"] if LOGGER.is_file() else [str(args.sat)]
    with (output / "sat.txt").open("w") as log:
        proc = subprocess.run(cmd + [args.env, "-c", code, "--",
            "--read", f"{source}::/upstream", "--read", f"{work / 'runtime'}::/1",
            "--write", f"{output}::/scratch"],
            stdout=log, stderr=subprocess.STDOUT, env=env)
    data = read_log(output / "pytest.txt")
    status = re.findall(r"^pytest exit code (\d+)$", data, re.M)
    print(f"{output.name} {targets[0]} pytest exit {status[-1] if status else 'interrupted'}", flush=True)
    return proc.returncode == 0 and status in (["0"], ["5"])


def read_log(path):
    return path.read_text(errors="replace") if path.is_file() else ""


def write_index(work, modules):
    rows = ["| Upstream test module | Pytest result | Logs |", "| --- | --- | --- |"]
    for index, (target,) in enumerate(modules):
        name = f"{index:03d}"
        output = work / name
        data = read_log(output / "pytest.txt")
        summaries = [line.strip("= ") for line in data.splitlines()
                     if re.search(r"\bin [\d.]+s", line)
                     and re.search(r"\d+ (passed|failed|skipped|error|deselected)", line)]
        codes = re.findall(r"^pytest exit code (\d+)$", data, re.M)
        status = codes[-1] if codes else "interrupted"
        summary = summaries[-1] if summaries else f"pytest exit {status}"
        case = target.removeprefix("/upstream/")
        pytest_log = f"[pytest]({name}/pytest.txt) · " if (output / "pytest.txt").is_file() else ""
        rows.append(f"| `{case}` | {summary} | {pytest_log}[SAT]({name}/sat.txt) |")
    (work / "modules.md").write_text("\n".join(rows) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sat", type=Path, required=True)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--env", default="upstream-tests")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--module", help="run one upstream test module")
    args = parser.parse_args()
    source = HERE / "src/numpy"
    revision = subprocess.check_output(
        ["git", "-C", source, "rev-parse", "HEAD"], text=True
    ).strip()
    if revision != "afcbc6d21a88a7b59c5bfe115198e24ed51b3dae":
        raise RuntimeError(f"Unexpected NumPy revision {revision}")
    work = HERE.parents[3] / "sat/target/numpy-example" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    work.mkdir(parents=True)
    with zipfile.ZipFile(HERE / "numpy_2.5.5.wasm") as wheel:
        for member in wheel.namelist():
            path = Path(member)
            if path.parts[0] == "numpy" and not (
                "tests" in path.parts or path.name == "conftest.py"
                or path.match("test_*.py") or path.match("*_test.py")
            ):
                wheel.extract(member, work / "runtime")
    env = dict(os.environ, SAT_BINARY=str(args.sat.resolve()), SAT_HOME=str(args.registry.resolve()))
    groups = test_targets(source)
    if args.module:
        target = "/upstream/" + args.module
        if not any(target in group for group in groups):
            parser.error("module was not found in the pinned NumPy test suite")
        groups = [(target,)]
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = list(pool.map(lambda row: run_group(args, source, env, work, *row), enumerate(groups)))
    write_index(work, groups)
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())

"""Run the pinned NumPy suite in a test-enabled SAT environment; retain pytest output per module."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tarfile
import time
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
CATALOG = HERE.parents[1]
REV = "7bc18034031f32e5d03bb646c472dabd1623e9d5"
SOURCE_SHA256 = "9a34aaef957033ff8a3a865e8f0172eb7de4cf4c2891195a56c13e915fb86014"


def prepare(work, source):
    sys.path.insert(0, str(CATALOG.parent / "sat/src"))
    from local_wheels import stage
    wheels = work / "wheels"
    wheels.mkdir()
    os.environ.setdefault("SAT_WHEEL_INDEX", "https://pypi.org/simple")
    os.environ.setdefault("SAT_WHEEL_EXTRA", "")
    stage(CATALOG, wheels, ["pytest==8.4.2,hypothesis==6.140.0"])
    if source is None:
        source = work / "numpy-source.tar.gz"
        urllib.request.urlretrieve(f"https://codeload.github.com/numpy/numpy/tar.gz/{REV}", source)
    with source.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != SOURCE_SHA256:
            raise ValueError("unexpected upstream test source digest")
    suite = work / "suite"
    with tarfile.open(source, "r:gz") as archive:
        for member in archive:
            parts = Path(member.name).parts
            if len(parts) < 2 or parts[0] != f"numpy-{REV}" or not member.isfile():
                continue
            path = Path(*parts[1:])
            if ".." in path.parts:
                raise ValueError("invalid test source path")
            if path.name == "pytest.ini" and len(path.parts) == 1 or (
                path.parts[0] == "numpy" and ("tests" in path.parts or path.name == "conftest.py"
                                               or path.name.startswith("test_") or path.name.endswith("_test.py"))
            ):
                target = suite / path
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("wb") as out:
                    shutil.copyfileobj(archive.extractfile(member), out)
    # Restore the actual installed package paths used by pytest and by tests
    # looking up fixtures relative to numpy.__file__. The Wasm extensions in
    # the installed interpreter are the ones that run.
    for archive in [HERE / "package.wasm", *sorted(wheels.glob("*.whl"))]:
        with zipfile.ZipFile(archive) as wheel:
            wheel.extractall(suite)
    return suite


def lines(path):
    return path.read_text().splitlines() if path.exists() else []


def attempt(args, scratch, module, remaining):
    scratch.mkdir()
    if remaining is not None:
        (scratch / "remaining.txt").write_text("\n".join(remaining) + "\n")
    guest = HERE / "pytest_guest.py"
    code = f"targets={[module]!r}\nexec(compile(open('/runner.py','rb').read(),'/runner.py','exec'))"
    flags = [args.env, "-c", code, "--read", f"{guest}::/runner.py",
             "--read", f"{args.work / 'suite'}::/1", "--read-write", f"{scratch}::/scratch"]
    logger = Path.home() / ".codex/skills/sat/scripts/run_sat.py"
    cmd = [sys.executable, str(logger), "--"] if logger.is_file() else [str(args.sat)]
    env = dict(os.environ, SAT_BINARY=str(args.sat), SAT_HOME=str(args.registry))
    started = time.monotonic()
    with (scratch / "sat.txt").open("w") as out:
        proc = subprocess.Popen(cmd + flags, env=env, stdout=out, stderr=subprocess.STDOUT,
                                start_new_session=os.name == "posix")
        try:
            rc = proc.wait(timeout=100)
        except subprocess.TimeoutExpired:
            if os.name == "posix":
                os.killpg(proc.pid, signal.SIGKILL)
            elif logger.is_file():
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], check=False)
            else:
                proc.kill()
            proc.wait()
            rc = 124
    (scratch / "status.json").write_text(json.dumps(dict(targets=[module], host_rc=rc,
                                                         elapsed=round(time.monotonic()-started, 1))))
    return rc


def run_module(args, key, module):
    known = None
    covered = set()
    index = 0
    isolate = set()
    while True:
        scratch = args.work / "logs" / (key if index == 0 else f"{key}-r{index:03}")
        pending = [node for node in known if node not in covered] if known is not None else None
        if pending == []:
            break
        rc = attempt(args, scratch, module, pending)
        print(scratch.name, module, rc, flush=True)
        if rc == 0 and lines(scratch / "pytest.txt")[-1:] in ([f"pytest exit code {n}"] for n in (0, 1, 5)):
            break
        if known is None:
            known = lines(scratch / "collected.txt")
        before = len(covered)
        for row in lines(scratch / "outcomes.tsv"):
            covered.add(row.split("\t", 3)[-1])
        active = set(lines(scratch / "current.txt"))
        output = (scratch / "sat.txt").read_text()
        if "tool exceeded 30 seconds" in output or lines(scratch / "pytest.txt")[-1:] == ["pytest exit code 3"]:
            isolate.update(active - covered)
        covered.update(active)
        if len(covered) == before:
            break
        index += 1
    for i, node in enumerate(sorted(isolate)):
        attempt(args, args.work / "logs" / f"{key}-isolated{i:03}", "/1/" + node, None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sat", type=Path, required=True)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True, help="new directory for inputs and test output")
    parser.add_argument("--source", type=Path, help="previously downloaded pinned NumPy source archive")
    parser.add_argument("--module", help="run one module, e.g. numpy/lib/tests/test_mixins.py")
    parser.add_argument("--env", default="numpy-pytest")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    args.work, args.registry, args.sat = (v.resolve() for v in (args.work, args.registry, args.sat))
    args.work.mkdir()
    suite = prepare(args.work, args.source)
    (args.work / "logs").mkdir()
    modules = {f"m{i:03}": "/1/" + path.relative_to(suite).as_posix()
               for i, path in enumerate(sorted((suite / "numpy").rglob("test_*.py")))}
    if args.module:
        modules = {key: value for key, value in modules.items() if value == "/1/" + args.module}
        if not modules:
            parser.error("module was not found in the pinned NumPy suite")
    (args.work / "manifest.json").write_text(json.dumps(modules, indent=2))
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = [pool.submit(run_module, args, k, v) for k, v in modules.items()]
        for future in futures:
            future.result()


if __name__ == "__main__":
    main()

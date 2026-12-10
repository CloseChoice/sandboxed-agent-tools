"""Run the pinned NumPy suite in a test-enabled SAT environment; retain pytest output per module."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import zipfile

HERE = Path(__file__).resolve().parent
REV = "7bc18034031f32e5d03bb646c472dabd1623e9d5"
LOGGER = Path.home() / ".codex/skills/sat/scripts/run_sat.py"


def sat_command(args):
    command = [sys.executable, str(LOGGER), "--"] if LOGGER.is_file() else [str(args.sat)]
    return command, dict(os.environ, SAT_BINARY=str(args.sat), SAT_HOME=str(args.registry))


def prepare(args):
    # The snapshot contains the pure Python files used to build this environment.
    # Restore them at their build-time paths for runtime resource lookups.
    export = """import json, sys, shutil, numpy
archive = next(f.archive for f in sys.meta_path if hasattr(f, 'archive'))
archive.fp.seek(0)
with open('/export/sources.zip', 'wb') as out:
    shutil.copyfileobj(archive.fp, out)
print(json.dumps([numpy.__version__, numpy.version.git_revision]))
"""
    runtime = args.work / "runtime"
    runtime.mkdir()
    cmd, env = sat_command(args)
    output = subprocess.check_output(cmd + [args.env, "-c", export, "--", "--write",
                                            f"{runtime}::/export"], env=env, text=True)
    version, revision = json.loads(output.strip())
    tag = "v" + version
    if args.source is None:
        args.source = args.work / "src" / "numpy"
        args.source.parent.mkdir()
        subprocess.run(["sh", str(HERE / "shallow_clone.sh"), version, str(args.source)], check=True)
    args.source = args.source.resolve()

    def git(*options):
        return subprocess.check_output(["git", "-C", str(args.source), *options], text=True).strip()

    head = git("rev-parse", "HEAD")
    if (head != REV or head != revision or head != git("rev-parse", f"refs/tags/{tag}^{{commit}}")
            or git("rev-parse", "--is-shallow-repository") != "true" or git("rev-list", "--count", "HEAD") != "1"
            or git("status", "--porcelain", "--ignored", "--untracked-files=all")):
        raise ValueError(f"expected a clean shallow checkout of {tag} at the installed revision {revision}")
    source_info = dict(version=version, tag=tag, commit=head, installed_git_revision=revision)
    (args.work / "source.json").write_text(json.dumps(source_info, indent=2) + "\n")

    archive = runtime / "sources.zip"
    with zipfile.ZipFile(archive) as wheel:
        for member in wheel.infolist():
            path = Path(member.filename)
            if path.parts[0] == "numpy" and ("tests" in path.parts or path.name == "conftest.py"
                    or path.match("test_*.py") or path.match("*_test.py")):
                continue
            wheel.extract(member, runtime)
    archive.unlink()
    # CPython locates lazily imported extension modules by their on-disk names.
    # The source bundle omits these shared libraries, including NumPy's test helpers.
    with zipfile.ZipFile(HERE / "package.wasm") as wheel:
        for member in wheel.infolist():
            if member.filename.endswith(".so"):
                wheel.extract(member, runtime)
    files = (Path(f) for f in git("ls-files", "-z", "--", "numpy").split("\0") if f)
    return sorted(f.as_posix() for f in files if f.match("test_*.py") or f.match("*_test.py"))


def lines(path):
    return path.read_text().splitlines() if path.exists() else []


def attempt(args, scratch, module, remaining):
    scratch.mkdir()
    if remaining is not None:
        (scratch / "remaining.txt").write_text("\n".join(remaining) + "\n")
    guest = HERE / "pytest_guest.py"
    code = f"targets={[module]!r}\nexec(compile(open('/runner.py','rb').read(),'/runner.py','exec'))"
    flags = [args.env, "-c", code, "--", "--read", f"{guest}::/runner.py",
             "--read", f"{args.work / 'runtime'}::/1", "--read", f"{args.source}::/upstream",
             "--write", f"{scratch}::/scratch"]
    cmd, env = sat_command(args)
    started = time.monotonic()
    with (scratch / "sat.txt").open("w") as out:
        proc = subprocess.Popen(cmd + flags, env=env, stdout=out, stderr=subprocess.STDOUT,
                                start_new_session=os.name == "posix")
        try:
            rc = proc.wait(timeout=100)
        except subprocess.TimeoutExpired:
            if os.name == "posix":
                os.killpg(proc.pid, signal.SIGKILL)
            elif LOGGER.is_file():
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
        attempt(args, args.work / "logs" / f"{key}-isolated{i:03}", "/upstream/" + node, None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sat", type=Path, required=True)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True, help="new directory for inputs and test output")
    parser.add_argument("--source", type=Path, help="reuse a pristine depth-one checkout of the installed NumPy release tag")
    parser.add_argument("--module", help="run one module, e.g. numpy/lib/tests/test_mixins.py")
    parser.add_argument("--env", default="numpy-pytest")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    args.work, args.registry, args.sat = (v.resolve() for v in (args.work, args.registry, args.sat))
    args.work.mkdir()
    files = prepare(args)
    (args.work / "logs").mkdir()
    modules = {f"m{i:03}": "/upstream/" + path for i, path in enumerate(files)}
    if args.module:
        modules = {key: value for key, value in modules.items() if value == "/upstream/" + args.module}
        if not modules:
            parser.error("module was not found in the pinned NumPy suite")
    (args.work / "manifest.json").write_text(json.dumps(modules, indent=2))
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = [pool.submit(run_module, args, k, v) for k, v in modules.items()]
        for future in futures:
            future.result()


if __name__ == "__main__":
    main()

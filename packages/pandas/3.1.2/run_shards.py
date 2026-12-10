"""Run every top-level pandas test group with an independent host timeout."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
OUTPUT = HERE.parents[2] / "sat/target/recipe-runs/pandas-3.1.2"


def test_group(target, output):
    env = dict(os.environ, PYTEST_TARGET=target)
    log = output / f"shard-{target.removeprefix('pandas/tests/').replace('/', '__')}.log"
    with log.open("w") as stream:
        return subprocess.run(
            [HERE / "run_tests.sh", "--without-doctest"], env=env,
            stdout=stream, stderr=subprocess.STDOUT,
        ).returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--path", action="append", help="Checkout-relative scope to test")
    parser.add_argument("--depth", type=int, default=1, help="Grouping depth under pandas/tests")
    parser.add_argument("--output", type=Path, default=OUTPUT, help="Group index and log directory")
    args = parser.parse_args()
    if args.depth < 1:
        parser.error("--depth must be positive")
    subprocess.run([HERE / "shallow_clone.sh"], check=True)
    args.output.mkdir(parents=True, exist_ok=True)
    checkout = HERE / "src/pandas"
    tracked = subprocess.check_output(
        ["git", "-C", checkout, "ls-files", "-z", "--", *(args.path or ["pandas/tests"])],
        text=True,
    ).split("\0")
    groups = sorted({
        "/".join(path.split("/")[:args.depth + 2])
        for path in tracked
        if path.startswith("pandas/tests/") and Path(path).match("test_*.py")
    })
    if not groups:
        parser.error("no test files match the selected scopes")
    with (args.output / "shards.log").open("w") as progress, ThreadPoolExecutor(args.jobs) as pool:
        jobs = {pool.submit(test_group, group, args.output): group for group in groups}
        print(f"{len(jobs)} shards", file=progress, flush=True)
        for job in as_completed(jobs):
            print(jobs[job], job.result(), file=progress, flush=True)
    return int(any(job.result() != 0 for job in jobs))


if __name__ == "__main__":
    sys.exit(main())

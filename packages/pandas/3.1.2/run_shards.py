"""Run every top-level pandas test group with an independent host timeout."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
OUTPUT = HERE.parents[2] / "sat/target/recipe-runs/pandas-3.1.2"


def test_group(target):
    env = dict(os.environ, PYTEST_TARGET=target)
    log = OUTPUT / f"shard-{Path(target).name}.log"
    with log.open("w") as stream:
        return subprocess.run(
            [HERE / "run_tests.sh", "--without-doctest"], env=env,
            stdout=stream, stderr=subprocess.STDOUT,
        ).returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=3)
    args = parser.parse_args()
    subprocess.run([HERE / "shallow_clone.sh"], check=True)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    checkout = HERE / "src/pandas"
    tracked = subprocess.check_output(
        ["git", "-C", checkout, "ls-files", "-z", "--", "pandas/tests"], text=True
    ).split("\0")
    groups = sorted({
        "/".join(path.split("/")[:3])
        for path in tracked
        if Path(path).match("test_*.py")
    })
    with (OUTPUT / "shards.log").open("w") as progress, ThreadPoolExecutor(args.jobs) as pool:
        jobs = {pool.submit(test_group, group): group for group in groups}
        print(f"{len(jobs)} shards", file=progress, flush=True)
        for job in as_completed(jobs):
            print(jobs[job], job.result(), file=progress, flush=True)
    return int(any(job.result() != 0 for job in jobs))


if __name__ == "__main__":
    sys.exit(main())

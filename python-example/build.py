"""Build and optionally register the standalone SAT Python release for a demo registry."""
import argparse
import hashlib
import os
import runpy
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
PYTHON = REPO / "external_tools/python"


def build(install=True, sat_home=None):
    profile = os.environ.get("SAT_BUILD_PROFILE", "release")
    if profile not in ("release", "debug"):
        raise ValueError("SAT_BUILD_PROFILE must be release or debug")
    # Keep the demo registry workflow, using the same zero-wheel build as releases.
    raw = runpy.run_path(str(PYTHON / "build.py"))["build"]()

    package = runpy.run_path(str(PYTHON.parent / "package.py"))["package"](PYTHON, raw, "tar")
    command = ["cargo", "build", "--locked", "--manifest-path", str(REPO / "sat/Cargo.toml")]
    if profile == "release":
        command.append("--release")
    subprocess.run(command, cwd=REPO, check=True)
    target = REPO / os.environ.get("CARGO_TARGET_DIR", "sat/target")
    sat = target / profile / ("sat.exe" if os.name == "nt" else "sat")
    # Use the same demo registry as sat/demo.py, unless the caller chooses another.
    env = dict(os.environ)
    if sat_home is not None:
        env["SAT_HOME"] = str(sat_home)
    else:
        env.setdefault("SAT_HOME", str(REPO / "sat/target/demo/registry"))
    if install:
        logger = Path.home() / ".codex/skills/sat/scripts/run_sat.py"
        prefix = [sys.executable, str(logger), "--"] if logger.is_file() else [str(sat)]
        digest = hashlib.sha256(package.read_bytes()).hexdigest()
        subprocess.run([*prefix, "register", str(package), "--sha256", digest, "--force"],
                       env=dict(env, SAT_BINARY=str(sat)), check=True,
                       input=b"[]\n" * 5 + b"unset\n")
        print(f"Installed python. SAT_HOME={env['SAT_HOME']}")
    return sat, env


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-install", action="store_true")
    args = parser.parse_args()
    build(install=not args.no_install)

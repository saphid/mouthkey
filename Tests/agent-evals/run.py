# /// script
# requires-python = ">=3.11,<3.13"
# dependencies = ["numpy==1.26.4"]
# ///
"""Replay the same offline tasks on a reviewed snapshot or the local source."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[2]
revisions = {
    "before": "570f32f25a66fcf80cf7453317f81340137c643d",
    "after-compare": "b70d99d73be70bad63f7dd769ee82c366f687530",
    "before-control": "ea17b36ef2f6f5d5503d69753ea8f6f1062b0fea",
}
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", choices=[*revisions, "current"], default="current", nargs="?")
source = parser.parse_args().source

with TemporaryDirectory() as directory:
    home = Path(directory)
    (home / "Research").mkdir()
    for name in ("MouthKey.py", "Research/compare.py", "Research/fusion.py"):
        if source == "current":
            data = (root / name).read_bytes()
        else:
            data = subprocess.check_output(
                ["git", "show", f"{revisions[source]}:{name}"], cwd=root
            )
        (home / name).write_bytes(data)
    env = {
        "HOME": directory,
        "USERPROFILE": directory,
        "TMPDIR": directory,
        "OPENBLAS_NUM_THREADS": "1",
    }
    if "SystemRoot" in os.environ:
        env["SystemRoot"] = os.environ["SystemRoot"]
    result = subprocess.run(
        [sys.executable, "-IB", Path(__file__).resolve().with_name("cases.py")],
        cwd=home, env=env,
    )
    sys.exit(result.returncode)

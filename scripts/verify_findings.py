"""Record or integrity-check the output of the offline findings regression suite."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parents[1]
MILESTONES = ("m06_reference", "m07_fidelity", "m08_certify", "m09_baselines", "m10_pilot")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def record(directory, pasc=None):
    directory.mkdir(parents=True, exist_ok=False)
    checks = {"unittest": ["-m", "unittest", "discover", "-s", "tests", "-v"]}
    checks.update({name: [f"scripts/run_{name}.py"] for name in MILESTONES})
    checks["writer_scaling"] = ["scripts/check_writer_scaling.py"]
    if pasc is not None:
        checks["m11_pasc"] = ["scripts/run_m11_pasc_qualification.py", str(pasc.resolve())]
    env = {**os.environ, "DPOR_STRESS_SEEDS": "3000", "PYTHONHASHSEED": "0", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    tracked = subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT)
    manifest = {"revision": revision, "tracked_dirty": bool(tracked.strip()), "python": sys.version,
                "platform": platform.platform(), "random_workflow_seeds": 3000, "checks": []}
    for name, args in checks.items():
        start = time.perf_counter()
        proc = subprocess.run([sys.executable, *args], cwd=ROOT, env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        seconds = time.perf_counter() - start
        filename = name + ".txt"
        (directory / filename).write_bytes(proc.stdout)
        manifest["checks"].append({"name": name, "argv": args, "file": filename, "exit_code": proc.returncode,
                                   "seconds": seconds, "sha256": digest(proc.stdout)})
        print(f"{name}: exit {proc.returncode} ({seconds:.3f}s)", flush=True)
    raw = (json.dumps(manifest, indent=2) + "\n").encode()
    (directory / "manifest.json").write_bytes(raw)
    print(f"Manifest SHA-256 {digest(raw)}", flush=True)
    verify(directory, digest(raw))


def verify(directory, expected_sha256):
    raw = (directory / "manifest.json").read_bytes()
    if digest(raw) != expected_sha256:
        raise ValueError("Manifest digest mismatch")
    for check in json.loads(raw)["checks"]:
        filename = check["file"]
        if Path(filename).name != filename or digest((directory / filename).read_bytes()) != check["sha256"]:
            raise ValueError(f"Output digest mismatch for {filename}")
        if check["exit_code"]:
            raise ValueError(f"Check failed: {check['name']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--record", type=Path)
    group.add_argument("--verify", type=Path)
    parser.add_argument("--sha256", help="trusted manifest digest printed at collection")
    parser.add_argument("--pasc", type=Path, help="optional byte-exact pinned PASC checkout")
    args = parser.parse_args()
    if args.record:
        record(args.record, args.pasc)
    elif args.sha256:
        verify(args.verify, args.sha256)
    else:
        parser.error("--verify requires --sha256")

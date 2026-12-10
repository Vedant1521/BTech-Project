"""Verify the exact data consumed by offline qualification against its Git tree."""
import hashlib
from pathlib import Path
import subprocess


PASC = "ae1ee633e91cdf3716bb6bfc809a54df0977486e"
SIEVE = "763cd38e3305e7e3ad2a4bef67e812d141bdf8e8"


def verify_inputs(root, revision, paths):
    root = Path(root).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Checkout {revision} at {root} with core.autocrlf=false")
    def git(*args):
        return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()
    if Path(git("rev-parse", "--show-toplevel")).resolve() != root or git("rev-parse", "HEAD") != revision:
        raise ValueError(f"Expected a separate checkout of {revision} at {root}")
    for path in paths:
        data = (root / path).read_bytes()
        actual = hashlib.sha1(f"blob {len(data)}".encode() + bytes([0]) + data).hexdigest()
        if actual != git("rev-parse", f"{revision}:{path}"):
            raise ValueError(f"Upstream blob mismatch at {path}")

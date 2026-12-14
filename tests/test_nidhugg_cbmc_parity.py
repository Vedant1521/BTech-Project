"""Differential check comparing finite C-exported workflows against CBMC in WSL2."""
from __future__ import annotations

import shutil
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

from run_cbmc_differential import build_cbmc_benchmark_cases, run_cbmc_suite


def _has_wsl_cbmc() -> bool:
    if shutil.which("wsl") is None:
        return False
    proc = subprocess.run(["wsl", "-e", "bash", "-lc", "command -v cbmc"], capture_output=True, text=True)
    return proc.returncode == 0


class CbmcDifferentialParityTests(unittest.TestCase):
    def test_at_least_twenty_four_finite_workflows_export_cleanly(self) -> None:
        cases = build_cbmc_benchmark_cases()
        self.assertGreaterEqual(len(cases), 24)

    @unittest.skipUnless(_has_wsl_cbmc(), "WSL2 CBMC unavailable on host")
    def test_all_exported_workflows_match_cbmc_sc_assertions(self) -> None:
        rows = run_cbmc_suite()
        self.assertGreaterEqual(len(rows), 24)
        for row in rows:
            self.assertTrue(row["agreement"], msg=f"Disagreement on {row}")


if __name__ == "__main__":
    unittest.main()

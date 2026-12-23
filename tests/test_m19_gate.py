"""The M19 gate must report schedule losses as well as wins."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
for _p in (REPO_ROOT / "src", REPO_ROOT / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

try:
    from run_confirmatory_v2 import evaluate_m19_retreat_gate
except ModuleNotFoundError as exc:  # The runner imports the live and HTTP backends.
    if exc.name not in {"httpx", "fastapi", "groq", "psutil"}:
        raise
    evaluate_m19_retreat_gate = None


@unittest.skipIf(evaluate_m19_retreat_gate is None, "confirmatory runner dependencies are not installed")
class M19GateTests(unittest.TestCase):
    def test_recorded_v21_rows_give_thirteen_ties_and_two_losses(self) -> None:
        run = REPO_ROOT / "runs" / "confirmatory-v2.1"
        gate = evaluate_m19_retreat_gate(
            json.loads((run / "unseen-confirmatory.json").read_text(encoding="utf-8")),
            json.loads((run / "m15-cache-summary.json").read_text(encoding="utf-8")),
        )
        self.assertEqual(gate["cert_vs_albert_schedule_wins"], 0)
        self.assertEqual(gate["cert_vs_albert_schedule_losses"], 2)
        self.assertEqual(gate["cert_vs_albert_schedule_ties"], 13)
        self.assertTrue(gate["retreat_triggered"])


if __name__ == "__main__":
    unittest.main()

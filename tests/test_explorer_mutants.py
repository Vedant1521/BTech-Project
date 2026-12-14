"""Mutation-adequacy tests proving the soundness oracle catches all 7 explorer mutants."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tests.mutant_harness import run_mutant_adequacy_suite


class ExplorerMutantAdequacyTests(unittest.TestCase):
    def test_all_seven_explorer_and_certifier_mutants_are_killed(self) -> None:
        results = run_mutant_adequacy_suite(max_random_seeds=80)
        self.assertEqual(len(results), 7)
        for res in results:
            self.assertTrue(res.killed, msg=f"Mutant survived: {res}")
            self.assertIsNotNone(res.seeds_to_first_kill, msg=f"Missing kill count: {res}")


if __name__ == "__main__":
    unittest.main()

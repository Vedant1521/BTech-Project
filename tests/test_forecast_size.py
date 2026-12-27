"""How large the test of the forecast has to be (scripts/size_forecast_again.py), and what the pages say about it."""
from __future__ import annotations

import json
import random
import sys
import unittest
from itertools import product
from math import sqrt
from pathlib import Path
from statistics import fmean, pvariance, variance
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import size_forecast_again as again
from run_order_study import Study
from size_forecast_test import recognised


def record(name: str) -> Any:
    return json.loads((ROOT / "runs" / name).read_text(encoding="utf-8"))


def page(name: str) -> str:
    return (ROOT / "docs" / name).read_text(encoding="utf-8")


def cells(rows: list[list[str]]) -> again.Cells:
    return [[frozenset(map(int, cell)) for cell in row] for row in rows]


class ChanceTests(unittest.TestCase):
    def test_by_hand(self) -> None:
        """Two runs alone of each agent and two real runs, 0 and 1."""
        for what, rows, expected in (
            ("only the first agent's run alone decides", [["01", "01"], ["", ""]], (0.5, 0.5, 0.0)),
            ("only the times decide", [["0", "0"], ["0", "0"]], (0.0, 0.0, 0.0)),
            ("only the combination decides", [["01", ""], ["", "01"]], (0.0, -1.0, 1.0)),
            ("always wrong", [["01", "01"], ["01", "01"]], (0.0, 0.0, 0.0)),
        ):
            with self.subTest(what):
                for found, value in zip(again.chance_in(cells(rows), 2), expected):
                    self.assertAlmostEqual(found, value)

    def test_it_is_right_on_average(self) -> None:
        """Every way to draw two runs alone of each agent from three. The average has to be what the three have, without any drawing."""
        three, runs = cells([["012", "01", ""], ["2", "012", "0"], ["", "12", "1"]]), 3
        draws = [again.chance_in([[three[a][b] for b in columns] for a in rows], runs) for rows in product(range(3), repeat=2) for columns in product(range(3), repeat=2)]
        shares = [[len(cell) / runs for cell in row] for row in three]
        by_row, by_column, mean = [fmean(row) for row in shares], [fmean(column) for column in zip(*shares)], fmean(map(fmean, shares))
        wrong = [fmean(number in cell for row in three for cell in row) for number in range(runs)]
        found = again.average(draws)
        self.assertAlmostEqual(found.run, fmean(p * (1 - p) for p in wrong))
        self.assertAlmostEqual(found.alone, pvariance(by_row) + pvariance(by_column))
        self.assertAlmostEqual(found.both, fmean((shares[a][b] - by_row[a] - by_column[b] + mean) ** 2 for a, b in product(range(3), repeat=2)))

    def test_made_up_studies_vary_as_the_formula_says(self) -> None:
        """One pair, whose chances are known because the made-up studies draw from its nine combinations."""
        three, runs, rng = cells([["012", "01", ""], ["2", "012", "0"], ["", "12", "1"]]), 3, random.Random(1)
        draws = [again.chance_in([[three[a][b] for b in columns] for a in rows], runs) for rows in product(range(3), repeat=2) for columns in product(range(3), repeat=2)]
        for number, sets in ((40, 5), (60, 10), (100, 3)):
            with self.subTest(runs=number, sets=sets):
                gaps = again.made_up_study([three], runs, again.Size(20_000, number, sets), rng)
                self.assertAlmostEqual(fmean(gaps), 0, delta=0.01)
                self.assertAlmostEqual(variance(gaps) / again.average(draws).of_the_gap(number, sets), 1, delta=0.04)

    def test_how_often_right_is_said(self) -> None:
        for error, pairs, level in ((0.02, 8, 0.95), (0.03, 12, 0.95), (0.03, 20, 0.975), (0.05, 10, 0.95)):
            with self.subTest(error=error, pairs=pairs):
                self.assertAlmostEqual(again.says_right(error, pairs, level), recognised(error, pairs, level), places=9)
                self.assertAlmostEqual(again.says_right(error, pairs, level, 0.04), again.says_right(error, pairs, level, -0.04), places=9)
                self.assertLess(again.says_right(error, pairs, level, 0.04), again.says_right(error, pairs, level))
        self.assertLess(again.says_right(0.01, 20, 0.95, 0.10), 0.03)  # a forecast that is off by the whole limit hardly ever passes

    def test_the_runs_are_shared(self) -> None:
        self.assertEqual([again.shared(pairs, 600, 600) for pairs in (8, 20)], [(8, 75, 38), (20, 30, 15)])


class RecordTests(unittest.TestCase):
    FOUND = record("order-study-sizing/forecast-again.json")

    def test_the_combinations_are_those_of_the_report(self) -> None:
        stored, report = again.trial(), record("live-trial/live/report.json")
        self.assertEqual([pair["tasks"] for pair in record("live-trial/live/combinations.json")["pairs"]], [pair["tasks"] for pair in report["pairs"]])
        self.assertEqual(stored.went_wrong, [pair["errors"] for pair in report["pairs"]])
        for some, pair in zip(stored.cells, report["pairs"]):
            self.assertEqual((len(some), {len(row) for row in some}), (8, {8}))
            self.assertAlmostEqual(fmean(len(cell) / stored.runs for row in some[: stored.fresh] for cell in row[: stored.fresh]), pair["forecast"], places=6)
        self.assertAlmostEqual(fmean(self.FOUND["the_trial"]["gaps"]), report["summary"]["errors"]["difference"], places=6)

    def test_the_chance_in_the_trial(self) -> None:
        """The record is what the program says today, and its gaps are those of the report."""
        shown = again.what_the_trial_shows(again.trial())
        for name in ("spread_seen", "spread_if_the_forecast_is_right", "share_from_the_runs_alone", "chance_of_such_a_gap_if_the_forecast_is_right"):
            self.assertAlmostEqual(shown[name], self.FOUND["the_trial"][name], places=9)
        report = record("live-trial/live/report.json")
        for gap, pair in zip(shown["gaps"], report["pairs"], strict=True):
            self.assertAlmostEqual(gap, pair["errors"] / pair["runs"] - pair["forecast"], places=6)

    def test_both_ways_agree(self) -> None:
        """The formula takes the gaps for normally distributed. For the sizes that we propose, drawing from real runs says nearly the same."""
        for name, some in self.FOUND["sizes"].items():
            for row in some:
                for measure in ("says_right_if_it_is_right", "says_so_if_the_other_test_shows_nothing"):
                    with self.subTest(name, pairs=row["pairs"], sets=row["sets"], measure=measure):
                        self.assertAlmostEqual(row["trial"][measure], row["drawn"][measure], delta=0.13 if row["sets"] <= 10 else 0.10 if row["sets"] == 15 else 0.06)
                self.assertLess(row["drawn"]["says_wrong_if_it_is_right"], 0.01)

    def test_the_program_uses_the_size_that_is_proposed(self) -> None:
        study = Study(by_group=True, booking_apart=True, most_requests=300)
        rows = self.FOUND["sizes"][f"{study.live_runs} runs, {study.fresh_runs_alone} alone, both shared"]
        self.assertEqual((rows[0]["pairs"], rows[-1]["pairs"]), (study.fewest_live_pairs, study.live_pairs))
        for row in rows:
            self.assertGreaterEqual(min(row[way]["says_right_if_it_is_right"] for way in ("trial", "drawn", "pilots")), 0.95)

    def test_the_draft_of_new_rules(self) -> None:
        rules, sizes, right = page("order-study-rules-draft.md"), self.FOUND["sizes"], "says_right_if_it_is_right"
        now, before = {row["pairs"]: row for row in sizes["600 runs, 600 alone, both shared"]}, sizes["as in the draft"][0]
        self.assertIn(f"That is {now[20]['sets']} runs of each task with 20 pairs and {now[8]['sets']} with 8.", rules)
        shares = [round(100 * min(now[pairs][way][right] for way in ("trial", "drawn"))) for pairs in (8, 20)]
        self.assertIn(f"in about {shares[0]}% of studies with 8 pairs, and in about {shares[1]}% with 20", rules)
        off = [round(100 * now[10]["trial"][f"says_right_if_it_is_off_by_{points}_points"]) for points in (3, 6)]
        self.assertIn(f'with 10 pairs, we would say "right" in {off[0]}% of studies if it is off by 3 points, and in {off[1]}% if it is off by 6.', rules)
        self.assertIn(f"recognised in only {100 * before['trial'][right]:.0f}% to {100 * before['drawn'][right]:.0f}% of studies, and not in {100 * before['pilots'][right]:.0f}%", rules)
        ratio = self.FOUND["the_trial"]["chance"]["alone"] / self.FOUND["chance_in_the_pilots"]["alone"]
        self.assertEqual(round(ratio), 5)
        self.assertIn("The live trial showed five times as much chance between single runs alone as the pilots.", rules)

    def test_the_result_of_the_trial(self) -> None:
        result, shown, (same,) = page("live-trial-protocol.md").partition("\n## Result\n")[2], self.FOUND["the_trial"], self.FOUND["sizes"]["the trial"]
        self.assertEqual((same["pairs"], same["runs"], same["sets"]), (10, 24, 5))
        self.assertIn(f"differ by about {100 * shown['spread_if_the_forecast_is_right']:.0f} points from pair to pair, and it differed by {100 * shown['spread_seen']:.0f}.", result)
        self.assertIn(f"turn up in {100 * shown['chance_of_such_a_gap_if_the_forecast_is_right']:.0f}% of such trials. **{100 * shown['share_from_the_runs_alone']:.0f}% of this chance", result)
        self.assertIn(f"in only {100 * same['trial']['says_right_if_it_is_right']:.0f}% to {100 * same['drawn']['says_right_if_it_is_right']:.0f}% of such trials", result)


if __name__ == "__main__":
    unittest.main()

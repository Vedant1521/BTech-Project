"""How large the test of the forecast has to be now (scripts/size_forecast_own_times.py), and what the pages say about it."""
from __future__ import annotations

import json
import sys
import unittest
from collections import Counter
from itertools import product
from math import sqrt
from pathlib import Path
from statistics import fmean, pvariance, stdev
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import size_forecast_own_times as own
from run_order_study import Study
from size_forecast_again import Chance
from study_repairs import NOT_TESTED, Gaps

SMALL = [[1, 1, 0], [0, 1, 0], [0, 0, 1]]  # which combinations of three runs alone of either agent go wrong


def record(name: str) -> Any:
    return json.loads((ROOT / "runs" / name).read_text(encoding="utf-8"))


def page(name: str) -> str:
    return (ROOT / "docs" / name).read_text(encoding="utf-8")


def pairs_with(*cells: Any) -> np.ndarray:
    return np.array(cells, dtype=np.float32)


def chance_if_nothing_else_exists(cells: list[list[int]]) -> Chance:
    """The variances if agents only ever do what they did in these runs alone. That is how the made-up studies draw."""
    rows, columns, mean = [fmean(row) for row in cells], [fmean(column) for column in zip(*cells)], fmean(map(fmean, cells))
    both = fmean((cells[a][b] - rows[a] - columns[b] + mean) ** 2 for a, b in product(range(len(rows)), range(len(columns))))
    return Chance(mean * (1 - mean), pvariance(rows) + pvariance(columns), both)


class FormulaTests(unittest.TestCase):
    def test_every_possible_forecast(self) -> None:
        """All ways to draw two runs alone of each agent, in one session or one in each of two. The formula has to be exact."""
        chance = chance_if_nothing_else_exists(SMALL)
        self.assertAlmostEqual(chance.run, chance.alone + chance.both)  # an overlapping run is one more draw of either agent
        forecasts: dict[int, list[float]] = {1: [], 2: []}
        for first, second in product(product(range(3), repeat=2), repeat=2):
            forecasts[1].append(fmean(SMALL[a][b] for a, b in product(first, second)))
            forecasts[2].append(fmean(SMALL[a][b] for a, b in zip(first, second)))
        for sessions, some in forecasts.items():
            with self.subTest(sessions=sessions):
                self.assertAlmostEqual(fmean(some), 4 / 9)
                size = own.Size(1, 7, 2, sessions)
                self.assertAlmostEqual(own.spread_by_chance(chance, size) ** 2, pvariance(some) + chance.run / 7)
        self.assertGreater(pvariance(forecasts[2]), pvariance(forecasts[1]))  # fewer combinations, so more chance

    def test_single_pairs_that_are_off_count_once_per_pair(self) -> None:
        none = Chance(0.0, 0.0, 0.0)
        found = own.by_formula(none, own.Case(own.shared(10, *own.AGREED), spread=0.10))
        self.assertAlmostEqual(found["margin_95"], 2.262157 * 0.10 / sqrt(10), places=6)
        found = own.by_formula(Chance(0.09, 0.0, 0.0), own.Case(own.Size(10, 100, 60), spread=0.04))  # chance alone gives 3 points, and both together 5
        self.assertAlmostEqual(found["margin_95"], 2.262157 * 0.05 / sqrt(10), places=6)


class DrawingTests(unittest.TestCase):
    def draw(self, cells: np.ndarray, case: own.Case, number: int = 4000) -> tuple[np.ndarray, np.ndarray]:
        seen, foretold = own.made_up_studies(cells, case, number, np.random.default_rng(1))
        self.assertEqual({seen.shape, foretold.shape}, {(number, case.size.pairs, case.size.sessions)})
        self.assertTrue(0 <= min(seen.min(), foretold.min()) and max(seen.max(), foretold.max()) <= 1)
        return seen, foretold

    def test_the_runs_are_shared_as_in_the_study(self) -> None:
        study = Study(by_group=True, booking_apart=True, most_requests=300)
        self.assertEqual((study.live_runs, study.fresh_runs_alone, study.sessions), (*own.AGREED, own.SESSIONS))
        self.assertEqual((min(own.PAIRS), max(own.PAIRS)), (study.fewest_live_pairs, study.live_pairs))
        self.assertEqual([own.shared(pairs, *own.AGREED) for pairs in (8, 12, 20)], [(8, 130, 80, 10), (12, 90, 50, 10), (20, 50, 30, 10)])

    def test_without_chance(self) -> None:
        """If every combination goes wrong, or none, a right forecast cannot miss."""
        for value in (0, 1):
            seen, foretold = self.draw(pairs_with([[value] * 3] * 3), own.Case(own.Size(4, 10, 5, 5)), 50)
            self.assertEqual((seen.min(), seen.max(), foretold.min(), foretold.max()), (value,) * 4)

    def test_only_one_agent_decides(self) -> None:
        """Then the forecast is the share of this agent's runs alone that go wrong, so the other agent adds no chance."""
        for cells in ([[1, 1], [0, 0]], [[1, 0], [1, 0]]):
            _, foretold = self.draw(pairs_with(cells), own.Case(own.Size(1, 10, 10, 5)), 40_000)
            self.assertEqual(set(np.unique(foretold)), {0, 0.5, 1})
            self.assertAlmostEqual(foretold.mean(axis=2).var(), 0.25 / 10, delta=0.0005)

    def test_the_two_agents_are_not_mixed_up(self) -> None:
        """The first agent has two runs alone here and the second one four."""
        cells = [[1, 0, 0, 0], [1, 1, 1, 0]]
        _, foretold = self.draw(pairs_with(cells), own.Case(own.Size(1, 5, 5, 5)), 80_000)
        single = foretold[:, 0, :]
        self.assertAlmostEqual(single.mean(), 0.5, delta=0.005)
        self.assertAlmostEqual(single.var(), 0.25, delta=0.001)
        _, foretold = self.draw(pairs_with(cells), own.Case(own.Size(1, 5, 10, 5)), 80_000)
        chance = chance_if_nothing_else_exists(cells)
        self.assertAlmostEqual(foretold.mean(axis=(1, 2)).var(), chance.alone / 10 + chance.both * 5 / 100, delta=0.0005)

    def test_made_up_studies_vary_as_the_formula_says(self) -> None:
        chance = chance_if_nothing_else_exists(SMALL)
        for size in (own.Size(1, 20, 10), own.Size(1, 50, 30), own.Size(1, 24, 5, 1)):
            with self.subTest(size=size):
                seen, foretold = self.draw(pairs_with(SMALL), own.Case(size), 40_000)
                gaps = (seen - foretold).mean(axis=(1, 2))
                self.assertAlmostEqual(gaps.mean(), 0, delta=0.003)
                self.assertAlmostEqual(gaps.std() / own.spread_by_chance(chance, size), 1, delta=0.02)

    def test_pairs_are_off_as_far_as_we_say(self) -> None:
        """Also pairs whose chance is near 0 or 1, where only one direction is free."""
        chances = own.combinations().mean(axis=(1, 2), dtype=float)
        normal = np.random.default_rng(2).standard_normal((len(chances), 200_000))
        for gap, spread in product(own.GAPS, own.SPREADS):
            with self.subTest(gap=gap, spread=spread):
                add, scatter = own.off_by(chances, gap, spread)
                off = np.clip(chances[:, None] + add + scatter * normal, 0, 1) - chances[:, None]
                self.assertAlmostEqual(off.mean(), gap, delta=0.001)
                self.assertAlmostEqual(off.std(), spread, delta=0.001)

    def test_the_made_up_agents_are_off_like_that(self) -> None:
        cells = pairs_with(np.indices((10, 10)).sum(axis=0) % 2)  # half of the combinations go wrong
        seen, foretold = self.draw(cells, own.Case(own.Size(10, 5000, 500), 0.06, 0.05), 400)
        gaps = (seen - foretold).mean(axis=2)
        self.assertAlmostEqual(gaps.mean(), 0.06, delta=0.003)
        self.assertAlmostEqual(gaps.std(axis=1, ddof=1).mean(), 0.05, delta=0.004)  # between the pairs of one study

    def test_a_shared_shift(self) -> None:
        """One for the whole study moves its average fully. A new one in every session is averaged out."""
        half = pairs_with(np.indices((10, 10)).sum(axis=0) % 2)
        size, found = own.Size(20, 5000, 500), {}
        for shift in (own.NEVER, own.ONCE, own.EACH):
            seen, foretold = self.draw(half, own.Case(size, shift=shift), 1500)
            per_session = (seen - foretold).mean(axis=1)
            found[shift] = (per_session.mean(axis=1).std(), per_session.std(axis=1, ddof=1).mean())
        self.assertLess(found[own.NEVER][0], 0.004)
        self.assertAlmostEqual(found[own.ONCE][0], own.SHIFT, delta=0.003)
        self.assertAlmostEqual(found[own.EACH][0], own.SHIFT / sqrt(size.sessions), delta=0.002)
        self.assertLess(found[own.ONCE][1], 0.008)  # the sessions agree with each other, so nobody sees it
        self.assertGreater(found[own.EACH][1], 0.040)

    def test_a_trial_keeps_its_own_pairs(self) -> None:
        cells = pairs_with([[0, 0], [0, 0]], [[1, 1], [1, 1]])
        seen, _ = own.made_up_studies(cells, own.Case(own.Size(2, 4, 2, 1)), 30, np.random.default_rng(1), np.arange(2))
        self.assertEqual((seen[:, 0].max(), seen[:, 1].min()), (0, 1))


class JudgeTests(unittest.TestCase):
    def said(self, gaps: list[list[float]], foretold: float = 0.4) -> Counter[str]:
        """One made-up study with a gap for every pair (rows) and session (columns)."""
        some = np.array([gaps])
        return Counter(own.judge(some + foretold, np.full_like(some, foretold)))

    def test_by_hand(self) -> None:
        near = [[0.01, -0.01], [-0.01, 0.01], [0.01, 0.01], [-0.01, -0.01]]
        self.assertEqual({what for what, times in self.said(near).items() if times}, {"says_right", "says_right_if_the_other_test_shows_nothing", "says_right_over_the_pairs_alone"})
        self.assertEqual({what for what, times in self.said([[one + 0.3 for one in row] for row in near]).items() if times}, {"says_wrong"})
        self.assertEqual({what for what, times in self.said([[0.3, 0.3], [-0.3, -0.3], [0.2, 0.2], [-0.2, -0.2]]).items() if times}, {"says_cannot_tell"})
        self.assertEqual({what for what, times in self.said(near, 0.04).items() if times}, {"says_cannot_tell"})  # a forecast below 5% proves nothing

    def test_sessions_that_do_not_agree(self) -> None:
        """Every pair has the same gaps, so the interval over the pairs has no width. The one over the sessions is wide."""
        said = self.said([[0.2, -0.2]] * 4)
        self.assertEqual((said["says_right"], said["says_cannot_tell"], said["says_right_if_the_other_test_shows_nothing"], said["says_right_over_the_pairs_alone"]), (0, 1, 0, 1))

    def test_the_study_says_the_same(self) -> None:
        """Random studies with ten pairs and ten sessions, judged here and by the study's own class."""
        rng, seen = np.random.default_rng(5), set()
        for _ in range(300):
            gaps = rng.normal(rng.choice((0.0, 0.05, 0.1, 0.2)), rng.choice((0.01, 0.1)), (10, 1)) + rng.normal(0, rng.choice((0.01, 0.1)), (1, 10)) + rng.normal(0, 0.05, (10, 10))
            said, study = self.said(gaps.tolist()), Gaps(gaps.T.tolist(), 0.4, [*range(10)])
            (usual,) = [what for what in ("right", "wrong", "cannot tell") if said[f"says_{what.replace(' ', '_')}"]]
            self.assertEqual((usual, bool(said["says_right_if_the_other_test_shows_nothing"])), (study.says(0.95), study.says(own.STRICT) == "right"))
            seen.add((usual, study.says(own.STRICT)))
        self.assertGreater(len(seen), 4)
        self.assertEqual(Gaps(gaps.T.tolist(), 0.04, [*range(10)]).says(0.95), NOT_TESTED)  # this program calls it "cannot tell"

    def test_the_stricter_level(self) -> None:
        """Four pairs with a margin of 9.4 points at 95% and 12.3 at 97.5%."""
        gaps = [0.0682, 0.0341, -0.0341, -0.0682]
        found = own.tested_over(np.array([gaps]), np.array([0.4]))[0]
        self.assertAlmostEqual(found.error, stdev(gaps) / 2)
        self.assertTrue(found.interval(0.95)[1] < own.CLOSE < found.interval(own.STRICT)[1])
        said = self.said([[one, one] for one in gaps])
        self.assertEqual((said["says_right"], said["says_right_if_the_other_test_shows_nothing"]), (1, 0))


class RecordTests(unittest.TestCase):
    FOUND = record("order-study-sizing/forecast-own-times.json")

    def test_the_combinations_fit_the_trial(self) -> None:
        stored, report = record("live-trial/live/own-times.json"), record("live-trial/live/report.json")
        self.assertEqual([pair["tasks"] for pair in stored["pairs"]], [pair["tasks"] for pair in report["pairs"]])
        fresh = stored["fresh_sets"]
        for pair, reported in zip(stored["pairs"], report["pairs"]):
            first, second = pair["right_alone"]
            self.assertEqual([f"{some[:fresh].count('1')} of {fresh}" for some in (first, second)], reported["right_alone_in_the_fresh_sets"])
            for a, b in product(range(8), repeat=2):  # an agent that fails alone makes no overlap error
                self.assertLessEqual(int(pair["wrong"][a][b]), int(first[a]) * int(second[b]))

    def test_the_trial(self) -> None:
        """The record is what the program says today, and its forecasts are those that a program of iteration 35 found."""
        shown = own.what_the_trial_shows(own.chance_in_the_trial())
        self.assertEqual(json.loads(json.dumps(shown)), self.FOUND["the_trial"])
        cells = own.combinations()
        self.assertEqual([f"{100 * some.mean(dtype=float):.1f}" for some in (cells[:, :5, :5], cells[:, 5:, 5:], cells)], ["42.0", "33.3", "39.7"])
        self.assertIn(f"| {100 * shown['foretold']:.1f}% |", page("research-log.md"))

    def test_the_trial_by_hand(self) -> None:
        """24 overlapping runs, five fresh runs alone of either agent, and all 25 combinations of these."""
        shown, chance = self.FOUND["the_trial"], self.FOUND["chance_in_the_trial"]
        foretold = [20, 21, 25, 4, 5, 16, 2, 7, 0, 5]  # of 25, counted in the record
        wrong = [23, 20, 14, 4, 0, 21, 0, 8, 1, 12]  # of 24, from the trial's report
        gaps = [one / 24 - other / 25 for one, other in zip(wrong, foretold)]
        for found, expected in zip(shown["gaps"], gaps, strict=True):
            self.assertAlmostEqual(found, expected, places=6)
        self.assertAlmostEqual(shown["spread_seen"], stdev(gaps), places=6)
        by_chance = sqrt(chance["run"] / 24 + chance["alone"] / 5 + chance["both"] / 25)
        self.assertAlmostEqual(shown["spread_by_chance"], by_chance, places=6)
        self.assertAlmostEqual(shown["best_guess_how_far_single_pairs_are_off"] ** 2 + by_chance**2, stdev(gaps) ** 2, places=6)
        self.assertAlmostEqual(shown["interval_95"][1] - shown["gap"], 2.262157 * stdev(gaps) / sqrt(10), places=5)

    def test_both_ways_agree(self) -> None:
        for name, rows in self.FOUND["cases"].items():
            for row in rows:
                with self.subTest(name, **{what: row[what] for what in ("pairs", "runs", "off_by", "single_pairs_off_by", "shift")}):
                    self.assertEqual(row["formula"] is None, row["shift"] != own.NEVER)
                    self.assertAlmostEqual(sum(row[f"says_{what}"] for what in ("right", "wrong", "cannot_tell")), 1)
                    if row["formula"]:
                        self.assertAlmostEqual(row["says_right_over_the_pairs_alone"], row["formula"]["says_right"], delta=0.055)
                    self.assertLessEqual(row["says_right"], row["says_right_over_the_pairs_alone"])
                    if row["off_by"] == 0:
                        self.assertLess(row["says_wrong"], 0.01)
                    if row["off_by"] == own.CLOSE and row["shift"] == own.NEVER:
                        self.assertLess(max(row["says_right"], row["says_wrong"]), 0.035)

    def test_one_case_again(self) -> None:
        case = own.Case(own.shared(10, *own.AGREED), 0.03, 0.10)
        (row,) = (one for one in self.FOUND["cases"]["agreed size"] if (one["pairs"], one["off_by"], one["single_pairs_off_by"]) == (10, 0.03, 0.10))
        self.assertEqual({what: row[what] for what in row if what.startswith("says_")}, own.by_drawing(case))


def percent(share: float) -> str:
    return "over 99%" if share > 0.99 else f"{100 * share:.0f}%"


class PageTests(unittest.TestCase):
    """Every number on the pages comes from the record."""

    CASES, TRIAL = RecordTests.FOUND["cases"], RecordTests.FOUND["the_trial"]
    PROGRAM = page("order-study-program.md").partition("\n### How large the test of the new forecast has to be\n")[2].partition("\n### ")[0]

    def share(self, group: str, what: str = "says_right", **case: Any) -> str:
        (row,) = (row for row in self.CASES[group] if all(row[name] == value for name, value in case.items()))
        return percent(row[what])

    def test_the_draft_of_new_rules(self) -> None:
        rules, words = page("order-study-rules-draft.md"), {0.0: "Not at all", 0.05: "About 5 points", 0.10: "About 10 points", 0.15: "About 15 points"}
        for pairs, (spread, off) in product((10, 20), words.items()):
            shares = [self.share("agreed size", pairs=pairs, off_by=gap, single_pairs_off_by=spread) for gap in own.GAPS]
            self.assertIn(f"    | {pairs} | {off} | {' | '.join(shares)} |\n", rules)
        self.assertIn(f"off by about {100 * self.TRIAL['best_guess_how_far_single_pairs_are_off']:.0f} points at the best guess", rules)

    def test_the_other_sizes(self) -> None:
        columns = [(10, 0.0), (10, 0.05), (10, 0.10), (10, 0.15), (20, 0.10)]
        for runs, alone in own.BUDGETS:
            shares = [self.share("other sizes", **own.shared(pairs, runs, alone)._asdict(), off_by=0.0, single_pairs_off_by=spread) for pairs, spread in columns]
            size = f"{runs:,} and {alone:,}"
            self.assertIn(f"| {f'**{size}, as agreed**' if (runs, alone) == own.AGREED else size} | {' | '.join(shares)} |\n", self.PROGRAM)

    def test_the_trial(self) -> None:
        trials = self.TRIAL["made_up_trials_if_single_pairs_are_off_by"]
        self.assertIn(f"differ by {100 * self.TRIAL['spread_seen']:.1f} points from pair to pair, and chance alone would make it {100 * self.TRIAL['spread_by_chance']:.1f}.", self.PROGRAM)
        self.assertIn(f"pairs are off by about {100 * self.TRIAL['best_guess_how_far_single_pairs_are_off']:.0f} points. But if no pair were off, {percent(trials['0']['at_least_this_spread'])} of such trials", self.PROGRAM)
        self.assertIn(f"off by 20 points, {percent(trials['20']['at_most_this_spread'])} would look like this or better", self.PROGRAM)

    def test_shifts(self) -> None:
        def both(shift: str, gap: float, what: str = "says_right") -> list[str]:
            return [self.share("something shifts all pairs", what, pairs=pairs, shift=shift, off_by=gap) for pairs in (10, 20)]

        once, new, usual, alone = both(own.ONCE, 0.10), both(own.EACH, 0.10), both(own.EACH, 0.10, "says_right_over_the_pairs_alone"), "says_right_over_the_pairs_alone"
        self.assertIn(f"With a new shift in each of the ten sessions, a forecast that is off by 10 points passes in {new[0]} of studies with 10 pairs and in {new[1]} with 20. Over the pairs alone it would be {usual[0]} and {usual[1]}.", self.PROGRAM)
        right, before = both(own.EACH, 0.0), both(own.EACH, 0.0, alone)
        self.assertIn(f"a right forecast passes in {right[0]} and {right[1]} instead of {before[0]} and {before[1]}.", self.PROGRAM)
        usual, before = both(own.NEVER, 0.0), both(own.NEVER, 0.0, alone)
        self.assertIn(f"Without any shift it is {usual[0]} and {usual[1]} instead of {before[0]} and {before[1]}.", self.PROGRAM)
        self.assertIn(f"With one shift of about 5 points for the whole study, a forecast that is off by 10 points passes in {once[0]} and {once[1]}.", self.PROGRAM)


if __name__ == "__main__":
    unittest.main()

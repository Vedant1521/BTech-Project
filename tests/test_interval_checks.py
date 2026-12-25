"""The checks of the study's intervals (scripts/check_recorded_intervals.py and check_after_news.py), on worlds small enough to list."""
from __future__ import annotations

import json
import math
import random
import sys
import tempfile
import unittest
from collections import Counter
from itertools import combinations, combinations_with_replacement, product
from pathlib import Path
from statistics import fmean
from typing import Any
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
for folder in ("src", "scripts"):
    if str(REPO_ROOT / folder) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / folder))

from workflow_specs.original_tools import BENCHMARKS

try:
    import check_after_news as after
    import numpy as np
    import check_recorded_intervals as check
    import size_forecast_test as sizing
    from order_study.databases import database
    from study_recorded_runs import mean_of, with_interval

    MISSING = "" if (BENCHMARKS / "WorkBench").is_dir() else "the benchmarks are not downloaded"
except ImportError as problem:
    MISSING = f"the benchmark packages are not installed ({problem})"

NAMES = ["a", "b", "c"]
# Between two templates: how many pairs of tasks, and how many of them go wrong. Template b has one task only.
CELLS = {
    ("a", "a"): {"right_alone": 3.0, "at_risk": 1.0}, ("a", "b"): {"right_alone": 3.0, "at_risk": 2.0}, ("a", "c"): {"right_alone": 6.0},
    ("b", "c"): {"right_alone": 2.0, "at_risk": 0.5}, ("c", "c"): {"right_alone": 1.0, "at_risk": 1.0},
}


@unittest.skipIf(MISSING, MISSING)
class WorldTests(unittest.TestCase):
    def test_the_truth_is_the_average_over_all_worlds(self) -> None:
        for what in ("right_alone", "at_risk"):
            every = [check.sums_of(CELLS, list(drawn), [what]).all[what] for drawn in product(NAMES, repeat=3)]
            self.assertAlmostEqual(check.truth(CELLS, NAMES, what), fmean(every))
        # by hand for the pairs at risk: 3 meetings of two places, each (2·1 + 2·2 + 2·0.5 + 2·1) / 9, and inside every template once
        self.assertAlmostEqual(check.truth(CELLS, NAMES, "at_risk"), 3 * (2 + 4 + 1 + 2) / 9 + 2)

    def test_a_template_that_is_drawn_twice_meets_its_copy(self) -> None:
        # `a` has three tasks, so 3 pairs inside each copy. Between the copies there are 3 · 3 pairs, but the 3 pairs of a task with its own copy do not count.
        sums = check.sums_of(CELLS, ["a", "a"], ["right_alone"])
        self.assertEqual(sums.all["right_alone"], 3 + 3 + 2 * 3)

    def test_every_template_once_gives_the_sums_of_the_study(self) -> None:
        sums = check.sums_of(CELLS, NAMES, ["right_alone", "at_risk"])
        self.assertEqual((sums.all["at_risk"], sums.all["right_alone"]), (4.5, 15))
        self.assertEqual(sums.ratio("at_risk", "right_alone", "0"), 1.5 / 3)  # without `a`

    def test_both_intervals_by_hand(self) -> None:
        values = {"": 0.3, "0": 0.5, "1": 0.2, "2": 0.4}
        usual = with_interval(values.__getitem__, ["0", "1", "2"])["interval_95"]
        wide = 4.302653 * math.sqrt(2 / 3 * ((0.5 - 1.1 / 3) ** 2 + (0.2 - 1.1 / 3) ** 2 + (0.4 - 1.1 / 3) ** 2))  # 4.302653 is the t quantile for 2
        self.assertAlmostEqual(usual[0], max(0.0, 0.3 - wide), places=5)
        self.assertAlmostEqual(usual[1], min(1.0, 0.3 + wide), places=5)
        logs = [math.log(value) for value in (0.5, 0.2, 0.4)]
        wide = 4.302653 * math.sqrt(2 / 3 * sum((one - fmean(logs)) ** 2 for one in logs))
        found = check.on_a_log_scale(values.__getitem__, ["0", "1", "2"])
        assert found
        self.assertAlmostEqual(found[0], 0.3 * math.exp(-wide), places=5)
        self.assertEqual(found[1], 1.0)
        self.assertIsNone(check.on_a_log_scale({"": 0.3, "0": 0.0, "1": 0.2, "2": 0.4}.__getitem__, ["0", "1", "2"]))

    def test_a_rounding_error_is_not_an_error(self) -> None:
        for almost in (0.0, 1e-18):  # all errors come from the template that is left out
            values = {"": 0.1, "0": almost, "1": 0.1, "2": 0.15}
            self.assertIsNone(check.on_a_log_scale(values.__getitem__, ["0", "1", "2"]))
            self.assertIsNone(check.ends(0.1, np.array([almost, 0.1, 0.15]))["log"])
            self.assertIsNotNone(check.ends(0.1, np.array([almost, 0.1, 0.15]))["usual"])

    def test_worlds_count_what_the_study_would_report(self) -> None:
        """The same counts, written once more with the sums and intervals of the study itself."""
        rng = random.Random(5)
        cells: dict[str, Any] = {
            model: {pair: {what: float(rng.randrange(1, 9)) for what in check.SUMS if rng.random() < 0.8} for pair in combinations_with_replacement(NAMES, 2)} for model in ("one", "another", "a third")
        }
        for pair in cells["a third"]:
            cells["a third"][pair].pop("at_risk", None)  # so it has no chance in a pair at risk
        cells["a third"]["a", "a"]["at_risk"] = 1.0
        found, held, worlds = check.worlds(check.WorldJob(cells, NAMES, 0, 40)), Counter(), 40  # type: ignore[var-annotated]
        for measure, (what, per) in check.MEASURES.items():
            true = {model: check.truth(some, NAMES, what) / check.truth(some, NAMES, per) for model, some in cells.items()}
            for world in range(worlds):
                rng = random.Random(f"{check.SEED}/world/{world}")
                drawn = [rng.choice(NAMES) for _ in NAMES]
                tables = {model: check.sums_of(some, drawn, check.SUMS) for model, some in cells.items()}
                for label, models in (("average", list(tables)), *(("single", [model]) for model in tables)):
                    estimate, right = mean_of([tables[model] for model in models], what, per), fmean(true[model] for model in models)
                    usual, log = with_interval(estimate, ["0", "1", "2"])["interval_95"], check.on_a_log_scale(estimate, ["0", "1", "2"])
                    held[f"{label}/{measure}/usual"] += check.holds(usual, right)
                    held[f"{label}/{measure}/log"] += check.holds(log, right)
                    held[f"{label}/{measure}/usual, truth above"] += usual is not None and right > usual[1]
        self.assertEqual({what: n for what, n in found.items() if n}, {what: n for what, n in held.items() if n})
        self.assertTrue(0 < held["average/at_risk/usual"] < worlds)


@unittest.skipIf(MISSING, MISSING)
class RateTests(unittest.TestCase):
    """Ten pairs with news. The truth is known, because every run with news is listed."""

    def test_the_rate_is_right_on_average(self) -> None:
        source = database("workbench")
        tasks = [f"calendar-{n}" for n in range(0, 60, 10)]  # six templates
        pairs = list(combinations(tasks, 2))
        rows = [
            {"database": "workbench", "tasks": list(pair), "error": n / 1000, "news": (n % 5 + 1) / after.TIMED_RUNS, "wrong": [k == n % 3 for k in range(n % 5 + 1)]}
            for n, pair in enumerate(pairs)
        ]
        for row in rows:
            row |= {"ways": 1, "with_news": [[0, 0, len(row["wrong"])]]}
        self.assertTrue(all(frozenset(pair) not in source.same_job for pair in pairs))
        found = after.draws(after.DrawingJob("workbench", {"tasks": {"workbench": tasks}, "pairs": rows}, 31, 400))
        before, wrong = fmean(n / 1000 for n in range(15)), sum(sum(row["wrong"]) for row in rows) / after.TIMED_RUNS / 15
        self.assertAlmostEqual(found["true_rate"], before + wrong)
        self.assertLess(abs(found["average"] - before - wrong), 4 * found["standard_error_of_the_average"])
        self.assertEqual(found["intervals_that_hold_the_truth"], 1)  # six templates give wide intervals
        with mock.patch.object(after, "with_live_part", lambda *_all: {"all_errors": {"value": 0.0, "interval_95": [0.0, 0.0]}}):
            self.assertEqual(after.draws(after.DrawingJob("workbench", {"tasks": {"workbench": tasks}, "pairs": rows}, 31, 10))["intervals_that_hold_the_truth"], 0)
        self.assertLess(found["standard_deviation"], 1.1 * found["standard_deviation_by_formula"])  # the draws are spread evenly, so it can be smaller


@unittest.skipIf(MISSING, MISSING)
class ForecastTestSizeTests(unittest.TestCase):
    def test_by_hand(self) -> None:
        # (0.2 + 0.05) / 25 + 0.05 / 5 = 0.02, for 20 pairs 0.001. The t quantile for 19 is 2.093024.
        found = sizing.size(0.2, 0.05, sets=5, runs=25)
        self.assertAlmostEqual(found["margin_95"], 2.093024 * math.sqrt(0.001), places=6)
        # The interval lies within 10 points if the difference is at most 0.0338 = 1.0693 standard errors away. That happens in 71.5% of cases.
        self.assertAlmostEqual(found["says_right_if_it_is_right"], 0.7151, places=3)
        self.assertEqual(sizing.size(0.2, 0.05, sets=1, runs=1)["says_right_if_it_is_right"], 0)

    def test_which_pairs_count(self) -> None:
        def row(task: str, errors: int | None, why: str = "an agent does not do its task alone") -> dict[str, Any]:
            return {"group": "risky", "tasks": [task, "x"], **({"left_out": why} if errors is None else {"errors_without_news": errors, "runs": 200})}

        rows = [row("a", 50), row("a", None), row("a", 100), *[row("never", 0)] * 3, row("short", 9), row("short", 9), row("short", None, "a reply is missing")]
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "made-up.json").write_text(json.dumps({"reply_sets": rows}))
            self.assertEqual(sizing.forecasts((f"{folder}/made-up.json",)), [[0.25, 0.0, 0.5]])


if __name__ == "__main__":
    unittest.main()

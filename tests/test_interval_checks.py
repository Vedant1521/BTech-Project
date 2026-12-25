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
from statistics import NormalDist, fmean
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
    from study_after_news import Sums, to_report, with_live_part
    from study_together import gap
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
        with mock.patch.object(after, "with_live_part", lambda *_all: {"all_errors": {"value": 0.0, "interval_95_to_report": [0.0, 0.0]}}):
            self.assertEqual(after.draws(after.DrawingJob("workbench", {"tasks": {"workbench": tasks}, "pairs": rows}, 31, 10))["intervals_that_hold_the_truth"], 0)
        self.assertLess(found["standard_deviation"], 1.1 * found["standard_deviation_by_formula"])  # the draws are spread evenly, so it can be smaller


@unittest.skipIf(MISSING, MISSING)
class RateIntervalTests(unittest.TestCase):
    """The worlds are worked out with arrays. Here the study's own functions do the same with a list of runs."""

    PLACES = ("0", "1", "2")

    @staticmethod
    def cells(rng: random.Random) -> dict[str, Any]:
        found: dict[str, Any] = {}
        for pair in combinations_with_replacement(NAMES, 2):
            news = rng.choice((0.0, 0.5, 1.0, 2.0))
            found[pair] = {"pairs": float(rng.randrange(4, 9)), "error": rng.choice((0.0, 0.0, 0.3, 1.0)), "news": news, "wrong": news * rng.choice((0.0, 0.0, 0.4, 1.0))}
        return found

    def by_the_study(self, cells: Any, drawn: list[str], went_on: Any, wrong: Any) -> dict[str, Any]:
        sums = check.sums_of(cells, drawn, ("pairs", "error", "news"))
        rows = [
            {"kind": "news", "tasks": (str(one), str(other)), "error": n < wrong[one, other], "double_booking": False, "only_by_overlap": False}
            for one, other in combinations_with_replacement(range(len(drawn)), 2) for n in range(went_on[one, other])
        ]
        return with_live_part(mock.Mock(kinds={}), sums, rows)

    def test_the_arrays_say_what_the_study_would_report(self) -> None:
        rng, kinds = random.Random(3), Counter()  # type: ignore[var-annotated]
        for world in range(150):
            cells, drawn = self.cells(rng), [rng.choice(NAMES) for _ in NAMES]
            grid = check.Tables({"one": cells}, NAMES, after.SUMS).grid([NAMES.index(one) for one in drawn])[0]
            went_on, wrong = after.draw_live_runs(grid, 12, np.random.default_rng(world))
            if not went_on.any():
                continue
            self.assertEqual(went_on.sum(), 12)
            found, study = after.shares(grid, went_on, wrong), self.by_the_study(cells, drawn, went_on, wrong)
            study["at_most"] = study["all_errors"]["at_most"]
            for name in ("errors_without_news", "news", "all_errors", "at_most"):
                measure, ours = name, check.ends(*found[name])
                self.assertAlmostEqual(found[measure][0], study[name]["value"])
                for kind, theirs in (("usual", study[name]["interval_95"]), ("log", study[name]["interval_95_on_a_log_scale"])):
                    kinds[measure, kind, theirs is None] += 1
                    self.assertEqual(ours[kind] is None, theirs is None, (world, measure, kind))
                    if theirs is not None:
                        np.testing.assert_allclose(ours[kind], theirs, atol=1e-9)
            report = to_report(check.ends(*found["all_errors"])["log"], check.ends(*found["at_most"])["log"], bool(wrong.any()))
            self.assertEqual(report is None, study["all_errors"]["interval_95_to_report"] is None)
            if report:
                np.testing.assert_allclose(report, study["all_errors"]["interval_95_to_report"], atol=1e-9)
        self.assertTrue(all(kinds["all_errors", "log", none] > 10 for none in (True, False)), kinds)

    def test_the_draw_follows_the_news_and_its_chance_of_an_error(self) -> None:
        cells = {("a", "a"): {"pairs": 1.0}, ("a", "b"): {"pairs": 1.0, "news": 3.0, "wrong": 3.0}, ("b", "b"): {"pairs": 1.0, "news": 1.0}, ("a", "c"): {"pairs": 1.0}}
        grid = check.Tables({"one": cells}, NAMES, after.SUMS).grid([0, 1, 2])[0]
        went_on, wrong = after.draw_live_runs(grid, 40_000, np.random.default_rng(1))
        self.assertAlmostEqual(went_on[0, 1] / 40_000, 0.75, delta=0.01)
        self.assertEqual((went_on[0, 1] + went_on[1, 1], wrong[0, 1], wrong[1, 1]), (40_000, went_on[0, 1], 0))

    def test_worlds_count_the_intervals_that_hold(self) -> None:
        cells = {"one": self.cells(random.Random(8)), "another": self.cells(random.Random(9))}
        right = {name: {what: check.truth(some, NAMES, what) for what in after.SUMS} for name, some in cells.items()}
        held: Counter[str] = Counter()
        with mock.patch.object(after, "ends", wraps=after.ends) as seen, mock.patch.object(after, "to_report", wraps=after.to_report) as reported:
            reports: list[Any] = []
            reported.side_effect = lambda *some: (reports.append(to_report(*some)), reports[-1])[1]
            found = after.worlds(after.WorldJob(cells, NAMES, 0, 60, 12))
        self.assertEqual((len(reports), seen.call_count), (120, 480))
        for n, report in enumerate(reports):  # the two take turns
            name = list(cells)[n % 2]
            true = (right[name]["error"] + right[name]["wrong"]) / right[name]["pairs"]
            held[f"{name}/all_errors/to report"] += report is not None and report[0] <= true <= report[1]
            held[f"{name}/all_errors/truth above"] += report is not None and true > report[1]
            held[f"{name}/all_errors/no interval"] += report is None
        self.assertEqual({what: found[what] for what in held}, dict(held))
        self.assertTrue(0 < held["one/all_errors/to report"] < 60)

    def test_other_agents(self) -> None:
        cells = {("a", "b"): {"pairs": 2.0, "news": 0.5, "wrong": 0.1}, ("b", "b"): {"pairs": 1.0}}
        self.assertEqual(after.as_if(cells, "goes on as recorded"), cells)
        self.assertEqual([cell["wrong"] for cell in after.as_if(cells, "1 in 20 goes wrong").values()], [0.025, 0.0])
        many = {(f"{n}", f"{m}"): {"news": 1.0, "wrong": 0.0} for n in range(40) for m in range(n, 40)}
        often = [cell["wrong"] for cell in after.as_if(many, "some templates often go wrong").values()]
        self.assertTrue(0.1 < fmean(often) < 0.3 and min(often) < 0.02 and max(often) > 0.6)

    def test_the_best_case_for_the_checks(self) -> None:
        """If two templates hold every refused error, nothing is left without one of them, and the interval begins at 0. If all hold the same, it does not."""
        for shares, begins_at_0 in (({("a", "b"): 0.6}, True), (dict.fromkeys(combinations("abcd", 2), 0.1), False)):
            sums = Sums("abcd")
            for pair in combinations("abcd", 2):
                sums.add(pair, "pairs", 1)
                sums.add(pair, "refused_in_error", shares.get(pair, 0.0))
            with mock.patch.object(after, "free_part", return_value=sums):
                found = after.if_every_refused_agent_recovered("made up", {})
            self.assertAlmostEqual(found["value"], 0.1)
            self.assertEqual(found["interval_95"][0] == 0, begins_at_0)

    def test_the_pairs_that_the_study_would_choose(self) -> None:
        """At most two of a kind and 20 in all, and none that hardly ever goes wrong."""
        def rows(kinds: str, error: float = 0.5) -> list[dict[str, Any]]:
            return [{"database": "made up", "tasks": [f"{kind}{n}", f"{kind}{n + 1}"], "error": error} for kind in kinds for n in (0, 2, 4)]

        with mock.patch.object(after, "database", return_value=mock.Mock(kind=lambda pair: tuple(task[0] for task in pair))):
            self.assertEqual([len(after.pairs_for_l2("made up", some)) for some in (rows("abc"), rows("abc", 0.04), rows("abcdefghijkl"))], [6, 0, 20])


@unittest.skipIf(MISSING, MISSING)
class ForecastTestSizeTests(unittest.TestCase):
    def test_by_hand(self) -> None:
        # (0.2 + 0.05) / 25 + 0.05 / 5 = 0.02, for 20 pairs 0.001. The t quantile for 19 is 2.093024.
        found = sizing.size(0.2, 0.05, sets=5, runs=25)
        self.assertAlmostEqual(found["margin_95"], 2.093024 * math.sqrt(0.001), places=6)
        self.assertLess(sizing.size(0.2, 0.05, sets=1, runs=1)["says_right_if_it_is_right"], 0.001)
        # With very many pairs, the standard error is as good as known. Then the difference may be 2.5 - 1.96 = 0.54 standard errors away from 0.
        self.assertAlmostEqual(sizing.recognised(0.04, 5000, 0.95), 2 * NormalDist().cdf(0.10 / 0.04 - 1.96) - 1, places=2)

    def test_it_agrees_with_made_up_studies(self) -> None:
        """The same with the verdict of the study itself, on pairs whose differences are drawn."""
        rng = random.Random(1)
        for pairs, error in ((8, 0.0256), (20, 0.0316)):
            verdicts = [gap([rng.gauss(0.5, error * math.sqrt(pairs)) for _ in range(pairs)], [0.5] * pairs) for _ in range(8000)]
            for level in (0.95, sizing.STRICT):
                self.assertAlmostEqual(fmean(one.verdict(level) == "right" for one in verdicts), sizing.recognised(error, pairs, level), delta=0.015)

    def test_which_pairs_count(self) -> None:
        def row(task: str, errors: int | None, why: str = "an agent does not do its task alone") -> dict[str, Any]:
            return {"group": "risky", "tasks": [task, "x"], **({"left_out": why} if errors is None else {"errors_without_news": errors, "runs": 200})}

        rows = [row("a", 50), row("a", None), row("a", 100), *[row("never", 0)] * 3, row("short", 9), row("short", 9), row("short", None, "a reply is missing")]
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "made-up.json").write_text(json.dumps({"reply_sets": rows}))
            self.assertEqual(sizing.forecasts((f"{folder}/made-up.json",)), [[0.25, 0.0, 0.5]])


if __name__ == "__main__":
    unittest.main()

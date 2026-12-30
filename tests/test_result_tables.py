"""The tables of the study's results (scripts/result_tables.py), the invented studies that fill them today, and the page for the team."""
from __future__ import annotations

import json
import re
import sys
import unittest
from math import sqrt
from pathlib import Path
from statistics import fmean, stdev
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import made_up_results as made_up
import size_one_guess as one_guess
from result_tables import ONLY_ALONE, Row, against_a_filter, beside, checks_help, counted_otherwise, do_checks_help, forecast_is, how_often, is_it_right, tables
from study_together import gap

ROWS = made_up.every_study()
STUDIES = {row.label[0]: row.stages for row in ROWS}
PAIRS = 483 * 482 / 2  # 69 templates with seven tasks each that an agent does alone
NEWS = 14 * 49 * 0.93 / PAIRS  # 14 pairs of templates with 7 x 7 pairs of tasks
AT_RISK = 5.70 / PAIRS  # the sum of the 20 forecasts


def of(name: str, stage: str, which: str = "summary") -> dict[str, Any]:
    return STUDIES[name][stage][which][made_up.NAME]


def cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip("| ").split(" | ")]


class InventedStudyTests(unittest.TestCase):
    """Worked out by hand from the assumptions."""

    def test_how_often(self) -> None:
        found = of("A", "continue")
        self.assertEqual(found["pairs"], PAIRS)
        self.assertAlmostEqual(found["damage_after_news"]["value"], NEWS * 20 / 1000)
        self.assertAlmostEqual(found["damage"]["value"], NEWS * 20 / 1000 + AT_RISK * 90 / 100)
        self.assertAlmostEqual(found["all_errors"]["value"], NEWS * 25 / 1000 + AT_RISK)
        self.assertAlmostEqual(found["over_all_combinations"]["damage"]["value"], found["damage"]["value"] * PAIRS / (690 * 689 / 2))
        self.assertAlmostEqual(of("B", "continue")["damage"]["value"], NEWS * 300 / 1000 + AT_RISK * 90 / 100)
        self.assertEqual([row[4] for row in how_often(ROWS).rows][-2:], ["20 of 1,000", f"0 of 1,000 (below {100 * (1 - 0.05 ** (1 / 1000)):.1f}%)"])
        self.assertEqual(counted_otherwise(ROWS).rows[0][1], f"{1e5 * AT_RISK:.1f} / {1e5 * AT_RISK / 2:.1f} / {1e5 * AT_RISK / 4:.1f}")

    def test_nothing_after_news_is_not_never(self) -> None:
        """Rule 17: 1,000 runs without damage still allow 0.3%."""
        found = of("G", "continue")
        self.assertEqual((found["damage_after_news"]["value"], found["damage_among_them"]), (0, 0))
        self.assertGreater(found["damage"]["interval_95_to_report"][1], found["damage"]["value"] + NEWS * 0.0029)
        ends = [some["interval_95_on_a_log_scale"][1] for some in (found["damage"], found["damage"]["at_most"])]
        self.assertEqual(found["damage"]["interval_95_to_report"][1], max(ends))  # here a few pairs carry all errors, and that already makes it wide

    def test_the_forecast(self) -> None:
        quantile = {20: 2.093024, 10: 2.262157}
        for name in "ABCDEF":
            with self.subTest(name):
                rows, found = STUDIES[name]["together"]["pairs"], of(name, "together")["errors"]
                off = [row["errors"] / row["runs"] - row["forecast"] for row in rows]
                margin = quantile[len(rows)] * stdev(off) / sqrt(len(rows))
                self.assertAlmostEqual(found["difference"], fmean(off))
                self.assertAlmostEqual(found["interval_95"][0], fmean(off) - margin, places=6)
                self.assertAlmostEqual(found["interval_95"][1], fmean(off) + margin, places=6)
                self.assertEqual(sum(row["runs"] for row in rows), 1000)
                self.assertLess(abs(found["difference"] - {"C": 0.0, "D": 0.04, "E": 0.18, "F": 0.055}.get(name, 0.01)), 0.006)  # what we assumed, but for whole runs

    def test_the_checks(self) -> None:
        refused, needless = 0.85 * AT_RISK, 2 * 49 * 0.75 / PAIRS
        for name, news, better, worse in (("A", (1, 2), 88, 3), ("B", (1, 30), 88, 3), ("F", (6, 2), 70, 5)):
            with self.subTest(name):
                self.assertAlmostEqual(of(name, "checks")["difference"]["value"], NEWS * (news[0] - news[1]) / 1000 - refused * better / 100 + needless * worse / 500)
        self.assertAlmostEqual(of("A", "checks")["needless_refusals"]["value"], needless + NEWS * 80 / 1000 + refused * 10 / 100)

    def test_turns_and_pairs_without_risk(self) -> None:
        turns = of("A", "together", "summary_of_turns")["wrong"]
        self.assertAlmostEqual(turns["in_turn"], (17 * 3 + 3 * 33) / (20 * 60))  # three pairs book twice in every second turn
        self.assertAlmostEqual(turns["when_overlapping"], of("A", "together")["errors"]["in_overlapping_runs"] + 2 / 50)
        self.assertEqual([of(name, "together", "summary_without_risk")["errors"] for name in "ABCDEF"], [0, 4, 0, 0, 9, 0])

    def test_against_a_filter(self) -> None:
        found = {name: of(name, "together", "summary_against_a_filter") for name in "ABCDEF"}
        self.assertEqual({one["the_forecast_is"] for one in found.values()}, {"ahead"})  # as soon as pairs without a foretold error hardly go wrong
        rest, together = 450 / 470, of("E", "together")
        self.assertAlmostEqual(found["E"]["ahead_by"], rest * (together["errors"]["in_overlapping_runs"] - 9 / 100))

    def test_no_task_twice(self) -> None:
        pairs = made_up.pairs_at_risk(20)
        self.assertEqual(len({task for pair in pairs for task in pair}), 40)
        kinds = [made_up.DATABASE.kind(pair) for pair in pairs]
        self.assertEqual({kinds.count(kind) for kind in kinds}, {2})
        rows = [tuple(sorted(row["tasks"])) for row in made_up.forecast_of(made_up.OUTCOMES[0])["pairs"]]
        self.assertEqual(len(set(rows)), len(rows))


class TableTests(unittest.TestCase):
    ROWS = [Row(name, made_up.NAME, study) for name, study in STUDIES.items()]

    def test_what_the_tests_say(self) -> None:
        """Each outcome shows what it was made for."""
        forecast, checks = ({row[0]: row[column] for row in table.rows} for table, column in ((is_it_right(self.ROWS), 6), (do_checks_help(self.ROWS), 4)))
        self.assertEqual(forecast, {
            "A": "right", "B": "right", "C": "right", "D": "cannot tell", "E": "wrong", "F": "right, but not together with the other test", "G": "not tested",
        })
        self.assertEqual(checks, {
            "A": "they help", "B": "they help", "C": "they help", "D": "they help, but not together with the other test", "E": "they help", "F": "cannot tell", "G": "cannot tell",
        })
        against = {row[0]: row[7].split(" (")[0] for row in is_it_right(self.ROWS).rows}
        self.assertEqual(against, {"A": "better", "B": "better", "C": "worse", "D": "cannot tell", "E": "cannot tell", "F": "cannot tell", "G": "–"})

    def test_each_statement_needs_its_own_place_in_the_shared_error_rate(self) -> None:
        for right, change, verdict in ((True, False, "they help"), (False, True, "they help"), (True, False, "they do harm"), (False, True, "they do harm")):
            holds = {"the forecast is right": right, "the checks change something": change}
            row = Row("X", "x", {
                "together": {"summary": {"x": {"errors": {"verdict": "right"}}}}, "checks": {"summary": {"x": {"difference": {"verdict": verdict}}}}, "answers": {"answers": {"x": {"what_holds": holds}}},
            })
            self.assertEqual(forecast_is(row), "right" if right else f"right, but {ONLY_ALONE}")
            self.assertEqual(checks_help(row), verdict if change else f"{verdict}, but {ONLY_ALONE}")

    def test_every_column_shows_its_own_number(self) -> None:
        """Numbers that all differ, so that no two columns can be mixed up."""
        def about(value: float, low: float, high: float) -> dict[str, Any]:
            return {"value": value / 1e5, "interval_95_to_report": [low / 1e5, high / 1e5], "interval_95": [88e-5, 89e-5], "interval_95_on_a_log_scale": [86e-5, 87e-5]}

        stages = {
            "continue": {"summary": {"x": {
                "pairs": 12345, "damage": about(1, 2, 3), "damage_after_news": about(4, 0, 0), "errors_after_news": about(90, 0, 0), "damage_without_double_bookings": about(5, 0, 0),
                "all_errors_without_double_bookings": about(91, 0, 0), "all_errors": about(6, 0, 0), "over_all_combinations": {"damage": about(7, 0, 0), "all_errors": about(92, 0, 0)},
                "over_kinds_of_pairs": {"damage": 8e-5, "all_errors": 93e-5}, "errors_without_news": about(43, 0, 0), "with_other_times": {"random_starts": {"errors_without_news": 45e-5, "news": 0.95}, "general_times": {"errors_without_news": 44e-5, "news": 0.95}}, "damage_among_them": 9, "errors_among_them": 94, "runs_that_went_on": 1000,
            }}},
            "together": {
                "gate": {"x": "passed"},
                "summary": {"x": {
                    "pairs": 11, "runs": 1001, "errors": {"in_overlapping_runs": 0.12, "foretold": 0.13, "difference": -0.01, "interval_95": [-0.14, 0.15], "verdict": "cannot tell"},
                    "news": {"in_overlapping_runs": 0.95, "foretold": 0.96}, "counted_otherwise": {"without_double_bookings": {"difference": 0.16, "interval_95": [-0.17, 0.18]}, "where_both_do_their_task": {"difference": 0.46, "interval_95": [-0.47, 0.48]}},
                    "pairs_of_the_trial": {"errors": {"difference": 0.49, "interval_95": [-0.50, 0.51]}, "news": {"difference": 0.95}}, "other_pairs": {"errors": {"difference": 0.52, "interval_95": [-0.53, 0.54]}},
                    "brier_score": {"one_guess_for_all_pairs": {"ours_is_lower_by": 0.19, "interval_95": [0.02, 0.21]}, "with_general_times": {"ours_is_lower_by": -0.61, "interval_95": [-0.62, -0.63]}},
                }},
                "summary_without_risk": {"x": {"runs": 200, "errors": 22, "highest_chance_in_these_pairs": 0.23, "by_kind": {"share_a_record": {"pairs": 24, "pairs_with_errors": 25}, "only_news": {"pairs": 26, "pairs_with_errors": 27}}}},
                "summary_against_a_filter": {"x": {"errors_per_run": {"forecast": 0.62, "filter": 0.63}, "ahead_by": -0.64, "interval_95": [-0.65, 0.66], "the_forecast_is": "cannot tell", "share_of_the_filter_with_a_foretold_error": 0.67}},
                "summary_of_turns": {"x": {"wrong": {"in_turn": 0.28, "when_overlapping": 0.29, "more_by_the_overlap": 0.30, "interval_95": [0.31, 0.32]}, "wrong_without_double_bookings": {"in_turn": 0.99, "more_by_the_overlap": 0.55, "interval_95": [-0.56, 0.57]}}},
            },
            "checks": {"summary": {"x": {
                "errors_without_checks": 33e-5, "errors_with_checks": 34e-5, "difference": {"value": -35e-5, "interval_95": [-36e-5, 37e-5], "verdict": "cannot tell", "without_any_one_group": [-38e-5, 39e-5]},
                "new_errors": {"value": 40e-5}, "needless_refusals": {"value": 41e-5}, "more_replies": {"per_refused_run": -0.42, "per_run": 99}, "without_double_bookings": {"difference": {"value": -58e-5, "interval_95": [-59e-5, 60e-5]}},
            }}},
            "answers": {"answers": {"x": {"what_holds": {"the forecast is right": True, "the checks change something": False}}}},
        }
        self.assertEqual([table.rows for table in tables([Row("X", "x", stages)])], [
            [["X", "12,345", "1.0 (2.0 to 3.0)", "4.0", "9 of 1,000", "5.0", "6.0", "7.0", "8.0"]],
            [["X", "11 pairs, 1,001 runs", "12.0%", "13.0%", "−1.0 (−14.0 to +15.0)", "+16.0 (−17.0 to +18.0)", "cannot tell", "better (+0.190, +0.020 to +0.210)"]],
            [["X", "33.0", "34.0", "−35.0 (−36.0 to +37.0)", "cannot tell", "−38.0 to +39.0", "40.0", "41.0", "−0.4"]],
            [["X", "22 of 200", "below 23.0%", "25 of 24 and 27 of 26", "28.0%", "29.0%", "+30.0 (+31.0 to +32.0)"]],
            [["X", "62.0", "63.0", "−64.0 (−65.0 to +66.0)", "cannot tell", "67.0%"]],
            [["X", "43.0 / 44.0 / 45.0", "+46.0 (−47.0 to +48.0)", "+49.0 (−50.0 to +51.0)", "+52.0 (−53.0 to +54.0)", "worse (−0.610, −0.620 to −0.630)", "−58.0 (−59.0 to +60.0)", "+55.0 (−56.0 to +57.0)"]],
        ])

    def test_databases_without_a_judge_or_without_news(self) -> None:
        every = {"value": 2e-5, "interval_95_to_report": None}
        judged = {"pairs": 10, "all_errors": every, "errors_after_news": {"value": 1e-5}, "errors_among_them": 3, "runs_that_went_on": 200, "over_all_combinations": {"all_errors": every}, "over_kinds_of_pairs": {"all_errors": 4e-5}}
        silent = {"pairs": 10, "errors_without_news": {"value": 0.0, "interval_95_on_a_log_scale": None}, "news": {"value": 0.0}}
        found = how_often([Row("no judge", "x", {"continue": {"summary": {"x": judged}}}), Row("no news", "x", {"continue": {"summary": {"x": silent}}})])
        self.assertIn("With a star: all errors", found.about)
        self.assertNotIn("star", how_often(self.ROWS).about)
        self.assertEqual(found.rows, [
            ["no judge", "10", "2.0 (no interval) *", "1.0", "3 of 200", "–", "2.0", "2.0", "4.0"], ["no news", "10", "–", "–", "–", "–", "0.0 (no interval)", "–", "–"],
        ])

    def test_a_test_that_was_not_made(self) -> None:
        self.assertEqual(is_it_right(self.ROWS).rows[-1][1], "not passed: only 6 pairs, and 8 are needed")
        self.assertEqual((beside(self.ROWS).rows[-1][1:], against_a_filter(self.ROWS).rows[-1][1:]), (["–"] * 6, ["–"] * 5))
        self.assertEqual([cell == "–" for cell in counted_otherwise(self.ROWS).rows[-1][1:]], [False, True, True, True, True, False, True])


class PageTests(unittest.TestCase):
    TEXT = made_up.PAGE.read_text(encoding="utf-8")

    def test_the_tables_are_those_of_the_script(self) -> None:
        self.assertEqual(made_up.with_tables(self.TEXT, ROWS), self.TEXT)

    def test_nobody_can_take_them_for_results(self) -> None:
        self.assertIn("Every number in the tables on this page is invented", self.TEXT.split("\n## ")[0])
        inside = re.findall(r"<!-- invented: \w+ -->\n(.*?)<!-- end -->", self.TEXT, re.DOTALL)
        self.assertEqual(len(inside), 6)
        for table in (*inside, *made_up.every_table(ROWS).values()):
            self.assertRegex(table, r"\n\| Invented outcome \|")
        self.assertFalse([path for path in (ROOT / "runs").rglob("*invented*")])
        for folder in ("paper", "docs"):
            for path in (ROOT / folder).rglob("*"):
                if path.suffix in (".md", ".tex") and path != made_up.PAGE:
                    self.assertNotIn("| Invented outcome |", path.read_text(encoding="utf-8"), path)

    def test_the_numbers_in_the_text(self) -> None:
        said, stored = " ".join(self.TEXT.split()), json.loads((ROOT / "runs/order-study-sizing/one-guess.json").read_text(encoding="utf-8"))
        studies, trial = stored["made_up_studies"], stored["live_trial"]
        self.assertIn(f"in {studies['20']['off by 0.10']['better']:.0%} of studies with 20 pairs and in {studies['10']['off by 0.10']['better']:.0%} with ten", said)
        self.assertIn(f"lower by {trial['better_by']:.3f} (−{-trial['interval_95'][0]:.3f} to +{trial['interval_95'][1]:.3f})", said)
        self.assertGreaterEqual(min(some[one_guess.ALIKE]["the test says cannot tell"] for some in studies.values()), 0.98)
        models = json.loads((ROOT / "runs/order-study-sizing/check-test.json").read_text(encoding="utf-8"))["models"].values()
        ratios = sorted(model["refused_needlessly"] / model["refused_in_error"] for model in models)
        self.assertIn(f"In the recorded runs of {len(ratios)} models, there are {(ratios[11] + ratios[12]) / 2:.0f} needless refusals", said)
        self.assertIn(f"(median, from {ratios[0]:.0f} to {ratios[-1]:.0f}", said)
        sizes = json.loads((ROOT / "runs/order-study-sizing/check-test.json").read_text(encoding="utf-8"))["share_of_studies_over_models"]
        size = sizes[f"{made_up.STUDY.continued_runs_with_checks} + {made_up.STUDY.refused_in_error} + {made_up.STUDY.refused_needlessly}"]["two of three recover"]
        self.assertIn(f"the plain level in {size['says_they_help']['median']:.0%} of studies and the stricter one in {size['says_so_if_the_other_test_shows_nothing']['median']:.0%}", said)
        limits = [made_up.what_was_missed([{**row, "errors": int(n < errors)} for n, row in enumerate(made_up.pairs_without_risk(made_up.OUTCOMES[0]))])["highest_chance_in_these_pairs"] for errors in (4, 5)]
        self.assertTrue(limits[0] < made_up.STUDY.least_forecast < limits[1])  # question 3
        self.assertAlmostEqual(1 / of("G", "continue")["damage"]["interval_95_to_report"][1], 9000, delta=500)


class OneGuessTests(unittest.TestCase):
    def test_by_hand(self) -> None:
        found = one_guess.better_by([1, 0, 1, 0], [0.9, 0.1, 0.8, 0.2])  # the guess is 0.5
        self.assertAlmostEqual(found.value, 0.25 - (0.01 + 0.01 + 0.04 + 0.04) / 4)
        self.assertEqual(one_guess.verdict(found), "better")
        self.assertEqual(one_guess.verdict(one_guess.better_by([0.5, 0.5, 0.5, 0.5], [0.9, 0.1, 0.8, 0.2])), "worse")  # by the distance from the guess, squared
        self.assertEqual(one_guess.verdict(one_guess.better_by([1, 0, 0, 1], [0.9, 0.1, 0.9, 0.1])), "cannot tell")

    def test_the_trial_is_the_one_that_we_reported(self) -> None:
        stored = json.loads((ROOT / "runs/order-study-sizing/one-guess.json").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(json.dumps(one_guess.in_the_trial())), stored["live_trial"])
        self.assertAlmostEqual(stored["live_trial"]["foretold"], 0.42)

    def test_the_other_columns_agree_with_the_larger_simulation(self) -> None:
        """The shares of studies that say "right" also stand in the table of rule 12, from 10,000 studies."""
        rules, stored = (ROOT / "docs/order-study-rules-draft.md").read_text(encoding="utf-8"), json.loads((ROOT / "runs/order-study-sizing/one-guess.json").read_text(encoding="utf-8"))
        for pairs in ("10", "20"):
            for points in (5, 10, 15):
                (line,) = (cells(line) for line in rules.splitlines() if line.strip().startswith(f"| {pairs} | About {points} points |"))
                share = stored["made_up_studies"][pairs][f"off by {points / 100:.2f}"]["the test says right"]
                self.assertAlmostEqual(100 * share, float(line[2].rstrip("%")), delta=2)

    def test_a_forecast_that_knows_nothing(self) -> None:
        said = one_guess.in_made_up_studies(20, None, one_guess.np.random.default_rng(3))
        self.assertGreater(said["worse"], 0.99)
        self.assertEqual(gap([0.5, 0.5], [0.4, 0.6]).value, 0)


if __name__ == "__main__":
    unittest.main()

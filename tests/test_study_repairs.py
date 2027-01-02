"""The repairs of 1 January 2027 by themselves (scripts/study_repairs.py). How the study uses them is tested in test_study_together.py and test_order_study.py."""
from __future__ import annotations

import itertools
import json
import math
import random
import sys
import unittest
from collections import Counter
from fractions import Fraction
from pathlib import Path
from statistics import fmean, pvariance
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
for folder in ("src", "scripts"):
    if str(REPO_ROOT / folder) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / folder))

from run_order_study import Study
from study_after_news import NUMBERS, OTHER_TIMES, highest_chance
from study_repairs import (
    APART, CHOSEN, DRAWN, FORETOLD, LEAVE_OUT, NOT_TESTED, ONLY_NEWS, RIGHT, SAME_RECORD, TOUCHES, UNKNOWN, WRONG, Gaps, ahead, check_left_out, claims, decide, draw_groups, errors_of, group, plan_of_sessions, same_start, worth_it,
)


class SessionTests(unittest.TestCase):
    def test_every_session_does_the_same_work(self) -> None:
        for pairs in range(8, 21):
            plan = plan_of_sessions(pairs)
            self.assertEqual({(sum(one.together), sum(one.alone), sum(one.beside)) for one in plan}, {(100, 60, 20)})
            for what, every in (("together", 1000), ("alone", 600)):
                table = [getattr(one, what) for one in plan]
                cells, totals = [cell for row in table for cell in row], [sum(column) for column in zip(*table)]
                self.assertEqual(sum(totals), every)
                self.assertLessEqual(max(cells) - min(cells), 1)
                self.assertLessEqual(max(totals) - min(totals), 1)
                self.assertGreater(min(cells), 0)  # so every pair takes part in every session
            self.assertEqual([sum(column) for column in zip(*(one.beside for one in plan))], [5] * 40)
            self.assertEqual({runs for one in plan for runs in one.beside}, {0, 1})  # never twice in one session

    def test_any_other_numbers(self) -> None:
        """If the runs cannot be shared evenly, the sessions differ by one run. None is lost, and nothing is rounded up."""
        for pairs, sessions, every in ((8, 10, 1001), (9, 3, 17), (20, 7, 100), (4, 2, 8), (3, 5, 2)):
            plan = plan_of_sessions(pairs, 6, sessions, together=every, alone=3, runs_beside=1)
            work = [sum(one.together) for one in plan]
            self.assertEqual((len(plan), sum(work), sum(sum(one.alone) for one in plan), sum(sum(one.beside) for one in plan)), (sessions, every, 3, 6))
            self.assertLessEqual(max(work) - min(work), 1)

    def test_sessions_of_one_start(self) -> None:
        """The fourth session was cut off and has two machines. So it ties the first and the third one together."""
        self.assertEqual(same_start([["a"], ["b"], ["c"], ["c", "a"], [], []]), [0, 1, 0, 0, 4, 5])
        self.assertEqual(same_start([["a"], ["b"], ["a", "b"]]), [0, 0, 0])


def made_up(gap: float, by_pair: float = 0.0, by_session: float = 0.0, pairs: int = 10, sessions: int = 10) -> list[list[float]]:
    """Pairs and sessions lie on alternating sides of the gap, so all intervals can be worked out by hand."""
    return [[gap + by_pair * (-1) ** pair + by_session * (-1) ** session for pair in range(pairs)] for session in range(sessions)]


class VerdictTests(unittest.TestCase):
    ten = [*range(10)]

    def test_both_intervals_by_hand(self) -> None:
        over_pairs, over_starts = Gaps(made_up(0.02, by_pair=0.03, by_session=0.01), 0.3, self.ten).intervals(0.95)
        wide = 2.262157 / math.sqrt(10) * math.sqrt(10 / 9)  # t with 9 degrees of freedom
        for (low, high), off in ((over_pairs, 0.03), (over_starts, 0.01)):
            self.assertAlmostEqual(low, 0.02 - wide * off, 6)
            self.assertAlmostEqual(high, 0.02 + wide * off, 6)

    def test_four_answers(self) -> None:
        self.assertEqual(Gaps(made_up(0.02, 0.03, 0.01), 0.3, self.ten).says(0.95), RIGHT)
        self.assertEqual(Gaps(made_up(0.02, 0.15, 0.01), 0.3, self.ten).says(0.95), UNKNOWN)  # the pairs differ too much
        self.assertEqual(Gaps(made_up(0.02, 0.01, 0.15), 0.3, self.ten).says(0.95), UNKNOWN)  # the sessions do
        self.assertEqual(Gaps(made_up(-0.2, 0.03, 0.03), 0.3, self.ten).says(0.95), WRONG)
        self.assertEqual(Gaps(made_up(0.2, 0.03, 0.03), 0.3, self.ten).says(0.95), WRONG)
        for off in (-0.2, 0.2):  # "wrong" needs both intervals, on either side
            self.assertEqual(Gaps(made_up(off, 0.2, 0.03), 0.3, self.ten).says(0.95), UNKNOWN)
            self.assertEqual(Gaps(made_up(off, 0.03, 0.2), 0.3, self.ten).says(0.95), UNKNOWN)
        self.assertEqual(Gaps(made_up(0.0, 0.01, 0.01), 0.04, self.ten).says(0.95), NOT_TESTED)  # a forecast near 0 proves nothing
        self.assertEqual(Gaps(made_up(0.0, 0.01, 0.01, pairs=7), 0.3, self.ten).says(0.95), NOT_TESTED)
        self.assertEqual(Gaps(made_up(0.0, 0.01, 0.01), 0.3, [n // 2 for n in range(10)]).says(0.95), NOT_TESTED)  # five starts are five witnesses, not ten

    def test_two_sessions_of_one_start_count_once(self) -> None:
        cells = [[0.05 * (-1) ** (session // 2)] * 10 for session in range(10)]
        (_, ten), (_, five) = (Gaps(cells, 0.3, machine).intervals(0.95) for machine in (self.ten, [n // 2 for n in range(10)]))
        self.assertGreater(five[1] - five[0], 1.5 * (ten[1] - ten[0]))

    def test_holm_for_any_claim(self) -> None:
        """All ways in which both questions can end. A claim at 97.5% always holds at 95% as well, because its interval is the wider one."""
        ends = {"L2": (RIGHT, WRONG), "L3": ("helps", "harms")}
        cases = {name: [(NOT_TESTED, NOT_TESTED), (UNKNOWN, UNKNOWN), *((UNKNOWN, end) for end in some), *((end, end) for end in some)] for name, some in ends.items()}
        for one, other in itertools.product(*cases.values()):
            found = decide({name: claims(dict(zip((0.975, 0.95), some)).__getitem__) for name, some in (("L2", one), ("L3", other))})
            claimed = [some[0] not in (UNKNOWN, NOT_TESTED) for some in (one, other)]  # the clearer one has to hold at 97.5%
            nothing = [NOT_TESTED if some[0] == NOT_TESTED else UNKNOWN for some in (one, other)]
            self.assertEqual([*found.values()], [one[1], other[1]] if any(claimed) else nothing, (one, other))
        with self.assertRaises(ValueError):
            decide({"L2": claims(lambda _level: RIGHT)})


class LeaveOutTests(unittest.TestCase):
    def test_only_the_hours_decide(self) -> None:
        point = {"point": 1, "hours_needed": 9.0, "hours_left": 4.0}
        self.assertEqual((check_left_out([]), check_left_out([{**point, "point": n} for n in LEAVE_OUT])), (set(), {1, 2, 3, 4, 5}))
        for bad in (
            [{**point, "point": 5}], [point, {**point, "point": 3}], [point, point], [{"point": 1}], [{**point, "hours_left": 9.0}], [{**point, "hours_left": -1.0}], [{**point, "why": "L2 looks bad"}], [{"why": "no time"}],
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check_left_out(bad)


def population(rng: random.Random, size: int) -> list[dict[str, Any]]:
    return [{"tasks": tuple(rng.sample(range(12), 2)), CHOSEN: n < 4, FORETOLD: n < 9, SAME_RECORD: n % 5 == 0, TOUCHES: n % 5 < 2, ONLY_NEWS: n % 7 == 0, "chance": rng.choice((0, 0, 0.2, 0.6, 1))} for n in range(size)]


class GroupTests(unittest.TestCase):
    def test_every_pair_has_exactly_one_group(self) -> None:
        for flags in itertools.product((False, True), repeat=5):
            row = dict(zip((CHOSEN, *DRAWN), flags))
            self.assertEqual(group(row), next((name for name, flag in row.items() if flag), APART))
        rows = population(random.Random(1), 60)
        drawn = draw_groups(rows, 3, random.Random(2))
        self.assertEqual(sum(size for size, _some in drawn.values()) + sum(group(row) == APART for row in rows), len(rows))

    def test_the_chance_to_be_drawn_is_known(self) -> None:
        """Also if a group is too small, and its places go to the next ones."""
        rows = population(random.Random(3), 40)
        sizes = Counter(map(group, rows))
        self.assertLess(sizes[SAME_RECORD], 8)
        times: Counter[int] = Counter()
        for seed in range(3000):
            drawn = draw_groups(rows, 8, random.Random(seed))
            times.update(n for _size, some in drawn.values() for n in some)
        self.assertEqual(sum(len(drawn[name][1]) for name in DRAWN), min(32, sum(sizes[name] for name in DRAWN)))
        for n, row in enumerate(rows):
            size, some = drawn.get(group(row), (1, []))
            self.assertAlmostEqual(times[n] / 3000, len(some) / size, delta=0.04)

    def test_free_places_are_given_away_once(self) -> None:
        rows = [{name: True} for name, size in zip(DRAWN, (4, 12, 30, 30)) for _ in range(size)]
        drawn = draw_groups(rows, 10, random.Random(0))
        self.assertEqual([(drawn[name][0], len(drawn[name][1])) for name in DRAWN], [(4, 4), (12, 12), (30, 14), (30, 10)])  # six are free: two go to the second group and four to the third

    def test_exact_average_and_variance(self) -> None:
        """Every possible draw of two small groups and every possible result, counted in fractions. Tasks repeat, and that changes nothing."""
        def ran(rows: list[dict[str, Any]], errors: dict[int, int], some: tuple[int, ...]) -> list[dict[str, Any]]:
            return [{**rows[n], "errors": errors[n], "runs": runs} for n in some]

        rows = [{"tasks": ("a", "b"), SAME_RECORD: True}, {"tasks": ("a", "c"), SAME_RECORD: True}, {"tasks": ("a", "d"), SAME_RECORD: True}, {"tasks": ("a", "e"), ONLY_NEWS: True}, {"tasks": ("b", "c"), ONLY_NEWS: True}]
        chances, runs = [Fraction(1, 2), Fraction(0), Fraction(1), Fraction(1, 4), Fraction(3, 4)], 2
        for keeps in (lambda _row: True, lambda row: "b" in row["tasks"]):
            kept = [n for n, row in enumerate(rows) if keeps(row)]
            truth = sum(chances[n] for n in kept) / len(kept)
            values, spreads, weights = [], [], []
            for one, other in itertools.product(itertools.combinations((0, 1, 2), 2), itertools.combinations((3, 4), 2)):
                some = [*one, *other]
                for errors in itertools.product(range(runs + 1), repeat=len(some)):
                    chance = math.prod(math.comb(runs, wrong) * chances[n] ** wrong * (1 - chances[n]) ** (runs - wrong) for n, wrong in zip(some, errors))
                    if chance:
                        found = dict(zip(some, errors))
                        value, spread = errors_of(keeps, len(kept), {SAME_RECORD: (3, ran(rows, found, one)), ONLY_NEWS: (2, ran(rows, found, other))})
                        values.append(value), spreads.append(spread), weights.append(float(chance) / 3)
            self.assertAlmostEqual(sum(weights), 1)
            average = sum(value * weight for value, weight in zip(values, weights))
            self.assertAlmostEqual(average, float(truth), 9)
            self.assertAlmostEqual(sum(spread * weight for spread, weight in zip(spreads, weights)), sum(weight * (value - average) ** 2 for value, weight in zip(values, weights)), 9)

    def test_the_example_that_breaks_the_old_comparison(self) -> None:
        """The filter keeps three pairs. Foretold are 50% and 10%, but the truth is the other way round, and L2 takes the first. The old estimate put the forecast 3 points ahead. It is 10 behind."""
        rows = [{"tasks": ("a", "b"), CHOSEN: True, TOUCHES: True}, {"tasks": ("c", "d"), FORETOLD: True, TOUCHES: True}, {"tasks": ("e", "f"), TOUCHES: True}]
        drawn = {name: (size, [{**rows[n], "errors": (10, 50, 0)[n], "runs": 100} for n in some]) for name, (size, some) in draw_groups(rows, 1, random.Random(0)).items()}
        value, (low, high) = ahead(lambda row: row.get(TOUCHES, False), 3, drawn)
        self.assertAlmostEqual(value, 0.1 - (0.1 + 0.5 + 0) / 3)
        self.assertTrue(low < -0.1 < high)

    def test_the_interval_holds_the_truth(self) -> None:
        held, off = [], []
        for seed in range(400):
            rng = random.Random(seed)
            rows = population(random.Random(seed % 8), 200)
            for row in rows:
                row["chance"] *= 1 if row[FORETOLD] or row[SAME_RECORD] else 0.2
            drawn = {
                name: (size, [{**rows[n], "errors": sum(rng.random() < rows[n]["chance"] for _ in range(runs)), "runs": runs} for n in some])
                for name, (size, some) in draw_groups(rows, 10, rng).items() for runs in (50 if name == CHOSEN else 5,)
            }
            truth = fmean(row["chance"] for row in rows if row[CHOSEN]) - fmean(row["chance"] for row in rows if row[TOUCHES])
            value, (low, high) = ahead(lambda row: row[TOUCHES], sum(row[TOUCHES] for row in rows), drawn)
            held.append(low <= truth <= high)
            off.append(value - truth)
        self.assertLess(abs(fmean(off)), 4 * math.sqrt(pvariance(off) / len(off)))
        self.assertGreater(fmean(held), 0.88)


class CostTests(unittest.TestCase):
    def test_nothing_is_hidden_in_one_score(self) -> None:
        found = worth_it(prevented=40e-5, caused=10e-5, needless=300e-5, replies=900e-5, can_matter=2000e-5, changes=6)
        self.assertEqual({what: round(value, 6) for what, value in found["per_100_000_runs"].items()}, {"damage prevented": 40, "damage caused": 10, "needless refusals": 300, "more replies": 900})
        self.assertEqual({what: round(value, 6) for what, value in found["per_100_runs_in_which_the_order_can_matter"].items()}, {"damage prevented": 2, "damage caused": 0.5, "needless refusals": 15, "more replies": 45})
        self.assertAlmostEqual(found["one_damage_must_be_worth_so_many_replies"], 30)
        self.assertEqual((found["changes_to_check_per_run"], found["more_seconds_per_run_if_a_check_takes"]), (6, {"0": 0, "0.5": 3, "2": 12}))
        self.assertIsNone(worth_it(1e-5, 1e-5, 0, 5e-5, 1e-3, 1)["one_damage_must_be_worth_so_many_replies"])  # no gain, so no price is right
        self.assertIsNone(worth_it(0, 0, 0, 0, 0, 1)["per_100_runs_in_which_the_order_can_matter"])


class PageTests(unittest.TestCase):
    """What the draft of the rules says about the points accepted on 1 January."""

    RULES = (REPO_ROOT / "docs/order-study-rules-draft.md").read_text(encoding="utf-8")

    def record(self, name: str) -> Any:
        return json.loads((REPO_ROOT / "runs/order-study-sizing" / f"{name}.json").read_text(encoding="utf-8"))

    def test_the_program_does_what_was_accepted(self) -> None:
        study = Study(by_group=False, booking_apart=True, most_requests=100)
        self.assertEqual((study.sessions, study.fewest_starts, study.pairs_of_each_group, study.runs_beside, study.runs_again), (10, 8, 10, 5, 300))
        self.assertEqual((study.another_number_then_calls, study.another_number_at_the_end), (100, 330))
        self.assertEqual((study.news_runs_also_in_turn, study.runs_with_news_only_in_a_turn, study.runs_after_a_failure_alone), (500, 500, 500))
        self.assertEqual(OTHER_TIMES, (-5.0, -3.0, -1.5, 1.5, 3.0, 5.0))
        for words in ("**ten sessions, each on a machine that is started for it.**", "fewer than 8 pairs or 8 machine starts", "40 pairs that are not in L2, 5 overlapping runs each", "ten of each", "300 of the overlapping runs", "30 per session", "took 1.5, 3 or 5 seconds longer, or shorter", "100 in which the agent still has something to do and 330"):
            self.assertIn(words, self.RULES)

    def test_how_many_runs_with_another_number(self) -> None:
        for (calls, ends), words in {(150, 150): "150 and 150, as accepted on 1 January", (100, 330): "100 and 330, as chosen on 2 January"}.items():
            said = []
            for some in self.record("changed-numbers")["runs_in_100_000"].values():
                goes_on = some["overlapping, only another number, and a call follows"]
                said.append(math.hypot(goes_on * highest_chance(0, calls), (some["overlapping, only another number"] - goes_on) * highest_chance(0, ends)))
            self.assertIn(f"| {words} | " + " | ".join(f"{one:.1f}" for one in said) + " |", self.RULES)

    def test_what_the_runs_with_another_number_cost(self) -> None:
        costs = [[one["requests_per_run_with_another_number"][kind] for kind in NUMBERS] for one in self.record("checks-after-news")["models"].values()]
        self.assertEqual({at_the_end for _then_calls, at_the_end in costs}, {1.0})
        before, now = ([round(then_calls * calls + at_the_end * ends) for then_calls, at_the_end in costs] for calls, ends in ((150, 150), (100, 330)))
        more = [new - old for old, new in zip(before, now)]
        for page in (self.RULES, (REPO_ROOT / "docs/implementation-report-january.md").read_text(encoding="utf-8")):
            for words in (f"{min(now)} to {max(now)}", f"{min(before)} to {max(before)}", f"{min(more)} to {max(more)}"):
                self.assertIn(words, page)
        self.assertIn(f"{round(min(now), -1)} to {round(max(now), -1)}, and", self.RULES)
        self.assertLess(max(now), 700)

    def test_why_ten_sessions(self) -> None:
        rows = {(row["pairs"], row["shift"], row["starts"], row["off"]): row["says_right"] for row in self.record("repairs")["forecast_test"]}

        def both(starts: str, off: float, which: str) -> list[float]:
            return sorted(100 * rows[pairs, 0.05, starts, off][which] for pairs in (10, 20))

        low, high = both("five", 0.1, "pairs only (the rule now)")
        self.assertIn(f"passes in {low:.0f}% to {high:.0f}% of studies", self.RULES)
        low, high = both("ten", 0.1, "pairs and machine starts")
        self.assertIn(f"it is {low:.1f}% to {high:.1f}%", self.RULES)
        self.assertIn(f"a right forecast is still found in {both('ten', 0.0, 'pairs and machine starts')[0]:.0f}%", self.RULES)
        low, high = both("five", 0.1, "pairs and sessions")
        self.assertIn(f"still errs in {low:.1f}% to {high:.1f}%", self.RULES)
        self.assertIn(f"finds a right forecast in only {both('five', 0.0, 'pairs and machine starts')[0]:.0f}%", self.RULES)

    def test_what_the_checks_after_news_cost(self) -> None:
        found = self.record("checks-after-news")
        models = found["models"].values()
        acts = [one["runs_in_which_the_other_agent_still_acts_after_a_reply_to_news"] for one in models]
        other, both = [max(one["runs_in_another_order"].values()) for one in models], [one["requests_for_other_times"] + one["requests_for_going_on_again"] for one in models]
        self.assertEqual((found["runs"], found["runs_again"], len(models)), (1000, Study.runs_again, 4))
        said = f"{min(acts)} to {max(acts)} of 1,000 runs"
        for words in (said, f"in at most {max(other) / 10:.1f}% of these runs", f"{round(min(both), -1)} to {round(max(both), -1)} for A7"):
            self.assertIn(words, self.RULES)
        self.assertIn(said, (REPO_ROOT / "docs/order-theory.md").read_text(encoding="utf-8"))
        times = [one["requests_for_other_times"] for one in models]
        self.assertIn(f"{min(times)} to {max(times)} requests in all", (REPO_ROOT / "docs/order-study-program.md").read_text(encoding="utf-8"))

    def test_no_error_seen(self) -> None:
        self.assertIn(f"at most {100 * highest_chance(0, 150):.1f}% of the runs *of these 30 pairs*", self.RULES)
        self.assertIn(f"up to {100 * highest_chance(0, 30):.0f}% of them could still show an error", self.RULES)
        self.assertIn(f"at most {100 * highest_chance(0, 150):.1f}% of the runs of 30 calm pairs, and not {100 * highest_chance(0, 200):.1f}% of 40", self.RULES)


if __name__ == "__main__":
    unittest.main()

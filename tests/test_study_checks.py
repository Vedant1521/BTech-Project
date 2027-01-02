"""Step 4.16, rule 9: the same runs with tools that refuse outdated changes, on a made-up store whose chances can be worked out by hand."""
from __future__ import annotations

import importlib.util
import json
import math
import sys
import tempfile
import unittest
from collections import Counter, defaultdict
from dataclasses import replace
from fractions import Fraction
from itertools import combinations, product
from pathlib import Path
from statistics import fmean
from typing import Any, NamedTuple
from unittest import mock

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
for folder in ("src", "scripts", "tests"):
    if str(REPO_ROOT / folder) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / folder))

import run_order_study
from live_agents.k1 import Limits
from order_study.measures import chance_by_luck
from order_study.practice import stand_in
from run_order_study import Context, Study, follow_stage
from study_after_news import GO_ON, Draw, agents_of, foretell, judge_of, timing_of
from study_checks import CheckedOrders, Difference, Kind, both_ways, difference, what_checks_change, without_one_group
from study_orders import StudyOrders, Timing, run_alone, search, timed_steps
from study_recorded_runs import Sums
from test_study_after_news import NAME, PAIRS, SEED, SETS, STORE, TIMINGS, ByHand, SetTimes, by_kind, ends_of_the_turns, every_way, model, outcome, want_of
from workflow_specs.write_checks import REFUSALS


class BothWays(NamedTuple):
    wrong_without: bool
    wrong_with: bool
    refusals: int
    replies_without: int
    replies_with: int


def by_hand(tasks: tuple[str, str], timing: Timing) -> list[tuple[Fraction, BothWays]]:
    """Everything that can happen to one run if it is followed both ways, with its chance. An agent that hears the same decides the same."""
    wants = tuple(map(want_of, tasks))
    right, found = ends_of_the_turns(wants), []
    for chance, (plain, checked) in every_way(lambda bad: tuple(outcome(wants, timing, bad, checks) for checks in (False, True))):
        found.append((chance, BothWays(plain.number not in right, checked.number not in right, checked.refused, plain.replies, checked.replies)))
    return found


COSTS = {  # what each of them says about one run
    "new_errors": lambda run: run.wrong_with and not run.wrong_without, "needless_refusals": lambda run: run.refusals > 0 and not run.wrong_without,
    "refused": lambda run: run.refusals > 0, "more_replies": lambda run: run.replies_with - run.replies_without,
}
KINDS = ("add-5-apples", "add-7-apples"), ("add-5-apples", "set-3-apples")  # together they have all three kinds of runs


def silent_errors(damage: int, twice: int = 0) -> list[dict[str, Any]]:
    """Ten errors without news, as question L1 draws them. The first ones are damage, and the first of these are double bookings."""
    return [{"damage": n < damage, "double_booking": n < twice} for n in range(10)]


class BothWaysTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.model = model(folder.name)

    def test_the_runs_alone_tell_which_runs_a_check_can_change(self) -> None:
        seen = set()
        for tasks in PAIRS:
            timings = [timing_of(SEED, STORE, tasks, number) for number in range(TIMINGS)]
            alone = (run_alone(STORE, STORE.agent(self.model, task, 0)) for task in tasks)
            said = foretell(STORE, *alone, timings, lambda tasks=tasks: judge_of(STORE, tasks), write_checks=True)  # type: ignore[misc]
            for kind in GO_ON:
                self.assertEqual(getattr(said, kind), list(by_kind(tasks)[kind]), (tasks, kind))
                seen |= {kind} if getattr(said, kind) else set()
        self.assertEqual(seen, set(GO_ON))

    def test_records_that_a_turn_leaves_too_are_not_wrong(self) -> None:
        """This judge rejects everything. In this store, only the ends of the turns are right. So nothing may change."""
        harsh, seen = replace(STORE, judge=lambda _one, _other: lambda *_all: False), Counter()  # type: ignore[var-annotated]
        for kind in GO_ON:
            for number in list(by_kind(KINDS[0])[kind])[:15]:
                usual, strict = (both_ways(source, self.model, Draw(NAME, KINDS[0], (0, 1), number), timing_of(SEED, STORE, KINDS[0], number)) for source in (STORE, harsh))
                for way in ("wrong_without", "wrong_with"):
                    self.assertEqual(strict[way], usual[way])
                    seen[usual[way]] += 1
        self.assertTrue(seen[True] and seen[False])

    def test_all_other_runs_are_the_same_and_cost_nothing(self) -> None:
        others = 0
        for tasks in PAIRS[:5]:
            for number in by_kind(tasks)["same"]:
                row = both_ways(STORE, self.model, Draw(NAME, tasks, (0, 1), number), timing_of(SEED, STORE, tasks, number))
                self.assertEqual((row["refusals"], row["requests_without"], row["requests_with"], row["wrong_with"]), (0, 0, 0, row["wrong_without"]))
                self.assertEqual(row["replies_with"], row["replies_without"])
                others += 1
        self.assertGreater(others, 200)

    def test_how_often_each_kind_goes_wrong(self) -> None:
        """Over many reply sets, as worked out by hand."""
        for tasks in KINDS:
            for kind in GO_ON:
                true = by_kind(tasks)[kind]
                if not true:
                    continue
                numbers, found = list(true)[:: max(1, len(true) // 12)], defaultdict(list)
                possible = {number: by_hand(tasks, timing_of(SEED, STORE, tasks, number)) for number in numbers}
                for sets in range(45):
                    for number in numbers:
                        row = both_ways(STORE, self.model, Draw(NAME, tasks, (sets, sets + 1), number), timing_of(SEED, STORE, tasks, number))
                        run = BothWays(*(row[field] for field in BothWays._fields))
                        self.assertIn(run, {one for _chance, one in possible[number]}, (tasks, number))
                        for cost, of in COSTS.items():
                            found[cost].append(of(run))
                        self.assertTrue(kind == "news" or row["refusals"])
                        for way in ("wrong_without", "wrong_with"):
                            found[way].append(row[way])
                for part, way in enumerate(("wrong_without", "wrong_with")):
                    self.assertAlmostEqual(fmean(found[way]), float(sum(true[number][part] for number in numbers) / len(numbers)), delta=0.06, msg=f"{tasks} {kind} {way}")
                for cost, of in COSTS.items():
                    expected = sum(float(chance) * of(one) for number in numbers for chance, one in possible[number]) / len(numbers)
                    self.assertAlmostEqual(fmean(found[cost]), expected, delta=0.25 if cost == "more_replies" else 0.06, msg=f"{tasks} {kind} {cost}")

    def test_with_and_without_checks_a_drawn_run_has_the_same_replies(self) -> None:
        """Up to the first refusal, both ways ask the same. Afterwards all replies belong to this drawn run."""
        tasks = KINDS[0]
        for number in list(by_kind(tasks)["news"])[:20]:
            before = set(self.model.log.replies)
            row = both_ways(STORE, self.model, Draw(NAME, tasks, (0, 1), number, own=5000 + number), timing_of(SEED, STORE, tasks, number))
            new = {key for key in set(self.model.log.replies) - before if key.endswith(f"/{5000 + number}")}
            self.assertEqual(len(new), row["requests_without"] + row["requests_with"] + row["requests_for_the_turns"])
            if not row["refusals"]:
                self.assertEqual((row["requests_with"], row["wrong_with"]), (0, row["wrong_without"]))

    def test_no_check_refuses_anything_in_a_turn(self) -> None:
        for tasks in PAIRS:
            plain = search(STORE, self.model, tasks, 0, 0, every_order=False)
            checked = CheckedOrders(STORE, plain.agents)
            self.assertEqual([plain.ends[end] for end in plain.turns], [checked.ends[end] for end in checked.turns])
            for first in (0, 1):
                self.assertFalse(any(checked.moves[state][agent].refused for state, agent in checked.steps_in_turn(first)))

    def test_a_refused_call_changes_nothing_and_is_said_once(self) -> None:
        tasks = KINDS[0]
        number = next(iter(by_kind(tasks)["refused_in_error"]))
        orders = CheckedOrders(STORE, search(STORE, self.model, tasks, 0, 0, every_order=False).agents)
        state = orders.start
        for agent in (0, 1, 0):  # both look, and the first one changes the number
            state = orders.moves[state][agent].after
        move = orders.moves[state][1]
        self.assertIn(move.refused, REFUSALS)
        self.assertEqual(orders.changed(move.after), orders.changed(state))
        self.assertEqual(json.loads(move.after)[2][1][-1], REFUSALS[move.refused])  # type: ignore[index]
        self.assertGreater(both_ways(STORE, self.model, Draw(NAME, tasks, (0, 0), number), timing_of(SEED, STORE, tasks, number))["refusals"], 0)


class DifferenceTests(unittest.TestCase):
    """Three tasks, so three pairs and three groups."""

    ONE, OTHER, LOOK = "add-5-apples", "add-7-apples", "look-apples"

    def found(self, rows: list[tuple[str, tuple[str, str], bool, bool]], damage: int) -> dict[str, Any]:
        """Ten errors without news were drawn for question L1, and so many of them are damage."""
        forecast = {"tasks": {NAME: [self.ONE, self.OTHER, self.LOOK]}, "pairs": [
            {"database": NAME, "tasks": [self.ONE, self.OTHER], "error": 0.3, "news": 0.6, "refused_in_error": 0.24, "refused_needlessly": 0.06},
            {"database": NAME, "tasks": [self.ONE, self.LOOK], "error": 0.0, "news": 0.3, "refused_in_error": 0.0, "refused_needlessly": 0.0},
        ]}
        cost = {"requests_without": 1, "requests_with": 2, "requests_for_the_turns": 3, "replies_without": 10, "replies_with": 12, "refusals": 1, "notes": []}
        return what_checks_change(NAME, forecast, [{"kind": kind, "tasks": tasks, "wrong_without": without, "wrong_with": with_, **cost} for kind, tasks, without, with_ in rows], silent_errors(damage))

    def test_by_hand(self) -> None:
        adds, looks = (self.ONE, self.OTHER), (self.ONE, self.LOOK)
        runs = [
            ("news", adds, True, False), ("news", adds, True, True), ("news", looks, False, False), ("news", looks, False, True),
            ("refused_in_error", adds, True, False), ("refused_in_error", adds, True, True), ("refused_needlessly", adds, False, False), ("refused_needlessly", adds, False, True),
        ]
        found = self.found(runs, damage=9)
        # News: 0.3 of all runs, one of four better and one worse. Refused in error: 0.08, one of two better. Refused needlessly: 0.02, one of two worse.
        value = 0.3 * 0 - 0.08 / 2 + 0.02 / 2
        self.assertAlmostEqual(found["difference"]["value"], value)
        # Errors without news: 0.1 of all runs, and nine of ten are damage. A check touches 0.08, so it leaves out 0.01
        self.assertAlmostEqual(found["errors_without_checks"], 0.1 * 9 / 10 - 0.08 + 0.3 * 2 / 4 + 0.08)
        self.assertAlmostEqual(found["errors_with_checks"], 0.01 + 0.3 * 2 / 4 + 0.08 / 2 + 0.02 / 2)
        # If only 0.05 are damage by the first draw and 0.08 by the second one, there is no more damage that no check touches
        self.assertAlmostEqual(self.found(runs, damage=5)["errors_without_checks"], 0.3 * 2 / 4 + 0.08)
        # Clopper and Pearson at 95%, from their tables: 1 of 4 lies between 0.63% and 80.59%, 1 of 2 between 1.26% and 98.74%, and 0 of 2 below 84.19%
        quarter, half, none = (0.25 - 0.006309, 0.805880 - 0.25), (0.5 - 0.012579, 0.987421 - 0.5), 0.841886
        up = math.hypot(0.3 * quarter[1], 0.3 * quarter[0], 0.08 * half[0], 0.08 * none, 0.02 * half[1])  # more got worse, or fewer got better
        down = math.hypot(0.3 * quarter[0], 0.3 * quarter[1], 0.08 * half[1], 0.02 * half[0], 0.02 * none)
        # Of the runs with news, a quarter got worse and a quarter better. No run can do both, so their correlation is -(1/4) / (3/4)
        up, down = (math.sqrt(end**2 + 2 / 3 * 0.3 * quarter[0] * 0.3 * quarter[1]) for end in (up, down))
        self.assertAlmostEqual(found["difference"]["interval_95"][0], value - down, places=5)
        self.assertAlmostEqual(found["difference"]["interval_95"][1], value + up, places=5)
        # Without the first adder nothing is left. Without the second one, the pair with the look has news 0.3 and one of two runs got worse.
        # Without the look, the two adders have news 0.6 and one of two runs got better. The other kinds are 0.24 and 0.06.
        self.assertAlmostEqual(found["difference"]["without_any_one_group"][0], -0.6 / 2 - 0.24 / 2 + 0.06 / 2)
        self.assertAlmostEqual(found["difference"]["without_any_one_group"][1], 0.3 / 2)
        self.assertEqual([found["by_kind"][kind]["runs"] for kind in GO_ON], [4, 2, 2])
        self.assertEqual((found["requests_without"], found["requests_with"], found["requests_for_the_turns"]), (8, 16, 24))

    def test_what_they_cost(self) -> None:
        """The same pairs as above: news in 0.3 of all runs, refused in error in 0.08 and refused needlessly in 0.02."""
        forecast = {"tasks": {NAME: [self.ONE, self.OTHER, self.LOOK]}, "pairs": [
            {"database": NAME, "tasks": [self.ONE, self.OTHER], "error": 0.3, "news": 0.9, "refused_in_error": 0.24, "refused_needlessly": 0.06},
        ]}
        runs = [  # refusals, wrong without and with checks, and how many replies more
            ("news", 1, True, False, 3), ("news", 2, False, True, 5), ("news", 0, False, False, 0), ("news", 0, True, True, 0),
            ("refused_in_error", 1, True, False, 2), ("refused_in_error", 1, False, False, 4), ("refused_needlessly", 1, False, True, 2), ("refused_needlessly", 1, False, False, -1),
        ]
        rows = [
            {"kind": kind, "tasks": (self.ONE, self.OTHER), "refusals": refusals, "wrong_without": without, "wrong_with": with_, "replies_without": 10, "replies_with": 10 + more,
             "requests_without": 0, "requests_with": 0, "requests_for_the_turns": 0, "notes": []} for kind, refusals, without, with_, more in runs
        ]
        found = what_checks_change(NAME, forecast, rows, silent_errors(10))
        quarter, half, none = (0.25 - 0.006309, 0.805880 - 0.25), (0.5 - 0.012579, 0.987421 - 0.5), 0.841886  # as above
        # One of four runs with news and one of two that were refused needlessly go wrong only with checks
        value = 0.3 / 4 + 0.02 / 2
        self.assertAlmostEqual(found["new_errors"]["value"], value)
        self.assertAlmostEqual(found["new_errors"]["interval_95"][0], value - math.hypot(0.3 * quarter[0], 0.02 * half[0]), places=5)
        self.assertAlmostEqual(found["new_errors"]["interval_95"][1], value + math.hypot(0.3 * quarter[1], 0.08 * none, 0.02 * half[1]), places=5)
        # The last kind is needless by definition, so only the other two are uncertain. A run with two refusals counts once
        value = 0.3 / 4 + 0.08 / 2 + 0.02
        self.assertAlmostEqual(found["needless_refusals"]["value"], value)
        self.assertAlmostEqual(found["needless_refusals"]["interval_95"][0], value - math.hypot(0.3 * quarter[0], 0.08 * half[0]), places=5)
        self.assertAlmostEqual(found["needless_refusals"]["interval_95"][1], value + math.hypot(0.3 * quarter[1], 0.08 * half[1]), places=5)
        # On average 2, 3 and 0.5 replies more. Half of the runs with news are refused, and all others
        more, refused = 0.3 * 2 + 0.08 * 3 + 0.02 / 2, 0.3 / 2 + 0.08 + 0.02
        self.assertAlmostEqual(found["more_replies"]["per_run"], more)
        self.assertAlmostEqual(found["more_replies"]["share_of_refused_runs"], refused)
        self.assertAlmostEqual(found["more_replies"]["per_refused_run"], more / refused)
        self.assertEqual([found["by_kind"][kind]["more_replies"] for kind in GO_ON], [{0: 2, 3: 1, 5: 1}, {2: 1, 4: 1}, {-1: 1, 2: 1}])
        self.assertEqual([found["by_kind"][kind]["refused_needlessly"] for kind in GO_ON], [1, 1, 2])
        without = what_checks_change(NAME, {**forecast, "pairs": [{**forecast["pairs"][0], "news": 0.0, "refused_in_error": 0.0, "refused_needlessly": 0.0}]}, [], [])  # type: ignore[dict-item]
        self.assertEqual((without["needless_refusals"], without["more_replies"]), ({"value": 0, "interval_95": [0, 0]}, {"per_run": 0, "per_refused_run": None, "share_of_refused_runs": 0}))

    def test_without_double_bookings(self) -> None:
        """Rule 16. A third of the errors are double bookings, and a check refuses a call in half of those and in all others but 0.05."""
        adds = (self.ONE, self.OTHER)
        forecast = {"tasks": {NAME: [self.ONE, self.OTHER, self.LOOK]}, "pairs": [
            {"database": NAME, "tasks": list(adds), "error": 0.3, "double_booking": 0.1, "other_error": 0.2, "news": 0.6, "refused_in_error": 0.2, "refused_other_error": 0.15, "refused_needlessly": 0.0},
        ]}
        cost = {"requests_without": 1, "requests_with": 2, "requests_for_the_turns": 3, "replies_without": 10, "replies_with": 12, "refusals": 1, "notes": []}
        runs = [  # wrong without and with checks, and in each case whether two meetings at one time are the reason
            ("news", True, False, True, False), ("news", True, True, False, True), ("news", False, True, False, False), ("news", False, False, False, False),
            ("refused_in_error", True, False, True, False), ("refused_in_error", True, False, False, False), ("refused_in_error", True, True, True, True), ("refused_in_error", True, False, False, False),
        ]
        rows = [{"kind": kind, "tasks": adds, "wrong_without": a, "wrong_with": b, "double_booking_without": c, "double_booking_with": d, **cost} for kind, a, b, c, d in runs]
        self.assertNotIn("without_double_bookings", what_checks_change(NAME, forecast, rows, silent_errors(10, twice=3)))  # this store has no meetings
        with mock.patch.object(STORE.tools, "double_bookings", None, create=True):
            both = what_checks_change(NAME, forecast, rows, silent_errors(10, twice=3))
        found = both["without_double_bookings"]
        self.assertAlmostEqual(both["errors_without_checks"], (0.1 + 0.6 * 2 / 4 + 0.2) / 3)
        self.assertAlmostEqual(both["difference"]["value"], (0.6 * 0 - 0.2 * 3 / 4) / 3)
        # Without them, one of the four runs with news was wrong, and with checks another one is. Two of the four refused errors are left, and both get better.
        # Seven of the ten errors without news are left, that is 0.21, and a check touches 0.1 of them.
        self.assertAlmostEqual(found["errors_without_checks"], (0.21 - 0.1 + 0.6 * 1 / 4 + 0.2 * 2 / 4) / 3)
        self.assertAlmostEqual(found["difference"]["value"], (0.6 * (1 - 1) / 4 - 0.2 * 2 / 4) / 3)
        self.assertAlmostEqual(found["errors_with_checks"], found["errors_without_checks"] + found["difference"]["value"])

    def test_a_drawn_run_says_whether_it_is_a_double_booking(self) -> None:
        """As if 15 apples were a second meeting at one time."""
        tasks, seen = KINDS[0], set()
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(STORE.tools, "double_bookings", lambda changed: int(changed.get("stock", {}).get("apples") == 15), create=True):
            source, asked = replace(STORE, answers_in_turn=lambda _one, _other: [{}, {}]), model(folder)
            for number in [*list(by_kind(tasks)["refused_in_error"])[:20], *list(by_kind(tasks)["news"])[:20]]:
                timing, draw = timing_of(SEED, STORE, tasks, number), Draw(NAME, tasks, (0, 1), number)
                row, ends = both_ways(source, asked, draw, timing), []
                agents = agents_of(STORE, asked, tasks, (0, 1)).agents
                for orders in (StudyOrders(STORE, agents, 0, every_order=False), CheckedOrders(STORE, agents)):
                    ends.append(orders.changed(orders.end(timed_steps(orders, timing)))["stock"]["apples"])
                self.assertEqual((row["double_booking_without"], row["double_booking_with"]), tuple(end == 15 for end in ends))
                seen.add((row["double_booking_without"], row["double_booking_with"]))
        self.assertGreater(len(seen), 1)

    def test_a_group_whose_runs_are_all_left_out(self) -> None:
        """All drawn runs have the tasks a and b, and all got better. Without c nothing changes. Without a or b nobody knows, so half of the runs could get better or worse."""
        sums = Sums("abc")
        for pair in combinations("abc", 2):
            sums.add(pair, "pairs", 1)
            sums.add(pair, "news", 0.5)
        sums.add(("a", "b"), "news, runs", 1)
        sums.add(("a", "b"), "news, better", 1)
        self.assertEqual((difference(sums).value, without_one_group(sums)), (-0.5, [-0.5, 0.5]))
        for kind, ends in (("refused_in_error", [-0.5, 0.0]), ("refused_needlessly", [0.0, 0.5])):  # an error cannot get worse, and the others cannot get better
            sums = Sums("abc")
            sums.add(("a", "b"), "pairs", 1)
            sums.add(("a", "c"), "pairs", 1)
            sums.add(("a", "c"), kind, 0.5)
            sums.add(("a", "b"), f"{kind}, runs", 1)
            self.assertEqual(without_one_group(sums), ends)

    def test_what_was_not_seen_can_still_happen(self) -> None:
        """All ten refused errors got better and nothing got worse. After four runs with news that is not enough, but after forty it is."""
        for runs, helps in ((4, False), (40, True)):
            one = Difference((Kind(0.5, runs, 0, 0), Kind(0.10, 10, 0, 10)))
            worse, lost = 0.5 * (1 - 0.025 ** (1 / runs)), 0.10 * (1 - 0.025 ** (1 / 10))
            self.assertAlmostEqual(one.interval(0.95)[1], -0.10 + math.hypot(worse, lost, 0.10 * (1 - 0.025 ** (1 / 10))), places=8)
            self.assertAlmostEqual(one.interval(0.95)[0], -0.10 - worse, places=8)  # it cannot get better than all, but runs with news can
            self.assertEqual(one.verdict(0.95), "they help" if helps else "cannot tell")

    def test_a_kind_without_a_drawn_run(self) -> None:
        one = Difference((Kind(0.2, 0, 0, 0), Kind(0.10, 10, 0, 10)))
        self.assertAlmostEqual(one.value, -0.10)
        self.assertAlmostEqual(one.interval(0.95)[0], -0.30)
        self.assertGreater(one.interval(0.95)[1], 0)

    def test_the_chance_by_luck(self) -> None:
        """One kind, and all runs got better. Then the interval ends at 0 for no level below 1."""
        one = Difference((Kind(0.3, 50, 1, 9),))
        chance = chance_by_luck(one.is_decided)
        self.assertEqual([one.verdict(1 - chance - 1e-6), one.verdict(1 - chance + 1e-6)], ["they help", "cannot tell"])

    def test_checks_that_do_harm(self) -> None:
        """The test has two sides. If better and worse change places, so does the verdict, and the chance stays the same."""
        help_, harm, as_much = (Difference((Kind(0.3, 500, *both),)) for both in ((3, 30), (30, 3), (15, 15)))
        self.assertEqual([one.verdict(0.95) for one in (help_, harm, as_much)], ["they help", "they do harm", "cannot tell"])
        self.assertAlmostEqual(chance_by_luck(help_.is_decided), chance_by_luck(harm.is_decided))
        self.assertLess(chance_by_luck(harm.is_decided), 0.001)
        self.assertEqual(chance_by_luck(as_much.is_decided), 1)

    def test_no_run_gets_better_and_worse(self) -> None:
        """With 300 of 1,000 each, the difference of the two shares scatters by the root of 0.6/1,000. Independent shares would scatter less."""
        low, high = Difference((Kind(1.0, 1000, 300, 300),)).interval(0.95)
        self.assertAlmostEqual(high, 1.96 * math.sqrt(0.6 / 1000), delta=0.001)
        self.assertAlmostEqual(low, -high)
        self.assertGreater(high, 1.96 * math.sqrt(0.42 / 1000) + 0.007)


@unittest.skipUnless(importlib.util.find_spec("numpy"), "needs numpy")
class SizeTests(unittest.TestCase):
    def test_made_up_studies(self) -> None:
        """The case above again: four runs with news are not enough, but forty are. With 21, it depends on how strict we are."""
        import numpy as np
        from size_check_test import agents, shares, studies

        share, same = {"news": 0.5, "refused_in_error": 0.1, "refused_needlessly": 0.0}, (0.0, 0.0)
        for runs, says, says_strictly in ((4, 0, 0), (21, 1, 0), (40, 1, 1)):
            found = studies(share, {"news": same, "refused_in_error": (0.0, 1.0), "refused_needlessly": same}, (runs, 10, 1), np.random.default_rng(1))
            self.assertEqual((found["says_they_help"], found["says_so_if_the_other_test_shows_nothing"], found["interval_holds_the_truth"]), (says, says_strictly, 1))
        # Independent limits would hold the truth in 91% here (docs/response-to-codex-decisions.md)
        both_often = studies(share, {"news": (0.3, 0.3), "refused_in_error": same, "refused_needlessly": same}, (1000, 100, 500), np.random.default_rng(2))
        self.assertAlmostEqual(both_often["interval_holds_the_truth"], 0.95, delta=0.02)
        for model, share in shares().items():
            for name, chances in agents(share).items():
                change = sum(share[kind] * (worse - better) for kind, (worse, better) in chances.items())
                if name.startswith("as much harm as good"):
                    self.assertAlmostEqual(change, 0, msg=f"{model}, {name}")
                else:
                    self.assertLessEqual(change, 0.001)


class StageTests(unittest.TestCase):
    def test_what_the_checks_change_over_all_pairs(self) -> None:
        with (
            tempfile.TemporaryDirectory() as folder, httpx.Client(base_url="https://rehearsal.invalid/v1", transport=stand_in()) as client,
            mock.patch.object(run_order_study, "all_replies", SetTimes),
        ):
            study = Study(by_group=True, booking_apart=True, most_requests=300, sets_alone=SETS, continued_runs_with_checks=400, refused_in_error=140, refused_needlessly=160)
            at = Context(Path(folder), study, [NAME], "stand-in", {"max_tokens": 10}, label="test", parallel=4, workers=2)
            at.client, at.limits = client, Limits(float("inf"), 10**7, 0.0, 0.0)
            for stage in ("alone", "forecast"):
                follow_stage(at, stage)
            asked = at.model.log.attempts
            changes = sum(call["function"]["name"] == "put" for entry in at.model.log.replies.values() for call in entry["message"].get("tool_calls") or [])  # of all agents alone
            self.assertGreater(changes, 0)
            found = follow_stage(at, "checks")
            went_on = follow_stage(at, "continue")
        summary, every = found["summary"][NAME], len(list(combinations(STORE.tasks, 2)))
        share = {kind: float(sum(len(by_kind(pair, real=True)[kind]) for pair in PAIRS)) / SETS**2 / every for kind in GO_ON}
        rate = [float(sum(both[part] for pair in PAIRS for some in by_kind(pair, real=True).values() for both in some.values())) / SETS**2 / every for part in (0, 1)]
        self.assertGreater(min(share.values()), 0.005)
        for kind in GO_ON:
            self.assertAlmostEqual(summary["by_kind"][kind]["share_of_all_runs"], share[kind])
        self.assertAlmostEqual(summary["errors_without_checks"], rate[0], delta=0.012)
        self.assertAlmostEqual(summary["errors_with_checks"], rate[1], delta=0.012)
        self.assertAlmostEqual(summary["difference"]["value"], rate[1] - rate[0], delta=0.012)
        true = dict.fromkeys(COSTS, 0.0)
        for pair, sets in product(PAIRS, product(range(SETS), repeat=2)):
            for chance, one in by_hand(pair, ByHand(pair, sets)):
                true = {cost: so_far + float(chance) * COSTS[cost](one) / SETS**2 / every for cost, so_far in true.items()}
        in_all = summary["what_it_costs"]["per_100_000_runs"]
        self.assertAlmostEqual(in_all["damage prevented"] - in_all["damage caused"], -1e5 * summary["difference"]["value"])
        self.assertAlmostEqual(in_all["needless refusals"], 1e5 * summary["needless_refusals"]["value"])
        self.assertAlmostEqual(in_all["more replies"], 1e5 * summary["more_replies"]["per_run"])
        self.assertAlmostEqual(summary["what_it_costs"]["changes_to_check_per_run"], 2 * changes / (SETS * len(STORE.tasks)))
        for cost in ("new_errors", "needless_refusals"):
            self.assertAlmostEqual(summary[cost]["value"], true[cost], delta=0.012, msg=cost)
            self.assertTrue(summary[cost]["interval_95"][0] < true[cost] < summary[cost]["interval_95"][1], cost)
        self.assertAlmostEqual(summary["more_replies"]["share_of_refused_runs"], true["refused"], delta=0.012)
        self.assertAlmostEqual(summary["more_replies"]["per_refused_run"], true["more_replies"] / true["refused"], delta=0.25)
        # Both stages follow the same errors without news, and the same runs with news. Only the stage `continue` also lets replies after news take longer or shorter, and some of these replies are stored already.
        self.assertTrue(0 < went_on["replies"] - found["replies"] <= went_on["summary"][NAME]["with_other_times_after_news"]["requests"])
        silent = sum(row["requests"] + row["requests_for_the_turns"] for row in went_on["runs"] if row["kind"] == "in_error")
        self.assertGreaterEqual(summary["requests_without"] + summary["requests_with"] + summary["requests_for_the_turns"] + silent, found["replies"] - asked)
        # the runs with news are those of the stage `continue`, so nobody is asked twice
        news = [[row for row in some["runs"] if row["kind"] == "news"] for some in (went_on, found)]
        self.assertEqual([(row["tasks"], row["timing"], row["damage"]) for row in news[0]], [(row["tasks"], row["timing"], row["wrong_without"]) for row in news[1]])
        self.assertEqual(len({row["own"] for row in found["runs"]}), 700)
        self.assertEqual([found["summary"][NAME]["by_kind"][kind]["runs"] for kind in GO_ON], [400, 140, 160])


if __name__ == "__main__":
    unittest.main()

"""Step 4.36: errors after news, on a made-up store whose chances can be worked out by hand (docs/order-study-program.md)."""
from __future__ import annotations

import json
import math
import random
import sys
import tempfile
import unittest
from collections import Counter
from dataclasses import replace
from fractions import Fraction
from functools import cache
from itertools import combinations
from pathlib import Path
from typing import Any
from unittest import mock

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
for folder in ("src", "scripts", "tests"):
    if str(REPO_ROOT / folder) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / folder))

import study_after_news
from live_agents.k1 import Limits, NotRecorded, ReplyLog
from live_agents.task_agent import OneReplyPerSet
from order_study.databases import database
from order_study.practice import stand_in
from run_order_study import Context, Study, follow_stage
from study_after_news import (
    Draw, DrawJob, ForecastJob, Foretold, OwnReplies, agents_of, books_twice, both_parts, controls, draw_runs, forecast_pairs, foretell, go_on, highest_chance,
    judge_of, lowest_chance, measures_of, numbers_to_draw, right_alone, take, timing_of, to_report,
)
from study_orders import StudyOrders, Timing, run_alone, timed_steps
from study_recorded_runs import with_interval
from test_recorded_runs import ADD, ADD_7, look, put, replayed

NAME, SEED = "practice_checks", "order-study"
STORE = database(NAME)
TIMINGS = 200
STUDY = Study(by_group=True, booking_apart=True, most_requests=300, sets_alone=2, continued_runs_with_checks=60)


def model(folder: str) -> OneReplyPerSet:
    client = httpx.Client(base_url="https://rehearsal.invalid/v1", transport=stand_in())
    return OneReplyPerSet(ReplyLog(Path(folder) / "replies.jsonl"), "stand-in", {"max_tokens": 10}, client=client, limits=Limits(float("inf"), 10**7, 0.0, 0.0))


# --- The same store written a second time, with nothing taken from the program but the times


Want = tuple[str, int] | None  # add so many, set to so many, or only look


def want_of(task: str) -> Want:
    verb, *number, _item = task.split("-")
    return (verb, int(number[0])) if number else None


def changed(want: Want, number: int) -> int:
    return number if want is None else number + want[1] if want[0] == "add" else want[1]


class Undecided(Exception):
    """The stand-in decides by chance here."""


def outcome(wants: tuple[Want, ...], timing: Timing, bad: tuple[bool, ...], checks: bool = False) -> tuple[int, bool, int]:
    """The final number, whether somebody heard something else than alone, and how many changes were refused.

    `bad` says for each decision whether it is the bad one: to put the own number back after a surprise, or to give up after a refusal.
    """
    number, news, refused, left = 10, False, 0, list(bad)
    step, first, own, value = ["look"] * 2, [True] * 2, [0] * 2, [0] * 2
    looked, outdated = [False] * 2, [False] * 2
    due, made = [timing.reply(agent, 0) + timing.tool(agent, 0) for agent in (0, 1)], [0, 0]

    def decide() -> bool:
        if not left:
            raise Undecided
        return left.pop(0)

    while able := [agent for agent in (0, 1) if step[agent] != "end"]:
        agent = min(able, key=due.__getitem__)
        want, other = wants[agent], 1 - agent
        if step[agent] == "look":
            looked[agent], outdated[agent] = True, False
            news |= number != 10
            value[agent], step[agent] = changed(want, number), "put" if want else "end"
        elif step[agent] == "look again":
            outdated[agent] = False
            news |= number != changed(want, 10)
            if number == own[agent]:
                step[agent] = "end"
            else:
                value[agent], step[agent], first[agent] = own[agent] if decide() else changed(want, number), "put", False
        elif checks and outdated[agent] and value[agent] != number:
            refused += 1
            step[agent], first[agent] = "end" if decide() else "look", True
        else:
            outdated[other] |= looked[other] and value[agent] != number
            number = own[agent] = value[agent]
            outdated[agent] = False
            step[agent] = "look again" if first[agent] else "end"
        made[agent] += 1
        due[agent] += timing.reply(agent, made[agent]) + timing.tool(agent, made[agent])
    return number, news, refused


def every_outcome(wants: tuple[Want, ...], timing: Timing, checks: bool = False) -> list[tuple[Fraction, tuple[int, bool, int]]]:
    """With their chances. The stand-in decides badly once in three times."""
    todo, found = [()], []  # type: ignore[var-annotated]
    while todo:
        bad = todo.pop()
        try:
            found.append((Fraction(2 ** bad.count(False), 3 ** len(bad)), outcome(wants, timing, bad, checks)))
        except Undecided:
            todo += [(*bad, True), (*bad, False)]
    return found


@cache
def by_kind(tasks: tuple[str, str], timings: int = TIMINGS) -> dict[str, dict[int, tuple[Fraction, Fraction]]]:
    """For each kind of run its timings, and the chance that it goes wrong without and with checks."""
    wants = tuple(map(want_of, tasks))
    right = {changed(wants[1], changed(wants[0], 10)), changed(wants[0], changed(wants[1], 10))}
    found: dict[str, dict[int, tuple[Fraction, Fraction]]] = {"news": {}, "refused_in_error": {}, "refused_needlessly": {}, "same": {}}
    for number in range(timings if tasks[0].split("-")[-1] == tasks[1].split("-")[-1] else 0):
        plain, checked = (every_outcome(wants, timing_of(SEED, STORE, tasks, number), checks) for checks in (False, True))
        wrong, wrong_with = (sum((chance for chance, (end, _news, _refused) in some if end not in right), Fraction(0)) for some in (plain, checked))
        news, refused = {news for _chance, (_end, news, _refused) in plain}, {refused > 0 for _chance, (_end, _news, refused) in checked}
        assert len(news) == 1 and (news == {True} or len(refused) == 1)
        kind = "news" if news == {True} else "same" if refused == {False} else "refused_in_error" if wrong else "refused_needlessly"
        found[kind][number] = wrong, wrong_with
    return found


def chances(tasks: tuple[str, str]) -> tuple[Fraction, Fraction, Fraction]:
    """Of an error without news, of news, and of an error after news."""
    found = by_kind(tasks)
    return (
        sum((wrong for kind in found if kind != "news" for wrong, _with in found[kind].values()), Fraction(0)) / TIMINGS,
        Fraction(len(found["news"]), TIMINGS), sum((wrong for wrong, _with in found["news"].values()), Fraction(0)) / TIMINGS,
    )


class OneAfterTheOther(Timing):
    """The second agent starts long after the first one has ended."""

    def __init__(self, first: int) -> None:
        super().__init__(SEED, 0)
        self.first = first

    def start(self, agent: int) -> float:
        return 0.0 if agent == self.first else 1e6


PAIRS = [pair for pair in combinations(STORE.tasks, 2) if pair[0].split("-")[-1] == pair[1].split("-")[-1]]
BOTH_ADD = ("add-5-apples", "add-7-apples")


class RunsWithNewsTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.model = model(folder.name)

    def alone(self, tasks: tuple[str, str], sets: tuple[int, int]) -> Any:
        return tuple(run_alone(STORE, STORE.agent(self.model, task, number)) for task, number in zip(tasks, sets))

    def test_the_runs_alone_give_two_of_the_three_chances_exactly(self) -> None:
        for tasks in PAIRS:
            timings = [timing_of(SEED, STORE, tasks, number) for number in range(TIMINGS)]
            said = foretell(STORE, *self.alone(tasks, (0, 1)), timings, lambda tasks=tasks: judge_of(STORE, tasks))
            without_news, news, _after = chances(tasks)
            self.assertEqual((Fraction(len(said.in_error), TIMINGS), Fraction(len(said.news), TIMINGS)), (without_news, news), tasks)
        self.assertGreater(chances(BOTH_ADD)[0], 0)

    def test_a_run_goes_on_exactly_as_if_the_model_had_been_asked_from_the_start(self) -> None:
        """With the replies of one set, both ways have to give the same run. The model is asked only after the first news."""
        after_news = 0
        for tasks in PAIRS[:3]:
            for reply_set in range(4):
                timings = [timing_of(SEED, STORE, tasks, number) for number in range(TIMINGS)]
                said = foretell(STORE, *self.alone(tasks, (reply_set, reply_set)), timings, lambda tasks=tasks: judge_of(STORE, tasks))
                errors = 0
                for number in said.news:
                    before = self.model.log.attempts
                    row = go_on(STORE, self.model, Draw(NAME, tasks, (reply_set, reply_set), number), timings[number])
                    self.assertLessEqual(self.model.log.attempts - before, row["requests"] + row["requests_for_the_turns"])  # some were asked for an earlier run
                    self.assertGreater(row["requests"], 0)
                    errors += row["error"]
                whole = 0
                for timing in timings:
                    orders = StudyOrders(STORE, tuple(STORE.agent(self.model, task, reply_set) for task in tasks), 0, every_order=False)  # type: ignore[arg-type]
                    whole += not judge_of(STORE, tasks)(orders.ends[orders.end(timed_steps(orders, timing))], [], [], {})  # type: ignore[misc]
                self.assertEqual(len(said.in_error) + errors, whole)
                after_news += errors
        self.assertGreater(after_news, 0)

    def test_an_error_that_a_turn_leaves_too(self) -> None:
        """This judge wants the addition to come last. So 3 is wrong. But an agent that sets the number to 3 also does that in turn, after it has seen the sum."""
        source = replace(STORE, judge=lambda _one, _other: lambda result, *_more: result == STORE.tools.result({"stock": {"apples": 8}}))
        tasks, ends = ("add-5-apples", "set-3-apples"), Counter()  # type: ignore[var-annotated]
        for number in range(TIMINGS):
            timing = timing_of(SEED, STORE, tasks, number)
            found = every_outcome(tuple(map(want_of, tasks)), timing)
            if any(news for _chance, (_end, news, _refused) in found):
                continue
            ((_one, (end, _news, _refused)),) = found
            row = go_on(source, self.model, Draw(NAME, tasks, (0, 1), number), timing)
            self.assertEqual((row["error"], row["only_by_overlap"], row["requests"]), (True, end == 15, 0))
            ends[end] += 1
        self.assertEqual(set(ends), {3, 15})

    def test_nothing_is_asked_before_the_first_news(self) -> None:
        """A model that knows only the runs alone is enough up to there."""
        one, other = self.alone(BOTH_ADD, (0, 1))
        timings = [timing_of(SEED, STORE, BOTH_ADD, number) for number in range(TIMINGS)]
        news = foretell(STORE, one, other, timings, lambda: None).news
        silent = OneReplyPerSet(self.model.log, "stand-in", {"max_tokens": 10})
        for number, timing in enumerate(timings):
            if number in news:
                with self.assertRaises(NotRecorded):
                    go_on(STORE, silent, Draw(NAME, BOTH_ADD, (0, 1), number), timing)
            else:
                orders = StudyOrders(STORE, tuple(STORE.agent(silent, task, n) for n, task in enumerate(BOTH_ADD)), 0, every_order=False)  # type: ignore[arg-type]
                timed_steps(orders, timing)

    def test_the_chance_after_news(self) -> None:
        """The third chance needs the model. Over many sets it comes out as worked out by hand."""
        sets, errors, drawn = 150, 0, 0
        timings = [timing_of(SEED, STORE, BOTH_ADD, number) for number in range(TIMINGS)]
        news = foretell(STORE, *self.alone(BOTH_ADD, (0, 0)), timings, lambda: None).news
        for number in range(sets):
            for timing in news[number % 10 :: 10]:
                errors += go_on(STORE, self.model, Draw(NAME, BOTH_ADD, (number, number + 1), timing), timings[timing])["error"]
                drawn += 1
        _without, chance, after = chances(BOTH_ADD)
        self.assertAlmostEqual(errors / drawn, float(after / chance), delta=0.04)

    def test_a_turn_is_never_an_error(self) -> None:
        """This judge rejects everything. But if one agent starts after the other one has ended, a turn explains what they did."""
        harsh = replace(STORE, judge=lambda _one, _other: lambda *_all: False)
        for first in (0, 1):
            row = go_on(harsh, self.model, Draw(NAME, BOTH_ADD, (0, 1), 0), OneAfterTheOther(first))
            self.assertEqual((row["error"], row["only_by_overlap"]), (False, False))
            self.assertGreater(row["requests"], 0)  # the second one is told something new
        # Whoever only looks is told either the same as alone, as if it had come first, or something new.
        tasks = ("add-5-apples", "look-apples")
        timings = [timing_of(SEED, STORE, tasks, number) for number in range(TIMINGS)]
        said = foretell(harsh, *self.alone(tasks, (0, 1)), timings, lambda: judge_of(harsh, tasks))
        self.assertEqual(said.in_error, [])
        self.assertTrue(0 < len(said.news) < TIMINGS)

    def test_each_agent_goes_on_from_its_own_run_alone(self) -> None:
        """This model knows the first task only in reply set 3, and the second one only in set 4."""
        tasks = ("add-5-apples", "look-apples")
        timings = [timing_of(SEED, STORE, tasks, number) for number in range(TIMINGS)]
        number = next(n for n in range(TIMINGS) if n not in foretell(STORE, *self.alone(tasks, (3, 4)), timings, lambda: None).news)
        silent = OneReplyPerSet(self.model.log, "stand-in", {"max_tokens": 10})
        self.assertEqual(go_on(STORE, silent, Draw(NAME, tasks, (3, 4), number), timings[number])["requests"], 0)
        with self.assertRaises(NotRecorded):
            go_on(STORE, silent, Draw(NAME, tasks, (4, 3), number), timings[number])

    def test_a_drawn_run_keeps_its_timing(self) -> None:
        ours, right, next_one = DrawJob(mock.Mock(), Draw(NAME, BOTH_ADD, (0, 1), 17), SEED).timing(), *(timing_of(SEED, STORE, BOTH_ADD, number) for number in (17, 18))
        times = [[(some.reply(agent, n), some.tool(agent, n)) for agent in (0, 1) for n in range(3)] for some in (ours, right, next_one)]
        self.assertEqual(times[0], times[1])
        self.assertNotEqual(times[1], times[2])

    def test_only_runs_alone_that_did_their_task_count(self) -> None:
        run = run_alone(STORE, STORE.agent(self.model, "add-5-apples", 0))
        bad = run._replace(changed={"stock": {"apples": 16}})  # one too many
        found = right_alone(mock.Mock(agents_alone=lambda: {(NAME, "add-5-apples"): [run, bad, None]}))
        self.assertEqual(found, {(NAME, "add-5-apples"): [run, None, None]})

    def test_two_drawn_runs_share_no_reply_after_their_runs_alone(self) -> None:
        timing = timing_of(SEED, STORE, BOTH_ADD, next(iter(self.numbers_with_news())))
        first = go_on(STORE, self.model, Draw(NAME, BOTH_ADD, (0, 1), 0, own=100_000), timing)
        before = set(self.model.log.replies)
        self.assertGreater(first["requests"], 0)
        second = go_on(STORE, self.model, Draw(NAME, BOTH_ADD, (0, 1), 0, own=100_001), timing)
        new = set(self.model.log.replies) - before
        self.assertEqual(len(new), second["requests"] + second["requests_for_the_turns"])  # all of them are new
        self.assertTrue(all(key.endswith("/100001") for key in new))
        self.assertEqual(go_on(STORE, self.model, Draw(NAME, BOTH_ADD, (0, 1), 0, own=100_000), timing), first)  # and stored under their own number

    def numbers_with_news(self) -> list[int]:
        timings = [timing_of(SEED, STORE, BOTH_ADD, number) for number in range(TIMINGS)]
        return foretell(STORE, *self.alone(BOTH_ADD, (0, 1)), timings, lambda: None).news

    def test_own_replies_begin_after_the_runs_alone(self) -> None:
        orders = agents_of(STORE, self.model, BOTH_ADD, (3, 4), own=7)
        self.assertEqual({key.rsplit("/", 1)[1] for agent in orders.agents for key in agent.asked}, {"3", "4"})
        self.assertTrue(all(isinstance(agent._model, OwnReplies) for agent in orders.agents))
        orders.agents[0].step(['{"number": 99}'])
        self.assertEqual({key.rsplit("/", 1)[1] for key in orders.agents[0].asked}, {"3", "7"})

    def test_with_replies_of_their_own_the_chance_is_the_same(self) -> None:
        """One and the same run alone, but 1,200 drawn runs. Without own replies they would all end alike."""
        numbers = self.numbers_with_news()[::12]
        true = sum(float(sum(chance for chance, (end, _news, _refused) in every_outcome(tuple(map(want_of, BOTH_ADD)), timing_of(SEED, STORE, BOTH_ADD, number)) if end != 22)) for number in numbers) / len(numbers)
        ends = [go_on(STORE, self.model, Draw(NAME, BOTH_ADD, (0, 1), number, own=1000 * n + number), timing_of(SEED, STORE, BOTH_ADD, number))["error"] for number in numbers for n in range(1, 1 + 1200 // len(numbers))]
        self.assertAlmostEqual(sum(ends) / len(ends), true, delta=0.04)
        alike = [go_on(STORE, self.model, Draw(NAME, BOTH_ADD, (0, 1), numbers[0]), timing_of(SEED, STORE, BOTH_ADD, numbers[0]))["error"] for _ in range(20)]
        self.assertEqual(len(set(alike)), 1)

    def test_a_double_booking_is_more_than_the_answers_in_turn_leave(self) -> None:
        """As if 15 apples were a second meeting at one time, once with answers that leave none and once with answers that leave one, too."""
        timings = [timing_of(SEED, STORE, BOTH_ADD, number) for number in range(TIMINGS)]
        with mock.patch.object(STORE.tools, "double_bookings", lambda changed: int(changed.get("stock", {}).get("apples") == 15), create=True):
            for right, expected in (([{}, {}], True), ([{}, {"stock": {"apples": 15}}], False)):
                source = replace(STORE, answers_in_turn=lambda _one, _other, right=right: right)
                said = foretell(source, *self.alone(BOTH_ADD, (0, 1)), timings, lambda: judge_of(STORE, BOTH_ADD), twice=lambda source=source: books_twice(source, BOTH_ADD))
                ends = {number: every_outcome(tuple(map(want_of, BOTH_ADD)), timings[number])[0][1][0] for number in said.in_error}
                self.assertEqual(set(ends.values()), {15, 17})  # one of the additions is lost
                self.assertEqual(said.double_bookings, [number for number, end in ends.items() if end == 15 and expected])
                for number in said.in_error[:6]:
                    row = go_on(source, self.model, Draw(NAME, BOTH_ADD, (0, 1), number), timings[number])
                    self.assertEqual((row["error"], row["double_booking"]), (True, number in said.double_bookings))


class ForecastRowTests(unittest.TestCase):
    """What the runs alone say about a pair of tasks, if each task was done several times."""

    def setUp(self) -> None:
        self.source = database("practice")
        self.short, self.long, self.other = (
            replayed(calls).run for calls in ([look("figs"), put("figs", 15)], [look("figs"), look("corn"), put("figs", 15)], [look("figs"), put("figs", 17)])
        )
        self.addCleanup(take, {})

    def rows(self, some: list[Any], others: list[Any], **settings: Any) -> tuple[list[dict[str, Any]], int]:
        """The rows, and how often two runs were followed."""
        take({("practice", ADD): some, ("practice", ADD_7): others})
        with mock.patch.object(study_after_news, "foretell", wraps=foretell) as followed:
            return forecast_pairs(ForecastJob("practice", ADD, (ADD_7,), SEED, TIMINGS, **settings)), followed.call_count

    def directly(self, one: Any) -> Foretold:
        return foretell(self.source, one, self.other, [timing_of(SEED, self.source, (ADD, ADD_7), n) for n in range(TIMINGS)], lambda: judge_of(self.source, (ADD, ADD_7)), write_checks=True)

    def test_runs_with_the_same_calls_are_followed_once(self) -> None:
        (row,), followed = self.rows([self.short, None, self.long, self.short], [self.other, self.other, None, self.other])
        self.assertEqual((row["ways"], followed), (9, 2))
        said = {place: self.directly(run) for place, run in enumerate((self.short, None, self.long, self.short)) if run}
        self.assertNotEqual(said[0].news, said[2].news)
        for name, what in (("news", "news"), ("error", "in_error"), ("refused_in_error", "refused_in_error")):
            numbers = {place: len(getattr(one, what)) for place, one in said.items()}
            self.assertGreater(min(numbers.values()), 0)
            self.assertEqual(row[f"with_{what}"], [[a, b, numbers[a]] for a in (0, 2, 3) for b in (0, 1, 3)])
            self.assertAlmostEqual(row[name], (2 * numbers[0] + numbers[2]) / 3 / TIMINGS)

    def test_only_runs_at_the_same_place(self) -> None:
        (row,), followed = self.rows([self.short, None, self.long, self.short], [self.other, self.other, None, self.other], same_place=True)
        self.assertEqual((row["ways"], followed), (2, 1))
        self.assertEqual([way[:2] for way in row["with_news"]], [[0, 0], [3, 3]])
        self.assertEqual(self.rows([self.short, None], [None, self.other], same_place=True), ([], 0))

    def test_the_time_to_think_counts_as_well(self) -> None:
        """The same calls, but the second one came with the same reply of the model. So it follows sooner."""
        quick = self.short._replace(thinks=[True, False])
        self.assertEqual(study_after_news.alike([self.short, quick, None, None, quick, self.short]), [0, 1, 2, 3, 1, 0])
        self.assertEqual(self.rows([self.short, quick], [self.other, None])[1], 2)

    def test_a_pair_that_says_nothing_is_left_out(self) -> None:
        same, elsewhere = replayed([put("figs", 3)]).run, replayed([look("corn"), put("corn", 3)]).run
        self.assertEqual(self.rows([same], [same]), ([], 1))  # both write to one record, but it does not matter
        self.assertEqual(self.rows([same], [elsewhere]), ([], 0))


class ControlTests(unittest.TestCase):
    """Rule 3: nothing may happen in pairs that share no written record."""

    def at(self, folder: str) -> tuple[Any, dict[Any, Any]]:
        asked = model(folder)
        runs = {(NAME, task): [run_alone(STORE, STORE.agent(asked, task, number)) for number in (0, 1)] for task in STORE.tasks}
        return mock.Mock(study=STUDY), runs

    def test_nothing_happens(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(controls(*self.at(folder), NAME), {"pairs": 20, "runs_with_news": 0, "errors": 0, "refused": 0})

    def test_which_pairs_are_controls(self) -> None:
        """Twelve tasks change something, three for each of four items. Two of them on different items share nothing."""
        with tempfile.TemporaryDirectory() as folder:
            at, runs = self.at(folder)
            at.study = replace(STUDY, control_pairs=1000)
            self.assertEqual(controls(at, runs, NAME)["pairs"], 12 * 9 / 2)

    def test_any_sign_stops_the_study(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            at, runs = self.at(folder)
            for number in range(len(Foretold._fields)):
                said = Foretold(*([7] if n == number else [] for n in range(len(Foretold._fields))))
                with mock.patch.object(study_after_news, "foretell", lambda *_all, said=said, **_more: said):
                    if Foretold._fields[number] == "double_bookings":  # these are errors already
                        controls(at, runs, NAME)
                    else:
                        self.assertRaisesRegex(SystemExit, "rule 3", controls, at, runs, NAME)

    def test_a_log_that_misses_a_record_is_noticed(self) -> None:
        """Without the records that were read or written, every pair seems to share nothing."""
        with tempfile.TemporaryDirectory() as folder:
            at, runs = self.at(folder)
            with mock.patch.object(study_after_news, "share_a_written_record", lambda _one, _other: False), self.assertRaisesRegex(SystemExit, "our code has a fault"):
                controls(at, runs, NAME)


class DrawTests(unittest.TestCase):
    def test_how_many_of_each_kind(self) -> None:
        """Without a judge for two tasks at once, there is no test of the write checks, and no number of errors that a turn leaves, too."""
        study = Study(by_group=True, booking_apart=True, most_requests=300, continued_runs=1, continued_runs_with_checks=2, errors_checked=3, refused_in_error=4, refused_needlessly=5)
        self.assertEqual(numbers_to_draw(study, NAME), {"news": 2, "in_error": 3, "refused_in_error": 4, "refused_needlessly": 5})
        with mock.patch.object(study_after_news, "database", lambda _name: replace(STORE, benchmark="tau2-bench")):
            self.assertEqual(numbers_to_draw(study, "retail"), {"news": 1})

    ROWS = [
        {"database": NAME, "tasks": ["a", "b"], "ways": 2, "with_news": [[0, 0, 3], [0, 1, 1]]},
        {"database": NAME, "tasks": ["a", "c"], "ways": 1, "with_news": [[0, 0, 5]]},
        {"database": NAME, "tasks": ["b", "c"], "ways": 4, "with_news": [[1, 0, 2]]},
    ]

    @staticmethod
    def news(_name: str, tasks: tuple[str, str], sets: tuple[int, int]) -> list[int]:
        return {("a", "b", 0, 0): [2, 5, 9], ("a", "b", 0, 1): [7], ("a", "c", 0, 0): [0, 1, 2, 3, 4], ("b", "c", 1, 0): [6, 8]}[*tasks, *sets]

    class Start(random.Random):
        def __init__(self, start: float) -> None:
            super().__init__(0)
            self.start = start

        def random(self) -> float:
            return self.start

    def test_every_run_is_drawn_as_often_as_it_counts(self) -> None:
        """In the average over pairs, a run counts the less the more ways its pair has."""
        grid, number = 2000, 7
        often: Counter[Draw] = Counter()
        for step in range(grid):
            drawn = draw_runs(self.ROWS, number, self.Start((step + 0.5) / grid), self.news)
            self.assertEqual(len(drawn), number)
            often.update(drawn)
        weights = {Draw(NAME, tuple(row["tasks"]), (a, b), timing): 1 / row["ways"] for row in self.ROWS for a, b, _n in row["with_news"] for timing in self.news(NAME, tuple(row["tasks"]), (a, b))}
        self.assertEqual(set(often), set(weights))
        for draw, weight in weights.items():
            self.assertAlmostEqual(often[draw] / grid, number * weight / sum(weights.values()), delta=0.01)

    def test_nothing_to_draw(self) -> None:
        self.assertEqual(draw_runs([{**row, "with_news": []} for row in self.ROWS], 5, random.Random(1), self.news), [])


class AddedUpTests(unittest.TestCase):
    """Three tasks, so three pairs. The numbers are worked out by hand."""

    def rows(self) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        one, other, look = "add-5-apples", "add-7-apples", "look-apples"
        forecast = {"tasks": {NAME: [one, other, look]}, "pairs": [
            {"database": NAME, "tasks": [one, other], "error": 0.3, "news": 0.6}, {"database": NAME, "tasks": [one, look], "error": 0.0, "news": 0.3},
        ]}
        cost = {"kind": "news", "requests": 2, "requests_for_the_turns": 1, "requests_of_the_whole_run": 8, "notes": []}
        rows = [{"tasks": [one, other], "error": True, **cost}, {"tasks": [one, other], "error": False, **cost}, {"tasks": [one, look], "error": False, **cost, "notes": ["stopped"]}, {"tasks": [one, look], "error": False, **cost}]
        return forecast, [{**row, "double_booking": False, "only_by_overlap": row["error"]} for row in rows]

    def test_both_parts(self) -> None:
        found = both_parts(NAME, *self.rows())
        self.assertEqual((found["pairs"], found["pairs_at_risk"], found["pairs_with_news"], found["runs_that_went_on"], found["errors_among_them"]), (3, 1, 2, 4, 1))
        self.assertAlmostEqual(found["errors_without_news"]["value"], 0.1)
        self.assertAlmostEqual(found["news"]["value"], 0.3)
        self.assertAlmostEqual(found["at_most"], 0.4)
        self.assertAlmostEqual(found["errors_after_news"]["value"], 0.3 / 4)
        self.assertAlmostEqual(found["all_errors"]["value"], 0.175)
        self.assertAlmostEqual(found["whole_runs_that_would_say_as_much"], 0.175 * 0.825 * 4 / (0.3**2 * 0.25 * 0.75))
        self.assertEqual((found["requests"], found["requests_for_the_turns"], found["requests_of_the_whole_run"], found["notes"]), (8, 4, 32, {"stopped": 1}))
        self.assertEqual(set(found["errors_after_news"]), {"value"})  # no interval of its own
        self.assertAlmostEqual(found["all_errors"]["at_most"]["value"], 0.1 + 0.3 * 0.7513953742698, places=6)  # Clopper and Pearson for 1 of 4

    def test_errors_that_a_turn_leaves_too_can_be_left_out(self) -> None:
        forecast, rows = self.rows()
        pair, checks = rows[0]["tasks"], {"kind": "in_error", "error": True, "double_booking": False, "requests_for_the_turns": 7}
        checked = [{"tasks": pair, "only_by_overlap": only, **checks} for only in (True, False, True, True)]
        found = both_parts(NAME, forecast, [*rows, *checked])
        self.assertEqual(found["all_errors"], both_parts(NAME, forecast, rows)["all_errors"])
        self.assertAlmostEqual(found["only_by_overlap"]["value"], 0.1 * 3 / 4 + 0.3 / 4)
        self.assertAlmostEqual(found["only_by_overlap"]["at_most"]["value"], 0.075 + 0.3 * 0.7513953742698, places=6)
        self.assertEqual((found["errors_without_news_checked"], found["only_by_overlap_among_them"], found["requests_to_check_them"], found["requests_for_the_turns"]), (4, 3, 28, 4))
        without_news = both_parts(NAME, forecast, [{**row, "only_by_overlap": False} for row in rows] + checked)
        self.assertAlmostEqual(without_news["only_by_overlap"]["value"], 0.075)

    def test_errors_of_which_none_was_checked(self) -> None:
        """All checked runs are of one pair. For the interval, the other pair counts as if its errors were like those."""
        one, other, look = tasks = ["add-5-apples", "add-7-apples", "look-apples"]
        pairs = [{"database": NAME, "tasks": [one, two], "error": error, "news": 0.0} for two, error in ((other, 0.3), (look, 0.1))]
        rows = [{"kind": "in_error", "tasks": [one, other], "error": True, "double_booking": False, "only_by_overlap": only, "requests_for_the_turns": 7} for only in (True, False, True, True)]
        found = both_parts(NAME, {"tasks": {NAME: tasks}, "pairs": pairs}, rows)["only_by_overlap"]
        without = {"": 0.4 / 3 * 3 / 4, one: 0.0, other: 0.1 * 3 / 4, look: 0.3 * 3 / 4}
        by_hand = with_interval(without.__getitem__, tasks)
        self.assertAlmostEqual(found["value"], by_hand["value"])
        for ours, theirs in zip(found["interval_95"], by_hand["interval_95"], strict=True):
            self.assertAlmostEqual(ours, theirs)

    def test_double_bookings_stand_apart(self) -> None:
        """Rule 16. One of the four drawn runs with news is one, and the runs alone tell the others."""
        forecast, rows = self.rows()
        forecast["pairs"][0]["double_booking"] = 0.06
        with mock.patch.object(STORE.tools, "double_bookings", None, create=True):
            found = both_parts(NAME, forecast, [{**row, "double_booking": row["error"]} for row in rows])
        self.assertAlmostEqual(found["double_bookings_without_news"]["value"], 0.02)
        self.assertAlmostEqual(found["double_bookings"]["value"], 0.02 + 0.3 / 4)
        self.assertAlmostEqual(found["double_bookings"]["at_most"]["value"], 0.02 + 0.3 * 0.7513953742698, places=6)
        without = both_parts(NAME, forecast, rows)  # this store has no meetings
        self.assertEqual((found["all_errors"], [what for what in found if what not in without]), (without["all_errors"], ["double_bookings_without_news", "double_bookings"]))

    def test_no_number_where_it_would_mean_nothing(self) -> None:
        self.assertEqual(measures_of(STORE), ["all_errors", "only_by_overlap"])
        self.assertEqual(measures_of(replace(STORE, benchmark="tau2-bench")), ["all_errors"])
        with mock.patch.object(STORE.tools, "double_bookings", None, create=True):
            self.assertEqual(measures_of(STORE), ["all_errors", "double_bookings", "only_by_overlap"])

    def test_every_kind_of_pair_counts_the_same(self) -> None:
        """Rule 15. Here ten tasks come from two templates, so there are three kinds, with 1, 16 and 28 pairs."""
        kinds = {**dict.fromkeys("ab", "small"), **dict.fromkeys("cdefghij", "large")}
        source = replace(STORE, kinds=kinds)
        pairs = [("a", "b", 0.5, 0.2), ("a", "c", 0.4, 0.4), ("c", "d", 0.0, 0.6)]
        forecast = {"tasks": {NAME: list(kinds)}, "pairs": [{"database": NAME, "tasks": [a, b], "error": error, "news": news} for a, b, error, news in pairs]}
        cost = {"kind": "news", "double_booking": False, "only_by_overlap": False, "requests": 1, "requests_for_the_turns": 0, "requests_of_the_whole_run": 1, "notes": []}
        rows = [{"tasks": tasks, "error": error, **cost} for tasks, error in ((("a", "b"), True), (("a", "c"), False), (("a", "c"), True), (("c", "d"), False))]
        with mock.patch.object(study_after_news, "database", lambda _name: source):
            found = both_parts(NAME, forecast, rows)
        before = (0.5 / 1 + 0.4 / 16 + 0.0 / 28) / 3
        self.assertEqual((found["pairs"], found["over_kinds_of_pairs"]["kinds"]), (45, 3))
        self.assertAlmostEqual(found["over_kinds_of_pairs"]["errors_without_news"], before)
        self.assertAlmostEqual(found["over_kinds_of_pairs"]["all_errors"], before + 1.2 * (1 / 1 + 1 / 16) / 3 / 4)  # all news together is 1.2 pairs, and each draw stands for a quarter
        self.assertAlmostEqual(found["all_errors"]["value"], (0.9 + 1.2 * 2 / 4) / 45)

    def test_no_error_after_news_is_not_the_same_as_no_chance(self) -> None:
        forecast, rows = self.rows()
        found = both_parts(NAME, forecast, [{**row, "error": False} for row in rows])
        self.assertAlmostEqual(found["all_errors"]["value"], 0.1)
        self.assertAlmostEqual(found["all_errors"]["at_most"]["value"], 0.1 + 0.3 * (1 - 0.05**0.25))

    def test_the_highest_chance(self) -> None:
        self.assertAlmostEqual(highest_chance(0, 200), 1 - 0.05 ** (1 / 200), places=8)
        for wrong, runs in ((1, 4), (3, 20), (7, 9)):  # with this chance, so few errors have a probability of 5%
            chance = highest_chance(wrong, runs)
            self.assertAlmostEqual(sum(math.comb(runs, n) * chance**n * (1 - chance) ** (runs - n) for n in range(wrong + 1)), 0.05, places=6)
        self.assertAlmostEqual(highest_chance(4, 4), 1)
        self.assertAlmostEqual(lowest_chance(200, 200, 0.025), 0.025 ** (1 / 200), places=8)
        self.assertAlmostEqual(lowest_chance(3, 20) + highest_chance(17, 20), 1)
        self.assertAlmostEqual(highest_chance(0, 5000), 1 - 0.05 ** (1 / 5000), places=8)  # with so many runs, the numbers of ways are too large for a float
        self.assertAlmostEqual(highest_chance(2500, 5000), 0.5 + 1.645 * 0.5 / 5000**0.5, places=3)

    def test_which_interval_is_reported(self) -> None:
        self.assertEqual(to_report([0.1, 0.3], [0.2, 0.5], True), [0.1, 0.3])
        self.assertEqual(to_report([0.1, 0.3], [0.2, 0.5], False), [0.1, 0.5])  # nothing went wrong after news, but it might
        self.assertEqual(to_report([0.1, 0.6], [0.2, 0.5], False), [0.1, 0.6])  # never narrower than the plain one
        self.assertIsNone(to_report(None, [0.2, 0.5], True))  # one template is part of all errors
        self.assertIsNone(to_report(None, [0.2, 0.5], False))  # there is no error, or only before the news and with one template


class StageTests(unittest.TestCase):
    def test_all_errors_of_all_pairs(self) -> None:
        """The two stages as the study runs them, against the chances worked out by hand."""
        with tempfile.TemporaryDirectory() as folder, httpx.Client(base_url="https://rehearsal.invalid/v1", transport=stand_in()) as client:
            at = Context(Path(folder), STUDY, [NAME], "stand-in", {"max_tokens": 10}, label="test", parallel=4, workers=2)
            at.client, at.limits = client, Limits(float("inf"), 10**7, 0.0, 0.0)
            follow_stage(at, "alone")
            asked = at.model.log.attempts
            foretold = follow_stage(at, "forecast")
            said = foretold["summary"][NAME]
            self.assertEqual(foretold["controls"][NAME], {"pairs": 20, "runs_with_news": 0, "errors": 0, "refused": 0})
            self.assertEqual(at.model.log.attempts, asked)  # for free
            found = follow_stage(at, "continue")
            stored = json.loads((Path(folder) / "continue.json").read_text())
        every = len(list(combinations(STORE.tasks, 2)))
        without_news, news, after = (float(sum(chances(pair)[part] for pair in PAIRS) / every) for part in range(3))
        self.assertAlmostEqual(said["errors_without_news"]["value"], without_news)
        self.assertAlmostEqual(said["news"]["value"], news)
        summary = found["summary"][NAME]
        self.assertEqual((summary["pairs"], summary["runs_that_went_on"]), (every, 60))
        self.assertAlmostEqual(summary["all_errors"]["value"], without_news + after, delta=0.02)
        spent = summary["requests"] + summary["requests_for_the_turns"]
        self.assertEqual(at.model.log.attempts - asked, spent + summary["requests_to_check_them"])  # no reply is used for two drawn runs
        self.assertLess(spent, 0.75 * summary["requests_of_the_whole_run"])
        self.assertEqual(summary["errors_without_news_checked"], 100)
        self.assertEqual(summary["only_by_overlap"]["value"], summary["all_errors"]["value"])  # this store calls every end of a turn right
        self.assertEqual(stored["summary"][NAME], summary)
        self.assertEqual(len({row["own"] for row in found["runs"]}), len(found["runs"]))  # every drawn run has its own replies


if __name__ == "__main__":
    unittest.main()

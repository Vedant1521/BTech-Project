"""Step 4.36: errors after news, on a made-up store whose chances can be worked out by hand (docs/order-study-program.md)."""
from __future__ import annotations

import json
import math
import random
import sys
import tempfile
import unittest
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from fractions import Fraction
from functools import cache
from itertools import combinations, product
from pathlib import Path
from types import SimpleNamespace
from typing import Any, NamedTuple
from unittest import mock

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
for folder in ("src", "scripts", "tests"):
    if str(REPO_ROOT / folder) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / folder))

import run_order_study
import study_after_news
from live_agents.k1 import Limits, NotRecorded, ReplyLog
from live_agents.task_agent import OneReplyPerSet, TaskAgent
from order_study.databases import database
from order_study.practice import stand_in
from run_order_study import Context, Study, follow_stage
from study_after_news import (
    OTHER_TIMES, OWN, OWN_OF_NUMBERS, Draw, DrawJob, ForecastJob, Foretold, OwnReplies, agents_of, books_twice, both_parts, controls, double_bookings_by_request, draw_runs, forecast_pairs,
    foretell, go_on, highest_chance, if_numbers_matter, judge_of, lowest_chance, measures_of, numbers_to_draw, right_alone, take, timing_of, to_report, with_other_times,
)
from study_orders import EQUAL, LATER, LATEST_START_S, MEASURED, REAL, REAL_LATER, SLOWER, STEPS, StudyOrders, Timing, Unaware, run_alone, timed_steps, who_acts
from study_recorded_runs import on_a_log_scale, with_interval
from test_recorded_runs import ADD, ADD_7, look, put, replayed

NAME, SEED = "practice_checks", "order-study"
STORE = database(NAME)
TIMINGS, SETS = 200, 3
STUDY = Study(by_group=True, booking_apart=True, most_requests=300, sets_alone=SETS, continued_runs_with_checks=60)


def model(folder: str) -> OneReplyPerSet:
    client = httpx.Client(base_url="https://rehearsal.invalid/v1", transport=stand_in())
    return OneReplyPerSet(ReplyLog(Path(folder) / "replies.jsonl"), "stand-in", {"max_tokens": 10}, client=client, limits=Limits(float("inf"), 10**7, 0.0, 0.0))


class SetTimes(ReplyLog):
    """The stand-in answers at once. This log says how long each reply took, so that every chance can still be worked out by hand."""

    @staticmethod
    def ms(task: str, position: int, reply_set: int) -> int:
        """Only the time of the first reply depends on the reply set. So the times of later replies are known before they come."""
        return random.Random(f"{task}/{position}/{reply_set if position == 0 else 'any'}").randrange(500, 5000)

    def add(self, entry: dict[str, Any]) -> None:
        super().add({**entry, "ms": self.ms(entry["agent"], entry["position"], entry["draw"])} if "ms" in entry else entry)
        if "message" in entry:
            entry["ms"] = self.replies[entry["key"]]["ms"]  # the program goes on with this one


class ByHand(Timing):
    """The times of two agents that begin with these reply sets, as `SetTimes` gives them."""

    def __init__(self, tasks: tuple[str, str], sets: tuple[int, int], starts: tuple[float, float] = (0.0, 0.0)) -> None:
        super().__init__(SEED, 0)
        self.of, self.starts = tuple(zip(tasks, sets)), starts

    def start(self, agent: int) -> float:
        return self.starts[agent]

    def reply(self, agent: int, n: int) -> float:
        task, reply_set = self.of[agent]
        return SetTimes.ms(task, n, reply_set) / 1000

    def tool(self, _agent: int, _n: int) -> float:
        return 0.0


# --- The same store written a second time, with nothing taken from the program but the times


Want = tuple[str, int] | None  # add so many, set to so many, or only look


def want_of(task: str) -> Want:
    verb, *number, _item = task.split("-")
    return (verb, int(number[0])) if number else None


def changed(want: Want, number: int) -> int:
    return number if want is None else number + want[1] if want[0] == "add" else want[1]


class Undecided(Exception):
    """The stand-in decides by chance here."""


Decisions = dict[tuple[int, tuple[object, ...]], bool]


class Outcome(NamedTuple):
    number: int  # at the end
    news: bool  # somebody heard something else than alone
    refused: int  # so many changes
    replies: int  # of both agents together


def outcome(wants: tuple[Want, ...], timing: Timing, bad: Decisions, checks: bool = False) -> Outcome:
    """`bad` says for each decision whether it is the bad one: to put the own number back after a surprise, or to give up after a refusal.

    An agent that has heard the same decides the same, also with and without checks.
    """
    number, news, refused = 10, False, 0
    heard: tuple[list[object], ...] = ([], [])
    step, first, own, value = ["look"] * 2, [True] * 2, [0] * 2, [0] * 2
    looked, outdated = [False] * 2, [False] * 2
    due, made = [timing.start(agent) + timing.reply(agent, 0) + timing.tool(agent, 0) for agent in (0, 1)], [0, 0]

    def decide() -> bool:
        if (now := (agent, tuple(heard[agent]))) not in bad:
            raise Undecided(now)
        return bad[now]

    while able := [agent for agent in (0, 1) if step[agent] != "end"]:
        agent = min(able, key=due.__getitem__)
        want, other = wants[agent], 1 - agent
        if step[agent] == "look":
            looked[agent], outdated[agent] = True, False
            heard[agent].append(number)
            news |= number != 10
            value[agent], step[agent] = changed(want, number), "put" if want else "end"
        elif step[agent] == "look again":
            outdated[agent] = False
            heard[agent].append(number)
            news |= number != changed(want, 10)
            if number == own[agent]:
                step[agent] = "end"
            else:
                value[agent], step[agent], first[agent] = own[agent] if decide() else changed(want, number), "put", False
        elif checks and outdated[agent] and value[agent] != number:
            refused += 1
            heard[agent].append("refused")
            step[agent], first[agent] = "end" if decide() else "look", True
        else:
            outdated[other] |= looked[other] and value[agent] != number
            number = own[agent] = value[agent]
            heard[agent].append("saved")
            outdated[agent] = False
            step[agent] = "look again" if first[agent] else "end"
        made[agent] += 1
        due[agent] += timing.reply(agent, made[agent]) + timing.tool(agent, made[agent])
    return Outcome(number, news, refused, sum(made) + 2)  # after its last call, each agent says that it is done


def every_way(run: Callable[[Decisions], Any]) -> list[tuple[Fraction, Any]]:
    """With their chances. The stand-in decides badly once in three times."""
    todo: list[Decisions] = [{}]
    found = []
    while todo:
        bad = todo.pop()
        try:
            found.append((Fraction(2 ** list(bad.values()).count(False), 3 ** len(bad)), run(bad)))
        except Undecided as undecided:
            todo += [{**bad, undecided.args[0]: choice} for choice in (True, False)]
    return found


def every_outcome(wants: tuple[Want, ...], timing: Timing, checks: bool = False) -> list[tuple[Fraction, Outcome]]:
    return every_way(lambda bad: outcome(wants, timing, bad, checks))


def ends_of_the_turns(wants: tuple[Want, ...]) -> set[int]:
    return {changed(wants[1], changed(wants[0], 10)), changed(wants[0], changed(wants[1], 10))}


@cache
def by_kind(tasks: tuple[str, str], real: bool = False) -> dict[str, dict[int, tuple[Fraction, Fraction]]]:
    """For each kind of run its timings, and the chance that it goes wrong without and with checks.

    The timings are the 200 general ones. The `real` ones are those of `SetTimes`, one for each combination of the runs alone.
    """
    timings = [ByHand(tasks, sets) for sets in product(range(SETS), repeat=2)] if real else [timing_of(SEED, STORE, tasks, number) for number in range(TIMINGS)]
    wants = tuple(map(want_of, tasks))
    right = ends_of_the_turns(wants)
    found: dict[str, dict[int, tuple[Fraction, Fraction]]] = {"news": {}, "refused_in_error": {}, "refused_needlessly": {}, "same": {}}
    for number, timing in enumerate(timings if tasks[0].split("-")[-1] == tasks[1].split("-")[-1] else ()):
        plain, checked = (every_outcome(wants, timing, checks) for checks in (False, True))
        wrong, wrong_with = (sum((chance for chance, one in some if one.number not in right), Fraction(0)) for some in (plain, checked))
        news, refused = {one.news for _chance, one in plain}, {one.refused > 0 for _chance, one in checked}
        assert len(news) == 1 and (news == {True} or len(refused) == 1)
        kind = "news" if news == {True} else "same" if refused == {False} else "refused_in_error" if wrong else "refused_needlessly"
        found[kind][number] = wrong, wrong_with
    return found


def chances(tasks: tuple[str, str], real: bool = False) -> tuple[Fraction, Fraction, Fraction]:
    """Of an error without news, of news, and of an error after news."""
    found, timings = by_kind(tasks, real), SETS**2 if real else TIMINGS
    return (
        sum((wrong for kind in found if kind != "news" for wrong, _with in found[kind].values()), Fraction(0)) / timings,
        Fraction(len(found["news"]), timings), sum((wrong for wrong, _with in found["news"].values()), Fraction(0)) / timings,
    )


def side_by_side(asked: OneReplyPerSet, tasks: tuple[str, str], sets: tuple[int, int], more: float = 0.0) -> int:
    """The final number if both agents work at the same time and every reply takes its own time. Step by step, with none of the program's shortcuts.

    After something that an agent did not hear alone, each of its replies takes `more` seconds more, but never less than none.
    """
    agents, told, records = [STORE.agent(asked, task, n) for task, n in zip(tasks, sets)], [[], []], {}  # type: ignore[var-annotated]
    alone = [run_alone(STORE, agent).texts for agent in agents]
    due = [agent.step([]).seconds for agent in agents]
    while able := [agent for agent in (0, 1) if agents[agent].step(told[agent]).call]:
        agent = min(able, key=due.__getitem__)
        reply = STORE.tools.call(records, *agents[agent].step(told[agent]).call)  # type: ignore[misc]
        records = reply.changed
        told[agent].append(reply.text)
        took = agents[agent].step(told[agent]).seconds
        assert took is not None
        due[agent] += took if told[agent] == alone[agent][: len(told[agent])] else max(0.0, took + more)
    return int(records.get("stock", {}).get(tasks[0].split("-")[-1], 10))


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
            if any(one.news for _chance, one in found):
                continue
            ((_one, (end, *_others)),) = found
            row = go_on(source, self.model, Draw(NAME, tasks, (0, 1), number), timing)
            self.assertEqual((row["error"], row["damage"], row["requests"]), (True, end == 15, 0))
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
            self.assertEqual((row["error"], row["damage"]), (False, False))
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

    def test_a_drawn_run_without_a_number_keeps_its_own_times(self) -> None:
        timing = DrawJob(mock.Mock(), Draw(NAME, BOTH_ADD, (0, 1), None), SEED).timing()
        self.assertEqual((timing.kind, timing.start(0), timing.start(1)), (REAL, 0.0, 0.0))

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
        true = sum(float(sum(chance for chance, (end, *_others) in every_outcome(tuple(map(want_of, BOTH_ADD)), timing_of(SEED, STORE, BOTH_ADD, number)) if end != 22)) for number in numbers) / len(numbers)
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
                said = foretell(source, *self.alone(BOTH_ADD, (0, 1)), timings, lambda: judge_of(STORE, BOTH_ADD), write_checks=True, twice=lambda source=source: books_twice(source, BOTH_ADD))
                ends = {number: every_outcome(tuple(map(want_of, BOTH_ADD)), timings[number])[0][1][0] for number in said.in_error}
                self.assertEqual(set(ends.values()), {15, 17})  # one of the additions is lost
                self.assertEqual(said.double_bookings, [number for number, end in ends.items() if end == 15 and expected])
                others = [number for number, end in ends.items() if end == 17 or not expected]
                self.assertEqual((said.other_errors, said.refused_other_errors), (others, [number for number in others if number in said.refused_in_error]))
                self.assertEqual(said.refused_in_error, said.in_error)  # the checks refuse every change that would undo another one
                for number in said.in_error[:6]:
                    row = go_on(source, self.model, Draw(NAME, BOTH_ADD, (0, 1), number), timings[number])
                    self.assertEqual((row["error"], row["double_booking"]), (True, number in said.double_bookings))


class OwnTimesTests(unittest.TestCase):
    """Rule 5: every reply takes as long as it really took, and both agents start at once."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        client = httpx.Client(base_url="https://rehearsal.invalid/v1", transport=stand_in())
        self.model = OneReplyPerSet(SetTimes(Path(folder.name) / "replies.jsonl"), "stand-in", {"max_tokens": 10}, client=client, limits=Limits(float("inf"), 10**7, 0.0, 0.0))

    def alone(self, tasks: tuple[str, str], sets: tuple[int, int]) -> Any:
        return tuple(run_alone(STORE, STORE.agent(self.model, task, number)) for task, number in zip(tasks, sets))

    def test_the_wait_before_each_call(self) -> None:
        """Four replies. The first one holds two calls, and the call of the second one is broken, so the third call takes two replies."""
        call = {"function": {"name": "look", "arguments": '{"item": "figs"}'}}
        broken = {"function": {"name": "no such tool", "arguments": "{}"}}
        replies = [([call, call], 1000), ([broken], 2000), ([call], 500), ([], 4000)]
        asked = SimpleNamespace(reply=lambda messages, _tools, label, _set: {
            "key": str(label["position"]), "message": {"role": "assistant", "content": "", "tool_calls": replies[label["position"]][0]}, "finish_reason": "stop", "ms": replies[label["position"]][1],
        })
        agent = TaskAgent(asked, 0, {}, "", "", STORE.tools.schemas())  # type: ignore[arg-type]
        steps = [agent.step(["said"] * n) for n in range(4)]
        self.assertEqual([(step.call is not None, step.thinks, step.seconds) for step in steps], [(True, True, 1.0), (True, False, 0.0), (True, True, 2.5), (False, False, 4.0)])
        self.assertEqual(run_alone(database("practice"), agent).waits, [1.0, 0.0, 2.5])

    def test_the_times_come_from_the_log(self) -> None:
        run = self.alone(BOTH_ADD, (0, 1))[1]
        self.assertEqual(run.waits, [SetTimes.ms(BOTH_ADD[1], n, 1) / 1000 for n in range(len(run.calls))])
        for entry in self.model.log.replies.values():
            del entry["ms"]
        self.assertIsNone(self.alone(BOTH_ADD, (0, 1))[1].waits)  # nothing is made up

    def test_only_random_starts_are_random(self) -> None:
        """Everybody begins at once, except with random starts. There each agent begins at any moment of the 20 seconds, on its own."""
        starts = {kind: [tuple(Timing("test", n, kind).start(agent) for agent in (0, 1)) for n in range(400)] for kind in (MEASURED, REAL, REAL_LATER)}
        self.assertEqual(set(starts[MEASURED] + starts[REAL]), {(0.0, 0.0)})
        for agent in (0, 1):
            some = [pair[agent] for pair in starts[REAL_LATER]]
            self.assertTrue(0 <= min(some) < 1 and 19 < max(some) <= 20)
            self.assertAlmostEqual(sum(some) / 400, 10, delta=1.2)  # four standard errors
        self.assertAlmostEqual(sum(first < second for first, second in starts[REAL_LATER]) / 400, 0.5, delta=0.1)

    def test_who_acts_when(self) -> None:
        """These agents only look, so nobody is told anything new. Then the short way has to give the same order as following the run."""
        rng, seen = random.Random(4), set()
        for number in range(150):
            runs = []
            for _agent in (0, 1):
                thinks = [True] + [rng.random() < 0.6 for _ in range(rng.randrange(5))]
                calls = [look(rng.choice(("figs", "corn"))) for _ in thinks]
                runs.append(replayed(calls, thinks=thinks).run._replace(waits=[rng.choice((0.5, 1.0, 1.5)) if think else 0.0 for think in thinks]))  # so some act at the same moment
            for kind in (MEASURED, EQUAL, SLOWER, LATER, REAL, REAL_LATER):
                timing, alone = Timing("test", number, kind), Unaware(database("practice"), *runs, every_order=False)
                way = who_acts(runs, timing)
                self.assertEqual(way, tuple(agent for _state, agent in timed_steps(alone, timing)))
                seen.add((kind, way != tuple(sorted(way))))
        self.assertEqual(len(seen), 12)
        with self.assertRaises(AssertionError):  # here the order of the calls does not come from times
            who_acts(runs, Timing("test", 0, STEPS))

    def test_the_runs_alone_give_two_of_the_three_chances_exactly(self) -> None:
        kinds: Counter[str] = Counter()
        for tasks in PAIRS:
            by_hand = by_kind(tasks, real=True)
            for number, sets in enumerate(product(range(SETS), repeat=2)):
                said = foretell(STORE, *self.alone(tasks, sets), [timing_of(SEED, STORE, tasks, None)], lambda tasks=tasks: judge_of(STORE, tasks), write_checks=True)
                for kind in ("news", "refused_in_error", "refused_needlessly"):
                    self.assertEqual(getattr(said, kind), [0] if number in by_hand[kind] else [], (tasks, sets, kind))
                    kinds[kind] += number in by_hand[kind]
                wrong = any(by_hand[kind].get(number, (0,))[0] for kind in by_hand if kind != "news")
                self.assertEqual(said.in_error, [0] if wrong else [])
                kinds["error"] += wrong
        self.assertGreater(min(kinds.values()), 5, kinds)

    def test_after_the_news_every_new_reply_brings_its_own_time(self) -> None:
        """The program begins with the runs alone and asks only for what follows. The same as both agents at the same time from the start."""
        went_on = 0
        for tasks in PAIRS[:3]:
            right = {changed(want_of(tasks[1]), changed(want_of(tasks[0]), 10)), changed(want_of(tasks[0]), changed(want_of(tasks[1]), 10))}
            for sets in product(range(6), repeat=2):
                row = go_on(STORE, self.model, Draw(NAME, tasks, sets, None), timing_of(SEED, STORE, tasks, None))
                self.assertEqual(row["error"], side_by_side(self.model, tasks, sets) not in right, (tasks, sets))
                went_on += row["requests"] > 0
        self.assertGreater(went_on, 20)

    def test_other_times_after_news(self) -> None:
        """Every reply after news takes some seconds more or less. The program works that out next to the run itself, and the run stays as it was.

        With the times of these three pairs, faster and slower replies both change the end of some runs.
        """
        other_ends, more_requests = Counter[str](), 0
        for tasks in (pair for pair in PAIRS if "dates" in pair[0] and "look" not in pair[1]):
            right = {changed(want_of(tasks[1]), changed(want_of(tasks[0]), 10)), changed(want_of(tasks[0]), changed(want_of(tasks[1]), 10))}
            for sets in product(range(5), repeat=2):
                draw, timing = Draw(NAME, tasks, sets, None), timing_of(SEED, STORE, tasks, None)
                plain = go_on(STORE, self.model, draw, timing)
                row = go_on(STORE, self.model, draw, timing, OTHER_TIMES)
                self.assertEqual({what: row[what] for what in plain}, plain)
                for more in OTHER_TIMES:
                    some = row["with_other_times"][f"{more:+g}"]
                    self.assertEqual(some["error"], side_by_side(self.model, tasks, sets, more) not in right, (tasks, sets, more))
                    self.assertLessEqual(some["damage"], some["error"])
                    self.assertTrue(some["other_order"] or some["error"] == row["error"])
                    self.assertFalse(some["other_order"] and not plain["requests"])  # without news, nothing is new
                    other_ends[f"{more:+g}"] += some["error"] != row["error"]
                more_requests += row["requests_for_other_times"]
        self.assertGreater(min(other_ends[f"{more:+g}"] for more in OTHER_TIMES), 0, other_ends)
        self.assertGreater(more_requests, 0)

    def test_the_new_times_matter(self) -> None:
        """The same replies, but after the news they take a hundred times as long, or no time. So another agent is first, and some runs end in another way."""
        ends = []
        for times in (0.01, 100):
            with mock.patch.object(SetTimes, "ms", staticmethod(lambda task, position, reply_set, times=times, usual=SetTimes.ms: int(usual(task, position, reply_set) * (times if position > 1 and task == BOTH_ADD[0] else 1)))), tempfile.TemporaryDirectory() as folder:
                self.model.log = SetTimes(Path(folder) / "replies.jsonl")
                ends.append([side_by_side(self.model, BOTH_ADD, (n, n)) for n in range(30)])
                rows = [go_on(STORE, self.model, Draw(NAME, BOTH_ADD, (n, n), None), timing_of(SEED, STORE, BOTH_ADD, None))["error"] for n in range(30)]
                self.assertEqual(rows, [end != 22 for end in ends[-1]])
        self.assertNotEqual(*ends)


class ForecastRowTests(unittest.TestCase):
    """What the runs alone say about a pair of tasks, if each task was done several times."""

    def setUp(self) -> None:
        self.source = database("practice")
        self.short, self.long, self.other = (
            replayed(calls).run for calls in ([look("figs"), put("figs", 15)], [look("figs"), look("corn"), put("figs", 15)], [look("figs"), put("figs", 17)])
        )
        self.addCleanup(take, {})

    def rows(self, some: list[Any], others: list[Any], **settings: Any) -> tuple[list[dict[str, Any]], int]:
        """The rows, and how often two runs were followed. Without times, as for published runs, only the general ones are left."""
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

    def test_other_calls_in_the_same_order_are_followed_anew(self) -> None:
        """Both runs act at the same moments, so the calls come in the same order. The first one loses its change, and the second one only looks."""
        lost, looks = (run._replace(waits=[1.0, 2.0]) for run in (self.short, replayed([look("figs"), look("figs")]).run))
        for some, wrong in (([lost, looks], 0), ([looks, lost], 1)):
            (row,), _followed = self.rows(some, [self.other._replace(waits=[2.0, 2.0])], own_times=True)
            self.assertEqual((row["ways"], row["with_in_error"], row["with_news"]), (2, [[wrong, 0, 1]], []))

    def test_every_combination_has_its_own_times(self) -> None:
        """Three runs with the same calls. The other agent looks after 2 seconds and writes after 4.

        If ours looks before that and writes in between, its change is lost. If it writes before the other one looks, that one sees a new number, and
        if it looks after 4 seconds, so does ours. If it writes last, the other change is lost.
        """
        lost, first, after, last = (self.short._replace(waits=waits) for waits in ([1.0, 2.0], [0.5, 0.5], [5.0, 1.0], [1.0, 9.0]))
        other = self.other._replace(waits=[2.0, 2.0])
        (row,), _followed = self.rows([lost, first, None, after, last], [None, other], own_times=True)
        self.assertEqual((row["ways"], row["with_in_error"], row["with_news"]), (4, [[0, 1, 1], [4, 1, 1]], [[1, 1, 1], [3, 1, 1]]))
        self.assertEqual((row["error"], row["news"], row["other_error"], row["double_booking"]), (0.5, 0.5, 0.5, 0))
        self.assertNotIn("beside", row)

    def test_other_times_stand_next_to_it(self) -> None:
        """This pair never meets with its own times. With general times it does, and the same as if nobody had measured any. A late start changes it as well."""
        ours, other = self.short._replace(waits=[0.5, 0.5]), replayed([put("figs", 3)]).run._replace(waits=[0.7])
        looks_late = self.short._replace(waits=[9.0, 0.5])
        take({("practice", ADD): [ours, looks_late], ("practice", ADD_7): [other]})
        (row,) = forecast_pairs(ForecastJob("practice", ADD, (ADD_7,), SEED, TIMINGS, own_times=True, beside=True))
        (general,), _followed = self.rows([ours, looks_late], [other])
        self.assertEqual(row["beside"]["general_times"], {what: general[what] for what in ("error", "double_booking", "news")})
        self.assertGreater(general["news"], 0)
        news = errors = 0
        for n in range(TIMINGS):
            timing = Timing(f"{SEED}/practice/{ADD}/{ADD_7}", n, REAL_LATER)
            start, late = timing.start(0), timing.start(1)
            self.assertTrue(0 <= min(start, late) and max(start, late) <= LATEST_START_S)
            for looks in (0.5, 9.0):
                news += late + 0.7 < start + looks
                errors += start + looks < late + 0.7 < start + looks + 0.5  # its change is lost between our look and our own change
        self.assertAlmostEqual(row["beside"]["random_starts"]["news"], news / (2 * TIMINGS))
        self.assertAlmostEqual(row["beside"]["random_starts"]["error"], errors / (2 * TIMINGS))
        self.assertGreater(errors, 0)

    def test_a_pair_that_only_other_times_put_at_risk_is_kept(self) -> None:
        """Otherwise the results with other times would be too low."""
        ours, other = self.short._replace(waits=[0.5, 0.5]), replayed([put("figs", 3)]).run._replace(waits=[7.0])
        take({("practice", ADD): [ours], ("practice", ADD_7): [other]})
        (row,) = forecast_pairs(ForecastJob("practice", ADD, (ADD_7,), SEED, TIMINGS, own_times=True, beside=True))
        self.assertEqual((row["error"], row["news"], row["with_news"]), (0, 0, []))
        self.assertGreater(row["beside"]["general_times"]["news"], 0)
        (row,) = forecast_pairs(ForecastJob("practice", ADD, (ADD_7,), SEED, TIMINGS, own_times=True))
        self.assertEqual({what for what in study_after_news.SHARES if row[what]}, {"order_can_matter"})  # the second agent of a turn is told something new

    def test_published_runs_have_no_other_general_times(self) -> None:
        (row,), _followed = self.rows([self.short], [self.other], beside=True)
        self.assertEqual(set(row["beside"]), {"random_starts"})


def note(text: str) -> Any:
    return "write_note", {"text": text}


class AnotherNumberTests(unittest.TestCase):
    """Assumption A6: an agent that only hears another number of a new record goes on as if it had heard nothing new. The second note of a run gets the number 2."""

    def setUp(self) -> None:
        self.source, self.cross = database("practice"), ("cross_out", {"note": "1"})

    def said(self, one: list[Any], other: list[Any], waits: tuple[list[float], list[float]], judge: bool = True) -> dict[str, list[int]]:
        runs = [replayed(calls).run._replace(waits=some[: len(calls)]) for calls, some in zip((one, other), waits)]
        found = foretell(self.source, *runs, [timing_of(SEED, self.source, ("a", "b"), None)], lambda: lambda *_all: judge)
        return {what: some for what, some in found._asdict().items() if some}

    def test_which_runs_these_are(self) -> None:
        early, late = [1.0, 1.0], [5.0, 1.0]
        for one, other, waits, expected in (
            ([note("a"), self.cross], [note("b"), self.cross], (early, late), ["number_then_calls"]), ([note("a"), self.cross], [note("b"), self.cross], (late, early), ["number_then_calls"]),
            ([note("a")], [note("b")], (early, late), ["number_at_the_end"]), ([note("a")], [note("b"), self.cross], (early, late), ["number_then_calls"]),
            ([note("a")], [note("b"), self.cross], (late, early), ["number_at_the_end"]), ([look("figs")], [look("figs")], (early, late), []),
        ):
            with self.subTest(one=len(one), other=len(other), waits=waits):
                self.assertEqual([*self.said(one, other, waits)], expected)

    def test_errors_and_news_come_first(self) -> None:
        """A lost change next to two notes. Such a run is an error already, or has news, and nothing has to be asked about its numbers."""
        one, other = [note("a"), look("figs"), put("figs", 15)], [note("b"), look("figs"), put("figs", 17)]
        together, later = ([1.0, 1.0, 5.0], [2.0, 1.0, 1.0]), ([1.0, 1.0, 1.0], [2.0, 9.0, 1.0])
        self.assertEqual(set(self.said(one, other, together, judge=False)), {"in_error", "order_can_matter"})
        self.assertEqual(set(self.said(one, other, later)), {"news", "order_can_matter"})

    def test_when_the_order_can_matter(self) -> None:
        """Also if this run is right and has no news, but a turn has some."""
        one, other = [look("figs"), put("figs", 15)], [look("figs"), put("figs", 17)]
        self.assertEqual(set(self.said(one, other, ([1.0, 1.0], [1.5, 5.0]))), {"order_can_matter"})
        self.assertEqual(self.said(one, [look("corn"), put("corn", 17)], ([1.0, 1.0], [1.5, 5.0])), {})
        self.assertEqual(set(self.said([put("figs", 3)], [put("figs", 4)], ([1.0], [2.0]))), {"order_can_matter"})  # no news in any order, but two ends

    def go_on(self, second: dict[tuple[str, ...], Any], judge: bool, sets: tuple[int, int] = (0, 1)) -> dict[str, Any]:
        """The first agent writes its note after 1 second and sets the figs after 10. The second one writes its note after 2. What it does then is given."""
        first = {(): note("a"), ("Note 1 saved.",): put("figs", 3)}
        used: list[int] = []

        def reply(messages: list[dict[str, Any]], _tools: Any, label: dict[str, Any], reply_set: int) -> dict[str, Any]:
            told = tuple(message["content"] for message in messages if message["role"] == "tool")
            call, ms = (first if label["agent"] == "note-0" else second).get(told), (1000, 9000)[len(told) > 0] if label["agent"] == "note-0" else (2000, 500)[len(told) > 0]
            used.append(reply_set)
            return {"key": f"{label['agent']}/{told}/{reply_set}", "ms": ms, "finish_reason": "stop", "message": {"role": "assistant", "content": "" if call else "Done.", "tool_calls": [{"function": {"name": call[0], "arguments": json.dumps(call[1])}}] if call else []}}

        source = replace(self.source, judge=lambda _one, _other: lambda *_all: judge)
        row = go_on(source, SimpleNamespace(reply=reply), Draw("practice", ("note-0", "note-1"), sets, None, own=OWN_OF_NUMBERS["number_at_the_end"]), timing_of(SEED, source, ("note-0", "note-1"), None))  # type: ignore[arg-type]
        self.assertEqual({number for number in used if number > 2}, {900_000})  # every new reply is its own
        return row

    def test_the_model_is_asked_what_it_does_with_the_other_number(self) -> None:
        """If it says that it is done, as it did alone, A6 holds. If it looks at the figs before they are set, no turn explains what it heard."""
        good = self.go_on({(): note("b")}, judge=False)
        self.assertEqual((good["error"], good["requests"]), (False, 1))
        surprised: dict[tuple[str, ...], Any] = {(): note("b"), ("Note 2 saved.",): look("figs")}
        bad = self.go_on(surprised, judge=False)
        self.assertEqual((bad["error"], bad["damage"], bad["requests"]), (True, False, 2))  # its records are those of a turn
        self.assertFalse(self.go_on(surprised, judge=True)["error"])

    def test_the_numbers_of_the_sets_do_not_overlap(self) -> None:
        starts = sorted((OWN | OWN_OF_NUMBERS).values())
        self.assertEqual(starts, [100_000, 200_000, 300_000, 400_000, 800_000, 900_000])


NOTHING = {"runs_with_news": 0, "errors": 0, "refused": 0, "with_another_number": 0, "order_can_matter": 0}


class ControlTests(unittest.TestCase):
    """Rule 3: nothing may happen in pairs that share no written record."""

    def at(self, folder: str) -> tuple[Any, dict[Any, Any]]:
        asked = model(folder)
        runs = {(NAME, task): [run_alone(STORE, STORE.agent(asked, task, number)) for number in (0, 1)] for task in STORE.tasks}
        return mock.Mock(study=STUDY), runs

    def test_nothing_happens(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(controls(*self.at(folder), NAME), {"pairs": 20, **NOTHING})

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
        study = Study(by_group=True, booking_apart=True, most_requests=300, continued_runs=1, continued_runs_with_checks=2, errors_checked=3, refused_in_error=4, refused_needlessly=5, another_number_then_calls=6, another_number_at_the_end=7)
        self.assertEqual(numbers_to_draw(study, NAME), {"news": 2, "in_error": 3, "refused_in_error": 4, "refused_needlessly": 5, "number_then_calls": 6, "number_at_the_end": 7})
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

    class Places(random.Random):
        """The places in the list are the ones that we give."""

        def __init__(self, places: list[float]) -> None:
            super().__init__(0)
            self.places = iter(places)

        def random(self) -> float:
            return next(self.places)

    def test_every_run_is_drawn_as_often_as_it_counts(self) -> None:
        """In the average over pairs, a run counts the less the more ways its pair has."""
        grid = 14_000
        often = Counter(draw_runs(self.ROWS, grid, self.Places([(step + 0.5) / grid for step in range(grid)]), self.news))
        weights = {Draw(NAME, tuple(row["tasks"]), (a, b), timing): 1 / row["ways"] for row in self.ROWS for a, b, _n in row["with_news"] for timing in self.news(NAME, tuple(row["tasks"]), (a, b))}
        self.assertEqual(set(often), set(weights))
        for draw, weight in weights.items():
            self.assertAlmostEqual(often[draw] / grid, weight / sum(weights.values()), delta=0.0002)

    def test_no_draw_depends_on_another_one(self) -> None:
        """Every second run of the list goes wrong. So the number of wrong ones among 40 scatters like heads of 40 coins.

        With places that are equally far apart, it would nearly always be 20 (the way we drew until 31 December).
        """
        rows = [{"database": NAME, "tasks": ["a", "b"], "ways": 1, "with_news": [(0, 0, 100)]}]
        rng, samples = random.Random(5), 4000
        wrong = [sum(draw.timing % 2 for draw in draw_runs(rows, 40, rng, lambda *_run: range(100))) for _ in range(samples)]
        self.assertAlmostEqual(sum(wrong) / samples, 20, delta=0.2)
        self.assertAlmostEqual(sum((number - 20) ** 2 for number in wrong) / samples, 10, delta=0.8)

    def test_nothing_to_draw(self) -> None:
        self.assertEqual(draw_runs([{**row, "with_news": []} for row in self.ROWS], 5, random.Random(1), self.news), [])


class AddedUpTests(unittest.TestCase):
    """Three tasks, so three pairs. The numbers are worked out by hand."""

    def rows(self) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        one, other, look = "add-5-apples", "add-7-apples", "look-apples"
        forecast = {"tasks": {NAME: [one, other, look]}, "right_alone": {NAME: {one: [3, 3], other: [2, 3], look: [1, 3], "set-3-apples": [0, 3]}}, "pairs": [
            {"database": NAME, "tasks": [one, other], "error": 0.3, "other_error": 0.3, "news": 0.6}, {"database": NAME, "tasks": [one, look], "error": 0.0, "news": 0.3},
        ]}
        cost = {"kind": "news", "requests": 2, "requests_for_the_turns": 1, "requests_of_the_whole_run": 8, "notes": []}
        rows = [{"tasks": [one, other], "error": True, **cost}, {"tasks": [one, other], "error": False, **cost}, {"tasks": [one, look], "error": False, **cost, "notes": ["stopped"]}, {"tasks": [one, look], "error": False, **cost}]
        return forecast, [{**row, "double_booking": False, "damage": row["error"]} for row in rows]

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

    def test_damage_leaves_out_what_a_turn_leaves_too(self) -> None:
        forecast, rows = self.rows()
        pair, checks = rows[0]["tasks"], {"kind": "in_error", "error": True, "double_booking": False, "requests_for_the_turns": 7}
        checked = [{"tasks": pair, "damage": damage, **checks} for damage in (True, False, True, True)]
        found = both_parts(NAME, forecast, [*rows, *checked])
        self.assertEqual(found["all_errors"], both_parts(NAME, forecast, rows)["all_errors"])
        self.assertAlmostEqual(found["damage"]["value"], 0.1 * 3 / 4 + 0.3 / 4)
        self.assertAlmostEqual(found["damage_without_news"]["value"], 0.075)
        self.assertAlmostEqual(found["damage_after_news"]["value"], 0.075)
        self.assertAlmostEqual(found["damage"]["at_most"]["value"], 0.075 + 0.3 * 0.7513953742698, places=6)
        self.assertEqual((found["errors_without_news_checked"], found["damage_among_the_checked"], found["requests_to_check_them"], found["requests_for_the_turns"]), (4, 3, 28, 4))
        without_news = both_parts(NAME, forecast, [{**row, "damage": False} for row in rows] + checked)
        self.assertAlmostEqual(without_news["damage"]["value"], 0.075)
        self.assertEqual((without_news["errors_among_them"], without_news["damage_among_them"]), (1, 0))

    def test_among_all_combinations(self) -> None:
        """Rule 22. The first task was always done alone, the second one twice in three times, the look once, and a fourth task never. So there are six pairs."""
        found = both_parts(NAME, *self.rows())["over_all_combinations"]
        self.assertEqual(found["pairs"], 6)
        self.assertAlmostEqual(found["share_in_which_both_do_their_task"], (2 / 3 + 1 / 3 + 2 / 9) / 6)
        before, news = 0.3 * 2 / 3 / 6, (0.6 * 2 / 3 + 0.3 * 1 / 3) / 6
        self.assertAlmostEqual(found["errors_without_news"]["value"], before)
        self.assertAlmostEqual(found["all_errors"]["value"], before + news * (2 / 3) / (2 / 3 + 2 / 3 + 1 / 3 + 1 / 3))  # one of the first two runs went wrong, and they count twice as much
        self.assertNotIn("news", found)  # an agent that fails alone is told something new as well, but here nobody counted that

    def test_a_fair_draw_gives_the_true_rates(self) -> None:
        """A hundred runs of every pair, and all those that can go wrong are drawn once. Then nothing is left to chance, so every average has to be the true one."""
        rng, kinds = random.Random(8), {**dict.fromkeys("ab", "small"), **dict.fromkeys("cdef", "large")}
        says = {task: ("Book a meeting when I am free.",) if task in "ace" else ("Create an event at 3:30.",) for task in kinds}
        source, tasks = replace(STORE, kinds=kinds, says=says), list(kinds)
        right = {**{task: [rng.randrange(1, 4), 3] for task in tasks}, "g": [0, 3]}
        rows, pairs = [], []
        for pair in combinations(tasks, 2):
            some = []
            for kind, number in (("in_error", rng.choice((0, 7, 20))), ("news", rng.choice((0, 15, 40)))):
                for _ in range(number):
                    error = kind == "in_error" or rng.random() < 0.4
                    double = error and rng.random() < 0.5
                    some.append({"kind": kind, "tasks": pair, "error": error, "damage": error and rng.random() < 0.7, "double_booking": double, "requests": 0, "requests_for_the_turns": 0, "requests_of_the_whole_run": 0, "notes": []})
            before = [row for row in some if row["kind"] == "in_error"]
            pairs.append({
                "database": NAME, "tasks": list(pair), "error": len(before) / 100, "double_booking": sum(row["double_booking"] for row in before) / 100,
                "other_error": sum(not row["double_booking"] for row in before) / 100, "news": (len(some) - len(before)) / 100,
            })
            rows += some
        with mock.patch.object(study_after_news, "database", lambda _name: source), mock.patch.object(STORE.tools, "double_bookings", None, create=True):
            found = both_parts(NAME, {"tasks": {NAME: tasks}, "right_alone": {NAME: right}, "pairs": pairs}, rows)
        flags = {
            "damage": lambda row: row["damage"], "damage_without_double_bookings": lambda row: row["damage"] and not row["double_booking"], "all_errors": lambda row: row["error"],
            "all_errors_without_double_bookings": lambda row: row["error"] and not row["double_booking"], "double_bookings": lambda row: row["double_booking"],
        }
        size = {("small", "small"): 1, ("large", "small"): 8, ("large", "large"): 6}
        for measure, flag in flags.items():
            of = {pair: sum(bool(flag(row)) for row in rows if row["tasks"] == pair) / 100 for pair in combinations(tasks, 2)}
            self.assertGreater(sum(of.values()), 0)
            self.assertAlmostEqual(found[measure]["value"], sum(of.values()) / 15)
            self.assertAlmostEqual(found["over_kinds_of_pairs"][measure], sum(share / size[tuple(sorted(kinds[task] for task in pair))] for pair, share in of.items()) / 3)  # type: ignore[index]
            if measure == "double_bookings":
                asked = {name: sum(share for pair, share in of.items() if sum(task in "ace" for task in pair) == free) for free, name in ((0, "names the time / names the time"), (1, "asks for a free time / names the time"), (2, "asks for a free time / asks for a free time"))}
                self.assertEqual({name: round(share, 9) for name, share in found["double_bookings_by_request"].items()}, {name: round(share / 15, 9) for name, share in asked.items()})
            self.assertAlmostEqual(found["over_all_combinations"][measure]["value"], sum(share * right[a][0] / 3 * right[b][0] / 3 for (a, b), share in of.items()) / 21)

    def test_errors_of_which_none_was_checked(self) -> None:
        """If all checked errors are of one pair, nobody knows how those of the other pair end. So there is no interval."""
        one, other, look = tasks = ["add-5-apples", "add-7-apples", "look-apples"]
        pairs = [{"database": NAME, "tasks": [one, two], "error": error, "news": 0.0} for two, error in ((other, 0.3), (look, 0.1))]
        rows = [{"kind": "in_error", "tasks": [one, other], "error": True, "double_booking": False, "damage": damage, "requests_for_the_turns": 7} for damage in (True, False, True, True)]
        forecast = {"tasks": {NAME: tasks}, "right_alone": {NAME: dict.fromkeys(tasks, [1, 1])}, "pairs": pairs}
        found = both_parts(NAME, forecast, rows)
        self.assertAlmostEqual(found["damage"]["value"], 0.4 / 3 * 3 / 4)
        self.assertEqual([found["damage"][which] for which in ("interval_95", "interval_95_to_report")], [None, None])
        self.assertIsNotNone(found["all_errors"]["interval_95"])  # these need no check

        found = both_parts(NAME, forecast, [*rows, {**rows[0], "tasks": [one, look]}])["damage"]
        by_hand = with_interval({"": 0.4 / 3 * 4 / 5, one: 0.0, other: 0.1, look: 0.3 * 3 / 4}.__getitem__, tasks)
        self.assertAlmostEqual(found["value"], by_hand["value"])
        for ours, theirs in zip(found["interval_95"], by_hand["interval_95"], strict=True):
            self.assertAlmostEqual(ours, theirs)

    def test_double_bookings_stand_apart(self) -> None:
        """Rule 16. One of the four drawn runs with news is one, and the runs alone tell the others."""
        forecast, rows = self.rows()
        forecast["pairs"][0] |= {"double_booking": 0.06, "other_error": 0.24}
        with mock.patch.object(STORE.tools, "double_bookings", None, create=True):
            found = both_parts(NAME, forecast, [{**row, "double_booking": row["error"]} for row in rows])
        self.assertAlmostEqual(found["double_bookings_without_news"]["value"], 0.02)
        self.assertAlmostEqual(found["double_bookings"]["value"], 0.02 + 0.3 / 4)
        self.assertAlmostEqual(found["double_bookings"]["at_most"]["value"], 0.02 + 0.3 * 0.7513953742698, places=6)
        self.assertAlmostEqual(found["all_errors_without_double_bookings"]["value"], 0.08)
        self.assertAlmostEqual(found["all_errors_without_double_bookings"]["at_most"]["value"], 0.08 + 0.3 * (1 - 0.05**0.25))  # none of the four drawn runs is another error
        without = both_parts(NAME, forecast, rows)  # this store has no meetings
        self.assertEqual((found["all_errors"], {what for what in found if what not in without}), (without["all_errors"], {
            "double_bookings_without_news", "double_bookings", "double_bookings_by_request", "all_errors_without_double_bookings", "damage_without_double_bookings",
        }))

    def test_no_number_where_it_would_mean_nothing(self) -> None:
        no_judge = replace(STORE, benchmark="tau2-bench")
        self.assertEqual((measures_of(STORE), measures_of(no_judge)), (["damage", "all_errors"], ["all_errors"]))
        with mock.patch.object(STORE.tools, "double_bookings", None, create=True):
            self.assertEqual(measures_of(STORE), ["damage", "damage_without_double_bookings", "all_errors", "all_errors_without_double_bookings", "double_bookings"])

    def test_other_times_are_averaged_over_all_pairs(self) -> None:
        forecast, rows = self.rows()
        for row, error in zip(forecast["pairs"], (0.6, 0.3)):
            row["beside"] = {"general_times": {"error": error, "double_booking": 0.0, "news": 0.9}, "random_starts": {"error": 0.0, "double_booking": 0.0, "news": 0.3}}
        found = both_parts(NAME, forecast, rows)["with_other_times"]
        self.assertEqual({times: {what: round(share, 9) for what, share in some.items()} for times, some in found.items()}, {
            "general_times": {"errors_without_news": 0.3, "news": 0.6}, "random_starts": {"errors_without_news": 0.0, "news": 0.2},
        })

    def test_the_same_among_runs_in_which_the_order_can_matter(self) -> None:
        """Nine of ten runs of the first pair, three of ten of the second and none of the third. So it is 0.4 of all runs, and every rate is 2.5 times as high among them."""
        forecast, rows = self.rows()
        for row, share in zip(forecast["pairs"], (0.9, 0.3)):
            row["order_can_matter"] = share
        checked = [{"kind": "in_error", "tasks": rows[0]["tasks"], "error": True, "damage": damage, "double_booking": False, "requests_for_the_turns": 7} for damage in (True, False, True, True)]
        found, before = both_parts(NAME, forecast, [*rows, *checked]), both_parts(NAME, self.rows()[0], [*rows, *checked])
        self.assertAlmostEqual(found["order_can_matter"]["value"], 0.4)
        for measure in ("damage", "all_errors"):
            among = found[measure].pop("where_the_order_can_matter")
            self.assertAlmostEqual(among["value"], found[measure]["value"] / 0.4)
            self.assertIsNone(before[measure].pop("where_the_order_can_matter"))  # nobody counted these runs
            self.assertEqual(found[measure], before[measure])

    def test_the_interval_among_these_runs(self) -> None:
        """Five tasks. Leaving out one task changes both the errors and the runs among which they count, so the interval is made from the rates and not from the errors alone."""
        rng, tasks = random.Random(3), list(STORE.tasks)[:5]
        pairs = [{"database": NAME, "tasks": list(pair), "error": rng.randrange(1, 30) / 100, "news": rng.randrange(1, 30) / 100, "order_can_matter": rng.randrange(60, 100) / 100} for pair in combinations(tasks, 2)]
        cost = {"double_booking": False, "requests": 1, "requests_for_the_turns": 0, "requests_of_the_whole_run": 1, "notes": []}
        rows = [{"kind": "news", "tasks": row["tasks"], "error": wrong, "damage": wrong, **cost} for row in pairs for wrong in (True, False, False)]
        found = both_parts(NAME, {"tasks": {NAME: tasks}, "right_alone": {NAME: dict.fromkeys(tasks, [1, 1])}, "pairs": pairs}, rows)["all_errors"]

        def rate(left_out: str) -> float:
            some = [row for row in pairs if left_out not in row["tasks"]]
            return (sum(row["error"] for row in some) + sum(row["news"] for row in some) / 3) / sum(row["order_can_matter"] for row in some)

        among, by_hand = found["where_the_order_can_matter"], on_a_log_scale(rate, tasks)
        self.assertAlmostEqual(among["value"], rate(""))
        for ours, theirs in zip(among["interval_95_to_report"], by_hand, strict=True):
            self.assertAlmostEqual(ours, theirs)

    def test_every_kind_of_pair_counts_the_same(self) -> None:
        """Rule 15. Here ten tasks come from two templates, so there are three kinds, with 1, 16 and 28 pairs."""
        kinds = {**dict.fromkeys("ab", "small"), **dict.fromkeys("cdefghij", "large")}
        source = replace(STORE, kinds=kinds)
        pairs = [("a", "b", 0.5, 0.2), ("a", "c", 0.4, 0.4), ("c", "d", 0.0, 0.6)]
        forecast = {"tasks": {NAME: list(kinds)}, "right_alone": {NAME: dict.fromkeys(kinds, [1, 1])}, "pairs": [{"database": NAME, "tasks": [a, b], "error": error, "news": news} for a, b, error, news in pairs]}
        cost = {"kind": "news", "double_booking": False, "damage": False, "requests": 1, "requests_for_the_turns": 0, "requests_of_the_whole_run": 1, "notes": []}
        rows = [{"tasks": tasks, "error": error, **cost} for tasks, error in ((("a", "b"), True), (("a", "c"), False), (("a", "c"), True), (("c", "d"), False))]
        with mock.patch.object(study_after_news, "database", lambda _name: source):
            found = both_parts(NAME, forecast, rows)
        before = (0.5 / 1 + 0.4 / 16 + 0.0 / 28) / 3
        self.assertEqual((found["pairs"], found["over_kinds_of_pairs"]["kinds"]), (45, 3))
        self.assertAlmostEqual(found["over_kinds_of_pairs"]["errors_without_news"], before)
        news = (0.2 / 1 + 0.4 / 16 + 0.6 / 28) / 3
        self.assertAlmostEqual(found["over_kinds_of_pairs"]["all_errors"], before + news * (1 / 1 + 1 / 16) / (1 / 1 + 2 / 16 + 1 / 28))  # a drawn run counts the less the more pairs its kind has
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


class NextToTheMainNumbersTests(unittest.TestCase):
    """By hand, with the exact limits of Clopper and Pearson for 1 of 4 and 0 of 5."""

    MAIN = {"damage": {"value": 0.05, "interval_95_to_report": [0.03, 0.08]}, "all_errors": {"value": 0.06, "interval_95_to_report": None}}

    def drawn(self, kind: str, runs: int, errors: int, damage: int) -> list[dict[str, Any]]:
        return [{"kind": kind, "error": n < errors, "damage": n < damage, "requests": 2, "requests_for_the_turns": 1} for n in range(runs)]

    def test_without_the_assumption_about_numbers(self) -> None:
        shares = {"number_then_calls": 0.2, "number_at_the_end": 0.1}
        found = if_numbers_matter(shares, [*self.drawn("number_then_calls", 4, 2, 1), *self.drawn("number_at_the_end", 5, 0, 0)], self.MAIN)
        self.assertTrue(found["these_numbers_count"])
        self.assertEqual(found["by_kind"]["number_then_calls"], {"share_of_all_runs": 0.2, "runs": 4, "errors": 2, "damage": 1, "requests": 12})
        below, above = 0.2 * (0.25 - 0.0063094632), math.hypot(0.2 * (0.8058795505 - 0.25), 0.1 * 0.5218237501)
        damage = found["damage"]
        for got, expected in zip((damage["adds"]["value"], *damage["adds"]["interval_95"], damage["value"], *damage["interval_95"]), (0.05, 0.05 - below, 0.05 + above, 0.1, 0.1 - math.hypot(0.02, below), 0.1 + math.hypot(0.03, above))):
            self.assertAlmostEqual(got, expected, places=7)
        self.assertAlmostEqual(found["all_errors"]["value"], 0.06 + 0.2 * 2 / 4)
        self.assertIsNone(found["all_errors"]["interval_95"])  # the main number has none

    def test_if_every_agent_does_the_same_as_alone(self) -> None:
        found = if_numbers_matter({"number_then_calls": 0.2, "number_at_the_end": 0.0}, self.drawn("number_then_calls", 5, 0, 0), self.MAIN)
        self.assertFalse(found["these_numbers_count"])
        self.assertEqual((found["damage"]["value"], found["damage"]["adds"]["interval_95"][0], found["damage"]["interval_95"][0]), (0.05, 0.0, 0.03))
        self.assertAlmostEqual(found["damage"]["adds"]["interval_95"][1], 0.2 * 0.5218237501)
        nobody = if_numbers_matter({"number_then_calls": 0.2, "number_at_the_end": 0.0}, [], self.MAIN)["damage"]
        self.assertEqual((nobody["value"], nobody["adds"]["interval_95"]), (0.05, [0.0, 0.2]))  # nothing was drawn, so all of them could go wrong

    def test_other_times_after_news(self) -> None:
        """Ten runs with news, which are a fifth of all runs. Two did damage. With faster replies it would be one more, and with slower ones one less."""
        rows = [{
            "error": n < 3, "damage": n < 2, "requests_for_other_times": 1,
            "with_other_times": {"-3": {"other_order": n < 5, "error": n < 3, "damage": n < 3}, "+3": {"other_order": n == 1, "error": n < 2, "damage": n < 1}},
        } for n in range(10)]
        found = with_other_times(rows, {"damage": 0.05, "all_errors": 0.08}, 0.2)
        self.assertEqual((found["requests"], found["-3"]["runs_in_another_order"], found["+3"]["runs_in_another_order"]), (10, 5, 1))
        self.assertEqual([found[more]["damage_among_them"] for more in ("-3", "+3")], [3, 1])
        for more, what, expected in (("-3", "damage", 0.07), ("+3", "damage", 0.03), ("-3", "all_errors", 0.08), ("+3", "all_errors", 0.06)):
            self.assertAlmostEqual(found[more][what], expected)

    def test_which_requests_end_in_double_bookings(self) -> None:
        source = replace(STORE, says={"a": ("Book a meeting at the first time I'm free.",), "b": ("Schedule a meeting whenever I am free.",), "c": ("Create an event at 3:30.",), "d": ("Look up the apples.",)})
        pairs = [{"tasks": ["a", "b"], "double_booking": 0.5}, {"tasks": ["c", "a"], "double_booking": 0.25}, {"tasks": ["a", "d"]}]
        news_runs = [{"tasks": tasks, "double_booking": double} for tasks, double in ((("a", "b"), True), (("a", "c"), False), (("b", "a"), True), (("a", "d"), False))]
        found = double_bookings_by_request(source, pairs, 6, news_runs, 0.1)
        self.assertEqual([*found], ["asks for a free time / asks for a free time", "asks for a free time / names the time"])
        for value, expected in zip(found.values(), (0.5 / 6 + 0.1 * 2 / 4, 0.25 / 6)):
            self.assertAlmostEqual(value, expected)


class StageTests(unittest.TestCase):
    def test_all_errors_of_all_pairs(self) -> None:
        """The two stages as the study runs them, against the chances worked out by hand. Every reply takes the time that `SetTimes` gives it."""
        with (
            tempfile.TemporaryDirectory() as folder, httpx.Client(base_url="https://rehearsal.invalid/v1", transport=stand_in()) as client,
            mock.patch.object(run_order_study, "all_replies", SetTimes),
        ):
            at = Context(Path(folder), STUDY, [NAME], "stand-in", {"max_tokens": 10}, label="test", parallel=4, workers=2)
            at.client, at.limits = client, Limits(float("inf"), 10**7, 0.0, 0.0)
            follow_stage(at, "alone")
            asked = at.model.log.attempts
            foretold = follow_stage(at, "forecast")
            said = foretold["summary"][NAME]
            self.assertEqual(foretold["controls"][NAME], {"pairs": 20, **NOTHING})
            self.assertEqual(at.model.log.attempts, asked)  # for free
            found = follow_stage(at, "continue")
            stored = json.loads((Path(folder) / "continue.json").read_text())
        every = len(list(combinations(STORE.tasks, 2)))
        without_news, news, after = (float(sum(chances(pair, real=True)[part] for pair in PAIRS) / every) for part in range(3))
        self.assertGreater(min(without_news, news, after), 0.001)
        self.assertEqual(foretold["right_alone"][NAME], {task: [SETS, SETS] for task in STORE.tasks})
        for part, what in enumerate(("errors_without_news", "news")):  # the same as before anybody measured times
            self.assertAlmostEqual(said["with_other_times"]["general_times"][what], float(sum(chances(pair)[part] for pair in PAIRS) / every))
        self.assertAlmostEqual(said["errors_without_news"]["value"], without_news)
        self.assertAlmostEqual(said["news"]["value"], news)
        summary = found["summary"][NAME]
        self.assertEqual((summary["pairs"], summary["runs_that_went_on"]), (every, 60))
        self.assertAlmostEqual(summary["all_errors"]["value"], without_news + after, delta=0.02)
        spent = summary["requests"] + summary["requests_for_the_turns"]
        self.assertEqual(at.model.log.attempts - asked, spent + summary["requests_to_check_them"] + summary["with_other_times_after_news"]["requests"])  # no reply is used for two drawn runs
        self.assertLess(spent, 0.75 * summary["requests_of_the_whole_run"])
        self.assertEqual(summary["errors_without_news_checked"], 100)
        self.assertEqual(summary["damage"]["value"], summary["all_errors"]["value"])  # this store calls every end of a turn right
        self.assertAlmostEqual(summary["over_all_combinations"]["damage"]["value"], summary["damage"]["value"])  # nobody fails alone
        self.assertEqual({row["timing"] for row in found["runs"]}, {None})
        self.assertEqual(stored["summary"][NAME], summary)
        self.assertEqual(len({row["own"] for row in found["runs"]}), len(found["runs"]))  # every drawn run has its own replies


if __name__ == "__main__":
    unittest.main()

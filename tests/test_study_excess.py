"""L1b: wrong records when overlapping against wrong records in turn (scripts/study_excess.py, T11 in docs/order-theory.md).

The worlds at the top are followed a second time by a program of its own. It shares only the tools and the clock with
the study's program, fills in the agents' random choices one by one, takes no shortcut, and counts in fractions.
"""
from __future__ import annotations

import json
import math
import random
import sys
import tempfile
import unittest
from collections import Counter
from collections.abc import Callable, Iterator
from fractions import Fraction
from itertools import combinations, product
from pathlib import Path
from typing import Any
from unittest import mock

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
for folder in ("src", "scripts", "tests"):
    if str(REPO_ROOT / folder) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / folder))

import run_order_study
import study_after_news
import study_excess
from live_agents.k1 import Limits
from live_agents.task_agent import TaskAgent
from order_study.databases import Database
from order_study.practice import stand_in
from run_order_study import Context, follow_stage
from study_after_news import OWN, Draw, timing_of
from study_excess import EVERY, FAILED, KINDS, OFTEN, OVERLAP, OWN_FROM, POPULATIONS, RIGHT, TURN, PairsJob, excess, follow, look_at_pairs, signed_interval
from study_orders import run_alone
from study_together import TURNS
from test_order_theory import Numbers
from test_study_after_news import NAME, PAIRS, SEED, STORE, STUDY, SetTimes, chances
from workflow_specs.original_tools import Call, Changed

History = tuple[str, ...]
Law = Callable[[History], list["Call | None"]]  # after these replies the agent does one of these, each as likely as the others
Ends = tuple[str, str, str]
MOST_CALLS = 3
WORLDS = 12


class Tools(Numbers):
    names = [*Numbers.names]

    def double_bookings(self, changed: Changed) -> int:
        """In these worlds, x and y must not both have a number."""
        return int(len({"x", "y"} & set(changed.get("numbers", {}))) == 2)

    def schemas(self) -> list[dict[str, Any]]:
        return [{"name": name, "description": "", "inputSchema": {}} for name in self.names]


TOOLS = Tools()


class Undecided(Exception):
    """This choice of an agent is still open."""


class Choices:
    """Stands where the model is. A run alone makes the choices that its number says. All others come from `made`."""

    def __init__(self, laws: dict[str, Law], alone: Callable[[int, int, int], int]) -> None:
        self.laws, self.alone, self.made, self.used = laws, alone, {}, set()  # type: ignore[var-annotated]

    def reply(self, messages: list[dict[str, Any]], _tools: Any, label: dict[str, Any], reply_set: int) -> dict[str, Any]:
        agent, told = label["agent"], tuple(message["content"] for message in messages if message["role"] == "tool")
        options = self.laws[agent](told) if len(told) < MOST_CALLS else [None]
        if reply_set < 1000:
            choice = self.alone(reply_set, len(told), len(options))
        elif (agent, told) in self.made or len(options) == 1:
            choice = self.made.get((agent, told), 0)
            self.used.add((agent, told))
        else:
            raise Undecided((agent, told), len(options))
        call = options[choice]
        calls = [{"function": {"name": call[0], "arguments": json.dumps(call[1])}}] if call else []
        return {"key": f"{agent}/{told}/{reply_set}", "message": {"content": "" if calls else "Done.", "tool_calls": calls}, "finish_reason": "stop"}


class SmallWorld(Database):
    def agent(self, model: Any, task: str, reply_set: int) -> TaskAgent:
        return TaskAgent(model, reply_set, {"agent": task}, "", task, self.tools.schemas())


def world(tasks: list[str], good_alone: dict[str, set[str]], good: Callable[[str, str], set[str]], answers: Callable[[str, str], list[Changed]] | None = None) -> SmallWorld:
    return SmallWorld(
        "practice", "small", TOOLS, "", {task: (task,) for task in tasks}, 20, TOOLS.result,
        lambda task, _said, _calls, changed: TOOLS.result(changed) in good_alone[task], judge=lambda one, other: lambda result, *_more: result in good(one, other), answers_in_turn=answers,
    )


# --- The second program


Table = dict[tuple[str, History], "Call | None"]


def call_of(laws: dict[str, Law], table: Table, agent: str, told: History) -> Call | None:
    if len(told) == MOST_CALLS:
        return None
    if (agent, told) not in table:
        raise KeyError(agent, told)
    return table[agent, told]


def by_hand(laws: dict[str, Law], table: Table, pair: tuple[str, str], schedule: Any) -> tuple[Changed, tuple[History, History]]:
    """`schedule` is a Timing, or the agent that goes first."""
    told: list[History] = [(), ()]
    changed: Changed = {}
    calls = [call_of(laws, table, pair[0], ()), call_of(laws, table, pair[1], ())]
    ready = [0.0, 0.0] if isinstance(schedule, int) else [schedule.reply(agent, 0) + schedule.tool(agent, 0) for agent in (0, 1)]
    while calls != [None, None]:
        if isinstance(schedule, int):
            agent = schedule if calls[schedule] else 1 - schedule
        else:
            agent = 0 if calls[1] is None or (calls[0] is not None and ready[0] <= ready[1]) else 1
        reply = TOOLS.call(changed, *calls[agent])  # type: ignore[misc]
        changed, told[agent] = reply.changed, (*told[agent], reply.text)
        calls[agent] = call_of(laws, table, pair[agent], told[agent])
        if not isinstance(schedule, int):
            ready[agent] += schedule.reply(agent, len(told[agent])) + schedule.tool(agent, len(told[agent]))
    return changed, (told[0], told[1])


def alone_by_hand(laws: dict[str, Law], table: Table, agent: str) -> Changed:
    changed: Changed = {}
    told: History = ()
    while call := call_of(laws, table, agent, told):
        reply = TOOLS.call(changed, *call)
        changed, told = reply.changed, (*told, reply.text)
    return changed


def every_table(laws: dict[str, Law], see: Callable[[Table], Any]) -> Iterator[tuple[Fraction, Any]]:
    """What `see` finds, for all choices that it needs, with their chances."""
    todo: list[tuple[Fraction, Table]] = [(Fraction(1), {})]
    while todo:
        chance, table = todo.pop()
        try:
            yield chance, see(table)
        except KeyError as open_:
            agent, told = open_.args
            options = laws[agent](told)
            todo += [(chance / len(options), {**table, (agent, told): option}) for option in options]


def exactly(source: SmallWorld, laws: dict[str, Law], pair: tuple[str, str], timings: list[Any]) -> dict[str, dict[str, Fraction]]:
    """The chances of a pair in both populations."""
    assert source.judge
    judge = source.judge(*pair)
    clash = TOOLS.double_bookings
    usual = max(map(clash, source.answers_in_turn(*pair))) if source.answers_in_turn else 1

    def see(table: Table) -> Any:
        both = all(source.done(agent, "", [], alone_by_hand(laws, table, agent)) for agent in pair)
        ends = [by_hand(laws, table, pair, schedule)[0] for schedule in (*timings, 0, 1)]
        wrong = [not judge(TOOLS.result(end), [], [], {}) for end in ends]
        return both, wrong, [bad and clash(end) <= usual for bad, end in zip(wrong, ends)], [TOOLS.result(end) for end in ends]

    names = ("excess", "excess_without_double_bookings", "share", "overlapping", "first", "second", "damage", "one_turn_too")
    found = {population: dict.fromkeys(names, Fraction(0)) for population in (RIGHT, EVERY)}
    for chance, (both, wrong, other, ends) in every_table(laws, see):
        for population in (RIGHT, EVERY) if both else (EVERY,):
            now = found[population]
            now["share"] += chance
            for name, some in (("excess", wrong), ("excess_without_double_bookings", other)):
                now[name] += chance * (Fraction(sum(some[:-2]), len(timings)) - Fraction(some[-2] + some[-1], 2))
            now["overlapping"] += chance * Fraction(sum(wrong[:-2]), len(timings))
            now["first"] += chance * wrong[-2]
            now["second"] += chance * wrong[-1]
            now["one_turn_too"] += chance * Fraction(sum(bad and wrong[-2] != wrong[-1] for bad in wrong[:-2]), len(timings))
            now["damage"] += chance * Fraction(sum(bad and end not in ends[-2:] for bad, end in zip(wrong[:-2], ends)), len(timings))
    for some in found.values():
        for name in names:
            if name != "share" and some["share"]:
                some[name] /= some["share"]
    return found


# --- The study's program on such a world


def expected(source: SmallWorld, model: Choices, draw: Draw, timing: Any) -> dict[str, Any]:
    """`follow` for every choice that the model can make after the news. The averages of what the runs alone do not say."""
    todo: list[tuple[Fraction, dict[Any, int]]] = [(Fraction(1), {})]
    found = dict.fromkeys(("excess", "excess_without_double_bookings", *study_excess.AFTER_NEWS), Fraction(0))
    while todo:
        chance, model.made = todo.pop()
        try:
            row = follow(source, model, draw, timing)  # type: ignore[arg-type]
        except Undecided as open_:
            key, options = open_.args
            todo += [(chance / options, {**model.made, key: choice}) for choice in range(options)]
        else:
            for measure in found:
                found[measure] += chance * Fraction(row[measure])
    return found


def study_says(source: SmallWorld, laws: dict[str, Law], sets: dict[str, int], alone: Callable[[int, int, int], int], timings: int) -> dict[str, Any]:
    """The summary, if every combination that must go on is drawn exactly as often as it counts, with every choice of the model."""
    model, tasks = Choices(laws, alone), source.tasks
    runs = {("small", task): [(run := run_alone(source, source.agent(model, task, number)), source.done(task, run.said, run.calls, run.changed)) for number in range(sets[task])] for task in tasks}
    study_excess.take(runs)  # type: ignore[arg-type]
    pairs = [row for n, task in enumerate(tasks) for row in look_at_pairs(PairsJob("small", task, tuple(tasks[n + 1 :]), "seed", tuple(range(timings))))]
    alone_right = {task: [right for _run, right in runs["small", task]] for task in tasks}
    counted = {(row["tasks"][0], row["tasks"][1], kind): math.prod(len(alone_right[task]) if kind == FAILED else sum(alone_right[task]) for task in row["tasks"]) for row in pairs for kind in KINDS}
    multiple, drawn = math.lcm(*(some or 1 for some in counted.values())), []
    for row in pairs:
        for place, kind, pair in ((place, kind, tuple(row["tasks"])) for place, kind in enumerate(KINDS)):
            for (a, b, kinds, *_more), number in product(row["combinations"], range(timings)):
                if not kinds[place]:
                    continue
                draw, timing = Draw("small", pair, (a, b), number, OWN_FROM[TURN]), study_excess.timing_of("seed", source, pair, number)
                one, other = runs["small", pair[0]][a], runs["small", pair[1]][b]
                settled = study_excess.Settled(source, one[0], other[0], study_excess.Judged(source, pair))
                if study_excess.kind_of(settled.ends(one[0], other[0], timing), one[1] and other[1]) == kind:
                    drawn += [{"kind": kind, "tasks": list(pair), "sets": (a, b), "wrong": [0, 0, 0], "requests_when_overlapping": 0, "requests_in_turn": 0, **expected(source, model, draw, timing)}] * (
                        multiple // counted[(*pair, kind)]
                    )
    return excess("small", alone_right, pairs, drawn)


def coins(number: int, depth: int, options: int) -> int:
    """So 4 runs alone make all choices of two coins once."""
    return (number // options**depth) % options


def put(record: str, value: int) -> Call:
    return "put", {"record": record, "value": value}


def look(record: str = "x") -> Call:
    return "look", {"record": record}


def some_law(seed: str) -> Law:
    def law(told: History) -> list[Call | None]:
        rng = random.Random(f"{seed}/{told}")
        calls: list[Call | None] = [(tool, {"record": rng.choice("xy"), "value": rng.randint(1, 2)}) for tool in rng.choices(("look", "put", "add", "swap"), k=2)]
        return calls[:1] if len(told) == 2 else [calls[0], None] if told and rng.random() < 0.4 else calls

    return law


class InBothOrdersTests(unittest.TestCase):
    def setUp(self) -> None:
        self.source: SmallWorld | None = None
        for module in (study_excess, study_after_news):
            patch = mock.patch.object(module, "database", lambda _name: self.source)
            patch.start()
            self.addCleanup(patch.stop)

    def test_random_worlds(self) -> None:
        """Three tasks, so three pairs. What the study's program says is exactly the average of the chances of all pairs, in both populations and for both measures."""
        above = below = failed = settled_wrong = 0
        for number in range(WORLDS):
            rng, tasks, timings = random.Random(f"excess/{number}"), ["a", "b", "c"], 2
            laws = {task: some_law(f"{number}/{task}") for task in tasks}
            ends = {task: sorted({TOOLS.result(end) for _chance, end in every_table(laws, lambda table, task=task: alone_by_hand(laws, table, task))}) for task in tasks}  # type: ignore[misc]
            good_alone = {task: set(rng.sample(some, max(1, len(some) - 1))) for task, some in ends.items()}
            results = [TOOLS.result({"numbers": numbers} if (numbers := {record: value for record, value in zip("xy", some) if value}) else {}) for some in product(range(4), repeat=2)]
            good = {pair: set(rng.sample(results, 6)) for pair in combinations(tasks, 2)}
            answers = {pair: [json.loads(rng.choice(results)) for _turn in (0, 1)] for pair in combinations(tasks, 2)}
            self.source = world(tasks, good_alone, lambda one, other: good[one, other], lambda one, other: answers[one, other])
            exact = {pair: exactly(self.source, laws, pair, [timing_of("seed", self.source, pair, n) for n in range(timings)]) for pair in combinations(tasks, 2)}
            found = study_says(self.source, laws, dict.fromkeys(tasks, 4), coins, timings)
            for population in (RIGHT, EVERY):
                self.assertEqual(found[population]["pairs"], 3)
                for measure in study_excess.MEASURES:
                    true = sum(some[population][measure] for some in exact.values()) / 3
                    self.assertAlmostEqual(found[population][measure]["value"], float(true), 9, (number, population, measure))
                    above += true > 0
                    below += true < 0
            for some in (some[population] for some in exact.values() for population in (RIGHT, EVERY)):
                self.assertLessEqual(some["excess"], some["damage"] + some["one_turn_too"] / 2)  # the fourth part of T11
                self.assertEqual(some["excess"], some["overlapping"] - (some["first"] + some["second"]) / 2)  # the first part
            failed += any(some[RIGHT]["share"] < 1 for some in exact.values())
            settled_wrong += found[RIGHT]["known_from_the_runs_alone"] != 0
        self.assertGreater(min(above, below, failed, settled_wrong), 1)  # so every case that matters came up often

    def example(self, laws: dict[str, Law], good: set[str], sets_of_b: int = 1, alone_right: dict[str, set[str]] | None = None) -> dict[str, dict[str, Fraction]]:
        """One pair in which a's change comes between the two looks of b. The study's program has to agree with the count by hand."""
        every = {TOOLS.result(end) for agent in "ab" for _chance, end in every_table(laws, lambda table, agent=agent: alone_by_hand(laws, table, agent))}  # type: ignore[misc]
        self.source = world(["a", "b"], alone_right or {"a": every, "b": every}, lambda _one, _other: good)
        between = next(n for n in range(5000) if self.order(n, laws) == self.WAY)
        with mock.patch.object(study_excess, "timing_of", lambda _seed, source, tasks, _number: timing_of("seed", source, tasks, between)):
            found = study_says(self.source, laws, {"a": 1, "b": sets_of_b}, lambda number, _depth, options: number % options, 1)
        exact = exactly(self.source, laws, ("a", "b"), [timing_of("seed", self.source, ("a", "b"), between)])
        for population in (RIGHT, EVERY):
            if exact[population]["share"]:
                self.assertAlmostEqual(found[population]["excess"]["value"], float(exact[population]["excess"]), 9)
            else:
                self.assertEqual((found[population]["pairs"], found[population]["excess"]["value"]), (0, None))
        return exact

    def order(self, number: int, laws: dict[str, Law]) -> list[int]:
        """Who acts when, if a makes one call and b three."""
        assert self.source
        timing, ready = timing_of("seed", self.source, ("a", "b"), number), []
        for agent, calls in ((0, 1), (1, 3)):
            moment = 0.0
            for n in range(calls):
                moment += timing.reply(agent, n) + timing.tool(agent, n)
                ready.append((moment, agent))
        return [agent for _moment, agent in sorted(ready)]

    @staticmethod
    def looks_twice(slips: Callable[[History], int]) -> dict[str, Law]:
        """a sets x to 1. b looks at x twice and then sets y to 1, but in so many of 10 cases it slips and sets y to 9."""

        def b(told: History) -> list[Call | None]:
            return [look()] if len(told) < 2 else [None] if len(told) > 2 else [*[put("y", 9)] * slips(told), *[put("y", 1)] * (10 - slips(told))]

        return {"a": lambda told: [None if told else put("x", 1)], "b": b}

    WAY = [1, 0, 1, 1]  # a acts between the two looks of b
    RIGHT_END = {TOOLS.result({"numbers": {"x": 1, "y": 1}})}
    RIGHT_ALONE = {"a": {TOOLS.result({"numbers": {"x": 1}})}, "b": {TOOLS.result({"numbers": {"y": 1}})}}

    def numbers(self, exact: dict[str, dict[str, Fraction]], population: str) -> tuple[Fraction, ...]:
        return tuple(exact[population][name] for name in ("overlapping", "first", "second", "excess", "damage"))

    def test_damage_without_an_excess_as_codex_built_it(self) -> None:
        """b never slips alone, in 10% if x changes between its looks, and in 20% if x had changed before. Then the excess is 0, and still 8% of the overlapping runs are damaged."""
        exact = self.example(self.looks_twice(lambda told: {("0", "0"): 0, ("0", "1"): 1, ("1", "1"): 2}[told]), self.RIGHT_END, alone_right=self.RIGHT_ALONE)
        for population in (RIGHT, EVERY):
            self.assertEqual(self.numbers(exact, population), (Fraction(1, 10), Fraction(1, 5), 0, 0, Fraction(2, 25)))

    def test_our_own_example_needs_all_runs(self) -> None:
        """b slips in 10% of cases, whatever it was told. Over all runs there is no excess. Among those in which both did their task alone there is one of 5%,
        although the overlap has made nothing harder: b makes its choice anew when it overlaps, and in only one of the two turns."""
        exact = self.example(self.looks_twice(lambda _told: 1), self.RIGHT_END, sets_of_b=10, alone_right=self.RIGHT_ALONE)
        self.assertEqual(exact[RIGHT]["share"], Fraction(9, 10))
        self.assertEqual(self.numbers(exact, EVERY), (Fraction(1, 10), Fraction(1, 10), Fraction(1, 10), 0, Fraction(81, 1000)))
        self.assertEqual(self.numbers(exact, RIGHT), (Fraction(1, 10), Fraction(1, 10), 0, Fraction(1, 20), Fraction(9, 100)))

    def test_lemma_2(self) -> None:
        """Agents that slip equally often everywhere. Among runs in which both did their task alone, the way of working with more news looks worse."""
        for slips in (1, 3):
            for order, news in (([1, 0, 1, 1], 1), ([1, 1, 1, 0], 0)):  # b sees a's change, or it has finished before
                with self.subTest(slips=slips, news=news), mock.patch.object(self, "WAY", order):
                    exact, chance = self.example(self.looks_twice(lambda _told, slips=slips: slips), self.RIGHT_END, sets_of_b=10, alone_right=self.RIGHT_ALONE), Fraction(slips, 10)
                    self.assertEqual(exact[EVERY]["excess"], 0)
                    self.assertEqual(exact[RIGHT]["excess"], chance * (news - Fraction(1, 2)))  # b hears news in all turns that a begins, and in no other

    def test_other_runs_can_say_who_can_do_a_task(self) -> None:
        """The same agents, but now a run of b counts as often as b's OTHER run did the task. Over all that two runs alone can show, the excess is again the true one, and Lemma 2 has no hold."""
        slips: dict[History, tuple[int, ...]] = {("0", "0"): (1, 1, 1), ("0", "1"): (1, 0, 2), ("1", "1"): (1, 2, 0)}  # of 2 cases, in three examples
        for example, (excess_of_all, excess_of_right) in enumerate(((0, Fraction(1, 4)), (Fraction(-3, 4), Fraction(-1, 2)), (Fraction(3, 4), 1))):
            def b(told: History, example: int = example) -> list[Call | None]:
                return [look()] if len(told) < 2 else [None] if len(told) > 2 else [*[put("y", 9)] * slips[told][example], *[put("y", 1)] * (2 - slips[told][example])]

            above = below = {OFTEN: 0.0, RIGHT: 0.0}
            above, below = dict(above), dict(below)
            for first, second in product((0, 1), repeat=2):  # what b's two runs alone choose
                laws: dict[str, Law] = {"a": lambda told: [None if told else put("x", 1)], "b": b}
                self.source = world(["a", "b"], self.RIGHT_ALONE, lambda _one, _other: self.RIGHT_END)
                between = next(n for n in range(5000) if self.order(n, laws) == self.WAY)
                with mock.patch.object(study_excess, "timing_of", lambda _seed, source, tasks, _number, between=between: timing_of("seed", source, tasks, between)):
                    found = study_says(self.source, laws, {"a": 2, "b": 2}, lambda number, _depth, options, chosen=(first, second): chosen[number] % options, 1)
                for population in above:
                    if much := found[population]["pairs"]:
                        above[population] += much * found[population]["excess"]["value"]
                        below[population] += much
            exact = exactly(self.source, laws, ("a", "b"), [timing_of("seed", self.source, ("a", "b"), between)])
            self.assertEqual((exact[EVERY]["excess"], exact[RIGHT]["excess"]), (excess_of_all, excess_of_right))
            self.assertAlmostEqual(above[OFTEN] / below[OFTEN], float(excess_of_all), 9)
            self.assertAlmostEqual(above[RIGHT] / below[RIGHT], float(excess_of_right), 9)

    def test_an_excess_without_damage(self) -> None:
        """b slips whenever x is 1 at its last look. So it does the same when overlapping and in a's turn, and that turn explains the records."""
        exact = self.example(self.looks_twice(lambda told: 10 * (told[-1] == "1")), self.RIGHT_END, alone_right=self.RIGHT_ALONE)
        self.assertEqual(self.numbers(exact, RIGHT), (1, 1, 0, Fraction(1, 2), 0))

    def test_overlap_can_be_better_than_a_turn(self) -> None:
        """b always slips if x had changed before, and never if it sees the change."""
        exact = self.example(self.looks_twice(lambda told: 10 * (told == ("1", "1"))), self.RIGHT_END, alone_right=self.RIGHT_ALONE)
        self.assertEqual(self.numbers(exact, RIGHT), (0, 1, 0, Fraction(-1, 2), 0))

    def test_an_excess_and_damage(self) -> None:
        exact = self.example(self.looks_twice(lambda told: 10 * (told == ("0", "1"))), self.RIGHT_END, alone_right=self.RIGHT_ALONE)
        self.assertEqual(self.numbers(exact, RIGHT), (1, 0, 0, 1, 1))

    def test_a_turn_can_be_wrong_without_news(self) -> None:
        """Nobody looks, so nobody is told anything new, and whoever comes last decides. Only a's number is right. In turn that is so half of the time, and the runs alone say all of it."""
        laws: dict[str, Law] = {"a": lambda told: [None if told else put("x", 1)], "b": lambda told: [None if told else put("x", 2)]}
        self.source = world(["a", "b"], {"a": {TOOLS.result({"numbers": {"x": 1}})}, "b": {TOOLS.result({"numbers": {"x": 2}})}}, lambda _one, _other: {TOOLS.result({"numbers": {"x": 1}})})
        pair = ("a", "b")
        for number in range(6):
            timing = timing_of("seed", self.source, pair, number)
            exact = exactly(self.source, laws, pair, [timing])[RIGHT]
            self.assertEqual((exact["first"], exact["second"]), (1, 0))  # after a comes b, and b's number stays
            with mock.patch.object(study_excess, "timing_of", lambda _seed, _source, _tasks, _number, timing=timing: timing):
                found = study_says(self.source, laws, {"a": 1, "b": 1}, coins, 1)[RIGHT]
            self.assertEqual((found["excess"]["value"], found["known_from_the_runs_alone"]), (float(exact["excess"]),) * 2)
            self.assertIn(exact["excess"], (Fraction(1, 2), Fraction(-1, 2)))
            self.assertEqual(sum(found["share_of_runs_that_must_go_on"].values()), 0)

    def test_the_same_history_gets_the_same_reply_and_others_do_not(self) -> None:
        """If a acts before b has looked, overlapping is the same as a's turn, down to every reply. If a acts between the looks, both are independent draws."""
        laws = self.looks_twice(lambda told: 5 if told != ("0", "0") else 0)
        self.source = world(["a", "b"], self.RIGHT_ALONE, lambda _one, _other: self.RIGHT_END)
        for order, same in (([0, 1, 1, 1], True), ([1, 0, 1, 1], False)):
            timing = timing_of("seed", self.source, ("a", "b"), next(n for n in range(1000) if self.order(n, laws) == order))
            model, seen, todo = Choices(laws, coins), {}, [(Fraction(1), {})]  # type: ignore[var-annotated]
            while todo:
                chance, model.made = todo.pop()
                try:
                    row = follow(self.source, model, Draw("small", ("a", "b"), (0, 0), 0, OWN_FROM[TURN]), timing)  # type: ignore[arg-type]
                except Undecided as open_:
                    key, options = open_.args
                    todo += [(chance / options, {**model.made, key: choice}) for choice in range(options)]
                else:
                    self.assertEqual(row["news"], [True, True, False])
                    self.assertFalse(row["wrong"][2])
                    seen[tuple(row["wrong"][:2])] = seen.get(tuple(row["wrong"][:2]), 0) + chance
                    self.assertEqual(row["requests_in_turn"] == 0, same)  # nothing new has to be asked for a's turn
            half, quarter = Fraction(1, 2), Fraction(1, 4)
            self.assertEqual(seen, {(True, True): half, (False, False): half} if same else {(one, two): quarter for one in (True, False) for two in (True, False)})

    def test_agents_that_fail_alone(self) -> None:
        """b always slips alone, and never after news. So overlap helps it, and only the population of all runs can say so. The other one has no pair."""
        exact = self.example(self.looks_twice(lambda told: 10 * (told == ("0", "0"))), self.RIGHT_END, alone_right=self.RIGHT_ALONE)
        self.assertEqual(self.numbers(exact, EVERY), (0, 0, 1, Fraction(-1, 2), 0))
        self.assertEqual(exact[RIGHT]["share"], 0)


class NumbersTests(unittest.TestCase):
    def test_the_interval_can_hold_zero_and_less(self) -> None:
        values = {"": 0.0, "a": 0.01, "b": -0.01, "c": 0.0}
        found = signed_interval(values.__getitem__, ["a", "b", "c"])
        self.assertEqual(found["value"], 0)
        self.assertAlmostEqual(found["interval_95"][0], -found["interval_95"][1])
        self.assertAlmostEqual(found["interval_95"][1], 4.302653 * math.sqrt(2 / 3 * 0.0002), 6)  # t with 2 degrees of freedom
        self.assertIsNone(signed_interval({"": 1.0, "a": 1.0, "b": None, "c": 1.0}.__getitem__, ["a", "b", "c"])["interval_95"])
        self.assertIsNone(signed_interval(values.__getitem__, ["a", "b"])["interval_95"])

    def test_no_stage_takes_the_replies_of_another_one(self) -> None:
        most = max(STUDY.continued_runs_with_checks, STUDY.refused_needlessly, STUDY.runs_with_news_only_in_a_turn, STUDY.runs_after_a_failure_alone)
        starts = sorted([*OWN.values(), TURNS, *OWN_FROM.values()])
        self.assertEqual(len(set(starts)), len(starts))
        self.assertGreater(min(later - one for one, later in zip(starts, starts[1:])), most + 2 * 1100)  # the turns of study_together.py begin at 2 * 1000


TASKS = [f"t{n:02}" for n in range(24)]


def made_up_study(rng: random.Random, draws: int) -> dict[str, Any]:
    """24 tasks with three runs each. An agent does its task in three of four runs, and in every second one it looks early. If both look early, both turns are right and overlapping is wrong.
    Every third pair also has news if exactly one of them looks early, and then overlapping goes wrong in one of five runs, and the turns in one of ten."""
    alone = {task: [rng.random() < 0.75 for _run in range(3)] for task in TASKS}
    early = {task: [rng.random() < 0.5 for _run in range(3)] for task in TASKS}
    pairs, units = [], {OVERLAP: [], FAILED: []}  # type: ignore[var-annotated]
    for n, (one, other) in enumerate(combinations(TASKS, 2)):
        some = []
        for a, b in product(range(3), repeat=2):
            both, looks = alone[one][a] and alone[other][b], early[one][a] + early[other][b]
            if looks == 2:
                some.append((a, b, (0.0, 0.0, 0.0), (1.0, 1.0), (0.0, 0.0, 0.0), 1.0))
            elif looks == 1 and n % 3 == 0:
                kind = OVERLAP if both else FAILED
                some.append((a, b, tuple(float(kind == what) for what in KINDS), (0.0, 0.0), (1.0, 1.0, 1.0), 1.0))
                units[kind].append(((one, other), (a, b), 1 / (9 if kind == FAILED else sum(alone[one]) * sum(alone[other]))))
        if some:
            pairs.append({"tasks": [one, other], "combinations": some})
    rows = []
    for kind, some in units.items():
        for pair, sets, _much in rng.choices(some, [much for *_unit, much in some], k=draws):
            wrong = [rng.random() < 0.2, rng.random() < 0.1, rng.random() < 0.1]
            value = wrong[0] - (wrong[1] + wrong[2]) / 2
            rows.append({"kind": kind, "tasks": list(pair), "sets": sets, "wrong": wrong, "requests_when_overlapping": 1, "requests_in_turn": 2, **dict.fromkeys((*study_excess.MEASURES, *study_excess.AFTER_NEWS), value)})
    return excess("small", alone, pairs, rows)


MADE_UP = 0.25 + 0.1 / 6  # a quarter of all pairs of runs looks early twice, and a sixth has news


class NewTasksOrTheseTests(unittest.TestCase):
    def test_the_interval_for_these_tasks(self) -> None:
        """What is left to chance are the runs alone and the draws. So the interval holds the true value of these tasks about as often as it says."""
        source = SmallWorld("practice", "small", TOOLS, "", {task: (task,) for task in TASKS}, 0, TOOLS.result, lambda *_run: True)
        held, values, studies = Counter[str](), [], 80
        with mock.patch.object(study_excess, "database", lambda _name: source):
            for number in range(studies):
                found = made_up_study(random.Random(number), 100)
                values.append(found[EVERY]["excess"]["value"])
                for population in POPULATIONS:
                    some = found[population]["excess"]
                    low, high = some["interval_95_for_these_tasks"]
                    held[population] += low <= MADE_UP <= high
                    self.assertTrue(some["interval_95"][0] <= low < high <= some["interval_95"][1])  # new tasks are never better known than these
                for news, share in zip(found[EVERY]["share_of_runs_with_news"], (1 / 6,) * 3):
                    self.assertAlmostEqual(news, share, delta=0.08)
        self.assertAlmostEqual(sum(values) / studies, MADE_UP, delta=0.01)
        for population in POPULATIONS:
            self.assertGreaterEqual(held[population] / studies, 0.88, population)

    def test_a_single_run_alone_says_nothing_about_chance(self) -> None:
        source = SmallWorld("practice", "small", TOOLS, "", {"a": ("a",), "b": ("b",)}, 0, TOOLS.result, lambda *_run: True)
        rows = [{"tasks": ["a", "b"], "combinations": [(0, 0, (0.0, 0.0, 0.0), (1.0, 1.0), (0.0, 0.0, 0.0), 1.0)]}]
        with mock.patch.object(study_excess, "database", lambda _name: source):
            found = excess("small", {"a": [True], "b": [True]}, rows, [])
        self.assertEqual((found[EVERY]["excess"]["value"], found[EVERY]["excess"]["interval_95_for_these_tasks"]), (1.0, None))
        self.assertEqual(found[OFTEN]["pairs"], 0)  # and there is no other run that says how often the model does a task


class StageTests(unittest.TestCase):
    def test_on_the_practice_store(self) -> None:
        """There, no agent fails alone and no turn is wrong. So the excess is the rate of all errors, and it is worked out by hand."""
        with (
            tempfile.TemporaryDirectory() as folder, httpx.Client(base_url="https://rehearsal.invalid/v1", transport=stand_in()) as client,
            mock.patch.object(run_order_study, "all_replies", SetTimes),
        ):
            at = Context(Path(folder), STUDY, [NAME], "stand-in", {"max_tokens": 10}, label="test", parallel=4, workers=2)
            at.client, at.limits = client, Limits(float("inf"), 10**7, 0.0, 0.0)
            for stage in ("alone", "forecast", "continue"):
                follow_stage(at, stage)
            errors, asked = at.read("continue")["summary"][NAME], at.model.log.attempts
            before = [row for row in at.read("continue")["runs"] if row["kind"] == "news"][: STUDY.news_runs_also_in_turn]
            asked_before, maybe_asked = (sum(row[what] for row in before) for what in ("requests_for_the_turns", "requests_for_other_times"))
            found = follow_stage(at, "excess")
            spent, again = at.model.log.attempts - asked, follow_stage(at, "excess")
        self.assertEqual({key: value for key, value in again.items() if key != "attempts"}, {key: value for key, value in found.items() if key != "attempts"})
        summary, every = found["summary"][NAME], len(list(combinations(STORE.tasks, 2)))
        without_news, news, after = (float(sum(chances(pair, real=True)[part] for pair in PAIRS) / every) for part in range(3))
        self.assertAlmostEqual(summary[RIGHT]["known_from_the_runs_alone"], without_news, 9)  # no turn is wrong, and that is seen only in the draws
        self.assertAlmostEqual(summary[RIGHT]["share_of_runs_that_must_go_on"][OVERLAP], news)
        self.assertAlmostEqual(summary[RIGHT]["excess"]["value"], without_news + after, delta=0.02)
        self.assertAlmostEqual(summary[RIGHT]["excess"]["value"], errors["all_errors"]["value"], delta=0.02)
        self.assertEqual({part: summary[RIGHT][part] for part in ("pairs", "excess")}, {part: summary[EVERY][part] for part in ("pairs", "excess")})  # nobody fails
        low, high = summary[EVERY]["excess"]["interval_95_for_these_tasks"]
        self.assertTrue(low < without_news + after < high)
        drawn = summary["drawn"]
        self.assertEqual((drawn[OVERLAP]["runs"], drawn[TURN]["runs"]), (min(STUDY.continued_runs_with_checks, STUDY.news_runs_also_in_turn), STUDY.runs_with_news_only_in_a_turn))
        self.assertNotIn(FAILED, drawn)
        self.assertEqual(drawn[OVERLAP]["wrong_in_turn"], [0, 0])
        needed = sum(row["requests_in_turn"] for row in drawn.values()) - asked_before  # `continue` has asked for the turns of the runs that went wrong
        self.assertTrue(needed - maybe_asked <= spent <= needed)  # and for some more turns, because with other times other runs go wrong
        self.assertAlmostEqual(summary[RIGHT]["order_can_matter"], errors["order_can_matter"]["value"])  # two programs, and both follow all three orders
        for measure in ("excess", "excess_without_double_bookings"):
            among = summary[EVERY][measure]["where_the_order_can_matter"]
            self.assertAlmostEqual(among["value"], summary[EVERY][measure]["value"] / summary[EVERY]["order_can_matter"])


if __name__ == "__main__":
    unittest.main()

"""Step 4.36: errors after news, on a made-up store whose chances can be worked out by hand (docs/order-study-program.md)."""
from __future__ import annotations

import json
import random
import sys
import tempfile
import unittest
from collections import Counter
from fractions import Fraction
from functools import cache
from itertools import combinations, product
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
for folder in ("src", "scripts", "tests"):
    if str(REPO_ROOT / folder) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / folder))

from live_agents.k1 import Limits, NotRecorded, ReplyLog
from live_agents.task_agent import OneReplyPerSet
from order_study.databases import database
from order_study.practice import stand_in
from run_order_study import Context, Study, follow_stage
from study_after_news import Draw, both_parts, draw_runs, foretell, go_on, judge_of, timing_of
from study_orders import StudyOrders, Timing, run_alone, timed_steps

NAME, SEED = "practice_checks", "order-study"
STORE = database(NAME)
TIMINGS = 200
STUDY = Study(by_group=True, booking_apart=True, most_requests=300, sets_alone=2, continued_runs=60)


def model(folder: str) -> OneReplyPerSet:
    client = httpx.Client(base_url="https://rehearsal.invalid/v1", transport=stand_in())
    return OneReplyPerSet(ReplyLog(Path(folder) / "replies.jsonl"), "stand-in", {"max_tokens": 10}, client=client, limits=Limits(float("inf"), 10**7, 0.0, 0.0))


# --- The same store written a second time, with nothing taken from the program but the times


def outcome(adds: tuple[int | None, ...], timing: Timing, wrong: tuple[bool, ...]) -> tuple[int, bool]:
    """The final number, and whether somebody heard something else than alone. `wrong` says who puts the own number back after a surprise."""
    number, news = 10, False
    seen: list[list[int]] = [[], []]  # each number that the agent has read or written
    alone = [[10] if add is None else [10, 10 + add, 10 + add] for add in adds]
    due, made = [timing.reply(agent, 0) + timing.tool(agent, 0) for agent in (0, 1)], [0, 0]

    def upcoming(agent: int) -> tuple[str, int] | None:
        add, have = adds[agent], seen[agent]
        if add is None:
            return None if have else ("look", 0)
        surprised = len(have) == 3 and have[2] != have[1]
        plan = {0: ("look", 0), 1: ("put", have[0] + add if have else 0), 2: ("look", 0)}
        return plan.get(len(have)) or (("put", have[1] if wrong[agent] else have[2] + add) if surprised else None)

    while able := [agent for agent in (0, 1) if upcoming(agent)]:
        agent = min(able, key=due.__getitem__)
        what, value = upcoming(agent)  # type: ignore[misc]
        number = value if what == "put" else number
        seen[agent].append(number)
        news |= seen[agent] != alone[agent][: len(seen[agent])]
        made[agent] += 1
        due[agent] += timing.reply(agent, made[agent]) + timing.tool(agent, made[agent])
    return number, news


def adds_of(tasks: tuple[str, str]) -> tuple[int | None, ...]:
    return tuple(None if task.startswith("look") else int(task.split("-")[1]) for task in tasks)


@cache
def chances(tasks: tuple[str, str], timings: int = TIMINGS) -> tuple[Fraction, Fraction, Fraction]:
    """Of an error without news, of news, and of an error after news. The stand-in goes wrong after one surprise in three."""
    adds, found = adds_of(tasks), [Fraction(0)] * 3
    if tasks[0].split("-")[-1] == tasks[1].split("-")[-1]:
        for number, wrong in product(range(timings), product((True, False), repeat=2)):
            chance = Fraction(1, timings)
            for one in wrong:
                chance *= Fraction(1, 3) if one else Fraction(2, 3)
            end, news = outcome(adds, timing_of(SEED, STORE, tasks, number), wrong)
            error = end != 10 + sum(add or 0 for add in adds)
            found = [found[0] + chance * (error and not news), found[1] + chance * news, found[2] + chance * (error and news)]
    return tuple(found)  # type: ignore[return-value]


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
            self.assertEqual((Fraction(said.errors, TIMINGS), Fraction(len(said.news), TIMINGS)), (without_news, news), tasks)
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
                self.assertEqual(said.errors + errors, whole)
                after_news += errors
        self.assertGreater(after_news, 0)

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


class DrawTests(unittest.TestCase):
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
        cost = {"requests": 2, "requests_for_the_turns": 1, "requests_of_the_whole_run": 8, "notes": []}
        return forecast, [{"tasks": [one, other], "error": True, **cost}, {"tasks": [one, other], "error": False, **cost}, {"tasks": [one, look], "error": False, **cost, "notes": ["stopped"]}, {"tasks": [one, look], "error": False, **cost}]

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
        self.assertIsNone(found["all_errors_at_most_if_none_was_found"])

    def test_no_error_after_news_is_not_the_same_as_no_chance(self) -> None:
        forecast, rows = self.rows()
        found = both_parts(NAME, forecast, [{**row, "error": False} for row in rows])
        self.assertAlmostEqual(found["all_errors"]["value"], 0.1)
        self.assertAlmostEqual(found["all_errors_at_most_if_none_was_found"], 0.1 + 0.3 * (1 - 0.05**0.25))


class StageTests(unittest.TestCase):
    def test_all_errors_of_all_pairs(self) -> None:
        """The two stages as the study runs them, against the chances worked out by hand."""
        with tempfile.TemporaryDirectory() as folder, httpx.Client(base_url="https://rehearsal.invalid/v1", transport=stand_in()) as client:
            at = Context(Path(folder), STUDY, [NAME], "stand-in", {"max_tokens": 10}, label="test", parallel=4, workers=2)
            at.client, at.limits = client, Limits(float("inf"), 10**7, 0.0, 0.0)
            follow_stage(at, "alone")
            asked = at.model.log.attempts
            said = follow_stage(at, "forecast")["summary"][NAME]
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
        self.assertLess(at.model.log.attempts - asked, summary["requests_of_the_whole_run"] / 2)
        self.assertEqual(stored["summary"][NAME], summary)


if __name__ == "__main__":
    unittest.main()

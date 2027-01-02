"""Steps 4.16, 4.41 and 4.42, rules 7, 8, 12, 20 and 21: agents that really run at the same time, with a stand-in model on a made-up store."""
from __future__ import annotations

import json
import math
import random
import sys
import tempfile
import threading
import time
import unittest
from collections import Counter
from dataclasses import replace
from itertools import combinations, pairwise
from pathlib import Path
from statistics import fmean, stdev
from typing import Any
from unittest import mock

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
for folder in ("src", "scripts", "tests"):
    if str(REPO_ROOT / folder) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / folder))

import study_after_news
import study_together
from live_agents.k1 import Limits, ProviderError, ReplyLog
from live_agents.task_agent import OneReplyPerSet
from order_study.databases import database
from order_study.measures import chance_by_luck, t_quantile
from order_study.practice import stand_in
from run_order_study import Context, Study, follow_stage
from study_after_news import OWN, judge_of, timing_of
from study_again import OF_A_SESSION, OWN_AGAIN
from study_orders import Run, StudyOrders, Timing, run_alone, timed_steps
from study_pairs import Stored, touched
from study_repairs import APART, CHOSEN, DRAWN, FILTERS, FORETOLD, MARGIN, NOT_TESTED, ONLY_NEWS, RIGHT, SAME_RECORD, TOUCHES, UNKNOWN, WRONG, group, plan_of_sessions
from study_together import (
    BEYOND, FRESH, TOGETHER, TURNS, Gap, Recorded, RunLog, SessionJob, TogetherJob, TurnsJob, against_filters, both_turns, choose, compare, compare_all, compare_by_session, compare_pair, compare_with_turns,
    count, counted_otherwise, ends_of, foretell_pair, gap, how_it_ends, in_turn_of, look_at, look_at_all, name_of, run_together, runs_of, sets_of, spread, stage_choose, tasks_of_the_trial, thinking_times, turns_of_pair, what_was_missed,
    with_the_saved_forecast, with_their_groups,
)
from test_study_after_news import BOTH_ADD, NAME, STORE, ends_of_the_turns, every_outcome, want_of
from workflow_specs.original_tools import AdapterFault

ADD_AND_SET = ("add-5-apples", "set-3-apples")


class Slow(httpx.BaseTransport):
    """The stand-in, which now takes its time. `waits` says how long, for the task and the number of tool replies so far."""

    def __init__(self, waits: Any, fails_at: int = 0) -> None:
        self.inner, self.waits, self.fails_at, self.requests, self._lock = stand_in(), waits, fails_at, 0, threading.Lock()

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        time.sleep(self.waits(body["messages"][1]["content"], sum(m["role"] == "tool" for m in body["messages"])))
        with self._lock:
            self.requests += 1
            if self.requests == self.fails_at:
                return httpx.Response(400, json={"error": {"code": "made_up"}})
            return self.inner.handle_request(request)


class BreaksInTheSecondSession(Slow):
    """Once, as soon as five overlapping runs of that session have started."""

    def __init__(self, log: Path) -> None:
        super().__init__(lambda _task, _told: 0.0005)
        self.log, self.broken = log, False

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        with self._lock:
            if not self.broken and self.log.exists() and sum('"run"' in line and '"session": 1' in line for line in self.log.read_text().splitlines()) >= 5:
                self.broken = True
                return httpx.Response(400, json={"error": {"code": "made_up"}})
        return super().handle_request(request)


class FailsInTurn(Slow):
    """Three times, as soon as the first session has ended all its overlapping runs. So it happens while the agents take turns."""

    def __init__(self, log: Path, runs: int) -> None:
        super().__init__(lambda _task, _told: 0.0005)
        self.log, self.runs, self.failed = log, runs, 0

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        with self._lock:
            if self.failed < 3 and self.log.exists() and sum('"acts"' in line for line in self.log.read_text().splitlines()) == self.runs:
                self.failed += 1
                return httpx.Response(400, json={"error": {"code": "made_up"}})
        return super().handle_request(request)


class Waits(Timing):
    """So many seconds pass before each call of the two agents, and nothing else takes time."""

    def __init__(self, *waits: list[float]) -> None:
        super().__init__("", 0)
        self.waits = waits

    def reply(self, agent: int, n: int) -> float:
        return self.waits[agent][n] if n < len(self.waits[agent]) else 0.0

    def tool(self, _agent: int, _n: int) -> float:
        return 0.0


class InTurn(Slow):
    """Some requests wait until another one has come, however slow the computer is. A short pause is not enough when it is busy.

    `after` names them by the beginning of the task and the number of tool replies so far. "end" is the request that an agent answers without a call.
    """

    def __init__(self, after: dict[tuple[str, Any], tuple[str, Any]], pause: float = 0) -> None:
        super().__init__(self.wait)
        self.after, self.pause, self.came, self.news = after, pause, Counter(), threading.Condition()  # type: ignore[var-annotated]

    def comes(self, request: tuple[str, Any]) -> None:
        with self.news:
            self.came[request] += 1
            self.news.notify_all()

    def wait(self, task: str, told: int) -> float:
        me = (task[:5], told)
        self.comes(me)
        if other := self.after.get(me):
            with self.news:
                if not self.news.wait_for(lambda: self.came[other] >= self.came[me], timeout=60):
                    raise AssertionError(f"{me} waited for {other} in vain")
        return self.pause

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        reply = super().handle_request(request)
        if not json.loads(reply.content)["choices"][0]["message"].get("tool_calls"):
            self.comes((json.loads(request.content)["messages"][1]["content"][:5], "end"))
        return reply


# Both look, then one of them does all the rest, and then the other one. So nobody is told anything new.
BOTH_LOOK_FIRST = {("Add 5", 1): ("Add 7", 1), ("Add 7", 1): ("Add 5", "end")}


def before_the_choice(at: Context) -> None:
    """Both stages that come first. This stand-in answers at once, so its own times are only noise, and with general times every test gets the same pairs."""
    follow_stage(at, "alone")
    with mock.patch.object(study_after_news, "brings_times", lambda _name: False):
        follow_stage(at, "forecast")


def model(folder: str, transport: httpx.BaseTransport) -> OneReplyPerSet:
    client = httpx.Client(base_url="https://rehearsal.invalid/v1", transport=transport)
    return OneReplyPerSet(ReplyLog(Path(folder) / "replies.jsonl"), "stand-in", {"max_tokens": 10}, client=client, limits=Limits(float("inf"), 10**7, 0.0, 0.0))


def by_chance(seed: int) -> Any:
    rng, lock = random.Random(seed), threading.Lock()

    def wait(_task: str, _told: int) -> float:
        with lock:
            return rng.uniform(0, 0.008)

    return wait


class TogetherTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def test_the_calls_act_in_the_order_in_which_they_arrive(self) -> None:
        """The first agent looks, the second one does everything, and only then the first one goes on."""
        slow = model(self.folder, InTurn({("Add 7", 0): ("Add 5", 1), ("Add 5", 1): ("Add 7", "end")}, pause=0.02))
        started = time.monotonic()
        acts = run_together(STORE, slow, BOTH_ADD, 0)
        needed = time.monotonic() - started
        self.assertEqual([agent for agent, *_more in acts], [0, 1, 1, 1, 0, 0])
        for before, after in pairwise([0, *(moment for _agent, moment, _thinks in acts), needed]):
            self.assertGreater(after - before, 0.019)  # every reply takes 0.02 s, or longer if the computer is busy
        orders = StudyOrders(STORE, tuple(STORE.agent(slow, task, 0) for task in BOTH_ADD), 0, every_order=False)  # type: ignore[arg-type]
        steps = timed_steps(orders, Recorded(acts, [0.0], ""))
        self.assertEqual([agent for _state, agent in steps], [agent for agent, *_more in acts])

    def judged(self, asked: OneReplyPerSet, tasks: tuple[str, str], reply_set: int) -> tuple[bool, bool, bool]:
        """One real run, compared with the hand calculation: is there news, is it an error, and are the last records right?"""
        wants = tuple(map(want_of, tasks))
        right, acts = ends_of_the_turns(wants), run_together(STORE, asked, tasks, reply_set)
        found = look_at(STORE, asked, tasks, {"run": "one", "reply_set": reply_set, "acts": acts}, judge_of(STORE, tasks))
        by_hand = every_outcome(wants, Recorded(acts, [0.001], ""))[0][1]
        error = not by_hand.news and by_hand.number not in right
        self.assertEqual((found["news"], found["error"], found["right"]), (by_hand.news, error, None if by_hand.news else True), (tasks, acts))
        self.assertEqual(found["ends_right"], number_at_the_end(asked, reply_set, [agent for agent, *_more in acts], tasks) in right)
        return found["news"], found["error"], found["ends_right"]

    def test_each_real_run_is_judged_as_worked_out_by_hand(self) -> None:
        slow = model(self.folder, Slow(by_chance(1)))
        for n, tasks in enumerate((BOTH_ADD, ADD_AND_SET, ("add-5-apples", "look-apples"))):
            for reply_set in range(100 * n, 100 * n + 40):  # its own sets, because a stored reply would come at once
                self.judged(slow, tasks, reply_set)
        for reply_set in range(300, 340):
            tasks = ("add-5-apples", "add-5-beans")
            found = look_at(STORE, slow, tasks, {"run": "one", "reply_set": reply_set, "acts": run_together(STORE, slow, tasks, reply_set)}, judge_of(STORE, tasks))
            self.assertEqual((found["news"], found["error"], found["right"]), (False, False, True))

    def test_real_runs_of_every_sort(self) -> None:
        """On a busy computer, chance alone may leave one out. So the agents wait for each other here."""
        for n, (tasks, add, other) in enumerate(((BOTH_ADD, "Add 5", "Add 7"), (ADD_AND_SET, "Add 5", "Set t"))):
            orders = {
                "one after the other": {(other, 0): (add, "end")},
                "both look first": {(other, 1): (add, 1), (add, 1): (other, "end")},
                "the first one sees the change of the other": {(add, 1): (other, 1), (other, 1): (add, 2), (add, 2): (other, 2)},
            }
            seen = {}
            for name, after in orders.items():
                folder = Path(self.folder) / f"{n}-{name}"
                folder.mkdir()
                asked = model(str(folder), InTurn(after))  # type: ignore[arg-type]
                seen[name] = Counter(self.judged(asked, tasks, reply_set) for reply_set in range(20))
            self.assertEqual(seen["one after the other"], {(True, False, True): 20})
            self.assertEqual(seen["both look first"], {(False, True, False): 20})
            # No error of the forecast, but no right end either if the agent puts its own number back
            self.assertEqual(set(seen["the first one sees the change of the other"]), {(True, False, True), (True, False, False)}, seen)

    def test_an_agent_that_fails_is_no_overlap_error(self) -> None:
        """This stand-in sometimes adds one too many. Then the end is wrong, but not because the agents overlapped."""
        slow, failed = InTurn(BOTH_LOOK_FIRST), 0
        slow.inner = stand_in(faults=0.4)
        noisy = model(self.folder, slow)
        for reply_set in range(40):
            found = look_at(STORE, noisy, BOTH_ADD, {"run": "one", "reply_set": reply_set, "acts": run_together(STORE, noisy, BOTH_ADD, reply_set)}, judge_of(STORE, BOTH_ADD))
            self.assertFalse(found["news"])
            if not found["right"]:
                self.assertFalse(found["error"])
                failed += 1
        self.assertGreater(failed, 5)

    def test_runs_alone_that_fail_foretell_no_error(self) -> None:
        """Both agents always look first, so every run goes wrong. But if one of them fails alone, its overlapping runs are no overlap errors."""
        in_turn = InTurn(BOTH_LOOK_FIRST)
        slow = model(self.folder, in_turn)
        runs = [{"run": str(n), "reply_set": n, "acts": run_together(STORE, slow, BOTH_ADD, n)} for n in range(3)]
        in_turn.after = {}  # an agent that works alone waits for nobody
        for task in BOTH_ADD:
            for reply_set in (FRESH, FRESH + 1):
                run_alone(STORE, STORE.agent(slow, task, reply_set))
        job = TogetherJob(Stored(Path(self.folder) / "replies.jsonl", "stand-in", json.dumps({"max_tokens": 10}), slow.log.attempts), NAME, BOTH_ADD, runs, (FRESH, FRESH + 1), "x")
        found = compare_pair(job)
        self.assertEqual((found["forecast"], found["errors"], found["right_alone_in_the_fresh_sets"]), (1, 3, ["2 of 2", "2 of 2"]))
        with mock.patch.object(study_together, "database", lambda _name: replace(STORE, done=lambda task, *_rest: task != BOTH_ADD[0])):
            found = compare_pair(job)
        self.assertEqual((found["forecast"], found["errors"], found["right_alone_in_the_fresh_sets"]), (0, 0, ["0 of 2", "2 of 2"]))
        self.assertEqual(found["runs_without_news_in_which_an_agent_failed"], 3)

    def test_a_run_that_is_cut_off_starts_anew(self) -> None:
        path, slow = Path(self.folder) / "together.jsonl", Slow(lambda _task, _told: 0.001, fails_at=3)
        log, asked = RunLog(path), model(self.folder, slow)
        with self.assertRaises(ProviderError):
            log.follow(STORE, asked, BOTH_ADD, 7)
        self.assertEqual((sum(log.starts.values()), len(log.done)), (1, 0))
        first = set(asked.log.replies)
        log = RunLog(path)  # the program was started again
        log.follow(STORE, asked, BOTH_ADD, 7)
        (run,) = log.done.values()
        self.assertEqual((run["reply_set"], sum(log.starts.values())), (TOGETHER + 701, 2))
        new = [key for key in asked.log.replies if key.endswith(f"/{run['reply_set']}")]
        self.assertEqual(len(asked.log.replies), len(first) + len(new))  # nothing stored was used again
        before = asked.log.attempts
        RunLog(path).follow(STORE, asked, BOTH_ADD, 7)
        self.assertEqual(asked.log.attempts, before)

    def test_a_broken_line_is_not_read(self) -> None:
        path = Path(self.folder) / "together.jsonl"
        path.write_text('{"run": "one"}\n{"run": "o')
        with self.assertRaises(ValueError):
            RunLog(path)


class RecordedTimesTests(unittest.TestCase):
    def test_the_times_of_the_run_and_then_those_of_others(self) -> None:
        acts = [(0, 1.0, True), (1, 1.5, True), (1, 1.6, False), (0, 4.0, True), (1, 5.6, True)]
        timing = Recorded(acts, [9.0], "x")
        self.assertEqual([timing.reply(0, n) for n in range(3)], [1.0, 3.0, 9.0])
        self.assertEqual(timing.reply(1, 0), 1.5)
        self.assertAlmostEqual(timing.reply(1, 1), 4.0)
        self.assertAlmostEqual(timing.tool(1, 1), 0.1)
        self.assertEqual([timing.tool(1, n) for n in (0, 2, 3)] + [timing.start(0)], [0.0] * 4)
        for ours, by_hand in zip(thinking_times([acts, [(0, 2.0, True)]]), [1.0, 1.5, 3.0, 4.0, 2.0], strict=True):
            self.assertAlmostEqual(ours, by_hand)
        self.assertEqual(thinking_times([[]]), [0.0])


class OwnTimesTests(unittest.TestCase):
    """The forecast that is tested: what an agent did alone, together with how long it took there."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def alone(self, task: str) -> Run:
        return run_alone(STORE, STORE.agent(model(self.folder, stand_in()), task, 0))

    @staticmethod
    def foretold(runs: dict[str, list[tuple[Run, list[float]]]], tasks: tuple[str, str] = BOTH_ADD, general: int = 0) -> dict[str, Any]:
        """Each run alone comes with the seconds before each of its calls."""

        def alone(job: Any) -> Run:
            run, waits = runs[job[2]][job[3]]
            return run._replace(waits=waits)

        with mock.patch.object(study_together, "alone_job", alone):
            found = foretell_pair(SessionJob(Stored(Path("none"), "", "{}", 0), NAME, tasks, tuple(range(len(runs[tasks[0]]))), "x", general))
        assert found
        return found

    def test_overlap_or_not(self) -> None:
        """Both look, change the same number, and look again. The first one is done after 2.2 seconds.

        If the second one looks before that and changes the number afterwards, the first change is lost, and nobody is told.
        """
        first, second = map(self.alone, BOTH_ADD)
        self.assertEqual([[name for name, _arguments in run.calls] for run in (first, second)], [["look", "put", "look"]] * 2)
        fast, late = [1.0, 1.0, 0.2], [2.5, 1.0, 1.0]
        self.assertEqual(self.foretold({BOTH_ADD[0]: [(first, fast)], BOTH_ADD[1]: [(second, [1.5, 1.0, 1.0])]})["forecast"], 1)
        found = self.foretold({BOTH_ADD[0]: [(first, fast)], BOTH_ADD[1]: [(second, late)]})  # it looks after the first change
        self.assertEqual((found["forecast"], found["forecast_of_news"]), (0, 1))

    def test_calls_and_times_stay_together(self) -> None:
        """Half of the time the second agent is early and changes something. Otherwise it is late and only looks.

        So half of the runs go wrong. With the times of the other run, its change would come late, and nothing would go wrong.
        """
        first, second, looks = self.alone(BOTH_ADD[0]), self.alone(BOTH_ADD[1]), self.alone("look-apples")
        early, late = [1.5, 1.0, 1.0], [9.0, 1.0, 1.0]
        fast = [(first, [1.0, 1.0, 0.2])] * 2
        changes, only_looks = [(second, early), (second, late)], [(looks, early[: len(looks.calls)]), (looks, late[: len(looks.calls)])]
        for ways, share in (((changes[0], only_looks[1]), 0.5), ((changes[1], only_looks[0]), 0)):
            for some in (list(ways), list(ways)[::-1]):
                self.assertEqual(self.foretold({BOTH_ADD[0]: fast, BOTH_ADD[1]: some})["forecast"], share)

    def test_the_average_forecast_is_the_chance(self) -> None:
        """T7: forecasts from three runs alone of each agent are right on average. The truth comes from code that shares nothing with the program."""
        rng, wants = random.Random(5), tuple(map(want_of, BOTH_ADD))
        right = ends_of_the_turns(wants)
        runs = {task: self.alone(task) for task in BOTH_ADD}

        def times() -> list[float]:  # the three waits of one run depend on each other
            slow = rng.choice((0.3, 1.0, 3.0))
            return [slow * rng.uniform(0.5, 1.5) for _ in range(3)]

        forecasts = [self.foretold({task: [(run, times()) for _ in range(3)] for task, run in runs.items()})["forecast"] for _ in range(700)]
        truth = []
        for _ in range(3000):
            end, news, *_others = every_outcome(wants, Waits(times(), times()))[0][1]
            truth.append(not news and end not in right)
        self.assertGreater(fmean(truth), 0.05)
        self.assertLess(abs(fmean(forecasts) - fmean(truth)), 4 * math.hypot(stdev(forecasts) / 700**0.5, stdev(map(float, truth)) / 3000**0.5))

    def test_a_run_alone_that_fails_foretells_no_error(self) -> None:
        first, second = map(self.alone, BOTH_ADD)
        runs = {BOTH_ADD[0]: [(first, [1.0, 1.0, 0.2])], BOTH_ADD[1]: [(second, [1.5, 1.0, 1.0])]}
        for fails in BOTH_ADD:
            with mock.patch.object(study_together, "database", lambda _name, fails=fails: replace(STORE, done=lambda task, *_rest: task != fails)):
                found = self.foretold(runs, general=50)
            self.assertEqual((found["forecast"], found["with_general_times"]), (0, 0))
            self.assertEqual(found["right_alone"], [int(task != fails) for task in BOTH_ADD])

    def test_double_bookings_and_failed_tasks_are_counted(self) -> None:
        """As if 15 apples were a second meeting at one time. That is left if the change of the second agent is lost."""
        first, second = map(self.alone, BOTH_ADD)
        loses, wins = [1.5, 1.0, 1.0], [0.2, 1.0, 0.1]  # against waits of 1.0, 1.0 and 0.2 seconds
        source = replace(STORE, answers_in_turn=lambda _one, _other: [{}, {}])
        with mock.patch.object(STORE.tools, "double_bookings", lambda changed: int(changed.get("stock", {}).get("apples") == 15), create=True):
            for waits, expected in ((loses, (1, 0)), (wins, (1, 1))):
                with mock.patch.object(study_together, "database", lambda _name: source):
                    found = self.foretold({BOTH_ADD[0]: [(first, [1.0, 1.0, 0.2])], BOTH_ADD[1]: [(second, waits)]})
                self.assertEqual((found["forecast"], found["forecast_of_double_bookings"]), expected)
        sets = {BOTH_ADD[0]: [(first, [1.0, 1.0, 0.2]), (self.alone("add-7-beans"), [9.0] * 3)], BOTH_ADD[1]: [(second, loses)] * 2}
        found = self.foretold(sets)  # the first agent does its task in one of two runs, and the second one always
        self.assertEqual((found["right_alone"], found["share_in_which_both_do_their_task"], found["forecast"]), ([1, 2], 0.5, 0.5))

    def test_only_errors_count_as_errors_by_double_booking(self) -> None:
        """A run with news can end in a double booking as well, but L2 counts no error there."""
        seen = [{"error": error, "double_booking": double, "news": news, "right": None if news else True, "requests": 1} for error, double, news in ((True, True, False), (True, False, False), (False, True, True))]
        self.assertEqual({what: count(seen)[what] for what in ("runs", "errors", "errors_by_double_booking")}, {"runs": 3, "errors": 2, "errors_by_double_booking": 1})

    def test_general_times_stand_next_to_it(self) -> None:
        first, second = map(self.alone, BOTH_ADD)
        late, overlap = (self.foretold({BOTH_ADD[0]: [(first, [1.0, 1.0, 0.2])], BOTH_ADD[1]: [(second, waits)]}, general=100) for waits in ([9.0] * 3, [1.5, 1.0, 1.0]))
        self.assertEqual((late["forecast"], overlap["forecast"]), (0, 1))
        by_hand = 0
        for number in range(100):
            end, news, *_others = every_outcome(tuple(map(want_of, BOTH_ADD)), timing_of("x", STORE, BOTH_ADD, number))[0][1]
            by_hand += not news and end != 10 + 5 + 7
        self.assertTrue(0 < by_hand < 100)
        self.assertEqual((late["with_general_times"], overlap["with_general_times"]), (by_hand / 100, by_hand / 100))  # their own times change nothing here


class SessionTests(unittest.TestCase):
    """No agents overlap before the forecast of their session is saved, and it cannot change afterwards."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def study(self, transport: httpx.BaseTransport, **settings: Any) -> Context:
        client = httpx.Client(base_url="https://rehearsal.invalid/v1", transport=transport)
        self.addCleanup(client.close)
        some: dict[str, Any] = {"sets_alone": 1, "live_runs": 32, "fewest_live_pairs": 4, "fewest_starts": 2, "fresh_runs_alone": 32, "sessions": 2, "forecast_timings": 20, "pairs_of_each_group": 1, "runs_beside": 2, "runs_again": 0, **settings}
        at = Context(self.folder, Study(by_group=True, booking_apart=True, most_requests=300, **some), [NAME], "stand-in", {"max_tokens": 10}, label="test", parallel=8, workers=2)
        at.client, at.limits = client, Limits(float("inf"), 10**7, 0.0, 0.0)
        return at

    def prepared(self, transport: httpx.BaseTransport, **settings: Any) -> Context:
        at = self.study(transport, **settings)
        before_the_choice(at)
        follow_stage(at, "choose")
        return at

    def lines(self) -> list[dict[str, Any]]:
        return [json.loads(line) for line in (self.folder / "together.jsonl").read_text().splitlines()]

    def test_every_forecast_is_older_than_its_runs(self) -> None:
        at = self.prepared(Slow(by_chance(4)))
        found = follow_stage(at, "together")
        self.assertEqual([(row["runs"], row["fresh_sets"]) for row in found["pairs"]], [(8, 4)] * 4)
        lines = self.lines()
        places = [n for n, line in enumerate(lines) if "forecast_sha256" in line]
        self.assertEqual((places[0], len(places)), (0, 2))
        first, second = lines[: places[1]], lines[places[1] :]
        for session, some in enumerate((first, second)):
            starts = [line for line in some if "session" in line and "run" in line]
            self.assertEqual((len(starts), {line["session"] for line in starts}), (16 + 4, {session}))
            named = {line["run"] for line in starts}
            self.assertEqual(named, {name_of(row, number) for row in [*found["pairs"], *found["pairs_beside"]] for number in runs_of(row, session)})
            self.assertEqual({len(runs_of(row, session)) for row in found["pairs"]}, {4})
            self.assertEqual({len(runs_of(row, session)) for row in found["pairs_beside"]}, {1})
        beside = [runs_of(row, 0)[0] for row in found["pairs_beside"]]
        self.assertEqual(sorted(beside), [8, 10, 12, 14])  # the tested pairs have the numbers 0 to 7
        # At the time of a forecast, the log holds the runs alone of this session, and no reply of its overlapping runs.
        whole = at.model.log.path.read_bytes()
        for session, place in enumerate(places):
            sets = {int(json.loads(line)["key"].rsplit("/", 1)[1]) for line in whole[: lines[place]["replies_bytes"]].splitlines()}
            self.assertEqual({one for one in sets if FRESH <= one < TOGETHER}, set(range(FRESH, FRESH + 2 * (session + 1))))
            self.assertEqual({(one - TOGETHER) // 100 for one in sets if TOGETHER <= one < BEYOND}, {*range(4 * session), *(beside if session else ())})
            self.assertEqual({(one - TURNS) // 2 for one in sets if one >= TURNS}, set(range(FRESH, FRESH + 2 * session)))  # the turns of the sessions before
        tested_tasks = {task for row in found["pairs"] for task in row["tasks"]}
        numbers = [int(entry["key"].rsplit("/", 1)[1]) for entry in map(json.loads, whole.splitlines()) if entry["agent"] in tested_tasks]
        for session in range(2):  # the turns come after the last overlapping run of their session, so they cannot slow it down
            overlapping, in_turn = ([place for place, one in enumerate(numbers) if low <= one < high] for low, high in (
                (TOGETHER + 400 * session, TOGETHER + 400 * (session + 1)), (TURNS + 2 * (FRESH + 2 * session), TURNS + 2 * (FRESH + 2 * session + 2)),
            ))
            self.assertLess(max(overlapping), min(in_turn))
        for session, name in enumerate(("session-1", "session-2")):
            saved = json.loads((self.folder / "forecasts" / f"{name}.json").read_text())
            self.assertEqual((saved["session"], saved["sets"]), (session + 1, [[FRESH + 2 * session, FRESH + 2 * session + 1]] * 4))
            self.assertEqual([row["sessions"][session]["forecast"] for row in found["pairs"]], [row["forecast"] for row in saved["pairs"]])
        for row in found["pairs"]:
            self.assertAlmostEqual(row["forecast"], fmean(one["forecast"] for one in row["sessions"]))
            self.assertEqual((row["errors"], [one["runs"] for one in row["sessions"]]), (sum(one["errors"] for one in row["sessions"]), [4, 4]))

    def test_errors_are_counted_in_their_own_session(self) -> None:
        """Three runs in each of two sessions. The log holds them in another order, and one run of the first session is missing. The numbers of this pair begin at 7."""
        numbers, wrong, news = [11, 7, 12, 9, 10], {9, 10, 12}, {7}
        runs, seen = [{"run": f"{NAME}/a/b/{n}"} for n in numbers], [{"error": n in wrong, "news": n in news} for n in numbers]
        saved = [{"forecast": share, "forecast_of_double_bookings": share / 2, "forecast_of_news": 0.5, "with_general_times": 0.0, "share_in_which_both_do_their_task": 1 - share} for share in (0.2, 0.6)]
        found = with_the_saved_forecast({"runs": 5, "errors": 3, "forecast": 0.9, "forecast_of_news": 0.8}, seen, runs, saved, {"runs_in_each_session": [3, 3], "first_run": 7})
        self.assertEqual(found["sessions"], [{"forecast": 0.2, "forecast_of_news": 0.5, "runs": 2, "errors": 1, "runs_with_news": 1}, {"forecast": 0.6, "forecast_of_news": 0.5, "runs": 3, "errors": 2, "runs_with_news": 0}])
        self.assertAlmostEqual(found["forecast"], 0.4)
        self.assertAlmostEqual(found["forecast_of_double_bookings"], 0.2)
        self.assertAlmostEqual(found["share_in_which_both_do_their_task"], 0.6)
        self.assertEqual((found["forecast_with_the_times_of_these_runs"], found["forecast_of_news_with_the_times_of_these_runs"], found["forecast_of_news"]), (0.9, 0.8, 0.5))

    def test_nothing_starts_without_a_forecast(self) -> None:
        asked, log = model(str(self.folder), stand_in()), RunLog(self.folder / "together.jsonl")
        with self.assertRaisesRegex(ValueError, "no saved forecast"):
            log.follow(STORE, asked, BOTH_ADD, 0, session=0)
        self.assertEqual((asked.log.attempts, (self.folder / "together.jsonl").exists()), (0, False))
        log.add({"session": 0, "forecast_sha256": "a", "replies_bytes": 0, "replies_sha256": "b"})
        log.follow(STORE, asked, BOTH_ADD, 0, session=0)
        with self.assertRaisesRegex(ValueError, "no saved forecast"):
            log.follow(STORE, asked, BOTH_ADD, 1, session=1)
        with self.assertRaisesRegex(ValueError, "two forecasts"):
            log.add({"session": 0, "forecast_sha256": "c", "replies_bytes": 0, "replies_sha256": "b"})
        forecast, *rest = (self.folder / "together.jsonl").read_text().splitlines(keepends=True)
        self.assertEqual(len(RunLog(self.folder / "together.jsonl").done), 1)
        (self.folder / "together.jsonl").write_text("".join([*rest, forecast]))  # somebody has moved the forecast behind the runs
        with self.assertRaisesRegex(ValueError, "no saved forecast"):
            RunLog(self.folder / "together.jsonl")

    def test_nobody_can_change_a_forecast_afterwards(self) -> None:
        at = self.prepared(stand_in())
        follow_stage(at, "together")
        saved, log = self.folder / "forecasts" / "session-1.json", at.model.log.path
        before = saved.read_text()
        saved.write_text(before.replace('"forecast": ', '"forecast": 0', 1))
        with self.assertRaisesRegex(SystemExit, "not the forecast that was saved"):
            follow_stage(at, "together")
        saved.unlink()
        with self.assertRaisesRegex(SystemExit, "not the forecast that was saved"):
            follow_stage(at, "together")
        saved.write_text(before)
        follow_stage(at, "together")
        replies = log.read_text()
        log.write_text(replies.replace('"ms": ', '"ms": 1', 1))
        with self.assertRaisesRegex(SystemExit, "are not the same any more"):
            follow_stage(at, "together")

    def test_the_log_of_the_runs_cannot_get_lost(self) -> None:
        """Otherwise the stored replies would come back at once, and the times of the runs would be wrong."""
        at = self.prepared(stand_in())
        follow_stage(at, "together")
        log = self.folder / "together.jsonl"
        lines, requests = log.read_text().splitlines(keepends=True), len(at.model.log.replies)
        for kept in ([], lines[:1], lines[:-20]):
            log.write_text("".join(kept))
            with self.assertRaisesRegex(SystemExit, "does not know this run"):
                follow_stage(at, "together")
        log.write_text("".join(lines))
        follow_stage(at, "together")
        self.assertEqual(len(at.model.log.replies), requests)

    def test_lost_data_of_a_pair_beside(self) -> None:
        """It is noticed in the same way, both a run that the log has lost and a reply that is gone."""
        at = self.prepared(stand_in(), sessions=1)
        pair = follow_stage(at, "together")["pairs_beside"][0]
        log, replies = self.folder / "together.jsonl", at.model.log.path
        lines, name = log.read_text().splitlines(keepends=True), name_of(pair, pair["first_run"])
        log.write_text("".join(line for line in lines if name not in line))
        with self.assertRaisesRegex(SystemExit, f"{name}, but .* does not know this run"):
            follow_stage(at, "together")
        log.write_text("".join(lines))
        every = replies.read_text().splitlines(keepends=True)
        gone = max(n for n, line in enumerate(every) if (entry := json.loads(line)).get("agent") == pair["tasks"][0] and entry.get("draw") == TOGETHER + 100 * pair["first_run"])
        replies.write_text("".join(line for n, line in enumerate(every) if n != gone))
        again = self.study(stand_in(), sessions=1)
        with self.assertRaisesRegex(SystemExit, "1 pairs miss a reply"):
            follow_stage(again, "together")
        again.allow_missing = True
        found = follow_stage(again, "together")
        self.assertEqual((found["pairs_beside"][0]["unfinished"], sum(some["pairs"] for some in found["summary_beside"][NAME]["by_group"].values())), ("an overlapping run misses a reply", 3))

    def test_replies_of_other_stages_are_no_overlapping_runs(self) -> None:
        """All stages share one log of the replies, and those that go on after news number theirs from 100,000."""
        at = self.prepared(stand_in(), sets_alone=1, continued_runs=20)
        with mock.patch.object(study_after_news, "brings_times", lambda _name: False):
            follow_stage(at, "continue")
        self.assertTrue([key for key in at.model.log.replies if int(key.rsplit("/", 1)[1]) >= BEYOND])
        self.assertEqual(follow_stage(at, "together")["summary"][NAME]["runs"], 32)
        with self.assertRaisesRegex(RuntimeError, "no numbers for so many runs"):
            RunLog(self.folder / "other.jsonl").follow(STORE, at.model, BOTH_ADD, (BEYOND - TOGETHER) // 100)

    def test_a_session_that_was_cut_off_goes_on(self) -> None:
        """The service fails for good in the middle of the second session. Afterwards nothing is lost, and the forecast stays."""
        slow = BreaksInTheSecondSession(self.folder / "together.jsonl")
        at = self.prepared(slow)
        with self.assertRaisesRegex(SystemExit, "overlapping runs miss a reply"):
            follow_stage(at, "together")
        forecasts = [line for line in self.lines() if "forecast_sha256" in line]
        self.assertEqual(len(forecasts), 2)
        again = self.study(slow)  # the program was started again
        found = follow_stage(again, "together")
        self.assertEqual([line for line in self.lines() if "forecast_sha256" in line], forecasts)
        self.assertEqual((found["summary"][NAME]["runs"], found["runs_that_were_cut_off"]), (32, 1))
        self.assertEqual(found["forecasts_sha256"], [line["forecast_sha256"] for line in forecasts])

    def test_turns_that_were_cut_off_go_on(self) -> None:
        """The service fails in the turns of the first session. The second session still runs, and afterwards only the missing replies are asked for."""
        slow, steady = FailsInTurn(self.folder / "together.jsonl", 32 // 2 + 4), Slow(lambda _task, _told: 0.0005)
        at = self.prepared(slow)
        with self.assertRaisesRegex(SystemExit, "pairs in turn miss a reply"):
            follow_stage(at, "together")
        self.assertTrue(slow.failed)
        before = {line["run"]: line for line in self.lines() if "acts" in line}
        again, stored = self.study(steady), len(at.model.log.replies)
        found = follow_stage(again, "together")
        self.assertEqual((found["summary_of_turns"][NAME]["turns"], found["runs_that_were_cut_off"]), (32, 0))
        self.assertEqual({line["run"]: line for line in self.lines() if "acts" in line}, before)
        self.assertEqual(steady.requests, len(again.model.log.replies) - stored)
        self.assertTrue(0 < steady.requests <= 2 * 3 * slow.failed, steady.requests)  # a failure stops both turns of a reply set, with three requests each
        self.assertTrue(all(int(key.rsplit("/", 1)[1]) >= TURNS for key in list(again.model.log.replies)[stored:]))

    def test_no_forecast_from_half_of_the_runs(self) -> None:
        slow = Slow(lambda _task, _told: 0)
        at = self.prepared(slow)
        slow.fails_at = slow.requests + 5
        with self.assertRaisesRegex(SystemExit, "Session 1: a run alone misses a reply"):
            follow_stage(at, "together")
        self.assertEqual([(self.folder / name).exists() for name in ("together.jsonl", "forecasts")], [False, False])
        self.assertEqual(follow_stage(at, "together")["summary"][NAME]["runs"], 32)

    def test_the_sizes(self) -> None:
        """Every stage has reply numbers of its own, whatever the number of pairs."""
        study = Study(by_group=False, booking_apart=True, most_requests=100)
        for pairs in range(study.fewest_live_pairs, study.live_pairs + 1):
            plan = plan_of_sessions(pairs, len(DRAWN) * study.pairs_of_each_group, study.sessions, study.live_runs, study.fresh_runs_alone // 2, study.runs_beside)
            runs, sets, beside = (max(map(sum, zip(*(getattr(session, what) for session in plan)))) for what in ("together", "alone", "beside"))
            self.assertLessEqual(FRESH + sets, TOGETHER)
            self.assertLessEqual(TOGETHER + 100 * (runs + beside * len(DRAWN) * study.pairs_of_each_group), BEYOND)
            self.assertEqual(sum(2 * sum(session.alone) for session in plan), study.fresh_runs_alone)  # so many turns, two for each fresh set of a pair
            self.assertLess(TURNS + 2 * (FRESH + sets), TURNS + 100_000)
        self.assertGreater(TURNS, max(OWN.values()) + max(study.continued_runs, study.continued_runs_with_checks, study.refused_needlessly))


class LeftOutTests(unittest.TestCase):
    """If the hours are not enough, a fixed list says what goes first. The stage `choose` writes it down before any agents of question L2 overlap."""

    setUp, study = SessionTests.setUp, SessionTests.study
    LEFT = [{"point": n, "hours_needed": 9.0, "hours_left": 4.0} for n in range(1, 6)]

    def chosen(self, points: int, **settings: Any) -> tuple[Context, dict[str, Any]]:
        at = self.study(stand_in(), **settings)
        before_the_choice(at)
        at.left_out = self.LEFT[:points]
        return at, follow_stage(at, "choose")

    def test_half_of_the_turns_and_no_pairs_beside(self) -> None:
        whole = self.chosen(0)[1]
        at, found = self.chosen(3)
        self.assertEqual(([row["turns_of_every"] for row in whole["pairs"]], [row["turns_of_every"] for row in found["pairs"]]), ([1] * 4, [2] * 4))
        self.assertEqual((len(whole["pairs_beside"]), found["pairs_beside"], found["left_out"]), (4, [], self.LEFT[:3]))
        for what in ("gate", "groups", "kept_by_a_filter"):
            self.assertEqual(whole[what], found[what])
        for row, other in zip(whole["pairs"], found["pairs"]):  # the test itself is the same
            self.assertEqual({**row, "turns_of_every": 2}, other)
        ends = follow_stage(at, "together")
        self.assertEqual((ends["summary_of_turns"][NAME]["turns"], ends["summary"][NAME]["runs"]), (16, 32))
        self.assertEqual((ends["summary_beside"], ends["summary_against_filters"]), ({}, {}))
        used = {(int(key.rsplit("/", 1)[1]) - TURNS) // 2 - FRESH for key in at.model.log.replies if int(key.rsplit("/", 1)[1]) >= TURNS}
        self.assertEqual(used, {0, 2})  # every second fresh set, so each session has some
        for row in found["pairs"]:
            self.assertEqual([in_turn_of(row, session) for session in (0, 1)], [(FRESH,), (FRESH + 2,)])
            self.assertEqual([len(sets_of(row, session)) for session in (0, 1)], [2, 2])

    def test_every_pair_needs_some_runs_in_every_session(self) -> None:
        """Without this, a session would compare a pair with a forecast that it has not made."""
        for few in ({"live_runs": 6}, {"fresh_runs_alone": 4}):
            with self.subTest(few), self.assertRaisesRegex(SystemExit, "4 pairs in 2 sessions are too many for"):
                self.chosen(0, **few)
        self.assertEqual(self.chosen(0, live_runs=8)[1]["gate"], {NAME: "passed"})  # one run each, and that is enough

    def test_without_question_l2(self) -> None:
        at, found = self.chosen(5)
        self.assertEqual(found["gate"], {NAME: "left out, because the hours were not enough"})
        asked = at.model.log.attempts
        ends = follow_stage(at, "together")
        self.assertEqual((ends["summary"], ends["pairs"], at.model.log.attempts), ({}, [], asked))

    def test_not_after_a_look_at_the_runs(self) -> None:
        at, _found = self.chosen(0)
        follow_stage(at, "together")
        follow_stage(at, "choose")  # the same again changes nothing
        at.left_out = self.LEFT[:1]
        with self.assertRaisesRegex(SystemExit, "have overlapped already"):
            follow_stage(at, "choose")


class ChoiceTests(unittest.TestCase):
    @staticmethod
    def kind(pair: tuple[str, str]) -> tuple[str, ...]:
        return tuple(sorted(task[0] for task in pair))

    def test_by_hand(self) -> None:
        rows = [{"database": NAME, "tasks": tasks.split(), "error": error} for tasks, error in (
            ("a1 b1", 0.9), ("a1 b2", 0.8), ("a2 b2", 0.7), ("a3 b3", 0.6), ("a4 c1", 0.5), ("c1 c2", 0.45), ("c3 c4", 0.4), ("d1 d2", 0.05), ("d3 d4", 0.04),
        )]
        found = choose(rows, self.kind, 9, 2, 0.05, random.Random(1))
        # a1 is taken, a3 b3 would be the third of its kind, c1 is taken, and the last pair hardly ever goes wrong
        self.assertEqual([row["tasks"] for row in found], [["a1", "b1"], ["a2", "b2"], ["a4", "c1"], ["c3", "c4"], ["d1", "d2"]])
        self.assertEqual([row["tasks"] for row in choose(rows, self.kind, 2, 2, 0.05, random.Random(1))], [["a1", "b1"], ["a2", "b2"]])

    def test_chance_decides_between_equals(self) -> None:
        rows = [{"database": NAME, "tasks": list(pair), "error": 0.5} for pair in combinations("abcd", 2)]
        first = Counter(tuple(choose(rows, self.kind, 1, 2, 0.05, random.Random(seed))[0]["tasks"]) for seed in range(600))
        self.assertEqual(len(first), 6)
        self.assertGreater(min(first.values()), 60)

    def test_pairs_of_the_live_trial_are_marked(self) -> None:
        report = json.loads((REPO_ROOT / "runs/live-trial/live/report.json").read_text(encoding="utf-8"))
        self.assertEqual({("workbench", task) for task in report["right_alone"]}, tasks_of_the_trial())
        self.assertEqual(len(tasks_of_the_trial()), 28)


class BesideTests(unittest.TestCase):
    """Rule 20. In this store, each of the four items has three tasks that change its number, and one that only looks it up."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def test_the_group_of_every_pair(self) -> None:
        asked = model(str(self.folder), stand_in())
        records = {task: touched(STORE, [run_alone(STORE, STORE.agent(asked, task, 0))]) for task in STORE.tasks}
        item, looks = (lambda task: task.split("-")[-1]), (lambda pair: any(task.startswith("look") for task in pair))
        both_change = {pair for pair in combinations(STORE.tasks, 2) if item(pair[0]) == item(pair[1]) and not looks(pair)}
        one_looks = {pair for pair in combinations(STORE.tasks, 2) if item(pair[0]) == item(pair[1]) and looks(pair)}
        self.assertEqual((len(both_change), len(one_looks)), (12, 12))
        foretold, strangers = {("add-5-beans", "add-7-beans"), BOTH_ADD}, ("add-5-apples", "add-5-beans")
        forecast = {**{pair: {"error": 0.3, "news": 0.1} for pair in foretold}, strangers: {"error": 0.0, "news": 0.2}, ("add-7-apples", "add-5-beans"): {"error": 0.0, "news": 0.0}}
        found = with_their_groups(STORE, records, forecast, {BOTH_ADD})
        of = {name: {tuple(row["tasks"]) for row in found if group(row) == name} for name in (CHOSEN, *DRAWN, APART)}
        self.assertEqual(of, {CHOSEN: {BOTH_ADD}, FORETOLD: foretold - {BOTH_ADD}, SAME_RECORD: both_change - foretold, TOUCHES: one_looks, ONLY_NEWS: {strangers}, APART: set()})
        self.assertEqual({tuple(row["tasks"]) for row in found if row[SAME_RECORD]}, both_change)  # a filter keeps them in whatever group they are
        self.assertEqual({tuple(row["tasks"]) for row in found if row[TOUCHES]}, both_change | one_looks)
        apart = replace(STORE, same_job=frozenset({frozenset(("look-corn", "set-3-corn"))}))
        self.assertEqual(len(with_their_groups(apart, records, forecast, {BOTH_ADD})), len(found) - 1)
        del records["look-corn"]  # it never did its task alone
        self.assertEqual(len(with_their_groups(STORE, records, forecast, {BOTH_ADD})), len(found) - 3)

    def test_a_pair_with_fewer_runs_has_them_all_over_the_session(self) -> None:
        self.assertEqual(spread([range(4, 8), range(1, 2)]), [(0, 4), (0, 5), (1, 1), (0, 6), (0, 7)])
        self.assertEqual(spread([range(2)] * 3), [(0, 0), (1, 0), (2, 0), (0, 1), (1, 1), (2, 1)])
        self.assertEqual(spread([range(0), range(9, 10)]), [(1, 9)])
        plan = plan_of_sessions(20, 40)
        for session in plan:
            order = spread([range(each) for each in [*session.together, *session.beside]])
            self.assertEqual(Counter(pair for pair, _number in order), Counter({pair: each for pair, each in enumerate([*session.together, *session.beside]) if each}))
            calm = [place for place, (pair, _number) in enumerate(order) if pair >= 20]
            self.assertEqual([sum(start <= place < start + 12 for place in calm) for start in range(0, 120, 12)], [2] * 10)  # one after every five others

    def test_no_reply_serves_two_runs(self) -> None:
        """Here the pairs beside have tasks in common, also with the tested ones. If two such pairs used one number, the stored reply would come at once."""
        at = self.whole_study(pairs_of_each_group=5)
        chosen = at.read("choose")
        tasks = Counter(task for row in [*chosen["pairs"], *chosen["pairs_beside"]] for task in row["tasks"])
        self.assertGreater(max(tasks.values()), 2)
        numbers = [(row["tasks"], number) for row in chosen["pairs_beside"] for session in range(2) for number in runs_of(row, session)]
        self.assertEqual(len({number for _tasks, number in numbers} | set(range(8))), len(numbers) + 8)
        before = at.model.log.attempts
        found = follow_stage(at, "together")
        rows = [*found["pairs"], *found["pairs_beside"]]
        alone = 8 * 4 * 4  # eight tasks, four fresh sets, four replies each
        self.assertEqual(at.model.log.attempts - before, alone + sum(row["requests"] for row in rows) + found["summary_of_turns"][NAME]["requests"])

    def test_the_two_limits(self) -> None:
        def row(errors: int, news: int = 0, failed: int = 0, name: str = TOUCHES, first: float = 0.0) -> dict[str, Any]:
            return {"runs": 5, "errors": errors, "errors_by_double_booking": int(errors == 2), "runs_with_news": news, "runs_without_news_in_which_an_agent_failed": failed, "requests": 50, "group": name, "first_forecast": first}

        none = what_was_missed([row(0, 2, 1)] * 20 + [row(0, name=ONLY_NEWS)] * 10 + [row(3, name=FORETOLD, first=0.4), row(1, name=FORETOLD, first=0.2)])
        self.assertEqual((none["runs"], none["errors"], none["runs_with_news"], none["runs_without_news_in_which_both_did_their_task"], none["pairs_with_errors"], none["requests"]), (150, 0, 40, 90, 0, 1500))
        self.assertAlmostEqual(none["highest_chance_in_these_pairs"], 1 - 0.05 ** (1 / 150), places=7)
        self.assertNotIn("highest_share_of_such_pairs_with_an_error", none)  # one group is drawn too often for a limit about all
        for name, pairs, news in ((TOUCHES, 20, 40), (ONLY_NEWS, 10, 0)):
            found = none["by_group"][name]
            self.assertEqual((found["pairs"], found["runs"], found["runs_with_news"]), (pairs, 5 * pairs, news))
            self.assertAlmostEqual(found["highest_share_of_such_pairs_with_an_error"], 1 - 0.05 ** (1 / pairs), places=7)
        foretold = none["by_group"][FORETOLD]  # they do not count as missed
        self.assertEqual((foretold["pairs"], foretold["errors"], round(foretold["foretold_by_the_first_runs_alone"], 9)), (2, 4, 0.3))
        self.assertNotIn("highest_share_of_such_pairs_with_an_error", foretold)
        some = what_was_missed([row(0)] * 38 + [row(1), row(2)])
        for seen, tries, limit in ((3, 200, some["highest_chance_in_these_pairs"]), (2, 40, some["by_group"][TOUCHES]["highest_share_of_such_pairs_with_an_error"])):
            self.assertAlmostEqual(sum(math.comb(tries, n) * limit**n * (1 - limit) ** (tries - n) for n in range(seen + 1)), 0.05, places=6)
        self.assertEqual((some["share_of_errors"], some["pairs_with_errors"], what_was_missed([])), (3 / 200, 2, {"pairs": 0, "by_group": {}}))
        self.assertEqual((some["errors_by_double_booking"], some["share_of_errors_without_double_bookings"]), (1, 2 / 200))

    def test_the_forecast_against_two_filters(self) -> None:
        """By hand. The first filter keeps 40 pairs: two of L2, 8 foretold ones, 10 that change one record, and 20 in which one touches what the other changes."""

        def rows(name: str, *errors: int, same: bool = False, touches: bool = True) -> list[dict[str, Any]]:
            return [{"runs": 10, "errors": one, "group": name, SAME_RECORD: same, TOUCHES: touches} for one in errors]

        ours = rows(CHOSEN, 2, 4, same=True)
        others = [*rows(FORETOLD, 3, same=True), *rows(SAME_RECORD, 1, same=True), *rows(TOUCHES, 0, 1), *rows(ONLY_NEWS, 9, touches=False)]
        sizes, kept = {CHOSEN: 2, FORETOLD: 8, SAME_RECORD: 10, TOUCHES: 20, ONLY_NEWS: 50}, {TOUCHES: 40, SAME_RECORD: 20}
        found = against_filters(ours, others, sizes, kept)
        for name, filter_finds in ((TOUCHES, (2 * 0.3 + 8 * 0.3 + 10 * 0.1 + 20 * 0.05) / 40), (SAME_RECORD, (2 * 0.3 + 8 * 0.3 + 10 * 0.1) / 20)):
            self.assertEqual(found[name]["pairs_it_keeps"], kept[name])
            self.assertAlmostEqual(found[name]["errors_per_run"]["forecast"], 0.3)
            self.assertAlmostEqual(found[name]["errors_per_run"]["filter"], filter_finds)
            self.assertAlmostEqual(found[name]["ahead_by"], 0.3 - filter_finds)
            low, high = found[name]["interval_95"]
            self.assertAlmostEqual((low + high) / 2, 0.3 - filter_finds)
            self.assertEqual(found[name]["the_forecast_is"], "ahead" if low > 0 else UNKNOWN)
        for errors, missed, verdict in ((8, 0, "ahead"), (0, 8, "behind")):
            some = against_filters(rows(CHOSEN, errors, errors), rows(TOUCHES, *[missed] * 10), {CHOSEN: 2, TOUCHES: 20}, {TOUCHES: 22, SAME_RECORD: 0})
            self.assertEqual((some[TOUCHES]["the_forecast_is"], some[SAME_RECORD]), (verdict, {"pairs_it_keeps": 0}))
        self.assertEqual(against_filters(ours, others[1:], sizes, kept), {"not_compared": f"no finished pair of the group {FORETOLD}"})

    def test_the_first_limit_also_holds_if_the_pairs_differ(self) -> None:
        """No error in 200 runs is less likely if the pairs have different chances than if all had their average."""
        rng = random.Random(1)
        for _ in range(200):
            chances = [rng.random() ** 6 for _pair in range(40)]
            self.assertLessEqual(math.prod((1 - one) ** 5 for one in chances), (1 - fmean(chances)) ** 200 + 1e-12)

    def whole_study(self, waits: Any = None, **settings: Any) -> Context:
        client = httpx.Client(base_url="https://rehearsal.invalid/v1", transport=Slow(waits or by_chance(5)))
        self.addCleanup(client.close)
        some: dict[str, Any] = {"sets_alone": 1, "live_runs": 32, "fewest_live_pairs": 4, "fewest_starts": 2, "fresh_runs_alone": 32, "sessions": 2, "pairs_of_each_group": 3, "runs_beside": 6, "runs_again": 0, **settings}
        at = Context(self.folder, Study(by_group=True, booking_apart=True, most_requests=300, **some), [NAME], "stand-in", {"max_tokens": 10}, label="test", parallel=8, workers=2)
        at.client, at.limits = client, Limits(float("inf"), 10**7, 0.0, 0.0)
        before_the_choice(at)
        follow_stage(at, "choose")
        return at

    def test_in_a_whole_study(self) -> None:
        """Each item has three pairs with a foretold error, and L2 takes one of them. In the twelve pairs with a look, one agent touches what the other one changes."""
        at = self.whole_study()
        chosen = at.read("choose")
        sizes = {CHOSEN: 4, FORETOLD: 8, SAME_RECORD: 0, TOUCHES: 12, ONLY_NEWS: 0}
        self.assertEqual((chosen["groups"][NAME], chosen["kept_by_a_filter"][NAME]), (sizes, {TOUCHES: 24, SAME_RECORD: 12}))
        drawn = Counter(row["group"] for row in chosen["pairs_beside"])
        self.assertEqual(drawn, {FORETOLD: 8, TOUCHES: 4})  # two groups are empty here, and their places go to the others
        self.assertEqual({(row["group"], row[SAME_RECORD], row[TOUCHES], row["first_forecast"] > 0, row["runs"]) for row in chosen["pairs_beside"]}, {(FORETOLD, True, True, True, 6), (TOUCHES, False, True, False, 6)})
        self.assertEqual(len({tuple(row["tasks"]) for row in [*chosen["pairs"], *chosen["pairs_beside"]]}), 16)
        found = follow_stage(at, "together")
        missed = found["summary_beside"][NAME]
        self.assertEqual((missed["pairs"], missed["runs"], missed["errors"], missed["runs_without_news_in_which_an_agent_failed"], missed["requests"]), (4, 24, 0, 0, 24 * 6))
        self.assertEqual({name: (some["pairs"], some["runs"]) for name, some in missed["by_group"].items()}, {FORETOLD: (8, 48), TOUCHES: (4, 24)})
        rates = {name: fmean(row["errors"] / row["runs"] for row in found[where] if row["group"] == name) for where, name in (("pairs", CHOSEN), ("pairs_beside", FORETOLD))}
        for name, kept in ((TOUCHES, 24), (SAME_RECORD, 12)):
            against = found["summary_against_filters"][NAME][name]
            self.assertAlmostEqual(against["ahead_by"], rates[CHOSEN] - (4 * rates[CHOSEN] + 8 * rates[FORETOLD]) / kept)  # the pairs with a look never go wrong
        self.assertEqual((found["summary"][NAME]["pairs"], found["summary"][NAME]["runs"]), (4, 32))  # they are no part of the test
        # Those without a foretold error are named in every forecast, so nobody can take other pairs afterwards.
        for session in ("session-1", "session-2"):
            saved = json.loads((self.folder / "forecasts" / f"{session}.json").read_text())
            self.assertEqual(saved["no_error_foretold"], [[NAME, *row["tasks"]] for row in chosen["pairs_beside"] if row["group"] == TOUCHES])
        path = self.folder / "choose.json"
        whole = json.loads(path.read_text())
        gone = next(row for row in whole["pairs_beside"] if row["group"] == TOUCHES)
        path.write_text(json.dumps({**whole, "pairs_beside": [row for row in whole["pairs_beside"] if row != gone]}))
        with self.assertRaisesRegex(AdapterFault, "another forecast"):
            follow_stage(at, "together")

    def test_an_error_that_the_forecast_misses_is_seen(self) -> None:
        """We call a pair calm that does go wrong. The second agent looks early and then thinks for long, so it often undoes the change of the first one."""
        at = self.whole_study(lambda task, told: 0.03 if task.startswith("Add 7") and told == 1 else 0.002, live_pairs=3, live_runs=6, fewest_live_pairs=3, fresh_runs_alone=6, sessions=1, runs_beside=10)
        path = self.folder / "choose.json"
        chosen = json.loads(path.read_text())
        (item,) = {"apples", "beans", "corn", "dates"} - {row["tasks"][0].split("-")[-1] for row in chosen["pairs"]}
        both_add = [f"add-5-{item}", f"add-7-{item}"]
        kept = [row for row in chosen["pairs_beside"] if row["group"] == TOUCHES and row["tasks"][0].split("-")[-1] != item]
        last = max(row["first_run"] + row["runs"] for row in kept)
        path.write_text(json.dumps({**chosen, "pairs_beside": [*kept, {**kept[0], "tasks": both_add, "first_run": last}]}))
        found = follow_stage(at, "together")

        def undone(acts: list[Any]) -> bool:
            """Worked out from the order alone: one agent looks before the other one's change, and changes the number after the other one's last look."""
            place = {(agent, nth): n for agent in (0, 1) for nth, n in enumerate(n for n, (who, *_more) in enumerate(acts) if who == agent)}
            return any(place[one, 0] < place[1 - one, 1] and place[1 - one, 2] < place[one, 1] for one in (0, 1))

        runs = RunLog(self.folder / "together.jsonl").done
        expected = sum(undone(run["acts"]) for name, run in runs.items() if name.startswith(f"{NAME}/{'/'.join(both_add)}/"))
        self.assertGreater(expected, 0)
        summary = found["summary_beside"][NAME]
        self.assertEqual((summary["errors"], summary["pairs_with_errors"], summary["pairs"]), (expected, 1, len(kept) + 1))
        self.assertEqual([row["errors"] for row in found["pairs_beside"]], [0] * len(kept) + [expected])

    def test_a_missing_reply_is_not_passed_over(self) -> None:
        asked, log = model(str(self.folder), stand_in()), RunLog(self.folder / "together.jsonl")
        for number in range(2):
            log.follow(STORE, asked, ("add-5-corn", "look-corn"), number)
        job = TogetherJob(Stored(self.folder / "replies.jsonl", "stand-in", json.dumps({"max_tokens": 10}), asked.log.attempts), NAME, ("add-5-corn", "look-corn"), list(log.done.values()), (), "x")
        self.assertEqual(len(look_at_all(job) or []), 2)
        lines = (self.folder / "replies.jsonl").read_text().splitlines(keepends=True)
        (self.folder / "replies.jsonl").write_text("".join(lines[:-1]))
        self.assertIsNone(look_at_all(job._replace(stored=job.stored._replace(attempts=-1))))


def number_at_the_end(asked: OneReplyPerSet, reply_set: int, agents: list[int], tasks: tuple[str, str], start: int = 10) -> int:
    """The last number that somebody put, read from the raw log. Nothing of the program that follows the runs is used."""
    calls: dict[str, list[Any]] = {task: [] for task in tasks}
    for entry in sorted((entry for key, entry in asked.log.replies.items() if key.endswith(f"/{reply_set}") and entry["agent"] in tasks), key=lambda entry: entry["position"]):
        calls[entry["agent"]] += [call["function"] for call in entry["message"].get("tool_calls") or []]
    number = start
    for agent in agents:
        call = calls[tasks[agent]].pop(0)
        if call["name"] == "put":
            number = json.loads(call["arguments"])["number"]
    return number


class TurnTests(unittest.TestCase):
    """Rule 21: the same agents, one after the other."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def turns(self, tasks: tuple[str, str], asked: OneReplyPerSet | None = None, reply_set: int = FRESH, store: Any = STORE) -> list[dict[str, Any]]:
        return both_turns(store, asked or model(self.folder, stand_in()), tasks, reply_set, judge_of(store, tasks))

    def test_by_hand(self) -> None:
        """An agent that changes a number asks four times: look, put, look, end. If its first look shows a new number, the last three are new."""
        for tasks, news, requests in (
            (BOTH_ADD, [True, True], [3, 3]), (ADD_AND_SET, [True, True], [3, 3]),
            (("add-5-apples", "look-apples"), [True, False], [1, 0]),  # whoever only looks changes nothing
            (("look-apples", "set-3-apples"), [False, True], [0, 1]), (("add-5-apples", "add-5-beans"), [False, False], [0, 0]),
        ):
            found = self.turns(tasks)
            self.assertEqual([(turn["first"], turn["ends_right"]) for turn in found], [(0, True), (1, True)])
            self.assertEqual(([turn["news"] for turn in found], [turn["requests"] for turn in found]), (news, requests), tasks)

    def test_the_number_of_a_new_record_is_no_news(self) -> None:
        """Both write a note. The second one gets number 2 instead of 1, and crosses out number 2, although nobody asks the model."""
        store = database("practice")
        found = both_turns(store, model(self.folder, stand_in()), ("note-0", "note-1"), 0, lambda result, *_more: json.loads(result) == {"notes": [["remark 0", True], ["remark 1", True]]})
        self.assertEqual([(turn["ends_right"], turn["news"], turn["requests"]) for turn in found], [(True, False, 0)] * 2)

    def test_an_agent_can_also_fail_in_turn(self) -> None:
        """This stand-in sometimes adds one too many, alone and after news. The end of each turn is read from the raw replies."""
        noisy, right, seen = model(self.folder, stand_in(faults=0.4)), {22}, Counter()  # type: ignore[var-annotated]
        for reply_set in range(FRESH, FRESH + 60):
            found = self.turns(BOTH_ADD, noisy, reply_set)
            for turn, first in zip(found, (0, 1)):
                alone = [task_calls(noisy, reply_set, task) for task in BOTH_ADD]
                after_first = number_at_the_end(noisy, reply_set, [first] * alone[first], BOTH_ADD)
                own = TURNS + 2 * reply_set + first
                if after_first == 10:  # it took its own change back, so the second one hears nothing new
                    self.assertFalse(turn["news"])
                    after_both = number_at_the_end(noisy, reply_set, [1 - first] * alone[1 - first], BOTH_ADD)
                else:
                    self.assertTrue(turn["news"])
                    after_both = number_at_the_end(noisy, own, [1 - first] * task_calls(noisy, own, BOTH_ADD[1 - first]), BOTH_ADD, after_first)
                self.assertEqual(turn["ends_right"], after_both in right)
                seen[first, turn["ends_right"]] += 1
        self.assertGreater(min(seen[first, end] for first in (0, 1) for end in (True, False)), 5, seen)

    def test_every_turn_has_replies_of_its_own(self) -> None:
        asked = model(self.folder, stand_in())
        for reply_set in (FRESH, FRESH + 1):
            self.turns(BOTH_ADD, asked, reply_set)
        numbers = Counter(int(key.rsplit("/", 1)[1]) for key in asked.log.replies)
        self.assertEqual(numbers, {FRESH: 8, FRESH + 1: 8, **{TURNS + 2 * FRESH + n: 3 for n in range(4)}})
        attempts = asked.log.attempts
        self.turns(BOTH_ADD, asked, FRESH)
        self.assertEqual(asked.log.attempts, attempts)  # nothing is asked twice

    def test_the_first_agent_must_hear_what_it_heard_alone(self) -> None:
        class Moody(type(STORE.tools)):  # type: ignore[misc]
            looks_so_far = 0

            def call(self, changed: Any, name: str, arguments: dict[str, Any]) -> Any:
                reply = super().call(changed, name, arguments)
                if name != "look":
                    return reply
                self.looks_so_far += 1
                return reply._replace(text=json.dumps({**json.loads(reply.text), "number": 100 + self.looks_so_far}))

        with self.assertRaisesRegex(AdapterFault, "the first agent of a turn is told something else"):
            self.turns(("look-apples", "look-beans"), store=replace(STORE, tools=Moody(STORE.tools.tasks)))

    def test_all_turns_of_a_pair(self) -> None:
        asked = model(self.folder, stand_in(faults=0.4))
        by_hand = [turn for reply_set in range(FRESH, FRESH + 8) for turn in self.turns(BOTH_ADD, asked, reply_set)]
        job = TurnsJob(Stored(Path(self.folder) / "replies.jsonl", "stand-in", json.dumps({"max_tokens": 10}), asked.log.attempts), NAME, BOTH_ADD, tuple(range(FRESH, FRESH + 8)))
        found = turns_of_pair(job)
        assert found
        wrong = [sum(not turn["ends_right"] for turn in by_hand[first::2]) for first in (0, 1)]
        self.assertTrue(0 < sum(wrong) < 16 and wrong[0] != wrong[1], wrong)
        self.assertEqual((found["runs"], found["wrong"], found["wrong_by_first_agent"], found["double_bookings"]), (16, sum(wrong), wrong, 0))
        self.assertEqual((found["with_news"], found["requests"]), (sum(turn["news"] for turn in by_hand), sum(turn["requests"] for turn in by_hand)))
        lines = (Path(self.folder) / "replies.jsonl").read_text().splitlines(keepends=True)
        (Path(self.folder) / "replies.jsonl").write_text("".join(lines[:-1]))
        self.assertIsNone(turns_of_pair(job._replace(stored=job.stored._replace(attempts=-1))))

    def test_the_comparison(self) -> None:
        def row(turns: int, wrong: int, runs: int, also: int, twice: tuple[int, int] = (0, 0)) -> dict[str, Any]:
            return {"in_turn": {"runs": turns, "wrong": wrong, "double_bookings": twice[0], "with_news": 3, "requests": 7}, "overlapping": {"runs": runs, "wrong": also, "double_bookings": twice[1]}}

        # Wrong in turn 0.1, 0.5 and 0, and when they overlap 0.6, 0.5 and 0.4. The second pair books twice whenever it goes wrong.
        found = compare_with_turns([row(10, 1, 50, 30), row(20, 10, 50, 25, (10, 25)), row(10, 0, 50, 20)])
        self.assertEqual((found["pairs"], found["turns"], found["turns_with_news"], found["requests"]), (3, 40, 9, 21))
        for what, in_turn, overlapping, differences in (
            ("wrong", 0.2, 0.5, [0.5, 0.0, 0.4]), ("wrong_without_double_bookings", 0.1 / 3, 1.0 / 3, [0.5, 0.0, 0.4]),
        ):
            self.assertAlmostEqual(found[what]["in_turn"], in_turn)  # every pair counts the same, also the one with more turns
            self.assertAlmostEqual(found[what]["when_overlapping"], overlapping)
            self.assertAlmostEqual(found[what]["more_by_the_overlap"], 0.3)
            wide = 4.302653 * stdev(differences) / math.sqrt(3)  # the t quantile for 2
            for ours, by_hand in zip(found[what]["interval_95"], (0.3 - wide, 0.3 + wide)):
                self.assertAlmostEqual(ours, by_hand, places=5)
        self.assertEqual(compare_with_turns([row(10, 1, 50, 20)]), {"pairs": 1})

    def test_double_bookings_stand_apart(self) -> None:
        """Let 15 apples count as two meetings at one time. In this stand-in, add 5 and set to 3 ends with 15 if the change to 3 is lost."""
        twice = lambda records: records == {"stock": {"apples": 15}}  # noqa: E731
        for number, seen in ((15, (False, True)), (16, (False, False)), (8, (True, False)), (3, (True, False))):
            records = {"stock": {"apples": number}}
            found = how_it_ends(STORE.tools.result(records), records, judge_of(STORE, ADD_AND_SET), twice)
            self.assertEqual((found["ends_right"], found["double_booking"]), seen)
        self.assertFalse(how_it_ends(STORE.tools.result({"stock": {"apples": 8}}), {"stock": {"apples": 8}}, judge_of(STORE, ADD_AND_SET), lambda _records: True)["double_booking"])  # a right end is none
        seen = [{"ends_right": True, "double_booking": False}, {"ends_right": False, "double_booking": True}, {"ends_right": False, "double_booking": False}]
        self.assertEqual(ends_of(seen), {"runs": 3, "wrong": 2, "double_bookings": 1})
        # Whoever is told it: a turn after news, a turn without, and an overlapping run.
        asked, always = model(self.folder, stand_in()), lambda _records: True
        wrong = lambda *_all: False  # noqa: E731
        for tasks in (BOTH_ADD, ("add-5-apples", "add-5-beans")):
            for turn in both_turns(STORE, asked, tasks, FRESH, wrong, always):
                self.assertTrue(turn["double_booking"])
        run = {"run": "one", "reply_set": 7, "acts": run_together(STORE, asked, BOTH_ADD, 7)}
        self.assertTrue(look_at(STORE, asked, BOTH_ADD, run, wrong, always)["double_booking"])
        with mock.patch.object(study_together, "books_twice", lambda _source, tasks: lambda _records: tasks == BOTH_ADD), mock.patch.object(study_together, "judge_of", lambda *_all: wrong):
            stored = Stored(Path(self.folder) / "replies.jsonl", "stand-in", json.dumps({"max_tokens": 10}), asked.log.attempts)
            turns, runs = turns_of_pair(TurnsJob(stored, NAME, BOTH_ADD, (FRESH,))), look_at_all(TogetherJob(stored, NAME, BOTH_ADD, [run], (), "x"))
        assert turns and runs
        self.assertEqual((turns["double_bookings"], runs[0]["double_booking"]), (2, True))


def task_calls(asked: OneReplyPerSet, reply_set: int, task: str) -> int:
    """How many calls this agent made with the replies of this set, read from the raw log."""
    return sum(len(entry["message"].get("tool_calls") or []) for key, entry in asked.log.replies.items() if key.endswith(f"/{reply_set}") and entry["agent"] == task)


class VerdictTests(unittest.TestCase):
    def test_by_hand(self) -> None:
        differences = [0.02, -0.04, 0.05, 0.01]
        found = gap([0.3 + one for one in differences], [0.3] * 4)
        wide = 3.182446 * stdev(differences) / 2  # the t quantile for 3
        self.assertAlmostEqual(found.interval(0.95)[0], 0.01 - wide, places=6)
        self.assertAlmostEqual(found.interval(0.95)[1], 0.01 + wide, places=6)
        self.assertEqual(found.verdict(0.95), "right")

    def test_the_three_answers(self) -> None:
        for value, error, verdict in (
            (0.02, 0.03, "right"),  # up to 0.083
            (0.05, 0.03, "cannot tell"),  # up to 0.113
            (0.08, 0.005, "right"),  # a small difference that is no chance
            (0.08, 0.02, "cannot tell"),  # from 0.038 to 0.122. It is not 0, but it may be close enough
            (0.15, 0.03, "cannot tell"),  # from 0.087. By the rules of the live trial this was wrong
            (0.17, 0.03, "wrong"), (-0.17, 0.03, "wrong"), (0.15, 0.10, "cannot tell"), (0.105, 0.001, "wrong"),
        ):
            self.assertEqual(Gap(value, error, 20, 0.3).verdict(0.95), verdict)
        for value, error, verdict in ((0.15, 0.03, "wrong"), (-0.15, 0.03, "wrong"), (0.15, 0.10, "cannot tell"), (0.08, 0.02, "cannot tell"), (0.02, 0.03, "right")):
            self.assertEqual(Gap(value, error, 20, 0.3).verdict(0.95, by_the_middle=True), verdict)

    def test_a_forecast_of_hardly_any_errors_cannot_turn_out_right(self) -> None:
        """If the real reply times leave no errors without news, both sides are near 0, and that proves nothing."""
        self.assertEqual([Gap(0.001, 0.001, 20, foretold).verdict(0.95) for foretold in (0.049, 0.051)], ["cannot tell", "right"])
        self.assertEqual(chance_by_luck(Gap(0.001, 0.001, 20, 0.0).is_close), 1)
        self.assertEqual(Gap(0.2, 0.01, 20, 0.0).verdict(0.95), "wrong")  # but it can turn out wrong

    def test_the_chance_by_luck(self) -> None:
        rows = [{"runs": 20, "errors": n, "forecast": 0.25, "runs_with_news": 8, "forecast_of_news": 0.4 + n / 1000, "requests": 1} for n in (4, 5, 6, 5, 4, 6)]
        found = compare(rows)["errors"]
        one = gap([row["errors"] / 20 for row in rows], [0.25] * 6)
        self.assertAlmostEqual(t_quantile(1 - found["chance_by_luck"] / 2, 5), MARGIN / one.error, places=4)  # the middle is 0
        self.assertEqual((found["verdict"], found["in_overlapping_runs"], found["foretold"]), ("right", 0.25, 0.25))


    STUDY = Study(by_group=True, booking_apart=True, most_requests=300)

    @staticmethod
    def rows(gaps: list[list[float]], forecast: float = 0.4) -> list[dict[str, Any]]:
        """`gaps` holds errors minus forecast for each pair (rows) in each session (columns), and every session has 100 runs of each pair."""
        found = []
        for some in gaps:
            sessions = [{"forecast": forecast, "forecast_of_news": 0.5, "runs": 100, "errors": round(100 * (forecast + one)), "runs_with_news": 50} for one in some]
            found.append({"runs": 100 * len(some), "errors": sum(one["errors"] for one in sessions), "forecast": forecast, "runs_with_news": 50 * len(some), "forecast_of_news": 0.5, "requests": 1, "sessions": sessions})
        return found

    def test_right_needs_both_intervals(self) -> None:
        """Ten pairs in ten sessions. Either the pairs differ or the sessions do, by 3 or by 20 points around the forecast."""
        sign, ten = [(-1) ** n for n in range(10)], [*range(10)]
        for by_pair, by_session, off, verdict in ((0.03, 0.01, 0.0, RIGHT), (0.20, 0.01, 0.0, UNKNOWN), (0.01, 0.20, 0.0, UNKNOWN), (0.03, 0.01, 0.2, WRONG), (0.03, 0.01, -0.2, WRONG), (0.01, 0.20, 0.2, UNKNOWN)):
            found = compare_by_session(self.rows([[off + by_pair * one + by_session * other for other in sign] for one in sign]), ten, self.STUDY)["errors"]
            self.assertEqual(found["verdict"], verdict, (by_pair, by_session, off))
            for interval, spread_ in ((found["interval_95"], by_pair), (found["interval_95_over_machines"], by_session)):
                wide = 2.262157 * spread_ / 3  # the t quantile for 9, and the standard error of ten values that are this far from their middle
                for ours, by_hand in zip(interval, (off - wide, off + wide), strict=True):
                    self.assertAlmostEqual(ours, by_hand, places=5)
            self.assertEqual((found["machines_started"], found["claims"]["0.95"]), (10, verdict))
            self.assertAlmostEqual(found["in_overlapping_runs"], 0.4 + off)

    def test_too_few_machines_or_pairs(self) -> None:
        """Otherwise everything fits exactly."""
        rows = self.rows([[0.0] * 10] * 10)
        for pairs, starts, verdict in ((10, [*range(10)], RIGHT), (10, [0, 0, 1, 1, 2, 3, 4, 5, 6, 7], RIGHT), (10, [n // 2 for n in range(10)], NOT_TESTED), (7, [*range(10)], NOT_TESTED)):
            found = compare_by_session(rows[:pairs], starts, self.STUDY)
            self.assertEqual((found["errors"]["verdict"], found["errors"]["claims"]["0.975"], found["news"]["verdict"], found["errors"]["machines_started"]), (verdict, verdict, verdict, len(set(starts))))
        self.assertEqual(compare_by_session(self.rows([[0.0] * 10] * 10, forecast=0.04), [*range(10)], self.STUDY)["errors"]["verdict"], NOT_TESTED)

    def test_a_session_that_lost_a_pair_does_not_count(self) -> None:
        rows = self.rows([[0.0] * 9 + [0.5]] * 9 + [[0.0] * 10])
        rows[0]["sessions"][9] = {**rows[0]["sessions"][9], "runs": 0, "errors": 0}
        found = compare_by_session(rows, [*range(10)], self.STUDY)["errors"]
        self.assertEqual((found["verdict"], found["machines_started"], found["interval_95_over_machines"]), (RIGHT, 9, [0.0, 0.0]))
        for row in rows:
            row["sessions"] = [{**one, "runs": 0} for one in row["sessions"]]
        self.assertEqual(compare_by_session(rows, [*range(10)], self.STUDY)["errors"]["verdict"], NOT_TESTED)

    def test_what_stands_next_to_the_test(self) -> None:
        def row(errors: int, forecast: float, general: float, times: float, trial: bool, able: float = 1.0) -> dict[str, Any]:
            session = {"forecast": forecast, "forecast_of_news": 0.0, "runs": 10, "errors": errors, "runs_with_news": 0}
            return {"share_in_which_both_do_their_task": able, "errors_by_double_booking": errors // 5, "forecast_of_double_bookings": forecast / 4, "runs": 10, "errors": errors, "forecast": forecast, "with_general_times": general, "forecast_with_the_times_of_these_runs": times, "in_the_trial": trial, "runs_with_news": 0, "forecast_of_news": 0.0, "requests": 1, "sessions": [session]}

        found = compare_all([row(10, 1.0, 0.5, 1.0, True), row(0, 0.0, 0.5, 0.0, True), row(5, 0.5, 0.5, 0.0, False)], [0], self.STUDY)
        self.assertEqual((found["errors"]["verdict"], found["errors"]["interval_95_over_machines"]), (NOT_TESTED, None))
        self.assertFalse({"verdict", "chance_by_luck"} & set(found["pairs_of_the_trial"]["errors"]))  # only the test itself has a verdict
        brier = found["brier_score"]
        # The first two pairs are foretold exactly. In the third, every single run is 0.5 away from a forecast of 0.5.
        self.assertAlmostEqual(brier["forecast"], 0.25 / 3)
        for name, score in (("with_general_times", 0.25), ("one_guess_for_all_pairs", 0.25), ("with_the_times_of_these_runs", 0.5 / 3)):
            self.assertAlmostEqual(brier[name]["score"], score)
            self.assertAlmostEqual(brier[name]["ours_is_lower_by"], score - 0.25 / 3)
            low, high = brier[name]["interval_95"]
            self.assertAlmostEqual((low + high) / 2, score - 0.25 / 3)
            self.assertLess(low, high)
        self.assertAlmostEqual(found["average_distance_per_pair"], 0)
        self.assertEqual((found["pairs_of_the_trial"]["pairs"], found["other_pairs"]), (2, {"pairs": 1}))

    def test_the_rates_counted_otherwise(self) -> None:
        """Rules 16 and 22. They stand next to the test, so they have no verdict."""

        def row(errors: int, twice: int, forecast: float, also: float, able: float) -> dict[str, Any]:
            return {"runs": 10, "errors": errors, "errors_by_double_booking": twice, "forecast": forecast, "forecast_of_double_bookings": also, "share_in_which_both_do_their_task": able}

        found = counted_otherwise([row(4, 1, 0.5, 0.2, 1.0), row(2, 2, 0.1, 0.0, 0.5), row(0, 0, 0.0, 0.0, 0.0)])
        without, able = found["without_double_bookings"], found["where_both_do_their_task"]
        self.assertAlmostEqual(without["in_overlapping_runs"], (0.3 + 0.0 + 0.0) / 3)
        self.assertAlmostEqual(without["foretold"], (0.3 + 0.1 + 0.0) / 3)
        self.assertAlmostEqual(without["difference"], -0.1 / 3)
        # In half of the runs of the second pair, both do their task. So its two errors are among about five runs. The third pair never does, so it says nothing.
        self.assertEqual(able["pairs"], 2)
        self.assertAlmostEqual(able["in_overlapping_runs"], (0.4 + 0.2 / 0.5) / 2)
        self.assertAlmostEqual(able["foretold"], (0.5 + 0.1 / 0.5) / 2)
        self.assertFalse({"verdict", "chance_by_luck"} & {*without, *able})
        self.assertNotIn("where_both_do_their_task", counted_otherwise([row(0, 0, 0.0, 0.0, 1.0), row(0, 0, 0.0, 0.0, 0.0)]))


class StageTests(unittest.TestCase):
    def test_the_forecast_is_right_for_agents_that_really_overlap(self) -> None:
        with tempfile.TemporaryDirectory() as folder, httpx.Client(base_url="https://rehearsal.invalid/v1", transport=Slow(by_chance(3))) as client:
            study = Study(by_group=True, booking_apart=True, most_requests=300, sets_alone=1, live_runs=160, fewest_live_pairs=4, fewest_starts=2, fresh_runs_alone=16, sessions=2, pairs_of_each_group=2, runs_beside=10, runs_again=21)
            at = Context(Path(folder), study, [NAME, "practice"], "stand-in", {"max_tokens": 10}, label="test", parallel=8, workers=2)
            at.names = [NAME]
            at.client, at.limits = client, Limits(float("inf"), 10**7, 0.0, 0.0)
            before_the_choice(at)
            chosen = follow_stage(at, "choose")
            self.assertEqual((chosen["gate"], [(row["runs"], row["fresh_sets"]) for row in chosen["pairs"]]), ({NAME: "passed"}, [(40, 2)] * 4))  # one pair for each item
            asked = at.model.log.attempts
            found = follow_stage(at, "together")
            again = follow_stage(at, "together")
            twice = follow_stage(at, "again")
        self.assertEqual((again["replies"], twice["replies"]), (found["replies"], found["replies"]))  # everything is stored
        self.assertEqual((twice["summary"][NAME]["runs"], [sum(OWN_AGAIN + OF_A_SESSION * session <= row["own"] < OWN_AGAIN + OF_A_SESSION * (session + 1) for row in twice["runs"]) for session in (0, 1)]), (21, [10, 11]))
        summary = found["summary"][NAME]
        self.assertEqual((summary["pairs"], summary["runs"], found["runs_that_were_cut_off"]), (4, 160, 0))
        beside = found["summary_beside"][NAME]["by_group"]
        self.assertEqual({name: (some["pairs"], some["runs"]) for name, some in beside.items()}, {FORETOLD: (6, 60), TOUCHES: (2, 20)})
        self.assertEqual(beside[TOUCHES]["requests"], 20 * 6)  # four replies for the change, two for the look
        in_turn = found["summary_of_turns"][NAME]
        self.assertEqual((in_turn["turns"], in_turn["turns_with_news"], in_turn["requests"], in_turn["wrong"]["in_turn"]), (16, 16, 16 * 3, 0))  # the second agent looks, and from then on it asks anew
        self.assertEqual(found["replies"] - asked, 8 * 2 * 4 + summary["requests"] + sum(some["requests"] for some in beside.values()) + in_turn["requests"] + twice["summary"][NAME]["requests"])  # eight tasks alone, twice, with four requests each. Every overlapping run asks for all its replies
        for row, both in zip(found["pairs"], found["pairs_in_turn"], strict=True):
            self.assertEqual((both["tasks"], both["overlapping"]["runs"]), (row["tasks"], row["runs"]))
            self.assertGreaterEqual(both["overlapping"]["wrong"], row["errors"])
        self.assertGreater(in_turn["wrong"]["interval_95"][0], 0)
        self.assertEqual(in_turn["wrong"]["more_by_the_overlap"], in_turn["wrong"]["when_overlapping"])
        self.assertEqual(in_turn["wrong"], in_turn["wrong_without_double_bookings"])  # this store has no meetings
        # These agents always do the same alone, so with the times of the runs themselves the forecast is not only close but exact.
        for row in found["pairs"]:
            self.assertAlmostEqual(row["forecast_with_the_times_of_these_runs"], row["errors"] / row["runs"])
            self.assertAlmostEqual(row["forecast_of_news_with_the_times_of_these_runs"], row["runs_with_news"] / row["runs"])
        self.assertGreater(sum(row["errors"] for row in found["pairs"]), 8)

    def test_too_few_pairs(self) -> None:
        with tempfile.TemporaryDirectory() as folder, httpx.Client(base_url="https://rehearsal.invalid/v1", transport=stand_in()) as client:
            at = Context(Path(folder), Study(by_group=True, booking_apart=True, most_requests=300, sets_alone=1), [NAME], "stand-in", {"max_tokens": 10}, label="test", workers=2)
            at.client, at.limits = client, Limits(float("inf"), 10**7, 0.0, 0.0)
            before_the_choice(at)
            self.assertEqual(follow_stage(at, "choose")["gate"], {NAME: "not passed: only 4 pairs, and 8 are needed"})
            asked = at.model.log.attempts
            found = follow_stage(at, "together")
            self.assertEqual((found["summary"], found["summary_beside"], at.model.log.attempts), ({}, {}, asked))


if __name__ == "__main__":
    unittest.main()

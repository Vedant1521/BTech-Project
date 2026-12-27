"""Step 4.16, rules 7 and 8: agents that really run at the same time, with a stand-in model on a made-up store."""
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

import study_together
from live_agents.k1 import Limits, ProviderError, ReplyLog
from live_agents.task_agent import OneReplyPerSet
from order_study.measures import chance_by_luck, t_quantile
from order_study.practice import stand_in
from run_order_study import Context, Study, follow_stage
from study_after_news import judge_of
from study_orders import StudyOrders, run_alone, timed_steps
from study_pairs import Stored
from study_together import CLOSE, FRESH, TOGETHER, Gap, Recorded, RunLog, TogetherJob, choose, compare, compare_pair, gap, look_at, run_together, thinking_times
from test_study_after_news import BOTH_ADD, NAME, STORE, changed, every_outcome, want_of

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

    def test_each_real_run_is_judged_as_worked_out_by_hand(self) -> None:
        slow, seen = model(self.folder, Slow(by_chance(1))), Counter()  # type: ignore[var-annotated]
        for n, tasks in enumerate((BOTH_ADD, ADD_AND_SET, ("add-5-apples", "look-apples"), ("add-5-apples", "add-5-beans"))):
            wants, judge = tuple(map(want_of, tasks)), judge_of(STORE, tasks)
            right = {changed(wants[1], changed(wants[0], 10)), changed(wants[0], changed(wants[1], 10))}
            for reply_set in range(100 * n, 100 * n + 40):  # its own sets, because a stored reply would come at once
                acts = run_together(STORE, slow, tasks, reply_set)
                found = look_at(STORE, slow, tasks, {"run": "one", "reply_set": reply_set, "acts": acts}, judge)
                if tasks[1] == "add-5-beans":
                    self.assertEqual((found["news"], found["error"], found["right"]), (False, False, True))
                    continue
                by_hand = every_outcome(wants, Recorded(acts, [0.001], ""))
                news = by_hand[0][1][1]
                error = not news and by_hand[0][1][0] not in right
                self.assertEqual((found["news"], found["error"], found["right"]), (news, error, None if news else True), (tasks, acts))
                seen[tasks, news, error] += 1
        for tasks in (BOTH_ADD, ADD_AND_SET):
            self.assertTrue(seen[tasks, True, False] and seen[tasks, False, True], seen)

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
            (0.15, 0.03, "wrong"), (-0.15, 0.03, "wrong"), (0.15, 0.10, "cannot tell"), (0.105, 0.001, "wrong"),
        ):
            self.assertEqual(Gap(value, error, 20, 0.3).verdict(0.95), verdict)

    def test_a_forecast_of_hardly_any_errors_cannot_turn_out_right(self) -> None:
        """If the real reply times leave no errors without news, both sides are near 0, and that proves nothing."""
        self.assertEqual([Gap(0.001, 0.001, 20, foretold).verdict(0.95) for foretold in (0.049, 0.051)], ["cannot tell", "right"])
        self.assertEqual(chance_by_luck(Gap(0.001, 0.001, 20, 0.0).is_close), 1)
        self.assertEqual(Gap(0.2, 0.01, 20, 0.0).verdict(0.95), "wrong")  # but it can turn out wrong

    def test_the_chance_by_luck(self) -> None:
        rows = [{"runs": 20, "errors": n, "forecast": 0.25, "runs_with_news": 8, "forecast_of_news": 0.4 + n / 1000, "requests": 1} for n in (4, 5, 6, 5, 4, 6)]
        found = compare(rows)["errors"]
        one = gap([row["errors"] / 20 for row in rows], [0.25] * 6)
        self.assertAlmostEqual(t_quantile(1 - found["chance_by_luck"] / 2, 5), CLOSE / one.error, places=4)  # the middle is 0
        self.assertEqual((found["verdict"], found["in_overlapping_runs"], found["foretold"]), ("right", 0.25, 0.25))


class StageTests(unittest.TestCase):
    def test_the_forecast_is_right_for_agents_that_really_overlap(self) -> None:
        with tempfile.TemporaryDirectory() as folder, httpx.Client(base_url="https://rehearsal.invalid/v1", transport=Slow(by_chance(3))) as client:
            study = Study(by_group=True, booking_apart=True, most_requests=300, sets_alone=1, live_runs=160, fewest_live_pairs=4, fresh_runs_alone=16)
            at = Context(Path(folder), study, [NAME, "practice"], "stand-in", {"max_tokens": 10}, label="test", parallel=8, workers=2)
            at.names = [NAME]
            at.client, at.limits = client, Limits(float("inf"), 10**7, 0.0, 0.0)
            for stage in ("alone", "forecast"):
                follow_stage(at, stage)
            chosen = follow_stage(at, "choose")
            self.assertEqual((chosen["gate"], [(row["runs"], row["fresh_sets"]) for row in chosen["pairs"]]), ({NAME: "passed"}, [(40, 2)] * 4))  # one pair for each item
            asked = at.model.log.attempts
            found = follow_stage(at, "together")
            again = follow_stage(at, "together")
        self.assertEqual(again["replies"], found["replies"])  # everything is stored
        summary = found["summary"][NAME]
        self.assertEqual((summary["pairs"], summary["runs"], found["runs_that_were_cut_off"]), (4, 160, 0))
        self.assertEqual(found["replies"] - asked, 8 * 2 * 4 + summary["requests"])  # eight tasks alone, twice, with four requests each. Every overlapping run asks for all its replies
        # These agents always do the same alone, so with the same times the forecast is not only close but exact.
        for measure in ("errors", "news"):
            self.assertAlmostEqual(summary[measure]["difference"], 0)
            self.assertEqual(summary[measure]["verdict"], "right")
        self.assertGreater(summary["errors"]["foretold"], 0.05)

    def test_too_few_pairs(self) -> None:
        with tempfile.TemporaryDirectory() as folder, httpx.Client(base_url="https://rehearsal.invalid/v1", transport=stand_in()) as client:
            at = Context(Path(folder), Study(by_group=True, booking_apart=True, most_requests=300, sets_alone=1), [NAME], "stand-in", {"max_tokens": 10}, label="test", workers=2)
            at.client, at.limits = client, Limits(float("inf"), 10**7, 0.0, 0.0)
            for stage in ("alone", "forecast"):
                follow_stage(at, stage)
            self.assertEqual(follow_stage(at, "choose")["gate"], {NAME: "not passed: only 4 pairs, and 8 are needed"})
            asked = at.model.log.attempts
            self.assertEqual((follow_stage(at, "together")["summary"], at.model.log.attempts), ({}, asked))


if __name__ == "__main__":
    unittest.main()

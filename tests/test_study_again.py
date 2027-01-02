"""Step 4.42, rule 28: overlapping runs that go on a second time from their first news, with a stand-in model on a made-up store."""
from __future__ import annotations

import json
import math
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from statistics import fmean
from typing import Any
from unittest import mock

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
for folder in ("src", "scripts", "tests"):
    if str(REPO_ROOT / folder) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / folder))

import study_again
from live_agents.k1 import Limits
from live_agents.task_agent import OneReplyPerSet
from order_study.practice import stand_in
from run_order_study import Context, Study, follow_stage
from study_again import OF_A_SESSION, OWN_AGAIN, AgainJob, compare, once_more
from study_orders import run_alone
from study_pairs import Stored
from study_together import TURNS, RunLog, runs_of
from test_study_after_news import BOTH_ADD, NAME, STORE, ends_of_the_turns, want_of
from test_study_together import ADD_AND_SET, Slow, before_the_choice, by_chance, model


def raw(asked: OneReplyPerSet, task: str, reply_set: int) -> list[dict[str, Any]]:
    """All replies of one set to one agent, in order. Every reply of this stand-in holds one call, or none at the end."""
    return sorted((entry for entry in asked.log.replies.values() if entry["agent"] == task and entry["draw"] == reply_set), key=lambda entry: entry["position"])


def by_hand(asked: OneReplyPerSet, tasks: tuple[str, str], run: dict[str, Any], own: int) -> tuple[int, int, int, int]:
    """A second program for the same thing, step by step and with nothing of the first one. It gives both final numbers, the agent that hears the first news, and the new requests."""
    alone = [run_alone(STORE, STORE.agent(asked, task, 0)).texts for task in tasks]

    def act(number: int, entry: dict[str, Any]) -> tuple[int, str]:
        call = entry["message"]["tool_calls"][0]["function"]
        given = json.loads(call["arguments"])
        return (number, json.dumps({"item": given["item"], "number": number})) if call["name"] == "look" else (given["number"], "Saved.")

    replies, told, waits, last, number, who = [raw(asked, task, run["reply_set"]) for task in tasks], [[], []], [[], []], [0.0, 0.0], 10, None  # type: ignore[var-annotated]
    for agent, moment, _thinks in run["acts"]:
        number, text = act(number, replies[agent][len(told[agent])])
        told[agent].append(text)
        waits[agent].append(moment - last[agent])
        last[agent] = moment
        if who is None and text != alone[agent][len(told[agent]) - 1]:
            who = agent
    assert who is not None
    then, number = number, 10
    known = [next((n for n, (one, other) in enumerate(zip(some, alone[agent])) if one != other), len(some)) for agent, some in enumerate(told)]  # so many tool replies were the same as alone
    new, now, used = [raw(asked, task, own) for task in tasks], [[], []], [0, 0]  # type: ignore[var-annotated]

    def next_one(agent: int) -> tuple[dict[str, Any], float]:
        n = len(now[agent])
        if n <= known[agent] and now[agent] == told[agent][:n]:
            return replies[agent][n], waits[agent][n] if n < len(waits[agent]) else 0.0
        used[agent] += 1
        entry = new[agent][used[agent] - 1]
        return entry, entry["ms"] / 1000

    steps = [next_one(agent) for agent in (0, 1)]
    due = [seconds for _entry, seconds in steps]
    while able := [agent for agent in (0, 1) if steps[agent][0]["message"].get("tool_calls")]:
        agent = min(able, key=due.__getitem__)
        number, text = act(number, steps[agent][0])
        now[agent].append(text)
        steps[agent] = next_one(agent)
        due[agent] += steps[agent][1]
    return then, number, who, sum(used)


class OnceMoreTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def runs_with_news(self, asked: OneReplyPerSet, tasks: tuple[str, str], numbers: range) -> list[dict[str, Any]]:
        """These two pairs have a task in common, so each one needs run numbers of its own. Otherwise a stored reply would come back at once."""
        log = RunLog(self.folder / "together.jsonl")
        for n in numbers:
            log.follow(STORE, asked, tasks, n)
        alone = [run_alone(STORE, STORE.agent(asked, task, 0)).texts for task in tasks]
        found = []
        for run in (run for name, run in log.done.items() if name.startswith(f"{NAME}/{'/'.join(tasks)}/")):
            number, told, news = 10, [[], []], False  # type: ignore[var-annotated]
            for agent, *_more in run["acts"]:
                call = raw(asked, tasks[agent], run["reply_set"])[len(told[agent])]["message"]["tool_calls"][0]["function"]
                given = json.loads(call["arguments"])
                number = number if call["name"] == "look" else given["number"]
                told[agent].append(json.dumps({"item": given["item"], "number": number}) if call["name"] == "look" else "Saved.")
                n = len(told[agent]) - 1
                news |= n >= len(alone[agent]) or told[agent][n] != alone[agent][n]
            if news:
                found.append(run)
        return found

    def test_each_run_ends_as_worked_out_by_hand(self) -> None:
        asked, seen = model(str(self.folder), Slow(by_chance(7))), Counter()  # type: ignore[var-annotated]
        for place, tasks in enumerate((BOTH_ADD, ADD_AND_SET)):
            right = ends_of_the_turns(tuple(map(want_of, tasks)))
            for n, run in enumerate(self.runs_with_news(asked, tasks, range(100 * place, 100 * place + 45))):
                own, before, attempts = OWN_AGAIN + 1000 * place + n, set(asked.log.replies), asked.log.attempts
                found = once_more(STORE, asked, AgainJob(Stored(Path(), "", "{}", 0), NAME, tasks, run, own))
                new = set(asked.log.replies) - before
                then, now, who, requests = by_hand(asked, tasks, run, own)
                self.assertEqual((found["wrong_then"], found["wrong_again"], found["requests"]), (then not in right, now not in right, requests), (tasks, run))
                self.assertEqual((len(new), asked.log.attempts - attempts), (requests, requests))  # nothing before the news is asked again
                self.assertTrue(all(key.endswith(f"/{own}") for key in new))
                self.assertEqual(found["seconds_again"], raw(asked, tasks[who], own)[0]["ms"] / 1000)
                seen[found["wrong_then"], found["wrong_again"]] += 1
        self.assertEqual(len(seen), 4, seen)  # every combination came up, so the two ends are not the same draw

    def test_the_same_again_from_what_is_stored(self) -> None:
        asked = model(str(self.folder), Slow(by_chance(8)))
        run = self.runs_with_news(asked, BOTH_ADD, range(12))[0]
        job = AgainJob(Stored(Path(), "", "{}", 0), NAME, BOTH_ADD, run, OWN_AGAIN)
        first, attempts = once_more(STORE, asked, job), asked.log.attempts
        self.assertEqual((once_more(STORE, asked, job), asked.log.attempts), (first, attempts))


class SummaryTests(unittest.TestCase):
    @staticmethod
    def row(pair: str, then: bool, again: bool, seconds: tuple[float | None, float | None] = (1.0, 1.5)) -> dict[str, Any]:
        return {"tasks": list(pair), "wrong_then": then, "wrong_again": again, "double_booking_then": then, "double_booking_again": False, "seconds_then": seconds[0], "seconds_again": seconds[1], "requests": 3}

    def test_by_hand(self) -> None:
        """Four pairs with 2, 2, 1 and 1 runs. The second end is wrong more often by 1, 0, 1 and -1 runs."""
        rows = [self.row("ab", False, True), self.row("ab", True, True), self.row("cd", True, False), self.row("cd", False, True), self.row("ef", False, True, (2.0, 4.0)), self.row("gh", True, False, (None, 9.0))]
        found = compare(rows)
        self.assertEqual({what: found[what] for what in ("runs", "pairs", "wrong_then", "wrong_again", "wrong_only_then", "wrong_only_again", "double_booking_then", "double_booking_again", "requests")}, {
            "runs": 6, "pairs": 4, "wrong_then": 3, "wrong_again": 4, "wrong_only_then": 2, "wrong_only_again": 3, "double_booking_then": 3, "double_booking_again": 0, "requests": 18,
        })
        without = [(1 - one) / (6 - runs) for one, runs in ((1, 2), (0, 2), (1, 1), (-1, 1))]  # if a pair is left out
        wide = 3.182446 * math.sqrt(3 / 4 * sum((one - fmean(without)) ** 2 for one in without))  # the t quantile for 3
        about = found["more_wrong_again"]
        self.assertAlmostEqual(about["value"], 1 / 6)
        for ours, theirs in zip(about["interval_95"], (1 / 6 - wide, 1 / 6 + wide), strict=True):
            self.assertAlmostEqual(ours, theirs, places=5)
        self.assertAlmostEqual(found["more_seconds_again"]["value"], (4 * 0.5 + 2.0) / 5)  # one run has no time
        self.assertEqual((found["median_seconds_then"], found["median_seconds_again"]), (1.0, 1.5))
        self.assertEqual(compare([])["runs"], 0)


class StageTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def study(self, transport: httpx.BaseTransport, **settings: Any) -> Context:
        client = httpx.Client(base_url="https://rehearsal.invalid/v1", transport=transport)
        self.addCleanup(client.close)
        some: dict[str, Any] = {"sets_alone": 1, "live_runs": 240, "fewest_live_pairs": 4, "fewest_starts": 2, "fresh_runs_alone": 16, "sessions": 2, "forecast_timings": 20, "pairs_of_each_group": 1, "runs_beside": 2, "runs_again": 150, **settings}
        at = Context(self.folder, Study(by_group=True, booking_apart=True, most_requests=300, **some), [NAME], "stand-in", {"max_tokens": 10}, label="test", parallel=8, workers=2)
        at.client, at.limits = client, Limits(float("inf"), 10**7, 0.0, 0.0)
        return at

    def until_together(self, at: Context) -> dict[str, Any]:
        before_the_choice(at)
        follow_stage(at, "choose")
        return follow_stage(at, "together")

    def test_the_same_lottery_twice(self) -> None:
        """This stand-in answers the same way whenever it is asked. So both ends go wrong equally often, apart from chance."""
        at = self.study(Slow(by_chance(9)))
        self.until_together(at)
        before = at.model.log.attempts
        found = follow_stage(at, "again")
        summary = found["summary"][NAME]
        self.assertEqual(summary["runs"], 150)
        self.assertEqual(sum(int(key.rsplit("/", 1)[1]) >= OWN_AGAIN for key in at.model.log.replies), summary["requests"])
        self.assertEqual({row["own"] for row in found["runs"]}, {OWN_AGAIN + OF_A_SESSION * session + n for session in (0, 1) for n in range(75)})
        for row in found["runs"]:  # each one belongs to the session whose machine made the run
            number, session = int(row["run"].rsplit("/", 1)[1]), (row["own"] - OWN_AGAIN) // OF_A_SESSION
            (place,) = (one for which in ("pairs", "pairs_beside") for one in at.read("choose")[which] if one["tasks"] == row["tasks"])
            self.assertIn(number, runs_of(place, session))
        self.assertEqual(len({row["run"] for row in found["runs"]}), summary["runs"])  # no run twice
        self.assertGreater(min(summary[what] for what in ("wrong_then", "wrong_again", "wrong_only_then", "wrong_only_again")), 3)
        discordant = summary["wrong_only_then"] + summary["wrong_only_again"]
        self.assertLess(abs(summary["wrong_only_then"] - summary["wrong_only_again"]), 4 * math.sqrt(discordant))
        self.assertEqual(at.model.log.attempts, before)  # the stage itself asks nobody
        self.assertGreater(OWN_AGAIN, TURNS + 2 * 10_000)  # no other stage uses these numbers
        self.assertLessEqual(math.ceil(Study.runs_again / Study.sessions), OF_A_SESSION)

    def test_an_agent_that_answers_otherwise_and_later_is_seen(self) -> None:
        """Assumption A7 is false for this one. When it goes on from stored replies, it always puts its own number back, and it needs 0.05 s more."""
        inner = stand_in()

        class Otherwise(httpx.BaseTransport):
            goes_on = False

            def handle_request(self, request: httpx.Request) -> httpx.Response:
                if not self.goes_on:
                    return Slow(by_chance(10)).handle_request(request)
                messages = json.loads(request.content)["messages"]
                told = [json.loads(message["content"]) if message["content"].startswith("{") else message["content"] for message in messages if message["role"] == "tool"]
                reply = Slow(lambda _task, _told: 0.06).handle_request(request)
                puts = [json.loads(call["function"]["arguments"]) for message in messages for call in message.get("tool_calls") or [] if call["function"]["name"] == "put"]
                if len(puts) == 1 and isinstance(told[-1], dict) and len(told) == 3 and told[-1]["number"] != puts[0]["number"]:
                    for _ in range(200):  # the stand-in decides by chance, so ask until it decides badly
                        body = json.loads(reply.content)
                        if json.loads(body["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"]) == puts[0]:
                            break
                        reply = inner.handle_request(request)
                return reply

        server, ask = Otherwise(), study_again.go_on_again

        def ask_otherwise(*some: Any) -> None:
            server.goes_on = True
            ask(*some)
            server.goes_on = False

        at = self.study(server, live_runs=120)
        with mock.patch.object(study_again, "go_on_again", ask_otherwise):
            self.until_together(at)
        summary = follow_stage(at, "again")["summary"][NAME]
        self.assertGreater(summary["wrong_only_again"], 3 * max(1, summary["wrong_only_then"]))
        self.assertGreater(summary["more_wrong_again"]["interval_95"][0], 0)
        self.assertGreater(summary["more_seconds_again"]["interval_95"][0], 0.03)

    def test_a_missing_reply_is_not_passed_over(self) -> None:
        at = self.study(Slow(by_chance(11)), live_runs=40, runs_again=10)
        self.until_together(at)
        path = at.model.log.path
        lines = path.read_text().splitlines(keepends=True)
        gone = next(n for n, line in enumerate(lines) if json.loads(line)["draw"] == OWN_AGAIN + OF_A_SESSION)
        lost = json.loads(lines[gone])
        path.write_text("".join(line for n, line in enumerate(lines) if n != gone))
        broken = self.study(Slow(by_chance(11)), live_runs=40, runs_again=10)
        with self.assertRaisesRegex(SystemExit, "1 runs that go on once more miss a reply"):
            follow_stage(broken, "again")
        broken.allow_missing = True
        self.assertEqual(follow_stage(broken, "again")["summary"][NAME]["runs"], 9)
        follow_stage(broken, "together")  # it asks for this reply again. This stand-in may answer otherwise, and the time is a new one, so what comes after it may need other replies, too
        broken.allow_missing = False
        self.assertEqual(follow_stage(broken, "again")["summary"][NAME]["runs"], 10)
        self.assertEqual([json.loads(line)["key"] for line in path.read_text().splitlines()].count(lost["key"]), 1)

    def test_without_question_l2(self) -> None:
        at = self.study(stand_in(), fewest_live_pairs=8)
        self.until_together(at)
        before = at.model.log.attempts
        found = follow_stage(at, "again")
        self.assertEqual((found["summary"], found["runs"], at.model.log.attempts), ({}, [], before))


if __name__ == "__main__":
    unittest.main()

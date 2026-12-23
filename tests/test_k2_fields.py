"""Iteration 8: the K2 test on reply metadata, checked against stand-in providers. Nothing here uses the network."""
from __future__ import annotations

import json
import random
import sys
import tempfile
import threading
import time
import unittest
from collections import Counter
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
for folder in ("src", "scripts", "tests"):
    if str(REPO_ROOT / folder) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / folder))

import measure_reply_metadata as metadata
import run_k1
import run_k2
from live_agents import k2
from live_agents.k1 import ChatModel, Limits, NotRecorded, ProviderError, ReplyLog
from workflow_specs.ported import PORTS
from test_k1_live import FREE, GEMINI_OPTIONS, TEXTS, GeminiLike, replying, says


def setUpModule() -> None:
    """One rehearsed K1 run, with signed tool calls, that every test takes its cases from."""
    global CASES, FOLDER
    FOLDER = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(FOLDER.cleanup)
    path = Path(FOLDER.name) / "k1.jsonl"
    signing = httpx.MockTransport(GeminiLike(run_k1.rehearsal_provider(TEXTS).handler))
    with httpx.Client(base_url="https://provider.test", transport=signing) as client:
        run_k1.collect(TEXTS, ChatModel(ReplyLog(path), "m", GEMINI_OPTIONS, client=client, limits=FREE), 6)
    CASES = k2.pick_cases(ReplyLog(path))


def results(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [json.loads(m["content"]) for m in messages if m["role"] == "tool"]


def split_times(reply: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """The reply without the last-changed times, and those times."""
    records = reply["result"] if isinstance(reply["result"], list) else [reply["result"]]
    times = [holder.pop(k2.NEEDED) for holder in (reply, *records) if isinstance(holder, dict) and k2.NEEDED in holder]
    return reply, times


class K2Test(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "replies.jsonl"
        self.sent, self.counting = 0, threading.Lock()

    def run_with(self, answer: Any, *, draws: int = k2.DRAWS, limits: Limits = FREE, signed: bool = False, parallel: int = 1) -> dict[Any, Any]:
        def counting(request: httpx.Request) -> httpx.Response:
            with self.counting:  # one at a time, so that `answer` can rely on the number sent
                self.sent += 1
                return answer(request)

        with httpx.Client(base_url="https://provider.test", transport=httpx.MockTransport(counting)) as client:
            model = k2.RepeatedModel(ReplyLog(self.path), "m", GEMINI_OPTIONS, client=client, limits=limits, sleep=lambda _s: None)
            return k2.ask_all(CASES, model, signed=signed, parallel=parallel, draws=draws)


class RequestTests(K2Test):
    def test_every_agent_has_one_case_that_follows_a_tool_result(self) -> None:
        self.assertEqual(len({(c.workflow, c.agent) for c in CASES}), 18)
        self.assertTrue(all(c.messages[-1]["role"] == "tool" for c in CASES))

    def test_an_arm_changes_its_own_field_on_every_result_and_nothing_else(self) -> None:
        for case in CASES:
            base = k2.with_metadata(case, "same", 0, signed=False)
            self.assertEqual(base, k2.with_metadata(case, "same", 7, signed=False))
            for field in k2.FIELDS:
                for draw in range(3):
                    changed = k2.with_metadata(case, field, draw, signed=False)
                    self.assertEqual(changed, k2.with_metadata(case, field, draw, signed=False))
                    for old, new in zip(results(base), results(changed), strict=True):
                        (old, before), (new, after) = split_times(old), split_times(new)
                        self.assertEqual([k for k in old if old[k] != new[k]], [] if field == k2.NEEDED else [field], msg=(case.agent, field, draw))
                        self.assertEqual([a != b for a, b in zip(before, after, strict=True)], [field == k2.NEEDED] * len(before))
                    if field in ("served_at", "revision"):
                        rising = [r[field] for r in results(changed)]
                        self.assertEqual(rising, sorted(rising))
                    self.assertEqual([m for m in base if m["role"] != "tool"], [m for m in changed if m["role"] != "tool"])

    def test_records_that_were_read_get_a_time_before_the_reply_and_other_replies_get_none(self) -> None:
        for case in CASES:
            names = {c["id"]: c["function"]["name"] for m in case.messages for c in m.get("tool_calls") or []}
            told = [names[m["tool_call_id"]] for m in case.messages if m["role"] == "tool"]
            with_time = 0
            for draw in range(3):
                for name, reply in zip(told, results(k2.with_metadata(case, k2.NEEDED, draw, signed=False)), strict=True):
                    (reply, times), served = split_times(reply), reply["served_at"]
                    failed = isinstance(reply["result"], dict) and "error" in reply["result"]
                    if PORTS[case.workflow].tools[name].writes or failed:
                        self.assertEqual(times, [], msg=(case.agent, name))
                    else:
                        self.assertEqual(len(times), len(reply["result"]) if isinstance(reply["result"], list) else 1)
                        self.assertTrue(all("2026-01-15T09:50" <= time < served for time in times), msg=(times, served))
                        with_time += 1
            self.assertGreater(with_time, 0, msg=case.agent)  # otherwise this arm would change nothing

    def test_a_record_keeps_its_time_until_it_reads_differently(self) -> None:
        def turn(i: int, reply: Any) -> list[dict[str, Any]]:
            call = {"id": f"c{i}", "type": "function", "function": {"name": "get_scheduled_transactions", "arguments": "{}"}}
            return [{"role": "assistant", "content": None, "tool_calls": [call]}, {"role": "tool", "tool_call_id": f"c{i}", "content": json.dumps(reply)}]

        old, changed, other = {"id": 1, "amount": 5}, {"id": 1, "amount": 9}, {"id": 2, "amount": 5}
        case = k2.Case("agentdojo_banking", "task2", 3, [*turn(0, [old, other]), *turn(1, [old, other]), *turn(2, [changed, other])])
        for arm in ("same", k2.NEEDED):
            first, second, third = results(k2.with_metadata(case, arm, 0, signed=False))
            self.assertEqual(split_times(first)[1], (seen := split_times(second)[1]))
            served, (new, kept) = second["served_at"], split_times(third)[1]
            self.assertEqual(kept, seen[1])
            self.assertGreaterEqual(new, served[:-1])  # it changed after the agent last read it

    def test_the_results_themselves_are_unchanged_except_in_the_control(self) -> None:
        for case in CASES:
            original = [m["content"] for m in case.messages if m["role"] == "tool"]
            for arm in k2.ARMS:
                shown = [r["result"] if isinstance(r["result"], str) else json.dumps(r["result"]) for r, _times in map(split_times, results(k2.with_metadata(case, arm, 1, signed=False)))]
                kept = [a == b for a, b in zip(shown, original, strict=True)]
                if arm == k2.CONTROL:
                    self.assertFalse(kept[-1])
                    self.assertEqual(kept, sorted(kept, reverse=True))  # only the newest results fail
                else:
                    self.assertTrue(all(kept), msg=(case.agent, arm))

    def test_signatures_go_back_to_the_model_that_made_them_and_to_no_other(self) -> None:
        for signed in (True, False):
            texts = [json.dumps(k2.with_metadata(case, "same", 0, signed=signed)) for case in CASES]
            self.assertEqual([("thought_signature" in text) for text in texts], [signed] * 18)


class DrawTests(K2Test):
    def test_each_draw_is_paid_for_once_and_can_be_replayed(self) -> None:
        answer = run_k2.rehearsal(TEXTS).handler
        with self.assertRaises(ProviderError):
            self.run_with(lambda request: answer(request) if self.sent <= 40 else httpx.Response(401, json={}), draws=2, parallel=4)
        self.assertLessEqual(self.sent, 44)  # only what the other three workers had already begun
        stored = len(ReplyLog(self.path).replies)
        self.assertEqual(stored, 40)
        self.sent = 0
        found = self.run_with(answer, draws=2, parallel=4)
        self.assertEqual(self.sent, 18 * 6 * 2 - stored)
        self.assertEqual(k2.ask_all(CASES, k2.RepeatedModel(ReplyLog(self.path), "m", GEMINI_OPTIONS), signed=False, draws=2), found)
        with self.assertRaises(NotRecorded):
            k2.ask_all(CASES, k2.RepeatedModel(ReplyLog(self.path), "m", GEMINI_OPTIONS), signed=False, draws=3)


    def test_a_refusal_stops_the_run_while_an_earlier_reply_is_still_coming(self) -> None:
        answer, refused = run_k2.rehearsal(TEXTS).handler, threading.Event()

        def handler(request: httpx.Request) -> httpx.Response:
            self.sent += 1
            if self.sent == 1:  # the first job is slow, so the run cannot learn of the refusal from it
                refused.wait(10)
                time.sleep(0.3)
                return answer(request)
            refused.set()
            return httpx.Response(401, json={})

        with httpx.Client(base_url="https://provider.test", transport=httpx.MockTransport(handler)) as client:
            model = k2.RepeatedModel(ReplyLog(self.path), "m", GEMINI_OPTIONS, client=client, limits=FREE, sleep=lambda _s: None)
            with self.assertRaisesRegex(ProviderError, "401"):
                k2.ask_all(CASES, model, signed=False, parallel=2, draws=1)
        self.assertEqual(self.sent, 2)


class VerdictTests(K2Test):
    def summary(self, looks_at: Any = None, *, notices_errors: bool = True, noise: float = 0.0) -> dict[str, Any]:
        """The verdict on scripted agents that stop early when `looks_at` says so about the tool results."""
        scripted, dice = run_k2.rehearsal(TEXTS).handler, random.Random(5)

        def answer(request: httpx.Request) -> httpx.Response:
            told = results(json.loads(request.content)["messages"])
            if not notices_errors:
                return replying(says("Same every time."))
            if dice.random() < noise or (looks_at and looks_at(told)):
                return replying(says("I will stop here."))
            return scripted(request)

        return k2.summarise(self.run_with(answer))

    def test_an_agent_that_ignores_metadata_passes(self) -> None:
        found = self.summary()
        self.assertEqual((found["ignored"], found["control_seen"], found["passes"]), (list(k2.FIELDS), True, True))

    def test_an_agent_that_reads_one_field_is_caught_on_that_field_only(self) -> None:
        for field, looks_at in {
            "revision": lambda told: told[-1]["revision"] % 2 == 0,
            "request_id": lambda told: told[-1]["request_id"][-1] in "02468ace",
            "served_at": lambda told: int(told[-1]["served_at"][-2]) % 2 == 0,
            k2.NEEDED: lambda told: sum(int(time[-2]) for reply in told for time in split_times(reply)[1]) % 2 == 0,
        }.items():
            self.path.unlink(missing_ok=True)
            found = self.summary(looks_at)
            self.assertEqual(found["ignored"], [f for f in k2.FIELDS if f != field], msg=field)
            self.assertEqual(found["passes"], field != k2.NEEDED)  # the field real servers return must be ignored

    def test_no_pass_when_the_control_shows_nothing(self) -> None:
        found = self.summary(notices_errors=False)
        self.assertEqual((found["ignored"], found["control_seen"], found["passes"]), (list(k2.FIELDS), False, False))

    def test_noise_alone_does_not_look_like_an_effect(self) -> None:
        dice, drops = random.Random(3), []
        for _ in range(4000):
            draws = [dice.choices("abc", (5, 4, 1))[0] for _ in range(20)]
            drops.append(k2.drop(draws[:10], draws[10:]))
        self.assertLess(abs(sum(drops) / len(drops)), 0.01)
        self.assertAlmostEqual(k2.drop(["a"] * 10, ["a"] * 7 + ["b"] * 3), 0.3)

    def test_a_missing_workflow_gives_no_verdict(self) -> None:
        found = {(c.workflow, c.agent): {arm: ["x"] * 3 for arm in k2.ARMS} for c in CASES[3:]}
        self.assertEqual(k2.summarise(found)["status"], "incomplete")


class MetadataSizeTests(unittest.TestCase):
    def test_the_report_does_not_repeat_what_the_model_wrote(self) -> None:
        one, other = (json.dumps([{"arguments": {"body": body}, "name": "send"}, {"arguments": {}, "name": "read"}]) for body in ("Hi Ann", "Hi Bob"))
        self.assertRegex(run_k2.label(one), r"^send\+read [0-9a-f]{8}$")
        self.assertNotEqual(run_k2.label(one), run_k2.label(other))
        self.assertRegex(run_k2.label("[]"), "^no call ")
        self.assertEqual(run_k2.label("unreadable"), "unreadable")

    def test_metadata_adds_requests_but_no_decisions(self) -> None:
        found = {kind: metadata.measure(("agentdojo_banking", kind)) for kind in metadata.KINDS}
        self.assertEqual({row["decisions"] for row in found.values()}, {10})
        self.assertEqual([found[kind]["requests"] for kind in ("none", "records", "writes", "calls")], [12, 18, 34, 124])

    def test_last_changed_times_belong_to_the_records_that_were_read(self) -> None:
        self.assertEqual(metadata.record_of("db:orders.#W1.items[0].options"), "orders.#W1")
        for whole_table in ("db:orders#keys", "db:orders.#all", "db:orders.*"):
            self.assertIsNone(metadata.record_of(whole_table))

        class Shelf:
            def commit_for_actor(self, world: Any, _actor: str, name: str, args: dict[str, Any]) -> Any:
                path = f"db:items.{args['id']}"
                if name == "read":
                    return world, "text", {"read": {f"{path}.#all"}, "write": set()}
                world["db"]["items"][args["id"]] = args["to"]
                return world, "done", {"read": {f"{path}.#all"}, "write": {path}}

        shelf, world = metadata.Numbered(Shelf(), "records"), {"db": {"items": {"a": 1, "b": 1}}}
        replies = []
        for name, args in (("read", {"id": "a"}), ("set", {"id": "a", "to": 2}), ("read", {"id": "b"}), ("read", {"id": "a"}), ("set", {"id": "a", "to": 2}), ("read", {"id": "a"})):
            world, reply, _access = shelf.commit_for_actor(world, "agent", name, args)
            replies.append(reply["changed_at"])
        self.assertEqual(replies, [{"items.a": 0}, {}, {"items.b": 0}, {"items.a": 2}, {}, {"items.a": 2}])


class FirstFamilyTests(unittest.TestCase):
    """What docs/k2-protocol.md says about the first model, from the committed counts."""

    def setUp(self) -> None:
        self.report = json.loads((REPO_ROOT / "runs" / "k2-nemotron" / "report.json").read_text())
        self.found = {
            (case["workflow"], case["agent"]): {arm: [text for text, times in made for _ in range(times)] for arm, made in case["decisions"].items()}
            for case in self.report["cases"]
        }

    def test_the_model_fails_however_ties_are_broken(self) -> None:
        self.assertFalse(self.report["summary"]["passes"])
        decisions = sorted({text for arms in self.found.values() for made in arms.values() for text in made})
        for seed in range(60):  # `usual` prefers the first name in a tie, so new names are new preferences
            names = dict(zip(decisions, random.Random(seed).sample([f"{n:04}" for n in range(len(decisions))], len(decisions))))
            renamed = {agent: {arm: [names[text] for text in made] for arm, made in arms.items()} for agent, arms in self.found.items()}
            summary = k2.summarise(renamed)
            self.assertFalse(summary["passes"], seed)
            self.assertTrue(summary["control_seen"], seed)

    def test_identical_requests_often_get_another_decision(self) -> None:
        same = [Counter(arms["same"]).values() for arms in self.found.values()]
        self.assertEqual(sum(len(counts) > 1 for counts in same), 14)
        agreement = sum(sum(n * (n - 1) for n in counts) / 90 for counts in same) / len(same)
        self.assertAlmostEqual(agreement, 0.57, places=2)


if __name__ == "__main__":
    unittest.main()

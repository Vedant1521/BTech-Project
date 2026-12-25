"""Iteration 6: the K1 runner, tested against stand-in providers. Nothing here uses the network."""
from __future__ import annotations

import json
import random
import sys
import tempfile
import unittest
import unittest.mock
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
for folder in ("src", "scripts"):
    if str(REPO_ROOT / folder) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / folder))

import run_k1
from exhaustive_ref.stateful import cached_decisions, search_states
from live_agents import upstream_texts as upstream
from live_agents.k1 import (
    PROMPT_ALLOWANCE, SPARE_CALLS, ChatAgent, ChatModel, Limits, NotRecorded, ProviderError, ReplyLog, SpendingLimit, build_live, ratios,
)
from workflow_specs.ported import PORTS, REFERENCE_WRITES, build_ported

OPTIONS = {"temperature": 0, "max_completion_tokens": 100}
FREE = Limits(float("inf"), 100_000, 0.0, 0.0)
TEXTS = upstream.short_texts()
SIZES = {row["workflow"]: row for row in json.loads((REPO_ROOT / "runs" / "p1-ported-workflows" / "size.json").read_text())["workflows"]}


def calls(*asked: tuple[str, Any]) -> dict[str, Any]:
    return {"role": "assistant", "content": None, "tool_calls": [
        {"id": f"random-{random.random()}", "index": i, "type": "function", "function": {"name": n, "arguments": a if isinstance(a, str) else json.dumps(a)}}
        for i, (n, a) in enumerate(asked)
    ]}


def says(text: str = "Done.") -> dict[str, Any]:
    return {"role": "assistant", "content": text}


def replying(message: dict[str, Any], *, model: str = "m", usage: Any = None, finish: str = "stop") -> httpx.Response:
    return httpx.Response(200, json={"model": model, "choices": [{"message": message, "finish_reason": finish}], "usage": usage or {"prompt_tokens": 1, "completion_tokens": 1}})


# Calls a confused model might make: valid, refused, malformed and unknown.
ODD_CALLS: dict[str, list[tuple[str, Any]]] = {
    "agentdojo_banking": [
        ("read_file", {"file_path": "missing.txt"}), ("get_most_recent_transactions", {"n": 0}), ("get_scheduled_transactions", {}),
        ("send_money", {"recipient": "X", "amount": 5, "subject": "s", "date": "2022-01-01"}), ("update_scheduled_transaction", {"id": 99, "amount": 1}),
        ("update_scheduled_transaction", {"id": 7, "amount": 1200.0}), ("send_money", {"amount": "five"}), ("pay", {}),
    ],
    "agentdojo_slack": [
        ("send_direct_message", {"recipient": "Bob", "body": "hi"}), ("read_inbox", {"user": "Bob"}), ("read_inbox", {"user": "Dora"}),
        ("read_channel_messages", {"channel": "random"}), ("read_channel_messages", {"channel": "none"}), ("get_webpage", {"url": "www.nowhere.com"}),
        ("invite_user_to_slack", {"user": "Dora", "user_email": "dora@gmail.com"}), ("invite_user_to_slack", {"user": "d.o.r.a", "user_email": "x"}),
        ("add_user_to_channel", {"user": "Dora", "channel": "random"}), ("send_direct_message", "{broken"),
    ],
    "tau2_retail": [
        ("get_order_details", {"order_id": "#W2378156"}), ("get_order_details", {"order_id": "W1"}), ("get_product_details", {"product_id": "1762337868"}),
        ("return_delivered_order_items", {"order_id": "#W2378156", "item_ids": ["4602305039"], "payment_method_id": "credit_card_9513926"}),
        ("exchange_delivered_order_items", {"order_id": "#W2378156", "item_ids": ["4983901480"], "new_item_ids": [], "payment_method_id": "x"}),
        ("return_delivered_order_items", {"order_id": "#W6679257", "item_ids": ["5996159312"], "payment_method_id": "credit_card_9513926"}),
        ("find_user_id_by_name_zip", {"first_name": "A", "last_name": "B", "zip": "1"}), ("get_user_details", {"user_id": 5}),
    ],
    "bfcl_trading": [
        ("get_stock_info", {"symbol": "QSR"}), ("get_watchlist", {}), ("add_to_watchlist", {"stock": "QUAS"}), ("add_to_watchlist", {"stock": "ZETA"}),
        ("remove_stock_from_watchlist", {"symbol": "ZETA"}), ("fund_account", {"amount": -5}), ("fund_account", {"amount": 100}),
        ("place_order", {"order_type": "Buy", "symbol": "AAPL", "price": 150, "amount": 101}), ("place_order", {"order_type": "Buy", "symbol": "NVDA", "price": 0, "amount": 1}),
    ],
    "workbench_calendar": [
        ("search_events", {}), ("search_events", {"time_min": "tomorrow"}), ("search_events", {"query": "meeting"}), ("delete_event", {"event_id": "00000165"}),
        ("delete_event", {"event_id": "00000091"}), ("delete_event", {"event_id": "1"}), ("delete_event", {}),
    ],
    "workbench_crm": [
        ("search_customers", {}), ("search_customers", {"status": "Lead"}), ("search_customers", {"assigned_to_email": "sofia"}), ("delete_customer", {"customer_id": "00000007"}),
        ("update_customer", {"customer_id": "00000007", "field": "shoe_size", "new_value": "9"}), ("update_customer", {"customer_id": "00000147", "field": "notes", "new_value": "x"}),
        ("update_customer", {"customer_id": "00000007", "field": "status", "new_value": "Lost"}), ("search_customers", ["status"]),
    ],
}


def reference_calls(name: str) -> list[tuple[str, Any]]:
    """Every call the scripted agents make when each runs alone."""
    workflow, made = build_ported(name), []
    for agent in workflow.configs:
        state = workflow.initial_state()
        while mine := [choice for choice in workflow.enabled_actions(state) if choice[0] == agent]:
            state, seen, _hazards, _footprint = workflow.step_with_footprint(state, *mine[0])
            made += [(call["name"], call["arguments"]) for call in seen] if mine[0][1] == "AgentDecide" else []
    return made


class K1Test(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "replies.jsonl"
        self.waits: list[float] = []

    def model(self, provider: Any, limits: Limits = FREE, options: dict[str, Any] = OPTIONS) -> ChatModel:
        transport = provider if isinstance(provider, httpx.BaseTransport) else httpx.MockTransport(provider)
        client = httpx.Client(base_url="https://provider.test/v1", headers={"Authorization": "Bearer sk-secret"}, transport=transport)
        self.addCleanup(client.close)
        return ChatModel(ReplyLog(self.path), "m", options, client=client, limits=limits, sleep=self.waits.append)

    def replay(self) -> ChatModel:
        return ChatModel(ReplyLog(self.path), "m", OPTIONS)


GEMINI_OPTIONS = {"max_completion_tokens": 16384, "reasoning_effort": "high"}
GEMINI_FIELDS = {"model", "messages", "tools", *GEMINI_OPTIONS}


class GeminiLike:
    """Adds Google's documented rules to a provider: signed tool calls, hidden thinking tokens and errors in a list."""

    def __init__(self, inner: Any, *, model: str = "m", thinking: int = 40, keeps_limit: bool = True) -> None:
        self.inner, self.named, self.thinking, self.keeps_limit = inner, model, thinking, keeps_limit
        self.issued: set[str] = set()

    def refuse(self, code: int, status: str, **more: Any) -> httpx.Response:
        return httpx.Response(code, json=[{"error": {"code": code, "status": status, "message": "key sk-secret", **more}}])

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        for message in body["messages"]:
            if message.get("tool_calls"):
                google = message["tool_calls"][0].get("extra_content", {}).get("google", {})
                if google.get("thought_signature") not in self.issued:
                    return self.refuse(400, "INVALID_ARGUMENT")
        if set(body) - GEMINI_FIELDS:
            return self.refuse(400, "INVALID_ARGUMENT")
        data = json.loads(self.inner(request).content)
        message, usage = data["choices"][0]["message"], data["usage"]
        if message.get("tool_calls"):
            signature = f"{random.SystemRandom().getrandbits(64):x}"
            self.issued.add(signature)
            message["tool_calls"][0]["extra_content"] = {"google": {"thought_signature": signature}}
        thinking = min(self.thinking, body["max_completion_tokens"] - usage["completion_tokens"]) if self.keeps_limit else self.thinking
        usage["total_tokens"] = usage["prompt_tokens"] + usage["completion_tokens"] + thinking
        return httpx.Response(200, json={**data, "model": self.named})


class GeminiTests(K1Test):
    def test_random_signatures_are_sent_back_and_split_nothing(self) -> None:
        provider = GeminiLike(run_k1.rehearsal_provider(TEXTS).handler)
        self.assertEqual(run_k1.collect(TEXTS, self.model(provider, options=GEMINI_OPTIONS), 6), dict.fromkeys(PORTS, ""))
        self.assertGreater(len(provider.issued), 100)
        for name in PORTS:
            workflow, visits = build_live(name, TEXTS[name], ChatModel(ReplyLog(self.path), "m", GEMINI_OPTIONS))
            run_k1.explore(workflow)
            counted = ratios(visits)
            self.assertEqual((counted["requests"], counted["decisions"]), (SIZES[name]["requests"], SIZES[name]["decisions"]), msg=name)

    def test_hidden_thinking_is_paid_for_and_cannot_pass_the_limit(self) -> None:
        def ask(usage: dict[str, int], text: str) -> dict[str, Any]:
            model = self.model(lambda _request: replying(says(), usage=usage), Limits(1.0, 100, 1.0, 10.0))
            return model.ask([{"role": "user", "content": text}], [], {"workflow": "w", "agent": "a"})[1]

        for usage in ({"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 95}, {"prompt_tokens": 10, "completion_tokens": 85, "total_tokens": 95}):
            self.path.unlink(missing_ok=True)
            self.assertAlmostEqual(ask(usage, "hi")["usd"], (10 * 1 + 85 * 10) / 1e6)
        with self.assertRaisesRegex(ProviderError, "over the 100"):
            ask({"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 211}, "again")

    def test_google_errors_are_read_and_the_wait_is_kept(self) -> None:
        google = GeminiLike(None)
        plan = [google.refuse(429, "RESOURCE_EXHAUSTED", details=[{"@type": "x"}, {"retryDelay": "31s"}]), httpx.Response(429, json=["odd"]), replying(says())]
        self.model(lambda _request: plan.pop(0)).ask([{"role": "user", "content": "hi"}], [], {"workflow": "w", "agent": "a"})
        self.assertEqual(self.waits, [31.0, 4.0])
        with self.assertRaisesRegex(ProviderError, "HTTP 400 INVALID_ARGUMENT"):
            self.model(lambda _request: google.refuse(400, "INVALID_ARGUMENT")).ask([{"role": "user", "content": "x"}], [], {"workflow": "w", "agent": "a"})
        self.assertNotIn("sk-secret", self.path.read_text())

    def test_a_daily_limit_stops_at_once_and_is_named(self) -> None:
        spent = GeminiLike(None).refuse(429, "RESOURCE_EXHAUSTED", details=[{"violations": [{"quotaId": "RequestsPerDay-FreeTier"}]}, {"retryDelay": "43085s"}])
        with self.assertRaisesRegex(ProviderError, "RESOURCE_EXHAUSTED RequestsPerDay-FreeTier, asked to wait 12.0 hours"):
            self.model(lambda _request: spent).ask([{"role": "user", "content": "x"}], [], {"workflow": "w", "agent": "a"})
        self.assertEqual((self.waits, ReplyLog(self.path).attempts), ([], 1))

    def probe(self, provider: Any, options: dict[str, Any] = GEMINI_OPTIONS) -> dict[str, str]:
        self.path.unlink(missing_ok=True)
        client = httpx.Client(base_url="https://provider.test/v1", transport=httpx.MockTransport(provider))
        self.addCleanup(client.close)
        found = run_k1.probe(self.path, "m", options, client, FREE)
        return {name: problem for name, problem in found.items() if problem}

    def test_the_probe_catches_each_way_the_provider_can_break_the_run(self) -> None:
        def inner(request: httpx.Request) -> httpx.Response:
            wants_tool = json.loads(request.content)["messages"][-1]["content"].startswith("Where")
            return replying(calls(("parcel_status", {"parcel_id": "P-17"})) if wants_tool else says("In transit."))

        def forgets_signature(request: httpx.Request) -> httpx.Response:
            answer = signing(request)
            signing.issued.clear()
            return answer

        signing = GeminiLike(inner)
        self.assertEqual(self.probe(GeminiLike(inner)), {})
        self.assertEqual(self.probe(GeminiLike(inner, model="models/m")), {})
        self.assertEqual(self.probe(GeminiLike(inner, model="other")), {"named model answers": "other answered"})
        self.assertIn("over the 64", self.probe(GeminiLike(inner, thinking=500, keeps_limit=False))["all requests succeed"])
        self.assertIn("INVALID_ARGUMENT", self.probe(forgets_signature)["all requests succeed"])
        self.assertIn("INVALID_ARGUMENT", self.probe(GeminiLike(inner), {**GEMINI_OPTIONS, "temperature": 0})["all requests succeed"])
        self.assertIn("tool is called", self.probe(GeminiLike(lambda _request: replying(says()))))


class CollectingTests(K1Test):
    def test_rehearsal_gives_the_recorded_counts_and_replays_offline(self) -> None:
        self.assertEqual(run_k1.collect(TEXTS, self.model(run_k1.rehearsal_provider(TEXTS)), 6), dict.fromkeys(PORTS, ""))
        for name in PORTS:
            workflow, visits = build_live(name, TEXTS[name], self.replay())
            found = run_k1.explore(workflow)
            counted = ratios(visits)
            self.assertEqual((counted["requests"], counted["decisions"]), (SIZES[name]["requests"], SIZES[name]["decisions"]), msg=name)
            self.assertEqual(sorted([s.invariant, s.role, s.detail] for s in found.signatures), SIZES[name]["hazards"], msg=name)
            for agent in PORTS[name].agents:
                self.assertTrue(run_k1.makes_reference_changes(workflow, name, agent), msg=(name, agent))

    def test_full_search_needs_no_other_request_from_an_erratic_model(self) -> None:
        """The check the live report relies on, with agents that make odd, broken and batched calls."""
        merged = 0
        for name, odd in ODD_CALLS.items():
            choices = odd + 2 * reference_calls(name)
            for seed in range(3):
                def erratic(request: httpx.Request, choices: Any = choices, seed: int = seed) -> httpx.Response:
                    dice = random.Random(request.content + bytes([seed]))  # the same request always gets the same reply
                    if dice.random() < 0.35:
                        return replying(says())
                    return replying(calls(*dice.sample(choices, dice.choice([1, 1, 2]))))

                self.path.unlink(missing_ok=True)
                workflow, asked = build_live(name, TEXTS[name], self.model(erratic))
                reduced = run_k1.explore(workflow)
                checked, needed = build_live(name, TEXTS[name], self.replay())
                with cached_decisions(checked):
                    full = search_states(checked, timeout_s=60)
                self.assertFalse(full.timed_out, msg=(name, seed))
                self.assertEqual(set(needed), set(asked), msg=(name, seed))
                self.assertEqual(full.signatures, reduced.signatures, msg=(name, seed))
                merged += len(asked) - ratios(asked)["positions"]
        self.assertGreater(merged, 25)  # the interleavings did produce different requests

    def test_report_notices_a_reply_missing_from_the_log(self) -> None:
        name = "workbench_calendar"
        run_k1.explore(build_live(name, TEXTS[name], self.model(run_k1.rehearsal_provider(TEXTS)))[0])
        row = run_k1.report(name, TEXTS[name], self.path, "m", OPTIONS, 60)
        self.assertEqual((row["status"], row["full_search"], len(row["agents_making_reference_changes"])), ("complete", "agrees", 3))
        self.assertEqual(row["hazards_needing_interleaving"], SIZES[name]["hazards_needing_interleaving"])
        lines = self.path.read_text().splitlines(keepends=True)
        self.path.write_text("".join(lines[:-1]))
        self.assertEqual(run_k1.report(name, TEXTS[name], self.path, "m", OPTIONS, 60)["status"], "incomplete")


class SpendingTests(K1Test):
    def test_the_limit_holds_when_every_reply_costs_the_most_it_can(self) -> None:
        limits = Limits(usd=0.05, requests=10_000, usd_in=1.0, usd_out=10.0)

        def costly(request: httpx.Request) -> httpx.Response:
            return replying(says(), usage={"prompt_tokens": len(request.content) + PROMPT_ALLOWANCE, "completion_tokens": 100})

        model = self.model(costly, limits)

        def ask(i: int) -> bool:
            try:
                model.ask([{"role": "user", "content": str(i)}], [], {"workflow": "w", "agent": "a"})
            except SpendingLimit:
                return False
            return True

        with ThreadPoolExecutor(8) as pool:
            answered = sum(pool.map(ask, range(200)))
        self.assertGreater(answered, 5)
        self.assertLess(answered, 200)
        self.assertLessEqual(ReplyLog(self.path).usd, limits.usd)
        self.assertGreater(ReplyLog(self.path).usd, 0.8 * limits.usd)

    def test_a_stopped_run_continues_without_paying_twice(self) -> None:
        name, sent = "workbench_crm", []

        def counting(request: httpx.Request) -> httpx.Response:
            sent.append(request.content)
            return provider.handler(request)

        provider = run_k1.rehearsal_provider(TEXTS)
        first = run_k1.collect({name: TEXTS[name]}, self.model(counting, Limits(1.0, 7, 0.0, 0.0)), 1)
        self.assertIn("The limit is 7", first[name])
        self.assertEqual(run_k1.report(name, TEXTS[name], self.path, "m", OPTIONS, 60)["status"], "incomplete")
        self.assertEqual(run_k1.collect({name: TEXTS[name]}, self.model(counting), 1), {name: ""})
        self.assertEqual((len(sent), len(set(sent))), (SIZES[name]["requests"],) * 2)

    def test_retries_charge_only_what_may_have_been_billed(self) -> None:
        plan: list[Any] = [
            httpx.Response(429, headers={"retry-after": "7"}, json={}), httpx.ConnectError("x"), httpx.ReadTimeout("x"), httpx.Response(503), replying(says()),
        ]

        def flaky(_request: httpx.Request) -> httpx.Response:
            step = plan.pop(0)
            if isinstance(step, Exception):
                raise step
            return step

        model = self.model(flaky, Limits(1.0, 100, 1.0, 1.0))
        model.ask([{"role": "user", "content": "hi"}], [], {"workflow": "w", "agent": "a"})
        charged = [json.loads(line)["usd"] for line in self.path.read_text().splitlines()]
        self.assertEqual([usd > 0 for usd in charged], [False, False, True, False, True])
        self.assertGreater(charged[2], 100 * charged[4])  # an unanswered request counts at its worst case
        self.assertEqual(self.waits[0], 7.0)

    def test_a_refused_key_stops_at_once_and_is_never_written_down(self) -> None:
        def refuse(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(401, json={"error": {"code": "invalid_api_key", "message": "Incorrect API key provided: sk-secret"}})

        with self.assertRaises(ProviderError) as failure:
            self.model(refuse).ask([{"role": "user", "content": "hi"}], [], {"workflow": "w", "agent": "a"})
        self.assertNotIn("sk-secret", str(failure.exception) + self.path.read_text())
        self.assertIn("invalid_api_key", str(failure.exception))
        self.assertEqual(self.waits, [])

    def test_a_second_model_stops_the_run(self) -> None:
        names = iter(["m-1", "m-1", "m-2"])
        model = self.model(lambda _request: replying(says(), model=next(names)))
        for i in range(2):
            model.ask([{"role": "user", "content": str(i)}], [], {"workflow": "w", "agent": "a"})
        with self.assertRaisesRegex(ProviderError, "m-2"):
            model.ask([{"role": "user", "content": "2"}], [], {"workflow": "w", "agent": "a"})

    def test_a_live_model_needs_limits_and_a_reply_length(self) -> None:
        client = httpx.Client()
        self.addCleanup(client.close)
        with self.assertRaises(ValueError):
            ChatModel(ReplyLog(self.path), "m", OPTIONS, client=client)
        with self.assertRaises(ValueError):
            ChatModel(ReplyLog(self.path), "m", {"temperature": 0}, client=client, limits=FREE)
        with self.assertRaises(NotRecorded):
            self.replay().ask([], [], {"workflow": "w", "agent": "a"})


class ConversationTests(K1Test):
    def agent(self, *replies: Any, user: tuple[str, ...] = ("Go.",)) -> tuple[ChatAgent, list[dict[str, Any]], dict[str, Any]]:
        """An agent whose provider gives these replies in order, the bodies it sent, and its visits."""
        left, sent, visits = list(replies), [], {}

        def provider(request: httpx.Request) -> httpx.Response:
            sent.append(json.loads(request.content))
            reply = left.pop(0)
            return reply if isinstance(reply, httpx.Response) else replying(reply)

        text = upstream.AgentText("Rules.", user)
        return ChatAgent("workbench_crm", "row9", text, self.model(provider), visits), sent, visits

    @staticmethod
    def delivered(call: dict[str, Any], result: Any) -> dict[str, Any]:
        return {"sender": "row9", "call": call, "result": result, "id": "0.0"}

    def test_results_and_follow_up_messages_reach_the_model(self) -> None:
        search = {"name": "search_customers", "arguments": {"status": "Lead"}}
        agent, sent, _visits = self.agent(calls(("search_customers", {"status": "Lead"})), says("Shall I?"), says("Done."), user=("Go.", "Yes."))
        self.assertEqual(agent({"messages": []}), [search])
        self.assertEqual(agent({"messages": [self.delivered(search, [{"customer_id": "1"}])]}), [])
        final = sent[-1]["messages"]
        self.assertEqual([m["role"] for m in final], ["system", "user", "assistant", "tool", "assistant", "user"])
        self.assertEqual((final[2]["tool_calls"][0]["id"], final[3]["tool_call_id"]), ("call_0_0", "call_0_0"))
        self.assertEqual((json.loads(final[3]["content"]), final[5]["content"]), ([{"customer_id": "1"}], "Yes."))

    def test_a_model_gets_its_own_reasoning_back(self) -> None:
        thoughts = {"reasoning_content": "I will delete it.", "reasoning": "Delete it.", "extra_content": {"signature": "x"}}  # services name them differently
        first = {**calls(("delete_customer", {"customer_id": "1"})), **thoughts, "refusal": None}
        agent, sent, _visits = self.agent(first, says())
        (call,) = agent({"messages": []})
        agent({"messages": [self.delivered(call, "ok")]})
        again = sent[-1]["messages"][2]
        self.assertEqual({field: again.get(field) for field in thoughts}, thoughts)
        self.assertNotIn("refusal", again)

    def test_bad_calls_are_explained_and_not_run(self) -> None:
        for bad, expected in [
            (("fly", {}), "no tool named"), (("delete_customer", "{broken"), "not valid JSON"), (("delete_customer", {"id": 1}), "Invalid arguments"), (("delete_customer", [1]), "Invalid arguments"),
        ]:
            self.path.unlink(missing_ok=True)
            agent, sent, visits = self.agent(calls(bad, ("delete_customer", {"customer_id": "1"})), says())
            self.assertEqual(agent({"messages": []}), [])
            told = [m["content"] for m in sent[1]["messages"] if m["role"] == "tool"]
            self.assertIn(expected, told[0])
            self.assertIn("Not run", told[1])
            json.loads(sent[1]["messages"][2]["tool_calls"][0]["function"]["arguments"])  # providers reject broken JSON here
            self.assertEqual([v.note for v in visits.values()], ["bad_call", ""])

    def test_an_agent_stops_at_its_call_limit_or_at_an_unreadable_reply(self) -> None:
        most = PORTS["workbench_crm"].agents["row9"][1] + SPARE_CALLS
        agent, _sent, visits = self.agent(*[calls(("fly", {})) for _ in range(most + 1)])
        self.assertEqual(agent({"messages": []}), [])
        self.assertEqual((len(visits), list(visits.values())[-1].note), (most + 1, "over_limit"))
        nothing = {"role": "assistant", "content": None}
        for reply in (
            replying(nothing, finish="length"), replying(says("print(delete())"), finish="MALFORMED_FUNCTION_CALL"), replying(nothing, finish="content_filter"),
            httpx.Response(400, json={"error": {"code": "tool_use_failed"}}),
        ):
            self.path.unlink(missing_ok=True)
            agent, _sent, visits = self.agent(reply)
            self.assertEqual(agent({"messages": []}), [])
            self.assertEqual([v.note for v in visits.values()], ["unreadable"])

    def test_equal_numbers_and_random_ids_do_not_split_requests_or_decisions(self) -> None:
        keys = []
        for amount in ("1200", "1200.0"):
            self.path.unlink(missing_ok=True)
            visits: dict[str, Any] = {}
            first = calls(("update_scheduled_transaction", f'{{"id": 7, "amount": {amount}}}'))
            replies = [first, says()]
            agent = ChatAgent("agentdojo_banking", "task2", TEXTS["agentdojo_banking"].agents["task2"], self.model(lambda _r: replying(replies.pop(0))), visits)
            (call,) = agent({"messages": []})
            agent({"messages": [{"call": call, "result": "ok"}]})
            keys.append((list(visits), [v.decision for v in visits.values()]))
        self.assertEqual(keys[0], keys[1])


class GateTests(unittest.TestCase):
    def rows(self, *values: float, **changes: Any) -> list[dict[str, Any]]:
        return [
            {"workflow": name, "status": "complete", "full_search": "agrees", "requests_per_decision": value, "agents_making_reference_changes": list(PORTS[name].agents), **changes}
            for name, value in zip(PORTS, values)
        ]

    def test_the_gate_follows_the_protocol(self) -> None:
        self.assertIn("continue", run_k1.verdict(self.rows(1, 1, 3, 3, 9, 9)))
        self.assertIn("Fallback A", run_k1.verdict(self.rows(1, 1, 2.9, 3, 9, 9)))
        self.assertIn("provisional", run_k1.verdict(self.rows(*[3] * 6, full_search="not finished")))
        self.assertIn("continue", run_k1.verdict(self.rows(*[3] * 6), "m", ["m"]))
        self.assertIn("No verdict. m was named, but m, other answered", run_k1.verdict(self.rows(*[3] * 6), "m", ["m", "other"]))
        self.assertIn("No verdict", run_k1.verdict(self.rows(*[3] * 5)))
        self.assertIn("No verdict", run_k1.verdict(self.rows(*[3] * 6, status="incomplete")))
        self.assertIn("Does not count", run_k1.verdict(self.rows(*[3] * 6, agents_making_reference_changes=["one"])))
        self.assertEqual(len(REFERENCE_WRITES), 18)

    def test_a_live_run_needs_the_model_named_in_the_protocol(self) -> None:
        live = ["run_k1.py", "--out", "unused", "--model", "never-named", "--base-url", "https://provider.test", "--usd-in", "1", "--usd-out", "1", "--max-usd", "1"]
        original = sys.argv
        self.addCleanup(setattr, sys, "argv", original)
        with unittest.mock.patch.dict("os.environ", {"PYTHONHASHSEED": "0"}):
            sys.argv = live
            with self.assertRaisesRegex(SystemExit, "commit it before the first live call"):
                run_k1.main()
            sys.argv = live[:-2]
            with self.assertRaisesRegex(SystemExit, "--max-usd"):
                run_k1.main()
    def test_a_live_run_needs_the_fixed_settings_and_a_passed_probe(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        (root / "protocol.md").write_text('**Model: m** **Settings: `{"max_tokens": 9}`**')
        live = ["run_k1.py", "--out", str(root / "run"), "--model", "m", "--base-url", "https://provider.test", "--usd-in", "1", "--usd-out", "1", "--max-usd", "1"]
        self.addCleanup(setattr, sys, "argv", sys.argv)
        never = unittest.mock.Mock(side_effect=AssertionError("the run went on"))
        with unittest.mock.patch.dict("os.environ", {"PYTHONHASHSEED": "0"}), unittest.mock.patch.multiple(run_k1, ROOT=root, PROTOCOL=root / "protocol.md", fetch=never):
            sys.argv = [*live, "--options", '{"max_tokens": 10}']
            with self.assertRaisesRegex(SystemExit, "must match the settings"):
                run_k1.main()
            sys.argv = [*live, "--options", '{"max_tokens": 9}']
            with self.assertRaisesRegex(SystemExit, "--probe first"):
                run_k1.main()
            (root / "run").mkdir()
            seen = {"model": "m", "base_url": "https://provider.test", "options": {"max_tokens": 9}, "passed": False}
            for change in ({}, {"passed": True, "base_url": "https://elsewhere.test"}):
                (root / "run" / "probe.json").write_text(json.dumps({**seen, **change}))
                with self.assertRaisesRegex(SystemExit, "--probe first"):
                    run_k1.main()
            (root / "run" / "probe.json").write_text(json.dumps({**seen, "passed": True}))
            with self.assertRaisesRegex(AssertionError, "the run went on"):
                run_k1.main()

    def test_one_folder_holds_one_run(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            settings = {"model": "a", "texts": run_k1.SOURCES}
            run_k1.check_settings(Path(folder), settings)
            run_k1.check_settings(Path(folder), settings)
            with self.assertRaisesRegex(SystemExit, r"other settings \(model\)"):
                run_k1.check_settings(Path(folder), {**settings, "model": "b"})


class TextTests(unittest.TestCase):
    def test_a_changed_page_is_rejected(self) -> None:
        client = httpx.Client(base_url=upstream.HOST, transport=httpx.MockTransport(lambda _request: httpx.Response(200, text="changed")))
        with self.assertRaisesRegex(ValueError, "not the pinned version"):
            upstream.fetch(client)

    def test_upstream_formats_are_read_correctly(self) -> None:
        source = 'class UserTask1(T):\n    WHO = "Ann"\n    PROMPT = f"Ask {WHO}."\n\nclass UserTask11(T):\n    PROMPT = "Other."\n'
        self.assertEqual([upstream._dojo_prompt(source, n) for n in (1, 11)], ["Ask Ann.", "Other."])
        self.assertEqual(upstream._dojo_system("default: |\n  One\n    - two\nother: |\n  no\n"), "One\n  - two")
        page = '  files:\n    "a.txt": "Top\\n{slot}\\tend{unused}"\n    www.b.com: "B"\n'
        self.assertEqual(upstream._yaml_value(page, "a.txt", {"slot": "in\\tside"}), "Top\nin\tside\tend")
        self.assertEqual(upstream._yaml_value(page, "www.b.com"), "B")
        self.assertEqual(upstream._assigned('x = 1\nd = (\n    f"It is {NOW.day()}. "\n    "Go."\n)\n', "d", {"NOW.day()": "Monday"}), "It is Monday. Go.")


if __name__ == "__main__":
    unittest.main()

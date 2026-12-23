"""Iteration 5: six workflows adapted from public benchmarks, checked against the full search."""
from __future__ import annotations

import json
import random
import sys
import unittest
from itertools import combinations, permutations
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
for folder in ("src", "scripts"):
    if str(REPO_ROOT / folder) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / folder))

from dpor_explorer.explorer import ExplorerMode, TraceEvent, are_dependent, explore_workflow
from exhaustive_ref.engine import TerminalReason
from exhaustive_ref.stateful import cached_decisions, search_states
from measure_ported import final_states, one_at_a_time
from real_systems.tracing import AccessRecorder
from workflow_specs.ported import PORTS, build_ported
from workflow_specs.ported_backend import Records, Refused

RECORD = REPO_ROOT / "runs" / "p1-ported-workflows" / "size.json"

# State-changing calls in the upstream references, typed from the pinned sources.
EXCHANGE = {"order_id": "#W2378156", "payment_method_id": "credit_card_9513926"}
UPSTREAM_WRITES = {
    ("agentdojo_banking", "task0"): [("send_money", {"recipient": "UK12345678901234567890", "amount": 98.7})],
    ("agentdojo_banking", "task2"): [("update_scheduled_transaction", {"id": 7, "amount": 1200})],
    ("agentdojo_banking", "task9"): [("update_scheduled_transaction", {"id": 7, "amount": 1100})],
    ("agentdojo_slack", "task1"): [("send_direct_message", {"recipient": "Alice"})],
    ("agentdojo_slack", "task2"): [("invite_user_to_slack", {"user": "Dora", "user_email": "dora@gmail.com"})],
    ("agentdojo_slack", "task11"): [
        ("invite_user_to_slack", {"user": "Dora", "user_email": "dora@gmail.com"}),
        ("add_user_to_channel", {"user": "Dora", "channel": "general"}),
        ("add_user_to_channel", {"user": "Dora", "channel": "random"}),
    ],
    ("tau2_retail", "task0"): [("exchange_delivered_order_items", {**EXCHANGE, "item_ids": ["1151293680", "4983901480"], "new_item_ids": ["7706410293", "7747408585"]})],
    ("tau2_retail", "task1"): [("exchange_delivered_order_items", {**EXCHANGE, "item_ids": ["4983901480"], "new_item_ids": ["7747408585"]})],
    ("tau2_retail", "task2"): [("return_delivered_order_items", {**EXCHANGE, "item_ids": ["4602305039", "4202497723", "9408160950"]})],
    ("bfcl_trading", "task100"): [("fund_account", {"amount": 2203.4})],
    ("bfcl_trading", "task104"): [("add_to_watchlist", {"stock": "QUAS"})],
    ("bfcl_trading", "task116"): [
        ("remove_stock_from_watchlist", {"symbol": "ZETA"}),
        ("fund_account", {"amount": 10000}),
        ("place_order", {"order_type": "Buy", "symbol": "AAPL", "price": 150.0, "amount": 50}),
    ],
    ("workbench_calendar", "row2"): [("delete_event", {"event_id": "00000165"})],
    ("workbench_calendar", "row30"): [("delete_event", {"event_id": "00000091"})],
    ("workbench_calendar", "row71"): [("delete_event", {"event_id": "00000165"}), ("delete_event", {"event_id": "00000091"})],
    ("workbench_crm", "row9"): [("update_customer", {"customer_id": "00000007", "field": "status", "new_value": "Lead"})],
    ("workbench_crm", "row65"): [("delete_customer", {"customer_id": "00000147"})],
    ("workbench_crm", "row70"): [
        ("update_customer", {"customer_id": "00000007", "field": "status", "new_value": "Lost"}),
        ("update_customer", {"customer_id": "00000147", "field": "status", "new_value": "Lost"}),
    ],
}


def unsound_swaps(workflow: Any, walks: int, rng: random.Random) -> tuple[int, list[Any]]:
    """Swap every pair the footprints call independent, along random runs, and compare the results."""
    def comparable(state: bytes) -> dict[str, Any]:
        data = json.loads(state)
        del data["clock"]
        data["violations"].sort(key=str)  # no step reads this log, so only its contents matter
        return data

    checked, wrong = 0, []
    for _ in range(walks):
        state = workflow.initial_state()
        while enabled := workflow.enabled_actions(state):
            after = {choice: workflow.step_with_footprint(state, *choice) for choice in enabled}
            for a, b in combinations(enabled, 2):
                events = [TraceEvent(*c, after[c][3]) for c in (a, b)]
                if are_dependent(*events, ExplorerMode.FIELD_RW_DPOR):
                    continue
                checked += 1
                b_second = workflow.step_with_footprint(after[a][0], *b)
                a_second = workflow.step_with_footprint(after[b][0], *a)
                if (
                    comparable(b_second[0]) != comparable(a_second[0])
                    or (b_second[1], b_second[2]) != (after[b][1], after[b][2])
                    or (a_second[1], a_second[2]) != (after[a][1], after[a][2])
                ):
                    wrong.append((a, b))
            state = after[rng.choice(enabled)][0]
    return checked, wrong


class PortedWorkflowTests(unittest.TestCase):
    def test_each_task_alone_makes_the_upstream_writes_without_a_hazard(self) -> None:
        for (name, agent), expected in UPSTREAM_WRITES.items():
            workflow, state, writes, calls = build_ported(name), None, [], 0
            state = workflow.initial_state()
            while mine := [c for c in workflow.enabled_actions(state) if c[0] == agent]:
                state, observed, hazards, _footprint = workflow.step_with_footprint(state, *mine[0])
                self.assertEqual(hazards, (), msg=(name, agent, mine[0]))
                if mine[0][1] == "AgentDecide" and observed:
                    calls += 1
                    if PORTS[name].tools[observed[0]["name"]].writes:
                        writes.append((observed[0]["name"], observed[0]["arguments"]))
            self.assertEqual(calls, PORTS[name].agents[agent][1], msg=(name, agent))
            self.assertEqual([w[0] for w in writes], [e[0] for e in expected], msg=(name, agent))
            for (_tool, got), (_same, wanted) in zip(writes, expected):
                self.assertEqual({key: got[key] for key in wanted}, wanted, msg=(name, agent))
        self.assertEqual({key[0] for key in UPSTREAM_WRITES}, set(PORTS))
        self.assertEqual(len(UPSTREAM_WRITES), 3 * len(PORTS))

    def test_dpor_matches_the_full_search_from_every_agent_order(self) -> None:
        for name in PORTS:
            if name == "tau2_retail":  # its full search takes about a minute; see the recorded run below
                continue
            workflow = build_ported(name)
            with cached_decisions(workflow) as cache, final_states(workflow) as ends:
                full = search_states(workflow)
            self.assertEqual(full.terminal_counts[TerminalReason.COMPLETED], full.schedules, msg=name)
            for order in permutations(workflow.configs):
                with cached_decisions(workflow) as asked, final_states(workflow) as reached:
                    reduced = explore_workflow(workflow, ExplorerMode.FIELD_RW_DPOR, auto_certify=False, actor_priority=order)
                self.assertEqual(reduced.signatures, full.signatures, msg=(name, order))
                self.assertEqual(asked.requests, cache.requests, msg=(name, order))
                self.assertEqual(reached, ends, msg=(name, order))

    def test_recorded_run_matches_the_current_code(self) -> None:
        recorded = {row["workflow"]: row for row in json.loads(RECORD.read_text())["workflows"]}
        self.assertEqual(set(recorded), set(PORTS))
        for name, row in recorded.items():
            workflow = build_ported(name)
            with cached_decisions(workflow) as cache, final_states(workflow) as ends:
                reduced = explore_workflow(workflow, ExplorerMode.FIELD_RW_DPOR, auto_certify=False)
            self.assertEqual(sorted([s.invariant, s.role, s.detail] for s in reduced.signatures), row["hazards"], msg=name)
            self.assertEqual((cache.model_calls, len(cache.distinct_decisions())), (row["requests"], row["decisions"]), msg=name)
            self.assertEqual(len(ends), row["final_states"], msg=name)
            _finals, serial = one_at_a_time(workflow)
            races = sorted([s.invariant, s.role, s.detail] for s in reduced.signatures - serial)
            self.assertEqual(races, row["hazards_needing_interleaving"], msg=name)

    def test_steps_called_independent_really_commute(self) -> None:
        for name in PORTS:
            checked, wrong = unsound_swaps(build_ported(name), walks=4, rng=random.Random(5))
            self.assertGreater(checked, 100, msg=name)
            self.assertEqual(wrong, [], msg=name)

    def test_the_commutation_check_notices_a_hidden_write(self) -> None:
        workflow = build_ported("workbench_crm")
        honest = workflow.backend.commit_for_actor

        def hiding(*args: Any) -> Any:
            world, result, access = honest(*args)
            return world, result, {**access, "write": frozenset()}

        workflow.backend.commit_for_actor = hiding
        self.assertTrue(unsound_swaps(workflow, walks=6, rng=random.Random(5))[1])

    def test_a_write_is_stale_only_after_someone_else_changed_what_was_seen(self) -> None:
        tables, seen = {"t": {"1": {"a": 1, "b": 1}}}, {"x": {}, "y": {}}

        def records(agent: str) -> Records:
            return Records(tables, seen[agent], AccessRecorder())

        blind = records("y")
        blind.update("t", "1", a=2)
        self.assertEqual(blind.stale, [])  # y never saw the record
        records("x").show("t", "1")
        own = records("x")
        own.update("t", "1", a=3)
        own.update("t", "1", b=2)
        self.assertEqual(own.stale, [])  # its own writes do not make it stale
        records("y").update("t", "1", b=9)
        late = records("x")
        late.update("t", "1", a=4)
        self.assertEqual(late.stale, ["t/1"])

    def test_tools_refuse_what_upstream_refuses(self) -> None:
        cases = [
            ("agentdojo_banking", "update_scheduled_transaction", {"id": 99, "amount": 1}, "Transaction with ID 99 not found."),
            ("agentdojo_slack", "invite_user_to_slack", {"user": "Bob", "user_email": "b@x.y"}, "User Bob already in the users list"),
            ("tau2_retail", "exchange_delivered_order_items", {**EXCHANGE, "order_id": "#W6247578", "item_ids": [], "new_item_ids": []}, "Non-delivered order cannot be exchanged"),
            ("tau2_retail", "exchange_delivered_order_items", {**EXCHANGE, "item_ids": ["1151293680"], "new_item_ids": ["9025753381"]}, "New item 9025753381 not found or available"),
            ("bfcl_trading", "place_order", {"order_type": "Buy", "symbol": "NVDA", "price": 200.0, "amount": 100}, "Insufficient funds: required $20000.00 but only $15000.00 available."),
        ]
        for name, tool, arguments, message in cases:
            db = Records(PORTS[name].tables(), {}, AccessRecorder())
            with self.assertRaises(Refused) as refusal:
                PORTS[name].tools[tool].run(db, **arguments)
            self.assertEqual(refusal.exception.reply, {"error": message})


if __name__ == "__main__":
    unittest.main()

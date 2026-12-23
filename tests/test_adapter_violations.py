"""Iteration 3: violations an adapter reports must survive MCPStagedBackend."""
from __future__ import annotations

import sys
import unittest
from itertools import permutations
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from dpor_explorer.explorer import ExplorerMode, explore_workflow
from exhaustive_ref.engine import ViolationSignature
from exhaustive_ref.stateful import search_states
from real_systems.gateway import GatewayCallOutcome, TraceDerivedFootprint
from real_systems.peer_handoff import PeerHandoffBackend
from real_systems.sqlite_backend import SqliteRoutingBackend
from real_systems.staged import ActorConfig, StagedWorkflow
from real_systems.staged_backends import MCPStagedBackend

MODES = (ExplorerMode.SOURCE_DPOR, ExplorerMode.FIELD_RW_DPOR, ExplorerMode.ODPOR_OBSERVERS, ExplorerMode.ALBERT_ODPOR_CS_OB)
CONFIG = ActorConfig(system="s", provider="local", model="scripted", policy_version="1")


def once(tool: str, **arguments: object):
    return lambda request: [] if request["turn"] else [{"name": tool, "arguments": arguments}]


def staged(adapter, policies, **options) -> StagedWorkflow:
    return StagedWorkflow(
        name=adapter.name, configs=dict.fromkeys(policies, CONFIG), policies=policies,
        backend=MCPStagedBackend(adapter), initial_world={"applied_calls": []},
        monitor=options.pop("monitor", lambda *_args: ()), monitor_version="adapter/v1", max_depth=16, **options,
    )


class TwoFlags:
    """Two independent writers. The state is wrong only while x is set and y is not."""

    name = "two_flags"

    def list_tools(self):
        return [{"name": "set", "description": ""}]

    def setup_fresh_workspace(self):
        return set()

    def cleanup_workspace(self, handle):
        pass

    def execute_tool(self, handle, actor, tool_name, arguments):
        handle.add(arguments["flag"])
        return GatewayCallOutcome({"ok": True}, TraceDerivedFootprint(frozenset(), frozenset({f"mem:{arguments['flag']}"})))

    def check_invariants(self, handle):
        return (ViolationSignature(self.name, "x_needs_y", "state", "x_only"),) if handle == {"x"} else ()


class AdapterViolationTests(unittest.TestCase):
    def assert_modes_agree(self, workflow: StagedWorkflow, expected: set[tuple[str, str]]) -> None:
        truth = search_states(workflow).signatures
        self.assertEqual({(v.invariant, v.detail) for v in truth}, expected, msg=workflow.name)
        for order in permutations(sorted(workflow.configs)):
            for mode in MODES:
                found = explore_workflow(workflow, mode, actor_priority=order, auto_certify=False)
                self.assertEqual(found.signatures, truth, msg=(workflow.name, order, mode.value))

    def test_peer_handoff_reports_an_outdated_baseline(self) -> None:
        def consumer(request):
            replies = [m["result"] for m in request["messages"]]
            if not replies:
                return [{"name": "inspect_handoff", "arguments": {}}]
            if len(replies) > 1:
                return []
            newer = replies[0].get("peer_revision", "base") != "base"
            return [{"name": "synchronize_peer" if newer else "accept_baseline", "arguments": {}}]

        policies = {"producer": once("post_peer_commit"), "consumer": consumer}
        recorded = SimpleNamespace(base_commit="base", commits=[SimpleNamespace(sha="peer")], instance_id="stub")
        with patch("real_systems.peer_handoff.parse_pasc_trajectory_bundle", return_value=recorded):
            for rich in (False, True):
                workflow = staged(PeerHandoffBackend(rich_receipt=rich), policies)
                self.assert_modes_agree(workflow, {("peer_revision_acknowledged", "accepted_outdated_baseline")})

    def test_real_sqlite_adapter_reports_the_stale_route(self) -> None:
        def traffic(request):
            replies = [m["result"] for m in request["messages"]]
            if not replies:
                return [{"name": "read_eligible", "arguments": {}}]
            return [{"name": "publish_route", "arguments": {}}] if len(replies) == 1 else []

        for guarded in (False, True):
            adapter = SqliteRoutingBackend(rich_receipt=False, atomic_guard=guarded)
            workflow = staged(adapter, {"maintenance": once("drain_s3"), "traffic": traffic})
            truth = search_states(workflow).signatures
            self.assertEqual(bool(truth), not guarded)
            self.assert_modes_agree(workflow, {(v.invariant, v.detail) for v in truth})

    def test_state_invariant_needs_declared_reads_or_a_full_search(self) -> None:
        policies = {"a": once("set", flag="x"), "b": once("set", flag="y")}
        expected = {("x_needs_y", "x_only")}
        undeclared = staged(TwoFlags(), policies)
        self.assertFalse(undeclared.backend.is_instrumented)
        self.assert_modes_agree(undeclared, expected)

        declared = TwoFlags()
        declared.invariant_reads = {"mem:x", "mem:y"}
        workflow = staged(declared, policies)
        self.assertTrue(workflow.backend.is_instrumented)
        self.assert_modes_agree(workflow, expected)

        wrong = TwoFlags()
        wrong.invariant_reads = ()  # a false declaration loses the bug, so the default must stay cautious
        lost = [
            explore_workflow(staged(wrong, policies), ExplorerMode.FIELD_RW_DPOR, actor_priority=order, auto_certify=False)
            for order in ("ab", "ba")
        ]
        self.assertIn(frozenset(), [run.signatures for run in lost])

    def test_a_violation_seen_by_adapter_and_monitor_is_reported_once(self) -> None:
        same = ViolationSignature("two_flags", "x_needs_y", "state", "x_only")
        workflow = staged(TwoFlags(), {"a": once("set", flag="x")}, monitor=lambda *_args: (same,))
        state = workflow.initial_state()
        reported = []
        while enabled := workflow.enabled_actions(state):
            state, _reply, violations, _footprint = workflow.step_with_footprint(state, *enabled[0])
            reported += violations
        self.assertEqual(reported, [same])
        self.assertEqual(len(workflow.summarize(state)["violations"]), 1)


if __name__ == "__main__":
    unittest.main()

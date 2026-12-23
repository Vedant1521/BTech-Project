"""Iteration 1: stateful search with a decision cache, checked against independent enumeration."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from dpor_explorer.derived import reachable_signatures
from dpor_explorer.explorer import ExplorerMode, explore_workflow
from exhaustive_ref.engine import TerminalReason, enumerate_workflow
from exhaustive_ref.stateful import DecisionCache, cached_decisions, search_states
from exhaustive_ref.unseen_workflows import (
    UnseenGitMergeQueueRefWorkflow,
    UnseenK8sHpaRefWorkflow,
    UnseenMcpRefundRefWorkflow,
    UnseenSkuBatchRefWorkflow,
    UnseenSqliteEscrowRefWorkflow,
)
from exhaustive_ref.workflows import RoutingWorkflow, TerminalDeadlockWorkflow, TransientViolationWorkflow
from workflow_specs.unseen import (
    build_unseen_git_staged,
    build_unseen_k8s_staged,
    build_unseen_mcp_staged,
    build_unseen_sqlite_escrow_staged,
)

SOUND_MODES = (
    ExplorerMode.PERSISTENT_DPOR,
    ExplorerMode.SOURCE_DPOR,
    ExplorerMode.FIELD_RW_DPOR,
    ExplorerMode.ODPOR_OBSERVERS,
    ExplorerMode.ALBERT_ODPOR_CS_OB,
)


class StatefulBaselineTests(unittest.TestCase):
    def test_matches_schedule_enumeration_on_every_reference_model(self) -> None:
        flags = ((False, False), (True, False), (True, True))
        models = [
            *(RoutingWorkflow(mode) for mode in ("unchecked", "idempotent_only", "route_version_only")),
            TerminalDeadlockWorkflow(),
            TransientViolationWorkflow(),
            *(UnseenK8sHpaRefWorkflow(rich_receipt=r, guard_generation=g) for r, g in flags),
            *(UnseenGitMergeQueueRefWorkflow(commit_bound_digest=r, guard_merge=g) for r, g in flags),
            *(UnseenMcpRefundRefWorkflow(rich_epoch=r, guard_epoch=g) for r, g in flags),
            *(UnseenSqliteEscrowRefWorkflow(rich_epoch=r) for r in (False, True)),
            *(UnseenSkuBatchRefWorkflow(num_skus=n, include_auditor=a) for n in (3, 4) for a in (False, True)),
        ]
        for model in models:
            for bound in range(model.max_depth + 1):
                expected = enumerate_workflow(model, depth_limit=bound)
                got = search_states(model, depth_limit=bound)
                where = (model.name, bound)
                self.assertEqual(got.signatures, expected.signatures, msg=where)
                self.assertEqual(got.schedules, expected.schedule_count, msg=where)
                self.assertEqual(got.terminal_counts, expected.terminal_counts, msg=where)
                self.assertFalse(got.timed_out)

    def test_witnesses_replay_to_their_violation(self) -> None:
        for workflow in (
            RoutingWorkflow("unchecked"),
            UnseenSkuBatchRefWorkflow(num_skus=3, include_auditor=True),
            build_unseen_k8s_staged(arm="rich")[-1],
        ):
            result = search_states(workflow)
            self.assertTrue(result.signatures, msg=workflow.name)
            step = getattr(workflow, "step_with_footprint", None) or workflow.step
            for signature, choices in result.witnesses.items():
                state = workflow.initial_state()
                for choice in choices:
                    self.assertIn(choice, workflow.enabled_actions(state))
                    state, _obs, violations = step(state, *choice)[:3]
                self.assertIn(signature, violations)

    def test_timeout_is_reported_as_incomplete(self) -> None:
        result = search_states(build_unseen_git_staged(arm="rich")[-1], timeout_s=0.0)
        self.assertTrue(result.timed_out)
        self.assertEqual(result.terminal_counts[TerminalReason.COMPLETED], 0)

    def test_cache_calls_the_model_once_per_distinct_request(self) -> None:
        asked = []

        def policy(request: dict[str, object]) -> list[dict[str, object]]:
            asked.append(request["n"])
            return [{"name": "t", "arguments": {"n": request["n"]}}]

        cache = DecisionCache()
        decide = cache.wrap(policy)
        first = decide({"n": 1, "k": "a"})
        first[0]["arguments"]["n"] = 99  # a caller must not be able to change the stored decision
        self.assertEqual(decide({"k": "a", "n": 1})[0]["arguments"], {"n": 1})
        decide({"n": 2, "k": "a"})
        self.assertEqual((asked, cache.lookups, cache.model_calls), ([1, 2], 3, 2))

    def test_sound_reduction_never_changes_the_set_of_model_requests(self) -> None:
        """T1, checked on the bounded domain. The lossy mode shows that the check can fail."""
        staged, close = [], []
        for build in (build_unseen_k8s_staged, build_unseen_git_staged, build_unseen_mcp_staged):
            for arm in ("minimal", "rich"):
                built = build(arm=arm)
                staged.append(built[-1])
                if len(built) == 3:
                    close.append(built[1])
        staged += [build_unseen_sqlite_escrow_staged(rich_epoch=r) for r in (False, True)]
        lossy_lost_a_request = False
        try:
            for workflow in staged:
                original = workflow.policies
                with cached_decisions(workflow) as full:
                    exact = search_states(workflow)
                self.assertIs(workflow.policies, original)
                self.assertEqual(exact.signatures, reachable_signatures(workflow)[0])
                for mode in SOUND_MODES:
                    with cached_decisions(workflow) as reduced:
                        found = explore_workflow(workflow, mode, auto_certify=False)
                    where = (workflow.name, mode.value)
                    self.assertEqual(reduced.requests, full.requests, msg=where)
                    self.assertEqual(found.signatures, exact.signatures, msg=where)
                    self.assertLess(reduced.lookups, full.lookups, msg=where)
                with cached_decisions(workflow) as lossy:
                    explore_workflow(workflow, ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC, auto_certify=False)
                lossy_lost_a_request |= lossy.requests < full.requests
        finally:
            for backend in close:
                backend.close_seed()
        self.assertTrue(lossy_lost_a_request)


if __name__ == "__main__":
    unittest.main()

"""Pre-freeze structural & parity gate tests for Prospective Unseen Corpus U1-U4 (`protocol-v2.1.md`).

Note: Full confirmatory benchmark sweeps, M15 cache ablations, funnel denominators,
and M19 retreat gate evaluations run strictly AFTER committing `protocol-v2.1.md`.
"""
from __future__ import annotations

import ast
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from dpor_explorer.derived import reachable_signatures
from dpor_explorer.explorer import ExplorerMode, explore_workflow
from dpor_explorer.schema_cache import PairCache, certify_workflow_all_pairs_cached
from exhaustive_ref.engine import enumerate_workflow
from exhaustive_ref.unseen_workflows import (
    UnseenGitMergeQueueRefWorkflow,
    UnseenK8sHpaRefWorkflow,
    UnseenMcpRefundRefWorkflow,
    UnseenSkuBatchRefWorkflow,
    UnseenSqliteEscrowRefWorkflow,
)
from real_systems.staged import verify_staged_replay
from workflow_specs.intervention import ReplyContractMutator
from workflow_specs.unseen import (
    MatchedUnseenGitMergeQueueWorkflow,
    MatchedUnseenK8sHpaWorkflow,
    MatchedUnseenMcpRefundWorkflow,
    MatchedUnseenSkuBatchWorkflow,
    MatchedUnseenSqliteEscrowWorkflow,
    build_unseen_git_staged,
    build_unseen_k8s_staged,
    build_unseen_mcp_staged,
    build_unseen_sqlite_escrow_staged,
)


class UnseenWorkflowPreFreezeTests(unittest.TestCase):
    def test_unseen_references_keep_zero_dpor_real_or_spec_imports(self) -> None:
        ref_path = REPO_ROOT / "src" / "exhaustive_ref" / "unseen_workflows.py"
        tree = ast.parse(ref_path.read_text(encoding="utf-8"), filename=str(ref_path))
        forbidden = ("dpor", "real_systems", "workflow_specs")
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    for bad in forbidden:
                        self.assertNotIn(bad, alias.name.lower())
            elif isinstance(node, ast.ImportFrom) and node.module:
                for bad in forbidden:
                    self.assertNotIn(bad, node.module.lower())

    def test_u1_to_u4_independent_reference_parity_and_m15_micro_domains(self) -> None:
        pairs = [
            (UnseenK8sHpaRefWorkflow(rich_receipt=False), MatchedUnseenK8sHpaWorkflow(rich_receipt=False)),
            (UnseenK8sHpaRefWorkflow(rich_receipt=True), MatchedUnseenK8sHpaWorkflow(rich_receipt=True)),
            (UnseenGitMergeQueueRefWorkflow(commit_bound_digest=False), MatchedUnseenGitMergeQueueWorkflow(commit_bound_digest=False)),
            (UnseenGitMergeQueueRefWorkflow(commit_bound_digest=True), MatchedUnseenGitMergeQueueWorkflow(commit_bound_digest=True)),
            (UnseenMcpRefundRefWorkflow(rich_epoch=False), MatchedUnseenMcpRefundWorkflow(rich_epoch=False)),
            (UnseenMcpRefundRefWorkflow(rich_epoch=True), MatchedUnseenMcpRefundWorkflow(rich_epoch=True)),
            (UnseenSqliteEscrowRefWorkflow(rich_epoch=False), MatchedUnseenSqliteEscrowWorkflow(rich_epoch=False)),
            (UnseenSqliteEscrowRefWorkflow(rich_epoch=True), MatchedUnseenSqliteEscrowWorkflow(rich_epoch=True)),
            (UnseenSkuBatchRefWorkflow(num_skus=3, include_auditor=False), MatchedUnseenSkuBatchWorkflow(num_skus=3, include_auditor=False)),
            (UnseenSkuBatchRefWorkflow(num_skus=3, include_auditor=True), MatchedUnseenSkuBatchWorkflow(num_skus=3, include_auditor=True)),
        ]
        modes = (
            ExplorerMode.EXHAUSTIVE,
            ExplorerMode.PERSISTENT_DPOR,
            ExplorerMode.SOURCE_DPOR,
            ExplorerMode.COARSE_RW_DPOR,
            ExplorerMode.FIELD_RW_DPOR,
            ExplorerMode.ODPOR_OBSERVERS,
            ExplorerMode.ALBERT_ODPOR_CS_OB,
            ExplorerMode.CERTIFIED_OBSERVER_DPOR,
        )
        with tempfile.TemporaryDirectory() as tmp:
            cache = PairCache(Path(tmp) / "m15_cache.json")
            for ref_wf, matched_wf in pairs:
                ref_enum = enumerate_workflow(ref_wf)
                cert_pairs, _certs, _ms, _hits, _misses = certify_workflow_all_pairs_cached(matched_wf, cache=cache)
                for mode in modes:
                    summ = explore_workflow(
                        matched_wf,
                        mode,
                        certified_action_pairs=cert_pairs if mode == ExplorerMode.CERTIFIED_OBSERVER_DPOR else None,
                        auto_certify=False,
                    )
                    self.assertEqual(summ.signatures, ref_enum.signatures, msg=(matched_wf.name, mode.value))
                    self.assertFalse(summ.timed_out, msg=(matched_wf.name, mode.value))

    def test_u1_to_u4_staged_builders_support_six_arms_and_exact_snapshot_restore(self) -> None:
        _m1, wf_u1 = build_unseen_k8s_staged(arm="rich")
        _m2, wf_u2 = build_unseen_git_staged(arm="rich")
        _m3, g_back, wf_u3 = build_unseen_mcp_staged(arm="rich")
        wf_u4 = build_unseen_sqlite_escrow_staged(rich_epoch=True)
        try:
            for wf in (wf_u1, wf_u2, wf_u3, wf_u4):
                st = wf.initial_state()
                trace: list[tuple[str, str]] = []
                for _ in range(wf.max_depth):
                    en = wf.enabled_actions(st)
                    if not en:
                        break
                    a, act = sorted(en)[0]
                    st, _o, _v, _fp = wf.step_with_footprint(st, a, act)
                    trace.append((a, act))
                rep = verify_staged_replay(
                    case_name=wf.name,
                    workflow=wf,
                    schedule=trace,
                    prefix_len=min(5, len(trace)),
                )
                self.assertTrue(rep.exact_match, msg=f"Snapshot restore mismatch on {wf.name}: {rep}")

            # Verify every ReplyContractMutator arm instantiates cleanly on U1-U3.
            for arm in ReplyContractMutator.ARMS:
                _m1a, _w1 = build_unseen_k8s_staged(arm=arm)
                _m2a, _w2 = build_unseen_git_staged(arm=arm)
                _m3a, gb_arm, _w3 = build_unseen_mcp_staged(arm=arm)
                gb_arm.close_seed()
        finally:
            g_back.close_seed()

    def test_every_staged_monitor_can_fire_and_dpor_agrees(self) -> None:
        """A monitor that cannot see its state looks exactly like a safe workflow."""
        _m1, wf_u1 = build_unseen_k8s_staged(arm="minimal")
        _m2, wf_u2 = build_unseen_git_staged(arm="minimal")
        _m3, g_back, wf_u3 = build_unseen_mcp_staged(arm="minimal")
        _m4, g_rich, wf_u3_rich = build_unseen_mcp_staged(arm="rich")
        wf_u4 = build_unseen_sqlite_escrow_staged(rich_epoch=True)
        try:
            for wf in (wf_u1, wf_u2, wf_u3, wf_u3_rich, wf_u4):
                signatures, _, _, _ = reachable_signatures(wf)
                self.assertTrue(signatures, msg=wf.name)
                for mode in (ExplorerMode.FIELD_RW_DPOR, ExplorerMode.ALBERT_ODPOR_CS_OB):
                    found = explore_workflow(wf, mode, auto_certify=False).signatures
                    self.assertEqual(found, signatures, msg=(wf.name, mode.value))
        finally:
            g_back.close_seed()
            g_rich.close_seed()

    def test_u3_monitor_matches_call_log_and_uses_tool_key_names(self) -> None:
        flagged = {}
        for arm in ("minimal", "rich"):
            _m, g_back, wf = build_unseen_mcp_staged(arm=arm)
            try:
                flagged[arm] = 0
                for seed in range(128):
                    rng, state, fired = random.Random(seed), wf.initial_state(), False
                    while enabled := sorted(wf.enabled_actions(state)):
                        actor, action = rng.choice(enabled)
                        state, _obs, viols, fp = wf.step_with_footprint(state, actor, action)
                        fired |= bool(viols)
                        if (actor, action) == ("audit_gate", "EffectCommit/1.0") and arm == "minimal":
                            self.assertIn("mem:tier", fp.monitor_reads)
                    calls = json.loads(state)["world"]["applied_calls"]
                    names = [name for _actor, name, _args in calls]
                    pay = names.index("settle_payout")
                    paid_on_hold = calls[pay][2]["mode"] == "finalize_payout" and "escalate_hold" in names[:pay]
                    self.assertEqual(fired, paid_on_hold, msg=(arm, seed))
                    flagged[arm] += fired
            finally:
                g_back.close_seed()
        self.assertEqual(flagged, {"minimal": 119, "rich": 57})


if __name__ == "__main__":
    unittest.main()

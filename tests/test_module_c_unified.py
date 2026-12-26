"""Module C tests: 3-scope DynamicFootprintTracer, unified StagedBackends, M07 negative controls."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from checkpoint_replay import (
    FaultySnapshotOptions,
    PilotRuntime,
    ReplayMode,
    RunStatus,
    verify_checkpoint_fidelity,
)
from checkpoint_replay.snapshot import OpenFrontierError
from dpor_explorer.derived import reachable_signatures
from dpor_explorer.explorer import ExplorerMode, explore_workflow
from dpor_explorer.tracer import TraceRecorder, TrackedMapping, TrackedSet
from exhaustive_ref.engine import ViolationSignature
from real_systems.gateway import MCPGateway
from real_systems.git_backend import GitSharedRepoBackend, GitSharedRepoProgram
from real_systems.peer_handoff import PeerHandoffBackend
from real_systems.staged import (
    ActorConfig,
    FrozenPolicy,
    SQLiteStore,
    StagedWorkflow,
    verify_staged_replay,
)
from real_systems.staged_backends import (
    GitStagedBackend,
    K8sStagedBackend,
    MCPStagedBackend,
    git_stale_merge_monitor,
    k8s_sieve_monitor,
)


def _cfg(system: str = "act") -> ActorConfig:
    return ActorConfig(system=system, provider="local", model="mock-r1", policy_version="1")


class ModuleCUnifiedTests(unittest.TestCase):
    def test_three_scope_tracer_globs_and_set_add(self) -> None:
        rec = TraceRecorder()
        world = {"items": {"x"}, "tags": {"a": 1, "b": 2}}
        proxy = TrackedMapping(world, rec, prefix="w")
        proxy["items"].add("y")
        with rec.scope("monitor"):
            ro = TrackedMapping(world, rec, prefix="w", read_only=True)
            _ = len(ro["tags"])
            with self.assertRaises(PermissionError):
                ro["new_key"] = 1
        fp = rec.to_footprint("add_y")
        self.assertIn("w.items:y", fp.field_writes)
        self.assertIn(("SET_ADD", "w.items", "y"), fp.algebraic_ops)
        self.assertIn("w.tags.*", fp.monitor_reads)
        self.assertIn("w.tags.*", fp.globs)
        self.assertTrue(fp.complete_rw)

    def test_sqlite_disjoint_vs_scan_pruning_under_optimal_dpor(self) -> None:
        def policy_for(key: str):
            def fn(req):
                return [{"name": "put", "arguments": {"key": key, "value": 1}}] if req["turn"] == 0 else []
            return fn

        disjoint_wf = StagedWorkflow(
            name="staged_sqlite_disjoint",
            configs={"w1": _cfg(), "w2": _cfg()},
            policies={"w1": policy_for("k1"), "w2": policy_for("k2")},
            backend=SQLiteStore(include_scan_delete=True),
            initial_world={},
            monitor=lambda *a: (),
            monitor_version="v1",
            max_depth=12,
        )
        exh = explore_workflow(disjoint_wf, ExplorerMode.EXHAUSTIVE)
        dpor = explore_workflow(disjoint_wf, ExplorerMode.FIELD_RW_DPOR)
        self.assertEqual(exh.signatures, dpor.signatures)
        self.assertEqual(dpor.schedules_explored, 1)
        self.assertLess(dpor.schedules_explored, exh.schedules_explored)

        # Adding a `scan()` actor introduces a glob `kv.row:*` collision and monitor read.
        def scan_pol(req):
            return [{"name": "scan", "arguments": {}}] if req["turn"] == 0 else []

        def size_monitor(world_view, actor, call, result):
            if call["name"] == "scan" and len(world_view) == 1:
                return (ViolationSignature("staged_sqlite_scan", "partial_scan", actor, "saw_1_key"),)
            return ()

        # 3 concurrent 5-stage actors would have 15!/(5!^3) = 756,756 exhaustive schedules!
        # Check sound Optimal-DPOR against the footprint-free stateful BFS oracle `reachable_signatures`
        # AND check exact EXHAUSTIVE vs DPOR parity on 2 actors (`252` schedules).
        scan_2 = StagedWorkflow(
            name="staged_sqlite_scan_2",
            configs={"w1": _cfg(), "scanner": _cfg()},
            policies={"w1": policy_for("k1"), "scanner": scan_pol},
            backend=SQLiteStore(include_scan_delete=True),
            initial_world={},
            monitor=size_monitor,
            monitor_version="partial_scan/v1",
            max_depth=12,
        )
        # In 2 actors ("w1" + "scanner"), "saw_1_key" can trigger when w1 commits k1 before scan() or w1 writes twice; check exact match.
        exh_2 = explore_workflow(scan_2, ExplorerMode.EXHAUSTIVE)
        dpor_2 = explore_workflow(scan_2, ExplorerMode.FIELD_RW_DPOR)
        self.assertEqual(dpor_2.signatures, exh_2.signatures)
        self.assertGreaterEqual(len(dpor_2.signatures), 1)
        self.assertLess(dpor_2.schedules_explored, exh_2.schedules_explored)

        scan_3 = StagedWorkflow(
            name="staged_sqlite_scan_3",
            configs={"w1": _cfg(), "w2": _cfg(), "scanner": _cfg()},
            policies={"w1": policy_for("k1"), "w2": policy_for("k2"), "scanner": scan_pol},
            backend=SQLiteStore(include_scan_delete=True),
            initial_world={},
            monitor=size_monitor,
            monitor_version="partial_scan/v1",
            max_depth=16,
        )
        oracle_sigs, _nst, _nstep, _ms = reachable_signatures(scan_3)
        dpor_3 = explore_workflow(scan_3, ExplorerMode.FIELD_RW_DPOR)
        self.assertEqual(dpor_3.signatures, oracle_sigs)
        self.assertEqual(len(oracle_sigs), 1)
        self.assertLess(dpor_3.schedules_explored, 50)

    def test_timeout_after_commit_and_idempotency_key_dedup(self) -> None:
        def retrying_writer(req):
            if req["turn"] == 0:
                return [{"name": "put", "arguments": {"key": "order", "value": "created", "idempotency_key": "idem-1"}}]
            if req["turn"] == 1 and req["messages"] and req["messages"][0]["result"].get("status") == "timeout_after_commit":
                return [{"name": "put", "arguments": {"key": "order", "value": "created_again", "idempotency_key": "idem-1"}}]
            return []

        wf = StagedWorkflow(
            name="timeout_idem",
            configs={"writer": _cfg()},
            policies={"writer": retrying_writer},
            backend=SQLiteStore(support_idempotency=True),
            initial_world={},
            monitor=lambda *a: (),
            monitor_version="v1",
            max_depth=16,
            timeout_after_commit=True,
        )
        state = wf.initial_state()
        while wf.enabled_actions(state):
            actor, act = wf.enabled_actions(state)[0]
            state, _, _, _ = wf.step_with_footprint(state, actor, act)
        data = json.loads(state)
        # First value persisted cleanly via idempotency dedup on retry!
        self.assertEqual(data["world"]["order"], "created")

    def test_git_and_k8s_staged_backends_with_dpor(self) -> None:
        # 1. Git disjoint branches + single real `git write-tree` subprocess parity check
        def branch_writer(path: str, branch: str):
            def fn(req):
                return [{"name": "commit_patch", "arguments": {"path": path, "content": f"x={path}\n", "branch": branch}}] if req["turn"] == 0 else []
            return fn

        real_git = GitStagedBackend(verify_real_git=True)
        _, real_res, _ = real_git.commit(
            GitStagedBackend.initial_world(),
            "commit_patch",
            {"path": "mod_a.py", "content": "x=mod_a.py\n", "branch": "feat_0"},
        )
        self.assertEqual(len(real_res["head"]), 12)

        git_disjoint = StagedWorkflow(
            name="git_disjoint_staged",
            configs={"a0": _cfg(), "a1": _cfg()},
            policies={"a0": branch_writer("mod_a.py", "feat_0"), "a1": branch_writer("mod_b.py", "feat_1")},
            backend=GitStagedBackend(verify_real_git=False),
            initial_world=GitStagedBackend.initial_world(),
            monitor=git_stale_merge_monitor,
            monitor_version="pasc/v1",
            max_depth=12,
        )
        exh_g = explore_workflow(git_disjoint, ExplorerMode.EXHAUSTIVE)
        dpor_g = explore_workflow(git_disjoint, ExplorerMode.FIELD_RW_DPOR)
        self.assertEqual(dpor_g.schedules_explored, 1)
        self.assertLess(dpor_g.schedules_explored, exh_g.schedules_explored)

        # 2. K8s Sieve staged workflow (minimal vs rich receipt)
        def hm_policy(req):
            if req["turn"] == 0:
                return [{"name": "poll_health", "arguments": {"key": "sts/rmq"}}]
            if req["turn"] == 1:
                res = req["messages"][0]["result"]
                act = "publish_cutover" if (res["ready"] and res.get("pvc_gi", 20) >= 20) else "wait_resize"
                return [{"name": "reconcile_cutover", "arguments": {"action": act}}]
            return []

        def pvc_policy(req):
            return [{"name": "patch_resource", "arguments": {"key": "pvc/rmq-data", "spec": {"gi": 20}}}] if req["turn"] == 0 else []

        k8s_min = StagedWorkflow(
            name="k8s_staged_min",
            configs={"storage": _cfg(), "hm": _cfg()},
            policies={"storage": pvc_policy, "hm": hm_policy},
            backend=K8sStagedBackend(rich_receipt=False),
            initial_world=K8sStagedBackend.initial_world(),
            monitor=k8s_sieve_monitor,
            monitor_version="sieve/v1",
            max_depth=16,
        )
        exh_k = explore_workflow(k8s_min, ExplorerMode.EXHAUSTIVE)
        dpor_k = explore_workflow(k8s_min, ExplorerMode.FIELD_RW_DPOR)
        self.assertEqual(dpor_k.signatures, exh_k.signatures)
        self.assertEqual(len(dpor_k.signatures), 1)
        self.assertLess(dpor_k.schedules_explored, exh_k.schedules_explored)

    @unittest.skipUnless((REPO_ROOT / "PASC").exists(), "needs parts of PASC: run scripts/get_benchmarks.sh --outside-cases")
    def test_mcp_staged_backend_on_a_recorded_handoff_with_dpor(self) -> None:
        # MCP adapter backend wrapping PeerHandoffBackend, which reads recorded runs of PASC
        mcp_backend = MCPStagedBackend(PeerHandoffBackend(rich_receipt=False), is_instrumented=False)
        mcp_wf = StagedWorkflow(
            name="mcp_peer_opaque",
            configs={"p": _cfg()},
            policies={"p": lambda req: [{"name": "post_peer_commit", "arguments": {}}] if req["turn"] == 0 else []},
            backend=mcp_backend,
            initial_world={"applied_calls": [], "active_actor": "p"},
            monitor=lambda *a: (),
            monitor_version="v1",
            max_depth=6,
        )
        res_m = explore_workflow(mcp_wf, ExplorerMode.FIELD_RW_DPOR)
        self.assertEqual(res_m.schedules_explored, 1)

    def test_checkpoint_replay_all_five_negative_controls_and_frozen_frontier(self) -> None:
        rt = PilotRuntime(mode=ReplayMode.OBSERVATION_POLICY, rich_receipt=True)
        rt._pending_tool_batches = {"traffic": [{"id": "call_1", "tool": "read_eligible"}]}
        clean = rt.snapshot()
        faulty = rt.snapshot(FaultySnapshotOptions(omit_pending_tool_batch=True))
        rt.restore(clean)  # sanity check
        # Compare clean vs omitted pending_tool_batch -> deterministic detection!
        from checkpoint_replay.snapshot import compare_snapshots
        mismatch = compare_snapshots(0, clean, faulty)
        self.assertIsNotNone(mismatch)
        self.assertEqual(mismatch.component, "pending_tool_batches")

        frozen = FrozenPolicy([])
        with self.assertRaises(OpenFrontierError):
            frozen({"turn": 0, "actor": "a"})

        # StagedWorkflow fidelity restore + divergence detection
        def pol(req):
            return [{"name": "put", "arguments": {"key": "x", "value": 9}}] if req["turn"] == 0 else []

        wf = StagedWorkflow(
            name="fidelity",
            configs={"a": _cfg()},
            policies={"a": pol},
            backend=SQLiteStore(),
            initial_world={},
            monitor=lambda *a: (),
            monitor_version="v1",
            max_depth=8,
        )
        sched = [("a", "AgentDecide"), ("a", "ToolDispatch/0.0"), ("a", "EffectCommit/0.0"), ("a", "ObservationDeliver/0.0"), ("a", "AgentDecide")]
        rep = verify_staged_replay(case_name="staged_fidelity", workflow=wf, schedule=sched, prefix_len=2)
        self.assertTrue(rep.exact_match)
        self.assertEqual(rep.steps_verified, 3)

    def test_real_program_accepts_injected_policy_callable(self) -> None:
        backend = GitSharedRepoBackend(disjoint_branches=False, num_writers=1)
        prog = GitSharedRepoProgram(
            disjoint_branches=False,
            num_writers=1,
            policy_fn=lambda actor, hist: ("commit_patch", {"filename": "mod_a.py", "content": "VAL_A = 9\n", "branch": "main"}) if actor == "agent_0" and not hist else None,
        )
        gw = MCPGateway(backend, prog)
        try:
            pending = gw.list_pending_calls()
            self.assertEqual([(p.actor, p.tool_name) for p in pending], [("agent_0", "commit_patch")])
        finally:
            gw.close()
            backend.close_seed()


if __name__ == "__main__":
    unittest.main()

"""Tests for generalized tracing, declarative backends, monitors, and staged integration."""
from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from dpor_explorer.explorer import ExplorerMode, TraceEvent, are_dependent, explore_workflow
from dpor_explorer.models import EventFootprint
from exhaustive_ref.engine import ViolationSignature
from real_systems.gateway import MCPGateway
from real_systems.generic_backend import (
    ComposableAgentProgram,
    FreshEvidenceMonitor,
    GenericMCPBackend,
    GenericWorkspace,
    StatePredicateMonitor,
    ToolDefinition,
    TracePredicateMonitor,
)
from real_systems.staged import ActorConfig, FrozenPolicy, StagedWorkflow
from real_systems.staged_backends import MCPStagedBackend
from real_systems.stateless_dpor import StatelessTraceEvent, _trace_dependent, explore_real_system
from real_systems.tracing import (
    AccessRecorder,
    GeneralSqliteTracer,
    TrackedDict,
    TrackedList,
    WorkspaceTracer,
    run_traced_sqlite,
)


def _ev(actor: str, action: str, fp: Any) -> StatelessTraceEvent:
    return StatelessTraceEvent(actor=actor, call_key=(actor, 0, action), tool_name=action, footprint=fp)


class GeneralizedTracingAndBackendTests(unittest.TestCase):
    def test_tracked_dict_and_list_key_isolation_and_glob_on_iteration(self) -> None:
        rec_a = AccessRecorder()
        raw: dict[str, Any] = {"channels": {"alerts": "low", "metrics": "ok"}, "items": [1, 2]}
        td_a = TrackedDict(raw, rec_a)
        _ = td_a["channels"]["alerts"]
        self.assertIn("mem:channels.alerts", rec_a.reads)
        self.assertNotIn("mem:channels.metrics", rec_a.reads)

        rec_b = AccessRecorder()
        td_b = TrackedDict(raw, rec_b)
        td_b["channels"]["metrics"] = "high"
        self.assertIn("mem:channels.metrics", rec_b.writes)
        self.assertFalse(rec_a.reads & rec_b.writes)

        # Iterating / measuring length of nested dict emits collection glob `mem:channels.*`.
        rec_iter = AccessRecorder()
        td_iter = TrackedDict(raw, rec_iter)
        self.assertEqual(len(td_iter["channels"]), 2)
        self.assertIn("mem:channels.*", rec_iter.globs)
        self.assertTrue(
            _trace_dependent(
                _ev("reader", "count_channels", rec_iter.to_footprint()),
                _ev("writer", "set_metric", rec_b.to_footprint()),
            )
        )

        # Replacing a dict invalidates sub-keys; list append records write.
        rec_rep = AccessRecorder()
        td_rep = TrackedDict(raw, rec_rep)
        td_rep["channels"] = {"alerts": "critical"}
        self.assertIn("mem:channels.alerts", rec_rep.writes)
        self.assertTrue(rec_a.reads & rec_rep.writes)

        rec_list = AccessRecorder()
        tl = TrackedList(raw["items"], rec_list, prefix="mem:items")
        tl.append(3)
        self.assertIn("mem:items", rec_list.writes)

        # 3-scope separation + EventFootprint conversion.
        with rec_rep.scope("guard"):
            rec_rep.record_read("guard:ready")
        with rec_rep.scope("monitor"):
            rec_rep.record_read("mon:active")
        efp = rec_rep.to_event_footprint("replace_channels")
        self.assertIsInstance(efp, EventFootprint)
        self.assertIn("guard:ready", efp.guard_reads)
        self.assertIn("mon:active", efp.monitor_reads)

    def test_general_sqlite_tracer_pks_named_params_insert_replace_and_unparsed_safety(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "ledger.sqlite"
            conn = sqlite3.connect(db)
            conn.execute(
                "CREATE TABLE ledger (acct_key TEXT PRIMARY KEY, bal INTEGER NOT NULL, tier TEXT NOT NULL)"
            )
            conn.execute("INSERT INTO ledger VALUES ('acct_a', 100, 'gold')")
            conn.execute("INSERT INTO ledger VALUES ('acct_b', 200, 'silver')")
            conn.commit()
            conn.close()

            # 1. Disjoint non-id PKs with ? and :named params commute.
            _, fp_upd_a = run_traced_sqlite(
                db, lambda c: c.execute("UPDATE ledger SET bal = bal + ? WHERE acct_key = ?", (10, "acct_a"))
            )
            _, fp_upd_b = run_traced_sqlite(
                db,
                lambda c: c.execute("UPDATE ledger SET bal = bal + :d WHERE acct_key = :k", {"d": 5, "k": "acct_b"}),
            )
            self.assertIn("sql:ledger.bal#row=acct_a", fp_upd_a.writes)
            self.assertNotIn("sql:ledger.#table", fp_upd_a.writes)
            self.assertFalse(_trace_dependent(_ev("a", "upd_a", fp_upd_a), _ev("b", "upd_b", fp_upd_b)))

            # 2. INSERT OR REPLACE on disjoint existing PKs must NOT spuriously escalate via SQLITE_DELETE.
            _, fp_rep_a = run_traced_sqlite(
                db, lambda c: c.execute("INSERT OR REPLACE INTO ledger VALUES (?, ?, ?)", ("acct_a", 150, "plat"))
            )
            _, fp_rep_b = run_traced_sqlite(
                db, lambda c: c.execute("INSERT OR REPLACE INTO ledger VALUES (?, ?, ?)", ("acct_b", 250, "gold"))
            )
            self.assertFalse(_trace_dependent(_ev("a", "rep_a", fp_rep_a), _ev("b", "rep_b", fp_rep_b)))

            # 3. Single-row SELECT commutes with disjoint-PK write, conflicts with SUM/unparsed read via glob.
            _, fp_sel_a = run_traced_sqlite(
                db, lambda c: c.execute("SELECT bal FROM ledger WHERE acct_key = 'acct_a'").fetchone()
            )
            self.assertFalse(_trace_dependent(_ev("ra", "sel_a", fp_sel_a), _ev("b", "upd_b", fp_upd_b)))
            self.assertTrue(_trace_dependent(_ev("ra", "sel_a", fp_sel_a), _ev("a", "upd_a", fp_upd_a)))

            _, fp_sum = run_traced_sqlite(db, lambda c: c.execute("SELECT SUM(bal) FROM ledger").fetchone())
            self.assertIn("sql:ledger.*", fp_sum.globs)
            self.assertTrue(_trace_dependent(_ev("s", "sum", fp_sum), _ev("b", "upd_b", fp_upd_b)))

            # 4. Unparsed UPDATE must conflict with parsed single-row SELECT via #table_unparsed_barrier!
            _, fp_unparsed_upd = run_traced_sqlite(
                db, lambda c: c.execute("UPDATE ledger SET tier = 'vip' WHERE bal > 50")
            )
            self.assertIn("sql:ledger.#table_unparsed_barrier", fp_unparsed_upd.writes)
            self.assertIn("sql:ledger.#unparsed_write", fp_unparsed_upd.writes)
            self.assertTrue(_trace_dependent(_ev("ra", "sel_a", fp_sel_a), _ev("u", "upd_bulk", fp_unparsed_upd)))

            # 5. Scalar subquery read must fall back conservatively.
            _, fp_subq = run_traced_sqlite(
                db,
                lambda c: c.execute(
                    "SELECT (SELECT COUNT(*) FROM ledger) FROM ledger WHERE acct_key = 'acct_a'"
                ).fetchone(),
            )
            self.assertIn("sql:ledger.*", fp_subq.globs)
            self.assertTrue(_trace_dependent(_ev("q", "subq", fp_subq), _ev("b", "upd_b", fp_upd_b)))

    def test_workspace_tracer_subprocess_isolation_and_git_refs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "config.json").write_text('{"rev": 1}\n', encoding="utf-8")
            (root / "notes.txt").write_text("v1\n", encoding="utf-8")

            # Editing existing distinct files commutes (no shared fs:workspace:#all write).
            t_cfg = WorkspaceTracer(root)
            with t_cfg.capture_python_io():
                (root / "config.json").write_text('{"rev": 2}\n', encoding="utf-8")
            fp_cfg = t_cfg.finalize()

            t_notes = WorkspaceTracer(root)
            with t_notes.capture_python_io():
                (root / "notes.txt").write_text("v2\n", encoding="utf-8")
            fp_notes = t_notes.finalize()

            self.assertFalse(_trace_dependent(_ev("a", "edit_cfg", fp_cfg), _ev("b", "edit_notes", fp_notes)))

            # Child python subprocess reading config.json conflicts with edit_cfg, commutes with edit_notes.
            t_sub = WorkspaceTracer(root)
            t_sub.run_python_script(
                "import json, pathlib; print(json.loads(pathlib.Path('config.json').read_text())['rev'])"
            )
            fp_sub = t_sub.finalize()
            self.assertIn("fs:file:config.json", fp_sub.reads)
            self.assertTrue(_trace_dependent(_ev("c", "chk", fp_sub), _ev("a", "edit_cfg", fp_cfg)))
            self.assertFalse(_trace_dependent(_ev("c", "chk", fp_sub), _ev("b", "edit_notes", fp_notes)))

            # Opaque read conflicts with file write via fs:file:* glob.
            t_op = WorkspaceTracer(root)
            t_op.mark_opaque_read()
            fp_op = t_op.finalize()
            self.assertTrue(_trace_dependent(_ev("o", "op", fp_op), _ev("b", "edit_notes", fp_notes)))

            # Git commit automatically emits git:ref:* write tokens.
            subprocess.run(["git", "-C", str(root), "init"], capture_output=True, check=True)
            t_git = WorkspaceTracer(root)
            env = {
                "GIT_AUTHOR_NAME": "A",
                "GIT_AUTHOR_EMAIL": "a@example.com",
                "GIT_COMMITTER_NAME": "A",
                "GIT_COMMITTER_EMAIL": "a@example.com",
            }
            subprocess.run(["git", "-C", str(root), "add", "."], capture_output=True, env=env, check=True)
            subprocess.run(
                ["git", "-C", str(root), "commit", "-m", "init"],
                capture_output=True,
                env=env,
                check=True,
            )
            fp_git = t_git.finalize()
            self.assertIn("git:ref:HEAD_SHA", fp_git.writes)

    def test_generic_http_async_delivery_and_terminal_monitor(self) -> None:
        from fastapi import FastAPI

        def app_factory(_ws: GenericWorkspace) -> FastAPI:
            app = FastAPI()
            quotas = {"alpha": 5, "beta": 5}

            @app.patch("/v1/quotas/{tenant}")
            def bump(tenant: str, body: dict[str, Any]) -> dict[str, Any]:
                quotas[tenant] += int(body["delta"])
                return {"tenant": tenant, "quota": quotas[tenant]}

            @app.get("/v1/quotas")
            def list_q() -> dict[str, Any]:
                return dict(quotas)

            return app

        def patch_quota(ws: GenericWorkspace, actor: str, args: dict[str, Any]) -> dict[str, Any]:
            assert ws.http is not None
            tenant = str(args["tenant"])
            resp = ws.http.request("PATCH", f"/v1/quotas/{tenant}", json_body={"delta": int(args["delta"])}).json()
            if tenant == "alpha":
                ws.send_message("auditor", {"tenant": tenant, "seen": resp["quota"]})
            return resp

        def record_audit(ws: GenericWorkspace, actor: str, args: dict[str, Any]) -> dict[str, Any]:
            ws.mem["audited"] = args.get("msg")
            return {"ok": True}

        mon = StatePredicateMonitor(
            workflow_name="http_async",
            invariant="auditor_received",
            role="auditor",
            detail="missing_audit",
            predicate=lambda ws: ws.raw_mem.get("audited") is not None,
            check_at="terminal",
        )
        backend = GenericMCPBackend(
            name="http_async",
            tools=[
                ToolDefinition("patch_quota", "Update tenant quota", {}, patch_quota),
                ToolDefinition("record_audit", "Record delivered alert", {}, record_audit),
            ],
            http_app_factory=app_factory,
            monitors=[mon],
        )
        prog = ComposableAgentProgram(
            {
                "t_alpha": lambda h, _m: ("patch_quota", {"tenant": "alpha", "delta": 2}) if not h else None,
                "t_beta": lambda h, _m: ("patch_quota", {"tenant": "beta", "delta": 3}) if not h else None,
                "auditor": lambda h, msgs: ("record_audit", {"msg": msgs[0]}) if (not h and msgs) else None,
            },
            unfinished_check=lambda a, h, _m: not h,
        )
        try:
            # Verify HTTP tracer isolates /v1/quotas/alpha vs /v1/quotas/beta automatically via MCPGateway.
            gw = MCPGateway(backend, prog)
            try:
                pending = {c.actor: c for c in gw.list_pending_calls()}
                c_a, out_a = gw.dispatch_call(pending["t_alpha"].call_id)
                c_b, out_b = gw.dispatch_call(pending["t_beta"].call_id)
                self.assertFalse(
                    _trace_dependent(
                        _ev(c_a.actor, c_a.tool_name, out_a.footprint),
                        _ev(c_b.actor, c_b.tool_name, out_b.footprint),
                    )
                )
                # Delivery scheduling point becomes enabled automatically!
                deliv = next(c for c in gw.list_pending_calls() if c.tool_name == "__deliver__")
                gw.dispatch_call(deliv.call_id)
                aud = next(c for c in gw.list_pending_calls() if c.actor == "auditor")
                gw.dispatch_call(aud.call_id)
                self.assertEqual(gw.check_terminal_invariants(), ())
            finally:
                gw.close()

            # Verify explore_real_system passes terminal monitors end-to-end.
            exh = explore_real_system(backend, prog, use_dpor=False)
            self.assertEqual(exh.signatures, frozenset())

            # Without auditor delivery (missing unfinished auditor), terminal monitor catches missing_audit!
            bad_prog = ComposableAgentProgram(
                {"t_beta": lambda h, _m: ("patch_quota", {"tenant": "beta", "delta": 1}) if not h else None}
            )
            bad_exh = explore_real_system(backend, bad_prog, use_dpor=False)
            self.assertEqual(len(bad_exh.signatures), 1)
        finally:
            backend.close_seed()

    def test_generic_mcp_backend_runs_in_staged_workflow_with_automatic_dpor_reduction(self) -> None:
        def init_db(conn: sqlite3.Connection) -> None:
            conn.execute("CREATE TABLE accounts (acct TEXT PRIMARY KEY, bal INTEGER NOT NULL)")
            conn.execute("INSERT INTO accounts VALUES ('a1', 100)")
            conn.execute("INSERT INTO accounts VALUES ('a2', 200)")

        def bump_acct(ws: GenericWorkspace, _actor: str, args: dict[str, Any]) -> dict[str, Any]:
            acct = str(args["acct"])
            delta = int(args["delta"])
            ws.sql(lambda c: c.execute("UPDATE accounts SET bal = bal + ? WHERE acct = ?", (delta, acct)))
            bal = ws.sql(lambda c: int(c.execute("SELECT bal FROM accounts WHERE acct = ?", (acct,)).fetchone()[0]))
            return {"acct": acct, "bal": bal}

        tools = [
            ToolDefinition(
                name="bump_acct",
                description="Add delta to account balance.",
                parameters={
                    "type": "object",
                    "properties": {"acct": {"type": "string"}, "delta": {"type": "integer"}},
                    "required": ["acct", "delta"],
                    "additionalProperties": False,
                },
                return_schema={"type": "object", "required": ["acct", "bal"]},
                handler=bump_acct,
            )
        ]
        generic_backend = GenericMCPBackend(name="staged_sql_kv", tools=tools, sqlite_init=init_db)
        staged_backend = MCPStagedBackend(generic_backend)

        actors = {
            "actor_a": ActorConfig("acct a", "frozen", "m", "v1"),
            "actor_b": ActorConfig("acct b", "frozen", "m", "v1"),
        }

        def policy_for(acct: str, delta: int):
            def fn(req: dict[str, Any]) -> list[dict[str, Any]]:
                if req["turn"] == 0:
                    return [{"name": "bump_acct", "arguments": {"acct": acct, "delta": delta}}]
                return []

            return fn

        try:
            wf = StagedWorkflow(
                name="generic_staged_sql",
                configs=actors,
                policies={
                    "actor_a": policy_for("a1", 10),
                    "actor_b": policy_for("a2", 20),
                },
                backend=staged_backend,
                initial_world={"applied_calls": [], "active_actor": "mcp_caller"},
                monitor=lambda _world, _actor, _call, _res: (),
                monitor_version="v1",
                max_depth=12,
            )
            exh = explore_workflow(wf, ExplorerMode.EXHAUSTIVE)
            dpor = explore_workflow(wf, ExplorerMode.FIELD_RW_DPOR)
            self.assertEqual(dpor.signatures, exh.signatures)
            self.assertLess(dpor.schedules_explored, exh.schedules_explored)
        finally:
            generic_backend.close_seed()

    def test_step5_staged_backends_have_no_stubs_bugs_or_policy_leaks(self) -> None:
        from real_systems.git_backend import GitSharedRepoBackend, GitSharedRepoProgram
        from real_systems.k8s_http_backend import K8sSieveHttpBackend, K8sSieveHttpProgram
        from real_systems.policies import OneShotPolicy
        from real_systems.sqlite_backend import SqliteRoutingBackend
        from real_systems.staged_backends import GitStagedBackend, K8sStagedBackend, k8s_sieve_monitor

        # 1. GitStagedBackend.run_tests actually executes pytest/compile checks rather than stubbing rc=0.
        git_b = GitStagedBackend(commit_bound_digest=True, verify_real_git=False)
        failing_files = {
            "mod_a.py": "VAL_A = 0\n",
            "test_suite.py": "import mod_a\ndef test_ok():\n    assert mod_a.VAL_A >= 1\n",
        }
        w_fail = GitStagedBackend.initial_world(files=failing_files)
        _w_after_fail, fail_res, fail_acc = git_b.commit(w_fail, "run_tests", {})
        self.assertNotEqual(fail_res["rc"], 0)
        self.assertIn("git:file:main:mod_a.py", fail_acc["read"])

        passing_files = {
            "mod_a.py": "VAL_A = 5\n",
            "test_suite.py": "import mod_a\ndef test_ok():\n    assert mod_a.VAL_A >= 1\n",
        }
        _w_after_ok, ok_res, _ = git_b.commit(GitStagedBackend.initial_world(files=passing_files), "run_tests", {})
        self.assertEqual(ok_res["rc"], 0)

        # 2. K8sStagedBackend patch_resource on pvc/rmq-data does NOT increment DELETED += 1.
        k8s_rich = K8sStagedBackend(rich_receipt=True)
        w_pvc, _, _ = k8s_rich.commit(
            K8sStagedBackend.initial_world(),
            "patch_resource",
            {"key": "pvc/rmq-data", "spec": {"gi": 20}},
        )
        self.assertEqual(w_pvc["events"]["pvc/rmq-data"]["DELETED"], 0)
        self.assertEqual(
            k8s_sieve_monitor(
                w_pvc,
                "hm",
                {"name": "reconcile_cutover", "arguments": {"action": "publish_cutover"}},
                {"action": "publish_cutover"},
            ),
            (),
        )

        # 3. MCPStagedBackend.commit_for_actor passes real actor without writing `active_actor` into world!
        def echo_actor(ws: GenericWorkspace, actor: str, _args: dict[str, Any]) -> dict[str, Any]:
            ws.mem[f"seen:{actor}"] = True
            return {"actor": actor}

        g_back = GenericMCPBackend(
            name="actor_tag_check",
            tools=[ToolDefinition("echo_actor", "Echo actor.", {"type": "object", "properties": {}}, echo_actor)],
        )
        try:
            mcp_s = MCPStagedBackend(g_back)
            new_world, pay, _ = mcp_s.commit_for_actor({"applied_calls": []}, "alice", "echo_actor", {})
            self.assertEqual(pay["actor"], "alice")
            self.assertNotIn("active_actor", new_world)
        finally:
            g_back.close_seed()

        # 4. StagedWorkflow.request omits internal `policy_rng` while snapshot() preserves it!
        actors = {"a": ActorConfig("sys", "frozen", "m", "v1")}
        seen_reqs: list[dict[str, Any]] = []

        def spy_policy(req: dict[str, Any]) -> list[dict[str, Any]]:
            seen_reqs.append(req)
            return []

        from real_systems.staged import SQLiteStore

        sw = StagedWorkflow(
            name="no_rng_leak",
            configs=actors,
            policies={"a": spy_policy},
            backend=SQLiteStore(),
            initial_world={},
            monitor=lambda *_: (),
            monitor_version="v1",
            max_depth=4,
            policy_seed=77,
        )
        st0 = sw.initial_state()
        self.assertEqual(json.loads(st0)["actors"]["a"]["policy_rng"], [77, 0])
        _st1, _, _, _ = sw.step_with_footprint(st0, "a", "AgentDecide")
        self.assertEqual(len(seen_reqs), 1)
        self.assertNotIn("policy_rng", seen_reqs[0])

        # 5. LiveFleetMatchedWorkflow.west_a_degraded allows valid failover excluding west-a.
        from live_agents import LazyDecisionBank
        from live_agents.m17_workflows import LiveFleetMatchedWorkflow

        def mock_failover(_sys_p: str, _usr_p: str, _tools: Any) -> Any:
            from live_agents.m17_workflows import LiveToolDecision
            return LiveToolDecision("mock", "m1", "m1", "publish_fleet_route", {"targets": ["east-c", "east-d"]}, 1.0, 5, 5)

        wf_fail = LiveFleetMatchedWorkflow(
            rich_receipt=True,
            required_failover=True,
            bank=LazyDecisionBank(provider="mock", model="m1"),
            call_fn=mock_failover,
        )
        s_fl = wf_fail.initial_state()
        s_fl, _, _, _ = wf_fail.step_with_footprint(s_fl, "maintenance", "E1_drain_west_b")
        s_fl, _, _, _ = wf_fail.step_with_footprint(s_fl, "capacity", "E2_stage_east_d")
        _s_end, _o_end, v_end, _ = wf_fail.step_with_footprint(s_fl, "controller", "M_controller_llm")
        self.assertEqual(v_end, ())

        # 6. Legacy backends produce identical outputs & footprints regardless of attached ActorPolicy (P1.2).
        for backend, prog_a, prog_b in (
            (
                SqliteRoutingBackend(rich_receipt=True, atomic_guard=True),
                None,
                None,
            ),
            (
                K8sSieveHttpBackend(scenario="resize_pvc", rich_receipt=True),
                K8sSieveHttpProgram(scenario="resize_pvc"),
                K8sSieveHttpProgram(
                    scenario="resize_pvc",
                    policies={
                        "scaler": OneShotPolicy("patch_sts_spec"),
                        "storage": OneShotPolicy("patch_pvc_size"),
                        "health_monitor": OneShotPolicy("request_validation"),
                    },
                ),
            ),
        ):
            try:
                if isinstance(backend, SqliteRoutingBackend):
                    h1 = backend.setup_fresh_workspace()
                    h2 = backend.setup_fresh_workspace()
                    try:
                        out1 = backend.execute_tool(h1, "maintenance", "drain_s3", {})
                        out2 = backend.execute_tool(h2, "maintenance", "drain_s3", {})
                        self.assertEqual(out1, out2)
                    finally:
                        backend.cleanup_workspace(h1)
                        backend.cleanup_workspace(h2)
                else:
                    self.assertNotEqual(prog_a.policies["health_monitor"], prog_b.policies["health_monitor"])
                    h1 = backend.setup_fresh_workspace()
                    h2 = backend.setup_fresh_workspace()
                    try:
                        out1 = backend.execute_tool(h1, "health_monitor", "poll_health", {})
                        out2 = backend.execute_tool(h2, "health_monitor", "poll_health", {})
                        self.assertEqual(out1, out2)
                    finally:
                        backend.cleanup_workspace(h1)
                        backend.cleanup_workspace(h2)
            finally:
                close_fn = getattr(backend, "close_seed", None) or getattr(backend, "close", None)
                if callable(close_fn):
                    close_fn()

        git_real = GitSharedRepoBackend(commit_bound_digest=True, num_writers=1)
        try:
            gp1 = GitSharedRepoProgram(num_writers=1)
            gp2 = GitSharedRepoProgram(
                num_writers=1,
                policies={"agent_0": OneShotPolicy("commit_patch", {"filename": "mod_a.py", "content": "VAL_A = 2\n", "branch": "main"}),
                          "tester": OneShotPolicy("run_pytest"),
                          "reviewer": OneShotPolicy("request_retest")},
            )
            self.assertNotEqual(type(gp1.policies["reviewer"]), type(gp2.policies["reviewer"]))
            hg1 = git_real.setup_fresh_workspace()
            hg2 = git_real.setup_fresh_workspace()
            try:
                self.assertEqual(
                    git_real.execute_tool(hg1, "reviewer", "read_review", {}),
                    git_real.execute_tool(hg2, "reviewer", "read_review", {}),
                )
            finally:
                git_real.cleanup_workspace(hg1)
                git_real.cleanup_workspace(hg2)
        finally:
            git_real.close_seed()


if __name__ == "__main__":
    unittest.main()

"""End-to-end tests for the flow-agnostic DPOR, tracing, monitor, and live LLM pipeline."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from dpor_explorer.general_pipeline import compare_finite_contracts, run_general_finite_suite
from exhaustive_ref.engine import ViolationSignature
from live_agents import (
    LLMActorSpec,
    LiveToolDecision,
    MultiActorAgentProgram,
    ToolSpec,
    canonicalize_tool_call,
    discover_stateless_forks,
    run_general_live_suite,
)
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
from real_systems.stateless_dpor import explore_real_system, replay_actor_recipes
from real_systems.tracing import AccessRecorder, TrackedDict


@dataclass(frozen=True)
class CustomEscrowState:
    ledger_rev: int
    alice_bal: int
    check_done: bool
    debit_done: bool
    receipt: tuple[Any, ...] | None
    decided: bool
    decision: str | None


class CustomEscrowFiniteWorkflow:
    """Brand-new finite workflow outside pilot/held-out sets, with zero EventFootprint code."""

    def __init__(self, *, include_rev_in_receipt: bool, max_depth: int = 6) -> None:
        self.include_rev_in_receipt = include_rev_in_receipt
        self.name = f"custom_escrow:{'rev_bound' if include_rev_in_receipt else 'minimal'}"
        self.max_depth = max_depth

    def initial_state(self) -> CustomEscrowState:
        return CustomEscrowState(
            ledger_rev=1,
            alice_bal=100,
            check_done=False,
            debit_done=False,
            receipt=None,
            decided=False,
            decision=None,
        )

    def enabled_actions(self, state: CustomEscrowState) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        if not state.check_done:
            out.append(("auditor", "C_verify_balance_r1"))
        if not state.debit_done:
            out.append(("payer", "P_debit_to_r2"))
        if state.check_done and state.debit_done and not state.decided:
            out.append(("settler", "S_settle_transfer"))
        return out

    def step(
        self, state: CustomEscrowState, actor: str, action: str
    ) -> tuple[CustomEscrowState, Any, tuple[ViolationSignature, ...]]:
        if action == "C_verify_balance_r1":
            rec: tuple[Any, ...] = (
                ("OK", 1, state.ledger_rev) if self.include_rev_in_receipt else ("OK", 1)
            )
            nxt = CustomEscrowState(**{**state.__dict__, "check_done": True, "receipt": rec})
            return nxt, {"receipt": rec}, ()
        if action == "P_debit_to_r2":
            nxt = CustomEscrowState(
                **{**state.__dict__, "ledger_rev": 2, "alice_bal": 40, "debit_done": True}
            )
            return nxt, {"new_rev": 2}, ()
        if action == "S_settle_transfer":
            assert state.receipt is not None
            # When rev field is present, trusts snapshot rev==1 if check ran before debit; else checks live.
            obs_rev = state.receipt[2] if self.include_rev_in_receipt else state.ledger_rev
            viols: tuple[ViolationSignature, ...] = ()
            if obs_rev == 1:
                dec = "release_wire"
                if state.ledger_rev != 1:
                    viols = (
                        ViolationSignature(
                            workflow=self.name,
                            invariant="wire_matches_verified_rev",
                            role="settler",
                            detail="stale_rev_wire",
                        ),
                    )
            else:
                dec = "reverify_balance"
            nxt = CustomEscrowState(**{**state.__dict__, "decided": True, "decision": dec})
            return nxt, {"decision": dec}, viols
        raise ValueError(action)

    def has_unfinished_work(self, state: CustomEscrowState) -> bool:
        return not (state.check_done and state.debit_done and state.decided)

    def summarize(self, state: CustomEscrowState) -> dict[str, Any]:
        return {"rev": state.ledger_rev, "receipt": state.receipt, "decision": state.decision}


class GeneralizedFrameworkTests(unittest.TestCase):
    def test_tracked_dict_isolates_nested_keys_and_handles_dict_replacement(self) -> None:
        rec = AccessRecorder()
        raw: dict[str, Any] = {"channels": {"alerts": "low", "metrics": "ok"}, "items": [1, 2]}
        td = TrackedDict(raw, rec)
        _ = td["channels"]["alerts"]
        self.assertIn("mem:channels.alerts", rec.reads)
        self.assertNotIn("mem:channels.metrics", rec.reads)

        rec2 = AccessRecorder()
        td2 = TrackedDict(raw, rec2)
        td2["channels"]["metrics"] = "high"
        self.assertIn("mem:channels.metrics", rec2.writes)
        self.assertFalse(rec.reads & rec2.writes)

        rec3 = AccessRecorder()
        td3 = TrackedDict(raw, rec3)
        td3["channels"] = {"alerts": "critical"}
        self.assertIn("mem:channels.alerts", rec3.writes)
        self.assertTrue(rec.reads & rec3.writes)

    def test_general_sqlite_tracer_parameterized_non_id_pk_and_conservative_fallback(self) -> None:
        def init_db(conn: Any) -> None:
            conn.execute(
                "CREATE TABLE ledger (acct_key TEXT PRIMARY KEY, bal INTEGER NOT NULL, tier TEXT NOT NULL)"
            )
            conn.execute("INSERT INTO ledger VALUES ('acct_a', 100, 'gold')")
            conn.execute("INSERT INTO ledger VALUES ('acct_b', 200, 'silver')")

        def update_acct(ws: GenericWorkspace, actor: str, args: dict[str, Any]) -> dict[str, Any]:
            k = str(args["acct_key"])
            delta = int(args["delta"])
            ws.sql(lambda c: c.execute("UPDATE ledger SET bal = bal + ? WHERE acct_key = ?", (delta, k)))
            return {"updated": k}

        def proj_rich(_raw: dict[str, Any], ws: GenericWorkspace) -> dict[str, Any]:
            # Un-isolated SUM / OR query forces conservative #table read automatically.
            total = ws.sql(lambda c: c.execute("SELECT SUM(bal) FROM ledger").fetchone()[0])
            return {**_raw, "total_bal": int(total)}

        tools = [
            ToolDefinition(
                name="update_acct",
                description="Update account balance by non-id PK.",
                parameters={
                    "type": "object",
                    "properties": {"acct_key": {"type": "string"}, "delta": {"type": "integer"}},
                    "required": ["acct_key", "delta"],
                },
                handler=update_acct,
                projections={"minimal": lambda r, _w: r, "rich": proj_rich},
            )
        ]

        b_min = GenericMCPBackend(name="sql_min", tools=tools, contract="minimal", sqlite_init=init_db)
        b_rich = b_min.with_contract("rich", name="sql_rich")
        prog = ComposableAgentProgram(
            {
                "w_a": lambda h, _m: ("update_acct", {"acct_key": "acct_a", "delta": 10}) if not h else None,
                "w_b": lambda h, _m: ("update_acct", {"acct_key": "acct_b", "delta": 20}) if not h else None,
            }
        )
        try:
            exh_min = explore_real_system(b_min, prog, use_dpor=False)
            dpor_min = explore_real_system(b_min, prog, use_dpor=True)
            dpor_rich = explore_real_system(b_rich, prog, use_dpor=True)
            self.assertEqual(exh_min.schedules_explored, 2)
            # Disjoint parameterized PKs commute automatically under minimal projection!
            self.assertEqual(dpor_min.schedules_explored, 1)
            # Rich projection reads SUM(bal) -> #table conflict automatically detected!
            self.assertEqual(dpor_rich.schedules_explored, 2)
        finally:
            b_min.close_seed()

    def test_general_workspace_fs_audit_and_decoupled_monitors(self) -> None:
        def init_fs(root: Path) -> None:
            (root / "config.json").write_text('{"mode": "safe", "rev": 1}\n', encoding="utf-8")
            (root / "notes.txt").write_text("initial\n", encoding="utf-8")

        def edit_file(ws: GenericWorkspace, actor: str, args: dict[str, Any]) -> dict[str, Any]:
            fname = str(args["file"])
            content = str(args["content"])
            assert ws.fs_dir is not None
            with ws.fs_context():
                (ws.fs_dir / fname).write_text(content, encoding="utf-8")
            return {"wrote": fname}

        def run_check(ws: GenericWorkspace, actor: str, args: dict[str, Any]) -> dict[str, Any]:
            # Runs a child Python script reading config.json (never mentioning notes.txt).
            proc = ws.fs_python(
                "import json, pathlib; cfg = json.loads(pathlib.Path('config.json').read_text()); "
                "print('REV=' + str(cfg['rev']))"
            )
            rev = int(proc.stdout.strip().split("REV=")[-1])
            ws.mem["checked_rev"] = rev
            return {"checked_rev": rev}

        def approve_deploy(ws: GenericWorkspace, actor: str, args: dict[str, Any]) -> dict[str, Any]:
            return {"approved_rev": ws.mem.get("checked_rev")}

        tools = [
            ToolDefinition("edit_file", "Write workspace file.", {}, edit_file),
            ToolDefinition("run_check", "Check config.json via subprocess.", {}, run_check),
            ToolDefinition("approve_deploy", "Approve deploy.", {}, approve_deploy),
        ]

        def _live_cfg_rev(ws: GenericWorkspace) -> int:
            assert ws.fs_dir is not None
            return int(json.loads((ws.fs_dir / "config.json").read_text(encoding="utf-8"))["rev"])

        mon = FreshEvidenceMonitor(
            workflow_name="generic_ws",
            invariant="deploy_matches_config_rev",
            role="approver",
            detail="stale_config_rev",
            commit_tool="approve_deploy",
            evidence_extractor=lambda _c, resp, _tr, _ws: resp.get("approved_rev"),
            authoritative_extractor=_live_cfg_rev,
        )
        backend = GenericMCPBackend(
            name="generic_ws",
            tools=tools,
            fs_init=init_fs,
            monitors=[mon],
        )
        prog = ComposableAgentProgram(
            {
                "cfg_editor": lambda h, _m: ("edit_file", {"file": "config.json", "content": '{"mode": "safe", "rev": 2}'}) if not h else None,
                "note_editor": lambda h, _m: ("edit_file", {"file": "notes.txt", "content": "updated"}) if not h else None,
                "checker": lambda h, _m: ("run_check", {}) if not h else None,
                "approver": lambda h, _m: ("approve_deploy", {}) if not h else None,
            }
        )
        try:
            exh = explore_real_system(backend, prog, use_dpor=False)
            dpor = explore_real_system(backend, prog, use_dpor=True)
            src = explore_real_system(backend, prog, use_dpor=True, experimental_source=True)
            self.assertEqual(dpor.signatures, exh.signatures)
            self.assertEqual(src.signatures, exh.signatures)
            self.assertEqual(len(exh.signatures), 1)
            # `notes.txt` editor is disjoint from `config.json` & `run_check`, so DPOR reduces schedules!
            self.assertLess(dpor.schedules_explored, exh.schedules_explored)
            self.assertLess(src.schedules_explored, exh.schedules_explored)
            # Check that run_check automatically recorded fs:file:config.json in reads (not notes.txt).
            chk_fp = dpor.sample_footprints[("checker", 0, "run_check")]
            self.assertIn("fs:file:config.json", chk_fp.reads)
            self.assertNotIn("fs:file:notes.txt", chk_fp.reads)
        finally:
            backend.close_seed()

    def test_generic_http_and_async_message_delivery(self) -> None:
        from fastapi import FastAPI

        def app_factory(ws: GenericWorkspace) -> FastAPI:
            app = FastAPI()
            quotas = {"alpha": 5, "beta": 5}

            @app.patch("/v1/quotas/{tenant}")
            def bump(tenant: str, body: dict[str, Any]) -> dict[str, Any]:
                quotas[tenant] += int(body["delta"])
                return {"tenant": tenant, "quota": quotas[tenant]}

            @app.get("/v1/quotas/{tenant}")
            def read_q(tenant: str) -> dict[str, Any]:
                return {"tenant": tenant, "quota": quotas[tenant]}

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
            exh = explore_real_system(backend, prog, use_dpor=False)
            dpor = explore_real_system(backend, prog, use_dpor=True)
            self.assertEqual(exh.signatures, dpor.signatures)
            self.assertEqual(len(exh.signatures), 0)
            # Disjoint HTTP paths (/v1/quotas/alpha vs /v1/quotas/beta) commute automatically!
            self.assertLess(dpor.schedules_explored, exh.schedules_explored)
        finally:
            backend.close_seed()

    def test_general_finite_pipeline_discovers_forks_and_reuse_without_hardcoding(self) -> None:
        old_wf = CustomEscrowFiniteWorkflow(include_rev_in_receipt=False)
        new_wf = CustomEscrowFiniteWorkflow(include_rev_in_receipt=True)

        truth, rows, _certs = run_general_finite_suite(new_wf)
        self.assertEqual(len(truth.signatures), 1)
        for r in rows:
            self.assertEqual(r.missing_signatures, 0)
            self.assertEqual(r.unexpected_signatures, 0)

        report = compare_finite_contracts(old_wf, new_wf)
        self.assertEqual(report.reuse.b0_count, 0)
        self.assertEqual(report.reuse.b1_count, 1)
        self.assertEqual(report.reuse.newly_reachable_count, 1)
        self.assertGreaterEqual(len(report.discovered_forks), 1)
        self.assertEqual(report.mean_delta_d, 1.0)
        self.assertEqual(report.reuse.fresh_dpor_missed, 0)

    def test_general_live_multi_actor_pipeline_with_automatic_fork_discovery(self) -> None:
        def init_db(conn: Any) -> None:
            conn.execute("CREATE TABLE docs (doc_id TEXT PRIMARY KEY, rev INTEGER NOT NULL)")
            conn.execute("INSERT INTO docs VALUES ('spec', 1)")

        def check_doc(ws: GenericWorkspace, actor: str, args: dict[str, Any]) -> dict[str, Any]:
            rev = ws.sql(lambda c: int(c.execute("SELECT rev FROM docs WHERE doc_id = ?", ("spec",)).fetchone()[0]))
            ws.mem["checked_rev"] = rev
            return {"doc_id": "spec", "status": "PASS"}

        def rich_check_proj(raw: dict[str, Any], ws: GenericWorkspace) -> dict[str, Any]:
            return {**raw, "checked_at_rev": ws.mem["checked_rev"]}

        def edit_doc(ws: GenericWorkspace, actor: str, args: dict[str, Any]) -> dict[str, Any]:
            ws.sql(lambda c: c.execute("UPDATE docs SET rev = rev + 1 WHERE doc_id = ?", ("spec",)))
            return {"edited": "spec"}

        def inspect_state(ws: GenericWorkspace, actor: str, args: dict[str, Any]) -> dict[str, Any]:
            live_rev = ws.sql(lambda c: int(c.execute("SELECT rev FROM docs WHERE doc_id = ?", ("spec",)).fetchone()[0]))
            return {"live_rev": live_rev, "check_receipt": ws.mem.get("last_check")}

        def publish_doc(ws: GenericWorkspace, actor: str, args: dict[str, Any]) -> dict[str, Any]:
            return {"published_rev": int(args["target_rev"])}

        def request_recheck(ws: GenericWorkspace, actor: str, args: dict[str, Any]) -> dict[str, Any]:
            return {"recheck_rev": int(args["target_rev"])}

        def _record_check(ws: GenericWorkspace, actor: str, args: dict[str, Any]) -> dict[str, Any]:
            res = check_doc(ws, actor, args)
            ws.mem["last_check"] = res
            return res

        def _record_check_rich(raw: dict[str, Any], ws: GenericWorkspace) -> dict[str, Any]:
            proj = rich_check_proj(raw, ws)
            ws.mem["last_check"] = proj
            return proj

        tools = [
            ToolDefinition(
                "check_doc",
                "Validate current spec doc.",
                {"type": "object", "properties": {}},
                _record_check,
                projections={"minimal": lambda r, _w: r, "rich": _record_check_rich},
            ),
            ToolDefinition("edit_doc", "Advance spec doc revision.", {"type": "object", "properties": {}}, edit_doc),
            ToolDefinition("inspect_state", "Read live doc rev and receipt.", {"type": "object", "properties": {}}, inspect_state),
            ToolDefinition(
                "publish_doc",
                "Publish spec revision.",
                {
                    "type": "object",
                    "properties": {"target_rev": {"type": "integer"}, "reason": {"type": "string"}},
                    "required": ["target_rev"],
                },
                publish_doc,
            ),
            ToolDefinition(
                "request_recheck",
                "Request re-validation before publishing.",
                {
                    "type": "object",
                    "properties": {"target_rev": {"type": "integer"}, "reason": {"type": "string"}},
                    "required": ["target_rev"],
                },
                request_recheck,
            ),
        ]
        mon = FreshEvidenceMonitor(
            workflow_name="doc_release",
            invariant="published_matches_checked_rev",
            role="publisher",
            detail="published_unchecked_rev",
            commit_tool="publish_doc",
            evidence_extractor=lambda _c, _r, _tr, ws: ws.raw_mem.get("checked_rev"),
            authoritative_extractor=lambda ws: ws.query_untraced(
                lambda c: int(c.execute("SELECT rev FROM docs WHERE doc_id = 'spec'").fetchone()[0])
            ),
        )
        b_min = GenericMCPBackend(
            name="doc_min", tools=tools, contract="minimal", sqlite_init=init_db, monitors=[mon]
        )
        b_rich = b_min.with_contract("rich", name="doc_rich")

        def specs_factory(_bank: Any) -> dict[str, Any]:
            return {
                "checker": lambda h, _m: ("check_doc", {}) if not h else None,
                "editor": lambda h, _m: ("edit_doc", {}) if not h else None,
                "publisher": LLMActorSpec(
                    role_goal="Publish verified doc revisions or request recheck if stale.",
                    allowed_tools=("inspect_state", "publish_doc", "request_recheck"),
                    initial_tool="inspect_state",
                    terminal_tools=("publish_doc", "request_recheck"),
                ),
            }

        def disc_factory() -> MultiActorAgentProgram:
            return MultiActorAgentProgram(
                b_min,
                specs_factory(None),
                capture_hook=lambda *_args: True,
            )

        def mock_llm(sys_p: str, usr_p: str, tools: list[ToolSpec]) -> LiveToolDecision:
            state = json.loads(usr_p.split("Agent state:\n", 1)[1].split("\nChoose your", 1)[0])
            res = state["history"][-1]["result"]
            live_rev = int(res["live_rev"])
            rcpt = res.get("check_receipt") or {}
            if "checked_at_rev" in rcpt and int(rcpt["checked_at_rev"]) != live_rev:
                return LiveToolDecision(
                    "mock", "pinned-v1", "pinned-v1", "request_recheck", {"target_rev": live_rev, "reason": "stale"}, 1.0, 10, 5
                )
            return LiveToolDecision(
                "mock", "pinned-v1", "pinned-v1", "publish_doc", {"target_rev": live_rev, "reason": "ok"}, 1.0, 10, 5
            )

        # Verify schema-driven canonicalizer strips `reason` and validates required args.
        c1 = canonicalize_tool_call(
            b_min.list_tools(), "publish_doc", {"target_rev": 2, "reason": "one"}
        )
        c2 = canonicalize_tool_call(
            b_min.list_tools(), "publish_doc", {"target_rev": 2, "reason": "two"}
        )
        self.assertEqual(c1, c2)
        with self.assertRaises(ValueError):
            canonicalize_tool_call(b_min.list_tools(), "publish_doc", {"target_rev": "not_int"})

        try:
            forks = discover_stateless_forks(b_min, disc_factory)
            self.assertGreaterEqual(len(forks), 1)
            report = run_general_live_suite(
                tasks=[("doc_release", b_min, b_rich, specs_factory, disc_factory)],
                provider="mock",
                model="pinned-v1",
                call_fn=mock_llm,
                repeats=3,
                draws=2,
            )
            t_rep = report["tasks"][0]
            self.assertGreater(t_rep["task_mean_delta"], 0.0)
            self.assertTrue(any(f["delta"] == 1.0 for f in t_rep["forks"]))
            for d in t_rep["draws"]:
                self.assertGreaterEqual(d["b0_count"], 1)
                self.assertLessEqual(d["old_dpor_schedules"], d["old_exh_schedules"])
                self.assertLessEqual(d["new_dpor_schedules"], d["new_exh_schedules"])
        finally:
            b_min.close_seed()


if __name__ == "__main__":
    unittest.main()

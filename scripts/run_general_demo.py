"""Run flow-agnostic DPOR, fork discovery, and reuse on arbitrary newly composed tasks."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from dpor_explorer.general_pipeline import compare_finite_contracts
from real_systems.generic_backend import (
    ComposableAgentProgram,
    FreshEvidenceMonitor,
    GenericMCPBackend,
    GenericWorkspace,
    ToolDefinition,
)
from real_systems.stateless_dpor import explore_real_system, replay_actor_recipes


def _build_sqlite_escrow_backend(contract: str) -> GenericMCPBackend:
    def init_db(conn: Any) -> None:
        conn.execute(
            "CREATE TABLE accounts (acct_id TEXT PRIMARY KEY, balance INTEGER NOT NULL, rev INTEGER NOT NULL)"
        )
        conn.execute("INSERT INTO accounts VALUES ('alice', 100, 1)")
        conn.execute("INSERT INTO accounts VALUES ('bob', 50, 1)")

    def debit(ws: GenericWorkspace, actor: str, args: dict[str, Any]) -> dict[str, Any]:
        acct = str(args["acct_id"])
        amt = int(args["amount"])

        def _op(conn: Any) -> dict[str, Any]:
            conn.execute(
                "UPDATE accounts SET balance = balance - ?, rev = rev + 1 WHERE acct_id = ?",
                (amt, acct),
            )
            row = conn.execute(
                "SELECT balance, rev FROM accounts WHERE acct_id = ?", (acct,)
            ).fetchone()
            return {"acct_id": acct, "balance": int(row[0]), "rev": int(row[1])}

        res = ws.sql(_op)
        ws.mem[f"last_rev_{acct}"] = res["rev"]
        return res

    def proj_rich(raw: dict[str, Any], ws: GenericWorkspace) -> dict[str, Any]:
        # Rich reply additionally reads total liquidity across ALL accounts!
        total = ws.sql(lambda c: c.execute("SELECT SUM(balance) FROM accounts").fetchone()[0])
        return {**raw, "total_liquidity": int(total)}

    def release_escrow(ws: GenericWorkspace, actor: str, args: dict[str, Any]) -> dict[str, Any]:
        observed_rev = args.get("expected_rev")
        live_rev = ws.sql(
            lambda c: c.execute("SELECT rev FROM accounts WHERE acct_id = ?", ("alice",)).fetchone()[0]
        )
        return {"released": True, "observed_rev": observed_rev, "live_rev": int(live_rev)}

    tools = [
        ToolDefinition(
            name="debit_account",
            description="Debit an account row by parameterized primary key.",
            parameters={
                "type": "object",
                "properties": {"acct_id": {"type": "string"}, "amount": {"type": "integer"}},
                "required": ["acct_id", "amount"],
            },
            handler=debit,
            projections={"minimal": lambda r, _w: r, "rich": proj_rich},
        ),
        ToolDefinition(
            name="release_escrow",
            description="Release escrow after checking account revision.",
            parameters={
                "type": "object",
                "properties": {"expected_rev": {"type": "integer"}},
            },
            handler=release_escrow,
        ),
    ]
    monitor = FreshEvidenceMonitor(
        workflow_name=f"generic_escrow:{contract}",
        invariant="escrow_matches_live_rev",
        role="escrow",
        detail="stale_account_rev",
        commit_tool="release_escrow",
        evidence_extractor=lambda _c, resp, _tr, _ws: resp.get("observed_rev"),
        authoritative_extractor=lambda ws: ws.query_untraced(
            lambda c: int(c.execute("SELECT rev FROM accounts WHERE acct_id = 'alice'").fetchone()[0])
        ),
        should_check=lambda _c, resp, _ws: resp.get("observed_rev") is not None,
    )
    return GenericMCPBackend(
        name=f"generic_escrow:{contract}",
        tools=tools,
        contract=contract,
        sqlite_init=init_db,
        monitors=[monitor],
    )


def main() -> None:
    for contract in ("minimal", "rich"):
        backend = _build_sqlite_escrow_backend(contract)
        prog = ComposableAgentProgram(
            {
                "alice_worker": lambda h, _m: ("debit_account", {"acct_id": "alice", "amount": 10}) if not h else None,
                "bob_worker": lambda h, _m: ("debit_account", {"acct_id": "bob", "amount": 5}) if not h else None,
            }
        )
        try:
            exh = explore_real_system(backend, prog, use_dpor=False)
            dpor = explore_real_system(backend, prog, use_dpor=True)
            src = explore_real_system(backend, prog, use_dpor=True, experimental_source=True)
            print(
                f"{backend.name:28} exh={exh.schedules_explored} "
                f"sleep={dpor.schedules_explored} source={src.schedules_explored} "
                f"sigs={len(exh.signatures)}"
            )
            assert exh.signatures == dpor.signatures == src.signatures
        finally:
            backend.close_seed()


if __name__ == "__main__":
    main()

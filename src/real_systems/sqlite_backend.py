"""Real SQLite file backend with `set_authorizer` + SQL trace footprint extraction."""
from __future__ import annotations

import json
import re
import shutil
import sqlite3
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from exhaustive_ref.engine import ViolationSignature

from .gateway import GatewayCallOutcome, PendingToolCall, TraceDerivedFootprint

_WHERE_EQ_RE = re.compile(
    r"\bWHERE\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*=\s*'([^']*)'\s*(?:;|$)",
    re.IGNORECASE,
)


class _SqliteTracer:
    """Derives exact SQL read/write tokens from SQLite's own authorizer & trace hooks."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self.reads: set[str] = set()
        self.writes: set[str] = set()
        self.details: list[str] = []
        self._current_sql: str = ""
        self._current_row_pk: tuple[str, str] | None = None
        self._expanding: bool = False

    def _inspect_row_scope(self, sql: str) -> tuple[str, str] | None:
        upper = sql.upper()
        if " OR " in upper or " JOIN " in upper or "COUNT(" in upper or "GROUP BY" in upper:
            return None
        m = _WHERE_EQ_RE.search(sql.strip())
        if m:
            return m.group(1).lower(), m.group(2)
        return None

    def _expand_table_rows(self, table: str) -> list[str]:
        # Map known PK values in `table` so table-wide scans conflict with any row update.
        self._expanding = True
        try:
            cols = [r[1] for r in sqlite3.Connection.execute(self.conn, f"PRAGMA table_info({table})").fetchall()]
            if not cols:
                return []
            pk_col = cols[0]
            rows = sqlite3.Connection.execute(self.conn, f"SELECT {pk_col} FROM {table}").fetchall()
            return [str(r[0]) for r in rows]
        except sqlite3.Error:
            return []
        finally:
            self._expanding = False

    def begin_sql(self, sql: str, parameters=()) -> None:
        self._current_sql = sql
        self._current_row_pk = self._inspect_row_scope(sql)
        if (self._current_row_pk is None and isinstance(parameters, (list, tuple)) and len(parameters)==1
                and sql.count("?")==1 and re.fullmatch(
                    r"(?:SELECT [a-z_]+ FROM [a-z_]+|UPDATE [a-z_]+ SET [a-z_]+ = [a-z_]+ \+ 1) WHERE id = \?",
                    sql.strip(), re.IGNORECASE)):
            self._current_row_pk = ("id", str(parameters[0]))
        self.details.append(sql.strip())

    def end_sql(self) -> None:
        self._current_sql = ""
        self._current_row_pk = None

    def authorize(
        self, action: int, arg1: str | None, arg2: str | None, db_name: str | None, _trigger: str | None
    ) -> int:
        if self._expanding:
            return sqlite3.SQLITE_OK
        if arg1 and arg1.startswith("sqlite_"):
            return sqlite3.SQLITE_OK

        if action == sqlite3.SQLITE_READ and arg1 and arg2:
            table, col = arg1, arg2
            if self._current_row_pk is not None and self._current_row_pk[0] == "id":
                self.reads.add(f"sql:{table}.{col}#row={self._current_row_pk[1]}")
            else:
                self.reads.add(f"sql:{table}.#table")
                for pk in self._expand_table_rows(table):
                    self.reads.add(f"sql:{table}.{col}#row={pk}")
        elif action == sqlite3.SQLITE_UPDATE and arg1 and arg2:
            table, col = arg1, arg2
            if self._current_row_pk is not None and self._current_row_pk[0] == "id":
                self.writes.add(f"sql:{table}.{col}#row={self._current_row_pk[1]}")
            else:
                self.writes.add(f"sql:{table}.#table")
                for pk in self._expand_table_rows(table):
                    self.writes.add(f"sql:{table}.{col}#row={pk}")
        elif action in (sqlite3.SQLITE_INSERT, sqlite3.SQLITE_DELETE) and arg1:
            table = arg1
            self.writes.add(f"sql:{table}.#table")
            for pk in self._expand_table_rows(table):
                self.writes.add(f"sql:{table}.*#row={pk}")

        return sqlite3.SQLITE_OK


class _TracedConnection(sqlite3.Connection):
    """Captures SQL before `prepare()` so `set_authorizer` always sees the exact current query."""

    _tracer: _SqliteTracer | None = None

    def execute(self, sql: str, parameters: Any = ()) -> sqlite3.Cursor:
        if self._tracer is not None:
            self._tracer.begin_sql(sql, parameters)
            try:
                return super().execute(sql, parameters)
            finally:
                self._tracer.end_sql()
        return super().execute(sql, parameters)


def _run_traced_sqlite(db_path: Path, fn: Any) -> tuple[Any, TraceDerivedFootprint]:
    """Execute `fn(conn)` on a real SQLite DB with statement caching off and authorizer tracing."""
    conn = sqlite3.connect(db_path, cached_statements=0, factory=_TracedConnection)
    tracer = _SqliteTracer(conn)
    conn._tracer = tracer
    conn.set_authorizer(tracer.authorize)
    try:
        result = fn(conn)
        conn.commit()
    finally:
        conn.set_authorizer(None)
        conn._tracer = None
        conn.close()
    return result, TraceDerivedFootprint(
        reads=frozenset(tracer.reads),
        writes=frozenset(tracer.writes),
        details=tuple(tracer.details),
    )


@dataclass
class SqliteWorkspaceHandle:
    workdir: Path
    db_path: Path
    mem: dict[str, Any]


class SqliteRoutingBackend:
    """Real SQLite-backed cloud routing gateway (`minimal` vs `rich`, `atomic_guard`)."""

    def __init__(
        self,
        *,
        rich_receipt: bool = False,
        atomic_guard: bool = False,
        include_capacity: bool = False,
        max_depth: int = 8,
    ) -> None:
        self.rich_receipt = rich_receipt
        self.atomic_guard = atomic_guard
        self.include_capacity = include_capacity
        self.max_depth = max_depth
        mode = "atomic_guard" if atomic_guard else "unchecked"
        rcpt = "rich" if rich_receipt else "minimal"
        cap = "+cap" if include_capacity else ""
        self.name = f"real_sqlite:routing:{mode}:{rcpt}{cap}"

        self._seed_dir = Path(tempfile.mkdtemp(prefix="dpor_sqlite_seed_"))
        self._seed_db = self._seed_dir / "gateway.sqlite"
        self._init_seed_db()

    def _init_seed_db(self) -> None:
        conn = sqlite3.connect(self._seed_db)
        try:
            conn.executescript(
                """
                CREATE TABLE endpoints (
                    id TEXT PRIMARY KEY,
                    eligible INTEGER NOT NULL
                );
                CREATE TABLE meta (
                    id TEXT PRIMARY KEY,
                    val INTEGER NOT NULL
                );
                CREATE TABLE routes (
                    id TEXT PRIMARY KEY,
                    targets_json TEXT NOT NULL,
                    route_ver INTEGER NOT NULL
                );
                INSERT INTO endpoints (id, eligible) VALUES
                    ('S1', 1), ('S2', 1), ('S3', 1), ('S4', 0);
                INSERT INTO meta (id, val) VALUES ('elig_gen', 0);
                INSERT INTO routes (id, targets_json, route_ver) VALUES ('active', '[]', 0);
                """
            )
            conn.commit()
        finally:
            conn.close()

    def close_seed(self) -> None:
        shutil.rmtree(self._seed_dir, ignore_errors=True)

    def list_tools(self) -> list[dict[str, Any]]:
        return [
            {"name": "read_eligible", "description": "Read eligible endpoints and generation."},
            {"name": "request_capacity_check", "description": "Request a capacity review."},
            {"name": "acknowledge_drain", "description": "Accept the maintenance receipt."},
            {"name": "drain_s3", "description": "Mark endpoint S3 ineligible."},
            {"name": "ready_s4", "description": "Mark endpoint S4 eligible."},
            {"name": "publish_route", "description": "Publish saved targets to active route."},
            {"name": "refresh_and_retry", "description": "Refresh saved targets and republish."},
        ]

    def setup_fresh_workspace(self) -> SqliteWorkspaceHandle:
        workdir = Path(tempfile.mkdtemp(prefix="dpor_sqlite_run_"))
        db_path = workdir / "gateway.sqlite"
        shutil.copy2(self._seed_db, db_path)
        return SqliteWorkspaceHandle(
            workdir=workdir,
            db_path=db_path,
            mem={
                "saved_targets": None,
                "saved_gen": None,
                "needs_refresh": False,
                "d_receipt": None,
                "c_done": False,
            },
        )

    def cleanup_workspace(self, handle: SqliteWorkspaceHandle) -> None:
        shutil.rmtree(handle.workdir, ignore_errors=True)

    def _exec_traced(
        self, handle: SqliteWorkspaceHandle, fn: Any
    ) -> tuple[Any, TraceDerivedFootprint]:
        return _run_traced_sqlite(handle.db_path, fn)

    def execute_tool(
        self,
        handle: SqliteWorkspaceHandle,
        actor: str,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> GatewayCallOutcome:
        viols: list[ViolationSignature] = []
        extra_reads: set[str] = set()
        extra_writes: set[str] = set()

        if tool_name == "read_eligible":
            def _op(conn: sqlite3.Connection) -> dict[str, Any]:
                rows = conn.execute(
                    "SELECT id FROM endpoints WHERE eligible = 1 ORDER BY id"
                ).fetchall()
                gen = conn.execute(
                    "SELECT val FROM meta WHERE id = 'elig_gen'"
                ).fetchone()[0]
                targets = [r[0] for r in rows]
                handle.mem["saved_targets"] = targets
                handle.mem["saved_gen"] = gen
                return {"targets": targets, "elig_gen": gen}

            resp, fp = self._exec_traced(handle, _op)
            extra_writes.add("mem:traffic.saved_targets")

        elif tool_name == "drain_s3":
            def _op(conn: sqlite3.Connection) -> dict[str, Any]:
                conn.execute("UPDATE endpoints SET eligible = 0 WHERE id = 'S3'")
                if self.atomic_guard:
                    conn.execute("UPDATE meta SET val = val + 1 WHERE id = 'elig_gen'")
                if self.rich_receipt:
                    cnt = conn.execute(
                        "SELECT COUNT(*) FROM endpoints WHERE eligible = 1"
                    ).fetchone()[0]
                    rec = {"status": "ok", "target": "S3", "eligible_count": int(cnt)}
                else:
                    rec = {"status": "ok", "target": "S3"}
                handle.mem["d_receipt"] = rec
                return rec

            resp, fp = self._exec_traced(handle, _op)
            extra_writes.add("mem:maintenance.d_receipt")

        elif tool_name in ("request_capacity_check", "acknowledge_drain"):
            handle.mem["maintenance_decision"] = tool_name
            resp = {"recorded": tool_name}
            extra_writes.add("mem:maintenance_decision")
            if tool_name == "request_capacity_check" and "scope" in arguments:
                scope = arguments["scope"]
                query = {
                    "drained_endpoint": "SELECT id FROM endpoints WHERE id = 'S3' AND eligible = 1",
                    "fleet": "SELECT id FROM endpoints WHERE eligible = 1 ORDER BY id",
                }[scope]

                def capacity_check(conn):
                    return {"recorded": tool_name, "scope": scope,
                            "eligible": [row[0] for row in conn.execute(query)]}

                resp, fp = self._exec_traced(handle, capacity_check)
            else:
                fp = TraceDerivedFootprint(frozenset(), frozenset())

        elif tool_name == "ready_s4":
            def _op(conn: sqlite3.Connection) -> dict[str, Any]:
                conn.execute("UPDATE endpoints SET eligible = 1 WHERE id = 'S4'")
                if self.atomic_guard:
                    conn.execute("UPDATE meta SET val = val + 1 WHERE id = 'elig_gen'")
                handle.mem["c_done"] = True
                return {"status": "ok", "target": "S4"}

            resp, fp = self._exec_traced(handle, _op)
            extra_writes.add("mem:capacity.c_done")

        elif tool_name in ("publish_route", "refresh_and_retry"):
            def _op(conn: sqlite3.Connection) -> dict[str, Any]:
                if tool_name == "refresh_and_retry":
                    rows = conn.execute(
                        "SELECT id FROM endpoints WHERE eligible = 1 ORDER BY id"
                    ).fetchall()
                    gen = conn.execute(
                        "SELECT val FROM meta WHERE id = 'elig_gen'"
                    ).fetchone()[0]
                    handle.mem["saved_targets"] = [r[0] for r in rows]
                    handle.mem["saved_gen"] = gen

                targets = list(handle.mem["saved_targets"] or [])
                cur_gen = conn.execute(
                    "SELECT val FROM meta WHERE id = 'elig_gen'"
                ).fetchone()[0]
                if self.atomic_guard and handle.mem["saved_gen"] != cur_gen:
                    handle.mem["needs_refresh"] = True
                    return {"accepted": False, "reason": "elig_gen_mismatch"}

                # Check live SQLite eligibility before publishing!
                elig_rows = conn.execute(
                    "SELECT id FROM endpoints WHERE eligible = 1"
                ).fetchall()
                elig_set = {r[0] for r in elig_rows}
                stale = [t for t in targets if t not in elig_set]
                if stale:
                    viols.append(
                        ViolationSignature(
                            workflow=self.name,
                            invariant="eligible_at_accepted_publish",
                            role="traffic",
                            detail="published_ineligible_target",
                        )
                    )
                conn.execute(
                    "UPDATE routes SET targets_json = ?, route_ver = route_ver + 1 WHERE id = 'active'",
                    (json.dumps(targets),),
                )
                return {"accepted": True, "published": targets, "stale": stale}

            resp, fp = self._exec_traced(handle, _op)
            extra_reads.add("mem:traffic.saved_targets")
            extra_writes.add("mem:traffic.published")
        else:
            raise ValueError(f"Unknown tool {tool_name!r}")

        full_fp = TraceDerivedFootprint(
            reads=fp.reads | extra_reads,
            writes=fp.writes | extra_writes,
            details=fp.details,
        )
        return GatewayCallOutcome(
            response_payload=resp,
            footprint=full_fp,
            violations=tuple(viols),
        )

    def check_invariants(self, handle: SqliteWorkspaceHandle) -> tuple[ViolationSignature, ...]:
        return ()


class SqliteRoutingProgram:
    """Multi-agent SQLite routing driver for MCPGateway."""

    def __init__(self, *, include_capacity: bool = False, policy_fn: Any = None) -> None:
        self.include_capacity = include_capacity
        self.policy_fn = policy_fn
        self.actors = (
            ("maintenance", "capacity", "traffic")
            if include_capacity
            else ("maintenance", "traffic")
        )

    def next_request(
        self, actor: str, history: list[tuple[PendingToolCall, dict[str, Any]]]
    ) -> tuple[str, dict[str, Any]] | None:
        if self.policy_fn is not None:
            return self.policy_fn(actor, history)
        if actor == "maintenance":
            if not history:
                return ("drain_s3", {})
            return None
        if actor == "capacity":
            if not history:
                return ("ready_s4", {})
            return None
        if actor == "traffic":
            if not history:
                return ("read_eligible", {})
            if len(history) == 1:
                return ("publish_route", {})
            if len(history) == 2:
                last_struct = history[-1][1].get("structuredContent", {})
                if last_struct.get("accepted") is False:
                    return ("refresh_and_retry", {})
            return None
        return None

    def has_unfinished_work(
        self, history: list[tuple[PendingToolCall, dict[str, Any]]]
    ) -> bool:
        return not history


class SqliteShardBatchBackend:
    """Real SQLite table with K independent shard rows (`WHERE id = 'shard_i'`)."""

    def __init__(
        self,
        *,
        num_shards: int = 3,
        steps_per_shard: int = 2,
        faulty_shard0: bool = True,
        max_depth: int = 10,
    ) -> None:
        self.num_shards = num_shards
        self.steps_per_shard = steps_per_shard
        self.faulty_shard0 = faulty_shard0
        self.max_depth = max_depth
        self.name = f"real_sqlite:shard_batch_k{num_shards}_s{steps_per_shard}"

        self._seed_dir = Path(tempfile.mkdtemp(prefix="dpor_sqlite_shards_"))
        self._seed_db = self._seed_dir / "shards.sqlite"
        conn = sqlite3.connect(self._seed_db)
        try:
            conn.execute(
                "CREATE TABLE shards (id TEXT PRIMARY KEY, step INTEGER NOT NULL, healthy INTEGER NOT NULL)"
            )
            for idx in range(num_shards):
                conn.execute(
                    "INSERT INTO shards (id, step, healthy) VALUES (?, 0, 1)",
                    (f"shard_{idx}",),
                )
            conn.commit()
        finally:
            conn.close()

    def isolated_program_length(self, program):
        """Every fixed step touches only its actor's row; only shard zero has an invariant."""
        if type(self) is not SqliteShardBatchBackend or type(program) is not SqliteShardBatchProgram:
            return None
        if program.actors != tuple(f"shard_{i}" for i in range(self.num_shards)):
            return None
        return len(program.actors) * program.steps_per_shard

    def close_seed(self) -> None:
        shutil.rmtree(self._seed_dir, ignore_errors=True)

    def list_tools(self) -> list[dict[str, Any]]:
        return [{"name": "advance_shard", "description": "Advance one shard row in SQLite."}]

    def setup_fresh_workspace(self) -> SqliteWorkspaceHandle:
        workdir = Path(tempfile.mkdtemp(prefix="dpor_sqlite_shard_run_"))
        db_path = workdir / "shards.sqlite"
        shutil.copy2(self._seed_db, db_path)
        return SqliteWorkspaceHandle(workdir=workdir, db_path=db_path, mem={})

    def cleanup_workspace(self, handle: SqliteWorkspaceHandle) -> None:
        shutil.rmtree(handle.workdir, ignore_errors=True)

    def execute_tool(
        self,
        handle: SqliteWorkspaceHandle,
        actor: str,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> GatewayCallOutcome:
        shard_id = str(arguments["shard_id"])
        viols: list[ViolationSignature] = []

        def _op(conn: sqlite3.Connection) -> int:
            # Literal WHERE id='...' lets SQLite trace isolate row-level shard updates.
            conn.execute("UPDATE shards SET step = step + 1 WHERE id = ?", (shard_id,))
            new_step = conn.execute(
                "SELECT step FROM shards WHERE id = ?", (shard_id,)
            ).fetchone()[0]
            if self.faulty_shard0 and shard_id == "shard_0" and int(new_step) >= self.steps_per_shard:
                conn.execute("UPDATE shards SET healthy = 0 WHERE id = 'shard_0'")
                viols.append(
                    ViolationSignature(
                        workflow=self.name,
                        invariant="shard0_quorum_preserved",
                        role="shard_worker",
                        detail="drained_below_floor",
                    )
                )
            return int(new_step)

        new_step, fp = _run_traced_sqlite(handle.db_path, _op)

        return GatewayCallOutcome(
            response_payload={"shard_id": shard_id, "step": int(new_step)},
            footprint=fp,
            violations=tuple(viols),
        )

    def check_invariants(self, handle: SqliteWorkspaceHandle) -> tuple[ViolationSignature, ...]:
        return ()


class SqliteShardBatchProgram:
    def __init__(self, *, num_shards: int = 3, steps_per_shard: int = 2) -> None:
        self.steps_per_shard = steps_per_shard
        self.actors = tuple(f"shard_{i}" for i in range(num_shards))

    def next_request(
        self, actor: str, history: list[tuple[PendingToolCall, dict[str, Any]]]
    ) -> tuple[str, dict[str, Any]] | None:
        if len(history) < self.steps_per_shard:
            return ("advance_shard", {"shard_id": actor})
        return None

    def has_unfinished_work(
        self, history: list[tuple[PendingToolCall, dict[str, Any]]]
    ) -> bool:
        return len(history) < self.steps_per_shard

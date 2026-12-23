"""Generic, domain-agnostic MCP backend, reply projections, and decoupled monitors.

Allows defining arbitrary concurrent multi-agent systems backed by any mix of
SQLite databases, filesystem/Git directories, ASGI HTTP apps, tracked memory,
and async message queues—with automatic trace footprint extraction and zero
hardcoded per-scenario branching inside tools or monitors.
"""
from __future__ import annotations

import copy
import os
import shutil
import sqlite3
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Protocol, Sequence

from exhaustive_ref.engine import ViolationSignature

from .gateway import GatewayCallOutcome, PendingToolCall, TraceDerivedFootprint
from .tracing import (
    AccessRecorder,
    GeneralHttpTracer,
    TrackedDict,
    WorkspaceTracer,
    run_traced_sqlite,
    unwrap_tracked,
)


class InvariantMonitor(Protocol):
    """Safety property checked independently of tool business logic."""

    def check_step(
        self,
        handle: Any,
        call: PendingToolCall,
        outcome: GatewayCallOutcome,
        trace: list[dict[str, Any]],
    ) -> tuple[ViolationSignature, ...]: ...

    def check_terminal(
        self,
        handle: Any,
        trace: list[dict[str, Any]],
        unfinished: bool,
    ) -> tuple[ViolationSignature, ...]: ...


@dataclass
class StatePredicateMonitor:
    """Evaluates an arbitrary state predicate after every step or at terminal state."""

    workflow_name: str
    invariant: str
    role: str
    detail: str
    predicate: Callable[[Any], bool]
    check_at: str = "step"  # "step" | "terminal" | "both"

    def _evaluate(self, handle: Any) -> tuple[ViolationSignature, ...]:
        if self.predicate(handle):
            return ()
        return (
            ViolationSignature(
                workflow=self.workflow_name,
                invariant=self.invariant,
                role=self.role,
                detail=self.detail,
            ),
        )

    def check_step(
        self,
        handle: Any,
        call: PendingToolCall,
        outcome: GatewayCallOutcome,
        trace: list[dict[str, Any]],
    ) -> tuple[ViolationSignature, ...]:
        if self.check_at in ("step", "both"):
            return self._evaluate(handle)
        return ()

    def check_terminal(
        self,
        handle: Any,
        trace: list[dict[str, Any]],
        unfinished: bool,
    ) -> tuple[ViolationSignature, ...]:
        if self.check_at in ("terminal", "both"):
            return self._evaluate(handle)
        return ()


@dataclass
class TracePredicateMonitor:
    """Evaluates an arbitrary property over `(handle, trace)` history."""

    workflow_name: str
    invariant: str
    role: str
    detail: str
    predicate: Callable[[Any, list[dict[str, Any]]], bool]
    check_at: str = "step"  # "step" | "terminal" | "both"

    def check_step(
        self,
        handle: Any,
        call: PendingToolCall,
        outcome: GatewayCallOutcome,
        trace: list[dict[str, Any]],
    ) -> tuple[ViolationSignature, ...]:
        if self.check_at in ("step", "both") and not self.predicate(handle, trace):
            return (ViolationSignature(self.workflow_name, self.invariant, self.role, self.detail),)
        return ()

    def check_terminal(
        self,
        handle: Any,
        trace: list[dict[str, Any]],
        unfinished: bool,
    ) -> tuple[ViolationSignature, ...]:
        if self.check_at in ("terminal", "both") and not self.predicate(handle, trace):
            return (ViolationSignature(self.workflow_name, self.invariant, self.role, self.detail),)
        return ()


@dataclass
class FreshEvidenceMonitor:
    """Generic stale-evidence check: ensures committed evidence matches live authority."""

    workflow_name: str
    invariant: str
    role: str
    detail: str
    commit_tool: str
    evidence_extractor: Callable[[PendingToolCall, dict[str, Any], list[dict[str, Any]], Any], Any]
    authoritative_extractor: Callable[[Any], Any]
    should_check: Callable[[PendingToolCall, dict[str, Any], Any], bool] | None = None

    def check_step(
        self,
        handle: Any,
        call: PendingToolCall,
        outcome: GatewayCallOutcome,
        trace: list[dict[str, Any]],
    ) -> tuple[ViolationSignature, ...]:
        if call.tool_name != self.commit_tool:
            return ()
        if self.should_check is not None and not self.should_check(call, outcome.response_payload, handle):
            return ()
        observed = self.evidence_extractor(call, outcome.response_payload, trace, handle)
        actual = self.authoritative_extractor(handle)
        if observed != actual:
            return (
                ViolationSignature(
                    workflow=self.workflow_name,
                    invariant=self.invariant,
                    role=self.role or call.actor,
                    detail=self.detail,
                ),
            )
        return ()

    def check_terminal(
        self,
        handle: Any,
        trace: list[dict[str, Any]],
        unfinished: bool,
    ) -> tuple[ViolationSignature, ...]:
        return ()


class GenericWorkspace:
    """Isolated per-run workspace unifying SQLite, filesystem, ASGI HTTP, and tracked memory."""

    def __init__(
        self,
        *,
        workdir: Path,
        db_path: Path | None = None,
        fs_dir: Path | None = None,
        initial_mem: dict[str, Any] | None = None,
        http_client: Any = None,
    ) -> None:
        self.workdir = workdir
        self.db_path = db_path
        self.fs_dir = fs_dir
        self.raw_mem: dict[str, Any] = copy.deepcopy(initial_mem or {})
        self._recorder: AccessRecorder = AccessRecorder()
        self._ws_tracer: WorkspaceTracer | None = None
        self._http_client = http_client
        self.http: GeneralHttpTracer | None = (
            GeneralHttpTracer(http_client, self._recorder) if http_client is not None else None
        )
        self.mem: TrackedDict = TrackedDict(self.raw_mem, self._recorder, prefix="mem:")
        self._outbox: list[tuple[str, dict[str, Any]]] = []

    def begin_traced_call(self) -> None:
        self._recorder = AccessRecorder()
        self.mem = TrackedDict(self.raw_mem, self._recorder, prefix="mem:")
        if self._http_client is not None:
            self.http = GeneralHttpTracer(self._http_client, self._recorder)
        self._ws_tracer = (
            WorkspaceTracer(self.fs_dir, self._recorder) if self.fs_dir is not None else None
        )

    def end_traced_call(self) -> TraceDerivedFootprint:
        if self._ws_tracer is not None:
            return self._ws_tracer.finalize()
        return self._recorder.to_footprint()

    def sql(self, fn: Callable[[sqlite3.Connection], Any]) -> Any:
        """Execute traced SQL against `self.db_path` and merge all footprint channels."""
        if self.db_path is None:
            raise RuntimeError("No SQLite database configured in GenericWorkspace")
        res, fp = run_traced_sqlite(self.db_path, fn)
        self._recorder.merge_footprint(fp)
        return res

    def query_untraced(self, fn: Callable[[sqlite3.Connection], Any]) -> Any:
        """Read-only helper for monitors (does not pollute tool footprint)."""
        if self.db_path is None:
            raise RuntimeError("No SQLite database configured in GenericWorkspace")
        conn = sqlite3.connect(self.db_path)
        try:
            return fn(conn)
        finally:
            conn.close()

    def fs_context(self) -> Any:
        """Context manager tracing Python file opens/listdirs inside `self.fs_dir`."""
        if self._ws_tracer is None:
            raise RuntimeError("No filesystem directory configured in GenericWorkspace")
        return self._ws_tracer.capture_python_io()

    def fs_python(
        self,
        code: str,
        *,
        args: tuple[str, ...] = (),
        env_extra: dict[str, str] | None = None,
    ) -> Any:
        """Run a Python subprocess in `self.fs_dir` while auditing all workspace file reads."""
        if self._ws_tracer is None:
            raise RuntimeError("No filesystem directory configured in GenericWorkspace")
        return self._ws_tracer.run_python_script(code, args=args, env_extra=env_extra)

    def mark_opaque_fs(self) -> None:
        if self._ws_tracer is not None:
            self._ws_tracer.mark_opaque_read()
            self._ws_tracer.mark_opaque_write()

    def git(self, *args: str, env_extra: dict[str, str] | None = None) -> str:
        """Run a deterministic git command in `self.fs_dir` with automatic ref/file read tracking."""
        if self.fs_dir is None:
            raise RuntimeError("No filesystem directory configured in GenericWorkspace")
        sub = args[0] if args else ""
        if sub in ("rev-parse", "log", "diff", "show", "status"):
            self._recorder.record_read("git:ref:HEAD_SHA")
            self._recorder.record_read("git:ref:HEAD_SYM")
            if sub in ("diff", "status", "log", "show"):
                self._recorder.record_read("fs:workspace:#all")
                self._recorder.record_glob("fs:file:*")
        elif sub in ("commit", "merge", "rebase"):
            self._recorder.record_read("git:ref:HEAD_SHA")
            self._recorder.record_read("git:ref:HEAD_SYM")
            self._recorder.record_read("fs:workspace:#all")
            self._recorder.record_glob("fs:file:*")
        default_env = {
            "GIT_AUTHOR_NAME": "DPORAgent",
            "GIT_AUTHOR_EMAIL": "agent@dpor.local",
            "GIT_COMMITTER_NAME": "DPORAgent",
            "GIT_COMMITTER_EMAIL": "agent@dpor.local",
            "GIT_AUTHOR_DATE": "2026-12-08T00:00:00Z",
            "GIT_COMMITTER_DATE": "2026-12-08T00:00:00Z",
        }
        env = {**os.environ, **default_env, **(env_extra or {})}
        res = subprocess.run(
            ["git", "-C", str(self.fs_dir), *args],
            capture_output=True,
            text=True,
            env=env,
            stdin=subprocess.DEVNULL,
            check=True,
        )
        return res.stdout.strip()

    def send_message(self, recipient: str, payload: dict[str, Any]) -> None:
        """Queue an asynchronous message to `recipient` for independent gateway delivery."""
        self._outbox.append((recipient, dict(payload)))
        self._recorder.record_delivery(recipient, dict(payload))

    def drain_outbox(self) -> list[tuple[str, dict[str, Any]]]:
        msgs = list(self._outbox)
        self._outbox.clear()
        return msgs


@dataclass(frozen=True)
class ToolDefinition:
    """Declarative MCP tool with unified execution logic and optional contract projections."""

    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[[GenericWorkspace, str, dict[str, Any]], dict[str, Any]]
    projections: dict[str, Callable[[dict[str, Any], GenericWorkspace], dict[str, Any]]] = field(
        default_factory=dict
    )
    non_semantic_fields: tuple[str, ...] = ("reason", "rationale", "explanation")
    set_fields: tuple[str, ...] = ()
    return_schema: dict[str, Any] = field(default_factory=lambda: {"type": "object"})
    is_instrumented: bool = True
    lock_group: str | None = None


class GenericMCPBackend:
    """Reusable BackendAdapter running arbitrary tools over SQLite, FS/Git, HTTP, and tracked mem."""

    def __init__(
        self,
        *,
        name: str,
        tools: Sequence[ToolDefinition],
        contract: str = "default",
        max_depth: int = 12,
        initial_mem: dict[str, Any] | None = None,
        sqlite_init: Callable[[sqlite3.Connection], None] | None = None,
        fs_init: Callable[[Path], None] | None = None,
        http_app_factory: Callable[[GenericWorkspace], Any] | None = None,
        monitors: Sequence[InvariantMonitor] = (),
    ) -> None:
        self.name = name
        self.contract = contract
        self.max_depth = max_depth
        self._tools = {t.name: t for t in tools}
        self._tool_order = tuple(t.name for t in tools)
        self._initial_mem = copy.deepcopy(initial_mem or {})
        self._sqlite_init = sqlite_init
        self._fs_init = fs_init
        self._http_app_factory = http_app_factory
        self.monitors = tuple(monitors)
        self._monitors = self.monitors

        self._seed_dir = Path(tempfile.mkdtemp(prefix="dpor_generic_seed_"))
        self._seed_db: Path | None = None
        self._seed_fs: Path | None = None
        if sqlite_init is not None:
            self._seed_db = self._seed_dir / "state.sqlite"
            conn = sqlite3.connect(self._seed_db)
            try:
                sqlite_init(conn)
                conn.commit()
            finally:
                conn.close()
        if fs_init is not None:
            self._seed_fs = self._seed_dir / "workspace"
            self._seed_fs.mkdir(parents=True, exist_ok=True)
            fs_init(self._seed_fs)

    def close_seed(self) -> None:
        shutil.rmtree(self._seed_dir, ignore_errors=True)

    def with_contract(self, contract: str, *, name: str | None = None) -> "GenericMCPBackend":
        """Create a paired backend instance varying only the reply projection contract."""
        return GenericMCPBackend(
            name=name or f"{self.name}:{contract}",
            tools=[self._tools[t] for t in self._tool_order],
            contract=contract,
            max_depth=self.max_depth,
            initial_mem=self._initial_mem,
            sqlite_init=self._sqlite_init,
            fs_init=self._fs_init,
            http_app_factory=self._http_app_factory,
            monitors=self._monitors,
        )

    def list_tools(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for tname in self._tool_order:
            t = self._tools[tname]
            schema_copy = copy.deepcopy(t.parameters) if t.parameters else {
                "type": "object",
                "additionalProperties": True,
            }
            out.append(
                {
                    "name": t.name,
                    "description": t.description,
                    "parameters": schema_copy,
                    "inputSchema": copy.deepcopy(schema_copy),
                    "return_schema": copy.deepcopy(t.return_schema),
                    "x_dpor": {
                        "non_semantic_fields": list(t.non_semantic_fields),
                        "set_fields": list(t.set_fields),
                    },
                }
            )
        return out

    def lock_group_for(self, tool_name: str, _args: dict[str, Any]) -> str | None:
        tool = self._tools.get(tool_name)
        return tool.lock_group if tool is not None else None

    def setup_fresh_workspace(self) -> GenericWorkspace:
        workdir = Path(tempfile.mkdtemp(prefix="dpor_generic_run_"))
        db_path: Path | None = None
        fs_dir: Path | None = None
        if self._seed_db is not None:
            db_path = workdir / "state.sqlite"
            shutil.copy2(self._seed_db, db_path)
        if self._seed_fs is not None:
            fs_dir = workdir / "workspace"
            shutil.copytree(self._seed_fs, fs_dir)

        ws = GenericWorkspace(
            workdir=workdir,
            db_path=db_path,
            fs_dir=fs_dir,
            initial_mem=self._initial_mem,
        )
        if self._http_app_factory is not None:
            from fastapi.testclient import TestClient

            app = self._http_app_factory(ws)
            client = TestClient(app)
            ws._http_client = client
            ws.http = GeneralHttpTracer(client, ws._recorder)
        return ws

    def cleanup_workspace(self, handle: GenericWorkspace) -> None:
        if handle._http_client is not None:
            handle._http_client.close()
        shutil.rmtree(handle.workdir, ignore_errors=True)

    def execute_tool(
        self,
        handle: GenericWorkspace,
        actor: str,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> GatewayCallOutcome:
        if tool_name not in self._tools:
            raise ValueError(f"Unknown tool {tool_name!r}")
        tool = self._tools[tool_name]
        handle.begin_traced_call()
        if not tool.is_instrumented:
            handle._recorder.mark_uninstrumented()
        raw_resp = unwrap_tracked(tool.handler(handle, actor, dict(arguments)))
        if self.contract in tool.projections:
            resp = unwrap_tracked(tool.projections[self.contract](dict(raw_resp), handle))
        else:
            resp = raw_resp
        fp = handle.end_traced_call()
        return GatewayCallOutcome(response_payload=resp, footprint=fp, violations=())

    def export_state(self, handle: GenericWorkspace) -> dict[str, Any]:
        """Copy of tracked memory for staged monitors. SQL, file and HTTP state is not included."""
        return copy.deepcopy(handle.raw_mem)

    invariant_reads: frozenset[str] = frozenset()  # what check_invariants reads; it checks nothing

    def check_invariants(self, handle: GenericWorkspace) -> tuple[ViolationSignature, ...]:
        # Step/terminal monitors execute via MCPGateway(monitors=...) or attached monitors.
        return ()


class ComposableAgentProgram:
    """Declarative RealAgentProgram composed from independent per-actor policies."""

    def __init__(
        self,
        policies: dict[
            str,
            Callable[
                [list[tuple[PendingToolCall, dict[str, Any]]], list[dict[str, Any]]],
                tuple[str, dict[str, Any]] | None,
            ],
        ],
        *,
        unfinished_check: Callable[
            [str, list[tuple[PendingToolCall, dict[str, Any]]], list[dict[str, Any]]],
            bool,
        ]
        | None = None,
    ) -> None:
        self.actors = tuple(policies.keys())
        self._policies = dict(policies)
        self._unfinished_check = unfinished_check

    def next_request(
        self, actor: str, history: list[tuple[PendingToolCall, dict[str, Any]]]
    ) -> tuple[str, dict[str, Any]] | None:
        return self._policies[actor](history, [])

    def next_request_with_messages(
        self,
        actor: str,
        history: list[tuple[PendingToolCall, dict[str, Any]]],
        delivered_messages: list[dict[str, Any]],
    ) -> tuple[str, dict[str, Any]] | None:
        return self._policies[actor](history, delivered_messages)

    def has_unfinished_work(
        self, history: list[tuple[PendingToolCall, dict[str, Any]]]
    ) -> bool:
        return not history

    def has_unfinished_work_for_actor(
        self,
        actor: str,
        history: list[tuple[PendingToolCall, dict[str, Any]]],
        delivered_messages: list[dict[str, Any]],
    ) -> bool:
        if self._unfinished_check is not None:
            return self._unfinished_check(actor, history, delivered_messages)
        return not history

    def has_unfinished_work_with_messages(
        self,
        history: list[tuple[PendingToolCall, dict[str, Any]]],
        delivered_messages: list[dict[str, Any]],
    ) -> bool:
        if self._unfinished_check is not None:
            return self._unfinished_check("", history, delivered_messages)
        return not history

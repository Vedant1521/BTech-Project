"""MCP JSON-RPC 2.0 & HTTP tool gateway interposing real-system tool calls.

Each agent submits JSON-RPC `tools/call` requests to the gateway. Instead of
running asynchronously without scheduler control, the gateway pauses each call
at a scheduling boundary (`PendingToolCall`), dispatches one chosen call at a
time onto the real backend (Git repo, SQLite DB, HTTP/K8s API), records the
trace-derived read/write footprint emitted by the backend tracer, checks safety
invariants, and delivers the JSON-RPC response back to the caller.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Protocol, Sequence

from checkpoint_replay.snapshot import canonical_request_bytes

from exhaustive_ref.engine import ViolationSignature


@dataclass(frozen=True)
class TraceDerivedFootprint:
    """Read/write/glob/guard/monitor/delivery sets automatically observed from execution."""

    reads: frozenset[str]
    writes: frozenset[str]
    details: tuple[str, ...] = ()
    globs: frozenset[str] = frozenset()
    guard_reads: frozenset[str] = frozenset()
    monitor_reads: frozenset[str] = frozenset()
    coarse_reads: frozenset[str] = frozenset()
    coarse_writes: frozenset[str] = frozenset()
    algebraic_ops: tuple[tuple[str, str, Any], ...] = ()
    deliveries: tuple[tuple[str, Any], ...] = ()
    instrumented: bool = True


@dataclass(frozen=True)
class GatewayCallOutcome:
    """Result and trace footprint produced by dispatching one real MCP tool call."""

    response_payload: dict[str, Any]
    footprint: TraceDerivedFootprint
    violations: tuple[ViolationSignature, ...] = ()


@dataclass(frozen=True)
class PendingToolCall:
    """One interposed `tools/call` request waiting at a scheduling point."""

    call_id: str
    actor: str
    step_index: int
    tool_name: str
    arguments: dict[str, Any]

    @property
    def call_key(self) -> tuple[str, int, str]:
        return (self.actor, self.step_index, self.tool_name)

    @property
    def args_digest(self) -> str:
        return hashlib.sha256(canonical_request_bytes(self.arguments)).hexdigest()[:12]

    @property
    def full_call_key(self) -> tuple[str, int, str, str]:
        return (self.actor, self.step_index, self.tool_name, self.args_digest)


class BackendAdapter(Protocol):
    """Real external backend (Git, SQLite, HTTP K8s) plugged behind MCPGateway."""

    name: str
    max_depth: int

    def list_tools(self) -> list[dict[str, Any]]:
        """Return MCP `tools/list` schema descriptors."""

    def setup_fresh_workspace(self) -> Any:
        """Create/restore a fresh isolated snapshot on disk and return its handle."""

    def cleanup_workspace(self, handle: Any) -> None:
        """Clean up temporary filesystem/process resources for a workspace."""

    def execute_tool(
        self,
        handle: Any,
        actor: str,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> GatewayCallOutcome:
        """Execute one real tool call and return response + trace-derived footprint."""

    def check_invariants(self, handle: Any) -> tuple[ViolationSignature, ...]:
        """Optional backend-level post-step consistency check."""


class RealAgentProgram(Protocol):
    """Driver modeling multiple independent agents submitting MCP `tools/call` requests."""

    actors: tuple[str, ...]

    def next_request(
        self,
        actor: str,
        history: list[tuple[PendingToolCall, dict[str, Any]]],
    ) -> tuple[str, dict[str, Any]] | None:
        """Return `(tool_name, arguments)` for `actor`'s next step, or None if done."""

    def has_unfinished_work(
        self, history: list[tuple[PendingToolCall, dict[str, Any]]]
    ) -> bool:
        """Return True if obligations remain unfinished when no pending calls exist."""


class MCPGateway:
    """Stateful JSON-RPC 2.0 MCP proxy controlling scheduling over one live workspace."""

    def __init__(
        self,
        backend: BackendAdapter,
        agent_program: RealAgentProgram,
        *,
        monitors: Sequence[Any] = (),
    ) -> None:
        self.backend = backend
        self.agent_program = agent_program
        backend_monitors = tuple(getattr(backend, "monitors", ()))
        self._monitors = backend_monitors + tuple(m for m in monitors if m not in backend_monitors)
        self.handle: Any = backend.setup_fresh_workspace()
        self._closed = False
        self._actor_step_counts: dict[str, int] = {a: 0 for a in agent_program.actors}
        self._actor_histories: dict[str, list[tuple[PendingToolCall, dict[str, Any]]]] = {
            a: [] for a in agent_program.actors
        }
        self._inboxes: dict[str, list[dict[str, Any]]] = {a: [] for a in agent_program.actors}
        self._delivered: dict[str, list[dict[str, Any]]] = {a: [] for a in agent_program.actors}
        self._trace_records: list[dict[str, Any]] = []
        self._pending: dict[str, PendingToolCall] = {}
        self._seq = 0
        try:
            self._refresh_pending()
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        if not self._closed:
            self.backend.cleanup_workspace(self.handle)
            self._closed = True

    def enqueue_message(self, recipient: str, payload: dict[str, Any]) -> None:
        """Queue an asynchronous message for delivery to `recipient`."""
        self._inboxes.setdefault(recipient, []).append(dict(payload))

    def delivered_messages(self, actor: str) -> list[dict[str, Any]]:
        """Return delivered asynchronous payloads observed by `actor`."""
        return list(self._delivered.get(actor, ()))

    def _refresh_pending(self) -> None:
        """Collect any ready MCP `tools/call` or async message-delivery submissions."""
        active_actors = {p.actor for p in self._pending.values()}
        for recipient, msgs in self._inboxes.items():
            transport_actor = f"transport:{recipient}"
            if msgs and transport_actor not in active_actors:
                self._seq += 1
                call_id = f"deliver_{self._seq}_{recipient}"
                step_idx = self._actor_step_counts.get(transport_actor, 0)
                self._pending[call_id] = PendingToolCall(
                    call_id=call_id,
                    actor=transport_actor,
                    step_index=step_idx,
                    tool_name="__deliver__",
                    arguments={"recipient": recipient, "payload": dict(msgs[0])},
                )
        for actor in self.agent_program.actors:
            if actor in active_actors:
                continue
            hist = list(self._actor_histories[actor])
            if hasattr(self.agent_program, "next_request_with_messages"):
                req = self.agent_program.next_request_with_messages(
                    actor, hist, self.delivered_messages(actor)
                )
            else:
                req = self.agent_program.next_request(actor, hist)
            if req is None:
                continue
            tool_name, args = req
            self._seq += 1
            call_id = f"call_{self._seq}_{actor}"
            rpc_req = {
                "jsonrpc": "2.0",
                "id": call_id,
                "method": "tools/call",
                "params": {
                    "name": tool_name,
                    "arguments": args,
                    "_meta": {"actor": actor, "step_index": self._actor_step_counts[actor]},
                },
            }
            self.submit_jsonrpc(rpc_req)

    def submit_jsonrpc(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Handle standard MCP JSON-RPC requests (`tools/list`, `tools/call`)."""
        method = payload.get("method")
        req_id = payload.get("id")
        if method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"tools": self.backend.list_tools()},
            }
        if method == "tools/call":
            params = payload.get("params", {})
            meta = params.get("_meta", {})
            actor = str(meta.get("actor", "unknown"))
            step_idx = int(meta.get("step_index", self._actor_step_counts.get(actor, 0)))
            call_id = str(req_id)
            pending = PendingToolCall(
                call_id=call_id,
                actor=actor,
                step_index=step_idx,
                tool_name=str(params["name"]),
                arguments=dict(params.get("arguments", {})),
            )
            self._pending[call_id] = pending
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"status": "paused_at_scheduling_point", "call_id": call_id},
            }
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }

    def list_pending_calls(self) -> list[PendingToolCall]:
        """Return currently enabled tool calls sorted deterministically."""
        return sorted(self._pending.values(), key=lambda c: (c.actor, c.step_index, c.tool_name))

    def dispatch_call(self, call_id: str) -> tuple[PendingToolCall, GatewayCallOutcome]:
        """Execute one interposed MCP tool call on the real backend and return JSON-RPC output."""
        call = self._pending.pop(call_id)
        is_delivery = call.tool_name == "__deliver__"
        try:
            if is_delivery:
                recipient = str(call.arguments["recipient"])
                delivered = self._inboxes[recipient].pop(0)
                self._delivered.setdefault(recipient, []).append(delivered)
                outcome = GatewayCallOutcome(
                    response_payload={"delivered": delivered, "recipient": recipient},
                    footprint=TraceDerivedFootprint(
                        reads=frozenset({f"transport:inbox:{recipient}"}),
                        writes=frozenset(
                            {f"transport:inbox:{recipient}", f"transport:delivered:{recipient}"}
                        ),
                        details=(f"deliver->{recipient}",),
                        deliveries=((recipient, delivered),),
                    ),
                    violations=(),
                )
                post_viols: tuple[ViolationSignature, ...] = ()
            else:
                outcome = self.backend.execute_tool(
                    self.handle, call.actor, call.tool_name, call.arguments
                )
                if hasattr(self.handle, "drain_outbox"):
                    out_msgs = self.handle.drain_outbox()
                    extra_w: set[str] = set()
                    extra_deliv: list[tuple[str, Any]] = []
                    for rec_actor, msg_payload in out_msgs:
                        self.enqueue_message(rec_actor, msg_payload)
                        extra_w.add(f"transport:inbox:{rec_actor}")
                        extra_deliv.append((rec_actor, msg_payload))
                    if extra_w:
                        fp = outcome.footprint
                        outcome = GatewayCallOutcome(
                            response_payload=outcome.response_payload,
                            footprint=TraceDerivedFootprint(
                                reads=fp.reads,
                                writes=fp.writes | frozenset(extra_w),
                                details=fp.details,
                                globs=fp.globs,
                                guard_reads=fp.guard_reads,
                                monitor_reads=fp.monitor_reads,
                                coarse_reads=fp.coarse_reads,
                                coarse_writes=fp.coarse_writes,
                                algebraic_ops=fp.algebraic_ops,
                                deliveries=fp.deliveries + tuple(d for d in extra_deliv if d not in fp.deliveries),
                                instrumented=fp.instrumented,
                            ),
                            violations=outcome.violations,
                        )
                post_viols = self.backend.check_invariants(self.handle)
        except BaseException:
            self.close()
            raise

        combined_viols: list[ViolationSignature] = list(outcome.violations)
        for v in post_viols:
            if v not in combined_viols:
                combined_viols.append(v)

        trace_entry = {
            "actor": call.actor,
            "step_index": call.step_index,
            "tool_name": call.tool_name,
            "arguments": call.arguments,
            "response": outcome.response_payload,
            "reads": outcome.footprint.reads,
            "writes": outcome.footprint.writes,
            "globs": outcome.footprint.globs,
            "instrumented": outcome.footprint.instrumented,
        }
        self._trace_records.append(trace_entry)
        for mon in self._monitors:
            for v in mon.check_step(self.handle, call, outcome, list(self._trace_records)):
                if v not in combined_viols:
                    combined_viols.append(v)

        all_viols = tuple(combined_viols)
        rpc_response = {
            "jsonrpc": "2.0",
            "id": call.call_id,
            "result": {
                "content": [{"type": "text", "text": json.dumps(outcome.response_payload, sort_keys=True)}],
                "structuredContent": outcome.response_payload,
                "isError": False,
            },
        }
        full_outcome = GatewayCallOutcome(
            response_payload=outcome.response_payload,
            footprint=outcome.footprint,
            violations=all_viols,
        )
        self._actor_step_counts[call.actor] = self._actor_step_counts.get(call.actor, 0) + 1
        if not is_delivery:
            self._actor_histories.setdefault(call.actor, []).append((call, rpc_response["result"]))
        try:
            self._refresh_pending()
        except BaseException:
            self.close()
            raise
        return call, full_outcome

    def check_terminal_invariants(self) -> tuple[ViolationSignature, ...]:
        """Run attached terminal monitors once no further steps execute."""
        unfinished = self.has_unfinished_work()
        out: list[ViolationSignature] = []
        for mon in self._monitors:
            for v in mon.check_terminal(self.handle, list(self._trace_records), unfinished):
                if v not in out:
                    out.append(v)
        return tuple(out)

    def has_unfinished_work(self) -> bool:
        if any(self._inboxes.values()):
            return True
        for actor in self.agent_program.actors:
            if hasattr(self.agent_program, "has_unfinished_work_for_actor"):
                if self.agent_program.has_unfinished_work_for_actor(
                    actor, self._actor_histories[actor], self.delivered_messages(actor)
                ):
                    return True
            elif hasattr(self.agent_program, "has_unfinished_work_with_messages"):
                if self.agent_program.has_unfinished_work_with_messages(
                    self._actor_histories[actor], self.delivered_messages(actor)
                ):
                    return True
            elif self.agent_program.has_unfinished_work(self._actor_histories[actor]):
                return True
        return False


def create_mcp_http_app(gateway: MCPGateway) -> Any:
    """Create a live FastAPI HTTP JSON-RPC endpoint around `MCPGateway`."""
    from fastapi import FastAPI

    app = FastAPI(title="DPOR-MCP-Gateway")

    @app.post("/mcp")
    def mcp_rpc(payload: dict[str, Any]) -> dict[str, Any]:
        return gateway.submit_jsonrpc(payload)

    @app.get("/gateway/pending")
    def gateway_pending() -> dict[str, Any]:
        return {
            "pending": [
                {
                    "call_id": c.call_id,
                    "actor": c.actor,
                    "step_index": c.step_index,
                    "tool_name": c.tool_name,
                    "arguments": c.arguments,
                }
                for c in gateway.list_pending_calls()
            ]
        }

    @app.post("/gateway/dispatch/{call_id}")
    def gateway_dispatch(call_id: str) -> dict[str, Any]:
        call, outcome = gateway.dispatch_call(call_id)
        return {
            "call_key": list(call.call_key),
            "response": outcome.response_payload,
            "reads": sorted(outcome.footprint.reads),
            "writes": sorted(outcome.footprint.writes),
            "violations": [v.invariant for v in outcome.violations],
        }

    return app

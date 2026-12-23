"""Snapshot structures, canonical request serialization, and step comparison."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any


class OpenFrontierError(Exception):
    """Raised when a frozen decision bank lacks an entry for a serialized request."""

    def __init__(self, request_hash: str, request_bytes: bytes) -> None:
        self.request_hash = request_hash
        self.request_bytes = request_bytes
        super().__init__(f"Open frontier: missing decision-bank entry for {request_hash}")


class RequestByteMismatchError(Exception):
    """Raised when a hash lookup collides with different underlying request bytes."""

    def __init__(self, request_hash: str) -> None:
        self.request_hash = request_hash
        super().__init__(f"Request byte mismatch on hash hit {request_hash}")


_LEAVES = frozenset({str, int, float, bool, type(None)})  # these have no keys to check


def canonical_request_bytes(request_payload: dict[str, Any]) -> bytes:
    """Serialize a caller's complete request deterministically.

    Preserves list/message order while canonicalizing dict keys so any change
    in prompt text, inbox order, schemas, memory, or policy settings yields
    distinct bytes.
    """
    def validate_keys(value):
        if isinstance(value, dict):
            for key in value:
                if not isinstance(key, str):
                    raise TypeError("Canonical JSON requires string object keys")
            value = value.values()
        elif not isinstance(value, (list, tuple)):
            return
        for item in value:
            if type(item) not in _LEAVES:
                validate_keys(item)

    validate_keys(request_payload)
    rendered = json.dumps(request_payload, allow_nan=False, sort_keys=True, separators=(",", ":"))
    return rendered.encode("utf-8")


class DecisionBank:
    """Frozen observation-dependent decision table keyed by full request bytes (+ optional sample index)."""

    def __init__(self) -> None:
        self._entries: dict[str, tuple[bytes, str]] = {}

    @staticmethod
    def _storage_key(digest: str, sample_index: int = 0) -> str:
        return digest if sample_index == 0 else f"{digest}#{sample_index}"

    def put(self, request_payload: dict[str, Any], action: str, *, sample_index: int = 0) -> str:
        raw = canonical_request_bytes(request_payload)
        digest = hashlib.sha256(raw).hexdigest()
        skey = self._storage_key(digest, sample_index)
        existing = self._entries.get(skey)
        if existing is not None and existing[0] != raw:
            raise RequestByteMismatchError(digest)
        if existing is not None and existing[1] != action:
            raise ValueError(f"Conflicting actions for the same frozen request {skey}")
        self._entries[skey] = (raw, action)
        return digest

    def records(self) -> tuple[tuple[str, bytes, str], ...]:
        return tuple((skey, *self._entries[skey]) for skey in sorted(self._entries))

    @classmethod
    def from_records(cls, records: tuple[tuple[str, bytes, str], ...]) -> DecisionBank:
        bank = cls()
        for skey, request, action in records:
            base_digest = skey.split("#", 1)[0]
            if hashlib.sha256(request).hexdigest() != base_digest:
                raise RequestByteMismatchError(base_digest)
            if skey in bank._entries:
                raise ValueError(f"Duplicate decision bank key {skey}")
            bank._entries[skey] = (request, action)
        return bank

    def put_raw_for_test(self, digest: str, raw_bytes: bytes, action: str, *, sample_index: int = 0) -> None:
        """Register an explicit (hash, bytes, action) pair for collision tests."""
        self._entries[self._storage_key(digest, sample_index)] = (raw_bytes, action)

    def lookup(self, request_payload: dict[str, Any], *, sample_index: int = 0) -> tuple[str, bytes, str]:
        raw = canonical_request_bytes(request_payload)
        digest = hashlib.sha256(raw).hexdigest()
        skey = self._storage_key(digest, sample_index)
        entry = self._entries.get(skey)
        if entry is None:
            raise OpenFrontierError(digest, raw)
        stored_raw, action = entry
        if stored_raw != raw:
            raise RequestByteMismatchError(digest)
        return digest, raw, action


@dataclass(frozen=True)
class BusinessSnapshot:
    eligible: tuple[str, ...]
    elig_gen: int
    route_ver: int
    active_route: tuple[str, ...]
    pending_effects: tuple[tuple[str, Any], ...]
    resource_backing_rev: dict[str, int]


@dataclass(frozen=True)
class AgentSnapshot:
    control_points: dict[str, str]
    private_memory: dict[str, dict[str, Any]]
    ordered_inboxes: dict[str, tuple[dict[str, Any], ...]]
    delivered_history: dict[str, tuple[dict[str, Any], ...]]
    pending_requests: tuple[dict[str, Any], ...]
    pending_tool_batches: dict[str, tuple[dict[str, Any], ...]] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.pending_tool_batches is None:
            object.__setattr__(self, "pending_tool_batches", {})


@dataclass(frozen=True)
class ExecutionInputsSnapshot:
    policy_mode: str
    tool_version: str
    schema_version: str
    serializer_version: str
    model_settings: dict[str, Any]
    logical_clock: int
    rng_state: Any
    failure_choices: dict[str, Any]
    fixed_plan: tuple[tuple[str, tuple[str, ...]], ...] | None = None
    bank_records: tuple[tuple[str, bytes, str], ...] | None = None
    rich_receipt: bool | None = None
    request_contexts: dict[str, dict[str, Any]] | None = None


@dataclass(frozen=True)
class PropertySnapshot:
    violations: tuple[tuple[str, str, str], ...]
    terminated: bool
    bound_remaining: int


@dataclass(frozen=True)
class ExecutionSnapshot:
    """Complete snapshot across all four categories required by Plan §3."""

    business: BusinessSnapshot
    agents: AgentSnapshot
    inputs: ExecutionInputsSnapshot
    prop: PropertySnapshot
    enabled_actions: tuple[tuple[str, str], ...]
    per_agent_request_bytes: dict[str, bytes]
    workflow_state: Any = None


@dataclass(frozen=True)
class MismatchDetail:
    """Identifies the first diverging component between original and restored runs."""

    step_index: int
    component: str
    expected: Any
    actual: Any


def compare_snapshots(
    step_index: int, expected: ExecutionSnapshot, actual: ExecutionSnapshot
) -> MismatchDetail | None:
    """Compare two ExecutionSnapshots in deterministic component order.

    Returns the first MismatchDetail found, or None when exact equality holds.
    """
    checks: list[tuple[str, Any, Any]] = [
        ("pending_effects", expected.business.pending_effects, actual.business.pending_effects),
        ("resource_backing_rev", expected.business.resource_backing_rev, actual.business.resource_backing_rev),
        ("business_state", expected.business, actual.business),
        ("queued_messages", expected.agents.ordered_inboxes, actual.agents.ordered_inboxes),
        ("delivered_messages", expected.agents.delivered_history, actual.agents.delivered_history),
        ("agent_memory", expected.agents.private_memory, actual.agents.private_memory),
        ("agent_control_points", expected.agents.control_points, actual.agents.control_points),
        ("pending_requests", expected.agents.pending_requests, actual.agents.pending_requests),
        ("pending_tool_batches", expected.agents.pending_tool_batches, actual.agents.pending_tool_batches),
        ("per_agent_request_bytes", expected.per_agent_request_bytes, actual.per_agent_request_bytes),
        ("logical_clock", expected.inputs.logical_clock, actual.inputs.logical_clock),
        ("rng_state", expected.inputs.rng_state, actual.inputs.rng_state),
        ("execution_inputs", expected.inputs, actual.inputs),
        ("monitor_state", expected.prop, actual.prop),
        ("enabled_actions", expected.enabled_actions, actual.enabled_actions),
        ("workflow_state", expected.workflow_state, actual.workflow_state),
    ]
    for component, exp_val, act_val in checks:
        if exp_val != act_val:
            return MismatchDetail(
                step_index=step_index,
                component=component,
                expected=exp_val,
                actual=act_val,
            )
    return None

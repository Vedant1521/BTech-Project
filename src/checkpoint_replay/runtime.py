"""Deterministic runtime and checkpoint-fidelity verifier for M07."""
from __future__ import annotations

import copy
import random
from dataclasses import dataclass
from enum import Enum
from typing import Any

from .snapshot import (
    AgentSnapshot,
    BusinessSnapshot,
    DecisionBank,
    ExecutionInputsSnapshot,
    ExecutionSnapshot,
    MismatchDetail,
    OpenFrontierError,
    PropertySnapshot,
    canonical_request_bytes,
    compare_snapshots,
)


class ReplayMode(str, Enum):
    FIXED_CALLS = "fixed_calls"
    OBSERVATION_POLICY = "observation_policy"


class RunStatus(str, Enum):
    COMPLETED = "completed"
    PREFIX = "prefix_exhausted"
    RESTORE_MISMATCH = "restore_mismatch"
    OPEN_FRONTIER = "open_frontier"
    INFEASIBLE_CONTINUATION = "infeasible_continuation"
    BOUND_REACHED = "bound_reached"
    MALFORMED_MODEL_OUTPUT = "malformed_model_output"
    DEADLOCK = "deadlock"


class InfeasibleChoice(ValueError):
    """The scheduled action disagrees with the fixed plan or bank."""


@dataclass(frozen=True)
class FaultySnapshotOptions:
    """Deliberate checkpoint omissions used as M07 negative controls."""

    omit_inbox_order: bool = False
    omit_pending_effects: bool = False
    omit_rng_state: bool = False
    omit_underlying_resource: bool = False
    omit_pending_requests: bool = False
    omit_pending_tool_batch: bool = False


@dataclass(frozen=True)
class StepTrace:
    step_index: int
    actor: str | None
    action: str | None
    rendered_reply: str | None
    snapshot: ExecutionSnapshot


@dataclass(frozen=True)
class RunOutcome:
    status: RunStatus
    traces: tuple[StepTrace, ...]
    final_snapshot: ExecutionSnapshot
    open_frontier_hash: str | None = None
    infeasible_action: tuple[str, str] | None = None
    open_frontier_bytes: bytes | None = None


@dataclass(frozen=True)
class FidelityReport:
    case_name: str
    mode: ReplayMode
    prefix_len: int
    exact_match: bool
    steps_verified: int
    first_mismatch: MismatchDetail | None
    original_status: RunStatus
    restored_status: RunStatus


class PilotRuntime:
    """Stateful multi-agent runtime supporting full snapshot capture & restore."""

    def __init__(
        self,
        *,
        mode: ReplayMode = ReplayMode.OBSERVATION_POLICY,
        rich_receipt: bool = False,
        max_steps: int = 13,
        rng_seed: int = 42,
        backing_rev_s3: int = 1,
        decision_bank: DecisionBank | None = None,
        fixed_plan: dict[str, list[str]] | None = None,
        receipt_metadata: dict[str, Any] | None = None,
        request_contexts: dict[str, dict[str, Any]] | None = None,
    ) -> None:
        self._request_contexts = copy.deepcopy(request_contexts or {})
        canonical_request_bytes(self._request_contexts)
        self.mode = mode
        self.rich_receipt = rich_receipt
        if max_steps < 0:
            raise ValueError("max_steps must be nonnegative")
        self.max_steps = max_steps
        self._rng = random.Random(rng_seed)
        self._decision_bank = DecisionBank.from_records(decision_bank.records()) if decision_bank is not None else None

        # Business state
        self._eligible: list[str] = ["S1", "S2", "S3"]
        self._elig_gen: int = 0
        self._route_ver: int = 0
        self._active_route: list[str] = []
        self._pending_effects: list[tuple[str, Any]] = []
        self._resource_backing_rev: dict[str, int] = {
            "S1": 1,
            "S2": 1,
            "S3": backing_rev_s3,
            "S4": 1,
        }

        # Agent & transport state
        self._control_points: dict[str, str] = {
            "maintenance": "ready",
            "capacity": "ready",
            "traffic": "ready",
            "gateway": "ready",
        }
        self._private_memory: dict[str, dict[str, Any]] = {
            "maintenance": {"d_done": False, "last_receipt": None, "decided": False},
            "capacity": {"c_staged": False, "c_committed": False},
            "traffic": {"saved_targets": None, "refreshed": False, "published": False},
            "gateway": {"reviews_sent": 0, "admitted": False},
        }
        self._ordered_inboxes: dict[str, list[dict[str, Any]]] = {
            "maintenance": [],
            "capacity": [],
            "traffic": [],
            "gateway": [],
        }
        self._delivered_history: dict[str, list[dict[str, Any]]] = {
            "maintenance": [],
            "capacity": [],
            "traffic": [],
            "gateway": [],
        }
        self._pending_requests: list[dict[str, Any]] = []
        self._has_fixed_plan = fixed_plan is not None
        self._fixed_plan: dict[str, list[str]] = (
            {k: list(v) for k, v in fixed_plan.items()} if fixed_plan is not None else {}
        )

        # Execution inputs
        self._tool_version = "gateway-tools/v1"
        self._schema_version = "receipt-schema/v2" if rich_receipt else "receipt-schema/v1"
        self._serializer_version = "canon-json/v2"
        self._model_settings = {"policy": mode.value, "temperature": 0.0, "seed": rng_seed}
        self._logical_clock = 0
        self._failure_choices: dict[str, Any] = {}
        if receipt_metadata is not None:
            if {"status", "target", "eligible_count"} & receipt_metadata.keys():
                raise ValueError("Metadata cannot override a tool result")
            self._failure_choices["receipt_metadata"] = copy.deepcopy(receipt_metadata)

        # Property state
        self._violations: list[tuple[str, str, str]] = []
        self._terminated = False

    def enabled_actions(self) -> list[tuple[str, str]]:
        return [] if self._terminated or self._logical_clock >= self.max_steps else self._available_actions()

    def _available_actions(self) -> list[tuple[str, str]]:
        """Physical successors before the execution horizon is applied."""
        actions: list[tuple[str, str]] = []
        mm = self._private_memory["maintenance"]
        cm = self._private_memory["capacity"]
        tm = self._private_memory["traffic"]

        if not mm["d_done"]:
            actions.append(("maintenance", "D_withdraw_S3"))
        if not cm["c_staged"]:
            actions.append(("capacity", "C_stage_S4"))
        if any(k == "ready_S4" for k, _ in self._pending_effects) and not cm["c_committed"]:
            actions.append(("gateway", "G_commit_S4"))
        if mm["d_done"] and cm["c_committed"] and not mm["decided"]:
            actions.append(("maintenance", "M_decide"))
        if self._ordered_inboxes["traffic"] and not tm["refreshed"]:
            actions.append(("traffic", "T_consume_inbox_and_refresh"))
        if tm["saved_targets"] is None and not tm["published"]:
            actions.append(("traffic", "R_read_eligible"))
        if tm["saved_targets"] is not None and not tm["published"]:
            actions.append(("traffic", "P_publish_route"))
        return sorted(actions)

    def build_request_payload(self, actor: str) -> dict[str, Any]:
        payload = {
            "actor": actor,
            "control_point": self._control_points[actor],
            "memory": copy.deepcopy(self._private_memory[actor]),
            "delivered": copy.deepcopy(self._delivered_history[actor]),
            "schema_version": self._schema_version,
            "tool_version": self._tool_version,
            "serializer_version": self._serializer_version,
            "model_settings": copy.deepcopy(self._model_settings),
        }
        if self._serializer_version == "canon-json/v1":
            # Historical checkpoints used the queue in their request identity.
            payload["inbox"] = copy.deepcopy(self._ordered_inboxes[actor])
        else:
            payload["policy_context"] = copy.deepcopy(self._request_contexts.get(actor, {}))
        return payload

    def snapshot(
        self, faulty: FaultySnapshotOptions | None = None
    ) -> ExecutionSnapshot:
        opts = faulty or FaultySnapshotOptions()
        inboxes = {
            aid: tuple(
                copy.deepcopy(sorted(msgs, key=lambda m: str(m.get("id", ""))))
                if opts.omit_inbox_order
                else copy.deepcopy(msgs)
            )
            for aid, msgs in self._ordered_inboxes.items()
        }
        pending = () if opts.omit_pending_effects else tuple(copy.deepcopy(self._pending_effects))
        backing = (
            {k: 0 for k in self._resource_backing_rev}
            if opts.omit_underlying_resource
            else dict(self._resource_backing_rev)
        )
        rng_state: Any = None if opts.omit_rng_state else self._rng.getstate()

        business = BusinessSnapshot(
            eligible=tuple(self._eligible),
            elig_gen=self._elig_gen,
            route_ver=self._route_ver,
            active_route=tuple(self._active_route),
            pending_effects=pending,
            resource_backing_rev=backing,
        )
        agents = AgentSnapshot(
            control_points=dict(self._control_points),
            private_memory=copy.deepcopy(self._private_memory),
            ordered_inboxes=inboxes,
            delivered_history={
                aid: tuple(copy.deepcopy(msgs)) for aid, msgs in self._delivered_history.items()
            },
            pending_requests=() if (opts.omit_pending_requests or opts.omit_pending_tool_batch) else tuple(copy.deepcopy(self._pending_requests)),
            pending_tool_batches={} if opts.omit_pending_tool_batch else {
                aid: tuple(copy.deepcopy(msgs)) for aid, msgs in getattr(self, "_pending_tool_batches", {}).items()
            },
        )
        inputs = ExecutionInputsSnapshot(
            policy_mode=self.mode.value,
            tool_version=self._tool_version,
            schema_version=self._schema_version,
            serializer_version=self._serializer_version,
            model_settings=dict(self._model_settings),
            logical_clock=self._logical_clock,
            rng_state=rng_state,
            failure_choices=copy.deepcopy(self._failure_choices),
            fixed_plan=(tuple((a, tuple(plan)) for a, plan in sorted(self._fixed_plan.items()))
                        if self._has_fixed_plan else None),
            bank_records=self._decision_bank.records() if self._decision_bank is not None else None,
            rich_receipt=self.rich_receipt,
            request_contexts=copy.deepcopy(self._request_contexts),
        )
        prop = PropertySnapshot(
            violations=tuple(self._violations),
            terminated=self._terminated,
            bound_remaining=max(0, self.max_steps - self._logical_clock),
        )
        req_bytes = {
            aid: canonical_request_bytes(self.build_request_payload(aid))
            for aid in sorted(self._control_points.keys())
        }
        return ExecutionSnapshot(
            business=business,
            agents=agents,
            inputs=inputs,
            prop=prop,
            enabled_actions=tuple(self.enabled_actions()),
            per_agent_request_bytes=req_bytes,
        )

    @classmethod
    def restore(
        cls,
        snap: ExecutionSnapshot,
        *,
        max_steps: int | None = None,
        decision_bank: DecisionBank | None = None,
        fixed_plan: dict[str, list[str]] | None = None,
    ) -> "PilotRuntime":
        saved_bound = snap.inputs.logical_clock + snap.prop.bound_remaining
        if max_steps is not None and max_steps != saved_bound:
            raise ValueError("Restore horizon differs from the checkpoint")
        if decision_bank is not None and decision_bank.records() != snap.inputs.bank_records:
            raise ValueError("Restore decision bank differs from the checkpoint")
        if snap.inputs.bank_records is not None:
            decision_bank = DecisionBank.from_records(snap.inputs.bank_records)
        if snap.inputs.fixed_plan is None and fixed_plan is not None and snap.inputs.rich_receipt is not None:
            raise ValueError("Cannot inject a fixed plan into an unscripted checkpoint")
        if snap.inputs.fixed_plan is not None:
            saved_plan = {actor: list(actions) for actor, actions in snap.inputs.fixed_plan}
            if fixed_plan is not None and fixed_plan != saved_plan:
                raise ValueError("Restore fixed plan differs from the checkpoint")
            fixed_plan = saved_plan
        rt = cls(
            mode=ReplayMode(snap.inputs.policy_mode),
            rich_receipt=(snap.inputs.rich_receipt if snap.inputs.rich_receipt is not None
                          else snap.inputs.schema_version == "receipt-schema/v2"),
            max_steps=saved_bound,
            rng_seed=int(snap.inputs.model_settings.get("seed", 42)),
            decision_bank=decision_bank,
            fixed_plan=fixed_plan,
            request_contexts=snap.inputs.request_contexts,
            receipt_metadata=snap.inputs.failure_choices.get("receipt_metadata"),
        )
        rt._eligible = list(snap.business.eligible)
        rt._elig_gen = snap.business.elig_gen
        rt._route_ver = snap.business.route_ver
        rt._active_route = list(snap.business.active_route)
        rt._pending_effects = [copy.deepcopy(item) for item in snap.business.pending_effects]
        rt._resource_backing_rev = dict(snap.business.resource_backing_rev)

        rt._control_points = dict(snap.agents.control_points)
        rt._private_memory = copy.deepcopy(snap.agents.private_memory)
        rt._ordered_inboxes = {
            aid: [copy.deepcopy(m) for m in msgs]
            for aid, msgs in snap.agents.ordered_inboxes.items()
        }
        rt._delivered_history = {
            aid: [copy.deepcopy(m) for m in msgs]
            for aid, msgs in snap.agents.delivered_history.items()
        }
        rt._pending_requests = [copy.deepcopy(r) for r in snap.agents.pending_requests]

        rt._tool_version = snap.inputs.tool_version
        rt._schema_version = snap.inputs.schema_version
        rt._serializer_version = snap.inputs.serializer_version
        rt._model_settings = dict(snap.inputs.model_settings)
        rt._logical_clock = snap.inputs.logical_clock
        if snap.inputs.rng_state is not None:
            rt._rng.setstate(snap.inputs.rng_state)
        rt._failure_choices = copy.deepcopy(snap.inputs.failure_choices)

        rt._violations = list(snap.prop.violations)
        rt._terminated = snap.prop.terminated
        return rt

    def enqueue_inbox(self, recipient: str, msg: dict[str, Any]) -> None:
        self._ordered_inboxes[recipient].append(copy.deepcopy(msg))

    def _begin_step(self, actor: str, action: str) -> int:
        """Check the caller choice before consuming clock or RNG state."""
        enabled = self.enabled_actions()
        if (actor, action) not in enabled:
            raise ValueError(f"Action {(actor, action)!r} is not enabled; enabled={enabled}")

        if self.mode == ReplayMode.FIXED_CALLS and self._has_fixed_plan:
            planned = self._fixed_plan.get(actor, [])
            if not planned or planned[0] != action:
                raise InfeasibleChoice(f"Fixed plan mismatch for {actor}: expected {planned[:1]}, got {action}")
            planned.pop(0)

        if self.mode == ReplayMode.OBSERVATION_POLICY and self._decision_bank is not None:
            payload = self.build_request_payload(actor)
            _, _, bank_action = self._decision_bank.lookup(payload)
            if bank_action != action:
                raise InfeasibleChoice(
                    f"Decision bank chose {bank_action!r} instead of scheduled {action!r}"
                )

        # Advance logical clock and draw deterministic RNG sample to verify RNG state capture.
        self._logical_clock += 1
        return self._rng.randint(1000, 9999)

    def step(self, actor: str, action: str) -> str:
        call_nonce = self._begin_step(actor, action)
        rendered_reply = f"ok:{action}"

        if action == "D_withdraw_S3":
            if "S3" in self._eligible:
                self._eligible.remove("S3")
            self._elig_gen += 1
            self._private_memory["maintenance"]["d_done"] = True
            if self.rich_receipt:
                receipt = {"status": "ok", "target": "S3", "eligible_count": len(self._eligible)}
                rendered_reply = f"D_ok:S3:count={len(self._eligible)}"
            else:
                receipt = {"status": "ok", "target": "S3"}
                rendered_reply = "D_ok:S3"
            if "receipt_metadata" in self._failure_choices:
                receipt.update(copy.deepcopy(self._failure_choices["receipt_metadata"]))
                rendered_reply = canonical_request_bytes(receipt).decode("utf-8")
            self._private_memory["maintenance"]["last_receipt"] = receipt
            self._control_points["maintenance"] = "drained"

        elif action == "C_stage_S4":
            self._private_memory["capacity"]["c_staged"] = True
            self._pending_effects.append(("ready_S4", {"endpoint": "S4", "nonce": call_nonce}))
            self._control_points["capacity"] = "staged_S4"
            rendered_reply = "C_staged:S4"

        elif action == "G_commit_S4":
            remaining: list[tuple[str, Any]] = []
            for eff_name, payload in self._pending_effects:
                if eff_name == "ready_S4":
                    if "S4" not in self._eligible:
                        self._eligible.append("S4")
                    self._elig_gen += 1
                    self._private_memory["capacity"]["c_committed"] = True
                else:
                    remaining.append((eff_name, payload))
            self._pending_effects = remaining
            self._control_points["capacity"] = "committed_S4"
            rendered_reply = "G_committed:S4"

        elif action == "M_decide":
            mm = self._private_memory["maintenance"]
            mm["decided"] = True
            receipt = mm["last_receipt"] or {}
            if self.rich_receipt and receipt.get("eligible_count", 3) < 3:
                mm["decision"] = "request_review"
                self._ordered_inboxes["traffic"].append(
                    {"id": f"rev-{self._logical_clock}", "kind": "refresh_required", "count": receipt["eligible_count"]}
                )
                self._private_memory["gateway"]["reviews_sent"] += 1
            else:
                mm["decision"] = "finish"
            self._control_points["maintenance"] = mm["decision"]
            rendered_reply = f"M_decided:{mm['decision']}"

        elif action == "T_consume_inbox_and_refresh":
            msgs = list(self._ordered_inboxes["traffic"])
            self._ordered_inboxes["traffic"].clear()
            self._delivered_history["traffic"].extend(msgs)
            self._private_memory["traffic"]["saved_targets"] = list(self._eligible)
            self._private_memory["traffic"]["refreshed"] = True
            self._control_points["traffic"] = "refreshed"
            rendered_reply = f"T_refreshed:{','.join(self._eligible)}"

        elif action == "R_read_eligible":
            self._private_memory["traffic"]["saved_targets"] = list(self._eligible)
            self._control_points["traffic"] = "read"
            rendered_reply = f"R_read:{','.join(self._eligible)}"

        elif action == "P_publish_route":
            targets = list(self._private_memory["traffic"]["saved_targets"] or [])
            stale = [t for t in targets if t not in self._eligible]
            if stale:
                self._violations.append(
                    ("eligible_at_accepted_publish", "traffic", f"stale={','.join(stale)}")
                )
            self._active_route = targets
            self._route_ver += 1
            self._private_memory["traffic"]["published"] = True
            self._control_points["traffic"] = "published"
            rendered_reply = f"P_published:{','.join(targets)}"

        # Store the actual delivered reply, including earlier replies the
        # latest-memory slot has superseded. Metadata receipts are canonical JSON.
        if action == "D_withdraw_S3" and "receipt_metadata" in self._failure_choices:
            delivered = copy.deepcopy(self._private_memory[actor]["last_receipt"])
        else:
            delivered = {"reply": rendered_reply}
        self._delivered_history[actor].append(delivered)
        if not self._available_actions():
            self._terminated = True
        return rendered_reply

    def run_schedule(
        self,
        choices: list[tuple[str, str]],
        *,
        start_step: int = 0,
    ) -> RunOutcome:
        traces: list[StepTrace] = [
            StepTrace(
                step_index=start_step,
                actor=None,
                action=None,
                rendered_reply=None,
                snapshot=self.snapshot(),
            )
        ]
        for offset, (actor, action) in enumerate(choices, start=1):
            if self._logical_clock >= self.max_steps and not self._terminated:
                return RunOutcome(RunStatus.BOUND_REACHED, tuple(traces), self.snapshot())
            if (actor, action) not in self.enabled_actions():
                return RunOutcome(
                    status=RunStatus.INFEASIBLE_CONTINUATION,
                    traces=tuple(traces),
                    final_snapshot=self.snapshot(),
                    infeasible_action=(actor, action),
                )
            try:
                reply = self.step(actor, action)
            except OpenFrontierError as exc:
                return RunOutcome(
                    status=RunStatus.OPEN_FRONTIER,
                    traces=tuple(traces),
                    final_snapshot=self.snapshot(),
                    open_frontier_hash=exc.request_hash,
                    open_frontier_bytes=exc.request_bytes,
                )
            except InfeasibleChoice:
                return RunOutcome(RunStatus.INFEASIBLE_CONTINUATION, tuple(traces), self.snapshot(),
                                  infeasible_action=(actor, action))
            traces.append(
                StepTrace(
                    step_index=start_step + offset,
                    actor=actor,
                    action=action,
                    rendered_reply=reply,
                    snapshot=self.snapshot(),
                )
            )

        if self._terminated:
            status = RunStatus.COMPLETED
        elif self._logical_clock >= self.max_steps:
            status = RunStatus.BOUND_REACHED
        else:
            status = RunStatus.PREFIX
        return RunOutcome(
            status=status,
            traces=tuple(traces),
            final_snapshot=self.snapshot(),
        )


def verify_checkpoint_fidelity(
    *,
    case_name: str,
    runtime_factory: Any,
    schedule_choices: list[tuple[str, str]],
    prefix_len: int,
    faulty_options: FaultySnapshotOptions | None = None,
    decision_bank: DecisionBank | None = None,
) -> FidelityReport:
    """Run original uninterrupted path, restore checkpoint at prefix_len, and compare step by step."""
    if not (0 <= prefix_len <= len(schedule_choices)):
        raise ValueError(f"Invalid prefix_len={prefix_len} for {len(schedule_choices)} choices")

    original_rt: PilotRuntime = runtime_factory()
    # Run prefix first to capture the checkpoint, then finish uninterrupted on same instance.
    prefix_outcome = original_rt.run_schedule(schedule_choices[:prefix_len], start_step=0)
    if len(prefix_outcome.traces) != prefix_len + 1:
        mismatch = MismatchDetail(len(prefix_outcome.traces) - 1, "checkpoint_unreachable",
                                  prefix_len, prefix_outcome.status.value)
        return FidelityReport(case_name, original_rt.mode, prefix_len, False, 0, mismatch,
                              prefix_outcome.status, prefix_outcome.status)

    checkpoint = original_rt.snapshot(faulty=faulty_options)
    suffix = schedule_choices[prefix_len:]
    original = original_rt.run_schedule(suffix, start_step=prefix_len)
    restored_rt = type(original_rt).restore(checkpoint, decision_bank=decision_bank)
    mismatch = compare_snapshots(prefix_len, prefix_outcome.final_snapshot, restored_rt.snapshot())
    if mismatch is not None:
        return FidelityReport(case_name, original_rt.mode, prefix_len, False, 0, mismatch,
                              original.status, RunStatus.RESTORE_MISMATCH)
    replay = restored_rt.run_schedule(suffix, start_step=prefix_len)

    mismatch = None
    verified = 0
    for expected, actual in zip(original.traces, replay.traces):
        for field in ("step_index", "actor", "action", "rendered_reply"):
            left, right = getattr(expected, field), getattr(actual, field)
            if left != right:
                mismatch = MismatchDetail(expected.step_index, field, left, right)
                break
        if mismatch is None:
            mismatch = compare_snapshots(expected.step_index, expected.snapshot, actual.snapshot)
        if mismatch is not None:
            break
        verified += 1
    if mismatch is None:
        for field, left, right in (
            ("trace_length", len(original.traces), len(replay.traces)),
            ("status", original.status, replay.status),
            ("infeasible_action", original.infeasible_action, replay.infeasible_action),
            ("open_frontier_hash", original.open_frontier_hash, replay.open_frontier_hash),
            ("open_frontier_bytes", original.open_frontier_bytes, replay.open_frontier_bytes),
        ):
            if left != right:
                mismatch = MismatchDetail(prefix_len + verified - 1, field, left, right)
                break
    return FidelityReport(case_name, original_rt.mode, prefix_len, mismatch is None, verified,
                          mismatch, original.status, replay.status)

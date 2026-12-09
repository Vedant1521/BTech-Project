"""Independent finite incident-response transitions for the M05 pilot.

The paired experiment holds both tool effects before the maintenance choice.
The open scheduler exposes every actor program counter, including admission.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from .engine import ViolationSignature


INITIAL = ("S1", "S2", "S3")


@dataclass(frozen=True)
class ReceiptState:
    eligible: tuple[str, ...] = INITIAL
    active_route: tuple[str, ...] = INITIAL
    generation: int = 0
    route_version: int = 0
    maintenance: str = "drain"
    capacity: str = "ready"
    traffic: str = "read"
    review: str = "absent"
    drain_count: int | None = None
    capacity_count: int | None = None
    saved: tuple[str, ...] | None = None
    saved_generation: int | None = None
    original: str = "unused"
    retry: str = "unused"
    refreshed: bool = False
    q_done: bool = False
    committed: bool = False


class ReceiptProbeWorkflow:
    def __init__(self, *, rich_receipt: bool, include_route_extension: bool = False,
                 late_review: bool = False, max_depth: int = 13, paired: bool = True,
                 admission: bool = False, gateway: str = "unchecked", clean: bool = False) -> None:
        if gateway not in {"unchecked", "atomic_guard", "reject_all"}:
            raise ValueError(f"Unknown gateway {gateway!r}")
        self.rich_receipt = rich_receipt
        self.include_route_extension = include_route_extension
        self.late_review = late_review
        self.paired = paired
        self.admission = admission
        self.gateway = gateway
        self.clean = clean
        self.max_depth = max_depth
        arm = "rich" if rich_receipt else "minimal"
        timing = "late_review" if late_review else "early_review"
        self.name = f"receipt_route_ext:{arm}:{timing}" if include_route_extension else f"receipt_probe:{arm}"
        for suffix, active in ((gateway, gateway != "unchecked"), ("open", not paired),
                               ("admission", admission), ("clean", clean)):
            if active:
                self.name += ":" + suffix

    def initial_state(self) -> ReceiptState:
        state = ReceiptState(traffic="read" if self.include_route_extension else "off")
        return replace(state, maintenance="stopped", capacity="stopped") if self.clean else state

    def _traffic_action(self, state: ReceiptState) -> str | None:
        if state.traffic == "read":
            return "R_read_eligible"
        if state.traffic != "working":
            return None
        if not state.refreshed and (state.review == "delivered" or state.original == "mismatch"):
            return "R_refresh_eligible"
        if state.refreshed and state.retry == "unused":
            return "P_retry_publish"
        if not state.refreshed and state.original == "unused":
            if self.paired and not self.late_review and state.review == "queued":
                return None
            return "P_publish_route"
        if state.maintenance == "stopped" and state.review != "queued":
            return "T_stop"
        return None

    def enabled_actions(self, state: ReceiptState) -> list[tuple[str, str]]:
        enabled = []
        initial_read_due = self.paired and state.traffic == "read"
        effects_done = state.maintenance != "drain" and state.capacity != "ready"
        maintenance = state.maintenance
        if not initial_read_due:
            if maintenance == "drain":
                enabled.append(("maintenance", "D_withdraw_S3"))
            elif maintenance != "stopped" and (effects_done or not self.paired):
                enabled.append(("maintenance", maintenance))
            if state.capacity == "ready":
                enabled.append(("capacity", "C_ready_S4"))
            if state.capacity == "stop" and (maintenance == "stopped" or not self.paired):
                enabled.append(("capacity", "C_stop"))
        workers_done = maintenance == "stopped" and state.capacity == "stopped"
        if not self.paired or workers_done or initial_read_due:
            traffic_action = self._traffic_action(state)
            if traffic_action:
                enabled.append(("traffic", traffic_action))
            may_deliver = not self.paired or not self.late_review or state.original != "unused"
            if state.traffic == "working" and state.review == "queued" and may_deliver:
                enabled.append(("gateway", "G_deliver_review"))
        if self.admission and not state.q_done:
            enabled.append(("gateway", "Q_admit_request_S1"))
        return enabled

    def step(self, state: ReceiptState, actor: str, action: str):
        if (actor, action) not in self.enabled_actions(state):
            raise ValueError(f"Disabled incident action {(actor, action)!r}")
        if action == "D_withdraw_S3":
            eligible = tuple(endpoint for endpoint in state.eligible if endpoint != "S3")
            reply: dict[str, Any] = {"id": "d1", "status": "ok", "target": "S3"}
            count = len(eligible) if self.rich_receipt else None
            next_action = "read_capacity"
            if count is not None:
                reply["eligible_count"] = count
                next_action = "request_review" if count < 3 else "finish"
            return replace(state, eligible=eligible, generation=state.generation + 1,
                           drain_count=count, maintenance=next_action), reply, ()
        if action == "C_ready_S4":
            return (replace(state, eligible=(*state.eligible, "S4"), generation=state.generation + 1,
                            capacity="stop"), {"id": "c1", "status": "ok", "target": "S4"}, ())
        if action == "read_capacity":
            count = len(state.eligible)
            return replace(state, capacity_count=count, maintenance="request_review" if count < 3 else "finish"), {"eligible_count": count}, ()
        if action == "request_review":
            return replace(state, maintenance="finish", review="queued"), {"queued": "review1"}, ()
        if action == "G_deliver_review":
            return replace(state, review="delivered"), {"review": "review1"}, ()
        if action in {"R_read_eligible", "R_refresh_eligible"}:
            refresh = action == "R_refresh_eligible"
            updated = replace(state, saved=state.eligible, saved_generation=state.generation,
                              traffic="working", refreshed=refresh,
                              review="handled" if refresh and state.review == "delivered" else state.review)
            return updated, {"targets": state.eligible, "generation": state.generation,
                             "route_version": state.route_version}, ()
        if action in {"P_publish_route", "P_retry_publish"}:
            outcome = "accepted"
            if self.gateway == "reject_all":
                outcome = "refused"
            elif self.gateway == "atomic_guard" and state.saved_generation != state.generation:
                outcome = "mismatch"
            if action == "P_retry_publish":
                updated = replace(state, retry=outcome, review="handled" if state.review == "delivered" else state.review)
            else:
                updated = replace(state, original=outcome)
            if outcome != "accepted":
                return updated, {"accepted": False, "reason": outcome}, ()
            assert state.saved is not None
            updated = replace(updated, active_route=state.saved, route_version=state.route_version + 1, committed=True)
            violations = self._check_targets(state.saved, state, "eligible_at_accepted_publish", "traffic", "stale_targets")
            return updated, {"accepted": True, "targets": state.saved}, violations
        if action == "Q_admit_request_S1":
            admitted = "S1" in state.active_route
            violations = self._check_targets(state.active_route if admitted else (), state,
                                             "fresh_route_at_admission", "gateway", "ineligible_in_route")
            return replace(state, q_done=True), {"admitted": admitted, "selected": "S1"}, violations
        if action == "T_stop":
            fresh = state.committed and state.active_route == state.eligible
            violations = ()
            if (self.clean or (self.paired and self.gateway != "unchecked")) and not fresh:
                violations = (ViolationSignature("receipt_route", "fresh_completion_required", "traffic", "missing_fresh_commit"),)
            updated = replace(state, traffic="stopped", review="handled" if state.review == "delivered" else state.review)
            return updated, {"stop": True, "fresh": fresh}, violations
        if action == "finish":
            return replace(state, maintenance="stopped"), {"stop": True}, ()
        if action == "C_stop":
            return replace(state, capacity="stopped"), {"stop": True}, ()
        raise ValueError(action)

    @staticmethod
    def _check_targets(targets, state, invariant, role, field):
        stale = sorted(set(targets).difference(state.eligible))
        if not stale:
            return ()
        return (ViolationSignature("receipt_route", invariant, role, f"{field}={','.join(stale)}"),)

    def has_unfinished_work(self, state: ReceiptState) -> bool:
        return (state.maintenance != "stopped" or state.capacity != "stopped"
                or state.traffic not in {"off", "stopped"} or (self.admission and not state.q_done))

    def task_succeeded(self, state: ReceiptState) -> bool:
        return state.traffic == "off" or (state.committed and state.active_route == state.eligible)

    def summarize(self, state: ReceiptState) -> dict[str, Any]:
        decision = None
        receipt = None
        if state.maintenance != "drain" and not self.clean:
            receipt = ("D_ok", "S3") if state.drain_count is None else ("D_ok", "S3", state.drain_count)
            if state.review != "absent":
                decision = "request_traffic_review"
            elif state.capacity_count is not None:
                decision = "read_capacity_then_finish"
            elif state.maintenance == "stopped":
                decision = "finish"
        return {"eligible": state.eligible, "active_route": state.active_route, "d_receipt": receipt,
                "m_decision": decision, "review": state.review, "original": state.original,
                "retry": state.retry, "route_version": state.route_version,
                "fresh_completion": state.traffic == "stopped" and self.task_succeeded(state)}

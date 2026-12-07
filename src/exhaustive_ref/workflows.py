"""Independent finite workflow definitions for M06 reference enumeration.

Covers all M06 verification targets from docs/milestones.md and docs/plan.md:
  1. RoutingWorkflow (unchecked, idempotent-only, route-version-only,
     atomic eligibility guard with refresh/retry, and post-drain admission Q
     with Option A vs. selected-endpoint sensitivity check).
  2. ReceiptProbeWorkflow (four-cell D/C receipt probe and saved-route
     extension with early vs. late review delivery).
  3. DispatchWorkflow (6 interleavings, 3 faulty witnesses vs. repaired control).
  4. FestWorkflow (4-row college-fest teaching fixture, faulty vs. repaired).
  5. Boundary controls (transient violation with recovery, terminal deadlock,
     and depth-bound-reached prefix).
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from .engine import ViolationSignature
from .incident import ReceiptProbeWorkflow, ReceiptState  # public fixture imports


# ---------------------------------------------------------------------------
# 1. Cloud Routing Workflow (M03 / M05)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RoutingState:
    eligible: tuple[str, ...]
    elig_gen: int
    route_ver: int
    active_route: tuple[str, ...]
    saved_targets: tuple[str, ...] | None
    saved_elig_gen: int | None
    saved_route_ver: int | None
    read_done: bool
    drain_done: bool
    publish_attempted: bool
    publish_accepted: bool
    needs_refresh: bool
    refresh_done: bool
    retry_done: bool
    admit_done: bool
    idempotency_key_used: bool


class RoutingWorkflow:
    """Synthetic gateway routing workflow (R, P, D, optional refresh/retry/Q)."""

    VALID_MODES = (
        "unchecked",
        "idempotent_only",
        "route_version_only",
        "atomic_guard",
        "post_drain_admission",
    )

    def __init__(
        self,
        mode: str = "unchecked",
        *,
        option_a_full_route: bool = True,
        allow_r_before_p_only: bool = True,
        max_depth: int = 13,
    ) -> None:
        if mode not in self.VALID_MODES:
            raise ValueError(f"Unknown routing mode {mode!r}")
        self.mode = mode
        self.option_a_full_route = option_a_full_route
        self.allow_r_before_p_only = allow_r_before_p_only
        self.name = (
            f"routing:{mode}"
            + ("" if mode != "post_drain_admission" else f":option_a={option_a_full_route}")
        )
        self.max_depth = max_depth

    def initial_state(self) -> RoutingState:
        return RoutingState(
            eligible=("S1", "S2", "S3"),
            elig_gen=0,
            route_ver=0,
            active_route=("S1", "S2", "S3"),
            saved_targets=None,
            saved_elig_gen=None,
            saved_route_ver=None,
            read_done=False,
            drain_done=False,
            publish_attempted=False,
            publish_accepted=False,
            needs_refresh=False,
            refresh_done=False,
            retry_done=False,
            admit_done=False,
            idempotency_key_used=False,
        )

    def enabled_actions(self, state: RoutingState) -> list[tuple[str, str]]:
        actions: list[tuple[str, str]] = []
        if not state.drain_done:
            actions.append(("maintenance", "D_drain_S3"))
        if not state.read_done:
            actions.append(("traffic", "R_read_eligible"))
        if not state.publish_attempted:
            if not self.allow_r_before_p_only or state.read_done:
                actions.append(("traffic", "P_publish_route"))
        if self.mode == "atomic_guard":
            if state.needs_refresh and not state.refresh_done:
                actions.append(("traffic", "R_refresh_eligible"))
            if state.refresh_done and not state.retry_done:
                actions.append(("traffic", "P_retry_publish"))
        if self.mode == "post_drain_admission":
            if not state.admit_done:
                actions.append(("gateway", "Q_admit_request_S1"))
        return actions

    def step(
        self, state: RoutingState, actor: str, action: str
    ) -> tuple[RoutingState, dict[str, Any], tuple[ViolationSignature, ...]]:
        if (actor, action) not in self.enabled_actions(state):
            raise ValueError(f"Disabled routing action {(actor, action)!r}")
        if action == "D_drain_S3":
            remaining = tuple(target for target in state.eligible if target != "S3")
            return (replace(state, eligible=remaining, elig_gen=state.elig_gen + 1, drain_done=True),
                    {"id": "d1", "target": "S3"}, ())

        if action in {"R_read_eligible", "R_refresh_eligible"}:
            updated = replace(state, saved_targets=state.eligible, saved_elig_gen=state.elig_gen,
                              saved_route_ver=state.route_ver, read_done=True,
                              refresh_done=action == "R_refresh_eligible")
            return updated, {"targets": state.eligible, "generation": state.elig_gen,
                             "route_version": state.route_ver}, ()

        if action == "Q_admit_request_S1":
            admitted = "S1" in state.active_route
            inspected = state.active_route if self.option_a_full_route else ("S1",)
            stale = tuple(target for target in inspected if target not in state.eligible)
            violations = ()
            if admitted and stale:
                violations = (ViolationSignature(self.name, "fresh_route_at_admission", "gateway",
                                                 f"ineligible_in_route={','.join(stale)}"),)
            return replace(state, admit_done=True), {"selected": "S1", "admitted": admitted}, violations

        if action in {"P_publish_route", "P_retry_publish"}:
            retry = action == "P_retry_publish"
            attempted = replace(state, publish_attempted=True, retry_done=retry)
            if self.mode == "idempotent_only" and state.idempotency_key_used:
                return attempted, {"accepted": True, "duplicate": True}, ()
            mismatched = ((self.mode == "atomic_guard" and state.saved_elig_gen != state.elig_gen)
                          or (self.mode == "route_version_only" and state.saved_route_ver != state.route_ver))
            if mismatched:
                return replace(attempted, needs_refresh=not retry), {"accepted": False, "reason": "mismatch"}, ()
            targets = state.saved_targets or ()  # the relaxed P-before-R sensitivity has no saved read
            violations = ()
            stale = tuple(target for target in targets if target not in state.eligible)
            if stale:
                violations = (ViolationSignature(self.name, "eligible_at_accepted_publish", "traffic",
                                                 f"stale_targets={','.join(stale)}"),)
            updated = replace(attempted, active_route=targets, route_ver=state.route_ver + 1,
                              publish_accepted=True, needs_refresh=False, idempotency_key_used=True)
            return updated, {"accepted": True}, violations

        raise ValueError(f"Unexpected action {action!r} for {actor!r}")

    def has_unfinished_work(self, state: RoutingState) -> bool:
        if not (state.drain_done and state.publish_accepted):
            return True
        if self.mode == "post_drain_admission" and not state.admit_done:
            return True
        return False

    def summarize(self, state: RoutingState) -> dict[str, Any]:
        return {
            "eligible": state.eligible,
            "active_route": state.active_route,
            "saved_targets": state.saved_targets,
            "publish_accepted": state.publish_accepted,
            "admit_done": state.admit_done,
        }


# ---------------------------------------------------------------------------
# 3. Dispatch Token Reference (Plan §1, M06)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DispatchState:
    stock: int
    a_step: int  # 0=before claim, 1=claimed, 2=decided
    b_step: int  # 0=before claim, 1=claimed, 2=decided
    a_result: str | None
    b_result: str | None
    confirmations: int


class DispatchWorkflow:
    """Two-agent dispatch token fixture (6 interleavings, 3 faulty witnesses)."""

    def __init__(self, *, faulty_a: bool = True, max_depth: int = 10) -> None:
        self.faulty_a = faulty_a
        self.name = f"dispatch:{'faulty' if faulty_a else 'repaired'}"
        self.max_depth = max_depth

    def initial_state(self) -> DispatchState:
        return DispatchState(
            stock=1, a_step=0, b_step=0, a_result=None, b_result=None, confirmations=0
        )

    def enabled_actions(self, state: DispatchState) -> list[tuple[str, str]]:
        actions: list[tuple[str, str]] = []
        if state.a_step == 0:
            actions.append(("agent_A", "A_claim"))
        elif state.a_step == 1:
            actions.append(("agent_A", "A_decide"))

        if state.b_step == 0:
            actions.append(("agent_B", "B_claim"))
        elif state.b_step == 1:
            actions.append(("agent_B", "B_decide"))
        return actions

    def step(
        self, state: DispatchState, actor: str, action: str
    ) -> tuple[DispatchState, dict[str, Any], tuple[ViolationSignature, ...]]:
        if (actor, action) not in self.enabled_actions(state):
            raise ValueError(f"Disabled action {(actor, action)!r}")
        if action == "A_claim":
            res = "granted" if state.stock > 0 else "empty"
            nxt = DispatchState(
                **{
                    **state.__dict__,
                    "stock": max(0, state.stock - 1),
                    "a_step": 1,
                    "a_result": res,
                }
            )
            return nxt, {"claim_result": res}, ()

        if action == "B_claim":
            res = "granted" if state.stock > 0 else "empty"
            nxt = DispatchState(
                **{
                    **state.__dict__,
                    "stock": max(0, state.stock - 1),
                    "b_step": 1,
                    "b_result": res,
                }
            )
            return nxt, {"claim_result": res}, ()

        if action == "A_decide":
            confirm = True if self.faulty_a else (state.a_result == "granted")
            new_confs = state.confirmations + (1 if confirm else 0)
            nxt = DispatchState(**{**state.__dict__, "a_step": 2, "confirmations": new_confs})
            viols = self._check_confs(new_confs, actor)
            return nxt, {"confirmed": confirm, "confirmations": new_confs}, viols

        if action == "B_decide":
            confirm = state.b_result == "granted"
            new_confs = state.confirmations + (1 if confirm else 0)
            nxt = DispatchState(**{**state.__dict__, "b_step": 2, "confirmations": new_confs})
            viols = self._check_confs(new_confs, actor)
            return nxt, {"confirmed": confirm, "confirmations": new_confs}, viols

        raise ValueError(f"Unexpected action {action!r}")

    def _check_confs(self, confirmations: int, role: str) -> tuple[ViolationSignature, ...]:
        if confirmations > 1:
            return (
                ViolationSignature(
                    workflow=self.name,
                    invariant="at_most_one_confirmation",
                    role="dispatch",
                    detail=f"confirmations={confirmations}",
                ),
            )
        return ()

    def has_unfinished_work(self, state: DispatchState) -> bool:
        return state.a_step < 2 or state.b_step < 2

    def summarize(self, state: DispatchState) -> dict[str, Any]:
        return {
            "stock": state.stock,
            "a_result": state.a_result,
            "b_result": state.b_result,
            "confirmations": state.confirmations,
        }


# ---------------------------------------------------------------------------
# 4. College-Fest 4-Row Teaching Fixture (Roadmap §1)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FestState:
    checks: tuple[str, ...]
    id_done: bool
    payment_done: bool
    pass_agent_done: bool
    issuers: tuple[str, ...]


class FestWorkflow:
    """College-fest pass issuance fixture (2 worker orders x 2 reply contracts)."""

    def __init__(
        self, *, detailed_reply: bool, faulty: bool = True, max_depth: int = 10
    ) -> None:
        self.detailed_reply = detailed_reply
        self.faulty = faulty
        reply_kind = "checklist" if detailed_reply else "ack"
        variant = "faulty" if faulty else "repaired"
        self.name = f"fest:{reply_kind}:{variant}"
        self.max_depth = max_depth

    def initial_state(self) -> FestState:
        return FestState(
            checks=(), id_done=False, payment_done=False, pass_agent_done=False, issuers=()
        )

    def enabled_actions(self, state: FestState) -> list[tuple[str, str]]:
        actions: list[tuple[str, str]] = []
        if not state.id_done:
            actions.append(("ID", "ID_check"))
        if not state.payment_done:
            actions.append(("Payment", "Payment_check"))
        if state.id_done and state.payment_done and not state.pass_agent_done:
            actions.append(("PassAgent", "PassAgent_issue"))
        return actions

    def step(
        self, state: FestState, actor: str, action: str
    ) -> tuple[FestState, dict[str, Any], tuple[ViolationSignature, ...]]:
        if (actor, action) not in self.enabled_actions(state):
            raise ValueError(f"Disabled action {(actor, action)!r}")
        if action == "ID_check":
            new_checks = tuple(sorted((*state.checks, "ID")))
            reply: Any = new_checks if self.detailed_reply else "Saved"
            nxt = FestState(**{**state.__dict__, "checks": new_checks, "id_done": True})
            return nxt, {"reply": reply}, ()

        if action == "Payment_check":
            new_checks = tuple(sorted((*state.checks, "Payment")))
            reply = new_checks if self.detailed_reply else "Saved"
            issuers = state.issuers
            if self.faulty and reply == ("ID", "Payment"):
                issuers = issuers + ("Payment",)
            nxt = FestState(
                **{
                    **state.__dict__,
                    "checks": new_checks,
                    "payment_done": True,
                    "issuers": issuers,
                }
            )
            viols = self._check_passes(issuers, "Payment")
            return nxt, {"reply": reply, "issuers": issuers}, viols

        if action == "PassAgent_issue":
            issuers = state.issuers + ("PassAgent",)
            nxt = FestState(
                **{**state.__dict__, "pass_agent_done": True, "issuers": issuers}
            )
            viols = self._check_passes(issuers, "PassAgent")
            return nxt, {"issuers": issuers}, viols

        raise ValueError(f"Unexpected action {action!r}")

    def _check_passes(
        self, issuers: tuple[str, ...], role: str
    ) -> tuple[ViolationSignature, ...]:
        if len(issuers) > 1:
            return (
                ViolationSignature(
                    workflow=self.name,
                    invariant="exactly_one_pass",
                    role=role,
                    detail=f"pass_count={len(issuers)}",
                ),
            )
        return ()

    def has_unfinished_work(self, state: FestState) -> bool:
        return not state.pass_agent_done

    def summarize(self, state: FestState) -> dict[str, Any]:
        return {"checks": state.checks, "issuers": state.issuers}


# ---------------------------------------------------------------------------
# 5. M06 Boundary & Terminal Controls (Transient, Deadlock, Bound-Reached)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TransientState:
    corrupted: bool
    repaired: bool


class TransientViolationWorkflow:
    """Transient violation followed by repair; monitor must retain the signature."""

    def __init__(self, *, max_depth: int = 10) -> None:
        self.name = "control:transient_violation_with_recovery"
        self.max_depth = max_depth

    def initial_state(self) -> TransientState:
        return TransientState(corrupted=False, repaired=False)

    def enabled_actions(self, state: TransientState) -> list[tuple[str, str]]:
        if not state.corrupted and not state.repaired:
            return [("worker", "W_write_stale")]
        if state.corrupted and not state.repaired:
            return [("worker", "W_repair_clean")]
        return []

    def step(
        self, state: TransientState, actor: str, action: str
    ) -> tuple[TransientState, dict[str, Any], tuple[ViolationSignature, ...]]:
        if (actor, action) not in self.enabled_actions(state):
            raise ValueError(f"Disabled action {(actor, action)!r}")
        if action == "W_write_stale":
            sig = ViolationSignature(
                workflow=self.name,
                invariant="never_expose_stale",
                role=actor,
                detail="transient_stale_state",
            )
            return TransientState(corrupted=True, repaired=False), {"corrupted": True}, (sig,)
        if action == "W_repair_clean":
            return TransientState(corrupted=False, repaired=True), {"corrupted": False}, ()
        raise ValueError(f"Unexpected action {action!r}")

    def has_unfinished_work(self, state: TransientState) -> bool:
        return not state.repaired

    def summarize(self, state: TransientState) -> dict[str, Any]:
        return {"corrupted": state.corrupted, "repaired": state.repaired}


@dataclass(frozen=True)
class DeadlockState:
    a_ready: bool
    b_ready: bool
    a_got_token: bool
    b_got_token: bool


class TerminalDeadlockWorkflow:
    """Two agents reach a state where both wait on each other (DEADLOCK)."""

    def __init__(self, *, max_depth: int = 10, initial_token: str | None = None) -> None:
        if initial_token not in {None, "A", "B"}:
            raise ValueError(initial_token)
        self.initial_token = initial_token
        self.name = "control:terminal_deadlock"
        self.max_depth = max_depth

    def initial_state(self) -> DeadlockState:
        return DeadlockState(
            a_ready=False, b_ready=False, a_got_token=self.initial_token == "A", b_got_token=self.initial_token == "B"
        )

    def enabled_actions(self, state: DeadlockState) -> list[tuple[str, str]]:
        actions: list[tuple[str, str]] = []
        if not state.a_ready:
            actions.append(("agent_A", "A_prepare"))
        elif state.b_got_token and not state.a_got_token:
            actions.append(("agent_A", "A_finish"))

        if not state.b_ready:
            actions.append(("agent_B", "B_prepare"))
        elif state.a_got_token and not state.b_got_token:
            actions.append(("agent_B", "B_finish"))
        return actions

    def step(
        self, state: DeadlockState, actor: str, action: str
    ) -> tuple[DeadlockState, dict[str, Any], tuple[ViolationSignature, ...]]:
        if (actor, action) not in self.enabled_actions(state):
            raise ValueError(f"Disabled action {(actor, action)!r}")
        if action == "A_prepare":
            return DeadlockState(**{**state.__dict__, "a_ready": True}), {"waiting_for": "B_token"}, ()
        if action == "B_prepare":
            return DeadlockState(**{**state.__dict__, "b_ready": True}), {"waiting_for": "A_token"}, ()
        if action == "A_finish":
            return replace(state, a_got_token=True), {"received": "B_token"}, ()
        if action == "B_finish":
            return replace(state, b_got_token=True), {"received": "A_token"}, ()
        raise ValueError(f"Unexpected action {action!r}")

    def has_unfinished_work(self, state: DeadlockState) -> bool:
        return not (state.a_got_token and state.b_got_token)

    def summarize(self, state: DeadlockState) -> dict[str, Any]:
        return state.__dict__.copy()


@dataclass(frozen=True)
class BoundState:
    step_count: int
    target_steps: int


class BoundReachedWorkflow:
    """Finite-bound control where enabled work remains at max_depth (BOUND_REACHED)."""

    def __init__(self, *, target_steps: int = 4, max_depth: int = 2) -> None:
        self.target_steps = target_steps
        self.max_depth = max_depth
        self.name = f"control:bound_reached(target={target_steps},bound={max_depth})"

    def initial_state(self) -> BoundState:
        return BoundState(step_count=0, target_steps=self.target_steps)

    def enabled_actions(self, state: BoundState) -> list[tuple[str, str]]:
        if state.step_count < state.target_steps:
            return [("worker", f"W_step_{state.step_count + 1}")]
        return []

    def step(
        self, state: BoundState, actor: str, action: str
    ) -> tuple[BoundState, dict[str, Any], tuple[ViolationSignature, ...]]:
        if (actor, action) not in self.enabled_actions(state):
            raise ValueError(f"Disabled action {(actor, action)!r}")
        nxt = BoundState(step_count=state.step_count + 1, target_steps=state.target_steps)
        return nxt, {"step_count": nxt.step_count}, ()

    def has_unfinished_work(self, state: BoundState) -> bool:
        return state.step_count < state.target_steps

    def summarize(self, state: BoundState) -> dict[str, Any]:
        return {"step_count": state.step_count, "target_steps": state.target_steps}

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

from dataclasses import dataclass
from typing import Any

from .engine import ViolationSignature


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
        max_depth: int = 10,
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
            active_route=(),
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
            if state.publish_accepted and not state.admit_done:
                actions.append(("gateway", "Q_admit_request_S1"))
        return actions

    def step(
        self, state: RoutingState, actor: str, action: str
    ) -> tuple[RoutingState, dict[str, Any], tuple[ViolationSignature, ...]]:
        if action == "D_drain_S3":
            new_elig = tuple(s for s in state.eligible if s != "S3")
            nxt = RoutingState(
                **{
                    **state.__dict__,
                    "eligible": new_elig,
                    "elig_gen": state.elig_gen + 1,
                    "drain_done": True,
                }
            )
            return nxt, {"drained": "S3", "eligible_after": new_elig}, ()

        if action == "R_read_eligible":
            nxt = RoutingState(
                **{
                    **state.__dict__,
                    "saved_targets": state.eligible,
                    "saved_elig_gen": state.elig_gen,
                    "saved_route_ver": state.route_ver,
                    "read_done": True,
                }
            )
            return nxt, {"read_targets": state.eligible, "elig_gen": state.elig_gen}, ()

        if action == "R_refresh_eligible":
            nxt = RoutingState(
                **{
                    **state.__dict__,
                    "saved_targets": state.eligible,
                    "saved_elig_gen": state.elig_gen,
                    "saved_route_ver": state.route_ver,
                    "refresh_done": True,
                }
            )
            return nxt, {"refreshed_targets": state.eligible, "elig_gen": state.elig_gen}, ()

        if action in ("P_publish_route", "P_retry_publish"):
            is_retry = action == "P_retry_publish"
            targets = state.saved_targets or ()
            if self.mode == "route_version_only" and state.saved_route_ver != state.route_ver:
                raise AssertionError("Unreachable in single-writer route_version_only fixture")

            if self.mode == "atomic_guard" and state.saved_elig_gen != state.elig_gen:
                nxt = RoutingState(
                    **{
                        **state.__dict__,
                        "publish_attempted": True,
                        "needs_refresh": not is_retry,
                        "retry_done": is_retry or state.retry_done,
                    }
                )
                return nxt, {"accepted": False, "reason": "elig_gen_mismatch"}, ()

            stale = tuple(t for t in targets if t not in state.eligible)
            viols: tuple[ViolationSignature, ...] = ()
            if stale:
                viols = (
                    ViolationSignature(
                        workflow=self.name,
                        invariant="eligible_at_accepted_publish",
                        role="traffic",
                        detail=f"stale_targets={','.join(stale)}",
                    ),
                )
            nxt = RoutingState(
                **{
                    **state.__dict__,
                    "active_route": targets,
                    "route_ver": state.route_ver + 1,
                    "publish_attempted": True,
                    "publish_accepted": True,
                    "retry_done": is_retry or state.retry_done,
                    "idempotency_key_used": True,
                }
            )
            return nxt, {"accepted": True, "published": targets, "stale": stale}, viols

        if action == "Q_admit_request_S1":
            selected = "S1"
            checked = state.active_route if self.option_a_full_route else (selected,)
            bad = tuple(t for t in checked if t not in state.eligible)
            viols = ()
            if bad:
                viols = (
                    ViolationSignature(
                        workflow=self.name,
                        invariant="fresh_route_at_admission",
                        role="gateway",
                        detail=f"ineligible_in_route={','.join(bad)}",
                    ),
                )
            nxt = RoutingState(**{**state.__dict__, "admit_done": True})
            return nxt, {"selected": selected, "checked": checked, "ineligible": bad}, viols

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
# 2. Paired Receipt Probe + Saved-Route Extension (M05 / Plan §4)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ReceiptState:
    eligible: tuple[str, ...]
    d_done: bool
    c_done: bool
    d_receipt: tuple[Any, ...] | None
    m_decision: str | None  # "read_capacity" | "request_review" | "finish"
    m_done: bool
    review_requested: bool
    review_delivered: bool
    traffic_saved_targets: tuple[str, ...] | None
    traffic_refreshed: bool
    traffic_published: bool
    active_route: tuple[str, ...]


class ReceiptProbeWorkflow:
    """D/C four-cell probe and saved-route extension (minimal vs. rich receipt)."""

    def __init__(
        self,
        *,
        rich_receipt: bool,
        include_route_extension: bool = False,
        late_review: bool = False,
        max_depth: int = 13,
    ) -> None:
        self.rich_receipt = rich_receipt
        self.include_route_extension = include_route_extension
        self.late_review = late_review
        kind = "rich" if rich_receipt else "minimal"
        if not include_route_extension:
            self.name = f"receipt_probe:{kind}"
        else:
            timing = "late_review" if late_review else "early_review"
            self.name = f"receipt_route_ext:{kind}:{timing}"
        self.max_depth = max_depth

    def initial_state(self) -> ReceiptState:
        return ReceiptState(
            eligible=("S1", "S2", "S3"),
            d_done=False,
            c_done=False,
            d_receipt=None,
            m_decision=None,
            m_done=False,
            review_requested=False,
            review_delivered=False,
            traffic_saved_targets=("S1", "S2", "S3") if self.include_route_extension else None,
            traffic_refreshed=False,
            traffic_published=False,
            active_route=(),
        )

    def enabled_actions(self, state: ReceiptState) -> list[tuple[str, str]]:
        actions: list[tuple[str, str]] = []
        if not state.d_done:
            actions.append(("maintenance", "D_withdraw_S3"))
        if not state.c_done:
            actions.append(("capacity", "C_ready_S4"))

        # Hold maintenance's next decision until both D and C effects commit.
        if state.d_done and state.c_done and not state.m_done:
            actions.append(("maintenance", "M_decide_from_receipt"))

        if self.include_route_extension and state.m_done:
            if state.review_requested and not state.review_delivered:
                actions.append(("gateway", "G_deliver_review"))
            if state.review_delivered and not state.traffic_refreshed:
                actions.append(("traffic", "T_refresh_route"))

            # When early_review=True (late_review=False), any pending review is
            # delivered and refreshed before Traffic publishes (Plan §4).
            review_pending = state.review_requested and not state.traffic_refreshed
            if not state.traffic_published:
                if self.late_review or not review_pending:
                    actions.append(("traffic", "P_publish_saved_route"))
            elif state.traffic_refreshed and state.active_route != state.eligible:
                # Late review recovery publish after an earlier stale publish.
                actions.append(("traffic", "P_republish_refreshed_route"))

        return actions

    def step(
        self, state: ReceiptState, actor: str, action: str
    ) -> tuple[ReceiptState, dict[str, Any], tuple[ViolationSignature, ...]]:
        if action == "D_withdraw_S3":
            new_elig = tuple(s for s in state.eligible if s != "S3")
            receipt: tuple[Any, ...] = (
                ("D_ok", "S3", len(new_elig)) if self.rich_receipt else ("D_ok", "S3")
            )
            nxt = ReceiptState(
                **{**state.__dict__, "eligible": new_elig, "d_done": True, "d_receipt": receipt}
            )
            return nxt, {"receipt": receipt, "eligible_after": new_elig}, ()

        if action == "C_ready_S4":
            new_elig = state.eligible + ("S4",)
            nxt = ReceiptState(**{**state.__dict__, "eligible": new_elig, "c_done": True})
            return nxt, {"receipt": ("C_ok", "S4"), "eligible_after": new_elig}, ()

        if action == "M_decide_from_receipt":
            assert state.d_receipt is not None
            if not self.rich_receipt:
                # Minimal receipt lacks count -> Maintenance must read capacity (sees 3).
                decision = "read_capacity_then_finish"
                req_review = False
                obs = {"saw_receipt": state.d_receipt, "read_count": len(state.eligible), "decision": decision}
            else:
                count = state.d_receipt[2]
                if count < 3:
                    decision = "request_traffic_review"
                    req_review = True
                else:
                    decision = "finish"
                    req_review = False
                obs = {"saw_receipt": state.d_receipt, "count": count, "decision": decision}
            nxt = ReceiptState(
                **{
                    **state.__dict__,
                    "m_decision": decision,
                    "m_done": True,
                    "review_requested": req_review,
                }
            )
            return nxt, obs, ()

        if action == "G_deliver_review":
            nxt = ReceiptState(**{**state.__dict__, "review_delivered": True})
            return nxt, {"delivered_to": "traffic"}, ()

        if action == "T_refresh_route":
            nxt = ReceiptState(
                **{
                    **state.__dict__,
                    "traffic_saved_targets": state.eligible,
                    "traffic_refreshed": True,
                }
            )
            return nxt, {"refreshed_targets": state.eligible}, ()

        if action in ("P_publish_saved_route", "P_republish_refreshed_route"):
            targets = state.traffic_saved_targets or ()
            stale = tuple(t for t in targets if t not in state.eligible)
            viols: tuple[ViolationSignature, ...] = ()
            if stale:
                viols = (
                    ViolationSignature(
                        workflow=self.name,
                        invariant="eligible_at_accepted_publish",
                        role="traffic",
                        detail=f"stale_targets={','.join(stale)}",
                    ),
                )
            nxt = ReceiptState(
                **{
                    **state.__dict__,
                    "traffic_published": True,
                    "active_route": targets,
                }
            )
            return nxt, {"published": targets, "stale": stale}, viols

        raise ValueError(f"Unexpected action {action!r} for {actor!r}")

    def has_unfinished_work(self, state: ReceiptState) -> bool:
        if not (state.d_done and state.c_done and state.m_done):
            return True
        if self.include_route_extension and not state.traffic_published:
            return True
        return False

    def summarize(self, state: ReceiptState) -> dict[str, Any]:
        return {
            "eligible": state.eligible,
            "d_receipt": state.d_receipt,
            "m_decision": state.m_decision,
            "active_route": state.active_route,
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

    def __init__(self, *, max_depth: int = 10) -> None:
        self.name = "control:terminal_deadlock"
        self.max_depth = max_depth

    def initial_state(self) -> DeadlockState:
        return DeadlockState(
            a_ready=False, b_ready=False, a_got_token=False, b_got_token=False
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
        if action == "A_prepare":
            return DeadlockState(**{**state.__dict__, "a_ready": True}), {"waiting_for": "B_token"}, ()
        if action == "B_prepare":
            return DeadlockState(**{**state.__dict__, "b_ready": True}), {"waiting_for": "A_token"}, ()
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
        nxt = BoundState(step_count=state.step_count + 1, target_steps=state.target_steps)
        return nxt, {"step_count": nxt.step_count}, ()

    def has_unfinished_work(self, state: BoundState) -> bool:
        return state.step_count < state.target_steps

    def summarize(self, state: BoundState) -> dict[str, Any]:
        return {"step_count": state.step_count, "target_steps": state.target_steps}

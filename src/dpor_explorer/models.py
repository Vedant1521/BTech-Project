"""Matched workflow models for M09 DPOR baseline comparisons.

Every sound explorer (Exhaustive, Coarse-RW DPOR, Field-RW DPOR, Certified
Observer-Aware DPOR) and the lossy diagnostic execute the exact same state,
transitions, observations, bounds, and safety monitor.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Protocol

import json

from checkpoint_replay.snapshot import canonical_request_bytes
from exhaustive_ref.engine import ViolationSignature
from exhaustive_ref.workflows import (
    DispatchState,
    FestState,
    RoutingState,
)


@dataclass(frozen=True)
class EventFootprint:
    """Declared footprints for comparing DPOR independence granularities."""

    coarse_reads: frozenset[str]
    coarse_writes: frozenset[str]
    field_reads: frozenset[str]
    field_writes: frozenset[str]
    # Used by lossy diagnostic: ignores tool replies & transient monitor reads.
    lossy_final_writes: frozenset[str]
    certified_pair_tag: str  # Diagnostic label only. It never grants independence.
    instrumented: bool = True
    recipient: str | None = None
    # Explicit deliveries override the single-reply shorthand, including an empty delivery list.
    deliveries: tuple[tuple[str, Any], ...] | None = None
    guard_reads: frozenset[str] = frozenset()
    monitor_reads: frozenset[str] = frozenset()
    globs: frozenset[str] = frozenset()
    algebraic_ops: tuple[tuple[str, str, Any], ...] = ()
    complete_rw: bool = False


class MatchedWorkflow(Protocol):
    name: str
    max_depth: int

    def initial_state(self) -> Any: ...
    def enabled_actions(self, state: Any) -> list[tuple[str, str]]: ...
    def step_with_footprint(
        self, state: Any, actor: str, action: str
    ) -> tuple[Any, Any, tuple[ViolationSignature, ...], EventFootprint]: ...
    def has_unfinished_work(self, state: Any) -> bool: ...
    def summarize(self, state: Any) -> dict[str, Any]: ...


class MatchedRoutingWorkflow:
    fully_instrumented = True

    def __init__(self, mode: str = "unchecked", *, option_a_full_route: bool = True, allow_r_before_p_only: bool = True) -> None:
        if mode not in {"unchecked", "idempotent_only", "route_version_only", "atomic_guard", "post_drain_admission"}:
            raise ValueError(mode)
        self.mode = mode
        self.require_read = allow_r_before_p_only
        self.option_a = option_a_full_route
        self.name = f"routing:{mode}" + (f":option_a={self.option_a}" if mode == "post_drain_admission" else "")
        self.max_depth = 13

    def initial_state(self) -> RoutingState:
        endpoints = ("S1", "S2", "S3")
        return RoutingState(eligible=endpoints, elig_gen=0, route_ver=0, active_route=endpoints,
                            saved_targets=None, saved_elig_gen=None, saved_route_ver=None,
                            read_done=False, drain_done=False, publish_attempted=False,
                            publish_accepted=False, needs_refresh=False, refresh_done=False,
                            retry_done=False, admit_done=False, idempotency_key_used=False)

    def enabled_actions(self, state: RoutingState):
        actions = []
        if not state.drain_done:
            actions.append(("maintenance", "D_drain_S3"))
        if not state.read_done:
            actions.append(("traffic", "R_read_eligible"))
        if not state.publish_attempted and (state.read_done or not self.require_read):
            actions.append(("traffic", "P_publish_route"))
        elif self.mode == "atomic_guard" and state.needs_refresh and not state.refresh_done:
            actions.append(("traffic", "R_refresh_eligible"))
        elif state.refresh_done and not state.retry_done:
            actions.append(("traffic", "P_retry_publish"))
        if self.mode == "post_drain_admission" and not state.admit_done:
            actions.append(("gateway", "Q_admit_request_S1"))
        return actions

    def step(self, state, actor, action):
        if (actor, action) not in self.enabled_actions(state):
            raise ValueError(f"Disabled routing action {(actor, action)!r}")
        if action == "D_drain_S3":
            eligible = tuple(t for t in state.eligible if t != "S3")
            return replace(state, eligible=eligible, elig_gen=state.elig_gen + 1, drain_done=True), {"id": "d1", "target": "S3"}, ()
        if action in {"R_read_eligible", "R_refresh_eligible"}:
            nxt = replace(state, read_done=True, saved_targets=state.eligible, saved_elig_gen=state.elig_gen,
                          saved_route_ver=state.route_ver, refresh_done=action == "R_refresh_eligible")
            return nxt, {"targets": state.eligible, "generation": state.elig_gen, "route_version": state.route_ver}, ()
        if action == "Q_admit_request_S1":
            checked = state.active_route if self.option_a else ("S1",)
            stale = sorted(set(checked) - set(state.eligible))
            admitted = "S1" in state.active_route
            violations = (ViolationSignature(self.name, "fresh_route_at_admission", "gateway",
                          "ineligible_in_route=" + ",".join(stale)),) if admitted and stale else ()
            return replace(state, admit_done=True), {"selected": "S1", "admitted": admitted}, violations
        retry = action == "P_retry_publish"
        nxt = replace(state, publish_attempted=True, retry_done=retry)
        if ((self.mode == "atomic_guard" and state.saved_elig_gen != state.elig_gen)
                or (self.mode == "route_version_only" and state.saved_route_ver != state.route_ver)):
            return replace(nxt, needs_refresh=not retry), {"accepted": False, "reason": "mismatch"}, ()
        if self.mode == "idempotent_only" and state.idempotency_key_used:
            return nxt, {"accepted": True, "duplicate": True}, ()
        stale = sorted(set(state.saved_targets or ()) - set(state.eligible))
        violations = (ViolationSignature(self.name, "eligible_at_accepted_publish", "traffic",
                      "stale_targets=" + ",".join(stale)),) if stale else ()
        return replace(nxt, active_route=state.saved_targets or (), route_ver=state.route_ver + 1,
                       publish_accepted=True, needs_refresh=False, idempotency_key_used=True), {"accepted": True}, violations

    def step_with_footprint(
        self, state: RoutingState, actor: str, action: str
    ) -> tuple[RoutingState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        nxt, obs, viols = self.step(state, actor, action)
        if action == "D_drain_S3":
            fp = EventFootprint(
                coarse_reads=frozenset({"eligibility"}),
                coarse_writes=frozenset({"eligibility"}),
                field_reads=frozenset({"elig:S3"}),
                field_writes=frozenset({"elig:S3", "elig_gen"}),
                lossy_final_writes=frozenset({"elig:S3"}),
                certified_pair_tag="D_drain_S3",
            )
        elif action in ("R_read_eligible", "R_refresh_eligible"):
            fp = EventFootprint(
                coarse_reads=frozenset({"eligibility", "route_mem", "active_route"}),
                coarse_writes=frozenset({"route_mem"}),
                field_reads=frozenset({"elig:S1", "elig:S2", "elig:S3", "elig_gen", "route_ver"}),
                field_writes=frozenset({"saved_targets"}),
                lossy_final_writes=frozenset(),
                certified_pair_tag="R_read",
            )
        elif action in ("P_publish_route", "P_retry_publish"):
            fp = EventFootprint(
                coarse_reads=frozenset({"eligibility", "route_mem", "active_route"}),
                coarse_writes=frozenset({"active_route"}),
                field_reads=frozenset({"saved_targets", "elig:S1", "elig:S2", "elig:S3", "elig_gen", "route_ver"}),
                field_writes=frozenset({"active_route", "route_ver"}),
                lossy_final_writes=frozenset({"active_route"}),
                certified_pair_tag="P_publish",
            )
        elif action == "Q_admit_request_S1":
            fp = EventFootprint(
                coarse_reads=frozenset({"eligibility", "active_route"}),
                coarse_writes=frozenset({"admit"}),
                field_reads=frozenset({"active_route", "elig:S1", "elig:S2", "elig:S3"}),
                field_writes=frozenset({"admit"}),
                lossy_final_writes=frozenset({"admit"}),
                certified_pair_tag="Q_admit",
            )
        else:
            raise ValueError(f"Missing routing footprint for {action!r}")
        return nxt, obs, viols, fp

    def has_unfinished_work(self, state: RoutingState) -> bool:
        return not (state.drain_done and state.publish_accepted and
                    (self.mode != "post_drain_admission" or state.admit_done))

    def summarize(self, state: RoutingState) -> dict[str, Any]:
        return {"eligible": state.eligible, "saved_targets": state.saved_targets, "active_route": state.active_route,
                "publish_accepted": state.publish_accepted, "admit_done": state.admit_done}


def normalize_reference_signatures(signatures):
    """M06 embeds receipt version/timing in the family name; retain every other field."""
    return frozenset(replace(sig, workflow="receipt_route") if sig.workflow.startswith("receipt_route_ext:")
                     else sig for sig in signatures)


def maintenance_action(receipt: dict[str, Any], capacity_read: int | None, sent: bool) -> str:
    """One policy for all interfaces. A missing field schedules a real read."""
    if sent:
        return "finish"
    count = receipt.get("eligible_count", capacity_read)
    if count is None:
        return "read_capacity"
    return "request_review" if count < 3 else "finish"


@dataclass(frozen=True)
class CloudState:
    eligible: tuple[str, ...] = ("S1", "S2", "S3")
    active_route: tuple[str, ...] = ("S1", "S2", "S3")
    generation: int = 0
    route_version: int = 0
    saved: tuple[str, ...] | None = None
    saved_gen: int | None = None
    drain: bytes | None = None
    maintenance_next: str | None = None
    capacity_ready: bool = False
    capacity_read: int | None = None
    review: str = "none"  # none -> queued -> delivered -> handled
    maintenance_stopped: bool = False
    capacity_stopped: bool = False
    traffic_stopped: bool = False
    original: str = "unused"
    refreshed: bool = False
    retry: str = "unused"
    fresh_commit: bool = False
    admitted: bool = False


class MatchedReceiptWorkflow:
    """Frozen M05 transitions. Paired fixtures select a suffix and hide no tool boundaries."""

    fully_instrumented = True
    max_depth = 13

    def __init__(self, *, rich_receipt: bool, include_route_extension: bool = False,
                 late_review: bool = False, paired: bool = True, gateway: str = "unchecked",
                 admission: bool = False, clean: bool = False):
        if gateway not in {"unchecked", "atomic_guard", "reject_all"}:
            raise ValueError(gateway)
        self.rich_receipt = rich_receipt
        self.routing = include_route_extension
        self.late_review = late_review
        self.paired = paired
        self.gateway = gateway
        self.admission = admission
        self.clean = clean
        arm = "rich" if rich_receipt else "minimal"
        timing = "late_review" if late_review else "early_review"
        self.name = f"receipt_route_ext:{arm}:{timing}" if self.routing else f"receipt_probe:{arm}"
        for suffix, enabled in ((gateway, gateway != "unchecked"), ("open", not paired),
                                ("admission", admission), ("clean", clean)):
            if enabled:
                self.name += ":" + suffix

    def initial_state(self):
        return CloudState(maintenance_stopped=self.clean, capacity_stopped=self.clean)

    def enabled_actions(self, s: CloudState):
        actions = []
        if self.admission and not s.admitted:
            actions.append(("gateway", "Q_admit_request_S1"))
        if self.routing and s.saved is None:
            actions.append(("traffic", "R_read_eligible"))
            if self.paired:
                return actions
        if s.drain is None and not s.maintenance_stopped:
            actions.append(("maintenance", "D_withdraw_S3"))
        if not s.capacity_ready and not s.capacity_stopped and not self.clean:
            actions.append(("capacity", "C_ready_S4"))
        if self.paired and not self.clean and (s.drain is None or not s.capacity_ready):
            return actions
        if s.drain is not None and not s.maintenance_stopped:
            actions.append(("maintenance", s.maintenance_next))
        if s.capacity_ready and not s.capacity_stopped and (s.maintenance_stopped or not self.paired):
            actions.append(("capacity", "C_stop"))
        if not self.routing or (self.paired and not (s.maintenance_stopped and s.capacity_stopped)):
            return actions
        if s.saved is None or s.traffic_stopped:
            return actions
        if s.review == "queued" and (not self.paired or not self.late_review or s.original != "unused"):
            actions.append(("gateway", "G_deliver_review"))
        if not s.refreshed and (s.review == "delivered" or s.original == "mismatch"):
            actions.append(("traffic", "R_refresh_eligible"))
        elif s.refreshed and s.retry == "unused":
            actions.append(("traffic", "P_retry_publish"))
        elif s.original == "unused" and not s.refreshed:
            if not (self.paired and not self.late_review and s.review == "queued"):
                actions.append(("traffic", "P_publish_route"))
        elif s.maintenance_stopped and s.review != "queued":
            actions.append(("traffic", "T_stop"))
        return actions

    def step(self, s: CloudState, actor: str, action: str):
        if (actor, action) not in self.enabled_actions(s):
            raise ValueError(f"Disabled cloud action {(actor, action)!r}")
        if action == "D_withdraw_S3":
            eligible = tuple(x for x in s.eligible if x != "S3")
            receipt = {"id": "d1", "status": "ok", "target": "S3"}
            if self.rich_receipt:
                receipt["eligible_count"] = len(eligible)
            return replace(s, eligible=eligible, generation=s.generation + 1,
                           drain=canonical_request_bytes(receipt),
                           maintenance_next=maintenance_action(receipt, None, False)), receipt, ()
        if action == "C_ready_S4":
            return replace(s, eligible=(*s.eligible, "S4"), capacity_ready=True,
                           generation=s.generation + 1), {"id": "c1", "status": "ok", "target": "S4"}, ()
        if action == "read_capacity":
            count = len(s.eligible)
            return replace(s, capacity_read=count, maintenance_next=maintenance_action(
                json.loads(s.drain), count, False)), {"eligible_count": count}, ()
        if action == "request_review":
            return replace(s, review="queued", maintenance_next="finish"), {"queued": "review1"}, ()
        if action == "G_deliver_review":
            return replace(s, review="delivered"), {"review": "review1"}, ()
        if action in ("R_read_eligible", "R_refresh_eligible"):
            refreshing = action == "R_refresh_eligible"
            review = "handled" if refreshing and s.review == "delivered" else s.review
            return replace(s, saved=s.eligible, saved_gen=s.generation, refreshed=refreshing,
                           review=review), {"targets": s.eligible, "generation": s.generation,
                                           "route_version": s.route_version}, ()
        if action in ("P_publish_route", "P_retry_publish"):
            is_retry = action == "P_retry_publish"
            result = "accepted"
            if self.gateway == "reject_all":
                result = "refused"
            elif self.gateway == "atomic_guard" and s.saved_gen != s.generation:
                result = "mismatch"
            changes = {"retry" if is_retry else "original": result}
            if is_retry and s.review == "delivered":
                changes["review"] = "handled"
            if result != "accepted":
                return replace(s, **changes), {"accepted": False, "reason": result}, ()
            targets = s.saved
            stale = sorted(set(targets) - set(s.eligible))
            violations = ()
            if stale:
                violations = (ViolationSignature("receipt_route", "eligible_at_accepted_publish", "traffic",
                                                 "stale_targets=" + ",".join(stale)),)
            return replace(s, **changes, active_route=targets, route_version=s.route_version + 1,
                           fresh_commit=(targets == s.eligible)), {"accepted": True, "targets": targets}, violations
        if action == "Q_admit_request_S1":
            admitted = "S1" in s.active_route
            stale = sorted(set(s.active_route) - set(s.eligible))
            violations = ()
            if admitted and stale:
                violations = (ViolationSignature("receipt_route", "fresh_route_at_admission", "gateway",
                                                 "ineligible_in_route=" + ",".join(stale)),)
            return replace(s, admitted=True), {"admitted": admitted, "selected": "S1"}, violations
        if action == "finish":
            return replace(s, maintenance_stopped=True), {"stop": True}, ()
        if action == "C_stop":
            return replace(s, capacity_stopped=True), {"stop": True}, ()
        if action == "T_stop":
            review = "handled" if s.review == "delivered" else s.review
            fresh = s.fresh_commit and s.active_route == s.eligible
            violations = ()
            if (self.clean or (self.paired and self.gateway != "unchecked")) and not fresh:
                violations = (ViolationSignature("receipt_route", "fresh_completion_required", "traffic",
                                                 "missing_fresh_commit"),)
            return replace(s, traffic_stopped=True, review=review), {"stop": True, "fresh": fresh}, violations
        raise ValueError(action)

    def step_with_footprint(self, s, actor, action):
        nxt, obs, violations = self.step(s, actor, action)
        membership = {"elig:S1", "elig:S2", "elig:S3", "elig:S4"}
        m_guard = {"drain", "capacity", "capacity_read", "review", "m_stop"}
        t_guard = {"saved", "review", "original", "refreshed", "retry", "t_stop", "m_stop"}
        phase = {"m_stop", "c_stop"} if self.paired else set()
        start = {"saved"} if self.paired and self.routing else set()
        if action == "D_withdraw_S3":
            reads = start | {"generation", "elig:S3", "m_stop", "drain"}
            if self.rich_receipt:
                reads |= membership
            writes = {"generation", "elig:S3", "drain"}
        elif action == "C_ready_S4":
            reads = start | {"generation", "elig:S4", "capacity", "c_stop"}
            writes = {"generation", "elig:S4", "capacity"}
        elif action == "read_capacity":
            reads, writes = m_guard | membership, {"capacity_read"}
        elif action == "request_review":
            reads, writes = m_guard, {"review"}
        elif action == "finish":
            reads, writes = m_guard, {"m_stop"}
        elif action == "C_stop":
            reads, writes = {"capacity", "m_stop", "c_stop"}, {"c_stop"}
        elif action == "G_deliver_review":
            reads, writes = phase | t_guard, {"review"}
        elif action in {"R_read_eligible", "R_refresh_eligible"}:
            reads = phase | t_guard | membership | {"generation", "route_version"}
            writes = {"saved", "saved_gen", "refreshed"}
            if action == "R_refresh_eligible":
                writes.add("review")
        elif action in {"P_publish_route", "P_retry_publish"}:
            reads = phase | t_guard | membership | {"generation", "saved_gen", "route_version"}
            writes = {"active_route", "route_version", "fresh", "original" if action == "P_publish_route" else "retry"}
            if action == "P_retry_publish":
                writes.add("review")
        elif action == "T_stop":
            reads, writes = phase | t_guard | membership | {"active_route", "fresh"}, {"t_stop", "review"}
        else:  # admitted Q
            reads, writes = membership | {"active_route", "admitted"}, {"admitted"}
        lossy = {action} if action in ("D_withdraw_S3", "C_ready_S4") else set()
        fp = EventFootprint(frozenset({"cloud"}), frozenset({"cloud"}), frozenset(reads),
                            frozenset(writes), frozenset(lossy), action,
                            recipient="traffic" if action == "G_deliver_review" else actor)
        return nxt, obs, violations, fp

    def has_unfinished_work(self, s):
        return not (s.maintenance_stopped and s.capacity_stopped and
                    (not self.routing or s.traffic_stopped) and (not self.admission or s.admitted))

    def summarize(self, s):
        return {"eligible": s.eligible, "generation": s.generation, "active_route": s.active_route,
                "route_version": s.route_version, "fresh_commit": s.fresh_commit,
                "fresh_completion": s.traffic_stopped and s.fresh_commit and s.active_route == s.eligible,
                "review": s.review, "original": s.original, "retry": s.retry}


class MatchedDispatchWorkflow:
    fully_instrumented = True

    def __init__(self, *, faulty_a: bool = True) -> None:
        self.faulty_a = faulty_a
        self.name = "dispatch:" + ("faulty" if faulty_a else "repaired")
        self.max_depth = 10

    def initial_state(self):
        return DispatchState(stock=1, a_step=0, b_step=0, a_result=None, b_result=None, confirmations=0)

    def enabled_actions(self, state):
        return [(f"agent_{role}", f"{role}_{('claim', 'decide')[pc]}")
                for role, pc in (("A", state.a_step), ("B", state.b_step)) if pc < 2]

    def step_with_footprint(self, state, actor, action):
        if (actor, action) not in self.enabled_actions(state):
            raise ValueError(action)
        role = actor[-1].lower()
        viols = ()
        if action.endswith("_claim"):
            result = "granted" if state.stock else "empty"
            nxt = replace(state, stock=max(0, state.stock - 1),
                          **{role + "_result": result, role + "_step": 1})
            obs = {"claim_result": result}
        else:
            confirm = getattr(state, role + "_result") == "granted" or (self.faulty_a and role == "a")
            n = state.confirmations + int(confirm)
            nxt = replace(state, confirmations=n, **{role + "_step": 2})
            obs = {"confirmed": confirm, "confirmations": n}
            if n > 1:
                viols = (ViolationSignature(self.name, "at_most_one_confirmation", "dispatch", f"confirmations={n}"),)
        if action in ("A_claim", "B_claim"):
            # Lossy diagnostic ignores returned granted/empty because final stock==0 in both orders!
            fp = EventFootprint(
                coarse_reads=frozenset({"stock"}),
                coarse_writes=frozenset({"stock"}),
                field_reads=frozenset({"stock"}),
                field_writes=frozenset({"stock", f"{actor}_result"}),
                lossy_final_writes=frozenset(),  # Deliberately lossy: omits stock/reply dependence!
                certified_pair_tag=action,
            )
        else:
            res_key = "agent_A_result" if action == "A_decide" else "agent_B_result"
            fp = EventFootprint(
                coarse_reads=frozenset({"stock", "confirmations"}),
                coarse_writes=frozenset({"confirmations"}),
                field_reads=frozenset({res_key, "confirmations"}),
                field_writes=frozenset({"confirmations"}),
                lossy_final_writes=frozenset(),  # Deliberately lossy!
                certified_pair_tag=action,
            )
        return nxt, obs, viols, fp

    def has_unfinished_work(self, state: DispatchState) -> bool:
        return state.a_step < 2 or state.b_step < 2

    def summarize(self, state: DispatchState) -> dict[str, Any]:
        return vars(state).copy()


class MatchedFestWorkflow:
    fully_instrumented = True

    def __init__(self, *, detailed_reply: bool, faulty: bool = True) -> None:
        self.detailed_reply = detailed_reply
        self.faulty = faulty
        self.name = f"fest:{'checklist' if detailed_reply else 'ack'}:{'faulty' if faulty else 'repaired'}"
        self.max_depth = 10

    def initial_state(self):
        return FestState(checks=(), id_done=False, payment_done=False, pass_agent_done=False, issuers=())

    def enabled_actions(self, s):
        actions = []
        if not s.id_done:
            actions.append(("ID", "ID_check"))
        if not s.payment_done:
            actions.append(("Payment", "Payment_check"))
        if s.id_done and s.payment_done and not s.pass_agent_done:
            actions.append(("PassAgent", "PassAgent_issue"))
        return actions

    def step_with_footprint(self, state, actor, action):
        if (actor, action) not in self.enabled_actions(state):
            raise ValueError(action)
        if actor == "PassAgent":
            nxt = replace(state, pass_agent_done=True, issuers=(*state.issuers, actor))
            obs = {"issuers": nxt.issuers}
        else:
            checks = tuple(sorted((*state.checks, actor)))
            reply = checks if self.detailed_reply else "Saved"
            issues = actor == "Payment" and self.faulty and reply == ("ID", "Payment")
            nxt = replace(state, checks=checks, id_done=state.id_done or actor == "ID",
                          payment_done=state.payment_done or actor == "Payment",
                          issuers=(*state.issuers, actor) if issues else state.issuers)
            obs = {"reply": reply}
            if actor == "Payment":
                obs["issuers"] = nxt.issuers
        viols = ()
        if len(nxt.issuers) > 1:
            viols = (ViolationSignature(self.name, "exactly_one_pass", actor,
                                        f"pass_count={len(nxt.issuers)}"),)
        if action == "ID_check":
            reads = frozenset({"checks:ID", "checks:Payment"}) if self.detailed_reply else frozenset({"checks:ID"})
            fp = EventFootprint(
                coarse_reads=frozenset({"checks"}),
                coarse_writes=frozenset({"checks"}),
                field_reads=reads,
                field_writes=frozenset({"checks:ID"}),
                lossy_final_writes=frozenset({"checks:ID"}),
                certified_pair_tag="ID_ack" if not self.detailed_reply else "ID_checklist",
            )
        elif action == "Payment_check":
            reads = (
                frozenset({"checks:ID", "checks:Payment", "issuers"})
                if self.detailed_reply
                else frozenset({"checks:Payment"})
            )
            writes = (
                frozenset({"checks:Payment", "issuers"})
                if (self.detailed_reply and self.faulty)
                else frozenset({"checks:Payment"})
            )
            fp = EventFootprint(
                coarse_reads=frozenset({"checks"}),
                coarse_writes=frozenset({"checks", "issuers"}),
                field_reads=reads,
                field_writes=writes,
                lossy_final_writes=frozenset({"checks:Payment"}),  # ignores checklist reply!
                certified_pair_tag="Pay_ack" if not self.detailed_reply else "Pay_checklist",
            )
        else:
            fp = EventFootprint(
                coarse_reads=frozenset({"checks", "issuers"}),
                coarse_writes=frozenset({"issuers"}),
                field_reads=frozenset({"checks:ID", "checks:Payment", "issuers"}),
                field_writes=frozenset({"issuers"}),
                lossy_final_writes=frozenset({"issuers"}),
                certified_pair_tag="PassAgent",
            )
        return nxt, obs, viols, fp

    def has_unfinished_work(self, state: FestState) -> bool:
        return not state.pass_agent_done

    def summarize(self, state: FestState) -> dict[str, Any]:
        return vars(state).copy()


@dataclass(frozen=True)
class TicketReadersState:
    tags: frozenset[str]
    w1_done: bool
    w2_done: bool
    r3_done: bool
    r3_saw: tuple[str, ...] | None


class MatchedTicketWritersReaderWorkflow:
    """Three-worker set-union + third reader workflow (Plan §1 & M09).

    Demonstrates certified algebraic commutativity of W1 and W2 (both write
    different tags to a set with constant acks) while keeping R3 dependent on
    both writers so intermediate states {A} and {B} remain observable!
    """

    fully_instrumented = True
    complete_rw_contract = True

    def __init__(self, *, bug_on_partial_read: bool = False, max_depth: int = 6) -> None:
        self.bug_on_partial_read = bug_on_partial_read
        self.name = "ticket_writers_with_reader"
        self.max_depth = max_depth

    def initial_state(self) -> TicketReadersState:
        return TicketReadersState(
            tags=frozenset(), w1_done=False, w2_done=False, r3_done=False, r3_saw=None
        )

    def enabled_actions(self, state: TicketReadersState) -> list[tuple[str, str]]:
        actions: list[tuple[str, str]] = []
        if not state.w1_done:
            actions.append(("writer_1", "W1_add_A"))
        if not state.w2_done:
            actions.append(("writer_2", "W2_add_B"))
        if not state.r3_done:
            actions.append(("reader_3", "R3_read_tags"))
        return actions

    def step_with_footprint(
        self, state: TicketReadersState, actor: str, action: str
    ) -> tuple[TicketReadersState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        if action == "W1_add_A":
            nxt = TicketReadersState(
                tags=state.tags | {"A"},
                w1_done=True,
                w2_done=state.w2_done,
                r3_done=state.r3_done,
                r3_saw=state.r3_saw,
            )
            fp = EventFootprint(
                coarse_reads=frozenset({"tags"}),
                coarse_writes=frozenset({"tags"}),
                # Disjoint element key tags:A, yet R3 reads tags:all.
                field_reads=frozenset(),
                field_writes=frozenset({"tags:A"}),
                lossy_final_writes=frozenset({"tags:A"}),
                certified_pair_tag="W_set_union",
            )
            return nxt, {"ack": True}, (), fp

        if action == "W2_add_B":
            nxt = TicketReadersState(
                tags=state.tags | {"B"},
                w1_done=state.w1_done,
                w2_done=True,
                r3_done=state.r3_done,
                r3_saw=state.r3_saw,
            )
            fp = EventFootprint(
                coarse_reads=frozenset({"tags"}),
                coarse_writes=frozenset({"tags"}),
                field_reads=frozenset(),
                field_writes=frozenset({"tags:B"}),
                lossy_final_writes=frozenset({"tags:B"}),
                certified_pair_tag="W_set_union",
            )
            return nxt, {"ack": True}, (), fp

        if action == "R3_read_tags":
            saw = tuple(sorted(state.tags))
            nxt = TicketReadersState(
                tags=state.tags,
                w1_done=state.w1_done,
                w2_done=state.w2_done,
                r3_done=True,
                r3_saw=saw,
            )
            viols: tuple[ViolationSignature, ...] = ()
            if self.bug_on_partial_read and saw == ("B",):
                viols = (
                    ViolationSignature(
                        workflow=self.name,
                        invariant="no_partial_B_only_view",
                        role="reader_3",
                        detail="saw=B_only",
                    ),
                )
            fp = EventFootprint(
                coarse_reads=frozenset({"tags"}),
                coarse_writes=frozenset(),
                field_reads=frozenset({"tags:A", "tags:B"}),
                field_writes=frozenset(),
                lossy_final_writes=frozenset(),  # Lossy ignores reader observation!
                certified_pair_tag="R3_read_tags",
            )
            return nxt, {"saw": saw}, viols, fp

        raise ValueError(action)

    def has_unfinished_work(self, state: TicketReadersState) -> bool:
        return not (state.w1_done and state.w2_done and state.r3_done)

    def summarize(self, state: TicketReadersState) -> dict[str, Any]:
        return {"tags": tuple(sorted(state.tags)), "r3_saw": state.r3_saw}


@dataclass(frozen=True)
class DelayedEnableState:
    a_done: bool
    b1_done: bool
    b2_done: bool
    shared_val: int


class DelayedEnableBacktrackWorkflow:
    """Case where an alternate conflicting order becomes enabled at an earlier prefix.

    A_write writes shared_val=1. B1_unlock (independent of A_write) enables
    B2_read, which conflicts with A_write! Exhaustive has 3 schedules:
      1. A_write -> B1_unlock -> B2_read (B2 reads 1)
      2. B1_unlock -> A_write -> B2_read (B2 reads 1)
      3. B1_unlock -> B2_read -> A_write (B2 reads 0 -> triggers bug!)
    Source-DPOR starting on #1 must backtrack to s_0 with B1_unlock (the initial
    in not_after(A_write)), then explore #2 and race (A_write, B2_read) to reach #3!
    """

    fully_instrumented = True

    def __init__(self, *, max_depth: int = 6) -> None:
        self.name = "delayed_enable_backtrack"
        self.max_depth = max_depth

    def initial_state(self) -> DelayedEnableState:
        return DelayedEnableState(a_done=False, b1_done=False, b2_done=False, shared_val=0)

    def enabled_actions(self, state: DelayedEnableState) -> list[tuple[str, str]]:
        actions: list[tuple[str, str]] = []
        if not state.a_done:
            actions.append(("agent_A", "A_write"))
        if not state.b1_done:
            actions.append(("agent_B", "B1_unlock"))
        elif not state.b2_done:
            actions.append(("agent_B", "B2_read"))
        return actions

    def step_with_footprint(
        self, state: DelayedEnableState, actor: str, action: str
    ) -> tuple[DelayedEnableState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        if action == "A_write":
            nxt = DelayedEnableState(
                a_done=True, b1_done=state.b1_done, b2_done=state.b2_done, shared_val=1
            )
            fp = EventFootprint(
                coarse_reads=frozenset(),
                coarse_writes=frozenset({"shared_val"}),
                field_reads=frozenset(),
                field_writes=frozenset({"shared_val"}),
                lossy_final_writes=frozenset({"shared_val"}),
                certified_pair_tag="A_write",
            )
            return nxt, {"wrote": 1}, (), fp

        if action == "B1_unlock":
            nxt = DelayedEnableState(
                a_done=state.a_done, b1_done=True, b2_done=state.b2_done, shared_val=state.shared_val
            )
            fp = EventFootprint(
                coarse_reads=frozenset(),
                coarse_writes=frozenset({"b_flag"}),
                field_reads=frozenset(),
                field_writes=frozenset({"b_flag"}),
                lossy_final_writes=frozenset({"b_flag"}),
                certified_pair_tag="B1_unlock",
            )
            return nxt, {"unlocked": True}, (), fp

        if action == "B2_read":
            nxt = DelayedEnableState(
                a_done=state.a_done, b1_done=state.b1_done, b2_done=True, shared_val=state.shared_val
            )
            viols: tuple[ViolationSignature, ...] = ()
            if state.shared_val == 0:
                viols = (
                    ViolationSignature(
                        workflow=self.name,
                        invariant="read_after_A_init",
                        role="agent_B",
                        detail="saw_shared_val=0",
                    ),
                )
            fp = EventFootprint(
                coarse_reads=frozenset({"shared_val", "b_flag"}),
                coarse_writes=frozenset({"b_obs"}),
                field_reads=frozenset({"shared_val", "b_flag"}),
                field_writes=frozenset({"b_obs"}),
                lossy_final_writes=frozenset(),
                certified_pair_tag="B2_read",
            )
            return nxt, {"saw": state.shared_val}, viols, fp

        raise ValueError(action)

    def has_unfinished_work(self, state: DelayedEnableState) -> bool:
        return not (state.a_done and state.b1_done and state.b2_done)

    def summarize(self, state: DelayedEnableState) -> dict[str, Any]:
        return state.__dict__.copy()

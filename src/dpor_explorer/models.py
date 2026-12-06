"""Matched workflow models for M09 DPOR baseline comparisons.

Every sound explorer (Exhaustive, Coarse-RW DPOR, Field-RW DPOR, Certified
Observer-Aware DPOR) and the lossy diagnostic execute the exact same state,
transitions, observations, bounds, and safety monitor.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from exhaustive_ref.engine import ViolationSignature
from exhaustive_ref.workflows import (
    DispatchState,
    DispatchWorkflow,
    FestState,
    FestWorkflow,
    ReceiptProbeWorkflow,
    ReceiptState,
    RoutingState,
    RoutingWorkflow,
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
    certified_pair_tag: str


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
    def __init__(self, mode: str = "unchecked", *, option_a_full_route: bool = True) -> None:
        self._inner = RoutingWorkflow(mode, option_a_full_route=option_a_full_route)
        self.name = self._inner.name
        self.max_depth = self._inner.max_depth

    def initial_state(self) -> RoutingState:
        return self._inner.initial_state()

    def enabled_actions(self, state: RoutingState) -> list[tuple[str, str]]:
        return self._inner.enabled_actions(state)

    def step_with_footprint(
        self, state: RoutingState, actor: str, action: str
    ) -> tuple[RoutingState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        nxt, obs, viols = self._inner.step(state, actor, action)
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
                coarse_reads=frozenset({"eligibility", "route_mem"}),
                coarse_writes=frozenset({"route_mem"}),
                field_reads=frozenset({"elig:S1", "elig:S2", "elig:S3", "elig_gen"}),
                field_writes=frozenset({"saved_targets"}),
                lossy_final_writes=frozenset(),
                certified_pair_tag="R_read",
            )
        elif action in ("P_publish_route", "P_retry_publish"):
            fp = EventFootprint(
                coarse_reads=frozenset({"eligibility", "route_mem", "active_route"}),
                coarse_writes=frozenset({"active_route"}),
                field_reads=frozenset({"saved_targets", "elig:S1", "elig:S2", "elig:S3", "elig_gen"}),
                field_writes=frozenset({"active_route", "route_ver"}),
                lossy_final_writes=frozenset({"active_route"}),
                certified_pair_tag="P_publish",
            )
        else:  # Q_admit_request_S1
            fp = EventFootprint(
                coarse_reads=frozenset({"eligibility", "active_route"}),
                coarse_writes=frozenset({"admit"}),
                field_reads=frozenset({"active_route", "elig:S1", "elig:S2", "elig:S3"}),
                field_writes=frozenset({"admit"}),
                lossy_final_writes=frozenset({"admit"}),
                certified_pair_tag="Q_admit",
            )
        return nxt, obs, viols, fp

    def has_unfinished_work(self, state: RoutingState) -> bool:
        return self._inner.has_unfinished_work(state)

    def summarize(self, state: RoutingState) -> dict[str, Any]:
        return self._inner.summarize(state)


class MatchedReceiptWorkflow:
    def __init__(
        self,
        *,
        rich_receipt: bool,
        include_route_extension: bool = False,
        late_review: bool = False,
    ) -> None:
        self._inner = ReceiptProbeWorkflow(
            rich_receipt=rich_receipt,
            include_route_extension=include_route_extension,
            late_review=late_review,
        )
        self.rich_receipt = rich_receipt
        self.name = self._inner.name
        self.max_depth = self._inner.max_depth

    def initial_state(self) -> ReceiptState:
        return self._inner.initial_state()

    def enabled_actions(self, state: ReceiptState) -> list[tuple[str, str]]:
        return self._inner.enabled_actions(state)

    def step_with_footprint(
        self, state: ReceiptState, actor: str, action: str
    ) -> tuple[ReceiptState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        nxt, obs, viols = self._inner.step(state, actor, action)
        if action == "D_withdraw_S3":
            # Minimal D updates only S3; rich D also reads global eligible count!
            field_reads = (
                frozenset({"elig:S1", "elig:S2", "elig:S3", "elig:S4"})
                if self.rich_receipt
                else frozenset({"elig:S3"})
            )
            fp = EventFootprint(
                coarse_reads=frozenset({"eligibility"}),
                coarse_writes=frozenset({"eligibility", "m_receipt"}),
                field_reads=field_reads,
                field_writes=frozenset({"elig:S3", "m_receipt"}),
                lossy_final_writes=frozenset({"elig:S3"}),  # ignores reply count!
                certified_pair_tag="D_withdraw_min" if not self.rich_receipt else "D_withdraw_rich",
            )
        elif action == "C_ready_S4":
            fp = EventFootprint(
                coarse_reads=frozenset({"eligibility"}),
                coarse_writes=frozenset({"eligibility", "c_receipt"}),
                field_reads=frozenset({"elig:S4"}),
                field_writes=frozenset({"elig:S4", "c_receipt"}),
                lossy_final_writes=frozenset({"elig:S4"}),
                certified_pair_tag="C_ready",
            )
        elif action == "M_decide_from_receipt":
            fp = EventFootprint(
                coarse_reads=frozenset({"eligibility", "m_receipt"}),
                coarse_writes=frozenset({"review_inbox", "m_decision"}),
                field_reads=frozenset({"m_receipt", "elig:S1", "elig:S2", "elig:S3", "elig:S4"}),
                field_writes=frozenset({"review_inbox", "m_decision"}),
                lossy_final_writes=frozenset({"m_decision"}),
                certified_pair_tag="M_decide",
            )
        elif action == "G_deliver_review":
            fp = EventFootprint(
                coarse_reads=frozenset({"review_inbox"}),
                coarse_writes=frozenset({"review_inbox"}),
                field_reads=frozenset({"review_inbox"}),
                field_writes=frozenset({"review_delivered"}),
                lossy_final_writes=frozenset({"review_delivered"}),
                certified_pair_tag="G_deliver",
            )
        elif action == "T_refresh_route":
            fp = EventFootprint(
                coarse_reads=frozenset({"eligibility", "review_inbox"}),
                coarse_writes=frozenset({"saved_targets"}),
                field_reads=frozenset({"review_delivered", "elig:S1", "elig:S2", "elig:S3", "elig:S4"}),
                field_writes=frozenset({"saved_targets"}),
                lossy_final_writes=frozenset({"saved_targets"}),
                certified_pair_tag="T_refresh",
            )
        else:  # P_publish_saved_route / P_republish_refreshed_route
            fp = EventFootprint(
                coarse_reads=frozenset({"eligibility", "saved_targets", "active_route"}),
                coarse_writes=frozenset({"active_route"}),
                field_reads=frozenset({"saved_targets", "elig:S1", "elig:S2", "elig:S3", "elig:S4"}),
                field_writes=frozenset({"active_route"}),
                lossy_final_writes=frozenset({"active_route"}),
                certified_pair_tag="P_publish",
            )
        return nxt, obs, viols, fp

    def has_unfinished_work(self, state: ReceiptState) -> bool:
        return self._inner.has_unfinished_work(state)

    def summarize(self, state: ReceiptState) -> dict[str, Any]:
        return self._inner.summarize(state)


class MatchedDispatchWorkflow:
    def __init__(self, *, faulty_a: bool = True) -> None:
        self._inner = DispatchWorkflow(faulty_a=faulty_a)
        self.name = self._inner.name
        self.max_depth = self._inner.max_depth

    def initial_state(self) -> DispatchState:
        return self._inner.initial_state()

    def enabled_actions(self, state: DispatchState) -> list[tuple[str, str]]:
        return self._inner.enabled_actions(state)

    def step_with_footprint(
        self, state: DispatchState, actor: str, action: str
    ) -> tuple[DispatchState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        nxt, obs, viols = self._inner.step(state, actor, action)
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
        return self._inner.has_unfinished_work(state)

    def summarize(self, state: DispatchState) -> dict[str, Any]:
        return self._inner.summarize(state)


class MatchedFestWorkflow:
    def __init__(self, *, detailed_reply: bool, faulty: bool = True) -> None:
        self._inner = FestWorkflow(detailed_reply=detailed_reply, faulty=faulty)
        self.detailed_reply = detailed_reply
        self.faulty = faulty
        self.name = self._inner.name
        self.max_depth = self._inner.max_depth

    def initial_state(self) -> FestState:
        return self._inner.initial_state()

    def enabled_actions(self, state: FestState) -> list[tuple[str, str]]:
        return self._inner.enabled_actions(state)

    def step_with_footprint(
        self, state: FestState, actor: str, action: str
    ) -> tuple[FestState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        nxt, obs, viols = self._inner.step(state, actor, action)
        if action == "ID_check":
            reads = frozenset({"checks:all"}) if self.detailed_reply else frozenset({"checks:ID"})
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
        return self._inner.has_unfinished_work(state)

    def summarize(self, state: FestState) -> dict[str, Any]:
        return self._inner.summarize(state)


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

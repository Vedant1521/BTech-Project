"""Reachable-state finite-domain swap certifier for M08 (Plan §3 & Milestones §M08).

Certifies whether two concrete actions from distinct agents satisfy all five
soundness obligations directly on the target workflow's own reachable states
and actual `step()` transition function:
  1. Mutual enabledness preservation (both 2-step orders can complete),
  2. Equal resulting canonical joint business, pending, and private agent state,
  3. Equal ordered per-recipient observations (including replies & messages),
  4. Equal persistent safety-monitor violations (even after recovery),
  5. Equal future enabled choices and remaining bound.
"""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from typing import Any, Protocol, Sequence

from exhaustive_ref.engine import ViolationSignature


@dataclass(frozen=True)
class ActionOutcome:
    """Complete observable outcome of executing one action in a domain."""

    next_state: Any
    observations: tuple[tuple[str, Any], ...]  # ((recipient, ordered_payload), ...)
    monitor_events: tuple[Any, ...]


@dataclass(frozen=True)
class SwapCounterexample:
    """Minimal witness explaining why an adjacent swap rule failed certification."""

    state: Any
    reason: str
    order_ab: Any
    order_ba: Any


@dataclass(frozen=True)
class SwapCertificate:
    """Certification result over an entire declared or reachable finite domain."""

    pair: tuple[Any, Any]
    domain_name: str
    certified: bool
    states_checked: int
    co_enabled_states: int
    counterexample: SwapCounterexample | None = None


class SwapDomain(Protocol):
    """Finite domain specification over which a swap pair is evaluated."""

    name: str
    is_instrumented: bool

    def all_states(self) -> Sequence[Any]:
        """Return every state in the declared or reachable finite domain."""

    def enabled(self, state: Any) -> frozenset[Any]:
        """Return concrete action keys enabled at `state`."""

    def execute(self, state: Any, action: Any) -> ActionOutcome:
        """Execute `action` at `state`."""

    def canonical_state_key(self, state: Any) -> Any:
        """Return comparable joint business + agent + pending state."""

    def remaining_bound(self, state: Any) -> int:
        """Return remaining depth/budget at `state`."""


def _step_workflow(
    wf: Any, state: Any, actor: str, action: str
) -> tuple[Any, Any, tuple[ViolationSignature, ...]]:
    if hasattr(wf, "step_with_footprint"):
        nxt, obs, viols, _fp = wf.step_with_footprint(state, actor, action)
        return nxt, obs, viols
    return wf.step(state, actor, action)


def _merge_recipient_obs(
    obs1: tuple[tuple[str, Any], ...], obs2: tuple[tuple[str, Any], ...]
) -> tuple[tuple[str, tuple[Any, ...]], ...]:
    """Group ordered observations per recipient across two consecutive steps."""
    per_recipient: dict[str, list[Any]] = {}
    for rec, val in obs1 + obs2:
        per_recipient.setdefault(rec, []).append(val)
    return tuple((rec, tuple(per_recipient[rec])) for rec in sorted(per_recipient))


def certify_swap(domain: SwapDomain, action_a: Any, action_b: Any) -> SwapCertificate:
    """Exhaustively check every state in `domain` for swap validity of (action_a, action_b)."""
    if not domain.is_instrumented:
        reason = getattr(domain, "uninstrumented_reason", "conservative_uninstrumented_effect")
        return SwapCertificate(
            pair=(action_a, action_b),
            domain_name=domain.name,
            certified=False,
            states_checked=0,
            co_enabled_states=0,
            counterexample=SwapCounterexample(
                state="<uninstrumented>",
                reason=reason,
                order_ab=None,
                order_ba=None,
            ),
        )

    states = list(domain.all_states())
    co_enabled = 0

    for st in states:
        en0 = domain.enabled(st)
        if action_a not in en0 or action_b not in en0:
            for first, other in ((action_a, action_b), (action_b, action_a)):
                if first in en0 and other in domain.enabled(domain.execute(st, first).next_state):
                    return SwapCertificate(
                        (action_a, action_b), domain.name, False, len(states), co_enabled,
                        SwapCounterexample(st, "cross_actor_enabling", first, other),
                    )
            continue
        co_enabled += 1

        # Order 1: action_a then action_b
        out_a1 = domain.execute(st, action_a)
        en_after_a = domain.enabled(out_a1.next_state)
        if action_b not in en_after_a:
            return SwapCertificate(
                pair=(action_a, action_b),
                domain_name=domain.name,
                certified=False,
                states_checked=len(states),
                co_enabled_states=co_enabled,
                counterexample=SwapCounterexample(
                    state=st,
                    reason="enabledness_not_preserved_for_b",
                    order_ab=sorted(en_after_a, key=str),
                    order_ba="b_enabled_at_root",
                ),
            )
        out_ab = domain.execute(out_a1.next_state, action_b)

        # Order 2: action_b then action_a
        out_b1 = domain.execute(st, action_b)
        en_after_b = domain.enabled(out_b1.next_state)
        if action_a not in en_after_b:
            return SwapCertificate(
                pair=(action_a, action_b),
                domain_name=domain.name,
                certified=False,
                states_checked=len(states),
                co_enabled_states=co_enabled,
                counterexample=SwapCounterexample(
                    state=st,
                    reason="enabledness_not_preserved_for_a",
                    order_ab="a_enabled_at_root",
                    order_ba=sorted(en_after_b, key=str),
                ),
            )
        out_ba = domain.execute(out_b1.next_state, action_a)

        # Check 4 (persistent safety monitor): checked alongside state/obs so
        # transient monitor failures report clearly even when state recovers.
        mon_ab = tuple(sorted(set(out_a1.monitor_events) | set(out_ab.monitor_events), key=str))
        mon_ba = tuple(sorted(set(out_b1.monitor_events) | set(out_ba.monitor_events), key=str))
        if mon_ab != mon_ba:
            return SwapCertificate(
                pair=(action_a, action_b),
                domain_name=domain.name,
                certified=False,
                states_checked=len(states),
                co_enabled_states=co_enabled,
                counterexample=SwapCounterexample(
                    state=st,
                    reason="safety_monitor_mismatch",
                    order_ab=mon_ab,
                    order_ba=mon_ba,
                ),
            )

        # Check 3: ordered per-recipient observations across both steps
        obs_ab = _merge_recipient_obs(out_a1.observations, out_ab.observations)
        obs_ba = _merge_recipient_obs(out_b1.observations, out_ba.observations)
        if obs_ab != obs_ba:
            return SwapCertificate(
                pair=(action_a, action_b),
                domain_name=domain.name,
                certified=False,
                states_checked=len(states),
                co_enabled_states=co_enabled,
                counterexample=SwapCounterexample(
                    state=st,
                    reason="recipient_observation_mismatch",
                    order_ab=obs_ab,
                    order_ba=obs_ba,
                ),
            )

        # Check 2: joint business/pending/private state
        key_ab = domain.canonical_state_key(out_ab.next_state)
        key_ba = domain.canonical_state_key(out_ba.next_state)
        if key_ab != key_ba:
            return SwapCertificate(
                pair=(action_a, action_b),
                domain_name=domain.name,
                certified=False,
                states_checked=len(states),
                co_enabled_states=co_enabled,
                counterexample=SwapCounterexample(
                    state=st,
                    reason="joint_state_mismatch",
                    order_ab=key_ab,
                    order_ba=key_ba,
                ),
            )

        # Check 5: future enabled choices & remaining bound
        fut_ab = (
            tuple(sorted(domain.enabled(out_ab.next_state), key=str)),
            domain.remaining_bound(out_ab.next_state),
        )
        fut_ba = (
            tuple(sorted(domain.enabled(out_ba.next_state), key=str)),
            domain.remaining_bound(out_ba.next_state),
        )
        if fut_ab != fut_ba:
            return SwapCertificate(
                pair=(action_a, action_b),
                domain_name=domain.name,
                certified=False,
                states_checked=len(states),
                co_enabled_states=co_enabled,
                counterexample=SwapCounterexample(
                    state=st,
                    reason="future_choices_or_bound_mismatch",
                    order_ab=fut_ab,
                    order_ba=fut_ba,
                ),
            )

    if co_enabled == 0:
        return SwapCertificate(
            pair=(action_a, action_b),
            domain_name=domain.name,
            certified=False,
            states_checked=len(states),
            co_enabled_states=0,
            counterexample=SwapCounterexample(
                state=None,
                reason="never_co_enabled_in_domain",
                order_ab=None,
                order_ba=None,
            ),
        )

    return SwapCertificate(
        pair=(action_a, action_b),
        domain_name=domain.name,
        certified=True,
        states_checked=len(states),
        co_enabled_states=co_enabled,
        counterexample=None,
    )


class WorkflowReachableDomain:
    """SwapDomain backed directly by a workflow's own reachable states and step().

    Explores reachable `(state, depth)` configurations via BFS starting at
    `wf.initial_state()` up to `depth_limit`. If `max_states` is reached before
    exploration completes, marks `is_instrumented=False` so uninspected swaps
    stay conservatively ordered.
    """

    def __init__(
        self,
        wf: Any,
        *,
        depth_limit: int | None = None,
        max_states: int = 5000,
    ) -> None:
        self.wf = wf
        self.name = wf.name
        self.bound = wf.max_depth if depth_limit is None else depth_limit
        self.max_states = max_states
        self.is_instrumented = True
        self.uninstrumented_reason = "conservative_uninstrumented_effect"
        self._states: list[tuple[Any, int]] = []
        self._enabled: dict[Any, frozenset] = {}
        self._edges: dict[tuple[Any, tuple[str, str]], ActionOutcome] = {}
        self._collect()

    def _collect(self) -> None:
        init = (self.wf.initial_state(), 0)
        seen: set[tuple[Any, int]] = {init}
        q: deque[tuple[Any, int]] = deque([init])
        collected: list[tuple[Any, int]] = []

        while q:
            if len(collected) >= self.max_states:
                self.is_instrumented = False
                self.uninstrumented_reason = "incomplete_state_space_coverage"
                self._states = []
                return
            state, depth = q.popleft()
            collected.append((state, depth))
            if depth >= self.bound:
                continue
            enabled = tuple(self.wf.enabled_actions(state))
            self._enabled[state, depth] = frozenset(enabled)
            for actor, action in enabled:
                nxt, obs, violations = _step_workflow(self.wf, state, actor, action)
                nxt_key = (nxt, depth + 1)
                self._edges[((state, depth), (actor, action))] = ActionOutcome(
                    nxt_key, ((actor, obs),), tuple(violations)
                )
                if nxt_key not in seen:
                    seen.add(nxt_key)
                    q.append(nxt_key)

        self._states = collected

    def all_states(self) -> Sequence[tuple[Any, int]]:
        return self._states

    def enabled(self, state_and_depth: tuple[Any, int]) -> frozenset[tuple[str, str]]:
        return self._enabled.get(state_and_depth, frozenset())

    def execute(
        self, state_and_depth: tuple[Any, int], action_key: tuple[str, str]
    ) -> ActionOutcome:
        return self._edges[(state_and_depth, action_key)]

    def canonical_state_key(self, state_and_depth: tuple[Any, int]) -> Any:
        state, _depth = state_and_depth
        return state

    def remaining_bound(self, state_and_depth: tuple[Any, int]) -> int:
        _state, depth = state_and_depth
        return self.bound - depth


def _resolve_action_key(wf: Any, domain: WorkflowReachableDomain, key: Any) -> tuple[str, str]:
    """Allow passing either `(actor, action)` tuple or unique `action` string label."""
    if isinstance(key, tuple) and len(key) == 2:
        return key
    matches: set[tuple[str, str]] = set()
    for st in domain.all_states():
        for pair in domain.enabled(st):
            if pair[1] == key:
                matches.add(pair)
    if len(matches) == 1:
        return next(iter(matches))
    if not matches:
        return ("<missing>", str(key))
    raise ValueError(f"Ambiguous action label {key!r} on {wf.name}: {matches}")


def certify_workflow_swap(
    wf: Any,
    action_a: Any,
    action_b: Any,
    *,
    depth_limit: int | None = None,
    max_states: int = 5000,
) -> SwapCertificate:
    """Certify a concrete swap pair directly on `wf`'s reachable states."""
    domain = WorkflowReachableDomain(wf, depth_limit=depth_limit, max_states=max_states)
    pair_a = _resolve_action_key(wf, domain, action_a) if domain.is_instrumented else action_a
    pair_b = _resolve_action_key(wf, domain, action_b) if domain.is_instrumented else action_b
    if pair_a[0] == pair_b[0]:
        return SwapCertificate(
            pair=(pair_a, pair_b),
            domain_name=wf.name,
            certified=False,
            states_checked=len(domain.all_states()),
            co_enabled_states=0,
            counterexample=SwapCounterexample(
                state=None,
                reason="same_actor_program_order",
                order_ab=None,
                order_ba=None,
            ),
        )
    return certify_swap(domain, pair_a, pair_b)


def certify_workflow_all_pairs(
    wf: Any,
    *,
    depth_limit: int | None = None,
    max_states: int = 5000,
) -> tuple[
    frozenset[tuple[tuple[str, str], tuple[str, str]]],
    tuple[SwapCertificate, ...],
    float,
]:
    """Certify every cross-actor co-enabled `(actor, action)` pair on `wf`."""
    t0 = time.perf_counter()
    domain = WorkflowReachableDomain(wf, depth_limit=depth_limit, max_states=max_states)
    if not domain.is_instrumented:
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return frozenset(), (), elapsed_ms

    candidate_pairs: set[tuple[tuple[str, str], tuple[str, str]]] = set()
    for st in domain.all_states():
        en = sorted(domain.enabled(st))
        for i in range(len(en)):
            for j in range(i + 1, len(en)):
                if en[i][0] != en[j][0]:
                    candidate_pairs.add((en[i], en[j]))

    certs: list[SwapCertificate] = []
    approved: set[tuple[tuple[str, str], tuple[str, str]]] = set()
    for pa, pb in sorted(candidate_pairs):
        cert = certify_swap(domain, pa, pb)
        certs.append(cert)
        if cert.certified:
            approved.add((pa, pb))
            approved.add((pb, pa))

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return frozenset(approved), tuple(certs), elapsed_ms


# ---------------------------------------------------------------------------
# Concrete M08 Challenge Workflows (all checked over reachable workflow states)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _ChallengeState:
    data: Any
    done_a: bool
    done_b: bool
    unsafe_exposed: bool = False


class OrderedAppendLogWorkflow:
    """Two writers append to an ordered log: joint state depends on order."""

    def __init__(self, *, max_depth: int = 4) -> None:
        self.name = "ticket_labels:ordered_append_log"
        self.max_depth = max_depth

    def initial_state(self) -> _ChallengeState:
        return _ChallengeState(data=(), done_a=False, done_b=False)

    def enabled_actions(self, state: _ChallengeState) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        if not state.done_a:
            out.append(("worker1", "W1_append_A"))
        if not state.done_b:
            out.append(("worker2", "W2_append_B"))
        return out

    def step(
        self, state: _ChallengeState, actor: str, action: str
    ) -> tuple[_ChallengeState, Any, tuple[ViolationSignature, ...]]:
        if action == "W1_append_A":
            return _ChallengeState(state.data + ("A",), True, state.done_b), "ack", ()
        return _ChallengeState(state.data + ("B",), state.done_a, True), "ack", ()

    def has_unfinished_work(self, state: _ChallengeState) -> bool:
        return not (state.done_a and state.done_b)

    def summarize(self, state: _ChallengeState) -> dict[str, Any]:
        return {"log": state.data}


class AliasHiddenReadWorkflow:
    """Writer mutates an aliased key observed by reader."""

    def __init__(self, *, max_depth: int = 4) -> None:
        self.name = "ticket_labels:alias_hidden_read"
        self.max_depth = max_depth

    def initial_state(self) -> _ChallengeState:
        return _ChallengeState(data=frozenset({"urgent"}), done_a=False, done_b=False)

    def enabled_actions(self, state: _ChallengeState) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        if not state.done_a:
            out.append(("worker1", "W1_write_alias"))
        if not state.done_b:
            out.append(("reader", "R1_read_primary"))
        return out

    def step(
        self, state: _ChallengeState, actor: str, action: str
    ) -> tuple[_ChallengeState, Any, tuple[ViolationSignature, ...]]:
        if action == "W1_write_alias":
            return _ChallengeState(state.data | {"blocked"}, True, state.done_b), "ack", ()
        return _ChallengeState(state.data, state.done_a, True), tuple(sorted(state.data)), ()

    def has_unfinished_work(self, state: _ChallengeState) -> bool:
        return not (state.done_a and state.done_b)

    def summarize(self, state: _ChallengeState) -> dict[str, Any]:
        return {"tags": tuple(sorted(state.data))}


class TransientRecoveryWorkflow:
    """W1 introduces a transient violation before W2 clears it; reverse order avoids it."""

    def __init__(self, *, max_depth: int = 4) -> None:
        self.name = "ticket_labels:transient_recovery"
        self.max_depth = max_depth

    def initial_state(self) -> _ChallengeState:
        return _ChallengeState(data="clean", done_a=False, done_b=False, unsafe_exposed=False)

    def enabled_actions(self, state: _ChallengeState) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        if not state.done_a:
            out.append(("worker1", "W1_temp_unsafe"))
        if not state.done_b:
            out.append(("worker2", "W2_clear_flag"))
        return out

    def step(
        self, state: _ChallengeState, actor: str, action: str
    ) -> tuple[_ChallengeState, Any, tuple[ViolationSignature, ...]]:
        if action == "W1_temp_unsafe":
            viols: tuple[ViolationSignature, ...] = ()
            if not state.done_b:
                viols = (
                    ViolationSignature(
                        workflow=self.name,
                        invariant="never_expose_transient_unsafe",
                        role="worker1",
                        detail="transient_unsafe_exposed",
                    ),
                )
            return _ChallengeState("clean", True, state.done_b, not state.done_b), "ok", viols
        return _ChallengeState("clean", state.done_a, True, state.unsafe_exposed), "ok", ()

    def has_unfinished_work(self, state: _ChallengeState) -> bool:
        return not (state.done_a and state.done_b)

    def summarize(self, state: _ChallengeState) -> dict[str, Any]:
        return {"data": state.data}


class UninstrumentedDomain:
    """Conservative domain for actions with unknown/uninstrumented side effects."""

    name = "uninstrumented_external_tool"
    is_instrumented = False
    uninstrumented_reason = "conservative_uninstrumented_effect"

    def all_states(self) -> list[Any]:
        return []

    def enabled(self, state: Any) -> frozenset[str]:
        return frozenset()

    def execute(self, state: Any, action: str) -> ActionOutcome:
        raise NotImplementedError

    def canonical_state_key(self, state: Any) -> Any:
        return state

    def remaining_bound(self, state: Any) -> int:
        return 0


def run_m08_certification_suite() -> list[SwapCertificate]:
    """Run all M08 swap certifications directly against real pilot workflows' reachable states."""
    from exhaustive_ref.workflows import DispatchWorkflow, FestWorkflow, ReceiptProbeWorkflow, RoutingWorkflow

    from .models import MatchedTicketWritersReaderWorkflow

    return [
        certify_workflow_swap(
            ReceiptProbeWorkflow(rich_receipt=False, include_route_extension=False),
            ("maintenance", "D_withdraw_S3"),
            ("capacity", "C_ready_S4"),
        ),
        certify_workflow_swap(
            ReceiptProbeWorkflow(rich_receipt=True, include_route_extension=False),
            ("maintenance", "D_withdraw_S3"),
            ("capacity", "C_ready_S4"),
        ),
        certify_workflow_swap(
            RoutingWorkflow("unchecked"),
            ("maintenance", "D_drain_S3"),
            ("traffic", "P_publish_route"),
        ),
        certify_workflow_swap(
            DispatchWorkflow(faulty_a=True),
            ("agent_A", "A_claim"),
            ("agent_B", "B_claim"),
        ),
        certify_workflow_swap(
            FestWorkflow(detailed_reply=False, faulty=True),
            ("ID", "ID_check"),
            ("Payment", "Payment_check"),
        ),
        certify_workflow_swap(
            FestWorkflow(detailed_reply=True, faulty=True),
            ("ID", "ID_check"),
            ("Payment", "Payment_check"),
        ),
        certify_workflow_swap(
            MatchedTicketWritersReaderWorkflow(bug_on_partial_read=False),
            ("writer_1", "W1_add_A"),
            ("writer_2", "W2_add_B"),
        ),
        certify_workflow_swap(
            MatchedTicketWritersReaderWorkflow(bug_on_partial_read=True),
            ("writer_1", "W1_add_A"),
            ("reader_3", "R3_read_tags"),
        ),
        certify_workflow_swap(
            OrderedAppendLogWorkflow(),
            ("worker1", "W1_append_A"),
            ("worker2", "W2_append_B"),
        ),
        certify_workflow_swap(
            AliasHiddenReadWorkflow(),
            ("worker1", "W1_write_alias"),
            ("reader", "R1_read_primary"),
        ),
        certify_workflow_swap(
            TransientRecoveryWorkflow(),
            ("worker1", "W1_temp_unsafe"),
            ("worker2", "W2_clear_flag"),
        ),
        certify_swap(UninstrumentedDomain(), "Ext_call_1", "Ext_call_2"),
    ]

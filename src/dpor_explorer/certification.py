"""Finite-domain swap certifier for M08 (Plan §3 & Milestones §M08).

Given a declared finite domain of states and two concrete action labels from
different agents, checks every state where both actions are co-enabled for:
  1. Mutual enabledness preservation (both 2-step orders can complete),
  2. Equal resulting business, pending, and private agent state,
  3. Equal ordered per-recipient observations (including replies & messages),
  4. Equal persistent safety-monitor violations (even after recovery),
  5. Equal future enabled choices and remaining bound.
"""
from __future__ import annotations

import time
from collections import deque
from exhaustive_ref.engine import ViolationSignature
from dataclasses import dataclass
from itertools import combinations
from typing import Any, Collection, Protocol, Sequence

from checkpoint_replay.snapshot import canonical_request_bytes

ActionLabel = str | tuple[str, str]


@dataclass(frozen=True)
class OperationTemplateSpec:
    """Maps a concrete workflow transition onto a reusable parameterized schema."""

    op_schema: str
    entity_args: tuple[Any, ...]
    schema_version: str = "v1"


def relation_for_template_args(args_a: tuple[Any, ...], args_b: tuple[Any, ...]) -> str:
    """Return canonical structural relation (`disjoint` vs `same`) between two template calls."""
    if not args_a or not args_b:
        return "disjoint" if args_a != args_b else "same"
    return "same" if set(args_a) & set(args_b) else "disjoint"


@dataclass(frozen=True)
class ActionOutcome:
    """Complete observable outcome of executing one action in a domain."""

    next_state: Any
    observations: tuple[tuple[str, Any], ...]  # ((recipient, ordered_payload), ...)
    monitor_events: tuple[Any, ...]
    instrumented: bool = True


@dataclass(frozen=True)
class SwapCounterexample:
    """Minimal witness explaining why an adjacent swap rule failed certification."""

    state: Any
    reason: str
    order_ab: Any
    order_ba: Any


@dataclass(frozen=True)
class SwapCertificate:
    """Certification result over an entire declared finite domain."""

    pair: tuple[ActionLabel, ActionLabel]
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
        """Return every state in the declared finite domain."""

    def enabled(self, state: Any) -> Collection[ActionLabel]:
        """Return concrete action labels enabled at `state`."""

    def execute(self, state: Any, action: ActionLabel) -> ActionOutcome:
        """Execute `action` at `state`."""

    def canonical_state_key(self, state: Any) -> Any:
        """Return comparable joint business + agent + pending state."""

    def remaining_bound(self, state: Any) -> int:
        """Return remaining depth/budget at `state`."""


def certify_swap(
    domain: SwapDomain, action_a: ActionLabel, action_b: ActionLabel
) -> SwapCertificate:
    """Exhaustively check every state in `domain` for swap validity of (action_a, action_b)."""
    if not domain.is_instrumented:
        return SwapCertificate(
            pair=(action_a, action_b),
            domain_name=domain.name,
            certified=False,
            states_checked=0,
            co_enabled_states=0,
            counterexample=SwapCounterexample(
                state="<uninstrumented>",
                reason=getattr(domain, "uninstrumented_reason", "conservative_uninstrumented_effect"),
                order_ab=None,
                order_ba=None,
            ),
        )

    if action_a == action_b:
        raise ValueError("Certification requires distinct action labels")
    if isinstance(action_a, tuple) and isinstance(action_b, tuple) and action_a[0] == action_b[0]:
        return SwapCertificate(
            (action_a, action_b), domain.name, False, 0, 0,
            SwapCounterexample(None, "same_actor_program_order", action_a, action_b),
        )
    states = list(domain.all_states())
    co_enabled = 0

    for checked, st in enumerate(states, start=1):
        en0 = domain.enabled(st)
        if action_a not in en0 or action_b not in en0:
            # Independence must also preserve a disabled partner. A later race
            # may otherwise disappear from the backtracking relation.
            for chosen, partner in ((action_a, action_b), (action_b, action_a)):
                if chosen in en0:
                    step_out = domain.execute(st, chosen)
                    if not step_out.instrumented:
                        return SwapCertificate(
                            (action_a, action_b),
                            domain.name,
                            False,
                            checked,
                            co_enabled,
                            SwapCounterexample(st, "opaque_transition", chosen, partner),
                        )
                    if partner in domain.enabled(step_out.next_state):
                        return SwapCertificate(
                            (action_a, action_b),
                            domain.name,
                            False,
                            checked,
                            co_enabled,
                            SwapCounterexample(st, "disabled_partner_became_enabled", chosen, partner),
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
                states_checked=checked,
                co_enabled_states=co_enabled,
                counterexample=SwapCounterexample(
                    state=st,
                    reason="enabledness_not_preserved_for_b",
                    order_ab=sorted(en_after_a),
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
                states_checked=checked,
                co_enabled_states=co_enabled,
                counterexample=SwapCounterexample(
                    state=st,
                    reason="enabledness_not_preserved_for_a",
                    order_ab="a_enabled_at_root",
                    order_ba=sorted(en_after_b),
                ),
            )
        out_ba = domain.execute(out_b1.next_state, action_a)

        if not all(edge.instrumented for edge in (out_a1, out_ab, out_b1, out_ba)):
            return SwapCertificate((action_a, action_b), domain.name, False, checked, co_enabled,
                                   SwapCounterexample(st, "opaque_transition", action_a, action_b))

        # Check 2: joint business/pending/private state
        key_ab = domain.canonical_state_key(out_ab.next_state)
        key_ba = domain.canonical_state_key(out_ba.next_state)
        if key_ab != key_ba:
            return SwapCertificate(
                pair=(action_a, action_b),
                domain_name=domain.name,
                certified=False,
                states_checked=checked,
                co_enabled_states=co_enabled,
                counterexample=SwapCounterexample(
                    state=st,
                    reason="joint_state_mismatch",
                    order_ab=key_ab,
                    order_ba=key_ba,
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
                states_checked=checked,
                co_enabled_states=co_enabled,
                counterexample=SwapCounterexample(
                    state=st,
                    reason="recipient_observation_mismatch",
                    order_ab=obs_ab,
                    order_ba=obs_ba,
                ),
            )

        # Check 4: persistent safety monitor (set/sequence of violations triggered)
        mon_ab = out_a1.monitor_events + out_ab.monitor_events
        mon_ba = out_b1.monitor_events + out_ba.monitor_events
        if mon_ab != mon_ba:
            return SwapCertificate(
                pair=(action_a, action_b),
                domain_name=domain.name,
                certified=False,
                states_checked=checked,
                co_enabled_states=co_enabled,
                counterexample=SwapCounterexample(
                    state=st,
                    reason="safety_monitor_mismatch",
                    order_ab=mon_ab,
                    order_ba=mon_ba,
                ),
            )

        # Check 5: future enabled choices & remaining bound
        fut_ab = (tuple(sorted(domain.enabled(out_ab.next_state))), domain.remaining_bound(out_ab.next_state))
        fut_ba = (tuple(sorted(domain.enabled(out_ba.next_state))), domain.remaining_bound(out_ba.next_state))
        if fut_ab != fut_ba:
            return SwapCertificate(
                pair=(action_a, action_b),
                domain_name=domain.name,
                certified=False,
                states_checked=checked,
                co_enabled_states=co_enabled,
                counterexample=SwapCounterexample(
                    state=st,
                    reason="future_choices_or_bound_mismatch",
                    order_ab=fut_ab,
                    order_ba=fut_ba,
                ),
            )

        pair = {action_a, action_b}
        before = set(en0) - pair
        after_a = set(en_after_a) - pair
        after_b = set(en_after_b) - pair
        after_both = set(fut_ab[0]) - pair
        if ((after_a - before) - after_both or (after_b - before) - after_both
                or before - after_a != after_b - after_both
                or before - after_b != after_a - after_both):
            return SwapCertificate((action_a, action_b), domain.name, False, checked, co_enabled,
                                   SwapCounterexample(st, "intermediate_guard_change", after_a, after_b))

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


def _merge_recipient_obs(
    obs1: tuple[tuple[str, Any], ...], obs2: tuple[tuple[str, Any], ...]
) -> tuple[tuple[str, tuple[Any, ...]], ...]:
    """Group ordered observations per recipient across two consecutive steps."""
    per_recipient: dict[str, list[Any]] = {}
    for rec, val in obs1 + obs2:
        per_recipient.setdefault(rec, []).append(val)
    return tuple((rec, tuple(per_recipient[rec])) for rec in sorted(per_recipient))


# ---------------------------------------------------------------------------
# Concrete M08 Finite Domains
# ---------------------------------------------------------------------------


def _reachable_states(domain, starts):
    """Close each declared seed under the domain's legal transitions."""
    queue = deque(starts)
    seen = set()
    ordered = []
    while queue:
        state = queue.popleft()
        if state in seen:
            continue
        seen.add(state)
        ordered.append(state)
        if domain.remaining_bound(state) > 0:
            queue.extend(domain.execute(state, action).next_state for action in sorted(domain.enabled(state)))
    return ordered


class RoutingDCReceiptDomain:
    """Declared finite domain for D_withdraw_S3 vs C_ready_S4 (Plan §4 & M08)."""

    is_instrumented = True

    def __init__(self, *, rich_receipt: bool) -> None:
        self.rich_receipt = rich_receipt
        self.name = f"routing_dc:{'rich_receipt' if rich_receipt else 'minimal_receipt'}"

    def all_states(self) -> list[tuple[frozenset[str], bool, bool, int]]:
        # Vary both background endpoints independently; S3/S4 follow the action flags.
        states: list[tuple[frozenset[str], bool, bool, int]] = []
        for s1 in (False, True):
            for s2 in (False, True):
                for d_done in (False, True):
                    for c_done in (False, True):
                        base = set()
                        if s1:
                            base.add("S1")
                        if s2:
                            base.add("S2")
                        if not d_done:
                            base.add("S3")
                        if c_done:
                            base.add("S4")
                        states.append((frozenset(base), d_done, c_done, int(d_done) + int(c_done)))
        return states

    def enabled(self, state: Any) -> frozenset[str]:
        _, d_done, c_done, _ = state
        en = set()
        if not d_done:
            en.add("D_withdraw_S3")
        if not c_done:
            en.add("C_ready_S4")
        return frozenset(en)

    def execute(self, state: Any, action: str) -> ActionOutcome:
        elig, d_done, c_done, steps = state
        if action == "D_withdraw_S3":
            new_elig = elig - {"S3"}
            reply: Any = ("D_ok", "S3", len(new_elig)) if self.rich_receipt else ("D_ok", "S3")
            return ActionOutcome(
                next_state=(new_elig, True, c_done, steps + 1),
                observations=(("maintenance", reply),),
                monitor_events=(),
            )
        if action == "C_ready_S4":
            new_elig = elig | {"S4"}
            return ActionOutcome(
                next_state=(new_elig, d_done, True, steps + 1),
                observations=(("capacity", ("C_ok", "S4")),),
                monitor_events=(),
            )
        raise ValueError(action)

    def canonical_state_key(self, state: Any) -> Any:
        elig, d_done, c_done, _ = state
        return (tuple(sorted(elig)), d_done, c_done)

    def remaining_bound(self, state: Any) -> int:
        return 2 - state[3]


class RoutingPublishDrainDomain:
    """Domain testing D_withdraw_S3 vs P_publish_route when R has already read S3."""

    is_instrumented = True
    name = "routing_dp:after_read"

    def all_states(self) -> list[tuple[frozenset[str], bool, bool, tuple[str, ...], int]]:
        return [
            (frozenset({"S1", "S2", "S3"}), False, False, (), 0),
            (frozenset({"S1", "S2"}), True, False, (), 1),
            (frozenset({"S1", "S2", "S3"}), False, True, ("S1", "S2", "S3"), 1),
            (frozenset({"S1", "S2"}), True, True, ("S1", "S2", "S3"), 2),
        ]

    def enabled(self, state: Any) -> frozenset[str]:
        _, d_done, p_done, _, _ = state
        en = set()
        if not d_done:
            en.add("D_withdraw_S3")
        if not p_done:
            en.add("P_publish_route")
        return frozenset(en)

    def execute(self, state: Any, action: str) -> ActionOutcome:
        elig, d_done, p_done, route, steps = state
        if action == "D_withdraw_S3":
            return ActionOutcome(
                next_state=(elig - {"S3"}, True, p_done, route, steps + 1),
                observations=(("maintenance", ("D_ok", "S3")),),
                monitor_events=(),
            )
        if action == "P_publish_route":
            saved = ("S1", "S2", "S3")
            stale = any(t not in elig for t in saved)
            viols = ("stale_publication:S3",) if stale else ()
            return ActionOutcome(
                next_state=(elig, d_done, True, saved, steps + 1),
                observations=(("traffic", ("P_ok", saved)),),
                monitor_events=viols,
            )
        raise ValueError(action)

    def canonical_state_key(self, state: Any) -> Any:
        elig, d_done, p_done, route, _ = state
        return (tuple(sorted(elig)), d_done, p_done, route)

    def remaining_bound(self, state: Any) -> int:
        return 2 - state[4]


class TicketLabelDomain:
    """Ticket label writers W1/W2: set-union commutes, ordered log / alias / reader fail."""

    is_instrumented = True

    def __init__(self, variant: str) -> None:
        self.variant = variant
        self.name = f"ticket_labels:{variant}"

    def all_states(self) -> list[Any]:
        if self.variant in ("set_union_constant_ack", "set_union_with_reader"):
            return _reachable_states(self, [(frozenset(), False, False, 0)])
        if self.variant == "ordered_append_log":
            return _reachable_states(self, [((), False, False, 0)])
        if self.variant == "alias_hidden_read":
            return _reachable_states(self, [(frozenset({"urgent"}), False, False, 0)])
        if self.variant == "transient_recovery":
            return _reachable_states(self, [(False, False, False, 0)])
        raise ValueError(self.variant)

    def enabled(self, state: Any) -> frozenset[str]:
        if self.variant == "set_union_constant_ack":
            _, w1, w2, _ = state
            return frozenset(a for a, done in (("W1_add_A", w1), ("W2_add_B", w2)) if not done)
        if self.variant == "set_union_with_reader":
            _, w1, r3, _ = state
            return frozenset(a for a, done in (("W1_add_A", w1), ("R3_read_tags", r3)) if not done)
        if self.variant == "ordered_append_log":
            _, w1, w2, _ = state
            return frozenset(a for a, done in (("W1_append_A", w1), ("W2_append_B", w2)) if not done)
        if self.variant == "alias_hidden_read":
            _, w1, r1, _ = state
            return frozenset(a for a, done in (("W1_write_alias", w1), ("R1_read_primary", r1)) if not done)
        if self.variant == "transient_recovery":
            _, w1, w2, _ = state
            return frozenset(a for a, done in (("W1_temp_unsafe", w1), ("W2_clear_flag", w2)) if not done)
        raise ValueError(self.variant)

    def execute(self, state: Any, action: str) -> ActionOutcome:
        if self.variant == "set_union_constant_ack":
            tags, w1, w2, steps = state
            if action == "W1_add_A":
                return ActionOutcome((tags | {"A"}, True, w2, steps + 1), (("worker1", "ack"),), ())
            return ActionOutcome((tags | {"B"}, w1, True, steps + 1), (("worker2", "ack"),), ())

        if self.variant == "set_union_with_reader":
            tags, w1, r3, steps = state
            if action == "W1_add_A":
                return ActionOutcome((tags | {"A"}, True, r3, steps + 1), (("worker1", "ack"),), ())
            return ActionOutcome((tags, w1, True, steps + 1), (("reader3", tuple(sorted(tags))),), ())

        if self.variant == "ordered_append_log":
            log, w1, w2, steps = state
            if action == "W1_append_A":
                return ActionOutcome((log + ("A",), True, w2, steps + 1), (("worker1", "ack"),), ())
            return ActionOutcome((log + ("B",), w1, True, steps + 1), (("worker2", "ack"),), ())

        if self.variant == "alias_hidden_read":
            tags, w1, r1, steps = state
            if action == "W1_write_alias":
                return ActionOutcome((tags | {"blocked"}, True, r1, steps + 1), (("worker1", "ack"),), ())
            return ActionOutcome((tags, w1, True, steps + 1), (("reader", tuple(sorted(tags))),), ())

        if self.variant == "transient_recovery":
            unsafe, w1, w2, steps = state
            if action == "W1_temp_unsafe":
                mon = ("transient_exposed",) if not w2 else ()
                return ActionOutcome((not w2, True, w2, steps + 1), (("worker1", "ok"),), mon)
            return ActionOutcome((False, w1, True, steps + 1), (("worker2", "ok"),), ())

        raise ValueError(action)

    def canonical_state_key(self, state: Any) -> Any:
        if self.variant in ("set_union_constant_ack", "set_union_with_reader", "alias_hidden_read"):
            return (tuple(sorted(state[0])), state[1], state[2])
        if self.variant == "ordered_append_log":
            return (state[0], state[1], state[2])
        return (state[0], state[1], state[2])

    def remaining_bound(self, state: Any) -> int:
        return 2 - state[3]


class DispatchClaimDomain:
    """Dispatch A_claim vs B_claim: stock ends at 0 in both orders, replies differ."""

    is_instrumented = True
    name = "dispatch:claims"

    def all_states(self) -> list[tuple[int, bool, bool, int]]:
        return _reachable_states(self, [(1, False, False, 0), (0, False, False, 0)])

    def enabled(self, state: Any) -> frozenset[str]:
        _, a_done, b_done, _ = state
        return frozenset(a for a, d in (("A_claim", a_done), ("B_claim", b_done)) if not d)

    def execute(self, state: Any, action: str) -> ActionOutcome:
        stock, a_done, b_done, steps = state
        res = "granted" if stock > 0 else "empty"
        new_stock = max(0, stock - 1)
        if action == "A_claim":
            return ActionOutcome((new_stock, True, b_done, steps + 1), (("agent_A", res),), ())
        return ActionOutcome((new_stock, a_done, True, steps + 1), (("agent_B", res),), ())

    def canonical_state_key(self, state: Any) -> Any:
        return (state[0], state[1], state[2])

    def remaining_bound(self, state: Any) -> int:
        return 2 - state[3]


class FestWorkersDomain:
    """Fest ID_check vs Payment_check under ack (certified) vs faulty checklist (rejected)."""

    is_instrumented = True

    def __init__(self, *, detailed_reply: bool, faulty: bool) -> None:
        self.detailed_reply = detailed_reply
        self.faulty = faulty
        self.name = f"fest:{'checklist' if detailed_reply else 'ack'}:{'faulty' if faulty else 'repaired'}"

    def all_states(self) -> list[tuple[frozenset[str], bool, bool, tuple[str, ...], int]]:
        return _reachable_states(self, [(frozenset(), False, False, (), 0)])

    def enabled(self, state: Any) -> frozenset[str]:
        _, id_done, pay_done, _, _ = state
        return frozenset(a for a, d in (("ID_check", id_done), ("Payment_check", pay_done)) if not d)

    def execute(self, state: Any, action: str) -> ActionOutcome:
        checks, id_done, pay_done, issuers, steps = state
        if action == "ID_check":
            nc = checks | {"ID"}
            reply: Any = tuple(sorted(nc)) if self.detailed_reply else "Saved"
            return ActionOutcome((nc, True, pay_done, issuers, steps + 1), (("ID", reply),), ())
        nc = checks | {"Payment"}
        reply = tuple(sorted(nc)) if self.detailed_reply else "Saved"
        new_issuers = issuers + ("Payment",) if (self.faulty and reply == ("ID", "Payment")) else issuers
        return ActionOutcome((nc, id_done, True, new_issuers, steps + 1), (("Payment", reply),), ())

    def canonical_state_key(self, state: Any) -> Any:
        checks, id_done, pay_done, issuers, _ = state
        return (tuple(sorted(checks)), id_done, pay_done, issuers)

    def remaining_bound(self, state: Any) -> int:
        return 2 - state[4]


class UninstrumentedDomain:
    """Conservative domain for actions with unknown/uninstrumented side effects."""

    name = "uninstrumented_external_tool"
    is_instrumented = False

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
    """Run all M08 swap certifications and counterexample challenges."""
    return [
        certify_swap(RoutingDCReceiptDomain(rich_receipt=False), "D_withdraw_S3", "C_ready_S4"),
        certify_swap(RoutingDCReceiptDomain(rich_receipt=True), "D_withdraw_S3", "C_ready_S4"),
        certify_swap(RoutingPublishDrainDomain(), "D_withdraw_S3", "P_publish_route"),
        certify_swap(DispatchClaimDomain(), "A_claim", "B_claim"),
        certify_swap(FestWorkersDomain(detailed_reply=False, faulty=True), "ID_check", "Payment_check"),
        certify_swap(FestWorkersDomain(detailed_reply=True, faulty=True), "ID_check", "Payment_check"),
        certify_swap(TicketLabelDomain("set_union_constant_ack"), "W1_add_A", "W2_add_B"),
        certify_swap(TicketLabelDomain("set_union_with_reader"), "W1_add_A", "R3_read_tags"),
        certify_swap(TicketLabelDomain("ordered_append_log"), "W1_append_A", "W2_append_B"),
        certify_swap(TicketLabelDomain("alias_hidden_read"), "W1_write_alias", "R1_read_primary"),
        certify_swap(TicketLabelDomain("transient_recovery"), "W1_temp_unsafe", "W2_clear_flag"),
        certify_swap(UninstrumentedDomain(), "Ext_call_1", "Ext_call_2"),
    ]


def transition_outcome(target, actor, reply, violations, footprint):
    deliveries = footprint.deliveries
    if deliveries is None:
        deliveries = ((footprint.recipient or actor, reply),)
    return ActionOutcome(target, tuple((recipient, canonical_request_bytes(payload))
                                       for recipient, payload in deliveries),
                         tuple(violations), footprint.instrumented)


class LocalSwapDomain:
    """One reachable prefix. Its certificate authorizes only this adjacent swap."""

    def __init__(self, workflow, state, remaining):
        self.workflow = workflow
        self.executions = 0
        self.root = (state, remaining)
        self.name = workflow.name
        self.is_instrumented = True

    def all_states(self):
        return (self.root,)

    def enabled(self, node):
        return self.workflow.enabled_actions(node[0])

    def execute(self, node, action):
        self.executions += 1
        state, remaining = node
        nxt, reply, violations, fp = self.workflow.step_with_footprint(state, *action)
        return transition_outcome((nxt, remaining - 1), action[0], reply, violations, fp)

    def canonical_state_key(self, node):
        return node[0]

    def remaining_bound(self, node):
        return node[1]


class ReachableSwapDomain:
    """Exact bounded domain of one configured matched workflow, including its third actors.

    Concrete (actor, action) identities and depth are part of the certificate.
    Rebuild on each exploration so a changed policy, serializer, bound or model
    cannot inherit a certificate issued to a different instance.
    """

    def __init__(self, workflow: Any, bound: int) -> None:
        self.name = workflow.name
        self.bound = bound
        self.is_instrumented = getattr(workflow, "fully_instrumented", False)
        self.transitions: dict[Any, dict[tuple[str, str], ActionOutcome]] = {}
        self.candidates: set[tuple[tuple[str, str], tuple[str, str]]] = set()
        if not self.is_instrumented:
            return
        queue = deque([(workflow.initial_state(), 0)])
        while queue:
            node = queue.popleft()
            if node in self.transitions:
                continue
            state, depth = node
            edges: dict[tuple[str, str], ActionOutcome] = {}
            self.transitions[node] = edges
            if depth >= bound:
                continue
            for actor, action in workflow.enabled_actions(state):
                nxt, observation, violations, footprint = workflow.step_with_footprint(state, actor, action)
                target = (nxt, depth + 1)
                edges[actor, action] = transition_outcome(target, actor, observation, violations, footprint)
                queue.append(target)
            self.candidates.update((a, b) for a, b in combinations(sorted(edges), 2) if a[0] != b[0])

    def all_states(self):
        return list(self.transitions)

    def enabled(self, node):
        return self.transitions[node].keys()

    def execute(self, node, action):
        return self.transitions[node][action]

    def canonical_state_key(self, node):
        return node[0]

    def remaining_bound(self, node):
        return self.bound - node[1]


def certified_workflow_pairs(workflow, bound):
    """Only successful M08 checks on this complete bounded model authorize pruning."""
    domain = ReachableSwapDomain(workflow, bound)
    if not domain.is_instrumented:
        return frozenset()
    return frozenset(
        (a, b) for a, b in domain.candidates if certify_swap(domain, a, b).certified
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
                if hasattr(self.wf, "step_with_footprint"):
                    nxt, obs, violations, fp = self.wf.step_with_footprint(state, actor, action)
                    result = transition_outcome((nxt, depth + 1), actor, obs, violations, fp)
                else:
                    nxt, obs, violations = self.wf.step(state, actor, action)
                    result = ActionOutcome((nxt, depth + 1), ((actor, canonical_request_bytes(obs)),), tuple(violations))
                nxt_key = result.next_state
                self._edges[((state, depth), (actor, action))] = result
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



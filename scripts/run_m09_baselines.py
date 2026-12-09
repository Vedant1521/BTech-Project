"""Generate the M09 matched DPOR baseline comparison table."""
from __future__ import annotations

import sys
from functools import cache
from itertools import permutations
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from dpor_explorer.explorer import ExplorerMode, explore_workflow
from dpor_explorer.models import (
    DelayedEnableBacktrackWorkflow,
    MatchedDispatchWorkflow,
    MatchedFestWorkflow,
    MatchedReceiptWorkflow,
    MatchedRoutingWorkflow,
    MatchedTicketWritersReaderWorkflow,
    normalize_reference_signatures,
)
from exhaustive_ref.engine import ViolationSignature, enumerate_workflow
from exhaustive_ref.workflows import DispatchWorkflow, FestWorkflow, ReceiptProbeWorkflow, RoutingWorkflow


def incident_reference(wf):
    return ReceiptProbeWorkflow(rich_receipt=wf.rich_receipt, include_route_extension=wf.routing,
                                paired=wf.paired, late_review=wf.late_review, gateway=wf.gateway,
                                admission=wf.admission, clean=wf.clean, max_depth=wf.max_depth)


def compare_reachable_transitions(wf, model):
    """Check every reachable action/reply/monitor edge, counting bounded legal schedules.

    Cache state pairs at equal remaining horizon. Each incoming order still contributes
    its full number of suffixes. The implementations retain separate successor logic.
    """
    if wf.max_depth != model.max_depth:
        raise AssertionError(f"Horizon mismatch for {wf.name}")

    @cache
    def count(left, right, remaining):
        reference_actions = sorted(model.enabled_actions(left))
        candidate_actions = sorted(wf.enabled_actions(right))
        if reference_actions != candidate_actions or len(set(reference_actions)) != len(reference_actions):
            raise AssertionError((wf.name, "enabled", remaining, reference_actions, candidate_actions))
        if model.has_unfinished_work(left) != wf.has_unfinished_work(right):
            raise AssertionError((wf.name, "terminal", left, right))
        if isinstance(wf, MatchedReceiptWorkflow):
            for field in ("eligible", "active_route", "saved", "generation", "route_version", "original", "retry", "refreshed"):
                if getattr(left, field) != getattr(right, field):
                    raise AssertionError((wf.name, field, left, right))
            review = "none" if left.review == "absent" else left.review
            if review != right.review or left.q_done != right.admitted:
                raise AssertionError((wf.name, "delivery/admission", left, right))
            if model.summarize(left)["fresh_completion"] != wf.summarize(right)["fresh_completion"]:
                raise AssertionError((wf.name, "fresh_completion", left, right))
        elif left != right:
            raise AssertionError((wf.name, "joint_state", left, right))
        if not reference_actions or remaining == 0:
            return 1
        total = 0
        for actor, action in reference_actions:
            left_next, left_reply, left_fail = model.step(left, actor, action)
            right_next, right_reply, right_fail, _ = wf.step_with_footprint(right, actor, action)
            if left_reply != right_reply or normalize_reference_signatures(left_fail) != frozenset(right_fail):
                raise AssertionError((wf.name, actor, action, left_reply, right_reply, left_fail, right_fail))
            total += count(left_next, right_next, remaining - 1)
        return total

    return count(model.initial_state(), wf.initial_state(), wf.max_depth)


def independent_reference(wf):
    """Return reference signatures, raw schedule count and the modeled event scope."""
    if isinstance(wf, MatchedRoutingWorkflow):
        model = RoutingWorkflow(wf.mode, option_a_full_route=wf.option_a, allow_r_before_p_only=wf.require_read)
    elif isinstance(wf, MatchedReceiptWorkflow):
        model = incident_reference(wf)
    elif isinstance(wf, MatchedDispatchWorkflow):
        model = DispatchWorkflow(faulty_a=wf.faulty_a)
    elif isinstance(wf, MatchedFestWorkflow):
        model = FestWorkflow(detailed_reply=wf.detailed_reply, faulty=wf.faulty)
    elif isinstance(wf, MatchedTicketWritersReaderWorkflow):
        orders = list(permutations(("add_A", "add_B", "read")))
        bad = any(o.index("add_B") < o.index("read") < o.index("add_A") for o in orders)
        signatures = set()
        if bad and wf.bug_on_partial_read:
            signatures.add(ViolationSignature(wf.name, "no_partial_B_only_view", "reader_3", "saw=B_only"))
        return signatures, len(orders), "order oracle"
    elif isinstance(wf, DelayedEnableBacktrackWorkflow):
        orders = [o for o in permutations(("write", "unlock", "read")) if o.index("unlock") < o.index("read")]
        signatures = set()
        if any(o.index("read") < o.index("write") for o in orders):
            signatures.add(ViolationSignature(wf.name, "read_after_A_init", "agent_B", "saw_shared_val=0"))
        return signatures, len(orders), "order oracle"
    else:
        raise TypeError(type(wf))
    result = enumerate_workflow(model)
    if compare_reachable_transitions(wf, model) != result.schedule_count:
        raise AssertionError(f"Reference action count mismatch on {wf.name}")
    return normalize_reference_signatures(result.signatures), result.schedule_count, "M06"


def main() -> None:
    workflows = [
        MatchedRoutingWorkflow("unchecked"),
        MatchedRoutingWorkflow("atomic_guard"),
        MatchedRoutingWorkflow("post_drain_admission", option_a_full_route=True),
        MatchedReceiptWorkflow(rich_receipt=False, include_route_extension=False),
        MatchedReceiptWorkflow(rich_receipt=True, include_route_extension=False),
        MatchedReceiptWorkflow(rich_receipt=False, include_route_extension=True),
        MatchedReceiptWorkflow(rich_receipt=True, include_route_extension=True),
        MatchedDispatchWorkflow(faulty_a=True),
        MatchedDispatchWorkflow(faulty_a=False),
        MatchedFestWorkflow(detailed_reply=False, faulty=True),
        MatchedFestWorkflow(detailed_reply=True, faulty=True),
        MatchedTicketWritersReaderWorkflow(bug_on_partial_read=True),
        DelayedEnableBacktrackWorkflow(),
    ]
    modes = [
        ExplorerMode.EXHAUSTIVE,
        ExplorerMode.COARSE_RW_DPOR,
        ExplorerMode.FIELD_RW_DPOR,
        ExplorerMode.CERTIFIED_OBSERVER_DPOR,
        ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC,
    ]

    print(
        "| Case | Method | Schedules | Unique States | Awake alternatives | Sig Match | Missing | Unexpected | ms | Probe ms | Locally certified label pairs | Bounded fallback | Ref schedules | Reference | Probes | Cache hits |"
    )
    print("| --- | --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- | ---: | ---: |")
    for wf in workflows:
        signatures, ref_count, source = independent_reference(wf)
        ref = explore_workflow(wf, ExplorerMode.EXHAUSTIVE)
        if ref.schedules_explored != ref_count:
            raise AssertionError(f"Exhaustive schedule count mismatch on {wf.name}: {ref.schedules_explored} != {ref_count}")
        for mode in modes:
            res = ref if mode == ExplorerMode.EXHAUSTIVE else explore_workflow(wf, mode)
            missing = len(signatures - res.signatures)
            unexpected = len(res.signatures - signatures)
            match = missing == 0 and unexpected == 0
            print(
                f"| `{wf.name}` | `{mode.value}` | {res.schedules_explored} "
                f"| {res.unique_states_visited} | {res.backtracks} "
                f"| {match} | {missing} | {unexpected} | {res.elapsed_ms:.3f} "
                f"| {res.certification_ms:.3f} | {res.certified_pair_count} | {res.bounded_fallback} | {ref_count} | {source} | {res.swap_probes} | {res.swap_cache_hits} |"
            )
            if mode != ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC and (not match or res.signatures != ref.signatures):
                raise AssertionError(f"Signature mismatch on {wf.name} with {mode.value}")

    print("\nOpen incident workflow with independent Q, horizon 13")
    for rich in (False, True):
        for gateway in ("unchecked", "atomic_guard"):
            wf = MatchedReceiptWorkflow(rich_receipt=rich, include_route_extension=True, paired=False,
                                        admission=True, gateway=gateway)
            paths = compare_reachable_transitions(wf, incident_reference(wf))
            print(f"- {wf.name}: {paths} bounded orders, matched enabled choices, replies and assertion events")


if __name__ == "__main__":
    main()

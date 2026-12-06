"""Generate the M09 matched DPOR baseline comparison table."""
from __future__ import annotations

import sys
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


def independent_reference(wf):
    """Return reference signatures, raw schedule count and the modeled event scope."""
    if isinstance(wf, MatchedRoutingWorkflow):
        model = RoutingWorkflow(wf.mode, option_a_full_route=wf.option_a)
    elif isinstance(wf, MatchedReceiptWorkflow):
        model = ReceiptProbeWorkflow(rich_receipt=wf.rich_receipt, include_route_extension=wf.routing)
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
    scope = "M06 projected events" if isinstance(wf, MatchedReceiptWorkflow) else "M06"
    if isinstance(wf, MatchedRoutingWorkflow) and wf.mode == "post_drain_admission":
        scope = "M06 post-publish Q only"
    return normalize_reference_signatures(result.signatures), result.schedule_count, scope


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
        "| Case | Method | Schedules | Unique States | Backtracks | Sig Match | Missing | Unexpected | ms | Cert ms | Cert pairs | Bounded fallback | Ref schedules | Reference |"
    )
    print("| --- | --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- |")
    for wf in workflows:
        signatures, ref_count, source = independent_reference(wf)
        ref = explore_workflow(wf, ExplorerMode.EXHAUSTIVE)
        for mode in modes:
            res = ref if mode == ExplorerMode.EXHAUSTIVE else explore_workflow(wf, mode)
            missing = len(signatures - res.signatures)
            unexpected = len(res.signatures - signatures)
            match = missing == 0 and unexpected == 0
            print(
                f"| `{wf.name}` | `{mode.value}` | {res.schedules_explored} "
                f"| {res.unique_states_visited} | {res.backtracks} "
                f"| {match} | {missing} | {unexpected} | {res.elapsed_ms:.3f} "
                f"| {res.certification_ms:.3f} | {res.certified_pair_count} | {res.bounded_fallback} | {ref_count} | {source} |"
            )
            if mode != ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC and (not match or res.signatures != ref.signatures):
                raise AssertionError(f"Signature mismatch on {wf.name} with {mode.value}")


if __name__ == "__main__":
    main()

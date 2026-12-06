"""Generate the M09 matched DPOR baseline comparison table."""
from __future__ import annotations

import sys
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
)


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
        "| Case | Method | Schedules | Unique States | Backtracks | Sig Match | Missing | Unexpected | ms |"
    )
    print("| --- | --- | ---: | ---: | ---: | --- | ---: | ---: | ---: |")
    for wf in workflows:
        ref = explore_workflow(wf, ExplorerMode.EXHAUSTIVE)
        for mode in modes:
            res = ref if mode == ExplorerMode.EXHAUSTIVE else explore_workflow(wf, mode)
            missing = len(ref.signatures - res.signatures)
            unexpected = len(res.signatures - ref.signatures)
            match = missing == 0 and unexpected == 0
            print(
                f"| `{wf.name}` | `{mode.value}` | {res.schedules_explored} "
                f"| {res.unique_states_visited} | {res.backtracks} "
                f"| {match} | {missing} | {unexpected} | {res.elapsed_ms:.3f} |"
            )


if __name__ == "__main__":
    main()

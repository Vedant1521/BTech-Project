"""Generate the M06 exhaustive reference table and witness report."""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from exhaustive_ref import EnumerationResult, enumerate_workflow
from exhaustive_ref.workflows import (
    BoundReachedWorkflow,
    DispatchWorkflow,
    FestWorkflow,
    ReceiptProbeWorkflow,
    RoutingWorkflow,
    TerminalDeadlockWorkflow,
    TransientViolationWorkflow,
)


def _format_terminals(res: EnumerationResult) -> str:
    parts = [f"{k.value}={v}" for k, v in res.terminal_counts.items() if v > 0]
    return ", ".join(parts) if parts else "none"


def _format_signatures(res: EnumerationResult) -> str:
    if not res.signatures:
        return "none"
    return "; ".join(f"{s.invariant}({s.role}:{s.detail})" for s in sorted(res.signatures))


def _format_witness(res: EnumerationResult) -> str:
    if not res.signatures:
        return "—"
    chunks: list[str] = []
    for sig in sorted(res.signatures):
        w = res.witnesses[sig]
        chunks.append(f"`{' -> '.join(w.action_labels)}`")
    return " ; ".join(chunks)


def build_m06_suite() -> list[EnumerationResult]:
    cases = [
        RoutingWorkflow("unchecked"),
        RoutingWorkflow("idempotent_only"),
        RoutingWorkflow("route_version_only"),
        RoutingWorkflow("atomic_guard"),
        RoutingWorkflow("post_drain_admission", option_a_full_route=True),
        RoutingWorkflow("post_drain_admission", option_a_full_route=False),
        ReceiptProbeWorkflow(rich_receipt=False, include_route_extension=False),
        ReceiptProbeWorkflow(rich_receipt=True, include_route_extension=False),
        ReceiptProbeWorkflow(rich_receipt=False, include_route_extension=True, late_review=False),
        ReceiptProbeWorkflow(rich_receipt=True, include_route_extension=True, late_review=False),
        ReceiptProbeWorkflow(rich_receipt=True, include_route_extension=True, late_review=True),
        *[ReceiptProbeWorkflow(rich_receipt=True, include_route_extension=True,
                               clean=clean, gateway=gateway)
          for clean in (False, True) for gateway in ("atomic_guard", "reject_all")],
        DispatchWorkflow(faulty_a=True),
        DispatchWorkflow(faulty_a=False),
        FestWorkflow(detailed_reply=False, faulty=True),
        FestWorkflow(detailed_reply=True, faulty=True),
        FestWorkflow(detailed_reply=True, faulty=False),
        TransientViolationWorkflow(),
        TerminalDeadlockWorkflow(),
        BoundReachedWorkflow(target_steps=4, max_depth=2),
    ]
    return [enumerate_workflow(wf) for wf in cases]


def main() -> None:
    results = build_m06_suite()
    print("| Case | Legal Schedules | Successful Tasks | Terminal Reasons | Violation Signatures | Witness Schedule |")
    print("| --- | ---: | ---: | --- | --- | --- |")
    for res in results:
        print(
            f"| `{res.case_name}` | {res.schedule_count} | {sum(s.task_completed for s in res.schedules)} "
            f"| {_format_terminals(res)} "
            f"| {_format_signatures(res)} | {_format_witness(res)} |"
        )


if __name__ == "__main__":
    main()

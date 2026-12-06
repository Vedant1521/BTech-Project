"""Generate the M07 checkpoint-fidelity verification summary and negative controls."""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from checkpoint_replay import (
    DecisionBank,
    FaultySnapshotOptions,
    PilotRuntime,
    ReplayMode,
    RunStatus,
    compare_snapshots,
    verify_checkpoint_fidelity,
)


def _populate_bank(
    runtime_factory, schedule: list[tuple[str, str]]
) -> DecisionBank:
    bank = DecisionBank()
    rt: PilotRuntime = runtime_factory()
    for actor, action in schedule:
        payload = rt.build_request_payload(actor)
        bank.put(payload, action)
        rt.step(actor, action)
    return bank


def main() -> None:
    rich_schedule = [
        ("traffic", "R_read_eligible"),
        ("maintenance", "D_withdraw_S3"),
        ("capacity", "C_stage_S4"),
        ("gateway", "G_commit_S4"),
        ("maintenance", "M_decide"),
        ("traffic", "T_consume_inbox_and_refresh"),
        ("traffic", "P_publish_route"),
    ]
    min_schedule = [
        ("traffic", "R_read_eligible"),
        ("capacity", "C_stage_S4"),
        ("gateway", "G_commit_S4"),
        ("maintenance", "D_withdraw_S3"),
        ("maintenance", "M_decide"),
        ("traffic", "P_publish_route"),
    ]

    def build_fixed_plan(seq: list[tuple[str, str]]) -> dict[str, list[str]]:
        plan: dict[str, list[str]] = {}
        for actor, action in seq:
            plan.setdefault(actor, []).append(action)
        return plan

    fixed_reports = [
        verify_checkpoint_fidelity(
            case_name=f"fixed_rich@prefix={p}",
            runtime_factory=lambda: PilotRuntime(
                mode=ReplayMode.FIXED_CALLS,
                rich_receipt=True,
                fixed_plan=build_fixed_plan(rich_schedule),
            ),
            schedule_choices=rich_schedule,
            prefix_len=p,
        )
        for p in (1, 3, 5)
    ] + [
        verify_checkpoint_fidelity(
            case_name=f"fixed_min@prefix={p}",
            runtime_factory=lambda: PilotRuntime(
                mode=ReplayMode.FIXED_CALLS,
                rich_receipt=False,
                fixed_plan=build_fixed_plan(min_schedule),
            ),
            schedule_choices=min_schedule,
            prefix_len=p,
        )
        for p in (2, 4)
    ]

    bank = _populate_bank(
        lambda: PilotRuntime(mode=ReplayMode.OBSERVATION_POLICY, rich_receipt=True),
        rich_schedule,
    )
    obs_reports = [
        verify_checkpoint_fidelity(
            case_name=f"obs_bank_rich@prefix={p}",
            runtime_factory=lambda: PilotRuntime(
                mode=ReplayMode.OBSERVATION_POLICY,
                rich_receipt=True,
                decision_bank=bank,
            ),
            schedule_choices=rich_schedule,
            prefix_len=p,
            decision_bank=bank,
        )
        for p in (1, 2, 4, 5)
    ]

    # Negative controls
    def inbox_rt_factory() -> PilotRuntime:
        rt = PilotRuntime(mode=ReplayMode.OBSERVATION_POLICY, rich_receipt=True)
        # Enqueue out-of-id order so sorting by id alters FIFO inbox order.
        rt.enqueue_inbox("traffic", {"id": "m2", "note": "second_in_id_first_in_fifo"})
        rt.enqueue_inbox("traffic", {"id": "m1", "note": "first_in_id_second_in_fifo"})
        return rt

    neg_inbox = verify_checkpoint_fidelity(
        case_name="neg:omit_inbox_order",
        runtime_factory=inbox_rt_factory,
        schedule_choices=[("traffic", "T_consume_inbox_and_refresh")],
        prefix_len=0,
        faulty_options=FaultySnapshotOptions(omit_inbox_order=True),
    )
    neg_pending = verify_checkpoint_fidelity(
        case_name="neg:omit_pending_effects",
        runtime_factory=lambda: PilotRuntime(
            mode=ReplayMode.OBSERVATION_POLICY, rich_receipt=True
        ),
        schedule_choices=rich_schedule,
        prefix_len=3,  # Right after C_stage_S4, before G_commit_S4
        faulty_options=FaultySnapshotOptions(omit_pending_effects=True),
    )
    neg_rng = verify_checkpoint_fidelity(
        case_name="neg:omit_rng_state",
        runtime_factory=lambda: PilotRuntime(
            mode=ReplayMode.OBSERVATION_POLICY, rich_receipt=True
        ),
        schedule_choices=rich_schedule,
        prefix_len=2,
        faulty_options=FaultySnapshotOptions(omit_rng_state=True),
    )

    # Identical rendered reply, changed underlying resource
    rt_rev1 = PilotRuntime(rich_receipt=False, backing_rev_s3=1)
    rt_rev2 = PilotRuntime(rich_receipt=False, backing_rev_s3=2)
    reply1 = rt_rev1.step("maintenance", "D_withdraw_S3")
    reply2 = rt_rev2.step("maintenance", "D_withdraw_S3")
    backing_mismatch = compare_snapshots(1, rt_rev1.snapshot(), rt_rev2.snapshot())

    # Open frontier on missing decision-bank entry
    partial_bank = DecisionBank()
    rt_open = PilotRuntime(
        mode=ReplayMode.OBSERVATION_POLICY, rich_receipt=True, decision_bank=partial_bank
    )
    open_outcome = rt_open.run_schedule([("traffic", "R_read_eligible")])

    fixed_ok = sum(1 for r in fixed_reports if r.exact_match)
    obs_ok = sum(1 for r in obs_reports if r.exact_match)
    print("## M07 Deterministic Mode Restore Summary")
    print(f"- `fixed_calls`: {fixed_ok}/{len(fixed_reports)} exact restores")
    print(f"- `observation_policy`: {obs_ok}/{len(obs_reports)} exact restores")
    print(
        f"- `open_frontier`: status={open_outcome.status.value} "
        f"hash={open_outcome.open_frontier_hash[:12]}..."
    )
    print(
        f"- `identical_reply_changed_resource`: reply1={reply1!r} reply2={reply2!r} "
        f"first_mismatch={backing_mismatch.component if backing_mismatch else 'none'}"
    )
    print()
    print("| Check | Mode | Prefix | Exact Match | First Mismatching Component |")
    print("| --- | --- | ---: | --- | --- |")
    for r in [*fixed_reports, *obs_reports, neg_inbox, neg_pending, neg_rng]:
        comp = r.first_mismatch.component if r.first_mismatch else "none"
        print(
            f"| `{r.case_name}` | `{r.mode.value}` | {r.prefix_len} | {r.exact_match} | `{comp}` |"
        )


if __name__ == "__main__":
    main()

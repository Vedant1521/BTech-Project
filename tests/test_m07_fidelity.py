"""Tests for M07 checkpoint fidelity, decision-bank keying, and negative controls."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from checkpoint_replay import (
    DecisionBank,
    FaultySnapshotOptions,
    OpenFrontierError,
    PilotRuntime,
    ReplayMode,
    RequestByteMismatchError,
    RunStatus,
    canonical_request_bytes,
    compare_snapshots,
    verify_checkpoint_fidelity,
)


def _fixed_plan_from_schedule(seq: list[tuple[str, str]]) -> dict[str, list[str]]:
    plan: dict[str, list[str]] = {}
    for actor, action in seq:
        plan.setdefault(actor, []).append(action)
    return plan


def _build_bank(runtime_factory, schedule: list[tuple[str, str]]) -> DecisionBank:
    bank = DecisionBank()
    rt: PilotRuntime = runtime_factory()
    for actor, action in schedule:
        bank.put(rt.build_request_payload(actor), action)
        rt.step(actor, action)
    return bank


class M07CheckpointFidelityTests(unittest.TestCase):
    RICH_SCHEDULE = [
        ("traffic", "R_read_eligible"),
        ("maintenance", "D_withdraw_S3"),
        ("capacity", "C_stage_S4"),
        ("gateway", "G_commit_S4"),
        ("maintenance", "M_decide"),
        ("traffic", "T_consume_inbox_and_refresh"),
        ("traffic", "P_publish_route"),
    ]

    def test_exact_restore_fixed_calls_multiple_prefixes(self) -> None:
        for prefix in (0, 1, 3, 5, 7):
            report = verify_checkpoint_fidelity(
                case_name=f"fixed@p={prefix}",
                runtime_factory=lambda: PilotRuntime(
                    mode=ReplayMode.FIXED_CALLS,
                    rich_receipt=True,
                    fixed_plan=_fixed_plan_from_schedule(self.RICH_SCHEDULE),
                ),
                schedule_choices=self.RICH_SCHEDULE,
                prefix_len=prefix,
            )
            self.assertTrue(report.exact_match, msg=str(report))
            self.assertIsNone(report.first_mismatch)
            self.assertEqual(report.original_status, RunStatus.COMPLETED)
            self.assertEqual(report.restored_status, RunStatus.COMPLETED)

    def test_exact_restore_observation_policy_with_frozen_bank(self) -> None:
        bank = _build_bank(
            lambda: PilotRuntime(mode=ReplayMode.OBSERVATION_POLICY, rich_receipt=True),
            self.RICH_SCHEDULE,
        )
        for prefix in (1, 2, 4, 5):
            report = verify_checkpoint_fidelity(
                case_name=f"obs@p={prefix}",
                runtime_factory=lambda: PilotRuntime(
                    mode=ReplayMode.OBSERVATION_POLICY,
                    rich_receipt=True,
                    decision_bank=bank,
                ),
                schedule_choices=self.RICH_SCHEDULE,
                prefix_len=prefix,
                decision_bank=bank,
            )
            self.assertTrue(report.exact_match, msg=str(report))
            self.assertIsNone(report.first_mismatch)

    def test_negative_control_omitting_inbox_order_detected(self) -> None:
        def factory() -> PilotRuntime:
            rt = PilotRuntime(mode=ReplayMode.OBSERVATION_POLICY, rich_receipt=True)
            rt.enqueue_inbox("traffic", {"id": "m2", "msg": "second"})
            rt.enqueue_inbox("traffic", {"id": "m1", "msg": "first"})
            return rt

        report = verify_checkpoint_fidelity(
            case_name="omit_inbox_order",
            runtime_factory=factory,
            schedule_choices=[("traffic", "T_consume_inbox_and_refresh")],
            prefix_len=0,
            faulty_options=FaultySnapshotOptions(omit_inbox_order=True),
        )
        self.assertFalse(report.exact_match)
        self.assertIsNotNone(report.first_mismatch)
        self.assertEqual(report.first_mismatch.component, "queued_messages")

    def test_negative_control_omitting_pending_effect_detected(self) -> None:
        report = verify_checkpoint_fidelity(
            case_name="omit_pending_effects",
            runtime_factory=lambda: PilotRuntime(
                mode=ReplayMode.OBSERVATION_POLICY, rich_receipt=True
            ),
            schedule_choices=self.RICH_SCHEDULE,
            prefix_len=3,  # After C_stage_S4, before G_commit_S4
            faulty_options=FaultySnapshotOptions(omit_pending_effects=True),
        )
        self.assertFalse(report.exact_match)
        self.assertIsNotNone(report.first_mismatch)
        self.assertEqual(report.first_mismatch.component, "pending_effects")

    def test_negative_control_omitting_rng_state_detected(self) -> None:
        report = verify_checkpoint_fidelity(
            case_name="omit_rng_state",
            runtime_factory=lambda: PilotRuntime(
                mode=ReplayMode.OBSERVATION_POLICY, rich_receipt=True
            ),
            schedule_choices=self.RICH_SCHEDULE,
            prefix_len=2,
            faulty_options=FaultySnapshotOptions(omit_rng_state=True),
        )
        self.assertFalse(report.exact_match)
        self.assertIsNotNone(report.first_mismatch)
        self.assertEqual(report.first_mismatch.component, "rng_state")

    def test_identical_rendered_reply_with_changed_underlying_resource(self) -> None:
        rt1 = PilotRuntime(rich_receipt=False, backing_rev_s3=1)
        rt2 = PilotRuntime(rich_receipt=False, backing_rev_s3=2)
        reply1 = rt1.step("maintenance", "D_withdraw_S3")
        reply2 = rt2.step("maintenance", "D_withdraw_S3")
        self.assertEqual(reply1, reply2)
        self.assertEqual(reply1, "D_ok:S3")

        mismatch = compare_snapshots(1, rt1.snapshot(), rt2.snapshot())
        self.assertIsNotNone(mismatch)
        self.assertEqual(mismatch.component, "resource_backing_rev")

    def test_decision_bank_missing_entry_is_open_frontier(self) -> None:
        empty_bank = DecisionBank()
        rt = PilotRuntime(
            mode=ReplayMode.OBSERVATION_POLICY,
            rich_receipt=True,
            decision_bank=empty_bank,
        )
        outcome = rt.run_schedule([("traffic", "R_read_eligible")])
        self.assertEqual(outcome.status, RunStatus.OPEN_FRONTIER)
        self.assertIsNotNone(outcome.open_frontier_hash)

        with self.assertRaises(OpenFrontierError):
            empty_bank.lookup(rt.build_request_payload("traffic"))

    def test_decision_bank_verifies_full_serialized_bytes_on_hash_hit(self) -> None:
        rt = PilotRuntime(mode=ReplayMode.OBSERVATION_POLICY, rich_receipt=True)
        payload = rt.build_request_payload("traffic")
        bank = DecisionBank()
        digest = bank.put(payload, "R_read_eligible")

        # Exact payload succeeds and returns matching serialized bytes.
        hit_digest, hit_bytes, action = bank.lookup(payload)
        self.assertEqual(hit_digest, digest)
        self.assertEqual(hit_bytes, canonical_request_bytes(payload))
        self.assertEqual(action, "R_read_eligible")

        # Simulate a hash collision / stale entry under the same digest key.
        bank.put_raw_for_test(digest, b'{"corrupted":"bytes"}', "R_read_eligible")
        with self.assertRaises(RequestByteMismatchError):
            bank.lookup(payload)


if __name__ == "__main__":
    unittest.main()

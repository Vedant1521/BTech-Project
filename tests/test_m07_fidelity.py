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


from checkpoint_replay.incident import IncidentReplayRuntime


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

    def test_uninterrupted_factory_is_called_once_and_reply_only_drift_fails(self) -> None:
        class BrokenRenderer(PilotRuntime):
            restored = False

            @classmethod
            def restore(cls, snap, **kwargs):
                runtime = super().restore(snap, **kwargs)
                runtime.restored = True
                return runtime

            def step(self, actor, action):
                reply = super().step(actor, action)
                return reply + "!" if self.restored else reply

        calls = []
        def factory():
            calls.append(1)
            return BrokenRenderer(rich_receipt=True)
        report = verify_checkpoint_fidelity(case_name="reply-only", runtime_factory=factory,
                                            schedule_choices=self.RICH_SCHEDULE, prefix_len=3)
        self.assertEqual(len(calls), 1)
        self.assertFalse(report.exact_match)
        self.assertEqual((report.first_mismatch.step_index, report.first_mismatch.component),
                         (4, "rendered_reply"))

    def test_horizon_prefix_completion_and_infeasible_outcomes(self) -> None:
        self.assertEqual(PilotRuntime().run_schedule([]).status, RunStatus.PREFIX)
        cut = PilotRuntime(max_steps=1).run_schedule(self.RICH_SCHEDULE)
        self.assertEqual(cut.status, RunStatus.BOUND_REACHED)
        self.assertFalse(cut.final_snapshot.prop.terminated)
        self.assertEqual(PilotRuntime.restore(cut.final_snapshot).max_steps, 1)
        full = PilotRuntime(rich_receipt=True, max_steps=len(self.RICH_SCHEDULE)).run_schedule(self.RICH_SCHEDULE)
        self.assertEqual(full.status, RunStatus.COMPLETED)
        self.assertTrue(full.final_snapshot.prop.terminated)
        empty = PilotRuntime(mode=ReplayMode.FIXED_CALLS, fixed_plan={}, max_steps=2)
        rejected = empty.run_schedule(self.RICH_SCHEDULE[:1])
        self.assertEqual(rejected.status, RunStatus.INFEASIBLE_CONTINUATION)
        self.assertEqual(rejected.infeasible_action, self.RICH_SCHEDULE[0])
        self.assertEqual(rejected.final_snapshot.inputs.logical_clock, 0)
        with self.assertRaises(ValueError):
            PilotRuntime.restore(cut.final_snapshot, max_steps=2)

    def test_staged_fixture_freezes_every_delivered_tool_reply_in_order(self) -> None:
        rt = PilotRuntime(rich_receipt=True)
        history = rt.run_schedule(self.RICH_SCHEDULE).final_snapshot.agents.delivered_history["maintenance"]
        self.assertEqual(history, ({"reply": "D_ok:S3:count=2"}, {"reply": "M_decided:request_review"}))
        free = PilotRuntime(mode=ReplayMode.FIXED_CALLS).snapshot()
        with self.assertRaises(ValueError):
            PilotRuntime.restore(free, fixed_plan={"traffic": ["R_read_eligible"]})

    def test_request_identity_and_pending_transport_are_separate(self):
        context = {"provider": "fixture", "resolved_model": "fixture-v1", "sample_index": 0,
                   "system_prompt": "inspect", "messages": [{"role": "user", "content": "status"}],
                   "tool_schemas": [{"name": "read", "return_schema": {"type": "object"}}]}
        rt = PilotRuntime(request_contexts={"traffic": context})
        request = rt.build_request_payload("traffic")
        bank = DecisionBank()
        bank.put(request, "R_read_eligible")
        rt.enqueue_inbox("traffic", {"id": "undelivered"})
        self.assertEqual(rt.build_request_payload("traffic"), request)
        for key in context:
            changed = {**context, key: "different"}
            other = PilotRuntime(request_contexts={"traffic": changed})
            with self.assertRaises(OpenFrontierError):
                bank.lookup(other.build_request_payload("traffic"))
        rt._pending_requests.append({"call_id": "pending"})
        checkpoint = rt.snapshot()
        self.assertEqual(PilotRuntime.restore(checkpoint).snapshot(), checkpoint)
        mismatch = compare_snapshots(0, checkpoint, rt.snapshot(FaultySnapshotOptions(omit_pending_requests=True)))
        self.assertEqual(mismatch.component, "pending_requests")
        for invalid in (float("nan"), {1: "alias"}, object()):
            with self.assertRaises((TypeError, ValueError)):
                canonical_request_bytes({"nested": invalid})

    def test_checkpoint_owns_remaining_plan_and_bank(self) -> None:
        plan = _fixed_plan_from_schedule(self.RICH_SCHEDULE)
        rt = PilotRuntime(mode=ReplayMode.FIXED_CALLS, rich_receipt=True, fixed_plan=plan, max_steps=9)
        rt.run_schedule(self.RICH_SCHEDULE[:1])
        saved = rt.snapshot()
        self.assertEqual(PilotRuntime.restore(saved).run_schedule(self.RICH_SCHEDULE[1:]).status, RunStatus.COMPLETED)
        with self.assertRaises(ValueError):
            PilotRuntime.restore(saved, fixed_plan=plan)
        bank = DecisionBank()
        payload = PilotRuntime().build_request_payload("traffic")
        bank.put(payload, "R_read_eligible")
        with self.assertRaises(ValueError):
            bank.put(payload, "different")
        rt = PilotRuntime(decision_bank=bank)
        initial = rt.snapshot()
        bank.put({"new": "entry"}, "different")
        self.assertEqual(initial, PilotRuntime.restore(initial).snapshot())
        with self.assertRaises(ValueError):
            PilotRuntime.restore(initial, decision_bank=bank)
        frontier = PilotRuntime(decision_bank=DecisionBank()).run_schedule(self.RICH_SCHEDULE[:1])
        self.assertEqual(frontier.open_frontier_bytes, canonical_request_bytes(payload))

    def test_atomic_incident_forks_share_snapshot_and_preserve_recipient_boundary(self) -> None:
        for rich in (False, True):
            rt = IncidentReplayRuntime(rich_receipt=rich)
            rt.step("traffic", "R_read_eligible")
            checkpoint = rt.snapshot()
            d, c = ("maintenance", "D_withdraw_S3"), ("capacity", "C_ready_S4")
            outcomes = []
            for order in ([d, c], [c, d]):
                branch = IncidentReplayRuntime.restore(checkpoint)
                result = branch.run_schedule(order)
                self.assertEqual(result.status, RunStatus.PREFIX)
                self.assertEqual(result.final_snapshot.business.eligible, ("S1", "S2", "S4"))
                outcomes.append(result.final_snapshot)
            left, right = outcomes
            self.assertEqual(left.per_agent_request_bytes["capacity"], right.per_agent_request_bytes["capacity"])
            self.assertEqual(left.per_agent_request_bytes["traffic"], right.per_agent_request_bytes["traffic"])
            self.assertEqual(left.per_agent_request_bytes["maintenance"] == right.per_agent_request_bytes["maintenance"],
                             not rich)
            branch = IncidentReplayRuntime.restore(left)
            if rich:
                branch.step("maintenance", "request_review")
                queued = branch.snapshot()
                self.assertEqual(queued.agents.ordered_inboxes["traffic"], ())
                self.assertEqual(len(queued.business.pending_effects), 1)
                restored = IncidentReplayRuntime.restore(queued)
                for choice in [("maintenance", "finish"), ("capacity", "C_stop"), ("gateway", "G_deliver_review")]:
                    self.assertEqual(branch.step(*choice), restored.step(*choice))
                self.assertEqual(branch.snapshot(), restored.snapshot())
                self.assertEqual(branch.snapshot().agents.ordered_inboxes["traffic"], ({"review": "review1"},))

    def test_omitted_pending_review_fails_before_replay_can_consume_it(self) -> None:
        sequence = [("traffic", "R_read_eligible"), ("maintenance", "D_withdraw_S3"),
                    ("capacity", "C_ready_S4"), ("maintenance", "request_review"),
                    ("maintenance", "finish"), ("capacity", "C_stop"), ("gateway", "G_deliver_review")]
        report = verify_checkpoint_fidelity(case_name="queued", runtime_factory=lambda: IncidentReplayRuntime(rich_receipt=True),
                                            schedule_choices=sequence, prefix_len=4,
                                            faulty_options=FaultySnapshotOptions(omit_pending_effects=True))
        self.assertFalse(report.exact_match)
        self.assertEqual(report.first_mismatch.component, "pending_effects")
        self.assertEqual(report.restored_status, RunStatus.RESTORE_MISMATCH)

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

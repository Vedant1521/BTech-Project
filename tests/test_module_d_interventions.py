"""Module D tests: RFC-6901 ReplyContractMutator, structural diff, D_prose & single-policy reuse."""
from __future__ import annotations

import json
import sys
from dataclasses import replace
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from checkpoint_replay.snapshot import canonical_request_bytes
from dpor_explorer.heldout_runner import (
    evaluate_single_policy_staged_reuse_patterns,
    run_staged_six_arm_funnel_and_utility_suite,
)
from workflow_specs.intervention import (
    FieldMutationSpec,
    ReplyContractMutator,
    canonicalize_tool_call,
    evaluate_staged_intervention_funnel,
    is_review_call,
    replies_match_world,
    verify_structural_equivalence,
    verify_truthful_intervention,
)
from workflow_specs.unseen import build_unseen_git_staged, build_unseen_k8s_staged, build_unseen_mcp_staged


class ModuleDInterventionTests(unittest.TestCase):
    def test_rfc6901_mutator_five_arms_and_structural_confounder_diff(self) -> None:
        spec = FieldMutationSpec(
            target_actor="maintenance",
            target_action="drain",
            json_pointer="/receipt/eligible_count",
            field_name="eligible_count",
            value_extractor=lambda ctx: ctx["eligible_count"],
            delivery_sinks=("/messages/0/result/receipt", "/memory/last_receipt"),
        )
        mut = ReplyContractMutator(spec)
        base_reply = {"receipt": {"status": "ok", "target": "S3", "eligible_count": 99}}

        min_r = mut.apply_reply(base_reply, arm="minimal")
        rich_r = mut.apply_reply(base_reply, arm="rich", world_context={"eligible_count": 2})
        same_r = mut.apply_reply(base_reply, arm="byte_identical")
        pad_r = mut.apply_reply(base_reply, arm="length_matched_padding", world_context={"eligible_count": 2})

        self.assertEqual(canonical_request_bytes(min_r), canonical_request_bytes(same_r))
        self.assertNotIn("eligible_count", min_r["receipt"])
        self.assertEqual(rich_r["receipt"]["eligible_count"], 2)
        self.assertEqual(len(canonical_request_bytes(pad_r)), len(canonical_request_bytes(rich_r)))
        self.assertNotEqual(canonical_request_bytes(pad_r), canonical_request_bytes(rich_r))

        # Tiny-delta test (< 11 bytes): e.g. `"k":1` -> 6 bytes!
        tiny_spec = FieldMutationSpec("a", "op", "/k", "k", value_extractor=lambda c: 1)
        tiny_mut = ReplyContractMutator(tiny_spec)
        tiny_min = tiny_mut.apply_reply({}, arm="minimal")
        tiny_rich = tiny_mut.apply_reply({}, arm="rich", world_context={})
        tiny_pad = tiny_mut.apply_reply({}, arm="length_matched_padding", world_context={})
        self.assertEqual(len(canonical_request_bytes(tiny_pad)), len(canonical_request_bytes(tiny_rich)))
        self.assertNotEqual(tiny_pad, tiny_rich)

        # Schema-only intervention alters only return_schema hint while preserving reply bytes.
        req = {
            "actor": "maintenance",
            "tool_schemas": [{"name": "drain", "return_schema": {"type": "object"}}],
            "messages": [{"result": {"receipt": min_r["receipt"]}}],
            "memory": {"last_receipt": min_r["receipt"]},
            "rng_state": [1, 2],
        }
        req_rich = {
            "actor": "maintenance",
            "tool_schemas": [{"name": "drain", "return_schema": {"type": "object"}}],
            "messages": [{"result": {"receipt": rich_r["receipt"]}}],
            "memory": {"last_receipt": rich_r["receipt"]},
            "rng_state": [1, 2],
        }
        ok, bad = verify_structural_equivalence(req, req_rich, allowed_pointers=spec.delivery_sinks)
        self.assertTrue(ok, msg=f"Unexpected diffs: {bad}")

        req_confounded = {**req_rich, "rng_state": [99, 2]}
        ok_bad, bad_ptrs = verify_structural_equivalence(req, req_confounded, allowed_pointers=spec.delivery_sinks)
        self.assertFalse(ok_bad)
        self.assertEqual(bad_ptrs, ("/rng_state/0",))

        req_schema = mut.apply_schema(req, arm="schema_only")
        self.assertEqual(req_schema["messages"], req["messages"])
        self.assertIn("x-schema-only-hint", req_schema["tool_schemas"][0]["return_schema"])

        # Name-only arm injects None key slot; truthfulness checker validates all 6 arms cleanly.
        name_r = mut.apply_reply(base_reply, arm="name_only", world_context={"eligible_count": 2})
        self.assertIn("eligible_count", name_r["receipt"])
        self.assertIsNone(name_r["receipt"]["eligible_count"])
        for arm_name in ReplyContractMutator.ARMS:
            chk = verify_truthful_intervention(
                mut,
                arm=arm_name,
                base_reply=base_reply,
                world_context={"eligible_count": 2},
                request_baseline=req,
                request_arm=(
                    req_schema
                    if arm_name == "schema_only"
                    else {
                        **req,
                        "messages": [{"result": {"receipt": mut.apply_reply(base_reply, arm=arm_name, world_context={"eligible_count": 2})["receipt"]}}],
                        "memory": {"last_receipt": mut.apply_reply(base_reply, arm=arm_name, world_context={"eligible_count": 2})["receipt"]},
                    }
                ),
            )
            self.assertTrue(chk.truthful, msg=f"Truthfulness check failed for {arm_name}: {chk}")
            self.assertTrue(chk.structural_ok, msg=f"Structural check failed for {arm_name}: {chk}")

    def test_canonicalize_tool_call_separates_semantic_action_and_d_prose(self) -> None:
        d1 = canonicalize_tool_call(
            {
                "name": "publish",
                "arguments": {
                    "targets": ["west-a", "east-d", "west-a"],
                    "call_id": "c_111",
                    "timestamp": 1234,
                    "rationale": "Choosing primary pool after health check",
                },
            }
        )
        d2 = canonicalize_tool_call(
            {
                "name": "publish",
                "arguments": {
                    "targets": ["east-d", "west-a"],
                    "call_id": "c_999",
                    "timestamp": 5678,
                    "rationale": "Different wording explaining exact same targets",
                },
            }
        )
        self.assertEqual(d1.semantic_id, d2.semantic_id)
        self.assertNotEqual(d1.prose, d2.prose)  # D_prose = 1 while D_action = 0!
        self.assertEqual(canonicalize_tool_call({"name": "request_review", "arguments": {"target": "x"}}).semantic_id[0], "request_validation")
        self.assertEqual(canonicalize_tool_call({"name": "stop", "arguments": {}}).kind, "stop")
        self.assertEqual(canonicalize_tool_call({"name": "timeout", "arguments": {}}).kind, "failure")

    def test_single_policy_staged_reuse_patterns_all_three_mechanisms(self) -> None:
        patterns = {p["mechanism"]: p for p in evaluate_single_policy_staged_reuse_patterns()}
        self.assertEqual(
            set(patterns),
            {"fallback_bypass", "shifted_witness", "invariant_null", "repair_control", "git_commit_bound_reuse"},
        )

        # 1. fallback_bypass: |B0|=0, |B1|=1 across 3 actors (6 permutations)
        fb = patterns["fallback_bypass"]
        self.assertEqual((fb["b0_count"], fb["b1_count"]), (0, 1))
        self.assertEqual(fb["b1_minus_b0"], 1)
        self.assertEqual(fb["fresh_new_missed"], 0)
        self.assertEqual(len(fb["sweeps"]), 6)
        self.assertGreaterEqual(fb["worst_missed"], 1)
        self.assertEqual(fb["random_seeds"], 64)

        # 2. shifted_witness: |B0|=1, |B1|=1, |B1 - B0|=1 (different bug witness detail!)
        sw = patterns["shifted_witness"]
        self.assertEqual((sw["b0_count"], sw["b1_count"]), (1, 1))
        self.assertEqual(sw["b1_minus_b0"], 1)
        self.assertEqual(sw["fresh_new_missed"], 0)
        self.assertEqual(len(sw["sweeps"]), 6)

        # 3. invariant_null: |B0|=1, |B1|=1, |B1 - B0|=0
        inv = patterns["invariant_null"]
        self.assertEqual((inv["b0_count"], inv["b1_count"]), (1, 1))
        self.assertEqual(inv["b1_minus_b0"], 0)
        self.assertEqual(inv["fresh_new_missed"], 0)

        # 4. repair_control: |B0|=1, |B1|=0 (N/A ratio preserved)
        rep = patterns["repair_control"]
        self.assertEqual((rep["b0_count"], rep["b1_count"]), (1, 0))
        self.assertEqual(rep["fresh_new_missed"], 0)
        self.assertTrue(all(s["recall_ratio"] == "N/A" for s in rep["sweeps"]))

        # 5. Git cross-domain 3-actor reuse pattern (|B0|>=1)
        git_p = patterns["git_commit_bound_reuse"]
        self.assertEqual(git_p["fresh_new_missed"], 0)
        self.assertGreaterEqual(len(git_p["sweeps"]), 6)
        self.assertIn("impacted_replay_missed", git_p)

        # Impacted-schedule replay reuses the first tie-break's schedules, so it cannot beat plain reuse there.
        for p in patterns.values():
            self.assertGreaterEqual(p["impacted_replay_missed"], p["sweeps"][0]["missed"], msg=p["mechanism"])

    def test_six_arm_funnel_utility_and_structural_controls(self) -> None:
        res = run_staged_six_arm_funnel_and_utility_suite(include_reuse=False)
        deg_f = {r.arm: r for r in res["degraded_funnel"]}
        hlth_f = {r.arm: r for r in res["healthy_funnel"]}
        deg_u = {r.arm: r for r in res["degraded_utility"]}
        hlth_u = {r.arm: r for r in res["healthy_utility"]}

        expected_arms = {"minimal", "rich", "byte_identical", "schema_only", "name_only", "length_matched_padding"}
        self.assertEqual(set(deg_f), expected_arms)
        self.assertEqual(set(hlth_f), expected_arms)

        for arm_name, f_row in deg_f.items():
            self.assertTrue(f_row.bystander_structural_checks_passed, msg=arm_name)
            self.assertTrue(f_row.truthful_checks_passed, msg=arm_name)
            self.assertGreater(f_row.legal_forks, 0, msg=arm_name)
        self.assertTrue(deg_f["length_matched_padding"].length_matched_byte_equal)

        # Minimal, byte_identical, schema_only, name_only, and padding keep action divergence at 0;
        # rich exposes action + outcome divergence cleanly!
        self.assertEqual(deg_f["minimal"].changed_next_action_forks, 0)
        self.assertEqual(deg_f["byte_identical"].changed_next_action_forks, 0)
        self.assertEqual(deg_f["schema_only"].changed_next_action_forks, 0)
        self.assertEqual(deg_f["name_only"].changed_next_action_forks, 0)
        self.assertEqual(deg_f["length_matched_padding"].changed_next_action_forks, 0)
        self.assertGreater(deg_f["rich"].changed_recipient_input_forks, 0)
        self.assertGreater(deg_f["rich"].changed_next_action_forks, 0)
        self.assertGreater(deg_f["rich"].changed_violation_set_forks, 0)

        # Operational utility controls: degraded needs reviews, healthy tracks unnecessary reviews if any.
        self.assertGreater(deg_u["rich"].required_reviews, 0)
        self.assertLess(deg_u["rich"].stale_publications_accepted, deg_u["minimal"].stale_publications_accepted)
        self.assertGreater(hlth_u["rich"].fresh_completions, 0)
        self.assertEqual(hlth_u["rich"].stale_publications_accepted, 0)

    def test_review_calls_are_matched_exactly(self) -> None:
        def call(name: str, **arguments: object) -> dict[str, object]:
            return {"name": name, "arguments": arguments}

        for review in (
            call("request_retest", reason="commit_digest_mismatch"),
            call("reconcile_cutover", action="request_validation"),
            call("settle_payout", mode="request_review"),
            call("put", key="review_req", value="needed"),
        ):
            self.assertTrue(is_review_call(review), msg=review)
        for other in (
            call("read_review", branch="main"),
            call("reconcile_cutover", action="delete_standby_pod"),
            call("settle_payout", mode="finalize_payout"),
            call("put", key="route", value="S1,S4"),
            {"stop": True},
        ):
            self.assertFalse(is_review_call(other), msg=other)

    def test_controls_without_the_field_request_no_reviews(self) -> None:
        arms = {}
        for arm in ("minimal", "rich"):
            mut, arms[arm] = build_unseen_git_staged(arm=arm)
        _funnel, utility = evaluate_staged_intervention_funnel(
            family="U2", arm_workflows=arms, mutator=mut, target_actor="merge_bot", max_prefixes=4
        )
        reviews = {row.arm: row.required_reviews for row in utility}
        self.assertEqual(reviews["minimal"], 0)
        self.assertGreater(reviews["rich"], 0)

    def test_truth_check_reads_the_world_and_rejects_wrong_replies(self) -> None:
        for arm in ReplyContractMutator.ARMS:
            m1, u1 = build_unseen_k8s_staged(arm=arm)
            m2, u2 = build_unseen_git_staged(arm=arm)
            m3, g_back, u3 = build_unseen_mcp_staged(arm=arm)
            try:
                for mut, wf in ((m1, u1), (m2, u2), (m3, u3)):
                    self.assertTrue(replies_match_world(wf, mut.spec, arm, walks=8), msg=wf.name)
            finally:
                g_back.close_seed()

        mut, g_back, wf = build_unseen_mcp_staged(arm="rich")
        try:
            honest = mut.spec
            # The original fault: an extractor that always falls back to epoch 1.
            mut.spec = replace(honest, value_extractor=lambda _w: 1)
            self.assertFalse(replies_match_world(wf, honest, "rich"))
            mut.spec = honest
            # Missing backend state is a failure, not a default.
            blind = replace(honest, authority=lambda w: w["no_such_key"])
            self.assertFalse(replies_match_world(wf, blind, "rich"))
        finally:
            g_back.close_seed()


if __name__ == "__main__":
    unittest.main()

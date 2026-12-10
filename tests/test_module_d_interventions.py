"""Module D tests: RFC-6901 ReplyContractMutator, structural diff, D_prose & single-policy reuse."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from checkpoint_replay.snapshot import canonical_request_bytes
from dpor_explorer.heldout_runner import evaluate_single_policy_staged_reuse_patterns
from workflow_specs.intervention import (
    FieldMutationSpec,
    ReplyContractMutator,
    canonicalize_tool_call,
    verify_structural_equivalence,
)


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
        self.assertEqual(set(patterns), {"fallback_bypass", "shifted_witness", "repair_control"})

        # 1. fallback_bypass: |B0|=0, |B1|=1
        self.assertEqual((patterns["fallback_bypass"]["b0_count"], patterns["fallback_bypass"]["b1_count"]), (0, 1))
        self.assertEqual(patterns["fallback_bypass"]["b1_minus_b0"], 1)
        self.assertEqual(patterns["fallback_bypass"]["fresh_new_missed"], 0)

        # 2. shifted_witness: |B0|=1, |B1|=1, |B1 - B0|=1 (different bug witness detail!)
        self.assertEqual((patterns["shifted_witness"]["b0_count"], patterns["shifted_witness"]["b1_count"]), (1, 1))
        self.assertEqual(patterns["shifted_witness"]["b1_minus_b0"], 1)
        self.assertEqual(patterns["shifted_witness"]["fresh_new_missed"], 0)

        # 3. repair_control: |B0|=1, |B1|=0
        self.assertEqual((patterns["repair_control"]["b0_count"], patterns["repair_control"]["b1_count"]), (1, 0))
        self.assertEqual(patterns["repair_control"]["fresh_new_missed"], 0)


if __name__ == "__main__":
    unittest.main()

"""Regression for a guard enabled by one actor and disabled by a third step."""
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from dpor_explorer import certification
from dpor_explorer.explorer import ExplorerMode, explore_workflow
from dpor_explorer.models import EventFootprint
from exhaustive_ref.engine import ViolationSignature


class IndirectDisable:
    name = "indirect_disable"
    fully_instrumented = True
    max_depth = 3

    def initial_state(self):
        return frozenset()

    def enabled_actions(self, done):
        choices = []
        if "block" not in done:
            choices.append(("A", "block"))
        if "enable" not in done:
            choices.append(("B", "enable"))
        if "enable" in done and not done.intersection({"block", "bug"}):
            choices.append(("B", "bug"))
        return choices

    def step_with_footprint(self, done, actor, action):
        keys = frozenset({action})
        fp = EventFootprint(keys, keys, keys, keys, keys, action)
        violations = (ViolationSignature(self.name, "safe", actor, action),) if action == "bug" else ()
        return done | {action}, "ack", violations, fp

    def has_unfinished_work(self, state):
        return False


class GuardRegression(unittest.TestCase):
    def test_indirect_disable(self):
        workflow = IndirectDisable()
        ref = explore_workflow(workflow, ExplorerMode.EXHAUSTIVE)
        self.assertEqual((ref.schedules_explored, len(ref.signatures)), (3, 1))
        for mode in (
            ExplorerMode.PERSISTENT_DPOR,
            ExplorerMode.SOURCE_DPOR,
            ExplorerMode.COARSE_RW_DPOR,
            ExplorerMode.FIELD_RW_DPOR,
            ExplorerMode.ODPOR_OBSERVERS,
            ExplorerMode.ALBERT_ODPOR_CS_OB,
            ExplorerMode.CERTIFIED_OBSERVER_DPOR,
        ):
            with self.subTest(mode=mode):
                self.assertEqual(explore_workflow(workflow, mode).signatures, ref.signatures)
        domain = certification.ReachableSwapDomain(workflow, workflow.max_depth)
        self.assertFalse(certification.certify_swap(domain, ("A", "block"), ("B", "enable")).certified)

    def test_opaque_sibling_does_not_poison_other_pairs(self):
        class ThreeWriters(IndirectDisable):
            def enabled_actions(self, done):
                return [(a, a) for a in "abc" if a not in done]

            def step_with_footprint(self, done, actor, action):
                nxt, reply, violations, fp = super().step_with_footprint(done, actor, action)
                return nxt, reply, violations, replace(fp, instrumented=actor != "c")

        wf = ThreeWriters()
        result = explore_workflow(wf, ExplorerMode.CERTIFIED_OBSERVER_DPOR)
        self.assertEqual(result.certified_pair_count, 1)
        self.assertLess(result.schedules_explored, 6)
        cut = explore_workflow(wf, ExplorerMode.CERTIFIED_OBSERVER_DPOR, depth_limit=2)
        ref = explore_workflow(wf, ExplorerMode.EXHAUSTIVE, depth_limit=2)
        self.assertEqual(cut.signatures, ref.signatures)
        self.assertEqual(cut.schedules_explored, 5)
        self.assertGreater(cut.swap_probes, 0)

    def test_second_recipient_exposes_order(self):
        class Broadcast(IndirectDisable):
            def enabled_actions(self, done):
                return [(a, a) for a in "ab" if a not in done]

            def step_with_footprint(self, done, actor, action):
                nxt, reply, failures, fp = super().step_with_footprint(done, actor, action)
                return nxt, reply, failures, replace(fp, deliveries=((actor, reply), ("viewer", action)))

        wf = Broadcast()
        domain = certification.LocalSwapDomain(wf, wf.initial_state(), 2)
        self.assertEqual(certification.certify_swap(domain, ("a", "a"), ("b", "b")).counterexample.reason,
                         "recipient_observation_mismatch")
        for mode in (ExplorerMode.CERTIFIED_OBSERVER_DPOR, ExplorerMode.FIELD_RW_DPOR):
            self.assertEqual(explore_workflow(wf, mode).schedules_explored, 2)

    def test_third_actor_can_observe_short_lived_conjunctive_guard(self):
        class SeparateObserver(IndirectDisable):
            def enabled_actions(self, done):
                return [("C" if action == "bug" else actor, action)
                        for actor, action in super().enabled_actions(done)]

        for bound in (2, 3):
            wf = SeparateObserver()
            ref = explore_workflow(wf, ExplorerMode.EXHAUSTIVE, depth_limit=bound)
            for mode in (ExplorerMode.COARSE_RW_DPOR, ExplorerMode.FIELD_RW_DPOR, ExplorerMode.CERTIFIED_OBSERVER_DPOR):
                for cache in (False, True):
                    actual = explore_workflow(wf, mode, depth_limit=bound, cache_local_probes=cache)
                    self.assertEqual(actual.signatures, ref.signatures)
                    self.assertIn(("enable", "bug"), actual.witnesses.values())

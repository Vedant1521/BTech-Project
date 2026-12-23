"""Iteration 2: the published RECONTEST algorithm, checked on hand-made traces and on the reuse pairs."""
from __future__ import annotations

import sys
import unittest
from itertools import permutations
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from dpor_explorer.explorer import ExplorerMode, explore_workflow
from dpor_explorer.heldout_runner import evaluate_single_policy_staged_reuse_patterns
from exhaustive_ref.engine import ViolationSignature
from exhaustive_ref.stateful import search_states
from real_systems.staged import ActorConfig, SQLiteStore, StagedWorkflow
from workflow_specs.recontest import (
    Access,
    Trace,
    by_priority,
    candidates,
    impact_set,
    record_trace,
    run_recontest,
    steer,
)
from workflow_specs.unseen import build_unseen_sqlite_escrow_staged

# Vaziri, Tip and Dolby (POPL 2006): the 11 access patterns RECONTEST searches for.
# "u" is the unit under test and "v" the other unit. Digits name locations.
PUBLISHED = (
    "uR1 vW1 uW1", "uR1 vW1 uR1", "uW1 vR1 uW1", "uW1 vW1 uR1", "uW1 vW1 uW1",
    "uW1 vW1 vW2 uW2", "uW1 vW2 vW1 uW2",
    "uW1 vR1 vR2 uW2", "uW1 vR2 vR1 uW2",
    "uR1 vW1 vW2 uR2", "uR1 vW2 vW1 uR2",
)
HARMLESS = ("uR1 vR1 uR1", "uR1 vR1 uW1", "uW1 vR1 uR1", "uR1 vW2 uR1", "uW1 vW2 uW1", "uR1 vR1 vR2 uW2")


def trace(text: str, context: tuple[object, ...] = ()) -> Trace:
    accesses = tuple(
        Access(i, (word[0], f"EffectCommit/{i}.0"), (word[0], "tool", word[2], word[1]), context)
        for i, word in enumerate(text.split())
    )
    return Trace(tuple(a.choice for a in accesses), accesses, frozenset())


def serial(text: str) -> str:
    """The same accesses with unit v running after unit u, as a harmless observed run."""
    words = text.split()
    return " ".join([w for w in words if w[0] == "u"] + [w for w in words if w[0] == "v"])


def edited_get(statement: tuple[str, str, str, str]) -> bool:
    return statement[1] == "get"


class RecontestTests(unittest.TestCase):
    def test_impact_set_keeps_new_accesses_and_changed_contexts_only(self) -> None:
        old = trace("uR1 vW1", ("lock_a",))
        self.assertEqual(impact_set(old, old, lambda s: False), frozenset())
        added = trace("uR1 vW1 uW2", ("lock_a",))
        self.assertEqual({a.statement[2] for a in impact_set(old, added, lambda s: False)}, {"2"})
        unlocked = trace("uR1 vW1", ())
        self.assertEqual(len(impact_set(old, unlocked, lambda s: False)), 2)
        self.assertEqual({a.actor for a in impact_set(old, old, lambda s: s[0] == "v")}, {"v"})

    def test_finds_every_published_pattern_from_a_serial_run(self) -> None:
        for text in PUBLISHED:
            observed = trace(serial(text))
            found = candidates(observed, frozenset(observed.accesses))
            wanted = [f"{a.actor}{a.statement[3]}{a.location}" for a in trace(text).accesses]
            orders = [[observed_word(observed, c) for c in steer(observed, f)] for f in found]
            self.assertIn(wanted, orders, msg=text)
        for text in HARMLESS:
            observed = trace(serial(text))
            self.assertEqual(candidates(observed, frozenset(observed.accesses)), [], msg=text)

    def test_ignores_patterns_without_an_impacted_access(self) -> None:
        observed = trace("uR1 uW1 vW1")
        self.assertEqual(candidates(observed, frozenset()), [])
        self.assertTrue(candidates(observed, frozenset(observed.accesses[2:])))

    def test_published_algorithm_misses_order_bugs_and_the_extension_does_not(self) -> None:
        pairs = []
        evaluate_single_policy_staged_reuse_patterns(lambda old, new, **_k: pairs.append((old, new)) or {})
        by_name = {new.name: (old, new) for old, new in pairs}
        cases = [
            by_name["reuse:fallback_bypass:v1"],
            by_name["reuse:shifted_witness:v1"],
            tuple(build_unseen_sqlite_escrow_staged(rich_epoch=r) for r in (False, True)),
        ]
        for old, new in cases:
            truth = search_states(new).signatures
            missed = {False: 0, True: 0}
            for order in permutations(sorted(new.configs)):
                for extended in missed:
                    result = run_recontest(old, new, lambda: by_priority(order), edited_get, order_pairs=extended)
                    self.assertLessEqual(result.signatures, truth)
                    missed[extended] += result.signatures != truth
            self.assertEqual(missed, {False: 3, True: 0}, msg=new.name)

    def test_one_round_misses_a_bug_that_needs_two_reversals(self) -> None:
        """The second read exists only after the first reversal, so the observed run cannot suggest it."""

        def writer(key: str):
            return lambda r: [] if r["turn"] else [{"name": "put", "arguments": {"key": key, "value": "done"}}]

        def reader(request):
            answers = [m["result"] for m in request["messages"]]
            if any(a != {"seen": False} for a in answers):
                return []
            step = len(answers)
            if step < 2:
                return [{"name": "get", "arguments": {"key": ("first", "second")[step]}}]
            return [{"name": "put", "arguments": {"key": "published", "value": "early"}}] if step == 2 else []

        class Store(SQLiteStore):
            def __init__(self, tells_reader: bool) -> None:
                super().__init__(include_scan_delete=False)
                self.tells_reader, self.revision = tells_reader, f"two-step/{int(tells_reader)}"

            def commit(self, world, name, args):
                world, value, access = super().commit(world, name, args)
                return world, ({"seen": value is not None} if self.tells_reader and name == "get" else value), access

        def monitor(_world, actor, call, _result):
            early = call["name"] == "put" and call["arguments"]["key"] == "published"
            return (ViolationSignature("two_step", "no_early_publish", actor, "early"),) if early else ()

        config = ActorConfig(system="s", provider="local", model="scripted", policy_version="1")
        old, new = (
            StagedWorkflow(
                name=f"synthetic:two_step:v{int(tells)}", configs=dict.fromkeys(("a", "b", "r"), config),
                policies={"a": writer("first"), "b": writer("second"), "r": reader}, backend=Store(tells),
                initial_world={}, monitor=monitor, monitor_version="two_step/v1", max_depth=24,
            )
            for tells in (False, True)
        )
        truth = search_states(new).signatures
        self.assertEqual((len(search_states(old).signatures), len(truth)), (0, 1))
        self.assertEqual(explore_workflow(new, ExplorerMode.FIELD_RW_DPOR, auto_certify=False).signatures, truth)
        late = run_recontest(old, new, lambda: by_priority("abr"), edited_get, order_pairs=True)
        self.assertGreater(late.feasible, 0)
        self.assertEqual(late.signatures, frozenset())
        early = run_recontest(old, new, lambda: by_priority("rab"), edited_get, order_pairs=True)
        self.assertEqual(early.signatures, truth)

    def test_runs_are_repeatable_and_respect_each_agents_order(self) -> None:
        old, new = (build_unseen_sqlite_escrow_staged(rich_epoch=r) for r in (False, True))
        observed = record_trace(new, by_priority(sorted(new.configs)))
        self.assertEqual(observed, record_trace(new, by_priority(sorted(new.configs)), observed.choices))
        for candidate in candidates(observed, frozenset(observed.accesses), order_pairs=True):
            plan = steer(observed, candidate)
            for actor in new.configs:
                self.assertEqual([c for c in plan if c[0] == actor], [c for c in observed.choices if c[0] == actor])
            for first, second in candidate.before:
                self.assertLess(plan.index(observed.choices[first]), plan.index(observed.choices[second]))


def observed_word(observed: Trace, choice: tuple[str, str]) -> str:
    access = next(a for a in observed.accesses if a.choice == choice)
    return f"{access.actor}{access.statement[3]}{access.location}"


if __name__ == "__main__":
    unittest.main()

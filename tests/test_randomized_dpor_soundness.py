"""Randomized property-based soundness tests for DPOR, inference, and certification.

Replaces circular hypothesis tests with independent verification across randomly
generated concurrent multi-agent workflows containing shared registers, boolean
gates (delayed enabling), unordered sets, ordered append logs, and transient
safety monitors.
"""
from __future__ import annotations

import os
import random
import sys
import unittest
from unittest.mock import patch
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from dpor_explorer.derived import InferredFootprintWorkflow, reachable_signatures
from dpor_explorer.explorer import ExplorerMode, explore_workflow
from exhaustive_ref.engine import ViolationSignature, enumerate_workflow


@dataclass(frozen=True)
class RandomState:
    regs: tuple[int, ...]
    flags: tuple[bool, ...]
    bag: frozenset[str]
    log: tuple[str, ...]
    pc: tuple[int, ...]


@dataclass(frozen=True)
class StepOp:
    gate_flag: int | None
    read_kind: str  # "none" | "reg" | "flag" | "bag" | "log"
    read_idx: int
    write_kind: str  # "reg_set" | "reg_inc" | "flag_set" | "bag_add" | "log_append"
    write_idx: int
    write_val: Any
    bug_reg_idx: int | None
    bug_reg_val: int


class RandomMultiAgentWorkflow:
    """Finite random multi-agent workflow generated from a deterministic seed."""

    def __init__(self, seed: int) -> None:
        rng = random.Random(seed)
        self.name = f"random_wf:{seed}"
        self.num_agents = rng.choice((2, 3))
        self.steps_per_agent = [rng.choice((1, 2)) for _ in range(self.num_agents)]
        if sum(self.steps_per_agent) > 6:
            self.steps_per_agent = [1 if i > 1 else s for i, s in enumerate(self.steps_per_agent)]
        self.max_depth = sum(self.steps_per_agent) + 1
        self._init_regs = tuple(rng.randint(0, 1) for _ in range(3))
        self._init_flags = tuple(rng.choice((False, True)) for _ in range(2))

        self._ops: list[list[StepOp]] = []
        for a in range(self.num_agents):
            agent_ops: list[StepOp] = []
            for s in range(self.steps_per_agent[a]):
                gate = rng.choice((None, None, 0, 1)) if s > 0 else None
                read_kind = rng.choice(("none", "reg", "flag", "bag", "log"))
                write_kind = rng.choice(("reg_set", "reg_inc", "flag_set", "bag_add", "log_append"))
                agent_ops.append(
                    StepOp(
                        gate_flag=gate,
                        read_kind=read_kind,
                        read_idx=rng.randint(0, 2 if read_kind == "reg" else 1),
                        write_kind=write_kind,
                        write_idx=rng.randint(0, 2 if write_kind.startswith("reg") else 1),
                        write_val=rng.randint(0, 2) if write_kind.startswith("reg") else rng.choice((True, False)),
                        bug_reg_idx=rng.choice((None, 0, 1, 2)),
                        bug_reg_val=rng.randint(0, 2),
                    )
                )
            self._ops.append(agent_ops)

    def initial_state(self) -> RandomState:
        return RandomState(
            regs=self._init_regs,
            flags=self._init_flags,
            bag=frozenset(),
            log=(),
            pc=(0,) * self.num_agents,
        )

    def enabled_actions(self, state: RandomState) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        for a in range(self.num_agents):
            step_idx = state.pc[a]
            if step_idx < self.steps_per_agent[a]:
                op = self._ops[a][step_idx]
                if op.gate_flag is None or state.flags[op.gate_flag]:
                    out.append((f"agent_{a}", f"A{a}_step_{step_idx}"))
        return out

    def step(
        self, state: RandomState, actor: str, action: str
    ) -> tuple[RandomState, Any, tuple[ViolationSignature, ...]]:
        a = int(actor.split("_")[1])
        s = state.pc[a]
        op = self._ops[a][s]

        # Observation derived from `read_kind`
        if op.read_kind == "none":
            obs: Any = "ack"
        elif op.read_kind == "reg":
            obs = state.regs[op.read_idx]
        elif op.read_kind == "flag":
            obs = state.flags[op.read_idx]
        elif op.read_kind == "bag":
            obs = tuple(sorted(state.bag))
        else:
            obs = state.log

        regs = list(state.regs)
        flags = list(state.flags)
        bag = set(state.bag)
        log = state.log
        pc = list(state.pc)
        pc[a] += 1

        if op.write_kind == "reg_set":
            regs[op.write_idx] = int(op.write_val)
        elif op.write_kind == "reg_inc":
            regs[op.write_idx] = (regs[op.write_idx] + 1) % 4
        elif op.write_kind == "flag_set":
            flags[op.write_idx] = bool(op.write_val)
        elif op.write_kind == "bag_add":
            bag.add(f"T{a}_{s}")
        else:
            log = log + (f"T{a}_{s}",)

        viols: tuple[ViolationSignature, ...] = ()
        if op.bug_reg_idx is not None and state.regs[op.bug_reg_idx] == op.bug_reg_val:
            if op.read_kind == "bag" and len(state.bag) == 1:
                viols = (
                    ViolationSignature(
                        workflow=self.name,
                        invariant=f"rand_inv_{a}_{s}",
                        role=actor,
                        detail="bag_singleton_at_reg",
                    ),
                )
            elif op.read_kind == "reg" and obs != state.regs[op.bug_reg_idx]:
                viols = (
                    ViolationSignature(
                        workflow=self.name,
                        invariant=f"rand_inv_{a}_{s}",
                        role=actor,
                        detail="reg_mismatch",
                    ),
                )
            elif op.read_kind == "flag" and obs:
                viols = (
                    ViolationSignature(
                        workflow=self.name,
                        invariant=f"rand_inv_{a}_{s}",
                        role=actor,
                        detail="flag_active_at_reg",
                    ),
                )

        nxt = RandomState(
            regs=tuple(regs),
            flags=tuple(flags),
            bag=frozenset(bag),
            log=log,
            pc=tuple(pc),
        )
        return nxt, obs, viols

    def has_unfinished_work(self, state: RandomState) -> bool:
        return any(state.pc[a] < self.steps_per_agent[a] for a in range(self.num_agents))

    def summarize(self, state: RandomState) -> dict[str, Any]:
        return {"pc": state.pc, "regs": state.regs, "flags": state.flags}


class RandomizedDPORSoundnessTests(unittest.TestCase):
    def test_another_actor_can_enable_a_second_choice_for_the_same_actor(self):
        class LateChoice:
            name = "late_choice"
            max_depth = 2

            def initial_state(self):
                return frozenset()

            def enabled_actions(self, state):
                choices = []
                if "A" not in state:
                    choices.append(("A", "finish"))
                    if "B" in state:
                        choices.append(("A", "inspect"))
                if "B" not in state:
                    choices.append(("B", "publish"))
                return choices

            def step(self, state, actor, action):
                bug = ViolationSignature(self.name, "inspection", actor, "inspected")
                return state | {actor}, action, (bug,) if action == "inspect" else ()

            def has_unfinished_work(self, state):
                return len(state) < 2

        workflow = InferredFootprintWorkflow(LateChoice())
        for mode in (ExplorerMode.FIELD_RW_DPOR, ExplorerMode.SOURCE_DPOR, ExplorerMode.PERSISTENT_DPOR):
            with self.subTest(mode=mode.value):
                result = explore_workflow(workflow, mode)
                self.assertEqual(result.signatures, {ViolationSignature("late_choice", "inspection", "A", "inspected")})

    def test_independent_prefix_pruning_respects_the_depth_bound(self):
        class Independent:
            name = "independent_actions"
            max_depth = 2

            def initial_state(self):
                return frozenset()

            def enabled_actions(self, state):
                return [(actor, "run") for actor in ("A", "B") if actor not in state]

            def step(self, state, actor, action):
                bug = ViolationSignature(self.name, "observed", actor, "ran")
                return state | {actor}, actor, (bug,)

            def has_unfinished_work(self, state):
                return len(state) < 2

        workflow = InferredFootprintWorkflow(Independent())
        for depth in (1, 2):
            with self.subTest(depth=depth):
                result = explore_workflow(workflow, ExplorerMode.FIELD_RW_DPOR, depth_limit=depth)
                self.assertEqual(result.tool_calls, 2 if depth == 1 else 4)
                self.assertEqual({v.role for v in result.signatures}, {"A", "B"})
                self.assertEqual(result.schedules_explored, 2)  # Both distinct monitor orders are observable.

    def test_source_backtracks_past_guards_that_close_before_the_actor_arrives(self):
        for seed in (493, 752, 1329, 1392, 1901, 2712):
            wf = RandomMultiAgentWorkflow(seed)
            truth = enumerate_workflow(wf).signatures
            self.assertTrue(truth)
            for mode in (
                ExplorerMode.PERSISTENT_DPOR,
                ExplorerMode.SOURCE_DPOR,
                ExplorerMode.FIELD_RW_DPOR,
                ExplorerMode.ODPOR_OBSERVERS,
                ExplorerMode.ALBERT_ODPOR_CS_OB,
                ExplorerMode.CERTIFIED_OBSERVER_DPOR,
            ):
                with self.subTest(seed=seed, mode=mode):
                    result = explore_workflow(InferredFootprintWorkflow(wf), mode)
                    self.assertEqual(result.signatures, truth)

    def test_audit_rejects_erased_dependencies(self) -> None:
        class Probe:
            name = "mutation_probe"
            max_depth = 2

            def initial_state(self):
                return frozenset()

            def enabled_actions(self, state):
                return [(label, label) for label in ("A", "B") if label not in state]

            def step(self, state, actor, action):
                bug = ViolationSignature(self.name, "order", "A", "B_first")
                return state | {action}, "ack", (bug,) if action == "A" and "B" in state else ()

            def has_unfinished_work(self, state):
                return len(state) != 2

        with patch.object(InferredFootprintWorkflow, "_collect", return_value=None):
            with self.assertRaisesRegex(AssertionError, "coverage mismatch"):
                explore_workflow(InferredFootprintWorkflow(Probe()), ExplorerMode.FIELD_RW_DPOR)

    def test_inferred_dpor_and_reachable_cert_match_oracle_across_random_workflows(
        self,
    ) -> None:
        any_bugs_observed = False
        any_reduction_observed = False
        for seed in sorted(set(range(int(os.environ.get("DPOR_STRESS_SEEDS", "60")))) | {493, 752, 1329, 1392}):
            wf = RandomMultiAgentWorkflow(seed)
            exh_res = enumerate_workflow(wf)
            oracle_sigs, _nst, _nstep, _oms = reachable_signatures(wf)
            self.assertEqual(
                oracle_sigs,
                exh_res.signatures,
                msg=f"BFS oracle disagreed with exhaustive DFS on seed={seed}",
            )
            if exh_res.signatures:
                any_bugs_observed = True

            inf_wf = InferredFootprintWorkflow(wf)
            for mode in (ExplorerMode.FIELD_RW_DPOR, ExplorerMode.CERTIFIED_OBSERVER_DPOR):
                res = explore_workflow(inf_wf, mode)
                self.assertEqual(
                    res.signatures,
                    exh_res.signatures,
                    msg=f"Soundness mismatch on seed={seed} mode={mode.value}",
                )
                if res.schedules_explored < exh_res.schedule_count:
                    any_reduction_observed = True

        self.assertTrue(any_bugs_observed, "Random generator should produce reachable invariants")
        self.assertTrue(any_reduction_observed, "Random generator should exercise DPOR pruning")


if __name__ == "__main__":
    unittest.main()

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
from dpor_explorer.models import EventFootprint
from exhaustive_ref.engine import ViolationSignature, enumerate_workflow
from exhaustive_ref.stateful import search_states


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


SOUND_MODES = (
    ExplorerMode.PERSISTENT_DPOR,
    ExplorerMode.SOURCE_DPOR,
    ExplorerMode.COARSE_RW_DPOR,
    ExplorerMode.FIELD_RW_DPOR,
    ExplorerMode.ODPOR_OBSERVERS,
    ExplorerMode.ALBERT_ODPOR_CS_OB,
    ExplorerMode.CERTIFIED_OBSERVER_DPOR,
)


class RandomCallsWorkflow:
    """Random agents with hand-written footprints, so that DPOR's own race detection is what gets tested.

    `InferredFootprintWorkflow` sends every mode to a plain sleep-set search, so tests that use it say
    nothing about backtracking or wakeup trees.

    - "one": each agent has one call open and takes its steps in order.
    - "open": an agent may have several calls open, as after a reply with several tool calls. Only the
      steps within a call are ordered.
    - "declared": as "open", and the workflow promises that open calls meet only through their footprints.

    A step may read a register, write a value that depends on what its call has read, wait for a flag,
    and report a violation when a register has a given value.
    """

    def __init__(self, seed: int, kind: str) -> None:
        rng = random.Random(seed)
        self.name = f"random_calls:{kind}:{seed}"
        self.start = tuple(rng.randint(0, 1) for _ in range(3))
        self.flag = rng.choice((False, True))
        self.calls: list[tuple[str, list[dict[str, Any]]]] = []
        for agent in range(rng.choice((2, 3))):
            for _ in range(rng.choice((1, 2)) if agent else 2):  # agent 0 always has two calls open
                room = 6 - sum(len(steps) for _agent, steps in self.calls)
                steps = [
                    {
                        "gate": rng.random() < 0.15,
                        "read": rng.choice((None, 0, 1, 2)),
                        "write": rng.choice((None, 0, 1, 2, "flag")),
                        "value": rng.randint(0, 2),
                        "bad": rng.choice((None, None, (rng.randrange(3), rng.randint(0, 2)))),
                    }
                    for _ in range(min(rng.choice((1, 2)), room))
                ]
                if steps:
                    self.calls.append((f"agent_{agent}", steps))
        if kind == "one":
            merged: dict[str, list[dict[str, Any]]] = {}
            for name, steps in self.calls:
                merged.setdefault(name, []).extend(steps)
            self.calls = list(merged.items())
        self.max_depth = sum(len(steps) for _agent, steps in self.calls) + 1
        if kind == "declared":
            self.separate_calls = lambda first, second: first.split(".")[0] != second.split(".")[0]

    def initial_state(self) -> Any:
        return self.start, self.flag, ((),) * len(self.calls)

    def enabled_actions(self, state: Any) -> list[tuple[str, str]]:
        _regs, flag, seen = state
        return [
            (agent, f"call{i}.{len(seen[i])}")
            for i, (agent, steps) in enumerate(self.calls)
            if len(seen[i]) < len(steps) and (flag or not steps[len(seen[i])]["gate"])
        ]

    def step_with_footprint(self, state: Any, actor: str, action: str) -> Any:
        regs, flag, seen = state
        call, position = map(int, action.removeprefix("call").split("."))
        op = self.calls[call][1][position]
        reply = "ack" if op["read"] is None else regs[op["read"]]
        violations = ()
        if op["bad"] is not None and regs[op["bad"][0]] == op["bad"][1]:
            violations = (ViolationSignature(self.name, action, actor, f"{reply}"),)
        if op["write"] == "flag":
            after = regs, op["value"] > 0
        elif op["write"] is not None:
            carried = sum(value for value in seen[call] if value != "ack")
            after = (*regs[: op["write"]], (op["value"] + carried) % 3, *regs[op["write"] + 1 :]), flag
        else:
            after = regs, flag
        reads = frozenset() if op["read"] is None else frozenset({f"reg{op['read']}"})
        writes = frozenset() if op["write"] is None else frozenset({"flag" if op["write"] == "flag" else f"reg{op['write']}"})
        footprint = EventFootprint(
            reads, writes, reads, writes, writes, "declared", deliveries=(), complete_rw=True,
            guard_reads=frozenset({"flag"} if op["gate"] else ()),
            monitor_reads=frozenset() if op["bad"] is None else frozenset({f"reg{op['bad'][0]}"}),
        )
        return (*after, (*seen[:call], (*seen[call], reply), *seen[call + 1 :])), reply, violations, footprint

    def has_unfinished_work(self, state: Any) -> bool:
        return any(len(done) < len(steps) for done, (_agent, steps) in zip(state[2], self.calls))

    def summarize(self, state: Any) -> dict[str, Any]:
        return {"state": state}


def wrong_modes(seed: int, kind: str) -> tuple[list[str], dict[str, int]]:
    """Modes whose violations differ from the stateful reference, and the schedules that each explored.

    "cut" is "declared" with a depth limit that stops runs one to three steps early.
    """
    workflow = RandomCallsWorkflow(seed, "declared" if kind == "cut" else kind)
    if kind == "cut":
        workflow.max_depth = max(1, workflow.max_depth - 2 - seed % 3)
    truth = search_states(workflow)
    found = {mode.value: explore_workflow(workflow, mode) for mode in SOUND_MODES}
    counts = {"buggy": int(bool(truth.signatures)), "exhaustive": truth.schedules}
    counts |= {mode: result.schedules_explored for mode, result in found.items()}
    return [mode for mode, result in found.items() if result.signatures != truth.signatures], counts


# Seeds that exposed a miss on 24 December 2026, in the original explorer or in a first version of its fix.
FIXED_MISSES = {"one": (11, 490, 1994, 2560, 9791, 26008), "open": (11, 2969), "declared": (11, 762), "cut": (1952,)}


class RandomizedDPORSoundnessTests(unittest.TestCase):
    def test_every_mode_matches_the_stateful_reference_with_hand_written_footprints(self) -> None:
        schedules = {}
        for kind, known in FIXED_MISSES.items():
            total: dict[str, int] = {}
            for seed in sorted({*range(int(os.environ.get("DPOR_STRESS_SEEDS", "150"))), *known}):
                wrong, counts = wrong_modes(seed, kind)
                self.assertEqual(wrong, [], msg=(kind, seed))
                total = {label: total.get(label, 0) + count for label, count in counts.items()}
            self.assertGreater(total["buggy"], 30)
            self.assertLess(total["field_rw_dpor"], total["exhaustive"])
            schedules[kind] = total["field_rw_dpor"]
        self.assertLess(schedules["declared"], schedules["open"])  # the promise is what saves schedules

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

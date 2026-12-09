"""Exercise the contributed random generator (d74a744) against the independent DFS."""
from dataclasses import dataclass
import os
from pathlib import Path
import random
import sys
import unittest
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from dpor_explorer.explorer import explore_workflow, ExplorerMode
from dpor_explorer.models import EventFootprint
from exhaustive_ref.engine import enumerate_workflow, ViolationSignature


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


class InstrumentedRandom(RandomMultiAgentWorkflow):
    fully_instrumented = True

    def step_with_footprint(self, state, actor, action):
        nxt, reply, failures = self.step(state, actor, action)
        # Adversarially underdeclare conflicts. The semantic probe must catch them.
        keys = frozenset({actor})
        fp = EventFootprint(keys, keys, keys, keys, keys, action,
                            instrumented=(action != "A1_step_1"))
        return nxt, reply, failures, fp


class RandomizedSoundness(unittest.TestCase):
    def test_differential(self):
        seeds = set(range(int(os.getenv("DPOR_STRESS_SEEDS", "60")))) | {493, 752, 1329, 1392}
        for seed in sorted(seeds):
            workflow = InstrumentedRandom(seed)
            cut = seed % workflow.max_depth if seed % 7 == 0 else workflow.max_depth
            expected = enumerate_workflow(workflow, depth_limit=cut)
            for mode in (ExplorerMode.COARSE_RW_DPOR, ExplorerMode.FIELD_RW_DPOR, ExplorerMode.CERTIFIED_OBSERVER_DPOR):
                actual = explore_workflow(workflow, mode, depth_limit=cut)
                self.assertEqual(actual.signatures, expected.signatures, (seed, mode, cut))
                self.assertEqual({r for r,n in actual.terminal_counts.items() if n},
                                 {r for r,n in expected.terminal_counts.items() if n}, (seed, mode, cut))

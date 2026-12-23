"""What the first live K1 run says about the size of the order study.

One K1 run is one complete set of replies: every request that any order can produce has exactly
one stored reply. With the replies fixed, only the order can change the result. This script reads
such a log, makes no model call, and reports for every pair of agents and for all three together.
Without --k1 it uses the scripted agents, which follow the benchmarks' reference answers.

- how many requests the agents make alone, and how many more appear when they overlap
- how often a run ends in a state that no one-after-another order gives

One set of replies says nothing about the model's own randomness. The tasks were picked to
overlap. So these numbers size the study and are not results.

With --precision it simulates the study instead: how wide is the 95% interval of the order
effect for a given number of pairs and reply sets?

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/size_order_study.py [--k1 runs/k1-nemotron | --precision] --out FILE
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import statistics
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations, permutations, product
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from exhaustive_ref.stateful import DecisionCache
from live_agents.k1 import ChatModel, ReplyLog, build_live
from live_agents.upstream_texts import WorkflowText, fetch, upstream_texts
from measure_ported import shared_state
from measure_search_cost import save
from real_systems.staged import StagedWorkflow
from workflow_specs.ported import PORTS, build_ported

TIMED_RUNS = 1000
THINK_MEDIAN_S, THINK_P90_S = 2.0, 10.0  # reply times in runs/k1-nemotron and runs/k2-nemotron
TOOL_S = 0.05
SPREAD = math.log(THINK_P90_S / THINK_MEDIAN_S) / 1.2816  # 1.2816 = 90th percentile of a standard normal


class Replay:
    """One workflow with fixed replies. Remembers every step, so repeated orders cost nothing."""

    def __init__(self, workflow: StagedWorkflow, asked: dict[str, Any] | None = None) -> None:
        self.workflow, cache = workflow, DecisionCache()
        self.asked = cache.decisions if asked is None else asked  # distinct requests so far
        workflow.policies = {agent: cache.wrap(policy) for agent, policy in workflow.policies.items()}
        self.moves: dict[bytes, dict[tuple[str, str], bytes]] = {}

    def choices(self, state: bytes, agents: tuple[str, ...]) -> list[tuple[str, str]]:
        return [choice for choice in self.workflow.enabled_actions(state) if choice[0] in agents]

    def step(self, state: bytes, choice: tuple[str, str]) -> bytes:
        known = self.moves.setdefault(state, {})
        if choice not in known:
            known[choice] = self.workflow.step_with_footprint(state, *choice)[0]
        return known[choice]

    def in_turn(self, order: tuple[str, ...]) -> str:
        state = self.workflow.initial_state()
        for agent in order:
            while mine := self.choices(state, (agent,)):
                state = self.step(state, mine[0])
        return shared_state(state)

    def every_order(self, agents: tuple[str, ...]) -> tuple[set[str], int]:
        """Final states of all orders, and the number of states visited."""
        layer, seen, ends = {self.workflow.initial_state()}, 1, set()
        while layer:
            following = set()
            for state in layer:
                choices = self.choices(state, agents)
                if not choices:
                    ends.add(shared_state(state))
                following.update(self.step(state, choice) for choice in choices)
            layer, seen = following, seen + len(following)
        return ends, seen

    def timed(self, agents: tuple[str, ...], seed: int) -> str:
        """All agents start together. Each step takes a random time and the earliest one happens next."""
        rng, state, now, due = random.Random(seed), self.workflow.initial_state(), 0.0, {}
        while choices := self.choices(state, agents):
            for choice in choices:
                if choice not in due:
                    due[choice] = now + (rng.lognormvariate(math.log(THINK_MEDIAN_S), SPREAD) if choice[1] == "AgentDecide" else rng.uniform(0, 2 * TOOL_S))
            first = min(choices, key=lambda choice: due[choice])
            now = due.pop(first)
            state = self.step(state, first)
        return shared_state(state)


def measure(name: str, agents: tuple[str, ...], live: tuple[WorkflowText, Path, str, dict[str, Any]] | None) -> dict[str, Any]:
    if live:
        text, log, model, options = live
        replay = Replay(*build_live(name, text, ChatModel(ReplyLog(log), model, options)))
    else:
        replay = Replay(build_ported(name))
    for agent in agents:
        replay.in_turn((agent,))
    alone = len(replay.asked)
    turns = {replay.in_turn(order) for order in permutations(agents)}
    ends, states = replay.every_order(agents)
    runs = Counter(replay.timed(agents, seed) for seed in range(TIMED_RUNS))
    return {
        "workflow": name, "agents": agents, "requests_alone": alone, "requests_all_orders": len(replay.asked), "states": states,
        "results_in_turn": len(turns), "results_any_order": len(ends), "results_never_in_turn": len(ends - turns),
        "percent_runs_never_in_turn": round(100 * sum(n for end, n in runs.items() if end not in turns) / TIMED_RUNS, 1),
        "percent_two_runs_differ": round(100 * (1 - sum((n / TIMED_RUNS) ** 2 for n in runs.values())), 1),
    }


def groups(name: str) -> list[tuple[str, ...]]:
    everyone = tuple(PORTS[name].agents)
    return [*combinations(everyone, 2), everyone]


def order_effect(rng: random.Random, races: float, noise: float, sets: int) -> float:
    """Estimated order effect of one simulated pair, as the study would compute it.

    Either agent can get there first. In a share `races` of pairs that decides the usual result.
    With chance `noise` a reply set gives one of three odd results instead.
    """
    race, first = rng.random() < races, rng.betavariate(4, 4)
    chance = (first, 1 - first)
    results = [tuple(f"odd {rng.randrange(3)}" if rng.random() < noise else f"usual {order * race}" for order in (0, 1)) for _ in range(sets)]
    same_timing = other_timing = 0.0
    for one, two in permutations(results, 2):  # always two different reply sets
        same_timing += sum(chance[o] * (one[o] != two[o]) for o in (0, 1))
        other_timing += sum(chance[o] * chance[p] * (one[o] != two[p]) for o, p in product((0, 1), repeat=2))
    return (other_timing - same_timing) / (sets * (sets - 1))


def precision(pairs: int, sets: int, races: float, noise: float, studies: int = 150) -> dict[str, float]:
    rng = random.Random(f"{pairs}/{sets}/{races}/{noise}")
    effects = [[order_effect(rng, races, noise, sets) for _ in range(pairs)] for _ in range(studies)]
    means = [statistics.fmean(study) for study in effects]
    margins = [1.96 * statistics.stdev(study) / math.sqrt(pairs) for study in effects]
    return {
        "pairs": pairs, "reply_sets": sets, "share_of_pairs_that_race": races, "noise": noise,
        "effect_points": round(100 * statistics.fmean(means), 1), "margin_points": round(100 * statistics.fmean(margins), 1),
        "studies_that_find_it_percent": round(100 * sum(m > w for m, w in zip(means, margins)) / studies),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--k1", type=Path, help="folder of a complete K1 run; without it the scripted agents are used")
    parser.add_argument("--precision", action="store_true", help="simulate the study's precision instead")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.precision:
        with ProcessPoolExecutor(max_workers=5) as pool:
            rows = list(pool.map(precision, *zip(*product((24, 48), (5, 10, 20), (0.1, 0.5), (0.1, 0.4)))))
        finish(args.out, {"simulated": True}, rows)
        return
    live, about = dict.fromkeys(PORTS), {"agents": "scripted"}
    if args.k1:
        settings = json.loads((args.k1 / "settings.json").read_text(encoding="utf-8"))
        texts, log = upstream_texts(fetch()), args.k1 / "replies.jsonl"
        live = {name: (texts[name], log, settings["model"], settings["options"]) for name in PORTS}
        about = {"agents": settings["model"], "k1": str(args.k1), "log_sha256": hashlib.sha256(log.read_bytes()).hexdigest()}
    with ProcessPoolExecutor(max_workers=5) as pool:
        jobs = [pool.submit(measure, name, agents, live[name]) for size in (3, 2) for name in PORTS for agents in groups(name) if len(agents) == size]
        rows = sorted((job.result() for job in jobs), key=lambda row: (row["workflow"], len(row["agents"]), row["agents"]))
    finish(args.out, {**about, "timed_runs": TIMED_RUNS}, rows)


def finish(out: Path | None, about: dict[str, Any], rows: list[dict[str, Any]]) -> None:
    for row in rows:
        print(json.dumps(row))
    if out:
        save(out, Path(__file__), {**about, "rows": rows})


if __name__ == "__main__":
    main()

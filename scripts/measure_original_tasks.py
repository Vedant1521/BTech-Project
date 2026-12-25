"""For which pairs of benchmark tasks can order matter, on the benchmarks' own tools?

No model is called. The agents are scripted, in one of two ways:

- fixed: the agent makes exactly the calls of the benchmark's reference answer, whatever it reads
- looks first (WorkBench only): it asks the benchmark's own answer program once which calls are right
  at that moment, and then makes them without looking again

So this says which pairs *meet* and what overlapping *can* do. It does not say how a live agent
would react.

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/measure_original_tasks.py tau2 --out runs/original-tasks/tau2.json
    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/measure_original_tasks.py workbench --out runs/original-tasks/workbench.json
    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/measure_original_tasks.py agentdojo --out runs/original-tasks/agentdojo.json
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import re
import sys
import threading
from collections import Counter, defaultdict
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from itertools import combinations, permutations
from pathlib import Path
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from measure_search_cost import save
from workflow_specs.original_tools import ANSWER, TAU2_FILES, Call, OriginalTools, calls_left, tau2

FIXED, LOOKS_FIRST = "workbench_fixed", "workbench_looks_first"
AGENTDOJO = ("agentdojo_workspace", "agentdojo_travel", "agentdojo_banking", "agentdojo_slack")
SETTINGS = {"tau2": tuple(TAU2_FILES), "workbench": (FIXED, LOOKS_FIRST), "agentdojo": AGENTDOJO}
CONTROLS = 300  # pairs per setting that share no written record, run in every order as a check. For AgentDojo it is all of them
TIMED_RUNS = 1000
WORKERS = max(1, (os.cpu_count() or 2) - 2)
ONE_AT_A_TIME = threading.Lock()  # the benchmark keeps the tables of the current call in one place


@lru_cache(maxsize=None)
def agents_of(setting: str) -> tuple[OriginalTools, dict[str, list[Call]]]:
    """The benchmark, and what the agent of each task does."""
    if setting in TAU2_FILES:
        return tau2(setting), tau2(setting).tasks
    if setting in AGENTDOJO:
        from workflow_specs.original_agentdojo import agentdojo  # needs the `benchmarks` packages

        source = agentdojo(setting.removeprefix("agentdojo_"))
        return source, source.tasks
    from workflow_specs.original_workbench import workbench  # needs pandas

    if setting == FIXED:
        return workbench(), workbench().tasks
    return workbench(), {task: [(ANSWER, {"task": task})] for task in workbench().tasks}


@lru_cache(maxsize=20_000)
def _call(source: OriginalTools, changed: str, call: str) -> tuple[str, str, str, bool]:
    """What the tool said, the same in a form that compares between orders, the changed records, and whether it refused."""
    with ONE_AT_A_TIME:
        reply = source.call(json.loads(changed), *json.loads(call))
    return reply.text, source.told(reply), json.dumps(reply.changed, sort_keys=True), reply.refused


class Move(NamedTuple):
    after: str  # the next state
    refused: bool | str  # by the tool, or the name of the check that refused
    thinks: bool  # the agent works out this call first, rather than having it ready


class EveryOrder:
    """Two or more agents in every order. Orders that reach the same records are joined if every agent knows the same.

    Here an agent is a list of calls, and what it knows is the calls left. The first methods after
    `__init__` say so, and live agents replace them. Tools that check more replace `act`.
    """

    nothing_changed = "{}"
    every_order = True  # a class that follows only some orders says False, and then nobody has to be asked for the turns

    def __init__(self, source: OriginalTools, *agents: Any) -> None:
        self.source, self.start, self.number_of_agents = source, json.dumps([self.nothing_changed, *([0, known] for known in agents)]), len(agents)
        self.moves: dict[str, dict[int, Move]] = {}  # state -> agent that acts -> what follows
        self.replies: dict[str, set[str]] = {}  # agent, number of the call, call -> what it was told, over all orders
        self.ends: dict[str, str] = {}  # final state -> result
        self.follow()
        if self.every_order:
            self.in_turn = self.results_in_turn()

    def results_in_turn(self) -> set[str]:
        return {self.ends[self.run_in_turn(agents)] for agents in self.turns_of_agents()}

    def turns_of_agents(self) -> Iterable[tuple[int, ...]]:
        """Every way in which each agent can finish before the next one starts."""
        return permutations(range(self.number_of_agents))

    def follow(self) -> None:
        """Every order, step by step."""
        todo = [self.start]
        while todo:
            if (state := todo.pop()) not in self.moves:
                self.moves[state] = self._moves(state)
                todo += [move.after for move in self.moves[state].values()]
                if not self.moves[state]:
                    self.ends[state] = self.result(self.changed(state))

    def next_call(self, agent: int, known: Any) -> Call | None:
        return known[0] if known else None

    def after(self, agent: int, known: Any, text: str) -> Any:
        return calls_left(known, text)

    def thinks(self, agent: int, known: Any) -> bool:
        return True

    def result(self, changed: dict[str, Any]) -> str:
        return self.source.result(changed)

    def act(self, agent: int, changed: str, call: Call) -> tuple[str, str, str, bool | str]:
        return _call(self.source, changed, json.dumps(call))

    @staticmethod
    def changed(state: str) -> dict[str, Any]:
        return json.loads(json.loads(state)[0])

    def _moves(self, state: str) -> dict[int, Move]:
        changed, *agents = json.loads(state)
        moves = {}
        for agent, (made, known) in enumerate(agents):
            if call := self.next_call(agent, known):
                text, told, after, refused = self.act(agent, changed, call)
                self.replies.setdefault(json.dumps([agent, made, call]), set()).add(told)
                moved = [made + 1, self.after(agent, known, text)]
                moves[agent] = Move(json.dumps([after, *agents[:agent], moved, *agents[agent + 1 :]]), refused, self.thinks(agent, known))
        return moves

    def run_in_turn(self, agents: tuple[int, ...]) -> str:
        """Each agent finishes before the next one starts."""
        state = self.start
        for agent in agents:
            while agent in self.moves[state]:
                state = self.moves[state][agent].after
        return state

    def end(self, steps: list[tuple[str, int]]) -> str:
        """The state after the last of these steps."""
        return self.moves[steps[-1][0]][steps[-1][1]].after if steps else self.start

    def timed_steps(self, rng: random.Random) -> list[tuple[str, int]]:
        """All agents start together, and every reply takes a random time. Gives each state and the agent that acts in it."""
        from size_order_study import SPREAD, THINK_MEDIAN_S, TOOL_S

        def wait(thinks: bool) -> float:
            return (rng.lognormvariate(math.log(THINK_MEDIAN_S), SPREAD) if thinks else 0.0) + rng.uniform(0, 2 * TOOL_S)

        state, due, steps = self.start, [wait(True) for _ in range(self.number_of_agents)], []
        while moves := self.moves[state]:
            agent = min(moves, key=due.__getitem__)
            steps.append((state, agent))
            state = moves[agent].after
            upcoming = self.moves[state].get(agent)
            due[agent] += wait(upcoming is None or upcoming.thinks)
        return steps

    def timed_run(self, rng: random.Random) -> tuple[str, bool]:
        """The result of such a run and whether a tool refused."""
        moves = [self.moves[state][agent] for state, agent in self.timed_steps(rng)]
        return self.ends[moves[-1].after if moves else self.start], any(move.refused for move in moves)

    def outcome(self) -> dict[str, Any]:
        found = set(self.ends.values())
        outcome = {
            "results": len(found),
            "results_never_in_turn": len(found - self.in_turn),
            "some_reply_differs": any(len(texts) > 1 for texts in self.replies.values()),
        }
        if found - self.in_turn:
            rng = random.Random(self.start)
            odd = [complained for result, complained in (self.timed_run(rng) for _ in range(TIMED_RUNS)) if result not in self.in_turn]
            outcome["percent_of_runs_never_in_turn"] = round(100 * len(odd) / TIMED_RUNS, 1)
            outcome["percent_of_runs_never_in_turn_and_no_tool_refused"] = round(100 * odd.count(False) / TIMED_RUNS, 1)
        if hasattr(self.source, "double_bookings") and found - self.in_turn:
            meetings = {result: self.source.double_bookings(self.changed(state)) for state, result in self.ends.items()}
            outcome["double_booking"] = max(meetings.values()) > max(meetings[result] for result in self.in_turn)
        return outcome


def alone(setting: str, task: str) -> dict[str, Any]:
    source, agents = agents_of(setting)
    calls = agents[task]
    replies, changed = source.run(calls)
    refused = [name for (name, _), reply in zip(calls, replies) if reply.refused]
    return {
        "reads": frozenset().union(*(r.reads for r in replies)),
        "writes": frozenset().union(*(r.writes for r in replies)),
        "result": source.result(changed) if changed else "",
        "refused_lookups": sum(name.startswith(("get_", "find_")) for name in refused),
        "refused_changes": [name for name in refused if not name.startswith(("get_", "find_"))],
    }


def _alone(job: tuple[str, str]) -> dict[str, Any]:
    return alone(*job)


def _every_order(job: tuple[str, str, str]) -> dict[str, Any]:
    setting, a, b = job
    source, agents = agents_of(setting)
    return EveryOrder(source, agents[a], agents[b]).outcome()


def measure(setting: str, pool: ProcessPoolExecutor) -> dict[str, Any]:
    source, agents = agents_of(setting)
    names = list(agents)
    tasks = dict(zip(names, pool.map(_alone, [(setting, name) for name in names], chunksize=4)))
    left_out = {name: task["refused_changes"] for name, task in tasks.items() if task["refused_changes"]}
    kept = [name for name in names if name not in left_out]

    same_job, both_write, meeting, apart = [], 0, [], []
    for a, b in combinations(kept, 2):
        one, other = tasks[a], tasks[b]
        if one["result"] and one["result"] == other["result"]:
            same_job.append([a, b])
            continue
        both_write += bool(one["writes"] & other["writes"])
        touches = one["writes"] & (other["reads"] | other["writes"]) or other["writes"] & one["reads"]
        (meeting if touches else apart).append((setting, a, b))

    found = list(pool.map(_every_order, meeting, chunksize=max(1, len(meeting) // (40 * WORKERS))))
    controls = random.Random(20261224).sample(apart, len(apart) if setting in AGENTDOJO else min(CONTROLS, len(apart)))
    for job, outcome in zip(controls, pool.map(_every_order, controls, chunksize=8)):
        if outcome["results"] != 1 or outcome["some_reply_differs"]:
            raise SystemExit(f"Order matters for {job}, although no written record is shared: {outcome}")

    pairs = len(meeting) + len(apart)
    meet = [(a, b, f) for (_, a, b), f in zip(meeting, found) if f["some_reply_differs"] or f["results"] > 1]
    never = [(a, b, f) for a, b, f in meet if f["results_never_in_turn"]]
    counts = {
        "share_a_written_record": len(meeting),
        "both_write_one_record": both_write,
        "meet": len(meet),
        "order_changes_a_reply": sum(f["some_reply_differs"] for f in found),
        "order_changes_the_result": sum(f["results"] > 1 for f in found),
        "result_never_in_turn": len(never),
    }
    record = {
        "tasks": len(names),
        "left_out_because_the_reference_answer_is_refused_a_change": left_out,
        "tasks_with_a_refused_lookup": sum(t["refused_lookups"] > 0 for t in tasks.values()),
        "tasks_that_change_nothing": sum(not tasks[name]["writes"] for name in kept),
        "pairs_that_are_the_same_job": same_job,
        "other_pairs": pairs,
        "counts": counts,
        "percent": {name: round(100 * count / pairs, 2) for name, count in counts.items()},
        "controls_run": len(controls),
        "timed_runs_average_over_pairs_that_meet": {
            name: round(sum(f[name] for *_, f in never) / max(1, len(meet)), 1)
            for name in ("percent_of_runs_never_in_turn", "percent_of_runs_never_in_turn_and_no_tool_refused")
        },
        "pairs_that_meet": [{"tasks": [a, b], **f} for a, b, f in meet],
    }
    if setting in SETTINGS["workbench"]:
        counts["double_booking"] = sum(f["double_booking"] for *_, f in never)
        record |= by_kind(source, meet)
    return record


def by_kind(source: Any, meet: list[tuple[str, str, dict[str, Any]]]) -> dict[str, Any]:
    """WorkBench makes ten tasks from each template. So count kinds of tasks too, not only pairs."""
    groups: dict[tuple[str, ...], Counter[str]] = defaultdict(Counter)
    example: dict[tuple[str, ...], list[str]] = {}
    for a, b, f in meet:
        kinds = tuple(sorted((source.kinds[a], source.kinds[b])))
        groups[kinds].update(meet=1, never_in_turn=bool(f["results_never_in_turn"]), double_booking=f.get("double_booking", False))
        if kinds not in example or (f["results_never_in_turn"] and not groups[kinds]["never_in_turn"] - 1):
            example[kinds] = [a, b]
    order = sorted(groups, key=lambda k: (-groups[k]["never_in_turn"], -groups[k]["meet"], k))
    return {
        "kinds_of_tasks": len(set(source.kinds.values())),
        "kinds_of_pairs_that_meet": len(groups),
        "kinds_of_pairs_never_in_turn": sum(g["never_in_turn"] > 0 for g in groups.values()),
        "tasks_never_in_turn": len({task for a, b, f in meet if f["results_never_in_turn"] for task in (a, b)}),
        "by_kind": [{"kinds": kinds, "example": example[kinds], **groups[kinds]} for kinds in order],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("benchmark", choices=SETTINGS)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")
    with ProcessPoolExecutor(WORKERS) as pool:
        settings = {setting: measure(setting, pool) for setting in SETTINGS[args.benchmark]}
    if args.benchmark == "tau2":
        files: Any = TAU2_FILES
    elif args.benchmark == "agentdojo":
        from workflow_specs.original_agentdojo import AGENTDOJO_FILES as files
    else:
        from workflow_specs.original_workbench import WORKBENCH_FILES as files
    save(args.out, Path(__file__), {"benchmark_files": files, "domains": settings})
    one_line = re.compile(r'\{[^{}]*"(?:tasks|kinds)": \[[^{}]*\}')  # a pair, or a kind of pair, of which there are thousands
    args.out.write_text(one_line.sub(lambda entry: " ".join(entry[0].split()), args.out.read_text()))
    long = ("pairs_that_meet", "pairs_that_are_the_same_job", "by_kind")
    print(json.dumps({s: {k: v for k, v in found.items() if k not in long} for s, found in settings.items()}, indent=1))


if __name__ == "__main__":
    main()

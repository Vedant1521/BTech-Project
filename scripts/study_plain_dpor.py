"""Would a textbook DPOR search have missed something in the groups of recorded agents? (docs/dpor-for-tool-calls.md)

It takes the same groups as scripts/study_recorded_runs.py. In a textbook search, two calls conflict only if
they do in the order at hand. If no pair of calls ever does so in one order and not in another, then such a
search is complete by Theorem 2. Otherwise it is compared with the proved search, which keeps every conflict
that it has seen. No model is asked.

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/study_plain_dpor.py runs/recorded-runs/plain-dpor.json
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import study_recorded_runs as recorded_runs
from dpor_explorer.explorer import ExplorerMode, explore_workflow
from dpor_explorer.lasting import Step, explore_calls
from measure_original_tasks import WORKERS
from measure_search_cost import save
from order_study.databases import Database, database
from study_methods import AsWorkflow
from study_orders import State, Unaware, share_a_written_record
from study_recorded_runs import (
    AGENTDOJO, GROUP_SIZES, GROUPS, MOST_CALLS, TAU2, WORKBENCH, Alone, Counted, GroupJob, PairJob, TooLong, draw_groups, everything, nothing_happens, what_happens,
)

TEXTBOOK = {"by record": ExplorerMode.FIELD_RW_DPOR, "source sets": ExplorerMode.SOURCE_DPOR}


def order_can_matter(source: Database, one: Alone, other: Alone) -> bool:
    """The same answer as `what_happens`, but both turns come first, because they usually show it."""
    if not share_a_written_record(one.run, other.run) or nothing_happens(source, one, other):
        return False
    turns = Unaware(source, one.run, other.run, every_order=False)
    ends = [turns.run_in_turn(agents) for agents in ((0, 1), (1, 0))]
    if not all(map(turns.is_settled, ends)) or len({turns.ends[end] for end in ends}) > 1:
        return True
    return bool(what_happens(Unaware(source, one.run, other.run)))


def pairs_that_meet(job: PairJob) -> list[tuple[str, dict[tuple[int, int], dict[str, Any]]]]:
    """The pairs of runs of one model in which order can matter. That is all the draw of the groups looks at."""
    source, found = database(job.database), []
    runs = recorded_runs.RUNS
    for other in job.others:
        ids = {(one.alone, two.alone) for one in runs.of[job.database, job.task] for two in runs.of[job.database, other] if one.model == two.model}
        if together := {(a, b): {"meets": True} for a, b in ids if order_can_matter(source, runs.alone[a], runs.alone[b])}:
            found.append((other, together))
    return found


class Watching:
    """Leaves every decision of a textbook search as it is, and notes the pairs of steps that conflict in some orders only."""

    def __init__(self) -> None:
        self.seen: dict[frozenset[Step], bool] = {}
        self.depends_on_the_order = False

    def __call__(self, one: Step, other: Step, here: bool) -> bool:
        self.depends_on_the_order |= self.seen.setdefault(frozenset((one, other)), here) != here
        return here


class Searched(NamedTuple):
    agents: Unaware
    ends: set[State]
    calls: int


def search(job: GroupJob, mode: ExplorerMode, watching: Watching | None = None) -> Searched | None:
    """All ends that a search finds, and its tool calls: a textbook search if somebody is watching, and otherwise the proved one. Nothing if it needs too many."""
    runs = [recorded_runs.RUNS.alone[n].run for n in job.alone]
    agents = Unaware(database(job.database), *runs, every_order=False)

    def arrive(_state: State) -> None:
        if workflow.tool_calls > MOST_CALLS:
            raise TooLong

    workflow = AsWorkflow(agents, sum(len(run.calls) for run in runs), arrive)
    try:
        if watching:
            explore_workflow(workflow, mode, audit_coverage=False, lasting_conflicts=watching)
        else:
            explore_calls(workflow, mode)
    except TooLong:
        return None
    return Searched(agents, workflow.ends, workflow.tool_calls)


def compare(job: GroupJob, *, always: bool = False) -> dict[str, Any]:
    """What a textbook search misses in this group. `always` also compares where Theorem 2 already says: nothing."""
    row: dict[str, Any] = {"group": f"{job.database}, {len(job.tasks)} agents"}
    for name, mode in TEXTBOOK.items():
        textbook = search(job, mode, watching := Watching())
        proved = search(job, mode) if textbook and (always or watching.depends_on_the_order) else textbook
        if textbook and proved:
            agents, missed = proved.agents, proved.ends - textbook.ends
            if textbook.ends - proved.ends or missed and not watching.depends_on_the_order:
                row["fault"] = "a proof is wrong"
            odd = {end for end in proved.ends if agents.is_settled(end) and not agents.explained(agents.ends[end])}
            row[name] = {
                "a_conflict_depends_on_the_order": watching.depends_on_the_order, "misses_an_end": bool(missed), "misses_an_end_that_no_turn_explains": bool(odd & missed),
                "ends": len(proved.ends), "ends_missed": len(missed), "calls": textbook.calls, "calls_of_the_proved_search": proved.calls,
            }
    return row


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path)
    parser.add_argument("--benchmarks", nargs="+", choices=(WORKBENCH, AGENTDOJO, TAU2), default=(WORKBENCH, AGENTDOJO, TAU2))
    parser.add_argument("--groups", type=int, default=GROUPS, help="of each size, for every database")
    parser.add_argument("--workers", type=int, default=WORKERS)
    args = parser.parse_args()
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")
    started = time.time()

    def say(what: str) -> None:
        print(f"{time.time() - started:6.0f} s  {what}", flush=True)

    with ProcessPoolExecutor(args.workers) as pool:
        runs, _counts = everything(pool, args.benchmarks)
    names = list(dict.fromkeys(name for name, _task in runs.of))
    jobs = []
    for name in names:
        tasks = [task for task in database(name).says if (name, task) in runs.of]
        for n, task in enumerate(tasks):
            others = tuple(other for other in tasks[n + 1 :] if frozenset((task, other)) not in database(name).same_job)
            jobs += [PairJob(name, task, others[start : start + 100]) for start in range(0, len(others), 100)]
    with ProcessPoolExecutor(args.workers, initializer=recorded_runs.take, initargs=(runs,)) as pool:
        rows = {(job.database, job.task, other): together for job, found in zip(jobs, pool.map(pairs_that_meet, jobs, chunksize=4)) for other, together in found}
        say(f"{len(rows)} pairs of tasks in which order can matter")
        groups = [group for name in names for group in draw_groups(name, runs, Counted({}, rows), args.groups)]
        looked = list(pool.map(compare, groups, chunksize=2))
        say(f"{len(looked)} groups")
    if faults := [row for row in looked if "fault" in row]:
        raise SystemExit(f"{len(faults)} groups with a fault, such as {faults[0]}")
    found: dict[str, dict[str, Counter[str]]] = {name: defaultdict(Counter) for name in TEXTBOOK}
    for row in looked:
        for name in TEXTBOOK:
            if name in row:
                for place in (row["group"], "all"):
                    found[name][place].update({"groups": 1, **{what: int(value) for what, value in row[name].items()}})
    order = [f"{name}, {size} agents" for name in names for size in GROUP_SIZES]
    save(args.out, Path(__file__), {
        "settings": {"groups_per_size": args.groups, "most_calls": MOST_CALLS}, "groups_drawn": len(groups),
        "textbook": {name: {place: dict(sorted(found[name][place].items())) for place in (*order, "all") if place in found[name]} for name in TEXTBOOK},
    })
    say(f"written to {args.out}")


if __name__ == "__main__":
    main()

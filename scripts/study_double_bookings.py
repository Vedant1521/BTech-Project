"""Why do only some models book two meetings at one time because of the overlap? (docs/recorded-runs.md)

This looks at what the other models do in the same pairs of WorkBench tasks when the agents take turns, and at
what the calendar has shown to each agent before it books. The benchmark's search shows five meetings at most.
So on a full day it hides the meeting that another agent has just made. No model is asked.

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/study_double_bookings.py runs/recorded-runs/double-bookings.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import study_recorded_runs as recorded_runs
from measure_original_tasks import WORKERS
from measure_search_cost import save
from order_study.databases import Database, database
from study_orders import Run, Unaware
from study_recorded_runs import TWICE, WORKBENCH, everything
from workflow_specs.original_workbench import FOUND_AT_MOST

PAIRS = ROOT / "runs" / "recorded-runs" / "pairs-at-risk.json"
ONLY_OVERLAP, EVEN_IN_TURN, NEVER = "only_when_they_overlap", "even_in_turn", "never"
SAW_ALL, CUT_OFF, NO_LOOK = "all meetings at that time", "a list that is cut off", "nothing"


class Pair(NamedTuple):
    tasks: tuple[str, str]
    at_risk: tuple[str, ...]  # models


def books_twice(source: Database, one: Run, other: Run, usual: int) -> str:
    """When do these two agents book two meetings at one time, as long as nobody hears anything new?"""
    alone = Unaware(source, one, other)
    clash = {state: source.tools.double_bookings(alone.changed(state)) > usual for state in alone.settled}  # type: ignore[attr-defined]
    turns = [state for agents in ((0, 1), (1, 0)) if (state := alone.run_in_turn(agents)) in clash]
    return EVEN_IN_TURN if any(clash[state] for state in turns) else ONLY_OVERLAP if any(clash.values()) else NEVER


def saw(run: Run) -> str:
    """What the calendar has shown to this agent, before its first booking, about the time that it books."""
    booked = next(n for n, (name, inputs) in enumerate(run.calls) if name == "calendar_create_event" and inputs.get("event_start"))
    start = run.calls[booked][1]["event_start"]
    lengths = [
        len(json.loads(text)) for (name, inputs), text in zip(run.calls[:booked], run.texts)
        if name == "calendar_search_events" and not inputs.get("query") and (inputs.get("time_min") or "") <= start <= (inputs.get("time_max") or "9")
    ]
    return NO_LOOK if not lengths else SAW_ALL if min(lengths) < FOUND_AT_MOST else CUT_OFF


def by_model(pair: Pair) -> dict[str, tuple[str, list[str]]]:
    """For every model that did both tasks right alone: when it books twice, and what its two agents have seen."""
    source, runs = database("workbench"), recorded_runs.RUNS
    assert source.answers_in_turn
    usual = max(source.tools.double_bookings(changed) for changed in source.answers_in_turn(*pair.tasks))  # type: ignore[attr-defined]
    one, other = ({member.model: runs.alone[member.alone].run for member in runs.of["workbench", task] if member.right} for task in pair.tasks)
    found = {model: (books_twice(source, one[model], other[model], usual), sorted((saw(one[model]), saw(other[model])))) for model in sorted(one.keys() & other.keys())}
    if wrong := {model for model in pair.at_risk if found[model][0] != ONLY_OVERLAP}:
        raise SystemExit(f"{pair.tasks}: {sorted(wrong)} should be at risk")
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")
    rows = [row for row in json.loads(PAIRS.read_text(encoding="utf-8")) if TWICE in row.get("what_is_wrong", ())]
    pairs = [Pair(tuple(row["tasks"]), tuple(row["chance"])) for row in rows]
    with ProcessPoolExecutor(WORKERS) as pool:
        runs, _counts = everything(pool, [WORKBENCH])
    with ProcessPoolExecutor(WORKERS, initializer=recorded_runs.take, initargs=(runs,)) as pool:
        looked = list(pool.map(by_model, pairs))
    models: dict[str, Counter[str]] = defaultdict(Counter)
    shown: dict[str, Counter[str]] = defaultdict(Counter)
    for found in looked:
        for model, (when, agents) in found.items():
            models[model][when] += 1
            shown[when][" and ".join(agents)] += 1
    save(args.out, Path(__file__), {
        "pairs_of_tasks": len(pairs), "all_models": dict(sum(models.values(), Counter())), "by_model": {model: dict(count) for model, count in sorted(models.items())},
        "what_the_calendar_showed_to_the_two_agents": {when: dict(sorted(count.items())) for when, count in sorted(shown.items())},
    })


if __name__ == "__main__":
    main()

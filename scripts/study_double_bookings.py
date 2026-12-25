"""Who can be hurt by overlap: agents that look at the calendar before they book? (docs/recorded-runs.md)

In many pairs of WorkBench tasks, the overlap error is a second meeting at the same time, but only with some
models. This looks at what the other models do in the same pairs when the agents take turns. An agent that
never looks books the taken time even then. No model is asked.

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

PAIRS = ROOT / "runs" / "recorded-runs" / "pairs-at-risk.json"
ONLY_OVERLAP, EVEN_IN_TURN, NEVER = "only_when_they_overlap", "even_in_turn", "never"


class Pair(NamedTuple):
    tasks: tuple[str, str]
    at_risk: tuple[str, ...]  # models


def books_twice(source: Database, one: Run, other: Run, usual: int) -> str:
    """When do these two agents book two meetings at one time, as long as nobody hears anything new?"""
    alone = Unaware(source, one, other)
    clash = {state: source.tools.double_bookings(alone.changed(state)) > usual for state in alone.settled}  # type: ignore[attr-defined]
    turns = [state for agents in ((0, 1), (1, 0)) if (state := alone.run_in_turn(agents)) in clash]
    return EVEN_IN_TURN if any(clash[state] for state in turns) else ONLY_OVERLAP if any(clash.values()) else NEVER


def by_model(pair: Pair) -> dict[str, str]:
    """For every model that did both tasks right alone."""
    source, runs = database("workbench"), recorded_runs.RUNS
    assert source.answers_in_turn
    usual = max(source.tools.double_bookings(changed) for changed in source.answers_in_turn(*pair.tasks))  # type: ignore[attr-defined]
    one, other = ({member.model: runs.alone[member.alone].run for member in runs.of["workbench", task] if member.right} for task in pair.tasks)
    found = {model: books_twice(source, one[model], other[model], usual) for model in sorted(one.keys() & other.keys())}
    if wrong := {model for model in pair.at_risk if found[model] != ONLY_OVERLAP}:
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
    for found in looked:
        for model, when in found.items():
            models[model][when] += 1
    save(args.out, Path(__file__), {
        "pairs_of_tasks": len(pairs), "all_models": dict(sum(models.values(), Counter())), "by_model": {model: dict(count) for model, count in sorted(models.items())},
    })


if __name__ == "__main__":
    main()

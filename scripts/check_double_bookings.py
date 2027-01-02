"""Does a double booking break what a task asks for? (rule 16 in docs/order-study-rules-draft.md)

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/check_double_bookings.py        1 minute

WorkBench has one calendar, the user's own, and no rooms. So "double booking" means: the user has two meetings at one
time. Some tasks ask for a free time ("at the earliest time I'm free", "at the first time I can do"), others name the time. This counts, without any
model, what the benchmark's own answers do, and which tasks met in the double bookings of the recorded runs.
"""
from __future__ import annotations

import json
import random
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import cache
from itertools import combinations
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from measure_search_cost import save
from order_study.databases import database
from study_after_news import OTHER, asks_for
from study_recorded_runs import TWICE

PAIRS, OUT = ROOT / "runs/recorded-runs/pairs-at-risk.json", ROOT / "runs/recorded-runs/double-bookings-by-request.json"
SAMPLE = 1500  # pairs of tasks that both touch the calendar in this way


@cache
def kinds() -> dict[str, str]:
    source = database("workbench")
    return {task: asks_for(" ".join(source.says[task])) for task in source.tasks}


def clashes(tasks: tuple[str, ...]) -> int:
    """The most meetings at one time that the benchmark's own answers add, over both orders."""
    source = database("workbench")
    return max(map(source.tools.double_bookings, source.answers_in_turn(*tasks)))  # type: ignore[attr-defined, misc]


def by_request(rows: list[dict[str, Any]], kind: dict[str, str]) -> dict[str, int]:
    """The recorded pairs with two meetings at one time, by what their tasks ask for."""
    some = [row for row in rows if row["database"] == "workbench" and TWICE in row.get("what_is_wrong", ())]
    return dict(Counter(" / ".join(sorted(kind[task] for task in row["tasks"])) for row in some).most_common())


def main() -> None:
    source, kind = database("workbench"), kinds()
    booking = [task for task in source.tasks if kind[task] != OTHER]
    every = [pair for pair in combinations(booking, 2) if frozenset(pair) not in source.same_job]
    some = random.Random("double bookings").sample(every, SAMPLE)
    with ProcessPoolExecutor(4) as pool:
        found = list(pool.map(clashes, some, chunksize=25))
    mixed: Counter[str] = Counter()
    total: Counter[str] = Counter()
    for pair, clash in zip(some, found):
        name = " / ".join(sorted(kind[task] for task in pair))
        total[name] += 1
        mixed[name] += clash > 0
    save(OUT, Path(__file__), {
        "tasks": dict(Counter(kind.values())), "pairs_of_the_recorded_runs_with_two_meetings_at_one_time": by_request(json.loads(PAIRS.read_text()), kind),
        "the_benchmark_itself": {name: {"pairs": total[name], "with_two_meetings_at_one_time_in_some_turn": mixed[name]} for name in sorted(total)},
        "pairs_drawn": len(some), "of": len(every),
    })
    print(OUT.read_text())


if __name__ == "__main__":
    main()

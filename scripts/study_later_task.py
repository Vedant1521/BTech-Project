"""How often does the later of two tasks hear something new? (docs/related-work.md)

TMerge (arXiv 2612.14219, section 2.3) carries out the changes of one task and then repeats the calls of a
later one. It says that some request to the model changes in 62% of its WorkBench runs, from ten random
groups of tasks of the same application. This works out the same for every ordered pair of such tasks, from
the recorded runs of the same model. No model is asked.

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/study_later_task.py runs/recorded-runs/later-task.json
"""
from __future__ import annotations

import argparse
import os
import sys
from collections import Counter
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from measure_original_tasks import WORKERS
from measure_search_cost import save
from order_study.databases import Database, database
from study_orders import Run, Unaware, share_a_written_record
from study_recorded_runs import WORKBENCH, read_model

MODEL = "gpt-5.4"  # TMerge's main model
RUNS: dict[str, Run] = {}  # by task, in a worker process


def says_something_else(source: Database, first: Run, later: Run) -> bool:
    """After the first task is done, does any reply to the later agent differ from its run alone, even by one letter?"""
    changed = first.changed
    for call, text in zip(later.calls, later.texts, strict=True):
        reply = source.tools.call(changed, *call)
        if reply.text != text:
            return True
        changed = reply.changed
    return False


def both_turns(source: Database, one: Run, other: Run) -> Counter[str]:
    """Counts over the two ways to take turns."""
    found = Counter(ordered_pairs=2)
    if share_a_written_record(one, other):
        turns = Unaware(source, one, other, every_order=False)
        found["another_letter"] = says_something_else(source, one, other) + says_something_else(source, other, one)
        found["news"] = sum(not turns.is_settled(turns.run_in_turn(agents)) for agents in ((0, 1), (1, 0)))
    return found


def read(model: str) -> dict[str, Run]:
    _fates, kept = read_model((WORKBENCH, model))
    return {task: alone.run for (_name, task, _trial), alone in kept.items()}


def take(model: str) -> None:
    RUNS.update(read(model))


def with_all_later_ones(job: tuple[str, tuple[str, ...]]) -> Counter[str]:
    task, others = job
    return sum((both_turns(database("workbench"), RUNS[task], RUNS[other]) for other in others), Counter())


def jobs_by_application(tasks: Iterable[str]) -> dict[str, list[tuple[str, tuple[str, ...]]]]:
    """Every pair of tasks from the same application once."""
    by_application: dict[str, list[str]] = {}
    for task in tasks:
        by_application.setdefault(task.rpartition("-")[0], []).append(task)
    return {name: [(task, tuple(some[n + 1 :])) for n, task in enumerate(some)] for name, some in by_application.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path)
    parser.add_argument("--model", default=MODEL)
    args = parser.parse_args()
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")
    usable = read(args.model)
    found = {}
    with ProcessPoolExecutor(WORKERS, initializer=take, initargs=(args.model,)) as pool:
        for name, jobs in jobs_by_application(task for task in database("workbench").says if task in usable).items():
            found[name] = sum(pool.map(with_all_later_ones, jobs), Counter())
    found["all"] = sum(found.values(), Counter())
    shares = {name: {**count, **{f"share_with_{what}": count[what] / count["ordered_pairs"] for what in ("another_letter", "news")}} for name, count in found.items()}
    save(args.out, Path(__file__), {"model": args.model, "usable_runs": len(usable), "by_application": shares})


if __name__ == "__main__":
    main()

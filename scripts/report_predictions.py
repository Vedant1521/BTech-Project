"""How much of what two live agents did together could the runs alone foretell? (docs/order-study-program.md)

Runs the program of the order study on the stored replies of the live pilot. No model is called. The runs
themselves are explained in docs/live-pilot-protocol.md. This look at them was planned after they were seen.

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/report_predictions.py runs/live-pilot/inkling
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from statistics import fmean
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from measure_original_tasks import WORKERS
from measure_search_cost import save
from order_study.databases import Database, database
from run_live_pilot import BOOK_ALL_SHOWN, Stored
from run_order_study import testing_methods
from study_pairs import PairJob, measure_pair

SETS, TIMED_RUNS = (0, 1, 2), 1000
KEEP = (
    "never_in_turn", "unusual", "excess_error", "without_news", "without_news_and_as_foretold", "foretold_unusual", "unusual_and_foretold",
    "never_in_turn_and_foretold", "explained_by_no_turn", "unusual_and_explained_by_no_turn", "searches", "methods",
)


@lru_cache(maxsize=None)
def pilots_tasks(name: str) -> Database:
    """The pilot also had the tasks that ask for the same thing as another one. The order study leaves those out."""
    source = database(name)
    return replace(source, says={task: (text,) for task, text in source.tools.texts.items()})  # type: ignore[attr-defined]


def one_pair(job: tuple[Path, str, tuple[str, str]]) -> dict[str, Any]:
    folder, group, tasks = job
    settings = json.loads((folder / "settings.json").read_text())
    stored = Stored(folder / "replies.jsonl", settings["model"], json.dumps(settings["options"]), 0)
    source = pilots_tasks("workbench_all_meetings" if group == BOOK_ALL_SHOWN else "workbench")
    found = measure_pair(PairJob(stored, source.name, tasks, SETS, 100, TIMED_RUNS, TIMED_RUNS, "pilot"), source=source)
    if "fault" in found:
        raise SystemExit(f"Our code is wrong: {found['fault']}")
    return {"group": group, "tasks": list(tasks), **({key: found[key] for key in KEEP} if "methods" in found else {"unfinished": found["unfinished"]})}


def summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def mean(value: Callable[[dict[str, Any]], float]) -> float:
        return fmean(map(value, rows))

    def share(part: str, whole: str) -> float | None:
        return mean(lambda row: row[part]) / mean(lambda row: row[whole]) if any(row[whole] for row in rows) else None

    return {
        "pairs": len(rows), "pairs_with_excess_error": sum(row["excess_error"] > 0 for row in rows),
        **{name: mean(lambda row, name=name: row[name]) for name in KEEP[:4]},  # type: ignore[misc]
        "of_the_runs_without_news_as_foretold": share("without_news_and_as_foretold", "without_news"),
        "of_the_runs_never_in_turn_foretold": share("never_in_turn_and_foretold", "never_in_turn"),
        "of_the_unusual_runs_foretold": share("unusual_and_foretold", "unusual"),
        "of_the_runs_that_no_turn_explains_unusual": share("unusual_and_explained_by_no_turn", "explained_by_no_turn"),
        "searches": {name: sum(row["searches"][name] for row in rows) for name in rows[0]["searches"]},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")
    folder = args.folder.resolve()
    pairs = [(folder, row["group"], tuple(row["tasks"])) for row in json.loads((folder / "report.json").read_text())["pairs"]]
    with ProcessPoolExecutor(WORKERS) as pool:
        rows = list(pool.map(one_pair, pairs))
    finished = [row for row in rows if "methods" in row]
    results = {
        "log_sha256": hashlib.sha256((folder / "replies.jsonl").read_bytes()).hexdigest(), "pairs": rows,
        "by_group": {group: summary([row for row in finished if row["group"] == group]) for group in dict.fromkeys(row["group"] for row in finished)},
        "requests_until_the_first_error": testing_methods([row for row in finished if row["excess_error"] > 0]),
    }
    save(folder / "predictions.json", Path(__file__), results)
    print(json.dumps({key: value for key, value in results.items() if key != "pairs"}, indent=1))


if __name__ == "__main__":
    main()

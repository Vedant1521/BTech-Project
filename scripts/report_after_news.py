"""Can live agents go on from their recorded runs? Checked on the pilots' stored replies (T10 in docs/order-theory.md, step 4.36).

The pilots stored the replies of every order. So each overlapping run can be made in two ways with the same
replies: the model answers from the start, or only from the first news on. Both must end the same. This also
shows how many requests the second way saves. No model is called.

It also counts the errors that a turn would have left, too: the later agent is told something new there, and still
the final records are the same. The runs alone cannot know that.

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/report_after_news.py runs/live-pilot/inkling
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import fmean
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from live_agents.k1 import NotRecorded
from measure_original_tasks import WORKERS
from measure_search_cost import save
from report_predictions import SETS, pilots_tasks
from run_live_pilot import BOOK_ALL_SHOWN
from study_after_news import Draw, foretell, go_on, heard, judge_of, timing_of
from study_orders import StudyOrders, run_alone, timed_steps
from study_pairs import Stored, replay

TIMINGS = 200


def one_pair(job: tuple[Path, str, tuple[str, str]]) -> list[dict[str, Any]]:
    """One row for each reply set in which both agents did their task right alone."""
    folder, group, tasks = job
    settings = json.loads((folder / "settings.json").read_text())
    model = replay(Stored(folder / "replies.jsonl", settings["model"], json.dumps(settings["options"]), 0))
    source, rows = pilots_tasks("workbench_all_meetings" if group == BOOK_ALL_SHOWN else "workbench"), []
    judge, timings = judge_of(source, tasks), [timing_of("pilot", source, tasks, number) for number in range(TIMINGS)]
    assert judge
    for reply_set in SETS:
        row: dict[str, Any] = {"group": group, "tasks": list(tasks), "set": reply_set}
        try:
            one, other = (run_alone(source, source.agent(model, task, reply_set)) for task in tasks)
            if not all(source.done(task, run.said, run.calls, run.changed) for task, run in zip(tasks, (one, other))):
                rows.append({**row, "left_out": "an agent does not do its task alone"})
                continue
            said = foretell(source, one, other, timings, lambda: judge)
            went_on = {number: go_on(source, model, Draw(source.name, tasks, (reply_set, reply_set), number), timings[number]) for number in said.news}
            orders = StudyOrders(source, tuple(source.agent(model, task, reply_set) for task in tasks), 0, every_order=False)  # type: ignore[arg-type]
            whole = []
            in_turn = [heard(source, orders, orders.steps_in_turn(first)) for first in (0, 1)]
            for timing in timings:
                steps = timed_steps(orders, timing)
                end = orders.end(steps)
                error = not judge(orders.ends[end], [], [], {}) and heard(source, orders, steps) not in in_turn
                whole.append((error, error and orders.ends[end] in {result for _one, _other, result in in_turn}, orders.replies_used(end)))
        except NotRecorded:
            rows.append({**row, "left_out": "a reply is missing"})
            continue
        if any(whole[number][0] != run["error"] for number, run in went_on.items()) or sum(error for error, _also, _requests in whole) != len(said.in_error) + sum(run["error"] for run in went_on.values()):
            raise SystemExit(f"Our code or T10 is wrong: {' and '.join(tasks)}, set {reply_set}")
        if any(whole[number][1] == run["only_by_overlap"] for number, run in went_on.items() if run["error"]):
            raise SystemExit(f"The two ways do not agree on what a turn leaves: {' and '.join(tasks)}, set {reply_set}")
        rows.append({
            **row, "runs": TIMINGS, "errors": sum(error for error, _also, _requests in whole), "errors_without_news": len(said.in_error), "runs_with_news": len(said.news),
            "errors_without_news_that_a_turn_leaves_too": sum(whole[number][1] for number in said.in_error), "errors_after_news_that_a_turn_leaves_too": sum(whole[number][1] for number in said.news),
            "errors_after_news": sum(run["error"] for run in went_on.values()), "requests_of_whole_runs": sum(requests for _error, _also, requests in whole),
            "requests_after_news": sum(run["requests"] for run in went_on.values()), "requests_for_the_turns": sum(run["requests_for_the_turns"] for run in went_on.values()),
        })
    return rows


def summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    some = [row for row in rows if "runs" in row]
    runs, news = sum(row["runs"] for row in some), sum(row["runs_with_news"] for row in some)
    kinds = ("errors_without_news", "errors_after_news")
    return {
        "errors_that_a_turn_leaves_too": {kind: f"{sum(row[f'{kind}_that_a_turn_leaves_too'] for row in some)} of {sum(row[kind] for row in some)}" for kind in kinds},
        "pairs": len({tuple(row["tasks"]) for row in some}), "reply_sets": len(some), "left_out": len(rows) - len(some),
        **{what: sum(row[what] for row in some) / runs for what in ("errors", "errors_without_news", "runs_with_news", "errors_after_news")},
        "requests_of_a_whole_run": sum(row["requests_of_whole_runs"] for row in some) / runs,
        "requests_of_a_run_that_went_on": sum(row["requests_after_news"] for row in some) / news if news else None,
        "requests_for_the_turns_of_such_a_run": sum(row["requests_for_the_turns"] for row in some) / news if news else None,
        "chance_of_an_error_after_news_by_pair": sorted(
            (fmean(row["errors_after_news"] / row["runs_with_news"] for row in some if row["tasks"] == list(tasks) and row["runs_with_news"]) for tasks in {tuple(row["tasks"]) for row in some if row["runs_with_news"]}),
            reverse=True,
        ),
    } if some else {"left_out": len(rows)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")
    folder = args.folder.resolve()
    pairs = [(folder, row["group"], tuple(row["tasks"])) for row in json.loads((folder / "report.json").read_text())["pairs"]]
    with ProcessPoolExecutor(WORKERS) as pool:
        rows = [row for some in pool.map(one_pair, pairs) for row in some]
    results = {
        "log_sha256": hashlib.sha256((folder / "replies.jsonl").read_bytes()).hexdigest(), "timings": TIMINGS, "reply_sets": rows,
        "all": summary(rows), "by_group": {group: summary([row for row in rows if row["group"] == group]) for group in dict.fromkeys(row["group"] for row in rows)},
    }
    save(folder / "after-news.json", Path(__file__), results)
    print(json.dumps({key: results[key] for key in ("all", "by_group")}, indent=1))


if __name__ == "__main__":
    main()

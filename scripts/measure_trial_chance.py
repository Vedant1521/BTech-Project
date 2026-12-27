"""Which combinations of two runs alone go wrong with the times of a real run? (live trial, step 4.39)

The forecast of a pair is the average over all these combinations. To see how much of a gap is chance, the average is not
enough: `size_forecast_again.py` needs every single one. This program needs the trial's replies, which are not in the
repository. What it writes holds numbers only.

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/measure_trial_chance.py
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache, partial
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from live_agents.k1 import ReplyLog
from measure_search_cost import save
from run_live_trial import FRESH, FRESH_SETS, SEED, SETS_ALONE, WHERE, stored_in
from study_after_news import foretell, judge_of
from study_orders import Timing
from study_pairs import alone_job, database, replay
from study_together import Recorded, RunLog, look_at, thinking_times

TRIAL = ROOT / "runs/live-trial/live"
SETS = (*range(FRESH, FRESH + FRESH_SETS), *range(SETS_ALONE))  # the fresh ones first: only these make the forecast


def combinations(tasks: tuple[str, str]) -> dict[str, Any]:
    """`wrong[a][b]` lists the numbers of the real runs with whose times the runs alone a and b end in an error without news."""
    settings = json.loads((TRIAL / "settings.json").read_text(encoding="utf-8"))
    stored, source = stored_in(TRIAL, settings, ReplyLog(TRIAL / "replies.jsonl")), database(WHERE)
    done = RunLog(TRIAL / "together.jsonl").done
    runs = [run for name, run in done.items() if name.startswith(f"{WHERE}/{'/'.join(tasks)}/")]
    model, judge = replay(stored), lru_cache(partial(judge_of, source, tasks))
    others = thinking_times([run["acts"] for run in runs])
    timings: list[Timing] = [Recorded([(a, m, t) for a, m, t in run["acts"]], others, f"{SEED}/{run['run']}") for run in runs]
    alone = [[alone_job((stored, WHERE, task, reply_set)) for reply_set in SETS] for task in tasks]
    wrong = []
    for one in alone[0]:
        row: list[str] = []
        for other in alone[1]:
            assert one and other
            right = all(source.done(task, run.said, run.calls, run.changed) for task, run in zip(tasks, (one, other)))
            row.append(" ".join(map(str, foretell(source, one, other, timings, judge).in_error)) if right else "")
        wrong.append(row)
    seen = [look_at(source, model, tasks, run, judge())["error"] for run in runs]
    return {"tasks": list(tasks), "runs": len(runs), "went_wrong": [number for number, error in enumerate(seen) if error], "wrong": wrong}


def main() -> None:
    report = json.loads((TRIAL / "report.json").read_text(encoding="utf-8"))
    with ProcessPoolExecutor(5) as pool:
        pairs = list(pool.map(combinations, [tuple(pair["tasks"]) for pair in report["pairs"]]))
    save(TRIAL / "combinations.json", Path(__file__), {"fresh_sets": FRESH_SETS, "first_sets": SETS_ALONE, "pairs": pairs})


if __name__ == "__main__":
    main()

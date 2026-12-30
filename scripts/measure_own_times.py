"""Which combinations of two runs alone go wrong if each run keeps its own reply times? (live trial, step 4.39)

`measure_trial_chance.py` answers this with the times of the real runs, as the trial's rules said. Since 29 December the
study's forecast takes what an agent did alone together with how long it took there (rule 5 of
docs/order-study-rules-draft.md). `size_forecast_own_times.py` needs every single combination. This program needs the
trial's replies, which are not in the repository. What it writes holds numbers only.

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/measure_own_times.py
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
from measure_trial_chance import SETS, TRIAL
from run_live_trial import FRESH_SETS, SEED, SETS_ALONE, WHERE, stored_in
from study_after_news import foretell, judge_of, timing_of
from study_pairs import alone_job, database

OUT = TRIAL / "own-times.json"


def combinations(tasks: tuple[str, str]) -> dict[str, Any]:
    """`wrong[a]` has a 1 for each run alone b of the other agent with which the run alone a ends in an error without news.

    `right_alone` has a 1 for each run alone in which the agent did its task. The fresh runs come first in both.
    """
    settings = json.loads((TRIAL / "settings.json").read_text(encoding="utf-8"))
    stored, source = stored_in(TRIAL, settings, ReplyLog(TRIAL / "replies.jsonl")), database(WHERE)
    judge, own = lru_cache(partial(judge_of, source, tasks)), timing_of(SEED, source, tasks, None)
    alone = [[alone_job((stored, WHERE, task, reply_set)) for reply_set in SETS] for task in tasks]
    done = [[bool(run and run.waits and source.done(task, run.said, run.calls, run.changed)) for run in some] for task, some in zip(tasks, alone)]
    wrong = [
        "".join(str(int(a_done and b_done and bool(foretell(source, a, b, [own], judge).in_error))) for b, b_done in zip(alone[1], done[1]))
        for a, a_done in zip(alone[0], done[0])
    ]
    return {"tasks": list(tasks), "right_alone": ["".join(str(int(right)) for right in some) for some in done], "wrong": wrong}


def main() -> None:
    report = json.loads((TRIAL / "report.json").read_text(encoding="utf-8"))
    with ProcessPoolExecutor(5) as pool:
        pairs = list(pool.map(combinations, [tuple(pair["tasks"]) for pair in report["pairs"]]))
    save(OUT, Path(__file__), {"fresh_sets": FRESH_SETS, "first_sets": SETS_ALONE, "pairs": pairs})


if __name__ == "__main__":
    main()

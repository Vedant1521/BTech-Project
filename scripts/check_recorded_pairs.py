"""Four small facts about the recorded runs of WorkBench that the draft rules of 1 January rely on (docs/order-study-rules-draft.md).

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/check_recorded_pairs.py model [model ...]        1 minute for 10 models

1. In how many pairs do the logs name a table that one agent changes and the other one reads or changes? They name whole tables, so
   this says for how many pairs the program can NOT take its shortcut. It does not say how many tasks have to do with each other.
2. If the shortcut applies, do all three orders end alike, and does the pair judge accept it, if both agents did their task alone? (T11, part 3)
3. Does an agent of a control pair (rule 3) ever hear another number of a new record than alone?
4. How many requests does a run alone take, over all tasks and over the 28 tasks of the live trial? This scales the budget of the second model.

No model is asked.
"""
from __future__ import annotations

import json
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from pathlib import Path
from statistics import fmean, median
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from measure_search_cost import save
from order_study.databases import database
from study_after_news import judge_of, timing_of
from study_orders import Unaware, share_a_written_record, who_acts
from study_recorded_runs import WORKBENCH, read_model

OUT, DRAWN = ROOT / "runs/order-study-sizing/recorded-pairs.json", 500
TRIAL = {task for pair in json.loads((ROOT / "runs/live-trial/candidates.json").read_text(encoding="utf-8"))["pairs"] for task in pair["tasks"]}


def look(model: str) -> dict[str, Any]:
    source = database("workbench")
    fates, kept = read_model((WORKBENCH, model))
    every = {task: kept[name, task, trial].run for name, task, _wording, trial, _done, _variant in fates if (name, task, trial) in kept}
    done = {task for _name, task, _wording, _trial, did, _variant in fates if did and task in every}
    pairs = [pair for pair in combinations([task for task in source.tasks if task in done], 2) if frozenset(pair) not in source.same_job]
    apart = [pair for pair in pairs if not share_a_written_record(every[pair[0]], every[pair[1]])]
    seen = {"end in different ways": 0, "rejected by the judge": 0, "news": 0, "another number": 0}
    drawn = random.Random(f"recorded pairs/{model}").sample([pair for pair in apart if every[pair[0]].writes and every[pair[1]].writes], DRAWN)
    for pair in drawn:
        runs = every[pair[0]], every[pair[1]]
        orders, ends = Unaware(source, *runs, every_order=False), set()
        for way in ((0,) * len(runs[0].calls) + (1,) * len(runs[1].calls), (1,) * len(runs[1].calls) + (0,) * len(runs[0].calls), who_acts(runs, timing_of("recorded pairs", source, pair, 0))):
            state = orders.start
            for agent in way:
                state = orders.moves[state][agent].after
            seen["news"] += not orders.is_settled(state)
            seen["another number"] += orders.is_settled(state) and not orders.is_exact(state)
            ends.add(orders.ends[state])
        seen["end in different ways"] += len(ends) > 1
        seen["rejected by the judge"] += any(not judge_of(source, pair)(end, [], [], {}) for end in ends)
    requests = {task: sum(run.thinks) + 1 for task, run in every.items()}
    of_the_trial = [number for task, number in requests.items() if task in TRIAL]
    return {
        "pairs_done_alone": len(pairs), "share_without_the_shortcut": round(1 - len(apart) / len(pairs), 4), "drawn_pairs_with_the_shortcut": len(drawn), "among_them": seen,
        "requests_per_run_alone": round(fmean(requests.values()), 2), "for_the_tasks_of_the_trial": round(fmean(of_the_trial), 2), "all_tasks_against_those_of_the_trial": round(fmean(requests.values()) / fmean(of_the_trial), 3),
    }


def main() -> None:
    models = sys.argv[1:]
    with ProcessPoolExecutor(4) as pool:
        found = dict(zip(models, pool.map(look, models)))
    shares, scales = ([one[what] for one in found.values()] for what in ("share_without_the_shortcut", "all_tasks_against_those_of_the_trial"))
    summary = {
        "share_without_the_shortcut": [min(shares), median(shares), max(shares)], "all_tasks_against_those_of_the_trial": [min(scales), median(scales), max(scales)],
        "drawn_pairs_with_the_shortcut": sum(one["drawn_pairs_with_the_shortcut"] for one in found.values()), "among_them": {what: sum(one["among_them"][what] for one in found.values()) for what in next(iter(found.values()))["among_them"]},
    }
    save(OUT, Path(__file__), {"summary": summary, "models": found})
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()

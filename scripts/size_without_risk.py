"""How much can the pairs without risk tell? (rule 20 in docs/order-study-rules-draft.md)

In these pairs one agent changes a record that the other one touches, but the runs alone foretell no error. Real
agents then overlap in a few of them, to see whether the forecast misses errors. This program counts such pairs for
the models whose WorkBench runs are published (step 4.35), and draws some of them to see how often one agent would
be told something new because of the other. If nobody ever is, the agents do not affect each other, and a run of
that pair can hardly show anything.

It also gives the limits for several designs that need the same number of runs. The first limit is about the drawn
pairs. The second one is about all pairs like them, so there only the number of pairs counts. And it checks whether each
model has the 20 pairs with foretold news that the rule wants, none with a task that is already taken.

    BENCHMARKS_DIR=... PYTHONHASHSEED=0 PYTHONPATH=src python scripts/size_without_risk.py
"""
from __future__ import annotations

import json
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import median
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from measure_search_cost import save
from order_study.databases import database
from run_order_study import Study
from study_after_news import foretell, highest_chance, timing_of
from study_recorded_runs import WORKBENCH, read_model, recorded
from study_together import choose, draw_apart, without_risk

AT_RISK = ROOT / "runs/recorded-runs/pairs-at-risk.json"
LOOKED_AT, TIMINGS, SEED = 400, 40, "size-without-risk"
MOST = 6000  # so many pairs are looked at to find those with news
DESIGNS = ((10, 20), (20, 10), (40, 5))  # pairs, and runs of each


def look(model: str) -> dict[str, Any]:
    source, rng = database("workbench"), random.Random(f"{SEED}/{model}")
    fates, kept = read_model((WORKBENCH, model))
    runs = {task: [kept[name, task, trial].run] if done and (name, task, trial) in kept else [None] for name, task, _what, trial, done, _verdict in fates}
    runs = {task: runs.get(task, [None]) for task in source.tasks}
    risky = [
        {"database": "workbench", "tasks": row["tasks"], "error": row["chance"][model]} for row in json.loads(AT_RISK.read_text(encoding="utf-8"))
        if row["database"] == "workbench" and row["chance"].get(model)
    ]
    some = without_risk(source, runs, {(row["tasks"][0], row["tasks"][1]) for row in risky})  # type: ignore[arg-type]
    drawn = rng.sample(some, min(LOOKED_AT, len(some)))

    def told(pair: tuple[str, str]) -> float:
        one, other = runs[pair[0]][0], runs[pair[1]][0]
        assert one and other
        # Only the news counts here, so nobody has to judge the records.
        return len(foretell(source, one, other, [timing_of(SEED, source, pair, n) for n in range(TIMINGS)], lambda: lambda *_end: True).news) / TIMINGS

    news = [told(pair) for pair in drawn]
    tested = {task for row in choose(risky, source.kind, 20, 2, 0.05, rng) for task in row["tasks"]}
    taken, found, looked = set(tested), 0, 0
    for pair in rng.sample(some, min(MOST, len(some))):  # the same draw as in the study, where chance puts the pairs in order
        if found == Study.pairs_without_risk_with_news:
            break
        looked += 1
        if not taken & set(pair) and told(pair) > 0:
            found, taken = found + 1, taken | set(pair)
    return {
        "tasks_done": sum(run is not None for (run,) in runs.values()), "pairs_with_a_foretold_error": len(risky), "pairs_without": len(some), "looked_at": len(drawn),
        "share_in_which_nobody_is_ever_told_anything_new": news.count(0) / len(news), "pairs_that_can_be_drawn": len(draw_apart(some, len(some), tested, rng)),
        "found_with_news": found, "looked_at_for_them": looked,
    }


def main() -> None:
    models = list(recorded.workbench_models())
    with ProcessPoolExecutor(6) as pool:
        found = dict(zip(models, pool.map(look, models)))
    over_models = {what: {"lowest": min(some), "median": median(some), "highest": max(some)} for what in next(iter(found.values())) if (some := [one[what] for one in found.values()])}
    limits = {
        f"{pairs} pairs with {runs} runs each": {"of_the_runs_of_these_pairs": highest_chance(0, pairs * runs), "of_all_such_pairs": highest_chance(0, pairs)} for pairs, runs in DESIGNS
    }
    save(ROOT / "runs/order-study-sizing/without-risk.json", Path(__file__), {
        "settings": {"looked_at": LOOKED_AT, "timings": TIMINGS, "seed": SEED}, "models": found, "over_models": over_models, "highest_share_with_an_error_if_none_is_seen": limits,
    })
    print(json.dumps({"over_models": over_models, "limits": limits}, indent=1))


if __name__ == "__main__":
    main()

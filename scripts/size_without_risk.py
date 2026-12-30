"""What can the pairs without a foretold error tell? (rule 20 in docs/order-study-rules-draft.md)

The runs alone foretell no error in these pairs, although the agents do affect each other. Real agents then overlap in
40 of them, to see whether the forecast misses errors. Twenty should be pairs in which one agent changes a record that
the other one touches, and twenty pairs that only have foretold news. No task may come twice, also not among the pairs
of L2. This program looks at the 24 models whose WorkBench runs are published (step 4.35): does each of them have enough
such pairs? And it gives the limits for several designs that need the same number of runs.

It also compares two ways to choose pairs for a test, both from the runs alone. The filter keeps every pair in which one
agent changes a record that the other one touches. The forecast keeps those with a foretold error. How often would a
test run then go wrong, if the forecast is right? The study asks the same with real agents. Two smarter filters stand
next to it, because the first one is easy to beat: both agents change the same record, or exactly the same records.

    BENCHMARKS_DIR=... PYTHONHASHSEED=0 PYTHONPATH=src python scripts/size_without_risk.py
"""
from __future__ import annotations

import json
import random
import sys
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from pathlib import Path
from statistics import fmean, median
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from measure_search_cost import save
from order_study.databases import database
from run_order_study import Study
from study_after_news import foretell, highest_chance, timing_of
from study_recorded_runs import WORKBENCH, read_model, recorded
from study_orders import share_a_written_record
from study_pairs import Touched, share_a_record, touched
from study_together import choose, draw_apart, without_risk

AT_RISK = ROOT / "runs/recorded-runs/pairs-at-risk.json"
TIMINGS, SEED = 40, "size-without-risk"
DESIGNS = ((10, 20), (20, 10), (40, 5))  # pairs, and runs of each


def change_the_same_record(one: Touched, other: Touched) -> bool:
    return bool(one.changed & other.changed)


def change_exactly_the_same(one: Touched, other: Touched) -> bool:
    return bool(one.changed) and one.changed == other.changed


FILTERS: dict[str, Callable[[Touched, Touched], bool]] = {
    "one changes what the other touches": share_a_record, "both change the same record": change_the_same_record, "both change exactly the same records": change_exactly_the_same,
}


def what_filters_find(records: dict[str, Touched], pairs: list[tuple[str, str]], chance: dict[tuple[str, str], float]) -> dict[str, dict[str, Any]]:
    """`chance` holds the foretold rate of every pair with one. A filter is good if it keeps few pairs without an error, and if it misses few with one."""
    found = {}
    for name, keeps in FILTERS.items():
        kept = [pair for pair in pairs if keeps(records[pair[0]], records[pair[1]])]
        errors = sum(chance.get(pair, 0.0) for pair in kept)
        found[name] = {
            "pairs": len(kept), "with_a_foretold_error": sum(pair in chance for pair in kept), "errors_per_run": errors / len(kept) if kept else None,
            "share_of_the_foretold_errors": errors / sum(chance.values()) if chance else None,
        }
    return found


def look(model: str) -> dict[str, Any]:
    source, rng = database("workbench"), random.Random(f"{SEED}/{model}")
    fates, kept = read_model((WORKBENCH, model))
    runs = {task: [kept[name, task, trial].run] if done and (name, task, trial) in kept else [None] for name, task, _what, trial, done, _verdict in fates}
    runs = {task: runs.get(task, [None]) for task in source.tasks}
    risky = [
        {"database": "workbench", "tasks": row["tasks"], "error": row["chance"][model]} for row in json.loads(AT_RISK.read_text(encoding="utf-8"))
        if row["database"] == "workbench" and row["chance"].get(model)
    ]
    chance = {(row["tasks"][0], row["tasks"][1]): row["error"] for row in risky}
    share, _none, at_risk = without_risk(source, runs, set(chance), {})

    def told(pair: tuple[str, str]) -> bool:
        one, other = runs[pair[0]][0], runs[pair[1]][0]
        assert one and other
        # Only the news counts here, so nobody has to judge the records.
        return bool(foretell(source, one, other, [timing_of(SEED, source, pair, n) for n in range(TIMINGS)], lambda: lambda *_end: True).news)

    tested = {task for row in choose(risky, source.kind, 20, 2, 0.05, rng) for task in row["tasks"]}
    first = draw_apart(share, Study.pairs_that_share_a_record, tested, rng)
    taken = tested | {task for pair in first for task in pair}
    known, done = {*share, *chance}, [task for task in source.tasks if any(runs[task])]
    pairs = [pair for pair in combinations(done, 2) if frozenset(pair) not in source.same_job]
    # Nobody can be told anything new if no table that one agent uses was changed by the other one.
    others = [pair for pair in pairs if pair not in known and share_a_written_record(*(runs[task][0] for task in pair))]  # type: ignore[arg-type]
    found = looked = 0
    for pair in rng.sample(others, len(others)):  # the same draw as in the study, where chance puts the pairs in order
        if len(first) + found == Study.pairs_without_risk:
            break
        looked += 1
        if not taken & set(pair) and told(pair):
            found, taken = found + 1, taken | set(pair)
    records = {task: touched(source, runs[task]) for task in done}
    assert set(chance) <= set(pairs)  # the same task stands first in both
    return {
        "tasks_done": len(done), "pairs": len(pairs), "share_a_record_without_a_foretold_error": len(share), "share_a_record_and_an_error_is_foretold": at_risk,
        "only_an_error_is_foretold": sum(not share_a_record(*(records[task] for task in pair)) for pair in chance), "of_which_have_news": sum(map(told, share)) / len(share),
        "drawn_that_share_a_record": len(first), "drawn_with_news_only": found, "looked_at_for_them": looked, "all_drawn": len(first) + found,
        "errors_per_run": {"of_the_filter": sum(value for pair, value in chance.items() if share_a_record(*(records[task] for task in pair))) / (len(share) + at_risk), "of_the_forecast": fmean(chance.values()) if chance else 0.0},
        "filters": what_filters_find(records, pairs, chance),
    }


def main() -> None:
    models = list(recorded.workbench_models())
    with ProcessPoolExecutor(6) as pool:
        found = dict(zip(models, pool.map(look, models)))
    flat = [{**one, **{f"errors_per_run_{which}": value for which, value in one["errors_per_run"].items()}} for one in found.values()]
    over_models = {what: {"lowest": min(some), "median": median(some), "highest": max(some)} for what in flat[0] if what not in ("errors_per_run", "filters") and (some := [one[what] for one in flat])}
    limits = {
        f"{pairs} pairs with {runs} runs each": {"of_the_runs_of_these_pairs": highest_chance(0, pairs * runs), "of_all_such_pairs": highest_chance(0, pairs)} for pairs, runs in DESIGNS
    }
    save(ROOT / "runs/order-study-sizing/without-risk.json", Path(__file__), {
        "settings": {"timings": TIMINGS, "seed": SEED}, "models": found, "over_models": over_models, "highest_share_with_an_error_if_none_is_seen": limits,
    })
    print(json.dumps({"over_models": over_models, "limits": limits}, indent=1))


if __name__ == "__main__":
    main()

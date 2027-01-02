"""How often does an agent only hear another NUMBER of a new record than alone? (proposal for rule 6 in docs/order-study-rules-draft.md)

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/count_changed_numbers.py model [model ...]        1 minute for 4 models

If both agents make a meeting, the second one gets the number 301 instead of 300. That is not news (A6), but the model
reads it, so a live agent sends another request and gets another reply. This counts such runs among random pairs of the
runs that WorkBench publishes, next to the runs with news, and how often that agent has something left to do. If it has
not, only its last words can change. No model is asked.
"""
from __future__ import annotations

import json
import random
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from measure_search_cost import save
from order_study.databases import database
from study_after_news import timing_of
from study_orders import Unaware, who_acts
from study_recorded_runs import WORKBENCH, read_model

OUT, PAIRS, TIMINGS = ROOT / "runs/order-study-sizing/changed-numbers.json", 5000, 4


def count(model: str) -> dict[str, float]:
    """Of random pairs of tasks that the model did alone, as rates per 100,000 runs."""
    source = database("workbench")
    fates, kept = read_model((WORKBENCH, model))
    runs = {task: kept[name, task, trial].run for name, task, _wording, trial, done, _variant in fates if done and (name, task, trial) in kept}
    pairs = [pair for pair in combinations([task for task in source.tasks if task in runs], 2) if frozenset(pair) not in source.same_job]
    seen: Counter[str] = Counter()
    for pair in random.Random(f"numbers/{model}").sample(pairs, PAIRS):
        one, other = runs[pair[0]], runs[pair[1]]
        orders = Unaware(source, one, other, every_order=False)
        ways = {"overlapping": [who_acts((one, other), timing_of("numbers", source, pair, n)) for n in range(TIMINGS)]}
        ways["in turn"] = [tuple(agent for agent in order for _call in (one, other)[agent].calls) for order in ((0, 1), (1, 0))]
        for kind, some in ways.items():
            for way in some:
                state, first, left = orders.start, set[int](), [len(one.calls), len(other.calls)]
                follows = {"a call follows": False, "a change follows": False}
                for agent in way:
                    if agent in first:  # this agent has heard another number before, and goes on
                        follows["a call follows"] = True
                        follows["a change follows"] |= not source.tools.only_looks((one, other)[agent].calls[-left[agent]][0])
                    state, left[agent] = orders.moves[state][agent].after, left[agent] - 1
                    if not orders.is_settled(state):
                        seen[f"{kind}, news"] += 1 / len(some)  # type: ignore[assignment]
                        break
                    if json.loads(state)[1 + agent][1][1]:
                        first.add(agent)
                else:
                    seen[f"{kind}, only another number"] += bool(first) / len(some)  # type: ignore[assignment]
                    for what, does in follows.items():
                        seen[f"{kind}, only another number, and {what}"] += does / len(some)  # type: ignore[assignment]
    return {what: round(1e5 * number / PAIRS) for what, number in sorted(seen.items())}


def main() -> None:
    models = sys.argv[1:]
    with ProcessPoolExecutor(4) as pool:
        found = dict(zip(models, pool.map(count, models)))
    save(OUT, Path(__file__), {"pairs_per_model": PAIRS, "runs_in_100_000": found})
    print(json.dumps(found, indent=1))


if __name__ == "__main__":
    main()

"""Do the intervals of the order study hold what they promise? A simulation with made-up errors (docs/order-study-program.md).

The pairs, their groups and their kinds are the real ones, from the scripted agents. Only the size of
the error in each pair is made up. Then the study's own draw takes its sample again and again, and each
method gives an interval. A good 95% interval contains the true average in 95% of the draws.

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/check_intervals.py --out runs/order-study/intervals.json
"""
from __future__ import annotations

import argparse
import random
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from pathlib import Path
from statistics import fmean, median
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from measure_original_tasks import WORKERS
from measure_search_cost import save
from order_study.databases import BOOK_TWICE, CHANGES_RECORDS, NAMES, OTHER_RESULT, database
from order_study.measures import INTERVALS, SMALL, Row, average, excess, share_that_meet
from order_study.sample import Candidate, draw, grouped, weights

DRAWS, PAIRS, SETS_NOISE, RESAMPLES = 800, 16, 0.05, 600
ITEMS, WRITES, SHARES = (6, 4, 3, 2, 2, 1, 1, 1), 0.6, 300  # made up: how often each item is used, and how many tasks write
SETS, HISTORIES, TURN_DRAWS = 10, 4, 100_000  # made up: in one reply set, the overlapping runs go through about four different conversations
# Made up: how often a kind of pair has an error at all, by group. If it does, its size is between 10 and 60 points.
SCENARIOS: dict[str, dict[str, float]] = {
    "common errors": {BOOK_TWICE: 0.9, OTHER_RESULT: 0.7, CHANGES_RECORDS: 0.2, "other": 0.1},
    "rare errors": {BOOK_TWICE: 0.2, OTHER_RESULT: 0.2, CHANGES_RECORDS: 0.05, "other": 0.0},
    "no errors": {"other": 0.0},
}


def candidates() -> dict[str, list[Candidate]]:
    found: dict[str, list[Candidate]] = defaultdict(list)
    for name in NAMES:
        source = database(name)
        here = set(source.tasks)
        for pair, group in source.groups.items():
            if pair <= here:
                one, other = sorted(pair, key=source.tasks.index)
                found[source.benchmark].append(Candidate(name, (one, other), source.kind((one, other)), group))
    return dict(found)


def one_draw(job: tuple[dict[str, list[Candidate]], str, bool, str, int]) -> dict[str, Any]:
    """New made-up errors, a new sample, and what each method says about the average."""
    pairs, scenario, by_group, weight, number = job
    rng, chances = random.Random(f"{scenario}/{by_group}/{number}"), SCENARIOS[scenario]
    truth, rows, with_an_error = [], [], 0
    for benchmark, some in pairs.items():
        of_kind: dict[tuple[str, ...], float] = {}
        value = {}
        for c in some:
            if (c.database, *c.kind) not in of_kind:
                of_kind[c.database, *c.kind] = rng.uniform(0.1, 0.6) if rng.random() < chances.get(c.group, chances["other"]) else 0.0
            value[c.tasks] = min(1.0, max(0.0, of_kind[c.database, *c.kind] * rng.uniform(0.7, 1.3)))
        here = grouped(some, by_group=by_group, booking_apart=True)
        if weight == "pairs":
            truth.append(fmean(value[c.tasks] for c in here))
        else:
            kinds = defaultdict(list)
            for c in here:
                kinds[c.group, c.database, *c.kind].append(value[c.tasks])
            truth.append(fmean(map(fmean, kinds.values())))
        drawn = draw(here, PAIRS, rng, set())
        with_an_error += sum(value[c.tasks] > 0 for c in drawn)
        rows += [
            Row(benchmark, c.group, w[weight], value[c.tasks] + (rng.gauss(0, SETS_NOISE) if value[c.tasks] or scenario == "no errors" else 0.0))
            for c, w in zip(drawn, weights(here, drawn))
        ]
    true = fmean(truth)
    found = {"error": average(rows) - true, "with_an_error": with_an_error}
    for name, method in INTERVALS.items():
        interval = method(rows, f"{number}", **({"resamples": RESAMPLES} if name == "resampling" else {}))
        low, high = interval(0.95)
        found[name] = (low <= true + 1e-12, true <= high + 1e-12, high - low, interval(0.975)[0] > 0, high < SMALL <= true)
    return found


def one_share(job: tuple[int, int, int]) -> bool:
    """RQ1 with made-up tasks. Does the interval for the share of pairs that meet contain the true chance?

    Each template uses one of a few items, some more often than others. Two tasks meet if they use the
    same item and one of them writes.
    """
    templates, size, number = job
    rng, tasks = random.Random(f"share/{job}"), {}
    for template in range(templates):
        item = rng.choices(range(len(ITEMS)), ITEMS)[0]
        tasks |= {("made up", f"{template}-{n}"): (item, rng.random() < WRITES) for n in range(size)}
    meets = {
        (a[0], a[1], b[1]): 1.0 for a, b in combinations(tasks, 2)
        if tasks[a][0] == tasks[b][0] and (tasks[a][1] or tasks[b][1])
    }
    one_item = sum((use / sum(ITEMS)) ** 2 for use in ITEMS)
    same_template = (size - 1) / (templates * size - 1)  # chance that two tasks come from one template
    true = (same_template + (1 - same_template) * one_item) * (1 - (1 - WRITES) ** 2)
    low, high = share_that_meet(list(tasks), meets, set(), lambda _d, task: task.split("-")[0], f"{number}", RESAMPLES)["interval_95"]
    return low <= true <= high


def worse_turn(chances: tuple[float, float, float]) -> dict[str, float]:
    """RQ3 with made-up chances of an error in the two turns and when overlapping. How far off are the two ways to subtract the worse turn?"""
    rng, same, other = random.Random(f"turn/{chances}"), [], []
    first, second, overlap = chances
    for _ in range(TURN_DRAWS):
        turns = [[float(rng.random() < chance) for _ in range(SETS)] for chance in (first, second)]
        found = excess([fmean(rng.random() < overlap for _ in range(HISTORIES)) for _ in range(SETS)], *turns)
        same.append(found["excess"])
        other.append(found["excess_by_other_sets"])
    true = overlap - max(first, second)
    return {"true_excess": round(100 * true, 1), "off_by_from_the_same_sets": round(100 * (fmean(same) - true), 1), "off_by_from_the_other_sets": round(100 * (fmean(other) - true), 1)}


def summary(rows: list[dict[str, Any]], errors: bool) -> dict[str, Any]:
    found: dict[str, Any] = {
        "draws": len(rows), "average_error_in_points": round(100 * fmean(r["error"] for r in rows), 2),
        "drawn_pairs_with_an_error": median(r["with_an_error"] for r in rows), "percent_of_draws_without_any": round(100 * fmean(not r["with_an_error"] for r in rows), 1),
    }
    for name in INTERVALS:
        low, high, width, above, small = zip(*(r[name] for r in rows))
        found[name] = {
            "percent_that_contain_the_truth": round(100 * fmean(a and b for a, b in zip(low, high)), 1),
            "percent_too_high": round(100 * fmean(not a for a in low), 1), "percent_too_low": round(100 * fmean(not b for b in high), 1),
            "width_in_points": round(100 * fmean(width), 1),
            "percent_that_find_an_effect" if errors else "percent_that_find_an_effect_although_there_is_none": round(100 * fmean(above), 1),
            "percent_that_wrongly_call_the_effect_small": round(100 * fmean(small), 1),
        }
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    pairs = candidates()
    settings = [(scenario, by_group, weight) for scenario in SCENARIOS for by_group, weight in ((True, "pairs"), (True, "kinds"), (False, "pairs"))]
    results = {}
    with ProcessPoolExecutor(WORKERS) as pool:
        for setting in settings:
            scenario, by_group, weight = setting
            rows = list(pool.map(one_draw, [(pairs, *setting, n) for n in range(DRAWS)], chunksize=20))
            name = f"{scenario}, {'drawn by group' if by_group else 'drawn from all pairs'}, average over {'pairs' if weight == 'pairs' else 'kinds of pairs'}"
            results[name] = summary(rows, scenario != "no errors")
            print(name, results[name], flush=True)
        shares = {
            f"{templates} templates with {size} tasks each": round(100 * fmean(pool.map(one_share, [(templates, size, n) for n in range(SHARES)], chunksize=10)), 1)
            for templates, size in ((100, 1), (50, 3))
        }
        chances = [(0.0, 0.0, 0.1), (0.1, 0.1, 0.1), (0.2, 0.2, 0.2), (0.3, 0.3, 0.3), (0.2, 0.2, 0.3), (0.1, 0.2, 0.2), (0.1, 0.3, 0.3), (0.0, 0.3, 0.3)]
        turns = {f"{a:.0%} and {b:.0%} in turn, {c:.0%} overlapping": found for (a, b, c), found in zip(chances, pool.map(worse_turn, chances))}
    print("RQ3, in points:", turns)
    print("RQ1: percent of intervals that contain the truth", shares)
    save(out, Path(__file__), {
        "about": "a simulation with made-up errors in the real pairs of the scripted agents, not data about any model",
        "pairs": {b: {**Counter(c.group for c in some), "kinds": len({(c.database, *c.kind) for c in some})} for b, some in pairs.items()},
        "draws": DRAWS, "pairs_per_benchmark": PAIRS, "settings": results, "the_worse_turn_in_points": turns, "percent_of_RQ1_intervals_that_contain_the_truth": shares,
    })


if __name__ == "__main__":
    main()

"""How many runs does the live test of the forecast need? (question L2 in docs/order-study-rules-draft.md)

The test compares fresh overlapping runs of some pairs with a forecast from fresh runs alone. Both vary by chance.
How much, the pilots can tell: in their pairs at risk, the forecast differs a little from one reply set to the next.
The study takes up to 20 pairs, but many models will have fewer that go wrong often enough. Then each pair gets more runs.

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/size_forecast_test.py
"""
from __future__ import annotations

import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from statistics import NormalDist, fmean, variance
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from measure_search_cost import save
from order_study.measures import t_quantile

PILOTS = ("runs/live-pilot/inkling/after-news.json", "runs/live-pilot/lightning/after-news.json")
SETS = 3  # reply sets of the pilots
CLOSE = 0.10  # a forecast that is this close counts as right
PAIRS = 20
RUNS = 400  # over all pairs
FEWER = (8, 10, 12, 15, 20)
STRICT = 0.975  # Holm needs this level if the other main test shows nothing


def forecasts(files: tuple[str, ...]) -> list[list[float]]:
    """The chance of an error without news in every reply set, for each pair at risk. If an agent fails alone, that set has no such error."""
    found: dict[tuple[str, ...], list[float]] = defaultdict(list)
    for file in files:
        for row in json.loads((ROOT / file).read_text())["reply_sets"]:
            if row.get("left_out") != "a reply is missing":
                found[file, row["group"], *row["tasks"]].append(row["errors_without_news"] / row["runs"] if "runs" in row else 0.0)
    return [sets for sets in found.values() if len(sets) == SETS and max(sets) > 0]


def recognised(error: float, pairs: int, level: float) -> float:
    """How often the whole interval is close to 0 if the forecast is right.

    The study can only estimate the standard error from its pairs. So this is an average over all estimates, whose
    squares follow a chi-square distribution.
    """
    free, quantile = pairs - 1, t_quantile((1 + level) / 2, pairs - 1)
    steps, top, found = 20_000, free + 15 * math.sqrt(2 * free), 0.0
    for step in range(steps):
        square = top * (step + 0.5) / steps
        density = math.exp((free / 2 - 1) * math.log(square) - square / 2 - free / 2 * math.log(2) - math.lgamma(free / 2))
        room = CLOSE / error - quantile * math.sqrt(square / free)  # so many standard errors may the difference be away from 0
        found += density * (2 * NormalDist().cdf(room) - 1) * top / steps if room > 0 else 0.0
    return found


def size(within: float, between: float, sets: int, runs: int, pairs: int = PAIRS) -> dict[str, Any]:
    """`within` and `between` are variances: of one run whose reply set is fixed, and of the chance between reply sets."""
    error = math.sqrt(((within + between) / runs + between / sets) / pairs)
    return {
        "pairs": pairs, "fresh_sets_alone": sets, "fresh_runs_per_pair": runs, "margin_95": t_quantile(0.975, pairs - 1) * error,
        "says_right_if_it_is_right": recognised(error, pairs, 0.95), "says_so_if_the_other_test_shows_nothing": recognised(error, pairs, STRICT),
    }


def main() -> None:
    some = forecasts(PILOTS)
    within, between = fmean(fmean(p * (1 - p) for p in sets) for sets in some), fmean(variance(sets) for sets in some)
    results = {
        "pairs_at_risk_in_the_pilots": len(some), "chance": fmean(map(fmean, some)), "standard_deviation_between_reply_sets": math.sqrt(between), "variance_of_a_run": within,
        "counts_as_right_within": CLOSE, "sizes": [size(within, between, sets, runs) for sets in (2, 10, 20) for runs in (20, 40)],
        "fewer_pairs": [size(within, between, 10, math.ceil(runs / pairs), pairs) for runs in (RUNS, 600) for pairs in FEWER],
    }
    save(ROOT / "runs/order-study-sizing/forecast-test.json", Path(__file__), results)
    print(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()

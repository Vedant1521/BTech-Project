"""How many runs does the live test of the forecast need? (question L2 in docs/order-study-rules-draft.md)

The test compares fresh overlapping runs of some pairs with a forecast from fresh runs alone. Both vary by chance.
How much, the pilots can tell: in their pairs at risk, the forecast differs a little from one reply set to the next.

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


def forecasts(files: tuple[str, ...]) -> list[list[float]]:
    """The chance of an error without news in every reply set, for each pair at risk. If an agent fails alone, that set has no such error."""
    found: dict[tuple[str, ...], list[float]] = defaultdict(list)
    for file in files:
        for row in json.loads((ROOT / file).read_text())["reply_sets"]:
            if row.get("left_out") != "a reply is missing":
                found[file, row["group"], *row["tasks"]].append(row["errors_without_news"] / row["runs"] if "runs" in row else 0.0)
    return [sets for sets in found.values() if len(sets) == SETS and max(sets) > 0]


def size(within: float, between: float, sets: int, runs: int, pairs: int = PAIRS) -> dict[str, Any]:
    """`within` and `between` are variances: of one run whose reply set is fixed, and of the chance between reply sets."""
    error = math.sqrt(((within + between) / runs + between / sets) / pairs)
    margin = t_quantile(0.975, pairs - 1) * error
    return {
        "fresh_sets_alone": sets, "fresh_runs_per_pair": runs, "margin_95": margin,
        "says_right_if_it_is_right": max(0.0, 2 * NormalDist().cdf((CLOSE - margin) / error) - 1),
    }


def main() -> None:
    some = forecasts(PILOTS)
    within, between = fmean(fmean(p * (1 - p) for p in sets) for sets in some), fmean(variance(sets) for sets in some)
    results = {
        "pairs_at_risk_in_the_pilots": len(some), "chance": fmean(map(fmean, some)), "standard_deviation_between_reply_sets": math.sqrt(between), "variance_of_a_run": within,
        "pairs": PAIRS, "counts_as_right_within": CLOSE, "sizes": [size(within, between, sets, runs) for sets in (2, 10, 20) for runs in (20, 40)],
    }
    save(ROOT / "runs/order-study-sizing/forecast-test.json", Path(__file__), results)
    print(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()

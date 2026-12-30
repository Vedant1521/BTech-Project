"""How many runs does the test of the write checks need? (question L3 in docs/order-study-rules-draft.md)

The runs alone tell how large each kind of runs is in which a check could change something. But nobody knows yet
what refused agents do. So made-up agents are tried on the shares of the models whose runs are published
(step 4.35): some always recover, some often do and sometimes make things worse, and with some the checks do as much
harm as good. In that last case the study must hardly ever say that the checks help.

Even if every refused agent recovers, not every refused error counts as repaired. In our pilot, a turn leaves the same
wrong records in 4 of 10 errors of Inkling's risky pairs (runs/live-pilot/inkling/after-news.json). So two of three
are a realistic case.

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/size_check_test.py
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path
from statistics import median
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from measure_search_cost import save
from study_after_news import GO_ON
from study_checks import Difference, Kind

REPORT = ROOT / "runs/recorded-runs/report.json"
SAMPLES, SEED = 1000, 416
SIZES = ((200, 200, 200), (400, 100, 200), (800, 100, 400), (1000, 100, 500), (1200, 150, 500))  # drawn runs, in the order of GO_ON
STRICT = 0.975  # Holm needs this level if the other main test shows nothing
Chances = dict[str, tuple[float, float]]  # for each kind of runs, how often the checks make a run worse, and better


def shares() -> dict[str, dict[str, float]]:
    """Each kind's share of all runs, for every model of step 4.35 that has errors a check can stop."""
    found = {}
    for model, row in json.loads(REPORT.read_text())["databases"]["workbench"]["by_model"].items():
        refused = row["chance"] * (row.get("errors_stopped_by_check, both") or 0.0)
        if refused:
            found[model] = dict(zip(GO_ON, (row["news"], refused, row["needlessly_stopped_by_check, both"]), strict=True))
    return found


def agents(share: dict[str, float]) -> dict[str, Chances]:
    fixed, same = (0.0, 1.0), (0.0, 0.0)
    good = share["refused_in_error"]
    return {
        "every refused agent recovers": {"news": same, "refused_in_error": fixed, "refused_needlessly": same},
        "most recover": {"news": (0.001, 0.004), "refused_in_error": (0.0, 0.9), "refused_needlessly": (0.005, 0.0)},
        "two of three recover": {"news": (0.001, 0.004), "refused_in_error": (0.0, 0.66), "refused_needlessly": (0.005, 0.0)},
        "as much harm as good, in runs refused needlessly": {"news": same, "refused_in_error": fixed, "refused_needlessly": (good / share["refused_needlessly"], 0.0)},
        "as much harm as good, after news": {"news": (good / share["news"], 0.0), "refused_in_error": fixed, "refused_needlessly": same},
        "as much harm as good, in both": {"news": (good / share["news"] / 2, 0.0), "refused_in_error": fixed, "refused_needlessly": (good / share["refused_needlessly"] / 2, 0.0)},
        "as much harm as good, and both often": {"news": (0.3, 0.3), "refused_in_error": same, "refused_needlessly": same},
    }


def studies(share: dict[str, float], chances: Chances, sizes: tuple[int, ...], rng: np.random.Generator) -> dict[str, float]:
    """Many made-up studies: how often they say that the checks help, and how often the interval holds the truth."""
    worse_and_better = [rng.multinomial(runs, [*chances[kind], 1 - sum(chances[kind])], SAMPLES)[:, :2] for kind, runs in zip(GO_ON, sizes, strict=True)]
    seen = Counter(tuple(map(tuple, some)) for some in np.stack(worse_and_better, axis=1).tolist())
    truth, said = sum(share[kind] * (worse - better) for kind, (worse, better) in chances.items()), Counter()  # type: ignore[var-annotated]
    for counts, times in seen.items():
        one = Difference(tuple(Kind(share[kind], runs, *both) for kind, runs, both in zip(GO_ON, sizes, counts, strict=True)))
        low, high = one.interval(0.95)
        said.update({
            "says_they_help": times * (high < 0), "says_so_if_the_other_test_shows_nothing": times * (one.verdict(STRICT) == "they help"),
            "says_they_do_harm": times * (low > 0), "interval_holds_the_truth": times * (low <= truth <= high),
        })
    return {what: number / SAMPLES for what, number in said.items()}


def main() -> None:
    models, by_size = shares(), {}
    for sizes in SIZES:
        rng, found = np.random.default_rng(SEED), {}
        for model, share in models.items():
            for name, chances in agents(share).items():
                found[model, name] = studies(share, chances, sizes, rng)
        names = list(dict.fromkeys(name for _model, name in found))
        by_size[" + ".join(map(str, sizes))] = {
            name: {
                "models_whose_study_says_so_in_80_percent": sum(found[model, name]["says_they_help"] >= 0.8 for model in models),
                **{what: {"median": median(some), "lowest": min(some), "highest": max(some)} for what in next(iter(found.values())) if (some := [found[model, name][what] for model in models])},
            } for name in names
        }
    results: dict[str, Any] = {
        "runs_drawn": f"{', '.join(GO_ON)}, in this order", "models": {model: {kind: 100 * part for kind, part in share.items()} for model, share in models.items()},
        "settings": {"samples": SAMPLES, "seed": SEED}, "share_of_studies_over_models": by_size,
    }
    save(ROOT / "runs/order-study-sizing/check-test.json", Path(__file__), results)
    for size, rows in by_size.items():
        print(size)
        for name, row in rows.items():
            print(f"    {name:50}", {what: tuple(round(value, 3) for value in some.values()) if isinstance(some, dict) else some for what, some in row.items()})


if __name__ == "__main__":
    main()

"""Does the forecast know in which pairs agents go wrong, or only how often on average?

    PYTHONHASHSEED=0 PYTHONPATH=src .venv/bin/python scripts/size_one_guess.py

Rule 12 of the draft tests the average over the pairs. A forecast can pass that test and still say nothing about single
pairs (outcome C in docs/made-up-results.md). The study already compares its squared error (Brier score) with that of one
guess for all pairs. This script shows whether the team could demand that the forecast is better: what the live trial says,
and how often a study would say "better" if the forecast is good. It asks no model.
"""

import json
import sys
from collections import Counter
from pathlib import Path
from statistics import fmean
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from measure_search_cost import save
from size_forecast_own_times import AGREED, Case, combinations, made_up_studies, shared
from study_together import Gap, gap, squared_error

TRIAL, FRESH = ROOT / "runs/live-trial/live", 5  # the trial's fresh runs alone. They are stored first
OUT = ROOT / "runs/order-study-sizing/one-guess.json"
STUDIES, SEED = 5000, 441
PAIRS, SPREADS = (8, 10, 15, 20), (0.0, 0.05, 0.10, 0.15)
ALIKE = "all pairs go wrong equally often"


def better_by(seen: list[float], foretold: list[float]) -> Gap:
    """How much lower the squared error of the forecast is than that of its own average, over the pairs."""
    guess, rows = fmean(foretold), [{"errors": share, "runs": 1} for share in seen]
    return gap([squared_error(row, guess) for row in rows], [squared_error(row, one) for row, one in zip(rows, foretold, strict=True)])


def verdict(found: Gap) -> str:
    low, high = found.interval(0.95)
    return "better" if low > 0 else "worse" if high < 0 else "cannot tell"


def in_the_trial() -> dict[str, Any]:
    seen = {tuple(pair["tasks"]): pair["errors"] / pair["runs"] for pair in json.loads((TRIAL / "report.json").read_text(encoding="utf-8"))["pairs"]}
    pairs = json.loads((TRIAL / "own-times.json").read_text(encoding="utf-8"))["pairs"]
    foretold = [fmean(int(row[other]) for row in pair["wrong"][:FRESH] for other in range(FRESH)) for pair in pairs]
    found = better_by([seen[tuple(pair["tasks"])] for pair in pairs], foretold)
    return {"pairs": len(pairs), "foretold": fmean(foretold), "better_by": found.value, "interval_95": list(found.interval(0.95)), "verdict": verdict(found)}


def in_made_up_studies(pairs: int, spread: float | None, rng: np.random.Generator) -> dict[str, float]:
    """The pairs come from the trial, and the forecast is right on average. Without a spread, every pair goes wrong as often as the average pair."""
    wrong, size, said = combinations(), shared(pairs, *AGREED), Counter[str]()
    seen, foretold = (some.mean(axis=2) for some in made_up_studies(wrong, Case(size, 0.0, spread or 0.0), STUDIES, rng))
    if spread is None:
        seen = rng.binomial(size.runs, float(wrong.mean()), size=seen.shape) / size.runs
    for one, other in zip(seen.tolist(), foretold.tolist()):
        about, test = verdict(better_by(one, other)), gap(one, other).verdict(0.95)
        said.update((about, f"the test says {test}"))
        said["the test says right, but the forecast is not better"] += test == "right" and about != "better"
    return {what: number / STUDIES for what, number in sorted(said.items())}


def main() -> None:
    rng = np.random.default_rng(SEED)
    studies = {str(pairs): {ALIKE if spread is None else f"off by {spread:.2f}": in_made_up_studies(pairs, spread, rng) for spread in (*SPREADS, None)} for pairs in PAIRS}
    results = {"live_trial": in_the_trial(), "made_up_studies": studies, "settings": {"studies": STUDIES, "seed": SEED}}
    save(OUT, Path(__file__), results)
    print(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()

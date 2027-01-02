"""Do the repairs of scripts/study_repairs.py keep their promises? (1 January 2027, docs/order-study-rules-draft.md)

    PYTHONPATH=src python scripts/check_repairs.py        1 minute

Two checks. No model is asked, and nothing of the study is read except the published counts of the live trial.

1. MADE-UP STUDIES for L2: ten pairs like those of the live trial, whose forecasts are right on average or off by exactly the margin.
   Machines may shift all errors a little. How often does each rule say "right"?
2. EXACT, for normal estimates: Holm, if both questions can end in two ways. How often is any claim false?
"""
from __future__ import annotations

import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path
from statistics import NormalDist
from typing import Any, NamedTuple

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from measure_search_cost import save
from study_repairs import MARGIN, Gaps, plan_of_sessions

TRIAL, OUT = ROOT / "runs/live-trial/live/own-times.json", ROOT / "runs/order-study-sizing/repairs.json"
STUDIES = 4000
ONE_BY_ONE, BY_TWO = [*range(10)], [n // 2 for n in range(10)]


class Case(NamedTuple):
    pairs: int
    shift: float  # by so much the machines differ (standard deviation)
    starts: str  # "ten" or "five" starts of a machine, for ten sessions
    off: float  # the forecast is off by so much on average


def studies(case: Case) -> dict[str, float]:
    tables = np.array([[[int(one) for one in row] for row in pair["wrong"]] for pair in json.loads(TRIAL.read_text())["pairs"]], float)  # [pair][run of a][run of b]
    rng, plan = np.random.default_rng([416, case.pairs, round(1000 * case.shift), case.starts == "five", round(1000 * case.off)]), plan_of_sessions(case.pairs)
    together, alone = np.array([one.together for one in plan]), np.array([one.alone for one in plan])
    machine = BY_TWO if case.starts == "five" else ONE_BY_ONE
    says = {"pairs only (the rule now)": 0, "pairs and sessions": 0, "pairs and machine starts": 0}
    for _ in range(STUDIES):
        some = tables[rng.integers(len(tables), size=case.pairs)]
        chance = some.mean((1, 2))
        low, high = -1.0, 1.0  # the add-on that puts the average exactly `off` above the forecast, although no chance leaves 0 to 1
        for _step in range(30):
            middle = (low + high) / 2
            low, high = (middle, high) if (np.clip(chance + middle, 0, 1) - chance).mean() < case.off else (low, middle)
        shifts = (rng.standard_normal(10) * case.shift)[machine][:, None]
        errors = rng.binomial(together, np.clip(np.clip(chance + low, 0, 1)[None] + shifts, 0, 1)) / together
        ones, others = (rng.multinomial(alone, [1 / 8] * 8) / alone[..., None] for _agent in (0, 1))
        gaps = errors - np.einsum("spi,pij,spj->sp", ones, some, others)
        inside = [all(-MARGIN < end < MARGIN for end in ends) for where in (ONE_BY_ONE, machine) for ends in Gaps(gaps.tolist(), 0.3, where).intervals(0.95)]
        says["pairs only (the rule now)"] += inside[0]
        says["pairs and sessions"] += inside[0] and inside[1]
        says["pairs and machine starts"] += inside[2] and inside[3]
    return {name: number / STUDIES for name, number in says.items()}


def chances(true: float, margin: float, doubt: float) -> tuple[float, float]:
    """(false claim, correct claim) of one question whose estimate is normal with standard error 1. With margin 0 the claims are "above 0" and "below 0"."""
    normal, z = NormalDist(), NormalDist().inv_cdf(1 - doubt / 2)
    above, below = normal.cdf(true - margin - z), normal.cdf(-true - margin - z)
    inside = max(0.0, normal.cdf(margin - z - true) - normal.cdf(-margin + z - true)) if margin > z else 0.0
    if margin and abs(true) < margin:
        return above + below, inside
    if abs(true) == margin:
        return above + below + inside, 0.0  # on the limit, no claim is true
    return (inside + below, above) if true > 0 else (inside + above, below)


def any_false_claim(one: tuple[float, float], other: tuple[float, float], doubt: float = 0.05) -> tuple[float, float]:
    """Holm for two independent questions, and the most that any dependence between them can make of it."""
    kinds = []
    for true, margin in (one, other):
        (false_strict, right_strict), (false, right) = chances(true, margin, doubt / 2), chances(true, margin, doubt)
        kinds.append({"right at once": right_strict, "right later": right - right_strict, "false at once": false_strict, "false later": false - false_strict, "nothing": 1 - false - right})
    first, second = kinds
    bad = [(a, b) for a, b in product(first, second) if "false at once" in (a, b) or (a, b) in (("right at once", "false later"), ("false later", "right at once"))]
    independent = sum(first[a] * second[b] for a, b in bad)
    # at worst, nothing goes wrong twice: all that is false at once, and "false later" as often as the other question can be "right at once"
    worst = sum(kind["false at once"] for kind in kinds) + min(first["right at once"], second["false later"]) + min(second["right at once"], first["false later"])
    return independent, worst


def holm() -> dict[str, float]:
    margins = [0.5, 1, 1.9, 2, 2.1, 2.3, 2.5, 3, 4, 6, 10]
    ours = [(margin * part, margin) for margin in margins for part in (0, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99, 1, 1.01, 1.05, 1.1, 1.25, 1.5, 2, 3)]
    checks = [(true, 0.0) for true in (0, 1e-9, 0.01, 0.05, 0.1, 0.2, 0.3, 0.5, 0.8, 1, 1.5, 2, 2.24, 2.5, 3, 4)]
    every = [any_false_claim(one, other) for one, other in product(ours, checks)]
    return {"independent": max(some for some, _worst in every), "whatever_they_have_in_common": max(worst for _some, worst in every), "cases": len(every)}


def main() -> None:
    cases = [Case(pairs, shift, starts, off) for pairs, shift, starts, off in product((10, 20), (0.0, 0.02, 0.05), ("ten", "five"), (0.0, MARGIN))]
    with ProcessPoolExecutor(4) as pool:
        found = list(pool.map(studies, cases))
    rows: list[dict[str, Any]] = [{**case._asdict(), "says_right": some} for case, some in zip(cases, found)]
    save(OUT, Path(__file__), {"studies_per_row": STUDIES, "forecast_test": rows, "holm": holm()})
    for case, some in zip(cases, found):
        print(f"{case.pairs} pairs, machines differ by {100 * case.shift:.0f} points, {case.starts} starts, forecast off by {100 * case.off:.0f}:", {name: f"{100 * share:.1f}%" for name, share in some.items()})
    print(holm())
    print("four standard errors of a share near 2.5%:", round(400 * math.sqrt(0.025 * 0.975 / STUDIES), 2), "points")


if __name__ == "__main__":
    main()

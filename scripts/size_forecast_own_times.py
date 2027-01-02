"""How large must the test of the forecast be, now that its forecast is saved before the runs that test it? (step 4.41)

Question L2 of docs/order-study-rules-draft.md. `size_forecast_again.py` sized the old test, whose forecast knew the
times of the runs that it was compared with. Now every run alone keeps its own times, and each of ten sessions makes a
forecast of its own. "Right" and "wrong" need two intervals that agree: the one over the pairs and the one over the sessions. So all chance comes from which runs alone and which overlapping runs we happen to get.

Made-up studies draw their runs from the live trial's ten pairs (runs/live-trial/live/own-times.json), and the study's
own code judges them. The questions go one step further than before:

- What if the forecast is right on average, but not for every single pair?
- What if something shifts all pairs alike, so that the interval over the pairs cannot see it?

A formula works out the same sizes a second way, for the interval over the pairs alone.

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/size_forecast_own_times.py
"""
from __future__ import annotations

import json
import math
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import NormalDist, fmean, stdev
from typing import Any, NamedTuple

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from measure_search_cost import save
from order_study.measures import t_quantile
from size_forecast_again import Chance, average, chance_in, says_right
from size_forecast_test import STRICT
from study_repairs import MARGIN as CLOSE, RIGHT, UNKNOWN
from study_together import Gap

COMBINATIONS, REPORT = ROOT / "runs/live-trial/live/own-times.json", ROOT / "runs/live-trial/live/report.json"
OUT = ROOT / "runs/order-study-sizing/forecast-own-times.json"
STUDIES, AT_ONCE, SEED = 10_000, 1000, 441
AGREED, SESSIONS = (1000, 1200), 10  # overlapping runs and runs alone, over all pairs
BUDGETS = ((400, 480), (600, 720), AGREED, (2000, 2400))
PAIRS = (8, 10, 12, 15, 20)
GAPS = (0.0, 0.03, 0.06, 0.10)  # how many more overlapping runs go wrong than foretold, on average over the pairs
SPREADS = (0.0, 0.05, 0.10, 0.15)  # how far single pairs are off around this average (standard deviation)
SHIFT = 0.05  # a shift that all pairs share (standard deviation)
NEVER, ONCE, EACH = "no shift", "one shift for the whole study", "a new shift in every session"


class Size(NamedTuple):
    pairs: int
    runs: int  # overlapping ones per pair
    sets: int  # runs alone of each agent
    sessions: int = SESSIONS


class Case(NamedTuple):
    size: Size
    gap: float = 0.0
    spread: float = 0.0
    shift: str = NEVER


def in_sessions(number: int, sessions: int) -> int:
    """Round up, so that every session gets equally many."""
    return sessions * math.ceil(number / sessions)


def shared(pairs: int, runs: int, alone: int, sessions: int = SESSIONS) -> Size:
    """As the draft of 30 December shared them. The study now deals them out exactly (`plan_of_sessions`), so these sizes are at most a little too large."""
    return Size(pairs, in_sessions(math.ceil(runs / pairs), sessions), in_sessions(math.ceil(alone / (2 * pairs)), sessions), sessions)


def combinations() -> np.ndarray:
    """For each pair of the trial: which of the 8 x 8 combinations of its runs alone go wrong."""
    return np.array([[list(map(int, row)) for row in pair["wrong"]] for pair in json.loads(COMBINATIONS.read_text(encoding="utf-8"))["pairs"]], dtype=np.float32)


# --- Made-up studies


def off_by(chances: np.ndarray, gap: float, spread: float) -> tuple[float, float]:
    """What to add to the pairs' chances, and how much to scatter it, so that they really are off by `gap` on average with this spread.

    No chance can leave 0 to 1. Without this correction, pairs near an end would be off by less than we say.
    """
    if not spread:
        assert chances.max() + gap <= 1
        return gap, 0.0
    normal = np.array([NormalDist().inv_cdf((n + 0.5) / 400) for n in range(400)])

    def differences(add: float, scatter: float) -> np.ndarray:
        return np.clip(chances[:, None] + add + scatter * normal, 0, 1) - chances[:, None]  # type: ignore[no-any-return]

    def middle(rises: Any, low: float, high: float) -> float:
        for _ in range(50):
            low, high = ((low + high) / 2, high) if rises((low + high) / 2) < 0 else (low, (low + high) / 2)
        return (low + high) / 2

    def add_for(scatter: float) -> float:
        return middle(lambda add: differences(add, scatter).mean() - gap, -2, 2)

    scatter = middle(lambda some: differences(add_for(some), some).std() - spread, 0, 1)
    return add_for(scatter), scatter


def made_up_studies(wrong: np.ndarray, case: Case, number: int, rng: np.random.Generator, pick: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """For every study, pair and session: the share of errors in the overlapping runs, and the forecast that was saved before."""
    pairs, runs, sets, sessions = case.size
    each, alone = runs // sessions, sets // sessions
    pick = rng.integers(len(wrong), size=(number, pairs)) if pick is None else np.tile(pick, (number, 1))
    first, second = (rng.multinomial(alone, [1 / size] * size, size=(number, pairs, sessions)).astype(np.float32) for size in wrong.shape[1:])
    foretold = np.einsum("npsa,npab,npsb->nps", first, wrong[pick], second, optimize=True) / alone**2
    chances = wrong.mean(axis=(1, 2), dtype=float)
    add, scatter = off_by(chances, case.gap, case.spread)
    truth = np.clip(chances[pick] + add + scatter * rng.standard_normal((number, pairs)), 0, 1)
    shift = SHIFT * rng.standard_normal((number, 1, 1 if case.shift == ONCE else sessions)) if case.shift != NEVER else 0.0
    return rng.binomial(each, np.clip(truth[:, :, None] + shift, 0, 1), size=(number, pairs, sessions)) / each, foretold


def tested_over(gaps: np.ndarray, foretold: np.ndarray) -> list[Gap]:
    """The study's own test for each made-up study. The second axis holds what is compared: pairs, or sessions."""
    errors = gaps.std(axis=1, ddof=1) / math.sqrt(gaps.shape[1])
    return [Gap(float(value), float(error), gaps.shape[1], float(one)) for value, error, one in zip(gaps.mean(axis=1), errors, foretold)]


def judge(seen: np.ndarray, foretold: np.ndarray) -> Counter[str]:
    gaps, average_forecast = seen - foretold, foretold.mean(axis=(1, 2))
    by_pairs, by_sessions, said = tested_over(gaps.mean(axis=2), average_forecast), tested_over(gaps.mean(axis=1), average_forecast), Counter[str]()
    for pairs, sessions in zip(by_pairs, by_sessions):
        alone, other = pairs.verdict(0.95), sessions.verdict(0.95)
        said[f"says_{(alone if alone == other else UNKNOWN).replace(' ', '_')}"] += 1
        said["says_right_if_the_other_test_shows_nothing"] += pairs.is_close(STRICT) and sessions.is_close(STRICT)
        said["says_right_over_the_pairs_alone"] += alone == RIGHT
    return said


def by_drawing(case: Case) -> dict[str, float]:
    wrong, rng, said = combinations(), np.random.default_rng([SEED, *json.dumps(case).encode()]), Counter[str]()
    for _ in range(STUDIES // AT_ONCE):
        said += judge(*made_up_studies(wrong, case, AT_ONCE, rng))
    return {what: said[what] / STUDIES for what in ("says_right", "says_wrong", "says_cannot_tell", "says_right_if_the_other_test_shows_nothing", "says_right_over_the_pairs_alone")}


# --- The same with a formula


def chance_in_the_trial() -> Chance:
    """An overlapping run is one more draw of a run alone of either agent. So `run` is the same as `alone` and `both` together."""
    return average([chance_in([[frozenset({0} if cell else ()) for cell in row] for row in pair], 1) for pair in combinations()])


def spread_by_chance(chance: Chance, size: Size) -> float:
    """How far one pair's gap is from its true value (standard deviation). Only runs alone of the same session are combined."""
    return math.sqrt(chance.run / size.runs + chance.alone / size.sets + chance.both * size.sessions / size.sets**2)


def by_formula(chance: Chance, case: Case) -> dict[str, float]:
    error = math.hypot(spread_by_chance(chance, case.size), case.spread) / math.sqrt(case.size.pairs)
    return {"margin_95": t_quantile(0.975, case.size.pairs - 1) * error, "says_right": says_right(error, case.size.pairs, 0.95, case.gap)}


# --- How far were the pairs of the trial off?


def what_the_trial_shows(chance: Chance) -> dict[str, Any]:
    """Its five fresh runs alone of each agent with their own times, against its 24 overlapping runs."""
    wrong, record, pairs = combinations(), json.loads(COMBINATIONS.read_text(encoding="utf-8")), json.loads(REPORT.read_text(encoding="utf-8"))["pairs"]
    fresh, (runs,) = record["fresh_sets"], {pair["runs"] for pair in pairs}
    foretold = [float(some[:fresh, :fresh].mean(dtype=float)) for some in wrong]
    gaps = [pair["errors"] / runs - one for pair, one in zip(pairs, foretold, strict=True)]
    size, found = Size(len(pairs), runs, fresh, 1), Gap(fmean(gaps), stdev(gaps) / math.sqrt(len(gaps)), len(gaps), fmean(foretold))
    by_chance, trials = spread_by_chance(chance, size), {}
    for spread in (0.0, 0.05, 0.10, 0.15, 0.20):
        seen, said = made_up_studies(wrong, Case(size, spread=spread), STUDIES, np.random.default_rng([SEED, round(100 * spread)]), np.arange(len(pairs)))
        spreads = (seen - said).mean(axis=2).std(axis=1, ddof=1)
        trials[f"{100 * spread:.0f}"] = {"at_least_this_spread": float((spreads >= stdev(gaps)).mean()), "at_most_this_spread": float((spreads <= stdev(gaps)).mean())}
    return {
        "foretold": found.foretold, "gap": found.value, "interval_95": list(found.interval(0.95)), "verdict": found.verdict(0.95), "gaps": gaps, "average_distance_per_pair": fmean(map(abs, gaps)),
        "spread_seen": stdev(gaps), "spread_by_chance": by_chance, "best_guess_how_far_single_pairs_are_off": math.sqrt(max(0.0, stdev(gaps) ** 2 - by_chance**2)),
        "made_up_trials_if_single_pairs_are_off_by": trials,
    }


def cases() -> dict[str, list[Case]]:
    agreed = [shared(pairs, *AGREED) for pairs in PAIRS]
    return {
        "agreed size": [Case(size, gap, spread) for size in agreed for spread in SPREADS for gap in GAPS],
        "something shifts all pairs": [Case(size, gap, 0.05, shift) for size in agreed if size.pairs in (10, 20) for shift in (NEVER, ONCE, EACH) for gap in GAPS],
        "other sizes": [Case(shared(pairs, *budget), gap, spread) for budget in BUDGETS for pairs in (8, 10, 20) for spread in SPREADS for gap in (0.0, 0.10)],
    }


def main() -> None:
    chance, groups = chance_in_the_trial(), cases()
    every = list(dict.fromkeys(case for some in groups.values() for case in some))
    with ProcessPoolExecutor(5) as pool:
        drawn = dict(zip(every, pool.map(by_drawing, every)))
    results = {
        "counts_as_right_within": CLOSE, "made_up_studies_per_case": STUDIES, "shared_shift": SHIFT, "chance_in_the_trial": chance._asdict(), "the_trial": what_the_trial_shows(chance),
        "cases": {name: [{**case.size._asdict(), "off_by": case.gap, "single_pairs_off_by": case.spread, "shift": case.shift, **drawn[case], "formula": by_formula(chance, case) if case.shift == NEVER else None} for case in some] for name, some in groups.items()},
    }
    save(OUT, Path(__file__), results)
    print(json.dumps({"chance": results["chance_in_the_trial"], **results["the_trial"]}, indent=1))  # type: ignore[dict-item]
    for name, some in results["cases"].items():  # type: ignore[attr-defined]
        for row in some:
            print(f"{name:27} {row['pairs']:2} pairs {row['runs']:3} runs {row['sets']:3} sets  off {row['off_by']:.2f} single {row['single_pairs_off_by']:.2f} {row['shift']:29}", *(f"{what[5:]} {100 * row[what]:.1f}%" for what in row if what.startswith("says_")), f"formula {100 * row['formula']['says_right']:.1f}% ±{100 * row['formula']['margin_95']:.1f}" if row["formula"] else "")


if __name__ == "__main__":
    main()

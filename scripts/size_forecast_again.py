"""How large must the test of the forecast be, now that a live trial has shown how much chance there is?

`size_forecast_test.py` sized question L2 of docs/order-study-rules-draft.md with the pilots. There, both agents of a run
always used the same reply set, and there were only three sets. The live trial (step 4.39) has every combination of its
runs alone, so chance can be split into its sources:

- a real run goes wrong or not, although its times are known,
- the few runs alone of either agent are lucky or unlucky, and the forecast with them.

The sizes are worked out in two ways: with a formula, and with made-up studies that draw from the trial's own runs.

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/size_forecast_again.py
"""
from __future__ import annotations

import json
import math
import random
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import NormalDist, fmean, stdev, variance
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from measure_search_cost import save
from order_study.measures import t_quantile
from size_forecast_test import CLOSE, PILOTS, STRICT, forecasts

TRIAL = ROOT / "runs/live-trial/live/combinations.json"
OUT = ROOT / "runs/order-study-sizing/forecast-again.json"
SEED = "forecast-again"
PAIRS = (8, 10, 12, 15, 20)
STUDIES = 4000  # made-up ones per size
GAPS = (0.0, 0.03, 0.06)  # how far the forecast may really be off
Cells = list[list[frozenset[int]]]  # cells[a][b]: the real runs with whose times the runs alone a and b go wrong


class Chance(NamedTuple):
    """Variances. `run`: one real run whose times are known. `alone`: one run alone of either agent, added up. `both`: what only the combination adds."""

    run: float
    alone: float
    both: float

    def of_the_gap(self, runs: int, sets: int) -> float:
        """Of one pair's share of errors in its real runs minus its forecast.

        With fewer than about 20 real runs this is a little too low, because lucky runs alone matter more at some times than at others.
        """
        return self.run / runs + self.alone / sets + self.both / sets**2


class Size(NamedTuple):
    pairs: int
    runs: int  # of both agents together, per pair
    sets: int  # runs alone of each agent


def chance_in(cells: Cells, runs: int) -> Chance:
    """Without bias, however few sets there are. A single pair can come out below 0, so only averages over pairs mean something."""
    rows, columns = len(cells), len(cells[0])
    shares = [[len(cell) / runs for cell in row] for row in cells]
    mean, by_row, by_column = fmean(map(fmean, shares)), [fmean(row) for row in shares], [fmean(column) for column in zip(*shares)]
    both = sum((shares[a][b] - by_row[a] - by_column[b] + mean) ** 2 for a in range(rows) for b in range(columns)) / ((rows - 1) * (columns - 1))
    alone = variance(by_row) - both / columns + variance(by_column) - both / rows
    run = 0.0
    for number in range(runs):
        wrong = [[number in cell for cell in row] for row in cells]
        total, one = sum(map(sum, wrong)), sum(sum(row) ** 2 for row in wrong)
        other = sum(sum(column) ** 2 for column in zip(*wrong))
        twice = (total**2 - one - other + total) / (rows * columns * (rows - 1) * (columns - 1))  # two combinations that share no run
        run += total / (rows * columns) - twice
    return Chance(run / runs, alone, both)


def average(chances: list[Chance]) -> Chance:
    return Chance(*(fmean(values) for values in zip(*chances)))


def chance_in_the_pilots() -> Chance:
    """As in size_forecast_test.py: the times count as chance of the run, and nothing is known about combinations."""
    some = forecasts(PILOTS)
    between = fmean(variance(sets) for sets in some)
    return Chance(fmean(fmean(p * (1 - p) for p in sets) for sets in some) + between, between, 0.0)


def says_right(error: float, pairs: int, level: float, gap: float = 0.0) -> float:
    """How often the whole interval is close to 0 if the forecast is off by `gap`. Without a gap this is `recognised` of size_forecast_test.py."""
    free, quantile, normal = pairs - 1, t_quantile((1 + level) / 2, pairs - 1), NormalDist()
    steps, top, found = 20_000, free + 15 * math.sqrt(2 * free), 0.0
    for step in range(steps):
        square = top * (step + 0.5) / steps
        density = math.exp((free / 2 - 1) * math.log(square) - square / 2 - free / 2 * math.log(2) - math.lgamma(free / 2))
        room = CLOSE / error - quantile * math.sqrt(square / free)
        found += density * (normal.cdf(room - gap / error) - normal.cdf(-room - gap / error)) * top / steps if room > 0 else 0.0
    return found


def by_formula(chance: Chance, size: Size) -> dict[str, float]:
    error = math.sqrt(chance.of_the_gap(size.runs, size.sets) / size.pairs)
    return {
        "margin_95": t_quantile(0.975, size.pairs - 1) * error, "says_right_if_it_is_right": says_right(error, size.pairs, 0.95),
        "says_so_if_the_other_test_shows_nothing": says_right(error, size.pairs, STRICT),
        **{f"says_right_if_it_is_off_by_{100 * gap:.0f}_points": says_right(error, size.pairs, 0.95, gap) for gap in GAPS if gap},
    }


class Trial(NamedTuple):
    cells: list[Cells]
    runs: int
    went_wrong: list[int]
    fresh: int


def trial() -> Trial:
    record = json.loads(TRIAL.read_text(encoding="utf-8"))
    cells = [[[frozenset(map(int, cell.split())) for cell in row] for row in pair["wrong"]] for pair in record["pairs"]]
    (runs,) = {pair["runs"] for pair in record["pairs"]}
    return Trial(cells, runs, [len(pair["went_wrong"]) for pair in record["pairs"]], record["fresh_sets"])


def made_up_study(cells: list[Cells], runs: int, size: Size, rng: random.Random) -> list[float]:
    """The gaps of a study whose forecast is exactly right: its agents and times are drawn from those of the trial."""
    gaps = []
    for _ in range(size.pairs):
        pair = rng.choice(cells)
        rows, columns, times = range(len(pair)), range(len(pair[0])), rng.choices(range(runs), k=size.runs)
        one, other = Counter(rng.choices(rows, k=size.sets)), Counter(rng.choices(columns, k=size.sets))
        seen = sum(number in pair[rng.choice(rows)][rng.choice(columns)] for number in times)
        often = Counter(times)
        foretold = sum(a * b * sum(often[number] for number in pair[x][y]) for x, a in one.items() for y, b in other.items())
        gaps.append(seen / size.runs - foretold / (size.runs * size.sets**2))
    return gaps


def by_drawing(size: Size) -> dict[str, float]:
    found, rng = trial(), random.Random(f"{SEED}/{size}")
    quantiles = {level: t_quantile((1 + level) / 2, size.pairs - 1) / math.sqrt(size.pairs) for level in (0.95, STRICT)}
    right, wrong = Counter[float](), 0
    for _ in range(STUDIES):
        gaps = made_up_study(found.cells, found.runs, size, rng)
        middle, spread = fmean(gaps), stdev(gaps)
        for level, quantile in quantiles.items():
            right[level] += abs(middle) + quantile * spread < CLOSE
        wrong += abs(middle) > CLOSE and abs(middle) > quantiles[0.95] * spread
    return {"says_right_if_it_is_right": right[0.95] / STUDIES, "says_so_if_the_other_test_shows_nothing": right[STRICT] / STUDIES, "says_wrong_if_it_is_right": wrong / STUDIES}


def shared(pairs: int, runs: int, alone: int) -> Size:
    """All runs together and all runs alone of a study, shared evenly among its pairs."""
    return Size(pairs, math.ceil(runs / pairs), math.ceil(alone / (2 * pairs)))


def what_the_trial_shows(found: Trial) -> dict[str, Any]:
    fresh = [[row[: found.fresh] for row in cells[: found.fresh]] for cells in found.cells]
    chance = average([chance_in(cells, found.runs) for cells in fresh])
    gaps = [wrong / found.runs - fmean(len(cell) / found.runs for row in cells for cell in row) for wrong, cells in zip(found.went_wrong, fresh)]
    expected = chance.of_the_gap(found.runs, found.fresh)
    away = abs(fmean(gaps)) / math.sqrt(expected / len(gaps))
    return {
        "chance": chance._asdict(), "gaps": gaps, "spread_seen": stdev(gaps), "spread_if_the_forecast_is_right": math.sqrt(expected),
        "chance_of_such_a_gap_if_the_forecast_is_right": 2 * NormalDist().cdf(-away),
        "share_from_the_runs_alone": 1 - chance.run / found.runs / expected, "spread_expected_from_the_pilots": math.sqrt(chance_in_the_pilots().of_the_gap(found.runs, found.fresh)),
        "chance_in_all_eight_sets": average([chance_in(cells, found.runs) for cells in found.cells])._asdict(),
    }


def main() -> None:
    found = trial()
    shown = what_the_trial_shows(found)
    cases = {"trial": Chance(**shown["chance"]), "pilots": chance_in_the_pilots()}
    sizes = {
        "as in the draft": [Size(pairs, math.ceil(600 / pairs), 10) for pairs in PAIRS],
        **{f"{runs} runs, {alone} alone, both shared": [shared(pairs, runs, alone) for pairs in PAIRS] for runs, alone in ((600, 400), (600, 600), (600, 800), (900, 800))},
        "the trial": [Size(10, 24, 5)],
        "the trial with more runs alone": [Size(10, 24, sets) for sets in (15, 20, 30, 40)],
    }
    flat = list(dict.fromkeys(size for some in sizes.values() for size in some))
    with ProcessPoolExecutor(5) as pool:
        drawn = dict(zip(flat, pool.map(by_drawing, flat)))
    results = {
        "counts_as_right_within": CLOSE, "the_trial": shown, "chance_in_the_pilots": cases["pilots"]._asdict(), "made_up_studies_per_size": STUDIES,
        "sizes": {name: [{**size._asdict(), **{case: by_formula(chance, size) for case, chance in cases.items()}, "drawn": drawn[size]} for size in some] for name, some in sizes.items()},
    }
    save(OUT, Path(__file__), results)
    print(json.dumps(shown, indent=1))
    for name, some in results["sizes"].items():  # type: ignore[attr-defined]
        for row in some:
            print(f"{name:34}", row["pairs"], row["runs"], row["sets"], *(f"{case} {100 * row[case]['says_right_if_it_is_right']:.0f}/{100 * row[case]['says_so_if_the_other_test_shows_nothing']:.0f}%" for case in ("trial", "drawn", "pilots")),
                  *(f"off {gap}: {100 * row['trial'][f'says_right_if_it_is_off_by_{gap}_points']:.0f}%" for gap in (3, 6)), f"±{100 * row['trial']['margin_95']:.1f}", f"wrongly wrong {100 * row['drawn']['says_wrong_if_it_is_right']:.1f}%")


if __name__ == "__main__":
    main()

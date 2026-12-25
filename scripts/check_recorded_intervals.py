"""Do the 95% intervals of the recorded runs hold what they promise? (step 4.35, docs/recorded-runs.md)

The intervals leave out one template of WorkBench at a time (jackknife). Errors are rare and sit in few templates,
so such an interval can be too narrow. Here we know the truth: we take the templates of WorkBench as the whole world,
draw as many of them at random with replacement, compute the interval again, and see whether it holds the world's
own number. That is repeated for many draws. All models get the same draw, because they did the same tasks.

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/check_recorded_intervals.py runs/recorded-runs
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
import time
import warnings
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from pathlib import Path
from statistics import fmean
from typing import Any, NamedTuple

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from measure_original_tasks import WORKERS
from measure_search_cost import save
from order_study.databases import database
from order_study.measures import t_quantile
from study_orders import MEASURED
import study_recorded_runs as study
from study_recorded_runs import SEED, TIMED_RUNS, WORKBENCH, Runs, Sums, add_pair, count_pairs, everything, mean_of, take, with_interval

SAMPLES = 2000
NOTHING = 1e-12  # a smaller share is a rounding error. The smallest real one is one error in 200 runs of 200,000 pairs
MEASURES = {name: study.MEASURES[name] for name in ("order_can_matter", "no_turn_explains_it", "at_risk", "chance", "news", "upper_bound", f"chance_at_risk, {MEASURED}")}  # what is added up, per what
SUMS = sorted({what for both in MEASURES.values() for what in both})

Cells = dict[tuple[str, str], dict[str, float]]  # sums over the pairs of tasks between two templates, or inside one


class Recorder:
    """Takes the place of `Sums` and keeps the sums of every two templates apart."""

    def __init__(self) -> None:
        self.cells: Cells = defaultdict(lambda: defaultdict(float))

    def add(self, pair: tuple[str, str], what: str, value: float) -> None:
        if value and what in SUMS:
            self.cells[min(pair), max(pair)][what] += value


def cells_of_all_models(runs: Runs, rows: dict[tuple[str, str, str], Any]) -> dict[str, Cells]:
    source = database("workbench")
    recorders: dict[str, Any] = defaultdict(Recorder)
    tasks = [task for task in source.says if ("workbench", task) in runs.of]
    for pair in combinations(tasks, 2):
        if frozenset(pair) not in source.same_job:
            add_pair(recorders, runs, source, pair, rows.get(("workbench", *pair), {}))
    return {model: {pair: dict(cell) for pair, cell in recorder.cells.items()} for model, recorder in sorted(recorders.items())}


# --- A world of templates


def between(cells: Cells, one: str, other: str, what: str) -> float:
    """The sum over all pairs of different tasks, one from each. A template that is drawn twice meets itself as a second copy."""
    return (2 if one == other else 1) * inside(cells, one, other, what)


def inside(cells: Cells, one: str, other: str, what: str) -> float:
    return cells.get((min(one, other), max(one, other)), {}).get(what, 0.0)


def truth(cells: Cells, templates: list[str], what: str) -> float:
    """The sum on average, if as many templates are drawn as there are, each time any of them."""
    number = len(templates)
    met = sum(between(cells, one, other, what) for one in templates for other in templates) / number**2
    return number * (number - 1) / 2 * met + sum(inside(cells, one, one, what) for one in templates)


def sums_of(cells: Cells, drawn: list[str], which: Iterable[str]) -> Sums:
    """The same sums as in the study, for the drawn templates. Their places serve as names, because one can be drawn twice."""
    sums = Sums(str(place) for place in range(len(drawn)))
    for place, one in enumerate(drawn):
        for later in range(place, len(drawn)):
            cell = cells.get((min(one, drawn[later]), max(one, drawn[later])))
            if cell:
                twice = 2 if later > place and one == drawn[later] else 1
                for what in which:
                    if value := cell.get(what):
                        sums.add((str(place), str(later)), what, twice * value)
    return sums


def on_a_log_scale(estimate: Callable[[str], float | None], groups: list[str]) -> list[float] | None:
    """The same jackknife for the logarithm. Its upper end is farther away than the lower one, and it never reaches 0."""
    value, without = estimate(""), [estimate(group) for group in groups]
    if value is None or any(one is None or one < NOTHING for one in (value, *without)):
        return None
    logs, number = [math.log(one) for one in without if one], len(groups)
    middle = fmean(logs)
    wide = t_quantile(0.975, number - 1) * math.sqrt((number - 1) / number * sum((one - middle) ** 2 for one in logs))
    return [value * math.exp(-wide), min(1.0, value * math.exp(wide))]


def holds(interval: Sequence[float] | None, true: float) -> bool:
    return interval is not None and interval[0] - 1e-12 <= true <= interval[1] + 1e-12


class WorldJob(NamedTuple):
    cells: dict[str, Cells]  # by model
    templates: list[str]
    first: int
    last: int


class Tables:
    """The cells of all models as arrays, because thousands of worlds take too long with `Sums`. The tests compare both."""

    def __init__(self, cells: dict[str, Cells], templates: list[str]) -> None:
        self.between = np.array([[[[between(some, one, other, what) for other in templates] for one in templates] for what in SUMS] for some in cells.values()])
        self.inside = np.array([[[inside(some, one, one, what) for one in templates] for what in SUMS] for some in cells.values()])

    def drawn(self, places: list[int]) -> tuple[np.ndarray, np.ndarray]:
        """For each model, all `SUMS` over all pairs of tasks, and over the pairs with a task of each drawn template."""
        grid = self.between[:, :, places][:, :, :, places]
        here = np.arange(len(places))
        grid[:, :, here, here] = self.inside[:, :, places]
        of = grid.sum(axis=3)
        return (of.sum(axis=2) + self.inside[:, :, places].sum(axis=2)) / 2, of


def ends(value: float, without: np.ndarray) -> dict[str, tuple[float, float] | None]:
    """The two kinds of intervals, as `with_interval` and `on_a_log_scale` give them."""
    number = len(without)

    def wide(values: np.ndarray) -> float:
        return t_quantile(0.975, number - 1) * math.sqrt((number - 1) / number * float(((values - values.mean()) ** 2).sum()))

    if math.isnan(value) or np.isnan(without).any():
        return {"usual": None, "log": None}
    usual = (max(0.0, value - wide(without)), min(1.0, value + wide(without)))
    if value < NOTHING or (without < NOTHING).any():
        return {"usual": usual, "log": None}
    far = wide(np.log(without))
    return {"usual": usual, "log": (value * math.exp(-far), min(1.0, value * math.exp(far)))}


def average(shares: np.ndarray) -> np.ndarray:
    """Of the models that have such pairs, as in `mean_of`."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # no model has any
        return np.nanmean(shares, axis=0)


def worlds(job: WorldJob) -> Counter[str]:
    """How often each kind of interval holds the truth, for the average of the models and, added up, for the single ones."""
    held: Counter[str] = Counter()
    tables = Tables(job.cells, job.templates)
    whats, pers = ([SUMS.index(both[side]) for both in MEASURES.values()] for side in (0, 1))
    true = np.array([[truth(cells, job.templates, what) / truth(cells, job.templates, per) for what, per in MEASURES.values()] for cells in job.cells.values()])
    for world in range(job.first, job.last):
        rng = random.Random(f"{SEED}/world/{world}")
        every, of = tables.drawn([job.templates.index(rng.choice(job.templates)) for _ in job.templates])
        rest = every[:, :, None] - of
        with np.errstate(divide="ignore", invalid="ignore"):
            values = np.where(every[:, pers] > 1e-9, every[:, whats] / every[:, pers], np.nan)
            without = np.where(rest[:, pers] > 1e-9, rest[:, whats] / rest[:, pers], np.nan)
        for n, measure in enumerate(MEASURES):
            cases = [("average", float(average(values[:, n])), average(without[:, n]), float(true[:, n].mean()))]
            cases += [("single", float(values[model, n]), without[model, n], float(true[model, n])) for model in range(len(true))]
            for label, value, some, right in cases:
                found = ends(value, some)
                for kind, interval in found.items():
                    held[f"{label}/{measure}/{kind}"] += holds(interval, right)
                held[f"{label}/{measure}/usual, truth above"] += found["usual"] is not None and right > found["usual"][1]
    return held


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path)
    parser.add_argument("--samples", type=int, default=SAMPLES)
    parser.add_argument("--workers", type=int, default=WORKERS)
    parser.add_argument("--cells", type=Path, help="keep the sums of every two templates here, and use them again")
    args = parser.parse_args()
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")
    started = time.time()

    def say(what: str) -> None:
        print(f"{time.time() - started:6.0f} s  {what}", flush=True)

    if args.cells and args.cells.exists():
        cells = {model: {(a, b): cell for a, b, cell in rows} for model, rows in json.loads(args.cells.read_text()).items()}
    else:
        with ProcessPoolExecutor(args.workers) as pool:
            runs, _counts = everything(pool, [WORKBENCH])
        with ProcessPoolExecutor(args.workers, initializer=take, initargs=(runs,)) as pool:
            counted = count_pairs(pool, runs, TIMED_RUNS, say)
        cells = cells_of_all_models(runs, counted.rows)
        if args.cells:
            args.cells.write_text(json.dumps({model: [[*pair, cell] for pair, cell in some.items()] for model, some in cells.items()}))
    templates = sorted({template for some in cells.values() for pair in some for template in pair})
    places = [str(place) for place in range(len(templates))]
    tables = [sums_of(some, templates, SUMS) for some in cells.values()]
    found = {
        measure: {**with_interval(mean_of(tables, *both), places), "interval_95_on_a_log_scale": on_a_log_scale(mean_of(tables, *both), places)}
        for measure, both in MEASURES.items()
    }
    official = json.loads((ROOT / "runs/recorded-runs/report.json").read_text())["databases"]["workbench"]["mean_of_the_models"]
    for measure, one in found.items():
        if not math.isclose(one["value"], official[measure]["value"], rel_tol=1e-9):
            raise SystemExit(f"{measure} is {one['value']}, but {official[measure]['value']} in the report")
    say("the sums agree with the report")
    step = max(1, args.samples // (4 * args.workers))
    held: Counter[str] = Counter()
    with ProcessPoolExecutor(args.workers) as pool:
        for part in pool.map(worlds, [WorldJob(cells, templates, first, min(first + step, args.samples)) for first in range(0, args.samples, step)]):
            held.update(part)
    save(args.out / "intervals.json", Path(__file__), {
        "samples": args.samples, "models": len(cells), "templates": len(templates), "mean_of_the_models": found,
        "share_of_intervals_that_hold_the_truth": {what: number / args.samples / (len(cells) if what.startswith("single") else 1) for what, number in sorted(held.items())},
    })
    say("done")


if __name__ == "__main__":
    main()

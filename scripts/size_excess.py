"""How sure will the excess be, and how many turns does it need? (question L1b in docs/order-study-rules-draft.md)

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/size_excess.py count FOLDER model [model ...]    10 to 15 minutes per model
    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/size_excess.py size FOLDER                       10 minutes

`count` takes what WorkBench publishes about single models and follows every pair of tasks in all three orders: overlapping, and both
turns. Nothing is asked. This MEASURES how often an order has news, and how all others end. `size` then repeats the study many times on
these counts, with other templates each time or with these ones. How often agents go wrong AFTER news is ASSUMED, because nobody knows it
before the study. Both intervals are those of scripts/study_excess.py. Left out here: the runs alone are a sample, too, and those intervals count that in.
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache, partial
from itertools import combinations, product
from pathlib import Path
from statistics import NormalDist, fmean, median
from typing import Any, NamedTuple

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from measure_search_cost import save
from order_study.databases import database
from order_study.measures import t_quantile
from study_after_news import groups_of, judge_of, timing_of
from study_orders import Unaware, share_a_written_record, who_acts
from study_recorded_runs import WORKBENCH, group_of, read_model

OUT = ROOT / "runs/order-study-sizing/excess.json"
TIMINGS, SEED, WORLDS = 10, "size excess", 2000
PER_ORDER = 2.3  # requests until an agent has finished after news: about 2,700 for 1,200 turns in the cost table of the draft rules
SECONDS = 4.4  # of Qwen3.5-35B-A3B for a request, docs/kaggle-trial-protocol.md
RIGHT, EVERY = "both_right", "every_run"
NEWS, WRONG, FINE = "n", "1", "0"  # how an order ends, as far as the runs alone tell


# --- What the published runs say


def look(model: str) -> dict[str, Any]:
    """For every two templates: how many pairs of tasks they have, and how many runs have which three ends (overlapping, first turn, second turn)."""
    source = database("workbench")
    fates, kept = read_model((WORKBENCH, model))
    runs = {task: (kept[name, task, trial].run, bool(done)) for name, task, _wording, trial, done, _variant in fates if (name, task, trial) in kept}
    cells: dict[str, Counter[str]] = defaultdict(Counter)
    for pair in combinations([task for task in source.tasks if task in runs], 2):
        if frozenset(pair) in source.same_job:
            continue
        (one, first), (other, second) = runs[pair[0]], runs[pair[1]]
        cell, who = cells["/".join(sorted(groups_of(source, pair)))], "right" if first and second else "failed"
        cell[who] += 1
        if not share_a_written_record(one, other):
            continue  # all three orders end the same
        orders = Unaware(source, one, other, every_order=False)

        def end(way: tuple[int, ...], orders: Unaware = orders) -> str | None:
            state = orders.start
            for agent in way:
                state = orders.moves[state][agent].after
                if not orders.is_settled(state):
                    return None
            return orders.ends[state]

        turns = [end(tuple(agent for agent in order for _call in (one, other)[agent].calls)) for order in ((0, 1), (1, 0))]
        ways = Counter(end(way) for way in (who_acts((one, other), timing_of(SEED, source, pair, n)) for n in range(TIMINGS)))
        judge = lru_cache(partial(judge_of, source, pair))
        for result, number in ways.items():
            three = (result, *turns)
            if len(set(three)) > 1 or result is None:
                ends = [NEWS if some is None else FINE if judge()(some, [], [], {}) else WRONG for some in three]
                cell[f"{who} {''.join(ends)}"] += number / TIMINGS  # type: ignore[assignment]
    return {
        "model": model, "tasks": len(runs), "done_alone": sum(done for _run, done in runs.values()), "templates": sorted({group_of(source, task) for task in source.tasks}),
        "cells": {pair: dict(cell) for pair, cell in sorted(cells.items())},
    }


# --- One study after the other


CATEGORIES = ["".join(ends) for ends in product((NEWS, WRONG, FINE), repeat=3)]
OPEN = [ends for ends in CATEGORIES if NEWS in ends]
WEIGHTS = np.array([1.0, -0.5, -0.5])


class After(NamedTuple):
    """What we assume about agents that were told something new."""

    name: str
    overlapping: float  # so often the run ends wrong
    in_turn: float
    alike: float  # in this share of the draws, all three orders have the same luck
    still_failing: float = 0.85  # an agent that failed alone fails after the news, too, in all orders


ASSUMED = (
    After("rarely, and the same in turn", 0.02, 0.02, 0.0), After("rarely, and half as often in turn", 0.02, 0.01, 0.0), After("sometimes, and the same in turn", 0.10, 0.10, 0.3),
    After("sometimes, and half as often in turn", 0.10, 0.05, 0.3), After("sometimes, but twice as often in turn", 0.05, 0.10, 0.3), After("often, and less often in turn", 0.30, 0.20, 0.3),
)


class Design(NamedTuple):
    """How many combinations go on. 1,000 overlapping runs with news exist anyway, for L1a, and their turns can go on, too: the same agents in all three orders.
    Or other combinations are drawn for the turns."""

    paired: int  # overlapping runs with news whose turns go on, too
    only_in_turn: int  # combinations with news in a turn, but not when overlapping
    failed: int  # combinations with news in which an agent failed alone, in all orders
    apart: int = 0  # combinations with news in a turn, drawn by themselves. Then the first two numbers are 0


EXIST = 1000  # overlapping runs with news, for L1a


class Model:
    """The counts of one model as tables over two templates."""

    def __init__(self, counted: dict[str, Any]) -> None:
        self.name, templates = counted["model"], counted["templates"]
        place, size = {template: n for n, template in enumerate(templates)}, len(templates)
        self.pairs = {population: np.zeros((size, size)) for population in (RIGHT, EVERY)}
        self.ends = np.zeros((2, len(CATEGORIES), size, size))
        for pair, cell in counted["cells"].items():
            one, other = sorted(place[template] for template in pair.split("/"))
            self.pairs[RIGHT][one, other] += cell.get("right", 0)
            self.pairs[EVERY][one, other] += cell.get("right", 0) + cell.get("failed", 0)
            for n, category in enumerate(CATEGORIES):
                for who, name in enumerate(("right", "failed")):
                    self.ends[who, n, one, other] += cell.get(f"{name} {category}", 0.0)

    def share(self, population: str, order: int) -> float:
        """How often this order has news."""
        some = self.ends[: 1 if population == RIGHT else 2]
        return float(sum(some[:, n].sum() for n, ends in enumerate(CATEGORIES) if ends[order] == NEWS) / self.pairs[population].sum())


    def order_can_matter(self, population: str) -> float:
        """The share of runs in which some order has news or ends in other records than another one. All others add nothing to damage or excess."""
        return float(self.ends[: 1 if population == RIGHT else 2].sum() / self.pairs[population].sum())


SETTLED = np.array([[end == WRONG for end in ends] for ends in CATEGORIES]) @ WEIGHTS  # what the runs alone say about each kind
IS_OPEN = np.array([[end == NEWS for end in ends] for ends in CATEGORIES])


class Drawn(NamedTuple):
    number: int
    who: int  # 0: both agents did their task alone, 1: one of them did not
    kinds: np.ndarray  # which ends belong to it
    orders: np.ndarray  # which of the three orders it stands for


def strata(design: Design) -> list[Drawn]:
    all_orders, overlapping, in_turn = np.ones(3), np.array([1.0, 0, 0]), np.array([0, 1.0, 1.0])
    failed = Drawn(design.failed, 1, np.flatnonzero(IS_OPEN.any(axis=1)), all_orders)
    if design.apart:
        return [Drawn(EXIST, 0, np.flatnonzero(IS_OPEN[:, 0]), overlapping), Drawn(design.apart, 0, np.flatnonzero(IS_OPEN[:, 1:].any(axis=1)), in_turn), failed]
    return [Drawn(design.paired, 0, np.flatnonzero(IS_OPEN[:, 0]), all_orders), Drawn(design.only_in_turn, 0, np.flatnonzero(IS_OPEN.any(axis=1) & ~IS_OPEN[:, 0]), in_turn), failed]


SESSIONS, SESSION_SPREAD = 10, 0.3  # ASSUMED: from one Kaggle session to the next, the errors after news go up or down by about 30%
TOGETHER, ONE_AFTER_THE_OTHER = "all orders of a draw in one session", "overlapping runs in the first five sessions, turns in the last five"


def go_on(rng: np.random.Generator, assumed: After, factor: np.ndarray, kinds: np.ndarray, failed: bool, orders: np.ndarray, sessions: str = "") -> np.ndarray:
    """What the drawn runs add after their news. `factor` makes some templates go wrong more often than others."""
    number = len(kinds)
    chances = np.array([assumed.overlapping, assumed.in_turn, assumed.in_turn]) * factor[:, None]
    if sessions:
        of_session = np.exp(rng.normal(-(SESSION_SPREAD**2) / 2, SESSION_SPREAD, SESSIONS))  # 1 on average
        mine = np.arange(number) % SESSIONS
        chances *= of_session[mine][:, None] if sessions == TOGETHER else of_session[np.stack([mine // 2, 5 + mine // 2, 5 + mine // 2], axis=1)]
    chances = np.clip(chances, 0, 1)
    luck = np.where(rng.random(number)[:, None] < assumed.alike, rng.random(number)[:, None], rng.random((number, 3)))
    wrong = luck < chances
    if failed:
        wrong |= (rng.random(number) < assumed.still_failing)[:, None]
    return (wrong * IS_OPEN[kinds]) @ (WEIGHTS * orders)


def one_study(model: Model, assumed: After, design: Design, often: np.ndarray, places: np.ndarray, rng: np.random.Generator, with_ends: bool = True, sessions: str = "") -> dict[str, np.ndarray]:
    """The estimate for both populations, first as it is, then without each drawn template, and last the variance from the draws alone.
    `with_ends`: for combinations with an agent that failed alone, compare whole ends and not only those after news."""
    size = len(places)
    twice = np.where((places[:, None] == places[None]) & ~np.eye(size, dtype=bool), 2.0, 1.0)  # a template that was drawn twice also meets its copy

    def table(some: np.ndarray) -> np.ndarray:
        """`some` counts each two templates once, above the diagonal. So do the drawn places."""
        both = some + np.triu(some, 1).swapaxes(-1, -2)
        return np.triu(both[..., places[:, None], places[None]] * twice)

    def with_and_without(some: np.ndarray) -> np.ndarray:
        every = some.sum()
        return np.concatenate([[every], every - some.sum(axis=0) - some.sum(axis=1) + some.diagonal()])

    factor, found = (often[places][:, None] + often[places][None]) / 2, {}
    pairs = {population: with_and_without(table(model.pairs[population])) for population in (RIGHT, EVERY)}
    parts = [np.zeros(size + 1), np.zeros(size + 1)]
    known, by_chance = [np.zeros(size + 1), np.zeros(size + 1)], [0.0, 0.0]
    for who in (0, 1):
        whole = who == 1 and with_ends
        for n in np.flatnonzero(SETTLED):
            if not (whole and IS_OPEN[n].any()) and model.ends[who, n].any():
                known[who] = known[who] + SETTLED[n] * with_and_without(table(model.ends[who, n]))
    for number, who, kinds, orders in strata(design):
        grids = table(model.ends[who][kinds])
        weight = with_and_without(grids.sum(axis=0))
        if not weight[0] or not number:
            continue
        steps = np.cumsum(grids.ravel())
        drawn = np.minimum(np.searchsorted(steps, rng.random(number) * steps[-1], side="right"), steps.size - 1)
        kind, one, other = np.unravel_index(drawn, grids.shape)
        value = go_on(rng, assumed, factor[one, other], kinds[kind], who == 1, orders, sessions)
        if who == 1 and with_ends:
            value = value + SETTLED[kinds[kind]]
        same = one == other
        sums = np.bincount(one, value, size) + np.bincount(other, value, size) - np.bincount(one[same], value[same], size)
        count = np.bincount(one, minlength=size) + np.bincount(other, minlength=size) - np.bincount(one[same], minlength=size)
        with np.errstate(divide="ignore", invalid="ignore"):
            mean = np.concatenate([[value.mean()], (value.sum() - sums) / (number - count)])
        parts[who] = parts[who] + np.nan_to_num(mean) * weight
        two_more = np.append(value, (1.0, -1.0))  # as in Totals.for_these_tasks
        by_chance[who] += float(weight[0] ** 2 * ((two_more - two_more.mean()) ** 2).sum() / two_more.size**2)
    found[RIGHT] = np.append((known[0] + parts[0]) / pairs[RIGHT], by_chance[0] / pairs[RIGHT][0] ** 2)
    found[EVERY] = np.append((known[0] + known[1] + parts[0] + parts[1]) / pairs[EVERY], sum(by_chance) / pairs[EVERY][0] ** 2)
    return found


def truth(model: Model, assumed: After, often: np.ndarray) -> dict[str, float]:
    """The excess of this benchmark, with all its templates and without any chance."""
    factor, totals = (often[:, None] + often[None]) / 2, {}
    for who in (0, 1):
        chances = np.clip(np.array([assumed.overlapping, assumed.in_turn, assumed.in_turn])[:, None, None] * factor, 0, 1)
        if who:
            chances = assumed.still_failing + (1 - assumed.still_failing) * chances
        after = np.einsum("nij,on,oij,o->", model.ends[who], IS_OPEN.T.astype(float), chances, WEIGHTS)
        totals[who] = float((model.ends[who].sum(axis=(1, 2)) * SETTLED).sum() + after)
    return {RIGHT: totals[0] / model.pairs[RIGHT].sum(), EVERY: (totals[0] + totals[1]) / model.pairs[EVERY].sum()}


class Job(NamedTuple):
    counted: dict[str, Any]
    assumed: After
    design: Design
    with_ends: bool = True
    templates: tuple[float, float] | None = (0.3, 1.2)  # how unequal the templates are after news: a beta distribution. None: all alike
    sessions: str = ""
    fixed: bool = False  # the same templates every time: only the draws are new
    worlds: int = WORLDS


def repeat(job: Job) -> dict[str, Any]:
    """So many studies. Each value is for 100,000 runs."""
    model, size = Model(job.counted), len(job.counted["templates"])
    rng = np.random.default_rng([416, *map(ord, f"{job.counted['model']}/{job.assumed.name}")])
    often = rng.beta(*job.templates, size) / (job.templates[0] / sum(job.templates)) if job.templates else np.ones(size)
    true, values, wide = truth(model, job.assumed, often), {RIGHT: [], EVERY: []}, {RIGHT: [], EVERY: []}  # type: ignore[var-annotated]
    t, normal, these = t_quantile(0.975, size - 1), NormalDist().inv_cdf(0.975), {RIGHT: [], EVERY: []}  # type: ignore[var-annotated]
    for _world in range(job.worlds):
        places = np.arange(size) if job.fixed else rng.integers(size, size=size)
        for population, some in one_study(model, job.assumed, job.design, often, places, rng, job.with_ends, job.sessions).items():
            (value, *_), without, variance = some, some[1:-1], some[-1]
            values[population].append(value)
            these[population].append(normal * np.sqrt(variance))
            wide[population].append(max(these[population][-1], t * np.sqrt((size - 1) / size * ((without - without.mean()) ** 2).sum())))  # other tasks are never better known
    found: dict[str, Any] = {}
    for population in (RIGHT, EVERY):
        value, half, narrow, right = *(1e5 * np.array(some[population]) for some in (values, wide, these)), 1e5 * true[population]
        found[population] = {
            "true": round(float(right), 1), "on_average": round(float(value.mean()), 1), "spread": round(float(value.std()), 1), "half_width": round(float(np.median(half)), 1), "found_in_80_percent": round(float((t + 0.84) * value.std()), 1), "holds_the_truth": round(float((abs(value - right) <= half).mean()), 3),
            "above_zero": round(float((value > 0).mean()), 3), "interval_above_zero": round(float((value - half > 0).mean()), 3), "interval_below_zero": round(float((value + half < 0).mean()), 3),
        }
        if job.fixed:  # the interval for exactly these tasks only says something about them
            found[population] |= {
                "half_width_for_these": round(float(np.median(narrow)), 1), "holds_the_truth_for_these": round(float((abs(value - right) <= narrow).mean()), 3),
                "above_zero_for_these": round(float((value - narrow > 0).mean()), 3), "below_zero_for_these": round(float((value + narrow < 0).mean()), 3),
            }
    return found


def orders_that_go_on(model: Model, design: Design) -> tuple[float, float]:
    """In turn, and overlapping ones that L1a does not need. Two orders can share replies, so this is a little too much."""
    in_turn = overlapping = 0.0
    for number, who, kinds, orders in strata(design):
        weights = model.ends[who][kinds].sum(axis=(1, 2))
        with_news = number * (weights[:, None] * IS_OPEN[kinds] * orders).sum(axis=0) / max(weights.sum(), 1e-12)
        in_turn += float(with_news[1:].sum())
        overlapping += float(with_news[0]) if who else 0.0
    return in_turn, overlapping


# --- Which design?

FEW = (0.05, 0.2)  # nearly all errors after news come from a few templates
ALLOCATIONS = {  # how the draws are split
    "same agents, equal parts": Design(1, 1, 1), "same agents, half after a failure alone": Design(1, 1, 2), "same agents, a fifth after a failure alone": Design(2, 2, 1),
    "turns drawn by themselves, a third after a failure alone": Design(0, 0, 1, 2),
}
BUDGETS = (500, 1000, 2000, 3000)  # orders in which an agent goes on, beyond the 1,000 overlapping runs of L1a
CHOSEN, SECOND = Design(500, 500, 500), Design(300, 300, 300)  # for the main model and the smaller study of the second one
FIRST = (ASSUMED[1], ASSUMED[3], ASSUMED[4])  # for the comparison of designs


def of_size(models: list[Model], split: Design, budget: int) -> Design:
    """This split, with so many draws that about `budget` orders go on."""
    each = fmean(sum(orders_that_go_on(model, Design(*(1000 * part for part in split)))) for model in models) / 1000
    return Design(*(round(budget / each * part) for part in split))


def over_models(found: list[dict[str, Any]]) -> dict[str, Any]:
    """The median over the models, and the worst case for the interval."""
    return {population: {**{what: round(median(some[population][what] for some in found), 3) for what in found[0][population]}, **{f"{what}_at_least": min(some[population][what] for some in found) for what in found[0][population] if what.startswith("holds_the_truth")}} for population in (RIGHT, EVERY)}


def cost(models: list[Model], design: Design) -> dict[str, float]:
    orders = median(sum(orders_that_go_on(model, design)) for model in models)
    return {"orders_that_go_on": round(orders), "requests": round(orders * PER_ORDER), "gpu_hours": round(orders * PER_ORDER * SECONDS / 3600, 1)}


def size(folder: Path) -> dict[str, Any]:
    counted = [json.loads(path.read_text()) for path in sorted(folder.glob("*.json"))]
    models = [Model(some) for some in counted]
    jobs: dict[str, list[Job]] = {}
    for budget, (name, split) in product(BUDGETS, ALLOCATIONS.items()):
        design = of_size(models, split, budget)
        for assumed, fixed in product(FIRST, (False, True)):
            jobs[f"design/{budget}/{name}/{assumed.name}/{'these templates' if fixed else 'new templates'}"] = [Job(some, assumed, design, fixed=fixed, worlds=WORLDS // 10) for some in counted]
    for assumed in ASSUMED:
        jobs[f"chosen/{assumed.name}/new templates"] = [Job(some, assumed, CHOSEN) for some in counted]
        jobs[f"chosen/{assumed.name}/these templates"] = [Job(some, assumed, CHOSEN, fixed=True, worlds=WORLDS // 4) for some in counted]
    for assumed, fixed in product(FIRST, (False, True)):
        jobs[f"second model/{assumed.name}/{'these templates' if fixed else 'new templates'}"] = [Job(some, assumed, SECOND, fixed=fixed, worlds=WORLDS // 4) for some in counted]
    base = Job(counted[0], ASSUMED[3], CHOSEN, worlds=WORLDS // 4)
    others = {
        "all templates alike": base._replace(templates=None), "a few templates make nearly all errors": base._replace(templates=FEW), "no differences between sessions": base,
        "sessions differ, " + TOGETHER: base._replace(sessions=TOGETHER), "sessions differ, " + ONE_AFTER_THE_OTHER: base._replace(sessions=ONE_AFTER_THE_OTHER),
        "only the ends after news count after a failure alone": base._replace(with_ends=False),
    }
    for (name, job), fixed in product(others.items(), (False, True)):
        jobs[f"other/{name}/{'these templates' if fixed else 'new templates'}"] = [job._replace(counted=some, fixed=fixed) for some in counted]
    every = [job for some in jobs.values() for job in some]
    with ProcessPoolExecutor(4) as pool:
        found = iter(list(pool.map(repeat, every, chunksize=4)))
    results = {name: {"design": some[0].design._asdict(), "cost": cost(models, some[0].design), **over_models([next(found) for _ in some])} for name, some in jobs.items()}
    return {
        "measured": {some["model"]: {
            "tasks": some["tasks"], "done_alone": some["done_alone"],
            "share_of_runs_with_news": {population: [round(1e5 * model.share(population, order)) for order in range(3)] for population in (EVERY, RIGHT)},
            "share_of_runs_in_which_the_order_can_matter": {population: round(1e5 * model.order_can_matter(population)) for population in (EVERY, RIGHT)},
            "known_excess_if_both_right": round(1e5 * float((model.ends[0].sum(axis=(1, 2)) * SETTLED).sum() / model.pairs[RIGHT].sum()), 1),
        } for some, model in zip(counted, models)},
        "assumed": [assumed._asdict() for assumed in ASSUMED], "requests_per_order": PER_ORDER, "seconds_per_request": SECONDS, "results": results,
    }


def main() -> None:
    what, folder = sys.argv[1], Path(sys.argv[2])
    if what == "count":
        folder.mkdir(parents=True, exist_ok=True)
        with ProcessPoolExecutor(4) as pool:
            for model, found in zip(sys.argv[3:], pool.map(look, sys.argv[3:])):
                (folder / f"{model}.json").write_text(json.dumps(found))
                print(model, found["done_alone"], "of", found["tasks"], "tasks done alone", flush=True)
        return
    found = size(folder)
    save(OUT, Path(__file__), found)
    for name, row in found["results"].items():
        print(name, *(f"{population}: half width {row[population]['half_width']}, spread {row[population]['spread']}, holds {row[population]['holds_the_truth']}" for population in (EVERY, RIGHT)), sep="\n    ")


if __name__ == "__main__":
    main()

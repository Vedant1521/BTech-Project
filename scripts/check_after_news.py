"""Do the rates and intervals of the study hold? (step 4.36, docs/order-study-program.md)

WorkBench publishes what 24 models did alone. Here such a model goes on with its recorded calls, whatever it is
told. No real agent is that stubborn. But the end of every run is then known without asking anyone, and with it
the true rate of errors over all pairs. So the study can be repeated many times and compared with the truth:

1. The tasks stay, and only the runs that go on are drawn anew. Is the rate right on average?
2. The templates are drawn anew, too, with replacement. How often does a 95% interval hold the truth?

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/check_after_news.py runs/after-news-check
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
import time
from collections import defaultdict
from collections.abc import Callable, Iterable
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from statistics import fmean, pstdev
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from check_recorded_intervals import Cells, between, holds, truth
from measure_original_tasks import WORKERS
from measure_search_cost import save
from order_study.databases import PUBLISHED, database
from order_study.published import names, stubborn
from study_after_news import ForecastJob, agents_of, draw_runs, forecast_pairs, foretell, free_part, groups_of, is_error, judge_of, take, timing_of, with_live_part
from study_orders import Run, run_alone, timed_steps
from study_recorded_runs import SEED, TIMED_RUNS, Sums, mean_of, with_interval

SIZES = (50, 100, 200, 500)  # runs that go on
SAMPLES = 2000
MEASURES = ("errors_without_news", "news", "errors_after_news", "all_errors")


class Stubborn:
    """Stands in for the model."""

    def __init__(self, source: Any) -> None:
        self.source = source

    def reply(self, messages: list[dict[str, Any]], _tools: Any, label: dict[str, Any], reply_set: int) -> dict[str, Any]:
        return {"key": json.dumps([reply_set, messages]), "message": stubborn(self.source.talks[label["agent"]], messages), "finish_reason": "stop"}


# --- What really happens after the news


def right_alone(name: str) -> dict[str, Run]:
    source, found = database(name), {}
    for task in source.tasks:
        run = run_alone(source, source.agent(Stubborn(source), task, 0))  # type: ignore[arg-type]
        if source.done(task, run.said, run.calls, run.changed):
            found[task] = run
    return found


class NewsJob(NamedTuple):
    database: str
    rows: list[dict[str, Any]]


def after_the_news(job: NewsJob) -> list[dict[str, Any]]:
    """For every pair with news: which of its runs with news go wrong, in the order of their timings."""
    source, found = database(job.database), []
    for row in job.rows:
        tasks = tuple(row["tasks"])
        one, other = (run_alone(source, source.agent(Stubborn(source), task, 0)) for task in tasks)  # type: ignore[arg-type]
        timings, judge = [timing_of(SEED, source, tasks, number) for number in range(TIMED_RUNS)], judge_of(source, tasks)
        orders, known, wrong = agents_of(source, Stubborn(source), tasks, (0, 0)), {}, []  # type: ignore[arg-type, var-annotated]
        for number in foretell(source, one, other, timings, lambda: None).news:
            steps = timed_steps(orders, timings[number])
            way = tuple(agent for _state, agent in steps)
            if way not in known:
                known[way] = is_error(source, orders, steps, judge)
            wrong.append(known[way])
        found.append({**row, "wrong": wrong})
    return found


def everything(name: str, pool: ProcessPoolExecutor) -> dict[str, Any]:
    """The forecast of one model, and what its stubborn stand-in does after the news."""
    source, runs = database(name), right_alone(name)
    tasks = [task for task in source.tasks if task in runs]
    jobs = [
        ForecastJob(name, task, others[start : start + 25], SEED, TIMED_RUNS)
        for n, task in enumerate(tasks) if (others := tuple(other for other in tasks[n + 1 :] if frozenset((task, other)) not in source.same_job)) for start in range(0, len(others), 25)
    ]
    rows = [row for some in pool.map(forecast, jobs, chunksize=8) for row in some if row["error"] or row["news"]]
    calm, with_news = [row for row in rows if not row["news"]], [row for row in rows if row["news"]]
    parts = [NewsJob(name, with_news[start : start + 20]) for start in range(0, len(with_news), 20)]
    compare(name, tasks, rows)
    return {"tasks": {name: tasks}, "pairs": [*({**row, "wrong": []} for row in calm), *(row for some in pool.map(after_the_news, parts) for row in some)]}


def compare(name: str, tasks: list[str], rows: list[dict[str, Any]]) -> None:
    """The forecast must be the same as in step 4.35, which reads the published runs in another way."""
    model, sums = name.removeprefix(PUBLISHED), free_part(name, {"tasks": {name: tasks}, "pairs": rows})
    official = json.loads((ROOT / "runs/recorded-runs/report.json").read_text())["databases"]["workbench"]["by_model"][model]
    ours = (round(sums.all["pairs"]), sums.all["error"] / sums.all["pairs"], sums.all["news"] / sums.all["pairs"])
    theirs = (official["number_of_pairs_right_alone"], official["chance"], official["news"])
    if not all(math.isclose(one, other, rel_tol=1e-9) for one, other in zip(ours, theirs)):
        raise SystemExit(f"{model}: the forecast says {ours}, but the report of step 4.35 says {theirs}")


@lru_cache(1)
def take_all(name: str) -> None:
    take({(name, task): [run] for task, run in right_alone(name).items()})


def forecast(job: ForecastJob) -> list[dict[str, Any]]:
    """As in the study. Each process repeats the runs alone by itself, because sending them would take longer."""
    take_all(job.database)
    return forecast_pairs(job)


# --- 1. The same tasks, other draws


def spread(values: list[float]) -> dict[str, float]:
    return {"average": fmean(values), "standard_deviation": pstdev(values), "standard_error_of_the_average": pstdev(values) / math.sqrt(len(values))}


class DrawingJob(NamedTuple):
    database: str
    found: dict[str, Any]
    size: int
    samples: int


def draws(job: DrawingJob) -> dict[str, Any]:
    source, sums = database(job.database), free_part(job.database, job.found)
    of = {tuple(row["tasks"]): row["wrong"] for row in job.found["pairs"]}
    pairs = sums.all["pairs"]
    before, news = sums.all["error"] / pairs, sums.all["news"] / pairs
    after = sum(sum(wrong) for wrong in of.values()) / TIMED_RUNS / pairs
    estimates, held = [], 0
    for sample in range(job.samples):
        drawn = draw_runs(job.found["pairs"], job.size, random.Random(f"{SEED}/check/{job.size}/{sample}"), lambda _name, tasks, _sets: range(len(of[tasks])))  # type: ignore[arg-type, return-value]
        shares = with_live_part(source, sums, [{"tasks": draw.tasks, "error": of[draw.tasks][draw.timing]} for draw in drawn])
        estimates.append(shares["all_errors"]["value"])
        held += holds(shares["all_errors"]["interval_95"], before + after)
    chance = after / news
    return {
        "runs_that_go_on": job.size, "true_rate": before + after, "without_news": before, "news": news, "errors_among_runs_with_news": chance, **spread(estimates),
        "standard_deviation_by_formula": news * math.sqrt(chance * (1 - chance) / job.size), "intervals_that_hold_the_truth": held / job.samples,
    }


# --- 2. Other templates


def cells_of(name: str, found: dict[str, Any]) -> Cells:
    source, sums = database(name), free_part(name, found)
    cells: Cells = defaultdict(lambda: defaultdict(float))
    tasks = found["tasks"][name]
    for n, one in enumerate(tasks):
        for other in tasks[n + 1 :]:
            if frozenset((one, other)) not in source.same_job:
                cells[tuple(sorted(groups_of(source, (one, other))))]["pairs"] += 1  # type: ignore[index]
    for row in found["pairs"]:
        cell = cells[tuple(sorted(groups_of(source, row["tasks"])))]  # type: ignore[index]
        cell["error"] += row["error"]
        cell["news"] += row["news"]
        cell["wrong"] += sum(row["wrong"]) / TIMED_RUNS
    assert math.isclose(sum(cell["pairs"] for cell in cells.values()), sums.all["pairs"])
    return {pair: dict(cell) for pair, cell in cells.items()}


class WorldJob(NamedTuple):
    cells: dict[str, Cells]  # by model
    templates: list[str]
    first: int
    last: int
    size: int


def worlds(job: WorldJob) -> dict[str, int]:
    """In how many of these worlds the interval of each measure holds the truth, for every model and for the average of the models."""
    held: dict[str, int] = defaultdict(int)
    known = {model: {what: truth(cells, job.templates, what) for what in ("pairs", "error", "news", "wrong")} for model, cells in job.cells.items()}
    true = {
        model: {"errors_without_news": one["error"] / one["pairs"], "news": one["news"] / one["pairs"], "errors_after_news": one["wrong"] / one["pairs"], "all_errors": (one["error"] + one["wrong"]) / one["pairs"]}
        for model, one in known.items()
    }
    for world in range(job.first, job.last):
        rng = random.Random(f"{SEED}/world/{world}")
        drawn = [rng.choice(job.templates) for _ in job.templates]
        of_models = []
        for model, cells in job.cells.items():
            sums = Sums(str(place) for place in range(len(drawn)))
            wrong: list[tuple[tuple[str, str], float, float]] = []
            for place, one in enumerate(drawn):
                for later in range(place, len(drawn)):
                    get: Callable[[str], float] = (lambda what, one=one: cells.get((one, one), {}).get(what, 0.0)) if later == place else (lambda what, one=one, other=drawn[later]: between(cells, one, other, what))  # type: ignore[misc]
                    if pairs := get("pairs"):
                        pair = (str(place), str(later))
                        sums.add(pair, "pairs", pairs)
                        for what in ("error", "news"):
                            if value := get(what):
                                sums.add(pair, what, value)
                        if news := get("news"):
                            wrong.append((pair, news, get("wrong") / news))
            of_models.append(sums)
            rows = [{"pair": pair, "error": rng.random() < chance} for pair, _news, chance in rng.choices(wrong, [news for _pair, news, _chance in wrong], k=job.size)] if wrong else []
            for measure, share in live_part(sums, rows).items():
                held[f"{model}/{measure}"] += holds(share["interval_95"], true[model][measure])
        for measure, what in (("errors_without_news", "error"), ("news", "news")):
            found = with_interval(mean_of(of_models, what, "pairs"), of_models[0].groups)
            held[f"average/{measure}"] += holds(found["interval_95"], fmean(one[measure] for one in true.values()))
    return dict(held)


class _Places:
    """`with_live_part` asks a database for the template of a task. Here the places of the templates stand for the tasks."""

    kinds: dict[str, str] = {}


def live_part(sums: Sums, rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    return with_live_part(_Places(), sums, [{"tasks": row["pair"], "error": row["error"]} for row in rows])  # type: ignore[arg-type]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path)
    parser.add_argument("--models", nargs="+", default=[name.removeprefix(PUBLISHED) for name in names()])
    parser.add_argument("--samples", type=int, default=SAMPLES)
    parser.add_argument("--workers", type=int, default=WORKERS)
    args = parser.parse_args()
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")
    started, found = time.time(), {}
    with ProcessPoolExecutor(args.workers) as pool:
        for model in args.models:
            found[model] = everything(PUBLISHED + model, pool)
            print(f"{time.time() - started:6.0f} s  {model}: {len(found[model]['pairs'])} pairs with an error or news", flush=True)
        jobs = [DrawingJob(PUBLISHED + model, one, size, args.samples) for model, one in found.items() for size in SIZES]
        same_tasks: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for job, result in zip(jobs, pool.map(draws, jobs)):
            same_tasks[job.database.removeprefix(PUBLISHED)].append(result)
        print(f"{time.time() - started:6.0f} s  the same tasks", flush=True)
        cells = {model: cells_of(PUBLISHED + model, one) for model, one in found.items()}
        templates = sorted({template for some in cells.values() for pair in some for template in pair})
        step = max(1, args.samples // (4 * args.workers))
        parts = [WorldJob(cells, templates, first, min(first + step, args.samples), 200) for first in range(0, args.samples, step)]
        held: dict[str, int] = defaultdict(int)
        for part in pool.map(worlds, parts):
            for what, number in part.items():
                held[what] += number
        print(f"{time.time() - started:6.0f} s  other templates", flush=True)
    save(args.out / "report.json", Path(__file__), {
        "settings": {"seed": SEED, "timings": TIMED_RUNS, "samples": args.samples, "runs_that_go_on_with_other_templates": 200},
        "same_tasks": same_tasks, "other_templates": {what: number / args.samples for what, number in sorted(held.items())}, "templates": len(templates),
    })


if __name__ == "__main__":
    main()

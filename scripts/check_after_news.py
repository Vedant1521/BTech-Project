"""Do the rates and intervals of the study hold? (step 4.36, docs/order-study-program.md)

WorkBench publishes what 24 models did alone. Here such a model goes on with its recorded calls, whatever it is
told. No real agent is that stubborn. But the end of every run is then known without asking anyone, and with it
the true rate of errors over all pairs. So the study can be repeated many times and compared with the truth:

1. The tasks stay, and only the runs that go on are drawn anew. Is the rate right on average?
2. The templates are drawn anew, too, with replacement. How often does a 95% interval hold the truth? Real agents
   may react to news in other ways, so this is repeated with made-up chances of an error after the news. Where the
   rules give no interval, it counts how often the widest one would hold the truth.

It also counts how many pairs each model would give for question L2, the live test of the forecast. And it shows why
question L3 has no interval that leaves out templates.

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/check_after_news.py runs/after-news-check

For all 24 models this takes about half an hour, most of it for the first part. With `--keep FOLDER` a check that was
stopped goes on where it was.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import pickle
import random
import sys
import tempfile
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from statistics import fmean, pstdev
from typing import Any, NamedTuple

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from check_recorded_intervals import Cells, Tables, ends, holds, truth
from measure_original_tasks import WORKERS
from measure_search_cost import save
from order_study.databases import PUBLISHED, database
from order_study.published import names, stubborn
from run_order_study import Study
from study_after_news import (
    CAN_MATTER, SHARES, ForecastJob, agents_of, alike, draw_runs, forecast_pairs, foretell, free_part, groups_of, highest_chance, is_error, judge_of, take, timing_of, to_report, with_live_part,
)
from study_orders import Run, run_alone, timed_steps
from study_recorded_runs import NOTHING, SEED, TIMED_RUNS, with_interval
from study_together import choose

SIZES = (50, 100, 200, 1000)  # runs that go on
SAMPLES = 2000
SUMS = ("pairs", "error", "news", "wrong")
BEHAVIORS = ("goes on as recorded", "1 in 20 goes wrong", "3 in 10 go wrong", "some templates often go wrong")


class Kept:
    """Hands jobs to several processes and keeps every finished piece in a file. So a check that was stopped goes on where it was.

    The name of a file depends on the code, the function, the job and what all jobs share. So a piece of another version is never used.
    """

    def __init__(self, folder: Path, workers: int) -> None:
        self.folder, self.workers, self.started = folder, workers, time.time()
        self.code = [path.read_bytes() for path in sorted([*(ROOT / "src").rglob("*.py"), *(ROOT / "scripts").glob("*.py")])]
        folder.mkdir(parents=True, exist_ok=True)

    def say(self, what: str) -> None:
        print(f"{time.time() - self.started:6.0f} s  {what}", flush=True)

    def each(self, work: Callable[[Any], Any], jobs: list[Any], start: Callable[[Any], None] | None = None, shared: Any = None) -> list[Any]:
        """The results in the order of the jobs. Every process begins with `start(shared)`."""
        name, files = work.__name__, []
        begun = hashlib.sha256(pickle.dumps((self.code, shared)))
        for job in jobs:
            digest = begun.copy()
            digest.update(pickle.dumps(job))
            files.append(self.folder / f"{name}-{digest.hexdigest()}")
        with ProcessPoolExecutor(self.workers, initializer=start, initargs=(shared,) if start else ()) as pool:
            open_jobs = {pool.submit(work, job): file for job, file in zip(jobs, files) if not file.exists()}
            try:
                for number, done in enumerate(as_completed(open_jobs), 1):
                    half = open_jobs[done].with_suffix(".half")  # a stop in the middle of writing must not leave a broken piece
                    half.write_bytes(pickle.dumps(done.result()))
                    half.replace(open_jobs[done])
                    if number * 10 // len(open_jobs) > (number - 1) * 10 // len(open_jobs):
                        self.say(f"{name}: {len(jobs) - len(open_jobs) + number:,} of {len(jobs):,}")
            except BaseException:
                pool.shutdown(cancel_futures=True)
                raise
        return [pickle.loads(file.read_bytes()) for file in files]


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


def about(name: str, place: int, row: dict[str, Any]) -> dict[str, Any]:
    """What a row about all models says about the one at this place. It looks as if the study had seen only this model."""
    timings = {what: sum(number for a, _b, number in row[f"with_{what}"] if a == place) for what in SHARES.values()}
    return {
        "database": name, "tasks": row["tasks"], "ways": 1, **{share: timings[what] / TIMED_RUNS for share, what in SHARES.items()},
        **{f"with_{what}": [[0, 0, number]] if number else [] for what, number in timings.items() if what != CAN_MATTER},
    }


def forecasts(models: list[str], runs: dict[str, list[Run | None]], kept: Kept) -> dict[str, list[dict[str, Any]]]:
    """For every model, the pairs in which something can happen.

    The study's program gets the runs of all models as if they were several runs of one. Models often make the same
    calls, and it follows those only once.
    """
    first, source = models[0], database(models[0])
    jobs = [
        ForecastJob(first, task, others[start : start + 25], SEED, TIMED_RUNS, same_place=True)
        for n, task in enumerate(source.tasks) if (others := tuple(other for other in source.tasks[n + 1 :] if frozenset((task, other)) not in source.same_job)) for start in range(0, len(others), 25)
    ]
    rows = [row for some in kept.each(forecast_pairs, jobs, take, {(first, task): some for task, some in runs.items()}) for row in some]
    return {name: [mine for row in rows if any((mine := about(name, place, row))[share] for share in SHARES)] for place, name in enumerate(models)}


def everything(models: list[str], kept: Kept) -> dict[str, dict[str, Any]]:
    """The forecast of every model, and what its stubborn stand-in does after the news. This, too, is followed once for models with the same calls."""
    of_model = kept.each(right_alone, models)
    runs = {task: [some.get(task) for some in of_model] for task in database(models[0]).tasks}
    rows, same = forecasts(models, runs, kept), {task: alike(some) for task, some in runs.items()}
    calls = {name: [tuple((task, same[task][place]) for task in row["tasks"]) for row in rows[name]] for place, name in enumerate(models)}
    first: dict[tuple[tuple[str, int], ...], dict[str, Any]] = {}  # for every two runs, the row of the first model with these calls
    for name, some in zip(models, of_model):
        compare(name, list(some), rows[name])
        for row, both in zip(rows[name], calls[name]):
            if row["news"]:
                first.setdefault(both, row)
    jobs = [NewsJob(name, some[start : start + 20]) for name in models if (some := [row for row in first.values() if row["database"] == name]) for start in range(0, len(some), 20)]
    wrong = dict(zip(first, (row["wrong"] for some in kept.each(after_the_news, jobs) for row in some), strict=True))  # `first` is in the order of the models, too
    return {
        name: {
            "tasks": {name: list(some)},  # and the pairs without news come first
            "pairs": sorted(({**row, "wrong": wrong[both] if row["news"] else []} for row, both in zip(rows[name], calls[name])), key=lambda row: row["news"] > 0),
        }
        for name, some in zip(models, of_model)
    }


def compare(name: str, tasks: list[str], rows: list[dict[str, Any]]) -> None:
    """The forecast must be the same as in step 4.35, which reads the published runs in another way."""
    model, sums = name.removeprefix(PUBLISHED), free_part(name, {"tasks": {name: tasks}, "pairs": rows})
    official = json.loads((ROOT / "runs/recorded-runs/report.json").read_text())["databases"]["workbench"]["by_model"][model]
    if round(sums.all["pairs"]) != official["number_of_pairs_right_alone"]:
        raise SystemExit(f"{model}: {sums.all['pairs']} pairs, but {official['number_of_pairs_right_alone']} in the report of step 4.35")
    chance = official["chance"]
    theirs = {
        "error": chance, "news": official["news"], "double_booking": chance * official["share_of_errors, two meetings at one time"],
        "refused_in_error": chance * official["errors_stopped_by_check, both"], "refused_needlessly": official["needlessly_stopped_by_check, both"],
    }
    for what, share in theirs.items():
        if not math.isclose(ours := sums.all[what] / sums.all["pairs"], share, rel_tol=1e-9, abs_tol=1e-15):
            raise SystemExit(f"{model}, {what}: the forecast says {ours}, but the report of step 4.35 says {share}")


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
    estimates, held, without = [], 0, 0
    for sample in range(job.samples):
        drawn = draw_runs(job.found["pairs"], job.size, random.Random(f"{SEED}/check/{job.size}/{sample}"), lambda _name, tasks, _sets: range(len(of[tasks])))  # type: ignore[arg-type, return-value]
        shares = with_live_part(source, sums, [{"kind": "news", "tasks": draw.tasks, "error": of[draw.tasks][draw.timing], "damage": False, "double_booking": False} for draw in drawn], ["all_errors"])
        estimates.append(shares["all_errors"]["value"])
        interval = shares["all_errors"]["interval_95_to_report"]
        held += holds(interval, before + after)
        without += interval is None
    chance = after / news
    return {
        "runs_that_go_on": job.size, "true_rate": before + after, "without_news": before, "news": news, "errors_among_runs_with_news": chance, **spread(estimates),
        "standard_deviation_by_formula": news * math.sqrt(chance * (1 - chance) / job.size), "intervals_that_hold_the_truth": held / job.samples,
        "without_an_interval": without / job.samples,
    }


def pairs_for_l2(name: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """As the study would choose them."""
    return choose(rows, database(name).kind, Study.live_pairs, Study.same_kind, Study.least_forecast, random.Random(f"{SEED}/choose/{name}"))


def if_every_refused_agent_recovered(name: str, found: dict[str, Any]) -> dict[str, Any]:
    """Question L3 as the first draft of the rules had it, with an interval that leaves out one template at a time.

    At best, every error in which a check refuses a call is gone, and nothing else changes. Then the checks lower the
    rate by this share. If its interval begins at 0, the study could not have said that they help.
    """
    sums = free_part(name, found)
    return with_interval(lambda left_out: sums.ratio("refused_in_error", "pairs", left_out), sums.groups)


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


def as_if(cells: Cells, behavior: str) -> Cells:
    """The same runs alone, but after the news the agents go wrong in another way."""
    rng = random.Random(f"{SEED}/{behavior}")
    often = {template: rng.betavariate(0.3, 1.2) for template in sorted({template for pair in cells for template in pair})}  # 20% on average, most of them rarely
    chance: dict[str, Callable[[tuple[str, str]], float]] = {
        "1 in 20 goes wrong": lambda _pair: 0.05, "3 in 10 go wrong": lambda _pair: 0.3, "some templates often go wrong": lambda pair: (often[pair[0]] + often[pair[1]]) / 2,
    }
    return {pair: {**cell, "wrong": chance[behavior](pair) * cell.get("news", 0.0)} for pair, cell in cells.items()} if behavior in chance else cells


class WorldJob(NamedTuple):
    cells: dict[str, Cells]  # by model and behavior
    templates: list[str]
    first: int
    last: int
    size: int


def draw_live_runs(grid: np.ndarray, size: int, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """How many runs with news go on between every two drawn templates, and how many of them go wrong. Each pair of places is counted once."""
    news, wrong = np.triu(grid[SUMS.index("news")]), np.triu(grid[SUMS.index("wrong")])
    if not news.any():
        return np.zeros(news.shape, int), np.zeros(news.shape, int)
    went_on = rng.multinomial(size, news.ravel() / news.sum()).reshape(news.shape)
    with np.errstate(divide="ignore", invalid="ignore"):
        return went_on, rng.binomial(went_on, np.where(news > 0, np.clip(wrong / news, 0, 1), 0))


def shares(grid: np.ndarray, went_on: np.ndarray, wrong: np.ndarray) -> dict[str, tuple[float, np.ndarray]]:
    """Each measure as `with_live_part` gives it, and the same without each drawn template."""

    def with_and_without(some: np.ndarray) -> np.ndarray:
        """`some` counts every two places once."""
        every = some.sum()
        return np.array([every, *(every - some.sum(axis=0) - some.sum(axis=1) + some.diagonal())])

    pairs, error, news = (with_and_without(np.triu(grid[SUMS.index(what)])) for what in ("pairs", "error", "news"))
    gone_on, gone_wrong = with_and_without(went_on), with_and_without(wrong)
    with np.errstate(divide="ignore", invalid="ignore"):
        chance = np.where(gone_on > 0, gone_wrong / gone_on, np.where(news > NOTHING, np.nan, 0.0))
        found = {"errors_without_news": error / pairs, "news": news / pairs, "all_errors": (error + news * chance) / pairs}
        found["at_most"] = (error + news * (highest_chance(int(gone_wrong[0]), int(gone_on[0])) if gone_on[0] else 0.0)) / pairs
    return {measure: (float(values[0]), values[1:]) for measure, values in found.items()}


def worlds(job: WorldJob) -> Counter[str]:
    """In how many of these worlds the intervals of each measure hold the truth."""
    held: Counter[str] = Counter()
    tables = Tables(job.cells, job.templates, SUMS)
    known = [{what: truth(cells, job.templates, what) for what in SUMS} for cells in job.cells.values()]
    true = [{"errors_without_news": one["error"] / one["pairs"], "news": one["news"] / one["pairs"], "all_errors": (one["error"] + one["wrong"]) / one["pairs"]} for one in known]
    for world in range(job.first, job.last):
        rng = random.Random(f"{SEED}/world/{world}")
        places = [rng.randrange(len(job.templates)) for _ in job.templates]
        draws_of_runs = np.random.default_rng(rng.getrandbits(64))
        for name, grid, right in zip(job.cells, tables.grid(places), true):
            went_on, wrong = draw_live_runs(grid, job.size, draws_of_runs)
            found = {measure: ends(*both) for measure, both in shares(grid, went_on, wrong).items()}
            most = found.pop("at_most")["log"]
            found["all_errors"]["to report"] = to_report(found["all_errors"]["log"], most, bool(wrong.any()))  # type: ignore[assignment]
            for measure, kinds in found.items():
                for kind, interval in kinds.items():
                    held[f"{name}/{measure}/{kind}"] += holds(interval, right[measure])
            last = found["all_errors"]["to report"]
            held[f"{name}/no error after news"] += not wrong.any()
            held[f"{name}/all_errors/no interval"] += last is None
            held[f"{name}/all_errors/no interval, but the widest one holds"] += last is None and most is not None and right["all_errors"] <= most[1]  # is rule 11 right to give none?
            held[f"{name}/all_errors/truth above"] += last is not None and right["all_errors"] > last[1]
    return held


def of_those_reported(counts: Counter[str], cases: Iterable[str], samples: int) -> dict[str, float]:
    """How many of the intervals that a study would report hold the truth. Without an interval it says nothing about other tasks."""
    given = {name: samples - counts[f"{name}/all_errors/no interval"] for name in cases}
    return {name: counts[f"{name}/all_errors/to report"] / some for name, some in given.items() if some}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path)
    parser.add_argument("--models", nargs="+", default=[name.removeprefix(PUBLISHED) for name in names()])
    parser.add_argument("--samples", type=int, default=SAMPLES)
    parser.add_argument("--workers", type=int, default=WORKERS)
    parser.add_argument("--keep", type=Path, help="keep every finished piece in this folder. With the same folder, a check that was stopped goes on where it was")
    args = parser.parse_args()
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")
    with tempfile.TemporaryDirectory() as folder:
        both_parts(args.out, args.models, args.samples, Kept(args.keep or Path(folder), args.workers))


def both_parts(out: Path, models: list[str], samples: int, kept: Kept) -> None:
    found = {name.removeprefix(PUBLISHED): one for name, one in everything([PUBLISHED + model for model in models], kept).items()}
    for model, one in found.items():
        kept.say(f"{model}: in {len(one['pairs'])} pairs something can happen")
    jobs = [DrawingJob(PUBLISHED + model, one, size, samples) for model, one in found.items() for size in SIZES]
    same_tasks: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for job, result in zip(jobs, kept.each(draws, jobs)):
        same_tasks[job.database.removeprefix(PUBLISHED)].append(result)
    save(out / "report.json", Path(__file__), {
        "settings": {"seed": SEED, "timings": TIMED_RUNS, "samples": samples}, "same_tasks": same_tasks,
        "pairs_for_the_test_of_the_forecast": {model: len(pairs_for_l2(PUBLISHED + model, one["pairs"])) for model, one in found.items()},
        "errors_gone_if_every_refused_agent_recovered": {model: if_every_refused_agent_recovered(PUBLISHED + model, one) for model, one in found.items()},
    })
    kept.say("the same tasks are done")
    cells = {model: cells_of(PUBLISHED + model, one) for model, one in found.items()}
    templates = sorted({template for some in cells.values() for pair in some for template in pair})
    cases = {f"{model}/{behavior}": as_if(some, behavior) for model, some in cells.items() for behavior in BEHAVIORS}
    step, held, reported = max(1, samples // (4 * kept.workers)), {}, {}
    for size in SIZES:
        counts: Counter[str] = Counter()
        for part in kept.each(worlds, [WorldJob(cases, templates, first, min(first + step, samples), size) for first in range(0, samples, step)]):
            counts.update(part)
        held[size] = {what: number / samples for what, number in sorted(counts.items())}
        reported[size] = of_those_reported(counts, cases, samples)
    save(out / "intervals.json", Path(__file__), {
        "settings": {"seed": SEED, "samples": samples}, "templates": len(templates),
        "true_rates": {name: (truth(some, templates, "error") + truth(some, templates, "wrong")) / truth(some, templates, "pairs") for name, some in cases.items()},
        "share_of_worlds_by_runs_that_go_on": held, "share_of_the_reported_intervals_that_hold_the_truth": reported,
    })
    kept.say("other templates are done")


if __name__ == "__main__":
    main()

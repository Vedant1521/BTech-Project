"""The order study, from single tasks to the main numbers (docs/order-study-program.md).

The stages run one after the other, in one folder per model. The study plan has six:

    alone    every task alone, in 3 reply sets
    pairs    which pairs can affect each other? Worked out from the runs alone (RQ1)
    draw     the sample and the control pairs
    run      every order of each drawn pair, in 10 reply sets
    confirm  20 fresh reply sets for each pair with excess error
    report   the answers to RQ2, RQ3 and RQ4

The draft of new rules (docs/order-study-rules-draft.md) needs only `alone` of these, and has eight more:

    service     does the service give new replies? Before everything else (study_service.py)
    forecast    what the runs alone say about all pairs (study_after_news.py)
    continue    runs with news go on from there, which gives the rate of errors (question L1)
    excess      the same agents in turn. Do they leave wrong records less often? (question L1b, study_excess.py)
    checks      the same with tools that refuse outdated changes (question L3, study_checks.py)
    choose      the pairs with the highest forecast (study_together.py)
    together    their agents really run at the same time. Was the forecast right? (question L2)
    answers     all three questions together

`pairs`, `draw`, `report`, `forecast`, `choose` and `answers` ask no model. A rehearsal uses a stand-in and sends
nothing. On the practice store its numbers are known, and on the benchmarks it repeats their reference answers:

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/run_order_study.py alone --out runs/order-study/rehearsal \\
        --rehearse --databases practice --study '{"by_group": true, "booking_apart": true, "most_requests": 300}'

A live run needs the frozen rules in docs/order-study-protocol.md, which do not exist yet, and --probe
first. Run the same command again to continue after a limit or a failure. Stored replies are not asked for
twice.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import re
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from functools import cached_property
from itertools import combinations
from pathlib import Path
from statistics import fmean, median
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from live_agents.files import in_parts
from live_agents.k1 import Limits, reply_tokens
from live_agents.task_agent import OneReplyPerSet
from measure_original_tasks import WORKERS
from measure_search_cost import save
from order_study import practice
from order_study.databases import BOOK_TWICE, NAMES, PUBLISHED, SEEN, SHOWS_ALL, database
from order_study.measures import INTERVALS, Row, average, holm, paired_test, share_that_meet, statements
from order_study.sample import CONTROL, Candidate, draw, grouped, tasks_of, weights
from run_k1 import REPLY_TIMEOUT_S, add_provider_flags, check_named, check_settings, live_provider
from run_live_pilot import collect
from study_after_news import CAN_MATTER, MEASURES, stage_continue, stage_forecast
from study_again import stage_again
from study_checks import stage_checks
from study_excess import stage_excess
from study_repairs import NOT_TESTED, claims, decide
from study_service import check_service, stage_service
from study_sessions import MadeElsewhere, OnThisMachine, Start, TimeIsUp, check_own_server, unless_late
from study_together import TRIAL, stage_choose, stage_together
from study_orders import MEASURED, TIMINGS, Run, Timing, meeting, run_alone, search, share_a_written_record, timed_steps
from study_pairs import ConfirmJob, PairJob, Stored, all_replies, alone_job, confirm_orders, confirm_pair, measure_pair
from workflow_specs.original_tools import NEW_ID

PROTOCOL = ROOT / "docs" / "order-study-protocol.md"
TEST_RULES = ROOT / "docs" / "order-study-technical-test.md"  # of a short test with the real model. It only gets the tasks of `SEEN`
STAGES = ("service", "alone", "pairs", "draw", "run", "confirm", "report", "forecast", "continue", "excess", "checks", "choose", "together", "again", "answers")
OFFLINE = ("pairs", "draw", "report", "forecast", "choose", "again", "answers")  # these ask no model
REHEARSAL = "scripted-rehearsal"  # the name of every stand-in
PART_FINISHED = "its part is finished"
ALL_SHOWN = f"{BOOK_TWICE}, all meetings shown"  # the adapted variant, never part of the main numbers
Entry = dict[str, Any]  # a drawn pair


@dataclass(frozen=True)
class Study:
    # The team has not decided these three (step 4.11 of the checklist), so there is no default.
    by_group: bool
    booking_apart: bool
    most_requests: int  # for one pair in one reply set. Above it, only the timed runs are followed
    seed: str = "order-study"
    sets_alone: int = 3
    enough_sets: int = 2  # a model can do a task if it does it alone in so many sets
    meets_in: int = 1  # a pair can be drawn if it meets in so many of the sets
    pairs_per_benchmark: int = 16
    controls: int = 6  # over all benchmarks
    sets: int = 10
    fresh_sets: int = 20
    timed_runs: int = 1000
    timed_runs_above_limit: int = 1000  # fewer make a pair with many calls much cheaper (docs/order-study-program.md)
    forecast_timings: int = 200  # for each pair of runs alone
    control_pairs: int = 20  # for each database. They share no record, so if something happens, our code has a fault
    continued_runs: int = 200  # runs with news that go on, for each database
    continued_runs_with_checks: int = 1000  # the same where the write checks are tested, too (scripts/size_check_test.py)
    errors_checked: int = 100  # runs that go wrong without news, only where both tasks can be judged. Would taking turns leave the same records?
    another_number_then_calls: int = 100  # runs in which an agent only hears another number of a new record. Here it still makes a call after that
    another_number_at_the_end: int = 330  # and here only its last words are left. That is far more common and costs less for each run (scripts/size_checks_after_news.py)
    refused_in_error: int = 100  # runs without news that go wrong without checks, and in which a check refuses a call
    refused_needlessly: int = 500  # the same, but they would not have gone wrong
    news_runs_also_in_turn: int = 500  # for L1b (study_excess.py, sized in scripts/size_excess.py): of the runs with news above, so many also take turns
    runs_with_news_only_in_a_turn: int = 500
    runs_after_a_failure_alone: int = 500  # with news in any of the three orders
    service_requests: int = 20  # sent twice, to see whether the service gives new replies
    service_minutes: float = 5  # between the two rounds
    live_pairs: int = 20  # pairs whose agents really run at the same time
    fewest_live_pairs: int = 8  # with fewer, the forecast is not tested
    fewest_starts: int = 8  # and neither with fewer starts of a machine
    live_runs: int = 1000  # over all these pairs
    fresh_runs_alone: int = 1200  # over all tasks of these pairs. With fewer pairs, each task runs alone more often
    sessions: int = 10  # each has its share of both, on a machine that was started for it. Its forecast is saved before its agents overlap
    same_kind: int = 2  # at most so many of these pairs are of one kind
    least_forecast: float = 0.05  # pairs that hardly ever go wrong would only dilute the test
    pairs_of_each_group: int = 10  # next to those pairs, from each of four groups (study_repairs.py). What the forecast misses, and whether it beats a simple filter
    runs_beside: int = 5  # for each of them, in as many sessions
    runs_again: int = 300  # of the overlapping runs with news, so many go on once more from their first news, in every session the same number (study_again.py)
    intervals: str = "t"  # or "resampling", whose intervals came out too narrow (scripts/check_intervals.py)

    @property
    def main_sets(self) -> tuple[int, ...]:
        """New ones, because the first ones decided which tasks and pairs were drawn."""
        return tuple(range(self.sets_alone, self.sets_alone + self.sets))

    @property
    def confirming_sets(self) -> tuple[int, ...]:
        return tuple(range(self.main_sets[-1] + 1, self.main_sets[-1] + 1 + self.fresh_sets))


class Context:
    """One folder with its settings, replies and stages."""

    def __init__(self, out: Path, study: Study, names: list[str], model: str, options: dict[str, Any], *, label: str, parallel: int = 6, workers: int = WORKERS, allow_missing: bool = False) -> None:
        self.out, self.study, self.names, self.model_name, self.options = out, study, names, model, options
        self.label, self.parallel, self.workers, self.allow_missing = label, parallel, workers, allow_missing
        self.machine: int | None = None  # our own server on a machine with this number (study_sessions.py)
        self.until, self.hours_for_a_session = math.inf, 0.0  # nothing new starts after this moment, and no session of question L2 without so much time
        self.left_out: list[dict[str, Any]] = []  # what the study leaves out because the hours are not enough (study_repairs.py)
        self.l2_sessions: tuple[int, ...] | None = None  # only these sessions of question L2 are made here. The others come from teammates
        self.client: httpx.Client | None = None
        self.limits: Limits | None = None

    @cached_property
    def model(self) -> OneReplyPerSet:
        log = all_replies(self.out / "replies.jsonl")
        if self.machine is None:
            return OneReplyPerSet(log, self.model_name, self.options, client=self.client, limits=self.limits)
        return OnThisMachine(log, self.model_name, self.options, client=self.client, limits=self.limits, machine=self.machine, study=self.study.seed)

    def stored(self) -> Stored:
        return Stored(self.out / "replies.jsonl", self.model_name, json.dumps(self.options), self.model.log.attempts)

    def ask(self, work: Callable[[Any], Any], jobs: list[Any], names: Iterable[str], parallel: int | None = None) -> None:
        for name in names:
            database(name)  # ready before the threads start, because loading one changes the working directory for a moment
        work, left = unless_late(work, self.until)
        collect(work, jobs, parallel or self.parallel, self.model.log)
        if left:
            raise TimeIsUp(f"{len(left)} of {len(jobs)} jobs of this step are left")

    def read(self, stage: str) -> dict[str, Any]:
        path = self.out / f"{stage}.json"
        if not path.exists():
            raise SystemExit(f"{path} is missing. Run the stage `{stage}` first")
        return json.loads(path.read_text())

    def write(self, stage: str, results: dict[str, Any]) -> None:
        save(self.out / f"{stage}.json", Path(__file__), {"label": self.label, "study": asdict(self.study), **results})

    def pool(self, **settings: Any) -> ProcessPoolExecutor:
        return ProcessPoolExecutor(self.workers, **settings)

    def missing(self, what: str, number: int) -> None:
        """Nothing is dropped without saying so."""
        if number and not self.allow_missing:
            raise SystemExit(f"{number} {what} miss a reply. Run the stage that asks for them again, or go on with --allow-missing, which reports them")

    def agents_alone(self) -> dict[tuple[str, str], list[Run | None]]:
        """What every agent did alone, by database and task, for each reply set."""
        jobs = [(self.stored(), name, task, reply_set) for name in self.names for task in database(name).tasks for reply_set in range(self.study.sets_alone)]
        found: dict[tuple[str, str], list[Run | None]] = defaultdict(list)
        with self.pool() as pool:
            for (_stored, name, task, _set), run in zip(jobs, pool.map(alone_job, jobs, chunksize=8)):
                found[name, task].append(run)
        self.missing("runs alone", sum(run is None for runs in found.values() for run in runs))
        return dict(found)


# --- Tasks alone


def stage_alone(at: Context) -> dict[str, Any]:
    jobs = [(name, task, reply_set) for reply_set in range(at.study.sets_alone) for name in at.names for task in database(name).tasks]
    at.ask(lambda job: run_alone(database(job[0]), database(job[0]).agent(at.model, job[1], job[2])), jobs, at.names)
    tasks = []
    for (name, task), runs in at.agents_alone().items():
        source = database(name)
        tasks.append({
            "database": name, "task": task,
            "sets": [{"unfinished": True} if run is None else {
                "done": source.done(task, run.said, run.calls, run.changed), "note": run.note, "replies": run.replies,
                "calls": len(run.calls), "refused": run.refused, "changes_something": bool(run.writes), "needed_a_yes": run.needed_a_yes,
            } for run in runs],
        })
    summary = {}
    for name in at.names:
        rows = [task for task in tasks if task["database"] == name]
        sets = [one for row in rows for one in row["sets"] if "done" in one]
        summary[name] = {
            "tasks": len(rows), "tasks_it_can_do": sum(can_do(row, at.study) for row in rows), "unfinished": sum("unfinished" in one for row in rows for one in row["sets"]),
            "runs_done": f"{sum(one['done'] for one in sets)} of {len(sets)}", "requests": sum(one["replies"] for one in sets),
            "notes": dict(Counter(one["note"] for one in sets if one["note"])), "runs_that_needed_a_yes_of_the_customer": sum(one["needed_a_yes"] for one in sets),
        }
    return {"summary": summary, "tasks": tasks}


def can_do(row: dict[str, Any], study: Study) -> bool:
    return sum(one.get("done", False) for one in row["sets"]) >= study.enough_sets


# --- Pairs that meet


_RUNS: dict[tuple[str, str], list[Run | None]] = {}


def _take_runs(runs: dict[tuple[str, str], list[Run | None]]) -> None:
    _RUNS.update(runs)


def _meeting(job: tuple[str, str, str, int]) -> str:
    name, a, b, reply_set = job
    one, other = _RUNS[name, a][reply_set], _RUNS[name, b][reply_set]
    assert one and other
    return meeting(database(name), one, other)


def pairs_of(name: str) -> Iterable[tuple[str, str]]:
    source = database(name)
    return (pair for pair in combinations(source.tasks, 2) if frozenset(pair) not in source.same_job)


def stage_pairs(at: Context) -> dict[str, Any]:
    runs, able = at.agents_alone(), {(row["database"], row["task"]) for row in at.read("alone")["tasks"] if can_do(row, at.study)}
    jobs, settled = [], Counter()  # pairs of runs that share no written record cannot meet
    sets_of: dict[tuple[str, str, str], int] = {}
    for name in at.names:
        for a, b in pairs_of(name):
            both = [(s, one, other) for s, (one, other) in enumerate(zip(runs[name, a], runs[name, b])) if one and other]
            sets_of[name, a, b] = len(both)
            touching = [(name, a, b, s) for s, one, other in both if share_a_written_record(one, other)]
            jobs += touching
            settled[name] += len(both) - len(touching)
    with at.pool(initializer=_take_runs, initargs=(runs,)) as pool:
        found = list(pool.map(_meeting, jobs, chunksize=max(1, min(200, len(jobs) // (20 * at.workers)))))
    meets: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    for (name, a, b, _set), how in zip(jobs, found):
        if how:
            meets[name, a, b].append(how)
    share = {pair: len(how) / sets_of[pair] for pair, how in meets.items()}
    unknown = {pair for pair, number in sets_of.items() if not number}  # no set in which both agents finished

    summary: dict[str, Any] = {}
    benchmarks = {name: database(name).benchmark for name in at.names}
    for benchmark in dict.fromkeys(benchmarks.values()):
        names = [name for name in at.names if benchmarks[name] == benchmark]
        everyone = [(name, task) for name in names for task in database(name).tasks]
        not_pairs = {(name, *pair) for name in names for pair in combinations(database(name).tasks, 2) if frozenset(pair) in database(name).same_job}
        not_pairs |= {pair for pair in unknown if pair[0] in names}
        summary[benchmark] = {"databases": names, "pairs_left_out_because_no_set_is_finished": sum(pair[0] in names for pair in unknown)}
        for which, tasks in (("all tasks", everyone), ("tasks done alone", [task for task in everyone if task in able])):
            inside, by_kind = set(tasks), defaultdict(list)
            for name in names:
                for a, b in pairs_of(name):
                    if (name, a) in inside and (name, b) in inside and (name, a, b) not in unknown:
                        by_kind[name, database(name).kind((a, b))].append(share.get((name, a, b), 0.0))
            pairs = sum(map(len, by_kind.values()))
            if pairs:
                summary[benchmark][which] = {
                    **share_that_meet(tasks, share, not_pairs, lambda name, task: (name, database(name).kinds.get(task, task)), f"{at.study.seed}/RQ1/{benchmark}/{which}"),
                    "pairs": pairs, "share_over_kinds_of_pairs": fmean(map(fmean, by_kind.values())), "kinds_of_pairs": len(by_kind),
                    "meet_in_at_least_one_set": sum(any(name == p[0] and {p[1], p[2]} <= {t for d, t in inside if d == name} for name in names) for p in meets),
                }
    return {
        "summary": summary, "pairs_of_runs_without_a_shared_record": dict(settled), "pairs_of_runs_followed": len(jobs),
        "pairs_that_meet": [{"database": name, "tasks": [a, b], "sets": len(how), "how": sorted(set(how)), "group": database(name).group((a, b))} for (name, a, b), how in sorted(meets.items())],
    }


# --- The sample


def stage_draw(at: Context) -> dict[str, Any]:
    study, runs = at.study, at.agents_alone()
    able = {(row["database"], row["task"]) for row in at.read("alone")["tasks"] if can_do(row, study)}
    meet = [pair for pair in at.read("pairs")["pairs_that_meet"]]
    benchmarks = list(dict.fromkeys(database(name).benchmark for name in at.names))
    entries: list[Entry] = []
    used: set[tuple[str, str]] = set()
    short, unseen, single = {}, {}, {}
    for benchmark in benchmarks:
        candidates = grouped([
            Candidate(pair["database"], tuple(pair["tasks"]), database(pair["database"]).kind(tuple(pair["tasks"])), pair["group"])
            for pair in meet if database(pair["database"]).benchmark == benchmark and pair["sets"] >= study.meets_in
            and {(pair["database"], task) for task in pair["tasks"]} <= able
        ], by_group=study.by_group, booking_apart=study.booking_apart)
        drawn = draw(candidates, study.pairs_per_benchmark, random.Random(f"{study.seed}/draw/{benchmark}"), used)
        for pair, weight in zip(drawn, weights(candidates, drawn)):
            entries.append({"benchmark": benchmark, "database": pair.database, "tasks": list(pair.tasks), "kind": list(pair.kind), "group": pair.group, "weight": weight})
            if pair.group == BOOK_TWICE and pair.database in SHOWS_ALL:
                entries.append({**entries[-1], "database": SHOWS_ALL[pair.database], "group": ALL_SHOWN, "weight": None})
        groups = Counter(pair.group for pair in drawn)
        short[benchmark] = study.pairs_per_benchmark - len(drawn)
        unseen[benchmark] = sorted({c.group for c in candidates} - set(groups))
        single[benchmark] = sorted(group for group, number in groups.items() if number == 1)
    entries += controls(at, runs, able, {(pair["database"], *pair["tasks"]) for pair in meet}, benchmarks, used)
    return {
        "pairs": entries,
        "gate": "passed" if not any(short.values()) else f"not passed: {', '.join(f'{n} pairs short in {b}' for b, n in short.items() if n)}",
        "groups_that_gave_no_pair": unseen, "groups_with_one_pair_whose_spread_is_unknown": single,
        "drawn": {b: dict(Counter(e["group"] for e in entries if e["benchmark"] == b)) for b in benchmarks},
    }


def controls(at: Context, runs: dict[tuple[str, str], list[Run | None]], able: set[tuple[str, str]], meet: set[tuple[str, ...]], benchmarks: list[str], used: set[tuple[str, str]]) -> list[Entry]:
    """Pairs in which both agents change something, but never what the other one touches. The benchmarks take turns."""
    found: list[Entry] = []
    left = {}
    for benchmark in benchmarks:
        rng, pairs = random.Random(f"{at.study.seed}/controls/{benchmark}"), []
        for name in (name for name in at.names if database(name).benchmark == benchmark):
            writers = {task for task in database(name).tasks if (name, task) in able and all(run and run.writes for run in runs[name, task])}
            pairs += [(name, a, b) for a, b in pairs_of(name) if a in writers and b in writers and (name, a, b) not in meet]
        rng.shuffle(pairs)
        left[benchmark] = iter(pairs)
    while left and len(found) < at.study.controls:
        for benchmark in list(left):
            for name, a, b in left[benchmark]:
                alone = zip(runs[name, a], runs[name, b])
                if not used & {(name, a), (name, b)} and not any(share_a_written_record(one, other) for one, other in alone if one and other):
                    if len(found) < at.study.controls:
                        found.append({"benchmark": benchmark, "database": name, "tasks": [a, b], "group": CONTROL, "weight": None})
                        used |= tasks_of(Candidate(name, (a, b), (), ""))
                    break
            else:
                del left[benchmark]
    return found


# --- Main runs


def pair_job(at: Context, entry: Entry, sets: tuple[int, ...]) -> PairJob:
    return PairJob(at.stored(), entry["database"], tuple(entry["tasks"]), sets, at.study.most_requests, at.study.timed_runs, at.study.timed_runs_above_limit, at.study.seed)


def stage_run(at: Context, sample: list[Entry]) -> dict[str, Any]:
    def follow(job: tuple[PairJob, int]) -> None:
        pair, reply_set = job
        orders = search(database(pair.database), at.model, pair.tasks, reply_set, pair.most_requests)
        assert len(orders.turns) == 2  # this asks for their replies, if the search was cut short
        for number in range(0 if orders.every_order else pair.timed_runs_above_limit):  # too many requests for every order
            timed_steps(orders, Timing(pair.timing_seed(), number))

    # Controls first. If order changes something there, our code is wrong, and nothing else is asked.
    measured: dict[int, dict[str, Any]] = {}
    for control in (True, False):
        if not (some := [n for n, entry in enumerate(sample) if (entry["group"] == CONTROL) == control]):
            continue
        at.ask(follow, [(pair_job(at, sample[n], ()), reply_set) for n in some for reply_set in at.study.main_sets], {sample[n]["database"] for n in some})
        with at.pool() as pool:
            measured |= zip(some, pool.map(measure_pair, [pair_job(at, sample[n], at.study.main_sets) for n in some]))
        if faults := [measured[n]["fault"] for n in some if "fault" in measured[n]]:
            raise SystemExit("Our code is wrong. " + "; ".join(faults))
        at.missing("pairs", sum("unfinished" in measured[n] for n in some))
    return {"pairs": [{**entry, **measured[n]} for n, entry in enumerate(sample)]}


def stage_confirm(at: Context) -> dict[str, Any]:
    rows = [row for row in at.read("run")["pairs"] if row["group"] != CONTROL and row.get("excess_error", 0) > 0]
    jobs = [ConfirmJob(pair_job(at, row, at.study.confirming_sets), at.study.main_sets, row["worst_timing"], row["worse_turn"]) for row in rows]
    at.ask(lambda job: confirm_orders(job[0], at.model, job[1]), [(job, reply_set) for job in jobs for reply_set in job.pair.sets], {row["database"] for row in rows})
    jobs = [job._replace(pair=job.pair._replace(stored=at.stored())) for job in jobs]
    with at.pool() as pool:
        found = list(pool.map(confirm_pair, jobs))
    at.missing("pairs", sum("unfinished" in one for one in found))
    chances = {n: paired_test(one["worst_order_unusual"], one["turn_unusual"]) for n, one in enumerate(found) if "unfinished" not in one}
    held: set[int] = set()
    for variant in (False, True):  # the adapted variant is a family of its own, so it does not touch the main result
        held |= holm({n: chance for n, chance in chances.items() if (rows[n]["group"] == ALL_SHOWN) == variant})
    return {"pairs": [
        {**{key: row[key] for key in ("benchmark", "database", "tasks", "group", "excess_error")}, **one, "chance_by_luck": chances.get(n), "confirmed": n in held}
        for n, (row, one) in enumerate(zip(rows, found))
    ]}


# --- Report


RATIOS = {  # shares of the unusual runs
    "no_tool_refused": "unusual_and_no_tool_refused", "shown_in_time": "unusual_and_shown_in_time", "foretold_by_the_runs_alone": "unusual_and_foretold",
    **{f"stopped_by_{check}": f"unusual_and_stopped_by_{check}" for check in ("record", "calendar", "both")},
}


def stage_report(at: Context) -> dict[str, Any]:
    pairs = at.read("run")["pairs"]
    main = [row for row in pairs if row["weight"]]
    finished, seed = [row for row in main if "unfinished" not in row], at.study.seed

    def rows(value: Callable[[Entry], float], weight: str = "pairs", some: list[Entry] = finished) -> list[Row]:
        return [Row(row["benchmark"], row["group"], row["weight"][weight], value(row)) for row in some]

    def field(name: str, kind: str = MEASURED) -> Callable[[Entry], float]:
        return lambda row: row["timings"][kind][name]

    def with_interval(some: list[Row], name: str) -> dict[str, Any]:
        return {"average": average(some), "interval_95": INTERVALS[at.study.intervals](some, f"{seed}/{name}")(0.95)}

    def side(some: list[Entry], name: str) -> dict[str, Any]:
        values = {key: average(rows(lambda row, key=key: row[key], some=some)) for key in some[0] if all(isinstance(row.get(key), float) for row in some)}
        unusual = values["unusual"]
        return {
            "pairs": len(some), "order_effect": with_interval(rows(field("order_effect"), some=some), f"{name}/effect"),
            "excess_error": with_interval(rows(field("excess_error"), some=some), f"{name}/error"),
            "excess_error_by_other_sets": with_interval(rows(field("excess_error_by_other_sets"), some=some), f"{name}/error, other sets"),
            "pairs_with_excess_error": sum(row["excess_error"] > 0 for row in some),
            **{key: value for key, value in values.items() if key not in ("order_effect", "excess_error", "excess_error_by_other_sets") and not key.startswith("unusual_and")},
            "of_the_unusual_runs": {short: values[long] / unusual if unusual else None for short, long in RATIOS.items()},
        }

    judged = [row for row in finished if "excess_wrong" in row]
    confirmed = at.read("confirm")["pairs"] if (at.out / "confirm.json").exists() else None
    in_error = [row for row in finished if confirmed and any(c["confirmed"] and c["database"] == row["database"] and c["tasks"] == row["tasks"] for c in confirmed)]
    report = {
        "main_tests": statements({"RQ2 order effect": rows(field("order_effect")), "RQ3 excess error": rows(field("excess_error"))}, seed, at.study.intervals),
        "unfinished_pairs": [[row["database"], *row["tasks"]] for row in main if "unfinished" in row],
        "sets_in_which_only_timed_runs_were_followed": {
            f"{row['database']}: {' and '.join(row['tasks'])}": cut for row in finished if (cut := sum(not one["every_order"] for one in row["sets"]))
        },
        "over_kinds_of_pairs": {name: with_interval(rows(field(name), "kinds"), f"kinds/{name}") for name in ("order_effect", "excess_error")},
        "all": side(finished, "all"),
        "by_benchmark": {b: side([row for row in finished if row["benchmark"] == b], b) for b in dict.fromkeys(row["benchmark"] for row in finished)},
        "by_group": {f"{b}: {g}": side([row for row in finished if (row["benchmark"], row["group"]) == (b, g)], f"{b}/{g}") for b, g in dict.fromkeys((row["benchmark"], row["group"]) for row in finished)},
        "all_meetings_shown": {name: fmean(row[name] for row in shown) for name in ("order_effect", "excess_error", "unusual", "never_in_turn")}
        if (shown := [row for row in pairs if row["group"] == ALL_SHOWN and "unfinished" not in row]) else None,
        "controls": [{"tasks": [row["database"], *row["tasks"]], "order_effect": row.get("order_effect"), "never_in_turn": row.get("never_in_turn")} for row in pairs if row["group"] == CONTROL],
        "by_the_benchmarks_own_judge": {b: with_interval(rows(lambda row: row["excess_wrong"], some=some), f"judge/{b}") for b in dict.fromkeys(row["benchmark"] for row in judged) if (some := [row for row in judged if row["benchmark"] == b])},
        "other_timings": {  # next to the measured timing on the same pairs, because a search that was cut short has only that one
            kind: {"pairs": len(some), **{
                name: {"with_this_timing": average(rows(field(name, kind), some=some)), "as_measured": average(rows(field(name), some=some))}
                for name in ("order_effect", "excess_error", "excess_error_by_other_sets")
            }}
            for kind in TIMINGS if kind != MEASURED and (some := [row for row in finished if "unfinished" not in row["timings"][kind]])
        },
        "confirmed_errors": None if confirmed is None else [[c["database"], *c["tasks"]] for c in confirmed if c["confirmed"]],
        "requests_until_the_first_error": testing_methods(in_error),
    }
    return report


def testing_methods(rows: list[Entry]) -> dict[str, Any]:
    """RQ4, over the pairs with a confirmed error."""
    found = {}
    for method in dict.fromkeys(method for row in rows for method in row["methods"]):
        some = [row["methods"][method] for row in rows if method in row["methods"]]
        found[method] = {"pairs": len(some), "pairs_where_it_finds_the_error": sum(one["chance_per_attempt"] > 0 for one in some)}
        for cost in ("requests", "new_requests", "tool_calls"):
            needed = [one[f"{cost}_per_attempt"] / one["chance_per_attempt"] if one["chance_per_attempt"] else math.inf for one in some]
            middle = median(needed) if needed else math.inf
            found[method][cost] = {"median": None if middle == math.inf else middle, "by_pair": [None if n == math.inf else n for n in needed]}
    return found


# --- Main program


def stand_in(names: list[str]) -> httpx.MockTransport:
    """A model that sends nothing. On a benchmark it makes the calls of the reference answers, one per reply."""
    if set(names) <= {"practice", "practice_checks"}:
        return practice.stand_in()
    if all(name.startswith(PUBLISHED) for name in names):
        from order_study import published

        return published.stand_in([database(name) for name in names])  # type: ignore[misc]
    public = json.loads(TRIAL.read_text(encoding="utf-8"))["public_runs"] if names == [SEEN] else None  # with them, some pairs go wrong
    answers = {(database(SEEN).system, database(SEEN).says[task][0]): (run["calls"], run["said"]) for task, run in public.items()} if public else {
        (source.system, source.says[task][0]): (source.tools.tasks[task], source.last_words.get(task) or "Done.") for source in map(database, names) for task in source.tasks
    }

    def answer(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        told = [message["content"] for message in body["messages"] if message["role"] == "tool"]
        calls, last_words = answers[body["messages"][0]["content"], body["messages"][1]["content"]]
        left = calls[len(told):]
        if left and NEW_ID in left[0][1].values():
            made = re.findall(r"^id_: '(\w+)'$", told[-1], re.MULTILINE)[0]
            left = [(left[0][0], {key: made if value == NEW_ID else value for key, value in left[0][1].items()})]
        reply = practice.chat_reply(body["model"], left[:1], last_words)
        if public:  # the technical test runs without --rehearse, and then the service has to give new replies
            whole = reply.json()
            whole["choices"][0]["message"]["reasoning_content"] = f"I follow seed {body.get('seed')}."
            reply = httpx.Response(200, json=whole)
        return reply

    return httpx.MockTransport(answer)


class TakesTime(httpx.BaseTransport):
    """A stand-in that needs a few milliseconds for a reply, as chance has it. If all replies came at once, every time would be 0, and no agents would overlap."""

    def __init__(self, inner: httpx.BaseTransport) -> None:
        self.inner, self.rng = inner, random.Random()

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        time.sleep(self.rng.uniform(0.002, 0.02))
        return self.inner.handle_request(request)


def known_database(name: str) -> str:
    if name.startswith(PUBLISHED):
        from order_study.published import names

        if name in names():
            return name
    elif name in (*NAMES, SEEN, "practice", "practice_checks"):
        return name
    raise argparse.ArgumentTypeError(f"there is no database {name!r}")


# --- The three questions of the new rules


def stage_answers(at: Context) -> dict[str, Any]:
    """L1a, L1b, L2 and L3 from the stages before. L2 and L3 are the two tests, and both together may be wrong in 5% of cases (rule 14).

    A stage that was not run has no results, and `not_run` names it. So the second model can have answers, too, although it has no L2 and no L3.
    """
    have = {stage: at.read(stage) if (at.out / f"{stage}.json").exists() else {} for stage in ("continue", "excess", "checks", "choose", "together", "again")}

    def about(name: str, stage: str, which: str = "summary") -> dict[str, Any]:
        return have[stage].get(which, {}).get(name) or {}  # type: ignore[no-any-return]

    found = {}
    for name in at.names:
        rates, checks, together = about(name, "continue"), about(name, "checks"), about(name, "together")
        right, change = together.get("errors"), checks.get("difference")
        if not right and have["together"]:
            right = {"verdict": NOT_TESTED, "claims": claims(lambda _level: NOT_TESTED)}
        # A test that could not be made counts as one that shows nothing. So the other one does not get easier.
        nothing = claims(lambda _level: NOT_TESTED)
        costs = {what: checks[what] for what in ("new_errors", "needless_refusals", "more_replies", "what_it_costs") if what in checks}
        beside = {
            "L1_without_A6": rates.get("another_number"), "L1_with_other_times_after_news": rates.get("with_other_times_after_news"), "L1_double_bookings_by_request": rates.get("double_bookings_by_request"),
            "L2_counted_otherwise": together.get("counted_otherwise"), "pairs_beside": about(name, "together", "summary_beside"), "against_filters": about(name, "together", "summary_against_filters"),
            "real_turns": about(name, "together", "summary_of_turns"), "the_same_runs_again": about(name, "again"), "L3_costs": costs, "L3_without_double_bookings": checks.get("without_double_bookings"),
        }
        found[name] = {
            "L1": {measure: rates[measure] for measure in (*MEASURES, "errors_without_news", CAN_MATTER, "over_kinds_of_pairs", "over_all_combinations", "with_other_times") if measure in rates},
            "L1b": about(name, "excess") or "no judge for two tasks", "L2": right or NOT_TESTED, "L3": change or NOT_TESTED, **{what: some for what, some in beside.items() if some},
            "what_holds": decide({"the forecast is": (right or {}).get("claims", nothing), "the checks": (change or {}).get("claims", nothing)}),
        }
    return {"answers": found, "not_run": [stage for stage, results in have.items() if not results], "left_out": have["choose"].get("left_out", [])}


def follow_stage(at: Context, stage: str, sample: Path | None = None) -> dict[str, Any]:
    if stage == "run":
        drawn = json.loads(sample.read_text()) if sample else at.read("draw")
        results = {"sample_sha256": hashlib.sha256(json.dumps(drawn["pairs"], sort_keys=True).encode()).hexdigest(), **stage_run(at, drawn["pairs"])}
    else:
        results = {"service": stage_service, "alone": stage_alone, "pairs": stage_pairs, "draw": stage_draw, "confirm": stage_confirm, "report": stage_report, "forecast": stage_forecast, "continue": stage_continue, "excess": stage_excess, "checks": stage_checks, "choose": stage_choose, "together": stage_together, "again": stage_again, "answers": stage_answers}[stage](at)
    log = at.model.log
    usages = [entry["usage"] for entry in log.replies.values()]
    results |= {
        "model": at.model_name, "model_answering": log.model, "replies": len(log.replies), "attempts": log.attempts,
        "tokens": {"prompt": sum(u.get("prompt_tokens", 0) for u in usages), "reply": sum(map(reply_tokens, usages))},
        "log_sha256": hashlib.sha256(log.path.read_bytes()).hexdigest() if log.path.exists() else None,
        **({"log_sha256_of_parts": {path.parent.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in parts}} if (parts := in_parts(log.path)) else {}),
    }
    at.write(stage, results)
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("stages", nargs="+", choices=STAGES, metavar="stage", help=f"{', '.join(STAGES)}. If you name several, those that are finished already are left out")
    parser.add_argument("--out", type=Path, required=True, help="folder of this model")
    parser.add_argument("--study", type=json.loads, required=True, help="JSON with the settings of the study. by_group, booking_apart and most_requests have no default")
    parser.add_argument("--databases", nargs="+", default=list(NAMES), type=known_database, metavar="NAME", help=f"{', '.join(NAMES)}, practice, practice_checks, or {PUBLISHED} and a model with published runs")
    parser.add_argument("--sample", type=Path, help="draw.json of the main model, for the other models")
    parser.add_argument("--allow-missing", action="store_true", help="go on although replies are missing, and report how many")
    add_provider_flags(parser)
    parser.add_argument("--parallel", type=int, default=6, help="requests to send at once")
    parser.add_argument("--machine", type=int, metavar="NUMBER", help="the model runs on this machine, which has this number, and we only have it for some hours (study_sessions.py)")
    parser.add_argument("--until", type=float, default=math.inf, metavar="SECONDS", help="start nothing new after this moment, in seconds since 1970")
    parser.add_argument("--hours-for-a-session", type=float, default=0.0, metavar="HOURS", help="begin a session of question L2 only if so much time is left")
    parser.add_argument("--l2-sessions", type=int, nargs="+", metavar="NUMBER", help="for `together`: make only these sessions of question L2. Teammates make the others (kaggle_parts.py)")
    parser.add_argument("--left-out", type=json.loads, default=[], metavar="JSON", help='for `choose`: the points that go because the hours are not enough, in the order of the rules, such as [{"point": 1, "hours_needed": 70, "hours_left": 60}]')
    parser.add_argument("--stored", action="store_true", help="for `together`, when all sessions are here: ask no model")
    args = parser.parse_args()
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")
    args.out, args.sample = args.out.resolve(), args.sample and args.sample.resolve()  # loading a benchmark changes the working directory for a moment
    try:
        study = Study(**args.study)
    except TypeError as problem:
        raise SystemExit(f"--study: {problem}") from None

    if (is_test := SEEN in args.databases) and len(args.databases) > 1:
        raise SystemExit(f"{SEEN} is only for the technical test, and no database of the study goes with it")

    live = [stage for stage in args.stages if stage not in OFFLINE and not (args.stored and stage == "together")]
    if args.stored and (live or args.l2_sessions):
        raise SystemExit(f"--stored asks no model, so it is not for {', '.join(live) or '--l2-sessions'}")
    if args.left_out and "choose" not in args.stages:
        raise SystemExit("--left-out is decided in the stage `choose`, before any agents of question L2 overlap")
    if args.l2_sessions and not set(args.l2_sessions) <= set(range(1, study.sessions + 1)):
        raise SystemExit(f"--l2-sessions: this study has sessions 1 to {study.sessions}")
    if args.rehearse:
        name, base_url, limits = REHEARSAL, args.base_url or "https://rehearsal.invalid/v1", Limits(float("inf"), 10**7, 0.0, 0.0)
        rules, provider = None, {}
        if live and args.machine is None:
            provider = {"base_url": base_url, "timeout": REPLY_TIMEOUT_S, "transport": TakesTime(stand_in(args.databases))}
    else:
        page = TEST_RULES if is_test else PROTOCOL
        if not page.exists():
            raise SystemExit(f"The rules are not frozen yet. Write {page.relative_to(ROOT)} first (step 4.16 of the checklist)")
        rules = page.read_text(encoding="utf-8").split("\n## Deviations")[0]
        if f"**Study: `{json.dumps(asdict(study), sort_keys=True)}`**" not in rules:
            raise SystemExit(f"{page.relative_to(ROOT)} does not name these settings of the study")
        name, base_url = args.model, args.base_url
        if live and args.machine is not None:
            check_named(name, args.options, page)
        elif live:
            headers, limits = live_provider(args, page)
            provider = {"base_url": base_url, "headers": headers, "timeout": REPLY_TIMEOUT_S}
            if "service" not in live:
                check_service(args.out)
    check_settings(args.out, {
        "model": name, "base_url": base_url, "options": args.options, "study": asdict(study), "databases": args.databases,
        "protocol_sha256": rules and hashlib.sha256(rules.encode()).hexdigest(),
    })
    at = Context(args.out, study, args.databases, name, args.options, label="rehearsal with a stand-in model, not data" if args.rehearse else "technical test, not data" if is_test else "order study", parallel=args.parallel, allow_missing=args.allow_missing)
    at.left_out = args.left_out
    at.l2_sessions = () if args.stored else args.l2_sessions and tuple(args.l2_sessions)
    if not live:
        try:
            follow_stages(at, args.stages, args.sample)
        except MadeElsewhere as reason:
            raise SystemExit(str(reason)) from None
        return
    start = None
    if args.machine is not None:
        at.machine, at.until, at.hours_for_a_session = args.machine, args.until, args.hours_for_a_session
        start = Start(args.out, args.machine, args.stages)  # before anything reads the logs, because it mends them
        provider, limits = check_own_server(args.out, start.number, base_url, name, args.options)
    with httpx.Client(**provider) as client:
        at.client, at.limits = client, limits
        try:
            follow_stages(at, args.stages, args.sample, needs_service=not args.rehearse)
        except MadeElsewhere as reason:
            print(f"This part is finished. {reason}")
            how = PART_FINISHED
        except TimeIsUp as reason:
            print(f"The time is up. {reason}. The same command goes on from here")
            how = "time is up"
        else:
            how = "finished"
    if start:
        start.ended(how)


def follow_stages(at: Context, stages: list[str], sample: Path | None, needs_service: bool = False) -> None:
    for stage in stages:
        if len(stages) > 1 and (at.out / f"{stage}.json").exists():  # it is written in one go and only when nothing is missing
            print(f"{stage}: finished already", flush=True)
            continue
        if time.time() >= at.until:
            raise TimeIsUp(f"`{stage}` has not begun")
        if needs_service and stage != "service" and stage not in OFFLINE:
            check_service(at.out)
        results = follow_stage(at, stage, sample)
        shown = {key: value for key, value in results.items() if key not in ("tasks", "pairs", "pairs_that_meet", "runs")}
        print(json.dumps(shown, indent=1, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()

"""What would have gone wrong if two recorded agents had worked at the same time (docs/recorded-runs.md).

No model is asked. The runs that three benchmarks publish are repeated on the benchmarks' own tools,
first alone and then two or more of the same model together, as long as no agent is told anything new.

    scripts/get_benchmarks.sh --recorded-runs
    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/study_recorded_runs.py runs/recorded-runs
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from statistics import fmean, median
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from dpor_explorer.lasting import explore_calls
from measure_original_tasks import WORKERS, _call
from measure_search_cost import save
from order_study import recorded
from order_study.databases import CHANGES_RECORDS, CHANGES_REPLY, Database, Judge, database
from order_study.measures import t_quantile
from order_study.recorded import Recorded, same_reply
from study_methods import AsWorkflow, number_of_orders
from study_orders import MEASURED, TIMINGS, Run, State, Steps, Timing, Unaware, share_a_written_record, timed_steps
from study_pairs import ALL_LOOKS, CHECKS, WriteChecks, effect_by_record
from workflow_specs.original_tools import ANSWER, AdapterFault, Changed
from workflow_specs.write_checks import CALENDAR, RECORD, Record, effect

SEED = "recorded-runs/1"
TIMED_RUNS = 200
WORKBENCH, AGENTDOJO, TAU2 = "WorkBench", "AgentDojo", "τ²-bench"
OTHER_REPLY, USABLE = "another reply than recorded", "usable"
RECORDED_TIMES = "recorded reply times"
ALL_CHECKS = (*CHECKS, ALL_LOOKS)
TWICE, GONE, NEITHER, MIXED = "two meetings at one time", "a change is gone", "a record as after neither turn", "part of each turn"
WRONG = (TWICE, GONE, NEITHER, MIXED)  # what is wrong with the records after an error. The first that fits
GROUP_SIZES, GROUPS = (3, 4, 5), 300  # of each size, for every database
MOST_CALLS = 20_000  # for one search with DPOR
MOST_STATES = 3_000  # up to about so many, a group is also searched by joining equal states


# --- One agent alone


class Alone(NamedTuple):
    """A usable run, repeated on the benchmark's tools."""

    run: Run
    records: list[str]  # the changed records before the first call and after each one
    touched: list[frozenset[str]]  # by each call
    written: list[frozenset[str]]  # by each call
    seconds: tuple[float, ...]  # when each call was made, if the benchmark wrote it down
    must_be_current: frozenset[Record]  # what the write checks look at when this agent changes something
    changes: frozenset[Record]  # what counts as changed for them


def replay(source: Database, recorded_run: Recorded) -> Alone | None:
    """The same calls on the benchmark's tools. Nothing if a tool says something else than in the recording."""
    texts, told, changed, refused, records = [], [], {}, 0, ["{}"]
    reads, writes, current, changes = [], [], set(), set()  # type: ignore[var-annotated]
    for call, text in zip(recorded_run.calls, recorded_run.texts, strict=True):
        reply = source.tools.call(changed, *call)
        if not same_reply(text, reply.text):
            return None
        if source.tools.only_looks(call[0]) and not source.tools.same_records(changed, reply.changed):
            raise AdapterFault(f"{call[0]} changed something, and we thought that it only looks")
        means = effect(changed, reply.changed, call, reply.text) if source.benchmark == WORKBENCH else effect_by_record(reply.reads, reply.writes)
        current |= means.must_be_current[RECORD] | means.must_be_current[CALENDAR]
        changes |= means.changed
        reads.append(reply.reads)
        writes.append(reply.writes)
        texts.append(reply.text)
        told.append(source.tools.told(reply))
        changed, refused = reply.changed, refused + reply.refused
        records.append(json.dumps(changed, sort_keys=True))
    run = Run(
        recorded_run.calls, texts, told, frozenset().union(*reads), frozenset().union(*writes), changed, refused,
        recorded_run.replies, "", recorded_run.said, recorded_run.thinks,
    )
    return Alone(run, records, [r | w for r, w in zip(reads, writes)], writes, recorded_run.seconds, frozenset(current), frozenset(changes))


class Member(NamedTuple):
    """One model's run of one task."""

    model: str
    trial: int
    alone: int  # its place in the list of different runs
    right: bool


class Runs(NamedTuple):
    alone: list[Alone]  # every different run once, because models often do the same
    of: dict[tuple[str, str], list[Member]]  # by database and task


def read_model(job: tuple[str, str]) -> tuple[list[tuple[str, str, str, int, bool, bool | None]], dict[tuple[str, str, int], Alone]]:
    """What became of each run of a model, and the usable ones."""
    benchmark, model = job
    if benchmark == WORKBENCH:
        some = recorded.workbench_runs(model, recorded.workbench_models()[model], database("workbench").tools.texts)  # type: ignore[attr-defined]
    elif benchmark == AGENTDOJO:
        some = recorded.agentdojo_runs(model)
    else:
        some = recorded.tau2_runs(model, recorded.tau2_files()[model])
    kept, fates = {}, []
    for run in some:
        source = database(run.database)
        if run.task not in source.says:
            continue  # the study leaves this task out
        alone = None if run.note else replay(source, run)
        done = alone is not None and source.done(run.task, run.said, run.calls, alone.run.changed)
        fates.append((run.database, run.task, run.note or (USABLE if alone else OTHER_REPLY), run.trial, done, run.verdict))
        if alone:
            kept[run.database, run.task, run.trial] = alone
    return fates, kept


def kept_once(alone: Alone) -> Alone:
    """Many runs hold the same long texts. Every text is kept in memory once."""
    run = alone.run._replace(**{field: [sys.intern(str(text)) for text in getattr(alone.run, field)] for field in ("texts", "told")})
    return alone._replace(run=run, records=[sys.intern(str(records)) for records in alone.records])


def everything(pool: ProcessPoolExecutor, benchmarks: Iterable[str]) -> tuple[Runs, dict[str, dict[str, Any]]]:
    """All usable runs, and per model and database how many there are."""
    jobs = [(b, m) for b in benchmarks for m in {WORKBENCH: recorded.workbench_models, AGENTDOJO: recorded.agentdojo_models, TAU2: recorded.tau2_files}[b]()]
    runs, places, counts = Runs([], {}), {}, {}  # type: ignore[var-annotated]
    for (_benchmark, model), (fates, kept) in zip(jobs, pool.map(read_model, jobs)):
        by_database = defaultdict(list)
        for name, *fate in fates:
            by_database[name].append(fate)
        for name, some in by_database.items():
            usable = [(done, verdict) for _task, what, _trial, done, verdict in some if what == USABLE]
            enough = 2 * len(usable) >= len(some)
            counts.setdefault(name, {})[model] = {
                "runs": len(some), "what_became_of_them": dict(sorted(Counter(what for _task, what, *_rest in some).items())), "left_out": not enough,
                "right": sum(done and verdict is not False for done, verdict in usable),
                "only_we_say_right": sum(done and verdict is False for done, verdict in usable),
                "only_the_benchmark_says_right": sum(verdict is True and not done for done, verdict in usable),
            }
            for task, what, trial, done, verdict in some:
                if what == USABLE and enough:
                    alone = kept[name, task, trial]
                    same = json.dumps([name, task, alone.run.calls, alone.run.thinks, alone.seconds], sort_keys=True)
                    if same not in places:
                        places[same] = len(runs.alone)
                        runs.alone.append(kept_once(alone))
                    runs.of.setdefault((name, task), []).append(Member(model, trial, places[same], done and verdict is not False))
    return runs, counts


# --- Two agents


def nothing_happens(source: Database, one: Alone, other: Alone) -> bool:
    """A quick check that finds most pairs whose order cannot matter: every call hears the same, whatever the other agent has done by
    then, and both ways to each state lead to the same records. If it says no, every order has to be followed."""
    calls = [[json.dumps(call) for call in alone.run.calls] for alone in (one, other)]
    so_far = [[frozenset().union(*alone.written[:n]) for n in range(len(alone.written) + 1)] for alone in (one, other)]

    def goes_on(who: int, made: int, others: int, changed: str) -> str | None:
        """The records after one more call, or nothing if it hears something else than alone."""
        alone = (one, other)[who]
        if not alone.written[made] and not alone.touched[made] & so_far[1 - who][others]:
            return changed  # it only reads, and nothing that it reads has changed
        _text, told, after, _refused = _call(source.tools, changed, calls[who][made])
        return after if told == alone.run.told[made] else None

    row = other.records  # after so many calls of the other agent, for the number of calls that the first one has made
    for made in range(len(calls[0])):
        below = [one.records[made + 1]]
        for others in range(1, len(row)):
            after = goes_on(0, made, others, row[others])
            if after is None or after != goes_on(1, others - 1, made + 1, below[-1]):
                return False
            below.append(after)
        row = below
    return True


def what_happens(alone: Unaware) -> str:
    """What some order changes first: a reply, only the final records, or nothing."""
    if len(alone.settled) < len(alone.ends):
        return CHANGES_REPLY
    return CHANGES_RECORDS if len(set(alone.ends.values())) > 1 else ""


def recorded_steps(alone: Unaware, seconds: tuple[tuple[float, ...], ...]) -> Steps:
    """Every agent makes its calls at the times at which it made them alone. After news this is only a guess, and nothing is read off such a run."""
    state, steps = alone.start, []
    while moves := alone.moves[state]:
        made = [count for count, _known in json.loads(state)[1:]]
        agent = min(moves, key=lambda agent: (seconds[agent][made[agent]], agent))
        steps.append((state, agent))
        state = moves[agent].after
    return steps


def what_is_wrong(found: str, turns: list[str], twice: bool) -> str:
    """The records after an error next to the right ones after both turns, all as WorkBench's grader sees them."""

    def split(records: str) -> tuple[dict[tuple[str, str], str], Counter[tuple[str, str]]]:
        old, new = {}, Counter()  # type: ignore[var-annotated]
        for table, record, row in json.loads(records):
            if record == "new":
                new[table, json.dumps(row, sort_keys=True)] += 1
            else:
                old[table, record] = json.dumps(row, sort_keys=True)
        return old, new

    if twice:
        return TWICE
    (now, made), *right = map(split, (found, *turns))
    places = set().union(now, *(old for old, _new in right))
    strange = [(now.get(place), {old.get(place) for old, _new in right}) for place in places if now.get(place) not in {old.get(place) for old, _new in right}]
    in_both, in_some = right[0][1] & right[1][1], right[0][1] | right[1][1]
    if in_both - made or any(None not in after and (state is None or len(after) == 1) for state, after in strange):
        return GONE  # both turns change this record, and here it is as at the start, or not as after both turns
    return NEITHER if strange or made - in_some else MIXED


def shares(alone: Unaware, orders: list[Steps], errors: dict[State, str], checks: WriteChecks | None) -> dict[str, float]:
    """What part of these orders ends in an error, or tells an agent something new, and what the write checks would do in the others."""
    ways = Counter(tuple(agent for _state, agent in steps) for steps in orders)
    by_way = {tuple(agent for _state, agent in steps): steps for steps in orders}
    found: Counter[str] = Counter()
    for way, times in ways.items():
        steps = by_way[way]
        end = alone.end(steps)
        news, error = end not in alone.settled, end in errors
        found["news"] += news * times
        found["error"] += error * times
        found["error_or_news"] += (error or news) * times
        kind = errors.get(end) if checks else None
        if kind:
            found[f"error, {kind}"] += times
        if checks and not news:
            for name in checks.stopped(steps):
                found[f"{'error' if error else 'needlessly'}_stopped_by_{name}"] += times
                if kind:
                    found[f"error, {kind}, stopped_by_{name}"] += times
    return {name: times / len(orders) for name, times in sorted(found.items()) if times}


def two_agents(
    source: Database, one: Alone, other: Alone, both_right: bool, timings: Callable[[str], list[Timing]], judge: Callable[[], Judge | None],
    answers: Callable[[], list[Changed]] = list,
) -> dict[str, Any]:
    """What the runs of two agents say about the same agents at the same time. Empty if order cannot matter and no check would refuse a call."""
    could_refuse = both_right and bool(one.must_be_current & other.changes or other.must_be_current & one.changes)
    if not share_a_written_record(one.run, other.run) or not could_refuse and nothing_happens(source, one, other):
        return {}
    alone = Unaware(source, one.run, other.run)
    found: dict[str, Any] = {"meets": what_happens(alone)}
    if not both_right or not (found["meets"] or could_refuse):
        return found
    odd = {state for state, result in alone.settled.items() if not alone.explained(result)}
    known = judge() if odd else None
    errors = dict.fromkeys(sorted(state for state in odd if not known or not known(alone.ends[state], [], [], {})), "")
    checks = WriteChecks(source, alone, ALL_CHECKS)
    found |= {"no_turn_explains_it": bool(odd), "at_risk": bool(errors)}
    if errors and (right := answers()):
        clashes = source.tools.double_bookings  # type: ignore[attr-defined]
        turns, usual = [source.result(changed) for changed in right], max(map(clashes, right))
        errors = {state: what_is_wrong(alone.ends[state], turns, clashes(alone.changed(state)) > usual) for state in errors}
        found["what_is_wrong"] = [kind for kind in WRONG if kind in errors.values()]
    found[MEASURED] = shares(alone, [timed_steps(alone, timing) for timing in timings(MEASURED)], errors, checks)
    if errors:
        found |= {kind: shares(alone, [timed_steps(alone, timing) for timing in timings(kind)], errors, None) for kind in TIMINGS if kind != MEASURED}
        found["still_at_risk_with"] = [name for name in ALL_CHECKS if checks.let_pass(name, errors)]
    if one.seconds and other.seconds:
        found[RECORDED_TIMES] = shares(alone, [recorded_steps(alone, (one.seconds, other.seconds))], errors, checks)
    return found


RUNS = Runs([], {})  # in a worker process


def take(runs: Runs) -> None:
    global RUNS
    RUNS = runs


class PairJob(NamedTuple):
    database: str
    task: str
    others: tuple[str, ...]
    timed_runs: int = TIMED_RUNS


def pairs_of(job: PairJob) -> list[tuple[str, dict[tuple[int, int], dict[str, Any]]]]:
    """For every other task, what happens between the different runs that one and the same model could have made."""
    source, found = database(job.database), []
    for other in job.others:
        together: dict[tuple[int, int], bool] = defaultdict(bool)
        by_model = defaultdict(list)
        for member in RUNS.of[job.database, other]:
            by_model[member.model].append(member)
        for one in RUNS.of[job.database, job.task]:
            for two in by_model[one.model]:
                together[one.alone, two.alone] |= one.right and two.right
        known: dict[Any, Any] = {}

        def timings(kind: str) -> list[Timing]:
            """The same for every model."""
            if kind not in known:
                known[kind] = [Timing(f"{SEED}/{job.database}/{job.task}/{other}", number, kind) for number in range(job.timed_runs)]
            return known[kind]

        def judge() -> Judge | None:
            if None not in known:
                known[None] = source.judge(job.task, other) if source.judge and source.benchmark in (WORKBENCH, "practice") else None
            return known[None]

        def answers() -> list[Changed]:
            if ANSWER not in known:
                known[ANSWER] = source.answers_in_turn(job.task, other) if source.answers_in_turn else []
            return known[ANSWER]

        rows = {(a, b): two_agents(source, RUNS.alone[a], RUNS.alone[b], right, timings, judge, answers) for (a, b), right in sorted(together.items())}
        found.append((other, {ids: row for ids, row in rows.items() if row}))
    return found


class Sums:
    """Sums over the pairs of one model on one database. They remember the groups of both tasks, so that any group can be left out again.

    A group is a template of WorkBench, and elsewhere a single task. A task takes part in many pairs, so
    the pairs are not independent, but the groups are.
    """

    def __init__(self, groups: Iterable[str]) -> None:
        self.groups = sorted(set(groups))
        self.all: Counter[str] = Counter()
        self.of: dict[str, Counter[str]] = {group: Counter() for group in self.groups}  # sums over the pairs with a task of this group

    def add(self, pair: tuple[str, str], what: str, value: float) -> None:
        self.all[what] += value  # type: ignore[assignment]
        for group in set(pair):
            self.of[group][what] += value  # type: ignore[assignment]

    def ratio(self, what: str, per: str, without: str = "") -> float | None:
        left_out = self.of[without] if without else Counter()
        below = self.all[per] - left_out[per]
        return (self.all[what] - left_out[what]) / below if below > 1e-9 else None


def with_interval(estimate: Callable[[str], float | None], groups: list[str]) -> dict[str, Any]:
    """An estimate and its 95% interval, from leaving out one group at a time (jackknife) and the t distribution."""
    value = estimate("")
    without = [found for group in groups if (found := estimate(group)) is not None]
    if value is None or len(without) < len(groups) or len(groups) < 3:
        return {"value": value, "interval_95": None}
    number, middle = len(groups), fmean(without)
    wide = t_quantile(0.975, number - 1) * math.sqrt((number - 1) / number * sum((one - middle) ** 2 for one in without))
    return {"value": value, "interval_95": [max(0.0, value - wide), min(1.0, value + wide)]}  # these are all shares


NOTHING = 1e-12  # a smaller share is a rounding error. The smallest real one is one error in 200 runs of 200,000 pairs


def on_a_log_scale(estimate: Callable[[str], float | None], groups: list[str]) -> list[float] | None:
    """The same jackknife for the logarithm. Its upper end is farther away than the lower one, and it never reaches 0."""
    value, without = estimate(""), [estimate(group) for group in groups]
    if value is None or any(one is None or one < NOTHING for one in (value, *without)):
        return None
    logs, number = [math.log(one) for one in without if one], len(groups)
    middle = fmean(logs)
    wide = t_quantile(0.975, number - 1) * math.sqrt((number - 1) / number * sum((one - middle) ** 2 for one in logs))
    return [value * math.exp(-wide), min(1.0, value * math.exp(wide))]


def mean_of(models: list[Sums], what: str, per: str) -> Callable[[str], float | None]:
    """The average of all models that have such pairs. Every model counts the same."""

    def estimate(without: str) -> float | None:
        some = [found for sums in models if (found := sums.ratio(what, per, without)) is not None]
        return fmean(some) if some else None

    return estimate


class Counted(NamedTuple):
    sums: dict[str, dict[str, Sums]]  # by database and model
    rows: dict[tuple[str, str, str], dict[tuple[int, int], dict[str, Any]]]  # by database and pair of tasks


def group_of(source: Database, task: str) -> str:
    return source.kinds.get(task, task)


def count_pairs(pool: ProcessPoolExecutor, runs: Runs, timed_runs: int, say: Callable[[str], None] = lambda _what: None) -> Counted:
    """All pairs of different tasks, for every model."""
    names = list(dict.fromkeys(name for name, _task in runs.of))
    tasks = {name: [task for task in database(name).says if (name, task) in runs.of] for name in names}
    jobs = [
        PairJob(name, task, tuple(other for other in some[n + 1 :] if frozenset((task, other)) not in database(name).same_job), timed_runs)
        for name, some in tasks.items() for n, task in enumerate(some)
    ]
    jobs = [part for job in jobs if job.others for part in (job._replace(others=job.others[n : n + 100]) for n in range(0, len(job.others), 100))]
    sums = {name: {m.model: Sums(group_of(database(name), task) for task in some) for task in some for m in runs.of[name, task]} for name, some in tasks.items()}
    rows = {}
    for number, (job, found) in enumerate(zip(jobs, pool.map(pairs_of, jobs, chunksize=4)), 1):
        if number % 250 == 0:
            say(f"{number} of {len(jobs)} parts of the pairs")
        for other, together in found:
            pair = (job.task, other)
            add_pair(sums[job.database], runs, database(job.database), pair, together)
            if together:
                rows[job.database, *pair] = together
    return Counted(sums, rows)


def add_pair(sums: dict[str, Sums], runs: Runs, source: Database, pair: tuple[str, str], together: dict[tuple[int, int], dict[str, Any]]) -> None:
    groups = (group_of(source, pair[0]), group_of(source, pair[1]))
    by_model: dict[str, list[list[Member]]] = defaultdict(lambda: [[], []])
    for side, task in enumerate(pair):
        for member in runs.of[source.name, task]:
            by_model[member.model][side].append(member)
    for model, (ones, others) in by_model.items():
        ways = [(together.get((one.alone, other.alone), {}), one.right and other.right) for one in ones for other in others]
        if not ways:
            continue
        add = sums[model].add
        add(groups, "pairs", 1)
        for kind in {row["meets"] for row, _right in ways if row.get("meets")}:
            add(groups, kind, fmean(row.get("meets") == kind for row, _right in ways))
        add(groups, "meets", fmean(bool(row.get("meets")) for row, _right in ways))
        if not (rows := [row for row, right in ways if right]):
            continue
        add(groups, "right_alone", 1)
        for what in ("at_risk", "no_turn_explains_it"):
            add(groups, what, any(row.get(what) for row in rows))
        for name in ALL_CHECKS:
            add(groups, f"at_risk_with_{name}", any(name in row.get("still_at_risk_with", ()) for row in rows))
        for kind in (*TIMINGS, RECORDED_TIMES):
            for what in {what for row in rows for what in row.get(kind, {})}:
                add(groups, f"{kind}: {what}", fmean(row.get(kind, {}).get(what, 0.0) for row in rows))


# --- Do better models go wrong less often?


def ranks(values: list[float]) -> list[float]:
    """Equal values share their average rank."""
    order, found = sorted(range(len(values)), key=values.__getitem__), [0.0] * len(values)
    start = 0
    while start < len(order):
        end = start
        while end + 1 < len(order) and values[order[end + 1]] == values[order[start]]:
            end += 1
        for place in order[start : end + 1]:
            found[place] = (start + end) / 2
        start = end + 1
    return found


def spearman(one: list[float], other: list[float], permutations: int = 20_000) -> dict[str, float]:
    """The rank correlation, and how often chance alone gives one that is at least as far from zero."""

    def correlation(a: list[float], b: list[float]) -> float:
        mean = (len(a) - 1) / 2
        spread = math.sqrt(sum((x - mean) ** 2 for x in a) * sum((y - mean) ** 2 for y in b))
        return sum((x - mean) * (y - mean) for x, y in zip(a, b)) / spread if spread else 0.0

    a, b, rng = ranks(one), ranks(other), random.Random(SEED)
    found, as_far = correlation(a, b), 1
    for _ in range(permutations):
        rng.shuffle(b)
        as_far += abs(correlation(a, b)) >= abs(found) - 1e-12
    return {"correlation": found, "p": as_far / (permutations + 1), "models": len(one)}


def better_and_safer(name: str, runs: Runs, counted: Counted, counts: dict[str, dict[str, Any]], common: float = 0.75) -> dict[str, Any]:
    """The share of tasks that a model does right alone, against its overlap errors: over all its pairs, and over pairs that most models did right."""
    source, sums = database(name), counted.sums[name]
    models = sorted(sums)
    skill = [counts[name][model]["right"] / counts[name][model]["what_became_of_them"][USABLE] for model in models]
    right = {task: {m.model for m in runs.of[name, task] if m.right} for task in source.says if (name, task) in runs.of}
    same = {model: Sums(group_of(source, task) for task in right) for model in models}
    number = 0
    for pair in combinations(right, 2):
        able = right[pair[0]] & right[pair[1]]
        if len(able) >= common * len(models) and frozenset(pair) not in source.same_job:
            number += 1
            groups, together = (group_of(source, pair[0]), group_of(source, pair[1])), counted.rows.get((name, *pair), {})
            for model in able:
                ones, others = ([m.alone for m in runs.of[name, task] if m.model == model and m.right] for task in pair)
                rows = [together.get((a, b), {}) for a in ones for b in others]
                same[model].add(groups, "right_alone", 1)
                same[model].add(groups, "at_risk", any(row.get("at_risk") for row in rows))
                same[model].add(groups, f"{MEASURED}: error", fmean(row.get(MEASURED, {}).get("error", 0.0) for row in rows))
    found: dict[str, Any] = {"right_alone": dict(zip(models, skill)), "number_of_common_pairs": number}
    for label, table in (("all_pairs", sums), ("common_pairs", same)):
        for measure, what, per in (("at_risk", "at_risk", "right_alone"), ("chance", f"{MEASURED}: error", "right_alone"), ("chance_at_risk", f"{MEASURED}: error", "at_risk")):
            known = [(able, value) for able, model in zip(skill, models) if (value := table[model].ratio(what, per)) is not None]
            if len(known) > 2:
                found.setdefault(label, {})[measure] = {**spearman([a for a, _v in known], [v for _a, v in known]), "lowest": min(v for _a, v in known), "highest": max(v for _a, v in known)}
    return found


# --- Three and more agents


class GroupJob(NamedTuple):
    database: str
    model: str
    tasks: tuple[str, ...]
    alone: tuple[int, ...]


class TooLong(Exception):
    """DPOR needs more calls than we allow."""


class Followed(NamedTuple):
    odd: bool  # does some order end in a way that no turn explains?
    news: bool  # does some order tell an agent something new?
    calls: int
    orders: int
    searches: int  # more than one if two calls conflict only in some states (docs/dpor-for-tool-calls.md)


@lru_cache(maxsize=50_000)
def follow_with_dpor(name: str, alone: tuple[int, ...]) -> Followed | None:
    """Every order of these agents, except those that only swap calls that do not affect each other. Nothing if that takes too many calls."""
    source, runs = database(name), [RUNS.alone[n].run for n in alone]
    agents = Unaware(source, *runs, every_order=False)

    def arrive(_state: State) -> None:
        if workflow.tool_calls > MOST_CALLS:
            raise TooLong

    workflow = AsWorkflow(agents, sum(len(run.calls) for run in runs), arrive)
    try:
        summary, searches = explore_calls(workflow)
    except TooLong:
        return None
    settled = {agents.ends[state] for state in workflow.ends if agents.is_settled(state)}
    return Followed(any(not agents.explained(result) for result in settled), any(not agents.is_settled(state) for state in workflow.ends), workflow.tool_calls, summary.schedules_explored, searches)


def look_at_group(job: GroupJob) -> dict[str, Any]:
    """Is there an order that no turn explains, although every order of every smaller part of the group is explained?"""
    found: dict[str, Any] = {"database": job.database, "model": job.model, "tasks": list(job.tasks)}
    whole = follow_with_dpor(job.database, job.alone)
    if whole:
        found |= {"no_turn_explains_it": whole.odd, "news": whole.news, "calls_with_dpor": whole.calls, "orders_with_dpor": whole.orders, "searches_with_dpor": whole.searches}
    runs = [RUNS.alone[n].run for n in job.alone]
    if math.prod(len(run.calls) + 1 for run in runs) <= MOST_STATES:
        joined = Unaware(database(job.database), *runs)
        found |= {"calls_if_equal_states_are_joined": sum(map(len, joined.moves.values())), "orders": number_of_orders(joined)}
        odd = any(not joined.explained(result) for result in joined.settled.values())
        if whole and (odd, len(joined.settled) < len(joined.ends)) != (whole.odd, whole.news):
            found["fault"] = "DPOR and the full search disagree"
        found["no_turn_explains_it"] = odd
    if found.get("no_turn_explains_it"):
        for size in range(2, len(job.alone)):
            parts = [follow_with_dpor(job.database, part) for part in combinations(job.alone, size)]
            if any(part and part.odd for part in parts):
                found["smallest_part"] = size
                break
            if None in parts:
                return found  # we cannot tell whether the group is new
        else:
            found["smallest_part"] = len(job.alone)
    return found


def draw_groups(name: str, runs: Runs, counted: Counted, number: int = GROUPS) -> list[GroupJob]:
    """Groups of one model in which order can matter between each task and at least one other. Every agent did its task right alone."""
    meets: dict[str, dict[tuple[str, int], set[tuple[str, int]]]] = defaultdict(lambda: defaultdict(set))
    for (database_, a, b), together in counted.rows.items():
        if database_ == name:
            for one in runs.of[name, a]:
                for other in runs.of[name, b]:
                    if one.model == other.model and one.right and other.right and together.get((one.alone, other.alone), {}).get("meets"):
                        meets[one.model][a, one.alone].add((b, other.alone))
                        meets[one.model][b, other.alone].add((a, one.alone))
    edges = [(model, one, other) for model, some in sorted(meets.items()) for one in sorted(some) for other in sorted(some[one]) if one < other]
    rng, drawn = random.Random(f"{SEED}/groups/{name}"), []
    for size in GROUP_SIZES:
        seen: set[tuple[str, frozenset[tuple[str, int]]]] = set()
        for _ in range(20 * number if edges else 0):
            if len(seen) == number:
                break
            model, *group = rng.choice(edges)
            while len(group) < size:
                have = {task for task, _alone in group}
                near = sorted({new for member in group for new in meets[model][member] if new[0] not in have})
                if not near:
                    break
                group.append(rng.choice(near))
            if len(group) == size and (key := (model, frozenset(group))) not in seen:
                seen.add(key)
                members = sorted(group)
                drawn.append(GroupJob(name, model, tuple(task for task, _alone in members), tuple(alone for _task, alone in members)))
    return drawn


# --- Report

MEASURES = {  # name: (what is added up, per what)
    "order_can_matter": ("meets", "pairs"), "order_changes_a_reply": (CHANGES_REPLY, "pairs"), "order_changes_only_the_records": (CHANGES_RECORDS, "pairs"),
    "no_turn_explains_it": ("no_turn_explains_it", "right_alone"), "at_risk": ("at_risk", "right_alone"),
    "chance": (f"{MEASURED}: error", "right_alone"), "news": (f"{MEASURED}: news", "right_alone"), "upper_bound": (f"{MEASURED}: error_or_news", "right_alone"),
    **{f"chance_at_risk, {kind}": (f"{kind}: error", "at_risk") for kind in (*TIMINGS, RECORDED_TIMES)},
    **{f"at_risk_with_check, {name}": (f"at_risk_with_{name}", "at_risk") for name in ALL_CHECKS},
    **{f"errors_stopped_by_check, {name}": (f"{MEASURED}: error_stopped_by_{name}", f"{MEASURED}: error") for name in ALL_CHECKS},
    **{f"needlessly_stopped_by_check, {name}": (f"{MEASURED}: needlessly_stopped_by_{name}", "right_alone") for name in ALL_CHECKS},
    **{f"share_of_errors, {kind}": (f"{MEASURED}: error, {kind}", f"{MEASURED}: error") for kind in WRONG},
    **{f"errors_stopped_by_check, {name}, {kind}": (f"{MEASURED}: error, {kind}, stopped_by_{name}", f"{MEASURED}: error, {kind}") for kind in WRONG for name in ALL_CHECKS},
}


def about_database(name: str, runs: Runs, counted: Counted) -> dict[str, Any]:
    """The average of the models with an interval, every model by itself, and which pairs are at risk."""
    source, sums = database(name), counted.sums[name]
    models, groups = [sums[model] for model in sorted(sums)], next(iter(sums.values())).groups
    present = {what for table in models for what in table.all}
    shown = {measure: how for measure, how in MEASURES.items() if how[0] in present and how[1] in present}
    at_risk: dict[tuple[str, str], int] = {}
    kinds: dict[tuple[str, ...], Counter[str]] = defaultdict(Counter)
    for (database_, a, b), together in counted.rows.items():
        if database_ == name:
            able = {one.model for one in runs.of[name, a] for other in runs.of[name, b] if one.model == other.model and one.right and other.right}
            hit = {
                one.model for one in runs.of[name, a] for other in runs.of[name, b]
                if one.model == other.model and one.right and other.right and together.get((one.alone, other.alone), {}).get("at_risk")
            }
            if hit:
                at_risk[a, b] = len(hit)
                kinds[source.kind((a, b))].update({"at_risk": len(hit), "right_alone": len(able)})
    return {
        "models": len(models), "groups_of_tasks": len(groups), "models_with_pairs_at_risk": sum(table.all["at_risk"] > 0 for table in models),
        "mean_of_the_models": {measure: with_interval(mean_of(models, *how), groups) for measure, how in shown.items()},
        "by_model": {
            model: {
                **{f"number_of_pairs{label}": round(sums[model].all[what]) for label, what in (("", "pairs"), ("_right_alone", "right_alone"), ("_at_risk", "at_risk"))},
                **{measure: sums[model].ratio(*how) for measure, how in shown.items()},
                "interval_95_of_at_risk": with_interval(mean_of([sums[model]], "at_risk", "right_alone"), groups)["interval_95"],
            }
            for model in sorted(sums)
        },
        "pairs_at_risk_with_some_model": len(at_risk),
        "kinds_of_pairs_most_often_at_risk": [
            {"kinds": list(kind), **found} for kind, found in sorted(kinds.items(), key=lambda item: (-item[1]["at_risk"], item[0]))[:20]
        ],
    }


def every_pair_at_risk(runs: Runs, counted: Counted) -> list[dict[str, Any]]:
    """Every pair of tasks with an overlap error in some model: how many models did both right alone, and which would go wrong how often."""
    found = []
    for (name, a, b), together in counted.rows.items():
        chances: dict[str, list[float]] = defaultdict(list)
        at_risk = set()
        for one in runs.of[name, a]:
            for other in runs.of[name, b]:
                if one.model == other.model and one.right and other.right:
                    row = together.get((one.alone, other.alone), {})
                    chances[one.model].append(row.get(MEASURED, {}).get("error", 0.0))
                    at_risk |= {one.model} if row.get("at_risk") else set()
        if at_risk:
            wrong = [kind for kind in WRONG if any(kind in row.get("what_is_wrong", ()) for row in together.values())]
            kinds = database(name).kinds
            found.append({
                "database": name, "tasks": [a, b], **({"templates": [kinds[a], kinds[b]]} if kinds else {}),
                "right_alone": len(chances), **({"what_is_wrong": wrong} if wrong else {}),
                "chance": {model: fmean(chances[model]) for model in sorted(at_risk)},
            })
    return found


def about_groups(looked: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    found = {}
    for name in dict.fromkeys(row["database"] for row in looked):
        for size in GROUP_SIZES:
            some = [row for row in looked if row["database"] == name and len(row["tasks"]) == size]
            both = [row for row in some if "calls_with_dpor" in row and "orders" in row]
            told = [row for row in some if "smallest_part" in row]
            found[f"{name}, {size} agents"] = {
                "groups": len(some), "searched_with_dpor": sum("calls_with_dpor" in row for row in some), "searched_again_for_a_late_conflict": sum(row.get("searches_with_dpor", 1) > 1 for row in some), "searched_by_joining_equal_states": sum("orders" in row for row in some),
                "searched_in_neither_way": sum("no_turn_explains_it" not in row for row in some),
                "no_turn_explains_some_order": sum(bool(row.get("no_turn_explains_it")) for row in some),
                "smallest_part_with_such_an_order": {str(part): n for part, n in sorted(Counter(row["smallest_part"] for row in told).items())},
                "searched_in_both_ways": len(both),
                **({f"median_{what}": median(row[what] for row in both) for what in ("orders", "orders_with_dpor", "calls_with_dpor", "calls_if_equal_states_are_joined")} if both else {}),
            }
    return found


def report(runs: Runs, counts: dict[str, dict[str, Any]], counted: Counted, looked: list[dict[str, Any]]) -> dict[str, Any]:
    found: dict[str, Any] = {"runs": counts, "databases": {name: about_database(name, runs, counted) for name in counted.sums}, "groups": about_groups(looked)}
    if "workbench" in counted.sums:
        some = counts["workbench"].values()
        usable = sum(one["what_became_of_them"].get(USABLE, 0) for one in some) / sum(one["runs"] for one in some)
        at_risk = found["databases"]["workbench"]["models_with_pairs_at_risk"]
        found["better_models"] = better_and_safer("workbench", runs, counted, counts)
        found["can_carry_the_paper"] = {"share_of_runs_usable": usable, "models_with_pairs_at_risk": at_risk, "yes": usable >= 0.75 and at_risk >= 18}
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path)
    parser.add_argument("--benchmarks", nargs="+", choices=(WORKBENCH, AGENTDOJO, TAU2), default=(WORKBENCH, AGENTDOJO, TAU2))
    parser.add_argument("--timed-runs", type=int, default=TIMED_RUNS)
    parser.add_argument("--groups", type=int, default=GROUPS, help="of each size, for every database")
    parser.add_argument("--workers", type=int, default=WORKERS)
    args = parser.parse_args()
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")
    started = time.time()

    def say(what: str) -> None:
        print(f"{time.time() - started:6.0f} s  {what}", flush=True)

    with ProcessPoolExecutor(args.workers) as pool:
        runs, counts = everything(pool, args.benchmarks)
    say(f"{sum(map(len, runs.of.values()))} usable runs, {len(runs.alone)} of them different")
    with ProcessPoolExecutor(args.workers, initializer=take, initargs=(runs,)) as pool:
        counted = count_pairs(pool, runs, args.timed_runs, say)
        say(f"{sum(round(table.all['pairs']) for some in counted.sums.values() for table in some.values())} pairs")
        looked = list(pool.map(look_at_group, [job for name in counted.sums for job in draw_groups(name, runs, counted, args.groups)], chunksize=4))
        say(f"{len(looked)} groups")
    if faults := [row for row in looked if "fault" in row]:
        raise SystemExit(f"{len(faults)} groups with a fault, such as {faults[0]}")
    settings = {"seed": SEED, "timed_runs": args.timed_runs, "groups_per_size": args.groups, "most_calls_with_dpor": MOST_CALLS, "most_states": MOST_STATES}
    save(args.out / "report.json", Path(__file__), {"settings": settings, **report(runs, counts, counted, looked)})
    lines = ",\n".join(json.dumps(pair, ensure_ascii=False) for pair in every_pair_at_risk(runs, counted))
    (args.out / "pairs-at-risk.json").write_text(f"[\n{lines}\n]\n", encoding="utf-8")
    say(f"written to {args.out}")


if __name__ == "__main__":
    main()

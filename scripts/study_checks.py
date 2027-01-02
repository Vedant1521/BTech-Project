"""What do the two simple write checks change? (L3 and rule 9 of docs/order-study-rules-draft.md)

One more stage of scripts/run_order_study.py, after `forecast`:

    checks      drawn runs once without checks and once with tools that refuse an outdated change

Both agents begin with their runs alone. A run is the same with and without checks as long as no tool says
anything new and no check refuses a call. The runs alone tell, for free, which runs these are. So only three
kinds of runs can end differently, and some of each are drawn and followed both ways:

    news                  without checks, somebody is told something new
    refused_in_error      nobody is, the run goes wrong, and a check refuses a call on the way
    refused_needlessly    nobody is, the run does not go wrong, and still a check refuses a call

Here a run is wrong if the benchmark's judge calls the final records wrong and no turn with the same replies
leaves the same records. What the agents were told does not count, because a refusal is never said in a turn.
Question L1 calls this damage, and both rates here are rates of damage, too.

Next to the difference stands what the checks cost: runs that go wrong only with them, refusals in runs that would
not have gone wrong, how many replies more the agents need, and how much longer a run takes if a check takes time.
None of this is added up into one score, because we do not know what a damage costs the reader.
"""
from __future__ import annotations

import json
import math
import sys
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from statistics import fmean
from typing import TYPE_CHECKING, Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from live_agents.k1 import NotRecorded
from live_agents.task_agent import OneReplyPerSet, TaskAgent
from measure_original_tasks import _call
from order_study.databases import Database, database
from order_study.measures import chance_by_luck
from study_after_news import BOTH_CHECKS, CAN_MATTER, GO_ON, HAVE_A_JUDGE, Draw, DrawJob, agents_of, books_twice, continued, doubt_about, draw_from, free_part, go_on, groups_of, judge_of, measures_of, numbers_to_draw, right_alone, share_of_all_runs
from study_orders import Run, StudyOrders, Timing, timed_steps
from study_pairs import CHECKS, effect_of, replay
from study_recorded_runs import Sums
from study_repairs import UNKNOWN, claims, worth_it
from workflow_specs.original_tools import Call, Changed
from workflow_specs.write_checks import REFUSALS, Knowledge, learn, refused_by

if TYPE_CHECKING:
    from run_order_study import Context


class CheckedOrders(StudyOrders):
    """The tools remember what they have shown to each agent and refuse some changes. A state holds that memory too."""

    nothing_changed = json.dumps([{}, [[], []], [[], []]])

    def __init__(self, source: Database, agents: tuple[TaskAgent, TaskAgent]) -> None:
        super().__init__(source, agents, 0, every_order=False)

    def act(self, agent: int, changed: str, call: Call) -> tuple[str, str, str, bool | str]:
        records, *memory = json.loads(changed)
        known = tuple(Knowledge(*(frozenset(map(tuple, some)) for some in one)) for one in memory)
        text, told, after, refused = _call(self.source, json.dumps(records, sort_keys=True), json.dumps(call))
        meaning = effect_of(self.database, records, json.loads(after), call, text)
        if check := refused_by(CHECKS[BOTH_CHECKS], meaning, known[agent]):
            return REFUSALS[check], REFUSALS[check], changed, check  # as if the call had never been made
        known = learn(known, agent, meaning)
        return text, told, json.dumps([json.loads(after), *([sorted(some) for some in one] for one in known)], sort_keys=True), refused

    @staticmethod
    def changed(state: str) -> Changed:
        return json.loads(json.loads(state)[0])[0]  # type: ignore[no-any-return]


def both_ways(source: Database, model: OneReplyPerSet, draw: Draw, timing: Timing) -> dict[str, Any]:
    """One drawn run without checks and with them. The agents, their replies and all times are the same until the first refusal."""
    judge = judge_of(source, draw.tasks)
    assert judge
    plain = agents_of(source, model, draw.tasks, draw.sets, draw.own)
    checked = CheckedOrders(source, plain.agents)
    cost, ends, refusals = [plain.requests()], [], 0
    for orders in (plain, checked):
        steps = timed_steps(orders, timing)
        ends.append(orders.end(steps))
        refusals += sum(orders.moves[state][agent].refused in REFUSALS for state, agent in steps)
        cost.append(plain.requests())
    wrong = [not judge(orders.ends[end], [], [], {}) for orders, end in zip((plain, checked), ends)]
    if any(wrong):  # only then the turns have to be known. In a turn no check refuses anything, so both have the same
        in_turn = {plain.ends[end] for end in plain.turns}
        wrong = [bad and orders.ends[end] not in in_turn for bad, orders, end in zip(wrong, (plain, checked), ends)]
    twice = [bad and books_twice(source, draw.tasks)(orders.changed(end)) for bad, orders, end in zip(wrong, (plain, checked), ends)]
    notes = (agent.step(told).note for agent, (_made, told) in zip(plain.agents, json.loads(ends[1])[1:]))
    return {
        "wrong_without": wrong[0], "wrong_with": wrong[1], "double_booking_without": twice[0], "double_booking_with": twice[1], "refusals": refusals, "notes": sorted(filter(None, notes)),
        "replies_without": plain.replies_used(ends[0]), "replies_with": checked.replies_used(ends[1]),  # of the whole run
        "requests_without": cost[1] - cost[0], "requests_with": cost[2] - cost[1], "requests_for_the_turns": plain.requests() - cost[2],
    }


def followed(job: DrawJob) -> dict[str, Any]:
    """Worked out again from the stored replies."""
    try:
        return both_ways(database(job.draw.database), replay(job.stored), job.draw, job.timing())
    except NotRecorded:
        return {"unfinished": "a reply is missing"}


def stage_checks(at: Context) -> dict[str, Any]:
    """The errors without news are the same runs as in the stage `continue`, so their replies are asked for only once."""
    forecast, runs = at.read("forecast"), right_alone(at)
    names = [name for name in at.names if database(name).benchmark in HAVE_A_JUDGE]
    drawn = [(which, draw) for name in names for which in (*GO_ON, "in_error") for draw in draw_from(at, runs, forecast, name, which, numbers_to_draw(at.study, name)[which])]
    jobs = [(which, DrawJob(at.stored(), draw, at.study.seed)) for which, draw in drawn]

    def ask(one: tuple[str, DrawJob]) -> None:
        which, job = one
        (go_on if which == "in_error" else both_ways)(database(job.draw.database), at.model, job.draw, job.timing())

    at.ask(ask, jobs, names)
    stored, found = at.stored(), []
    with at.pool() as pool:
        for work, wanted in ((followed, GO_ON), (continued, ("in_error",))):
            these = [job._replace(stored=stored) for which, job in jobs if which in wanted]
            found += [(which, draw, one) for (which, draw), one in zip((one for one in drawn if one[0] in wanted), pool.map(work, these, chunksize=4))]
    at.missing("runs with checks", sum("unfinished" in one for _which, _draw, one in found))
    every = [{"kind": which, **draw._asdict(), **one} for which, draw, one in found]
    rows, silent = ([row for row in every if (row["kind"] == "in_error") == wanted] for wanted in (False, True))
    summary = {
        name: what_checks_change(name, forecast, *([row for row in some if row["database"] == name and "unfinished" not in row] for some in (rows, silent)), changes=changes_per_run(name, runs)) for name in names
    }
    return {"summary": summary, "runs": rows}


def changes_per_run(name: str, runs: dict[tuple[str, str], list[Run | None]]) -> float:
    """How many calls of two agents a check has to look at, on average over the tasks that the model can do. Calls that only look around need no check."""
    tools = database(name).tools
    of_task = [fmean(sum(not tools.only_looks(call[0]) for call in run.calls) for run in some if run) for (where, _task), some in runs.items() if where == name and any(some)]
    return 2 * fmean(of_task) if of_task else 0.0


# --- Added up over all pairs


class Kind(NamedTuple):
    share: float  # of all runs. The runs alone tell it
    runs: int  # drawn
    worse: int  # so many of these went wrong only with checks
    better: int  # and so many only without

    @property
    def dependence(self) -> float:
        """The correlation of the two numbers. No run can count for both."""
        worse, better = (number / self.runs if self.runs else 0.0 for number in (self.worse, self.better))
        return -math.sqrt(worse * better / ((1 - worse) * (1 - better))) if worse and better else 0.0


class Difference(NamedTuple):
    """The rate of errors with checks minus the rate without them, for these pairs of tasks and these runs alone.

    So only the draw is uncertain. An interval for other tasks would have to leave out templates as in question L1.
    But a few templates hold most of the errors, so it could hardly ever say anything (scripts/check_after_news.py).
    """

    kinds: tuple[Kind, ...]

    @property
    def value(self) -> float:
        return sum(kind.share * (kind.worse - kind.better) / kind.runs for kind in self.kinds if kind.runs)

    def interval(self, level: float) -> tuple[float, float]:
        """Every chance has exact limits, also if nothing was seen. Their distances are put together as Zou and Donner propose.

        The kinds are drawn independently. But a run that gets worse cannot get better as well. So within a kind the
        two numbers depend on each other, and the interval is wider than for independent ones. Until 31 December this
        was missing, and with 30% of each it held the truth in 91% of cases instead of 95% (scripts/size_check_test.py).
        """
        down = up = 0.0
        for kind in self.kinds:
            (worse_below, worse_above), (better_below, better_above) = (doubt_about(kind.share, number, kind.runs, (1 - level) / 2) for number in (kind.worse, kind.better))
            down += worse_below**2 + better_above**2 - 2 * kind.dependence * worse_below * better_above
            up += worse_above**2 + better_below**2 - 2 * kind.dependence * worse_above * better_below
        return self.value - math.sqrt(down), self.value + math.sqrt(up)

    def verdict(self, level: float) -> str:
        low, high = self.interval(level)
        return "they help" if high < 0 else "they do harm" if low > 0 else UNKNOWN

    def is_decided(self, level: float) -> bool:
        """The checks change the rate, in one direction or the other. One test with two sides, so both share its 5%."""
        return self.verdict(level) != UNKNOWN


def difference(sums: Sums) -> Difference:
    """`sums` holds each kind's share of all runs, and of its drawn runs how many there are, got worse and got better."""
    return Difference(tuple(
        Kind(sums.all[kind] / sums.all["pairs"], *(int(sums.all[f"{kind}, {what}"]) for what in ("runs", "worse", "better"))) for kind in GO_ON if sums.all[kind]
    ))


def without_one_group(sums: Sums) -> list[float]:
    """The lowest and the highest difference if one template is left out. This shows whether a single one decides the answer.

    If all drawn runs of a kind have a task of this template, nobody knows what the others would have done. So they
    get the worst and the best that this kind can do. Until 31 December they were taken to be like the drawn ones.
    """
    possible = {"news": (-1.0, 1.0), "refused_in_error": (-1.0, 0.0), "refused_needlessly": (0.0, 1.0)}

    def of_kind(kind: str, left_out: str) -> tuple[float, float]:
        share, worse = sums.ratio(kind, "pairs", left_out) or 0.0, sums.ratio(f"{kind}, worse", f"{kind}, runs", left_out)
        if worse is None:
            low, high = possible[kind]
            return share * low, share * high
        change = share * (worse - (sums.ratio(f"{kind}, better", f"{kind}, runs", left_out) or 0.0))
        return change, change

    without = [[sum(ends) for ends in zip(*(of_kind(kind, group) for kind in GO_ON))] for group in sums.groups]
    return [min(low for low, _high in without), max(high for _low, high in without)]


def with_drawn_runs(source: Database, sums: Sums, rows: list[dict[str, Any]]) -> Sums:
    for row in rows:
        groups, kind = groups_of(source, row["tasks"]), row["kind"]
        sums.add(groups, f"{kind}, runs", 1)
        sums.add(groups, f"{kind}, worse", row["wrong_with"] and not row["wrong_without"])
        sums.add(groups, f"{kind}, better", row["wrong_without"] and not row["wrong_with"])
    return sums


def rates(name: str, forecast: dict[str, Any], rows: list[dict[str, Any]], silent: list[bool]) -> dict[str, Any]:
    """`silent` says for each drawn error without news whether it is damage, as question L1 counts it (rule 6)."""
    sums = with_drawn_runs(database(name), free_part(name, forecast), rows)
    found, pairs = difference(sums), sums.all["pairs"]
    without = {}
    for kind in GO_ON:
        some = [row["wrong_without"] for row in rows if row["kind"] == kind]
        without[kind] = sums.all[kind] / pairs * sum(some) / len(some) if some else 0.0
    # Two draws say how much of the damage without news there is, and how much of it a check touches. The second one can be larger by chance
    all_silent = sums.all["error"] / pairs * sum(silent) / len(silent) if silent else 0.0
    before = max(0.0, all_silent - without["refused_in_error"]) + sum(without.values())
    return {
        "errors_without_checks": before, "errors_with_checks": before + found.value,
        "difference": {
            "value": found.value, "interval_95": list(found.interval(0.95)), "verdict": found.verdict(0.95), "claims": claims(found.verdict), "chance_by_luck": chance_by_luck(found.is_decided),
            "without_any_one_group": without_one_group(sums),
        },
        "new_errors": share_of_all_runs([(kind.share, kind.runs, kind.worse) for kind in found.kinds]),
    }


def what_checks_change(name: str, forecast: dict[str, Any], rows: list[dict[str, Any]], silent: list[dict[str, Any]], changes: float = 0.0) -> dict[str, Any]:
    """The summary of one database. Where meetings can be double bookings, everything is also given without them (rule 16).

    `silent` are the errors without news that were drawn for question L1. Their turns are known, so they tell how many
    of the errors that no check touches are damage. Until 31 December all of them counted.

    A refusal is needless if the run is not wrong without checks. The runs alone already tell this for one of the
    three kinds. For the other two, the drawn runs tell it.
    """
    sums, by_kind, without = with_drawn_runs(database(name), free_part(name, forecast), rows), {}, {}
    for kind in GO_ON:
        some = [row for row in rows if row["kind"] == kind]
        count: Callable[[str], int] = lambda what, some=some: sum(bool(row[what]) for row in some)  # type: ignore[misc]
        by_kind[kind] = {
            "share_of_all_runs": sums.all[kind] / sums.all["pairs"], "runs": len(some), "with_a_refusal": count("refusals"), "wrong_without": count("wrong_without"), "wrong_with": count("wrong_with"),
            "worse": int(sums.all[f"{kind}, worse"]), "better": int(sums.all[f"{kind}, better"]), "refused_needlessly": sum(bool(row["refusals"]) and not row["wrong_without"] for row in some),
            "more_replies": dict(sorted(Counter(row["replies_with"] - row["replies_without"] for row in some).items())),  # how many runs need so many more
        }
    drawn = [one for one in by_kind.values() if one["runs"]]
    refused = sum(one["share_of_all_runs"] * one["with_a_refusal"] / one["runs"] for one in drawn)
    more = sum(one["share_of_all_runs"] * sum(number * runs for number, runs in one["more_replies"].items()) / one["runs"] for one in drawn)
    unsure = [(one["share_of_all_runs"], one["runs"], one["refused_needlessly"]) for kind, one in by_kind.items() if kind != "refused_needlessly"]
    needless = share_of_all_runs(unsure, known=by_kind["refused_needlessly"]["share_of_all_runs"])
    if "double_bookings" in measures_of(database(name)):
        others = [{**row, **{f"wrong_{how}": row[f"wrong_{how}"] and not row[f"double_booking_{how}"] for how in ("without", "with")}} for row in rows]
        without = {"without_double_bookings": rates(name, forecast, others, [row["damage"] and not row["double_booking"] for row in silent])}
    prevented, caused = (sum(one["share_of_all_runs"] * one[what] / one["runs"] for one in drawn) for what in ("better", "worse"))
    return {
        "by_kind": by_kind, **rates(name, forecast, rows, [row["damage"] for row in silent]), "needless_refusals": needless,
        "what_it_costs": worth_it(prevented, caused, needless["value"], more, sums.all[CAN_MATTER] / sums.all["pairs"], changes),
        "more_replies": {"per_run": more, "per_refused_run": more / refused if refused else None, "share_of_refused_runs": refused}, **without,
        **{what: sum(row[what] for row in rows) for what in ("requests_without", "requests_with", "requests_for_the_turns")},
        "notes": dict(Counter(note for row in rows for note in row["notes"])),
    }

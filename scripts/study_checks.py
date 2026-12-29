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

Next to the difference stands what the checks cost: runs that go wrong only with them, refusals in runs that would
not have gone wrong, and how many replies more the agents need.
"""
from __future__ import annotations

import json
import math
import sys
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from live_agents.k1 import NotRecorded
from live_agents.task_agent import OneReplyPerSet, TaskAgent
from measure_original_tasks import _call
from order_study.databases import Database, database
from order_study.measures import chance_by_luck
from study_after_news import BOTH_CHECKS, GO_ON, HAVE_A_JUDGE, Draw, DrawJob, agents_of, books_twice, draw_from, free_part, groups_of, highest_chance, judge_of, lowest_chance, measures_of, numbers_to_draw, right_alone
from study_orders import StudyOrders, Timing, timed_steps
from study_pairs import CHECKS, effect_of, replay
from study_recorded_runs import Sums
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
    forecast, runs = at.read("forecast"), right_alone(at)
    names = [name for name in at.names if database(name).benchmark in HAVE_A_JUDGE]
    drawn = [(which, draw) for name in names for which in GO_ON for draw in draw_from(at, runs, forecast, name, which, numbers_to_draw(at.study, name)[which])]
    jobs = [DrawJob(at.stored(), draw, at.study.seed) for _which, draw in drawn]
    at.ask(lambda job: both_ways(database(job.draw.database), at.model, job.draw, job.timing()), jobs, names)
    stored = at.stored()
    with at.pool() as pool:
        found = list(pool.map(followed, [job._replace(stored=stored) for job in jobs], chunksize=4))
    at.missing("runs with checks", sum("unfinished" in one for one in found))
    rows = [{"kind": which, **draw._asdict(), **one} for (which, draw), one in zip(drawn, found)]
    return {"summary": {name: what_checks_change(name, forecast, [row for row in rows if row["database"] == name and "refusals" in row]) for name in names}, "runs": rows}


# --- Added up over all pairs


class Kind(NamedTuple):
    share: float  # of all runs. The runs alone tell it
    runs: int  # drawn
    worse: int  # so many of these went wrong only with checks
    better: int  # and so many only without


def doubt_about(share: float, number: int, runs: int, tail: float) -> tuple[float, float]:
    """How far the exact limits (Clopper and Pearson) lie below and above what was seen, as a part of all runs."""
    if not runs:
        return 0.0, share
    return share * (number / runs - lowest_chance(number, runs, tail)), share * (highest_chance(number, runs, tail) - number / runs)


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
        """Every chance has exact limits, also if nothing was seen. Their distances are put together like independent errors (Zou and Donner)."""
        worse, better = ([doubt_about(kind.share, number, kind.runs, (1 - level) / 2) for kind, number in zip(self.kinds, numbers)] for numbers in (
            [kind.worse for kind in self.kinds], [kind.better for kind in self.kinds],
        ))
        down, up = [below for below, _above in worse] + [above for _below, above in better], [above for _below, above in worse] + [below for below, _above in better]
        return self.value - math.hypot(*down), self.value + math.hypot(*up)

    def helps(self, level: float) -> bool:
        return self.interval(level)[1] < 0


def difference(sums: Sums) -> Difference:
    """`sums` holds each kind's share of all runs, and of its drawn runs how many there are, got worse and got better."""
    return Difference(tuple(
        Kind(sums.all[kind] / sums.all["pairs"], *(int(sums.all[f"{kind}, {what}"]) for what in ("runs", "worse", "better"))) for kind in GO_ON if sums.all[kind]
    ))


def without_one_group(sums: Sums) -> list[float]:
    """The lowest and the highest difference if one template is left out. This shows whether a single one decides the answer."""

    def of_kind(kind: str, left_out: str) -> float:
        share, runs = sums.ratio(kind, "pairs", left_out) or 0.0, sums.ratio(f"{kind}, worse", f"{kind}, runs", left_out)
        if runs is None:  # all drawn runs of this kind have a task of this template
            left_out, runs = "", sums.ratio(f"{kind}, worse", f"{kind}, runs") or 0.0
        return share * (runs - (sums.ratio(f"{kind}, better", f"{kind}, runs", left_out) or 0.0))

    without = [sum(of_kind(kind, group) for kind in GO_ON) for group in sums.groups]
    return [min(without), max(without)]


def with_drawn_runs(source: Database, sums: Sums, rows: list[dict[str, Any]]) -> Sums:
    for row in rows:
        groups, kind = groups_of(source, row["tasks"]), row["kind"]
        sums.add(groups, f"{kind}, runs", 1)
        sums.add(groups, f"{kind}, worse", row["wrong_with"] and not row["wrong_without"])
        sums.add(groups, f"{kind}, better", row["wrong_without"] and not row["wrong_with"])
    return sums


def share_of_all_runs(parts: list[tuple[float, int, int]], known: float = 0.0) -> dict[str, Any]:
    """Each part is a kind of run: its share of all runs, how many were drawn, and how many of these count. `known` needs no draw. The interval is made like that of the difference."""
    value, doubts = known + sum(share * number / runs for share, runs, number in parts if runs), [doubt_about(share, number, runs, 0.025) for share, runs, number in parts]
    return {"value": value, "interval_95": [value - math.hypot(*(below for below, _above in doubts)), value + math.hypot(*(above for _below, above in doubts))]}


def rates(name: str, forecast: dict[str, Any], rows: list[dict[str, Any]], error: str = "error", refused: str = "refused_in_error") -> dict[str, Any]:
    """`error` and `refused` are the errors without news, and those of them on whose way a check refuses a call, as the forecast calls them."""
    sums = with_drawn_runs(database(name), free_part(name, forecast), rows)
    found, before = difference(sums), (sums.all[error] - sums.all[refused]) / sums.all["pairs"]  # these go wrong either way
    for kind in GO_ON:
        some = [row["wrong_without"] for row in rows if row["kind"] == kind]
        before += sums.all[kind] / sums.all["pairs"] * sum(some) / len(some) if some else 0.0
    return {
        "errors_without_checks": before, "errors_with_checks": before + found.value,
        "difference": {"value": found.value, "interval_95": list(found.interval(0.95)), "chance_by_luck": chance_by_luck(found.helps), "without_any_one_group": without_one_group(sums)},
        "new_errors": share_of_all_runs([(kind.share, kind.runs, kind.worse) for kind in found.kinds]),
    }


def what_checks_change(name: str, forecast: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The summary of one database. Where meetings can be double bookings, everything is also given without them (rule 16).

    Both rates also hold the errors that no check touches. Nobody asks for their turns here, so some of them may be
    errors that a turn leaves, too. Then the checks prevent a larger part of the real errors than these rates say.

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
        without = {"without_double_bookings": rates(name, forecast, others, "other_error", "refused_other_error")}
    return {
        "by_kind": by_kind, **rates(name, forecast, rows), "needless_refusals": needless,
        "more_replies": {"per_run": more, "per_refused_run": more / refused if refused else None, "share_of_refused_runs": refused}, **without,
        **{what: sum(row[what] for row in rows) for what in ("requests_without", "requests_with", "requests_for_the_turns")},
        "notes": dict(Counter(note for row in rows for note in row["notes"])),
    }

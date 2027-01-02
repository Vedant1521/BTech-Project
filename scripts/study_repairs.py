"""The repairs of 1 January 2027, which the user has accepted for the draft of the rules (docs/order-study-rules-draft.md).

They only calculate, so each one can be tested by itself. Who uses them:

    plan_of_sessions   equally large sessions for the forecast test (L2), for 8 to 20 pairs        study_together.py
    Gaps               how far the forecast is off: one interval over pairs, one over sessions     study_together.py
    draw_groups        pairs next to those of L2, from four groups with known chances              study_together.py
    ahead              is the forecast better than a simple filter? Worked out from these groups   study_together.py
    decide             Holm for two questions that can both end in two ways                        run_order_study.py
    worth_it           what the write checks prevent, cause and cost, side by side                 study_checks.py

scripts/check_repairs.py tests how well they work on made-up studies.
"""
from __future__ import annotations

import math
import random
import sys
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from statistics import NormalDist, fmean, stdev, variance
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from order_study.measures import t_quantile

# --- Ten sessions


class Session(NamedTuple):
    """How many runs each pair has in this session."""

    together: list[int]  # overlapping ones, of the pairs of L2
    alone: list[int]  # fresh ones alone, counted as "one run of either task"
    beside: list[int]  # overlapping ones, of the pairs next to L2


def in_turns(pairs: int, sessions: int, every: int) -> list[list[int]]:
    """Deal out `every` runs like cards: to one pair after the other, and session after session.

    So all sessions are equally large, or differ by one run if `every` cannot be shared evenly. The same is true for the
    runs of each pair, over all sessions and within one.
    """
    table = [[0] * pairs for _ in range(sessions)]
    for number in range(every):
        table[number * sessions // every][number % pairs] += 1
    return table


def plan_of_sessions(pairs: int, beside: int = 40, sessions: int = 10, together: int = 1000, alone: int = 600, runs_beside: int = 5) -> list[Session]:
    """Every session does the same amount of work, whatever the number of pairs. So nobody has to round anything up."""
    return [Session(*some) for some in zip(in_turns(pairs, sessions, together), in_turns(pairs, sessions, alone), in_turns(beside, sessions, beside * runs_beside))]


def same_start(machines: Sequence[Iterable[int]]) -> list[int]:
    """Which sessions ran on one start of a machine? They get the same number, that of the first one, because together they are one witness.

    A session that was cut off can have two machines. Without any, nobody knows, and every session counts by itself.
    """
    start, of = [*range(len(machines))], [set(some) for some in machines]
    for one in range(len(of)):
        for other in range(one):
            if of[one] & of[other]:
                low, high = sorted((start[one], start[other]))
                start = [low if number == high else number for number in start]
    return start


# --- Is the forecast right?

RIGHT, WRONG, UNKNOWN, NOT_TESTED = "right", "wrong", "cannot tell", "not tested"  # "wrong": by more than the margin
MARGIN, LEAST_FORECAST = 0.10, 0.05  # a forecast that is this close counts as right, but not if it foretells fewer errors than this
LEVELS = (0.975, 0.95)  # of the two steps of Holm's rule


def around(values: Sequence[float], level: float) -> tuple[float, float]:
    """The usual interval for an average. From a single value there is none."""
    if len(values) < 2:
        return -math.inf, math.inf
    wide = t_quantile((1 + level) / 2, len(values) - 1) * stdev(values) / math.sqrt(len(values))
    return fmean(values) - wide, fmean(values) + wide


class Gaps(NamedTuple):
    """Errors seen minus errors foretold, for each pair in each session. Every cell counts the same, also if it has one run more."""

    cells: list[list[float]]  # [session][pair]
    foretold: float  # on average
    machine: list[int]  # which start of a machine each session ran on. Two sessions of one start are not two witnesses
    fewest_pairs: int = 8
    fewest_starts: int = 8

    def intervals(self, level: float) -> tuple[tuple[float, float], tuple[float, float]]:
        """Over pairs, and over machine starts."""
        starts = [fmean(fmean(row) for row, where in zip(self.cells, self.machine) if where == one) for one in sorted(set(self.machine))]
        return around([fmean(column) for column in zip(*self.cells)], level), around(starts, level)

    def says(self, level: float) -> str:
        """Both intervals have to agree. The true gap lies inside or outside the margin, so at most one of the two claims can be a false alarm."""
        if len(self.cells[0]) < self.fewest_pairs or len(set(self.machine)) < self.fewest_starts or self.foretold < LEAST_FORECAST:
            return NOT_TESTED
        some = self.intervals(level)
        if all(-MARGIN < low and high < MARGIN for low, high in some):
            return RIGHT
        return WRONG if all(low > MARGIN for low, _high in some) or all(high < -MARGIN for _low, high in some) else UNKNOWN


Claims = dict[str, str]  # what the interval says, by its level


def claims(says: Callable[[float], str]) -> Claims:
    return {str(level): says(level) for level in LEVELS}


def decide(questions: dict[str, Claims]) -> dict[str, str]:
    """Holm, if each question can end in two ways, such as "helps" and "harms".

    The clearer one has to hold at 97.5%. Then 95% is enough for the other one. A question that was not tested stays in
    the count, so the other one does not get easier. This is right for ANY claim, and not only for the hoped one.
    """
    if len(questions) != 2:
        raise ValueError("written for two questions")
    strict, usual = ({name: said[str(level)] for name, said in questions.items()} for level in LEVELS)
    claimed = [name for name, answer in strict.items() if answer not in (UNKNOWN, NOT_TESTED)]
    return {name: usual[name] if [other for other in claimed if other != name] else strict[name] for name in questions}


# --- What goes first if the hours are not enough

LEAVE_OUT = {  # in this order, and the stage `choose` decides it, before any agents of question L2 overlap
    1: "the main model's other databases", 2: "half of the real turns", 3: "the pairs next to those of L2", 4: "the second model", 5: "L2",  # 1 and 4 have folders of their own
}


def check_left_out(points: Sequence[dict[str, Any]]) -> set[int]:
    """Only the hours decide what goes, and never a result. So both numbers have to be written down for every point, and no point goes before the one above it."""
    if [point.get("point") for point in points] != [*LEAVE_OUT][: len(points)]:
        raise ValueError(f"these points go in the order {', '.join(f'{n} ({what})' for n, what in LEAVE_OUT.items())}")
    for point in points:
        if set(point) != {"point", "hours_needed", "hours_left"} or not point["hours_needed"] > point["hours_left"] >= 0:
            raise ValueError(f"point {point['point']} needs hours_needed and hours_left, and it only goes if the first number is the larger one")
    return {point["point"] for point in points}


# --- The comparison with simple filters

CHOSEN, FORETOLD, SAME_RECORD, TOUCHES, ONLY_NEWS, APART = "in L2", "foretold, but not in L2", "both change one record", "one changes what the other touches", "only news", "nothing in common"
DRAWN = (FORETOLD, SAME_RECORD, TOUCHES, ONLY_NEWS)
FILTERS = (TOUCHES, SAME_RECORD)  # a tester without our theory could keep the pairs with this property, whatever group they are in
Pair = dict[str, Any]  # a row with its properties, and with its errors and runs once it has run


def group(row: dict[str, Any]) -> str:
    """The first one that fits. So every pair of tasks has exactly one group."""
    for name in (CHOSEN, FORETOLD, SAME_RECORD, TOUCHES, ONLY_NEWS):
        if row.get(name):
            return name
    return APART  # all three orders end the same (T11, part 3), so nothing can go wrong by the overlap


def draw_groups(rows: Sequence[dict[str, Any]], each: int, rng: random.Random) -> dict[str, tuple[int, list[int]]]:
    """For each group: how many pairs it has, and which ones were drawn. Every pair of a group is equally likely, also if a task comes up twice.

    If a group is too small, the next ones get its places. That depends only on the sizes, which are known before the
    draw. So the chance of a pair stays known: pairs drawn / pairs in the group.
    """
    of = {name: [n for n, row in enumerate(rows) if group(row) == name] for name in (CHOSEN, *DRAWN)}
    numbers, spare = {name: min(each, len(of[name])) for name in DRAWN}, sum(max(0, each - len(of[name])) for name in DRAWN)
    for name in DRAWN:
        more = min(spare, len(of[name]) - numbers[name])
        numbers[name], spare = numbers[name] + more, spare - more
    return {CHOSEN: (len(of[CHOSEN]), of[CHOSEN]), **{name: (len(of[name]), sorted(rng.sample(of[name], numbers[name]))) for name in DRAWN}}


Drawn = dict[str, tuple[int, list[Pair]]]  # for each group: how many pairs it has, and those that ran


def errors_of(keeps: Callable[[Pair], bool], kept: int, drawn: Drawn) -> tuple[float, float]:
    """How many errors a run has on average if a tester takes any of the `kept` pairs that a filter keeps, and the variance of this estimate.

    Each group speaks for its share of the filter's pairs. What is left to chance: which pairs were drawn, and how their
    runs ended. Every overlapping run asks the model anew. So two drawn pairs with a common task are still two witnesses
    about THESE pairs. (About other tasks they are not, and we claim nothing about those.)
    """
    value = spread = 0.0
    for size, some in drawn.values():
        if not some:
            continue
        rates = [row["errors"] / row["runs"] if keeps(row) else 0.0 for row in some]
        within = fmean(rate * (1 - rate) / (row["runs"] - 1) for row, rate in zip(some, rates))
        share, taken = size / kept, len(some) / size
        value += share * fmean(rates)
        spread += share**2 * ((1 - taken) * (variance(rates) if len(rates) > 1 else 0.0) + taken * within) / len(some)
    return value, spread


def ahead(keeps: Callable[[Pair], bool], kept: int, drawn: Drawn, level: float = 0.95) -> tuple[float, tuple[float, float]]:
    """Errors in a run of L2's pairs minus errors in a run of the filter's pairs. L2's pairs are in both, so their runs count with the difference of both weights."""
    size, chosen = drawn[CHOSEN]
    value, spread = errors_of(keeps, kept, {name: some for name, some in drawn.items() if name != CHOSEN})
    value = -value
    for row in chosen:
        rate, much = row["errors"] / row["runs"], 1 / size - keeps(row) / kept
        value += much * rate
        spread += much**2 * rate * (1 - rate) / (row["runs"] - 1)
    wide = NormalDist().inv_cdf((1 + level) / 2) * math.sqrt(spread)
    return value, (value - wide, value + wide)


# --- What the write checks cost


SECONDS_PER_CHECK = (0.0, 0.5, 2.0)  # assumed. We have not measured how long a check takes in a real service


def worth_it(prevented: float, caused: float, needless: float, replies: float, can_matter: float, changes: float) -> dict[str, Any]:
    """All inputs are per run, over all pairs. In a share of `can_matter` of the runs, the order of the calls can matter at all. `changes` is how many calls of a run are checked.

    Nothing is added up into one score. The reader knows what a damage costs, and we do not. So we say how many replies one damage must be worth.
    """
    what, net = {"damage prevented": prevented, "damage caused": caused, "needless refusals": needless, "more replies": replies}, prevented - caused
    return {
        "per_100_000_runs": {name: 1e5 * value for name, value in what.items()},
        "per_100_runs_in_which_the_order_can_matter": {name: 100 * value / can_matter for name, value in what.items()} if can_matter else None,
        "changes_to_check_per_run": changes, "more_seconds_per_run_if_a_check_takes": {f"{seconds:g}": seconds * changes for seconds in SECONDS_PER_CHECK},
        "one_damage_must_be_worth_so_many_replies": replies / net if net > 0 else None,  # without a gain, no price is right
    }

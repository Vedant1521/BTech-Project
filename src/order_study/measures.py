"""The measures and tests of the study, as functions of what the runs ended in (docs/order-study-plan.md, sections 6 and 8).

`runs[s][t]` is the result with reply set `s` and timing `t`. `turns[s]` holds the results of the two
orders in which one agent finishes before the other starts. Chances are between 0 and 1.
"""
from __future__ import annotations

import math
import random
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from functools import lru_cache
from itertools import permutations
from statistics import fmean
from typing import Any, NamedTuple

RESAMPLES = 4000
SMALL = 0.05  # an order effect below 5 points is small


def order_effect(runs: Sequence[Sequence[Any]]) -> dict[str, float]:
    """Chance that two runs with different replies end differently, with the same timing and with two different ones."""
    timings, same, different = len(runs[0]), [], []
    counts = [Counter(one) for one in runs]
    for s, z in permutations(range(len(runs)), 2):
        apart = sum(a != b for a, b in zip(runs[s], runs[z], strict=True))
        equal = sum(n * counts[z][result] for result, n in counts[s].items())
        same.append(apart / timings)
        different.append((timings**2 - equal - apart) / (timings * (timings - 1)))  # without the pairs that have the same timing
    return {"same": fmean(same), "different": fmean(different), "order_effect": fmean(different) - fmean(same)}


def seen_in_turn(turns: Sequence[tuple[Any, Any]]) -> list[set[Any]]:
    """For each reply set, what taking turns gave in the *other* sets."""
    return [{result for z, both in enumerate(turns) if z != s for result in both} for s in range(len(turns))]


def excess(overlap: Sequence[float], first: Sequence[float], second: Sequence[float]) -> dict[str, Any]:
    """How much more often something happens when the agents overlap than in the worse of the two turns. One value per reply set.

    With few sets, chance makes the worse turn look worse than it is. So `excess` is too low if both turns
    are about as good and the model is noisy. `excess_by_other_sets` picks the worse turn for each set from
    the other sets. It does not have this fault, but is somewhat too high if one turn is worse.
    `scripts/check_intervals.py` measures both.
    """
    turns, sets = [fmean(first), fmean(second)], len(overlap)
    apart = 0.0
    for one, a, b in zip(overlap, first, second, strict=True):
        rest = (sum(first) - a) - (sum(second) - b)  # above zero: the first turn is worse in the other sets
        apart += one - (a if rest > 1e-9 else b if rest < -1e-9 else (a + b) / 2)
    return {"overlap": fmean(overlap), "in_turn": turns, "excess": fmean(overlap) - max(turns), "excess_by_other_sets": apart / sets}


def excess_error(runs: Sequence[Sequence[Any]], turns: Sequence[tuple[Any, Any]]) -> dict[str, Any]:
    """A result is unusual if taking turns gave it in none of the other reply sets."""
    usual = seen_in_turn(turns)
    return excess(
        [fmean(result not in known for result in one) for one, known in zip(runs, usual, strict=True)],
        *([float(both[order] not in known) for both, known in zip(turns, usual)] for order in (0, 1)),
    )


def never_in_turn(runs: Sequence[Sequence[Any]], turns: Sequence[tuple[Any, Any]]) -> float:
    """CoAgent's test: the share of runs whose result neither turn gives with the same replies."""
    return fmean(fmean(result not in both for result in one) for one, both in zip(runs, turns, strict=True))


# --- Averages over pairs


class Row(NamedTuple):
    """One pair. Within a benchmark the weights add up to 1, and every benchmark counts the same."""

    benchmark: str
    group: str
    weight: float
    value: float


def average(rows: Sequence[Row]) -> float:
    by_benchmark: dict[str, list[Row]] = defaultdict(list)
    for row in rows:
        by_benchmark[row.benchmark].append(row)
    return fmean(sum(r.weight * r.value for r in some) / sum(r.weight for r in some) for some in by_benchmark.values())


def resampled(rows: Sequence[Row], rng: random.Random, resamples: int = RESAMPLES) -> list[float]:
    """The average again and again, with pairs drawn anew from their group. A group keeps its share, whatever is drawn."""
    strata: dict[tuple[str, str], list[Row]] = defaultdict(list)
    for row in rows:
        strata[row.benchmark, row.group].append(row)
    benchmarks = len({row.benchmark for row in rows})
    total = {b: sum(r.weight for r in rows if r.benchmark == b) for b in {row.benchmark for row in rows}}
    parts = [
        (sum(r.weight for r in some) / total[key[0]] / benchmarks, [r.weight for r in some], [r.weight * r.value for r in some])
        for key, some in strata.items()
    ]
    found = []
    for _ in range(resamples):
        mean = 0.0
        for share, weight, weighted in parts:
            picked = rng.choices(range(len(weight)), k=len(weight))
            mean += share * sum(weighted[i] for i in picked) / sum(weight[i] for i in picked)
        found.append(mean)
    return sorted(found)


def percentile_interval(means: Sequence[float], level: float) -> tuple[float, float]:
    """`means` in ascending order."""
    cut = (1 - level) / 2 * (len(means) - 1)
    return means[math.floor(cut)], means[math.ceil(len(means) - 1 - cut)]


def by_resampling(rows: Sequence[Row], seed: str, resamples: int = RESAMPLES) -> Callable[[float], tuple[float, float]]:
    means = resampled(rows, random.Random(seed), resamples)
    return lambda level: percentile_interval(means, level)


def by_t(rows: Sequence[Row], _seed: str = "") -> Callable[[float], tuple[float, float]]:
    """From the spread within each group, with the t distribution, because the groups are small."""
    strata: dict[tuple[str, str], list[Row]] = defaultdict(list)
    for row in rows:
        strata[row.benchmark, row.group].append(row)
    total: dict[str, float] = defaultdict(float)
    for row in rows:
        total[row.benchmark] += row.weight
    parts = []
    for (benchmark, _group), some in strata.items():
        if (n := len(some)) > 1:  # the spread of a group with one pair is unknown, and the report names it
            weight = sum(r.weight for r in some)
            mean = sum(r.weight * r.value for r in some) / weight
            spread = n / (n - 1) * sum((r.weight * (r.value - mean)) ** 2 for r in some)
            parts.append((spread / (total[benchmark] * len(total)) ** 2, n - 1))
    middle, variance = average(rows), sum(part for part, _free in parts)
    if not variance:
        return lambda _level: (middle, middle)
    free = variance**2 / sum(part**2 / n for part, n in parts)  # Satterthwaite's approximation
    return lambda level: (middle - (wide := t_quantile((1 + level) / 2, free) * math.sqrt(variance)), middle + wide)


@lru_cache
def t_quantile(chance: float, free: float) -> float:
    """The value that the t distribution with `free` degrees of freedom stays below with this chance (above 1/2)."""
    height = math.exp(math.lgamma((free + 1) / 2) - math.lgamma(free / 2)) / math.sqrt(free * math.pi)

    def below(x: float) -> float:  # Simpson's rule, after x = sqrt(free) * tan(angle), which keeps the range short
        top, steps = math.atan(x / math.sqrt(free)), 200
        inside = [math.cos(top * i / steps) ** (free - 1) * (1 if i in (0, steps) else 4 if i % 2 else 2) for i in range(steps + 1)]
        return 0.5 + height * math.sqrt(free) * top / steps / 3 * sum(inside)

    low, high = 0.0, 1.0
    while below(high) < chance:
        high *= 2
    for _ in range(60):
        middle = (low + high) / 2
        low, high = (middle, high) if below(middle) < chance else (low, middle)
    return (low + high) / 2


INTERVALS: dict[str, Callable[..., Callable[[float], tuple[float, float]]]] = {"t": by_t, "resampling": by_resampling}


def statements(tests: dict[str, Sequence[Row]], seed: str, method: str = "t") -> dict[str, dict[str, Any]]:
    """The two main tests. They share the 5% by Holm: the first needs a 97.5% interval above zero, the other then a 95% one."""
    found, sure = {}, set()
    for name, rows in tests.items():
        interval = INTERVALS[method](rows, f"{seed}/{name}")
        found[name] = {"average": average(rows), "interval_95": interval(0.95), "interval_97.5": interval(0.975)}
    for _ in tests:
        needed = "interval_97.5" if not sure else "interval_95"
        sure |= {name for name, f in found.items() if f[needed][0] > 0}
    for name, f in found.items():
        small = f["interval_95"][1] < SMALL
        f["above_zero"], f["small"] = name in sure, small
        f["statement"] = ("there is an effect, but it is small" if small else "there is an effect") if name in sure else "small, if there is any" if small else "cannot tell"
    return found


# --- Confirmation


def paired_test(bad: Sequence[bool], bad_in_turn: Sequence[bool]) -> float:
    """Exact one-sided test over reply sets: is the worst order bad more often than taking turns with the same replies?"""
    only, only_in_turn = (sum(a and not b for a, b in zip(x, y, strict=True)) for x, y in ((bad, bad_in_turn), (bad_in_turn, bad)))
    differ = only + only_in_turn
    return sum(math.comb(differ, n) for n in range(only, differ + 1)) / 2**differ


def chance_by_luck(holds_at: Callable[[float], bool]) -> float:
    """The p-value of a statement that is read off an interval: 1 minus the highest level at which the statement still holds."""
    low, high = 0.0, 1.0  # it holds at no level at all: then `low` stays 0
    while high - low > 1e-9:
        middle = (low + high) / 2
        low, high = (middle, high) if holds_at(middle) else (low, middle)
    return 1 - low


def holm(chances: dict[Any, float], level: float = 0.05) -> set[Any]:
    """The tests that hold when all of them together may be wrong in 5% of cases."""
    held = set()
    for rank, name in enumerate(sorted(chances, key=lambda name: chances[name])):
        if chances[name] > level / (len(chances) - rank):
            break
        held.add(name)
    return held


# --- RQ1


def share_that_meet(tasks: Sequence[tuple[str, str]], meets: dict[tuple[str, str, str], float], not_pairs: set[tuple[str, str, str]], template: Callable[[str, str], Any], seed: str, resamples: int = RESAMPLES // 2) -> dict[str, Any]:
    """The share of pairs on one database that meet, with a 95% interval from drawing the tasks anew.

    `tasks` are (database, task). `meets` has a weight between 0 and 1 for (database, task, task). Tasks of
    one template are drawn together, because they are not independent.
    """
    units: dict[Any, list[tuple[str, str]]] = defaultdict(list)
    for task in tasks:
        units[template(*task)].append(task)
    names, inside = list(units), set(tasks)
    unit_of = {task: n for n, name in enumerate(names) for task in units[name]}

    def pairs_by_unit(some: dict[tuple[str, str, str], float]) -> dict[tuple[int, int], float]:
        found: dict[tuple[int, int], float] = defaultdict(float)
        for (database, a, b), weight in some.items():
            if weight and (database, a) in inside and (database, b) in inside:
                found[tuple(sorted((unit_of[database, a], unit_of[database, b])))] += weight  # type: ignore[index]
        return found

    met, no_pair = pairs_by_unit(meets), pairs_by_unit(dict.fromkeys(not_pairs, 1.0))
    sizes = [Counter(database for database, _task in units[name]) for name in names]
    databases = sorted({database for database, _task in tasks})

    def share(times: Sequence[int]) -> float | None:
        """Every unit counted so many times. A task is never paired with its own copy."""
        total = -sum(times[u] * times[v] * n for (u, v), n in no_pair.items())
        for database in databases:
            here = [(times[u], size[database]) for u, size in enumerate(sizes) if times[u] and size[database]]
            total += (sum(t * n for t, n in here) ** 2 - sum(t * t * n for t, n in here)) / 2
        return sum(times[u] * times[v] * weight for (u, v), weight in met.items()) / total if total > 0 else None

    rng, means = random.Random(seed), []
    for _ in range(resamples):
        picked = Counter(rng.choices(range(len(names)), k=len(names)))
        if (mean := share([picked[u] for u in range(len(names))])) is not None:
            means.append(mean)
    return {"tasks": len(tasks), "templates": len(names), "share": share([1] * len(names)), "interval_95": percentile_interval(sorted(means), 0.95) if means else None}

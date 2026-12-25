"""The draw: which pairs of tasks every model gets (docs/order-study-program.md)."""
from __future__ import annotations

import random
from collections import Counter
from collections.abc import Iterable
from typing import Any, NamedTuple

from .databases import BOOK_TWICE, GROUPS, OTHER_RESULT

ALL_PAIRS = "all pairs that meet"  # the only group, if the sample is not drawn by group
CONTROL = "share no written record"


class Candidate(NamedTuple):
    database: str
    tasks: tuple[str, str]
    kind: tuple[str, ...]  # WorkBench makes several tasks from one template, so several pairs are of one kind
    group: str


def grouped(candidates: Iterable[Candidate], *, by_group: bool, booking_apart: bool) -> list[Candidate]:
    """The groups that the settings ask for."""
    if not by_group:
        return [c._replace(group=ALL_PAIRS, kind=c.tasks) for c in candidates]
    return [c._replace(group=OTHER_RESULT) if c.group == BOOK_TWICE and not booking_apart else c for c in candidates]


def draw(candidates: list[Candidate], number: int, rng: random.Random, used: set[tuple[str, str]]) -> list[Candidate]:
    """The groups take turns, so each gets the same number as long as it has pairs left.

    A group gives a kind of pair that was not drawn before, and then one pair of that kind. No task is
    drawn twice. `used` holds the tasks (database, task) that are taken, and gets the new ones.
    """
    drawn: list[Candidate] = []
    seen: set[tuple[str, ...]] = set()
    groups = [group for group in (*GROUPS, ALL_PAIRS) if any(c.group == group for c in candidates)]
    while groups and len(drawn) < number:
        for group in list(groups):
            left = [c for c in candidates if c.group == group and (c.database, *c.kind) not in seen and not used & tasks_of(c)]
            if not left:
                groups.remove(group)
            elif len(drawn) < number:
                kind = rng.choice(sorted({(c.database, *c.kind) for c in left}))
                pair = rng.choice(sorted(c for c in left if (c.database, *c.kind) == kind))
                drawn.append(pair)
                seen.add(kind)
                used |= tasks_of(pair)
    return drawn


def tasks_of(pair: Candidate) -> set[tuple[str, str]]:
    return {(pair.database, task) for task in pair.tasks}


def weights(candidates: list[Candidate], drawn: list[Candidate]) -> list[dict[str, Any]]:
    """What each drawn pair stands for, within its benchmark.

    `pairs`: its share if every pair that meets counts the same. `kinds`: its share if every kind of
    pair does. A group that has pairs but gave none is not represented, and the program says so.
    """
    in_group, kinds_in_group = Counter(c.group for c in candidates), {}
    of_kind = Counter((c.group, c.database, *c.kind) for c in candidates)
    for key in of_kind:
        kinds_in_group[key[0]] = kinds_in_group.get(key[0], 0) + 1
    drawn_groups = Counter(c.group for c in drawn)
    pairs, kinds = sum(in_group[g] for g in drawn_groups), sum(kinds_in_group[g] for g in drawn_groups)
    found = []
    for c in drawn:
        size = of_kind[c.group, c.database, *c.kind]
        in_drawn_kinds = sum(of_kind[d.group, d.database, *d.kind] for d in drawn if d.group == c.group)
        found.append({
            "pairs": in_group[c.group] / pairs * size / in_drawn_kinds,
            "kinds": kinds_in_group[c.group] / kinds / drawn_groups[c.group],
        })
    return found

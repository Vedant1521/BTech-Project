"""Exact checks of the lemma on first news (T7), of T7 with successful runs only, and of the joint form of T10 (docs/order-theory.md).

Small worlds in which every chance is counted in fractions. Nothing is drawn, and NONE of the project's programs is used,
so a mistake there cannot hide here. A table holds one draw (step and seconds) for every request that could ever be made.
"""
from __future__ import annotations

import random
import unittest
from collections.abc import Callable, Iterator
from fractions import Fraction
from itertools import product
from typing import Any

State = tuple[tuple[str, int], ...]
Step = tuple[Any, ...]
History = tuple[Any, ...]
Table = dict[tuple[int, History], tuple[Step, int]]

START: State = (("x", 0), ("y", 0))
STOP: Step = ("stop",)
TURNS = ((0, 1), (1, 0))


class Need(Exception):
    """The table has no draw for this request yet."""


def act(state: State, step: Step) -> tuple[Any, State]:
    values = dict(state)
    if step[0] == "read":
        return values[step[1]], state
    values[step[1]] = values[step[1]] + step[2] if step[0] == "add" else step[2]
    return "ok", tuple(sorted(values.items()))


def look_up(table: Table, agent: int, history: History) -> tuple[Step, int]:
    if (agent, history) not in table:
        raise Need(agent, history)
    return table[agent, history]


def alone(table: Table, agent: int) -> tuple[list[Step], list[int], History, State]:
    """The calls, the seconds before each of them, the replies, and the final records."""
    state, told, steps, waits = START, (), [], []  # type: ignore[var-annotated]
    while True:
        step, seconds = look_up(table, agent, told)
        if step == STOP:
            return steps, waits, told, state
        reply, state = act(state, step)
        steps, waits, told = [*steps, step], [*waits, seconds], (*told, reply)


def in_turn(table: Table, order: tuple[int, int]) -> State:
    state = START
    for agent in order:
        told: History = ()
        while (step := look_up(table, agent, told)[0]) != STOP:
            reply, state = act(state, step)
            told = (*told, reply)
    return state


def overlapping(following: Callable[[int, History], tuple[Step, int]]) -> tuple[list[tuple[int, Step, int, Any]], list[History], State]:
    """Both start at 0. The earlier call goes first, and in a tie agent 0. Each act: agent, call, time, reply."""
    state, told, acts = START, [(), ()], []  # type: ignore[var-annotated]
    nexts = [following(agent, ()) for agent in (0, 1)]
    ready = [seconds for _step, seconds in nexts]
    while any(step != STOP for step, _seconds in nexts):
        when, agent = min((ready[agent], agent) for agent in (0, 1) if nexts[agent][0] != STOP)
        step = nexts[agent][0]
        reply, state = act(state, step)
        acts.append((agent, step, when, reply))
        told[agent] = (*told[agent], reply)
        nexts[agent] = following(agent, told[agent])
        ready[agent] += nexts[agent][1]
    return acts, told, state


def real(table: Table) -> tuple[list[tuple[int, Step, int, Any]], list[History], State]:
    return overlapping(lambda agent, told: look_up(table, agent, told))


def replay(table: Table) -> tuple[list[tuple[int, Step, int, Any]], list[History], State]:
    """Both agents do what they did alone, whatever they are told."""
    runs = [alone(table, agent) for agent in (0, 1)]
    return overlapping(lambda agent, told: (runs[agent][0][len(told)], runs[agent][1][len(told)]) if len(told) < len(runs[agent][0]) else (STOP, 0))


def first_news(table: Table, acts: list[tuple[int, Step, int, Any]]) -> int | None:
    """The first call whose reply differs from the run alone."""
    seen, usual = [0, 0], [alone(table, agent)[2] for agent in (0, 1)]
    for place, (agent, _step, _when, reply) in enumerate(acts):
        if seen[agent] >= len(usual[agent]) or reply != usual[agent][seen[agent]]:
            return place
        seen[agent] += 1
    return None


class World:
    """For each request: what the agent may do next, how long that takes, and how likely it is."""

    def __init__(self, rng: random.Random, most: int = 2) -> None:
        self.rng, self.most, self.laws = rng, most, {}  # type: ignore[var-annotated]

    def law(self, agent: int, told: History) -> list[tuple[Fraction, Step, int]]:
        if len(told) >= self.most:
            return [(Fraction(1), STOP, 0)]
        if (agent, told) not in self.laws:
            steps = [("read", "x"), ("read", "y"), ("add", "x", 1), ("set", "x", 2), ("set", "y", 1), STOP]
            (one, other), chance = self.rng.sample(steps, 2), Fraction(self.rng.randint(1, 3), 4)
            self.laws[agent, told] = [(chance, one, self.rng.randint(1, 3)), (1 - chance, other, self.rng.randint(1, 3))]
        return self.laws[agent, told]

    def tables(self, uses: Callable[[Table], Any], table: Table | None = None, chance: Fraction = Fraction(1)) -> Iterator[tuple[Fraction, Table, Any]]:
        """Every table that `uses` can meet, filled only where it looks, with its chance and the result."""
        table = table or {}
        try:
            yield chance, table, uses(table)
        except Need as need:
            agent, told = need.args
            for some, step, seconds in self.law(agent, told):
                yield from self.tables(uses, {**table, (agent, told): (step, seconds)}, chance * some)


def some_world(number: int) -> tuple[World, set[State], tuple[set[State], set[State]]]:
    """With final records that count as right for the pair, and for each task alone."""
    rng = random.Random(number)
    ends = [(("x", x), ("y", y)) for x in range(4) for y in range(2)]
    return World(rng), set(rng.sample(ends, 3)), (set(rng.sample(ends, 4)), set(rng.sample(ends, 4)))


class FirstNewsTests(unittest.TestCase):
    def test_the_lemma(self) -> None:
        """Real run and replay make the same calls at the same times with the same replies, up to and including the first news."""
        with_news = without = 0
        for number in range(600):
            world, _good, _alone = some_world(number)
            for _chance, table, (acts, copied) in world.tables(lambda table: (real(table)[0], replay(table)[0])):
                here, there = first_news(table, acts), first_news(table, copied)
                self.assertEqual(here, there)
                if here is None:
                    self.assertEqual((acts, real(table)[2]), (copied, replay(table)[2]))
                    without += 1
                else:
                    self.assertEqual(acts[: here + 1], copied[: here + 1])
                    with_news += 1
        self.assertGreater(min(with_news, without), 1000)

    def test_after_the_news_they_differ(self) -> None:
        """So the lemma cannot say more."""
        table: Table = {(0, ()): (("set", "x", 2), 1), (0, ("ok",)): (STOP, 0), (1, ()): (("read", "x"), 2), (1, (0,)): (STOP, 0), (1, (2,)): (("set", "y", 1), 1), (1, (2, "ok")): (STOP, 0)}
        self.assertEqual((first_news(table, real(table)[0]), first_news(table, replay(table)[0])), (1, 1))
        self.assertNotEqual(real(table)[2], replay(table)[2])


class SuccessfulRunsTests(unittest.TestCase):
    def test_all_combinations_of_successful_runs_are_right_on_average(self) -> None:
        """T7 if only runs count that did their task. Two runs of each task, so up to four combinations that share runs."""
        checked = 0
        for number in range(150):
            world, good, right = some_world(number)

            def one_pair(table: Table, good: set[State] = good, right: tuple[set[State], set[State]] = right) -> tuple[bool, bool]:
                acts, _told, end = replay(table)
                return all(alone(table, agent)[3] in right[agent] for agent in (0, 1)), first_news(table, acts) is None and end not in good

            every = list(world.tables(one_pair))
            both = sum(chance for chance, _table, (done, _error) in every if done)
            if not both:
                continue
            truth = sum(chance for chance, _table, (done, error) in every if done and error) / both
            runs = [list(world.tables(lambda table, agent=agent: alone(table, agent)[3] in right[agent])) for agent in (0, 1)]  # type: ignore[misc]
            weight = total = Fraction(0)
            for ones, others in product(product(runs[0], repeat=2), product(runs[1], repeat=2)):
                chance = ones[0][0] * ones[1][0] * others[0][0] * others[1][0]
                if some := [(one, other) for one, other in product(ones, others) if one[2] and other[2]]:
                    weight += chance
                    total += chance * Fraction(sum(one_pair({**one[1], **other[1]})[1] for one, other in some), len(some))
            self.assertEqual(total / weight, truth)
            checked += 0 < truth < 1
        self.assertGreater(checked, 10)


class JointTests(unittest.TestCase):
    def test_everything_read_from_one_table_keeps_its_chances(self) -> None:
        """T10, joint form. Keep the runs alone, draw everything else anew: the overlap AND both turns together have the same distribution as before.

        So damage, which compares all three, and the excess are right on average."""

        def all_orders(table: Table) -> tuple[State, State, State]:
            return real(table)[2], in_turn(table, TURNS[0]), in_turn(table, TURNS[1])

        damage_seen = 0
        for number in range(300):
            world, good, _alone = some_world(number)
            direct: dict[tuple[State, State, State], Fraction] = {}
            for chance, _table, ends in world.tables(all_orders):
                direct[ends] = direct.get(ends, Fraction(0)) + chance
            again: dict[tuple[State, State, State], Fraction] = {}
            for chance, table, _runs in world.tables(lambda table: (alone(table, 0), alone(table, 1))):
                for more, _whole, ends in world.tables(all_orders, dict(table), chance):
                    again[ends] = again.get(ends, Fraction(0)) + more
            self.assertEqual(again, direct)
            damage_seen += sum(chance for (end, one, other), chance in direct.items() if end not in good and end not in (one, other)) > 0
        self.assertGreater(damage_seen, 20)

    def test_new_draws_for_each_order_would_give_another_damage(self) -> None:
        """Why the joint form is needed. Agent 1 is told in the overlap exactly what it is told in a turn, and then picks by a coin."""
        damage = {"one table": Fraction(0), "a table for each order": Fraction(0)}
        for picks in product((1, 9), repeat=3):  # what the coin says in the overlap and in both turns
            tables: list[Table] = [
                {(0, ()): (("set", "x", 2), 1), (0, ("ok",)): (STOP, 0), (1, ()): (("read", "x"), 2), **{(1, (seen,)): (("set", "y", pick), 1) for seen in (0, 2)}, **{(1, (seen, "ok")): (STOP, 0) for seen in (0, 2)}}
                for pick in picks
            ]
            for name, (first, second, third) in (("one table", (tables[0],) * 3), ("a table for each order", tables)):
                end, turns = real(first)[2], (in_turn(second, TURNS[0]), in_turn(third, TURNS[1]))
                damage[name] += Fraction(1, 8) * (dict(end)["y"] == 9 and end not in turns)
        self.assertEqual(damage, {"one table": 0, "a table for each order": Fraction(1, 8)})  # wrong in the overlap, and right in both turns


if __name__ == "__main__":
    unittest.main()

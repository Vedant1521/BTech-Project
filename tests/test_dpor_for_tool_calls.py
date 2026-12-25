"""DPOR when the records that a call touches depend on what it finds (docs/dpor-for-tool-calls.md)."""
from __future__ import annotations

import random
import sys
import unittest
from collections.abc import Callable, Iterator
from dataclasses import replace
from functools import lru_cache
from itertools import permutations
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from dpor_explorer.explorer import ExplorerMode, explore_workflow
from dpor_explorer.lasting import LastingConflicts, explore_calls
from dpor_explorer.models import EventFootprint

MODES = (ExplorerMode.SOURCE_DPOR, ExplorerMode.PERSISTENT_DPOR, ExplorerMode.FIELD_RW_DPOR, ExplorerMode.COARSE_RW_DPOR)

# A call looks at one record. Then it does the first list of things if the record is set and the second one if not.
Call = tuple[int, tuple[tuple[Any, ...], ...], tuple[tuple[Any, ...], ...]]
Next = Callable[[int, tuple[Any, ...]], Call | None]


class Agents:
    """Agents that call tools. What an agent calls next depends on everything that it was told.

    A step is named by all that the agent was told, as in the proof, or only by the number of the call. Then more
    calls share a name and count as one step. The proof covers that too.
    """

    name = "agents"

    def __init__(self, number: int, calls: int, records: tuple[int, ...], next_call: Next, only_numbers: bool = False) -> None:
        self.max_depth, self.next_call, self.only_numbers = number * calls, next_call, only_numbers
        self.start = (records, ((),) * number)

    def initial_state(self) -> Any:
        self.ends: set[Any] = set()  # the last search has to find everything by itself
        return self.start

    def able(self, state: Any) -> list[tuple[str, str]]:
        return [(f"agent {i}", f"call {len(told) if self.only_numbers else told}") for i, told in enumerate(state[1]) if self.next_call(i, told)]

    def enabled_actions(self, state: Any) -> list[tuple[str, str]]:
        if not (able := self.able(state)):
            self.ends.add(state)  # only what the search under test has reached
        return able

    def has_unfinished_work(self, _state: Any) -> bool:
        return False

    def step_with_footprint(self, state: Any, actor: str, _action: str) -> tuple[Any, Any, Any, EventFootprint]:
        records, told, i = list(state[0]), list(state[1]), int(actor.split()[1])
        call = self.next_call(i, told[i])
        assert call
        look, if_set, if_not = call
        reads, writes, reply = {look}, set(), [records[look]]
        for record, *value in if_set if records[look] else if_not:
            if value:
                records[record] = value[0]
                writes.add(record)
            else:
                reads.add(record)
                reply.append(records[record])
        told[i] += (tuple(reply),)
        r, w = (frozenset(f"record {n}" for n in some) for some in (reads, writes))
        return (tuple(records), tuple(told)), tuple(reply), (), EventFootprint(r, w, r, w, w, "", complete_rw=True)


def fixed(calls: tuple[Call, ...]) -> Next:
    """Agents that make one call each."""
    return lambda agent, told: None if told else calls[agent]


def drawn(seed: str, calls: int, records: int) -> Next:
    """Random agents. The same agent does the same after the same replies."""
    @lru_cache(maxsize=None)
    def next_call(agent: int, told: tuple[Any, ...]) -> Call | None:
        rng = random.Random(f"{seed}/{agent}/{told}")
        if len(told) == calls or rng.random() < 0.15:
            return None
        def things() -> tuple[tuple[Any, ...], ...]:
            some = [rng.choice([(n,), (n, 0), (n, 1)]) for n in rng.choices(range(records), k=2)]
            return tuple(some[:rng.randint(0, 2)])
        return rng.randrange(records), things(), things()
    return next_call


def every_end(agents: Agents) -> set[Any]:
    """All that the agents can be told, with the final records, from every order."""
    found, new, ends = set(), [agents.start], set()
    while new:
        if (state := new.pop()) in found:
            continue
        found.add(state)
        able = agents.able(state)
        new += [agents.step_with_footprint(state, *step)[0] for step in able]
        if not able:
            ends.add(state)
    return ends


def by_the_rules(agents: Any, rng: random.Random, lasting: LastingConflicts | None = None) -> None:
    """The search as the proof describes it. Chance decides everything that its three rules leave open."""
    run: list[tuple[tuple[str, str], EventFootprint, set[Any], set[Any]]] = []

    def conflict(one: tuple[str, str], its: EventFootprint, other: tuple[str, str], theirs: EventFootprint) -> bool:
        if one[0] == other[0]:
            return True
        here = bool(its.field_writes & (theirs.field_reads | theirs.field_writes) or theirs.field_writes & its.field_reads)
        return lasting(one, other, here) if lasting else here

    def visit(state: Any, asleep: set[Any]) -> None:
        able = agents.enabled_actions(state)
        over, wanted = set(asleep), set()  # over: asleep or done
        if not (awake := [step for step in able if step not in over]):
            return
        wanted.add(rng.choice(awake))  # rule 1: while a step is awake, run one
        while rest := sorted(wanted - over):
            step = rng.choice(rest)
            after, _told, _violations, touches = agents.step_with_footprint(state, *step)
            run.append((step, touches, over, wanted))
            races()
            still = {q for q in over if not conflict(step, touches, q, agents.step_with_footprint(state, *q)[3])}
            visit(after, still)  # rule 2: a step sleeps until another one conflicts with it
            run.pop()
            over.add(step)

    def races() -> None:
        """Rule 3: after a race, some first step of the reversed order is done, asleep or wanted."""
        n = len(run)
        before = [[False] * n for _ in run]  # before[i][k]: step i happens before step k
        for k in range(n):
            for i in reversed(range(k)):
                before[i][k] = any(before[i][m] and before[m][k] for m in range(i + 1, k)) or conflict(*run[i][:2], *run[k][:2])
        k = n - 1
        for i in range(k):
            if not before[i][k] or run[i][0][0] == run[k][0][0] or any(before[i][m] and before[m][k] for m in range(i + 1, k)):
                continue
            instead = [m for m in range(i + 1, k) if not before[i][m]] + [k]
            first = [run[m][0] for m in instead if not any(before[j][m] for j in instead if j < m)]
            _step, _touches, over, wanted = run[i]
            if not (over | wanted) & set(first):
                wanted.add(rng.choice(first))

    visit(agents.initial_state(), set())


# Agent "look" reads the flag, and the stock only if the flag is not set. "flag" sets the flag, "stock" changes
# the stock, and "other" has nothing to do with them.
LOOK: Call = (0, (), ((1,),))
FLAG: Call = (3, ((0, 1),), ((0, 1),))
STOCK: Call = (4, ((1, 1),), ((1, 1),))
OTHER: Call = (2, (), ())


def the_example() -> Iterator[tuple[tuple[Call, ...], Agents]]:
    for calls in permutations((LOOK, FLAG, STOCK, OTHER)):
        yield calls, Agents(4, 1, (0,) * 5, fixed(calls))


class ExampleTests(unittest.TestCase):
    def test_a_textbook_search_misses_a_result(self) -> None:
        missed = {mode: [calls for calls, agents in the_example() if (explore_workflow(agents, mode), agents.ends)[1] != every_end(agents)]
                  for mode in MODES}
        self.assertEqual(missed.pop(ExplorerMode.SOURCE_DPOR), [(LOOK, OTHER, FLAG, STOCK)])
        self.assertEqual(missed, {mode: [] for mode in MODES[1:]})  # by luck: the proof does not cover them either

    def test_the_result_that_it_misses(self) -> None:
        agents = Agents(4, 1, (0,) * 5, fixed((LOOK, OTHER, FLAG, STOCK)))
        explore_workflow(agents, ExplorerMode.SOURCE_DPOR)
        (missed,) = every_end(agents) - agents.ends
        self.assertEqual(missed[1][0], ((0, 1),))  # "look" finds no flag and already the new stock

    def test_two_steps_conflict_only_without_a_third_one(self) -> None:
        agents = Agents(4, 1, (0,) * 5, fixed((LOOK, FLAG, STOCK, OTHER)))
        stock = agents.step_with_footprint(agents.start, "agent 2", "")
        flag = agents.step_with_footprint(stock[0], "agent 1", "")
        at_once, later = (agents.step_with_footprint(state, "agent 0", "")[3] for state in (stock[0], flag[0]))
        self.assertTrue(stock[3].field_writes & at_once.field_reads)
        self.assertFalse(stock[3].field_writes & (flag[3].field_reads | flag[3].field_writes))
        self.assertFalse(stock[3].field_writes & later.field_reads)

    def test_no_result_is_missed_if_conflicts_last(self) -> None:
        for mode in MODES:
            again = 0
            for calls, agents in the_example():
                _summary, searches = explore_calls(agents, mode)
                again += searches > 1
                self.assertEqual(agents.ends, every_end(agents), (mode, calls))
            self.assertEqual(again, 12)


class RandomTests(unittest.TestCase):
    def setUp(self) -> None:
        sizes = [(2, 3, 3, 60), (3, 1, 4, 150), (3, 2, 4, 60), (4, 1, 4, 100)]
        self.cases = [(f"{number}x{calls}/{case}", number, calls, records)
                      for number, calls, records, cases in sizes for case in range(cases)]

    def agents(self, seed: str, number: int, calls: int, records: int) -> Agents:
        rng = random.Random(seed)
        return Agents(number, calls, tuple(rng.choices((0, 1), k=records)), drawn(seed, calls, records), only_numbers=rng.random() < 0.3)

    def test_our_searches_find_every_result(self) -> None:
        repeated = dict.fromkeys(MODES, 0)
        for case in self.cases:
            expected = every_end(self.agents(*case))
            for mode in MODES:
                agents = self.agents(*case)
                summary, searches = explore_calls(agents, mode)
                self.assertEqual(agents.ends, expected, (case, mode))
                self.assertGreaterEqual(summary.schedules_explored, len(expected))
                repeated[mode] += searches > 1
        self.assertTrue(all(number > 10 for number in repeated.values()), repeated)

    def test_the_three_rules_are_enough(self) -> None:
        for case in self.cases:
            expected = every_end(self.agents(*case))
            for luck in range(3):
                agents, lasting = self.agents(*case), LastingConflicts()
                while True:
                    lasting.start_again()
                    by_the_rules(agents, random.Random(f"{case}/{luck}"), lasting)
                    if not lasting.contradiction:
                        break
                self.assertEqual(agents.ends, expected, (case, luck))

    def test_the_rules_need_conflicts_that_last(self) -> None:
        missed = {luck: 0 for luck in range(20)}
        for luck in missed:
            for calls, agents in the_example():
                by_the_rules(agents, random.Random(f"{calls}/{luck}"))
                missed[luck] += agents.ends != every_end(agents)
        self.assertGreater(sum(missed.values()), 0)


class Odd(Agents):
    """One agent that looks at one record and logs the call in an unusual way."""

    def __init__(self, **odd: Any) -> None:
        super().__init__(1, 1, (0,), fixed(((0, (), ()),)))
        self.odd = odd

    def step_with_footprint(self, state: Any, *given: Any) -> Any:
        *others, touches = super().step_with_footprint(state, *given)
        return *others, replace(touches, **self.odd)


class ListTests(unittest.TestCase):
    """The list of pairs that were seen to conflict."""

    def test_a_conflict_lasts(self) -> None:
        conflicts, one, other = LastingConflicts(), ("agent 0", "a"), ("agent 1", "b")
        self.assertTrue(conflicts(one, other, True))
        self.assertTrue(conflicts(other, one, False))
        self.assertFalse(conflicts(one, ("agent 1", "c"), False))
        self.assertFalse(conflicts.contradiction)

    def test_a_late_conflict_contradicts_the_search(self) -> None:
        conflicts, one, other = LastingConflicts(), ("agent 0", "a"), ("agent 1", "b")
        self.assertFalse(conflicts(one, other, False))
        self.assertTrue(conflicts(other, one, True))
        self.assertTrue(conflicts.contradiction)
        conflicts.start_again()
        self.assertTrue(conflicts(one, other, False))
        self.assertFalse(conflicts.contradiction)


class LimitTests(unittest.TestCase):
    """The program refuses what the proof does not cover."""

    def test_calls_that_can_be_blocked_or_hide_what_they_touch(self) -> None:
        explore_calls(Odd())
        for odd in ({"instrumented": False}, {"complete_rw": False}, {"guard_reads": frozenset({"record 0"})}):
            with self.assertRaisesRegex(ValueError, "log all records"):
                explore_calls(Odd(**odd))

    def test_an_agent_with_two_open_calls(self) -> None:
        class TwoCalls(Agents):
            def enabled_actions(self, state: Any) -> list[tuple[str, str]]:
                return [step for actor, call in super().enabled_actions(state) for step in ((actor, call), (actor, f"{call} again"))]
        with self.assertRaisesRegex(ValueError, "one call at a time"):
            explore_calls(TwoCalls(1, 1, (0,), fixed((OTHER,))))

    def test_agents_that_block_each_other(self) -> None:
        class Lock(Agents):
            def enabled_actions(self, state: Any) -> list[tuple[str, str]]:
                return [] if any(state[1]) else super().enabled_actions(state)
        with self.assertRaisesRegex(ValueError, "block each other"):
            explore_calls(Lock(2, 1, (0,) * 5, fixed((OTHER, STOCK))))

    def test_orders_that_are_cut_short(self) -> None:
        agents = Agents(2, 1, (0,) * 5, fixed((OTHER, STOCK)))
        agents.max_depth = 1
        with self.assertRaisesRegex(ValueError, "to their end"):
            explore_calls(agents)

    def test_searches_without_a_proof(self) -> None:
        for mode in set(ExplorerMode) - set(MODES):
            with self.assertRaisesRegex(ValueError, "no proof"):
                explore_calls(Odd(), mode)

    def test_tool_calls_of_all_searches_are_counted(self) -> None:
        agents = Agents(4, 1, (0,) * 5, fixed((FLAG, LOOK, STOCK, OTHER)))
        made: list[str] = []
        plain = agents.step_with_footprint
        agents.step_with_footprint = lambda *given: (made.append(given[1]), plain(*given))[1]  # type: ignore[method-assign]
        summary, searches = explore_calls(agents, ExplorerMode.FIELD_RW_DPOR)
        self.assertEqual((summary.tool_calls, searches), (len(made), 2))

    def test_an_expired_search_is_not_repeated(self) -> None:
        def late_conflict(*given: Any, lasting_conflicts: LastingConflicts, **options: Any) -> Any:
            lasting_conflicts.contradiction = True
            return explore_workflow(*given, **options)
        with mock.patch("dpor_explorer.lasting.explore_workflow", late_conflict):
            summary, searches = explore_calls(Agents(4, 1, (0,) * 5, fixed((LOOK, OTHER, FLAG, STOCK))), timeout_s=0)
        self.assertEqual((summary.timed_out, searches), (True, 1))


if __name__ == "__main__":
    unittest.main()

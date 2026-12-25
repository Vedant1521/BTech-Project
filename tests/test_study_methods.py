"""Iteration 22: the testing methods of RQ4, with answers worked out by hand.

The pairs come from the made-up store (src/order_study/practice.py). `add` looks, then writes the sum, and
then ends: three requests. `set` writes a fixed number: two requests. A note is written and then crossed out.
"""
from __future__ import annotations

import json
import random
import sys
import tempfile
import unittest
from collections.abc import Callable
from itertools import combinations, permutations
from pathlib import Path
from statistics import fmean
from typing import Any
from unittest import mock

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
for folder in ("src", "scripts", "tests"):
    if str(REPO_ROOT / folder) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / folder))

import study_methods
import study_pairs
from dpor_explorer.explorer import ExplorerMode, explore_workflow
from live_agents.k1 import Limits, ReplyLog
from live_agents.task_agent import OneReplyPerSet
from order_study import practice
from order_study.databases import OTHER_RESULT, database
from study_methods import (
    DPOR, EVERY, FROM_ALONE, LATER_STARTS, NATURAL, ONE_SWITCH, PREDICT_FIRST, RANDOM, AsWorkflow, ReplySet, compare_searches, every_order,
    from_runs_alone, on_stored_replies, one_run, predict_first, reply_set, with_dpor,
)
from study_orders import StudyOrders, Timing, Unaware, run_alone, search, timed_steps
from study_pairs import PairJob, measure_pair
from workflow_specs.original_tools import Call

ADD, ADD_7, SET, SET_4, LOOK = "add-5-figs", "add-7-figs", "set-3-figs", "set-4-figs", "look-figs"
STORED = (RANDOM, ONE_SWITCH, EVERY, DPOR, FROM_ALONE, PREDICT_FIRST)

# pair: orders, orders with DPOR, requests of every order, requests of the runs alone
SIZES = {
    (ADD, ADD_7): (6, 4, 10, 6),  # the two looks do not affect each other, everything else does. Each agent can be told two numbers
    (ADD, SET): (3, 3, 7, 5),  # the set comes first, in between or last. Only `add` can be told something else
    (SET, SET_4): (2, 2, 4, 4),
    (LOOK, SET): (2, 2, 5, 4),
    ("note-0", "note-1"): (6, 2, 10, 6),  # only writing the notes conflicts. An agent whose note is number 2 asks two other questions
    (ADD, "add-7-corn"): (6, 1, 6, 6),
}


class StoreCase(unittest.TestCase):
    def setUp(self) -> None:
        self.model, self.source = self.stand_in(practice.stand_in()), database("practice")

    def stand_in(self, transport: httpx.MockTransport) -> OneReplyPerSet:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        client = httpx.Client(base_url="https://stand-in.invalid/v1", transport=transport)
        return OneReplyPerSet(ReplyLog(Path(folder.name) / "a.jsonl"), "stand-in", {"max_tokens": 9}, client=client, limits=Limits(0, 10**6, 0, 0))

    def stand_in_that(self, does: Callable[[str, list[str]], Call | None | bool]) -> OneReplyPerSet:
        """`does` gets the task and what the tools have said. It returns a call, None to end, or True to do what the usual stand-in does."""

        def answer(request: httpx.Request) -> httpx.Response:
            messages = json.loads(request.content)["messages"]
            task, told = messages[1]["content"], [message["content"] for message in messages if message["role"] == "tool"]
            call = practice.next_call(task, told, 1) if (chosen := does(task, told)) is True else chosen
            return practice.chat_reply("stand-in", [call] if call else [])  # type: ignore[list-item]

        return self.stand_in(httpx.MockTransport(answer))

    def follow(self, pair: tuple[str, str], usual: set[str] | None = None) -> ReplySet:
        """`usual` is what both turns give, if nothing else is said. The stand-in makes no mistakes, so other reply sets would agree."""
        orders = search(self.source, self.model, pair, 0, 300)
        alone = Unaware(self.source, *(run_alone(self.source, agent) for agent in orders.agents))
        return reply_set(orders, alone, {orders.ends[state] for state in orders.turns} if usual is None else usual)


class SearchTests(StoreCase):
    def test_the_size_of_every_search(self) -> None:
        for pair, (orders, with_dpor_, requests, alone) in SIZES.items():
            sizes, fault = compare_searches(self.follow(pair))
            self.assertEqual((sizes["orders"], sizes["orders_with_dpor"], sizes["requests"], sizes["requests_alone"], fault), (orders, with_dpor_, requests, alone, ""), pair)
            self.assertEqual(sizes["requests_with_dpor"], requests, pair)

    def test_dpor_reaches_every_result_and_asks_for_every_reply(self) -> None:
        tasks = [ADD, ADD_7, SET, SET_4, LOOK, "add-5-corn", "note-0", "note-1", "pick-0", "pick-1"]
        for pair in combinations(tasks, 2):
            sizes, fault = compare_searches(self.follow(pair))
            self.assertEqual(fault, "", pair)
            self.assertLessEqual(sizes["orders_with_dpor"], sizes["orders"], pair)

    def test_a_dpor_that_overlooks_conflicts_is_caught(self) -> None:
        one = self.follow((ADD, ADD_7))
        with mock.patch.object(study_methods, "touched", lambda *_: (frozenset(), frozenset())):
            self.assertEqual(compare_searches(one)[1], "DPOR misses a result")
        with mock.patch.object(study_methods, "touched", lambda *_: (frozenset(), frozenset())):
            self.assertEqual(compare_searches(self.follow((LOOK, SET)))[1], "DPOR asks for other replies")

    def test_a_wrong_prediction_is_caught(self) -> None:
        one = self.follow((ADD, ADD_7))
        broken = Unaware(self.source, *one.alone.runs)
        broken.settled = {state: json.dumps({"stock": {"figs": 99}}) for state in broken.settled}
        self.assertEqual(compare_searches(one._replace(alone=broken))[1], "an order without news does not end as foretold")


    def test_an_agent_may_do_something_else_with_another_number(self) -> None:
        """Then the runs alone foretell the wrong result. That is no fault of ours, because the agent's request was not the same to the letter."""
        self.model = self.stand_in_that(lambda _task, told: None if told == ["Note 2 saved."] else True)
        one = self.follow(("note-0", "note-1"))
        both_crossed = json.dumps({"notes": [["remark 0", True], ["remark 1", True]]})
        self.assertEqual(set(one.alone.settled.values()), {both_crossed})
        self.assertNotIn(both_crossed, one.orders.ends.values())
        self.assertEqual(compare_searches(one)[1], "")


class MethodTests(StoreCase):
    timings = [Timing("test", number) for number in range(200)]

    def test_tool_calls_of_a_complete_search(self) -> None:
        """The full search runs each step between two states once. DPOR runs every order, but not the part that it shares with the order before.

        Two notes: 16 steps, because only the last steps lead to equal states. DPOR has 2 orders of 4 calls that share nothing. Two adders:
        14 steps. DPOR has 4 orders. One shares both looks with the order before, one shares the first look, and one shares nothing: 4 + 2 + 3 + 4.
        In the last one the other agent's look is asleep, and one more call tells which record it reads.
        """
        everything = {(SET, SET_4): (4, 4), ("note-0", "note-1"): (16, 8), (ADD, ADD_7): (14, 13 + 1)}
        for pair, (full, dpor) in everything.items():
            one = self.follow(pair)
            one = one._replace(usual=set(one.orders.ends.values()))  # nothing to find, so no method stops early
            self.assertEqual(every_order(one, random.Random(1)).tool_calls, full, pair)
            self.assertEqual([with_dpor(one, first).tool_calls for first in (0, 1)], [dpor, dpor], pair)

    def test_a_step_that_many_timed_runs_share_costs_one_tool_call(self) -> None:
        """A look and a set. Alone 2 calls, the prediction 4 (the look also after the set), and then each of the 4 steps once."""
        self.assertEqual(predict_first(self.follow((LOOK, SET)), self.timings, random.Random(1)).tool_calls, 2 + 4 + 4)

    def test_an_unlikely_order_is_not_forgotten(self) -> None:
        """Even if no timed run shows the error, or if there is no timed run at all."""
        one = self.follow((ADD, ADD_7))
        self.assertTrue(from_runs_alone(one, []).found)
        only_after_news = one._replace(usual=set(one.alone.settled.values()))
        self.assertFalse(from_runs_alone(only_after_news, []).found)
        self.assertTrue(predict_first(only_after_news, [], random.Random(1)).found)

    def test_it_asks_first_for_what_the_most_runs_wait_for(self) -> None:
        """Told that there are 15, "add 7" writes 99. In two of three runs it is told so, and there it needs two more replies to end."""
        self.model = self.stand_in_that(lambda task, told: ("put", {"item": "figs", "number": 99}) if "7" in task and len(told) == 1 and "15" in told[0] else True)
        one = self.follow((ADD, ADD_7))
        one = one._replace(usual={result for result in one.orders.ends.values() if "99" not in result})
        first = {agent: next(t for t in self.timings if [a for _s, a in timed_steps(one.orders, t)] == [agent, agent, 1 - agent, 1 - agent]) for agent in (0, 1)}
        self.assertEqual(predict_first(one, [first[0], first[1], first[0]], random.Random(1))[1::2], (2, True))
        self.assertEqual(predict_first(one, [first[1], first[0], first[1]], random.Random(1))[1::2], (4, True))

    def test_a_natural_run_pays_for_every_reply(self) -> None:
        one = self.follow((ADD, ADD_7))
        odd = [one_run(one, timed_steps(one.orders, timing)) for timing in self.timings]
        self.assertEqual({(a.requests, a.new_requests, a.tool_calls) for a in odd}, {(6, 6, 4)})
        self.assertTrue(0.3 < sum(a.found for a in odd) / len(odd) < 0.7)

    def test_the_runs_alone_foretell_a_lost_change_without_a_request(self) -> None:
        for pair, alone, walk in (((ADD, ADD_7), 6, 4), ((ADD, SET), 5, 3)):
            one = self.follow(pair)
            found = from_runs_alone(one, self.timings)
            self.assertEqual((found.requests, found.new_requests, found.found), (alone, 0, True), pair)
            steps_of_the_prediction = sum(map(len, one.alone.moves.values()))
            self.assertEqual(found.tool_calls, walk + steps_of_the_prediction + walk, pair)
            self.assertEqual(predict_first(one, self.timings, random.Random(1)), found)

    def test_where_nothing_is_wrong_the_complete_methods_ask_everything(self) -> None:
        for pair in ((SET, SET_4), (LOOK, SET), ("note-0", "note-1"), (ADD, "add-7-corn")):
            one, (_orders, _dpor, requests, alone) = self.follow(pair), SIZES[pair]
            for attempt in (every_order(one, random.Random(1)), with_dpor(one, 0), with_dpor(one, 1), predict_first(one, self.timings, random.Random(1))):
                self.assertEqual((attempt.requests, attempt.new_requests, attempt.found), (requests, requests - alone, False), pair)
            self.assertEqual(from_runs_alone(one, self.timings)[:2], (alone, 0), pair)

    def test_the_fewest_and_the_most_requests_of_a_search_that_stops_early(self) -> None:
        """Two adders. The error needs both looks, one write and the other write: 6 requests at best.

        Whoever writes first after its own look alone leads the search astray, at the cost of two replies per agent at most.
        """
        one = self.follow((ADD, ADD_7))
        for seed in range(50):
            attempt = every_order(one, random.Random(seed))
            self.assertTrue(attempt.found)
            self.assertTrue(6 <= attempt.requests <= 10 and attempt.new_requests == attempt.requests - 6)

    def test_an_error_that_the_runs_alone_do_not_foretell(self) -> None:
        """If the usual results hold everything that an unaware run gives, only a reply after news can be wrong. The complete method still finds it."""
        one = self.follow((ADD, SET))
        told_late = {result for result in one.orders.ends.values() if result not in one.alone.settled.values()}
        self.assertEqual(len(told_late), 1)  # the set first, then the sum of 3 and 5
        one = one._replace(usual=set(one.orders.ends.values()) - told_late)
        self.assertFalse(from_runs_alone(one, self.timings).found)
        found = predict_first(one, self.timings, random.Random(1))
        self.assertEqual((found.found, found.new_requests), (True, 2))  # after the look that says 3, and after the write that follows

    def test_all_methods_together(self) -> None:
        one = self.follow((ADD, ADD_7))
        found = on_stored_replies([one, one], self.timings, "x")
        self.assertEqual(tuple(found), STORED)
        for name, method in found.items():
            self.assertGreaterEqual(method["requests_per_attempt"], 6)
            self.assertAlmostEqual(method["requests_per_attempt"] - method["new_requests_per_attempt"], 6, msg=name)
            self.assertGreater(method["chance_per_attempt"], 0.9)
        self.assertNotIn(NATURAL, found)


class GroupTests(StoreCase):
    """Three agents and more. No reply is asked for, because only their runs alone are used."""

    def runs(self, *tasks: str) -> list[Any]:
        return [run_alone(self.source, self.source.agent(self.model, task, 0)) for task in tasks]

    def test_three_agents(self) -> None:
        """Both adders look before anyone writes, or somebody is told something new. So the last writer decides, and no turn explains it."""
        alone = Unaware(self.source, *self.runs(ADD, ADD_7, SET))
        self.assertEqual({json.loads(result)["stock"]["figs"] for result in alone.settled.values()}, {15, 17, 3})
        self.assertEqual(alone.in_turn, set())
        self.assertFalse(any(map(alone.explained, alone.settled.values())))

    def test_one_adder_among_blind_writers(self) -> None:
        """The adder can go first, and then the turns explain both numbers of the others, but not its own sum."""
        alone = Unaware(self.source, *self.runs(ADD, SET, SET_4))
        numbers = {json.loads(result)["stock"]["figs"]: alone.explained(result) for result in alone.settled.values()}
        self.assertEqual(numbers, {3: True, 4: True, 15: False})

    def test_the_number_of_a_new_note_is_no_news(self) -> None:
        """Each agent crosses out its own note, whatever its number. In every order somebody's note has another number than alone."""
        alone = Unaware(self.source, *self.runs("note-0", "note-1"))
        self.assertEqual(set(alone.settled), set(alone.ends))
        self.assertEqual(set(alone.settled.values()), {json.dumps({"notes": [["remark 0", True], ["remark 1", True]]})})
        self.assertFalse(any(map(alone.is_exact, alone.settled)))
        apart = Unaware(self.source, *self.runs("note-0", SET))
        self.assertTrue(all(map(apart.is_exact, apart.settled)))

    def test_timed_runs_of_three_agents(self) -> None:
        """No agent waits for another. So the calls come in the order of the times at which they are due."""
        alone = Unaware(self.source, *self.runs("note-0", "note-1", "note-2"))
        for number in range(50):
            timing = Timing("three", number)
            due = sorted((sum(timing.reply(agent, n) + timing.tool(agent, n) for n in range(call + 1)), agent) for agent in range(3) for call in range(2))
            self.assertEqual([agent for _state, agent in timed_steps(alone, timing)], [agent for _due, agent in due])

    def test_dpor_gives_the_same_for_groups_with_fewer_steps(self) -> None:
        groups = [(ADD, ADD_7, SET), (ADD, SET, SET_4), (ADD, ADD_7, "add-5-corn"), ("note-0", "note-1", "note-2"), (ADD, SET, "add-5-corn", "add-7-corn")]
        for tasks in groups:
            runs = self.runs(*tasks)
            full, lazy = Unaware(self.source, *runs), Unaware(self.source, *runs, every_order=False)
            workflow = AsWorkflow(lazy, sum(len(run.calls) for run in runs))
            explore_workflow(workflow, ExplorerMode.FIELD_RW_DPOR)
            self.assertEqual({lazy.ends[state] for state in workflow.ends if lazy.is_settled(state)}, set(full.settled.values()), tasks)
            self.assertEqual(lazy.in_turn, full.in_turn, tasks)
        self.assertLess(workflow.tool_calls, sum(map(len, full.moves.values())))  # the last group: two pairs that do not affect each other

    def test_a_prediction_agrees_with_agents_that_really_run_together(self) -> None:
        """Every order of three live agents, told apart by whether somebody was told something new."""
        tasks = (ADD, ADD_7, SET)
        agents = [self.source.agent(self.model, task, 0) for task in tasks]
        live = StudyOrders(self.source, agents, 300)  # type: ignore[arg-type]
        alone, runs = Unaware(self.source, *self.runs(*tasks)), self.runs(*tasks)
        self.assertEqual({live.ends[live.run_in_turn(p)] for p in permutations(range(3))}, live.in_turn)
        without_news = {result for state, result in live.ends.items() if [told for _made, told in json.loads(state)[1:]] == [run.texts for run in runs]}
        self.assertEqual(without_news, set(alone.settled.values()))


class TimedRunTests(StoreCase):
    """What the program says about the timed runs of a pair, against a simulation that follows each run by itself."""

    names = (
        "without_news", "without_news_and_as_foretold", "foretold_unusual", "unusual_and_foretold", "never_in_turn_and_foretold",
        "explained_by_no_turn", "unusual_and_explained_by_no_turn",
    )

    def setUp(self) -> None:
        super().setUp()
        self.model = self.stand_in(practice.stand_in(faults=0.4))

    def job(self, pair: tuple[str, str], timed: int = 60) -> PairJob:
        return PairJob(None, "practice", pair, (0, 1, 2), 300, timed, timed, "x")  # type: ignore[arg-type]

    def together(self, pair: tuple[str, str], number: int, order: list[int]) -> tuple[str, list[list[str]]]:
        """Both agents make their calls in this order. An agent that has ended is passed over, and at the end the others go on."""
        agents, changed = [self.source.agent(self.model, task, number) for task in pair], {}
        texts: list[list[str]] = [[], []]
        told: list[list[str]] = [[], []]
        for agent in [*order, 0, 0, 0, 1, 1, 1]:
            if call := agents[agent].step(texts[agent]).call:
                reply = self.source.tools.call(changed, *call)
                texts[agent].append(reply.text)
                told[agent].append(self.source.tools.told(reply))
                changed = reply.changed
        return self.source.result(changed), told

    def simulated(self, pair: tuple[str, str], job: PairJob) -> dict[str, float]:
        turns = [[self.together(pair, number, order) for order in ([0] * 9, [1] * 9)] for number in job.sets]
        rows = []
        for number in job.sets:
            alone = [turns[number][agent][1][agent] for agent in (0, 1)]  # who goes first is not affected by the other one
            usual = {result for other in job.sets if other != number for result, _told in turns[other]}
            in_turn = {result for result, _told in turns[number]}
            explained = {result for result, told in turns[number] if told == alone}
            for n in range(job.timed_runs):
                timing = Timing(job.timing_seed(), n)
                due = sorted((sum(timing.reply(agent, k) + timing.tool(agent, k) for k in range(call + 1)), agent) for agent in (0, 1) for call in range(3))
                result, told = self.together(pair, number, [agent for _due, agent in due])
                quiet, unusual, odd = told == alone, result not in usual, told == alone and result not in explained
                rows.append((quiet, quiet, quiet and unusual, quiet and unusual, quiet and result not in in_turn, odd, odd and unusual))
        return {name: fmean(column) for name, column in zip(self.names, zip(*rows))}

    def test_the_shares_of_foretold_runs(self) -> None:
        seen: dict[str, set[float]] = {name: set() for name in self.names}
        for item in ("figs", "corn", "jam"):
            for a, b in (("add-5", "add-7"), ("add-5", "set-3"), ("set-3", "set-4"), ("look", "set-4")):
                pair = (f"{a}-{item}", f"{b}-{item}")
                found, expected = measure_pair(self.job(pair), self.model), self.simulated(pair, self.job(pair))
                for name in self.names:
                    self.assertAlmostEqual(found[name], expected[name], msg=f"{pair} {name}")
                    seen[name].add(round(found[name], 9))
        for name, values in seen.items():
            self.assertGreater(len(values), 1, name)  # the simulation is only a test of what varies
        self.assertNotEqual(seen["foretold_unusual"], seen["without_news"])

    def test_a_forecast_that_is_wrong_does_not_count(self) -> None:
        """Both write a note and then the number 1. But whoever gets note 2 looks first and adds 10, which nobody can know from the runs alone.

        So taking turns gives 11. If they overlap, the end is 1, as foretold, or 20, if the other one writes between the look and the sum.
        """

        def does(task: str, told: list[str]) -> Call | None:
            if not told:
                return "write_note", {"text": task}
            if told[0] == "Note 2 saved." and len(told) < 3:
                return ("look", {"item": "figs"}) if len(told) == 1 else ("put", {"item": "figs", "number": json.loads(told[1])["number"] + 10})
            return ("put", {"item": "figs", "number": 1}) if len(told) == 1 else None

        self.model = self.stand_in_that(does)
        found = measure_pair(self.job(("note-0", "note-1")), self.model)
        self.assertEqual(found["without_news"], 1)
        self.assertEqual(found["never_in_turn_and_foretold"], found["without_news_and_as_foretold"])  # the ends in 1
        self.assertTrue(0 < found["never_in_turn_and_foretold"] < found["never_in_turn"])

    def test_a_fault_of_the_searches_stops_the_program(self) -> None:
        job = self.job((ADD, ADD_7), 5)
        self.assertNotIn("fault", measure_pair(job, self.model))
        with mock.patch.object(study_pairs, "compare_searches", lambda _one: ({"orders": 1}, "DPOR misses a result")):
            self.assertRegex(measure_pair(job, self.model)["fault"], "set 0: DPOR misses a result")


class ReportTests(unittest.TestCase):
    def test_an_error_that_a_method_never_finds_counts_as_infinitely_many_requests(self) -> None:
        from run_order_study import testing_methods

        def row(chance: float) -> dict[str, Any]:
            cost = {"requests_per_attempt": 6, "new_requests_per_attempt": 1, "tool_calls_per_attempt": 4, "chance_per_attempt": chance}
            return {"methods": {NATURAL: cost}}

        found = testing_methods([row(0.5), row(0.25), row(0)])[NATURAL]
        self.assertEqual((found["pairs"], found["pairs_where_it_finds_the_error"]), (3, 2))
        self.assertEqual((found["requests"]["by_pair"], found["requests"]["median"], found["new_requests"]["median"], found["tool_calls"]["median"]), ([12, 24, None], 24, 4, 16))
        self.assertIsNone(testing_methods([row(0.5), row(0), row(0)])[NATURAL]["requests"]["median"])

    def test_the_shares_of_a_group_weigh_every_timed_run_the_same(self) -> None:
        from report_predictions import KEEP, summary

        def row(**some: float) -> dict[str, Any]:
            return {**dict.fromkeys(KEEP[:10], 0.0), "searches": {"orders": 3}, **some}

        rows = [
            row(excess_error=0.1, never_in_turn=0.3, never_in_turn_and_foretold=0.3, unusual=0.4, unusual_and_foretold=0.1, without_news=0.5, without_news_and_as_foretold=0.5),
            row(excess_error=-0.1, never_in_turn=0.1, explained_by_no_turn=0.2, unusual_and_explained_by_no_turn=0.05),
        ]
        found = summary(rows)
        self.assertEqual((found["pairs"], found["pairs_with_excess_error"], found["searches"]), (2, 1, {"orders": 6}))
        expected = {"runs_never_in_turn_foretold": 0.75, "unusual_runs_foretold": 0.25, "runs_without_news_as_foretold": 1, "runs_that_no_turn_explains_unusual": 0.25}
        for name, share in expected.items():
            self.assertAlmostEqual(found[f"of_the_{name}"], share, msg=name)
        self.assertIsNone(summary([row()])["of_the_unusual_runs_foretold"])


class PairsThatMeetTests(StoreCase):
    def test_every_pair_that_can_go_wrong_is_foretold(self) -> None:
        """In the store every overlap error is one that nobody is told about."""
        meet: Callable[[str, str], bool] = lambda a, b: self.source.group((a, b)) == OTHER_RESULT
        for pair in combinations([task for task in self.source.tasks if task.endswith("-figs")], 2):
            one = self.follow(pair)
            unexplained = {result for result in one.alone.settled.values() if not one.alone.explained(result)}
            self.assertEqual(bool(unexplained), meet(*pair), pair)
            self.assertEqual(unexplained, set(one.orders.ends.values()) - set(one.usual), pair)


class DocumentTests(unittest.TestCase):
    """The numbers about the pilot in docs/order-study-program.md come from its stored reports."""

    def setUp(self) -> None:
        self.text = (REPO_ROOT / "docs" / "order-study-program.md").read_text(encoding="utf-8")
        self.inkling, self.lightning = (json.loads((REPO_ROOT / "runs" / "live-pilot" / model / "predictions.json").read_text()) for model in ("inkling", "lightning"))

    def assert_row(self, name: str, *cells: str) -> None:
        self.assertIn(f"| {name} | {' | '.join(cells)} |", self.text.replace("**", ""))

    def test_costs_until_the_first_error(self) -> None:
        names = {
            NATURAL: "Natural runs", LATER_STARTS: "Random start times", RANDOM: "Random orders", ONE_SWITCH: "One switch", EVERY: "Every order",
            DPOR: "Every order with DPOR", FROM_ALONE: "Predicted from the runs alone", PREDICT_FIRST: "Predict first, then ask",
        }
        for method, name in names.items():
            cells = []
            for report in (self.inkling, self.lightning):
                found = report["requests_until_the_first_error"][method]
                pairs, finds = found["pairs"], found["pairs_where_it_finds_the_error"]
                cells.append(" / ".join(f"{found[cost]['median']:.1f}" for cost in ("requests", "new_requests", "tool_calls")) + (f" (finds {finds})" if finds < pairs else ""))
            self.assert_row(name, *cells)
        self.assertIn("| Method | Inkling, 11 pairs | Lightning, 5 pairs |", self.text)
        self.assertEqual([report["requests_until_the_first_error"][NATURAL]["pairs"] for report in (self.inkling, self.lightning)], [11, 5])

    def test_what_the_runs_alone_foretell(self) -> None:
        def of(field: str, group: str) -> list[float]:
            return [report["by_group"][group][field] for report in (self.inkling, self.lightning)]

        shown = "book, all meetings shown"
        self.assert_row("Finished pairs", *(str(sum(one["pairs"] for one in report["by_group"].values())) for report in (self.inkling, self.lightning)))
        self.assert_row("Damaged runs in the risky pairs that the runs alone foretell", *(f"{share:.0%}" for share in of("of_the_runs_never_in_turn_foretold", "risky")))
        self.assert_row("The same for double bookings, if the search shows all meetings", *(f"{share:.0%}" for share in of("of_the_runs_never_in_turn_foretold", shown)))
        unusual = [f"{share:.0%}" for share in of("of_the_runs_that_no_turn_explains_unusual", "risky")]
        self.assertIn(f"only {unusual[0]} (Inkling) and {unusual[1]} (Lightning) end in a result that is unusual", self.text)
        self.assertIn(f"{of('of_the_runs_without_news_as_foretold', 'book')[1]:.0%} of Lightning's runs without news end as foretold", self.text)

    def test_the_size_of_the_searches(self) -> None:
        for name, what, digits in (("Orders of all pairs together, per reply set", "orders", 0), ("Requests for them", "requests", 1), ("Tool calls for them", "steps", 0)):
            cells = []
            for report in (self.inkling, self.lightning):
                both = [sum(one["searches"][field] for one in report["by_group"].values()) for field in (what, f"{what}_with_dpor")]
                cells.append(" and ".join(f"{number:,.{digits}f}" for number in both))
                if what == "requests":
                    self.assertEqual(*both)
            self.assert_row(f"{name}{':' if what == 'orders' else ','} without and with DPOR", *cells)


if __name__ == "__main__":
    unittest.main()

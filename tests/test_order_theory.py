"""Step 5.3: every statement of docs/order-theory.md on random small worlds.

The brute force at the top is written separately from the program. It follows every order one by one, joins
nothing and leaves nothing out. An agent is a function from its history (what the tools have told it) to its
next call, or None if it has ended.
"""
from __future__ import annotations

import json
import random
import sys
import unittest
from collections import Counter
from collections.abc import Callable
from fractions import Fraction
from itertools import combinations, permutations, product
from pathlib import Path
from typing import Any, NamedTuple

REPO_ROOT = Path(__file__).resolve().parents[1]
for folder in ("src", "scripts", "tests"):
    if str(REPO_ROOT / folder) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / folder))

from dpor_explorer.explorer import ExplorerMode, explore_workflow
from measure_original_tasks import EveryOrder
from order_study.databases import Database
from study_methods import AsWorkflow
from study_orders import Run, Unaware
from study_pairs import ALL_LOOKS, WriteChecks
from workflow_specs.original_tools import Call, Changed, OriginalTools, Reply

History = tuple[str, ...]
Agent = Callable[[History], Call | None]
RECORDS = ("x", "y", "z")


class Numbers(OriginalTools):
    """A few numbers that start at 0. Whether a write changes something depends on the old number, so every tool reads its record."""

    revision, policy, names = "numbers", "", ["add", "any", "look", "put", "swap"]
    looks = "any|look"
    tasks: dict[str, list[Call]] = {}

    def call(self, changed: Changed, name: str, arguments: dict[str, Any]) -> Reply:
        numbers, record, value = dict(changed.get("numbers", {})), arguments["record"], arguments.get("value")
        before = numbers.get(record, 0)
        after = {"any": before, "look": before, "put": value, "add": before + (value or 0), "swap": value}[name]
        numbers = {key: number for key, number in sorted({**numbers, record: after}.items()) if number}
        text = str(before) if name in ("look", "swap") else str(before > 0) if name == "any" else "ok"
        return Reply(text, False, {"numbers": numbers} if numbers else {}, frozenset({record}), frozenset({record}) if after != before else frozenset())

    def told(self, reply: Reply) -> str:
        return reply.text

    def result(self, changed: Changed) -> str:
        return json.dumps(changed, sort_keys=True)


TOOLS = Numbers()
SMALL = Database("small", "small", TOOLS, "", {}, 10, TOOLS.result, lambda *_: True)


# --- Brute force


class Done(NamedTuple):
    order: tuple[int, ...]
    histories: tuple[History, ...]
    result: str
    touched: tuple[tuple[frozenset[str], frozenset[str]], ...]  # what each step read and wrote


def step(changed: Changed, call: Call) -> Reply:
    return TOOLS.call(changed, *call)


def every_order(agents: list[Agent]) -> dict[tuple[int, ...], Done]:
    found: dict[tuple[int, ...], Done] = {}

    def go(order: tuple[int, ...], histories: tuple[History, ...], changed: Changed, touched: tuple[Any, ...]) -> None:
        calls = [agent(history) for agent, history in zip(agents, histories)]
        if not any(calls):
            found[order] = Done(order, histories, TOOLS.result(changed), touched)
        for number, call in enumerate(calls):
            if call:
                reply = step(changed, call)
                after = tuple((*h, reply.text) if n == number else h for n, h in enumerate(histories))
                go((*order, number), after, reply.changed, (*touched, (reply.reads, reply.writes)))

    go((), tuple(() for _ in agents), {}, ())
    return found


def follow(agents: list[Agent], who: Callable[[int, list[int]], int]) -> Done:
    """One order. `who` picks the next agent from those that can act."""
    order, histories, changed = [], [() for _ in agents], {}  # type: ignore[var-annotated]
    while able := [n for n, agent in enumerate(agents) if agent(histories[n])]:
        number = who(len(order), able)
        reply = step(changed, agents[number](histories[number]))  # type: ignore[arg-type]
        histories[number], changed = (*histories[number], reply.text), reply.changed
        order.append(number)
    return Done(tuple(order), tuple(histories), TOOLS.result(changed), ())


def alone(agent: Agent) -> Run:
    calls, texts, changed = [], [], {}  # type: ignore[var-annotated]
    while call := agent(tuple(texts)):
        reply = step(changed, call)
        calls.append(call)
        texts.append(reply.text)
        changed = reply.changed
    return Run(calls, texts, texts, frozenset(), frozenset(), changed, 0, len(calls) + 1, "", "", [True] * len(calls))


def replay(runs: list[Run], order: tuple[int, ...]) -> tuple[bool, str]:
    """Makes the recorded calls in this order. Did everybody hear what was recorded, and how do the records end?"""
    made, changed, same = [0] * len(runs), {}, True  # type: ignore[var-annotated]
    for number in order:
        reply = step(changed, runs[number].calls[made[number]])
        same &= reply.text == runs[number].texts[made[number]]
        made[number], changed = made[number] + 1, reply.changed
    return same, TOOLS.result(changed)


def some_agent(seed: str, most_calls: int = 3, tools: tuple[str, ...] = ("look", "look", "put", "add", "swap")) -> Agent:
    def agent(history: History) -> Call | None:
        rng = random.Random(f"{seed}/{json.dumps(history)}")
        if len(history) >= most_calls or (history and rng.random() < 0.15):
            return None
        name = rng.choice(tools)
        arguments = {"record": rng.choice(RECORDS)}
        return name, arguments if TOOLS.only_looks(name) else {**arguments, "value": rng.randint(1, 2)}

    return agent


def with_change(agent: Agent, history: History, call: Call | None) -> Agent:
    """The same agent, except that after `history` it makes `call` and ends."""
    return lambda h: call if h == history else None if h[: len(history)] == history else agent(h)


def worlds(count: int, agents: int = 2, most_calls: int = 3) -> list[list[Agent]]:
    return [[some_agent(f"{world}/{n}", most_calls) for n in range(agents)] for world in range(count)]


def asked(histories: tuple[History, ...]) -> set[tuple[int, History]]:
    """One request after every history an agent has had on the way."""
    return {(number, history[:n]) for number, history in enumerate(histories) for n in range(len(history) + 1)}


class Together(EveryOrder):
    """The program's own search, with these agents."""

    def __init__(self, agents: list[Agent]) -> None:
        self.agents = agents
        super().__init__(TOOLS, *([] for _ in agents))

    def next_call(self, agent: int, known: list[str]) -> Call | None:
        return self.agents[agent](tuple(known))

    def after(self, agent: int, known: list[str], text: str) -> list[str]:
        return [*known, text]


# --- The statements


class DporTests(unittest.TestCase):
    def test_lemma_1_a_swap_changes_nothing(self) -> None:
        swaps = 0
        for agents in [*worlds(60), *worlds(12, 3, 2)]:
            orders = every_order(agents)
            for done in orders.values():
                for n, (a, b) in enumerate(zip(done.order, done.order[1:])):
                    if a != b and independent(done.touched[n], done.touched[n + 1]):
                        other = orders[(*done.order[:n], b, a, *done.order[n + 2 :])]
                        self.assertEqual((other.histories, other.result), (done.histories, done.result))
                        swaps += 1
        self.assertGreater(swaps, 1000)

    def test_t1_one_order_of_each_class_asks_for_every_reply(self) -> None:
        rng, fewer = random.Random(1), 0
        for agents in [*worlds(80), *worlds(12, 3, 2)]:
            orders = every_order(agents)
            everything = set().union(*(asked(done.histories) for done in orders.values()))
            classes = classes_of(orders)
            fewer += len(classes) < len(orders)
            chosen = [orders[rng.choice(sorted(some))] for some in classes]
            self.assertEqual(set().union(*(asked(done.histories) for done in chosen)), everything)

            search = Together(agents)
            by_dpor: set[tuple[int, History]] = set()
            workflow = AsWorkflow(search, 9, lambda state: by_dpor.update(asked(tuple(tuple(known) for _made, known in json.loads(state)[1:]))))
            summary = explore_workflow(workflow, ExplorerMode.FIELD_RW_DPOR)
            self.assertEqual(by_dpor, everything)
            self.assertEqual({search.ends[state] for state in workflow.ends}, {done.result for done in orders.values()})
            self.assertEqual(summary.schedules_explored, len(classes))  # it is optimal: one order per class
        self.assertGreater(fewer, 80)


def independent(one: tuple[frozenset[str], frozenset[str]], other: tuple[frozenset[str], frozenset[str]]) -> bool:
    return not (one[1] & (other[0] | other[1]) or other[1] & one[0])


def classes_of(orders: dict[tuple[int, ...], Done]) -> list[set[tuple[int, ...]]]:
    left, found = set(orders), []
    while left:
        some, todo = set(), [left.pop()]
        while todo:
            order = todo.pop()
            some.add(order)
            touched = orders[order].touched
            for n, (a, b) in enumerate(zip(order, order[1:])):
                swapped = (*order[:n], b, a, *order[n + 2 :])
                if a != b and swapped not in some and independent(touched[n], touched[n + 1]):
                    todo.append(swapped)
        left -= some
        found.append(some)
    return found


class PredictionTests(unittest.TestCase):
    def test_t5_an_order_without_news_ends_as_the_replay_says(self) -> None:
        without = with_ = 0
        for agents in [*worlds(150), *worlds(25, 3, 2)]:
            runs = [alone(agent) for agent in agents]
            recorded = tuple(tuple(run.texts) for run in runs)
            foretold = set()
            for done in every_order(agents).values():
                complete = all(done.order.count(n) == len(run.calls) for n, run in enumerate(runs))
                if done.histories == recorded:
                    self.assertEqual(replay(runs, done.order), (True, done.result))
                    foretold.add(done.result)
                    without += 1
                elif complete:
                    self.assertFalse(replay(runs, done.order)[0])
                    with_ += 1
            program = Unaware(SMALL, *runs)
            self.assertEqual(set(program.settled.values()), foretold)
        self.assertGreater(min(without, with_), 500)

    def test_t5_the_beginning_of_an_order_has_no_news_either(self) -> None:
        """So "no news" does not mean that the agents have finished. The records are still those of the replay."""
        unfinished = 0
        for agents in worlds(60):
            runs = [alone(agent) for agent in agents]
            for done in every_order(agents).values():
                histories, changed = [() for _ in agents], {}  # type: ignore[var-annotated]
                for made, number in enumerate(done.order, 1):
                    reply = step(changed, agents[number](histories[number]))  # type: ignore[arg-type]
                    histories[number], changed = (*histories[number], reply.text), reply.changed
                    if any(list(history) != run.texts[:len(history)] for history, run in zip(histories, runs)):
                        break
                    self.assertEqual(replay(runs, done.order[:made]), (True, TOOLS.result(changed)))
                    unfinished += any(agent(history) is not None for agent, history in zip(agents, histories))
        self.assertGreater(unfinished, 500)

    def test_t6_after_news_two_worlds_end_differently(self) -> None:
        tried = 0
        for agents in [*worlds(60), *worlds(12, 3, 2)]:
            runs = [alone(agent) for agent in agents]
            for start, number, history in news(agents, runs):
                self.assert_two_worlds(agents, start, number, history)
                for call in (None, ("add", {"record": "x", "value": 9})):  # both worlds agree with the recorded runs
                    changed = [with_change(agent, history, call) if n == number else agent for n, agent in enumerate(agents)]
                    self.assertEqual([alone(agent) for agent in changed], runs)
                tried += 1
        self.assertGreater(tried, 200)

    def test_t6_corollary_no_history_may_be_left_out(self) -> None:
        for agents in worlds(25):
            for done in list(every_order(agents).values())[::7]:
                for cut in range(len(done.order) + 1):
                    start = done.order[:cut]
                    for number in range(len(agents)):
                        self.assert_two_worlds(agents, start, number, done.histories[number][: start.count(number)])

    def assert_two_worlds(self, agents: list[Agent], start: tuple[int, ...], number: int, history: History) -> None:
        """The first steps are the same. Then the others finish, and then this agent either ends or adds 9 to a record."""
        ends = []
        for call in (None, ("add", {"record": "x", "value": 9})):
            changed = [with_change(agent, history, call) if n == number else agent for n, agent in enumerate(agents)]
            last = follow(changed, lambda n, able: start[n] if n < len(start) else next((a for a in able if a != number), number))
            self.assertEqual(last.order[: len(start)], start)
            ends.append(last.result)
        self.assertNotEqual(*ends)

    def test_t8a_the_runs_alone_decide_whether_a_turn_explains_a_result(self) -> None:
        answers = {True: 0, False: 0}
        for agents in [*worlds(150), *worlds(30, 3, 2)]:
            runs, orders = [alone(agent) for agent in agents], every_order(agents)
            turns = [done for done in orders.values() if any(done.order == tuple(n for n in turn for _ in range(done.order.count(n))) for turn in permutations(range(len(agents))))]
            program = Unaware(SMALL, *runs)
            for done in orders.values():
                if done.histories == tuple(tuple(run.texts) for run in runs):
                    by_a_turn = any((turn.histories, turn.result) == (done.histories, done.result) for turn in turns)
                    self.assertEqual(program.explained(done.result), by_a_turn)
                    answers[by_a_turn] += 1
        self.assertGreater(min(answers.values()), 100)


def news(agents: list[Agent], runs: list[Run]) -> list[tuple[tuple[int, ...], int, History]]:
    """The shortest starts of orders after which some agent has just been told something new."""
    found = {}
    for done in every_order(agents).values():
        made = [0] * len(agents)
        for n, number in enumerate(done.order):
            made[number] += 1
            history = done.histories[number][: made[number]]
            if history != tuple(runs[number].texts[: made[number]]):
                found[done.order[: n + 1]] = (number, history)
                break
    return [(start, number, history) for start, (number, history) in sorted(found.items())]


class ChanceTests(unittest.TestCase):
    """All chances are fractions, worked out over every draw and every timing."""

    @staticmethod
    def timing(bits: tuple[int, ...]) -> Callable[[int, list[int]], int]:
        return lambda n, able: able[bits[n]] if len(able) == 2 else able[0]

    def test_t7_runs_alone_give_the_chances(self) -> None:
        some = 0
        for world in range(12):
            draws = [[some_agent(f"{world}/{n}/{draw}") for draw in range(3)] for n in range(2)]  # three equally likely behaviours each
            timings = list(product((0, 1), repeat=6))
            runs = [[alone(agent) for agent in behaviours] for behaviours in draws]

            def is_error(result: str, one: Run, other: Run) -> bool:
                explained = {end for order in ((0,) * len(one.calls) + (1,) * len(other.calls), (1,) * len(other.calls) + (0,) * len(one.calls)) for same, end in [replay([one, other], order)] if same}
                return result not in explained

            real, foretold, any_error = Fraction(0), {}, Fraction(0)
            for a, b in product(range(3), repeat=2):
                one, other = runs[0][a], runs[1][b]
                hits = 0
                for bits in timings:
                    done = follow([draws[0][a], draws[1][b]], self.timing(bits))
                    error = is_error(done.result, one, other)
                    no_news = done.histories == (tuple(one.texts), tuple(other.texts))
                    real += Fraction(no_news and error, 9 * len(timings))
                    any_error += Fraction(error, 9 * len(timings))
                    same, end = replay_timed([one, other], self.timing(bits))
                    hits += same and is_error(end, one, other)
                foretold[a, b] = Fraction(hits, len(timings))
            self.assertEqual(sum(foretold.values()) / 9, real)
            # Two recorded runs of each agent: the average over all four combinations is right on average.
            samples = [fraction_mean([foretold[a, b] for a in two for b in other]) for two in product(range(3), repeat=2) for other in product(range(3), repeat=2)]
            self.assertEqual(fraction_mean(samples), real)
            self.assertLessEqual(real, any_error)
            some += real > 0
        self.assertGreater(some, 4)

    def test_t7_has_no_lower_bound_for_damage(self) -> None:
        """The same runs alone and the same silent error. Only a turn shows whether it is damage, and there the second agent is told something new."""
        def agent(after_news: int) -> Agent:
            return lambda history: ("look", {"record": "x"}) if not history else ("put", {"record": "x", "value": 5 if history[0] == "0" else after_news}) if len(history) == 1 else None

        ends = {}
        for after_news in (5, 10):
            agents = [agent(after_news)] * 2
            runs = [alone(one) for one in agents]
            self.assertEqual([(run.calls[1][1]["value"], run.texts) for run in runs], [(5, ["0", "ok"])] * 2)
            overlap, *turns = (follow(agents, lambda n, _able, order=order: order[n]) for order in ((0, 1, 0, 1), (0, 0, 1, 1), (1, 1, 0, 0)))
            self.assertEqual(replay(runs, overlap.order), (True, overlap.result))
            self.assertFalse(any(replay(runs, turn.order)[0] for turn in turns))  # so no turn with these replies explains it
            ends[after_news] = overlap.result in {turn.result for turn in turns}
        self.assertEqual(ends, {5: True, 10: False})

    def test_a_shared_coin_breaks_t7(self) -> None:
        """Both agents put 1 on a shelf they pick by a coin. With one coin for both they always meet."""
        pick: list[Agent] = [lambda h, s=shelf: None if h else ("swap", {"record": s, "value": 1}) for shelf in ("x", "y")]  # type: ignore[misc]

        def meet(a: int, b: int) -> bool:
            return follow([pick[a], pick[b]], lambda _n, able: able[0]).histories != (("0",), ("0",))

        together = fraction_mean([Fraction(meet(coin, coin)) for coin in (0, 1)])
        from_runs_alone = fraction_mean([Fraction(not replay([alone(pick[a]), alone(pick[b])], (0, 1))[0]) for a in (0, 1) for b in (0, 1)])
        self.assertEqual((together, from_runs_alone), (1, Fraction(1, 2)))

    def test_t5_fails_for_an_agent_that_sees_the_clock(self) -> None:
        """This agent adds 1 if it is the first to act and 2 otherwise. Nobody is told anything new, but the replay is wrong."""
        now = [0]
        clock: Agent = lambda h: None if h else ("add", {"record": "x", "value": 1 if now[0] == 0 else 2})
        other: Agent = lambda h: None if h else ("add", {"record": "y", "value": 1})
        runs = [alone(clock), alone(other)]

        def who(n: int, able: list[int]) -> int:
            return 1 if 1 in able else 0

        def ticking(history: History) -> Call | None:
            return other(history) if not history else now.__setitem__(0, 1)  # type: ignore[func-returns-value]

        done = follow([clock, ticking], who)
        self.assertEqual(done.histories, tuple(tuple(run.texts) for run in runs))
        self.assertNotEqual(done.result, replay(runs, done.order)[1])


def replay_timed(runs: list[Run], who: Callable[[int, list[int]], int]) -> tuple[bool, str]:
    """Like `replay`, but the timing says who acts next. It stops at the first news."""
    made, changed, count = [0] * len(runs), {}, 0  # type: ignore[var-annotated]
    while able := [n for n, run in enumerate(runs) if made[n] < len(run.calls)]:
        number = who(count, able)
        reply = step(changed, runs[number].calls[made[number]])
        if reply.text != runs[number].texts[made[number]]:
            return False, ""
        made[number], changed, count = made[number] + 1, reply.changed, count + 1
    return True, TOOLS.result(changed)


Choice = Callable[[int, History], list[Call | None]]  # agent, what it has been told -> equally likely replies of the model
Chances = dict[Any, Fraction]


def some_choices(seed: str) -> Choice:
    """After each history the model gives one of two replies, whatever it said before (A7)."""
    models = [[some_agent(f"{seed}/{number}/{reply}", most_calls=2) for reply in range(2)] for number in range(2)]
    return lambda number, history: [agent(history) for agent in models[number]]


def runs_alone(choose: Choice, number: int) -> Chances:
    """How likely each run of this agent alone is. A run is its calls and what it is told."""
    found: Chances = {}

    def go(calls: tuple[Call | None, ...], history: History, changed: Changed, chance: Fraction) -> None:
        for call in (options := choose(number, history)):
            if call:
                reply = step(changed, call)
                go((*calls, call), (*history, reply.text), reply.changed, chance / len(options))
            else:
                run = json.dumps([[*calls, call], history])
                found[run] = found.get(run, Fraction(0)) + chance / len(options)

    go((), (), {}, Fraction(1))
    return found


def together(choose: Choice, bits: tuple[int, ...], *alone: str) -> Chances:
    """How likely each overlapping run of two agents is with this timing. A run is all calls, all that is told, and the final records.

    With runs `alone`, an agent repeats its recorded calls until it is told something else. Without them the model is always asked.
    """
    recorded, found = [json.loads(run) for run in alone], {}  # type: ignore[var-annotated]

    def replies(number: int, history: History) -> list[Call | None]:
        if recorded:
            calls, told = recorded[number]
            if list(history) == told[: len(history)]:
                return [calls[len(history)]]
        return choose(number, history)

    def go(done: tuple[Any, ...], histories: tuple[History, ...], waiting: tuple[Call | None, ...], changed: Changed, chance: Fraction) -> None:
        able = [number for number, call in enumerate(waiting) if call]
        if not able:
            run = json.dumps([done, histories, TOOLS.result(changed)])
            found[run] = found.get(run, Fraction(0)) + chance
            return
        number = able[bits[len(done)]] if len(able) == 2 else able[0]
        call = waiting[number]
        assert call
        reply = step(changed, call)
        histories = tuple((*h, reply.text) if n == number else h for n, h in enumerate(histories))
        for following in (options := replies(number, histories[number])):  # the next request is sent at once
            go((*done, (number, call)), histories, tuple(following if n == number else w for n, w in enumerate(waiting)), reply.changed, chance / len(options))

    first = [replies(number, ()) for number in range(2)]
    for start in product(*first):
        go((), ((), ()), start, {}, Fraction(1, len(first[0]) * len(first[1])))
    return found


class AfterNewsTests(unittest.TestCase):
    """T10: first the runs alone, and the model again only after the first news. All chances are fractions."""

    def test_t10_such_runs_are_as_likely_as_live_ones(self) -> None:
        with_news = 0
        for world in range(25):
            choose = some_choices(str(world))
            alone = [runs_alone(choose, number) for number in range(2)]
            told = [{tuple(json.loads(run)[1]) for run in runs} for runs in alone]
            for bits in product((0, 1), repeat=4):
                live, ours = together(choose, bits), {}  # type: ignore[var-annotated]
                for one, other in product(*alone):
                    for run, chance in together(choose, bits, one, other).items():
                        ours[run] = ours.get(run, Fraction(0)) + alone[0][one] * alone[1][other] * chance
                self.assertEqual(ours, live)
                self.assertEqual(sum(live.values()), 1)
                with_news += any(tuple(history) not in told[number] for run in live for number, history in enumerate(json.loads(run)[1]))
        self.assertGreater(with_news, 100)

    def test_a_plan_that_the_model_keeps_in_mind_breaks_t10(self) -> None:
        """This agent picks a number by a coin and keeps it in mind. A model that is asked anew after the news picks another one."""

        def agent(number: int, after_news: int) -> Agent:
            calls = lambda n: [("add", {"record": "x", "value": n}), ("look", {"record": "y"}), ("put", {"record": "z", "value": n})]  # noqa: E731
            return lambda history: calls(after_news if history[1:] == ("1",) else number)[len(history)] if len(history) < 3 else None

        def result(number: int, after_news: int) -> str:
            return follow([agent(number, after_news), planned(("put", "y", 1))], lambda _n, able: max(able)).result

        live = {result(number, number) for number in (1, 2)}
        self.assertEqual(live, {TOOLS.result({"numbers": {"x": n, "y": 1, "z": n}}) for n in (1, 2)})
        self.assertNotIn(result(1, 2), live)

    def test_a_slow_day_breaks_t10(self) -> None:
        """Agent 1 looks after its first reply and writes after its second. The other agent's first change is news, so the second reply is asked for anew."""
        def adds_five(history: History) -> Call | None:
            return ("look", {"record": "x"}) if not history else ("put", {"record": "x", "value": int(history[0]) + 5}) if len(history) == 1 else None

        def undone(first: int, second: int) -> bool:
            due = [(first, 0), (first + second, 0), (0.5, 1), (3.5, 1)]
            order = [number for _when, number in sorted(due)]
            done = follow([adds_five, planned(("add", "x", 1), ("add", "x", 1))], lambda n, _able: order[n])
            self.assertEqual(done.histories[0][0], "1")  # news
            return done.result == TOOLS.result({"numbers": {"x": 6}})  # and not 7

        days = (1, 3)
        self.assertEqual(fraction_mean([Fraction(undone(day, day)) for day in days]), Fraction(1, 2))  # live: both replies on one day
        self.assertEqual(fraction_mean([Fraction(undone(day, other)) for day in days for other in days]), Fraction(3, 4))  # the second one on another day


Calls = list[list[Call]]  # of each agent


def carry_out(calls: Calls, order: tuple[int, ...]) -> tuple[list[list[str]], str]:
    """These calls in this order: what each agent is told, and the records afterwards."""
    told, changed = [[] for _ in calls], {}  # type: ignore[var-annotated]
    for number in order:
        reply = step(changed, calls[number][len(told[number])])
        told[number].append(reply.text)
        changed = reply.changed
    return told, TOOLS.result(changed)


def is_change(calls: Calls, order: tuple[int, ...], n: int) -> bool:
    return calls[order[n]][order[:n].count(order[n])][0] not in ("any", "look")


def refused(calls: Calls, order: tuple[int, ...]) -> bool:
    """T9's check. Before each change: what if this agent had started after all that the others have done so far?"""
    for n, number in enumerate(order):
        if is_change(calls, order, n):
            others_first = tuple(sorted(order[:n], key=lambda other: other == number))
            if carry_out(calls, others_first) != carry_out(calls, order[:n]):
                return True
    return False


def planned(*calls: tuple[Any, ...]) -> Agent:
    """An agent that makes these calls whatever it is told."""
    plan: list[Call] = [(name, {"record": record, **({"value": value[0]} if value else {})}) for name, record, *value in calls]
    return lambda history: plan[len(history)] if len(history) < len(plan) else None


def fraction_mean(some: list[Fraction]) -> Fraction:
    return sum(some, Fraction(0)) / len(some)


class CheckTests(unittest.TestCase):
    """T9: a check that asks whether all would have been told the same if this agent had started only now."""

    def test_t9_it_lets_no_error_of_two_agents_through(self) -> None:
        seen: Counter[tuple[bool, bool, bool]] = Counter()
        for world in range(200):
            tools = ("any", "any", "look", "put", "add", "swap") if world % 2 else ("look", "look", "put", "add", "swap")
            agents = [some_agent(f"check/{world}/{n}", 3 + (world % 4 == n), tools) for n in range(2)]
            recorded, orders = [alone(agent).texts for agent in agents], every_order(agents)
            turns = {(done.histories, done.result) for order, done in orders.items() if list(order) in (sorted(order), sorted(order, reverse=True))}
            for order, done in orders.items():
                calls = [[agent(history[:n]) for n in range(len(history))] for agent, history in zip(agents, done.histories)]
                last = max((n for n in range(len(order)) if is_change(calls, order, n)), default=len(order) - 1)  # type: ignore[arg-type]
                first = 1 - order[last]
                before = order[: last + 1].count(first)
                news = [list(history) != texts for history, texts in zip(done.histories, recorded)]
                late_news = list(done.histories[first][before:]) != recorded[first][before:]
                stopped, explained = refused(calls, order), (done.histories, done.result) in turns  # type: ignore[arg-type]
                self.assertTrue(stopped or explained or late_news, (world, order))
                seen[stopped, explained, any(news)] += 1
        self.assertTrue(all(seen[stopped, explained, news] > 100 for stopped, explained in ((True, False), (True, True), (False, True)) for news in (False, True)), seen)
        self.assertGreater(seen[False, False, True], 20)  # they get past the check with news after the last change, and only so
        self.assertEqual(seen[False, False, False], 0)

    def test_the_programs_check_does_the_same_for_orders_without_news(self) -> None:
        seen: Counter[bool] = Counter()
        for world in range(120):
            tools = ("any", "any", "look", "put", "add", "swap") if world % 2 else ("look", "look", "put", "add", "swap")
            agents = [some_agent(f"program/{world}/{n}", 3 + (world % 4 == n), tools) for n in range(2)]
            runs, ends = [alone(agent) for agent in agents], {True: set(), False: set()}  # type: ignore[var-annotated]
            program = Unaware(SMALL, *runs)
            checks = WriteChecks(SMALL, program, (ALL_LOOKS,))
            for order, done in every_order(agents).items():
                if done.histories == tuple(tuple(run.texts) for run in runs):
                    state, steps = program.start, []
                    for agent in order:
                        steps.append((state, agent))
                        state = program.moves[state][agent].after
                    stopped = refused([run.calls for run in runs], order)
                    self.assertEqual(checks.stopped(steps), (ALL_LOOKS,) if stopped else (), (world, order))
                    seen[stopped] += 1
                    ends[stopped].add(state)
            for state in ends[True] | ends[False]:
                self.assertEqual(checks.let_pass(ALL_LOOKS, {state}), state in ends[False], world)
            self.assertFalse(checks.let_pass(ALL_LOOKS, {state for state, result in program.settled.items() if not program.explained(result)}))
        self.assertGreater(min(seen[True], seen[False]), 200, seen)

    def explained(self, runs: list[Run], order: tuple[int, ...]) -> bool:
        """An order without news, by the program."""
        told_the_same, result = replay(runs, order)
        self.assertTrue(told_the_same)
        return Unaware(SMALL, *runs).explained(result)

    def test_an_own_change_does_not_hide_the_other_agents(self) -> None:
        """The second agent asks whether x is above 0. After its own change the answer is yes in any case."""
        runs = [alone(planned(("look", "y"), ("add", "x", 1))), alone(planned(("any", "x"), ("add", "x", 1), ("put", "y", 1)))]
        for order in ((1, 1, 0, 0, 1), (0, 1, 1, 1, 0), (1, 0, 0, 1, 1)):
            self.assertEqual((refused([run.calls for run in runs], order), self.explained(runs, order)), (True, False), order)

    def test_a_value_that_is_there_already_counts_as_a_change(self) -> None:
        """The second agent sets x to 0, which it is. Then the first one sets it to 1. Only a turn with the second agent last sets it back."""
        runs = [alone(planned(("look", "y"), ("put", "x", 1))), alone(planned(("put", "x", 0), ("put", "y", 1)))]
        self.assertEqual((refused([run.calls for run in runs], (0, 1, 0, 1)), self.explained(runs, (0, 1, 0, 1))), (True, False))

    def test_three_agents_can_get_past_it(self) -> None:
        """The first agent was told the old y, so it comes before the second one. That one was told the old z, so it comes before the third.
        But then its last look at x would have shown the first one's change, which the third one took back."""
        plans = (("look", "y"), ("put", "x", 1)), (("look", "z"), ("put", "y", 1), ("look", "x")), (("put", "z", 1), ("put", "x", 0))
        runs, order = [alone(planned(*calls)) for calls in plans], (0, 0, 1, 1, 2, 2, 1)
        self.assertEqual((refused([run.calls for run in runs], order), self.explained(runs, order)), (False, False))

    def test_it_can_refuse_an_agent_that_did_nothing_wrong(self) -> None:
        """The first agent sets x and y. In between, the second one looks at both. So the first one's second change is refused."""
        first, second = planned(("put", "x", 1), ("put", "y", 1)), planned(("look", "x"), ("look", "y"))
        done = every_order([first, second])[0, 1, 1, 0]
        self.assertEqual(done.histories, (("ok", "ok"), ("1", "0")))
        self.assertTrue(refused([alone(agent).calls for agent in (first, second)], done.order))


class GroupTests(unittest.TestCase):
    @staticmethod
    def ring(size: int) -> list[Run]:
        """Agent i looks at record i and then writes 1 to the next one."""

        def member(n: int) -> Agent:
            plan: list[Call] = [("look", {"record": f"r{n}"}), ("put", {"record": f"r{(n + 1) % size}", "value": 1})]
            return lambda h: plan[len(h)] if len(h) < 2 else None

        return [alone(member(n)) for n in range(size)]

    def test_t8_a_ring_fails_although_all_its_parts_are_fine(self) -> None:
        for size in (2, 3, 4, 5):
            runs = self.ring(size)
            whole = Unaware(SMALL, *runs)
            everything_is_one = json.dumps({"numbers": {f"r{n}": 1 for n in range(size)}})
            self.assertEqual((set(whole.settled.values()), whole.in_turn), ({everything_is_one}, set()))
            for smaller in range(1, size):
                for part in combinations(runs, smaller):
                    group = Unaware(SMALL, *part)
                    self.assertTrue(group.settled and all(map(group.explained, group.settled.values())))

    def test_dpor_finds_every_result_without_news(self) -> None:
        unexplained = 0
        for agents in worlds(120, 3, 2):
            runs = [alone(agent) for agent in agents]
            recorded = tuple(tuple(run.texts) for run in runs)
            expected = {done.result for done in every_order(agents).values() if done.histories == recorded}
            group = Unaware(SMALL, *runs, every_order=False)
            workflow = AsWorkflow(group, sum(len(run.calls) for run in runs))
            explore_workflow(workflow, ExplorerMode.FIELD_RW_DPOR)
            found = {group.ends[state] for state in workflow.ends if group.is_settled(state)}
            self.assertEqual(found, expected)
            unexplained += not all(map(group.explained, found))
        self.assertGreater(unexplained, 5)


if __name__ == "__main__":
    unittest.main()

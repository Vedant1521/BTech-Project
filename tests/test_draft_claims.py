"""The checks that the strict review of the paper asked for (paper/reviews/round-1.md), with answers worked out by hand."""
from __future__ import annotations

import json
import math
import random
import sys
import unittest
from collections import Counter
from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts"), str(ROOT / "tests")]

import check_draft_claims as checks
import study_recorded_runs as program
from check_draft_claims import NOTHING, NUMBERS, RECORDS, REPLY, what_order_changes
from order_study.databases import CHANGES_RECORDS, CHANGES_REPLY, database
from study_orders import Unaware
from study_recorded_runs import Alone, Member, Runs, what_happens
from test_recorded_runs import ADD, ADD_7, LOOK, SET, SET_4, InPlace, does, look, put, replayed



def one_note(text: str) -> Alone:
    return replayed([("write_note", {"text": text})])


REPORT = ROOT / "runs" / "recorded-runs" / "draft-checks.json"


class OrderTests(unittest.TestCase):
    def of(self, one: str | Alone, other: str | Alone) -> str:
        return what_order_changes(database("practice"), *(does(agent) if isinstance(agent, str) else agent for agent in (one, other)))

    def test_what_order_changes(self) -> None:
        for one, other, what in (
            (ADD, ADD_7, REPLY), (SET, LOOK, REPLY), (LOOK, SET, REPLY), (SET, SET_4, RECORDS), (SET, SET, NOTHING), (LOOK, LOOK, NOTHING),
            (ADD, "add-7-corn", NOTHING), (one_note("x"), one_note("y"), NUMBERS),
        ):
            self.assertEqual(self.of(one, other), what, (one, other))

    def test_where_it_says_too_much(self) -> None:
        """It may sound an alarm for nothing, but it never stays silent if order matters."""
        self.assertEqual(self.of("note-0", "note-1"), REPLY)  # both go on to use the number of their new note, which is not translated here
        self.assertEqual(self.of(SET, replayed([put("figs", 4), put("figs", 3)])), RECORDS)  # differs on the way, and is 3 at every end

    def test_a_gap_in_the_logs_does_not_hide_anything(self) -> None:
        """This is what the check is for. By these logs, the two agents never touch the same record."""
        silent = [does(name)._replace(touched=[frozenset()] * 2, written=[frozenset()] * 2) for name in (ADD, ADD_7)]
        silent = [alone._replace(run=alone.run._replace(reads=frozenset(), writes=frozenset())) for alone in silent]
        self.assertFalse(checks.share_a_written_record(silent[0].run, silent[1].run))
        self.assertEqual(self.of(*silent), REPLY)

    def test_it_agrees_with_the_search_of_the_study(self) -> None:
        source, rng, seen = database("practice"), random.Random(5), Counter()
        for _ in range(300):
            agents = []
            for _agent in range(2):
                item, number = lambda: rng.choice(("figs", "corn")), lambda: rng.choice((3, 4, 10))
                agents.append(replayed([rng.choice((look(item()), put(item(), number()), ("write_note", {"text": rng.choice("xy")}))) for _call in range(rng.randint(1, 3))]))
            here, there = what_order_changes(source, *agents), what_happens(Unaware(source, agents[0].run, agents[1].run))
            self.assertFalse(there and here in (NOTHING, NUMBERS), [agent.run.calls for agent in agents])
            seen[here, there] += 1
        self.assertLessEqual({(NOTHING, ""), (NUMBERS, ""), (REPLY, CHANGES_REPLY), (RECORDS, CHANGES_RECORDS)}, set(seen))
        self.assertLess(seen[RECORDS, ""], 10)  # differs on the way and is the same at the end
        self.assertEqual(seen[REPLY, ""], 0)


class DrawTests(unittest.TestCase):
    def setUp(self) -> None:
        tasks = [ADD, "add-7-corn", LOOK, SET]
        self.runs = Runs([does(task) for task in tasks], {("practice", task): [Member("m", 0, n, True)] for n, task in enumerate(tasks)})

    def pairs(self, share: bool) -> set[frozenset[int]]:
        found, tried = checks.draw("practice", 200, self.runs, share)
        self.assertEqual(len(found), 200)
        self.assertAlmostEqual(tried["share nothing"] / tried["different tasks"], 3 / 6, delta=0.1)  # corn shares nothing with the other three
        return set(map(frozenset, found))

    def test_which_pairs_are_drawn(self) -> None:
        self.assertEqual(self.pairs(False), {frozenset((0, 1)), frozenset((1, 2)), frozenset((1, 3))})
        self.assertEqual(self.pairs(True), {frozenset((0, 2)), frozenset((0, 3)), frozenset((2, 3))})

    def test_the_whole_check(self) -> None:
        """Of the three pairs, only the two with the corn share nothing. With 30 pairs and no change, 9.5% cannot be ruled out: 0.905 ** 30 = 0.05."""
        runs = Runs(self.runs.alone, {task: members for task, members in self.runs.of.items() if task[1] != LOOK})
        program.take(runs)
        self.addCleanup(program.take, Runs([], {}))
        with mock.patch.multiple(checks, ProcessPoolExecutor=lambda *_args, **_more: nullcontext(InPlace()), DRAWN={"practice": 30}, CONTROLS=20):
            apart, shared = checks.pairs_that_share_nothing(runs)
        found = apart["practice"]
        self.assertEqual((found["pairs"], found["different_pairs_of_runs"], found["order_changes"][NOTHING]), (30, 4, 30))  # either agent can be drawn first
        self.assertTrue(30 * 3 < found["calls_of_both_agents"] < 30 * 4)  # one of the two pairs makes three calls, the other one four
        self.assertAlmostEqual(found["share_of_random_pairs_that_share_nothing"], 2 / 3, delta=0.15)
        self.assertAlmostEqual((1 - found["at_most_with_95_percent"]) ** 30, 0.05)
        self.assertEqual(shared, {"practice": {"pairs": 20, "order_matters": 20, "only_this_test_says_so": 0, "only_the_study_says_so": 0}})

    def test_two_that_change_nothing_say_nothing(self) -> None:
        """Their order cannot matter, so they would only make the check look larger."""
        only_look = Runs([replayed([look("figs")]), replayed([look("corn")]), does(SET)], {("practice", name): [Member("m", 0, n, True)] for n, name in enumerate((LOOK, "x", SET))})
        found, _tried = checks.draw("practice", 50, only_look)
        self.assertEqual(set(map(frozenset, found)), {frozenset((1, 2))})

    def test_two_tasks_that_are_the_same_job_are_no_pair(self) -> None:
        source = database("practice")
        with mock.patch.object(checks, "database", lambda _name: replace(source, same_job=frozenset({frozenset((ADD, "add-7-corn"))}))):
            found, _tried = checks.draw("practice", 100, self.runs)
        self.assertEqual(set(map(frozenset, found)), {frozenset((1, 2)), frozenset((1, 3))})

    def test_both_agents_are_the_same_model(self) -> None:
        runs = Runs(self.runs.alone, {("practice", task): [Member("mn"[n % 2], 0, n, True)] for n, (_name, task) in enumerate(self.runs.of)})
        found, _tried = checks.draw("practice", 60, runs)  # m has the first and the third task, n the other two
        self.assertEqual(set(map(frozenset, found)), {frozenset((1, 3))})


class ReportTests(unittest.TestCase):
    def test_the_chance_of_the_other_models(self) -> None:
        """a is at risk in both pairs, b in the first. A third model did the first pair right and has no error there. Only a did the second pair."""
        found = checks.on_other_models([{"right_alone": 3, "chance": {"a": 0.6, "b": 0.3}}, {"right_alone": 1, "chance": {"a": 0.2}}])
        self.assertEqual((found["cases"], found["cases_that_no_other_model_can_check"]), (3, 1))
        self.assertAlmostEqual(found["chance"], (0.4 + 0.3) / 2)  # the mean of the models
        self.assertAlmostEqual(found["chance_of_the_other_models"], (0.15 + 0.3) / 2)

    def test_the_interval_of_a_correlation(self) -> None:
        low, high = checks.interval_of_a_rank_correlation(0.0, 28)
        self.assertAlmostEqual(high, math.tanh(1.959964 / 5))
        self.assertAlmostEqual(low, -high)
        low, high = checks.interval_of_a_rank_correlation(0.8, 28)
        self.assertAlmostEqual(math.atanh(high) - math.atanh(0.8), 1.959964 * math.sqrt(1.32) / 5)
        self.assertLess(0.8 - low, 1)
        self.assertGreater(0.8 - low, high - 0.8)  # it reaches further towards 0

    def test_the_committed_numbers_follow_from_the_reports(self) -> None:
        stored = json.loads(REPORT.read_text(encoding="utf-8"))
        for name, value in checks.from_the_report().items():
            self.assertEqual(json.loads(json.dumps(value)), stored[name], name)

    def test_nothing_happened_in_pairs_that_share_nothing(self) -> None:
        stored = json.loads(REPORT.read_text(encoding="utf-8"))
        apart, shared = stored["pairs_that_share_nothing"], stored["pairs_that_share_something"]
        self.assertEqual({name: row["pairs"] for name, row in apart.items()}, {name: checks.DRAWN.get(name, checks.DRAWN_ELSEWHERE) for name in shared})
        for name, row in apart.items():
            self.assertEqual(row["order_changes"], {NOTHING: row["pairs"], NUMBERS: 0, REPLY: 0, RECORDS: 0}, name)
            self.assertAlmostEqual((1 - row["at_most_with_95_percent"]) ** row["pairs"], 0.05)
        for name, row in shared.items():
            self.assertEqual((row["pairs"], row["only_the_study_says_so"]), (checks.CONTROLS, 0), name)
            self.assertGreater(row["order_matters"], 0, name)  # so the check can raise an alarm in every database


if __name__ == "__main__":
    unittest.main()

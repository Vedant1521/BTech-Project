"""Three more questions to the recorded runs: about a textbook DPOR search, about TMerge's numbers, and about who books twice."""
from __future__ import annotations

import json
import sys
import unittest
from collections import Counter
from itertools import combinations
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts"), str(ROOT / "tests")]

import study_double_bookings
import study_later_task as later_task
import study_plain_dpor as program
import study_recorded_runs as recorded_runs
from dpor_explorer.explorer import explore_workflow
from order_study import recorded
from order_study.databases import database
from order_study.recorded import Recorded
from study_double_bookings import CUT_OFF, EVEN_IN_TURN, NEVER, NO_LOOK, ONLY_OVERLAP, SAW_ALL, Pair, books_twice, by_model, saw
from study_plain_dpor import TEXTBOOK, Watching
from study_recorded_runs import Alone, GroupJob, Member, PairJob, Runs
from test_dpor_for_tool_calls import RandomTests, every_end, the_example
from test_original_tools import needs_workbench
from test_recorded_runs import ADD, ADD_7, LOOK, SET, SET_4, InPlace, does, look, put, replayed
from workflow_specs.original_tools import Call

RESULTS = ROOT / "runs" / "recorded-runs"


class WatchingTests(unittest.TestCase):
    """A textbook search that sees every conflict in all orders alike misses nothing (Theorem 2)."""

    def test_a_search_that_misses_something_has_seen_a_conflict_depend_on_the_order(self) -> None:
        random_agents = RandomTests()
        random_agents.setUp()
        noticed, missed = Counter(), Counter()  # type: ignore[var-annotated]
        for agents in (*(agents for _calls, agents in the_example()), *(random_agents.agents(*case) for case in random_agents.cases)):
            expected = every_end(agents)
            for name, mode in TEXTBOOK.items():
                explore_workflow(agents, mode, lasting_conflicts=(watching := Watching()))
                found = agents.ends
                explore_workflow(agents, mode)
                self.assertEqual(agents.ends, found)  # watching changes nothing
                missed[name] += found != expected
                noticed[name] += watching.depends_on_the_order
                self.assertTrue(watching.depends_on_the_order or found == expected)
        self.assertGreater(missed["source sets"], 0)
        self.assertLess(max(noticed.values()), 24 + len(random_agents.cases))

    def test_a_pair_of_steps_has_no_first_and_second(self) -> None:
        watching, one, other = Watching(), ("agent 0", "a"), ("agent 1", "b")
        self.assertTrue(watching(one, other, True) and watching(one, other, True))
        self.assertFalse(watching.depends_on_the_order)
        self.assertFalse(watching(other, one, False))
        self.assertTrue(watching.depends_on_the_order)


class CompareTests(unittest.TestCase):
    def compare(self, *agents: Any, **options: Any) -> dict[str, Any]:
        alone = [does(agent) if isinstance(agent, str) else agent for agent in agents]
        recorded_runs.take(Runs(alone, {}))
        self.addCleanup(recorded_runs.take, Runs([], {}))
        return program.compare(GroupJob("practice", "m", tuple(map(str, range(len(alone)))), tuple(range(len(alone)))), **options)

    def test_conflicts_that_do_not_depend_on_the_order(self) -> None:
        ring = [replayed([look(here), put(there, 3)]) for here, there in (("figs", "corn"), ("corn", "jam"), ("jam", "figs"))]
        for name, found in self.compare(*ring, always=True).items():
            if name != "group":
                self.assertEqual((found["a_conflict_depends_on_the_order"], found["ends_missed"], found["calls"]), (False, 0, found["calls_of_the_proved_search"]))
                self.assertEqual(found["ends"], len(set(self.every_end(*ring))))

    def every_end(self, *agents: Any) -> set[Any]:
        joined = recorded_runs.Unaware(database("practice"), *(agent.run for agent in agents))
        return set(joined.ends)

    def test_a_change_that_is_none_the_second_time(self) -> None:
        """Whoever sets the figs to 3 as the second one changes nothing, so then nobody conflicts with that call."""
        found = self.compare(SET, SET, LOOK)
        self.assertTrue(all(found[name]["a_conflict_depends_on_the_order"] for name in TEXTBOOK))
        self.assertTrue(all(found[name]["calls"] < found[name]["calls_of_the_proved_search"] for name in TEXTBOOK))  # it starts again
        self.assertTrue(all(found[name]["ends"] == len(self.every_end(*map(does, (SET, SET, LOOK)))) for name in TEXTBOOK))

    def test_an_error_that_the_search_finds_is_not_missed(self) -> None:
        row = self.compare(ADD, ADD_7, SET_4, always=True)["by record"]
        self.assertEqual((row["misses_an_end"], row["misses_an_end_that_no_turn_explains"], row["ends_missed"]), (False, False, 0))

    def test_what_a_search_misses_is_counted(self) -> None:
        whole = program.search

        def poor(job: GroupJob, mode: Any, watching: Watching | None = None) -> Any:
            found = whole(job, mode, watching)
            assert found
            if watching:
                watching.depends_on_the_order = self.noticed
                settled = {end for end in found.ends if found.agents.is_settled(end)}
                odd = {end for end in settled if not found.agents.explained(found.agents.ends[end])}
                return found._replace(ends=settled if self.misses_news else found.ends - odd)
            return found

        with mock.patch.object(program, "search", poor):
            self.noticed = True
            for self.misses_news in (True, False):
                row = self.compare(ADD, ADD_7, SET_4)["by record"]
                self.assertEqual((row["misses_an_end"], row["misses_an_end_that_no_turn_explains"]), (True, not self.misses_news))
                self.assertEqual(row["ends"], len(self.every_end(*map(does, (ADD, ADD_7, SET_4)))))
            self.noticed = False
            self.assertIn("fault", self.compare(ADD, ADD_7, SET_4, always=True))

    def test_searches_that_take_too_long(self) -> None:
        with mock.patch.object(program, "MOST_CALLS", 3):
            self.assertEqual(self.compare(ADD, ADD_7, SET), {"group": "practice, 3 agents"})

    def test_the_draw_sees_the_same_pairs_as_the_count(self) -> None:
        tasks = [ADD, ADD_7, SET, "look-corn", "set-3-corn", "set-4-corn"]
        of = {("practice", task): [Member("m-1", 0, n, True), Member("m-2", 0, n + len(tasks), True)] for n, task in enumerate(tasks)}
        recorded_runs.take(Runs([does(task, seconds) for seconds in ((), (1.0, 2.0)) for task in tasks], of))
        self.addCleanup(recorded_runs.take, Runs([], {}))
        for n, task in enumerate(tasks):
            job = PairJob("practice", task, tuple(tasks[n + 1 :]), 2)
            counted = {other: {ids: {"meets": True} for ids, row in together.items() if row["meets"]} for other, together in recorded_runs.pairs_of(job)}
            self.assertEqual({other: together for other, together in counted.items() if together}, dict(program.pairs_that_meet(job)))
            self.assertTrue(all(len(together) == 2 for together in counted.values() if together))  # one pair of runs for each model

    def test_order_can_matter_although_both_turns_are_the_same(self) -> None:
        """One agent sets the figs to 4 and back to 10. In both turns the other one is told 10, but in between it is told 4."""
        there_and_back = replayed([put("figs", 4), put("figs", 10)])
        for one, other, matters in ((there_and_back, does(LOOK), True), (does(SET), does(SET), False), (does(SET), does(SET_4), True), (does(ADD), does("add-5-corn"), False)):
            for some in ((one, other), (other, one)):
                self.assertEqual(program.order_can_matter(database("practice"), *some), matters)
                self.assertEqual(bool(recorded_runs.what_happens(recorded_runs.Unaware(database("practice"), *(agent.run for agent in some)))), matters)


class LaterTaskTests(unittest.TestCase):
    def turns(self, one: str, other: str) -> dict[str, int]:
        return dict(later_task.both_turns(database("practice"), does(one).run, does(other).run))

    def test_news_and_another_letter(self) -> None:
        self.assertEqual(self.turns(ADD, LOOK), {"ordered_pairs": 2, "another_letter": 1, "news": 1})  # only the one who looks second hears something
        self.assertEqual(self.turns(ADD, ADD_7), {"ordered_pairs": 2, "another_letter": 2, "news": 2})
        self.assertEqual(self.turns("note-1", "note-2"), {"ordered_pairs": 2, "another_letter": 2, "news": 0})  # "Note 2" and not "Note 1"
        self.assertEqual(self.turns(SET, SET_4), {"ordered_pairs": 2, "another_letter": 0, "news": 0})
        self.assertEqual(self.turns(ADD, "add-5-corn"), {"ordered_pairs": 2})
        sees_its_own_change = replayed([put("figs", 3), look("figs")]).run  # after somebody who only looks, it hears the same as alone
        found = later_task.both_turns(database("practice"), does(LOOK).run, sees_its_own_change)
        self.assertEqual(found, {"ordered_pairs": 2, "another_letter": 1, "news": 1})

    @needs_workbench
    def test_every_pair_of_one_application_once(self) -> None:
        jobs = later_task.jobs_by_application(database("workbench").says)
        self.assertEqual(len(jobs), 6)
        for name, some in jobs.items():
            pairs = [frozenset((task, other)) for task, others in some for other in others]
            self.assertEqual(len(pairs), len(set(pairs)))
            tasks = [task for task in database("workbench").says if task.startswith(name)]
            self.assertEqual(set(pairs), set(map(frozenset, combinations(tasks, 2))))
            self.assertFalse(set(pairs) & database("workbench").same_job)

    @needs_workbench
    @unittest.skipUnless((RESULTS / "later-task.json").exists(), "needs the stored result")
    def test_one_application_of_the_stored_result(self) -> None:
        stored = json.loads((RESULTS / "later-task.json").read_text(encoding="utf-8"))
        files = recorded.workbench_models()[stored["model"]]
        name = "project_management"
        with mock.patch.object(recorded, "workbench_models", lambda: {stored["model"]: files}):
            later_task.take(stored["model"])
        self.addCleanup(later_task.RUNS.clear)
        self.assertEqual(len(later_task.RUNS), stored["usable_runs"])
        found = sum((later_task.with_all_later_ones(job) for job in later_task.jobs_by_application(later_task.RUNS)[name]), Counter())
        self.assertEqual(dict(found), {what: number for what, number in stored["by_application"][name].items() if not what.startswith("share")})


@needs_workbench
class DoubleBookingTests(unittest.TestCase):
    """The afternoon of December 1 is free."""

    @staticmethod
    def books(hour: int, looks_from: str = "", to: str = "") -> Alone:
        start = f"2023-12-01 {hour}:00:00"
        calls: list[Call] = [("calendar_search_events", {"time_min": f"2023-12-01 {looks_from}", "time_max": f"2023-12-01 {to}"})] if to else []
        calls.append(("calendar_create_event", {"event_name": "Talk", "participant_email": "leila.azizi@atlas.com", "event_start": start, "duration": "30"}))
        texts = [reply.text for reply in database("workbench").tools.run(calls)[0]]
        found = recorded_runs.replay(database("workbench"), Recorded("m", "workbench", "t", 0, calls, texts, [True] * len(calls), len(calls) + 1, (), "Done.", None, ""))
        assert found
        return found

    def test_what_the_calendar_shows_before_a_booking(self) -> None:
        """The day has more than five meetings, and the search shows five."""
        for looks, to, expected in (("13:00:00", "13:30:00", SAW_ALL), ("00:00:00", "23:59:59", CUT_OFF), ("09:00:00", "10:00:00", NO_LOOK), ("14:00:00", "15:00:00", NO_LOOK), ("", "", NO_LOOK)):
            self.assertEqual(saw(self.books(13, looks, to).run), expected, (looks, to))
        run = self.books(13, "00:00:00", "23:59:59").run
        search, booking = run.calls
        by_name = ("calendar_search_events", {**search[1], "query": "leila"})
        no_time = ("calendar_create_event", {"event_name": "Talk"})
        for calls, texts, expected in (
            ([by_name, booking], ["[]", ""], NO_LOOK),  # says nothing about other people's meetings
            ([search, search, booking], [run.texts[0], "[]", ""], SAW_ALL), ([search, booking, search], [run.texts[0], "", "[]"], CUT_OFF),
            ([search, no_time, search, booking], [run.texts[0], "refused", "[]", ""], SAW_ALL),
        ):
            self.assertEqual(saw(run._replace(calls=calls, texts=texts)), expected)

    def test_an_agent_is_safe_in_turn_only_if_it_would_see_the_other_meeting(self) -> None:
        looks, blind, later = self.books(13, "13:00:00", "13:30:00"), self.books(13), self.books(14, "14:00:00", "14:30:00")
        whole_day = self.books(13, "00:00:00", "23:59:59")  # the search does not show it the new meeting
        for one, other, usual, expected in (
            (looks, looks, 0, ONLY_OVERLAP), (blind, blind, 0, EVEN_IN_TURN), (looks, blind, 0, EVEN_IN_TURN), (blind, looks, 0, EVEN_IN_TURN),
            (looks, later, 0, NEVER), (looks, looks, 1, NEVER), (blind, blind, 1, NEVER), (whole_day, whole_day, 0, EVEN_IN_TURN), (looks, whole_day, 0, EVEN_IN_TURN),
        ):
            self.assertEqual(books_twice(database("workbench"), one.run, other.run, usual), expected)

    def test_only_models_that_did_both_right_count(self) -> None:
        some = [self.books(13, "13:00:00", "13:30:00"), self.books(13)]
        members = {"careful": 0, "blind": 1}
        both = [Member(model, 0, n, True) for model, n in members.items()]
        tasks = ("project_management-3", "project_management-40")  # their right answers book nothing
        recorded_runs.take(Runs(some, {("workbench", task): [*both, Member("wrong", 0, 0, right)] for task, right in zip(tasks, (True, False))}))
        self.addCleanup(recorded_runs.take, Runs([], {}))
        self.assertEqual(by_model(Pair(tasks, ("careful",))), {"careful": (ONLY_OVERLAP, [SAW_ALL, SAW_ALL]), "blind": (EVEN_IN_TURN, [NO_LOOK, NO_LOOK])})
        with self.assertRaises(SystemExit):
            by_model(Pair(tasks, ("blind",)))

    @unittest.skipUnless((RESULTS / "double-bookings.json").exists(), "needs the stored result")
    def test_one_model_of_the_stored_result(self) -> None:
        stored, model = json.loads((RESULTS / "double-bookings.json").read_text(encoding="utf-8")), "gemini-3.1-pro"
        files = recorded.workbench_models()[model]
        with mock.patch.object(recorded, "workbench_models", lambda: {model: files}):
            runs, _counts = recorded_runs.everything(InPlace, ["WorkBench"])  # type: ignore[arg-type]
        recorded_runs.take(runs)
        self.addCleanup(recorded_runs.take, Runs([], {}))
        found: Counter[str] = Counter()
        for row in json.loads(study_double_bookings.PAIRS.read_text(encoding="utf-8")):
            if recorded_runs.TWICE in row.get("what_is_wrong", ()):
                found.update(when for when, _agents in by_model(Pair(tuple(row["tasks"]), tuple(set(row["chance"]) & {model}))).values())
        self.assertEqual(dict(found), stored["by_model"][model])


if __name__ == "__main__":
    unittest.main()

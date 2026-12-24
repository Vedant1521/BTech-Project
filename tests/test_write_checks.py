"""Iteration 18: two checks in WorkBench's tools, on runs made by hand, on stand-in agents and in random orders."""
from __future__ import annotations

import json
import random
import re
import sys
import tempfile
import unittest
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
for folder in ("src", "scripts", "tests"):
    if str(REPO_ROOT / folder) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / folder))

from test_original_tools import HAS_WORKBENCH, needs_workbench

if HAS_WORKBENCH:
    import report_write_checks as checks
    import run_live_pilot as pilot
    from measure_original_tasks import EveryOrder
    from report_write_checks import BEFORE, CALENDAR, HALFWAY, RECORD, THROUGH, CheckedOrders
    from test_live_pilot import books_first_free_time
    from workflow_specs.original_workbench import workbench

Call = tuple[str, dict[str, str]]
A, B = 0, 1
X, Y = "00000149", "00000037"  # two project tasks, in the lists "Backlog" and "Completed", both due on 2023-11-27
MEETING, HIDDEN, NEWEST = "00000165", "00000252", "00000299"  # the first and the sixth of 1 December, and the one with the highest ID
PILOT = REPO_ROOT / "runs" / "live-pilot"


def see(task: str) -> Call:
    return "project_management_get_task_information_by_id", {"task_id": task, "field": "board"}


def move(task: str, to: str = "In Review") -> Call:
    return "project_management_update_task", {"task_id": task, "field": "list_name", "new_value": to}


def due(task: str, day: str = "2023-12-05") -> Call:
    return "project_management_update_task", {"task_id": task, "field": "due_date", "new_value": day}


def drop(task: str) -> Call:
    return "project_management_delete_task", {"task_id": task}


def look(day: str = "2023-12-01") -> Call:
    return "calendar_search_events", {"time_min": f"{day} 00:00:00", "time_max": f"{day} 23:59:59"}


def book(start: str = "2023-12-01 13:00:00") -> Call:
    return "calendar_create_event", {"event_name": "Talk", "participant_email": "raj.patel@atlas.com", "event_start": start, "duration": "30"}


def rename(meeting: str) -> Call:
    return "calendar_update_event", {"event_id": meeting, "field": "event_name", "new_value": "Talk"}


def cancel(meeting: str) -> Call:
    return "calendar_delete_event", {"event_id": meeting}


SEARCH = ("project_management_search_tasks", {"task_name": "carousel"})  # finds X
MAIL = ("email_send_email", {"recipient": "raj.patel@atlas.com", "subject": "Hi", "body": "Hello"})
SEE_MEETING = ("calendar_get_event_information_by_id", {"event_id": MEETING, "field": "duration"})


def in_this_order(*calls: tuple[int, Call]) -> tuple[str, str, str]:
    """What the first check, the second one and both together do when two scripted agents make these calls."""
    checked = CheckedOrders(EveryOrder(workbench(), *([call for agent, call in calls if agent == who] for who in (A, B))))
    steps: list[tuple[str, int]] = []
    for agent, _call in calls:
        steps.append((checked.end(steps), agent))
    found = checked.verdicts(steps)
    return found[RECORD], found[CALENDAR], found["both"]


@lru_cache(maxsize=None)
def tables(changed: str) -> dict[str, dict[str, str]]:
    """Every record of the three tables that the random agents use."""
    now = json.loads(changed)
    return {t: {row[0]: repr(row) for row in workbench().table(now, t).itertuples(index=False)} for t in ("project_tasks", "calendar_events", "emails")}


@lru_cache(maxsize=None)
def made(changed: str, call: str) -> tuple[str, str]:
    reply = workbench().call(json.loads(changed), *json.loads(call))
    return reply.text, json.dumps(reply.changed, sort_keys=True)


def look_back(happened: list[dict[str, Any]], changed: str, agent: int, call: Call) -> tuple[str, str, dict[str, Any], tuple[bool, bool, bool]]:
    """What a call does and which rules refuse it, worked out once more from a list of everything that happened before."""
    text, after = made(changed, json.dumps(call))
    old, new = tables(changed), tables(after)
    touched = {i for t in old for i in old[t].keys() | new[t].keys() if old[t].get(i) != new[t].get(i)}
    created = {i for t in old for i in new[t].keys() - old[t].keys()}
    named = {value for key, value in call[1].items() if key.endswith("_id")}
    written = named if re.search(r"(updated|deleted) successfully", text) else set()
    listed = set(re.findall(r'"(?:task|event)_id": "(\d+)"', text)) | (named if text.startswith("{") else set())
    calendar = {i for i in touched if i in old["calendar_events"] or i in new["calendar_events"]}

    def refused(saw: Any, did: Any) -> bool:
        """The other agent did this after this agent last saw it."""
        last = [at for at, event in enumerate(happened) if event["agent"] == agent and saw(event)]
        return bool(last) and any(event["agent"] != agent and did(event) for event in happened[last[-1]:])

    outdated_calendar = refused(lambda e: e["searched"], lambda e: e["calendar"])
    stops = (
        any(refused(lambda e, i=i: i in e["listed"] | e["written"] | e["touched"], lambda e, i=i: i in e["touched"]) for i in written),
        bool(calendar & created) and outdated_calendar,
        bool(calendar & created or written & old["calendar_events"].keys()) and outdated_calendar,
    )
    searched = call[0] == "calendar_search_events" and text.startswith("[")
    return text, after, {"agent": agent, "listed": listed, "written": written, "touched": touched, "calendar": calendar, "searched": searched}, stops


def by_looking_back(calls: list[tuple[int, Call]]) -> tuple[str, str]:
    """What both checks do in a run that is followed to the end."""
    changed, happened, verdicts = "{}", [], [THROUGH, THROUGH]
    for agent, call in calls:
        _text, changed, event, stops = look_back(happened, changed, agent, call)
        for number, stop in enumerate(stops[:2]):
            if stop and verdicts[number] == THROUGH:
                verdicts[number] = HALFWAY if any(e["agent"] == agent and e["touched"] for e in happened) else BEFORE
        happened.append(event)
    return verdicts[0], verdicts[1]


@needs_workbench
class RuleTests(unittest.TestCase):
    def test_a_changed_record(self) -> None:
        for verdict, why, *calls in (
            (BEFORE, "B changed it after A saw it", (A, see(X)), (B, due(X)), (A, move(X))),
            (BEFORE, "a search shows it too", (A, SEARCH), (B, due(X)), (A, move(X))),
            (BEFORE, "a deletion is a change", (A, see(X)), (B, due(X)), (A, drop(X))),
            (THROUGH, "A looked again", (A, see(X)), (B, due(X)), (A, see(X)), (A, move(X))),
            (THROUGH, "A never saw it", (B, due(X)), (A, move(X))),
            (THROUGH, "A saw it after the change", (B, due(X)), (A, see(X)), (A, move(X))),
            (THROUGH, "only A changed it", (A, see(X)), (A, due(X)), (A, move(X))),
            (THROUGH, "B changed another one", (A, see(X)), (B, due(Y)), (A, move(X))),
            (THROUGH, "B only looked at it", (A, see(X)), (B, see(X)), (A, move(X))),
            (BEFORE, "B changed it and changed it back", (A, see(X)), (B, due(X)), (B, due(X, "2023-11-27")), (A, move(X))),
            (THROUGH, "B wrote what was already there", (A, see(X)), (B, due(X, "2023-11-27")), (A, move(X))),
            (BEFORE, "even if A writes what is already there", (A, see(X)), (B, move(X)), (A, move(X))),
            (BEFORE, "A knows it since its own write, which changed nothing", (A, move(X, "Backlog")), (B, due(X)), (A, move(X))),
            (THROUGH, "B deleted it, so the tool itself refuses", (A, see(X)), (B, drop(X)), (A, move(X))),
            (HALFWAY, "A had changed another one before", (A, see(X)), (A, move(Y)), (B, due(X)), (A, move(X))),
            (HALFWAY, "A saw it when it changed it", (A, move(X)), (B, due(X)), (A, due(X, "2023-12-07"))),
            (BEFORE, "the other way round", (B, see(X)), (A, move(X)), (B, due(X))),
        ):
            with self.subTest(why):
                self.assertEqual(in_this_order(*calls), (verdict, THROUGH, verdict))

    def test_a_changed_calendar(self) -> None:
        late = book("2023-12-08 16:00:00")
        for verdict, why, *calls in (
            (BEFORE, "B booked after A looked", (A, look()), (B, book()), (A, book())),
            (BEFORE, "on any day", (A, look()), (B, late), (A, book())),
            (BEFORE, "B renamed a meeting", (A, look()), (B, rename(MEETING)), (A, book())),
            (BEFORE, "B cancelled a meeting", (A, look()), (B, cancel(MEETING)), (A, book())),
            (THROUGH, "A looked again", (A, look()), (B, book()), (A, look()), (A, book())),
            (THROUGH, "A looked again, at another day", (A, look()), (B, book()), (A, look("2023-12-04")), (A, book())),
            (THROUGH, "A never looked", (B, book()), (A, book())),
            (THROUGH, "only A changed the calendar", (A, look()), (A, book()), (A, late)),
            (HALFWAY, "A's own change tells it nothing", (A, look()), (B, book()), (A, rename(MEETING)), (A, late)),
            (BEFORE, "looking up one meeting is no search", (A, look()), (B, book()), (A, SEE_MEETING), (A, late)),
            (BEFORE, "a search that failed is none", (A, look()), (B, book()), (A, look("soon")), (A, late)),
            (THROUGH, "B only sent an e-mail", (A, look()), (B, MAIL), (A, book())),
            (THROUGH, "B's booking was refused by the tool itself", (A, look()), (B, ("calendar_create_event", {})), (A, book())),
            (HALFWAY, "A had sent an e-mail before", (A, look()), (B, book()), (A, MAIL), (A, late)),
        ):
            with self.subTest(why):
                self.assertEqual(in_this_order(*calls), (THROUGH, verdict, verdict))

    def test_the_first_refusal_counts(self) -> None:
        start = ((A, see(X)), (A, look()), (B, due(X)), (B, book()))
        self.assertEqual(in_this_order(*start, (A, move(X)), (A, book())), (BEFORE, HALFWAY, BEFORE))
        self.assertEqual(in_this_order(*start, (A, book()), (A, move(X))), (HALFWAY, BEFORE, BEFORE))

    def test_what_a_search_leaves_out_is_not_seen(self) -> None:
        """WorkBench shows five of the six meetings of 1 December."""
        self.assertEqual(in_this_order((A, look()), (B, rename(HIDDEN)), (A, cancel(HIDDEN)))[0], THROUGH)
        self.assertEqual(in_this_order((A, look()), (B, rename(MEETING)), (A, cancel(MEETING)))[0], BEFORE)

    def test_a_new_record_with_an_old_number_is_new(self) -> None:
        """WorkBench hands out the highest ID again once its record is gone."""
        lookup = ("calendar_get_event_information_by_id", {"event_id": NEWEST, "field": "duration"})
        self.assertEqual(workbench().run([cancel(NEWEST), book()])[0][1].text, NEWEST)
        self.assertEqual(in_this_order((A, lookup), (B, cancel(NEWEST)), (A, book())), (THROUGH,) * 3)
        self.assertEqual(in_this_order((A, look()), (B, cancel(NEWEST)), (A, book())), (THROUGH, BEFORE, BEFORE))
        self.assertEqual(in_this_order((A, lookup), (B, cancel(NEWEST)), (B, book()), (A, cancel(NEWEST)))[0], BEFORE)

    def test_random_runs_follow_the_rules_word_by_word(self) -> None:
        """Every order of random calls, against a second version that looks back at all that has happened."""
        rng, seen = random.Random(18), {(check, verdict): 0 for check in (RECORD, CALENDAR) for verdict in (BEFORE, HALFWAY, THROUGH)}
        tasks = [see(X), SEARCH, move(X), due(X), due(X, "2023-11-27"), drop(X), move(Y), MAIL]
        meetings = [look(), look(), book(), book(), book("2023-12-04 09:00:00"), rename(MEETING), cancel(MEETING), SEE_MEETING, MAIL]
        for case in range(40):
            agents = [rng.choices((tasks, meetings)[case % 2], k=3) for _ in (A, B)]
            checked = CheckedOrders(EveryOrder(workbench(), *agents))
            for places in combinations(range(6), 3):
                order, left, steps = [A if at in places else B for at in range(6)], [iter(agents[A]), iter(agents[B])], []
                for agent in order:
                    steps.append((checked.end(steps), agent))
                found = checked.verdicts(steps)
                expected = by_looking_back([(agent, next(left[agent])) for agent in order])
                self.assertEqual((found[RECORD], found[CALENDAR]), expected, (agents, order))
                for check_and_verdict in zip((RECORD, CALENDAR), expected):
                    seen[check_and_verdict] += 1
        self.assertGreater(min(seen.values()), 15, seen)


@needs_workbench
class ReportTests(unittest.TestCase):
    def booking_agents(self, look_again: bool, group: str) -> CheckedOrders:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        return CheckedOrders(pilot.search(books_first_free_time(folder.name, look_again), (group, "multi_domain-9", "multi_domain-80"), 0))

    def test_the_second_check_stops_every_double_booking(self) -> None:
        """Two agents book the same time if both look before either books. Then the second booking comes too late."""
        for look_again, group in ((False, pilot.BOOK_ALL_SHOWN), (True, pilot.BOOK)):
            with self.subTest(look_again=look_again):
                checked = self.booking_agents(look_again, group)
                found = checked.report(random.Random(4), 300)
                damaged = found[RECORD]["runs"]["damaged"]
                self.assertGreater(damaged[THROUGH], 30)
                self.assertEqual(damaged, {THROUGH: damaged[THROUGH]})
                for check in (CALENDAR, "both"):
                    self.assertEqual(found[check]["runs"], {"damaged": {BEFORE: damaged[THROUGH]}, "not damaged": {THROUGH: 300 - damaged[THROUGH]}})
                self.assertEqual([found[check]["complete"] for check in checks.CHECKS], [False, True, True])
                self.assertEqual([found[check]["turn_taking_runs_refused"] for check in checks.CHECKS], [0, 0, 0])

    def test_with_the_original_search_nothing_shows_the_double_booking(self) -> None:
        """Taking turns books twice as well, so no run counts as damaged, and every refusal is a needless one."""
        found = self.booking_agents(False, pilot.BOOK).report(random.Random(4), 300)[CALENDAR]
        self.assertEqual((found["runs"]["damaged"], found["complete"], found["turn_taking_runs_refused"]), ({}, True, 0))
        self.assertGreater(found["runs"]["not damaged"][BEFORE], 30)

    def test_the_first_check_stops_a_lost_change(self) -> None:
        """Both agents move X one list further than the one they saw. If both look first, one of the two moves is lost."""
        source = workbench()

        class MovesOn(EveryOrder):
            """An agent looks up the list of X and then moves X to the next one."""

            def next_call(self, agent: int, known: list[str]) -> Any:
                lists = ["Backlog", "In Progress", "In Review", "Completed"]
                if not known:
                    return "project_management_get_task_information_by_id", {"task_id": X, "field": "list_name"}
                return move(X, lists[lists.index(json.loads(known[0])["list_name"]) + 1]) if len(known) == 1 else None

            def after(self, agent: int, known: list[str], text: str) -> list[str]:
                return [*known, text]

        checked = CheckedOrders(MovesOn(source, [], []))
        self.assertEqual({json.loads(end)[0][2]["list_name"] for end in checked.orders.in_turn}, {"In Review"})
        found = checked.report(random.Random(5), 300)
        for check, verdict, complete in ((RECORD, BEFORE, True), (CALENDAR, THROUGH, False), ("both", BEFORE, True)):
            self.assertEqual((set(found[check]["runs"]["damaged"]), set(found[check]["runs"]["not damaged"]), found[check]["complete"]), ({verdict}, {THROUGH}, complete))

    def test_timed_runs_are_those_of_the_pilot(self) -> None:
        checked = self.booking_agents(False, pilot.BOOK_ALL_SHOWN)
        one, other, damaged = random.Random(6), random.Random(6), 0
        for _ in range(1000):
            steps, (result, refused) = checked.orders.timed_steps(one), checked.orders.timed_run(other)
            self.assertEqual((checked.orders.ends[checked.end(steps)], any(checked.orders.moves[s][a].refused for s, a in steps)), (result, refused))
            damaged += result not in checked.orders.in_turn
        self.assertEqual(damaged, 464)  # counted with the code that made the pilot's report, commit 6f71894
        for agents in ((A, B), (B, A)):
            self.assertEqual(checked.end(checked.steps_in_turn(agents)), checked.orders.run_in_turn(agents))

    def test_agents_that_do_nothing(self) -> None:
        checked = CheckedOrders(EveryOrder(workbench(), [], []))
        self.assertEqual(checked.orders.timed_run(random.Random(1)), (workbench().result({}), False))
        self.assertEqual(checked.report(random.Random(1), 10)["both"], {"runs": {"damaged": {}, "not damaged": {THROUGH: 10}}, "complete": True, "turn_taking_runs_refused": 0})

    def test_what_the_sets_and_pairs_say_together(self) -> None:
        def one_set(damaged: dict[str, int], fine: dict[str, int], complete: bool) -> dict[str, Any]:
            return {check: {"runs": {"damaged": damaged, "not damaged": fine}, "complete": complete, "turn_taking_runs_refused": 0} for check in checks.CHECKS}

        sets = [one_set({BEFORE: 20, HALFWAY: 10, THROUGH: 10}, {BEFORE: 5, THROUGH: 55}, False), one_set({}, {HALFWAY: 5, THROUGH: 95}, True)]
        found = checks.together(sets)[RECORD]
        self.assertEqual(found, {
            "percent_damaged": 20, "percent_damaged_and_stopped_before_any_change": 10, "percent_damaged_and_stopped_halfway": 5,
            "percent_damaged_and_let_through": 5, "percent_refused_needlessly": 5, "percent_of_the_damaged_runs_stopped": 75,
            "complete": False, "turn_taking_runs_refused": 0,
        })
        self.assertEqual(checks.together([*sets, {"unfinished": True}]), {"unfinished": True})
        pairs = [
            {"group": pilot.RISKY, "together": checks.together(sets)},
            {"group": pilot.RISKY, "together": checks.together([one_set({THROUGH: 100}, {}, False)])},
            {"group": pilot.RISKY, "together": checks.together([one_set({}, {THROUGH: 100}, True)])},
            {"group": pilot.RISKY, "together": {"unfinished": True}},
            {"group": pilot.MILD, "together": checks.together(sets)},
        ]
        total = checks.summary(pairs)
        self.assertEqual({name: value for name, value in total[pilot.RISKY][RECORD].items() if name != "percent_refused_needlessly"}, {
            "pairs": 3, "pairs_with_damaged_runs": 2, "percent_of_the_damaged_runs_stopped": 37.5,
            "percent_of_the_damaged_runs_stopped_before_any_change": 25, "pairs_without_damage_in_any_order_let_through": 1, "turn_taking_runs_refused": 0, "verdict": "cannot tell",
        })
        self.assertNotIn("verdict", total[pilot.MILD][RECORD])
        self.assertEqual([checks.verdict(p) for p in (100, 50, 49.9, 25.1, 25, 0)], ["helps"] * 2 + ["cannot tell"] * 2 + ["does not help"] * 2)


class RecordTests(unittest.TestCase):
    """The committed numbers. These tests need neither WorkBench nor the replies."""

    def test_the_replay_followed_the_runs_of_the_pilot(self) -> None:
        for model in ("inkling", "lightning"):
            pilot_report, replay = (json.loads((PILOT / model / name).read_text()) for name in ("report.json", "write-checks.json"))
            self.assertEqual(pilot_report["log_sha256"], replay["log_sha256"])
            for pair, checked in zip(pilot_report["pairs"], replay["pairs"], strict=True):
                self.assertEqual((pair["group"], pair["tasks"]), (checked["group"], checked["tasks"]))
                for was, now in zip(pair["sets"], checked["sets"], strict=True):
                    if "unfinished" in was:
                        self.assertEqual(now, {"unfinished": True})
                        continue
                    damaged = sum(end["percent"] for result, end in was["ends"].items() if result not in was["in_turn"])
                    for check, found in now.items():
                        with self.subTest(model=model, tasks=pair["tasks"], check=check):
                            runs = found["runs"]
                            self.assertAlmostEqual(sum(runs["damaged"].values()) / 10, damaged, places=5)
                            self.assertEqual(sum(runs["damaged"].values()) + sum(runs["not damaged"].values()), 1000)
                            self.assertEqual(found["turn_taking_runs_refused"], 0)
                            if pair["group"] == "share no table":
                                self.assertEqual((found["runs"], found["complete"]), ({"damaged": {}, "not damaged": {"let through": 1000}}, True))


if __name__ == "__main__":
    unittest.main()

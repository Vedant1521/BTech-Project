"""Iterations 13 and 15: the benchmarks' own tools, saved and restored around every call."""
from __future__ import annotations

import importlib
import importlib.util
import json
import math
import os
import random
import subprocess
import sys
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
for folder in ("src", "scripts"):
    if str(REPO_ROOT / folder) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / folder))

from dpor_explorer.explorer import ExplorerMode, explore_workflow
from exhaustive_ref.stateful import search_states
from measure_original_tasks import FIXED, LOOKS_FIRST, EveryOrder, agents_of
from measure_ported import final_states
from real_systems.staged import pack
from workflow_specs import original_tools
from workflow_specs.original_tools import (
    ANSWER,
    BENCHMARKS,
    TAU2_FILES,
    AdapterFault,
    Call,
    LoggedTable,
    OriginalTools,
    Tau2Tools,
    fixed_calls,
    tau2,
)
from workflow_specs.ported import build_ported

ROOT, WORKBENCH_ROOT = BENCHMARKS / "tau2-bench", BENCHMARKS / "WorkBench"
RECORDS = REPO_ROOT / "runs" / "original-tasks"
needs_tau2 = unittest.skipUnless(ROOT.exists(), "needs tau2-bench: run scripts/get_benchmarks.sh")
HAS_WORKBENCH = WORKBENCH_ROOT.exists() and importlib.util.find_spec("pandas") is not None
needs_workbench = unittest.skipUnless(HAS_WORKBENCH, "needs WorkBench (scripts/get_benchmarks.sh) and the `benchmarks` packages")
if HAS_WORKBENCH:
    from workflow_specs import original_workbench
    from workflow_specs.original_workbench import WorkBenchTools, workbench


def engines_agree(test: unittest.TestCase, setting: str, pair: dict[str, Any]) -> None:
    """The full search, DPOR and the direct enumeration must find the same final records, and those of the committed run."""
    source, tasks = agents_of(setting)
    agents = {task: tasks[task] for task in pair["tasks"]}
    direct, workflow, found = EveryOrder(source, *agents.values()), fixed_calls(source, agents), []
    with final_states(workflow) as ends:
        test.assertFalse(search_states(workflow, timeout_s=60).timed_out)
        found.append({source.result(json.loads(end)) for end in ends})
    with final_states(workflow) as ends:
        test.assertFalse(explore_workflow(workflow, ExplorerMode.ODPOR_OBSERVERS, auto_certify=False, timeout_s=60).timed_out)
        found.append({source.result(json.loads(end)) for end in ends})
    test.assertEqual(found, [set(direct.ends.values())] * 2, pair["tasks"])
    test.assertEqual({"tasks": pair["tasks"], **direct.outcome()}, pair, "the committed record is out of date")


def compare_port(test: unittest.TestCase, port_name: str, source: OriginalTools, prefix: str, same: Callable[[Any, str], bool]) -> int:
    """Run a hand-written port and the original side by side, in every order that DPOR explores."""
    workflow, compared = build_ported(port_name), 0
    port, start = workflow.backend.commit_for_actor, json.loads(workflow.initial)
    start["world"]["original"] = {}
    workflow.initial = pack(start)

    def both(world: Any, actor: str, name: str, args: Any) -> Any:
        nonlocal compared
        changed = world.pop("original")
        world, result, access = port(world, actor, name, args)
        reply = source.call(changed, prefix + name, args)
        test.assertTrue(same(result, reply.text), (name, args, result, reply.text))
        compared += 1
        return {**world, "original": reply.changed}, result, access

    with mock.patch.object(workflow.backend, "commit_for_actor", both):
        test.assertFalse(explore_workflow(workflow, ExplorerMode.ODPOR_OBSERVERS, auto_certify=False, timeout_s=60).timed_out)
    return compared


class LoggedTableTests(unittest.TestCase):
    def setUp(self) -> None:
        self.table = LoggedTable({"a": 1, "b": 2, "c": 3})

    def test_a_lookup_counts_even_if_nothing_is_found(self) -> None:
        self.assertNotIn("x", self.table)
        self.assertIsNone(self.table.get("y"))
        self.assertEqual(self.table["a"], 1)
        self.assertEqual((self.table.touched, self.table.listed), ({"x", "y", "a"}, False))

    def test_a_search_logs_only_the_records_it_reached(self) -> None:
        for key, value in self.table.items():
            if value == 2:
                break
        self.assertEqual((self.table.touched, self.table.listed), ({"a", "b"}, True))
        self.assertEqual([list(self.table.values()), list(self.table.keys()), len(self.table)], [[1, 2, 3], ["a", "b", "c"], 3])

    def test_an_operation_nobody_logs_stops_the_program(self) -> None:
        self.assertFalse(issubclass(AdapterFault, Exception))  # the benchmark would turn it into a reply
        for use in (lambda t: t.pop("a"), lambda t: t.update(a=2), lambda t: t.__delitem__("a"), lambda t: t.setdefault("z", 1)):
            with self.assertRaises(AdapterFault):
                use(self.table)


@needs_tau2
class AdapterTests(unittest.TestCase):
    def untouched(self, domain: str) -> tuple[Any, Any]:
        """The benchmark's own environment, which is never saved or restored."""
        with original_tools._tau2_imports(ROOT):
            environment = importlib.import_module(f"tau2.domains.{domain}.environment").get_environment()
            return environment, importlib.import_module("tau2.data_model.message").ToolCall

    def test_saving_and_restoring_changes_nothing(self) -> None:
        """All reference calls of all tasks, shuffled together, next to the untouched benchmark."""
        for domain in TAU2_FILES:
            source, (plain, tool_call) = tau2(domain), self.untouched(domain)
            start = source.database_hash({})
            calls = [call for task in source.tasks.values() for call in task]
            random.Random(13).shuffle(calls)
            changed: Any = {}
            for number, (name, arguments) in enumerate(calls):
                expected = plain.get_response(tool_call(name=name, arguments=arguments))
                reply = source.call(changed, name, arguments)
                self.assertEqual((reply.text, reply.refused), (expected.content, expected.error), (domain, name, arguments))
                changed = json.loads(json.dumps(reply.changed))
                if number % 100 == 0 or number == len(calls) - 1:
                    self.assertEqual(source.database_hash(changed), plain.get_db_hash())
            self.assertGreater(sum(map(len, changed.values())), 20)
            self.assertEqual(source.database_hash({}), start)

    def test_calls_that_share_no_written_record_can_be_swapped(self) -> None:
        rng = random.Random(14)
        for domain, wanted in (("retail", 500), ("airline", 150)):
            source, swapped, changed = tau2(domain), 0, {}
            tasks = [calls for calls in source.tasks.values() if calls]
            while swapped < wanted:
                one, other = rng.choice(rng.choice(tasks)), rng.choice(rng.choice(tasks))
                first, second = source.call(changed, *one), source.call(changed, *other)
                if first.writes & (second.reads | second.writes) or second.writes & first.reads:
                    changed = first.changed  # move on to another state
                    continue
                swapped += bool(first.writes or second.writes)
                late_second, late_first = source.call(first.changed, *other), source.call(second.changed, *one)
                self.assertEqual((late_second.text, late_first.text), (second.text, first.text), (domain, one, other))
                self.assertEqual(late_second.changed, late_first.changed, (domain, one, other))

    def test_new_records_compare_by_content(self) -> None:
        """Whoever books first gets the first free reservation number."""
        source = tau2("airline")
        bookings = [call for calls in source.tasks.values() for call in calls if call[0] == "book_reservation"]
        one, other = bookings[0], next(b for b in bookings if b[1]["user_id"] != bookings[0][1]["user_id"])
        (first_ab, ab), (first_ba, ba) = source.run([one, other]), source.run([other, one])
        self.assertNotEqual(ab, ba)
        self.assertNotEqual(first_ab[0].text, first_ba[1].text)
        self.assertEqual(source.told(first_ab[0]), source.told(first_ba[1]))
        self.assertEqual(source.result(ab), source.result(ba))
        self.assertNotEqual(source.result(ab), source.result(source.run([one])[1]))

    def test_the_search_engines_agree_with_the_direct_enumeration(self) -> None:
        for domain, found in json.loads((RECORDS / "tau2.json").read_text())["domains"].items():
            for pair in sorted(found["pairs_that_meet"], key=lambda p: (-p["results_never_in_turn"], -p["results"], p["tasks"]))[:3]:
                engines_agree(self, domain, pair)

    def test_the_hand_written_retail_port_behaves_like_the_original(self) -> None:
        """Same replies in every explored order, except that the port leaves out empty fields."""

        def same(result: Any, text: str) -> bool:
            if isinstance(result, dict) and "error" in result:
                return text == f"Error: {result['error']}"
            if isinstance(result, str):
                return text == result
            return result == {field: value for field, value in json.loads(text).items() if value is not None}

        self.assertGreater(compare_port(self, "tau2_retail", tau2("retail"), "", same), 100)

    def test_another_version_of_the_benchmark_is_refused(self) -> None:
        with mock.patch.dict(TAU2_FILES, retail="0" * 64), self.assertRaisesRegex(ValueError, "pinned"):
            Tau2Tools("retail", ROOT)


@needs_workbench
class WorkBenchTests(unittest.TestCase):
    CRM = "customer_relationship_manager_"
    LEAD = {"customer_name": "Jordan Moore", "assigned_to_email": "akira.sato@atlas.com", "status": "Lead"}
    MEETING = {"event_name": "catch-up", "participant_email": "Raj.Patel@atlas.com", "event_start": "2023-12-01 13:00:00", "duration": 30}

    def test_every_reference_answer_is_worked_out_again(self) -> None:
        source = workbench()
        self.assertEqual(len(source.tasks), 690)
        for task, calls in source.tasks.items():
            reply = source.call({}, ANSWER, {"task": task})
            self.assertEqual([tuple(call) for call in json.loads(reply.text)], calls, task)
            self.assertFalse(any(r.refused for r in source.run(calls)[0]), task)

    def test_saving_and_restoring_changes_nothing(self) -> None:
        """The same calls next to a second copy of the benchmark that is never saved or restored."""
        source = workbench()
        source._opens.clear()  # as if no tool had been used yet
        with original_workbench._workbench_imports(WORKBENCH_ROOT):
            tools = {original_workbench._plain(t.name): t for t in importlib.import_module("src.tools.toolkits").all_tools}
            state = importlib.import_module("src.tools.state")
            state.reset_state()
        special = [
            ("calendar_delete_event", {"event_id": "00000299"}),
            ("calendar_create_event", self.MEETING),  # gets the number that was just given back
            ("calendar_update_event", {"event_id": "00000299", "field": "start", "new_value": "14:00"}),  # adds a column
            ("calendar_search_events", {"query": "raj", "time_min": "2023-12-01 00:00:00"}),
            (self.CRM + "search_customers", {"customer_email": "a"}),
            (self.CRM + "add_customer", self.LEAD),
            (self.CRM + "search_customers", {"customer_email": "a"}),  # crashes from now on
            (self.CRM + "delete_customer", {"customer_id": "00000200"}),
            (self.CRM + "search_customers", {"customer_email": "a", "status": "Lead"}),
            ("email_send_email", {"recipient": "raj.patel@atlas.com", "subject": "One", "body": 'Two\n"three" ü'}),
            ("email_get_email_information_by_id", {"email_id": "00000500", "field": "sent_datetime"}),  # crashes too
            ("email_search_emails", {"query": "raj", "date_min": "2023-11-29"}),
            ("project_management_search_tasks", {"assigned_to_email": "raj"}),
            ("calendar_delete_event", {"wrong": "argument"}),
        ]
        reference = [call for calls in source.tasks.values() for call in calls]
        rng, crashes, reused = random.Random(15), 0, 0
        for part in (reference, *(rng.sample(reference, 40) for _ in range(5))):
            state.reset_state()
            calls = special + rng.sample(part, len(part)) + special
            changed: Any = {}
            for name, arguments in calls:
                try:
                    expected = tools[name](**{key: str(value) for key, value in arguments.items()})
                except Exception as error:
                    expected, crashes = f"Error: {type(error).__name__}: {error}", crashes + 1
                reply = source.call(changed, name, arguments)
                self.assertEqual(reply.text, expected, (name, arguments))
                changed = json.loads(json.dumps(reply.changed, sort_keys=True))
                for table in reply.reads:
                    self.same_table(source.table(changed, table[3:]), getattr(state.get_state(), table[3:]))
                reused += any(row["event_id"] < "00000300" for row in changed.get("calendar_events", {}).get("new", []))
        self.assertGreater(crashes, 20)
        self.assertGreater(reused, 300)

    def same_table(self, one: Any, other: Any) -> None:
        self.assertEqual([(c, str(t)) for c, t in one.dtypes.items()], [(c, str(t)) for c, t in other.dtypes.items()])
        for column in one:
            cells = list(zip(one[column].tolist(), other[column].tolist(), strict=True))
            self.assertTrue(all(type(a) is type(b) and original_workbench._same(a, b) for a, b in cells), column)

    def test_an_answer_follows_the_current_records(self) -> None:
        source = workbench()

        def answer(task: str, *before: Call) -> Any:
            return json.loads(source.call(source.run(before)[1], ANSWER, {"task": task}).text)

        first_meeting = "calendar-2"  # "can you cancel my first meeting on December 1"
        self.assertEqual(answer(first_meeting), [["calendar_delete_event", {"event_id": "00000165"}]])
        self.assertEqual(answer(first_meeting, *source.tasks[first_meeting]), [["calendar_delete_event", {"event_id": "00000091"}]])
        early = ("calendar_create_event", {**self.MEETING, "event_start": "2023-12-01 08:00:00"})
        self.assertEqual(answer(first_meeting, early), [["calendar_delete_event", {"event_id": "00000300"}]])

        book = "multi_domain-0"  # ... "book a 30-minute meeting with whoever is assigned to them ... at the first time I'm free tomorrow"
        [[_, meeting]] = answer(book)
        self.assertEqual(meeting["event_start"], "2023-12-01 13:00:00")
        [[_, meeting]] = answer(book, ("calendar_create_event", self.MEETING))
        self.assertEqual(meeting["event_start"], "2023-12-01 14:00:00")  # 13:30 was taken already

        customer = "customer_relationship_manager-9"  # "Jamie Davis has moved to lead status. Can you update that in the crm?"
        self.assertEqual(answer(customer, (self.CRM + "delete_customer", {"customer_id": "00000007"})), [])
        other = (self.CRM + "update_customer", {"customer_id": "00000007", "field": "status", "new_value": "Lead"})
        self.assertEqual(answer(customer, other), answer(customer), "the task still asks for the same status")

    def test_new_records_compare_by_content(self) -> None:
        source, lead = workbench(), (self.CRM + "add_customer", self.LEAD)
        other = (self.CRM + "add_customer", {**self.LEAD, "customer_name": "Avery Lee"})
        (first_ab, ab), (first_ba, ba) = source.run([lead, other]), source.run([other, lead])
        self.assertNotEqual(ab, ba)
        self.assertNotEqual(first_ab[0].text, first_ba[1].text)
        self.assertEqual(source.told(first_ab[0]), source.told(first_ba[1]))
        self.assertEqual(source.result(ab), source.result(ba))
        self.assertNotEqual(source.result(ab), source.result(source.run([lead])[1]))

    def test_the_search_engines_agree_with_the_direct_enumeration(self) -> None:
        """Also for agents that look first, whose later calls depend on what they saw."""
        rng = random.Random(17)
        for setting, found in json.loads((RECORDS / "workbench.json").read_text())["domains"].items():
            groups: dict[str, list[dict[str, Any]]] = {}
            for pair in found["pairs_that_meet"]:
                if sum(len(workbench().tasks[task]) for task in pair["tasks"]) <= 8:  # long ones take the full search minutes
                    kind = "booked twice" if pair.get("double_booking") else "never in turn" if pair["results_never_in_turn"] else "harmless"
                    groups.setdefault(kind, []).append(pair)
            self.assertEqual(len(groups), 2 if setting == FIXED else 3)
            for group in groups.values():
                for pair in rng.sample(group, 4):
                    engines_agree(self, setting, pair)

    def test_two_agents_can_book_the_same_free_slot(self) -> None:
        source, agents = agents_of(LOOKS_FIRST)
        orders = EveryOrder(source, agents["multi_domain-0"], agents["multi_domain-3"])
        outcome = orders.outcome()
        self.assertEqual((outcome["results"], outcome["results_never_in_turn"], outcome["double_booking"]), (3, 1, True))
        starts = {
            result in orders.in_turn: sorted(row["event_start"][11:16] for row in orders.changed(state)["calendar_events"]["new"])
            for state, result in orders.ends.items()
        }
        self.assertEqual(starts, {True: ["13:00", "14:00"], False: ["13:00", "13:00"]})  # 13:30 was taken already
        self.assertEqual({source.double_bookings(orders.changed(state)) for state in orders.ends}, {0, 1})

        # They book twice if both look before either has booked. The script's timing model, written again.
        rng, twice, runs = random.Random(16), 0, 40_000

        def reply_time() -> float:
            return rng.lognormvariate(math.log(2), math.log(5) / 1.2816)

        for _ in range(runs):
            looks = [reply_time(), reply_time()]
            twice += max(looks) < min(look + reply_time() for look in looks)
        self.assertAlmostEqual(outcome["percent_of_runs_never_in_turn"], 100 * twice / runs, delta=5)
        self.assertEqual(outcome["percent_of_runs_never_in_turn"], outcome["percent_of_runs_never_in_turn_and_no_tool_refused"])

    def test_fixed_answers_book_twice_even_in_turn(self) -> None:
        """The reference calls carry the time that was free at the start, so taking turns does not help them."""
        source, agents = agents_of(FIXED)
        outcome = EveryOrder(source, agents["multi_domain-0"], agents["multi_domain-3"]).outcome()
        self.assertEqual((outcome["results"], outcome["results_never_in_turn"]), (1, 0))
        self.assertEqual(source.double_bookings(source.run([*agents["multi_domain-0"], *agents["multi_domain-3"]])[1]), 1)
        self.assertEqual(source.double_bookings({}), 0)

    def test_a_start_without_a_date_is_no_double_booking(self) -> None:
        """A live agent wrote this and the tool accepted it. Read as today, it clashed with all other meetings."""
        source = workbench()
        update = ("calendar_update_event", {"event_id": "00000047", "field": "event_start", "new_value": "14:30"})
        [reply], broken = source.run([update])
        self.assertEqual((reply.text, reply.refused), ("Event updated successfully.", False))
        self.assertEqual(source.double_bookings(broken), 0)
        twice = [update, *(("calendar_create_event", {**self.MEETING, "event_name": name}) for name in ("one", "two"))]
        self.assertEqual(source.double_bookings(source.run(twice)[1]), 1)

    def test_the_hand_written_ports_behave_like_the_originals(self) -> None:
        """Same replies in every explored order, except that an empty field is null in the port and NaN in the original."""

        def same(result: Any, text: str) -> bool:
            if isinstance(result, dict):
                return text == result["error"]
            return text == result if isinstance(result, str) else result == json.loads(text, parse_constant=lambda _: None)

        for port, prefix in (("workbench_calendar", "calendar_"), ("workbench_crm", self.CRM)):
            self.assertGreater(compare_port(self, port, workbench(), prefix, same), 30, port)

    def test_several_threads_can_load_the_tools_at_once(self) -> None:
        """Loading changes the working directory for a moment. Two threads at a time once left a live run in the wrong folder."""
        program = """
import os, threading
from workflow_specs.original_workbench import workbench
start, found, ready = os.getcwd(), [], threading.Barrier(6)
def load(limit):
    ready.wait()
    found.append(workbench(limit))
threads = [threading.Thread(target=load, args=(limit,)) for limit in (5, 50) * 3]
for thread in threads: thread.start()
for thread in threads: thread.join()
print(os.getcwd() == start, len(found), len(set(map(id, found))))
"""
        run = subprocess.run(
            [sys.executable, "-W", "ignore", "-c", program], env={**os.environ, "PYTHONPATH": str(REPO_ROOT / "src")}, capture_output=True, text=True, timeout=120)
        self.assertEqual(run.stdout.split(), ["True", "6", "2"], run.stderr[-2000:])

    def test_a_model_gets_the_benchmarks_own_wording(self) -> None:
        source = workbench()
        self.assertTrue(source.policy.startswith("Today's date is Thursday, 2023-11-30 and the current time is 00:00:00."))
        self.assertEqual(sorted(schema["name"] for schema in source.schemas()), sorted(set(source.names) - {ANSWER}))
        self.assertTrue(all(schema["description"].strip() for schema in source.schemas()))

    def test_another_version_of_the_benchmark_is_refused(self) -> None:
        with mock.patch.object(original_workbench, "WORKBENCH_FILES", "0" * 64), self.assertRaisesRegex(ValueError, "pinned"):
            WorkBenchTools(WORKBENCH_ROOT)


if __name__ == "__main__":
    unittest.main()

"""Iteration 13: a benchmark's own tools, saved and restored around every call."""
from __future__ import annotations

import importlib
import json
import random
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
for folder in ("src", "scripts"):
    if str(REPO_ROOT / folder) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / folder))

from dpor_explorer.explorer import ExplorerMode, explore_workflow
from exhaustive_ref.stateful import search_states
from measure_original_tasks import every_order
from measure_ported import final_states
from real_systems.staged import pack
from workflow_specs import original_tools
from workflow_specs.original_tools import BENCHMARKS, TAU2_FILES, AdapterFault, LoggedTable, Tau2Tools, fixed_calls, tau2
from workflow_specs.ported import build_ported

ROOT = BENCHMARKS / "tau2-bench"
RECORD = REPO_ROOT / "runs" / "original-tasks" / "tau2.json"
needs_tau2 = unittest.skipUnless(ROOT.exists(), "needs tau2-bench: run scripts/get_benchmarks.sh")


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

    def test_the_search_engine_agrees_with_the_direct_enumeration(self) -> None:
        report = json.loads(RECORD.read_text())["domains"]
        for domain, found in report.items():
            pairs = sorted(found["pairs_that_meet"], key=lambda p: (-p["results_never_in_turn"], -p["results"], p["tasks"]))[:3]
            for pair in pairs:
                source = tau2(domain)
                calls = {task: source.tasks[task] for task in pair["tasks"]}
                direct = every_order(domain, *calls.values())
                self.assertEqual({**direct, "tasks": pair["tasks"]}, pair, "the committed record is out of date")
                workflow = fixed_calls(source, calls)
                with final_states(workflow) as full:
                    self.assertFalse(search_states(workflow, timeout_s=60).timed_out)
                with final_states(workflow) as reduced:
                    self.assertFalse(explore_workflow(workflow, ExplorerMode.ODPOR_OBSERVERS, auto_certify=False, timeout_s=60).timed_out)
                self.assertEqual(full, reduced)
                self.assertEqual(len({source.result(json.loads(end)) for end in full}), direct["results"])

    def test_the_hand_written_retail_port_behaves_like_the_original(self) -> None:
        """Same replies in every explored order, except that the port leaves out empty fields."""
        workflow, source, compared = build_ported("tau2_retail"), tau2("retail"), 0
        port, start = workflow.backend.commit_for_actor, json.loads(workflow.initial)
        start["world"]["original"] = {}
        workflow.initial = pack(start)

        def both(world: Any, actor: str, name: str, args: Any) -> Any:
            nonlocal compared
            changed = world.pop("original")
            world, result, access = port(world, actor, name, args)
            reply = source.call(changed, name, args)
            if reply.refused:
                self.assertEqual(f"Error: {result['error']}", reply.text)
            elif isinstance(result, str):
                self.assertEqual(result, reply.text)
            else:
                filled = {field: value for field, value in json.loads(reply.text).items() if value is not None}
                self.assertEqual(result, filled, (name, args))
            compared += 1
            return {**world, "original": reply.changed}, result, access

        with mock.patch.object(workflow.backend, "commit_for_actor", both):
            explored = explore_workflow(workflow, ExplorerMode.ODPOR_OBSERVERS, auto_certify=False, timeout_s=60)
        self.assertFalse(explored.timed_out)
        self.assertGreater(compared, 100)

    def test_another_version_of_the_benchmark_is_refused(self) -> None:
        with mock.patch.dict(TAU2_FILES, retail="0" * 64), self.assertRaisesRegex(ValueError, "pinned"):
            Tau2Tools("retail", ROOT)


if __name__ == "__main__":
    unittest.main()

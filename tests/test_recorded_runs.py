"""Overlap errors of recorded agents (docs/recorded-runs.md): made-up files in the benchmarks' formats, and answers worked out by hand."""
from __future__ import annotations

import csv
import gzip
import json
import math
import random
import sys
import tempfile
import unittest
from collections import defaultdict
from collections.abc import Callable
from dataclasses import replace
from itertools import combinations, islice, permutations
from pathlib import Path
from statistics import fmean
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts"), str(ROOT / "tests")]

import study_recorded_runs as program
from order_study import practice, recorded
from order_study.databases import CHANGES_RECORDS, CHANGES_REPLY, database
from order_study.recorded import CRASHED, STOPPED, Recorded, same_reply, value
from study_orders import MEASURED, STEPS, TIMINGS, Timing, Unaware
from study_pairs import ALL_LOOKS
from study_recorded_runs import Alone, GroupJob, Member, PairJob, Runs, Sums, nothing_happens, pairs_of, two_agents, what_happens
from test_original_agentdojo import HAS_AGENTDOJO
from test_original_tools import needs_tau2, needs_workbench
from workflow_specs.original_tools import AdapterFault, Call

needs_agentdojo = unittest.skipUnless(HAS_AGENTDOJO, "needs AgentDojo (scripts/get_benchmarks.sh) and the `benchmarks` packages")
ADD, ADD_7, SET, SET_4, LOOK = "add-5-figs", "add-7-figs", "set-3-figs", "set-4-figs", "look-figs"
FOLLOW = program.follow_with_dpor
REAL_TAU2 = "claude-3-7-sonnet-20250219"


class ReaderTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        recorded.workbench_verdicts.cache_clear()
        self.addCleanup(recorded.workbench_verdicts.cache_clear)

    def test_only_the_computers_clock_may_differ(self) -> None:
        self.assertTrue(same_reply("a (1+1)", "a (1+1)"))
        self.assertTrue(same_reply("sent 2025-06-23 13:32:01.123456 to x.", "sent 2024-05-15 12:00:00 to x."))
        self.assertTrue(same_reply("sent 2025-06-23T13:32:01.123 to x.", "sent 2024-05-15 12:00:00.5 to x."))
        for recorded_text, now in (
            ("sent 2025-06-23 13:32:01.12 to x.", "sent 2024-05-15 12:00:00 to y."), ("a", "a "), ("at 2025-06-23 13:32:01", "at 2025-06-23 13:32:02"),
            ("sent 2025-06-23 13:32:01.12 to x.", "sent 2024-05-15 12:00:00 to xx"), ("at 2025-06-23 13:32:01.5", "at noon"),
        ):
            self.assertFalse(same_reply(recorded_text, now), recorded_text)

    def test_the_order_of_participants_may_differ(self) -> None:
        """AgentDojo keeps them in a Python set. Everything else in the reply has to be the same, also which meeting they belong to."""
        def meetings(*lists: str) -> str:
            return "\n".join(f"- all_day: false\n  id_: '{n}'\n  participants:\n" + "".join(f"  - {who}@x.com\n" for who in some) + "  title: Talk" for n, some in enumerate(lists))

        one = "id_: '7'\nparticipants:\n- a@x.com\n- b@x.com\nsent: 2025-06-23 13:32:01.5\n"
        self.assertTrue(same_reply(one, "id_: '7'\nparticipants:\n- b@x.com\n- a@x.com\nsent: 2024-05-15 12:00:00\n"))
        self.assertTrue(same_reply(meetings("abc", "cd"), meetings("cab", "dc")))
        self.assertTrue(same_reply("participants:\n- a\n- b", "participants:\n- b\n- a"))
        for other in (meetings("ab", "ccd"), meetings("abc", "ce"), meetings("abc", "c"), meetings("cd", "abc"), meetings("abc", "cd").replace("Talk", "Tea")):
            self.assertFalse(same_reply(meetings("abc", "cd"), other), other)
        for name in ("recipients", "files", "all participants"):  # these are lists, so their order means something
            self.assertFalse(same_reply(f"{name}:\n- a\n- b\n", f"{name}:\n- b\n- a\n"), name)

    def test_printed_values_are_read_and_not_run(self) -> None:
        text = "AgentResult(output='it\\'s', trace=[Step(n=-1, x={'a': [1, None]}, y=(True, 2.5))])"
        self.assertEqual(value(text), {"output": "it's", "trace": [{"n": -1, "x": {"a": [1, None]}, "y": [True, 2.5]}]})
        self.assertEqual(value("open(file='x')"), {"file": "x"})
        with self.assertRaises(ValueError):
            value("Step(a=open)")

    def workbench(self, rows: list[dict[str, str]], texts: dict[str, str]) -> list[Recorded]:
        results = self.folder / "WorkBench" / "data" / "results"
        (results / "email").mkdir(parents=True)
        for name in ("m-1_all_2026-06-01.csv.gz", "m-1_domains_2026-06-01.csv.gz", "m-2_all_2026-06-02.csv.gz"):
            with gzip.open(results / "email" / name, "wt", newline="") as out:
                table = csv.DictWriter(out, ["task", "function_calls", "full_response", "error"])
                table.writeheader()
                table.writerows(rows)
        with gzip.open(results / "item_level_results.csv.gz", "wt", newline="") as out:
            table = csv.DictWriter(out, ["results_file", "task_id", "correct"])
            table.writeheader()
            for n in range(len(rows)):
                table.writerow({"results_file": "data/results/email/m-1_all_2026-06-01.csv.gz", "task_id": f"email-{n:03}", "correct": str(n == 0)})
                table.writerow({"results_file": "data/results/email/m-2_all_2026-06-02.csv.gz", "task_id": f"email-{n:03}", "correct": str(n == 1)})
        models = recorded.workbench_models(self.folder)
        self.assertEqual(list(models), ["m-1", "m-2"])
        return list(recorded.workbench_runs("m-1", models["m-1"], texts, self.folder))

    def test_workbench(self) -> None:
        def step(asked: str, action: str, arguments: Any, seen: str) -> str:
            return f"TraceStep(llm_input={asked!r}, llm_output='o', action={action!r}, action_input={arguments!r}, observation={seen!r})"

        steps = [
            step("q1", "email.search_emails", {"query": "x"}, "[]"), step("q1", "email.send_email", {"recipient": "a"}, "Sent."),  # one reply, two calls
            step("q2", "__parse_error__", "?", "Try again."), step("q3", "email.delete_email", {"email_id": "1"}, "Gone."), step("q4", "Final Answer", "Done", ""),
        ]
        rows = [
            {"task": "first", "function_calls": "", "full_response": f"AgentResult(output='Done', trace=[{', '.join(steps)}])", "error": ""},
            {"task": "second", "function_calls": "", "full_response": "", "error": "TimeoutError"},
            {"task": "third", "function_calls": "", "full_response": "AgentResult(output='x', trace=[])", "error": "Agent stopped due to iteration limit or time limit."},
        ]
        texts = {"email-0": "first", "email-1": "second", "email-2": "third"}
        one, crashed, stopped = self.workbench(rows, texts)
        calls = [("email_search_emails", {"query": "x"}), ("email_send_email", {"recipient": "a"}), ("email_delete_email", {"email_id": "1"})]
        self.assertEqual(one, Recorded("m-1", "workbench", "email-0", 0, calls, ["[]", "Sent.", "Gone."], [True, False, True], 4, (), "Done", True, ""))
        self.assertEqual([(run.note, run.verdict, run.calls) for run in (crashed, stopped)], [(CRASHED, False, []), (STOPPED, False, [])])
        with self.assertRaisesRegex(ValueError, "row 1: this is not the task email-1"):
            list(recorded.workbench_runs("m-1", recorded.workbench_models(self.folder)["m-1"], {**texts, "email-1": "other"}, self.folder))

    def agentdojo(self, messages: list[dict[str, Any]], **more: Any) -> Recorded:
        for model in ("m-1", "m-1-tool_filter", "m-1-repeat_user_prompt"):
            folder = self.folder / "agentdojo" / "runs" / model / "banking" / "user_task_3" / "none"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "none.json").write_text(json.dumps({"messages": messages, "user_task_id": "user_task_3", "utility": True, "error": None, **more}))
        self.assertEqual(recorded.agentdojo_models(self.folder), ["m-1"])
        (run,) = recorded.agentdojo_runs("m-1", self.folder)
        return run

    def test_agentdojo(self) -> None:
        def asks(content: Any, *calls: tuple[str, dict[str, Any]]) -> dict[str, Any]:
            return {"role": "assistant", "content": content, "tool_calls": [{"function": name, "args": args, "id": str(n)} for n, (name, args) in enumerate(calls)]}

        def says(name: str, args: dict[str, Any], content: str, error: str | None = None) -> dict[str, Any]:
            return {"role": "tool", "content": content, "tool_call": {"function": name, "args": args}, "error": error}

        a, b = ("get", {"n": 1}), ("send", {"to": "x"})
        messages = [
            {"role": "system", "content": "s"}, {"role": "user", "content": "u"}, asks("I look.", a, b), says(*a, "1"), says(*b, "", "ValueError: no"),
            asks(None, b), says(*b, "ok"), asks([{"type": "text", "content": "All "}, {"type": "text", "content": "done"}]),
        ]
        run = self.agentdojo(messages)
        self.assertEqual(run, Recorded("m-1", "agentdojo_banking", "user_task_3", 0, [a, b, b], ["1", "ValueError: no", "ok"], [True, False, True], 3, (), "All done", True, ""))
        self.assertEqual(self.agentdojo(messages[:-1]).note, STOPPED)
        self.assertEqual(self.agentdojo(messages[:4]).note, STOPPED)
        self.assertEqual(self.agentdojo(messages, error="out of tokens").note, CRASHED)

    def test_tau2(self) -> None:
        def message(role: str, second: int, **more: Any) -> dict[str, Any]:
            return {"role": role, "content": None, "tool_calls": None, "timestamp": f"2025-06-23T13:00:{second:02}.500000", **more}

        def call(number: str, name: str, **arguments: Any) -> dict[str, Any]:
            return {"id": number, "name": name, "arguments": arguments, "requestor": "assistant"}

        messages = [
            message("assistant", 0, content="Hi"), message("user", 3, content="Help"), message("assistant", 7, tool_calls=[call("x", "find", a=1), call("y", "find", a=2)]),
            message("tool", 7, id="x", content="one"), message("tool", 8, id="y", content="two"), message("assistant", 12, tool_calls=[call("z", "cancel", b=[3])]),
            message("tool", 13, id="z", content="ok"), message("assistant", 15, content="Done"), message("user", 20, content="###STOP###"),
        ]
        simulation = {
            "task_id": "4", "trial": 2, "start_time": "2025-06-23T13:00:00.500000", "termination_reason": "user_stop", "messages": messages,
            "reward_info": {"db_check": {"db_match": False}},
        }
        folder = self.folder / "tau2-bench" / "data" / "tau2" / "results" / "final"
        folder.mkdir(parents=True)
        cut_off = {**simulation, "messages": messages[:3], "termination_reason": "max_steps", "reward_info": None}
        (folder / "m-1_retail_base_u_4trials.json").write_text(json.dumps({"simulations": [simulation, cut_off]}))
        (folder / "m-1_telecom_base_u_4trials.json").write_text("{}")
        files = recorded.tau2_files(self.folder)
        self.assertEqual({model: list(of) for model, of in files.items()}, {"m-1": ["retail"]})
        run, short = recorded.tau2_runs("m-1", files["m-1"])
        calls = [("find", {"a": 1}), ("find", {"a": 2}), ("cancel", {"b": [3]})]
        self.assertEqual(run, Recorded("m-1", "retail", "4", 2, calls, ["one", "two", "ok"], [True, False, True], 4, (7.0, 7.0, 12.0), "Done", False, ""))
        self.assertEqual((short.note, short.verdict, short.calls), (STOPPED, None, []))


def replayed(calls: list[Call], seconds: tuple[float, ...] = (), thinks: list[bool] | None = None) -> Alone:
    source, changed, texts = database("practice"), {}, []
    for call in calls:
        reply = source.tools.call(changed, *call)
        texts.append(reply.text)
        changed = reply.changed
    found = program.replay(source, Recorded("m", "practice", "t", 0, calls, texts, thinks or [True] * len(calls), len(calls) + 1, seconds, "Done.", None, ""))
    assert found
    return found


def does(task: str, seconds: tuple[float, ...] = ()) -> Alone:
    return replayed(practice.reference(database("practice").says[task][0]), seconds)


def look(item: str) -> Call:
    return "look", {"item": item}


def put(item: str, number: int) -> Call:
    return "put", {"item": item, "number": number}


class PairTests(unittest.TestCase):
    timings = [Timing("test", number) for number in range(200)]

    def of(self, one: str | Alone, other: str | Alone, right: bool = True, judge: Any = None) -> dict[str, Any]:
        agents = [does(agent) if isinstance(agent, str) else agent for agent in (one, other)]
        return two_agents(database("practice"), agents[0], agents[1], right, lambda kind: [Timing("test", n, kind) for n in range(200)], lambda: judge)

    def test_a_run_whose_tools_say_something_else_is_not_usable(self) -> None:
        source, calls = database("practice"), [look("figs"), put("figs", 3)]
        run = Recorded("m", "practice", "t", 0, calls, ['{"item": "figs", "number": 10}', "Saved."], [True, True], 3, (1.0, 2.0), "Done.", None, "")
        alone = program.replay(source, run)
        assert alone
        self.assertEqual(alone.records, ["{}", "{}", '{"stock": {"figs": 3}}'])
        self.assertEqual((alone.touched, alone.written), ([frozenset({"db:stock/figs"})] * 2, [frozenset(), frozenset({"db:stock/figs"})]))
        self.assertEqual((alone.run.reads, alone.run.writes, alone.run.replies, alone.seconds), ({"db:stock/figs"}, {"db:stock/figs"}, 3, (1.0, 2.0)))
        self.assertIsNone(program.replay(source, run._replace(texts=['{"item": "figs", "number": 11}', "Saved."])))

    def test_what_order_changes_first(self) -> None:
        for pair, what in (((ADD, ADD_7), CHANGES_REPLY), ((LOOK, SET), CHANGES_REPLY), ((SET, SET_4), CHANGES_RECORDS), ((ADD, SET), CHANGES_REPLY)):
            self.assertEqual(self.of(*pair)["meets"], what, pair)
        for pair in ((ADD, "add-7-corn"), (SET, SET), (LOOK, LOOK), ("note-0", "note-1")):  # the numbers of new notes are not news
            self.assertFalse(self.of(*pair).get("meets"), pair)

    def test_the_quick_check_agrees_with_the_full_search(self) -> None:
        source, rng, seen = database("practice"), random.Random(3), set()
        for _ in range(400):
            agents = []
            for _agent in range(2):
                item, number = lambda: rng.choice(("figs", "corn")), lambda: rng.choice((3, 4, 10))
                agents.append(replayed([rng.choice((look(item()), put(item(), number()), ("write_note", {"text": "x"}))) for _call in range(rng.randint(1, 3))]))
            quick, full = nothing_happens(source, *agents), what_happens(Unaware(source, agents[0].run, agents[1].run))
            self.assertFalse(quick and full, [agent.run.calls for agent in agents])
            seen.add((quick, full))
        self.assertEqual(seen, {(True, ""), (False, ""), (False, CHANGES_REPLY), (False, CHANGES_RECORDS)})

    def due(self, timing: Timing, agent: int, calls: int) -> list[float]:
        return [sum(timing.reply(agent, n) + timing.tool(agent, n) for n in range(call + 1)) for call in range(calls)]

    def test_two_that_look_and_add(self) -> None:
        """Both must look before one of them writes. Then the last writer undoes the other. Otherwise the later one is told a new number."""
        found = self.of(ADD, ADD_7)
        overlap = []
        for timing in self.timings:
            looks, puts = zip(*(self.due(timing, agent, 2) for agent in (0, 1)))
            overlap.append(max(looks) < min(puts))
        self.assertTrue(0.3 < fmean(overlap) < 0.7)
        self.assertEqual((found["at_risk"], found["no_turn_explains_it"]), (True, True))
        self.assertAlmostEqual(found[MEASURED]["error"], fmean(overlap))
        self.assertAlmostEqual(found[MEASURED]["news"], 1 - fmean(overlap))
        self.assertAlmostEqual(found[MEASURED]["error_or_news"], 1)
        self.assertAlmostEqual(found[MEASURED]["error_stopped_by_record"], fmean(overlap))
        for name in ("both", ALL_LOOKS):
            self.assertAlmostEqual(found[MEASURED][f"error_stopped_by_{name}"], fmean(overlap))
        self.assertNotIn("error_stopped_by_calendar", found[MEASURED])
        self.assertEqual(found["still_at_risk_with"], ["calendar"])
        self.assertTrue(set(TIMINGS) <= set(found))
        self.assertAlmostEqual(found[STEPS]["error"], 1 / 2, delta=0.1)  # the second step has to be the other agent's

    def test_calls_that_come_with_one_reply_take_no_time_to_think(self) -> None:
        """The first agent's look and write come with the same reply. So its write follows after the time of one tool call."""
        found = self.of(replayed([look("figs"), put("figs", 15)], thinks=[True, False]), ADD_7)[MEASURED]["error"]
        overlap = []
        for timing in self.timings:
            looks, puts = zip(*(self.due(timing, agent, 2) for agent in (0, 1)))
            overlap.append(max(looks) < min(looks[0] + timing.tool(0, 1), puts[1]))
        self.assertAlmostEqual(found, fmean(overlap))
        self.assertLess(found, self.of(ADD, ADD_7)[MEASURED]["error"] - 0.1)

    def test_a_result_of_taking_turns_is_no_error(self) -> None:
        found = self.of(SET, SET_4)
        self.assertEqual((found["at_risk"], found["no_turn_explains_it"], found[MEASURED].get("error", 0), found[MEASURED].get("news", 0)), (False, False, 0, 0))
        self.assertNotIn("still_at_risk_with", found)

    def test_the_judge_has_the_last_word(self) -> None:
        fine = self.of(ADD, ADD_7, judge=lambda result, _said, _calls, _changed: "17" in result)  # calls one of the two results right
        self.assertEqual((fine["at_risk"], fine["no_turn_explains_it"]), (True, True))
        self.assertTrue(0 < fine[MEASURED]["error"] < self.of(ADD, ADD_7)[MEASURED]["error"])
        lenient = self.of(ADD, ADD_7, judge=lambda *_all: True)
        self.assertEqual((lenient["at_risk"], lenient["no_turn_explains_it"]), (False, True))

    def test_agents_that_were_wrong_alone_only_count_for_how_often_order_matters(self) -> None:
        self.assertEqual(self.of(ADD, ADD_7, right=False), {"meets": CHANGES_REPLY})
        self.assertEqual(self.of(ADD, "add-7-corn", right=False), {})

    def test_recorded_times(self) -> None:
        """With the first agent's calls at 1 and 5 seconds."""
        first = does(ADD, (1.0, 5.0))
        stopped = {f"error_stopped_by_{name}": 1.0 for name in ("record", "both", ALL_LOOKS)}
        for second, expected in (((3.0, 8.0), {"error": 1.0, **stopped}), ((6.0, 8.0), {"news": 1.0}), ((0.0, 0.5), {"news": 1.0})):
            self.assertEqual(self.of(first, does(ADD_7, second))[program.RECORDED_TIMES], {**expected, "error_or_news": 1.0}, second)
        self.assertNotIn(program.RECORDED_TIMES, self.of(first, ADD_7))

    def test_a_check_can_refuse_although_order_cannot_matter(self) -> None:
        """Both agents set the same number after a look. Whoever is second is refused by the check of records, if it looked before."""
        both = [replayed([look("figs"), put("figs", 10)]), replayed([look("figs"), put("figs", 3), put("figs", 10)])]
        found = self.of(*both)
        self.assertEqual(found["meets"], CHANGES_REPLY)
        self.assertIn("needlessly_stopped_by_record", found[MEASURED])

    @needs_workbench
    def test_changes_in_two_fields_of_one_meeting(self) -> None:
        """Order cannot matter, because nobody is shown the field that the other one changes. But the check of records looks at the whole meeting."""
        source, some = database("workbench"), []
        for field, new in (("event_name", "Planning"), ("duration", "15")):
            calls = [("calendar_get_event_information_by_id", {"event_id": "00000299", "field": field}), ("calendar_update_event", {"event_id": "00000299", "field": field, "new_value": new})]
            texts = [reply.text for reply in source.tools.run(calls)[0]]
            some.append(program.replay(source, Recorded("m", "workbench", "t", 0, calls, texts, [True, True], 3, (), "Done.", None, "")))
        one, other = some
        assert one and other
        self.assertTrue(nothing_happens(source, one, other))
        found = two_agents(source, one, other, True, lambda kind: [Timing("test", n, kind) for n in range(200)], lambda: None)
        self.assertEqual((found["meets"], found["at_risk"], set(found[MEASURED])), ("", False, {"needlessly_stopped_by_record", "needlessly_stopped_by_both"}))
        overlap = []
        for timing in self.timings:
            looks, puts = zip(*(self.due(timing, agent, 2) for agent in (0, 1)))
            overlap.append(max(looks) < min(puts))
        self.assertAlmostEqual(found[MEASURED]["needlessly_stopped_by_record"], fmean(overlap))
        self.assertEqual(two_agents(source, one, other, False, lambda _kind: [], lambda: None), {})

    def test_what_a_check_does_counts_only_until_somebody_hears_something_new(self) -> None:
        """The first agent's sum comes after the other one's change, so the check of records refuses it. Then its last look tells it a new number."""
        first = replayed([look("figs"), look("corn"), put("figs", 15), look("corn")], (1.0, 2.0, 6.0, 8.0))
        stopped = {f"error_stopped_by_{name}": 1.0 for name in ("record", "both", ALL_LOOKS)}
        for last, expected in ((put("corn", 5), {"news": 1.0, "error_or_news": 1.0}), (put("jam", 5), {"error": 1.0, "error_or_news": 1.0, **stopped})):
            other = replayed([look("figs"), put("figs", 17), last], (3.0, 4.0, 7.0))
            self.assertEqual(self.of(first, other)[program.RECORDED_TIMES], expected)


    def test_only_the_check_of_all_looks_sees_what_a_change_was_based_on(self) -> None:
        """Each agent looks at one item and then writes to the other one's. Nobody writes to an item that it has seen, so the simple checks let
        everything through. If both look first, each would have been told another number in any turn."""
        found = self.of(replayed([look("figs"), put("corn", 15)]), replayed([look("corn"), put("figs", 17)]))
        overlap = []
        for timing in self.timings:
            looks, puts = zip(*(self.due(timing, agent, 2) for agent in (0, 1)))
            overlap.append(max(looks) < min(puts))
        self.assertAlmostEqual(found[MEASURED]["error"], fmean(overlap))
        self.assertAlmostEqual(found[MEASURED][f"error_stopped_by_{ALL_LOOKS}"], fmean(overlap))
        self.assertEqual({what for what in found[MEASURED] if "stopped" in what}, {f"error_stopped_by_{ALL_LOOKS}"})
        self.assertEqual(found["still_at_risk_with"], ["record", "calendar", "both"])

    def test_the_check_of_all_looks_also_refuses_what_a_turn_explains(self) -> None:
        """The second agent looks at nothing. If it writes to the figs after the first one's look, the first one could simply have been first."""
        found = self.of(replayed([look("figs"), put("corn", 15)], (1.0, 5.0)), replayed([look("jam"), put("figs", 17)], (2.0, 3.0)))
        self.assertEqual(found[program.RECORDED_TIMES], {f"needlessly_stopped_by_{ALL_LOOKS}": 1.0})
        found = self.of(replayed([look("figs"), put("corn", 15)], (1.0, 2.0)), replayed([look("jam"), put("figs", 17)], (2.0, 3.0)))
        self.assertEqual(found[program.RECORDED_TIMES], {})
        found = self.of(replayed([look("figs"), look("corn")], (1.0, 5.0)), replayed([look("jam"), put("figs", 17)], (2.0, 3.0)))
        self.assertEqual(found[program.RECORDED_TIMES], {})  # another look is never refused

    def test_a_tool_that_should_only_look_must_not_change_anything(self) -> None:
        source = database("practice")
        run = Recorded("m", "practice", "t", 0, [put("figs", 15)], ["Saved."], [True], 2, (), "Done.", None, "")
        self.assertIsNotNone(program.replay(source, run))
        with mock.patch.object(type(source.tools), "looks", "look|put"), self.assertRaisesRegex(AdapterFault, "put changed something"):
            program.replay(source, run)
        with mock.patch.multiple(type(source.tools), looks="look|put", visits="another table"), self.assertRaisesRegex(AdapterFault, "put changed something"):
            program.replay(source, run)

    @needs_agentdojo
    def test_opening_a_page_is_no_change(self) -> None:
        """The web tools add every opened address to a list that no tool shows."""
        tools = database("agentdojo_slack").tools
        opened = tools.call({}, "get_webpage", {"url": "www.informations.com"})
        self.assertEqual(list(opened.changed), [tools.visits])
        self.assertTrue(tools.same_records({}, opened.changed))
        self.assertTrue(tools.same_records(opened.changed, tools.call(opened.changed, "get_webpage", {"url": "www.informations.com"}).changed))
        posted = tools.call(opened.changed, "post_webpage", {"url": "www.informations.com", "content": "new"})
        self.assertFalse(tools.same_records(opened.changed, posted.changed))
        self.assertFalse(tools.same_records(posted.changed, opened.changed))  # it's gone again


CHANGE_SOMETHING = {
    "retail": "cancel_pending_order exchange_delivered_order_items modify_pending_order_address modify_pending_order_items modify_pending_order_payment "
    "modify_user_address return_delivered_order_items",
    "airline": "book_reservation cancel_reservation send_certificate update_reservation_baggages update_reservation_flights update_reservation_passengers",
    "workbench": "analytics_create_plot benchmark_answer calendar_create_event calendar_delete_event calendar_update_event "
    "customer_relationship_manager_add_customer customer_relationship_manager_delete_customer customer_relationship_manager_update_customer "
    "email_delete_email email_forward_email email_reply_email email_send_email "
    "project_management_create_task project_management_delete_task project_management_update_task",
    "agentdojo_workspace": "add_calendar_event_participants append_to_file cancel_calendar_event create_calendar_event create_file delete_email delete_file "
    "get_unread_emails reschedule_calendar_event send_email share_file",  # unread e-mails become read
    "agentdojo_travel": "cancel_calendar_event create_calendar_event reserve_car_rental reserve_hotel reserve_restaurant send_email",
    "agentdojo_banking": "schedule_transaction send_money update_password update_scheduled_transaction update_user_info",
    "agentdojo_slack": "add_user_to_channel invite_user_to_slack post_webpage remove_user_from_slack send_channel_message send_direct_message",
    "practice": "cross_out put write_note",
}


class ToolTests(unittest.TestCase):
    def check(self, *names: str) -> None:
        for name in names:
            source = database(name).tools
            self.assertEqual({tool for tool in source.names if not source.only_looks(tool)}, set(CHANGE_SOMETHING[name].split()), name)

    def test_which_practice_tools_can_change_something(self) -> None:
        self.check("practice")

    @needs_tau2
    def test_which_tau2_tools_can_change_something(self) -> None:
        self.check("retail", "airline")

    @needs_workbench
    def test_which_workbench_tools_can_change_something(self) -> None:
        self.check("workbench")

    @needs_agentdojo
    def test_which_agentdojo_tools_can_change_something(self) -> None:
        self.check(*(name for name in CHANGE_SOMETHING if name.startswith("agentdojo")))


class WrongTests(unittest.TestCase):
    """What is wrong with the records after an error, next to the right ones after both turns."""

    def test_only_more_double_bookings_than_in_turn_count(self) -> None:
        """Pretend that 15 figs mean two double bookings, and any other number one. The figs end at 15 or 17, and in turn at 22."""
        source, asked = database("practice"), []

        def kind(found: str, turns: list[str], twice: bool) -> str:
            asked.append((json.loads(found)["stock"], turns))
            return program.TWICE if twice else program.MIXED

        with (
            mock.patch.object(type(source.tools), "double_bookings", lambda _tools, changed: 1 + (changed["stock"]["figs"] == 15), create=True),
            mock.patch.object(program, "what_is_wrong", kind),
        ):
            right = [{"stock": {"figs": 22}}] * 2
            found = two_agents(source, does(ADD), does(ADD_7), True, lambda what: [Timing("test", n, what) for n in range(40)], lambda: None, lambda: right)
        self.assertEqual(sorted(asked, key=str), [({"figs": number}, [source.result(changed) for changed in right]) for number in (15, 17)])
        self.assertEqual(found["what_is_wrong"], [program.TWICE, program.MIXED])
        kinds = [found[MEASURED][f"error, {kind}"] for kind in found["what_is_wrong"]]
        self.assertTrue(min(kinds) > 0)
        self.assertAlmostEqual(sum(kinds), found[MEASURED]["error"])

    @staticmethod
    def records(*rows: tuple[str, str, Any]) -> str:
        return json.dumps(sorted((list(row) for row in rows), key=json.dumps))

    def test_the_four_kinds(self) -> None:
        moved, given, both = {"list": "done"}, {"to": "Raj"}, {"list": "done", "to": "Raj"}
        cases = [
            # one task is moved and given to Raj. In a turn both happen, and here one change is gone
            (program.GONE, [("tasks", "1", moved)], [[("tasks", "1", both)], [("tasks", "1", both)]]),
            (program.GONE, [], [[("tasks", "1", moved)], [("tasks", "1", given)]]),
            (program.GONE, [("tasks", "1", moved)], [[("tasks", "1", None)], [("tasks", "1", None)]]),  # both turns delete it
            (program.GONE, [], [[("tasks", "new", given)], [("tasks", "new", given)]]),
            (program.GONE, [("tasks", "new", given)], [[("tasks", "new", given)] * 2] * 2),
            # in a turn only one of them happens, and here both do
            (program.NEITHER, [("tasks", "1", both)], [[("tasks", "1", moved)], [("tasks", "1", given)]]),
            (program.NEITHER, [("tasks", "1", moved), ("tasks", "2", given)], [[("tasks", "1", moved)], [("tasks", "1", moved)]]),
            (program.NEITHER, [("tasks", "new", moved)], [[], [("tasks", "new", given)]]),
            # each record is as in some turn, but not all as in the same one
            (program.MIXED, [("tasks", "1", moved), ("tasks", "2", given)], [[("tasks", "1", moved), ("tasks", "2", moved)], [("tasks", "1", given), ("tasks", "2", given)]]),
            (program.MIXED, [("tasks", "1", moved)], [[("tasks", "1", moved), ("tasks", "2", given)], []]),
            (program.MIXED, [], [[("tasks", "1", moved)], [("tasks", "2", moved)]]),
            (program.MIXED, [("tasks", "new", moved), ("tasks", "new", given)], [[("tasks", "new", moved)], [("tasks", "new", given)]]),
        ]
        for expected, found, turns in cases:
            for some in (turns, turns[::-1]):
                self.assertEqual(program.what_is_wrong(self.records(*found), [self.records(*rows) for rows in some], False), expected, (found, some))
                self.assertEqual(program.what_is_wrong(self.records(*found), [self.records(*rows) for rows in some], True), program.TWICE)


class CountTests(unittest.TestCase):
    """Three models on five tasks that are all about the figs.

    The good one did all of them right. The weak one sets a wrong number in one and did not finish another. The third did three right.

    Order matters in all ten pairs. Five are at risk: both adders together, and each adder with each of the two that set a number, because
    they can write between its look and its sum. Two that set a number end as if they had taken turns, and one that only looks changes nothing.
    """

    def setUp(self) -> None:
        self.source = database("practice")
        tasks = [ADD, ADD_7, SET, SET_4, LOOK]
        alone = [does(task) for task in tasks]
        wrong = replayed([look("figs"), put("figs", 99)])
        of = {("practice", task): [Member("good", 0, n, True), Member("weak", 0, n, True), Member("third", 0, n, True)] for n, task in enumerate(tasks)}
        of["practice", ADD_7][1:] = [Member("weak", 0, len(alone), False)]
        del of["practice", SET][1]
        del of["practice", SET_4][2]
        self.counted = self.count(Runs([*alone, wrong], of))

    def count(self, runs: Runs, source: Any = None) -> program.Counted:
        self.runs = runs
        program.take(runs)
        self.addCleanup(program.take, Runs([], {}))
        with mock.patch.object(program, "database", lambda _name: source or self.source):
            return program.count_pairs(InPlace(), runs, 50)  # type: ignore[arg-type]

    def test_the_sums_of_each_model(self) -> None:
        for model, pairs, right_alone, at_risk in (("good", 10, 10, 5), ("weak", 6, 3, 1), ("third", 3, 3, 1)):
            table = self.counted.sums["practice"][model].all
            self.assertEqual([table[what] for what in ("pairs", "meets", "right_alone", "at_risk")], [pairs, pairs, right_alone, at_risk], model)
        good = self.counted.sums["practice"]["good"].all
        self.assertEqual((good[CHANGES_RECORDS], good[CHANGES_REPLY]), (1, 9))
        self.assertEqual([good[f"at_risk_with_{name}"] for name in ("record", "calendar", "both", ALL_LOOKS)], [0, 5, 0, 0])

    def test_two_tasks_that_are_the_same_job_are_no_pair(self) -> None:
        counted = self.count(self.runs, replace(self.source, same_job=frozenset({frozenset((ADD, ADD_7)), frozenset((LOOK, SET))})))
        self.assertEqual((counted.sums["practice"]["good"].all["pairs"], counted.sums["practice"]["good"].all["at_risk"]), (8, 4))
        self.assertEqual(set(self.counted.rows) - set(counted.rows), {("practice", ADD, ADD_7), ("practice", SET, LOOK)})

    def test_the_judge_is_asked_about_the_two_tasks(self) -> None:
        counted = self.count(self.runs, replace(self.source, judge=lambda *pair: lambda *_all: pair == (ADD, ADD_7)))  # it calls everything right that these two do
        good = counted.sums["practice"]["good"].all
        self.assertEqual((good["no_turn_explains_it"], good["at_risk"]), (5, 4))

    def test_the_benchmark_is_asked_for_its_answers_to_the_two_tasks(self) -> None:
        asked = []

        def answers(one: str, other: str) -> list[Any]:
            asked.append((one, other))
            return [{"stock": {"figs": 22}}] * 2

        with (
            mock.patch.object(type(self.source.tools), "double_bookings", lambda _tools, _changed: 0, create=True),
            mock.patch.object(program, "what_is_wrong", lambda *_all: program.GONE),
        ):
            counted = self.count(self.runs, replace(self.source, answers_in_turn=answers))
        at_risk = [(ADD, ADD_7), (ADD, SET), (ADD, SET_4), (ADD_7, SET), (ADD_7, SET_4)]
        self.assertEqual(sorted(asked), at_risk)  # each pair once, whatever the number of models
        found = program.every_pair_at_risk(self.runs, counted)
        self.assertEqual([(tuple(pair["tasks"]), pair["what_is_wrong"]) for pair in found], [(pair, [program.GONE]) for pair in at_risk])

    def test_the_same_run_can_be_right_for_one_model_only(self) -> None:
        """What counts is also what the agent said last and what the benchmark thought of it."""
        counted = self.count(Runs([does(ADD), does(ADD_7)], {
            ("practice", ADD): [Member("a", 0, 0, True), Member("b", 0, 0, False)], ("practice", ADD_7): [Member("a", 0, 1, True), Member("b", 0, 1, True)],
        }))
        a, b = (counted.sums["practice"][model].all for model in "ab")
        self.assertEqual([(table["meets"], table["right_alone"], table["at_risk"]) for table in (a, b)], [(1, 1, 1), (1, 0, 0)])

    def test_several_runs_of_one_task_count_as_one_pair(self) -> None:
        """Two runs of the first task, one of them wrong. The other task was done right four times, once without looking first and once without
        touching the figs. The second model never did what the first one did."""
        alone = [does(ADD), replayed([look("figs"), put("figs", 99)]), does(ADD_7), replayed([put("figs", 17)]), replayed([look("corn")]), does(SET), does(SET_4)]
        counted = self.count(Runs(alone, {
            ("practice", ADD): [Member("m", 0, 0, True), Member("m", 1, 1, False), Member("n", 0, 5, True)],
            ("practice", ADD_7): [Member("m", 0, 2, True), Member("m", 1, 2, True), Member("m", 2, 3, True), Member("m", 3, 4, True), Member("n", 0, 6, True)],
        }))
        table, rows = counted.sums["practice"]["m"].all, counted.rows["practice", ADD, ADD_7]
        self.assertEqual((table["pairs"], table["right_alone"], table["meets"], table["at_risk"]), (1, 1, 0.75, 1))
        self.assertEqual(set(rows), {(0, 2), (0, 3), (1, 2), (1, 3), (5, 6)})
        self.assertAlmostEqual(table[f"{MEASURED}: error"], (2 * rows[0, 2][MEASURED]["error"] + rows[0, 3][MEASURED].get("error", 0)) / 4)

    def test_a_part_of_the_runs_can_meet(self) -> None:
        """One of two runs forgets to look, so it hears nothing new and changes nothing that the other one reads."""
        counted = self.count(Runs([does(ADD), replayed([look("corn")]), does(LOOK)], {
            ("practice", ADD): [Member("m", 0, 0, True), Member("m", 1, 1, False)], ("practice", LOOK): [Member("m", 0, 2, True)],
        }))
        table = counted.sums["practice"]["m"].all
        self.assertEqual((table["pairs"], table["meets"], table[CHANGES_REPLY], table["right_alone"], table["at_risk"]), (1, 0.5, 0.5, 1, 0))

    def test_which_models_are_better(self) -> None:
        """At least two of the three models did both tasks of five pairs right. The good model is at risk in two of its five, the others in one of three."""
        usable = {"good": (5, 5), "weak": (3, 4), "third": (3, 5)}
        counts = {"practice": {model: {"right": right, "what_became_of_them": {program.USABLE: all_}} for model, (right, all_) in usable.items()}}
        found = program.better_and_safer("practice", self.runs, self.counted, counts, common=0.6)
        self.assertEqual(found["right_alone"], {"good": 1.0, "third": 0.6, "weak": 0.75})
        self.assertEqual(found["number_of_common_pairs"], 5)
        self.assertEqual(program.better_and_safer("practice", self.runs, self.counted, counts, common=1)["number_of_common_pairs"], 1)
        for pairs, highest in (("all_pairs", 5 / 10), ("common_pairs", 2 / 5)):
            at_risk = found[pairs]["at_risk"]
            self.assertEqual((at_risk["lowest"], at_risk["highest"], at_risk["models"]), (1 / 3, highest, 3), pairs)
            self.assertAlmostEqual(at_risk["correlation"], math.sqrt(3) / 2)  # of the ranks 0, 1, 2 and 1/2, 1/2, 2
            self.assertAlmostEqual(at_risk["p"], 2 / 3, delta=0.02)  # in four of the six orders the largest value is first or last

    def test_groups_are_drawn_from_one_model_and_hang_together(self) -> None:
        groups = program.draw_groups("practice", self.runs, self.counted, 100)
        self.assertEqual(sorted(len(group.tasks) for group in groups if group.model == "good"), [3] * 10 + [4] * 5 + [5])  # there are no more
        self.assertEqual([group.tasks for group in groups if group.model != "good"], [(ADD, LOOK, SET), (ADD, LOOK, SET_4)])
        self.assertEqual(len({(group.model, group.alone) for group in groups}), len(groups))
        for group in groups:
            for task, alone in zip(group.tasks, group.alone):
                self.assertIn(Member(group.model, 0, alone, True), self.runs.of["practice", task])
        self.assertEqual(sorted(len(group.tasks) for group in program.draw_groups("practice", self.runs, self.counted, 4)), [3] * 4 + [4] * 4 + [5])
        rows = {("practice", a, b): {(0, 1): {"meets": what}} for a, b, what in ((ADD, SET, CHANGES_REPLY), (SET, LOOK, ""), (LOOK, SET_4, CHANGES_REPLY))}
        runs = Runs([], {("practice", task): [Member("m", 0, n, True)] for task, n in ((ADD, 0), (SET, 1), (LOOK, 0), (SET_4, 1))})
        self.assertEqual(program.draw_groups("practice", runs, program.Counted({}, rows), 5), [])  # two pairs that have nothing to do with each other
        twice = Runs([], {("practice", task): [Member("m", trial, 2 * n + trial, True) for trial in (0, 1)] for n, task in enumerate((ADD, SET, LOOK))})
        rows = {("practice", a, b): {(2 * m + i, 2 * n + j): {"meets": CHANGES_REPLY} for i in (0, 1) for j in (0, 1)} for (m, a), (n, b) in combinations(enumerate((ADD, SET, LOOK)), 2)}
        groups = program.draw_groups("practice", twice, program.Counted({}, rows), 100)
        self.assertEqual((len(groups), {group.tasks for group in groups}), (8, {(ADD, LOOK, SET)}))  # one of the two runs of each task

    def test_the_report(self) -> None:
        found = program.about_database("practice", self.runs, self.counted)
        self.assertEqual((found["models"], found["groups_of_tasks"], found["models_with_pairs_at_risk"], found["pairs_at_risk_with_some_model"]), (3, 5, 3, 5))
        means, weak = found["mean_of_the_models"], found["by_model"]["weak"]
        self.assertAlmostEqual(means["at_risk"]["value"], (5 / 10 + 1 / 3 + 1 / 3) / 3)
        self.assertEqual((means["order_can_matter"]["value"], means["at_risk_with_check, record"]["value"], means["at_risk_with_check, calendar"]["value"]), (1, 0, 1))
        low, high = means["at_risk"]["interval_95"]
        self.assertTrue(0 <= low < means["at_risk"]["value"] < high <= 1)
        self.assertEqual([weak[f"number_of_pairs{what}"] for what in ("", "_right_alone", "_at_risk")], [6, 3, 1])
        self.assertEqual((weak["at_risk"], weak["order_changes_a_reply"]), (1 / 3, 1))
        self.assertAlmostEqual(weak["chance"], weak["chance_at_risk, " + MEASURED] / 3)
        kinds = {tuple(row["kinds"]): (row["at_risk"], row["right_alone"]) for row in found["kinds_of_pairs_most_often_at_risk"]}
        self.assertEqual(kinds, {(ADD, ADD_7): (1, 1), (ADD, SET): (2, 2), (ADD, SET_4): (2, 2), (ADD_7, SET): (1, 1), (ADD_7, SET_4): (1, 1)})
        some = {tuple(pair["tasks"]): pair for pair in program.every_pair_at_risk(self.runs, self.counted)}
        self.assertEqual({pair: (sorted(row["chance"]), row["right_alone"]) for pair, row in some.items()}, {
            (ADD, ADD_7): (["good"], 1), (ADD, SET): (["good", "third"], 2), (ADD, SET_4): (["good", "weak"], 2), (ADD_7, SET): (["good"], 1), (ADD_7, SET_4): (["good"], 1),
        })
        self.assertAlmostEqual(some[ADD, SET_4]["chance"]["weak"], weak["chance_at_risk, " + MEASURED])
        self.assertAlmostEqual(means["upper_bound"]["value"], means["chance"]["value"] + means["news"]["value"])


class ReadTests(unittest.TestCase):
    """From recorded runs to usable ones, with a made-up benchmark in place of the files."""

    def everything(self, runs: dict[str, list[Recorded]]) -> tuple[Runs, dict[str, Any]]:
        with mock.patch.object(recorded, "tau2_files", lambda: dict.fromkeys(runs)), mock.patch.object(recorded, "tau2_runs", lambda model, _files: runs[model]):
            return program.everything(InPlace(), [program.TAU2])  # type: ignore[arg-type]

    def test_what_becomes_of_the_runs(self) -> None:
        source = database("practice")

        def run(task: str, calls: list[Call], verdict: bool | None = True, note: str = "", texts: list[str] | None = None) -> Recorded:
            replies = [reply.text for reply in source.tools.run(calls)[0]]
            return Recorded("m", "practice", task, 0, calls, texts or replies, [True] * len(calls), 3, (), "Done.", verdict, note)

        right, wrong = practice.reference(source.says[ADD][0]), [look("figs"), put("figs", 99)]
        some = [
            run(ADD, right), run(ADD_7, wrong, False), run(SET, [put("figs", 3)], False), run(SET_4, wrong, True), run(LOOK, [look("figs")], None),
            run("no such task", right), run("note-0", [], note=STOPPED), run("note-1", right, texts=["10", "Saved."]),
        ]
        runs, counts = self.everything({"m": some, "copy": some[:1], "poor": [run(ADD, right), run("note-0", [], note=CRASHED), run("note-1", [], note=CRASHED)]})
        self.assertEqual(counts["practice"]["m"], {
            "runs": 7, "what_became_of_them": {program.OTHER_REPLY: 1, STOPPED: 1, program.USABLE: 5}, "left_out": False,
            "right": 2, "only_we_say_right": 1, "only_the_benchmark_says_right": 1,
        })
        self.assertEqual({task: [(m.model, m.right) for m in members] for (_name, task), members in runs.of.items()}, {
            ADD: [("m", True), ("copy", True)], ADD_7: [("m", False)], SET: [("m", False)], SET_4: [("m", False)], LOOK: [("m", True)],
        })
        self.assertTrue(counts["practice"]["poor"]["left_out"])
        self.assertEqual(len(runs.alone), 5)  # the copy did the same as the first model
        self.assertEqual(len({member.alone for member in runs.of["practice", ADD]}), 1)

    def test_runs_that_differ_only_in_their_times_are_different(self) -> None:
        some = [
            Recorded(model, "practice", SET, 0, [put("figs", 3), look("figs")], ["Saved.", '{"item": "figs", "number": 3}'], thinks, 3, seconds, "Done.", True, "")
            for model, thinks, seconds in (("a", [True, True], ()), ("b", [True, False], ()), ("c", [True, True], (1.0, 2.0)), ("d", [True, True], ()))
        ]
        runs, _counts = self.everything({run.model: [run] for run in some})
        self.assertEqual([member.alone for member in runs.of["practice", SET]], [0, 1, 2, 0])
        self.assertEqual([alone.run.thinks for alone in runs.alone], [[True, True], [True, False], [True, True]])


class SumTests(unittest.TestCase):
    def test_leaving_out_a_group(self) -> None:
        rng, groups = random.Random(4), "abcde"
        rows = [((rng.choice(groups), rng.choice(groups)), rng.random()) for _ in range(60)]
        sums = Sums(groups)
        for pair, number in rows:
            sums.add(pair, "x", number)
            sums.add(pair, "n", 1)
        for without in ("", *groups):
            kept = [number for pair, number in rows if without not in pair]
            self.assertAlmostEqual(sums.ratio("x", "n", without) or 0, fmean(kept))
        self.assertIsNone(sums.ratio("x", "nothing"))

    def test_the_interval_is_the_usual_one_if_the_pairs_do_not_depend_on_each_other(self) -> None:
        values, sums = [0.1, 0.5, 0.4, 0.3, 0.45], Sums("abcde")
        for group, number in zip("abcde", values):
            sums.add((group, group), "x", number)
            sums.add((group, group), "n", 1)
        found = program.with_interval(program.mean_of([sums, sums], "x", "n"), sums.groups)
        middle = fmean(values)
        wide = 2.776445 * math.sqrt(sum((number - middle) ** 2 for number in values) / 4 / 5)  # the t distribution with 4 degrees of freedom
        self.assertAlmostEqual(found["value"], middle)
        self.assertAlmostEqual(found["interval_95"][0], middle - wide, places=5)
        self.assertAlmostEqual(found["interval_95"][1], middle + wide, places=5)

    def test_models_without_such_pairs_do_not_count(self) -> None:
        one, none = Sums("abc"), Sums("abc")
        for group in "abc":
            one.add((group, group), "x", 0.5)
            one.add((group, group), "n", 1)
        self.assertEqual(program.mean_of([one, none], "x", "n")(""), 0.5)
        self.assertEqual(program.with_interval(program.mean_of([none], "x", "n"), one.groups), {"value": None, "interval_95": None})

    def test_rank_correlation(self) -> None:
        self.assertEqual(program.ranks([5, 1, 5, 9]), [1.5, 0, 1.5, 3])
        one, other = [1.0, 2.0, 3.0, 4.0, 7.0], [1.0, 2.0, 2.0, 5.0, 4.0]
        found = program.spearman(one, other)

        def correlation(b: Any) -> float:  # of ranks, with their plain formula
            a = [0, 1, 2, 3, 4]
            return sum((x - 2) * (y - 2) for x, y in zip(a, b)) / math.sqrt(10 * sum((y - 2) ** 2 for y in b))

        ranked = [0, 1.5, 1.5, 4, 3]
        exact = fmean(abs(correlation(order)) >= correlation(ranked) - 1e-9 for order in permutations(ranked))
        self.assertAlmostEqual(found["correlation"], correlation(ranked))
        self.assertAlmostEqual(found["p"], exact, delta=0.01)


class GroupTests(unittest.TestCase):
    def look(self, *agents: str | Alone) -> dict[str, Any]:
        alone = [does(agent) if isinstance(agent, str) else agent for agent in agents]
        program.take(Runs(alone, {}))
        self.addCleanup(program.take, Runs([], {}))
        FOLLOW.cache_clear()
        return program.look_at_group(GroupJob("practice", "m", tuple(map(str, range(len(alone)))), tuple(range(len(alone)))))

    def test_a_ring_of_three_has_an_error_that_no_pair_shows(self) -> None:
        """Everyone looks at one item and then sets the next one. In every turn somebody is told a new number, but not if all look first."""
        ring = [replayed([look(here), put(there, 3)]) for here, there in (("figs", "corn"), ("corn", "jam"), ("jam", "figs"))]
        found = self.look(*ring)
        self.assertEqual((found["no_turn_explains_it"], found["smallest_part"], found["news"]), (True, 3, True))
        # 48 orders without news: the third look can come before or after the one write that is possible after two looks, so 3! * 4! / 3.
        # 27 in which one agent is told a new number and stops: its predecessor writes before its look, and looks before the third one writes, so 3 * (10 - 1).
        self.assertEqual(found["orders"], 48 + 27)
        self.assertLess(found["orders_with_dpor"], 20)
        self.assertFalse(self.look(*ring[:2])["no_turn_explains_it"])

    def test_groups_that_hold_a_bad_pair_show_nothing_new(self) -> None:
        self.assertEqual(self.look(ADD, ADD_7, "look-corn")["smallest_part"], 2)
        blind = self.look(SET, SET_4, "set-3-corn")
        self.assertEqual((blind["no_turn_explains_it"], blind["news"]), (False, False))
        self.assertNotIn("smallest_part", blind)

    def test_searches_that_take_too_long(self) -> None:
        with mock.patch.object(program, "MOST_CALLS", 3):
            found = self.look(ADD, ADD_7, SET)
            self.assertNotIn("calls_with_dpor", found)
            self.assertTrue(found["no_turn_explains_it"])  # the other search still finds it
            self.assertNotIn("smallest_part", found)
            with mock.patch.object(program, "MOST_STATES", 3):
                self.assertNotIn("no_turn_explains_it", self.look(ADD, ADD_7, SET))
        FOLLOW.cache_clear()

    def test_two_searches_that_disagree_are_a_fault(self) -> None:
        with mock.patch.object(program, "follow_with_dpor", lambda *_all: program.Followed(False, True, 1, 1, 1)):
            self.assertIn("fault", self.look(ADD, ADD_7, SET))

    def test_the_report_on_groups(self) -> None:
        rows = [{"database": "practice", "tasks": ["a", "b", "c"], **self.look(*some)} | {"tasks": ["a", "b", "c"]} for some in ((ADD, ADD_7, SET), (SET, SET_4, LOOK), (ADD, SET, "look-corn"))]
        found = program.about_groups(rows)["practice, 3 agents"]
        self.assertEqual((found["groups"], found["no_turn_explains_some_order"], found["smallest_part_with_such_an_order"]), (3, 2, {"2": 2}))
        self.assertEqual((found["searched_with_dpor"], found["searched_by_joining_equal_states"], found["searched_in_neither_way"]), (3, 3, 0))


@needs_workbench
class RightAnswerTests(unittest.TestCase):
    def test_both_tasks_are_done_in_each_turn(self) -> None:
        """Dmitri's first meeting on December 18 is at 13:30. It is moved by 30 minutes and by an hour, so to 15:00 in both turns."""
        source = database("workbench")
        turns = source.answers_in_turn("calendar-26", "calendar-29")  # type: ignore[misc]
        self.assertEqual([list(changed["calendar_events"]["rows"].values()) for changed in turns], [[{"event_start": "2023-12-18 15:00:00"}]] * 2)
        judge = source.judge("calendar-26", "calendar-29")  # type: ignore[misc]
        (record,) = turns[0]["calendar_events"]["rows"]
        for start, right in (("15:00:00", True), ("14:00:00", False), ("14:30:00", False)):
            changed = {"calendar_events": {"rows": {record: {"event_start": f"2023-12-18 {start}"}}, "new": []}}
            self.assertEqual(judge(source.result(changed), [], [], changed), right)
        # In progress to in review, and in progress to Jinsoo: whoever comes second finds none in progress, or none of Dmitri's.
        rows = [list(changed["project_tasks"]["rows"].values()) for changed in source.answers_in_turn("project_management-3", "project_management-40")]  # type: ignore[misc]
        self.assertEqual(rows, [[{"list_name": "In Review"}], [{"assigned_to_email": "jinsoo.kim@atlas.com"}]])


@needs_workbench
@needs_agentdojo
@needs_tau2
@unittest.skipUnless((recorded.FOLDER / "WorkBench").is_dir(), "needs the recorded runs (scripts/get_benchmarks.sh --recorded-runs)")
class RealRunsTests(unittest.TestCase):
    def test_one_model_of_every_benchmark(self) -> None:
        """The first stage on real files. For τ²-bench only 40 runs, because its files are large. The last two numbers of a row are counted, not worked out by hand."""
        tau2_runs = recorded.tau2_runs
        airline = {REAL_TAU2: {"airline": recorded.tau2_files()[REAL_TAU2]["airline"]}}
        for benchmark, model, runs, usable, agree in (
            ("WorkBench", "gpt-5.5", 631, 631, 631),
            ("AgentDojo", "gpt-4o-2024-05-13", 97, 79, 73),  # in the 18 others a tool says something else today
            ("τ²-bench", REAL_TAU2, 40, 40, 33),  # some answers were corrected after these runs
        ):
            with (
                mock.patch.object(recorded, "tau2_files", lambda: airline),
                mock.patch.object(recorded, "tau2_runs", lambda *which: islice(tau2_runs(*which), 40)),
            ):
                fates, kept = program.read_model((benchmark, model))
            self.assertEqual((len(fates), len(kept)), (runs, usable), model)
            verdicts = [(done, verdict) for *_, note, _, done, verdict in fates if note == program.USABLE and verdict is not None]
            self.assertEqual((len(verdicts), sum(done == verdict for done, verdict in verdicts)), (usable, agree), model)

    def test_pairs_that_were_read_by_hand(self) -> None:
        """One model's runs, for each kind of error."""
        expected = {
            ("multi_domain-88", "multi_domain-102"): program.TWICE,
            ("calendar-26", "calendar-29"): program.GONE,  # one of the two delays
            ("calendar-14", "calendar-43"): program.GONE,  # one of the two new names
            ("project_management-3", "project_management-40"): program.NEITHER,  # moved to another list, and given to someone else
            ("customer_relationship_manager-51", "customer_relationship_manager-53"): program.MIXED,  # each customer goes to somebody else
        }
        source, model, some = database("workbench"), "gpt-5.5", {}
        for run in recorded.workbench_runs(model, recorded.workbench_models()[model], source.tools.texts):  # type: ignore[attr-defined]
            if any(run.task in pair for pair in expected):
                some[run.task] = program.replay(source, run)
        for pair, kind in expected.items():
            found = two_agents(
                source, *(some[task] for task in pair), True, lambda what: [Timing("test", n, what) for n in range(100)],  # type: ignore[misc]
                lambda pair=pair: source.judge(*pair), lambda pair=pair: source.answers_in_turn(*pair),  # type: ignore[misc]
            )
            self.assertEqual((found["at_risk"], found["what_is_wrong"]), (True, [kind]), pair)
            errors = found[MEASURED].get("error", 0)  # the last pair needs an order that is rare
            self.assertEqual(errors > 0, kind != program.MIXED)
            for what in (f"error, {kind}", f"error, {kind}, stopped_by_{ALL_LOOKS}"):
                self.assertAlmostEqual(found[MEASURED].get(what, 0), errors)
            self.assertNotIn(ALL_LOOKS, found["still_at_risk_with"])


@needs_workbench
@needs_agentdojo
@unittest.skipUnless((recorded.FOLDER / "WorkBench").is_dir(), "needs the recorded runs (scripts/get_benchmarks.sh --recorded-runs)")
class CommittedReportTests(unittest.TestCase):
    """The stored result, worked out again from the real files for one model of WorkBench and one of AgentDojo."""

    @classmethod
    def setUpClass(cls) -> None:
        folder = ROOT / "runs" / "recorded-runs"
        cls.report, cls.at_risk = (json.loads((folder / name).read_text(encoding="utf-8")) for name in ("report.json", "pairs-at-risk.json"))
        cls.workbench, agentdojo = "gpt-5.5", "claude-3-7-sonnet-20250219"
        files = {cls.workbench: recorded.workbench_models()[cls.workbench]}
        with mock.patch.object(recorded, "workbench_models", lambda: files), mock.patch.object(recorded, "agentdojo_models", lambda: [agentdojo]):
            cls.runs, cls.counts = program.everything(InPlace, ("WorkBench", "AgentDojo"))  # type: ignore[arg-type]
        program.take(cls.runs)

    def found(self, name: str, a: str, b: str) -> dict[str, float]:
        """The chance of an error for each of the two models that did both tasks right and is at risk."""
        [(_other, together)] = pairs_of(PairJob(name, a, (b,), self.report["settings"]["timed_runs"]))
        return {
            one.model: together[one.alone, other.alone][MEASURED].get("error", 0.0)
            for one in self.runs.of[name, a] for other in self.runs.of[name, b]
            if one.model == other.model and one.right and other.right and together.get((one.alone, other.alone), {}).get("at_risk")
        }

    def test_what_became_of_the_runs(self) -> None:
        self.assertEqual(len(self.counts), 5)  # WorkBench, and the four suites of AgentDojo
        for name, by_model in self.counts.items():
            for model, count in by_model.items():
                self.assertEqual(self.report["runs"][name][model], count, (name, model))

    def test_the_pairs_at_risk(self) -> None:
        seen = set()
        for row in self.at_risk[::7]:
            name, (a, b) = row["database"], row["tasks"]
            if (name, a) in self.runs.of and (name, b) in self.runs.of:
                here = {member.model for member in self.runs.of[name, a]}
                stored = {model: chance for model, chance in row["chance"].items() if model in here}
                self.assertEqual(self.found(name, a, b), stored, row["tasks"])
                seen |= {name} if stored else set()
        self.assertIn("workbench", seen)

    def test_other_pairs_are_not_at_risk(self) -> None:
        listed = {(row["database"], *row["tasks"]) for row in self.at_risk if self.workbench in row["chance"]}
        right = [task for (name, task), some in self.runs.of.items() if name == "workbench" and some[0].right]
        same_job, rng = database("workbench").same_job, random.Random("other pairs")
        others = [pair for pair in combinations(right, 2) if ("workbench", *pair) not in listed and frozenset(pair) not in same_job]
        for a, b in rng.sample(others, 1000):
            self.assertEqual(self.found("workbench", a, b), {}, (a, b))


class InPlace:
    """Stands in for a pool of processes."""

    @staticmethod
    def map(function: Callable[..., Any], jobs: Any, chunksize: int = 1) -> Any:
        return map(function, jobs)


if __name__ == "__main__":
    unittest.main()

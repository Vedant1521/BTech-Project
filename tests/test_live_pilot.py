"""Iteration 16: live agents on WorkBench's own tools, tested with stand-in models that send nothing."""
from __future__ import annotations

import importlib
import io
import json
import random
import sys
import tempfile
import threading
import time
import unittest
from collections.abc import Callable
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
for folder in ("src", "scripts", "tests"):
    if str(REPO_ROOT / folder) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / folder))

from live_agents.k1 import Limits, ReplyLog
from live_agents.task_agent import MOST_REPLIES, OneReplyPerSet, TaskAgent
from test_original_tools import HAS_WORKBENCH, RECORDS, WORKBENCH_ROOT, needs_workbench

if HAS_WORKBENCH:
    import read_live_pair as reader
    import report_shown_changes as shown_changes
    import run_live_pilot as pilot
    from measure_original_tasks import FIXED, LOOKS_FIRST, EveryOrder, agents_of
    from workflow_specs import original_workbench
    from workflow_specs.original_tools import ANSWER
    from workflow_specs.original_workbench import workbench

ADD = {"name": "add", "description": "Add one.", "inputSchema": {"type": "object", "properties": {"to": {"type": "string"}}}}
Calls = list[tuple[str, Any]]


def said(calls: Calls = (), **fields: Any) -> dict[str, Any]:
    """A reply of a model. Arguments that are a text are sent as they are."""
    message: dict[str, Any] = {"role": "assistant", "content": fields.pop("content", None)}
    if calls:
        message["tool_calls"] = [
            {"id": f"x{n}", "type": "function", "function": {"name": name, "arguments": a if isinstance(a, str) else json.dumps(a)}}
            for n, (name, a) in enumerate(calls)
        ]
    return {"message": message, "finish_reason": "stop", **fields}


def stand_in(answer: Callable[[list[dict[str, Any]]], dict[str, Any]], folder: str) -> OneReplyPerSet:
    """A model whose replies come from `answer(messages)`."""

    def respond(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        usage = {"prompt_tokens": 1, "completion_tokens": 1}
        return httpx.Response(200, json={"model": body["model"], "choices": [answer(body["messages"])], "usage": usage})

    client = httpx.Client(base_url="https://stand-in.invalid/v1", transport=httpx.MockTransport(respond))
    return OneReplyPerSet(ReplyLog(Path(folder) / "replies.jsonl"), "stand-in", {"max_tokens": 100}, client=client, limits=Limits(0, 10_000, 0, 0))


class AgentTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.seen = folder.name, []

    def agent(self, *replies: dict[str, Any]) -> TaskAgent:
        """An agent whose model gives these replies one after the other, as often as it has answered before."""

        def answer(messages: list[dict[str, Any]]) -> dict[str, Any]:
            self.seen.append(messages)
            return replies[min(sum(m["role"] == "assistant" for m in messages), len(replies) - 1)]

        return TaskAgent(stand_in(answer, self.folder), 0, {"workflow": "test", "agent": "a"}, "Be brief.", "Add.", [ADD])

    def test_calls_of_one_reply_are_made_one_by_one(self) -> None:
        agent = self.agent(said([("add", {"to": "1"}), ("add", {"to": "2"})]), said([("add", {"to": "3"})]), said(content="Done."))
        steps = [agent.step(told) for told in ([], ["a"], ["a", "b"], ["a", "b", "c"])]
        self.assertEqual([(s.call and s.call[1]["to"], s.thinks) for s in steps], [("1", True), ("2", False), ("3", True), (None, False)])
        self.assertEqual((steps[-1].replies, steps[-1].note, len(agent.asked)), (3, "", 3))
        self.assertEqual([m["content"] for m in self.seen[-1] if m["role"] == "tool"], ["a", "b", "c"])
        self.assertEqual([m["tool_call_id"] for m in self.seen[-1] if m["role"] == "tool"], ["call_0_0", "call_0_1", "call_1_0"])
        self.assertEqual(self.seen[0], [{"role": "system", "content": "Be brief."}, {"role": "user", "content": "Add."}])

    def test_what_an_agent_is_told_decides_what_it_does(self) -> None:
        model = stand_in(lambda ms: said([("add", {"to": ms[-1]["content"]})]) if len(ms) < 6 else said(content="Done."), self.folder)
        agent = TaskAgent(model, 0, {"workflow": "test", "agent": "a"}, "Be brief.", "Add.", [ADD])
        self.assertEqual([agent.step(told).call[1]["to"] for told in (["x"], ["y"], [])], ["x", "y", "Add."])
        self.assertIsNone(agent.step(["x", "z"]).call)
        self.assertEqual(len(agent.asked), 4)

    def test_faulty_calls_run_no_tool(self) -> None:
        agent = self.agent(said([("add", "{broken"), ("remove", {}), ("add", ["1"]), ("add", {"to": "2"})]), said(content="Done."))
        self.assertEqual([agent.step([])[:2], agent.step(["a"])[:2]], [(("add", {}), True), (("add", {"to": "2"}), False)])
        self.assertIsNone(agent.step(["a", "b"]).call)
        told = [m["content"] for m in self.seen[-1] if m["role"] == "tool"]
        self.assertEqual(told, ["Error: the arguments are not valid JSON.", "Tool 'remove' not found. Available tools: add", "a", "b"])

    def test_how_an_agent_ends(self) -> None:
        for reply, note in (
            (said(content="Done."), ""), (said(), ""), (said(content="Do", finish_reason="length"), "unreadable"),
            (said(finish_reason="content_filter"), "unreadable"), ({"message": {}, "finish_reason": "stop"}, "unreadable"),
        ):
            with tempfile.TemporaryDirectory() as self.folder:
                self.assertEqual(self.agent(reply).step([])[::3], (None, note), reply)
        with tempfile.TemporaryDirectory() as self.folder:
            endless = self.agent(said([("add", {"to": "1"})]))
            self.assertIsNotNone(endless.step(["a"] * (MOST_REPLIES - 1)).call)
            self.assertEqual(endless.step(["a"] * MOST_REPLIES), (None, False, MOST_REPLIES, "stopped", 0.0))  # no reply came after the last tool reply

    def test_threads_that_need_the_same_reply_ask_once(self) -> None:
        asked = []

        def answer(messages: list[dict[str, Any]]) -> dict[str, Any]:
            asked.append(messages)
            time.sleep(0.05)
            return said(content=str(len(asked)))

        model, got = stand_in(answer, self.folder), []
        label = {"workflow": "test", "agent": "a", "position": 0}

        def ask(reply_set: int) -> None:
            got.append((reply_set, model.reply([{"role": "user", "content": "Hi"}], [], label, reply_set)["message"]["content"]))

        threads = [threading.Thread(target=ask, args=(n % 2,)) for n in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual((len(asked), len(set(got)), len(got)), (2, 2, 8))  # one reply per reply set
        again = OneReplyPerSet(ReplyLog(Path(self.folder) / "replies.jsonl"), "stand-in", {"max_tokens": 100})
        self.assertEqual({(n, again.reply([{"role": "user", "content": "Hi"}], [], label, n)["message"]["content"]) for n in (0, 1)}, set(got))


def first_free_time(shown: str) -> str:
    """The first half hour tomorrow without a meeting, among the meetings that are shown."""
    busy = []
    for meeting in json.loads(shown):
        hour, minute = map(int, meeting["event_start"][11:16].split(":"))
        busy.append((60 * hour + minute, 60 * hour + minute + int(meeting["duration"])))
    start = next(t for t in range(9 * 60, 18 * 60, 30) if all(t + 30 <= begin or end <= t for begin, end in busy))
    return f"2023-12-01 {start // 60:02}:{start % 60:02}:00"


def books_first_free_time(folder: str, look_again: bool = False) -> OneReplyPerSet:
    """A model that looks at tomorrow's calendar and books the first free time. It can check that time once more."""
    source = workbench()
    meetings = {source.texts[t]: next(a for n, a in source.tasks[t] if n == "calendar_create_event") for t in pilot.drawn()[pilot.BOOK]}
    day = ("calendar_search_events", {"time_min": "2023-12-01 00:00:00", "time_max": "2023-12-01 23:59:59"})

    def answer(messages: list[dict[str, Any]]) -> dict[str, Any]:
        told = [m["content"] for m in messages if m["role"] == "tool"]
        if not told:
            return said([day])
        start = first_free_time(told[0])
        if look_again and len(told) == 1:
            return said([("calendar_search_events", {"time_min": start, "time_max": f"{start[:14]}59:00"})])
        if len(told) == 1 + look_again:
            both = json.dumps([row for text in told for row in json.loads(text)])
            return said([("calendar_create_event", {**meetings[messages[1]["content"]], "event_start": first_free_time(both)})])
        return said(content="Booked.")

    return stand_in(answer, folder)


@needs_workbench
class PilotTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def books_first_free_time(self, look_again: bool = False) -> OneReplyPerSet:
        return books_first_free_time(self.folder, look_again)

    def orders(self, model: OneReplyPerSet, group: str, pair: tuple[str, str] = ("multi_domain-9", "multi_domain-80")) -> Any:
        return pilot.search(model, (group, *pair), 0)

    def test_the_search_hides_the_other_agents_meeting(self) -> None:
        """Tomorrow has six meetings, WorkBench shows five, and a new one comes last."""
        source = workbench()
        for model, group, results, never, start in (
            (self.books_first_free_time(), pilot.BOOK, 1, 0, ["13:00", "13:00"]),
            (self.books_first_free_time(), pilot.BOOK_ALL_SHOWN, 3, 1, ["13:00", "14:00"]),
        ):
            orders = self.orders(model, group)
            found = set(orders.ends.values())
            self.assertEqual((len(found), len(found - orders.in_turn)), (results, never), group)
            in_turn = orders.changed(orders.run_in_turn((0, 1)))["calendar_events"]["new"]
            self.assertEqual(sorted(row["event_start"][11:16] for row in in_turn), start, group)
            self.assertEqual({source.double_bookings(orders.changed(state)) for state in orders.ends}, {0, 1} if never else {1})

    def test_live_agents_that_look_once_do_what_the_scripted_ones_do(self) -> None:
        """With all meetings shown, a model that looks first gives the numbers of the scripted agents that look first."""
        record = {frozenset(p["tasks"]): p for p in json.loads((RECORDS / "workbench.json").read_text())["domains"][LOOKS_FIRST]["pairs_that_meet"]}
        pair = ("multi_domain-9", "multi_domain-80")  # each books one meeting and does nothing else
        orders, rng = self.orders(self.books_first_free_time(), pilot.BOOK_ALL_SHOWN, pair), random.Random(1)
        odd = sum(orders.timed_run(rng)[0] not in orders.in_turn for _ in range(4000)) / 40
        self.assertAlmostEqual(odd, record[frozenset(pair)]["percent_of_runs_never_in_turn"], delta=5)
        self.assertEqual({orders.source.graded(orders.changed(orders.run_in_turn(turns)), wording=False) for turns in ((0, 1), (1, 0))},
                         pilot.right_results((pilot.BOOK_ALL_SHOWN, *pair)))

    def test_looking_again_helps_but_does_not_prevent_it(self) -> None:
        once, twice = self.orders(self.books_first_free_time(), pilot.BOOK_ALL_SHOWN), None
        with tempfile.TemporaryDirectory() as self.folder:
            twice = self.orders(self.books_first_free_time(look_again=True), pilot.BOOK)
            self.assertEqual(len(set(twice.ends.values()) - twice.in_turn), 1)
            self.assertEqual({twice.source.double_bookings(json.loads(json.loads(s)[0])) for s in (twice.run_in_turn((0, 1)), twice.run_in_turn((1, 0)))}, {0})
        self.assertGreater(len(twice.moves), len(once.moves))

    def test_agents_book_twice_because_nothing_shows_them_the_other_meeting(self) -> None:
        """In every bad run neither agent was shown the other's meeting. In every good run the second one was, before it booked."""
        for again, group in ((False, pilot.BOOK_ALL_SHOWN), (True, pilot.BOOK)):
            with self.subTest(look_again=again), tempfile.TemporaryDirectory() as self.folder:
                orders = self.orders(self.books_first_free_time(again), group)
                results = dict(orders.ends)
                counts = shown_changes.count_runs(orders, random.Random(3), 500)
                self.assertEqual((orders.ends, sum(sum(c.values()) for c in counts.values())), (results, 500))
                self.assertEqual((set(counts["never in turn"]), set(counts["also in turn"])), ({shown_changes.NEVER}, {shown_changes.BEFORE}))
                rng = random.Random(3)
                self.assertEqual(sum(orders.timed_run(rng)[0] not in orders.in_turn for _ in range(500)), counts["never in turn"][shown_changes.NEVER])

    def test_when_an_agent_was_shown_a_change(self) -> None:
        source = workbench(pilot.ALL_MEETINGS)
        meeting = {"event_name": "Talk", "participant_email": "raj.patel@atlas.com", "event_start": "2023-12-01 13:00:00", "duration": "30"}
        look = ("calendar_search_events", {"time_min": "2023-12-01 00:00:00", "time_max": "2023-12-01 23:59:59"})
        book, delete = ("calendar_create_event", meeting), ("calendar_delete_event", {"event_id": "00000165"})
        before = source.call({}, *look).text
        others = source.call({}, "calendar_create_event", {**meeting, "event_start": "2023-12-01 17:00:00"}).changed  # what the other agent does
        after = source.call(others, *look).text
        own = source.call(source.call({}, *book).changed, *look).text
        both = source.call(source.call(others, *book).changed, *look).text
        gone = source.call(source.call({}, *delete).changed, *delete)
        self.assertEqual((gone.text, gone.refused), ("Event not found.", True))
        for calls, told, when in (
            ([look, book], [before, "00000300"], shown_changes.NEVER),
            ([look, book], [before, "00000301"], shown_changes.NEVER),  # another number for its own meeting says nothing
            ([look, book], [after, "00000301"], shown_changes.BEFORE),
            ([look, book, look], [before, "00000300", own], shown_changes.NEVER),  # it sees only its own meeting
            ([look, book, look], [before, "00000301", both], shown_changes.AFTER),
            ([look, delete], [before, gone.text], shown_changes.AFTER),  # a refused change tells it too, but too late
            ([look], [after], shown_changes.AFTER),  # it changes nothing itself
        ):
            self.assertEqual(shown_changes.shown(source, calls, told), when, (calls, told[-1][:60]))

    def test_a_person_can_read_the_bad_runs(self) -> None:
        orders = self.orders(self.books_first_free_time(), pilot.BOOK_ALL_SHOWN)
        for end in orders.ends:
            state = orders.start
            for agent in reader.path_to(orders, end):
                state = orders.moves[state][agent].after
            self.assertEqual(state, end)
        stored = pilot.Stored(Path(self.folder) / "replies.jsonl", "stand-in", json.dumps({"max_tokens": 100}), 0)
        with redirect_stdout(io.StringIO()) as printed:
            reader.show(stored, (pilot.BOOK_ALL_SHOWN, "multi_domain-9", "multi_domain-80"), 0, 80)
        text = printed.getvalue()
        # The double booking is reached in two ways, because either agent can be the first to book.
        self.assertEqual([text.count(part) for part in ("of the timed runs end like this", ": calendar_create_event(", "says: Booked.")], [2, 4, 4])
        self.assertIn("Not right by the benchmark's answers", text)

    def test_fixed_answers_give_the_scripted_record(self) -> None:
        """All calls in one reply or one per reply: the results are those of the direct enumeration."""
        client = httpx.Client(base_url="https://stand-in.invalid/v1", transport=pilot.rehearsal_provider())
        model = OneReplyPerSet(ReplyLog(Path(self.folder) / "replies.jsonl"), "stand-in", {"max_tokens": 1000}, client=client, limits=Limits(0, 10_000, 0, 0))
        source, scripts = agents_of(FIXED)
        for pair in (*pilot.drawn()[pilot.RISKY], *pilot.drawn()[pilot.MILD]):
            live, direct = pilot.search(model, (pilot.RISKY, *pair), 1), EveryOrder(source, scripts[pair[0]], scripts[pair[1]])
            results = [{source.graded(o.changed(state), wording=False) for state in o.ends} for o in (live, direct)]
            self.assertEqual(results[0], results[1], pair)
            self.assertEqual(live.in_turn, {source.graded(direct.changed(direct.run_in_turn(t)), wording=False) for t in ((0, 1), (1, 0))})

    def test_a_long_search_is_not_finished(self) -> None:
        """Each new meeting gets the next free ID, so two agents that keep booking see something new in every order."""
        meeting = {"event_name": "Talk", "participant_email": "raj.patel@atlas.com", "event_start": "2023-12-01 13:00:00", "duration": "30"}
        model = stand_in(lambda _messages: said([("calendar_create_event", meeting)]), self.folder)
        with self.assertRaisesRegex(pilot.Unfinished, "more than 100"):
            self.orders(model, pilot.BOOK_ALL_SHOWN)

    def test_the_grader_is_the_benchmarks(self) -> None:
        """The benchmark's own `is_correct` on reference answers that were changed a little."""
        source, rng, seen = workbench(), random.Random(16), {True: 0, False: 0}
        with original_workbench._workbench_imports(WORKBENCH_ROOT):
            is_correct = importlib.import_module("src.evals.evaluation").is_correct
            names = {original_workbench._plain(tool.name): tool.name for tool in importlib.import_module("src.tools.toolkits").all_tools}
            written = importlib.import_module("src.evals.actions").convert_intermediate_step_to_function_call
            importlib.import_module("src.tools.state").reset_state()  # reads the tables while their folder is at hand

        def vary(value: str) -> str:
            if value == "2023-11-29":  # where the charts of the reference answers end. The benchmark also accepts today
                return rng.choice(["2023-11-29", "2023-11-30", "2023-11-30", "2023-11-28"])
            return rng.choice([value] * 6 + [value.upper(), value.lower(), value.title(), f"{value}."])

        for task in rng.sample([task for task, calls in source.tasks.items() if calls], 200):
            calls = [(name, {key: value if key.endswith("_id") else vary(value) for key, value in arguments.items()}) for name, arguments in source.tasks[task]]
            rng.shuffle(calls)
            replies, changed = source.run(calls)
            if any(reply.text.startswith("Error: ") for reply in replies):
                continue  # the benchmark counts a crash as a failure, whatever the records say
            theirs = is_correct(*([written(names[name], arguments) for name, arguments in made] for made in (calls, source.tasks[task])), "")
            ours = source.graded(changed) == source.graded(source.run(source.tasks[task])[1])
            if sum(len(change["new"]) for change in changed.values()) < 2:  # it also compares the IDs of new records, which follow the order of creation
                self.assertEqual(ours, theirs, (task, calls))
                seen[ours] += 1
        self.assertGreater(min(seen.values()), 25)

    def test_without_the_wording_only_the_facts_count(self) -> None:
        source = workbench()
        meeting = {"event_name": "catch-up", "participant_email": "raj.patel@atlas.com", "event_start": "2023-12-01 13:00:00", "duration": "30"}

        def graded(wording: bool, name: str, arguments: dict[str, Any]) -> str:
            return source.graded(source.call({}, name, arguments).changed, wording)

        create, rename = "calendar_create_event", {"event_id": "00000165", "field": "event_name"}
        self.assertNotEqual(graded(True, create, meeting), graded(True, create, {**meeting, "event_name": "Talk"}))
        self.assertEqual(graded(False, create, meeting), graded(False, create, {**meeting, "event_name": "Talk"}))
        self.assertNotEqual(graded(False, create, meeting), graded(False, create, {**meeting, "duration": "60"}))
        update = "calendar_update_event"
        self.assertNotEqual(graded(False, update, {**rename, "new_value": "Talk"}), graded(False, update, {**rename, "new_value": "Walk"}))
        self.assertEqual(graded(True, update, {**rename, "new_value": "corporate social responsibility INITIATIVE"}), source.graded({}))
        self.assertEqual(graded(False, "analytics_create_plot", {"time_min": "2023-10-01", "time_max": "2023-10-02", "value_to_plot": "total_visits", "plot_type": "bar"}), source.graded({}))

    def test_a_model_is_told_what_the_benchmark_tells_it(self) -> None:
        source, more = workbench(), workbench(pilot.ALL_MEETINGS)
        self.assertTrue(source.policy_without_questions.startswith(source.policy))
        self.assertTrue(source.policy_without_questions.endswith("Do not stop after a search or lookup step."))
        texts = [{s["name"]: s["description"] for s in tools.schemas()} for tools in (source, more)]
        self.assertEqual([name for name in texts[0] if texts[0][name] != texts[1][name]], ["calendar_search_events"])
        self.assertIn("Returns at most 50 events.", texts[1]["calendar_search_events"])
        self.assertNotIn(ANSWER, texts[0])
        self.assertEqual([len(json.loads(tools.call({}, "calendar_search_events", {"query": "a"}).text)) for tools in (source, more)], [5, 50])

    def test_the_protocol_lists_the_drawn_tasks(self) -> None:
        rules = pilot.PROTOCOL.read_text(encoding="utf-8")
        drawn = pilot.drawn()
        self.assertEqual((len(drawn[pilot.BOOK]), len(drawn[pilot.RISKY]), len(drawn[pilot.MILD]), len(set(pilot.all_tasks()))), (8, 8, 2, 28))
        for task in drawn[pilot.BOOK]:
            self.assertIn(f"`{task}`", rules)
        for one, other in (*drawn[pilot.RISKY], *drawn[pilot.MILD]):
            self.assertIn(f"`{one}` with `{other}`", rules)

    def test_pairs_need_tasks_that_the_model_can_do(self) -> None:
        book = pilot.drawn()[pilot.BOOK]
        self.assertEqual(pilot.pairs_for([]), [])
        self.assertEqual(pilot.pairs_for(book[:2])[:2], [(pilot.BOOK, *book[:2]), (pilot.BOOK_ALL_SHOWN, *book[:2])])
        self.assertEqual([p[1:] for p in pilot.pairs_for(book[:3]) if p[0] == pilot.BOOK], [(book[0], book[1]), (book[1], book[2]), (book[2], book[0])])
        everything = pilot.pairs_for(pilot.all_tasks())
        self.assertEqual({g: sum(p[0] == g for p in everything) for g in dict.fromkeys(p[0] for p in everything)},
                         {pilot.BOOK: 6, pilot.BOOK_ALL_SHOWN: 6, pilot.RISKY: 8, pilot.MILD: 2, pilot.APART: 2})
        risky = pilot.drawn()[pilot.RISKY][0]
        self.assertNotIn((pilot.RISKY, *risky), pilot.pairs_for(set(pilot.all_tasks()) - {risky[0]}))

    def test_what_three_sets_say_together(self) -> None:
        def end(percent: float, right: bool = True, twice: int = 0) -> dict[str, Any]:
            return {"percent": percent, "percent_and_no_tool_refused": percent / 2, "right": right, "double_bookings": twice}

        sets = [
            {"in_turn": ["a", "b"], "requests": 4, "ends": {"a": end(40), "b": end(30), "c": end(30, False, 1)}},
            {"in_turn": ["a", "c"], "requests": 6, "ends": {"a": end(50), "c": end(50, False, 1)}},
            {"in_turn": ["a", "a"], "requests": 5, "ends": {"a": end(40), "d": end(60, False)}},
        ]
        found = pilot.together(sets)
        self.assertEqual(found["sets_with_a_result_never_in_turn"], 2)
        self.assertEqual((found["percent_never_in_turn"], found["percent_never_in_turn_and_no_tool_refused"]), (30.0, 15.0))
        self.assertEqual(found["percent_never_in_turn_in_any_set"], 20.0)  # c is what taking turns gave in the second set
        self.assertEqual((found["sets_that_book_twice_only_by_overlap"], found["percent_books_twice_only_by_overlap"]), (1, 10.0))
        self.assertEqual((found["percent_right"], found["percent_right_in_turn"]), (53.3, [100, 66.7]))
        self.assertEqual((found["turn_taking_runs_that_book_twice"], found["requests"]), ("1 of 6", 5))
        self.assertEqual(found["percent_same_result_between_sets_in_turn"], 50.0)
        self.assertEqual(pilot.together([*sets[:2], {"unfinished": "a reply is missing"}]), {"unfinished": 1})


if __name__ == "__main__":
    unittest.main()

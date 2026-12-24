"""Iteration 20: live agents and tools that refuse outdated changes, tested with stand-in models that send nothing."""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import random
import sys
import tempfile
import unittest
from collections import Counter
from collections.abc import Callable
from contextlib import redirect_stdout
from itertools import combinations
from pathlib import Path
from typing import Any
from unittest import mock

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
for folder in ("src", "scripts", "tests"):
    if str(REPO_ROOT / folder) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / folder))

from test_original_tools import HAS_WORKBENCH, needs_workbench

if HAS_WORKBENCH:
    import read_live_pair as reader
    import report_write_checks as replay_of_checks
    import run_live_checks as live
    import run_live_pilot as pilot
    from test_live_pilot import first_free_time, said, stand_in
    from test_write_checks import (
        HIDDEN, MAIL, MEETING, SEARCH, SEE_MEETING, A, B, Call, X, Y, book, cancel, drop, due, look, look_back, move, rename, see,
    )
    from workflow_specs.original_workbench import workbench
    from workflow_specs.write_checks import ANY_CALENDAR, CALENDAR, RECORD, REFUSALS, Knowledge

PROTOCOL = REPO_ROOT / "docs" / "live-checks-protocol.md"
PILOT = REPO_ROOT / "runs" / "live-pilot" / "inkling"
CHECKED = REPO_ROOT / "runs" / "live-checks" / "inkling"
Messages = list[dict[str, Any]]
Answer = Callable[[Messages], dict[str, Any]]


def replies_of_tools(messages: Messages) -> list[str]:
    return [m["content"] for m in messages if m["role"] == "tool"]


def calls_of(reply: dict[str, Any]) -> list[Call]:
    return [(call["function"]["name"], json.loads(call["function"]["arguments"])) for call in reply["message"]["tool_calls"]]


def books(then: str) -> Answer:
    """Looks at 1 December and books the first free time. `then` is what it does once a check refuses."""
    source = workbench()
    meetings = {source.texts[t]: next(a for n, a in source.tasks[t] if n == "calendar_create_event") for t in pilot.drawn()[pilot.BOOK]}

    def answer(messages: Messages) -> dict[str, Any]:
        def book_at(start: str) -> dict[str, Any]:
            return said([("calendar_create_event", {**meetings[messages[1]["content"]], "event_start": start})])

        told = replies_of_tools(messages)
        if not told:
            return said([look()])
        shown = [text for text in told if text.startswith("[")]
        if told[-1] in REFUSALS.values():
            if then == "gives up" or told.count(told[-1]) > 1:
                return said(content="Somebody has changed the calendar.")
            if then == "looks and pushes":
                return said([look(), *calls_of(book_at(first_free_time(shown[0])))])
            return book_at(first_free_time(shown[0])) if then == "pushes" else said([look()])
        if told[-1] in shown:  # the last thing it did was to look
            return book_at(first_free_time(shown[0 if then == "insists" else -1]))
        return said(content="Booked.")

    return answer


def moves_on(messages: Messages) -> dict[str, Any]:
    """Looks up the list of X and moves X to the next one. After a refusal it does the same again."""
    told, lists = replies_of_tools(messages), ["Backlog", "In Progress", "In Review", "Completed"]
    if not told or told[-1] in REFUSALS.values():
        return said([("project_management_get_task_information_by_id", {"task_id": X, "field": "list_name"})])
    if told[-1].startswith("{"):
        return said([move(X, lists[lists.index(json.loads(told[-1])["list_name"]) + 1])])
    return said(content="Moved.")


def cancels_or_books(messages: Messages) -> dict[str, Any]:
    """The first agent cancels every meeting that starts between 9:00 and 13:00. The other one books the first free time."""
    if messages[1]["content"] != workbench().texts["multi_domain-9"]:
        return books("looks again")(messages)
    told = replies_of_tools(messages)
    if told and told[-1].startswith("["):
        return said([cancel(row["event_id"]) for row in json.loads(told[-1])])
    if told and told[-1] not in REFUSALS.values():
        return said(content="Cancelled.")
    return said([("calendar_search_events", {"time_min": "2023-12-01 09:00:00", "time_max": "2023-12-01 13:00:00"})])


@needs_workbench
class ToolTests(unittest.TestCase):
    """What the tools do with one call after another."""

    def tools(self, setting: str) -> Any:
        """The tools with these checks. Their two agents do nothing."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        model = stand_in(lambda _messages: said(content="Nothing to do."), folder.name)
        return live.every_order(model, setting, (pilot.RISKY, "project_management-71", "project_management-73"), 0)

    def texts(self, setting: str, *calls: tuple[int, Call]) -> tuple[list[str], str]:
        """The refusals among the replies, and the records afterwards."""
        tools = self.tools(setting)
        world, found = tools.nothing_changed, []
        for agent, call in calls:
            text, told, after, refused = tools.act(agent, world, call)
            if refused in REFUSALS:
                self.assertEqual((text, told, after), (REFUSALS[refused], REFUSALS[refused], world))
            found.append(refused if refused in REFUSALS else "")
            world = after
        return found, json.dumps(json.loads(world)[0], sort_keys=True)

    def test_what_is_refused(self) -> None:
        for two, broader, why, *calls in (
            (CALENDAR, ANY_CALENDAR, "a new meeting", (A, look()), (B, book()), (A, book())),
            ("", ANY_CALENDAR, "cancelling", (A, look()), (B, book()), (A, cancel(MEETING))),
            ("", ANY_CALENDAR, "changing", (A, look()), (B, book()), (A, rename(MEETING))),
            ("", ANY_CALENDAR, "writing what is already there", (A, look()), (B, book()),
             (A, ("calendar_update_event", {"event_id": MEETING, "field": "duration", "new_value": "60"}))),
            ("", ANY_CALENDAR, "a meeting that the search left out", (A, look()), (B, rename(HIDDEN)), (A, cancel(HIDDEN))),
            (RECORD, ANY_CALENDAR, "the calendar comes first", (A, look()), (B, rename(MEETING)), (A, cancel(MEETING))),
            (RECORD, RECORD, "one meeting that A looked up, without a search", (A, SEE_MEETING), (B, rename(MEETING)), (A, cancel(MEETING))),
            (RECORD, RECORD, "a task", (A, see(X)), (B, due(X)), (A, move(X))),
            ("", "", "A looked again", (A, look()), (B, book()), (A, look()), (A, cancel(MEETING))),
            ("", "", "A never looked", (B, book()), (A, cancel(MEETING))),
            ("", "", "only A changed the calendar", (A, look()), (A, book()), (A, cancel(MEETING))),
            ("", "", "looking and sending mail", (A, look()), (B, book()), (A, SEE_MEETING), (A, MAIL)),
            ("", "", "a task, whatever happened to the calendar", (A, look()), (A, see(X)), (B, book()), (A, move(X))),
        ):
            for setting, refused in ((live.TWO, two), (live.BROADER, broader)):
                with self.subTest(why, setting=setting):
                    self.assertEqual(self.texts(setting, *calls)[0], [""] * (len(calls) - 1) + [refused])

    def test_a_refusal_changes_nothing_and_teaches_nothing(self) -> None:
        start = [(A, look()), (B, book()), (A, book())]
        found, records = self.texts(live.TWO, *start, (A, book()), (B, cancel(MEETING)), (A, look()), (A, book("2023-12-01 17:00:00")))
        self.assertEqual(found, ["", "", CALENDAR, CALENDAR, "", "", ""])  # trying again at once does not help, looking does
        self.assertEqual([row["event_start"][11:16] for row in json.loads(records)["calendar_events"]["new"]], ["13:00", "17:00"])
        self.assertEqual(self.texts(live.TWO, (A, see(X)), (B, due(X)), (A, move(X)), (B, due(X)))[0], ["", "", RECORD, ""])  # what was refused is no change

    def test_both_texts_can_apply(self) -> None:
        """Then the agent is told to search the calendar again, which also shows it the meeting."""
        self.assertEqual({REFUSALS[check] for check in (CALENDAR, ANY_CALENDAR)}, {REFUSALS[CALENDAR]})
        for text in set(REFUSALS.values()):
            self.assertIn(f"`{text}`", PROTOCOL.read_text(encoding="utf-8"))

    def test_random_runs_follow_the_rules_word_by_word(self) -> None:
        """Every order of random calls with refusals that really happen, against a second version that looks back at all that was carried out."""
        rng, seen = random.Random(19), {(setting, check): 0 for setting, checks in live.CHECKS.items() for check in ("", *checks)}
        tasks = [see(X), SEARCH, move(X), due(X), due(X, "2023-11-27"), drop(X), move(Y), MAIL]
        meetings = [look(), look(), look(), book(), book(), book("2023-12-04 09:00:00"), rename(MEETING), cancel(MEETING), cancel(HIDDEN), SEE_MEETING]
        tools = {setting: self.tools(setting) for setting in live.CHECKS}
        for case in range(40):
            agents = [rng.choices((tasks, meetings)[case % 2], k=4) for _ in (A, B)]
            for places in rng.sample(list(combinations(range(8), 4)), 25):
                left = [iter(agents[A]), iter(agents[B])]
                calls = [(who, next(left[who])) for who in (A if at in places else B for at in range(8))]
                for setting, which in ((live.TWO, (RECORD, CALENDAR, "")), (live.BROADER, (RECORD, "", ANY_CALENDAR))):
                    world, changed, happened = tools[setting].nothing_changed, "{}", []
                    for agent, call in calls:
                        text, after, event, stops = look_back(happened, changed, agent, call)
                        stopped = [check for check, stop in zip(which, stops) if stop and check]
                        if stopped:
                            text = REFUSALS[stopped[-1]]
                        else:
                            changed = after
                            happened.append(event)
                        reply, _told, world, refused = tools[setting].act(agent, world, call)
                        self.assertEqual((reply, json.loads(world)[0]), (text, json.loads(changed)), (setting, calls, call))
                        self.assertEqual(refused if refused in REFUSALS else "", stopped[-1] if stopped else "")
                        seen[setting, stopped[-1] if stopped else ""] += 1
        self.assertGreater(min(seen.values()), 100, seen)


@needs_workbench
class RunTests(unittest.TestCase):
    """Two stand-in agents in every order."""

    book_two = ("multi_domain-9", "multi_domain-80")

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def searches(self, answer: Answer, group: str, pair: tuple[str, str] = book_two) -> dict[str, Any]:
        model = stand_in(answer, self.folder)
        return {setting: live.every_order(model, setting, (group, *pair), 0) for setting in live.SETTINGS}

    def found(self, answer: Answer, group: str, pair: tuple[str, str] = book_two) -> dict[str, dict[str, Any]]:
        """What one reply set says about each setting."""
        with tempfile.TemporaryDirectory() as self.folder:
            searches = self.searches(answer, group, pair)
        right = pilot.right_results((group, *pair))
        return {s: live.together([{**live.compare(searches[live.NO_CHECK], orders, right, "seed"), "new_requests": 0}]) for s, orders in searches.items()}

    def test_what_agents_do_after_a_refusal(self) -> None:
        """Both agents see 13:00 as the first free time. The next one is 14:00."""
        for then, first, change, removed, same_as_turns, twice in (
            ("looks again", "looks again", "something else", 100, 100, 0),
            ("insists", "looks again", "the same again", 0, 0, 100),
            ("looks and pushes", "changes something", "the same again", 0, 0, 100),  # both in one reply
            ("pushes", "changes something", "the same again", 0, 0, 0),
            ("gives up", "stops", "nothing", 0, 0, 0),
        ):
            found = self.found(books(then), pilot.BOOK_ALL_SHOWN)
            before = found[live.NO_CHECK]
            self.assertGreater(before["percent_damaged"], 30)
            self.assertEqual((before["percent_refused"], before["percent_of_the_damage_removed"], before["percent_with_a_double_booking"]), (0, 0, before["percent_damaged"]))
            for setting in live.CHECKS:
                with self.subTest(then, setting=setting):
                    now = found[setting]
                    self.assertEqual(now["percent_damaged_without_checks"], before["percent_damaged"])
                    self.assertEqual(now["percent_refused"], before["percent_damaged"])  # nobody is refused needlessly
                    self.assertAlmostEqual(now["percent_of_the_damage_removed"], removed)
                    self.assertEqual((now["percent_of_refused_runs_like_turns"], now["percent_of_refused_runs_right"]), (same_as_turns, same_as_turns))
                    self.assertEqual(now["percent_with_a_double_booking"], before["percent_with_a_double_booking"] * twice / 100)
                    self.assertEqual({c: now[f"percent_of_refused_runs_then_{c.replace(' ', '_')}"] for c in live.NEXT}, {c: 100 * (c == change) for c in live.NEXT})
                    self.assertEqual(set(now["first_reply_after_a_refusal"]), {first} | ({"stops"} if then == "pushes" else set()))
                    self.assertEqual(now["no_order_ends_in_damage"], removed == 100)

    def test_how_many_more_replies_a_refusal_costs(self) -> None:
        for then, more in (("looks again", 2), ("insists", 2), ("looks and pushes", 1), ("pushes", 1), ("gives up", 0)):
            self.assertEqual(self.found(books(then), pilot.BOOK_ALL_SHOWN)[live.TWO]["more_replies_per_refused_run"], more, then)

    def test_with_the_original_search_looking_again_does_not_help(self) -> None:
        """The second search leaves out the new meeting as well, so both agents book 13:00, as when they take turns."""
        found = self.found(books("looks again"), pilot.BOOK)
        self.assertEqual({s: (f["percent_damaged"], f["percent_with_a_double_booking"]) for s, f in found.items()}, dict.fromkeys(live.SETTINGS, (0, 100)))
        self.assertGreater(found[live.TWO]["percent_refused"], 30)
        self.assertEqual(found[live.TWO]["percent_of_refused_runs_then_the_same_again"], 100)

    def test_a_lost_change_is_prevented(self) -> None:
        """Both agents move X one list further than the one they saw."""
        found = self.found(moves_on, pilot.RISKY, ("project_management-71", "project_management-73"))
        self.assertGreater(found[live.NO_CHECK]["percent_damaged"], 30)
        for setting in live.CHECKS:
            self.assertEqual((found[setting]["percent_damaged"], found[setting]["percent_refused"]), (0, found[live.NO_CHECK]["percent_damaged"]))
            self.assertTrue(found[setting]["no_order_ends_in_damage"])

    def test_only_the_broader_check_stops_an_outdated_cancellation(self) -> None:
        """One agent cancels the meetings that it saw, while the other one books a time that was only free because of them."""
        searches = self.searches(cancels_or_books, pilot.BOOK_ALL_SHOWN)
        damaged = {}
        for setting, orders in searches.items():
            rng = random.Random(7)
            damaged[setting] = sum(orders.timed_run(rng)[0] not in orders.in_turn for _ in range(1000))
        predicted = replay_of_checks.CheckedOrders(searches[live.NO_CHECK]).report(random.Random(7), 1000)["both"]["runs"]["damaged"]
        self.assertGreater(predicted[replay_of_checks.THROUGH], 50)
        self.assertAlmostEqual(damaged[live.TWO], predicted[replay_of_checks.THROUGH], delta=60)  # the agents that are refused recover
        self.assertEqual((damaged[live.NO_CHECK], damaged[live.BROADER]), (sum(predicted.values()), 0))
        self.assertTrue(set(searches[live.BROADER].ends.values()) == searches[live.BROADER].in_turn)
        self.assertFalse(set(searches[live.TWO].ends.values()) <= searches[live.TWO].in_turn)

    def test_what_counts_as_the_next_change(self) -> None:
        """Only what comes in a later reply. The first agent asks for three cancellations at once, before it can read the refusal."""
        orders = self.searches(cancels_or_books, pilot.BOOK_ALL_SHOWN)[live.BROADER]
        steps: list[tuple[str, int]] = []
        for who in (A, B, B, *[A] * 8):  # both look, one books, and then the other one cancels, looks again and cancels everything
            steps.append((live.last_state(orders, steps), who))
        self.assertEqual([orders.moves[state][who].refused for state, who in steps], [False] * 3 + [ANY_CALENDAR] * 3 + [False] * 5)
        self.assertEqual(live.next_change(orders, steps), "the same again")
        self.assertEqual((live.next_change(orders, steps[:7]), live.next_change(orders, steps[:3])), ("nothing", ""))

    def test_a_run_is_the_same_until_a_check_refuses(self) -> None:
        """And the first refusal comes where step 4.8 says that it comes."""
        for answer, pair, group in (
            (books("looks again"), self.book_two, pilot.BOOK_ALL_SHOWN), (cancels_or_books, self.book_two, pilot.BOOK_ALL_SHOWN),
            (moves_on, ("project_management-71", "project_management-73"), pilot.RISKY),
        ):
            with tempfile.TemporaryDirectory() as self.folder:
                searches = self.searches(answer, group, pair)
            plain, orders = searches[live.NO_CHECK], searches[live.TWO]
            replay, rng, refused = replay_of_checks.CheckedOrders(plain), random.Random(8), 0
            for _ in range(300):
                again = random.Random()
                again.setstate(rng.getstate())
                before, steps = plain.timed_steps(rng), orders.timed_steps(again)
                known = (Knowledge(), Knowledge())
                expected = None
                for number, step in enumerate(before):
                    if replay.refuses("both", step, known[step[1]]):
                        expected = number
                        break
                    known = replay.learn(known, step)
                first = next((n for n, (state, who) in enumerate(steps) if orders.moves[state][who].refused in REFUSALS), None)
                self.assertEqual(first, expected)
                same = slice(None if first is None else first + 1)
                self.assertEqual([(orders.changed(s), who) for s, who in steps[same]], [(plain.changed(s), who) for s, who in before[same]])
                if first is None:
                    self.assertEqual(orders.ends[live.last_state(orders, steps)], plain.ends[live.last_state(plain, before)])
                refused += first is not None
            self.assertTrue(30 < refused < 270, refused)

    def test_agents_that_take_turns_are_never_refused(self) -> None:
        for answer in (books("gives up"), cancels_or_books):
            with tempfile.TemporaryDirectory() as self.folder:
                searches = self.searches(answer, pilot.BOOK_ALL_SHOWN)
            for setting in live.CHECKS:
                self.assertEqual(searches[setting].in_turn, searches[live.NO_CHECK].in_turn)

    def test_the_agents_get_no_hint_of_the_checks(self) -> None:
        """Their first requests are the same in all settings, so the pilot's replies can be used again."""
        searches = self.searches(books("looks again"), pilot.BOOK_ALL_SHOWN).values()
        first = [{key for worker in orders.agents for key, entry in worker.asked.items() if entry["position"] == 0} for orders in searches]
        self.assertEqual((len(first[0]), first[1], first[2]), (2, first[0], first[0]))

    def test_the_limit_is_higher_than_in_the_pilot(self) -> None:
        self.assertEqual((pilot.LiveOrders.most_requests, live.CheckedLiveOrders.most_requests), (100, 300))
        with mock.patch.object(live.CheckedLiveOrders, "most_requests", 5), self.assertRaisesRegex(pilot.Unfinished, "more than 5"):
            self.searches(books("looks again"), pilot.BOOK_ALL_SHOWN)

    def test_the_rehearsal_model_looks_again(self) -> None:
        client = httpx.Client(base_url="https://stand-in.invalid/v1", transport=live.rehearsal_provider())
        model = live.OneReplyPerSet(live.ReplyLog(Path(self.folder) / "replies.jsonl"), "stand-in", {"max_tokens": 1000}, client=client, limits=live.Limits(0, 10_000, 0, 0))
        pair = (pilot.RISKY, "project_management-71", "project_management-73")
        plain, orders = (live.every_order(model, setting, pair, 0) for setting in (live.NO_CHECK, live.TWO))
        found = live.together([{**live.compare(plain, orders, set(), "seed"), "new_requests": 0}])
        self.assertEqual((found["percent_of_refused_runs_then_the_same_again"], found["percent_of_refused_runs_like_turns"], found["more_replies_per_refused_run"]), (100, 100, 2))


@needs_workbench
class ProgramTests(unittest.TestCase):
    """A whole live run with a stand-in model in place of the provider."""

    pair = (pilot.BOOK_ALL_SHOWN, "multi_domain-9", "multi_domain-80") if HAS_WORKBENCH else ()
    model, options = "thinkingmachines/inkling-2-small", {"max_tokens": 16384, "temperature": 1.0, "top_p": 1.0}

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.pilot, self.out, self.asked = Path(folder.name) / "pilot", Path(folder.name) / "checks", 0
        self.client = httpx.Client
        log = live.ReplyLog(self.pilot / "replies.jsonl")
        with self.provider() as client:
            model = live.OneReplyPerSet(log, self.model, self.options, client=client, limits=live.Limits(0, 10_000, 0, 0))
            for reply_set in range(live.SETS):
                pilot.search(model, self.pair, reply_set)
        (self.pilot / "settings.json").write_text(json.dumps({"model": self.model, "base_url": "https://stand-in.invalid/v1", "options": self.options}))
        report = {"log_sha256": hashlib.sha256(log.path.read_bytes()).hexdigest(), "pairs": [
            {"group": self.pair[0], "tasks": self.pair[1:], "together": {}, "sets": [{}] * 3}, {"group": pilot.RISKY, "tasks": ["a", "b"], "together": {"unfinished": 1}, "sets": []},
        ]}
        (self.pilot / "report.json").write_text(json.dumps(report))
        self.out.mkdir()
        (self.out / "probe.json").write_text(json.dumps({"model": self.model, "base_url": "https://stand-in.invalid/v1", "options": self.options, "passed": True}))

    def provider(self, name: str = "", **fields: Any) -> httpx.Client:
        def respond(request: httpx.Request) -> httpx.Response:
            self.asked += 1
            body = json.loads(request.content)
            return httpx.Response(200, json={"model": name or body["model"], "choices": [books("looks again")(body["messages"])], "usage": {"prompt_tokens": 1, "completion_tokens": 1}})

        return self.client(**{"base_url": "https://stand-in.invalid/v1", **fields, "transport": httpx.MockTransport(respond)})

    def run_it(self, *more: str, name: str = "") -> dict[str, Any]:
        flags = ["--out", str(self.out), "--model", self.model, "--base-url", "https://stand-in.invalid/v1", "--options", json.dumps(self.options),
                 "--usd-in", "0", "--usd-out", "0", "--max-usd", "0", "--max-requests", "5000", *more]
        self.asked = 0
        with mock.patch.object(sys, "argv", ["run_live_checks.py", *flags]), mock.patch.dict("os.environ", {"PYTHONHASHSEED": "0"}), \
                mock.patch.object(live.httpx, "Client", lambda **fields: self.provider(name, **fields)), redirect_stdout(io.StringIO()):
            live.main()
        return json.loads((self.out / "report.json").read_text())

    def test_a_live_run(self) -> None:
        before = (self.pilot / "replies.jsonl").read_bytes()
        report = self.run_it("--pilot", str(self.pilot))
        new = [json.loads(line) for line in (self.out / "replies.jsonl").read_text().splitlines()]
        old = {json.loads(line)["key"] for line in before.decode().splitlines()}
        self.assertEqual((self.pilot / "replies.jsonl").read_bytes(), before)
        self.assertEqual((len(new), self.asked, {entry["key"] for entry in new} & old), (18, 18, set()))  # per set and agent: look again, book, end
        self.assertEqual([(p["group"], p["tasks"]) for p in report["pairs"]], [(self.pair[0], list(self.pair[1:]))])  # the unfinished pair is left out
        found = report["pairs"][0]["together"]
        self.assertEqual({s: (f["percent_of_the_damage_removed"], f["new_requests"]) for s, f in found.items()}, {live.NO_CHECK: (0, 0), live.TWO: (100, 18), live.BROADER: (100, 18)})
        self.assertEqual((report["new_replies"], report["attempts"], report["model_answering"]), (18, 18, self.model))
        self.assertEqual(report["summary"][live.TWO]["statements"]["the checks work"], {pilot.RISKY: "nothing to judge", pilot.BOOK_ALL_SHOWN: "yes"})
        self.assertEqual((self.run_it("--pilot", str(self.pilot))["pairs"], self.asked), (report["pairs"], 0))  # the same command again asks nothing
        with redirect_stdout(io.StringIO()) as printed:
            stored = live.Stored(self.out / "replies.jsonl", self.pilot / "replies.jsonl", self.model, json.dumps(self.options), 0)
            reader.show(stored, self.pair, 0, 80, live.TWO)
        text = printed.getvalue()
        self.assertEqual([text.count(part) for part in ("Taking turns also gives this result", "never gives this result", REFUSALS[CALENDAR][:40])], [2, 0, 2])

    def test_the_files_stay_in_place_when_the_working_directory_changes(self) -> None:
        """Loading a benchmark changes it for a moment. In the first live run, the new replies then went into the benchmark's folder."""
        collect = live.collect

        def elsewhere(*args: Any) -> None:
            self.assertEqual({limit: tools in loaded for limit, tools in ((5, workbench()), (50, workbench(pilot.ALL_MEETINGS)))}, {5: True, 50: True})
            with tempfile.TemporaryDirectory() as folder, contextlib.chdir(folder):
                collect(*args)
                self.assertEqual(list(Path(folder).iterdir()), [])

        loaded: list[Any] = []
        tools_for = live.tools_for
        with contextlib.chdir(self.out.parent), mock.patch.object(live, "collect", elsewhere), \
                mock.patch.object(live, "tools_for", lambda group: loaded.append(tools_for(group)) or loaded[-1]):
            self.out = Path("checks")
            report = self.run_it("--pilot", "pilot")
            self.assertEqual((report["new_replies"], len((self.out / "replies.jsonl").read_text().splitlines())), (18, 18))

    def test_what_stops_a_live_run(self) -> None:
        with self.assertRaisesRegex(SystemExit, "needs --pilot"):
            self.run_it()
        settings = json.loads((self.pilot / "settings.json").read_text())
        (self.pilot / "settings.json").write_text(json.dumps({**settings, "options": {}}))
        with self.assertRaisesRegex(SystemExit, "another model, service or settings"):
            self.run_it("--pilot", str(self.pilot))
        (self.pilot / "settings.json").write_text(json.dumps(settings))
        self.assertEqual(self.asked, 0)
        with self.assertRaisesRegex(ValueError, "different models: another-model, thinkingmachines"):  # the service answers with another model
            self.run_it("--pilot", str(self.pilot), name="another-model")
        self.assertLessEqual(self.asked, 6)  # every thread stops after its first such reply
        self.assertFalse((self.out / "report.json").exists())


@needs_workbench
class ReportTests(unittest.TestCase):
    def one_set(self, turns: list[str], ends: dict[str, tuple[bool, int]], runs: list[tuple[bool, str, str, int]], more: int = 0, first: dict[str, int] | None = None) -> dict[str, Any]:
        return {
            "in_turn": turns, "ends": {end: {"right": right, "double_bookings": twice} for end, (right, twice) in ends.items()},
            "runs": [{"damaged_without_checks": d, "refused": bool(c), "next_change": c, "end": e, "runs": n} for d, c, e, n in runs],
            "more_replies_in_refused_runs": more, "first_reply_after_a_refusal": first or {}, "new_requests": 5,
        }

    def test_what_the_sets_say_together(self) -> None:
        sets = [
            self.one_set(["a", "b"], {"a": (True, 0), "b": (False, 0), "c": (False, 1)}, [
                (False, "", "a", 50), (True, "something else", "b", 20), (True, "the same again", "c", 10), (True, "", "c", 10), (False, "nothing", "a", 10)], 80, {"looks again": 2}),
            self.one_set(["c", "c"], {"a": (True, 0), "c": (False, 1)}, [(False, "", "c", 90), (False, "nothing", "a", 10)], 20, {"looks again": 1, "stops": 1}),
        ]
        found = live.together(sets)
        self.assertEqual({name: found[name] for name in (
            "percent_damaged_without_checks", "percent_damaged", "percent_of_the_damage_removed", "percent_refused", "percent_with_a_double_booking",
        )}, {
            "percent_damaged_without_checks": 20, "percent_damaged": 15, "percent_of_the_damage_removed": 25, "percent_refused": 25, "percent_with_a_double_booking": 55,
        })
        self.assertEqual({name.removeprefix("percent_of_refused_runs_"): value for name, value in found.items() if name.startswith("percent_of_refused_runs_")}, {
            "like_turns": 60, "like_turns_if_damaged_without_checks": 200 / 3, "like_turns_if_refused_needlessly": 50, "like_turns_in_any_set": 100, "right": 40,
            "then_the_same_again": 20, "then_something_else": 40, "then_nothing": 40,
        })
        self.assertEqual((found["more_replies_per_refused_run"], found["first_reply_after_a_refusal"], found["no_order_ends_in_damage"], found["new_requests"]),
                         (2, {"looks again": 3, "stops": 1}, False, 10))
        self.assertEqual(live.together([*sets, {"unfinished": "more than 300 requests"}]), {"unfinished": 1})
        for ends, fine in (({"a": (True, 0)}, True), ({"a": (True, 0), "c": (False, 0)}, False)):  # no timed run ends in c, but some order does
            self.assertEqual(live.together([self.one_set(["a", "a"], ends, [(False, "", "a", 100)])])["no_order_ends_in_damage"], fine)

    def test_the_three_statements(self) -> None:
        def pair(group: str, tasks: list[str], before: int, two: int, broader: int, recovered: int) -> dict[str, Any]:
            """Of 100 runs, this many are damaged in each setting. Another ten are refused, and some of them recover."""

            def one(damaged: int) -> dict[str, Any]:
                runs = [(True, "", "bad", min(damaged, before)), (True, "", "good", max(before - damaged, 0)), (False, "", "bad", max(damaged - before, 0)), (False, "", "good", 90 - max(damaged, before)),
                        (False, "nothing", "good", recovered), (False, "nothing", "bad", 10 - recovered)]
                return live.together([self.one_set(["good"] * 2, {"good": (True, 0), "bad": (False, 0)}, [r for r in runs if r[3]])])

            return {"group": group, "tasks": tasks, "together": {live.NO_CHECK: one(before), live.TWO: one(two), live.BROADER: one(broader)}}

        example = ["calendar-87", "multi_domain-178"]
        pairs = [
            pair(pilot.RISKY, example, 40, 20, 10, 10), pair(pilot.RISKY, ["a", "b"], 0, 0, 0, 5), pair(pilot.BOOK_ALL_SHOWN, ["c", "d"], 40, 40, 50, 10),
            pair(pilot.BOOK, ["e", "f"], 0, 0, 0, 0), {"group": pilot.RISKY, "tasks": ["g", "h"], "together": {s: {"unfinished": 1} for s in live.SETTINGS}},
        ]
        total = live.summary(pairs)
        self.assertEqual({s: total[s]["statements"]["the checks work"] for s in live.CHECKS}, {
            live.TWO: {pilot.RISKY: "yes", pilot.BOOK_ALL_SHOWN: "no"}, live.BROADER: {pilot.RISKY: "yes", pilot.BOOK_ALL_SHOWN: "no"}})
        self.assertAlmostEqual(total[live.TWO]["statements"]["agents recover"]["percent"], (100 + 50 + 100) / 3)  # not the pair with the original search
        self.assertEqual((total[live.TWO][pilot.RISKY]["pairs"], total[live.TWO][pilot.RISKY]["pairs_with_damage_without_checks"]), (2, 1))
        self.assertEqual(total[live.BROADER][pilot.BOOK_ALL_SHOWN]["percent_of_the_damage_removed"], -25)  # new damage counts against the check
        self.assertEqual(total["the broader check helps, one example"], {"percent_damaged": {live.TWO: 20, live.BROADER: 10}, "verdict": "yes"})
        self.assertEqual(live.summary([pair(pilot.RISKY, example, 40, 20, 11, 10)])["the broader check helps, one example"]["verdict"], "no")
        self.assertEqual(live.summary([pair(pilot.RISKY, example, 40, 0, 0, 10)])["the broader check helps, one example"]["verdict"], "nothing to judge")
        self.assertNotIn("the broader check helps, one example", live.summary(pairs[1:]))
        self.assertEqual([live.verdict(p, live.WORKS, live.DOES_NOT_WORK) for p in (50, 49.9, 25.1, 25, -10, None)], ["yes", "cannot tell", "cannot tell", "no", "no", "nothing to judge"])
        self.assertEqual([live.verdict(p, live.RECOVERS, live.DOES_NOT_RECOVER) for p in (75, 74.9, 50.1, 50)], ["yes", "cannot tell", "cannot tell", "no"])

    def test_replies_of_two_models_are_not_mixed(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            for name in ("one", "two"):
                live.ReplyLog(Path(folder) / name).add({"key": name, "message": {}, "model": name, "usd": 0})
            with self.assertRaisesRegex(ValueError, "different models: one, two"):
                live.ContinuedLog(Path(folder) / "two", Path(folder) / "one")
            log = live.ContinuedLog(Path(folder) / "three", Path(folder) / "one")
            self.assertEqual((log.model, log.new, log.attempts, set(log.replies)), ("one", 0, 0, {"one"}))


class ProtocolTests(unittest.TestCase):
    """The rules name what the program does. These tests need neither WorkBench nor the replies."""

    def test_the_pairs_are_those_that_the_pilot_finished(self) -> None:
        pairs = json.loads((PILOT / "report.json").read_text())["pairs"]
        done = [pair for pair in pairs if "unfinished" not in pair["together"]]
        self.assertEqual((len(pairs), len(done)), (24, 23))
        self.assertIn("**Pairs:** the 23 that this model finished in the pilot.", PROTOCOL.read_text(encoding="utf-8"))
        self.assertIn({"calendar-87", "multi_domain-178"}, [set(pair["tasks"]) for pair in done])


class RecordTests(unittest.TestCase):
    """The committed numbers. Only the test of the summary needs WorkBench, and none needs the replies."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.report = json.loads((CHECKED / "report.json").read_text())
        cls.pilot, cls.replay = (json.loads((PILOT / name).read_text()) for name in ("report.json", "write-checks.json"))
        cls.pairs = cls.report["pairs"]

    @staticmethod
    def of(report: dict[str, Any], pair: dict[str, Any]) -> list[dict[str, Any]]:
        """The reply sets of the same pair in an earlier report."""
        return next(p["sets"] for p in report["pairs"] if (p["group"], p["tasks"]) == (pair["group"], pair["tasks"]))

    def sets(self) -> list[tuple[dict[str, Any], int, dict[str, Any]]]:
        return [(pair, n, one) for pair in self.pairs for n, one in enumerate(pair["sets"])]

    def test_the_run_kept_its_rules_and_continued_the_pilot(self) -> None:
        settings = json.loads((CHECKED / "settings.json").read_text())
        rules = PROTOCOL.read_text(encoding="utf-8").split("\n## Deviations")[0]
        self.assertEqual(settings["protocol_sha256"], hashlib.sha256(rules.encode()).hexdigest())
        self.assertEqual({self.report["earlier_log_sha256"], settings["earlier_log_sha256"]}, {self.pilot["log_sha256"]})
        self.assertEqual(self.pilot["model_answering"], [self.report["model_answering"]])
        self.assertEqual(self.report["model_answering"], settings["model"])
        self.assertEqual((len(self.pairs), len(self.sets())), (23, 69))
        self.assertEqual([[pair["group"], *pair["tasks"]] for pair in self.pairs], settings["pairs"])

    def test_without_checks_it_repeats_the_pilot(self) -> None:
        for pair, n, one in self.sets():
            was, ends = self.of(self.pilot, pair)[n], Counter()
            for row in one["no check"]["runs"]:
                ends[row["end"]] += row["runs"]
                self.assertEqual((row["refused"], row["damaged_without_checks"]), (False, row["end"] not in one["no check"]["in_turn"]))
            with self.subTest(tasks=pair["tasks"], reply_set=n):
                self.assertEqual(dict(ends), {end: round(10 * found["percent"]) for end, found in was["ends"].items() if found["percent"]})

    def test_it_refuses_what_step_4_8_predicts(self) -> None:
        for pair, n, one in self.sets():
            if "unfinished" in one["two checks"]:
                continue
            predicted = self.of(self.replay, pair)[n]["both"]["runs"]
            for damaged, name in ((True, "damaged"), (False, "not damaged")):
                refused = sum(row["runs"] for row in one["two checks"]["runs"] if row["refused"] and row["damaged_without_checks"] == damaged)
                with self.subTest(tasks=pair["tasks"], reply_set=n, runs=name):
                    self.assertEqual(refused, sum(count for what, count in predicted[name].items() if what != "let through"))

    def test_turn_taking_never_meets_a_check(self) -> None:
        for pair, n, one in self.sets():
            for setting, found in one.items():
                if "unfinished" in found:
                    continue
                with self.subTest(tasks=pair["tasks"], reply_set=n, setting=setting):
                    self.assertEqual(sum(row["runs"] for row in found["runs"]), 1000)
                    self.assertTrue(found["in_turn_as_without_checks"])
                    self.assertEqual(found["in_turn"], one["no check"]["in_turn"])
                    if pair["group"] == "share no table":
                        self.assertEqual((found["runs"], found["new_requests"]), (one["no check"]["runs"], 0))

    @staticmethod
    def rows_of_the_document(pairs: list[dict[str, Any]]) -> list[str]:
        """The rows of the result's table: damaged runs in each setting, refused runs, and what a refused run costs."""
        rows = []
        for pair in pairs:
            if pair["group"] not in ("risky", "book, all meetings shown"):
                continue
            (first, second), found = pair["tasks"], [pair["together"][setting] for setting in ("no check", "two checks", "broader")]
            short = second.removeprefix(first.rpartition("-")[0]) if first.rpartition("-")[0] == second.rpartition("-")[0] else second
            damaged = " | ".join(f"{one['percent_damaged']:g}" for one in found)
            refused = " | ".join(f"{one['percent_refused']:g}" for one in found[1:])
            more = " | ".join(f"{one['more_replies_per_refused_run']:g}" if one["percent_refused"] else "–" for one in found[1:])
            rows.append(f"| `{first}` with `{short}` | {damaged} | {refused} | {more} |")
        return rows

    def test_the_document_shows_the_numbers_of_the_report(self) -> None:
        result = PROTOCOL.read_text(encoding="utf-8").split("\n## Result\n")[1]
        rows = self.rows_of_the_document(self.pairs)
        self.assertEqual(len(rows), 13)
        for row in rows:
            with self.subTest(row=row):
                self.assertIn(row, result.splitlines())

    @needs_workbench
    def test_the_summary_follows_from_the_counts(self) -> None:
        def rounded(value: Any) -> Any:
            return json.loads(json.dumps(value), parse_float=lambda number: round(float(number), 1))

        together = [{setting: live.together([one[setting] for one in pair["sets"]]) for setting in live.SETTINGS} for pair in self.pairs]
        for pair, found in zip(self.pairs, together, strict=True):
            self.assertEqual(rounded(found), pair["together"], pair["tasks"])
        self.assertEqual(rounded(live.summary([{**pair, "together": found} for pair, found in zip(self.pairs, together, strict=True)])), self.report["summary"])


if __name__ == "__main__":
    unittest.main()

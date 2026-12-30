"""Iteration 42: the cases that two readers judge without knowing what our pair judge says (scripts/pilot_cases.py)."""
from __future__ import annotations

import copy
import hashlib
import json
import re
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for folder in ("src", "scripts", "tests"):
    if str(ROOT / folder) not in sys.path:
        sys.path.insert(0, str(ROOT / folder))

import pilot_cases as program  # noqa: E402
from pilot_cases import DAMAGE, OTHER, RIGHT, Ending  # noqa: E402
from test_original_tools import HAS_WORKBENCH, needs_workbench  # noqa: E402

if HAS_WORKBENCH:
    import run_live_pilot as pilot
    from measure_original_tasks import LOOKS_FIRST, EveryOrder, agents_of
    from test_live_pilot import books_first_free_time
    from workflow_specs.original_workbench import workbench

PAIR = ("multi_domain-80", "multi_domain-9")  # both book the first free half hour of tomorrow


def ending(name: str, kind: str, reply_set: int = 0) -> Ending:
    return Ending((name, name + "'"), kind, "m", "g", reply_set, {})


class DrawTests(unittest.TestCase):
    ENDINGS = [ending(name, kind, n) for name in "abcdefgh" for n, kind in enumerate((RIGHT, RIGHT, DAMAGE) if name < "e" else (RIGHT, OTHER))]

    def test_every_kind_as_often_as_wanted_and_every_pair_once(self) -> None:
        for seed in range(20):
            cases = program.draw(self.ENDINGS, {OTHER: 2, DAMAGE: 3, RIGHT: 3}, seed)
            self.assertEqual(Counter(case.kind for case in cases), {OTHER: 2, DAMAGE: 3, RIGHT: 3})
            self.assertEqual(len({case.tasks for case in cases}), 8)
            self.assertEqual(cases, program.draw(self.ENDINGS, {OTHER: 2, DAMAGE: 3, RIGHT: 3}, seed))

    def test_the_order_says_nothing(self) -> None:
        """Over many seeds, every place holds a right case about equally often."""
        first = Counter(program.draw(self.ENDINGS, {OTHER: 2, DAMAGE: 3, RIGHT: 3}, seed)[0].kind for seed in range(800))
        self.assertTrue(all(abs(first[kind] - 100 * number) < 75 for kind, number in ((OTHER, 2), (DAMAGE, 3), (RIGHT, 3))), first)

    def test_too_few_pairs(self) -> None:
        with self.assertRaisesRegex(SystemExit, "Only 4 pairs of jobs are left for 5"):
            program.draw(self.ENDINGS, {OTHER: 5})


class CompareTests(unittest.TestCase):
    KEY = {"sheet": "s", "cases": {n: {"kind": kind} for n, kind in zip("12345", (RIGHT, RIGHT, DAMAGE, DAMAGE, OTHER))}}

    def reader(self, number: str, done: str, harm: str) -> dict[str, Any]:
        """One letter for each case: y, n, u, and c, m, -."""
        dones, harms = {"y": "yes", "n": "no", "u": "unsure"}, {"c": "clear", "m": "mild", "-": "none"}
        return {"sheet": "s", "reader": number, "answers": {str(n): {"done": dones[d], "harm": harms[h], "note": f"note {number}{n}"} for n, (d, h) in enumerate(zip(done, harm), 1)}}

    def test_counted_by_hand(self) -> None:
        one, other = self.reader("1", "yynny", "--cm-"), self.reader("2", "ynnuy", "-mcc-")
        found = program.compare(self.KEY, other, one)
        self.assertEqual((found["cases"], found["readers_agree_whether_it_is_done"], found["readers_agree_how_bad_it_is"]), (5, 3, 3))
        self.assertEqual(found["answers_to_what_the_judge_calls"], {
            "right": {"reader 1": {"yes": 2}, "reader 2": {"yes": 1, "no": 1}}, "wrong": {"reader 1": {"no": 2, "yes": 1}, "reader 2": {"no": 1, "unsure": 1, "yes": 1}},
        })
        self.assertEqual(found["harm_by_kind"][DAMAGE], {"reader 1": {"clear": 1, "mild": 1}, "reader 2": {"clear": 2}})
        self.assertEqual((found["both_readers_against_the_judge"], found["to_talk_about"]), (["5"], ["2", "4", "5"]))
        self.assertNotIn("note", json.dumps(found), "the stored comparison holds nobody's words")
        words = program.in_words(found, other, one)
        self.assertIn("agree in 3 of 5 cases whether both jobs are done, and in 3 how bad it is", words)
        self.assertLess(words.index("note 12"), words.index("note 22"))
        self.assertEqual(re.findall(r"^Case (\d)", words, re.M), ["2", "4", "5"])

    def test_they_agree_on_everything(self) -> None:
        found = program.compare(self.KEY, self.reader("1", "yynnn", "--ccm"), self.reader("2", "yynnn", "--ccm"))
        self.assertEqual((found["readers_agree_whether_it_is_done"], found["both_readers_against_the_judge"], found["to_talk_about"]), (5, [], []))
        self.assertIn("No case to talk about", program.in_words(found))

    def test_they_only_differ_in_how_bad_it_is(self) -> None:
        found = program.compare(self.KEY, self.reader("1", "yynnn", "--ccm"), self.reader("2", "yynnn", "--mcm"))
        self.assertEqual((found["readers_agree_whether_it_is_done"], found["readers_agree_how_bad_it_is"], found["to_talk_about"]), (5, 4, ["3"]))

    def test_what_does_not_fit(self) -> None:
        good = self.reader("1", "yynnn", "--ccm"), self.reader("2", "yynnn", "--ccm")
        for what, change, words in (
            ("one reader twice", lambda one, other: other.update(reader="1"), "reader 1 and reader 2"),
            ("nobody said who", lambda one, other: other.update(reader=""), "reader 1 and reader 2"),
            ("other cases", lambda one, other: one.update(sheet="t"), "other cases"),
            ("no answer", lambda one, other: other["answers"]["3"].update(done=""), "Reader 2 has not answered case 3"),
            ("no harm", lambda one, other: one["answers"]["4"].update(harm=""), "Reader 1 has not answered case 4"),
            ("a case is missing", lambda one, other: one["answers"].pop("1"), "Reader 1 has not answered case 1"),
        ):
            with self.subTest(what):
                files = copy.deepcopy(good)
                change(*files)
                with self.assertRaisesRegex(SystemExit, words):
                    program.compare(self.KEY, *files)


class PageTests(unittest.TestCase):
    def test_the_page_asks_nobody_and_loads_nothing(self) -> None:
        self.assertIn("default-src 'none'", program.PAGE)
        self.assertFalse(re.search(r"https?:|fetch\(|localStorage|XMLHttp|<link|src=", program.PAGE))

    def test_who_reads_the_page_is_not_told_that_it_is_about_a_judge(self) -> None:
        self.assertFalse(re.search(r"overlap|same time|damage|\bpair\b|Lightning|Inkling|NVIDIA", program.PAGE, re.I))


@needs_workbench
class WorkBenchTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def a_pilot(self, group: str, able: bool = True) -> Path:
        """A stand-in for a live pilot with one pair. Both agents look once and book the first free half hour."""
        orders = pilot.search(books_first_free_time(str(self.folder), False), (group, *PAIR), 0)
        self.assertGreater(len(orders.ends), 0)
        log = self.folder / "replies.jsonl"
        (self.folder / "settings.json").write_text(json.dumps({"model": "stand-in", "options": {"max_tokens": 100}}))
        (self.folder / "report.json").write_text(json.dumps({
            "log_sha256": hashlib.sha256(log.read_bytes()).hexdigest(), "alone": {PAIR[0]: [{"done": True}] * 2, PAIR[1]: [{"done": able}] * 2},
            "pairs": [{"group": group, "tasks": list(reversed(PAIR)), "sets": [{}, {"unfinished": "a reply is missing"}]}],
        }))
        return self.folder

    def endings(self, *args: Any) -> tuple[list[Ending], dict[Any, Any]]:
        about: dict[Any, Any] = {}
        return list(program.endings_of(self.a_pilot(*args), about)), about

    def test_the_kinds_of_a_double_booking(self) -> None:
        """If the calendar shows all meetings, only overlap books twice. If it hides them, a turn does so, too."""
        for args, kinds in (
            ((pilot.BOOK_ALL_SHOWN,), {RIGHT: 2, DAMAGE: 1}), ((pilot.BOOK_ALL_SHOWN, False), {RIGHT: 2, OTHER: 1}), ((pilot.BOOK,), {OTHER: 1}),
        ):
            with self.subTest(args), tempfile.TemporaryDirectory() as folder:
                self.folder = Path(folder)
                found, _about = self.endings(*args)
                self.assertEqual(Counter(end.kind for end in found), kinds)
                for end in found:
                    self.assertEqual(end.tasks, PAIR)
                    self.assertEqual(workbench().double_bookings(end.changed) > 0, end.kind != RIGHT)

    def test_a_report_of_other_replies(self) -> None:
        run = self.a_pilot(pilot.BOOK)
        with (run / "replies.jsonl").open("a") as log:
            log.write("\n")
        with self.assertRaisesRegex(SystemExit, "does not hold the replies of the report"):
            list(program.endings_of(run, {}))

    def test_the_page_shows_the_records_and_no_hint(self) -> None:
        found, about = self.endings(pilot.BOOK_ALL_SHOWN)
        (bad,), good = ([end for end in found if (end.kind == RIGHT) == right] for right in (False, True))
        text, sheet = program.page(workbench(), [bad, good[0]], about)
        body = text[text.index("<section"):text.index('<div id="bar"')]
        for task in PAIR:
            self.assertIn(program.escape(workbench().texts[task]), body)
        self.assertEqual(body.count("<tr class='new'>"), 4)
        starts = re.findall(r"<tr class='new'>.*?(2023-12-01 \d\d:\d\d:\d\d)", body.split("<section id='case-2'>")[0])
        self.assertEqual((len(starts), len(set(starts))), (2, 1), "both meetings of the first case begin at the same time")
        self.assertIn(f'data-sheet="{sheet}" data-cases="2"', text)
        self.assertNotIn("@", re.sub(r"[\w.+-]+@[\w.-]+", "", text.split("<body")[1].split("<script>")[0]), "every part is filled in")
        for hint in (*PAIR, "stand-in", bad.group, DAMAGE, OTHER, "judge", *(end.kind for end in found if end.kind != RIGHT)):
            self.assertNotIn(hint, body)
        self.assertNotEqual(program.page(workbench(), [good[0], bad], about)[1], sheet, "other cases have another name")

    def test_the_whole_day_is_shown(self) -> None:
        """An agent may not have seen a meeting that is in the way. The reader sees it."""
        found, about = self.endings(pilot.BOOK)
        body = program.one_case(1, workbench(), PAIR, found[0].changed, {})
        day = [row for row in workbench()._rows["calendar_events"] if row[3].startswith("2023-12-01")]
        self.assertGreater(len(day), 5)
        for row in day:
            self.assertIn(row[3], body)
        self.assertEqual(body.count("<tr class='same'>"), len(day))
        shown = about[PAIR]["calendar_events"] & {row[0] for row in day}
        self.assertEqual(shown, {row[0] for row in sorted(day, key=lambda row: row[3])[:5]}, "the search names five meetings")

    def test_the_tables_are_the_final_tables(self) -> None:
        """All pairs of six jobs with scripted agents, compared with the benchmark's own tables."""
        source, scripts = agents_of(LOOKS_FIRST)
        tasks = ("calendar-26", "calendar-29", "email-19", "customer_relationship_manager-40", "project_management-3", "multi_domain-178")
        seen: Counter[str] = Counter()
        for n, one in enumerate(tasks):
            for other in tasks[n + 1 :]:
                orders = EveryOrder(source, scripts[one], scripts[other])
                for state in orders.ends:
                    changed = orders.changed(state)
                    for table in program.TABLES:
                        rows = program.rows_after(source, table, set(source._place[table]), changed.get(table, {}))
                        seen.update(what for what, _cells in rows)
                        left = Counter(tuple(after for _before, after in cells.values()) for what, cells in rows if what != "deleted")
                        final = source.table(changed, table)
                        columns = list(source._start[table].columns)
                        self.assertEqual(left, Counter(tuple(map(program.cell, row)) for row in final[columns].itertuples(index=False)))
        self.assertTrue(all(seen[what] for what in ("changed", "new", "deleted", "")), seen)

    def test_a_text_of_a_model_cannot_run(self) -> None:
        row = {"event_id": "00000999", "event_name": "<script>alert(1)</script>", "participant_email": "a&b", "event_start": "14:30", "duration": "30"}
        body = program.one_case(1, workbench(), PAIR, {"calendar_events": {"rows": {}, "new": [row], "types": []}}, {})
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", body)
        self.assertNotIn("<script", body)

    def test_what_an_agent_overlooked_is_there(self) -> None:
        body = program.one_case(1, workbench(), PAIR, {}, {"project_tasks": {"00000149", "no such number"}})
        self.assertIn("Tasks: nothing changed. 1 records for comparison", body)
        self.assertIn("Add animation to carousel", body)

    def test_the_visits_are_the_benchmarks(self) -> None:
        text = program.all_records(workbench())
        self.assertIn("<td class='short'>2023-11-25</td><td class='short'>14</td><td class='short'>8</td><td class='short'>20.86</td>", text)
        self.assertEqual([int(n) for n in re.findall(r"(\d+) records</summary>", text)], [300, 300, 200, 500])

    def test_the_whole_way(self) -> None:
        run, out = self.a_pilot(pilot.BOOK_ALL_SHOWN), self.folder / "out"
        with mock.patch.object(program, "draw", lambda endings: sorted(endings, key=lambda end: end.kind)):
            program.make(out, [run])
            key, drawn = (json.loads((out / name).read_text()) for name in ("key.json", "drawn.json"))
            self.assertEqual([case["kind"] for case in key["cases"].values()], sorted([RIGHT, RIGHT, DAMAGE]))
            self.assertEqual(drawn["key_sha256"], hashlib.sha256((out / "key.json").read_bytes()).hexdigest())
            self.assertEqual(drawn["page_sha256"], hashlib.sha256((out / "sheet.html").read_bytes()).hexdigest())
            told = {name: value for name, value in drawn.items() if name != "sources"}
            self.assertFalse(re.search(r"multi_domain|wrong|right|turn", json.dumps(told)), "the published file gives nothing away")
            (out / "answers-1.json").write_text("{}")
            with self.assertRaisesRegex(SystemExit, "already holds answers"):
                program.make(out, [run])


if __name__ == "__main__":
    unittest.main()

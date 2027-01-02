"""What do the booking tasks of WorkBench ask for? (scripts/check_double_bookings.py)"""
from __future__ import annotations

import json
import sys
import unittest
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
for folder in ("src", "scripts"):
    if str(REPO_ROOT / folder) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / folder))

from check_double_bookings import OUT, PAIRS, by_request, clashes, kinds
from study_after_news import FREE, MOVES, NAMED, OTHER, asks_for
from order_study.databases import database
from study_recorded_runs import TWICE
from test_recorded_runs import needs_workbench


class RequestTests(unittest.TestCase):
    def test_made_up_requests(self) -> None:
        for says, kind in (
            ("If so, book a meeting with them at the earliest time I'm free tomorrow", FREE), ("Also schedule a meeting with them at the first time I can do tomorrow", FREE),
            ("Create a 1.5 hour event called Planning on December 8 at 3:30", NAMED), ("Push back my first meeting with them by 30 minutes", MOVES),
            ("Cancel my next meeting with them", OTHER), ("Is there a free printer? Then send them an email", OTHER), ("Did I already schedule a meeting with them? If not, send them an email", OTHER),
        ):
            self.assertEqual(asks_for(says), kind, says)

    def test_only_pairs_with_two_meetings_count(self) -> None:
        rows = [{"database": "workbench", "tasks": ["a", "b"], "what_is_wrong": [TWICE]}, {"database": "workbench", "tasks": ["a", "c"], "what_is_wrong": ["other"]}, {"database": "slack", "tasks": ["a", "b"]}]
        self.assertEqual(by_request(rows, {"a": NAMED, "b": FREE, "c": OTHER}), {f"{FREE} / {NAMED}": 1})


@needs_workbench
class WorkBenchTests(unittest.TestCase):
    def test_the_record_is_what_the_program_says(self) -> None:
        found, kind = json.loads(OUT.read_text()), kinds()
        self.assertEqual(found["tasks"], dict(Counter(kind.values())))
        self.assertEqual(found["pairs_of_the_recorded_runs_with_two_meetings_at_one_time"], by_request(json.loads(PAIRS.read_text()), kind))

    def test_the_calendar_is_the_users_own(self) -> None:
        """No column names a room, and at the start no two meetings are at one time."""
        tools = database("workbench").tools
        self.assertEqual(set(tools.table({}, "calendar_events").columns), {"event_id", "event_name", "participant_email", "event_start", "duration"})  # type: ignore[attr-defined]
        self.assertEqual(tools.double_bookings({}), 0)  # type: ignore[attr-defined]

    def test_two_tasks_that_ask_for_a_free_time_get_one(self) -> None:
        kind = kinds()
        some = [task for task in kind if kind[task] == FREE]
        self.assertEqual({clashes((one, other)) for one, other in zip(some[:4], some[-4:])}, {0})


if __name__ == "__main__":
    unittest.main()

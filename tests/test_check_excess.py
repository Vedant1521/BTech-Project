"""The stand-in of scripts/check_excess.py has to use the numbers that it is told, and the record has to say what the pages say."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from check_excess import area, heard, with_numbers


class NumberTests(unittest.TestCase):
    def test_an_agent_uses_the_number_that_it_was_told_last(self) -> None:
        known = heard({}, "calendar_create_event", "00000300", "00000301")
        self.assertEqual(with_numbers("calendar_delete_event", {"event_id": "00000300"}, known), {"event_id": "00000301"})
        known = heard(known, "calendar_create_event", "00000300", "00000300")
        self.assertEqual(with_numbers("calendar_delete_event", {"event_id": "00000300"}, known), {"event_id": "00000300"})

    def test_each_area_has_its_own_numbers(self) -> None:
        known = heard({}, "calendar.create_event", "00000300", "00000301")
        self.assertEqual(area("project_management.create_task"), area("project_management_delete_task"))
        self.assertEqual(with_numbers("project_management_delete_task", {"task_id": "00000300"}, known), {"task_id": "00000300"})

    def test_only_numbers_of_records_change(self) -> None:
        known = heard({}, "project_management_create_task", "00000300", "00000301")
        given = {"task_id": "00000300", "new_value": "00000300", "field": "task_name"}
        self.assertEqual(with_numbers("project_management_update_task", given, known), {**given, "task_id": "00000301"})
        self.assertEqual(heard({}, "email_send_email", "Email sent successfully.", "Recipient not found."), {})


class RecordTests(unittest.TestCase):
    RECORD = json.loads((ROOT / "runs/order-study-sizing/excess-check.json").read_text(encoding="utf-8"))["models"]

    def test_the_study_looked_at_every_pair(self) -> None:
        for model, found in self.RECORD.items():
            self.assertEqual(found["pairs in which a run differs"]["left_out_by_the_study"], 0, model)
            for kind in ("every_run", "both_right"):
                one = found[kind]
                with self.subTest(model=model, kind=kind):
                    self.assertEqual(one["pairs"], one["pairs_of_the_study"])
                    low, high = one["interval_95_for_these_tasks"]
                    self.assertEqual(one["holds_the_truth"], low <= one["true_in_100,000"] <= high)


if __name__ == "__main__":
    unittest.main()

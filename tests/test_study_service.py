"""Step 4.16, rule 2: does the service give new replies, and does it keep nothing back? With services made up for this."""
from __future__ import annotations

import sys
import tempfile
import unittest
from itertools import count
from pathlib import Path
from typing import Any
from unittest import mock

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
for folder in ("src", "scripts", "tests"):
    if str(REPO_ROOT / folder) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / folder))

import study_service
from live_agents.k1 import Limits
from run_order_study import Context, Study, follow_stage
from study_service import about, check_service


def service(message: Any, thoughts: int = 5, remembers: bool = False) -> httpx.MockTransport:
    """`message` makes a reply from its number. This service may give the reply that it gave to the same request before."""
    numbers, old = count(), {}  # type: ignore[var-annotated]

    def answer(request: httpx.Request) -> httpx.Response:
        if remembers and request.content in old:
            return httpx.Response(200, json=old[request.content])
        call = {"id": f"id-{(n := next(numbers))}", "type": "function", "function": {"name": "look", "arguments": '{"item": "apples"}'}}
        usage = {"prompt_tokens": 9, "completion_tokens": 7, "total_tokens": 16, "completion_tokens_details": {"reasoning_tokens": thoughts}}
        old[request.content] = {"model": "stand-in", "usage": usage, "choices": [{"finish_reason": "tool_calls", "message": {"role": "assistant", "content": None, "tool_calls": [call], **message(n)}}]}
        return httpx.Response(200, json=old[request.content])

    return httpx.MockTransport(answer)


def new_thoughts(n: int) -> dict[str, Any]:
    return {"reasoning_content": f"thought {n}", "refusal": None, "annotations": []}


class ServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name)

    def stage(self, transport: httpx.MockTransport, minutes: float = 0) -> dict[str, Any]:
        with httpx.Client(base_url="https://stand-in.invalid/v1", transport=transport) as client:
            study = Study(by_group=True, booking_apart=True, most_requests=300, service_requests=12, service_minutes=minutes)
            at = Context(self.out, study, ["practice"], "stand-in", {"max_tokens": 9}, label="test", parallel=3)
            at.client, at.limits = client, Limits(0, 10**6, 0, 0)
            return follow_stage(at, "service")

    def test_a_good_service(self) -> None:
        found = self.stage(service(new_thoughts))
        self.assertEqual((found["gate"], found["requests"], found["same_reply_again"], found["replies_with_thoughts"], found["replies"]), ("passed", 12, 0, 24, 24))
        check_service(self.out)
        self.assertEqual(self.stage(service(new_thoughts))["attempts"], 24)  # nothing is asked twice

    def test_a_service_that_gives_old_replies(self) -> None:
        found = self.stage(service(new_thoughts, remembers=True))
        self.assertEqual((found["gate"], found["same_reply_again"], found["with_the_same_ids"]), ("not passed: every second reply is the first one again", 12, 12))
        with self.assertRaisesRegex(SystemExit, "every second reply is the first one again"):
            check_service(self.out)

    def test_a_model_that_always_says_the_same(self) -> None:
        found = self.stage(service(lambda _n: {"reasoning_content": "Look first."}))
        self.assertEqual((found["gate"], found["same_reply_again"], found["with_the_same_ids"]), ("not passed: every second reply is the first one again", 12, 0))

    def test_thoughts_that_are_kept_back(self) -> None:
        found = self.stage(service(lambda n: {"content": f"text {n}"}))
        self.assertEqual((found["gate"], found["replies_that_hold_back_their_thoughts"]), ("not passed: 24 replies hold back their thoughts", 24))

    def test_a_service_without_thoughts(self) -> None:
        found = self.stage(service(lambda n: {"content": f"text {n}"}, thoughts=0))
        self.assertEqual((found["gate"], found["replies_with_thoughts"]), ("passed", 0))

    def test_a_field_that_our_requests_leave_out(self) -> None:
        found = self.stage(service(lambda n: {**new_thoughts(n), "signature": "abc"}))
        self.assertEqual(found["gate"], "not passed: our requests leave out signature")

    def test_what_is_left_of_the_wait_when_the_program_starts_again(self) -> None:
        now = [1000.0]
        with mock.patch.object(study_service.time, "time", lambda: now[0]), mock.patch.object(study_service.time, "sleep", side_effect=KeyboardInterrupt) as sleep, self.assertRaises(KeyboardInterrupt):
            self.stage(service(new_thoughts), minutes=5)
        sleep.assert_called_once_with(300.0)
        now[0] += 200
        with mock.patch.object(study_service.time, "time", lambda: now[0]), mock.patch.object(study_service.time, "sleep") as sleep:
            self.assertEqual(self.stage(service(lambda n: new_thoughts(n + 100)), minutes=5)["replies"], 24)
        sleep.assert_called_once_with(100.0)

    def test_nothing_starts_before_the_test(self) -> None:
        with self.assertRaisesRegex(SystemExit, "nothing yet"):
            check_service(self.out)

    def test_thoughts_that_only_show_in_the_total(self) -> None:
        entry = {"message": {"role": "assistant", "content": "Hi"}, "usage": {"prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 40}, "ms": 1}
        self.assertEqual(about([[entry], [{**entry, "message": {**entry["message"], "content": "Hello"}}]])["replies_that_hold_back_their_thoughts"], 2)  # type: ignore[dict-item]


if __name__ == "__main__":
    unittest.main()

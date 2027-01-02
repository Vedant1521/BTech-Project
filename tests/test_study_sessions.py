"""The order study in several sessions, each of which can end at any moment (rule 23 of the draft)."""
from __future__ import annotations

import contextlib
import io
import json
import math
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unittest
from collections import Counter
from itertools import combinations
from pathlib import Path
from typing import Any
from unittest import mock

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]

import on_kaggle as machine
import rehearse_sessions as rehearsal
import run_order_study as program
import send_to_kaggle as sender
import study_sessions
from live_agents import files
from live_agents.k1 import Limits, ReplyLog
from order_study import practice
from order_study.databases import NAMES, database
from run_order_study import Context, Study, follow_stage, follow_stages
from run_own_model import SeededReplies
from study_sessions import OnThisMachine, Start, TimeIsUp, check_own_server
from study_together import FRESH, TOGETHER, RunLog
from test_kaggle_trial import on_kaggle
from test_study_together import Slow, before_the_choice
from workflow_specs.original_tools import BENCHMARKS

NAME = "practice"
NEEDS_BENCHMARKS = unittest.skipUnless(all((BENCHMARKS / name).is_dir() for name in ("WorkBench", "tau2-bench", "agentdojo")), "needs the benchmarks, see scripts/get_benchmarks.sh")


class WithFolder(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)


class FileTests(WithFolder):
    def test_a_line_cut_anywhere(self) -> None:
        whole, path = b'{"a": 1}\n{"b": "\xc3\xa4"}\n', self.folder / "log"
        for size in range(len(whole) + 1):
            path.write_bytes(whole[:size])
            left = whole[: 0 if size < 9 else 9 if size < len(whole) else len(whole)]
            self.assertEqual((files.mend(path), path.read_bytes()), (size - len(left), left))
            self.assertEqual(files.mend(path), 0)
        self.assertEqual(files.mend(self.folder / "none"), 0)
        self.assertFalse((self.folder / "none").exists())

    def test_never_half_of_a_file(self) -> None:
        path = self.folder / "new" / "a.json"
        files.write_whole(path, "old")
        with mock.patch.object(Path, "write_text", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            files.write_whole(path, "new")
        with mock.patch.object(files.os, "replace", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            files.write_whole(path, "new")
        self.assertEqual(path.read_text(), "old")
        files.write_whole(path, "new")
        self.assertEqual((path.read_text(), [one.name for one in path.parent.iterdir()]), ("new", ["a.json"]))


class StartTests(WithFolder):
    def test_every_start_is_noted_and_mends_the_logs(self) -> None:
        with mock.patch.dict(os.environ, {"OUR_COMMIT": "abc"}):
            Start(self.folder, 1, ["alone"])
        (self.folder / "replies.jsonl").write_text('{"key": 1}\n{"ke')
        (self.folder / "together.jsonl").write_text('{"run": "x"}\n')
        with (self.folder / "starts.jsonl").open("a") as out:
            out.write('{"star')
        second = Start(self.folder, 2, ["alone", "forecast"])
        second.ended("time is up")
        self.assertEqual((self.folder / "replies.jsonl").read_text(), '{"key": 1}\n')
        lines = [{key: value for key, value in line.items() if key != "time"} for line in Start.lines(self.folder)]
        self.assertEqual(lines, [
            {"start": 1, "machine": 1, "commit": "abc", "stages": ["alone"], "bytes_cut_off": {}},
            {"start": 2, "machine": 2, "commit": "", "stages": ["alone", "forecast"], "bytes_cut_off": {"replies.jsonl": 4, "starts.jsonl": 6}},
            {"start": 2, "ended": "time is up"},
        ])
        self.assertEqual(Start(self.folder, 2, []).number, 3)

    def test_our_own_server_only(self) -> None:
        for url in ("https://example.invalid/v1", "http://10.0.0.1:80/v1", None):
            with mock.patch.object(study_sessions, "probe", side_effect=AssertionError("asked")), self.assertRaisesRegex(SystemExit, "a server on this machine"):
                check_own_server(self.folder, 1, url, "m", {})
        here = "http://127.0.0.1:1/v1"
        with mock.patch.object(study_sessions, "probe", return_value={"named model answers": "another answered"}), self.assertRaisesRegex(SystemExit, "another answered"):
            check_own_server(self.folder, 1, here, "m", {})
        self.assertFalse(json.loads((self.folder / "probe.json").read_text())["passed"])
        with mock.patch.object(study_sessions, "probe", return_value={"named model answers": ""}) as probe:
            for start in (2, 3):  # each start asks anew, because it is another server
                client, limits = check_own_server(self.folder, start, here, "m", {})
        self.assertEqual([call.args[0].name for call in probe.call_args_list], ["start-2.jsonl", "start-3.jsonl"])
        self.assertEqual((client["base_url"], limits.usd, limits.price(10**6, 10**6)), (here, 0.0, 0.0))

    def test_every_reply_says_where_it_was_made(self) -> None:
        sent: list[dict[str, Any]] = []

        def answer(request: httpx.Request) -> httpx.Response:
            sent.append(json.loads(request.content))
            return practice.chat_reply("m", [])

        with httpx.Client(base_url="http://127.0.0.1/v1", transport=httpx.MockTransport(answer)) as client:
            model = OnThisMachine(ReplyLog(self.folder / "replies.jsonl"), "m", {"max_tokens": 5}, client=client, limits=Limits(0.0, 10, 0.0, 0.0), machine=7, study="order-study")
            entries = [model.reply([{"role": "user", "content": "x"}], [], {"workflow": "w", "agent": "a", "position": 0}, number) for number in (0, 0, 1)]
        self.assertEqual([entry["machine"] for entry in entries], [7, 7, 7])
        self.assertEqual((len(sent), len({body["seed"] for body in sent})), (2, 2))

    def test_no_study_sends_the_seeds_of_another_one(self) -> None:
        """The trials sent some of the same requests, with the same numbers of reply sets."""
        seeds: list[int] = []

        def answer(request: httpx.Request) -> httpx.Response:
            seeds.append(json.loads(request.content)["seed"])
            return practice.chat_reply("m", [])

        with httpx.Client(base_url="http://127.0.0.1/v1", transport=httpx.MockTransport(answer)) as client:
            def ask(kind: type[SeededReplies], name: str, **more: Any) -> None:
                model = kind(ReplyLog(self.folder / name), "m", {"max_tokens": 5}, client=client, limits=Limits(0.0, 10, 0.0, 0.0), **more)
                for number in range(3):
                    model.reply([{"role": "user", "content": "x"}], [], {"workflow": "w", "agent": "a", "position": 0}, number)

            ask(SeededReplies, "trial.jsonl")
            for study in ("order-study", "technical-test", "order-study"):
                ask(OnThisMachine, f"{study}-{len(seeds)}.jsonl", machine=1, study=study)
        trial, study, test, again = (seeds[n : n + 3] for n in range(0, 12, 3))
        self.assertEqual(len({*trial, *study, *test}), 9)
        self.assertEqual(study, again, "after a stop, a study goes on with its own seeds")


class StudyInSessions(WithFolder):
    """The small store in this process, with two sessions of question L2."""

    def study(self, folder: Path | None = None, transport: httpx.BaseTransport | None = None, **settings: Any) -> Context:
        client = httpx.Client(base_url="http://127.0.0.1/v1", transport=transport or Slow(lambda _task, _told: 0.0005))
        self.addCleanup(client.close)
        some: dict[str, Any] = {"sets_alone": 1, "live_runs": 16, "fewest_live_pairs": 4, "live_pairs": 4, "fresh_runs_alone": 16, "sessions": 2, "forecast_timings": 5, "fewest_starts": 2, "pairs_of_each_group": 1, "runs_beside": 2, "runs_again": 6, **settings}
        at = Context(folder or self.folder, Study(by_group=True, booking_apart=True, most_requests=300, **some), [NAME], "stand-in", {"max_tokens": 10}, label="test", parallel=8, workers=2)
        at.client, at.limits, at.machine = client, Limits(0.0, 10**7, 0.0, 0.0), 1
        return at

    def prepared(self, **settings: Any) -> Context:
        at = self.study(**settings)
        before_the_choice(at)
        follow_stage(at, "choose")
        return at

    def on_new_machines(self, at: Context) -> dict[str, Any]:
        """A session of question L2 that has not begun yet needs a machine that has made no other one."""
        while True:
            try:
                return follow_stage(at, "together")
            except TimeIsUp as why:
                self.assertIn("needs a machine that is started for it", str(why))
                at = self.on_machine(at.out, (at.machine or 0) + 1)

    def on_machine(self, folder: Path, number: int) -> Context:
        at = self.study(folder)
        at.machine = number
        return at


class TimeTests(StudyInSessions):
    def test_what_has_begun_is_finished_and_nothing_else_begins(self) -> None:
        at, begun, ended = self.study(), [], []
        two, lock = threading.Event(), threading.Lock()

        def work(job: int) -> None:
            with lock:
                begun.append(job)
                if len(begun) == 2:
                    at.until = 0  # too late to matter: the moment was fixed when the step began
                    clock.return_value = 101.0
                    two.set()
            self.assertTrue(two.wait(30))
            ended.append(job)

        at.until = 100.0
        with mock.patch.object(study_sessions.time, "time", return_value=99.0) as clock, contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(TimeIsUp, "^8 of 10 jobs"):
                at.ask(work, list(range(10)), [NAME], parallel=2)
        self.assertEqual((sorted(begun), sorted(ended)), ([0, 1], [0, 1]))

    def test_no_stage_after_the_time_is_up(self) -> None:
        at = self.study()
        at.until = time.time() - 1
        with mock.patch.object(program, "follow_stage", side_effect=AssertionError("it began")), self.assertRaisesRegex(TimeIsUp, "`alone` has not begun"):
            follow_stages(at, ["alone", "forecast"], None)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_a_session_begins_only_if_there_is_time_for_all_of_it(self) -> None:
        """Its forecast and its overlapping runs have to come from the same machine. But one that has begun goes on."""
        at = self.prepared()
        at.until, at.hours_for_a_session = time.time() + 1800, 1.0
        before = len(at.model.log.replies)
        with self.assertRaisesRegex(TimeIsUp, "Session 1 would need up to 1 hours"):
            follow_stage(at, "together")
        self.assertEqual((len(at.model.log.replies), (self.folder / "together.jsonl").exists()), (before, False))

        # One fresh reply of the second session is enough: then that one goes on, and the first one still does not begin.
        some = json.loads((self.folder / "choose.json").read_text())["pairs"][0]
        entry = next(entry for entry in at.model.log.replies.values() if entry["agent"] == some["tasks"][0])
        for draw, words in ((FRESH + some["fresh_sets"] // 2, "Session 1 "), (FRESH, "Session 2 ")):
            at.model.log.add({**entry, "key": f"{entry['key'].rsplit('/', 1)[0]}/{draw}", "draw": draw})
            with self.assertRaisesRegex(TimeIsUp, words) if draw != FRESH else contextlib.nullcontext(), contextlib.redirect_stdout(io.StringIO()):
                found = follow_stage(at, "together")
        self.assertEqual(found["summary"][NAME]["runs"], 16)

    def test_each_session_needs_a_machine_of_its_own(self) -> None:
        at = self.prepared()
        with self.assertRaisesRegex(TimeIsUp, "Session 2 of question L2 needs a machine that is started for it, and this one has made another session already"):
            follow_stage(at, "together")
        self.assertEqual(set(RunLog(self.folder / "together.jsonl").sessions), {0})
        found = self.on_new_machines(at)
        self.assertEqual((found["machines_of_each_session"], found["machines_started"]), ([[1], [2]], 2))
        self.assertEqual(found["summary"][NAME]["errors"]["machines_started"], 2)

    def test_it_says_which_sessions_were_made_on_two_machines(self) -> None:
        at = self.prepared()
        with self.assertRaisesRegex(TimeIsUp, "needs a machine"):
            follow_stage(at, "together")
        at = self.on_machine(self.folder, 2)
        lines = 0

        class Stops(RunLog):  # the time is up after three runs of the second session
            def add(self, entry: dict[str, Any]) -> None:
                nonlocal lines
                super().add(entry)
                lines += entry.get("session") == 1 or 0 < lines < 4 and "acts" in entry
                if lines == 4:
                    at.until = 0.0

        with mock.patch("study_together.RunLog", Stops), mock.patch.object(program, "unless_late", lambda work, _until: study_sessions.unless_late(work, Moving(at))):
            with self.assertRaises(TimeIsUp), contextlib.redirect_stdout(io.StringIO()):
                follow_stage(at, "together")
        found = follow_stage(self.on_machine(self.folder, 3), "together")
        self.assertEqual((found["machines_of_each_session"], found["machines_started"], found["runs_that_were_cut_off"]), ([[1], [2, 3]], 2, 0))
        self.assertEqual(found["summary"][NAME]["runs"], 16)


class Moving(float):
    """The moment at which nothing new starts, also if it changes while a step is going on."""

    def __new__(cls, at: Context) -> Moving:
        return super().__new__(cls, 0)

    def __init__(self, at: Context) -> None:
        self.at = at

    def __gt__(self, now: float) -> bool:  # `now < until` asks this first, because it is the more special type
        return now < self.at.until


class StageTests(StudyInSessions):
    def test_finished_stages_are_left_out(self) -> None:
        at, followed = self.study(), []

        def follow(_at: Context, stage: str, _sample: Any) -> dict[str, Any]:
            followed.append(stage)
            files.write_whole(self.folder / f"{stage}.json", "{}")
            return {}

        with mock.patch.object(program, "follow_stage", follow), contextlib.redirect_stdout(io.StringIO()):
            follow_stages(at, ["alone"], None)
            follow_stages(at, ["alone", "forecast"], None)
            self.assertEqual(followed, ["alone", "forecast"])
            follow_stages(at, ["alone"], None)  # on its own, it is worked out again
            self.assertEqual(followed, ["alone", "forecast", "alone"])

    def test_the_service_comes_first_here_too(self) -> None:
        at = self.study()
        with mock.patch.object(program, "follow_stage", return_value={}), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(SystemExit, "Run the stage `service` first"):
                follow_stages(at, ["service", "alone"], None, needs_service=True)
            (self.folder / "service.json").write_text('{"gate": "passed"}')
            follow_stages(at, ["service", "forecast", "alone"], None, needs_service=True)

    def test_no_live_request_on_our_own_machine_before_the_rules_are_frozen(self) -> None:
        words = ["alone", "--out", str(self.folder), "--model", "m", "--base-url", "http://127.0.0.1:9/v1", "--machine", "1", "--study", json.dumps(sender.AGREED)]
        with mock.patch.object(sys, "argv", ["run_order_study.py", *words]), mock.patch.dict(os.environ, {"PYTHONHASHSEED": "0"}), mock.patch.object(httpx, "Client", side_effect=AssertionError("a client was made")):
            with mock.patch.object(program, "PROTOCOL", ROOT / "docs" / "none.md"), self.assertRaisesRegex(SystemExit, "rules are not frozen"):
                program.main()
            rules = ROOT / "docs" / "order-study-rules-draft.md"  # it names neither a model nor its settings in the form that counts
            with mock.patch.object(program, "PROTOCOL", rules), mock.patch.object(program, "asdict", return_value={}), mock.patch.object(Path, "read_text", return_value="**Study: `{}`**"):
                with self.assertRaisesRegex(SystemExit, r"\*\*Model: m\*\*"):
                    program.main()

    def test_a_rehearsal_does_not_reach_a_real_model(self) -> None:
        """If a real model runs on this machine, it answers under another name."""
        real = httpx.MockTransport(lambda _request: practice.chat_reply("a-real-model", [("parcel_status", {"parcel_id": "P-17"})]))
        words = ["alone", "--out", str(self.folder), "--rehearse", "--base-url", "http://127.0.0.1:9/v1", "--machine", "1", "--databases", NAME, "--options", '{"max_tokens": 100}', "--study", json.dumps(sender.AGREED)]
        make = httpx.Client
        with mock.patch.object(sys, "argv", ["run_order_study.py", *words]), mock.patch.dict(os.environ, {"PYTHONHASHSEED": "0"}), mock.patch.object(httpx, "Client", lambda **some: make(**some, transport=real)):
            with self.assertRaisesRegex(SystemExit, "a-real-model answered"):
                program.main()
        self.assertFalse((self.folder / "replies.jsonl").exists())


class KilledTests(StudyInSessions):
    def test_killed_at_any_moment(self) -> None:
        """All files as they were at some moment, the last line perhaps cut off. The study goes on from there and loses nothing that was stored."""
        at = self.prepared()
        ready = {path.relative_to(self.folder): path.read_bytes() for path in self.folder.rglob("*") if path.is_file()}
        written: list[tuple[Path, bytes, bool]] = []  # file, bytes, and whether they go to its end
        lock = threading.Lock()

        def noted(add: Any) -> Any:
            def adds(log: Any, entry: dict[str, Any]) -> None:
                with lock:
                    before = log.path.stat().st_size if log.path.exists() else 0
                    add(log, entry)
                    written.append((log.path.relative_to(self.folder), log.path.read_bytes()[before:], True))
            return adds

        def write(path: Path, text: str) -> None:
            files.write_whole(path, text)
            written.append((path.relative_to(self.folder), text.encode(), False))

        with mock.patch.object(RunLog, "add", noted(RunLog.add)), mock.patch.object(ReplyLog, "add", noted(ReplyLog.add)), mock.patch("study_together.write_whole", write):
            whole = self.on_new_machines(at)
        forecasts = [n for n, (_path, data, _end) in enumerate(written) if b"forecast_sha256" in data]
        rng = random.Random(5)
        some = {1, len(written) - 1, *(n + shift for n in forecasts for shift in (-1, 0, 1, 2)), *rng.sample(range(len(written)), 6)}
        for number in sorted(some):
            folder = self.folder / "copies" / str(number)
            state = dict(ready)
            for path, data, to_the_end in written[:number]:
                state[path] = (state.get(path, b"") if to_the_end else b"") + data
            path, data, to_the_end = written[number]
            if to_the_end:  # this one was being written
                state[path] = state.get(path, b"") + data[: rng.randrange(len(data))]
            for path, content in state.items():
                (folder / path).parent.mkdir(parents=True, exist_ok=True)
                (folder / path).write_bytes(content)
            with self.subTest(number, of=len(written)):
                Start(folder, 2, ["together"])
                kept = {name: files.whole_lines(state.get(Path(name), b"")) for name in ("replies.jsonl", "together.jsonl")}
                found = self.on_new_machines(self.on_machine(folder, 9))
                for name, before in kept.items():
                    self.assertTrue((folder / name).read_bytes().startswith(before), name)
                lines = [json.loads(line) for line in kept["together.jsonl"].splitlines()]
                going_on = sum("run" in line and "acts" not in line for line in lines) - sum("acts" in line for line in lines)
                self.assertEqual((found["summary"][NAME]["runs"], found["runs_that_were_cut_off"]), (whole["summary"][NAME]["runs"], going_on))
                self.assertLessEqual(going_on, 4)
                stored = [line["forecast_sha256"] for line in lines if "forecast_sha256" in line]
                self.assertEqual(found["forecasts_sha256"][: len(stored)], stored)
                keys = [line["key"] for line in map(json.loads, (folder / "replies.jsonl").read_text().splitlines())]
                self.assertEqual(max(Counter(keys).values()), 1)
                self.assertEqual(found["summary_of_turns"][NAME]["turns"], 16)


# --- Kaggle


def free_port() -> int:
    """So that two copies of these tests can run at the same time."""
    with socket.socket() as one:
        one.bind(("127.0.0.1", 0))
        return int(one.getsockname()[1])


class MachineTests(WithFolder):
    def test_the_workers_end_with_their_program(self) -> None:
        text = "import subprocess, sys, time\nprint(subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']).pid, flush=True)\ntime.sleep(60)"
        program_there = subprocess.Popen([sys.executable, "-c", text], stdout=subprocess.PIPE, start_new_session=True)
        assert program_there.stdout
        worker = int(program_there.stdout.readline())
        os.kill(worker, 0)
        machine.end(program_there)
        program_there.stdout.close()
        for _ in range(200):  # its new parent has to take note of its end
            if not subprocess.run(["ps", "-o", "stat=", "-p", str(worker)], capture_output=True, text=True).stdout.strip().strip("Z+"):
                break
            time.sleep(0.05)
        else:
            self.fail("the worker goes on")
        machine.end(program_there)  # once more does no harm

    @NEEDS_BENCHMARKS
    def test_three_sessions(self) -> None:
        """The first one has no time at all, the second one finishes the tasks alone, and the third one goes on from there. Without the earlier results, none starts from the beginning."""
        port, packed, small = free_port(), sender.pack(sender.files_here()), json.dumps({**sender.SMALL, "sets_alone": 1})
        study = {
            **sender.TRIALS["study-rehearsal"], "files": [], "try": None,
            "more": ["service", "alone", "forecast", "--rehearse", "--databases", "practice_checks", "--study", small],
        }
        first = on_kaggle(self.folder / "1", packed, port, {**study, "most_hours": 1, "minutes_to_finish": 60})
        self.assertNotIn("problem", first)
        trial = self.folder / "1" / "out" / "trial"
        self.assertEqual([line.get("ended") for line in Start.lines(trial)], [None, "time is up"])
        self.assertFalse((trial / "replies.jsonl").exists())
        for session, earlier, words in ((2, None, "session 2 found the results of 0 earlier sessions"), (1, trial, "session 1 found the results of 1 earlier sessions")):
            refused = on_kaggle(self.folder / f"refused-{session}", packed, port, study, earlier=earlier, session=session)
            self.assertIn(words, refused["problem"])
            self.assertFalse((self.folder / f"refused-{session}" / "out" / "trial").exists())
        for session in (2, 3):
            facts = on_kaggle(self.folder / str(session), packed, port, study, earlier=trial, session=session)
            self.assertNotIn("problem", facts)
            trial = self.folder / str(session) / "out" / "trial"
            self.assertEqual({path.stem for path in trial.glob("*.json")} & set(program.STAGES), {"service", "alone", "forecast"})
        starts = Start.lines(trial)
        self.assertEqual([(line["start"], line.get("machine"), line.get("commit"), line.get("ended")) for line in starts], [
            (1, 1, "our commit", None), (1, None, None, "time is up"), (2, 2, "our commit", None), (2, None, None, "finished"), (3, 3, "our commit", None), (3, None, None, "finished"),
        ])
        self.assertEqual(json.loads((trial / "alone.json").read_text())["revision"], "our commit")
        self.assertEqual({entry["machine"] for entry in ReplyLog(trial / "replies.jsonl").replies.values()}, {2}, "nothing was asked for again")
        said = sender.take_over(self.folder / "2" / "out", self.folder / "here", 2)
        self.assertTrue(any(line.endswith("  replies.jsonl") for line in said) and any(line.endswith("  machines/session-2/facts.json") for line in said), said)
        self.assertEqual({line.split()[1] for line in sender.take_over(self.folder / "3" / "out", self.folder / "here", 3)} & {"replies.jsonl", "alone.json", "starts.jsonl"}, {"starts.jsonl"})

    @NEEDS_BENCHMARKS
    def test_every_database_works_from_what_goes_out(self) -> None:
        with tarfile.open(fileobj=io.BytesIO(sender.pack(sender.files_here()))) as tar:
            tar.extractall(self.folder, filter="data")
        text = "from order_study.databases import NAMES, database\nprint(*(f'{name}:{len(database(name).tasks)}' for name in NAMES))"
        there = {key: value for key, value in os.environ.items() if key != "BENCHMARKS_DIR"} | {"PYTHONPATH": "src", "PYTHONHASHSEED": "0"}
        said = subprocess.run([sys.executable, "-c", text], cwd=self.folder / ROOT.name, env=there, capture_output=True, text=True, timeout=300)
        self.assertEqual(said.returncode, 0, said.stderr[-2000:])
        self.assertEqual(said.stdout.split(), [f"{name}:{len(database(name).tasks)}" for name in NAMES])
        self.assertIn("workbench:631", said.stdout)  # 690 without those that are there twice


class TakeOverTests(WithFolder):
    def session(self, name: str, **contents: str) -> Path:
        for path, text in contents.items():
            to = self.folder / name / path.replace("__", "/").replace("_", ".")
            to.parent.mkdir(parents=True, exist_ok=True)
            to.write_text(text)
        return self.folder / name

    def test_it_goes_on_from_what_we_have(self) -> None:
        here = self.folder / "here"
        first = self.session("first", trial__replies_jsonl='{"a": 1}\n{"b"', trial__together_jsonl="", trial__alone_json="{}", facts_json="1")
        self.assertEqual(len(sender.take_over(first, here, 1)), 4)
        second = self.session("second", trial__replies_jsonl='{"a": 1}\n{"c": 2}\n', trial__together_jsonl='{"run": 1}\n', trial__alone_json="{}", trial__forecasts__one_json="7", facts_json="2")
        self.assertEqual([line.split()[1] for line in sender.take_over(second, here, 2)], ["machines/session-2/facts.json", "forecasts/one.json", "replies.jsonl", "together.jsonl"])
        self.assertEqual(((here / "replies.jsonl").read_text(), (here / "machines/session-1/facts.json").read_text()), ('{"a": 1}\n{"c": 2}\n', "1"))
        self.assertEqual(sender.take_over(second, here, 2), [], "once more changes nothing")

    def test_a_session_that_kaggle_ended_by_force_is_not_fetched(self) -> None:
        """Kaggle keeps its files, but lets no other session go on from them. So the same session comes again, and it would not fit to these files."""
        first = {"trial__replies_jsonl": '{"a": 1}\n', "trial__starts_jsonl": '{"start": 1}\n'}
        cut_off = {"trial__replies_jsonl": '{"a": 1}\n{"b": 2}\n', "trial__starts_jsonl": '{"start": 1}\n{"start": 2}\n'}
        again = {"trial__replies_jsonl": '{"a": 1}\n{"c": 3}\n', "trial__starts_jsonl": '{"start": 1}\n{"start": 2}\n{"ended": "finished"}\n', "facts_json": "2"}
        there = {1: self.session("first", **first, facts_json="1"), 2: self.session("cut-off", **cut_off)}

        def kaggle(*command: str, **_more: Any) -> str:
            if command[:2] == ("kernels", "output"):
                shutil.copytree(there[int(command[2][-1])], command[4], dirs_exist_ok=True)
            return "username: somebody\n"

        out = self.folder / "here"
        with mock.patch.dict(sender.TRIALS, {"study": {**sender.TRIALS["study"], "folder": str(out)}}), mock.patch.object(sender, "page", side_effect=lambda _name, session: f"page-{session}"), \
                mock.patch.object(sender, "kaggle", side_effect=kaggle), contextlib.redirect_stdout(io.StringIO()):
            sender.fetch("study", 1)
            before = {path: path.read_bytes() for path in out.rglob("*") if path.is_file()}
            with self.assertRaisesRegex(SystemExit, "ended by force.*send it again"):
                sender.fetch("study", 2)
            self.assertEqual({path: path.read_bytes() for path in out.rglob("*") if path.is_file()}, before)
            sender.check_folder(out, 2)
            there[2] = self.session("again", **again)
            sender.fetch("study", 2)
            sender.check_folder(out, 3)
        self.assertEqual((out / "replies.jsonl").read_text(), again["trial__replies_jsonl"])

    def test_anything_else_is_refused_as_a_whole(self) -> None:
        good = {"trial__replies_jsonl": '{"a": 1}\n', "trial__together_jsonl": '{"run": 1}\n', "trial__starts_jsonl": "{}\n", "trial__forecasts__one_json": "7"}
        here = self.folder / "here"
        sender.take_over(self.session("good", **good), here, 1)
        before = {path: path.read_bytes() for path in here.rglob("*") if path.is_file()}
        for n, name in enumerate(good):
            for m, text in enumerate(('{"a": 2}\n', None)):  # other content, or nothing
                changed = {**good, "facts_json": "new", name: text}
                with self.subTest(name, text=text), self.assertRaisesRegex(SystemExit, "Nothing was copied"):
                    sender.take_over(self.session(f"bad-{n}-{m}", **{key: value for key, value in changed.items() if value is not None}), here, 2)
                self.assertEqual({path: path.read_bytes() for path in here.rglob("*") if path.is_file()}, before)


class SendTests(WithFolder):
    def test_what_a_session_shall_do(self) -> None:
        trial = sender.this_time("study", ["alone", "forecast"], 7.5)
        self.assertEqual((trial["more"][:3], trial["most_hours"]), (["alone", "forecast", "--study"], 7.5))
        self.assertEqual(sender.TRIALS["study"]["most_hours"], 11, "only this time")
        for name, stages, hours, words in (("study", [], None, "Say with --stages"), ("qwen", ["alone"], None, "only for the study"), ("study", ["alone"], 11.5, "at most 11"), ("study", ["alone"], 0, "above 0"), ("qwen", [], 6, "at most 5")):
            with self.assertRaisesRegex(SystemExit, words):
                sender.this_time(name, stages, hours)

    def test_the_study_does_not_start_before_its_rules_are_frozen(self) -> None:
        nowhere = {**sender.TRIALS["study"], "rules": "docs/none.md"}
        with mock.patch.dict(sender.TRIALS, {"study": nowhere}), mock.patch.object(sender, "kaggle") as kaggle, self.assertRaisesRegex(SystemExit, "not frozen yet"):
            sender.send("study", 1, ["alone"])
        kaggle.assert_not_called()

    def test_the_command_that_kaggle_will_run(self) -> None:
        """What `on_kaggle.py` puts together has to be a command that the study's program understands, with the settings of the draft."""
        for name in ("study", "study-rehearsal"):
            settings = {**sender.COMMON, **sender.this_time(name, ["service", "alone"], 1), "session": 3}
            asked: list[list[str]] = []

            class Done:
                pid = 0

                def poll(self) -> int:
                    return 0

            def start(command: list[str], **_more: Any) -> Any:
                asked.append(command)
                return Done()

            with mock.patch.multiple(machine, SETTINGS=settings, STARTED=1000.0, serve=lambda _places: Done(), end=lambda _program: None, OUT=self.folder), mock.patch.object(machine.subprocess, "Popen", start), \
                    contextlib.redirect_stdout(io.StringIO()):
                machine.ask({"python": "python", "code": ".", "work": ".", "port": "1", "model": settings["model"]})
            seen: dict[str, Any] = {}
            with mock.patch.object(sys, "argv", asked[0][1:]), mock.patch.dict(os.environ, {"PYTHONHASHSEED": "0"}), \
                    mock.patch.object(program, "Study", side_effect=lambda **some: seen.update(study=some) or Study(**some)), mock.patch.object(program, "PROTOCOL", ROOT / "docs/none.md"), \
                    mock.patch.object(program, "Start", side_effect=lambda out, number, stages: seen.update(out=out, machine=number, stages=stages) or self.fail("seen")):
                with self.assertRaisesRegex(SystemExit, "not frozen") if name == "study" else self.assertRaisesRegex(AssertionError, "seen"):
                    program.main()
            self.assertEqual(asked[0][asked[0].index("--until") + 1], str(1000 + 3600 - 1200))
            self.assertEqual(asked[0][asked[0].index("--machine") + 1], "3")
            if name == "study":
                self.assertEqual(seen["study"], {"by_group": False, "booking_apart": True, "most_requests": 100})
            else:
                self.assertEqual((seen["machine"], seen["stages"], seen["out"]), (3, ["service", "alone"], (self.folder / "trial").resolve()))

    def test_it_leaves_before_kaggle_ends_it(self) -> None:
        self.assertLessEqual(sender.TRIALS["study"]["most_hours"], 11)  # one hour for the start, and Kaggle ends a session after 12
        draft = (ROOT / "docs/order-study-rules-draft.md").read_text(encoding="utf-8")
        parts = [int(number.replace(",", "")) for what in ("fresh runs alone for the forecast", "fresh overlapping runs", "overlapping runs of the 40 other pairs", "real turns", "Both checks of A7 after news") for number in re.findall(rf"\| (?:[\d,]+ )?{what} \| about ([\d,]+) \|", draft)]
        self.assertEqual(len(parts), 5)
        hours = sum(parts) / Study(**sender.AGREED).sessions * 4.4 / 3600  # seconds per request in the trial
        self.assertAlmostEqual(hours, 2.55, 1)
        self.assertLess(hours, float(sender.TRIALS["study"]["more"][-1]))

    def test_no_session_is_left_out_or_made_twice(self) -> None:
        for session in (1, 2, 3):
            for other in {1, 2, 3, 4} - {session}:
                with self.assertRaisesRegex(SystemExit, f"The next session is {session}. "):
                    sender.check_folder(self.folder, other)
            sender.check_folder(self.folder, session)
            sender.check_folder(self.folder, session)  # if it was lost
            (self.folder / f"machines/session-{session}").mkdir(parents=True)

    def test_a_folder_with_another_study_is_refused(self) -> None:
        """The rehearsal on Kaggle once had the folder of an older one, and nobody noticed before its results came back."""
        for file in ("settings.json", "replies.jsonl", "starts.jsonl"):
            out = self.folder / file.partition(".")[0]
            out.mkdir()
            (out / file).write_text("{}\n")
            with self.subTest(file), self.assertRaisesRegex(SystemExit, f"holds {file} of another study"):
                sender.check_folder(out, 1)
        ours = subprocess.check_output(["git", "ls-files", *(trial["folder"] for trial in sender.TRIALS.values() if "folder" in trial)], cwd=ROOT, text=True)
        self.assertEqual(ours, "", "no study on Kaggle may go into a folder of which Git already keeps files")
        with mock.patch.object(sender, "check_folder", side_effect=SystemExit("stop")) as check, mock.patch.object(sender, "check_rules"), mock.patch.object(sender, "kaggle") as kaggle, self.assertRaisesRegex(SystemExit, "stop"):
            sender.send("study", 3, ["alone"])
        check.assert_called_once_with(ROOT / "runs/order-study/qwen", 3)
        kaggle.assert_not_called()

    def test_every_session_that_was_sent_is_noted(self) -> None:
        said = {"config": "username: somebody\n", "kernels": "Kernel version 1 successfully pushed."}
        with mock.patch.object(sender, "ROOT", self.folder), mock.patch.object(sender, "check_rules"), mock.patch.object(sender, "write"), mock.patch.object(sender, "last_commit", return_value="c"), \
                mock.patch.object(sender, "is_private", return_value=True), mock.patch.object(sender, "version_of_our_code", side_effect=[0, 1] * 2), mock.patch.object(sender.time, "sleep"), \
                mock.patch.object(sender, "kaggle", side_effect=lambda *command, **_more: said.get(command[0], "")) as kaggle, contextlib.redirect_stdout(io.StringIO()):
            (self.folder / "runs/order-study/qwen/machines/session-1").mkdir(parents=True)
            for hours in (None, 2.5):  # the first one was lost
                sender.send("study", 2, ["together"], hours)
        pushed = [call.args[-1] for call in kaggle.call_args_list if call.args[:2] == ("kernels", "push")]
        self.assertEqual(pushed, [str(12 * 3600), str(int(3.5 * 3600))])
        lines = [json.loads(line) for line in (self.folder / "runs/order-study/qwen/sent.jsonl").read_text().splitlines()]
        self.assertEqual([(line["session"], line["stages"], line["hours"], line["commit"]) for line in lines], [(2, ["together"], 11, "c"), (2, ["together"], 2.5, "c")])


# --- The rehearsal


class RehearsalTests(WithFolder):
    def test_no_two_agents_of_a_pair_act_at_the_same_moment(self) -> None:
        """Their first replies differ by one to three steps, and all others are multiples of four."""
        source = practice.practice_checks()

        def steps(task: str, told: int, seed: int) -> int:
            talk = [{"role": "system", "content": "x"}, {"role": "user", "content": source.says[task][0]}, *([{"role": "assistant"}, {"role": "tool", "content": "y"}] * told)]
            return rehearsal.steps_of({"messages": talk, "seed": seed})

        same_item = [pair for pair in combinations(source.tasks, 2) if pair[0].split("-")[-1] == pair[1].split("-")[-1]]
        self.assertGreater(len(same_item), 20)
        for one, other in same_item:
            self.assertNotEqual(steps(one, 0, 1) % 4, steps(other, 0, 2) % 4)
        self.assertEqual({steps("look-apples", told, seed) % 4 for told in (1, 2) for seed in range(20)}, {0})
        self.assertEqual({steps("add-5-apples", 0, seed) for seed in range(20)}, {4, 8})

    def test_the_same_seed_brings_the_same_reply(self) -> None:
        with httpx.Client(base_url="http://x/v1", transport=practice.stand_in()) as client:
            def ask(**more: Any) -> list[str]:
                body = {"model": "m", "messages": [{"role": "system", "content": "x"}, {"role": "user", "content": "Pick the shelf 1."}], **more}
                return [client.post("chat/completions", json=body).json()["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"] for _ in range(20)]

            self.assertEqual([len(set(ask(seed=seed))) for seed in range(5)], [1] * 5)
            self.assertGreater(len({ask(seed=seed)[0] for seed in range(20)}), 1)
            self.assertGreater(len(set(ask())), 1)

    def test_the_server_says_how_long_it_takes(self) -> None:
        body = {"model": "m", "seed": 3, "messages": [{"role": "system", "content": "x"}, {"role": "user", "content": practice.practice_checks().says["look-apples"][0]}]}
        started = time.monotonic()
        reply = json.loads(rehearsal.answer_with(rehearsal.stand_in(["practice_checks"]), body, 0.01))
        took, steps = time.monotonic() - started, reply["usage"]["completion_tokens"]
        self.assertEqual((steps, steps % 4), (rehearsal.steps_of(body), 3))
        self.assertGreaterEqual(took, 0.01 * steps)
        self.assertEqual(reply["choices"][0]["message"]["tool_calls"][0]["function"]["name"], "look")

    def test_how_far_an_agent_fell_behind(self) -> None:
        """Three replies of one run take 210, 420 and 250 ms instead of 200, 400 and 250. Another run is 45 ms late at once."""
        rows = [("a", 1, 210, 4), ("a", 1, 420, 8), ("a", 2, 445, 8), ("a", 1, 250, 5), ("b", 1, 400, 8)]
        lines = [{"agent": agent, "draw": draw, "ms": ms, "usage": {"completion_tokens": steps}, "message": {}} for agent, draw, ms, steps in rows]
        with mock.patch.object(rehearsal, "STEP", 0.05):
            for more, behind in (([], 0.9), ([{**lines[0], "ms": 225}], 1.1)):
                (self.folder / "replies.jsonl").write_text("".join(json.dumps(line) + "\n" for line in [*lines, *more, {"probe": 1}]))
                self.assertEqual(rehearsal.furthest_behind(self.folder), behind)

    def test_the_verdict(self) -> None:
        self.assertIsNone(rehearsal.verdict(0, 0.2))
        self.assertIsNone(rehearsal.verdict(0, 3.0), "the same numbers are the same numbers")
        self.assertIn("may be the clock's fault", str(rehearsal.verdict(5, 1.0)))
        self.assertIn("the clock is not the reason", str(rehearsal.verdict(5, 0.9)))
        self.assertIn("1 numbers are different", str(rehearsal.verdict(1, 0.9)), "one is enough")

    def test_it_would_see_a_difference(self) -> None:
        for name in ("one", "other"):
            for stage in rehearsal.STAGES:
                files.write_whole(self.folder / name / f"{stage}.json", json.dumps({"revision": name, "pairs": [{"errors": 1}, {"errors": 2}], "tokens": {"reply": name}}))
        one, other = self.folder / "one", self.folder / "other"
        self.assertEqual(rehearsal.compare(one, other)["alone.json"], {"values": 2, "different": [], "of_these_by_the_clock": 0, "by_the_clock_and_different": 0})
        files.write_whole(other / "checks.json", json.dumps({"pairs": [{"errors": 1}, {"errors": 3}, {"errors": 0}], "random_starts": {"news": 1}}))
        self.assertEqual(rehearsal.compare(one, other)["checks.json"], {"values": 4, "different": ["/pairs/1/errors", "/pairs/2/errors"], "of_these_by_the_clock": 1, "by_the_clock_and_different": 1})


class PageTests(unittest.TestCase):
    """The page about sessions says what the records and the settings say."""

    PAGE = (ROOT / "docs/order-study-program.md").read_text(encoding="utf-8").partition("\n### On Kaggle, in sessions\n")[2].partition("\n### ")[0]
    RECORDS = [json.loads(path.read_text(encoding="utf-8")) for path in sorted((ROOT / "runs/order-study-rehearsal").glob("forced-stops-*.json"))]

    def test_no_number_was_different(self) -> None:
        self.assertEqual([record["seed"] for record in self.RECORDS], [1, 2, 3])
        stops, in_l2, compared, by_the_clock = Counter[str](), Counter[str](), set(), set()
        for record in self.RECORDS:
            stages = [*record["compared"].values(), record["forecast_as_planned"]]
            self.assertEqual((record["study"], record["of_these_different"], [one["different"] for one in stages]), (rehearsal.STUDY, 0, [[]] * len(stages)))
            self.assertEqual(set(record["compared"]), {*(f"{stage}.json" for stage in rehearsal.STAGES), *(f"forecasts/session-{n}.json" for n in range(1, rehearsal.STUDY["sessions"] + 1))})
            compared.add(sum(one["values"] for one in record["compared"].values()))
            by_the_clock.add(sum(one["of_these_by_the_clock"] for one in record["compared"].values()))
            stops.update(how for session in record["sessions"] for how in session["stops_that_found_it_at_work"])
            in_l2.update(how for session in record["sessions"] if session["only_l2_was_left"] for how in session["stops_that_found_it_at_work"])
            self.assertLessEqual(record["starts_of_the_program"], sum(len(session["stops_that_found_it_at_work"]) + 1 for session in record["sessions"]))
            self.assertGreater(record["overlapping_runs_cut_off"], 0, "otherwise it has not tried the hardest case")
        words = {"finish": "nearly up", "cut": "had to end it", "server": "server broke down", "program": "program broke down", "lost": "whole session was lost"}
        for how, what in words.items():
            self.assertIn(f"{stops[how]} times", next(line for line in self.PAGE.splitlines() if what in line and line.startswith("- ")), how)
            self.assertGreater(in_l2[how], 0, f"{how}: question L2 is the largest part, so each kind of stop has to hit it, too")
        self.assertIn(f"{sum(in_l2.values())} of these {sum(stops.values())} stops came when only question L2 was left", self.PAGE)
        behind = max(steps for record in self.RECORDS for steps in record["steps_that_an_agent_fell_behind_at_most"])
        self.assertIn(f"up to {behind:.1f} steps", self.PAGE)
        cut, runs = (sum(record[what] for record in self.RECORDS) for what in ("overlapping_runs_cut_off", "overlapping_runs"))
        self.assertIn(f"{cut} of {runs} overlapping runs", self.PAGE)
        self.assertEqual((len(compared), len(by_the_clock)), (1, 1))
        numbers, clock = compared.pop(), by_the_clock.pop()
        self.assertIn(f"We compared {numbers:,} numbers per study", self.PAGE)
        self.assertIn(f"{numbers - clock:,} were the same at once, and the other {clock} once", self.PAGE)
        most = max(sum(one["by_the_clock_and_different"] for one in record["compared"].values()) for record in self.RECORDS)
        in_words = ("none", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")
        self.assertIn(f"**{clock} numbers depend on single milliseconds,**", self.PAGE)
        self.assertIn(f"Up to {in_words[most] if most < len(in_words) else most} of these were different at first", self.PAGE)
        self.assertIn(f"whole steps of {1000 * rehearsal.STEP:.0f} milliseconds", self.PAGE)

    def test_the_settings(self) -> None:
        study = sender.TRIALS["study"]
        self.assertEqual((study["most_hours"] * 60 - study["minutes_to_finish"], study["more"][-1], machine.SERVERS), (10 * 60 + 40, "3.5", 3))
        for words in ("after 10 hours and 40 minutes", "longer than 20 minutes", "if three and a half hours are left", "After the third breakdown"):
            self.assertIn(words, self.PAGE)


if __name__ == "__main__":
    unittest.main()

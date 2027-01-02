"""One .py file for each part that a teammate makes on their own Kaggle account, and what comes back from it."""
from __future__ import annotations

import ast
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
import zipfile
from dataclasses import asdict
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]

import kaggle_parts as parts
import on_kaggle as machine
import rehearse_parts as rehearsal
import rehearse_sessions
import run_order_study as program
import send_to_kaggle as sender
from live_agents.k1 import ReplyLog
from run_order_study import Context, follow_stage
from study_pairs import all_replies
from study_sessions import MadeElsewhere, Start
from study_together import RunLog
from test_study_sessions import NEEDS_BENCHMARKS, StudyInSessions, WithFolder, free_port

FOLDERS = (ROOT.name, *(f"{ROOT.name}-benchmarks/{name}" for name in ("WorkBench", "tau2-bench", "agentdojo")))
FEW = {f"{folder}/{name}": f"{folder} {name}\n".encode() for folder in FOLDERS for name in ("LICENSE", "a/b_c-1.py")}  # two files in each repository
NOWHERE = {folder: parts.Place(f"https://example.invalid/{n}.git", f"{n:040}") for n, folder in enumerate(FOLDERS)}


class GitHubTests(WithFolder):
    def test_only_the_files_that_we_need(self) -> None:
        places = rehearsal.stand_in_for_github(FEW, self.folder / "github")
        self.assertTrue((self.folder / "github" / ROOT.name / "not-needed.txt").exists())
        settings = {"sources": parts.sources(FEW, places), "code": {"folder": ROOT.name}, "waits": []}
        with mock.patch.multiple(machine, SETTINGS=settings, WORK=self.folder / "work"):
            self.assertEqual(machine.from_github(), self.folder / "work" / ROOT.name)
        there = {str(path.relative_to(self.folder / "work")): path.read_bytes() for path in (self.folder / "work").rglob("*") if path.is_file()}
        self.assertEqual(there, FEW)  # nothing else, also nothing of git

    def test_another_content_is_refused(self) -> None:
        places = rehearsal.stand_in_for_github(FEW, self.folder / "github")
        other = parts.sources({**FEW, f"{ROOT.name}/LICENSE": b"changed"}, places)
        with mock.patch.multiple(machine, SETTINGS={"sources": other, "code": {"folder": ROOT.name}, "waits": []}, WORK=self.folder / "work"), self.assertRaisesRegex(ValueError, "LICENSE is not the file that we expect"):
            machine.from_github()

    def test_without_internet(self) -> None:
        nowhere = {folder: parts.Place((self.folder / "none").as_uri(), "0" * 40) for folder in FOLDERS}
        settings = {"sources": parts.sources(FEW, nowhere), "code": {"folder": ROOT.name}, "waits": [0.01, 0.02]}
        with mock.patch.multiple(machine, SETTINGS=settings, WORK=self.folder / "work"), mock.patch.object(machine.time, "sleep") as sleep, self.assertRaisesRegex(RuntimeError, "Is `Internet` turned on"):
            machine.from_github()
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [0, 0.01, 0.02], "three attempts at the first repository")

    def test_names_that_git_would_read_as_patterns(self) -> None:
        for name in ("a*.py", "[x].py", "!a", "a b", "a\\b"):
            with self.assertRaisesRegex(SystemExit, "cannot fetch by itself"):
                parts.sources({f"{ROOT.name}/{name}": b""}, NOWHERE)

    @NEEDS_BENCHMARKS
    def test_the_real_places(self) -> None:
        """The same versions as scripts/get_benchmarks.sh, at addresses that need no key. This asks nobody."""
        commit = sender.last_commit()
        with mock.patch.object(parts.subprocess, "check_output", side_effect=lambda command, text: {
            "branch": "  origin/x\n", "remote": {ROOT.name: "git@github.com:Somebody/Some-Project.git\n"}.get(Path(command[2]).name) or f"https://github.com/a/{Path(command[2]).name}.git\n",
        }.get(command[3]) or subprocess.run(command, capture_output=True, text=text, check=True).stdout):
            places = parts.places_on_github(commit)
        self.assertEqual(places[ROOT.name], ("https://github.com/Somebody/Some-Project.git", commit))
        fetches = (ROOT / "scripts/get_benchmarks.sh").read_text(encoding="utf-8")
        for folder in FOLDERS[1:]:
            self.assertRegex(fetches, rf"/{folder.rsplit('/')[-1]} {places[folder].commit}\)")
        files = sender.files_for(sender.files_here())
        self.assertEqual(sum(len(one["files"]) for one in parts.sources(files, places)), len(files), "every file that our own sessions get")

    def test_our_code_has_to_be_on_github(self) -> None:
        with mock.patch.object(parts.subprocess, "check_output", return_value="\n"), self.assertRaisesRegex(SystemExit, "Push it first"):
            parts.places_on_github("0" * 40)


class SwitchTests(WithFolder):
    def look(self, gpus: list[str], kind: str = "Batch", **settings: Any) -> None:
        with mock.patch.multiple(machine, SETTINGS={"gpu": True, "part": {}, **settings}, FACTS={"machine": {"gpus": gpus}}), mock.patch.dict(os.environ, {"KAGGLE_KERNEL_RUN_TYPE": kind}):
            machine.check_switches()

    def test_the_machine_has_to_be_the_one_of_the_rules(self) -> None:
        t4 = "Tesla T4, 15360 MiB, 580.1"
        self.look([t4, t4])
        self.look([], gpu=False)
        for gpus, words in (([], "no GPU"), ([t4], "has Tesla T4"), (["Tesla P100-PCIE-16GB, 16384 MiB, 580.1"], "P100"), ([t4, "Tesla P100"], "P100")):
            with self.assertRaisesRegex(RuntimeError, f"GPU T4 x2.*{words}"):
                self.look(gpus)

    def test_not_in_the_editor(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "Save & Run All"):
            self.look([], kind="Interactive", gpu=False)
        with mock.patch.multiple(machine, SETTINGS={"gpu": False}, FACTS={"machine": {"gpus": []}}), mock.patch.dict(os.environ, {"KAGGLE_KERNEL_RUN_TYPE": "Interactive"}):
            machine.check_switches()  # our own sessions are not started by hand


class LastWordsTests(WithFolder):
    def said(self, problem: str | None, begun: bool) -> str:
        out, work = self.folder / "out", self.folder / "work"
        for folder in (out / "trial" / "forecasts", work):
            folder.mkdir(parents=True)
        (out / "facts.json").write_text("{}")
        (out / "of-kaggle.txt").write_text("not ours")
        (out / "trial" / "forecasts" / "session-3.json").write_text("x" * 9000)
        if begun:
            (out / "trial" / "starts.jsonl").write_text("{}\n")
        with mock.patch.multiple(machine, SETTINGS={"part": {"results": "results-x.zip"}}, OUT=out, WORK=work, FACTS={"problem": problem} if problem else {}), contextlib.redirect_stdout(io.StringIO()) as text:
            machine.last_words({out / "of-kaggle.txt"})
        self.assertEqual({path.name for path in out.iterdir()}, {"results-x.zip", "of-kaggle.txt"}, "one file to download, and nothing of others is touched")
        with zipfile.ZipFile(out / "results-x.zip") as pack:
            self.assertEqual(set(pack.namelist()), {"facts.json", "trial/forecasts/session-3.json", *(["trial/starts.jsonl"] if begun else [])})
        shutil.rmtree(out)
        shutil.rmtree(work)
        return text.getvalue()

    def test_what_the_teammate_reads(self) -> None:
        good, bad, early = self.said(None, True), self.said("the server broke down", True), self.said("no GPU", False)
        self.assertRegex(good, r"THIS PART IS FINISHED\. Download results-x\.zip .* do not start it again")
        self.assertRegex(bad, r"(?s)THIS PART DID NOT FINISH: the server broke down.*send it back all the same, and do not start it again")
        self.assertRegex(early, r"(?s)THE MODEL WAS NOT ASKED YET: no GPU.*do so and start it again")


class StartToEndTests(WithFolder):
    """The whole script for Kaggle, without GitHub, packages and a model."""

    def facts(self, number: int, *lines: dict[str, Any]) -> tuple[dict[str, Any], str]:
        out = self.folder / str(number) / "out"
        given = {"choose.json": "the pairs", "settings.json": "ours"}

        def ask(_places: dict[str, str]) -> None:
            self.assertEqual({path.name: path.read_text() for path in (out / "trial").iterdir()}, given, "it knows them before the program starts")
            if not lines:
                raise RuntimeError("the server broke down 3 times")
            (out / "trial" / "starts.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines))

        settings = {
            "part": {"results": "r.zip", "ends_with": program.PART_FINISHED}, "gpu": False, "code": {"commit": "abc"}, "session": 1, "sources": [], "given": given, "files": [], "port": 1, "model": "m",
        }
        with mock.patch.multiple(
            machine, SETTINGS=settings, FACTS={"seconds": {}}, OUT=out, WORK=self.folder / str(number) / "work", IN=self.folder / "none", ask=ask,
            look=lambda: machine.FACTS.update(machine={"gpus": []}), from_github=lambda: self.folder, environment=lambda _code: "python",
        ), contextlib.redirect_stdout(io.StringIO()) as text, contextlib.redirect_stderr(io.StringIO()):
            machine.main()
        with zipfile.ZipFile(out / "r.zip") as pack:
            return json.loads(pack.read("facts.json")), text.getvalue()

    def test_only_a_part_that_ended_by_itself_is_finished(self) -> None:
        facts, said = self.facts(1, {"start": 1}, {"start": 1, "ended": program.PART_FINISHED})
        self.assertNotIn("problem", facts)
        self.assertIn("THIS PART IS FINISHED", said)
        facts, said = self.facts(2, {"start": 1}, {"start": 1, "ended": "time is up"})
        self.assertEqual(facts["problem"], "TimeoutError: the program ended early, because time is up")
        self.assertIn("THIS PART DID NOT FINISH", said)
        facts, said = self.facts(3, {"start": 1})
        self.assertIn("ended early", facts["problem"], "it was killed, so it said nothing")
        facts, said = self.facts(4)
        self.assertIn("broke down 3 times", facts["problem"])
        self.assertEqual((facts["part"]["results"], facts["our_commit"]), ("r.zip", "abc"))


# --- The file


class MakeTests(WithFolder):
    """A folder of the study with just what a part needs to know."""

    NAME = "study-rehearsal"

    def setUp(self) -> None:
        super().setUp()
        self.out = self.folder / "study"
        self.out.mkdir()
        self.write("settings.json", {"model": program.REHEARSAL, "study": {"sessions": 5}})
        self.write("service.json", {"gate": "passed"})
        self.write("choose.json", {"gate": {"practice": "passed"}, "pairs": [], "pairs_without_risk": []})
        change = mock.patch.dict(sender.TRIALS, {name: {**sender.TRIALS[name], "folder": str(self.out)} for name in ("study", "study-rehearsal")})
        change.start()
        self.addCleanup(change.stop)

    def write(self, name: str, content: Any) -> None:
        (self.out / name).write_text(json.dumps(content))

    def make(self, session: int, again: str = "", name: str = NAME, **changes: Any) -> Path:
        return parts.make(name, session, again, parts.Rehearsal(NOWHERE, FEW, changes))

    def notes(self) -> list[tuple[Any, ...]]:
        return [(line["what"], line["l2_session"], line["attempt"]) for line in parts.lines_of(self.out / "parts.jsonl")]

    def test_what_is_in_the_file(self) -> None:
        path = self.make(3)
        text = path.read_text()
        self.assertEqual(path, self.out / "for-teammates" / "study-rehearsal-l2-session-3-attempt-1.py")
        tree = ast.parse(text)
        says = ast.get_docstring(tree) or ""
        for words in ("Session 3 of question L2", "no key and no password", "keep it private", "File > Editor Type > Script", "`Internet`", "`Save & Run All`", "results-l2-session-3-attempt-1.zip", "start it once only", "THE MODEL WAS NOT ASKED YET", "uses no GPU hours"):
            self.assertIn(words, says)
        there: dict[str, Any] = {"__name__": "a part"}
        exec(compile(text, str(path), "exec"), there)  # it starts only as a program
        settings = there["SETTINGS"]
        self.assertEqual(settings["more"][0], "together")
        self.assertEqual(settings["more"][-2:], ["--l2-sessions", "3"])
        self.assertEqual((settings["session"], settings["machine"], settings["part"]), (1, 301, {"l2_session": 3, "attempt": 1, "results": "results-l2-session-3-attempt-1.zip", "ends_with": program.PART_FINISHED}))
        self.assertEqual(settings["given"], {name: (self.out / name).read_text() for name in ("settings.json", "service.json", "choose.json")})
        self.assertEqual({source["folder"]: (source["url"], source["commit"]) for source in settings["sources"]}, dict(NOWHERE))
        self.assertEqual({f"{source['folder']}/{name}": sha256 for source in settings["sources"] for name, sha256 in source["files"].items()}, {name: hashlib.sha256(raw).hexdigest() for name, raw in FEW.items()})
        [noted] = parts.lines_of(self.out / "parts.jsonl")
        self.assertEqual((noted["file_sha256"], noted["machine"], noted["commit"]), (hashlib.sha256(path.read_bytes()).hexdigest(), 301, sender.last_commit()))

    def test_the_real_study(self) -> None:
        """With the real model it needs both GPUs, and it cannot be made before the rules are frozen."""
        with mock.patch.dict(sender.TRIALS, {"study": {**sender.TRIALS["study"], "rules": "docs/none.md"}}), self.assertRaisesRegex(SystemExit, "not frozen yet"):
            self.make(2, name="study")
        with mock.patch.object(sender, "check_rules"):
            says = ast.get_docstring(ast.parse(self.make(2, name="study").read_text())) or ""
        self.assertIn("about 3 of your free GPU hours", says)
        self.assertIn("`GPU T4 x2`", says)

    def test_what_has_to_be_there_first(self) -> None:
        for name, content, words in (
            ("choose.json", {"gate": {"practice": "not passed: only 3 pairs"}}, "only 3 pairs"),
            ("settings.json", {"model": "a real one", "study": {"sessions": 5}}, None),
            ("service.json", {"gate": "not passed: old replies"}, "old replies"),
        ):
            before = (self.out / name).read_text()
            self.write(name, content)
            if words:
                with self.assertRaisesRegex(SystemExit, words):
                    self.make(2)
                (self.out / name).write_text(before)
        (self.out / "choose.json").unlink()
        with self.assertRaisesRegex(SystemExit, "has no choose.json"):
            self.make(2)
        self.assertFalse((self.out / "parts.jsonl").exists())

    def test_nobody_makes_a_session_twice(self) -> None:
        for session in (0, 6):
            with self.assertRaisesRegex(SystemExit, "sessions 1 to 5"):
                self.make(session)
        (self.out / "together.jsonl").write_text(json.dumps({"session": 0, "forecast_sha256": ""}) + "\n")
        with self.assertRaisesRegex(SystemExit, "Our own machine has begun session 1"):
            self.make(1)
        self.make(2)
        with self.assertRaisesRegex(SystemExit, "There is a file for session 2 already"):
            self.make(2)
        self.assertTrue(self.make(2, "never started").name.endswith("-attempt-2.py"))
        parts.note(self.out, what="failed", l2_session=2, attempt=2, why="x")
        with self.assertRaisesRegex(SystemExit, "Session 2 failed before"):
            self.make(2)
        self.make(2, "it failed")
        parts.note(self.out, what="taken in", l2_session=2, attempt=3)
        with self.assertRaisesRegex(SystemExit, "Session 2 is here already"):
            self.make(2, "I want a better one")
        self.assertEqual(self.notes(), [("made", 2, 1), ("failed", 2, 1), ("made", 2, 2), ("failed", 2, 2), ("made", 2, 3), ("taken in", 2, 3)])
        self.assertEqual(parts.state(self.NAME).splitlines()[:3], ["Session 1: ours", "Session 2: a teammate made it, and it is here (attempt 3)", "Session 3: nobody has it yet"])

    def test_not_while_our_own_machine_may_be_making_it(self) -> None:
        def sent(session: int, stages: list[str], l2_sessions: list[int] | None) -> None:
            with (self.out / "sent.jsonl").open("a") as out:
                out.write(json.dumps({"session": session, "stages": stages, "l2_sessions": l2_sessions}) + "\n")

        sent(1, ["alone"], None)
        self.assertEqual(parts.ours(self.out), set())
        self.make(5)
        sent(2, ["together"], None)
        self.assertEqual(parts.ours(self.out), {*range(1, 11)} - {5})
        sent(3, ["checks", "together"], [1, 2])
        self.assertEqual(parts.ours(self.out), {1, 2})
        with self.assertRaisesRegex(SystemExit, "may be making it now"):
            self.make(2)
        (self.out / "machines" / "session-3").mkdir(parents=True)  # its results are here, and they hold no session of L2
        self.assertEqual(parts.ours(self.out), set())

    def test_no_key_goes_out(self) -> None:
        self.write("choose.json", {"gate": {"practice": "passed"}, "pairs": ["nvapi-" + "x" * 40]})
        with self.assertRaisesRegex(SystemExit, "holds a key"):
            self.make(2)

    def test_our_own_sessions_leave_theirs_alone(self) -> None:
        self.make(4)
        self.make(5)
        with self.assertRaisesRegex(SystemExit, "Teammates make session 4, 5"):
            sender.this_time(self.NAME, ["checks", "together"], None)
        with self.assertRaisesRegex(SystemExit, "Teammates make session 4 of"):
            sender.this_time(self.NAME, ["together"], None, [3, 4])
        self.assertEqual(sender.this_time(self.NAME, ["together"], None, [2, 1])["more"][-3:], ["--l2-sessions", "1", "2"])
        self.assertNotIn("--l2-sessions", sender.this_time(self.NAME, ["alone"], None)["more"])
        with self.assertRaisesRegex(SystemExit, "only for the stage `together`"):
            sender.this_time(self.NAME, ["alone"], None, [1])
        for session in (4, 5):
            parts.note(self.out, what="failed", l2_session=session, attempt=1, why="x")
        self.assertNotIn("--l2-sessions", sender.this_time(self.NAME, ["together"], None)["more"], "after a failure, we can make it ourselves")


# --- The results


class ResultTests(StudyInSessions):
    """Our machine makes session 1 of the small study, and a teammate makes session 2. All in this process."""

    def setUp(self) -> None:
        super().setUp()
        self.out, self.there = self.folder / "study", self.folder / "teammate"
        change = mock.patch.dict(sender.TRIALS, {"study-rehearsal": {**sender.TRIALS["study-rehearsal"], "folder": str(self.out)}})
        change.start()
        self.addCleanup(change.stop)

    def one_session(self, folder: Path, session: int, number: int) -> Context:
        at = self.study(folder)
        at.machine, at.l2_sessions = number, (session,)
        start = Start(folder, number, ["together"])
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(MadeElsewhere, f"session {3 - session} of question L2"):
            follow_stage(at, "together")
        start.ended(program.PART_FINISHED)
        self.assertFalse((folder / "together.json").exists())
        return at

    def made(self) -> Path:
        """The results as they come back, in one zip file."""
        at = self.study(self.out)
        with contextlib.redirect_stdout(io.StringIO()):
            from test_study_together import before_the_choice

            before_the_choice(at)
            follow_stage(at, "choose")
        (self.out / "service.json").write_text('{"gate": "passed"}')
        (self.out / "settings.json").write_text(json.dumps({"model": program.REHEARSAL, "study": asdict(at.study), "databases": ["practice"], "base_url": "http://127.0.0.1/v1", "options": at.options}))
        self.one_session(self.out, 1, 1)
        parts.make("study-rehearsal", 2, "", parts.Rehearsal(NOWHERE, FEW, {}))
        trial = self.there / "trial"
        trial.mkdir(parents=True)
        for name in parts.GIVEN:
            shutil.copy(self.out / name, trial)
        self.one_session(trial, 2, 201)
        self.facts()
        return self.packed()

    def facts(self, **other: Any) -> None:
        (self.there / "facts.json").write_text(json.dumps({"part": {"l2_session": 2, "attempt": 1}, "our_commit": sender.last_commit(), **other}))

    def packed(self) -> Path:
        path = self.folder / "results-l2-session-2-attempt-1.zip"
        with zipfile.ZipFile(path, "w") as pack:
            for one in self.there.rglob("*"):
                if one.is_file():
                    pack.write(one, one.relative_to(self.there))
        return path

    def test_from_the_file_to_the_answers(self) -> None:
        results = self.made()
        at = self.study(self.out)
        at.client, at.l2_sessions = None, ()
        with self.assertRaisesRegex(MadeElsewhere, "session 2 of question L2"):
            follow_stage(at, "together")
        before = {path.name: path.read_bytes() for path in self.out.glob("*.json*")}
        self.assertEqual(parts.take_in("study-rehearsal", results), "")
        for name, raw in before.items():
            if name != "parts.jsonl":
                self.assertEqual((self.out / name).read_bytes(), raw, "our own logs stay as they are")
        for name in ("replies.jsonl", "together.jsonl", "forecasts/session-2.json"):
            self.assertEqual((self.out / "parts/l2-session-2" / name).read_bytes(), (self.there / "trial" / name).read_bytes(), "and so do theirs")
        self.assertTrue((self.out / "parts/l2-session-2/machine/facts.json").exists())
        with self.assertRaisesRegex(parts.Refused, "Session 2 was taken in already"):
            parts.take_in("study-rehearsal", results)

        at = self.study(self.out)
        at.client, at.l2_sessions = None, ()  # nobody can be asked
        found = follow_stage(at, "together")
        self.assertEqual(found["machines_of_each_session"], [[1], [201]])
        self.assertEqual([len(row["sessions"]) for row in found["pairs"]], [2] * len(found["pairs"]))
        self.assertEqual({row["runs"] for row in found["pairs"]}, {4})
        self.assertEqual(found["runs_that_were_cut_off"], 0)
        self.assertEqual(list(found["log_sha256_of_parts"]), ["l2-session-2"])
        self.assertEqual(found["replies"], sum(len(ReplyLog(path).replies) for path in (self.out / "replies.jsonl", self.there / "trial/replies.jsonl")))

        # Both forecasts are worked out once more, each against its own folder.
        for folder in (self.out, self.out / "parts/l2-session-2"):
            with (folder / "replies.jsonl").open("r+b") as file:
                file.write(b"[")
            with self.assertRaises((SystemExit, ValueError)):
                follow_stage(at, "together")
            with (folder / "replies.jsonl").open("r+b") as file:
                file.write(b"{")
        follow_stage(at, "together")

    def test_what_is_not_complete_is_kept_but_not_used(self) -> None:
        self.made()
        trial = self.there / "trial"
        together, replies, forecast = ((trial / name).read_text() for name in ("together.jsonl", "replies.jsonl", "forecasts/session-2.json"))
        lines = together.splitlines(keepends=True)
        chosen = json.loads((self.out / "choose.json").read_text())
        runs = sum(row["runs_in_each_session"][1] for row in [*chosen["pairs"], *chosen["pairs_beside"]])  # one of two sessions
        self.assertGreater(runs, 10)
        wrong: list[tuple[str, str, str]] = [
            ("replies.jsonl", replies[: replies.rindex("\n", 0, -1) + 1] + replies[replies.rindex("\n", 0, -1) + 1:].replace('"machine": 201', '"machine": 1'), "made on machine 1, and not on 201"),
            ("together.jsonl", "".join(lines[:-1]), f"1 of its {runs} overlapping runs are missing, and 0 belong to other"),
            ("together.jsonl", together + '{"ru', "partial line"),
            ("together.jsonl", "", "forecasts of session none"),
            ("together.jsonl", together + lines[-1].replace(json.loads(lines[-1])["run"], "practice/x/y/9"), f"0 of its {runs} overlapping runs are missing, and 1 belong"),
            ("forecasts/session-2.json", forecast + " ", "is not the forecast that was saved"),
            ("replies.jsonl", replies.replace('"ms": ', '"ms": 1', 1), "are not the same any more"),
        ]
        for number, (name, text, words) in enumerate(wrong, 1):
            before = (trial / name).read_text()
            self.assertNotEqual(before, text)
            (trial / name).write_text(text)
            self.facts(part={"l2_session": 2, "attempt": number})
            self.assertRegex(parts.take_in("study-rehearsal", self.packed()), words)
            (trial / name).write_text(before)
            self.assertTrue((self.out / "failed-parts" / f"l2-session-2-attempt-{number}" / "machine").is_dir())
            parts.make("study-rehearsal", 2, words, parts.Rehearsal(NOWHERE, FEW, {}))
        self.assertFalse((self.out / "parts").exists())
        self.facts(part={"l2_session": 2, "attempt": 8}, problem="TimeoutError: too late")
        self.assertEqual(parts.take_in("study-rehearsal", self.packed()), "TimeoutError: too late")
        self.assertEqual({line["why"] for line in parts.lines_of(self.out / "parts.jsonl") if line["what"] == "failed" and line["attempt"] == 8}, {"TimeoutError: too late"})

    def test_what_does_not_belong_here_is_refused(self) -> None:
        self.made()
        trial = self.there / "trial"
        chosen = (trial / "choose.json").read_text()
        for facts, words in (({"part": {"l2_session": 1, "attempt": 1}}, "we made no file"), ({"part": None}, "no part"), ({"our_commit": "abc"}, "ran our code at abc")):
            self.facts(**facts)
            with self.assertRaisesRegex(parts.Refused, words):
                parts.take_in("study-rehearsal", self.packed())
        self.facts()
        (trial / "choose.json").write_text(chosen + " ")
        with self.assertRaisesRegex(parts.Refused, "another choose.json"):
            parts.take_in("study-rehearsal", self.packed())
        (trial / "choose.json").write_text(chosen)
        parts.make("study-rehearsal", 2, "it was lost", parts.Rehearsal(NOWHERE, FEW, {}))
        with self.assertRaisesRegex(parts.Refused, r"was made already \(attempt 2\)"):  # the first one turned up after all
            parts.take_in("study-rehearsal", self.packed())
        self.assertFalse((self.out / "parts").exists() or (self.out / "failed-parts").exists())
        self.assertEqual([path.name for path in self.out.iterdir() if path.name.startswith("tmp")], [], "nothing is left behind")

    def test_however_the_browser_saved_it(self) -> None:
        results = self.made()
        outer = self.folder / "archive.zip"
        with zipfile.ZipFile(outer, "w") as pack:
            pack.write(results, results.name)
        for number, one in enumerate((results, outer, self.there)):
            there = parts.opened(one, self.folder / f"opened-{number}")
            self.assertTrue((there / "trial/replies.jsonl").exists())
        shutil.copytree(self.there, self.there / "twice")
        with self.assertRaisesRegex(parts.Refused, "of 2 parts"):
            parts.opened(self.there, self.folder / "opened-both")


class LogTests(WithFolder):
    """Our program reads the logs of the parts next to ours."""

    def write(self, name: str, *lines: dict[str, Any]) -> None:
        (path := self.folder / name).parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(line) + "\n" for line in lines))

    def test_replies(self) -> None:
        def reply(key: str, model: str = "m") -> dict[str, Any]:
            return {"key": key, "message": {}, "model": model, "usd": 0.5}

        log = self.folder / "replies.jsonl"
        self.write("parts/a/replies.jsonl", reply("1"), {"key": "2", "failed": "x", "usd": 0})
        self.write("parts/b/replies.jsonl", reply("2"))
        self.write("failed-parts/c/replies.jsonl", reply("9"))
        found = all_replies(log)
        self.assertEqual((set(found.replies), found.attempts, found.usd, found.model), ({"1", "2"}, 3, 1.0, "m"))
        found.add(reply("3"))
        self.assertEqual((set(ReplyLog(log).replies), set(all_replies(log).replies)), ({"3"}, {"1", "2", "3"}), "new ones go into our own log")
        self.write("parts/c/replies.jsonl", reply("3"))
        with self.assertRaisesRegex(ValueError, "stored already"):
            all_replies(log)
        self.write("parts/c/replies.jsonl", reply("4", "another"))
        with self.assertRaisesRegex(ValueError, "from another, not m"):
            all_replies(log)

    def test_runs(self) -> None:
        log = self.folder / "together.jsonl"
        self.write("together.jsonl", {"session": 0, "forecast_sha256": "a"}, {"session": 0, "run": "x/0"}, {"run": "x/0", "acts": []})
        self.write("parts/a/together.jsonl", {"session": 1, "forecast_sha256": "b"}, {"session": 1, "run": "x/1"}, {"run": "x/1", "acts": []})
        found = RunLog(log)
        self.assertEqual((found.made_in, set(found.done)), ({0: self.folder, 1: self.folder / "parts/a"}, {"x/0", "x/1"}))
        self.write("parts/b/together.jsonl", {"session": 1, "forecast_sha256": "b"})
        with self.assertRaisesRegex(ValueError, "session 1 has two forecasts"):
            RunLog(log)
        self.write("parts/b/together.jsonl", {"session": 2, "run": "x/2"})
        with self.assertRaisesRegex(ValueError, "no saved forecast before it"):
            RunLog(log)


class CommandTests(WithFolder):
    def run_with(self, *more: str) -> None:
        study = json.dumps({"by_group": True, "booking_apart": True, "most_requests": 300})
        with mock.patch.object(sys, "argv", ["x", *more, "--out", str(self.folder / "x"), "--rehearse", "--databases", "practice", "--study", study]), mock.patch.dict(os.environ, {"PYTHONHASHSEED": "0"}):
            program.main()

    def test_what_makes_no_sense(self) -> None:
        for more, words in (
            (["together", "--l2-sessions", "11"], "sessions 1 to 10"), (["alone", "--stored"], "not for alone"), (["together", "--stored", "--l2-sessions", "1"], "not for --l2-sessions"),
        ):
            with self.assertRaisesRegex(SystemExit, words):
                self.run_with(*more)
        self.assertFalse((self.folder / "x").exists())


class MadeOnKaggleTests(WithFolder):
    def test_what_is_compared_and_what_the_record_says(self) -> None:
        """The study in one piece needs the settings and the port of the one that Kaggle made. Nobody's name gets into the record."""
        study, seen = {"sessions": 2, "live_runs": 60}, {}
        facts = {"seconds": {"everything": 47.5}, "our_commit": "c", "machine": {"processors": 4, "gpus": []}, "session": 1}
        for path, content in {
            "settings.json": json.dumps({"study": study, "base_url": "http://127.0.0.1:8080/v1"}), "machines/session-1/facts.json": json.dumps(facts), "machines/session-1/somebody.log": "",
            "parts/l2-session-2/machine/facts.json": json.dumps({**facts, "problem": "too late"}), "starts.jsonl": '{"start": 1, "time": 5}\n{"ended": "time is up", "start": 1, "time": 6}\n',
            "sent.jsonl": "".join(json.dumps({"session": 1, "stages": ["alone"], "l2_sessions": None, "hours": 1, "commit": "c", "time": time}) + "\n" for time in (1, 2)),
        }.items():
            (self.folder / path).parent.mkdir(parents=True, exist_ok=True)
            (self.folder / path).write_text(content)

        def compared(out: Path, top: Path, packed: bytes, port: int) -> dict[str, Any]:
            seen.update(study=rehearse_sessions.STUDY, port=port, out=out, packed=packed)
            return {"compared": {}}

        before = rehearse_sessions.STUDY
        with mock.patch.object(rehearsal, "next_to_one_piece", compared):
            found = rehearsal.made_on_kaggle(self.folder, self.folder / "top", b"code")
        self.assertEqual(seen, {"study": study, "port": 8080, "out": self.folder, "packed": b"code"})
        self.assertIs(rehearse_sessions.STUDY, before)
        self.assertEqual([line["session"] for line in found["sent"]], [1, 1], "the first one was lost")
        self.assertEqual({name: (one["problem"], one["processors"], one["seconds"]["everything"]) for name, one in found["machines"].items()}, {"session-1": (None, 4, 47.5), "l2-session-2": ("too late", 4, 47.5)})
        self.assertEqual(found["starts"], [{"start": 1}, {"ended": "time is up", "start": 1}])
        self.assertNotIn("somebody", json.dumps(found))

    def test_a_teammate_knows_what_to_do_if_there_is_no_zip_file(self) -> None:
        """Kaggle leaves none if it ends the run by force, because our script packs it last."""
        self.assertIn("If it is not there, Kaggle ended the run by force. Then just say so.", parts.SAYS)


class WholeTests(WithFolder):
    @NEEDS_BENCHMARKS
    def test_a_real_file_on_a_machine_of_its_own(self) -> None:
        """Our own machine makes the first stages, and a teammate's file makes all the rest that it can. Then we take it in."""
        port, ours = free_port(), sender.files_here()
        few = {**rehearse_sessions.STUDY, "sessions": 2, "fewest_starts": 2, "runs_again": 4, "pairs_of_each_group": 1, "runs_beside": 2, "live_runs": 16, "fresh_runs_alone": 32, "continued_runs": 5, "continued_runs_with_checks": 5, "errors_checked": 2, "refused_in_error": 2, "refused_needlessly": 2}
        out = self.folder / "study"
        with mock.patch.object(rehearse_sessions, "STUDY", few), mock.patch.dict(sender.TRIALS, {"study-rehearsal": {**sender.TRIALS["study-rehearsal"], "folder": str(out)}}), contextlib.redirect_stdout(io.StringIO()):
            first = rehearse_sessions.one_session(self.folder / "ours", sender.pack(ours), 1, None, port, stages=("service", "alone", "forecast", "choose", "together"), l2_sessions=(1,))
            assert first
            sender.take_over(first.parent, out, 1)
            files = sender.files_for(ours)
            changes = {**rehearse_sessions.as_on_kaggle(port), "folder": str(out), "waits": []}
            script = parts.make("study-rehearsal", 2, "", parts.Rehearsal(rehearsal.stand_in_for_github(files, self.folder / "github"), files, changes))
            left = rehearsal.on_the_teammates_machine(script, self.folder / "there")
            assert left
            self.assertEqual(left.name, "results-l2-session-2-attempt-1.zip")
            self.assertEqual(parts.take_in("study-rehearsal", left), "")
            self.assertEqual(parts.state("study-rehearsal").splitlines(), ["Session 1: ours", "Session 2: a teammate made it, and it is here (attempt 1)"])
        said = (self.folder / "there" / "said.txt").read_text()
        self.assertIn("THIS PART IS FINISHED", said.splitlines()[-1])
        facts = json.loads((out / "parts/l2-session-2/machine/facts.json").read_text())
        self.assertNotIn("problem", facts)
        self.assertEqual(facts["our_commit"], sender.last_commit())
        self.assertLess(script.stat().st_size, parts.LARGEST / 2)
        self.assertFalse(re.search(r"/Users/|/home/", script.read_text().replace(str(self.folder), "").replace(sys.executable, "")))


if __name__ == "__main__":
    unittest.main()

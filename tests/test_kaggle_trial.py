"""Step 4.38: the trial on Kaggle's GPUs, tested here without a model, a GPU or Kaggle."""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from unittest import mock

import httpx

ROOT = Path(__file__).resolve().parents[1]
for folder in ("src", "scripts", "tests"):
    if str(ROOT / folder) not in sys.path:
        sys.path.insert(0, str(ROOT / folder))

import run_own_model as trial
import send_to_kaggle as sender
from live_agents.k1 import Limits, ProviderError, ReplyLog
from live_agents.task_agent import OneReplyPerSet
from run_live_pilot import SETS, agent, all_tasks, rehearsal_provider, run_alone
from test_documents import KEYS
from workflow_specs.original_tools import BENCHMARKS
from workflow_specs.original_workbench import workbench

FREE = Limits(0.0, 10_000, 0.0, 0.0)
NEEDS_WORKBENCH = unittest.skipUnless((BENCHMARKS / "WorkBench").is_dir(), "needs WorkBench, see scripts/get_benchmarks.sh")


def client(answer: Any) -> httpx.Client:
    return httpx.Client(base_url="https://stand-in.invalid/v1", transport=httpx.MockTransport(answer))


def entry(sent: float = 0.0, seconds: float = 1.0, read: int = 100, known: int = 0, written: int = 10) -> dict[str, Any]:
    return {"sent": sent, "ms": 1000 * seconds, "usage": {"prompt_tokens": read, "completion_tokens": written, "prompt_tokens_details": {"cached_tokens": known}}}


class SeedTests(unittest.TestCase):
    def test_a_seed_belongs_to_a_request_and_its_reply_set(self) -> None:
        sent: list[dict[str, Any]] = []

        def answer(request: httpx.Request) -> httpx.Response:
            sent.append(json.loads(request.content))
            return httpx.Response(200, json={"model": "m", "choices": [{"message": {"content": "Hi."}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}})

        label = {"workflow": "w", "agent": "a", "position": 0}
        talks = [[{"role": "user", "content": f"Question {n}"}] for n in range(40)]
        with tempfile.TemporaryDirectory() as out, client(answer) as there:
            log, options = Path(out) / "replies.jsonl", {"max_tokens": 5, "temperature": 1.0}
            for path in (log, Path(out) / "again.jsonl"):
                model = trial.SeededReplies(ReplyLog(path), "m", options, client=there, limits=FREE)
                for reply_set in range(3):
                    for talk in talks:
                        model.reply(talk, [], label, reply_set)
            seeds = [body.pop("seed") for body in sent]
            self.assertEqual(len(set(seeds[:120])), 120)
            self.assertEqual(seeds[120:], seeds[:120], "a second log asks for the same replies")
            self.assertTrue(all(0 <= seed < 2**31 for seed in seeds))
            self.assertEqual(sent[0], {"model": "m", "messages": talks[0], "tools": [], **options}, "nothing but the seed is added")
            # Without a client and without seeds, the stored replies are found again.
            stored = OneReplyPerSet(ReplyLog(log), "m", options)
            self.assertEqual(stored.reply(talks[7], [], label, 2)["message"], {"content": "Hi."})


class UnreadableTests(unittest.TestCase):
    """What llama.cpp's server says if it cannot make sense of the model's words."""

    def ask(self, code: int, words: str) -> tuple[list[int], dict[str, Any], ReplyLog]:
        asked: list[int] = []

        def answer(request: httpx.Request) -> httpx.Response:
            asked.append(json.loads(request.content)["seed"])
            return httpx.Response(code, json={"error": {"code": code, "message": words, "type": "server_error"}})

        with tempfile.TemporaryDirectory() as out, client(answer) as there:
            log = ReplyLog(Path(out) / "replies.jsonl")
            model = trial.SeededReplies(log, "m", {"max_tokens": 5}, client=there, limits=FREE, sleep=lambda _seconds: None)
            entry = model.reply([{"role": "user", "content": "Hi"}], [], {"workflow": "w", "agent": "a", "position": 0}, 0)
            return asked, entry, ReplyLog(log.path)

    def test_it_is_the_models_fault_and_not_asked_again(self) -> None:
        asked, entry, log = self.ask(500, "The model produced output that does not match the expected peg-native format")
        self.assertEqual((len(asked), entry["message"], len(log.replies)), (1, {}, 1))

    def test_any_other_error_is_the_servers(self) -> None:
        with self.assertRaises(ProviderError):
            self.ask(500, "out of memory")

    def test_the_speed_counts_its_time_but_no_tokens(self) -> None:
        found = trial.speed([entry(0, 10, written=30), {**entry(10, 10), "usage": {}}])
        self.assertEqual((found["requests"], found["seconds_per_request"], found["tokens_written_per_second"]), (2, 10.0, 1.5))


class SpeedTests(unittest.TestCase):
    def test_breaks_and_overlaps_do_not_count(self) -> None:
        self.assertEqual(trial.busy_seconds([entry(5, 7), entry(0, 10), entry(100, 1), entry(2, 3)]), 13)  # 0 to 12, and 100 to 101

    def test_the_limits_of_the_rules(self) -> None:
        for seconds, verdict in ((40, "for the whole study"), (41, "for a small version"), (120, "for a small version"), (121, "no")):
            self.assertEqual(trial.speed([entry(0, seconds), entry(0, 1)])["fast_enough"], verdict, seconds)

    def test_a_stand_in_that_takes_no_time(self) -> None:
        self.assertEqual(trial.speed([entry(0, 0), entry(1, 0)])["seconds_per_request"], 0.0)

    def test_the_other_numbers(self) -> None:
        found = trial.speed([entry(0, 10, read=100, known=60, written=30), entry(10, 10, read=300, written=50), entry(20, 40, read=200, written=40)])
        self.assertEqual((found["requests"], found["minutes"], found["seconds_per_request"]), (3, 1.0, 20.0))
        self.assertEqual((found["median_seconds_until_the_reply"], found["tokens_written_per_second"]), (10.0, 2.0))
        self.assertEqual((found["median_tokens_read"], found["median_tokens_written"]), (200, 40))
        self.assertEqual(found["percent_of_the_tokens_read_that_were_still_in_memory"], 10.0)


@NEEDS_WORKBENCH
class ReportTests(unittest.TestCase):
    def test_a_model_whose_faults_are_known(self) -> None:
        """Six tasks. It never does the first, does the second in one set, the third in two sets, and the others always."""
        tasks = all_tasks()[:6]
        does = {(task, reply_set) for number, task in enumerate(tasks) for reply_set in range(SETS) if reply_set < number}
        right = rehearsal_provider()

        def in_set(reply_set: int) -> Any:
            def answer(request: httpx.Request) -> httpx.Response:
                body = json.loads(request.content)
                task = next(t for t in tasks if workbench().texts[t] == body["messages"][1]["content"])
                if (task, reply_set) in does:
                    return right.handle_request(request)
                usage = {"prompt_tokens": 1, "completion_tokens": 1}
                return httpx.Response(200, json={"model": body["model"], "choices": [{"message": {"content": "Done."}, "finish_reason": "stop"}], "usage": usage})
            return answer

        with tempfile.TemporaryDirectory() as folder:
            out, options = Path(folder), {"max_tokens": 16384}
            (out / "settings.json").write_text(json.dumps({"model": "m", "options": options, "tasks": tasks}), encoding="utf-8")
            for reply_set in range(SETS):
                with client(in_set(reply_set)) as there:
                    model = trial.SeededReplies(ReplyLog(out / "replies.jsonl"), "m", options, client=there, limits=FREE)
                    for task in tasks:
                        run_alone(workbench(), agent(model, workbench(), task, reply_set))
            with client(in_set(0)) as there:  # the same seeds again. For one of the four requests the reply differs
                again = trial.SeededReplies(ReplyLog(out / "again.jsonl"), "m", options, client=there, limits=FREE)
                for task in tasks[:4]:
                    does.discard((tasks[3], 0))
                    agent(again, workbench(), task, 0).step([])
            found = trial.report(out)
            pilot = out / "pilot.json"
            pilot.write_text(json.dumps({"alone": {task: [{"done": number in (0, 3, 20)}] * 3 for number, task in enumerate(all_tasks())}}), encoding="utf-8")
            with mock.patch.object(trial, "ROOT", out.resolve()):
                compared = trial.against(found["alone"], str(pilot))
        self.assertEqual((found["tasks_the_model_can_do"], found["tasks"], found["good_enough"]), (4, 6, True))
        self.assertEqual((found["runs_done"], found["runs"]), (0 + 1 + 2 + 3 * 3, 18))
        self.assertEqual(found["seeds"], {"different_seeds_same_first_reply": 1 + 3, "sent_again_with_the_same_seed": 4, "same_reply": 3})
        self.assertEqual({k: v for k, v in compared.items() if k != "report"}, {
            "tasks_it_can_do_there": 2, "both": 1, "only_here": sorted([tasks[2], *tasks[4:]]), "only_there": [tasks[0]], "runs_done_there": 6,
        })

    def test_a_comparison_with_public_runs(self) -> None:
        """Two files of one model, one of another. Counted by hand."""
        verdicts = {("a1", "email-1"): True, ("a1", "email-2"): True, ("a2", "calendar-1"): False, ("a2", "calendar-9"): True, ("b1", "calendar-1"): True}
        files = {"a": [Path("x/a1"), Path("y/a2")], "b": [Path("x/b1")]}
        alone = {task: [{"done": done} for done in sets] for task, sets in {"email-1": (1, 1, 0), "email-2": (0, 1, 0), "calendar-1": (1, 1, 1)}.items()}
        with mock.patch.object(trial, "workbench_models", lambda: files), mock.patch.object(trial, "workbench_verdicts", lambda: verdicts):
            self.assertEqual(trial.against(alone, "a"), {
                "public_runs_of": "a", "tasks_it_can_do_there": 2, "both": 1, "only_here": ["calendar-1"], "only_there": ["email-2"],
            })

    def test_half_of_the_tasks_is_enough(self) -> None:
        for able, verdict in ((14, True), (13, False)):
            alone = iter([{"done": number < able, "note": ""} for _set in range(SETS) for number in range(28)])
            with tempfile.TemporaryDirectory() as folder, mock.patch.object(trial, "ProcessPoolExecutor") as pool:
                pool.return_value.__enter__.return_value.map.return_value = alone
                out = Path(folder)
                (out / "settings.json").write_text(json.dumps({"model": "m", "options": {}, "tasks": all_tasks()}), encoding="utf-8")
                (out / "replies.jsonl").write_text(json.dumps({"key": "k", "message": {}, "model": "m", "position": 1, "usd": 0, **entry()}) + "\n", encoding="utf-8")
                self.assertIs(trial.report(out)["good_enough"], verdict)


class RuleTests(unittest.TestCase):
    def test_the_rules_name_everything_that_runs(self) -> None:
        for name, one in sender.TRIALS.items():
            if one["gpu"] and not (ROOT / one.get("rules", sender.PROTOCOL)).exists():  # those of the study are not frozen yet
                with self.assertRaisesRegex(SystemExit, "not frozen yet"):
                    sender.check_rules(one)
                continue
            sender.check_rules(one)
            if one["gpu"]:
                url = next(file["url"] for file in one["files"] if file["name"] == "model.gguf")
                commit, file = url.split("/")[-2:]
                rules = (ROOT / sender.PROTOCOL).read_text(encoding="utf-8")
                self.assertIn(f"`{file}`", rules, name)
                self.assertIn(f"commit `{commit[:7]}`", rules, name)

    def test_anything_else_is_refused(self) -> None:
        good = sender.TRIALS["lightning"]
        other_file = [*good["files"][:-1], {**good["files"][-1], "sha256": "0" * 64}]
        for changed in ({"options": {**good["options"], "temperature": 0.9}}, {"files": other_file}):
            with self.assertRaisesRegex(SystemExit, "does not name"):
                sender.check_rules({**good, **changed})
            with mock.patch.dict(sender.TRIALS, {"lightning": {**good, **changed}}), mock.patch.object(sender, "kaggle") as kaggle:
                with self.assertRaisesRegex(SystemExit, "does not name"):
                    sender.send("lightning", 1)
                kaggle.assert_not_called()

    def test_the_limits_are_those_of_the_rules(self) -> None:
        rules = (ROOT / sender.PROTOCOL).read_text(encoding="utf-8")
        self.assertIn("at least half of the 28 tasks", rules)
        self.assertIn(f"**Fast enough for the whole study** if a request takes at most {trial.WHOLE_STUDY:.0f} seconds", rules)
        self.assertIn(f"**Fast enough for a small version** if it takes at most {trial.SMALL_VERSION:.0f} seconds", rules)
        self.assertIn(f"{trial.SENT_AGAIN} first requests go out again", rules)
        self.assertIn(f"room for {sender.LONGEST_TALK:,} tokens", rules)
        self.assertEqual((trial.GOOD_ENOUGH, sender.COMMON["parallel"], sender.COMMON["most_hours"]), (0.5, 4, 5))
        self.assertEqual(len(all_tasks()) if (BENCHMARKS / "WorkBench").is_dir() else 28, 28)
        flags = [[command[command.index(flag) + 1] for flag in ("-np", "-c", "-ub")] for command in sender.SERVERS]
        self.assertEqual(flags, [["4", "163840", "2048"], ["4", "163840", "512"], ["2", "81920", "512"]])

    def test_it_never_runs_without_the_two_gpus(self) -> None:
        for name, one in sender.TRIALS.items():
            for command in one["server"] if one["gpu"] else []:
                self.assertEqual(command[command.index("-dev") + 1], "CUDA0,CUDA1", name)
                self.assertEqual(command[command.index("-a") + 1], "{model}", "otherwise it answers with the path of its file")


@NEEDS_WORKBENCH
class PackTests(unittest.TestCase):
    def test_what_goes_out(self) -> None:
        ours = {"src/a.py": b"a = 1\n", "scripts/b.py": b"b = 2\n"}
        packed = sender.pack(ours)
        self.assertEqual(packed, sender.pack(dict(reversed(ours.items()))))
        self.assertEqual(packed[4:8], bytes(4), "no time of packing")
        with tarfile.open(fileobj=io.BytesIO(packed)) as tar:
            names = tar.getnames()
            self.assertEqual({(entry.uname, entry.uid, entry.mtime) for entry in tar}, {("", 0, 0)}, "nothing about this machine")
        self.assertEqual({name.split("/")[0] for name in names}, {ROOT.name, f"{ROOT.name}-benchmarks"})
        for benchmark in ("WorkBench", "tau2-bench", "agentdojo"):
            self.assertIn(f"{ROOT.name}-benchmarks/{benchmark}/LICENSE", names)
        self.assertEqual([name for name in names if name.startswith(f"{ROOT.name}/")], [f"{ROOT.name}/scripts/b.py", f"{ROOT.name}/src/a.py"])

    def test_nothing_private_goes_out(self) -> None:
        for name, raw in ((".env", b""), ("runs/x/replies.jsonl", b"{}"), ("src/a.py", b"KEY = 'KGAT_" + b"0" * 32 + b"'"), ("src/a.py", b"nvapi-" + b"x" * 30)):
            with self.assertRaises(SystemExit, msg=name):
                sender.pack({name: raw})

    def test_we_look_for_the_same_keys_everywhere(self) -> None:
        self.assertEqual(sender.KEYS.pattern.decode(), KEYS.pattern)

    def test_our_code_comes_from_the_last_commit(self) -> None:
        try:
            listed = subprocess.run(["git", "ls-tree", "-r", "HEAD", "--", *sender.OURS], cwd=ROOT, capture_output=True, text=True, check=True).stdout
        except (OSError, subprocess.CalledProcessError) as problem:
            raise unittest.SkipTest("needs the git repository") from problem
        there = {line.split("\t")[1]: line.split()[2] for line in listed.splitlines()}  # git's own hash of every file
        ours = sender.committed(sender.last_commit())
        self.assertEqual({name: hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest() for name, raw in ours.items()}, there)
        self.assertEqual({name.split("/")[0] for name in ours}, {"src", "scripts", "docs", "runs", "pyproject.toml", "uv.lock", "THIRD_PARTY_NOTICES.md"})


# --- The machine


FRAIL = """
import os, sys
sys.path[:0] = ["src", "scripts"]
import run_own_model as trial
class Frail(trial.ThreadingHTTPServer):
    left = 12
    def process_request(self, *request):
        Frail.left -= 1
        if Frail.left < 0 and not os.path.exists("broken"):
            open("broken", "w").close()
            os._exit(1)
        super().process_request(*request)
trial.ThreadingHTTPServer = Frail
trial.stand_in(int(sys.argv[1]), "stand-in")
"""
TOOL = "#!/bin/sh\necho version 7, asked with $1, libraries in $LD_LIBRARY_PATH\n"
FAILS = ["{python}", "-c", "raise SystemExit(1)"]
STAND_IN = sender.TRIALS["rehearsal"]["server"][0]


our_files = sender.files_here


def without_git() -> Any:
    """For a copy of this folder that is no git repository."""
    return mock.patch.multiple(sender, last_commit=lambda: "our commit", committed=lambda _commit: our_files())


def on_kaggle(top: Path, packed: bytes, port: int, changes: dict[str, Any], *, damage: bool = False, earlier: Path | None = None, session: int | None = None) -> dict[str, Any]:
    """Run scripts/on_kaggle.py in folders of its own. Returns its facts, and the report if there is one."""
    (top / "in" / "code-of-somebody").mkdir(parents=True)
    (top / "in" / "code-of-somebody" / sender.CODE_FILE).write_bytes(packed + (b"x" if damage else b""))
    if earlier:
        shutil.copytree(earlier, top / "in" / "notebooks" / "somebody" / "trial")
    settings = {**sender.TRIALS["rehearsal"], "files": [], "try": None, "python": sys.executable, "port": port, "more": ["--tasks", "3"], **changes}
    text = (ROOT / "scripts" / "on_kaggle.py").read_text(encoding="utf-8")
    (top / "trial.py").write_text(sender.script_for(settings, packed, text, "our commit", session or (2 if earlier else 1)), encoding="utf-8")
    places = {"TRIAL_IN": str(top / "in"), "TRIAL_OUT": str(top / "out"), "TRIAL_WORK": str(top / "work")}
    done = subprocess.run(
        [sys.executable, "-I", str(top / "trial.py")], env={"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", ""), **places}, capture_output=True, text=True, timeout=300,
    )
    facts = json.loads((top / "out" / "facts.json").read_text(encoding="utf-8")) if done.returncode == 0 else {"problem": done.stderr}
    report = top / "out" / "trial" / "report-from-there.json"
    return {**facts, "report": json.loads(report.read_text(encoding="utf-8")) if report.exists() else None}


def trial_runs_done(out: Path) -> int:
    return int(trial.report(out)["runs_done"])


@NEEDS_WORKBENCH
class MachineTests(unittest.TestCase):
    def test_everything_that_can_happen_there(self) -> None:
        packed = sender.pack(our_files())
        with tempfile.TemporaryDirectory() as folder:
            top = Path(folder)
            (top / "tool").write_text(TOOL, encoding="utf-8")
            (top / "tool").chmod(0o755)
            with tarfile.open(top / "program.tar.gz", "w:gz") as tar:
                tar.add(top / "tool", "program-1.0/bin/tool")
            program = {"name": "program.tar.gz", "unpack": "tools", "url": (top / "program.tar.gz").as_uri(), "sha256": hashlib.sha256((top / "program.tar.gz").read_bytes()).hexdigest()}
            cases: dict[str, tuple[dict[str, Any], bool]] = {
                "as planned": ({"files": [program], "try": ["{work}/tools/bin/tool", "--version"]}, False),
                "the first server needs too much memory": ({"server": [FAILS, STAND_IN]}, False),
                "no server starts": ({"server": [FAILS, FAILS]}, False),
                "the server breaks down once": ({"server": [["{python}", "-c", FRAIL, "{port}"]]}, False),
                "the time is up": ({"most_hours": 0}, False),
                "our program fails": ({"options": {}}, False),
                "the server has another name": ({"server": [STAND_IN[:-2]]}, False),
                "a file is not the one we expect": ({"files": [{**program, "sha256": "0" * 64}]}, False),
                "our code is damaged": ({}, True),
                "the program does not run there": ({"try": ["/bin/sh", "-c", "echo GLIBC_9 not found; exit 1"]}, False),
            }
            with ThreadPoolExecutor(4) as pool:
                jobs = {
                    name: pool.submit(on_kaggle, top / str(number), packed, 18100 + number, changes, damage=damage)
                    for number, (name, (changes, damage)) in enumerate(cases.items())
                }
                found = {name: job.result() for name, job in jobs.items()}
            replies = (top / "3" / "out" / "trial" / "replies.jsonl").read_text(encoding="utf-8")
            whole = top / "0" / "out" / "trial"
            here = trial.report(whole)
            # A session that was stopped halfway, and one that goes on from there.
            half = Path(shutil.copytree(whole, top / "half", ignore=shutil.ignore_patterns("again.jsonl", "report-from-there.json")))
            lines = (whole / "replies.jsonl").read_text(encoding="utf-8").splitlines(keepends=True)
            (half / "replies.jsonl").write_text("".join(lines[: len(lines) // 2]), encoding="utf-8")
            self.assertLess(trial_runs_done(half), 9)
            second = on_kaggle(top / "second", packed, 18150, {}, earlier=half)
            gone_on = (top / "second" / "out" / "trial" / "replies.jsonl").read_text(encoding="utf-8").splitlines(keepends=True)

        for name in ("as planned", "the first server needs too much memory", "the server breaks down once"):
            with self.subTest(name):
                self.assertNotIn("problem", found[name])
                report = found[name]["report"]
                self.assertEqual((report["tasks_the_model_can_do"], report["runs_done"], report["seeds"]["same_reply"]), (3, 9, 3))
        self.assertEqual(found["as planned"]["report"], json.loads(json.dumps(here)), "the stored replies give the same report here")
        self.assertEqual(found["as planned"]["our_commit"], "our commit")
        self.assertRegex(found["as planned"]["program_says"], r"^version 7, asked with --version, libraries in \S+/work/llama$")
        self.assertEqual(gone_on[: len(lines) // 2], lines[: len(lines) // 2])
        self.assertEqual((len(gone_on), second["report"]["runs_done"], second["report"]["seeds"]["same_reply"]), (len(lines), 9, 3))
        self.assertEqual(found["the first server needs too much memory"]["servers_that_did_not_start"], [0])
        self.assertEqual(found["the server breaks down once"]["servers_that_broke_down"], 1)
        asked = [json.loads(line)["key"] for line in replies.splitlines() if "message" in json.loads(line)]
        self.assertEqual(len(asked), len(set(asked)), "after a breakdown, no stored reply is asked for again")
        for name, words in {
            "no server starts": "no server started", "the time is up": "stopped after 0 hours", "our program fails": "run_own_model.py ended with 1",
            "the server has another name": "run_own_model.py ended with 1",
            "a file is not the one we expect": "program.tar.gz is not the file that we expect", "our code is damaged": "code.pack is not the file that we expect",
            "the program does not run there": "sh does not run here",
        }.items():
            with self.subTest(name):
                self.assertIn(words, found[name]["problem"])
                self.assertIsNone(found[name]["report"])
        self.assertEqual(found["the program does not run there"]["program_says"], "GLIBC_9 not found")


class KaggleTests(unittest.TestCase):
    def test_the_tool_gets_one_key_only_and_never_shows_it(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            tool = Path(folder) / "kaggle"
            tool.write_text("#!/bin/sh\nenv\n", encoding="utf-8")
            tool.chmod(0o755)
            keys = {"KAGGLE_API_TOKEN": "a-token", "NVIDIA_API_KEY": "another", "GEMINI_API_KEY": "a third"}
            with mock.patch.object(sender, "TOOL", tool), mock.patch.object(sender, "load_dotenv_quietly"), mock.patch.dict(os.environ, keys):
                said = sender.kaggle("config", "view")
        self.assertIn("KAGGLE_API_TOKEN=(token)", said)
        self.assertNotRegex(said, "a-token|NVIDIA|GEMINI")

    @NEEDS_WORKBENCH
    def test_nothing_starts_too_early_or_in_public(self) -> None:
        """A stand-in for Kaggle, which needs a while for every new version of our code."""
        create, version, push = ("datasets", "create"), ("datasets", "version"), ("kernels", "push")
        good = "Kernel version 1 successfully pushed.  Please check progress at …"
        cases: list[tuple[str, int, bool, int, str, list[tuple[str, str]], str]] = [
            ("the first time", 0, True, 3, good, [create, push], ""),
            ("a new version", 4, True, 3, good, [version, push], ""),
            ("a public folder", 0, False, 1, good, [create], "private"),
            ("it never gets ready", 4, True, 999, good, [version], "ready"),
            ("our folder is not attached", 0, True, 1, f"The following are not valid dataset sources: ['x']\n{good}", [create, push], "did not take"),
        ]
        for name, there, private, slow, answer, expected, words in cases:
            asked: list[tuple[str, ...]] = []
            state = {"version": there, "wait": 0}
            script: dict[str, Any] = {}

            def kaggle(*command: str, may_fail: bool = False) -> str:
                asked.append(command)
                if command[0] == "config":
                    return "Configuration values from x\n- username: somebody\n"
                if command[:2] in (create, version):
                    state.update(version=state["version"] + 1, wait=slow)
                if command[:2] == ("datasets", "status"):
                    state["wait"] -= 1
                    known = state["version"] - (state["wait"] > 0)  # the old version is still there
                    return json.dumps({"status": "ready", "current_version_number": known}) if known else "404 - Not Found"
                if command[:2] == ("datasets", "metadata"):
                    about = {"info": {"title": "x", **({"isPrivate": True} if private else {})}}
                    (Path(command[-1]) / "dataset-metadata.json").write_text(json.dumps(about), encoding="utf-8")
                if command[:2] == push:
                    script.update(json.loads((Path(command[3]) / "kernel-metadata.json").read_text(encoding="utf-8")))
                    return answer
                return ""

            refused = self.assertRaisesRegex(SystemExit, words) if words else contextlib.nullcontext()
            with self.subTest(name), mock.patch.object(sender, "kaggle", kaggle), mock.patch.object(sender.time, "sleep"), \
                    without_git(), contextlib.redirect_stdout(io.StringIO()):
                with refused:
                    sender.send("lightning", 1)
                self.assertEqual([command[:2] for command in asked if command[:2] in (create, version, push)], expected)
                self.assertFalse({"-u", "--public"} & {word for command in asked for word in command})
                if push in expected:
                    self.assertEqual(state["wait"], 0, "it waits for the new version, and not longer")
                    self.assertIs(script["is_private"], True)
                    self.assertEqual((script["enable_gpu"], script["machine_shape"]), (True, "NvidiaTeslaT4"))
                    self.assertEqual(script["dataset_sources"], ["somebody/btech-trial-code"])

    @NEEDS_WORKBENCH
    def test_a_second_session_gets_the_results_of_the_first(self) -> None:
        with tempfile.TemporaryDirectory() as folder, without_git():
            pages = []
            for session in (1, 2):
                sender.write("qwen", Path(folder) / str(session), "somebody", session)
                page = json.loads((Path(folder) / str(session) / "script" / "kernel-metadata.json").read_text(encoding="utf-8"))
                pages.append((page["id"], page["title"], page["kernel_sources"]))
        self.assertEqual(pages, [
            ("somebody/btech-trial-qwen", "btech-trial-qwen", []), ("somebody/btech-trial-qwen-2", "btech-trial-qwen-2", ["somebody/btech-trial-qwen"]),
        ])

    def test_the_script_with_its_settings_is_a_program(self) -> None:
        text = (ROOT / "scripts" / "on_kaggle.py").read_text(encoding="utf-8")
        for one in sender.TRIALS.values():
            filled = sender.script_for(one, b"code", text, "our commit")
            compile(filled, "trial.py", "exec")
            settings = json.loads(eval(re.search(r"json\.loads\((.*)\)\n", filled)[1]))  # type: ignore[index]
            self.assertEqual((settings["options"], settings["server"], settings["code"]["sha256"]), (one["options"], one["server"], hashlib.sha256(b"code").hexdigest()))


if __name__ == "__main__":
    unittest.main()

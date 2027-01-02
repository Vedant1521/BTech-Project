"""The short test with the real model (docs/order-study-technical-test.md), played on this machine with a stand-in."""
from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import sys
import unittest
from dataclasses import asdict
from pathlib import Path
from typing import Any
from unittest import mock

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]

import check_seeds
import check_technical_test as judge
import rehearse_sessions as rehearsal
import run_order_study as program
import send_to_kaggle as sender
from order_study.databases import SEEN, database
from test_study_sessions import NEEDS_BENCHMARKS, WithFolder, free_port

TEST = sender.TRIALS["technical-test"]


class GateTests(WithFolder):
    """The test may run before the freeze. The main study may not."""

    def start(self, databases: list[str], study: dict[str, Any], *more: str) -> None:
        arguments = ["run_order_study.py", "alone", "--out", str(self.folder / "out"), "--model", TEST["model"], "--options", json.dumps(TEST["options"]), "--base-url", "http://127.0.0.1:1/v1",
                     "--machine", "1", "--databases", *databases, "--study", json.dumps(study), *more]
        with mock.patch.object(sys, "argv", arguments), mock.patch.dict(os.environ, {"PYTHONHASHSEED": "0"}), mock.patch.object(program, "check_own_server", side_effect=AssertionError("the server was asked")), \
                mock.patch.object(httpx, "Client", side_effect=AssertionError("a client was made")):
            program.main()

    def test_only_the_known_tasks_with_the_settings_of_the_page(self) -> None:
        with self.assertRaisesRegex(AssertionError, "the server was asked"):
            self.start([SEEN], sender.TECHNICAL)
        self.assertEqual(json.loads((self.folder / "out/settings.json").read_text(encoding="utf-8"))["databases"], [SEEN])
        with self.assertRaisesRegex(SystemExit, "technical-test.md does not name these settings"):
            self.start([SEEN], {**sender.TECHNICAL, "live_runs": 1000})
        with self.assertRaisesRegex(SystemExit, "no database of the study goes with it"):
            self.start([SEEN, "workbench"], sender.TECHNICAL)

    def test_it_opens_no_door_for_the_main_study(self) -> None:
        with mock.patch.object(program, "PROTOCOL", ROOT / "docs" / "none.md"):
            for databases in (["workbench"], ["retail", "workbench"]):
                with self.assertRaisesRegex(SystemExit, "rules are not frozen yet. Write docs/none.md"):
                    self.start(databases, sender.TECHNICAL)
        with mock.patch.object(program, "TEST_RULES", ROOT / "docs" / "none.md"), self.assertRaisesRegex(SystemExit, "not frozen yet"):
            self.start([SEEN], sender.TECHNICAL)

    def test_the_page_names_what_runs(self) -> None:
        page = (ROOT / TEST["rules"]).read_text(encoding="utf-8")
        self.assertIn(f"**Study: `{json.dumps(asdict(program.Study(**sender.TECHNICAL)), sort_keys=True)}`**", page)
        self.assertEqual(json.loads(TEST["more"][TEST["more"].index("--study") + 1]), sender.TECHNICAL)
        self.assertEqual(TEST["model"], sender.TRIALS["study"]["model"])
        self.assertEqual(TEST["server"], sender.TRIALS["study"]["server"])
        self.assertIn("At most three hours for each session", page)
        self.assertEqual(TEST["most_hours"], 3)
        command = f"--session 1 --stages {' '.join(rehearsal.STAGES)}"
        self.assertIn(command, page)
        self.assertIn(command, sender.__doc__ or "")
        sender.check_rules(TEST)


class SeedTests(unittest.TestCase):
    def test_how_often_the_same_seed_brings_the_same_calls(self) -> None:
        def reply(request: str, number: int, item: str) -> dict[str, Any]:
            return {"key": f"{request}/reply_set/{number}", "message": {"tool_calls": [{"function": {"name": "look", "arguments": f'{{"item": "{item}"}}'}}]}}

        one = [reply("r", 0, "a"), reply("r", 1, "b"), reply("only here", 0, "a"), {"event": "sent"}]
        other = [reply("r", 0, "a"), reply("r", 1, "c"), reply("r", 2, "b"), reply("only there", 0, "a")]
        # Number 0 is the same again, and neither of the other two is. Number 1 is not, but one of the other two is.
        self.assertEqual(check_seeds.compare(one, other), {"replies_with_the_same_seed": 2, "same_calls": 1, "same_calls_expected_with_another_seed": 0.5})

    def test_the_record_says_what_the_pages_say(self) -> None:
        record = json.loads(check_seeds.RECORD.read_text(encoding="utf-8"))
        self.assertEqual((record["same_calls"], record["replies_with_the_same_seed"], record["same_calls_expected_with_another_seed"]), (21, 33, 16.84))


@NEEDS_BENCHMARKS
class WholeTests(WithFolder):
    def test_the_known_tasks(self) -> None:
        seen, whole = database(SEEN), database("workbench")
        trial = json.loads((ROOT / "runs/live-trial/candidates.json").read_text(encoding="utf-8"))
        self.assertEqual(set(seen.tasks), set(trial["public_runs"]))
        self.assertEqual(len(seen.tasks), 28)
        self.assertEqual({task: whole.says[task] for task in seen.tasks}, seen.says)
        self.assertEqual((seen.name, seen.benchmark), (SEEN, whole.benchmark))

    def test_two_sessions_as_on_kaggle(self) -> None:
        """The command that Kaggle will get, but a stand-in answers. Then our judge has to find all that we break."""
        port, packed, out = free_port(), sender.pack(sender.files_here()), self.folder / "study"
        here = {
            **TEST, "gpu": False, "files": [], "try": None, "python": sys.executable, "port": port,
            "server": [["{python}", "scripts/rehearse_sessions.py", "--stand-in", "{port}", "--databases", SEEN, "--step", "0.01"]],
        }
        earlier = None
        for session in (1, 2):
            with mock.patch.object(rehearsal, "as_on_kaggle", return_value=dict(here)), contextlib.redirect_stdout(io.StringIO()):
                left = rehearsal.one_session(self.folder / f"session-{session}", packed, session, earlier, port)
                assert left, (self.folder / f"session-{session}" / "said.txt").read_text(encoding="utf-8")[-3000:]
                sender.take_over(left.parent, out, session)
            self.assertEqual((out / "together.json").exists(), session == 2, "each session of question L2 needs a machine of its own")
            earlier = out
        again = judge.worked_out_again(out, self.folder / "again")
        self.enterContext(mock.patch.object(judge, "worked_out_again", return_value=again))  # once is enough, because it takes most of the time
        found = judge.check(out)
        self.assertEqual((found["ready"], found["different"]), (True, {}), found)
        self.assertEqual(found["requests"], sum(stage["requests"] for stage in found["stages"].values()))
        self.assertEqual(found["requests_that_the_trials_had_also_sent"] > 0, all(path.exists() for path in judge.TRIALS), "their replies are only on our own machine")
        self.assertEqual([session["problem"] for session in found["sessions"]], [None, None])
        said = json.dumps(found)
        for word in ("error", "wrong", "forecast\":", "news\":", "damage"):
            self.assertNotIn(word, said.replace('"forecast.json":', ""), "it must not say how runs end")

        def broken(number: int, name: str, change: Any) -> dict[str, bool]:
            folder = self.folder / f"broken-{number}"
            shutil.copytree(out, folder)
            (folder / name).write_text(change((folder / name).read_text(encoding="utf-8")), encoding="utf-8")
            return judge.check(folder)["conditions"]

        def another_number(text: str) -> str:
            stage = json.loads(text)
            return json.dumps({**stage, "summary": {**stage["summary"], "another": 1}})

        def cut_off(text: str) -> str:
            return json.dumps({**json.loads(text), "runs_that_were_cut_off": 1})

        def twice(text: str) -> str:
            return text + next(line for line in text.splitlines(keepends=True) if '"message"' in line)

        def old_seeds(text: str) -> str:
            lines = [json.loads(line) for line in text.splitlines()]
            return "".join(json.dumps({**line, "seed": judge.seed_of(line["key"])} if "key" in line else line) + "\n" for line in lines)

        self.assertEqual([which[0] for which, good in broken(1, "continue.json", another_number).items() if not good], ["3"])
        self.assertIn("5", [which[0] for which, good in broken(2, "together.json", cut_off).items() if not good])
        self.assertIn("2", [which[0] for which, good in broken(3, "replies.jsonl", twice).items() if not good])
        line = json.loads(next(line for line in (out / "replies.jsonl").read_text(encoding="utf-8").splitlines() if '"message"' in line))
        with mock.patch.object(judge, "seeds_sent_before", return_value={line["key"]: {judge.seed_of(line["key"])}}):
            self.assertEqual([which[0] for which, good in broken(4, "replies.jsonl", old_seeds).items() if not good], ["4"])
        (out / "again.json").unlink()
        self.assertEqual(judge.check(out)["stages_that_are_missing"], ["again"])


if __name__ == "__main__":
    unittest.main()

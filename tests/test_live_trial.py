"""Step 4.39: two agents that really act at the same time, tested here without a model, a GPU or Kaggle."""
from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for folder in ("src", "scripts", "tests"):
    if str(ROOT / folder) not in sys.path:
        sys.path.insert(0, str(ROOT / folder))

import run_live_trial as trial
import send_to_kaggle as sender
from order_study.practice import stand_in
from order_study.recorded import workbench_models
from study_orders import run_alone
from study_pairs import Stored
from study_together import FRESH, RunLog, TogetherJob
from test_kaggle_trial import NEEDS_WORKBENCH, on_kaggle, our_files
from test_study_after_news import BOTH_ADD, NAME, STORE
from test_study_together import BOTH_LOOK_FIRST, InTurn, model

RULES = (ROOT / "docs" / "live-trial-protocol.md").read_text(encoding="utf-8")
FOUND = json.loads(trial.CANDIDATES.read_text(encoding="utf-8"))


def pairs(number: int) -> list[dict[str, Any]]:
    return [{"tasks": [f"a{n}", f"b{n}"]} for n in range(number)]


class RuleTests(unittest.TestCase):
    def test_the_program_does_what_the_rules_say(self) -> None:
        numbers = (trial.LEAST, trial.SETS_ALONE, trial.FRESH_SETS, trial.MOST_PAIRS, trial.SAME_KIND, trial.FEWEST_PAIRS, trial.RUNS_TOGETHER)
        self.assertEqual(numbers, (0.05, 3, 5, 12, 2, 5, 240))
        for words in (
            "in at least 5% of overlapping runs", "alone, in 3 reply sets", "at most 2 pairs of the same kind", "at most 12 pairs", "With fewer than 5 pairs", "in 5 fresh reply sets",
            "at the same time: 240 runs", "five hours at most", "four requests at once",
        ):
            self.assertIn(words, RULES)
        self.assertEqual((sender.COMMON["parallel"], sender.COMMON["most_hours"]), (4, 5))

    def test_the_model_is_the_one_of_the_kaggle_trial(self) -> None:
        live, before = sender.TRIALS["live"], sender.TRIALS["qwen"]
        self.assertEqual({name: value for name, value in live.items() if name not in sender.LIVE}, before)
        sender.check_rules(live)
        with self.assertRaisesRegex(SystemExit, "live-trial-protocol.md does not name"):
            sender.check_rules({**live, "options": {**live["options"], "temperature": 0.7}})

    def test_the_candidates_are_all_pairs_of_the_public_runs(self) -> None:
        everything = json.loads((ROOT / "runs/recorded-runs/pairs-at-risk.json").read_text(encoding="utf-8"))
        chance = {tuple(pair["tasks"]): pair["chance"].get("qwen-3.5-flash", 0) for pair in everything if pair["database"] == "workbench"}
        listed = {tuple(pair["tasks"]): pair["public_forecast"] for pair in FOUND["pairs"]}
        self.assertEqual(listed, {pair: share for pair, share in chance.items() if share >= 0.05})
        self.assertEqual((len(listed), len(trial.tasks_in(FOUND)), set(FOUND["public_runs"])), (18, 28, set(trial.tasks_in(FOUND))))
        self.assertIn(f"In {len(listed)} pairs of tasks", RULES)
        self.assertIn(f"their {len(trial.tasks_in(FOUND))} tasks", RULES)

    @unittest.skipUnless(workbench_models(), "needs the recorded runs, see scripts/get_benchmarks.sh")
    def test_the_list_can_be_made_again(self) -> None:
        again = json.loads(json.dumps(trial.candidates_from_public_runs()))
        self.assertEqual(again, {name: FOUND[name] for name in again})


class PlanTests(unittest.TestCase):
    def test_the_pairs_take_turns(self) -> None:
        for number, each in ((12, 20), (8, 30), (7, 35), (5, 48)):  # 7 * 35 = 245, because all pairs get the same
            runs = trial.runs_of(pairs(number))
            self.assertEqual(Counter(pair for _number, pair in runs), Counter({pair: each for pair in range(number)}))
            self.assertEqual([pair for _number, pair in runs[: 2 * number]], [*range(number)] * 2)
            self.assertEqual(len(set(runs)), len(runs))
        self.assertEqual(trial.runs_of(pairs(4)), [])

    def test_the_last_digits_may_differ(self) -> None:
        self.assertEqual(trial.rounded({"a": [0.1 + 0.2, (1, True, None, "x")]}), {"a": [0.3, [1, True, None, "x"]]})


class StoreTests(unittest.TestCase):
    """On the practice store, where every outcome is known."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        for name, value in (("WHERE", NAME), ("SETS_ALONE", 2)):
            patch = mock.patch.object(trial, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def stored(self, asked: Any) -> Stored:
        return Stored(self.folder / "replies.jsonl", "stand-in", json.dumps({"max_tokens": 10}), asked.log.attempts)

    def test_right_ends_are_counted_with_and_without_news(self) -> None:
        """Both look first: one sum is lost, and nobody is told anything new. Or the second one starts after the first one has ended: all is well, but it is told something new."""
        for after, right in ((BOTH_LOOK_FIRST, 0), ({("Add 7", 0): ("Add 5", "end")}, 3)):
            with self.subTest(right=right), tempfile.TemporaryDirectory(dir=self.folder) as folder:
                asked, log = model(folder, InTurn(dict(after))), RunLog(Path(folder) / "together.jsonl")
                for number in range(3):
                    log.follow(STORE, asked, BOTH_ADD, number)
                job = TogetherJob(Stored(Path(folder) / "replies.jsonl", "stand-in", json.dumps({"max_tokens": 10}), asked.log.attempts), NAME, BOTH_ADD, list(log.done.values()), (), "x")
                self.assertEqual(trial.right_ends(job), right)

    def test_the_forecast_leaves_out_runs_that_failed(self) -> None:
        asked = model(str(self.folder), InTurn({}))
        runs = {(task, reply_set): run_alone(STORE, STORE.agent(asked, task, reply_set)) for task in BOTH_ADD for reply_set in range(3)}
        job = trial.AloneJob(self.stored(asked), BOTH_ADD, (0, 1, 2))
        usual = trial.forecast_alone(job)
        assert usual
        self.assertEqual(usual["right_alone"], [3, 3])
        self.assertGreater(usual["error"], 0.1)
        self.assertGreater(usual["news"], 0.1)
        self.assertNotAlmostEqual(usual["news"], 0.5)
        self.assertAlmostEqual(usual["error"] + usual["news"], 1)  # both add: whoever is not told about the other one undoes its work
        for task, right in ((BOTH_ADD[0], [2, 3]), (BOTH_ADD[1], [3, 2])):
            wrong = runs[task, 0]._replace(changed={})
            with mock.patch.object(trial, "alone_job", lambda one, task=task, wrong=wrong: wrong if one[2:] == (task, 0) else runs[one[2:]]):
                found = trial.forecast_alone(job)
            assert found
            self.assertEqual(found["right_alone"], right)
            self.assertLess(found["error"], usual["error"] - 0.05)
            self.assertAlmostEqual(found["news"], usual["news"])
        self.assertIsNone(trial.forecast_alone(job._replace(sets=(0, 9))), "a reply is missing")

    def test_the_choice_looks_at_all_pairs(self) -> None:
        """Also at those that the public runs do not name. No task twice, and none without a forecast."""
        asked = model(str(self.folder), InTurn({}))
        tasks = ["add-5-apples", "add-7-apples", "set-3-apples", "add-5-beans", "add-7-beans", "look-beans"]
        for task in tasks:
            for reply_set in range(2):
                run_alone(STORE, STORE.agent(asked, task, reply_set))
        with ThreadPoolExecutor(1) as pool:
            found = trial.choose_pairs(self.stored(asked), tasks, pool)  # type: ignore[arg-type]
            missing = trial.choose_pairs(self.stored(asked), [*tasks, "look-apples"], pool)  # type: ignore[arg-type]
        assert found
        self.assertIsNone(missing)
        used = [task for pair in found["pairs"] for task in pair["tasks"]]
        self.assertEqual((len(used), len(set(used)), "look-beans" in used), (4, 4, False))
        self.assertEqual({len({task.rsplit("-", 1)[1] for task in pair["tasks"]}) for pair in found["pairs"]}, {1})
        self.assertEqual(found["pairs"][0]["first_forecast"], max(row["error"] for row in found["pairs_with_a_forecast"]))
        with mock.patch.object(trial, "choose", return_value=[]) as choose, ThreadPoolExecutor(1) as pool:
            trial.choose_pairs(self.stored(asked), tasks, pool)  # type: ignore[arg-type]
        self.assertEqual(choose.call_args.args[2:5], (12, 2, 0.05))

    def test_the_whole_report(self) -> None:
        """Agents that sometimes fail alone, with a run that was cut off. The fresh sets differ from the first ones."""
        tasks, options = ["add-5-apples", "add-5-beans", "add-7-apples", "add-7-beans"], {"max_tokens": 10}
        (self.folder / "settings.json").write_text(json.dumps({"model": "stand-in", "options": options, "tasks": tasks, "runs": 7}), encoding="utf-8")
        slow = InTurn({})
        slow.inner = stand_in(faults=0.3)
        asked, log = model(str(self.folder), slow), RunLog(self.folder / "together.jsonl")
        right: dict[tuple[str, bool], int] = Counter()
        for task in tasks:
            for reply_set in (*range(2), *range(FRESH, FRESH + trial.FRESH_SETS)):
                run = run_alone(STORE, STORE.agent(asked, task, reply_set))
                right[task, reply_set >= FRESH] += STORE.done(task, run.said, run.calls, run.changed)
        with mock.patch.multiple(trial, ProcessPoolExecutor=lambda _workers: ThreadPoolExecutor(1), FEWEST_PAIRS=2, speed=lambda _replies: {}):
            self.assertEqual(trial.report(self.folder)["unfinished"], "not every pair has a run")
            log.add({"run": f"{NAME}/add-5-beans/add-7-beans/0"})
            for item in ("apples", "beans"):
                for number in range(4):
                    log.follow(STORE, asked, (f"add-5-{item}", f"add-7-{item}"), number)
            found = trial.report(self.folder)
        self.assertEqual((found["runs_planned"], found["summary"]["runs"], found["runs_that_were_cut_off"], found["attempts"]), (8, 8, 1, asked.log.attempts))
        self.assertEqual({task: sum(sets) for task, sets in found["right_alone"].items()}, {task: right[task, False] for task in tasks})
        self.assertTrue(any(right[task, True] < trial.FRESH_SETS for task in tasks))
        nobody = []
        for pair in found["pairs"]:
            self.assertEqual(pair["right_alone_in_the_fresh_sets"], [f"{right[task, True]} of 5" for task in pair["tasks"]])
            nobody.append(right[pair["tasks"][0], True] / 5 * right[pair["tasks"][1], True] / 5)
            self.assertAlmostEqual(pair["right_ends_if_nobody_overlapped"], nobody[-1])
        self.assertAlmostEqual(found["right_ends_if_nobody_overlapped"], sum(nobody) / 2)
        self.assertAlmostEqual(found["right_ends"], sum(pair["right_ends"] for pair in found["pairs"]) / 8)
        self.assertEqual(found["verdict"], found["summary"]["errors"]["verdict"])


class ResultTests(unittest.TestCase):
    """The result page says what the stored report says."""

    REPORT = json.loads((ROOT / "runs/live-trial/live/report.json").read_text(encoding="utf-8"))
    PAGE = RULES.partition("\n## Result\n")[2]

    def test_the_main_numbers(self) -> None:
        def points(value: float) -> str:
            return f"{100 * value:+.1f}".replace("-", "−")

        for name in ("errors", "news"):
            found = self.REPORT["summary"][name]
            low, high = map(points, found["interval_95"])
            cells = [f"{100 * found['in_overlapping_runs']:.1f}%", f"{100 * found['foretold']:.1f}%", f"{points(found['difference'])} points", f"{low} to {high}"]
            self.assertIn(" | ".join(cells), self.PAGE.replace("**", ""))
        self.assertEqual(self.REPORT["verdict"], "cannot tell")
        self.assertIn("27 December 2026: we cannot tell.", self.PAGE)
        self.assertIn(f"In {100 * self.REPORT['right_ends']:.0f}% of the runs the final records were right", self.PAGE)
        self.assertIn(f"it would have been {100 * self.REPORT['right_ends_if_nobody_overlapped']:.0f}%", self.PAGE)
        self.assertIn(f"it says {100 * self.REPORT['forecast_without_their_times']:.0f}% and not {100 * self.REPORT['summary']['errors']['foretold']:.0f}%", self.PAGE)

    def test_each_pair(self) -> None:
        rows = re.findall(r"^\| [^|]+ \| (\d+) \| ([\d.]+) \| (\d+) \| (\d+) \|$", self.PAGE, re.M)
        pairs = self.REPORT["pairs"]
        self.assertEqual({pair["runs"] for pair in pairs}, {24})
        self.assertEqual(rows, [(str(pair["errors"]), f"{24 * pair['forecast']:.1f}", str(pair["runs_with_news"]), str(pair["right_ends"])) for pair in pairs])
        self.assertIn(f"In {sum(pair['errors'] for pair in pairs)} of 240 runs", self.PAGE)

    def test_the_trial_followed_the_rules(self) -> None:
        self.assertEqual((self.REPORT["runs_planned"], self.REPORT["summary"]["runs"], self.REPORT["runs_that_were_cut_off"]), (240, 240, 0))
        self.assertEqual((self.REPORT["pairs_chosen"], len(self.REPORT["pairs_with_a_forecast"]), self.REPORT["tasks_done_in_two_of_three_sets"]), (10, 16, 24))
        self.assertIn(f"{self.REPORT['attempts']:,} requests at {self.REPORT['speed']['seconds_per_request']} seconds each", self.PAGE)


class SenderTests(unittest.TestCase):
    def test_what_goes_there_and_where_the_results_go(self) -> None:
        self.assertLessEqual({"docs/live-trial-protocol.md", "runs/live-trial/candidates.json"}, set(sender.OURS))

        def bring(*command: str) -> str:
            asked.append(command[2])
            (Path(command[command.index("-p") + 1]) / "facts.json").write_text("{}", encoding="utf-8")
            return ""

        asked: list[str] = []
        with tempfile.TemporaryDirectory() as folder, mock.patch.multiple(sender, ROOT=Path(folder), kaggle=bring, user_name=lambda: "somebody"):
            for name in ("live", "live-rehearsal", "rehearsal"):
                sender.fetch(name, 1)
            found = sorted(str(path.parent.relative_to(folder)) for path in Path(folder).rglob("facts.json"))
        self.assertEqual(found, ["runs/kaggle-trial/rehearsal", "runs/live-trial/live", "runs/live-trial/rehearsal"])
        self.assertEqual(asked, ["somebody/btech-trial-live", "somebody/btech-trial-live-rehearsal", "somebody/btech-trial-rehearsal"])


FRAIL = """
import os, sys
sys.path[:0] = ["src", "scripts"]
import run_live_trial as trial
class Frail(trial.ThreadingHTTPServer):
    left = 1200  # the runs alone need 994 requests, and the 48 overlapping runs 464
    def process_request(self, *request):
        Frail.left -= 1
        if Frail.left < 0 and not os.path.exists("broken"):
            open("broken", "w").close()
            os._exit(1)
        super().process_request(*request)
trial.ThreadingHTTPServer = Frail
trial.stand_in(int(sys.argv[1]), "stand-in")
"""


@NEEDS_WORKBENCH
class MachineTests(unittest.TestCase):
    def test_a_whole_session(self) -> None:
        """On folders of its own, as Kaggle would run it. The stand-in always does the same alone, so the forecast is exactly right, also if the server breaks down once."""
        packed = sender.pack(our_files())
        live = {**sender.TRIALS["live-rehearsal"], "files": [], "try": None, "more": ["--runs", "48"]}
        cases = {"as planned": live, "the server breaks down": {**live, "server": [["{python}", "-c", FRAIL, "{port}"]]}}
        with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(2) as pool:
            jobs = {name: pool.submit(on_kaggle, Path(folder) / str(n), packed, 18200 + n, changes) for n, (name, changes) in enumerate(cases.items())}
            for name, job in jobs.items():
                with self.subTest(name=name):
                    facts = job.result()
                    self.assertIsNone(facts.get("problem"))
                    self.assertEqual(facts.get("servers_that_broke_down", 0), int(name != "as planned"))
                    found = facts["report"]
                    self.assertEqual((found["tasks_done_in_two_of_three_sets"], found["pairs_chosen"], found["runs_planned"], found["summary"]["runs"]), (28, 12, 48, 48))
                    self.assertEqual((found["summary"]["errors"]["difference"], found["summary"]["news"]["difference"], found["verdict"]), (0, 0, "right"))
                    self.assertGreater(found["summary"]["errors"]["in_overlapping_runs"], 0.2)
                    self.assertEqual(found["right_ends_if_nobody_overlapped"], 1)
                    self.assertLess(found["right_ends"], 0.8)
                    self.assertEqual(found["runs_that_were_cut_off"] > 0, name != "as planned")
                    self.assertTrue(all(pair["runs"] == 4 for pair in found["pairs"]))


if __name__ == "__main__":
    unittest.main()

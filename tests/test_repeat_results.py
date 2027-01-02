"""The program that repeats our stored results (scripts/repeat_results.py)."""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import repeat_results as program  # noqa: E402

# Results that the program cannot work out again, each with the reason.
NOT_REPEATED = {
    r"confirmatory-v2\.[12]/manifest\.json": "a frozen run, repeated in step 2.12 and checked by reproduce_from_manifests.py",
    r"(k1|k2)-\w+/report\.json|live-(pilot|checks)/[\w-]+/report\.json": "a live run, worked out from replies that may not be published",
    r"pilot-reading/.+": "drawn from replies that may not be published, or answers of people",
    r"kaggle-trial/\w+/report\.json": "a live run on Kaggle",
    r"live-trial/.+": "a live run on Kaggle, and the list of pairs that its own test makes again",
    r"after-news-check/.+|corrections-2026-12-23/.+|recorded-runs/draft-checks\.json": "has a script or test of its own that repeats it",
    r"order-study-sizing/excess(-check)?\.json": "takes several commands and more than an hour. They stand at the top of size_excess.py and check_excess.py",
    r"order-study/rehearsal.*": "a rehearsal with stand-in models, repeated by the tests of the study",
    r"order-study-rehearsal/.+": "it is cut off at other moments each time, and compares two studies by itself",
    r"p1-reply-metadata/records-200s\.json": "a longer version of reply-metadata",
    r"soundness-2026-12-24/original-explorer\.json": "shows the faults of the old explorer, so today's code must differ",
}


class ComparisonTests(unittest.TestCase):
    OLD = {"sources": {"src/a.py": "1"}, "revision": "abc", "rows": [{"pairs": 7, "share": 0.1, "median_ms": 5.0}, {"pairs": 2}], "ok": True}

    def differs(self, new: object) -> dict[str, list[object]]:
        return program.differences(self.OLD, new)[1]

    def test_only_results_count(self) -> None:
        new = json.loads(json.dumps(self.OLD)) | {"sources": {"src/b.py": "2"}, "revision": "def"}
        new["rows"][0]["median_ms"] = 9.0
        new["rows"][0]["share"] = 0.1 + 1e-17
        self.assertEqual(program.differences(self.OLD, new), (5, {}))

    def test_every_kind_of_change_is_seen(self) -> None:
        for what, change, expected in (
            ("another number", lambda new: new["rows"][0].update(pairs=8), {"/rows/0/pairs": [7, 8]}),
            ("a small change of a share", lambda new: new["rows"][0].update(share=0.10001), {"/rows/0/share": [0.1, 0.10001]}),
            ("a row is gone", lambda new: new["rows"].pop(), {"/rows/1/pairs": [2, "not there"], "/rows/length": [2, 1]}),
            ("a new value", lambda new: new.update(more=1), {"/more": ["not there", 1]}),
            ("1 is not True", lambda new: new.update(ok=1), {"/ok": [True, 1]}),
        ):
            with self.subTest(what):
                new = json.loads(json.dumps(self.OLD))
                change(new)
                self.assertEqual(self.differs(new), expected)

    def test_names_that_only_look_like_times_count(self) -> None:
        for name in ("pairs", "sources_read", "agents", "requests", "terms", "results"):
            with self.subTest(name):
                self.assertEqual(program.differences({name: 1}, {name: 2})[1], {f"/{name}": [1, 2]})
        for name in ("elapsed_s", "median_ms", "median_ns", "peak_kb", "seconds", "platform"):
            with self.subTest(name):
                self.assertEqual(program.differences({name: 1}, {name: 2})[1], {})

    def test_a_search_that_ran_out_of_time(self) -> None:
        """Its counts only show how fast the computer is. But it matters whether it ran out of time."""
        for cut_off, done in (({"timed_out": True}, {"timed_out": False}), ({"finished": False}, {"finished": True})):
            (name,) = cut_off
            with self.subTest(name):
                old = {"method": "a", "states": 5} | cut_off
                self.assertEqual(program.differences(old, old | {"states": 9})[1], {})
                self.assertEqual(program.differences(old, old | {"method": "b"})[1], {"/method": ["a", "b"]})
                self.assertEqual(program.differences(old, old | done)[1], {f"/{name}": [cut_off[name], done[name]], "/states": ["not there", 5]})
                self.assertEqual(program.differences(old | done, old | done | {"states": 9})[1], {"/states": [5, 9]})

    def test_changed_files(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "src").mkdir()
            (Path(folder) / "src/same.py").write_text("a", encoding="utf-8")
            (Path(folder) / "src/other.py").write_text("b", encoding="utf-8")
            a = "ca978112ca1bbdcafac231b39a23dc4da786eff8147c4e72b9807785afee48bb"  # sha256 of "a"
            found = program.changed_since({"src/same.py": a, "src/other.py": a, "src/gone.py": a, "tasks": "not a file"}, Path(folder))
            self.assertEqual(found, ["src/gone.py", "src/other.py"])


class ResultTests(unittest.TestCase):
    def test_every_entry_is_real(self) -> None:
        tracked = set(subprocess.run(["git", "ls-files", "runs", "scripts"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split())
        for name, result in program.RESULTS.items():
            with self.subTest(name):
                self.assertIn(f"runs/{result.stored}", tracked)
                self.assertIn(f"scripts/{result.command[0]}", tracked)
                self.assertIn(result.needs, ("nothing", "benchmarks", "recorded runs", "replies"))

    def test_no_stored_result_is_forgotten(self) -> None:
        """A new report with a list of sources has to be repeatable, or the reason has to stand above."""
        repeated = {result.stored for result in program.RESULTS.values()}
        reports = {name for name, _ in program.stored_reports()}
        self.assertGreater(len(reports), 40)
        excused = {name for name in reports if any(re.fullmatch(pattern, name) for pattern in NOT_REPEATED)}
        self.assertEqual(reports - repeated - excused, set())
        self.assertEqual(repeated & excused, set())
        for pattern in NOT_REPEATED:
            self.assertTrue(any(re.fullmatch(pattern, name) for name in reports), f"nothing fits {pattern}")

    def test_what_is_missing_is_said(self) -> None:
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(program, "BENCHMARKS", Path(folder) / "none"):
            self.assertIn("get_benchmarks.sh", str(program.missing("benchmarks")))
            self.assertIn("--recorded-runs", str(program.missing("recorded runs")))
            self.assertIsNone(program.missing("nothing"))

    def test_a_result_from_start_to_end(self) -> None:
        """One short result really runs, a wrong stored value is noticed, and a script that fails is reported."""
        found = program.run(["sizing-forecast-test"], 1)["sizing-forecast-test"]
        self.assertEqual((found.get("problem"), found.get("differ")), (None, {}))
        self.assertGreater(found["values_compared"], 50)
        real = program.differences
        with mock.patch.object(program, "differences", lambda old, new: real(old | {"planted": 1}, new)):
            self.assertEqual(program.run(["sizing-forecast-test"], 1)["sizing-forecast-test"]["differ"], {"forecast-test.json/planted": [1, "not there"]})
        for script, problem in (("no_such_script.py", "no_such_script.py"), ("check_report_tables.py --help", "it wrote no result")):
            broken = program.Result("order-study-sizing/forecast-test.json", script.split())
            with self.subTest(script), mock.patch.dict(program.RESULTS, {"broken": broken}):
                self.assertIn(problem, program.run(["broken"], 1)["broken"]["problem"])

    def test_a_script_that_crashes_after_writing_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / "copy/scripts/crashes.py"
            script.parent.mkdir(parents=True)
            script.write_text("import sys; open(sys.argv[1], 'w').write('{}'); sys.exit('it crashed')", encoding="utf-8")
            with mock.patch.dict(program.RESULTS, {"crashes": program.Result("task-overlap/report.json", ["crashes.py", "OUT"])}):
                self.assertEqual(program.repeat("crashes", Path(folder) / "copy"), {"problem": "it crashed"})


if __name__ == "__main__":
    unittest.main()

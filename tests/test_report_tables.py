"""The comparison of the BTech report's tables with our code (step 2.10)."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_report_tables as check  # noqa: E402


def stored(name: str) -> dict:
    return json.loads((check.FOLDER / f"{name}.json").read_text(encoding="utf-8"))


REPORT = stored("report")["counts"]


class ComparisonTests(unittest.TestCase):
    def test_each_kind_of_answer(self) -> None:
        report = {"a / x / n": 1, "a / y / n": 2, "a / w / n": 7, "a / z / n": 3, "b / x / n": 0}
        self.assertEqual(
            check.compare(report, {"a / x / n": 1, "a / y / n": 5, "a / w / n": 6, "b / x / n": 0, "c / other / n": 9}),
            {"a": {"same": 1, "differ": {"a / y / n": [2, 5], "a / w / n": [7, 6]}, "not given": ["a / z / n"]},
             "b": {"same": 1, "differ": {}, "not given": []}},
        )

    def test_every_changed_number_is_noticed(self) -> None:
        now = stored("current")
        before = {table: len(verdict["differ"]) for table, verdict in check.compare(REPORT, now).items()}
        for key in REPORT:
            if key in now and now[key] == REPORT[key]:
                after = check.compare(REPORT, now | {key: now[key] + 1})
                table = key.split(" / ")[0]
                self.assertEqual(len(after[table]["differ"]), before[table] + 1, key)

    def test_reading_the_outputs(self) -> None:
        evaluation = "\n".join([
            "| H1 | `h1:a` | 5 | 7 | 0.1 | 0 | 0 |",
            "| H1 | `h1:a` | `exhaustive` | 6 | 0.0% | 15 | 1 | 1 | 1 | 1 | 1 | 0 | 0 | - | False |",
            "| H1 | `h1:a` | `lossy_state_only_diagnostic` | 1 | 0.0% | 4 | 1 | 1 | 1 | 1 | 1 | 2 | 0 | - | False |",
            "| H1 | `h1:a@depth4` | `exhaustive` | 100 | 0.0% | 999 | 1 | 1 | 1 | 1 | 1 | 0 | 0 | - | False |",
            "- `H2` `h2:b`: min=((1) vs (2), D_min=0, viols=2/1) | rich=((1) vs (3), D_rich=1, viols=0/0) | delta_D=+1 | x",
            "- `H2` `h2:b`: min=((1) vs (2), D_min=0, viols=0/0) | rich=((1) vs (1), D_rich=0, viols=0/0) | delta_D=+0 | x",
            "- `H1` `h1:c_reuse`: |B0|=0, |B1|=1, |B1-B0|=1, old_dpor=3 -> default_missed=1 (ratio=0/1), alt_missed=0 "
            "(ratio=1/1), fresh_dpor=2 (missed=0), random_k=1_miss_rate=0.60 [note]",
            "- `shifted`: |B0|=1, |B1|=2, |B1-B0|=1, fresh_dpor=4 (missed=0), sweeps=6",
        ])
        facts = check.collect({"m13": evaluation})
        expected = {
            "cases / h1:a / states": 5, "cases / h1:a / full search orders": 6, "cases / h1:a / lossy orders": 1,
            "cases / h1:a / lossy missed": 2, "cases / h1:a@depth4 / full search orders": 100,
            "summary / full search / orders": 6, "summary / full search / calls": 15, "summary / full search / missed": 0,
            "summary / lossy / orders": 1, "summary / lossy / calls": 4, "summary / lossy / missed": 1,
            "forks / H2 / forks": 2, "forks / H2 / changed by the field": 1,
            "reuse / c_reuse / bugs in the old version": 0, "reuse / c_reuse / bugs in the new version": 1,
            "reuse / c_reuse / old orders": 3, "reuse / c_reuse / missed, default": 1, "reuse / c_reuse / missed, other": 0,
            "reuse / c_reuse / fresh orders": 2, "reuse / c_reuse / random miss rate": 0.6,
            "reuse / shifted / bugs in the old version": 1, "reuse / shifted / bugs in the new version": 2,
            "reuse / shifted / fresh orders": 4,
        }
        self.assertEqual(facts, expected)

        real = "\n".join(f"| `real_{name}` | {full} | {fewer} | 0% | 50 | {calls} | {full} | {again} | 1 | 1 | 1 | {missed} | 0 |"
                         for name, full, fewer, calls, again, missed in (("a", 12, 9, 36, 10, 0), ("b", 90, 1, 6, 2, 1)))
        facts = check.collect({"real-source": real})
        self.assertEqual((facts["real / a / source orders"], facts["real / b / source calls"], facts["real / b / source restarts"]), (9, 6, 2))
        self.assertEqual(facts["real / b / source missed"], 1)
        self.assertEqual([facts[f"real / all 12 / {what}"] for what in ("full search orders", "source orders", "source calls", "source restarts")],
                         [102, 10, 42, 12])


class StoredResultTests(unittest.TestCase):
    def test_todays_counts_are_those_of_the_code(self) -> None:
        """Everything but the real backends and 10,000 random workflows, which take minutes."""
        now = stored("current")
        found = check.collect(check.run_jobs(ROOT, {name: job for name, job in check.JOBS.items() if "10000" not in name}))
        self.assertGreater(len(found), 300)
        self.assertEqual({key: now.get(key) for key in found}, found)

    def test_the_verdicts_on_the_page(self) -> None:
        def verdict(name: str) -> dict[str, tuple[int, int, int]]:
            return {table: (found["same"], len(found["differ"]), len(found["not given"]))
                    for table, found in check.compare(REPORT, stored(name)).items()}

        old, middle, now = verdict("a137c1b"), verdict("a3bf31a"), verdict("current")
        self.assertEqual((old["summary"], now["summary"]), ((21, 0, 0), (14, 7, 0)))
        self.assertEqual(old["real"], (85, 0, 0))
        self.assertEqual(old["reuse"], (35, 0, 10))
        self.assertEqual((middle["cases"], now["cases"]), ((98, 0, 0), (98, 0, 0)))
        self.assertEqual((middle["caching"], now["caching"]), ((33, 0, 0), (31, 2, 0)))
        self.assertEqual(now["pilot"], (5, 0, 0))
        for what, expected in (("orders", ([158, 184, 184], [130, 130, 130])), ("calls", ([634, 655, 597], [584, 522, 464]))):
            self.assertEqual(tuple([stored(name)[f"summary / {mode} / {what}"] for name in ("a137c1b", "a3bf31a", "current")] for mode in ("field", "certified")), expected)
        self.assertEqual(check.compare(REPORT, stored("current"))["forks"]["differ"], {"forks / H3a / changed by the field": [7, 8]})
        self.assertEqual(now["stress"][1], 0)

    def test_the_real_backends(self) -> None:
        old, now = stored("a137c1b"), stored("current")
        for facts, orders in ((old, (285, 109, 491)), (now, (317, 228, 1070))):
            self.assertEqual(tuple(facts[f"real / all 12 / {what}"] for what in ("full search orders", "source orders", "source calls")), orders)
            self.assertFalse(any(value for key, value in facts.items() if key.startswith("real / ") and key.endswith("missed")))
        cases = {key.split(" / ")[1] for key in now if key.startswith("real / ")} - {"all 12"}
        self.assertEqual(len(cases), 12)
        self.assertEqual({case for case in cases if now[f"real / {case} / source orders"] < now[f"real / {case} / full search orders"]},
                         {"sqlite:shard_batch_k3_s2"})

    def test_the_other_numbers_on_the_page(self) -> None:
        now = stored("current")
        largest = "h1:independent_batch_k4_s2_faulty0"
        self.assertEqual(now[f"cases / {largest} / full search orders"], 2520)
        full, fewer = (now[f"summary / {mode} / orders"] - now[f"cases / {largest} / {mode} orders"] for mode in ("full search", "inferred field"))
        self.assertEqual((full, fewer, round(100 * (1 - fewer / full))), (295, 129, 56))
        for facts, cases in ((stored("a137c1b"), 4), (now, 8)):
            tighter = [key for key in facts if key.startswith("cases / ") and key.endswith(" / inferred field orders") and "@depth" not in key
                       and facts[key] < facts[key.replace("inferred field", "field")]]
            self.assertEqual(len(tighter), cases)

    def test_the_agent_and_not_the_field_causes_the_four_bugs(self) -> None:
        rows = stored("reuse-split")["bugs found in all orders"]
        self.assertEqual(sorted(rows), ["H1", "H2", "H3a", "H3b"])
        for found in rows.values():
            self.assertEqual([len(found[what]) for what in ("old version", "new version", "new field, old way of deciding")], [0, 1, 0])
        self.assertEqual(rows["H1"]["no new field, new way of deciding"], rows["H1"]["new version"])

    def test_the_stored_split_can_be_repeated(self) -> None:
        if subprocess.run(["git", "cat-file", "-e", "a137c1b^{commit}"], cwd=ROOT, capture_output=True).returncode:
            self.skipTest("this copy of the project has no history back to 9 December")
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "split.json"
            subprocess.run([sys.executable, str(ROOT / "scripts/check_old_reuse_rows.py"), "--out", str(out)], check=True, capture_output=True)
            self.assertEqual(json.loads(out.read_text(encoding="utf-8")), stored("reuse-split"))

    def test_todays_code_refuses_the_old_setting(self) -> None:
        sys.path.insert(0, str(ROOT / "src"))
        from exhaustive_ref.heldout_workflows import H1FleetReceiptWorkflow

        with self.assertRaisesRegex(ValueError, "excluded from protocol v2"):
            H1FleetReceiptWorkflow(rich_receipt=True, reuse_mode=True)

    def test_the_pairs_that_can_replace_them(self) -> None:
        record = json.loads((ROOT / "runs/confirmatory-v2.2/staged-6arm-reuse.json").read_text(encoding="utf-8"))
        for pair, random_misses in ((record["routing_and_4cell"]["reuse_4cell"][0], 25), (record["u4_staged_reuse"], 29)):
            self.assertEqual([sweep["missed"] for sweep in pair["sweeps"]].count(1), 3)
            self.assertEqual((len(pair["sweeps"]), pair["random_misses"], pair["random_seeds"]), (6, random_misses, 64))
        self.assertEqual(stored("current")["reuse / pilot dataset / random misses of 64"], 35)


if __name__ == "__main__":
    unittest.main()

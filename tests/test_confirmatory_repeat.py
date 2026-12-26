"""The comparison of the December run with its repeat (docs/protocol-v2.2.md)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import compare_confirmatory as repeat  # noqa: E402

CORRECTED = json.loads(repeat.CORRECTED.read_text(encoding="utf-8"))["results"]


def as_the_rules_expect() -> dict[str, Any]:
    """The December records with the changes that the rules ask for, put in by hand."""
    run = {name: json.loads((repeat.OLD / f"{name}.json").read_text(encoding="utf-8")) for name in repeat.FILES}
    staged = run["staged-6arm-reuse"]
    for start, family in (("u1", "U1_k8s_hpa"), ("u2", "U2_git_merge_queue"), ("u3", "U3_mcp_refund_escrow")):
        staged[f"{start}_funnel"], staged[f"{start}_utility"] = CORRECTED[family]["funnel"], CORRECTED[family]["utility"]
    for start in ("degraded", "healthy"):
        for kind in ("funnel", "utility"):
            staged["routing_and_4cell"][f"{start}_{kind}"] = CORRECTED[f"routing_{start}"][kind]
    for row in (*staged["routing_and_4cell"]["reuse_4cell"], staged["u4_staged_reuse"]):
        for key in [key for key in row if key.startswith("recontest_")]:
            row[key.replace("recontest_", "impacted_replay_")] = row.pop(key)
        if row["mechanism"] == "invariant_null":
            row["fresh_new_schedules"] = 21
    run["m19-gate"] |= {"cert_vs_albert_schedule_ties": 13, "cert_vs_albert_schedule_losses": 2}
    return run


def compared(run: dict[str, Any]) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as folder:
        for name, data in run.items():
            (Path(folder) / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
        return repeat.report(Path(folder))


def null_case(run: dict[str, Any]) -> dict[str, Any]:
    return next(row for row in run["staged-6arm-reuse"]["routing_and_4cell"]["reuse_4cell"] if row["mechanism"] == "invariant_null")


class CompareTests(unittest.TestCase):
    def test_the_old_run_breaks_exactly_the_rules_about_known_corrections(self) -> None:
        found = compared({name: json.loads((repeat.OLD / f"{name}.json").read_text(encoding="utf-8")) for name in repeat.FILES})
        broken = found["changed"]["broken"]
        self.assertFalse(found["the_december_run_stands"])
        outside = {path for path in broken if not path.startswith("funnels/")}
        self.assertEqual(outside, {"staged-6arm-reuse/reuse/invariant_null/fresh_new_schedules"})
        self.assertEqual(broken["funnels/U3_mcp_refund_escrow/utility/rich/stale_publications_accepted"], [57, 0])
        self.assertEqual(broken["funnels/U2_git_merge_queue/utility/rich/required_reviews"], [25, 153])

    def test_a_run_as_the_rules_expect_it(self) -> None:
        found = compared(as_the_rules_expect())
        self.assertEqual(found["changed"].keys(), {"expected"})
        self.assertEqual(len(found["changed"]["expected"]), 3)
        self.assertTrue(found["the_december_run_stands"])

    def test_what_may_change(self) -> None:
        run = as_the_rules_expect()
        row = run["unseen-confirmatory"]["rows"][0]
        row["median_ms"] *= 7
        row["tool_calls"] += 5
        run["unseen-confirmatory"]["rows"].reverse()  # another place is not a change
        run["unseen-confirmatory"]["timeout_control"]["exhaustive_schedules_at_cutoff"] += 1000
        run["m19-gate"]["cert_vs_albert_warm_time_wins"] = 9
        null = null_case(run)
        null["random_budget_schedules"] = null["sweeps"][0]["old_schedules"] = 21
        null["sweeps"][0]["categories"]["unchanged_safe"] = 4
        found = compared(run)
        self.assertEqual({kind: len(paths) for kind, paths in found["changed"].items()}, {"expected": 3, "work": 1, "orders": 3})
        self.assertTrue(found["the_december_run_stands"])
        self.assertEqual(found["times"]["repeat"]["faster_than_albert_style_warm"], 9)
        self.assertEqual(found["times"]["december"]["faster_than_albert_style_warm"], 1)

    def test_what_must_not_change(self) -> None:
        def other_case(run: dict[str, Any]) -> dict[str, Any]:
            return run["staged-6arm-reuse"]["u4_staged_reuse"]

        faults: dict[str, Callable[[dict[str, Any]], Any]] = {
            "another number of orders": lambda run: run["unseen-confirmatory"]["rows"][3].update(schedules=99),
            "a violation missed": lambda run: run["unseen-confirmatory"]["rows"][3].update(missing=1),
            "a row gone": lambda run: run["unseen-confirmatory"]["rows"].pop(),
            "less work": lambda run: run["unseen-confirmatory"]["rows"][3].update(tool_calls=1),
            "a time gone": lambda run: run["unseen-confirmatory"]["rows"][3].pop("median_ms"),
            "another witness": lambda run: run["unseen-confirmatory"]["witnesses"][0].update(witness="0"),
            "a search that hits its limit": lambda run: run["unseen-confirmatory"]["timeout_control"]["reduced_comparisons"][1].update(timed_out=True),
            "a real system": lambda run: run["real-systems"]["rows"][0].update(dpor_schedules=1),
            "the cache": lambda run: run["m15-cache-summary"]["invalidation_checks"][0].update(invalidated=False),
            "the ranking": lambda run: run["m18-ranking"]["results"][0].update(average_precision=0.6),
            "a key was found": lambda run: run["m17-calibration"].update(has_live_api_keys=True),
            "a corrected funnel": lambda run: run["staged-6arm-reuse"]["u3_utility"][0].update(stale_publications_accepted=118),
            "the known correction is not there": lambda run: null_case(run).update(fresh_new_schedules=20),
            "reuse misses more": lambda run: null_case(run)["sweeps"][0].update(missed=1),
            "more orders in another case": lambda run: other_case(run).update(random_budget_schedules=21),
            "the gate opens": lambda run: run["m19-gate"].update(retreat_triggered=False),
            "a win over the other mode": lambda run: run["m19-gate"].update(cert_vs_albert_schedule_wins=1),
            "ties not counted": lambda run: run["m19-gate"].pop("cert_vs_albert_schedule_ties"),
            "a number became a text": lambda run: run["m19-gate"].update(total_unseen_cases="15"),
        }
        for name, plant in faults.items():
            with self.subTest(name):
                run = as_the_rules_expect()
                plant(run)
                found = compared(run)
                self.assertFalse(found["the_december_run_stands"])
                self.assertTrue(found["changed"]["broken"])


if __name__ == "__main__":
    unittest.main()

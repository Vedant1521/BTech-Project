"""The numbers in the finished steps of the checklist, worked out again from the stored records.

If a record or a sentence changes, one of these tests fails. So the checklist cannot drift away from the results.
"""
from __future__ import annotations

import json
import re
import unittest
from datetime import date, timedelta
from functools import cache
from math import floor
from pathlib import Path
from statistics import median
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
WORDS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")


@cache
def record(name: str) -> Any:
    return json.loads((ROOT / "runs" / f"{name}.json").read_text(encoding="utf-8"))


@cache
def page(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def step(number: str) -> str:
    """The text of a step with all its points, without the link targets."""
    (text,) = re.findall(rf"^- \[[x ]\] \*\*{re.escape(number)} .*\n(?:  .*\n)*", page("docs/progress-checklist.md"), re.M)
    return re.sub(r"\]\([^)]*\)", "]", text)


def rounded(value: float) -> int:
    return floor(value + 0.5)


def pairs(name: str) -> tuple[int, int, int]:
    """Pairs of tasks in which order can matter, all pairs, and pairs that can end as after no turn."""
    parts = record(f"original-tasks/{name}")["domains"].values()
    return sum(part["counts"]["meet"] for part in parts), sum(part["other_pairs"] for part in parts), sum(part["counts"]["result_never_in_turn"] for part in parts)


def sets_that_go_wrong(pair: dict[str, Any], what: str) -> int:
    """In how many reply sets can the two agents end as after no turn, or book twice although a turn does not?"""
    count = 0
    for one in pair["sets"]:
        apart = [end for name, end in one["ends"].items() if name not in one["in_turn"]]
        twice_in_turn = max(one["ends"][name]["double_bookings"] for name in one["in_turn"])
        count += any(end["double_bookings"] > twice_in_turn for end in apart) if what == "books twice" else bool(apart)
    return count


class FinishedStepTests(unittest.TestCase):
    def says(self, number: str, *sentences: str) -> None:
        for sentence in sentences:
            with self.subTest(step=number):
                self.assertIn(sentence, step(number))

    def test_december(self) -> None:
        gates = [record(f"confirmatory-{version}/m19-gate") for version in ("v2.1", "v2.2")]
        self.assertEqual([gate["sound_missing_total"] for gate in gates], [0, 0])
        self.says("M13", *(f"No bug missed in {gate['total_unseen_cases']} cases" for gate in gates))
        then, now = ([runs for runs in gate["m15_break_even_runs"].values() if runs] for gate in gates)
        never = {sum(not runs for runs in gate["m15_break_even_runs"].values()) for gate in gates}
        self.assertEqual((len(set(now)), never), (1, {1}))
        self.says("M15", f"after {min(then)} to {max(then)} runs in December, after {now[0]} in the", "in one of three test suites never")
        self.assertEqual([gate["methods_claim_maintained"] for gate in gates], [False, False])
        self.says("M19", "The speed claim was withdrawn")

    def test_the_fastest_search_of_december(self) -> None:
        """The updated plan said once that exhaustive search is always the fastest."""
        fastest = {"median_ms": 0, "cold_total_ms": 0}
        for how in fastest:
            cases: dict[str, dict[str, float]] = {}
            for row in record("confirmatory-v2.1/unseen-confirmatory")["rows"]:
                if not row["mode"].startswith("lossy"):
                    cases.setdefault(row["case"], {})[row["mode"]] = row[how]
            fastest[how] = sum(min(times, key=times.__getitem__) == "exhaustive" for times in cases.values())
        self.assertIn(
            f"plain exhaustive search is the fastest in {fastest['median_ms']} of the {len(cases)}, and in {fastest['cold_total_ms']} if the time for the certificates counts",
            page("docs/updated_plan.md"),
        )

    def test_repairs(self) -> None:
        kinds = record("soundness-2026-12-24/own-footprints")["result"].values()
        self.assertEqual([kind["failures"] for kind in kinds], [[]] * len(kinds))
        self.says("2.8", f"missed none in {sum(kind['seeds'] for kind in kinds):,} random test runs")
        broken = record("confirmatory-v2.2/compared")["counts"]["broken"]
        self.says("2.12", f"{WORDS[broken].capitalize()} internal counts broke our rules")
        textbook = record("recorded-runs/plain-dpor")["textbook"]["by record"]["all"]
        self.says("2.13", f"In {textbook['groups']:,} groups")
        tags = re.findall(r"^\| `rules-", page("docs/README.md"), re.M)
        self.says("2.16", f"All {WORDS[len(tags)]} sets have one now")

    def test_go_or_no_go(self) -> None:
        judged = re.findall(r"^\| \d+ \| \[.+?\| (Yes|No|Unclear) \|", page("docs/reply-survey.md"), re.M)
        self.says("3.4", f"Survey {len(judged)} real tool servers", f"{judged.count('Yes')} return a time")
        report = record("k1-nemotron/report")
        done, agents, needed = map(int, re.findall(r"\d+", report["verdict"]))
        reached = median(row["requests_per_decision"] for row in report["workflows"])
        self.says("3.5", f"It reached {reached:.2f}", f"only {done} of {agents} agents", f"asks for {needed}")

    def test_benchmarks(self) -> None:
        meet, every, wrong = pairs("tau2")
        self.says("4.2", f"{meet:,} of {every:,} pairs", f"Only {wrong} can go wrong")
        counts = record("original-tasks/workbench")["domains"]["workbench_looks_first"]
        self.says("4.3", f"{counts['counts']['meet']:,} of {counts['other_pairs']:,} pairs", f"{counts['counts']['result_never_in_turn'] - counts['counts']['double_booking']} can go wrong")
        meet, every, wrong = pairs("agentdojo")
        self.assertEqual(wrong, 0)
        self.says("4.7", f"{meet:,} of {every:,} pairs", "none of them goes wrong")

    def test_live_pilots(self) -> None:
        first, second = ([pair for pair in record(f"live-pilot/{model}/report")["pairs"] if not pair["together"].get("unfinished")] for model in ("inkling", "lightning"))
        risky = [sets_that_go_wrong(pair, "as after no turn") for pair in first if pair["group"] == "risky"]
        self.says("4.4", f"In {sum(map(bool, risky))} of the {len(risky)} risky pairs that finished")
        risky = [sets_that_go_wrong(pair, "as after no turn") for pair in second if pair["group"] == "risky"]
        booking = [sets_that_go_wrong(pair, "books twice") for pair in second if pair["group"] == "book, all meetings shown"]
        self.assertEqual(len(second), len(record("live-pilot/lightning/report")["pairs"]))
        self.says("4.5", f"All {len(second)} of its pairs finished", f"{risky.count(3)} of {len(risky)} risky pairs in all three sets", f"{sum(sets >= 2 for sets in booking)} of {len(booking)} booking pairs")

    def test_checks_in_the_tools(self) -> None:
        stopped = record("live-pilot/inkling/write-checks")["summary"]
        self.says("4.8", f"stops {rounded(stopped['risky']['changed record']['percent_of_the_damaged_runs_stopped'])}% of the damaged runs", "but no double booking", "stops every double booking")
        booking = stopped["book, all meetings shown"]
        self.assertEqual([booking[check]["percent_of_the_damaged_runs_stopped"] for check in ("changed record", "changed calendar")], [0, 100])
        live = record("live-checks/inkling/report")["summary"]["two checks"]
        self.says("4.9", f"remove {rounded(live['risky']['percent_of_the_damage_removed'])}% of the damage in the risky pairs and every double booking")
        self.assertEqual(live["book, all meetings shown"]["percent_of_the_damage_removed"], 100)
        servers = [tuple(map(int, found)) for found in re.findall(r"^\| [^|]+ \| (\d+) of (\d+): ", page("docs/server-checks.md"), re.M)]
        self.says("4.10", f"In {len(servers)} of them", f"only {sum(tools for tools, _ in servers)} of {sum(every for _, every in servers)} writing tools")

    def test_forecasts(self) -> None:
        tried = [record(f"live-pilot/{model}/predictions")["requests_until_the_first_error"] for model in ("inkling", "lightning")]
        forecast, natural = ([rounded(some[how]["requests"]["median"]) for some in tried] for how in ("predicted from the runs alone", "natural runs"))
        found, every = (sum(some["predicted from the runs alone"][what] for some in tried) for what in ("pairs_where_it_finds_the_error", "pairs"))
        self.says("4.28", f"takes {forecast[0]} and {forecast[1]} requests in the median, against {natural[0]} and {natural[1]} for natural runs", f"in {found} of {every} pairs")
        sets = sum(record(f"live-pilot/{model}/after-news")["all"]["reply_sets"] for model in ("inkling", "lightning"))
        self.says("4.36", f"{sets} usable reply sets")

    def test_recorded_runs(self) -> None:
        found = record("recorded-runs/report")["databases"]["workbench"]
        self.assertEqual(found["models"], found["models_with_pairs_at_risk"])
        average = {name: entry["value"] for name, entry in found["mean_of_the_models"].items()}
        self.says("4.35", f"all {found['models']} models", f"({100 * average['at_risk']:.2f}%)", f"stop {rounded(100 * average['errors_stopped_by_check, both'])}% of these errors")
        self.assertEqual(average["errors_stopped_by_check, all looks"], 1)

    def test_own_models(self) -> None:
        lightning, qwen = (record(f"kaggle-trial/{model}/report") for model in ("lightning", "qwen"))
        self.says(
            "4.38", f"does {lightning['tasks_the_model_can_do']} of the pilot's {lightning['tasks']} tasks at {lightning['speed']['seconds_per_request']:.1f} seconds",
            f"does {qwen['tasks_the_model_can_do']} at {qwen['speed']['seconds_per_request']:.1f} seconds",
        )


class TeamDecisionTests(unittest.TestCase):
    """The overview for the team (step 4.11) says what the records and the other pages say."""
    TEXT = page("docs/team-decisions.md")

    def says(self, *sentences: str) -> None:
        for sentence in sentences:
            with self.subTest(sentence):
                self.assertIn(sentence, self.TEXT)

    def test_every_decision_is_there(self) -> None:
        self.assertEqual(len(re.findall(r"^  - \[[ x]\] ", step("4.11"), re.M)), 6)
        named = [number for cell in re.findall(r"^\| \*\*([\d, ]+)\*\* \|", self.TEXT, re.M) for number in cell.split(", ")]
        self.assertEqual(sorted(named), list("123456"))

    def test_the_models(self) -> None:
        qwen, best = record("kaggle-trial/qwen/report"), record("live-pilot/inkling/report")
        self.assertEqual((qwen["tasks"], sum(sum(run["done"] for run in runs) >= 2 for runs in best["alone"].values())), (28, 28))
        self.says(f"There it does {qwen['tasks_the_model_can_do']} of the pilot's 28 tasks. The best model did all 28")
        ends = [one["ends"][name] for pair in best["pairs"] if pair["group"] == "book" for one in pair["sets"] for name in one["in_turn"]]
        self.says(f"in {sum(end['double_bookings'] > 0 for end in ends)} of {len(ends)} such runs")
        at_risk = record("recorded-runs/report")["databases"]["workbench"]["mean_of_the_models"]["at_risk"]["value"]
        self.says(f"{100 * at_risk:.2f}% of WorkBench's pairs of tasks are at risk")

    def test_the_time(self) -> None:
        (total,) = re.findall(r"\| \*\*Total\*\* \| \*\*about ([\d,]+)\*\* \|", page("docs/order-study-rules-draft.md"))
        requests = int(total.replace(",", ""))
        hours = {name: requests * record(f"kaggle-trial/{name}/report")["speed"]["seconds_per_request"] / 3600 for name in ("qwen", "lightning")}
        weeks = (hours["qwen"] + 2 * hours["lightning"]) / 30
        self.says(f"({total} requests)", f"{hours['qwen']:.0f} hours with Qwen, {hours['lightning']:.0f} with", f"About {requests / 20 / 60:.0f} hours at the speed", f"about {weeks:.1f} weeks")
        self.assertEqual((date(2027, 3, 14) - date(2027, 1, 18) - timedelta(weeks=weeks)).days, 9)  # "about ten days"
        plan = page("docs/order-study-plan.md")
        for line in ("| 4–17 January | Frozen rules", "| 9 February – 14 March | Sample runs on three models |", "| **Total** | **about 56,000**"):
            self.assertIn(line, plan)


if __name__ == "__main__":
    unittest.main()

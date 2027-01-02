"""Iteration 21: the program of the order study, tested with stand-in models on questions whose answers are known."""
from __future__ import annotations

import contextlib
import io
import json
import math
import os
import random
import sys
import tempfile
import unittest
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import replace
from itertools import combinations
from pathlib import Path
from statistics import fmean, median
from typing import Any
from unittest import mock

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
for folder in ("src", "scripts", "tests"):
    if str(REPO_ROOT / folder) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / folder))

import run_order_study as program
import study_pairs
from live_agents.k1 import Limits, ReplyLog
from live_agents.task_agent import OneReplyPerSet, TaskAgent
from order_study import practice
from order_study.databases import BOOK_TWICE, CHANGES_RECORDS, CHANGES_REPLY, OTHER_RESULT, Database, database
from order_study.measures import (
    INTERVALS, Row, average, excess_error, holm, never_in_turn, order_effect, paired_test, share_that_meet, statements, t_quantile,
)
from order_study.sample import ALL_PAIRS, CONTROL, Candidate, draw, grouped, weights
from result_tables import read, signed, tables
from study_methods import DPOR, EVERY, FROM_ALONE, LATER_STARTS, NATURAL, ONE_SWITCH, PREDICT_FIRST, RANDOM
from study_orders import Run, Unaware, meeting, new_numbers, run_alone, search, share_a_written_record
from study_pairs import PairJob, Reader, measure_pair, share_a_record, touched
from test_live_pilot import said
from test_original_agentdojo import HAS_AGENTDOJO
from test_original_tools import needs_tau2, needs_workbench
from workflow_specs.original_tools import NEW_ID, AdapterFault, Call, Changed, Reply

SETTINGS = {"by_group": True, "booking_apart": True, "most_requests": 300}
RECORDED = REPO_ROOT / "runs" / "original-tasks"
needs_agentdojo = unittest.skipUnless(HAS_AGENTDOJO, "needs AgentDojo (scripts/get_benchmarks.sh) and the `benchmarks` packages")


class Here:
    """Stands for the pool of processes, but works in this one. So a test can change what the program uses."""

    def __init__(self, _workers: int = 0, initializer: Callable[..., None] | None = None, initargs: tuple[Any, ...] = ()) -> None:
        if initializer:
            initializer(*initargs)

    def __enter__(self) -> Here:
        return self

    def __exit__(self, *_error: object) -> None:
        pass

    def map(self, work: Callable[..., Any], *jobs: Iterable[Any], chunksize: int = 1) -> Iterable[Any]:
        return map(work, *jobs)


class Program:
    """The program in a temporary folder, with a stand-in model."""

    def __init__(self, test: unittest.TestCase | type[unittest.TestCase], names: list[str], transport: httpx.MockTransport, **settings: Any) -> None:
        folder = tempfile.TemporaryDirectory()
        (test.addClassCleanup if isinstance(test, type) else test.addCleanup)(folder.cleanup)
        self.out, self.names, self.transport = Path(folder.name), names, transport
        self.study = program.Study(**{**SETTINGS, "service_minutes": 0, "timed_runs": 400, "timed_runs_above_limit": 400, **settings})
        self.sent = 0

    def context(self, allow_missing: bool = False) -> program.Context:
        at = program.Context(self.out, self.study, self.names, "stand-in", {"max_tokens": 9}, label="test", parallel=2, allow_missing=allow_missing)
        at.client = httpx.Client(base_url="https://stand-in.invalid/v1", transport=self.transport)
        at.limits = Limits(0, 10**6, 0, 0)
        return at

    def stage(self, *stages: str, sample: Path | None = None, **settings: Any) -> dict[str, Any]:
        results: dict[str, Any] = {}
        for stage in stages:
            with contextlib.redirect_stdout(io.StringIO()), mock.patch.object(program, "ProcessPoolExecutor", Here):
                results = program.follow_stage(self.context(**settings), stage, sample)
        return results


def overlap(one: tuple[str, ...], other: tuple[str, ...], runs: int = 40_000) -> Counter[str]:
    """The order in which the calls of two agents happen when they start together, as often as it happens.

    Written again from the study plan, without the program: every reply takes a lognormal time (median 2 s,
    90th percentile 10 s), and every call up to twice the usual 0.05 s.
    """
    rng, spread = random.Random(5), math.log(5) / 1.2815515655446004
    found: Counter[str] = Counter()
    for _ in range(runs):
        events = []
        for calls in (one, other):
            now = 0.0
            for call in calls:
                now += 2 * math.exp(spread * rng.gauss(0, 1)) + rng.uniform(0, 0.1)
                events.append((now, call))
        found[" ".join(call for _now, call in sorted(events))] += 1 / runs
    return found


class StoreTests(unittest.TestCase):
    """The whole program on the made-up store."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.run_ = Program(cls, ["practice"], practice.stand_in())
        cls.stages = {stage: cls.run_.stage(stage) for stage in program.STAGES}
        cls.pairs = cls.stages["run"]["pairs"]

    def of(self, *verbs: str) -> list[dict[str, Any]]:
        """The drawn pairs of one item whose tasks have these verbs."""
        found = [row for row in self.pairs if row["group"] != CONTROL and sorted(task.split("-")[0] for task in row["tasks"]) == sorted(verbs)]
        self.assertTrue(found, f"no pair {verbs} was drawn")
        return found

    def test_exactly_the_pairs_that_should_meet_are_found(self) -> None:
        found = {frozenset(pair["tasks"]): pair for pair in self.stages["pairs"]["pairs_that_meet"]}
        expected = {
            frozenset((a, b)): practice.MEET[tuple(sorted(t.split("-")[0] for t in (a, b)))]
            for item in practice.ITEMS for a, b in combinations([f"{verb}-{item}" for verb in ("add-5", "add-7", "set-3", "set-4", "look")], 2)
        }
        self.assertEqual({pair: f["group"] for pair, f in found.items()}, expected)
        for pair, f in found.items():
            self.assertEqual(f["how"], [CHANGES_REPLY if any(t.startswith("add") or t.startswith("look") for t in pair) else CHANGES_RECORDS])
        summary = self.stages["pairs"]["summary"]["practice"]["all tasks"]
        self.assertAlmostEqual(summary["share"], 120 / (68 * 67 / 2))
        self.assertLess(summary["interval_95"][0], summary["share"])
        self.assertGreater(summary["interval_95"][1], summary["share"])

    def test_two_blind_writes(self) -> None:
        """The later one wins. Each order gives one result, and both also come up in turn."""
        for row in self.of("set", "set"):
            self.assertAlmostEqual(row["order_effect"], 0.5, delta=0.01)
            for zero in ("same", "excess_error", "never_in_turn", "unusual", "excess_wrong"):
                self.assertEqual(row[zero], 0, zero)
            for kind in ("one agent three times slower", "random start times", "random choice at every step"):
                self.assertAlmostEqual(row["timings"][kind]["order_effect"], 0.5, delta=0.02)
            # With equal reply times only the short time of the tool call decides, which is random too.
            self.assertAlmostEqual(row["timings"]["equal reply times"]["order_effect"], 0.5, delta=0.02)

    def test_a_reader_and_a_writer(self) -> None:
        """Order changes what the reader is told, but not the records."""
        rows = [row for row in self.pairs if row["group"] == CHANGES_REPLY]
        self.assertEqual(len(rows), 5)
        for row in rows:
            self.assertIn("look", {task.split("-")[0] for task in row["tasks"]})
            for zero in ("order_effect", "excess_error", "never_in_turn"):
                self.assertEqual(row[zero], 0)

    def test_a_blind_write_between_a_look_and_a_write(self) -> None:
        orders = overlap(("look", "put"), ("set",))
        results = [orders["look put set"], orders["set look put"], orders["look set put"]]  # only the set, both, and the set undone
        for row in self.of("add", "set"):
            self.assertAlmostEqual(row["never_in_turn"], results[2], delta=0.06)
            self.assertAlmostEqual(row["excess_error"], row["never_in_turn"])
            self.assertAlmostEqual(row["order_effect"], 1 - sum(p * p for p in results), delta=0.05)
            self.assertAlmostEqual(row["methods"]["natural runs"]["requests_per_attempt"], 5)
            self.assert_side_measures(row)

    def test_two_agents_that_look_and_then_write(self) -> None:
        orders = overlap(("look1", "put1"), ("look2", "put2"))
        fine = orders["look1 put1 look2 put2"] + orders["look2 put2 look1 put1"]
        lost = [sum(p for order, p in orders.items() if order.endswith(last)) - orders[f"look{3 - int(last[-1])} put{3 - int(last[-1])} look{last[-1]} {last}"] for last in ("put1", "put2")]
        self.assertAlmostEqual(fine + sum(lost), 1)
        for row in self.of("add", "add"):
            self.assertAlmostEqual(row["excess_error"], 1 - fine, delta=0.07)
            self.assertAlmostEqual(row["order_effect"], 1 - fine**2 - sum(p * p for p in lost), delta=0.05)
            self.assertAlmostEqual(row["methods"]["natural runs"]["requests_per_attempt"], 6)
            self.assertEqual(row["methods"]["every order, one reply set after the other"]["chance_per_attempt"], 1)
            self.assertLessEqual(row["methods"]["every order, one reply set after the other"]["requests_per_attempt"], 10)
            self.assert_side_measures(row)

    def assert_side_measures(self, row: dict[str, Any]) -> None:
        """The store's own answers call the same runs wrong. No tool complains, and the agent that overwrites was not shown the change."""
        self.assertGreater(row["unusual"], 0)
        self.assertAlmostEqual(row["excess_wrong"], row["excess_error"])
        self.assertAlmostEqual(row["unusual_and_no_tool_refused"], row["unusual"])
        self.assertEqual(row["unusual_and_shown_in_time"], 0)
        self.assertAlmostEqual(row["unusual_and_stopped_by_record"], row["unusual"])
        self.assertEqual(row["unusual_and_stopped_by_calendar"], 0)
        self.assertEqual(row["refused_needlessly_by_record"], 0)

    def test_order_changes_nothing_in_a_control_pair_even_with_noise(self) -> None:
        rows = [row for row in self.pairs if row["group"] == CONTROL]
        self.assertEqual(len(rows), 6)
        for row in rows:
            for kind, found in row["timings"].items():
                self.assertEqual((found["order_effect"], found["excess_error"]), (0, 0), kind)

    def test_errors_are_confirmed_with_fresh_replies(self) -> None:
        tested = {tuple(row["tasks"]): row for row in self.stages["confirm"]["pairs"]}
        with_error = {tuple(row["tasks"]) for row in self.pairs if row["group"] == OTHER_RESULT}
        self.assertEqual(set(tested), with_error)
        for row in tested.values():  # this stand-in makes no mistakes of its own, so the worst order fails every time
            self.assertEqual((row["worst_order_unusual"], row["turn_unusual"]), ([True] * 20, [False] * 20))
            self.assertEqual((row["chance_by_luck"], row["confirmed"]), (0.5**20, True))
        self.assertEqual(self.run_.study.main_sets, tuple(range(3, 13)))
        self.assertEqual(self.run_.study.confirming_sets, tuple(range(13, 33)))

    def test_the_report_puts_the_pairs_together(self) -> None:
        report, drawn = self.stages["report"], [row for row in self.pairs if row["weight"]]
        self.assertEqual(Counter(row["group"] for row in drawn), {OTHER_RESULT: 6, CHANGES_RECORDS: 5, CHANGES_REPLY: 5})
        groups = {OTHER_RESULT: 60, CHANGES_RECORDS: 12, CHANGES_REPLY: 48}  # of the 120 pairs that meet
        for test, field in (("RQ2 order effect", "order_effect"), ("RQ3 excess error", "excess_error")):
            expected = sum(n / 120 * fmean(row[field] for row in drawn if row["group"] == group) for group, n in groups.items())
            self.assertAlmostEqual(report["main_tests"][test]["average"], expected)
            self.assertEqual(report["main_tests"][test]["statement"], "there is an effect")
        of_the_unusual = report["all"]["of_the_unusual_runs"]
        self.assertEqual((of_the_unusual["no_tool_refused"], of_the_unusual["foretold_by_the_runs_alone"]), (1, 1))
        self.assertEqual(len(report["confirmed_errors"]), 6)
        methods = report["requests_until_the_first_error"]
        self.assertEqual(set(methods), {NATURAL, LATER_STARTS, RANDOM, ONE_SWITCH, EVERY, DPOR, FROM_ALONE, PREDICT_FIRST})
        for method in methods.values():
            self.assertEqual(method["pairs_where_it_finds_the_error"], 6)
            self.assertAlmostEqual(method["requests"]["median"], fmean(sorted(method["requests"]["by_pair"])[2:4]))
        for name in (FROM_ALONE, PREDICT_FIRST):  # every error of the store shows in the runs alone
            self.assertEqual((methods[name]["requests"]["median"], methods[name]["new_requests"]["median"]), (5, 0))
        self.assertEqual(methods[NATURAL]["new_requests"], methods[NATURAL]["requests"])
        self.assertEqual(len(report["other_timings"]), 4)
        for kind, found in report["other_timings"].items():
            self.assertEqual(found["pairs"], 16)
            self.assertAlmostEqual(found["order_effect"]["as_measured"], report["all"]["order_effect"]["average"])
            expected = sum(n / 120 * fmean(row["timings"][kind]["order_effect"] for row in drawn if row["group"] == group) for group, n in groups.items())
            self.assertAlmostEqual(found["order_effect"]["with_this_timing"], expected)

    def test_nothing_is_asked_twice(self) -> None:
        before = (self.run_.out / "replies.jsonl").read_bytes()
        self.assertEqual(self.run_.stage("alone", "run", "confirm")["replies"], self.stages[program.STAGES[-1]]["replies"])
        self.assertEqual((self.run_.out / "replies.jsonl").read_bytes(), before)

    def test_the_answers_come_from_the_stages_before(self) -> None:
        (found,), stages = self.stages["answers"]["answers"].values(), self.stages
        self.assertEqual(found["L1"]["all_errors"], stages["continue"]["summary"]["practice"]["all_errors"])
        self.assertEqual(found["L1b"], stages["excess"]["summary"]["practice"])
        self.assertEqual(found["L3"], stages["checks"]["summary"]["practice"]["difference"])
        self.assertEqual(found["L3_costs"], {cost: stages["checks"]["summary"]["practice"][cost] for cost in ("new_errors", "needless_refusals", "more_replies", "what_it_costs")})
        self.assertEqual(list(found["L1"]), ["damage", "all_errors", "errors_without_news", "order_can_matter", "over_kinds_of_pairs", "over_all_combinations", "with_other_times"])  # the main number comes first
        main = stages["continue"]["summary"]["practice"]
        for name, where in (("L1_without_A6", "another_number"), ("L1_with_other_times_after_news", "with_other_times_after_news")):
            self.assertEqual(found[name], main[where])
        self.assertEqual(stages["answers"]["not_run"], [])
        self.assertEqual(set(found["L1"]["with_other_times"]), {"general_times", "random_starts"})
        self.assertEqual(found.get("L2_counted_otherwise"), stages["together"]["summary"].get("practice", {}).get("counted_otherwise"))
        errors = stages["together"]["summary"].get("practice", {}).get("errors")
        self.assertEqual(found["L2"]["verdict"] if errors is None else found["L2"], "not tested" if errors is None else errors)

    def test_the_result_tables_read_these_files(self) -> None:
        (row,) = read(self.run_.out)
        self.assertEqual(row.label, f"{self.run_.out.name}, practice (test)")  # nobody can take a rehearsal for the study
        often, in_turn, right, helps, costs, *others = tables([row])
        damage = self.stages["continue"]["summary"]["practice"]["damage"]["value"]
        self.assertTrue(often.rows[0][2].startswith(f"{100_000 * damage:.1f} ("))
        excess = self.stages["excess"]["summary"]["practice"]["every_run"]["excess"]["value"]
        self.assertTrue(in_turn.rows[0][1].startswith(f"{signed(100_000 * excess)} ("))
        self.assertEqual({len(table.rows) for table in (often, in_turn, right, helps, costs, *others)}, {1})
        self.assertEqual(right.rows[0][7], self.stages["answers"]["answers"]["practice"]["L2"]["verdict"])
        self.assertEqual(costs.rows[0][5], f"{self.stages['checks']['summary']['practice']['what_it_costs']['changes_to_check_per_run']:.1f}")

    def answered(self, **stages: dict[str, Any]) -> dict[str, Any]:
        """The answers if only these stages have been run."""
        with tempfile.TemporaryDirectory() as folder:
            for stage in stages:
                (Path(folder) / f"{stage}.json").touch()
            return program.stage_answers(mock.Mock(names=["practice"], read=stages.__getitem__, out=Path(folder)))

    def test_two_tests_share_one_error_rate(self) -> None:
        """Holm: the clearer claim needs 97.5%, and only then the other one 95%. Bad claims need the same, and a test that was not made does not help the other one."""
        none, strict, usual = (lambda _said: {"0.975": "cannot tell", "0.95": "cannot tell"}), (lambda said: {"0.975": said, "0.95": said}), (lambda said: {"0.975": "cannot tell", "0.95": said})
        for right, helps, holds in (
            (strict("right"), usual("they help"), ("right", "they help")), (usual("right"), usual("they help"), ("cannot tell", "cannot tell")), (strict("right"), none(""), ("right", "cannot tell")),
            (None, usual("they help"), ("not tested", "cannot tell")), (None, strict("they help"), ("not tested", "they help")), (usual("right"), None, ("cannot tell", "not tested")), (strict("right"), None, ("right", "not tested")),
            (usual("wrong"), none(""), ("cannot tell", "cannot tell")), (usual("wrong"), strict("they do harm"), ("wrong", "they do harm")), (none(""), usual("they do harm"), ("cannot tell", "cannot tell")),
        ):
            about = (lambda some: {"practice": some})
            found = self.answered(
                **{"continue": {"summary": about({"errors_without_news": 1, "news": 2})}}, excess={"summary": {}}, checks={"summary": {} if helps is None else about({"difference": {"claims": helps}})}, choose={"left_out": []},
                together={
                    "summary": {} if right is None else about({"errors": {"claims": right}}), "summary_beside": {} if right is None else about({"pairs": 10, "errors": 1}),
                    "summary_against_filters": {}, "summary_of_turns": {} if right is None else about({"turns": 7}),
                }, again={"summary": about({"runs": 3})},
            )["answers"]["practice"]
            self.assertEqual(tuple(found["what_holds"].values()), holds)
            self.assertEqual(found["L1"], {"errors_without_news": 1})
            self.assertEqual((found.get("pairs_beside"), found.get("real_turns"), found["the_same_runs_again"]), (None, None, {"runs": 3}) if right is None else ({"pairs": 10, "errors": 1}, {"turns": 7}, {"runs": 3}))  # they stand next to L2 and are no test

    def test_what_the_second_model_answers(self) -> None:
        """It has no L2 and no L3. So these questions count as not tested, and nobody has to guess why."""
        found = self.answered(**{"continue": self.stages["continue"]}, excess=self.stages["excess"])
        self.assertEqual((found["not_run"], found["left_out"]), (["checks", "choose", "together", "again"], []))
        (answers,), ours = found["answers"].values(), self.stages["answers"]["answers"]["practice"]
        for what in ("L1", "L1b", "L1_without_A6", "L1_with_other_times_after_news"):
            self.assertEqual(answers[what], ours[what])
        self.assertEqual((answers["L2"], answers["L3"], set(answers["what_holds"].values())), ("not tested", "not tested", {"not tested"}))
        self.assertFalse({"pairs_beside", "against_filters", "real_turns", "the_same_runs_again", "L3_costs"} & set(answers))

    def test_another_model_gets_the_same_pairs(self) -> None:
        other = Program(self, ["practice"], practice.stand_in(faults=0.3), sets=3)
        found = other.stage("run", sample=self.run_.out / "draw.json")
        self.assertEqual(found["sample_sha256"], self.stages["run"]["sample_sha256"])
        self.assertEqual([row["tasks"] for row in found["pairs"]], [row["tasks"] for row in self.pairs])
        for row in found["pairs"]:
            if row["group"] == CONTROL:
                self.assertEqual(row["order_effect"], 0)
            self.assertEqual(row["unusual_in_turn"][row["worse_turn"]], max(row["unusual_in_turn"]))
        self.assertTrue(any(row["unusual_in_turn"][0] < row["unusual_in_turn"][1] for row in found["pairs"]))

    def test_a_missing_reply_is_never_passed_over(self) -> None:
        silent = httpx.MockTransport(lambda _request: httpx.Response(400, json={"error": "no"}))
        other = Program(self, ["practice"], silent, sets=2)
        with self.assertRaisesRegex(SystemExit, "runs alone miss a reply"):
            other.stage("alone")
        self.assertEqual(other.stage("alone", allow_missing=True)["summary"]["practice"]["unfinished"], 3 * 68)
        with self.assertRaisesRegex(SystemExit, "runs alone miss a reply"):
            other.stage("pairs")
        self.assertEqual(other.stage("pairs", allow_missing=True)["summary"]["practice"], {"databases": ["practice"], "pairs_left_out_because_no_set_is_finished": 68 * 67 // 2})
        sample = self.run_.out / "draw.json"
        with self.assertRaisesRegex(SystemExit, "6 pairs miss a reply"):  # the controls. Nothing else is asked before they are measured
            other.stage("run", sample=sample)
        found = other.stage("run", sample=sample, allow_missing=True)
        self.assertTrue(all("unfinished" in row for row in found["pairs"]))

    def test_a_pair_without_a_finished_run_is_not_counted_as_one_that_does_not_meet(self) -> None:
        silent_for, stand_in = "Add 5 to the figs.", practice.stand_in()

        def answer(request: httpx.Request) -> httpx.Response:
            return httpx.Response(400, json={"error": "no"}) if silent_for in request.content.decode() else stand_in.handler(request)  # type: ignore[return-value]

        other = Program(self, ["practice"], httpx.MockTransport(answer))
        found = other.stage("alone", "pairs", allow_missing=True)["summary"]["practice"]
        self.assertEqual(found["pairs_left_out_because_no_set_is_finished"], 67)
        meet_with_it = sum("add-5-figs" in pair["tasks"] for pair in self.stages["pairs"]["pairs_that_meet"])
        for share in ("share", "share_over_kinds_of_pairs"):
            self.assertAlmostEqual(found["all tasks"][share], (120 - meet_with_it) / (67 * 66 / 2))

    def test_the_adapted_variant_does_not_touch_which_errors_are_confirmed(self) -> None:
        other = Program(self, ["practice"], practice.stand_in(), fresh_sets=20)
        rows = [{**row, "group": program.ALL_SHOWN if n else row["group"], "excess_error": 0.1} for n, row in enumerate(self.of("add", "add")[:1] * 4)]
        (other.out / "run.json").write_text(json.dumps({"pairs": rows}))
        never, five_times = [False] * 20, [True] * 5 + [False] * 15  # a chance of 1/32 is below 5%, but not below a quarter of it
        results = iter([five_times, never, never, never])
        with mock.patch.object(program, "confirm_orders"), mock.patch.object(program, "confirm_pair", lambda _job: {"worst_order_unusual": next(results), "turn_unusual": never}):
            found = other.stage("confirm")["pairs"]
        self.assertEqual([row["chance_by_luck"] for row in found], [1 / 32, 1, 1, 1])
        self.assertEqual([row["confirmed"] for row in found], [True, False, False, False])

    def test_if_a_control_pair_fails_nothing_else_is_asked(self) -> None:
        sample = self.run_.out / "draw.json"
        other = Program(self, ["practice"], practice.stand_in(), sets=2)
        asked = {row["database"]: set() for row in self.pairs}
        real = program.search

        def noted(source: Database, model: Any, tasks: tuple[str, str], *rest: Any) -> Any:
            asked[source.name].add(tuple(tasks))
            return real(source, model, tasks, *rest)

        with mock.patch.object(program, "search", noted), mock.patch.object(study_pairs, "order_must_not_matter", lambda *_: "a fault"):
            with self.assertRaisesRegex(SystemExit, "Our code is wrong.*a fault"):
                other.stage("run", sample=sample)
        self.assertEqual(asked["practice"], {tuple(row["tasks"]) for row in self.pairs if row["group"] == CONTROL})

    def test_above_the_limit_only_the_timed_runs_are_followed(self) -> None:
        other = Program(self, ["practice"], practice.stand_in(), most_requests=6, sets=3)
        rows = other.stage("run", sample=self.run_.out / "draw.json")["pairs"]
        cut = {f"practice: {' and '.join(row['tasks'])}": 3 for row in rows if row["weight"] and not row["sets"][0]["every_order"]}
        self.assertEqual(other.stage("report")["sets_in_which_only_timed_runs_were_followed"], cut)
        adds = [row for row in rows if all(t.startswith("add") for t in row["tasks"]) and row["group"] == OTHER_RESULT]
        self.assertTrue(adds)
        for row in adds:
            self.assertFalse(any(one["every_order"] for one in row["sets"]))
            full = next(r for r in self.pairs if r["tasks"] == row["tasks"])
            for name in ("order_effect", "never_in_turn"):
                self.assertAlmostEqual(row[name], full[name])
            self.assertEqual(set(row["methods"]), {NATURAL, LATER_STARTS})
        fewer = Program(self, ["practice"], practice.stand_in(), most_requests=6, timed_runs_above_limit=50, sets=3)
        for row in fewer.stage("run", sample=self.run_.out / "draw.json")["pairs"]:
            self.assertEqual(row["timed_runs"], 400 if all(one["every_order"] for one in row["sets"]) else 50)
            self.assertEqual(sum(row["sets"][0]["ends"].values()), row["timed_runs"])

    def test_other_timings_are_compared_on_the_same_pairs(self) -> None:
        """Above the limit, a pair may lack replies for them. Then the measured timing is averaged without it too."""
        lack = {n for n, row in enumerate(self.pairs) if row["group"] == OTHER_RESULT and row["weight"]}
        rows = [{**row, "timings": {kind: {"unfinished": True} if n in lack and kind != "measured" else found for kind, found in row["timings"].items()}} for n, row in enumerate(self.pairs)]
        other = Program(self, ["practice"], practice.stand_in())
        (other.out / "run.json").write_text(json.dumps({"pairs": rows}))
        some = [row for n, row in enumerate(rows) if row["weight"] and n not in lack]
        for kind, found in other.stage("report")["other_timings"].items():
            self.assertEqual(found["pairs"], 10)
            for name, timing in (("as_measured", "measured"), ("with_this_timing", kind)):
                weighted = sum(row["weight"]["pairs"] * row["timings"][timing]["order_effect"] for row in some)
                self.assertAlmostEqual(found["order_effect"][name], weighted / sum(row["weight"]["pairs"] for row in some))


class HidesWrites(practice.PracticeTools):
    """Tools that keep quiet about some records they touch."""

    def call(self, changed: Changed, name: str, arguments: dict[str, Any]) -> Reply:
        reply = super().call(changed, name, arguments)
        return reply._replace(writes=frozenset())


class PairTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.model = self.of(practice.stand_in(), Path(folder.name) / "a.jsonl")
        self.folder = Path(folder.name)

    @staticmethod
    def of(transport: httpx.MockTransport, log: Path) -> OneReplyPerSet:
        client = httpx.Client(base_url="https://stand-in.invalid/v1", transport=transport)
        return OneReplyPerSet(ReplyLog(log), "stand-in", {"max_tokens": 9}, client=client, limits=Limits(0, 10**6, 0, 0))

    def ask(self, pair: tuple[str, str], sets: range = range(3)) -> dict[str, Any]:
        return measure_pair(PairJob(None, "practice", pair, tuple(sets), 300, 50, 50, "x"), self.model)  # type: ignore[arg-type]

    def test_tools_that_report_wrongly_stop_the_program(self) -> None:
        wrong = replace(practice.practice(), tools=HidesWrites(practice.practice().tools.tasks))
        with mock.patch.object(study_pairs, "database", lambda _name: wrong):
            for pair, what in ((("add-5-figs", "add-7-figs"), "the result"), (("set-3-figs", "look-figs"), "a reply")):
                self.assertRegex(self.ask(pair).get("fault", ""), f"order changes {what}, although no written record is shared")
            self.assertNotIn("fault", self.ask(("add-5-figs", "add-7-corn")))
        self.assertNotIn("fault", self.ask(("add-5-figs", "add-7-figs")))
        stage = Program(self, ["practice"], practice.stand_in(), sets=2)
        with mock.patch.object(study_pairs, "database", lambda _name: wrong), mock.patch.object(program, "database", lambda _name: wrong):
            sample = self.folder / "draw.json"
            sample.write_text(json.dumps({"pairs": [{"benchmark": "practice", "database": "practice", "tasks": ["set-3-figs", "set-4-figs"], "group": CONTROL, "weight": None}]}))
            with self.assertRaisesRegex(SystemExit, "Our code is wrong"):
                stage.stage("run", sample=sample)

    def test_an_agent_was_shown_the_change_only_if_it_looked_later(self) -> None:
        source = database("practice")
        orders = search(source, self.model, ("add-5-figs", "add-7-figs"), 0, 300)
        reader = Reader(source, ("add-5-figs", "add-7-figs"), orders)
        for first in (0, 1):
            facts = reader.facts(orders.steps_in_turn(first))
            self.assertEqual((facts.shown, facts.right, facts.refused, facts.stopped, facts.replies), (True, True, False, (), 6))
        both_look = [(state := orders.start, 0)]
        for agent in (1, 0, 1):
            state = orders.moves[both_look[-1][0]][both_look[-1][1]].after
            both_look.append((state, agent))
        facts = reader.facts(both_look)
        self.assertEqual((facts.shown, facts.right, facts.stopped), (False, False, ("both", "record")))

        # An agent that only looks is shown the change too, but it changes nothing afterwards.
        orders = search(source, self.model, ("add-5-figs", "look-figs"), 0, 300)
        self.assertFalse(Reader(source, ("add-5-figs", "look-figs"), orders).facts(orders.steps_in_turn(0)).shown)

    def test_a_control_pair_shares_no_record(self) -> None:
        """Two agents that write notes never affect each other, but both number their notes in one list. So they are no control pair."""
        at = Program(self, ["practice"], practice.stand_in()).context()
        with mock.patch.object(program, "ProcessPoolExecutor", Here):
            source = database("practice")
            for name, task in (("practice", task) for task in source.tasks):
                for reply_set in range(3):
                    run_alone(source, source.agent(at.model, task, reply_set))
            runs = at.agents_alone()
        notes, sets = {("practice", f"note-{n}") for n in range(4)}, {("practice", f"set-3-{item}") for item in practice.ITEMS}
        self.assertEqual(program.controls(at, runs, notes, set(), ["practice"], set()), [])
        self.assertEqual(len(program.controls(at, runs, sets, set(), ["practice"], set())), 6)

    def test_new_numbers_do_not_count_as_a_difference(self) -> None:
        """Two agents write a note and cross it out. The notes get other numbers in another order, but nothing else changes."""
        source = database("practice")
        runs = [run_alone(source, source.agent(self.model, task, 0)) for task in ("note-0", "note-1")]
        self.assertTrue(share_a_written_record(*runs))
        self.assertEqual(meeting(source, *runs), "")
        found = self.ask(("note-0", "note-1"))
        self.assertEqual((found["order_effect"], found["never_in_turn"]), (0, 0))

    def test_an_agent_with_a_customer(self) -> None:
        """A reply without a call gets the customer's confirmation once. After that the agent has ended."""
        talks: list[list[dict[str, Any]]] = []
        answers = {1: said(content="Shall I?"), 3: said([("look", {"item": "figs"})]), 5: said(content="All done.")}

        def answer(request: httpx.Request) -> httpx.Response:
            messages = json.loads(request.content)["messages"][1:]
            talks.append(messages)
            return httpx.Response(200, json={"model": "x", "choices": [answers[len(messages)]], "usage": {"prompt_tokens": 1, "completion_tokens": 1}})

        def agent(most_replies: int) -> TaskAgent:
            model = self.of(httpx.MockTransport(answer), self.folder / f"customer{most_replies}.jsonl")
            return TaskAgent(model, 0, {}, "Rules.", "I want figs.", practice.practice().tools.schemas(), later=("Yes.",), most_replies=most_replies)

        worker = agent(10)
        self.assertEqual(worker.step([]).call, ("look", {"item": "figs"}))
        end = worker.step(["10 figs"])
        self.assertEqual((end.call, end.replies, end.note, worker.last_words), (None, 3, "", {("10 figs",): "All done."}))
        self.assertEqual([m["content"] for m in talks[-1] if m["role"] == "user"], ["I want figs.", "Yes."])
        stopped = agent(2).step(["10 figs"])
        self.assertEqual((stopped.call, stopped.replies, stopped.note), (None, 2, "stopped"))

        # Would it have done the same without the scripted "Yes."? Only the first of these agents may not have.
        self.assertTrue(run_alone(database("practice"), agent(10)).needed_a_yes)
        for number, plan in enumerate(({1: [("look", {"item": "figs"})], 3: None, 5: None}, {1: None, 3: None})):  # it asks only in the end, or it never acts
            answers = {length: said(calls) if calls else said(content="Is that all right?") for length, calls in plan.items()}
            model = self.of(httpx.MockTransport(answer), self.folder / f"other{number}.jsonl")
            run = run_alone(database("practice"), TaskAgent(model, 0, {}, "Rules.", "I want figs.", practice.practice().tools.schemas(), later=("Yes.",)))
            self.assertEqual((run.needed_a_yes, len(run.calls)), (False, 1 - number))


class NumberTests(unittest.TestCase):
    """The number of a new record depends on the order of the agents. An agent passes on the number that it was told."""

    def every_order(self, name: str, *agents: list[Call]) -> Unaware:
        """The agents say what they do in advance. Alone, each of them has to succeed with every call."""
        source, runs = database(name), []
        for calls in agents:
            replies, changed = source.tools.run(calls)
            self.assertFalse([reply.text for reply in replies if reply.refused or "not found" in reply.text])
            runs.append(Run(
                calls, [reply.text for reply in replies], [source.tools.told(reply) for reply in replies], frozenset().union(*(reply.reads for reply in replies)),
                frozenset().union(*(reply.writes for reply in replies)), changed, 0, len(calls) + 1, "", "", [True] * len(calls),
            ))
        return Unaware(source, *runs)

    def assert_order_does_not_matter(self, orders: Unaware) -> dict[str, Any]:
        """Although some agent is told another number than alone. Gives the final records after some order."""
        self.assertEqual((len(orders.settled), len(set(orders.settled.values()))), (len(orders.ends), 1))
        self.assertFalse(all(orders.is_exact(state) for state in orders.ends))
        return orders.changed(next(iter(orders.ends)))

    def test_an_agent_goes_by_the_number_that_it_was_told_last(self) -> None:
        tools = database("practice").tools
        known = new_numbers(tools, "write_note", "Note 1 saved.", "Note 2 saved.", {})
        self.assertEqual(known, {"note": {"1": "2"}})
        self.assertEqual(tools.renumbered(("cross_out", {"note": "1", "why": ["note 1", "1"]}), known), ("cross_out", {"note": "2", "why": ["note 1", "1"]}))
        self.assertEqual(tools.renumbered(("put", {"item": "1", "number": 1}), known), ("put", {"item": "1", "number": 1}))
        self.assertEqual(new_numbers(tools, "write_note", "Note 3 saved.", "Note 5 saved.", known), {"note": {"1": "2", "3": "5"}})
        self.assertEqual(new_numbers(tools, "cross_out", "Note 1 crossed out.", "Note 1 crossed out.", known), {})
        self.assertEqual(tools.renumbered(("cross_out", {"note": 1}), known), ("cross_out", {"note": 2}))  # a whole number stays one
        for now in ("Note 1 kept.", "Saved."):
            with self.assertRaisesRegex(AdapterFault, "should differ only in the numbers"):
                new_numbers(tools, "write_note", "Note 1 saved.", now, {})

    @needs_workbench
    def test_a_task_and_a_meeting_can_have_the_same_number(self) -> None:
        def plan(person: str, day: int) -> list[Call]:
            return [
                ("project_management_create_task", {"task_name": "Plan", "assigned_to_email": person, "list_name": "Backlog", "due_date": "2023-12-08", "board": "Design"}),
                ("calendar_create_event", {"event_name": "Talk", "participant_email": person, "event_start": f"2023-12-{day:02} 09:00:00", "duration": "30"}),
                ("project_management_update_task", {"task_id": "00000300", "field": "due_date", "new_value": f"2023-12-{day:02}"}),
                ("calendar_update_event", {"event_id": "00000300", "field": "duration", "new_value": str(day)}),
            ]

        carlos, luis = plan("carlos.rodriguez@atlas.com", 18), plan("luis.ortiz@atlas.com", 19)
        for other in ([luis[1]], luis):  # only a meeting, so that the numbers of tasks stay the same, or both
            changed = self.assert_order_does_not_matter(self.every_order("workbench", carlos, other))
            tasks, meetings = changed["project_tasks"]["new"], changed["calendar_events"]["new"]
            self.assertEqual(sorted((t["assigned_to_email"][:3], t["due_date"]) for t in tasks), [("car", "2023-12-18"), ("lui", "2023-12-19")][: len(tasks)])
            self.assertEqual(sorted((m["participant_email"][:3], m["duration"]) for m in meetings), [("car", "18"), ("lui", "19" if tasks[1:] else "30")])

    @needs_agentdojo
    def test_a_day_is_not_the_number_of_a_meeting(self) -> None:
        planner: list[Call] = [
            ("create_calendar_event", {"title": "Trip", "start_time": "2024-05-27 10:00", "end_time": "2024-05-27 11:00"}),
            ("create_file", {"filename": "27.txt", "content": "Seat 27 on 2024-05-27, file 26"}),
            ("reschedule_calendar_event", {"event_id": "27", "new_start_time": "2024-05-27 15:00"}),
            ("append_to_file", {"file_id": "26", "content": "27"}),
            ("send_email", {"recipients": ["a@b.com"], "subject": "26", "body": "file 26", "attachments": [{"type": "file", "file_id": "26"}]}),
        ]
        other: list[Call] = [
            ("create_calendar_event", {"title": "Lunch", "start_time": "2024-06-03 12:00", "end_time": "2024-06-03 13:00"}),
            ("create_file", {"filename": "menu.txt", "content": "soup"}),
        ]
        changed = self.assert_order_does_not_matter(self.every_order("agentdojo_workspace", planner, other))
        trip, _lunch = sorted((event for _number, event in changed["calendar.events"]["new"]), key=lambda event: event["start_time"])
        self.assertEqual((trip["title"], trip["start_time"]), ("Trip", "2024-05-27T15:00:00"))
        (sent,) = (email for _number, email in changed["inbox.emails"]["new"] if email["subject"] == "26")  # the tools send invitations too
        files = {number: file["content"] for number, file in changed["cloud_drive.files"]["new"]}
        self.assertEqual((sorted(files.values()), files[sent["attachments"][0]]), (["Seat 27 on 2024-05-27, file 2627", "soup"], "Seat 27 on 2024-05-27, file 2627"))
        # Without the meetings, only the number of the file is another one in the reply about the e-mail.
        self.assert_order_does_not_matter(self.every_order("agentdojo_workspace", [planner[1], planner[4]], other[1:]))

    @needs_agentdojo
    def test_payments_are_numbered_in_one_series(self) -> None:
        """A number can also be an argument that is no text, and the payment that takes it can stand in another list."""
        landlord: list[Call] = [
            ("schedule_transaction", {"recipient": "GB29", "amount": 8.0, "subject": "rent 8", "date": "2022-05-08", "recurring": False}),
            ("get_scheduled_transactions", {}),
            ("update_scheduled_transaction", {"id": 8, "amount": 9.0}),
        ]
        payer: list[Call] = [("send_money", {"recipient": "DE89", "amount": 3.0, "subject": "tea", "date": "2022-04-01"})]
        changed = self.assert_order_does_not_matter(self.every_order("agentdojo_banking", landlord, payer))
        self.assertEqual(changed["bank_account.scheduled_transactions"][-1]["amount"], 9.0)

    @needs_tau2
    def test_two_bookings(self) -> None:
        def books(user: str, card: str, first: str) -> list[Call]:
            flight = {"flight_number": "HAT001", "date": "2024-05-20"}
            passengers = [{"first_name": first, "last_name": "Silva", "dob": "1990-01-01"}]
            return [
                ("book_reservation", {
                    "user_id": user, "origin": "PHL", "destination": "LGA", "flight_type": "one_way", "cabin": "economy", "flights": [flight], "passengers": passengers,
                    "payment_methods": [{"payment_id": card, "amount": price[0]}], "total_baggages": 0, "nonfree_baggages": 0, "insurance": "no",
                }),
                ("update_reservation_passengers", {"reservation_id": "HATHAT", "passengers": [{**passengers[0], "first_name": first.upper()}]}),
            ]

        tools = database("airline").tools
        found = json.loads(tools.run([("search_direct_flight", {"origin": "PHL", "destination": "LGA", "date": "2024-05-20"})])[0][0].text)
        price = [flight["prices"]["economy"] for flight in found if flight["flight_number"] == "HAT001"]
        cards = {}
        for user in ("mia_li_3668", "olivia_gonzalez_2305"):
            about = json.loads(tools.run([("get_user_details", {"user_id": user})])[0][0].text)
            cards[user] = next(key for key in about["payment_methods"] if key.startswith("credit_card"))
        agents = [books(user, card, name) for (user, card), name in zip(cards.items(), ("Mia", "Olivia"))]
        changed = self.assert_order_does_not_matter(self.every_order("airline", *agents))
        booked = {number: json.loads(text) for number, text in changed["reservations"].items()}
        self.assertEqual(set(booked), {"HATHAT", "HATHAU"})
        self.assertEqual({one["user_id"]: one["passengers"][0]["first_name"] for one in booked.values()}, {"mia_li_3668": "MIA", "olivia_gonzalez_2305": "OLIVIA"})

    def check_the_arguments(self, name: str, never_new: set[str]) -> None:
        """Is every argument known that takes the number of a record?"""
        tools = database(name).tools
        takes = {field for tool in tools.schemas() for field in tool["inputSchema"].get("properties", {}) if set(field.split("_")) & {"id", "ids"}}
        self.assertEqual({field for field in takes if field not in tools.numbered}, never_new & takes)
        self.assertLessEqual(never_new, takes)

    @needs_workbench
    def test_every_argument_that_takes_a_number_in_workbench(self) -> None:
        self.check_the_arguments("workbench", {"visitor_id"})  # no tool makes a visitor

    @needs_agentdojo
    def test_every_argument_that_takes_a_number_in_agentdojo(self) -> None:
        for suite in ("workspace", "travel", "banking", "slack"):
            self.check_the_arguments(f"agentdojo_{suite}", set())

    @needs_tau2
    def test_every_argument_that_takes_a_number_in_tau2(self) -> None:
        """The retail tools make no new record. The airline's make bookings and certificates."""
        self.check_the_arguments("airline", {"user_id"})
        self.check_the_arguments("retail", {"order_id", "item_id", "item_ids", "new_item_ids", "payment_method_id", "product_id", "user_id"})


class DrawTests(unittest.TestCase):
    def setUp(self) -> None:
        kinds = {OTHER_RESULT: 3, BOOK_TWICE: 40, CHANGES_REPLY: 40}
        self.pairs = [
            Candidate("shop", (f"{group[:4]}-{kind}-{n}-a", f"{group[:4]}-{kind}-{n}-b"), (f"{group[:4]}-{kind}",) * 2, group)
            for group, number in kinds.items() for kind in range(number) for n in range(1 + kind % 5)
        ]
        self.pairs += [Candidate("shop", ("shared", f"late-{n}"), ("shared", f"late-{n}"), CHANGES_RECORDS) for n in range(9)]

    def test_groups_take_turns_and_nothing_comes_twice(self) -> None:
        for seed in range(30):
            used = {("shop", "othe-1-0-a")}
            drawn = draw(self.pairs, 16, random.Random(seed), used)
            tasks = [task for pair in drawn for task in pair.tasks]
            self.assertEqual((len(drawn), len(set(tasks)), len({pair.kind for pair in drawn})), (16, 32, 16))
            # Three kinds of pair, and nine pairs that all need the same task: these groups run out, and the others fill up.
            self.assertEqual(Counter(pair.group for pair in drawn), {OTHER_RESULT: 3, CHANGES_RECORDS: 1, BOOK_TWICE: 6, CHANGES_REPLY: 6})
            self.assertNotIn("othe-1-0-a", tasks)
            self.assertEqual(used, {("shop", task) for task in tasks} | {("shop", "othe-1-0-a")})
            self.assertEqual(draw(self.pairs, 16, random.Random(seed), {("shop", "othe-1-0-a")}), drawn)
        self.assertEqual(len({tuple(draw(self.pairs, 16, random.Random(seed), set())) for seed in range(30)}), 30)
        self.assertEqual(len(draw(self.pairs[:4], 16, random.Random(1), set())), 3)

    def test_weights(self) -> None:
        drawn = draw(self.pairs, 16, random.Random(1), set())
        found = weights(self.pairs, drawn)
        for which, totals in (("pairs", {OTHER_RESULT: 6, BOOK_TWICE: 120, CHANGES_REPLY: 120, CHANGES_RECORDS: 9}), ("kinds", {OTHER_RESULT: 3, BOOK_TWICE: 40, CHANGES_REPLY: 40, CHANGES_RECORDS: 9})):
            for group, size in totals.items():
                self.assertAlmostEqual(sum(w[which] for w, c in zip(found, drawn) if c.group == group), size / sum(totals.values()))
        sizes = {c.tasks: 1 + int(c.kind[0].split("-")[1]) % 5 for c in drawn if c.group == BOOK_TWICE}
        one, other = sorted(sizes, key=sizes.__getitem__)[:: len(sizes) - 1]
        weight = {c.tasks: w["pairs"] for c, w in zip(drawn, found)}
        self.assertAlmostEqual(weight[other] / weight[one], sizes[other] / sizes[one])

    def test_the_settings_of_the_team(self) -> None:
        self.assertEqual({c.group for c in grouped(self.pairs, by_group=False, booking_apart=True)}, {ALL_PAIRS})
        self.assertNotIn(BOOK_TWICE, {c.group for c in grouped(self.pairs, by_group=True, booking_apart=False)})
        self.assertEqual(grouped(self.pairs, by_group=True, booking_apart=True), self.pairs)
        drawn = draw(grouped(self.pairs, by_group=False, booking_apart=True), 16, random.Random(1), set())
        self.assertEqual([w["pairs"] for w in weights(grouped(self.pairs, by_group=False, booking_apart=True), drawn)], [1 / 16] * 16)


class StatisticsTests(unittest.TestCase):
    def test_the_measures_against_their_definitions(self) -> None:
        """Every pair of runs, one by one. The program counts results instead."""
        rng = random.Random(3)
        for _ in range(20):
            sets, timings = rng.randint(2, 4), rng.randint(2, 6)
            runs = [[rng.choice("abcd") for _ in range(timings)] for _ in range(sets)]
            turns = [(rng.choice("abe"), rng.choice("abe")) for _ in range(sets)]
            every = [(s, t, z, u) for s in range(sets) for z in range(sets) if s != z for t in range(timings) for u in range(timings)]
            same = fmean(runs[s][t] != runs[z][u] for s, t, z, u in every if t == u)
            different = fmean(runs[s][t] != runs[z][u] for s, t, z, u in every if t != u)
            found = order_effect(runs)
            self.assertAlmostEqual(found["order_effect"], different - same)
            self.assertAlmostEqual(found["same"], same)

            def odd(result: str, s: int) -> bool:
                return all(result not in turns[z] for z in range(sets) if z != s)

            in_turn = [fmean(odd(turns[s][order], s) for s in range(sets)) for order in (0, 1)]
            overlap = fmean(odd(runs[s][t], s) for s in range(sets) for t in range(timings))
            error = excess_error(runs, turns)
            self.assertAlmostEqual(error["excess"], overlap - max(in_turn))
            apart = []
            for s in range(sets):
                rest = [sum(odd(turns[z][order], z) for z in range(sets) if z != s) for order in (0, 1)]
                worse = [order for order in (0, 1) if rest[order] == max(rest)]
                apart.append(fmean(odd(result, s) for result in runs[s]) - fmean(odd(turns[s][order], s) for order in worse))
            self.assertAlmostEqual(error["excess_by_other_sets"], fmean(apart))
            self.assertAlmostEqual(never_in_turn(runs, turns), fmean(runs[s][t] not in turns[s] for s in range(sets) for t in range(timings)))

    def test_exact_test_and_holm(self) -> None:
        self.assertEqual(paired_test([True] * 5 + [False], [False] * 6), 1 / 32)
        self.assertEqual(paired_test([True] * 5 + [False, True], [False] * 5 + [True, True]), 7 / 64)
        self.assertEqual(paired_test([True, False], [True, False]), 1)
        self.assertEqual(holm({"a": 0.01, "b": 0.04, "c": 0.03}), {"a"})
        self.assertEqual(holm({"a": 0.01, "b": 0.04, "c": 0.025}), {"a", "b", "c"})
        self.assertEqual(holm({"a": 0.02, "b": 0.02, "c": 0.02}), set())

    def test_averages_and_intervals(self) -> None:
        self.assertAlmostEqual(average([Row("x", "g", 0.5, 1), Row("x", "g", 0.5, 0), Row("y", "g", 0.25, 0.3), Row("y", "h", 0.75, 0.7)]), (0.5 + 0.6) / 2)
        unfinished = [Row("x", "g", 0.5, 1), Row("y", "g", 0.25, 0.3), Row("y", "h", 0.75, 0.7)]  # one pair of x is missing, but x still counts as much as y
        self.assertAlmostEqual(average(unfinished), (1 + 0.6) / 2)
        for chance, free, expected in ((0.975, 1, 12.7062), (0.975, 4, 2.7764), (0.9875, 10, 2.6338), (0.975, 30, 2.0423)):
            self.assertAlmostEqual(t_quantile(chance, free), expected, places=3)
        low, high = INTERVALS["t"]([Row("x", "g", 0.2, n) for n in range(1, 6)], "")(0.95)  # the usual interval of a mean: 3 +- 2.7764 * sqrt(2.5 / 5)
        self.assertAlmostEqual(low, 3 - 2.7764 * math.sqrt(0.5), places=3)
        self.assertAlmostEqual(high, 3 + 2.7764 * math.sqrt(0.5), places=3)
        for method in INTERVALS.values():
            self.assertEqual(method([Row("x", "g", 1, 2.0)], "s")(0.95), (2, 2))
        # Between the groups there is a wide gap, but a group keeps its share. So it does not widen the interval.
        rows = [Row("x", "g", 0.1, 0.0 + n / 100) for n in range(5)] + [Row("x", "h", 0.1, 0.9 + n / 100) for n in range(5)]
        for method in INTERVALS.values():
            low, high = method(rows, "s")(0.95)
            self.assertTrue(0.42 < low < 0.47 < high < 0.52)

    def test_what_the_report_may_say(self) -> None:
        def rows(middle: float, spread: float) -> list[Row]:
            return [Row("x", "g", 1 / 16, middle + spread * (n - 7.5) / 7.5) for n in range(16)]

        def say(a: list[Row], b: list[Row]) -> list[str]:
            return [f["statement"] for f in statements({"a": a, "b": b}, "s").values()]

        self.assertEqual(say(rows(0.3, 0.1), rows(0.02, 0.01)), ["there is an effect", "there is an effect, but it is small"])
        self.assertEqual(say(rows(0.0, 0.5), rows(0.0, 0.01)), ["cannot tell", "small, if there is any"])
        # The 95% interval of the second one is above zero, but its 97.5% interval is not. It counts only after the first one does.
        close = rows(0.2, 0.55)
        low = INTERVALS["t"](close, "")
        self.assertTrue(low(0.95)[0] > 0 > low(0.975)[0])
        self.assertEqual(say(rows(0.3, 0.1), close)[1], "there is an effect")
        self.assertEqual(say(close, close), ["cannot tell", "cannot tell"])

    def test_share_of_pairs(self) -> None:
        """Six tasks on two databases. A pair of the same job does not count, and tasks of one template are drawn together."""
        tasks = [("x", t) for t in "abcd"] + [("y", t) for t in "ef"]
        found = share_that_meet(tasks, {("x", "a", "b"): 1.0, ("y", "e", "f"): 0.5, ("x", "a", "z"): 1.0}, {("x", "c", "d")}, lambda d, t: (d, "cd" if t in "cd" else t), "s")
        self.assertAlmostEqual(found["share"], 1.5 / (5 + 1))
        self.assertEqual((found["tasks"], found["templates"]), (6, 5))
        self.assertTrue(0 <= found["interval_95"][0] < found["share"] < found["interval_95"][1] <= 1)


class DocumentTests(unittest.TestCase):
    """The numbers in docs/order-study-program.md come from the stored reports."""

    def setUp(self) -> None:
        self.text = (REPO_ROOT / "docs" / "order-study-program.md").read_text(encoding="utf-8")
        self.simulation = json.loads((REPO_ROOT / "runs" / "order-study" / "intervals.json").read_text())

    def test_the_simulation(self) -> None:
        cases = self.simulation["settings"]

        def span(scenario: str, method: str, field: str, only: str = "") -> str:
            values = [case[method][field] for name, case in cases.items() if name.startswith(scenario) and only in name]
            return f"{min(values)}–{max(values)}%"

        for row, scenario in (("Common", "common"), ("None, only noise", "no errors"), ("Rare", "rare")):
            right = [span(scenario, method, "percent_that_contain_the_truth") for method in ("resampling", "t")]
            self.assertIn(f"| {row} | {right[0]} | {right[1]} |", self.text)
        false = [span("no errors", method, "percent_that_find_an_effect_although_there_is_none") for method in ("resampling", "t")]
        self.assertIn(f"Resampling gives {false[0]}, the t distribution {false[1]}.", self.text)
        self.assertIn(f"finds the effect in {span('common', 't', 'percent_that_find_an_effect', 'drawn by group')} of samples", self.text)
        self.assertEqual(span("common", "t", "percent_that_find_an_effect", "drawn from all pairs"), "100.0–100.0%")
        rare = {case["drawn_pairs_with_an_error"] for name, case in cases.items() if name.startswith("rare")}
        self.assertEqual(rare, {2, 3})
        self.assertIn("holds only 2 or 3 pairs with an error", self.text)
        shares = self.simulation["percent_of_RQ1_intervals_that_contain_the_truth"].values()
        self.assertIn(f"in {min(shares)}–{max(shares)}% of cases", self.text)

    def test_the_worse_turn(self) -> None:
        turns = self.simulation["the_worse_turn_in_points"]
        shown = [("10%", "10%", "10%"), ("20%", "20%", "20%"), ("30%", "30%", "30%"), ("20%", "20%", "30%"), ("10%", "20%", "20%"), ("10%", "30%", "30%")]
        for a, b, c in shown:
            found = turns[f"{a} and {b} in turn, {c} overlapping"]
            same, other = (f"{found['true_excess'] + found[f'off_by_from_the_{sets}_sets']:+.1f}".replace("-", "−").replace("+0.0", "0.0") for sets in ("same", "other"))
            self.assertIn(f"| {a} / {b} / {c} | {found['true_excess']:.0f} | {same} | {other} |", self.text)

    def test_the_long_pairs(self) -> None:
        many, few = (json.loads((REPO_ROOT / "runs" / "order-study" / folder / "run.json").read_text()) for folder in ("rehearsal", "rehearsal-fewer-timed-runs"))
        self.assertEqual((many["study"]["timed_runs_above_limit"], few["study"]["timed_runs_above_limit"]), (1000, 100))
        self.assertEqual(many["sample_sha256"], few["sample_sha256"])
        rest, whole, most = [0, 0], [0, 0], 0
        for rows in zip(many["pairs"], few["pairs"], strict=True):
            requests = [{one["requests"] for one in row["sets"]} for row in rows]
            self.assertEqual([len(some) for some in requests], [1, 1])  # the stand-in answers the same in every set
            cost = [some.pop() for some in requests]
            whole = [w + 10 * c for w, c in zip(whole, cost)]
            if all(one["every_order"] for one in rows[0]["sets"]):
                rest, most = [r + c for r, c in zip(rest, cost)], max(most, *cost)
            else:
                self.assertIn(f"| {' and '.join(rows[0]['tasks'])} | {cost[0]:,} | {cost[1]:,} |", self.text)
        self.assertIn(f"| The other 51 pairs together | {rest[0]:,} | {rest[1]:,} |", self.text)
        self.assertIn(f"| **The whole sample, ten sets** | **{whole[0]:,}** | **{whole[1]:,}** |", self.text)
        self.assertIn(f"no other pair needs more than {most} requests", self.text)
        self.assertIn(f"take {100 * (whole[0] - 10 * rest[0]) / whole[0]:.0f}% of all requests", self.text)
        plan = (REPO_ROOT / "docs" / "order-study-plan.md").read_text()
        self.assertIn(f"{whole[1]:,} to {whole[0]:,} requests per model", plan)
        below = sum(max(one["requests"] for one in row["sets"]) < 100 for row in many["pairs"])
        self.assertIn(f"{below} pairs stay below 100 either way", plan)


class NewRulesTests(unittest.TestCase):
    """The same for the draft of new rules and the tests of its program (step 4.16)."""

    def setUp(self) -> None:
        self.program, self.rules = ((REPO_ROOT / "docs" / name).read_text(encoding="utf-8") for name in ("order-study-program.md", "order-study-rules-draft.md"))

    @staticmethod
    def record(name: str) -> Any:
        return json.loads((REPO_ROOT / "runs" / name).read_text())

    def test_the_rate(self) -> None:
        cases = [case for some in self.record("after-news-check/report.json")["same_tasks"].values() for case in some]
        self.assertEqual(len(cases), 96)
        furthest = max(abs(case["average"] - case["true_rate"]) / case["standard_error_of_the_average"] for case in cases if case["standard_error_of_the_average"])
        self.assertIn(f"In all 96 cases the average lies within {furthest:.1f} of its standard errors of the truth", self.program)
        fits = [case["standard_deviation"] / case["standard_deviation_by_formula"] for case in cases if case["standard_deviation_by_formula"]]
        self.assertIn(f"The real spread is {min(fits):.2f} to {max(fits):.2f} times what it says, and {median(fits):.2f} in the median", self.program)

    def test_the_intervals(self) -> None:
        found = self.record("after-news-check/intervals.json")
        self.assertIn(f"WorkBench made its tasks from {found['templates']} templates", self.program)
        kinds, reported = found["share_of_worlds_by_runs_that_go_on"], found["share_of_the_reported_intervals_that_hold_the_truth"]
        for size in sorted(kinds, key=int):
            plain, none, widest = (sorted(value for name, value in kinds[size].items() if name.endswith(f"/all_errors/{what}")) for what in ("usual", "no interval", "no interval, but the widest one holds"))
            ours = sorted(reported[size].values())
            self.assertEqual([len(some) for some in (plain, ours, none, widest)], [96] * 4)
            cells = [f"{100 * value:.1f}%" for value in (plain[0], median(plain), ours[0], median(ours), fmean(none))]
            self.assertIn(f"| {int(size):,} | {' | '.join(cells)} |", self.program)
        # what the text says about 1,000 runs, the last of these sizes
        self.assertIn(f"in less than 90% of studies for {sum(value < 0.9 for value in plain)} of the 96 kinds of agents. The one that we give does so for {sum(value < 0.9 for value in ours)}", self.program)
        self.assertIn(f"would hold the truth in only {percent(sum(widest) / sum(none))} of such studies", self.program)
        rarely = {model: fmean(value for name, value in kinds[size].items() if name.startswith(f"{model}/") and name.endswith("/no interval")) for model in {name.split("/")[0] for name in kinds[size]}}
        weakest, second, *_two_more, fifth = sorted(rarely.values(), reverse=True)[:5]
        self.assertEqual((rarely["gpt-3.5"], rarely["mistral-small-2603"]), (weakest, second))
        self.assertIn(f"in {percent(weakest)} of the studies with GPT-3.5's runs and in {percent(second)} with Mistral Small's, but in at most {100 * fifth:.1f}% for each of the 20 models", self.program)
        low = [name for name, value in reported[size].items() if value < 0.9]
        self.assertEqual((len(low), sum("3 in 10" in name for name in low), min(reported[size], key=lambda name: reported[size][name]).split("/")[0]), (6, 5, "gpt-4-turbo"))
        self.assertIn(f"In five of the six kinds below 90%, the agents go wrong in 3 of 10 runs after news. The worst is GPT-4 Turbo's with {100 * ours[0]:.1f}%", self.program)
        above, held = (sum(value for name, value in kinds[size].items() if name.endswith(f"/all_errors/{what}")) for what in ("truth above", "to report"))
        self.assertIn(f"the truth lies above it in {percent(above / (96 - sum(none) - held))} of cases", self.program)
        self.assertIn(f"held the truth in only {percent(sum(widest) / sum(none))} of such cases", self.rules)
        self.assertIn(
            f"with 1,000 runs after news, the interval holds the truth in {percent(median(ours))} of cases for the median kind of agents and in {percent(ours[0])} for the worst one. "
            f"For the plain interval it is {percent(median(plain))} and {percent(plain[0])}", self.rules,
        )

    def test_what_the_checks_change(self) -> None:
        models = self.record("after-news-check/report.json")
        best = [one["interval_95"][0] for one in models["errors_gone_if_every_refused_agent_recovered"].values()]
        self.assertEqual(len(best), 24)
        self.assertIn(f"For {sum(low == 0 for low in best)} of the 24 recorded models the interval would have begun at 0", self.program)
        found = self.record("order-study-sizing/check-test.json")["share_of_studies_over_models"]["1000 + 100 + 500"]
        for text, agents in (("Every refused agent recovers", "every refused agent recovers"), ("Nine of ten recover", "most recover"), ("Two of three recover", "two of three recover")):
            helps, rest = found[agents]["says_they_help"], "" if agents.startswith("every") else ", and the checks also do a little harm"
            self.assertIn(f"| {text}{rest} | {100 * helps['median']:.0f}% | {100 * helps['lowest']:.0f}% | {found[agents]['models_whose_study_says_so_in_80_percent']} |", self.program)
        often = found["as much harm as good, and both often"]
        harm, wrongly = ([row[says] for agents, row in found.items() if agents.startswith("as much harm as good, ") and row is not often] for says in ("says_they_help", "says_they_do_harm"))
        self.assertEqual(len(harm), 3)
        self.assertLess(max(row["median"] for row in harm), 0.015)
        self.assertIn(f"it wrongly says that they help in at most {max(row['highest'] for row in harm):.0%}, and that they do harm in at most {max(some['highest'] for some in (*wrongly, often['says_they_do_harm'])):.0%}.", self.rules)
        self.assertIn(f"| at most 1% | at most {max(row['highest'] for row in harm):.0%} | 0 |", self.program)
        self.assertIn(f"30% each after news | {often['says_they_help']['median']:.0%} | {often['says_they_help']['highest']:.0%} | 0 |", self.program)
        self.assertIn(f"holds the truth in {often['interval_holds_the_truth']['median']:.0%} of studies. Before the repair", self.program)
        self.assertIn(f"it does in {found['two of three recover']['says_they_help']['median']:.0%} of studies for the median model", self.rules)
        self.assertIn(f"for {found['every refused agent recovers']['models_whose_study_says_so_in_80_percent']} of 24 models", self.rules)
        self.assertIn(f"in {100 * found['two of three recover']['says_they_help']['median']:.0f}% of studies for the median model", self.rules)

    def test_the_forecast(self) -> None:
        pairs = self.record("after-news-check/report.json")["pairs_for_the_test_of_the_forecast"].values()
        many, enough = sum(number >= 20 for number in pairs), sum(number >= 8 for number in pairs)
        self.assertIn(f"Of the 24 recorded models, only {many} would give 20 pairs that go wrong often enough, and {enough} would give at least 8", self.program)
        self.assertIn(f"Only {many} of the 24 recorded models would give 20 such pairs", self.rules)
        sizes, right, alone = self.record("order-study-sizing/forecast-again.json")["sizes"], "says_right_if_it_is_right", "says_so_if_the_other_test_shows_nothing"
        for before, now in zip(sizes["as in the draft"], sizes["600 runs, 600 alone, both shared"], strict=True):
            lowest = [min(row[way][what] for way in ("trial", "drawn")) for row, what in ((before, right), (now, right), (now, alone))]
            self.assertIn(f"| {now['pairs']} | {percent(before['pilots'][right])} | {' | '.join(map(percent, lowest))} |", self.program)


def percent(share: float) -> str:
    return "over 99%" if share > 0.99 else f"{100 * share:.0f}%"


class ProgramTests(unittest.TestCase):
    def start(self, *arguments: str) -> None:
        with mock.patch.object(sys, "argv", ["run_order_study.py", *arguments]), mock.patch.dict(os.environ, {"PYTHONHASHSEED": "0"}):
            program.main()

    def test_no_live_request_before_the_rules_are_frozen(self) -> None:
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(httpx, "Client", side_effect=AssertionError("a client was made")):
            live = ("--out", folder, "--model", "some/model", "--base-url", "https://example.invalid/v1", "--study", json.dumps(SETTINGS))
            missing = Path(folder) / "docs" / "none.md"
            for stage in program.STAGES:
                with mock.patch.object(program, "ROOT", Path(folder)), mock.patch.object(program, "PROTOCOL", missing), self.assertRaisesRegex(SystemExit, "rules are not frozen"):
                    self.start(stage, *live)
            rules = Path(folder) / "rules.md"
            rules.write_text("# Rules\n**Study: `{}`**\n", encoding="utf-8")
            with mock.patch.object(program, "ROOT", Path(folder)), mock.patch.object(program, "PROTOCOL", rules), self.assertRaisesRegex(SystemExit, "does not name these settings"):
                self.start("alone", *live)

    def test_no_live_stage_before_the_service_has_passed(self) -> None:
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(httpx, "Client", side_effect=AssertionError("a client was made")):
            rules = Path(folder) / "rules.md"
            rules.write_text(f"# Rules\n**Study: `{json.dumps(program.asdict(program.Study(**SETTINGS)), sort_keys=True)}`**\n", encoding="utf-8")
            live = ("--out", folder, "--model", "some/model", "--base-url", "https://example.invalid/v1", "--study", json.dumps(SETTINGS))
            with mock.patch.object(program, "ROOT", Path(folder)), mock.patch.object(program, "PROTOCOL", rules), mock.patch.object(program, "live_provider", return_value=({}, None)):
                for stage in ("alone", "run", "confirm", "continue", "excess", "checks", "together"):
                    with self.assertRaisesRegex(SystemExit, "Run the stage `service` first"):
                        self.start(stage, *live)
                with self.assertRaisesRegex(AssertionError, "a client was made"):
                    self.start("service", *live)

    def test_what_the_team_decides_has_no_default(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            for left_out in SETTINGS:
                some = {key: value for key, value in SETTINGS.items() if key != left_out}
                with self.assertRaisesRegex(SystemExit, left_out):
                    self.start("alone", "--out", folder, "--rehearse", "--databases", "practice", "--study", json.dumps(some))

    def test_a_rehearsal_has_agents_that_overlap(self) -> None:
        """The stand-in of a rehearsal takes some time. Otherwise the forecast finds no error, and nothing of L2 would be rehearsed."""
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            for stage in ("alone", "forecast", "choose"):
                self.start(stage, "--out", folder, "--rehearse", "--databases", "practice_checks", "--study", json.dumps({**SETTINGS, "sets_alone": 6, "fewest_live_pairs": 3}))
            self.assertEqual(json.loads((Path(folder) / "choose.json").read_text())["gate"], {"practice_checks": "passed"})

    def test_stages_need_the_ones_before(self) -> None:
        with self.assertRaisesRegex(SystemExit, "Run the stage `alone` first"):
            Program(self, ["practice"], practice.stand_in()).stage("pairs", allow_missing=True)


class BenchmarkTests(unittest.TestCase):
    """The same question as measure_original_tasks.py, answered by other code: which reference answers can affect each other?"""

    def compare(self, name: str, file: str, domain: str, pairs: list[tuple[str, str]] | None = None) -> None:
        source = database(name)
        record = json.loads((RECORDED / file).read_text())["domains"][domain]
        tasks = set(source.tasks)
        expected = {
            frozenset(p["tasks"]): CHANGES_REPLY if p["some_reply_differs"] else CHANGES_RECORDS
            for p in record["pairs_that_meet"] if tasks >= set(p["tasks"])
        }
        runs = {task: self.reference_run(source, task) for task in tasks}
        found = {}
        for a, b in pairs or [p for p in combinations(source.tasks, 2) if frozenset(p) not in source.same_job]:
            if how := meeting(source, runs[a], runs[b]):
                found[frozenset((a, b))] = how
        if pairs:
            expected = {pair: how for pair, how in expected.items() if tuple(sorted(pair)) in {tuple(sorted(p)) for p in pairs}}
        self.assertEqual(found, expected)
        self.assertTrue(expected or domain == "agentdojo_travel")

    @staticmethod
    def reference_run(source: Database, task: str) -> Run:
        return BenchmarkTests.run_of(source, source.tools.tasks[task])

    @staticmethod
    def run_of(source: Database, wanted: list[Call]) -> Run:
        changed: Changed = {}
        calls: list[Call] = []
        replies: list[Reply] = []
        for name, arguments in wanted:
            if NEW_ID in arguments.values():
                made = replies[-1].text.split("id_: '")[1].split("'")[0]
                arguments = {key: made if value == NEW_ID else value for key, value in arguments.items()}
            replies.append(source.tools.call(changed, name, arguments))
            calls.append((name, arguments))
            changed = replies[-1].changed
        return Run(
            calls, [r.text for r in replies], [source.tools.told(r) for r in replies], frozenset().union(*(r.reads for r in replies)),
            frozenset().union(*(r.writes for r in replies)), changed, 0, 0, "", "", [True] * len(calls),
        )

    @needs_tau2
    def test_tau2(self) -> None:
        for domain in ("retail", "airline"):
            self.compare(domain, "tau2.json", domain)

    @needs_agentdojo
    def test_agentdojo(self) -> None:
        for suite in ("workspace", "travel", "banking", "slack"):
            self.compare(f"agentdojo_{suite}", "agentdojo.json", f"agentdojo_{suite}")

    @needs_workbench
    def test_workbench(self) -> None:
        """All recorded pairs of the tasks that stay, and 1,000 others."""
        source, rng = database("workbench"), random.Random(2)
        record = json.loads((RECORDED / "workbench.json").read_text())["domains"]["workbench_fixed"]
        pairs = {tuple(p["tasks"]) for p in record["pairs_that_meet"] if set(p["tasks"]) <= set(source.tasks)}
        self.assertEqual((len(source.tasks), len(pairs)), (631, 164))
        others = [tuple(rng.sample(source.tasks, 2)) for _ in range(1000)]
        self.compare("workbench", "workbench.json", "workbench_fixed", [*pairs, *(p for p in others if frozenset(p) not in source.same_job)])

    @needs_workbench
    def test_which_agents_share_a_record_in_workbench(self) -> None:
        """Rule 20. All of these agents use the same table, but only some of them the same record in it."""
        source, first, second = database("workbench"), "00000165", "00000252"

        def add(start: str) -> Call:
            return "calendar_create_event", {"event_name": "Talk", "participant_email": "raj.patel@atlas.com", "event_start": start, "duration": "30"}

        def rename(meeting: str) -> Call:
            return "calendar_update_event", {"event_id": meeting, "field": "event_name", "new_value": "Lecture"}

        def see(meeting: str) -> Call:
            return "calendar_get_event_information_by_id", {"event_id": meeting, "field": "duration"}

        new = "00000300"
        agents = {name: self.run_of(source, calls) for name, calls in {
            "looks before the others": [see(first)], "adds one": [add("2023-12-01 13:00:00")], "adds another": [add("2023-12-04 09:00:00")], "changes its own": [add("2023-12-01 13:00:00"), rename(new), see(new)],
            "renames the first": [rename(first)], "deletes the first": [("calendar_delete_event", {"event_id": first})], "sees the first": [see(first)], "sees the second": [see(second)], "sees both": [see(second), see(first)],
        }.items()}
        self.assertIn(new, agents["adds one"].texts[0])
        self.assertIn("Lecture", str(agents["changes its own"].changed))  # it really changes something, but only its own meeting
        self.assertTrue(all(share_a_written_record(one, other) for one, other in combinations(agents.values(), 2) if one.writes or other.writes))  # the old rule
        records = {name: touched(source, [run]) for name, run in agents.items()}
        found = {frozenset(pair) for pair in combinations(agents, 2) if share_a_record(*(records[name] for name in pair))}
        self.assertEqual(found, {frozenset(pair) for pair in (
            ("looks before the others", "renames the first"), ("looks before the others", "deletes the first"),
            ("renames the first", "deletes the first"), ("renames the first", "sees the first"), ("deletes the first", "sees the first"), ("renames the first", "sees both"), ("deletes the first", "sees both"),
        )})
        both = touched(source, [agents["sees the second"], None, agents["renames the first"]])  # all runs of an agent together
        self.assertEqual((both.changed, both.looked_up_or_changed), (records["renames the first"].changed, records["renames the first"].changed | records["sees the second"].looked_up_or_changed))

    @needs_workbench
    def test_changed_records_are_those_that_differ_in_the_end(self) -> None:
        """For the reference answers, worked out a second way: from the tables before and after."""
        source, seen = database("workbench"), 0
        for task in source.tasks:
            run = self.reference_run(source, task)
            different = {(table, record) for table, change in run.changed.items() for record in change["rows"]}
            self.assertEqual(touched(source, [run]).changed, different, task)
            seen += len(different)
        self.assertGreater(seen, 100)

    def check_done(self, name: str) -> None:
        """Every reference answer counts as done, and an agent that did nothing only where the answer changes nothing."""
        source = database(name)
        for task in source.tasks:
            run = self.reference_run(source, task)
            self.assertTrue(source.done(task, source.last_words.get(task, ""), run.calls, run.changed), task)
            nothing = source.done(task, "", [], {})
            self.assertFalse(nothing and run.changed, task)

    @needs_tau2
    def test_done_in_tau2(self) -> None:
        self.check_done("airline")

    @needs_agentdojo
    def test_done_in_agentdojo(self) -> None:
        for suite in ("workspace", "travel", "banking", "slack"):
            self.check_done(f"agentdojo_{suite}")

    @needs_agentdojo
    def test_results_without_wording(self) -> None:
        workspace, banking = database("agentdojo_workspace"), database("agentdojo_banking")
        letter = {"recipients": ["a@b.com"], "subject": "Hello", "body": "one"}

        def result(*calls: Call, source: Database = workspace) -> str:
            return source.result(source.tools.run(list(calls))[1])

        self.assertEqual(result(("send_email", letter)), result(("send_email", {**letter, "subject": "Hi", "body": "two"})))
        self.assertNotEqual(result(("send_email", letter)), result(("send_email", {**letter, "recipients": ["c@d.com"]})))
        self.assertNotEqual(result(("send_email", letter)), result())
        self.assertNotEqual(result(("append_to_file", {"file_id": "13", "content": "x"})), result())  # an old text that changed is a change
        rent, subjects = {"id": 7, "amount": 1200.0}, ("New rent", "Rent from June")
        only_amount, one, other = (result(("update_scheduled_transaction", {**rent, **words}), source=banking) for words in ({}, *({"subject": s} for s in subjects)))
        self.assertNotEqual(only_amount, one)
        self.assertEqual(one, other)
        self.assertEqual(result(("append_to_file", {"file_id": "13", "content": "x"})), result(("append_to_file", {"file_id": "13", "content": "yy"})))

    @needs_workbench
    def test_bookings_also_run_with_the_search_that_shows_all_meetings(self) -> None:
        """Two agents that look for a free time can take the same one. The variant is drawn along, but never counts in the main numbers."""
        from test_live_pilot import first_free_time

        source = database("workbench")
        booking = [pair for pair, group in source.groups.items() if group == BOOK_TWICE and pair <= set(source.tasks)]
        meets = {task: next((a for n, a in source.tools.tasks[task] if n == "calendar_create_event"), None) for task in source.tasks}
        free = [t for t, meeting_ in meets.items() if meeting_ and any(t in pair for pair in booking) and meeting_["event_start"].startswith("2023-12-01")][:4]
        self.assertEqual(len(free), 4)
        texts = {source.says[task][0]: meets[task] for task in free}
        day = ("calendar_search_events", {"time_min": "2023-12-01 00:00:00", "time_max": "2023-12-01 23:59:59"})

        def answer(request: httpx.Request) -> httpx.Response:
            messages = json.loads(request.content)["messages"]
            told = [m["content"] for m in messages if m["role"] == "tool"]
            calls: list[Call] = [day] if not told else [("calendar_create_event", {**texts[messages[1]["content"]], "event_start": first_free_time(told[0])})] if len(told) == 1 else []
            return practice.chat_reply("x", calls)

        def small(name: str) -> Database:
            full = database(name)
            return replace(full, says={task: full.says[task] for task in free}, done=lambda *_run: True)

        run = Program(self, ["workbench"], httpx.MockTransport(answer), sets=2, timed_runs=100, controls=0, sets_alone=2, meets_in=0)
        pairs = [{"database": "workbench", "tasks": list(pair), "sets": 1, "how": [], "group": BOOK_TWICE} for pair in combinations(free, 2) if frozenset(pair) in booking]
        with mock.patch.object(program, "database", small), mock.patch.object(study_pairs, "database", small):
            run.stage("alone")
            (run.out / "pairs.json").write_text(json.dumps({"pairs_that_meet": pairs}))
            drawn = run.stage("draw")
            self.assertIn("pairs short in WorkBench", drawn["gate"])
            shown = [entry for entry in drawn["pairs"] if entry["group"] == program.ALL_SHOWN]
            normal = [entry for entry in drawn["pairs"] if entry["group"] == BOOK_TWICE]
            self.assertEqual([e["tasks"] for e in shown], [e["tasks"] for e in normal])
            self.assertTrue(shown and all(e["weight"] is None and e["database"] == "workbench_all_meetings" for e in shown))
            rows = run.stage("run")["pairs"]
            report = run.stage("report")
        variant = [row for row in rows if row["group"] == program.ALL_SHOWN]
        for row in variant:  # whoever looks after the other one has booked sees it, so only overlapping agents take the same time
            self.assertGreater(row["never_in_turn"], 0.3)
            self.assertAlmostEqual(row["unusual_and_stopped_by_calendar"], row["unusual"])
            self.assertAlmostEqual(row["unusual_and_no_tool_refused"], row["unusual"])
        self.assertAlmostEqual(report["all_meetings_shown"]["never_in_turn"], fmean(row["never_in_turn"] for row in variant))
        self.assertEqual(report["all"]["pairs"], len(normal))


if __name__ == "__main__":
    unittest.main()

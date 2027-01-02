"""Checks for the two scripts that size the order study (docs/order-study-plan.md)."""
from __future__ import annotations

import json
import math
import random
import statistics
import sys
from itertools import permutations
from pathlib import Path

import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "scripts")]

from measure_task_overlap import measure as measure_overlap, retail_task, workbench_task
from size_order_study import Replay, order_effect
from workflow_specs.ported import build_ported


def status(end: str) -> str:
    return json.loads(end)["customers"]["00000007"]["status"]


def test_overlap_can_lose_a_change_that_taking_turns_keeps() -> None:
    """The plan's worked example: one agent marks Jamie Davis as a lead, the other closes silent proposals."""
    replay, agents = Replay(build_ported("workbench_crm")), ("row9", "row70")
    turns = {replay.in_turn(order) for order in permutations(agents)}
    ends, _states = replay.every_order(agents)
    assert {status(end) for end in turns} == {"Lead"}
    assert {status(end) for end in ends - turns} == {"Lost"}
    assert {replay.timed(agents, seed) for seed in range(60)} == ends


def test_agents_that_share_nothing_need_no_new_requests() -> None:
    replay, agents = Replay(build_ported("agentdojo_slack")), ("task1", "task2")
    for agent in agents:
        replay.in_turn((agent,))
    alone = len(replay.asked)
    ends, _states = replay.every_order(agents)
    assert (len(replay.asked), len(ends)) == (alone, 1)


def test_overlap_counts_records_and_skips_the_same_job_in_other_words() -> None:
    delete = "['calendar.delete_event.func(event_id=\"1\")']"
    move = "['calendar.update_event.func(event_id=\"1\", field=\"duration\", new_value=\"30\")']"
    other = "['calendar.delete_event.func(event_id=\"2\")']"
    counts = measure_overlap([workbench_task(text, "event_id") for text in (delete, delete, move, other, "[]")])
    assert counts["pairs_that_are_the_same_job"] == 1
    assert (counts["other_pairs"], counts["both_write_one_record"]) == (9, 2)
    assert counts["tasks_that_change_nothing"] == 1


def test_overlap_sees_a_write_that_meets_a_read() -> None:
    reader = retail_task([{"name": "get_order_details", "arguments": {"order_id": "#1"}}])
    writer = retail_task([{"name": "cancel_pending_order", "arguments": {"order_id": "#1", "reason": "no longer needed"}}])
    counts = measure_overlap([reader, writer])
    assert (counts["both_write_one_record"], counts["one_writes_what_the_other_touches"]) == (0, 1)


@pytest.mark.parametrize(("races", "expected"), [(0.0, 0.0), (1.0, 0.36)])
def test_order_effect_is_not_fooled_by_noise(races: float, expected: float) -> None:
    """Without a race the estimate averages zero, however noisy the model is.

    With one it averages 2 * a * (1 - a) * 0.9 ** 2, and a * (1 - a) averages 2 / 9 for Beta(4, 4).
    """
    rng = random.Random(1)
    noise = 0.4 if races == 0 else 0.1
    mean = statistics.fmean(order_effect(rng, races, noise, sets=10) for _ in range(3000))
    assert mean == pytest.approx(expected, abs=0.01)


def test_what_the_page_says_about_the_pairs_beside() -> None:
    """Rule 20: the page, the stored numbers and the formula say the same."""
    from study_repairs import FORETOLD, ONLY_NEWS, SAME_RECORD, TOUCHES

    groups = {FORETOLD: "An error is foretold, but the pair is not in the forecast test", SAME_RECORD: "Both change one record", TOUCHES: "One changes what the other touches", ONLY_NEWS: "Only news is foretold"}
    root = Path(__file__).resolve().parents[1]
    stored = json.loads((root / "runs/order-study-sizing/without-risk.json").read_text(encoding="utf-8"))
    page, models = (root / "docs/order-study-program.md").read_text(encoding="utf-8"), stored["models"].values()
    assert len(models) == 24
    for what, some in stored["over_models"].items():
        if what.startswith("group: "):
            values = [model["groups"][what.removeprefix("group: ")] for model in models]
        else:
            values = [model[what] if what in model else model["errors_per_run"][what.removeprefix("errors_per_run_")] for model in models]
        assert some == {"lowest": min(values), "median": statistics.median(values), "highest": max(values)}
    part = [(model["share_a_record_without_a_foretold_error"] + model["share_a_record_and_an_error_is_foretold"]) / model["pairs"] for model in models]
    assert f"{100 * min(part):.1f}% to {100 * max(part):.1f}% of all pairs share a record" in page
    assert min(model["of_which_have_news"] for model in models) > 0.98 and "For nearly all of them the runs alone foretell news." in page
    for number, words in {10: "If none of ten pairs goes wrong, up to 26% of all pairs", 30: "30 pairs, it is 10%", 20: "With two groups of 20 pairs, as planned until 31 December, it was 14%"}.items():
        limit = stored["highest_share_with_an_error_if_none_is_seen"][f"{number} pairs with 5 runs each"]
        assert math.isclose(limit["of_all_such_pairs"], 1 - 0.05 ** (1 / number), abs_tol=1e-6)
        assert math.isclose(limit["of_the_runs_of_these_pairs"], 1 - 0.05 ** (1 / (number * 5)), abs_tol=1e-6)
        assert words in page and f"{100 * limit['of_all_such_pairs']:.0f}%" in words
    for name, words in groups.items():
        some = stored["over_models"][f"group: {name}"]
        assert f"| {words} | {some['median']:,.0f} ({some['lowest']:,} to {some['highest']:,})" in page
    beside = [[number for name, number in model["drawn"].items() if name in groups] for model in models]
    assert all(sum(some) == 40 for some in beside) and "All 24 models give 40 pairs" in page
    few = sum(model["groups"][FORETOLD] < 10 for model in models)
    assert f"But {few} of them have fewer than ten pairs of the first group" in page


def test_what_a_filter_finds() -> None:
    """Counted by hand. C only looks at the record that the others change, so the smarter filters cannot see its error with B."""
    from size_without_risk import what_filters_find
    from study_pairs import Touched

    first, second = ("clients", "1"), ("clients", "2")
    records = {
        "A": Touched(frozenset({first}), frozenset({first})), "B": Touched(frozenset({first, second}), frozenset({first, second})),
        "C": Touched(frozenset(), frozenset({first})), "D": Touched(frozenset({first}), frozenset({first, second})), "E": Touched(frozenset(), frozenset()),
    }
    pairs = [(one, other) for number, one in enumerate("ABCDE") for other in "ABCDE"[number + 1 :]]
    found = what_filters_find(records, pairs, {("A", "B"): 0.2, ("A", "D"): 0.4, ("B", "C"): 0.3})
    seen = [(one["pairs"], one["with_a_foretold_error"], round(one["errors_per_run"], 6), round(one["share_of_the_foretold_errors"], 6)) for one in found.values()]
    assert seen == [(6, 3, 0.15, 1.0), (3, 2, 0.2, 0.666667), (1, 1, 0.4, 0.444444)]
    nothing = what_filters_find(records, [("C", "E")], {})["both change exactly the same records"]
    assert nothing == {"pairs": 0, "with_a_foretold_error": 0, "errors_per_run": None, "share_of_the_foretold_errors": None}


def test_what_the_page_says_about_the_forecast_and_the_filter() -> None:
    root = Path(__file__).resolve().parents[1]
    stored = json.loads((root / "runs/order-study-sizing/without-risk.json").read_text(encoding="utf-8"))
    page = (root / "docs/order-study-program.md").read_text(encoding="utf-8")
    theirs, ours = ([1000 * model["errors_per_run"][which] for model in stored["models"].values()] for which in ("of_the_filter", "of_the_forecast"))
    times = [one / other for one, other in zip(ours, theirs)]
    assert f"{min(theirs):.0f} to {max(theirs):.0f} of 1,000 test runs go wrong with the filter, and {min(ours):.0f} to {max(ours):.0f} with the forecast" in page
    said = f"{min(times):.0f} to {max(times):.0f} times as many"
    assert f"{said} (median {statistics.median(times):.0f})" in page
    assert f"finds {said} errors, the median is {statistics.median(times):.0f}" in (root / "docs/response-to-codex-decisions.md").read_text(encoding="utf-8")

    answer, models = (root / "docs/response-to-codex-decisions.md").read_text(encoding="utf-8"), list(stored["models"].values())
    for name, words in {
        "one changes what the other touches": "one agent changes what the other touches", "both change the same record": "both change the same record",
        "both change exactly the same records": "both change exactly the same records",
    }.items():
        some = [model["filters"][name] for model in models]
        assert all(round(one["errors_per_run"] * one["pairs"], 6) <= one["with_a_foretold_error"] for one in some)
        times = [model["errors_per_run"]["of_the_forecast"] / one["errors_per_run"] for model, one in zip(models, some)]
        share = [100 * one["share_of_the_foretold_errors"] for one in some]
        pairs, errors = (statistics.median(values) for values in ([one["pairs"] for one in some], [1000 * one["errors_per_run"] for one in some]))
        assert f"| {words} | {pairs:.0f} | {errors:.0f} | {statistics.median(times):.0f} times as many ({min(times):.0f} to {max(times):.0f}) | {statistics.median(share):.0f}% |" in page
        if name == "both change the same record":
            assert f"For {sum(one < 50 for one in share)} of the 24 models" in page and sum(one < 50 for one in share) == 10 and "most of them for ten models" in answer
            assert min(share) == 100 * stored["models"]["gpt-5.5"]["filters"][name]["share_of_the_foretold_errors"] and f"For GPT-5.5 it is {min(share):.0f}%" in page
            assert f"finds just {statistics.median(times):.0f} times as many errors in the median model" in answer
        if name == "one changes what the other touches":
            assert [one["errors_per_run"] for one in some] == [pytest.approx(model["errors_per_run"]["of_the_filter"]) for model in models]

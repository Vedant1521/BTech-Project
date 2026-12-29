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


def test_what_the_page_says_about_pairs_without_risk() -> None:
    """Rule 20: the page, the stored numbers and the formula say the same."""
    root = Path(__file__).resolve().parents[1]
    stored = json.loads((root / "runs/order-study-sizing/without-risk.json").read_text(encoding="utf-8"))
    page, over = (root / "docs/order-study-program.md").read_text(encoding="utf-8"), stored["over_models"]
    assert len(stored["models"]) == 24
    for what, some in over.items():
        values = [model[what] for model in stored["models"].values()]
        assert some == {"lowest": min(values), "median": statistics.median(values), "highest": max(values)}
    pairs, quiet = over["pairs_without"], over["share_in_which_nobody_is_ever_told_anything_new"]
    assert f"between about {round(pairs['lowest'], -2):,} and {round(pairs['highest'], -2):,} pairs fit rule 20" in page
    assert f"In {100 * quiet['lowest']:.0f}% to {100 * quiet['highest']:.0f}% of them" in page
    assert f"the chance is {100 * quiet['median'] ** 10:.0f}% that all ten drawn pairs are of this kind" in page
    assert 2 < 40 * (1 - quiet["median"]) < 3 and "only two or three of them would have agents that affect each other" in page
    for (number, runs), words in {(10, 20): "up to 26% of all such pairs", (40, 5): "If chance drew all 40 from all pairs, it would be 7%", (20, 10): "The limit is 14% for each half"}.items():
        limit = stored["highest_share_with_an_error_if_none_is_seen"][f"{number} pairs with {runs} runs each"]
        assert math.isclose(limit["of_all_such_pairs"], 1 - 0.05 ** (1 / number), abs_tol=1e-6)
        assert math.isclose(limit["of_the_runs_of_these_pairs"], 1 - 0.05 ** (1 / (number * runs)), abs_tol=1e-6)
        assert words in page and f"{100 * limit['of_all_such_pairs']:.0f}%" in words
    assert over["found_with_news"]["lowest"] == 20 and over["pairs_that_can_be_drawn"]["lowest"] >= 40 and "Every recorded model has enough such pairs." in page

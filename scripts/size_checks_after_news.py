"""How many requests do the checks of the assumptions A7 and A6 cost (rules 28 and 6 of docs/order-study-rules-draft.md)?

The study's own program does these checks. The stand-in of check_excess.py answers: it repeats the published calls of a real model,
whatever it is told. So agents take as many steps after news as they did alone. That is an assumption, and real ones may need more.

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/size_checks_after_news.py

- **Other times after news.** Each of the 1,000 drawn runs with news is followed six times more. The model is only asked where an
  agent then hears something that it has not heard before. This number is counted. Published runs do not say how long a reply took,
  so the times are the general ones of study_orders.py. Other times can only matter if the other agent still acts after the first
  reply to news, so this is counted as well.
- **Going on once more.** Each of these runs asks for everything after its first news. So 300 of them cost 0.3 times as much as the
  1,000 drawn ones, which are counted, too.
- **Another number.** For each of the two kinds, 1,000 drawn runs go on, and this counts what one of them costs on average.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import median
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import check_excess
import run_order_study
from live_agents.k1 import Limits
from measure_search_cost import save
from order_study.databases import PUBLISHED, database
from run_order_study import Context, Study
from study_after_news import NUMBERS, OTHER_TIMES, OtherTimes, agents_of, draw_from, right_alone, timing_of
from study_orders import REAL, Timing, timed_steps

OUT = ROOT / "runs/order-study-sizing/checks-after-news.json"
MODELS = ("qwen-3.5-flash", "claude-opus-4.8", "gemini-3.5-flash", "glm-4.6")  # as in changed-numbers.json
RUNS, AGAIN = 1000, Study.runs_again


class OtherGeneralTimes(OtherTimes):
    """Every reply takes as long as in this general timing, and a reply after news takes so many seconds more or less."""

    def __init__(self, source: Any, agents: Any, more: float, timing: Timing) -> None:
        super().__init__(source, agents, more)
        self._timing = timing

    def seconds(self, state: str, agent: int) -> float:
        made, told = json.loads(state)[1 + agent][0], json.loads(state)[1 + agent][1]
        thinks = self.agents[agent].step(told).thinks
        replies = sum(self.agents[agent].step(told[:n]).thinks for n in range(len(told)))
        return max(0.0, (self._timing.reply(agent, replies) if thinks else 0.0) + (self._more if thinks and self.is_new(state, agent) else 0.0)) + self._timing.tool(agent, made)

    def is_new(self, state: str, agent: int) -> bool:
        told = json.loads(state)[1 + agent][1]
        return bool(told != self._alone[agent][: len(told)])


def still_acts(shifted: OtherGeneralTimes, steps: Any) -> bool:
    """Does the other agent still act after somebody has acted on news?"""
    first = next((n for n, (state, agent) in enumerate(steps) if shifted.is_new(state, agent)), len(steps))
    return any(agent != steps[first][1] for _state, agent in steps[first:])


def count(model: str) -> dict[str, Any]:
    run_order_study.stand_in = check_excess.stand_in
    name, real = PUBLISHED + model, Timing("", 0, REAL)
    found = {"after the first news": 0, "other times": 0, "the other one still acts": 0}
    other_order, for_numbers = dict.fromkeys(OTHER_TIMES, 0), dict.fromkeys(NUMBERS, 0)
    with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()), httpx.Client(base_url="https://rehearsal.invalid/v1", transport=check_excess.stand_in([name])) as client:
        for stage in ("alone", "forecast"):
            sys.argv = ["run_order_study.py", stage, "--out", folder, "--rehearse", "--databases", name, "--study", json.dumps(check_excess.STUDY)]
            run_order_study.main()
        at = Context(Path(folder), Study(**check_excess.STUDY), [name], run_order_study.REHEARSAL, json.loads((Path(folder) / "settings.json").read_text(encoding="utf-8"))["options"], label="count", workers=2)
        at.client, at.limits = client, Limits(float("inf"), 10**7, 0.0, 0.0)
        source = database(name)
        runs, forecast = right_alone(at), at.read("forecast")
        for kind in NUMBERS:
            for draw in draw_from(at, runs, forecast, name, kind, RUNS):
                orders = agents_of(source, at.model, draw.tasks, draw.sets, draw.own)
                alone = orders.requests()
                timed_steps(orders, timing_of(at.study.seed, source, draw.tasks, draw.timing))
                for_numbers[kind] += orders.requests() - alone
        for draw in draw_from(at, runs, forecast, name, "news", RUNS):
            orders, timing = agents_of(source, at.model, draw.tasks, draw.sets, draw.own), timing_of(at.study.seed, source, draw.tasks, draw.timing)
            alone, steps = orders.requests(), timed_steps(orders, timing)
            found["after the first news"] += (before := orders.requests()) - alone
            unchanged = OtherGeneralTimes(source, orders.agents, 0.0, timing)
            assert timed_steps(unchanged, real) == steps  # without a shift it is the same run
            found["the other one still acts"] += still_acts(unchanged, steps)
            for more in OTHER_TIMES:
                its_steps = timed_steps(OtherGeneralTimes(source, orders.agents, more, timing), real)
                other_order[more] += [agent for _state, agent in its_steps] != [agent for _state, agent in steps]
            found["other times"] += orders.requests() - before
    return {
        "requests_after_the_first_news": found["after the first news"], "requests_for_other_times": found["other times"],
        "requests_for_going_on_again": round(AGAIN / RUNS * found["after the first news"]), "runs_in_which_the_other_agent_still_acts_after_a_reply_to_news": found["the other one still acts"],
        "runs_in_another_order": {f"{more:+g}": number for more, number in other_order.items()},
        "requests_per_run_with_another_number": {kind: asked / RUNS for kind, asked in for_numbers.items()},
    }


def main() -> None:
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")
    with ProcessPoolExecutor(2) as pool:
        found = dict(zip(MODELS, pool.map(count, MODELS)))
    both = [one["requests_for_other_times"] + one["requests_for_going_on_again"] for one in found.values()]
    save(OUT, Path(__file__), {"runs": RUNS, "runs_again": AGAIN, "models": found, "both_checks_together": {"lowest": min(both), "median": median(both), "highest": max(both)}})
    print(json.dumps(found, indent=1), both)


if __name__ == "__main__":
    main()

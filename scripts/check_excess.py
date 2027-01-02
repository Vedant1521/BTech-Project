"""Does question L1b (scripts/study_excess.py) find the true excess on WorkBench's own tools? Here the truth is known.

A stand-in repeats the published calls of a real model, whatever it is told. Only the numbers of its own new records are those that it
was told. So every order of every pair of tasks can be played to its end without asking anybody, and the true excess can be counted. The
study does not know this. It counts the orders without news, draws a few hundred of the others, and estimates.

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/check_excess.py study FOLDER MODEL              # the study with the stand-in, about 5 minutes
    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/check_excess.py truth FOLDER MODEL [MODEL ...]  # then the count, about 2 minutes each

The count shares only the tools, the pair judge and the timings with the study. It plays every pair, also those that the study leaves
out, and follows the numbers of new records with its own code. Such agents are made up: the excess says nothing about real ones.
"""
from __future__ import annotations

import copy
import json
import re
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import run_order_study
from measure_search_cost import save
from order_study.databases import PUBLISHED, database
from order_study.practice import chat_reply
from study_after_news import judge_of, timing_of
from study_orders import acts_alone, run_alone

OUT, WORKERS = ROOT / "runs/order-study-sizing/excess-check.json", 6
STUDY = {"by_group": True, "booking_apart": True, "most_requests": 300, "service_minutes": 0, "forecast_timings": 10, "continued_runs": 500}
NEW = re.compile(r"\d{8}")  # what a tool says after it made a new record. Each area of WorkBench counts its own ones
Known = dict[tuple[str, str], str]  # (area, the number alone): the number now


def area(tool: str) -> str:
    return re.split("[._]", tool)[0]


def heard(known: Known, tool: str, alone: str, now: str) -> Known:
    """What an agent knows after this answer."""
    if not (NEW.fullmatch(alone) and NEW.fullmatch(now)):
        return known
    return {**{key: value for key, value in known.items() if key != (area(tool), alone)}, **({(area(tool), alone): now} if alone != now else {})}


def with_numbers(tool: str, arguments: dict[str, Any], known: Known) -> dict[str, Any]:
    return {key: known.get((area(tool), value), value) if key.endswith("_id") and isinstance(value, str) else value for key, value in arguments.items()}


# --- The study, with this stand-in


def stand_in(names: list[str]) -> httpx.MockTransport:
    sources = [database(name) for name in names]
    of = {source.says[task][0]: talk for source in sources for task, talk in source.talks.items()}  # type: ignore[attr-defined]

    def answer(request: httpx.Request) -> httpx.Response:
        body, known = json.loads(request.content), {}  # type: ignore[var-annotated]
        messages = body["messages"]
        talk = of[messages[1]["content"]]
        tools = [call["function"]["name"] for reply in talk.replies for call in reply.get("tool_calls", [])]
        for tool, alone, message in zip(tools, talk.texts, [message for message in messages if message["role"] == "tool"]):
            known = heard(known, tool, alone, message["content"])
        reply = copy.deepcopy(talk.replies[min(len(talk.replies) - 1, sum(message["role"] == "assistant" for message in messages))])
        for call in reply.get("tool_calls", []):
            call["function"]["arguments"] = json.dumps(with_numbers(call["function"]["name"], json.loads(call["function"]["arguments"]), known))
        given = chat_reply(body["model"], [], reply["content"] or "Done.").json()
        given["choices"][0]["message"] = reply
        return httpx.Response(200, json=given)

    return httpx.MockTransport(answer)


def study(folder: Path, model: str) -> None:
    run_order_study.stand_in = stand_in
    for stage in ("alone", "forecast", "continue", "excess"):
        sys.argv = ["run_order_study.py", stage, "--out", str(folder / model), "--rehearse", "--databases", PUBLISHED + model, "--study", json.dumps(STUDY)]
        run_order_study.main()


# --- The truth


class Repeats:
    """Stands in for the model. It is never asked: the runs alone are published."""

    def reply(self, *_request: Any) -> dict[str, Any]:
        raise AssertionError("a published run alone needs no reply")


@lru_cache(None)
def alone(name: str, task: str) -> tuple[Any, bool]:
    source = database(name)
    run = run_alone(source, source.agent(Repeats(), task, 0))  # type: ignore[arg-type]
    return run, source.done(task, run.said, run.calls, run.changed)


@lru_cache(300_000)
def call(name: str, changed: str, tool: str, arguments: str) -> tuple[str, str]:
    """Most calls of a pair come at the same moment in many other pairs, too."""
    reply = database(name).tools.call(json.loads(changed), tool, json.loads(arguments))
    return reply.text, json.dumps(reply.changed)


class Job(NamedTuple):
    database: str
    task: str
    others: tuple[str, ...]
    seed: str
    timings: int
    uses_new_numbers: bool = True


def play(job: Job) -> tuple[Counter[str], set[tuple[str, str]]]:
    """The sums over all pairs with this task: how many there are, and the excess, for all runs and for runs with two agents that are right alone.

    And the pairs in which some overlapping run is worth something else than one of its turns.
    """
    source, sums, differ = database(job.database), Counter[str](), set()
    one, first = alone(job.database, job.task)
    for other_task in job.others:
        (other, second), tasks = alone(job.database, other_task), (job.task, other_task)
        kinds = ["every_run", *(["both_right"] if first and second else [])]
        for kind in kinds:
            sums[f"pairs, {kind}"] += 1
        runs, results = (one, other), {}

        def end(order: tuple[int, ...], runs: Any = runs, results: dict[tuple[int, ...], str] = results) -> str:
            if order not in results:
                changed, made, told, knows = "{}", [0, 0], [{}, {}], [{}, {}]  # type: ignore[var-annotated]
                for agent in order:
                    run, place = runs[agent], made[agent]
                    tool, arguments = run.calls[place]
                    if run.thinks[place]:  # a new reply. All its calls are written before the first answer
                        knows[agent] = told[agent]
                    text, changed = call(job.database, changed, tool, json.dumps(with_numbers(tool, arguments, knows[agent])))
                    told[agent], made[agent] = heard(told[agent], tool, run.texts[place], text) if job.uses_new_numbers else {}, place + 1
                results[order] = source.result(json.loads(changed))
            return results[order]

        turns = end((0,) * len(one.calls) + (1,) * len(other.calls)), end((1,) * len(other.calls) + (0,) * len(one.calls))
        judge = lru_cache(None)(lambda result, tasks=tasks: not judge_of(source, tasks)(result, [], [], {}))  # type: ignore[misc]
        for number in range(job.timings):
            timing = timing_of(job.seed, source, tasks, number)
            overlapping = end(tuple(agent for _moment, agent in sorted((moment, agent) for agent, run in enumerate(runs) for moment in acts_alone(run, agent, timing))))
            if overlapping == turns[0] == turns[1]:
                continue
            wrong = judge(overlapping), judge(turns[0]), judge(turns[1])
            if len(set(wrong)) > 1:
                differ.add(tasks)
            excess = wrong[0] - wrong[1] / 2 - wrong[2] / 2
            for kind in kinds:
                sums[f"excess, {kind}"] += excess / job.timings
    return sums, differ


def truth(name: str, seed: str, timings: int, uses_new_numbers: bool) -> tuple[Counter[str], set[tuple[str, str]]]:
    """Over all pairs, also those that the study leaves out."""
    source, sums, differ = database(name), Counter[str](), set()
    tasks = list(source.tasks)
    jobs = [
        Job(name, task, tuple(others[start : start + 40]), seed, timings, uses_new_numbers)
        for n, task in enumerate(tasks) for others in [[other for other in tasks[n + 1 :] if frozenset((task, other)) not in source.same_job]] for start in range(0, len(others), 40)
    ]
    with ProcessPoolExecutor(WORKERS) as pool:
        for some, pairs in pool.map(play, jobs, chunksize=8):
            sums.update(some)
            differ |= pairs
    return sums, differ


def check(folder: Path, model: str) -> dict[str, Any]:
    name, study, began, found = PUBLISHED + model, json.loads((folder / model / "settings.json").read_text())["study"], time.time(), {}
    (follows, differ), (ignores, _differ) = (truth(name, study["seed"], study["forecast_timings"], uses_new_numbers) for uses_new_numbers in (True, False))
    report = json.loads((folder / model / "excess.json").read_text())
    summary, looked_at = report["summary"][name], {tuple(row["tasks"]) for row in report["pairs"]}
    found["pairs in which a run differs"] = {"pairs": len(differ), "left_out_by_the_study": len(differ - looked_at)}
    for kind in ("every_run", "both_right"):
        said, true = summary[kind]["excess"], follows[f"excess, {kind}"] / follows[f"pairs, {kind}"]
        low, high = said["interval_95_for_these_tasks"]
        found[kind] = {
            "pairs": follows[f"pairs, {kind}"], "pairs_of_the_study": summary[kind]["pairs"], "true_in_100,000": round(1e5 * true, 2), "estimate": round(1e5 * said["value"], 2),
            "interval_95_for_these_tasks": [round(1e5 * low, 2), round(1e5 * high, 2)], "holds_the_truth": low <= true <= high,
            "if_agents_ignore_the_new_number": round(1e5 * ignores[f"excess, {kind}"] / ignores[f"pairs, {kind}"], 2),  # the study assumes A6 and cannot see this
        }
    print(model, f"{time.time() - began:.0f} s", json.dumps(found), flush=True)
    return found


def main() -> None:
    what, folder, models = sys.argv[1], Path(sys.argv[2]), sys.argv[3:]
    if what == "study":
        for model in models:
            study(folder, model)
    else:
        save(OUT, Path(__file__), {"models": {model: check(folder, model) for model in models}})


if __name__ == "__main__":
    main()

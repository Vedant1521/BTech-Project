"""Two live agents at once on WorkBench's own tools, in every order (docs/live-pilot-protocol.md).

First the model does every task alone. With --pairs it also gets pairs of the tasks it can do.
A rehearsal uses a stand-in model that makes the calls of the reference answers, and sends nothing:

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/run_live_pilot.py --rehearse --pairs --out runs/live-pilot/rehearsal

A live run takes the same flags as scripts/run_k1.py, and needs --probe first. Run the same command
again to continue after a limit or a failure. Stored replies are not asked for twice. Every number
in the report is worked out again from the stored replies.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import sys
from collections import Counter
from collections.abc import Callable, Iterable
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, wait
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from statistics import mean
from typing import Any, NamedTuple

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from live_agents.k1 import Limits, NotRecorded, ProviderError, ReplyLog, SpendingLimit, reply_tokens
from live_agents.task_agent import OneReplyPerSet, Step, TaskAgent
from measure_original_tasks import LOOKS_FIRST, ONE_AT_A_TIME, TIMED_RUNS, WORKERS, EveryOrder, agents_of
from measure_original_tasks import alone as scripted_alone
from measure_search_cost import save
from run_k1 import REPLY_TIMEOUT_S, add_provider_flags, check_settings, live_provider
from workflow_specs.original_tools import Call, Changed, Reply
from workflow_specs.original_workbench import WorkBenchTools, workbench

PROTOCOL = ROOT / "docs" / "live-pilot-protocol.md"
RECORD = ROOT / "runs" / "original-tasks" / "workbench.json"
SEED = 20261225
SETS = 3
ENOUGH_SETS = 2  # a model can do a task if it does it alone in so many sets
MOST_REQUESTS = 100  # for one pair in one reply set
MOST_CHANGES = 3  # in the reference answer of a task
BOOKING_PAIRS, CONTROLS = 6, 2
CRM, PROJECT = "customer_relationship_manager", "project_management"
AREAS = [("calendar", "calendar"), ("calendar", "multi_domain"), (CRM, CRM), (CRM, CRM), ("email", "email"), *[(PROJECT, PROJECT)] * 3]
BOOK, BOOK_ALL_SHOWN, RISKY, MILD, APART = "book", "book, all meetings shown", "risky", "mild", "share no table"
ALL_MEETINGS = 50
Job = tuple[str, str, str]  # group, task, task


class Unfinished(RuntimeError):
    """The search needs more requests than one pair may use."""


# --- Tasks and pairs


@lru_cache(maxsize=None)
def drawn() -> dict[str, list[Any]]:
    """The tasks, drawn once with a fixed seed from what the scripted agents can do. The protocol lists them."""
    source, rng = workbench(), random.Random(SEED)
    found = json.loads(RECORD.read_text())["domains"][LOOKS_FIRST]["pairs_that_meet"]

    booking: dict[str, set[str]] = {}
    for pair in found:
        for task in pair["tasks"] if pair.get("double_booking") else []:
            booking.setdefault(source.kinds[task], set()).add(task)
    book = [rng.choice(sorted(booking[kind])) for kind in sorted(booking)]

    small = [p for p in found if not p.get("double_booking") and all(1 <= len(source.tasks[t]) <= MOST_CHANGES for t in p["tasks"])]
    used, seen = set(book), set()

    def kinds(pair: dict[str, Any]) -> tuple[str, ...]:
        return tuple(sorted(source.kinds[task] for task in pair["tasks"]))

    def draw(fits: Callable[[dict[str, Any]], bool]) -> list[str]:
        """A kind of pair that was not drawn before, and then one pair of it. No task is used twice."""
        left = [p for p in small if fits(p) and kinds(p) not in seen and not used & set(p["tasks"])]
        kind = rng.choice(sorted({kinds(p) for p in left}))
        pair = rng.choice([p for p in left if kinds(p) == kind])
        seen.add(kind)
        used.update(pair["tasks"])
        return pair["tasks"]

    def area(pair: dict[str, Any]) -> tuple[str, ...]:
        return tuple(sorted(task.rsplit("-", 1)[0] for task in pair["tasks"]))

    return {
        BOOK: book,
        RISKY: [draw(lambda p, a=a: bool(p["results_never_in_turn"]) and area(p) == a) for a in AREAS],
        MILD: [draw(lambda p, c=changes: not p["results_never_in_turn"] and (p["results"] > 1) == c) for changes in (True, False)],
    }


def all_tasks() -> list[str]:
    return [*drawn()[BOOK], *(task for group in (RISKY, MILD) for pair in drawn()[group] for task in pair)]


def pairs_for(able: Iterable[str]) -> list[Job]:
    """The pairs of tasks that the model can do."""
    able = [task for task in all_tasks() if task in set(able)]
    book = [task for task in able if task in drawn()[BOOK]]
    ring = [(book[n], book[(n + 1) % len(book)]) for n in range(len(book) if len(book) > 2 else len(book) - 1)][:BOOKING_PAIRS]
    alone = {task: scripted_alone(LOOKS_FIRST, task) for task in able}
    apart = [(a, b) for a, b in combinations(able, 2) if not share_a_written_table(alone[a], alone[b])]
    return [
        *((BOOK, *pair) for pair in ring),
        *((BOOK_ALL_SHOWN, *pair) for pair in ring),
        *((group, *pair) for group in (RISKY, MILD) for pair in drawn()[group] if set(pair) <= set(able)),
        *((APART, *pair) for pair in random.Random(SEED).sample(apart, min(CONTROLS, len(apart)))),
    ]


def share_a_written_table(one: dict[str, Any], other: dict[str, Any]) -> bool:
    reads, writes = "reads", "writes"
    return bool(set(one[writes]) & {*other[reads], *other[writes]} or set(other[writes]) & set(one[reads]))


# --- Runs


def tools_for(group: str) -> WorkBenchTools:
    return workbench(ALL_MEETINGS) if group == BOOK_ALL_SHOWN else workbench()


def agent(model: OneReplyPerSet, source: WorkBenchTools, task: str, reply_set: int) -> TaskAgent:
    label = {"workflow": f"WorkBench, {source.meetings_found} meetings found", "agent": task}
    return TaskAgent(model, reply_set, label, source.policy_without_questions, source.texts[task], source.schemas())


def run_alone(source: WorkBenchTools, worker: TaskAgent) -> tuple[list[Reply], Changed, Step]:
    replies: list[Reply] = []
    changed: Changed = {}
    while (step := worker.step([reply.text for reply in replies])).call:
        with ONE_AT_A_TIME:
            replies.append(source.call(changed, *step.call))
        changed = replies[-1].changed
    return replies, changed, step


class LiveOrders(EveryOrder):
    """Live agents in every order, with the replies of one set. What an agent knows is the tool replies it has had."""

    most_requests = MOST_REQUESTS

    def __init__(self, source: WorkBenchTools, *agents: TaskAgent) -> None:
        self.agents = agents
        super().__init__(source, *([] for _agent in agents))

    def next_call(self, agent: int, known: list[str]) -> Call | None:
        if self.requests() > self.most_requests:
            raise Unfinished(f"more than {self.most_requests} requests")
        return self.agents[agent].step(known).call

    def after(self, agent: int, known: list[str], text: str) -> list[str]:
        return [*known, text]

    def thinks(self, agent: int, known: list[str]) -> bool:
        return self.agents[agent].step(known).thinks

    def result(self, changed: Changed) -> str:
        return self.source.graded(changed, wording=False)

    def requests(self) -> int:
        return sum(len(agent.asked) for agent in self.agents)


def search(model: OneReplyPerSet, job: Job, reply_set: int) -> LiveOrders:
    group, *tasks = job
    return LiveOrders(tools_for(group), *(agent(model, tools_for(group), task, reply_set) for task in tasks))


def collect(work: Callable[[Any], Any], jobs: list[Any], parallel: int, log: ReplyLog) -> None:
    """Ask the model for every reply that the jobs need."""

    def one(job: Any) -> str:
        try:
            work(job)
        except (SpendingLimit, ProviderError, Unfinished) as reason:
            return str(reason)
        return ""

    with ThreadPoolExecutor(parallel) as pool:
        waiting = [pool.submit(one, job) for job in jobs]
        running = set(waiting)
        while running:
            _done, running = wait(running, timeout=20)
            print(f"{len(log.replies)} replies, {log.attempts} attempts, {len(running)} of {len(jobs)} jobs left", flush=True)
    for reason, count in Counter(job.result() for job in waiting).items():
        if reason:
            print(f"{count} jobs stopped: {reason}")


# --- Report


class Stored(NamedTuple):
    log: Path
    model: str
    options: str
    attempts: int  # so that a longer log is read again


@lru_cache(maxsize=1)
def replay(stored: Stored) -> OneReplyPerSet:
    return OneReplyPerSet(ReplyLog(stored.log), stored.model, json.loads(stored.options))


def report_alone(job: tuple[Stored, str, int]) -> dict[str, Any]:
    stored, task, reply_set = job
    source, worker = workbench(), agent(replay(stored), workbench(), task, reply_set)
    try:
        replies, changed, step = run_alone(source, worker)
    except NotRecorded:
        return {"done": False, "note": "unfinished", "reads": [], "writes": []}
    reference = source.run(source.tasks[task])[1]
    return {
        "done": source.graded(changed) == source.graded(reference),
        "note": step.note,
        "replies": step.replies,
        "calls": len(replies),
        "refused": sum(reply.refused for reply in replies),
        "faulty_calls": sum(bool(worker.read(call)["fault"]) for entry in worker.asked.values() for call in entry["message"].get("tool_calls") or []),
        "reads": sorted(set().union(*(reply.reads for reply in replies))),
        "writes": sorted(set().union(*(reply.writes for reply in replies))),
    }


def right_results(job: Job) -> set[str]:
    """The records that the benchmark's own answer programs give when the two tasks are done one after the other."""
    group, a, b = job
    source, scripts = agents_of(LOOKS_FIRST)
    orders = EveryOrder(source, scripts[a], scripts[b])
    return {source.graded(orders.changed(orders.run_in_turn(turns)), wording=False) for turns in ((0, 1), (1, 0))}


def report_pair(job: tuple[Stored, Job, int]) -> dict[str, Any]:
    stored, pair, reply_set = job
    try:
        orders = search(replay(stored), pair, reply_set)
    except (NotRecorded, Unfinished) as reason:
        return {"unfinished": "a reply is missing" if isinstance(reason, NotRecorded) else str(reason)}
    source, right, rng = tools_for(pair[0]), right_results(pair), random.Random(f"{SEED}/{pair}/{reply_set}")
    runs = Counter(orders.timed_run(rng) for _ in range(TIMED_RUNS))
    records = {result: orders.changed(state) for state, result in orders.ends.items()}
    label = {result: hashlib.sha256(result.encode()).hexdigest()[:12] for result in records}
    return {
        "requests": orders.requests(),
        "notes": dict(Counter(step.note for agent in orders.agents for step in agent.steps.values() if step.note)),
        "some_reply_differs": any(len(texts) > 1 for texts in orders.replies.values()),
        "in_turn": [label[orders.ends[orders.run_in_turn(turns)]] for turns in ((0, 1), (1, 0))],
        "ends": {
            label[result]: {
                "percent": round(100 * (runs[result, False] + runs[result, True]) / TIMED_RUNS, 1),
                "percent_and_no_tool_refused": round(100 * runs[result, False] / TIMED_RUNS, 1),
                "right": result in right,
                "double_bookings": source.double_bookings(changed),
            }
            for result, changed in records.items()
        },
    }


def together(sets: list[dict[str, Any]]) -> dict[str, Any]:
    """What the reply sets of one pair say together. Percentages are of runs in which both agents start at once."""
    if any("unfinished" in s for s in sets):
        return {"unfinished": sum("unfinished" in s for s in sets)}

    def percent(counts: Callable[[dict[str, Any], str], bool], field: str = "percent") -> float:
        return round(mean(sum(end[field] for result, end in s["ends"].items() if counts(s, result)) for s in sets), 1)

    def odd(s: dict[str, Any], result: str) -> bool:
        return result not in s["in_turn"]

    def books_twice(s: dict[str, Any], result: str) -> bool:
        """More overlapping meetings than after taking turns in either order."""
        return s["ends"][result]["double_bookings"] > max(s["ends"][r]["double_bookings"] for r in s["in_turn"])

    any_turn = {result for s in sets for result in s["in_turn"]}
    turns = [[s["ends"][s["in_turn"][order]] for s in sets] for order in (0, 1)]
    return {
        "sets_with_a_result_never_in_turn": sum(any(odd(s, r) for r in s["ends"]) for s in sets),
        "sets_that_book_twice_only_by_overlap": sum(any(books_twice(s, r) for r in s["ends"]) for s in sets),
        "percent_never_in_turn": percent(odd),
        "percent_never_in_turn_and_no_tool_refused": percent(odd, "percent_and_no_tool_refused"),
        "percent_never_in_turn_in_any_set": percent(lambda _s, result: result not in any_turn),
        "percent_books_twice_only_by_overlap": percent(books_twice),
        "percent_right": percent(lambda s, result: s["ends"][result]["right"]),
        "percent_right_in_turn": [round(100 * mean(end["right"] for end in ends), 1) for ends in turns],
        "turn_taking_runs_that_book_twice": f"{sum(end['double_bookings'] > 0 for ends in turns for end in ends)} of {2 * len(sets)}",
        "percent_same_result_between_sets_in_turn": round(100 * mean(
            one["in_turn"][order] == other["in_turn"][order] for one, other in combinations(sets, 2) for order in (0, 1)), 1),
        "requests": round(mean(s["requests"] for s in sets), 1),
    }


def able_tasks(alone: dict[str, list[dict[str, Any]]]) -> list[str]:
    return [task for task, runs in alone.items() if sum(run["done"] for run in runs) >= ENOUGH_SETS]


def summary(alone: dict[str, list[dict[str, Any]]], pairs: list[dict[str, Any]], replies: ReplyLog) -> dict[str, Any]:
    runs = [run for sets in alone.values() for run in sets]
    first: dict[tuple[str, str], list[str]] = {}
    for entry in replies.replies.values():
        if entry["position"] == 0:
            first.setdefault((entry["agent"], entry["workflow"]), []).append(json.dumps(entry["message"], sort_keys=True))
    found = {
        "tasks_the_model_can_do": f"{len(able_tasks(alone))} of {len(alone)}",
        "runs_done": f"{sum(run['done'] for run in runs)} of {len(runs)}",
        "notes": dict(Counter(run["note"] for run in runs if run["note"])),
        "first_requests": len(first),
        "first_requests_with_the_same_reply_in_every_set": sum(len(texts) > 1 and len(set(texts)) == 1 for texts in first.values()),
    }
    for group in dict.fromkeys(pair["group"] for pair in pairs):
        rows = [pair["together"] for pair in pairs if pair["group"] == group]
        finished = [row for row in rows if "unfinished" not in row]
        found[group] = {"pairs": len(rows), "unfinished": len(rows) - len(finished)}
        for name in (name for name, value in (finished or [{}])[0].items() if isinstance(value, (int, float))):
            found[group][name] = round(mean(row[name] for row in finished), 1)
        if finished:
            found[group]["percent_right_in_the_worse_turn"] = round(mean(min(row["percent_right_in_turn"]) for row in finished), 1)
    return found


# --- Main program


def rehearsal_provider() -> httpx.MockTransport:
    """A stand-in model that knows the reference answers. It makes all calls in one reply, or one per reply."""
    source = workbench()
    answers = {source.texts[task]: source.tasks[task] for task in all_tasks()}

    def answer(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        task = body["messages"][1]["content"]
        left = answers[task][sum(message["role"] == "tool" for message in body["messages"]):]
        message: dict[str, Any] = {"role": "assistant", "content": None if left else "Done."}
        if left:
            message["tool_calls"] = [
                {"id": os.urandom(4).hex(), "type": "function", "function": {"name": name, "arguments": json.dumps(arguments)}}
                for name, arguments in (left if len(task) % 2 else left[:1])
            ]
        usage = {"prompt_tokens": len(request.content) // 4, "completion_tokens": len(json.dumps(message)) // 4}
        return httpx.Response(200, json={"model": body["model"], "choices": [{"message": message, "finish_reason": "stop"}], "usage": usage})

    return httpx.MockTransport(answer)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True)
    add_provider_flags(parser)
    parser.add_argument("--pairs", action="store_true", help="also run pairs of the tasks that the model can do")
    parser.add_argument("--parallel", type=int, default=6, help="requests to send at once")
    args = parser.parse_args()
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")

    rules = PROTOCOL.read_text(encoding="utf-8").split("\n## Result")[0]
    if args.rehearse:
        name, base_url, headers = "scripted-rehearsal", "https://rehearsal.invalid/v1", {}
        limits = Limits(float("inf"), 100_000, 0.0, 0.0)
    else:
        name, base_url = args.model, args.base_url
        if f"**Model: {name}** with **Settings: `{json.dumps(args.options, sort_keys=True)}`**" not in rules:
            raise SystemExit(f"{PROTOCOL.relative_to(ROOT)} does not name this model with these settings")
        headers, limits = live_provider(args, PROTOCOL)
    check_settings(args.out, {
        "model": name, "base_url": base_url, "options": args.options, "tasks": drawn(),
        "protocol_sha256": hashlib.sha256(rules.encode()).hexdigest(),
    })

    log, transport = args.out / "replies.jsonl", rehearsal_provider() if args.rehearse else None
    tools_for(BOOK_ALL_SHOWN)  # both versions are ready before the threads start
    with (
        httpx.Client(base_url=base_url, headers=headers, timeout=REPLY_TIMEOUT_S, transport=transport) as client,
        ProcessPoolExecutor(WORKERS) as pool,
    ):
        model = OneReplyPerSet(ReplyLog(log), name, args.options, client=client, limits=limits)
        jobs: list[Any] = [(task, reply_set) for reply_set in range(SETS) for task in all_tasks()]
        collect(lambda job: run_alone(workbench(), agent(model, workbench(), *job)), jobs, args.parallel, model.log)
        stored = Stored(log, name, json.dumps(args.options), model.log.attempts)
        alone: dict[str, list[dict[str, Any]]] = {task: [] for task in all_tasks()}
        for (task, _set), run in zip(jobs, pool.map(report_alone, [(stored, *job) for job in jobs])):
            alone[task].append(run)

        pairs: list[dict[str, Any]] = []
        if args.pairs:
            chosen = pairs_for(able_tasks(alone))
            jobs = [(pair, reply_set) for reply_set in range(SETS) for pair in chosen]
            collect(lambda job: search(model, *job), jobs, args.parallel, model.log)
            stored = stored._replace(attempts=model.log.attempts)
            found = dict(zip(map(str, jobs), pool.map(report_pair, [(stored, *job) for job in jobs])))
            for pair in chosen:
                group, a, b = pair
                sets = [found[str((pair, reply_set))] for reply_set in range(SETS)]
                for number, (s, one, other) in enumerate(zip(sets, alone[a], alone[b])):
                    if group != BOOK_ALL_SHOWN and "ends" in s and not share_a_written_table(one, other) and (len(s["ends"]) > 1 or s["some_reply_differs"]):
                        raise SystemExit(f"Order matters for {pair} in set {number}, although neither agent uses a table that the other writes")
                pairs.append({"group": group, "tasks": [a, b], "together": together(sets), "sets": sets})

    replies = ReplyLog(log)
    usages = [entry["usage"] for entry in replies.replies.values()]
    result = summary(alone, pairs, replies)
    save(args.out / "report.json", Path(__file__), {
        "label": "rehearsal with scripted agents" if args.rehearse else "live pilot, not part of the study's data",
        "model_answering": sorted({entry["model"] for entry in replies.replies.values()}),
        "summary": result, "alone": alone, "pairs": pairs,
        "replies": len(replies.replies), "attempts": replies.attempts,
        "tokens": {"prompt": sum(u.get("prompt_tokens", 0) for u in usages), "reply": sum(map(reply_tokens, usages))},
        "log_sha256": hashlib.sha256(log.read_bytes()).hexdigest(),
    })
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()

"""Two live agents on WorkBench's own tools, which now refuse outdated changes (docs/live-checks-protocol.md).

The pairs and the first replies are those of a finished live pilot. Every pair runs without checks, with two
checks and with a broader version. All three are the same until a check refuses something, so only what
follows a refusal needs new requests. A rehearsal uses a stand-in model and sends nothing:

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/run_live_checks.py --rehearse --out runs/live-checks/rehearsal

A live run takes --pilot and the flags of scripts/run_live_pilot.py, and needs --probe first. Run the same
command again to continue after a limit or a failure. Every number in the report is worked out again from the
stored replies.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import sys
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from statistics import mean
from typing import Any, NamedTuple

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from live_agents.k1 import Limits, NotRecorded, ReplyLog, reply_tokens
from live_agents.task_agent import OneReplyPerSet, TaskAgent
from measure_original_tasks import TIMED_RUNS, WORKERS, _call
from measure_search_cost import save
from report_shown_changes import stored_run
from run_k1 import REPLY_TIMEOUT_S, add_provider_flags, check_settings, live_provider
from run_live_pilot import (
    BOOK, BOOK_ALL_SHOWN, RISKY, SEED, SETS, Job, LiveOrders, Unfinished, agent, all_tasks, collect, pairs_for, right_results, search, tools_for,
)
from workflow_specs.original_tools import Call
from workflow_specs.original_workbench import WorkBenchTools, workbench
from workflow_specs.write_checks import ANY_CALENDAR, CALENDAR, RECORD, REFUSALS, Knowledge, effect, learn, refused_by

PROTOCOL = ROOT / "docs" / "live-checks-protocol.md"
NO_CHECK, TWO, BROADER = "no check", "two checks", "broader"
CHECKS = {TWO: (RECORD, CALENDAR), BROADER: (RECORD, ANY_CALENDAR)}
SETTINGS = (NO_CHECK, *CHECKS)
WORKS, DOES_NOT_WORK = 50, 25  # percent of the damage that is gone
RECOVERS, DOES_NOT_RECOVER = 75, 50  # percent of the refused runs that end like taking turns
NEXT = ("the same again", "something else", "nothing")  # what a refused agent changes next
EXAMPLE = {"calendar-87", "multi_domain-178"}  # the pair that gave us the idea for the broader check


class CheckedLiveOrders(LiveOrders):
    """The tools remember what they have shown to each agent and refuse some changes. A state holds that memory too."""

    most_requests = 300
    nothing_changed = json.dumps([{}, [[], []], [[], []]])

    def __init__(self, source: WorkBenchTools, checks: tuple[str, ...], *agents: TaskAgent) -> None:
        self.checks = checks
        super().__init__(source, *agents)

    def act(self, agent: int, changed: str, call: Call) -> tuple[str, str, str, bool | str]:
        records, *memory = json.loads(changed)
        known = tuple(Knowledge(*(frozenset(map(tuple, some)) for some in one)) for one in memory)
        text, told, after, refused = _call(self.source, json.dumps(records, sort_keys=True), json.dumps(call))
        meaning = effect(records, json.loads(after), call, text)
        if check := refused_by(self.checks, meaning, known[agent]):
            return REFUSALS[check], REFUSALS[check], changed, check  # as if the call had never been made
        known = learn(known, agent, meaning)
        return text, told, json.dumps([json.loads(after), *([sorted(some) for some in one] for one in known)], sort_keys=True), refused

    @staticmethod
    def changed(state: str) -> dict[str, Any]:
        return json.loads(json.loads(state)[0])[0]


def every_order(model: OneReplyPerSet, setting: str, pair: Job, reply_set: int) -> LiveOrders:
    if setting == NO_CHECK:
        return search(model, pair, reply_set)
    group, *tasks = pair
    return CheckedLiveOrders(tools_for(group), CHECKS[setting], *(agent(model, tools_for(group), task, reply_set) for task in tasks))


# --- Replies


class ContinuedLog(ReplyLog):
    """New replies go into this log. Those of an earlier run are used too, but stay where they are."""

    def __init__(self, path: Path, earlier: Path | None) -> None:
        super().__init__(path)
        self.earlier = ReplyLog(earlier).replies if earlier else {}
        self.new = len(self.replies)
        self.replies = {**self.earlier, **self.replies}
        names = {entry["model"] for entry in self.replies.values()}
        if len(names) > 1:
            raise ValueError(f"The replies come from different models: {', '.join(sorted(names))}")
        self.model = min(names, default="")


class Stored(NamedTuple):
    log: Path
    earlier: Path | None
    model: str
    options: str
    attempts: int  # so that a longer log is read again


@lru_cache(maxsize=1)
def replay(stored: Stored) -> OneReplyPerSet:
    return OneReplyPerSet(ContinuedLog(stored.log, stored.earlier), stored.model, json.loads(stored.options))


# --- Report


def last_state(orders: LiveOrders, steps: list[tuple[str, int]]) -> str:
    return orders.moves[steps[-1][0]][steps[-1][1]].after if steps else orders.start


def replies_used(orders: LiveOrders, state: str) -> int:
    """How often the model answered in a run that ends here."""
    return sum(worker.step(told).replies for worker, (_made, told) in zip(orders.agents, json.loads(state)[1:]))


def next_change(orders: LiveOrders, steps: list[tuple[str, int]]) -> str:
    """What the first agent that a check refuses changes next, once it has read the refusal."""
    refused = next((step for step in steps if orders.moves[step[0]][step[1]].refused in REFUSALS), None)
    if not refused:
        return ""
    state, who = refused
    worker, before, told = orders.agents[who], json.loads(state)[1 + who][1], json.loads(last_state(orders, steps))[1 + who][1]
    old = worker.step(before)
    for done in range(len(before) + 1, len(told)):
        new = worker.step(told[:done])
        if new.replies > old.replies and new.call[0] in orders.source.changing:
            return "the same again" if new.call == old.call else "something else"
    return "nothing"


def reactions(orders: LiveOrders) -> Counter[str]:
    """What the model does in its first reply after a refusal, over every conversation with one.

    A change in this reply was decided before the model could see anything new, even if it also looks again.
    """
    found: Counter[str] = Counter()
    for worker in orders.agents:
        for key, news in worker.news.items():
            if set(news) & set(REFUSALS.values()):
                calls = [worker.read(call)["name"] for call in worker.asked[key]["message"].get("tool_calls") or []]
                found["stops" if not calls else "changes something" if any(name in orders.source.changing for name in calls) else "looks again"] += 1
    return found


def compare(plain: LiveOrders, orders: LiveOrders, right: set[str], seed: str) -> dict[str, Any]:
    """The pilot's timed runs without checks, and the same runs in this setting. Both take the same random times until they differ."""
    rng, runs, more = random.Random(seed), Counter(), 0
    label = {result: hashlib.sha256(result.encode()).hexdigest()[:12] for result in orders.ends.values()}
    for _ in range(TIMED_RUNS):
        times = random.Random()
        times.setstate(rng.getstate())
        before, steps = plain.timed_steps(rng), orders.timed_steps(times)
        change = next_change(orders, steps)
        first, last = last_state(plain, before), last_state(orders, steps)
        runs[plain.ends[first] not in plain.in_turn, change, label[orders.ends[last]]] += 1
        more += replies_used(orders, last) - replies_used(plain, first) if change else 0
    in_turn = [orders.run_in_turn(turns) for turns in ((0, 1), (1, 0))]
    return {
        "requests": orders.requests(),
        "notes": dict(Counter(step.note for worker in orders.agents for step in worker.steps.values() if step.note)),
        "in_turn": [label[orders.ends[state]] for state in in_turn],
        "in_turn_as_without_checks": orders.in_turn == plain.in_turn,
        "ends": {
            label[result]: {"right": result in right, "double_bookings": orders.source.double_bookings(orders.changed(state))}
            for state, result in orders.ends.items()
        },
        "runs": [
            {"damaged_without_checks": damaged, "refused": bool(change), "next_change": change, "end": end, "runs": count}
            for (damaged, change, end), count in sorted(runs.items())
        ],
        "more_replies_in_refused_runs": more,
        "first_reply_after_a_refusal": dict(sorted(reactions(orders).items())),
    }


def report_one(job: tuple[Stored, Job, int]) -> dict[str, dict[str, Any]]:
    stored, pair, reply_set = job
    model, right, found = replay(stored), right_results(pair), {}
    plain = search(model, pair, reply_set)  # complete, because only the pairs that the pilot finished are used
    for setting in SETTINGS:
        try:
            orders = plain if setting == NO_CHECK else every_order(model, setting, pair, reply_set)
        except (NotRecorded, Unfinished) as reason:
            found[setting] = {"unfinished": "a reply is missing" if isinstance(reason, NotRecorded) else str(reason)}
            continue
        found[setting] = compare(plain, orders, right, f"{SEED}/{pair}/{reply_set}")
        found[setting]["new_requests"] = sum(key not in model.log.earlier for worker in orders.agents for key in worker.asked)
    return found


def together(sets: list[dict[str, Any]]) -> dict[str, Any]:
    """What the reply sets of one pair say together in one setting. Percentages are of timed runs."""
    if any("unfinished" in s for s in sets):
        return {"unfinished": sum("unfinished" in s for s in sets)}
    rows = [{**row, **s["ends"][row["end"]], "like_turns": row["end"] in s["in_turn"]} for s in sets for row in s["runs"]]
    any_turn = {end for s in sets for end in s["in_turn"]}

    def share(counts: Callable[[dict[str, Any]], bool], of: Callable[[dict[str, Any]], bool] = lambda row: True) -> float | None:
        total = sum(row["runs"] for row in rows if of(row))
        return 100 * sum(row["runs"] for row in rows if of(row) and counts(row)) / total if total else None

    def refused(row: dict[str, Any]) -> bool:
        return row["refused"]

    before, after = share(lambda row: row["damaged_without_checks"]), share(lambda row: not row["like_turns"])
    return {
        "percent_damaged_without_checks": before,
        "percent_damaged": after,
        "percent_of_the_damage_removed": 100 * (1 - after / before) if before else None,
        "percent_refused": share(refused),
        "percent_of_refused_runs_like_turns": share(lambda row: row["like_turns"], refused),
        "percent_of_refused_runs_like_turns_if_damaged_without_checks": share(lambda row: row["like_turns"], lambda row: row["refused"] and row["damaged_without_checks"]),
        "percent_of_refused_runs_like_turns_if_refused_needlessly": share(lambda row: row["like_turns"], lambda row: row["refused"] and not row["damaged_without_checks"]),
        "percent_of_refused_runs_like_turns_in_any_set": share(lambda row: row["end"] in any_turn, refused),
        "percent_of_refused_runs_right": share(lambda row: row["right"], refused),
        "percent_with_a_double_booking": share(lambda row: row["double_bookings"] > 0),
        **{f"percent_of_refused_runs_then_{change.replace(' ', '_')}": share(lambda row, change=change: row["next_change"] == change, refused) for change in NEXT},
        "more_replies_per_refused_run": sum(s["more_replies_in_refused_runs"] for s in sets) / (sum(row["runs"] for row in rows if row["refused"]) or 1),
        "first_reply_after_a_refusal": dict(sum((Counter(s["first_reply_after_a_refusal"]) for s in sets), Counter())),
        "no_order_ends_in_damage": all(set(s["ends"]) <= set(s["in_turn"]) for s in sets),
        "new_requests": sum(s["new_requests"] for s in sets),
    }


def verdict(percent: float | None, yes: float, no: float) -> str:
    return "nothing to judge" if percent is None else "yes" if percent >= yes else "no" if percent <= no else "cannot tell"


def average(rows: list[dict[str, Any]], field: str) -> float | None:
    """Over the pairs that have such runs."""
    values = [row[field] for row in rows if row[field] is not None]
    return mean(values) if values else None


def summary(pairs: list[dict[str, Any]]) -> dict[str, Any]:
    """The averages over pairs, and the three statements of the protocol for each setting with checks."""
    found: dict[str, Any] = {}
    numbers = [name for name, value in next((p["together"][NO_CHECK] for p in pairs if "unfinished" not in p["together"][NO_CHECK]), {}).items() if name.startswith(("percent", "more"))]
    for setting in SETTINGS:
        rows = {group: [p["together"][setting] for p in pairs if p["group"] == group and "unfinished" not in p["together"][setting]] for group in dict.fromkeys(p["group"] for p in pairs)}
        found[setting] = {
            group: {
                "pairs": len(some), "pairs_with_damage_without_checks": sum(bool(row["percent_damaged_without_checks"]) for row in some),
                "pairs_where_no_order_ends_in_damage": sum(row["no_order_ends_in_damage"] for row in some),
                **{name: average(some, name) for name in numbers},
            }
            for group, some in rows.items()
        }
        if setting == NO_CHECK:
            continue
        judged = [row for group, some in rows.items() if group != BOOK for row in some]
        removed = {group: average(rows.get(group, []), "percent_of_the_damage_removed") for group in (RISKY, BOOK_ALL_SHOWN)}
        recovered = average(judged, "percent_of_refused_runs_like_turns")
        found[setting]["statements"] = {
            "the checks work": {group: verdict(percent, WORKS, DOES_NOT_WORK) for group, percent in removed.items()},
            "agents recover": {"percent": recovered, "verdict": verdict(recovered, RECOVERS, DOES_NOT_RECOVER)},
            "first_reply_after_a_refusal": dict(sum((Counter(row["first_reply_after_a_refusal"]) for some in rows.values() for row in some), Counter())),
        }
    left = next(({s: p["together"][s].get("percent_damaged") for s in CHECKS} for p in pairs if set(p["tasks"]) == EXAMPLE), {})
    if None not in left.values() and left:
        found["the broader check helps, one example"] = {
            "percent_damaged": left, "verdict": "nothing to judge" if not left[TWO] else "yes" if left[BROADER] <= left[TWO] / 2 else "no",
        }
    return found


# --- Main program


def rehearsal_provider() -> httpx.MockTransport:
    """A stand-in model that looks before each change of the reference answer, and again after a refusal."""
    source = workbench()
    answers = {source.texts[task]: source.tasks[task] for task in all_tasks()}
    names = source.table({}, "crm_data").set_index("customer_id")["customer_name"]
    tomorrow = ("calendar_search_events", {"time_min": "2023-12-01 00:00:00", "time_max": "2023-12-01 23:59:59"})

    def looks(call: Call) -> list[Call]:
        name, arguments = call
        if name.startswith("calendar"):
            return [tomorrow] + [("calendar_get_event_information_by_id", {"event_id": arguments[key], "field": "event_start"}) for key in arguments if key == "event_id"]
        if "customer_id" in arguments:
            return [("customer_relationship_manager_search_customers", {"customer_name": names[arguments["customer_id"]]})]
        one = {"task_id": ("project_management_get_task_information_by_id", "list_name"), "email_id": ("email_get_email_information_by_id", "subject")}
        return [(tool, {key: arguments[key], "field": field}) for key, (tool, field) in one.items() if key in arguments]

    def answer(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        left = [step for call in answers[body["messages"][1]["content"]] for step in (*looks(call), call)]
        for message in body["messages"]:
            if message["role"] == "tool":
                call = left.pop(0)
                left[:0] = [*looks(call), call] if message["content"] in REFUSALS.values() else []
        said: dict[str, Any] = {"role": "assistant", "content": None if left else "Done."}
        if left:
            said["tool_calls"] = [{"id": "x", "type": "function", "function": {"name": left[0][0], "arguments": json.dumps(left[0][1])}}]
        usage = {"prompt_tokens": len(request.content) // 4, "completion_tokens": len(json.dumps(said)) // 4}
        return httpx.Response(200, json={"model": body["model"], "choices": [{"message": said, "finish_reason": "stop"}], "usage": usage})

    return httpx.MockTransport(answer)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pilot", type=Path, help="folder of the finished live pilot run whose pairs and replies are used")
    add_provider_flags(parser)
    parser.add_argument("--parallel", type=int, default=6, help="requests to send at once")
    args = parser.parse_args()
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")
    args.out = args.out.resolve()  # loading a benchmark changes the working directory for a moment
    args.pilot = args.pilot and args.pilot.resolve()

    if args.rehearse:
        name, base_url, headers, earlier = "scripted-rehearsal", "https://rehearsal.invalid/v1", {}, None
        limits, pairs = Limits(float("inf"), 100_000, 0.0, 0.0), pairs_for(all_tasks())
    else:
        if not args.pilot:
            raise SystemExit("A live run needs --pilot")
        pilot, _jobs = stored_run(args.pilot)
        settings = json.loads((args.pilot / "settings.json").read_text())
        name, base_url, earlier = args.model, args.base_url, args.pilot / "replies.jsonl"
        if (settings["model"], settings["base_url"], settings["options"]) != (name, base_url, args.options):
            raise SystemExit(f"{args.pilot} was made with another model, service or settings")
        pairs = [(pair["group"], *pair["tasks"]) for pair in pilot["pairs"] if "unfinished" not in pair["together"]]
        headers, limits = live_provider(args, PROTOCOL)
    check_settings(args.out, {
        "model": name, "base_url": base_url, "options": args.options, "pairs": pairs,
        "protocol_sha256": hashlib.sha256(PROTOCOL.read_text(encoding="utf-8").split("\n## Deviations")[0].encode()).hexdigest(),
        "earlier_log_sha256": hashlib.sha256(earlier.read_bytes()).hexdigest() if earlier else None,
    })

    log, transport = args.out / "replies.jsonl", rehearsal_provider() if args.rehearse else None
    for group in (BOOK, BOOK_ALL_SHOWN):
        tools_for(group)  # both versions are ready before the threads start
    # Neighbouring pairs share a task, and both settings share most requests. Kept apart, no thread has to wait for another one's reply.
    apart = pairs[::2] + pairs[1::2]
    jobs: list[Any] = [(setting, pair, reply_set) for setting in (*CHECKS, NO_CHECK) for pair in apart for reply_set in range(SETS)]
    with httpx.Client(base_url=base_url, headers=headers, timeout=REPLY_TIMEOUT_S, transport=transport) as client:
        model = OneReplyPerSet(ContinuedLog(log, earlier), name, args.options, client=client, limits=limits)
        collect(lambda job: every_order(model, *job), jobs, args.parallel, model.log)

    replies = ContinuedLog(log, earlier)
    stored = Stored(log, earlier, name, json.dumps(args.options), replies.attempts)
    with ProcessPoolExecutor(WORKERS) as pool:
        found = pool.map(report_one, [(stored, pair, reply_set) for pair in pairs for reply_set in range(SETS)])
        rows = [(pair, [next(found) for _ in range(SETS)]) for pair in pairs]
    report = [
        {"group": group, "tasks": tasks, "together": {s: together([one[s] for one in sets]) for s in SETTINGS}, "sets": sets}
        for (group, *tasks), sets in rows
    ]
    usages = [entry["usage"] for key, entry in replies.replies.items() if key not in replies.earlier]
    out = {
        "label": "rehearsal with a stand-in model" if args.rehearse else "live test of the write checks, not part of the study's data. Rules: docs/live-checks-protocol.md",
        "model_answering": replies.model, "summary": summary(report), "pairs": report,
        "new_replies": replies.new, "attempts": replies.attempts,
        "tokens": {"prompt": sum(u.get("prompt_tokens", 0) for u in usages), "reply": sum(map(reply_tokens, usages))},
        "log_sha256": hashlib.sha256(log.read_bytes()).hexdigest() if log.exists() else None,
        "earlier_log_sha256": hashlib.sha256(earlier.read_bytes()).hexdigest() if earlier else None,
    }
    save(args.out / "report.json", Path(__file__), json.loads(json.dumps(out), parse_float=lambda number: round(float(number), 1)))
    print(json.dumps(json.loads(json.dumps(out["summary"]), parse_float=lambda number: round(float(number), 1)), indent=1))


if __name__ == "__main__":
    main()

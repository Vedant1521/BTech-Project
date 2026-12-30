"""Does the service give a new reply each time, and does it keep nothing back? (rule 2 of docs/order-study-rules-draft.md)

The first stage of scripts/run_order_study.py. A7 in docs/order-theory.md says that each reply is a new draw that
depends only on the request. Two things would break it, and both would go unnoticed:

- The service gives an old reply again. So 20 first requests of the study are sent twice, some minutes apart.
- It thinks before it answers and does not say what. Or it says so in a field that our next request leaves out.

A model that says little often says the same twice. In our pilot, Inkling did so in 28 of 105 cases. But then the
calls have new ids. An old reply comes with its old ids, so the stage counts these, too. If a service always
numbers its calls the same way, the ids say nothing, and somebody has to look at the replies.
"""
from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path
from statistics import median
from typing import TYPE_CHECKING, Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from live_agents.files import write_whole
from live_agents.k1 import SENT_BACK, reply_tokens
from order_study.databases import database

if TYPE_CHECKING:
    from run_order_study import Context

ROUNDS = (2000, 2001)  # the numbers of their reply sets. No other stage uses them
KNOWN = {"role", "content", "tool_calls", *SENT_BACK}


def text_of(message: dict[str, Any]) -> str:
    """Everything the model wrote. The ids of its calls are not from the model."""
    calls = [call.get("function") for call in message.get("tool_calls") or []]
    return json.dumps([message.get("content") or "", calls, [message.get(field) for field in SENT_BACK]], sort_keys=True)


def ids_of(message: dict[str, Any]) -> list[str]:
    return [call.get("id") or "" for call in message.get("tool_calls") or []]


def thought_tokens(usage: dict[str, Any]) -> int:
    details = usage.get("completion_tokens_details") or {}
    return int(details.get("reasoning_tokens") or usage.get("reasoning_tokens") or reply_tokens(usage) - usage.get("completion_tokens", 0))


def kept_back(entry: dict[str, Any]) -> bool:
    """Tokens of thoughts were counted, but the reply holds no thoughts."""
    return thought_tokens(entry["usage"]) > 0 and not any(entry["message"].get(field) for field in SENT_BACK)


def about(rounds: list[list[dict[str, Any]]]) -> dict[str, Any]:
    """`rounds` holds the same requests in the same order."""
    first, second = rounds
    equal = [(one["message"], other["message"]) for one, other in zip(first, second, strict=True) if text_of(one["message"]) == text_of(other["message"])]
    same, old_ids = len(equal), sum(any(ids_of(one)) and ids_of(one) == ids_of(other) for one, other in equal)
    replies = [*first, *second]
    hidden = sum(map(kept_back, replies))
    unknown = sorted({field for entry in replies for field, value in entry["message"].items() if value and field not in KNOWN})
    problems = [
        *(["every second reply is the first one again"] if same == len(first) else []),
        *([f"{hidden} replies hold back their thoughts"] if hidden else []),
        *([f"our requests leave out {', '.join(unknown)}"] if unknown else []),
    ]
    return {
        "gate": f"not passed: {'; '.join(problems)}" if problems else "passed", "requests": len(first), "same_reply_again": same, "with_the_same_ids": old_ids,
        "replies_with_thoughts": sum(thought_tokens(entry["usage"]) > 0 for entry in replies), "replies_that_hold_back_their_thoughts": hidden, "fields_that_our_requests_leave_out": unknown,
        "median_ms_by_round": [median(entry["ms"] for entry in some) for some in rounds],
    }


def stage_service(at: Context) -> dict[str, Any]:
    everyone = [(name, task) for name in at.names for task in database(name).tasks]
    some = random.Random(f"{at.study.seed}/service").sample(everyone, min(at.study.service_requests, len(everyone)))

    def first_reply(name: str, task: str, reply_set: int) -> dict[str, Any]:
        agent = database(name).agent(at.model, task, reply_set)
        agent.step([])
        return next(iter(agent.asked.values()))

    begun = at.out / "service-first-round.json"  # so the wait is kept if the program is started again
    for number, reply_set in enumerate(ROUNDS):
        if number and not begun.exists():
            write_whole(begun, json.dumps({"ended": time.time()}) + "\n")
        if number:
            time.sleep(max(0.0, json.loads(begun.read_text(encoding="utf-8"))["ended"] + 60 * at.study.service_minutes - time.time()))
        at.ask(lambda job, reply_set=reply_set: first_reply(*job, reply_set), some, at.names)  # type: ignore[misc]
    return {"minutes_between": at.study.service_minutes, **about([[first_reply(name, task, reply_set) for name, task in some] for reply_set in ROUNDS])}


def check_service(out: Path) -> None:
    """No other live stage starts before this one has passed."""
    found = json.loads(path.read_text(encoding="utf-8")) if (path := out / "service.json").exists() else {}
    if found.get("gate") != "passed":
        raise SystemExit(f"Run the stage `service` first. {path} says: {found.get('gate', 'nothing yet')}")

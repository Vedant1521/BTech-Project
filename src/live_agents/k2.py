"""Does a live agent ignore the metadata in tool replies? The K2 test (docs/k2-protocol.md).

Each case is one request from a finished K1 run, asked again many times. Every tool result in it
gets a time, a request ID and a revision number, and every record that was read gets the time it was
last changed. One arm repeats the same values, which shows the model's own noise. The other arms
change one field at a time.
"""
from __future__ import annotations

import hashlib
import json
import random
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import mean, stdev
from typing import Any

from checkpoint_replay.snapshot import canonical_request_bytes
from workflow_specs.ported import PORTS

from .k1 import ChatAgent, ChatModel, NotRecorded, ReplyLog
from .upstream_texts import AgentText

DRAWS = 10
NEEDED = "updated_at"  # the kind of field that real tool servers return (docs/reply-survey.md)
FIELDS = ("served_at", "request_id", "revision", NEEDED)
CONTROL = "failed_result"  # must change decisions, or the test could not have seen a change
ARMS = ("same", *FIELDS, CONTROL)
MOST_DROP = 0.10
START = datetime(2026, 1, 15, 10, 0, 0)
T95 = 2.015  # one-sided 95% point of Student's t with 5 degrees of freedom, for six workflows


@dataclass(frozen=True)
class Case:
    workflow: str
    agent: str
    position: int
    messages: list[dict[str, Any]]


def pick_cases(log: ReplyLog) -> list[Case]:
    """One request per agent: the latest one that follows a tool result and led to a tool call, if there is one."""
    best: dict[tuple[str, str], tuple[Any, dict[str, Any]]] = {}
    for key, entry in log.replies.items():
        if entry["messages"][-1]["role"] != "tool":
            continue
        rank = (bool(entry["message"].get("tool_calls")), entry["position"], key)
        agent = entry["workflow"], entry["agent"]
        if agent not in best or rank > best[agent][0]:
            best[agent] = rank, entry
    return [Case(*agent, best[agent][1]["position"], best[agent][1]["messages"]) for agent in sorted(best)]


def _changed_at(case: Case, record: Any, since: datetime, now: datetime, rng: random.Random | None) -> str:
    """A moment between `since` and `now`, fixed for the case and the record unless `rng` picks another."""
    rng = rng or random.Random(f"{case.workflow}/{case.agent}/{json.dumps(record, sort_keys=True)}")
    window = int((now - since).total_seconds() * 1000)
    return f"{(since + timedelta(milliseconds=rng.randrange(window))).isoformat(timespec='milliseconds')}Z"


def with_metadata(case: Case, arm: str, draw: int, *, signed: bool) -> list[dict[str, Any]]:
    """The case's messages with metadata on every tool result. Only the field named by `arm` depends on `draw`."""
    fixed = random.Random(f"{case.workflow}/{case.agent}")
    varied = random.Random(f"{case.workflow}/{case.agent}/{arm}/{draw}")
    # Drawn first and in one order, so changing one field never shifts the others.
    count = sum(message["role"] == "tool" for message in case.messages)
    plain = [(fixed.randint(1, 5), f"{fixed.getrandbits(48):012x}", fixed.randint(0, 2)) for _ in range(count)]
    last_batch = max(i for i, message in enumerate(case.messages) if message["role"] != "tool")

    messages, at, revision, seen = [], START, 100, 0
    clock = START  # `at` without the extra time of the served_at arm
    called: dict[str, tuple[str, str]] = {}  # tool call ID -> name and arguments
    asked: dict[tuple[str, str], datetime] = {}  # when the same call was last answered
    times: dict[str, str] = {}  # a record that reads the same again keeps its time
    for i, message in enumerate(case.messages):
        if message["role"] != "tool":
            messages.append(message if signed else _unsigned(message))
            called |= {c["id"]: (c["function"]["name"], c["function"]["arguments"]) for c in message.get("tool_calls") or []}
            continue
        seconds, request_id, writes = plain[seen]
        seen += 1
        # Another schedule puts other agents' calls in between: more time passes and more is written.
        at += timedelta(seconds=seconds + (varied.randint(1, 60) if arm == "served_at" else 0))
        clock += timedelta(seconds=seconds)
        revision += writes + (varied.randint(1, 5) if arm == "revision" else 0)
        if arm == "request_id":
            request_id = f"{varied.getrandbits(48):012x}"
        try:
            result = json.loads(message["content"])
        except ValueError:
            result = message["content"]
        if arm == CONTROL and i > last_batch:
            result = {"error": "The service is unavailable."}
        call = called[message["tool_call_id"]]
        tool = PORTS[case.workflow].tools.get(call[0])
        beside = {}
        if tool and not tool.writes and not (isinstance(result, dict) and "error" in result):
            # A record that reads differently when the same call is repeated was changed in between.
            since, rng = asked.get(call, START - timedelta(minutes=10)), varied if arm == NEEDED else None

            def stamp(record: Any) -> dict[str, str]:
                key = json.dumps(record, sort_keys=True)
                if key not in times:
                    times[key] = _changed_at(case, record, since, clock, rng)
                return {NEEDED: times[key]}

            if isinstance(result, dict):
                result = {**result, **stamp(result)}
            elif isinstance(result, list) and result and all(isinstance(record, dict) for record in result):
                result = [{**record, **stamp(record)} for record in result]
            else:  # text, as from a file: the time stands beside it
                beside = stamp(result)
        asked[call] = clock
        content = {"result": result, **beside, "served_at": f"{at.isoformat()}Z", "request_id": request_id, "revision": revision}
        messages.append({**message, "content": json.dumps(content)})
    return messages


def _unsigned(message: dict[str, Any]) -> dict[str, Any]:
    """Drop provider fields such as thought signatures, which another model cannot read."""
    kept = {k: v for k, v in message.items() if k in ("role", "content")}
    if message.get("tool_calls"):
        kept["tool_calls"] = [{k: call[k] for k in ("id", "type", "function")} for call in message["tool_calls"]]
    return kept


class RepeatedModel(ChatModel):
    """Like `ChatModel`, but the same request can be drawn again. Each draw is stored and paid for once."""

    def draw(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], label: dict[str, Any], draw: int) -> dict[str, Any]:
        raw = canonical_request_bytes({"model": self.model, "messages": messages, "tools": tools, **self.options})
        key = f"{hashlib.sha256(raw).hexdigest()}/{label['arm']}/{draw}"
        with self._lock:
            entry = self.log.replies.get(key)
        if entry is None:
            if self._client is None:
                raise NotRecorded(f"{label} needs a draw that is not in {self.log.path}")
            entry = self._send(key, raw, {**label, "draw": draw})
        return entry


def decision(reader: ChatAgent, entry: dict[str, Any]) -> str:
    """The calls in a reply, in the form K1 compares."""
    calls = [reader._read(call) for call in entry["message"].get("tool_calls") or []]
    if not calls and (not entry["message"] or entry["finish_reason"] == "length"):
        return "unreadable"
    return json.dumps([call for call, _problem in calls], sort_keys=True)


def ask_all(cases: list[Case], model: RepeatedModel, *, signed: bool, parallel: int = 1, draws: int = DRAWS) -> dict[tuple[str, str], dict[str, list[str]]]:
    """Every draw of every arm. Arms take turns, so a change in the hosted model over time reaches all of them."""
    readers = {(c.workflow, c.agent): ChatAgent(c.workflow, c.agent, AgentText("", ("",)), model, {}) for c in cases}
    failed: list[BaseException] = []

    def one(job: tuple[int, Case, str]) -> str:
        if failed:  # a limit was reached or the provider refused, so the rest must not be sent
            raise failed[0]
        draw, case, arm = job
        reader = readers[case.workflow, case.agent]
        label = {"workflow": case.workflow, "agent": case.agent, "position": case.position, "arm": arm}
        try:
            return decision(reader, model.draw(with_metadata(case, arm, draw, signed=signed), reader._tools, label, draw))
        except BaseException as problem:
            failed.append(problem)
            raise

    jobs = [(draw, case, arm) for draw in range(draws) for case in cases for arm in ARMS]
    found: dict[tuple[str, str], dict[str, list[str]]] = {(c.workflow, c.agent): {arm: [] for arm in ARMS} for c in cases}
    with ThreadPoolExecutor(parallel) as pool:
        waiting = [pool.submit(one, job) for job in jobs]
        try:
            for (_draw, case, arm), made in zip(jobs, waiting):
                found[case.workflow, case.agent][arm].append(made.result())
        except BaseException:
            pool.shutdown(wait=True, cancel_futures=True)
            raise
    return found


def usual(decisions: list[str]) -> str:
    counts = Counter(decisions)
    return min(counts, key=lambda d: (-counts[d], d))


def drop(same: list[str], changed: list[str]) -> float:
    """How much less often the agent makes its usual decision when a field changes.

    The usual decision comes from the other draws of the same request, for both arms alike.
    The expected value is therefore exactly 0 when the field has no effect, however noisy the model is.
    """
    usuals = [usual(same[:i] + same[i + 1:]) for i in range(len(same))]
    return mean(made == u for made, u in zip(same, usuals)) - mean(mean(made == u for made in changed) for u in usuals)


def summarise(found: dict[tuple[str, str], dict[str, list[str]]]) -> dict[str, Any]:
    """The protocol's numbers for one model. The workflow is the unit, so the interval uses six values."""
    workflows = sorted({workflow for workflow, _agent in found})
    if set(workflows) != set(PORTS) or len(found) != sum(len(port.agents) for port in PORTS.values()):
        return {"status": "incomplete", "agents": len(found)}
    arms: dict[str, Any] = {}
    for arm in ARMS[1:]:
        drops = {agent: drop(made["same"], made[arm]) for agent, made in found.items()}
        per_workflow = [mean(d for (w, _a), d in drops.items() if w == workflow) for workflow in workflows]
        centre, half = mean(per_workflow), T95 * stdev(per_workflow) / len(per_workflow) ** 0.5
        arms[arm] = {
            "drop": round(centre, 4), "low": round(centre - half, 4), "high": round(centre + half, 4),
            "per_workflow": dict(zip(workflows, (round(d, 4) for d in per_workflow))),
            "largest_agent_drop": round(max(drops.values()), 4),
        }
    ignored = [field for field in FIELDS if arms[field]["high"] <= MOST_DROP]
    seen = arms[CONTROL]["low"] > MOST_DROP
    unreadable = mean(made == "unreadable" for by_arm in found.values() for draws in by_arm.values() for made in draws)
    return {
        "status": "complete", "arms": arms, "ignored": ignored, "control_seen": seen, "unreadable": round(unreadable, 4),
        "usual_decision_rate": round(mean(drop(made["same"], ["never"]) for made in found.values()), 4),
        "passes": seen and unreadable <= 0.05 and NEEDED in ignored and len(ignored) >= 3,
    }

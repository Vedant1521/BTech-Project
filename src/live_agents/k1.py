"""Live chat agents for the K1 test (docs/k1-protocol.md).

`ReplyLog` keeps every reply on disk. `ChatModel` asks the provider once per distinct request
and never goes over the spending limit. `ChatAgent` turns a conversation into one step of a
staged workflow. Without a client the model only replays its log, so every number in the
report can be recomputed offline.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import httpx
from jsonschema.validators import validator_for

from checkpoint_replay.snapshot import canonical_request_bytes
from real_systems.staged import StagedWorkflow
from workflow_specs.ported import PORTS, build_ported

from .upstream_texts import AgentText, WorkflowText

SPARE_CALLS = 5
FREE_TEXT = ("subject", "body")
ATTEMPTS = 6
UNREADABLE = "The model produced output that does not match"  # what llama.cpp's server says then. Groq has a code for it
LONGEST_WAIT = 600.0  # seconds; a provider that asks for more has reached a daily limit
PROMPT_ALLOWANCE = 2000  # tokens a provider's chat template may add around the request


class SpendingLimit(RuntimeError):
    """The next request could go over the limit, so it was not sent."""


class NotRecorded(RuntimeError):
    """Replay needed a request that the log does not hold."""


class ProviderError(RuntimeError):
    """The provider refused the request or kept failing."""


@dataclass(frozen=True)
class Limits:
    usd: float
    requests: int
    usd_in: float  # price per million prompt tokens
    usd_out: float  # price per million reply tokens

    def price(self, tokens_in: int, tokens_out: int) -> float:
        return (tokens_in * self.usd_in + tokens_out * self.usd_out) / 1e6


def reply_tokens(usage: dict[str, Any]) -> int:
    """Tokens billed as reply. Some providers count hidden thinking only in the total."""
    return max(usage.get("completion_tokens", 0), usage.get("total_tokens", 0) - usage.get("prompt_tokens", 0))


def error_of(data: Any) -> dict[str, Any]:
    """The error object of a failed response. Google wraps it in a list."""
    data = data[0] if isinstance(data, list) and data else data
    error = data.get("error") if isinstance(data, dict) else None
    return error if isinstance(error, dict) else {}


def wait_asked_for(response: httpx.Response, error: dict[str, Any]) -> tuple[float, str]:
    """Seconds the provider asks us to wait (0 if it does not say) and the name of the limit we hit."""
    details = [d for d in error.get("details") or [] if isinstance(d, dict)] if isinstance(error.get("details"), list) else []
    asked = [response.headers.get("retry-after", "")] + [str(d.get("retryDelay", "")).removesuffix("s") for d in details]
    seconds = [float(text) for text in asked if text.replace(".", "", 1).isdigit()]
    names = [str(v.get("quotaId", "")) for d in details for v in d.get("violations") or [] if isinstance(v, dict)]
    return max(seconds, default=0.0), next((name for name in names if name.replace("-", "").isalnum()), "")


class ReplyLog:
    """Append-only JSON lines: one per attempt, whether it worked or not."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.replies: dict[str, dict[str, Any]] = {}
        self.attempts = 0
        self.usd = 0.0
        self.model = ""
        if path.exists():
            text = path.read_text(encoding="utf-8")
            if text and not text.endswith("\n"):  # a run was stopped while writing its last line
                raise ValueError(f"{path} ends in a partial line. Check it, then remove that line by hand.")
            for line in text.splitlines():
                self._take(json.loads(line))

    def _take(self, entry: dict[str, Any]) -> None:
        self.attempts += 1
        self.usd += entry["usd"]
        if "message" in entry:
            self.replies[entry["key"]] = entry
            self.model = self.model or entry["model"]

    def add(self, entry: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as out:
            out.write(json.dumps(entry, sort_keys=True, ensure_ascii=False) + "\n")
        self._take(entry)


class ChatModel:
    """One stored reply per distinct request. Safe to share between threads."""

    def __init__(
        self, log: ReplyLog, model: str, options: dict[str, Any], *,
        client: httpx.Client | None = None, limits: Limits | None = None, sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if client is not None and limits is None:
            raise ValueError("A live client needs spending limits")
        self.log, self.model, self.options = log, model, options
        self._client, self._limits, self._sleep = client, limits, sleep
        self._lock, self._held, self._sending = threading.Lock(), 0.0, 0
        self._longest_reply = options.get("max_completion_tokens") or options.get("max_tokens")
        if client is not None and not self._longest_reply:
            raise ValueError("Set max_completion_tokens or max_tokens, or the spending limit cannot hold")

    def ask(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], label: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        """Return the request's key and the stored log entry."""
        raw = canonical_request_bytes({"model": self.model, "messages": messages, "tools": tools, **self.options})
        key = hashlib.sha256(raw).hexdigest()
        with self._lock:
            entry = self.log.replies.get(key)
        if entry is None:
            if self._client is None:
                raise NotRecorded(f"{label} needs a request that is not in {self.log.path}")
            entry = self._send(key, raw, {**label, "messages": messages})
        return key, entry

    def _reserve(self, raw: bytes) -> float:
        """Hold the most this attempt can cost. A token is at least one byte."""
        most = self._limits.price(len(raw) + PROMPT_ALLOWANCE, self._longest_reply)
        with self._lock:
            if self.log.usd + self._held + most > self._limits.usd:
                raise SpendingLimit(f"${self.log.usd:.4f} spent. The next request could pass the ${self._limits.usd:.2f} limit")
            if self.log.attempts + self._sending >= self._limits.requests:
                raise SpendingLimit(f"{self.log.attempts} attempts made. The limit is {self._limits.requests}")
            self._held += most
            self._sending += 1
        return most

    def _settle(self, held: float, entry: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            self._held -= held
            self._sending -= 1
            self.log.add(entry)
        return entry

    def _send(self, key: str, raw: bytes, label: dict[str, Any]) -> dict[str, Any]:
        failure = ""
        for attempt in range(ATTEMPTS):
            held = self._reserve(raw)
            started, wait, usd = time.perf_counter(), 2.0 * 2**attempt, 0.0
            final = False
            try:
                response = self._client.post("chat/completions", content=raw, headers={"Content-Type": "application/json"})
            except httpx.ConnectError:
                failure = "could not connect"
            except httpx.TransportError as problem:  # it may have been answered and billed
                failure, usd = type(problem).__name__, held
            else:
                try:
                    data = response.json()
                except ValueError:
                    data = {}
                error = error_of(data)
                data = data if isinstance(data, dict) else {}
                base = {**label, "key": key, "ms": round((time.perf_counter() - started) * 1000)}
                if response.status_code == 200 and data.get("choices"):
                    return self._accept(held, base, data)
                if error.get("code") == "tool_use_failed" or UNREADABLE in str(error.get("message")):  # the model wrote a broken tool call
                    return self._settle(held, {**base, "message": {}, "finish_reason": "tool_use_failed", "model": self.log.model, "usage": {}, "usd": held})
                # Error text can repeat part of an API key, so only the code is kept.
                failure = f"HTTP {response.status_code} {error.get('status') or error.get('code') or error.get('type') or ''}".strip()
                usd = held if response.status_code == 200 else 0.0
                final = 400 <= response.status_code < 500 and response.status_code not in (408, 409, 429)
                asked, quota = wait_asked_for(response, error)
                wait = asked or wait
                failure = f"{failure} {quota}".strip()
                if wait > LONGEST_WAIT:  # trying again now would only pile up refused attempts
                    failure, final = f"{failure}, asked to wait {wait / 3600:.1f} hours", True
            self._settle(held, {"key": key, "failed": failure, "usd": usd})
            if final:
                break
            if attempt + 1 < ATTEMPTS:
                self._sleep(wait)
        raise ProviderError(f"{label['workflow']}/{label['agent']}: {failure}")

    def _accept(self, held: float, base: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
        choice, usage, model = data["choices"][0], data.get("usage") or {}, str(data.get("model") or "")
        counted = "prompt_tokens" in usage and "completion_tokens" in usage
        usd = self._limits.price(usage["prompt_tokens"], reply_tokens(usage)) if counted else held
        expected = self.log.model
        entry = self._settle(held, {
            **base, "message": choice.get("message") or {}, "finish_reason": choice.get("finish_reason"), "model": model, "usage": usage, "usd": usd,
        })
        if reply_tokens(usage) > self._longest_reply:
            raise ProviderError(f"A reply used {reply_tokens(usage)} tokens, over the {self._longest_reply} we asked for. The spending limit cannot hold")
        if expected and model != expected:
            raise ProviderError(f"The provider answered with {model}, not {expected}. One run must use one model")
        return entry


def by_value(value: Any) -> Any:
    """Write 1200.0 as 1200, so equal numbers give equal decisions."""
    if isinstance(value, dict):
        return {key: by_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [by_value(item) for item in value]
    return int(value) if isinstance(value, float) and value.is_integer() else value


SENT_BACK = ("extra_content", "reasoning_content", "reasoning")  # besides the text and the calls


def as_said(message: dict[str, Any], calls: list[dict[str, Any]], position: int) -> dict[str, Any]:
    """The model's reply as the next request repeats it.

    Call IDs are numbered, because random ones would make equal requests look different. Fields we do not
    know are kept: Gemini rejects a tool call that comes back without its thought signature, and Qwen
    expects its own reasoning back. Both belong to one stored reply, so they cannot split equal requests.
    """
    said = {"role": "assistant", "content": message.get("content") or ("" if calls else "(no text)")}
    said.update({field: message[field] for field in SENT_BACK if message.get(field)})
    if calls:
        said["tool_calls"] = [
            {**{k: v for k, v in raw.items() if k != "index"}, "id": f"call_{position}_{i}", "type": "function",
             "function": {**(raw.get("function") or {}), "name": call["name"], "arguments": json.dumps(call["arguments"]) if isinstance(call["arguments"], dict) else "{}"}}
            for i, (raw, call) in enumerate(zip(message["tool_calls"], calls))
        ]
    return said


@dataclass(frozen=True)
class Visit:
    """What one distinct request led to."""

    agent: str
    position: int
    decision: str
    loose_decision: str  # free-text arguments left out
    note: str = ""  # "over_limit", "unreadable" or "bad_call"


class ChatAgent:
    """Policy of one agent. It rebuilds the conversation from delivered results, so it keeps no state."""

    def __init__(self, workflow: str, agent: str, text: AgentText, model: ChatModel, visits: dict[str, Visit]) -> None:
        port = PORTS[workflow]
        self._label, self._text, self._model, self._visits = {"workflow": workflow, "agent": agent}, text, model, visits
        self._most_calls = port.agents[agent][1] + SPARE_CALLS
        schemas = [tool.schema(name) for name, tool in port.tools.items()]
        self._tools = [
            {"type": "function", "function": {"name": s["name"], "description": s["description"], "parameters": s["inputSchema"]}} for s in schemas
        ]
        self._checks = {s["name"]: validator_for(s["inputSchema"])(s["inputSchema"]) for s in schemas}

    def _read(self, call: dict[str, Any]) -> tuple[dict[str, Any], str]:
        """Return the call and the problem with it, if any."""
        function = call.get("function") or {}
        name, arguments = str(function.get("name") or ""), function.get("arguments") or "{}"
        try:
            arguments = by_value(json.loads(arguments) if isinstance(arguments, str) else arguments)
        except ValueError:
            return {"name": name, "arguments": arguments}, "The arguments are not valid JSON."
        call = {"name": name, "arguments": arguments}
        if name not in self._checks:
            return call, f"There is no tool named {name!r}."
        problem = next(iter(self._checks[name].iter_errors(arguments)), None)
        return call, f"Invalid arguments: {problem.message}" if problem else ""

    def __call__(self, request: dict[str, Any]) -> list[dict[str, Any]]:
        delivered = list(request["messages"])
        talk = [{"role": "system", "content": self._text.system}] if self._text.system else []
        talk.append({"role": "user", "content": self._text.user[0]})
        still_to_say, position, calls_made = list(self._text.user[1:]), 0, 0
        while True:
            key, entry = self._model.ask(talk, self._tools, {**self._label, "position": position})
            message = entry["message"]
            asked = [self._read(call) for call in message.get("tool_calls") or []]
            calls, problems = [call for call, _problem in asked], [problem for _call, problem in asked]
            calls_made += len(calls)
            finish = str(entry["finish_reason"] or "stop")
            unreadable = not calls and (not message or finish == "length" or "MALFORMED" in finish or (finish != "stop" and not message.get("content")))
            over = calls_made > self._most_calls
            self._visit(key, position, calls, "unreadable" if unreadable else "over_limit" if over else "bad_call" if any(problems) else "")
            if unreadable or over:
                return []

            talk.append(as_said(message, calls, position))
            if not calls:
                if not still_to_say:
                    return []
                talk.append({"role": "user", "content": still_to_say.pop(0)})
            else:
                if any(problems):
                    results = [problem or "Not run, because another call in this message was invalid." for problem in problems]
                elif not delivered:
                    return calls
                else:
                    batch, delivered = delivered[:len(calls)], delivered[len(calls):]
                    if [m["call"] for m in batch] != calls:
                        raise RuntimeError("Delivered results do not match the logged calls")
                    results = [m["result"] if isinstance(m["result"], str) else json.dumps(m["result"]) for m in batch]
                talk += [{"role": "tool", "tool_call_id": f"call_{position}_{i}", "content": text} for i, text in enumerate(results)]
            position += 1

    def _visit(self, key: str, position: int, calls: list[dict[str, Any]], note: str) -> None:
        if key not in self._visits:
            loose = [
                {**c, "arguments": {k: v for k, v in c["arguments"].items() if k not in FREE_TEXT}} if isinstance(c["arguments"], dict) else c for c in calls
            ]
            self._visits[key] = Visit(self._label["agent"], position, json.dumps(calls, sort_keys=True), json.dumps(loose, sort_keys=True), note)


def build_live(name: str, text: WorkflowText, model: ChatModel) -> tuple[StagedWorkflow, dict[str, Visit]]:
    """The ported workflow with chat agents, and the requests they made, filled in as it runs."""
    visits: dict[str, Visit] = {}
    agents = {agent: ChatAgent(name, agent, text.agents[agent], model, visits) for agent in PORTS[name].agents}
    return build_ported(name, policies=agents, tables=text.tables, spare_calls=SPARE_CALLS), visits


def ratios(visits: dict[str, Visit]) -> dict[str, Any]:
    """The protocol's counts for one workflow."""
    seen = visits.values()
    decisions = {(v.agent, v.position, v.decision) for v in seen}
    loose = {(v.agent, v.position, v.loose_decision) for v in seen}
    positions = {(v.agent, v.position) for v in seen}
    acting = [v for v in seen if v.decision != "[]"]
    return {
        "requests": len(visits), "decisions": len(decisions), "positions": len(positions),
        "requests_per_decision": round(len(visits) / len(decisions), 2),
        "most_possible": round(len(visits) / len(positions), 2),
        "requests_per_decision_with_tool_calls": round(len(acting) / max(1, len({(v.agent, v.position, v.decision) for v in acting})), 2),
        "requests_per_decision_ignoring_free_text": round(len(visits) / len(loose), 2),
        "notes": dict(Counter(v.note for v in seen if v.note)),
    }

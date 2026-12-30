"""A live agent on a benchmark's own tools (docs/live-pilot-protocol.md).

`TaskAgent` does one task. It knows only the tool replies it has had so far and rebuilds the
conversation from them, so the search over all orders can put it into any situation.
`OneReplyPerSet` keeps one reply per request and reply set. Within a set the model is therefore a
fixed function, and only the order can change what happens.
"""
from __future__ import annotations

import json
import re
import threading
from collections.abc import Sequence
from typing import Any, NamedTuple

from workflow_specs.original_tools import Call

from .k1 import as_said
from .k2 import RepeatedModel

MOST_REPLIES = 20  # WorkBench stops an agent after as many


class Step(NamedTuple):
    call: Call | None  # None: the agent has finished
    thinks: bool = False  # the call comes with a new reply of the model, not with the one before
    replies: int = 0
    note: str = ""  # "unreadable" or "stopped", if the agent did not end by itself
    seconds: float | None = None  # how long the replies took that came since the last tool reply, if that was measured


class OneReplyPerSet(RepeatedModel):
    """Also when several threads need the same reply at once."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._turns: dict[tuple[str, int], threading.Lock] = {}

    def reply(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], label: dict[str, Any], reply_set: int) -> dict[str, Any]:
        with self._lock:
            turn = self._turns.setdefault((json.dumps([messages, tools]), reply_set), threading.Lock())
        with turn:
            return self.draw(messages, tools, {**label, "arm": "reply_set"}, reply_set)


class TaskAgent:
    def __init__(
        self, model: OneReplyPerSet, reply_set: int, label: dict[str, Any], system: str, task: str, schemas: list[dict[str, Any]],
        *, later: Sequence[str] = (), most_replies: int = MOST_REPLIES,
    ) -> None:
        """`later` holds messages of the user. Each is the answer to one reply without a tool call."""
        self._model, self._reply_set, self._label, self._later, self._most_replies = model, reply_set, label, later, most_replies
        self._opening = [{"role": "system", "content": system}, {"role": "user", "content": task}]
        self._tools = [{"type": "function", "function": {"name": s["name"], "description": s["description"], "parameters": s["inputSchema"]}} for s in schemas]
        self._names = [s["name"] for s in schemas]
        self.steps: dict[tuple[str, ...], Step] = {}
        self.last_words: dict[tuple[str, ...], str] = {}  # what it said when it ended after these tool replies
        self.went_on: set[tuple[str, ...]] = set()  # after these tool replies it had made a call that followed one of the `later` messages
        self.asked: dict[str, dict[str, Any]] = {}  # every request so far and its reply
        self.news: dict[str, list[str]] = {}  # the tool replies that each request was the first to hold

    def step(self, told: Sequence[str]) -> Step:
        """What the agent does after these tool replies."""
        if (step := self.steps.get(tuple(told))) is None:
            step = self.steps[tuple(told)] = self._work_out(list(told))
        return step

    def _work_out(self, told: list[str]) -> Step:
        heard, talk, news, later, answered = tuple(told), list(self._opening), [], list(self._later), False
        seconds: float | None = 0.0
        for position in range(self._most_replies):
            entry = self._model.reply(talk, self._tools, {**self._label, "position": position}, self._reply_set)
            if not told:  # so this reply follows the last tool reply
                seconds = None if seconds is None or entry.get("ms") is None else seconds + entry["ms"] / 1000
            self.asked[entry["key"]], self.news[entry["key"]], news = entry, news, []
            message, finish = entry["message"], str(entry["finish_reason"] or "stop")
            calls = [self.read(call) for call in message.get("tool_calls") or []]
            if not calls:
                unreadable = not message or finish == "length" or "MALFORMED" in finish or (finish != "stop" and not message.get("content"))
                if later and not unreadable:
                    talk += [as_said(message, [], position), {"role": "user", "content": later.pop(0)}]
                    answered = True
                    continue
                self.last_words[heard] = str(message.get("content") or "")
                return Step(None, replies=position + 1, note="unreadable" if unreadable else "", seconds=seconds)
            talk.append(as_said(message, calls, position))
            thinks = True
            if answered:
                self.went_on.add(heard)
            for number, call in enumerate(calls):  # one after the other, and the other agent can act in between
                text = call["fault"]
                if not text:
                    if not told:
                        return Step((call["name"], call["arguments"]), thinks, position + 1, seconds=seconds)
                    text, thinks = told.pop(0), False
                talk.append({"role": "tool", "tool_call_id": f"call_{position}_{number}", "content": text})
                news.append(text)
        self.last_words[heard] = str(message.get("content") or "")
        return Step(None, replies=self._most_replies, note="stopped", seconds=seconds)

    def read(self, call: dict[str, Any]) -> dict[str, Any]:
        """A call as WorkBench reads it. A faulty one runs no tool and gets the fault as its reply."""
        function = call.get("function") or {}
        name = re.sub(r"[^a-zA-Z0-9_-]", "_", str(function.get("name") or ""))
        arguments, fault = function.get("arguments") or "{}", ""
        try:
            arguments = json.loads(arguments) if isinstance(arguments, str) else arguments
        except ValueError:  # here WorkBench ends the agent's run, while we tell the agent
            arguments, fault = {}, "Error: the arguments are not valid JSON."
        if name not in self._names:
            fault = f"Tool '{name}' not found. Available tools: {', '.join(self._names)}"
        return {"name": name, "arguments": arguments if isinstance(arguments, dict) else {}, "fault": fault}

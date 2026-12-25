"""Agents that go on from the runs that WorkBench publishes (T10 in docs/order-theory.md).

WorkBench publishes every message that its program sent to 24 models. So we know what such an agent does for
as long as it is told the same. After that, the same model can be asked exactly what WorkBench would have
asked it. This module builds the agents and their requests. It sends nothing by itself.
"""
from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field, fields
from itertools import groupby
from operator import itemgetter
from typing import Any, NamedTuple

import httpx

from live_agents.task_agent import OneReplyPerSet, Step, TaskAgent
from workflow_specs.original_tools import Call, Changed

from .databases import PUBLISHED, Database, database
from .practice import chat_reply
from .recorded import _rows, value, workbench_models, workbench_verdicts

CRASHED = "crashed"
SAYS_NOTHING = "no last words"  # normal for some models


class Talk(NamedTuple):
    """One published run."""

    replies: list[dict[str, Any]]  # of the model. The last one has no tool call
    texts: list[str]  # what the tools said
    verdict: bool  # the benchmark's own


def assistant(content: str, calls: list[tuple[str, str, Any]]) -> dict[str, Any]:
    """The model's reply as WorkBench's program repeats it in the next request. Each call has an ID, a name and arguments."""
    said: dict[str, Any] = {"role": "assistant", "content": content}
    if calls:
        said["tool_calls"] = [{"id": id_, "type": "function", "function": {"name": name, "arguments": json.dumps(arguments)}} for id_, name, arguments in calls]
    return said


def talks(model: str, texts: dict[str, str]) -> Iterator[tuple[str, Talk]]:
    """Every run that ended by itself. Each request that we rebuild has to be the one that WorkBench noted down."""
    for file in workbench_models()[model]:
        for place, row in enumerate(_rows(file)):
            task = f"{file.parent.name}-{place}"
            if texts.get(task) != row["task"]:
                raise ValueError(f"{file.name}, row {place}: this is not the task {task}")
            if row["error"] or not row["full_response"]:
                continue
            talk: list[dict[str, Any]] = [{"role": "user", "content": row["task"]}]
            replies: list[dict[str, Any]] = []
            heard: list[str] = []
            for sent, some in groupby(value(row["full_response"])["trace"], key=itemgetter("llm_input")):
                steps = list(some)
                if steps[0]["action"] == "Final Answer":
                    replies.append(assistant(steps[0]["llm_output"], []))
                    noted = talk
                else:
                    said = [json.loads(step["llm_output"]) for step in steps]
                    replies.append(assistant(said[0]["content"], [(one["tool_call"]["id"], one["tool_call"]["name"], one["tool_call"]["arguments"]) for one in said]))
                    noted = talk = [*talk, replies[-1]]
                if sent != str(noted):
                    raise ValueError(f"{file.name}, {task}: we would have asked something else than WorkBench")
                if noted[-1] is replies[-1]:
                    heard += [step["observation"] for step in steps]
                    talk = [*talk, *({"role": "tool", "tool_call_id": call["id"], "content": step["observation"]} for call, step in zip(replies[-1]["tool_calls"], steps))]
            yield task, Talk(replies, heard, workbench_verdicts()[file.name, task])


class PublishedAgent(TaskAgent):
    """Does what WorkBench's own program does (`run_agent_structured`), with the published replies for as long as they apply."""

    def __init__(self, model: OneReplyPerSet, reply_set: int, label: dict[str, Any], system: str, task: str, tools: list[dict[str, Any]], dotted: dict[str, str], talk: Talk) -> None:
        super().__init__(model, reply_set, label, system, task, [])
        self._tools, self._dotted, self._known = tools, dotted, {}
        so_far, texts = self._opening, talk.texts
        for reply in talk.replies:
            self._known[json.dumps(so_far)], calls = reply, reply.get("tool_calls", [])
            so_far = [*so_far, reply, *({"role": "tool", "tool_call_id": call["id"], "content": text} for call, text in zip(calls, texts[: len(calls)], strict=True))]
            texts = texts[len(calls) :]

    def _answer(self, talk: list[dict[str, Any]], position: int) -> dict[str, Any]:
        if reply := self._known.get(json.dumps(talk)):
            self.asked[f"published/{position}"] = {"message": reply, "finish_reason": "stop"}
            return reply
        entry = self._model.reply(talk, self._tools, {**self._label, "position": position}, self._reply_set)
        self.asked[entry["key"]] = entry
        return entry["message"]

    def _work_out(self, told: list[str]) -> Step:
        heard, talk = tuple(told), list(self._opening)
        for position in range(self._most_replies):
            message = self._answer(talk, position)
            content, calls, thinks = message.get("content") or "", message.get("tool_calls") or [], True
            if not calls:
                self.last_words[heard] = content
                return Step(None, replies=position + 1, note="" if content else SAYS_NOTHING)
            try:
                made = [(call["id"], re.sub(r"[^a-zA-Z0-9_-]", "_", call["function"]["name"]), json.loads(call["function"]["arguments"])) for call in calls]
            except ValueError:  # here WorkBench's program gives up
                self.last_words[heard] = ""
                return Step(None, replies=position + 1, note=CRASHED)
            talk.append(assistant(content, made))
            for id_, name, arguments in made:
                if name in self._dotted:
                    if not told:
                        return Step((name, arguments if isinstance(arguments, dict) else {}), thinks, position + 1)
                    text, thinks = told.pop(0), False
                else:
                    text = f"Tool '{name}' not found. Available tools: {', '.join(self._dotted.values())}"
                talk.append({"role": "tool", "tool_call_id": id_, "content": text})
        self.last_words[heard] = "Agent stopped due to iteration limit or time limit."
        return Step(None, replies=self._most_replies, note="stopped")


@dataclass(frozen=True)
class Published(Database):
    """WorkBench as one model has already done it. Only the tasks whose published run gives the same replies on our copy of the tools."""

    talks: dict[str, Talk] = field(default_factory=dict)

    def agent(self, model: OneReplyPerSet, task: str, reply_set: int) -> PublishedAgent:
        tools, dotted = self.tools.as_sent()  # type: ignore[attr-defined]
        return PublishedAgent(model, reply_set, {"workflow": self.name, "agent": task}, self.system, self.says[task][0], tools, dotted, self.talks[task])


def published(model: str) -> Published:
    source = database("workbench")

    def same_replies(talk: Talk) -> bool:
        changed: Changed = {}
        calls = [call["function"] for reply in talk.replies for call in reply.get("tool_calls", [])]
        for call, text in zip(calls, talk.texts, strict=True):
            if call["name"] not in dotted:
                continue  # the program answered this one by itself
            reply = source.tools.call(changed, call["name"], json.loads(call["arguments"]))
            if reply.text != text:
                return False
            changed = reply.changed
        return True

    def done(task: str, said: str, calls: list[Call], changed: Changed) -> bool:
        return kept[task].verdict and source.done(task, said, calls, changed)

    _tools, dotted = source.tools.as_sent()  # type: ignore[attr-defined]
    kept = {task: talk for task, talk in talks(model, source.tools.texts) if task in source.says and same_replies(talk)}  # type: ignore[attr-defined]
    as_before = {one.name: getattr(source, one.name) for one in fields(Database)}
    return Published(**{**as_before, "says": {task: text for task, text in source.says.items() if task in kept}, "done": done, "talks": kept})


def stubborn(talk: Talk, messages: list[dict[str, Any]]) -> dict[str, Any]:
    """The next published reply, whatever the agent has been told. No real model is like this, but what it does is known without asking."""
    return talk.replies[min(len(talk.replies) - 1, sum(message["role"] == "assistant" for message in messages))]


def stand_in(sources: list[Published]) -> httpx.MockTransport:
    """For rehearsals."""
    of = {source.says[task][0]: talk for source in sources for task, talk in source.talks.items()}

    def answer(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        reply = stubborn(of[body["messages"][1]["content"]], body["messages"])
        given = chat_reply(body["model"], [], reply["content"] or "Done.").json()
        given["choices"][0]["message"] = reply
        return httpx.Response(200, json=given)

    return httpx.MockTransport(answer)


def names() -> list[str]:
    return [PUBLISHED + model for model in workbench_models()]

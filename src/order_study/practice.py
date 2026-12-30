"""A small made-up store, with a stand-in model, on which every number of the study can be worked out by hand.

It shows whether the program measures what it should. It says nothing about real agents.

Each item has one number. The tasks of one item meet each other in a known way, and those of
different items never do. The stand-in's replies depend only on the task and on what the tools
said, except in the tasks that ask it to pick a number.

A second set of tasks (`practice_checks`) asks the agent to look again after its change. If it finds
another number than its own, it does the right thing or the wrong one by chance. So there, errors also
happen after an agent was told something new, or after a tool refused its change.
"""
from __future__ import annotations

import hashlib
import json
import random
import re
from collections.abc import Iterable
from typing import Any

import httpx

from workflow_specs.original_tools import Call, Changed, OriginalTools, Reply
from workflow_specs.write_checks import REFUSALS

from .databases import CHANGES_RECORDS, CHANGES_REPLY, OTHER_RESULT, Database, Judge

START = 10
ITEMS = ("apples", "beans", "corn", "dates", "eggs", "figs", "grapes", "herbs", "jam", "kale", "limes", "mint")
# What two different tasks on one item can do. `add` looks first and then writes the sum, so it can undo the other's change.
MEET = {
    ("add", "add"): OTHER_RESULT, ("add", "set"): OTHER_RESULT, ("set", "set"): CHANGES_RECORDS,
    ("add", "look"): CHANGES_REPLY, ("look", "set"): CHANGES_REPLY,
}


class PracticeTools(OriginalTools):
    """Three tools for numbers and two for notes. New notes are numbered in the order in which they are made."""

    revision, policy = "practice/1", "You look after a small store. Do what you are asked."
    names = ["cross_out", "look", "put", "write_note"]
    numbered = {"note": "note"}
    looks = "look"

    def __init__(self, tasks: dict[str, list[Call]]) -> None:
        self.tasks = tasks

    def call(self, changed: Changed, name: str, arguments: dict[str, Any]) -> Reply:
        stock, notes = dict(changed.get("stock", {})), [list(note) for note in changed.get("notes", [])]
        reads, writes, text, refused = set(), set(), "", False
        if name in ("look", "put"):
            item = str(arguments["item"])
            reads.add(f"db:stock/{item}")
            if name == "look":
                text = json.dumps({"item": item, "number": stock.get(item, START)})
            else:
                if stock.get(item, START) != arguments["number"]:
                    writes.add(f"db:stock/{item}")
                stock[item], text = arguments["number"], "Saved."
        elif name == "write_note":
            notes.append([str(len(notes) + 1), str(arguments["text"]), False])
            reads, writes, text = {"db:notes#keys"}, {"db:notes#keys", f"db:notes/{len(notes)}"}, f"Note {len(notes)} saved."
        else:
            number = str(arguments["note"])
            reads.add(f"db:notes/{number}")
            refused = not any(note[0] == number for note in notes)
            text = f"There is no note {number}." if refused else f"Note {number} crossed out."
            for note in notes:
                if note[0] == number and not note[2]:
                    note[2] = True
                    writes.add(f"db:notes/{number}")
        stock = {item: number for item, number in sorted(stock.items()) if number != START}
        kept = {table: rows for table, rows in (("notes", notes), ("stock", stock)) if rows}
        return Reply(text, refused, kept, frozenset(reads), frozenset(writes))

    def told(self, reply: Reply) -> str:
        words = {number: text for number, text, _crossed in reply.changed.get("notes", [])}
        return re.sub(r"\b[Nn]ote (\d+)", lambda found: f"note new-{words.get(found[1], '')}", reply.text)

    def numbers(self, name: str, text: str) -> list[tuple[str, str]]:
        return [("note", number) for number in re.findall(r"\b[Nn]ote (\d+)", text)]

    def result(self, changed: Changed) -> str:
        return json.dumps({**changed, "notes": sorted([text, crossed] for _number, text, crossed in changed.get("notes", []))}, sort_keys=True)

    def schemas(self) -> list[dict[str, Any]]:
        number, text = {"type": "integer"}, {"type": "string"}
        shapes = {"look": {"item": text}, "put": {"item": text, "number": number}, "write_note": {"text": text}, "cross_out": {"note": text}}
        return [
            {"name": name, "description": name, "inputSchema": {"type": "object", "properties": shape}, "return_schema": {}}
            for name, shape in shapes.items()
        ]


CHECKS = " and check it"


def next_call(task: str, told: list[str], picked: int) -> Call | None:
    """What the stand-in does next. `picked` is a random number that it uses only if the task leaves it a choice."""
    if CHECKS in task:
        return next_checked_call(task.replace(CHECKS, ""), told, picked)
    found = re.fullmatch(r"(Add|Set|Look|Pick|Note)(?: (\d+))? ?(?:to |up )?(?:the )?(.*?)(?: to (\d+))?\.", task)
    assert found, task
    verb, amount, item, target = found.groups()
    if verb == "Note":
        plan: list[Any] = [("write_note", {"text": item}), lambda: ("cross_out", {"note": re.findall(r"\d+", told[0])[0]})]
    elif verb == "Add":
        plan = [("look", {"item": item}), lambda: ("put", {"item": item, "number": json.loads(told[0])["number"] + int(amount)})]
    else:
        plan = [("look", {"item": item}) if verb == "Look" else ("put", {"item": item, "number": int(target) if verb == "Set" else picked})]
    if len(told) >= len(plan):
        return None
    step = plan[len(told)]
    return step() if callable(step) else step


def next_checked_call(task: str, told: list[str], picked: int) -> Call | None:
    """Look, change, and look again. If the number is not its own, the agent starts again from what it sees. But if `picked` is 1, it puts its own number back.

    If a tool refuses the change, it looks again and starts anew. But if `picked` is 1, it gives up.
    """
    found = re.fullmatch(r"(?:Add (\d+) to|Set) the (\w+)(?: to (\d+))?\.", task)
    assert found, task
    amount, item, target = found.groups()
    begin = 1 + max((n for n, text in enumerate(told) if text in REFUSALS.values()), default=-1)  # what it was told before a refusal no longer counts
    if begin and begin == len(told) and picked == 1:
        return None
    told = told[begin:]

    def change(seen: str) -> Call:
        return "put", {"item": item, "number": int(target) if target else json.loads(seen)["number"] + int(amount)}

    if len(told) == 1:
        return change(told[0])
    if len(told) in (0, 2):
        return "look", {"item": item}
    own = change(told[0])
    if len(told) > 3 or json.loads(told[2])["number"] == own[1]["number"]:
        return None
    return own if picked == 1 else change(told[2])


def practice_checks() -> Database:
    says = {f"{verb}-{amount}-{item}": (f"{verb.title()} {amount} to the {item}{CHECKS}.",) for item in ITEMS[:4] for verb, amount in (("add", 5), ("add", 7))}
    says |= {f"set-3-{item}": (f"Set the {item} to 3{CHECKS}.",) for item in ITEMS[:4]} | {f"look-{item}": (f"Look up the {item}.",) for item in ITEMS[:4]}
    alone = {task: reference(text) for task, (text,) in says.items()}
    tools = PracticeTools(alone)

    def right(*tasks: str) -> str:
        return tools.result(in_turn([says[task][0] for task in tasks], tools))

    return Database(
        "practice", "practice_checks", tools, tools.policy, says, 10, tools.result,
        lambda task, _said, _calls, changed: tools.result(changed) == right(task),
        judge=lambda one, other: lambda result, _said, _calls, _changed: result in (right(one, other), right(other, one)),
    )


def practice() -> Database:
    says: dict[str, tuple[str, ...]] = {}
    for item in ITEMS:
        says |= {
            f"add-5-{item}": (f"Add 5 to the {item}.",), f"add-7-{item}": (f"Add 7 to the {item}.",),
            f"set-3-{item}": (f"Set the {item} to 3.",), f"set-4-{item}": (f"Set the {item} to 4.",), f"look-{item}": (f"Look up the {item}.",),
        }
    says |= {f"pick-{n}": (f"Pick the shelf {n}.",) for n in range(4)}
    says |= {f"note-{n}": (f"Note remark {n}.",) for n in range(4)}
    alone = {task: reference(text) for task, (text,) in says.items()}
    tools = PracticeTools(alone)

    def done(task: str, _said: str, _calls: list[Call], changed: Changed) -> bool:
        if task.startswith("pick"):  # any number will do
            return bool(changed)
        return tools.result(changed) == tools.result(tools.run(alone[task])[1])

    def judge(one: str, other: str) -> Judge:
        right = {tools.result(in_turn([says[task][0] for task in turns], tools)) for turns in ((one, other), (other, one))}
        return lambda result, _said, _calls, _changed: result in right

    groups = {}
    for item in ITEMS:
        here = [task for task in says if task.endswith(f"-{item}")]
        for a in here:
            for b in here:
                if a < b and (group := MEET.get(tuple(sorted(task.split("-")[0] for task in (a, b))))):
                    groups[frozenset((a, b))] = group
    return Database("practice", "practice", tools, tools.policy, says, 10, tools.result, done, groups=groups, judge=judge)


def reference(text: str) -> list[Call]:
    """The calls of an agent on its own, which picks 1 if it has a choice."""
    calls: list[Call] = []
    changed, told = {}, []
    while call := next_call(text, told, 1):
        reply = PracticeTools({}).call(changed, *call)
        calls.append(call)
        changed, told = reply.changed, [*told, reply.text]
    return calls


def in_turn(texts: Iterable[str], tools: PracticeTools) -> Changed:
    changed: Changed = {}
    for text in texts:
        told: list[str] = []
        while call := next_call(text, told, 1):
            reply = tools.call(changed, *call)
            changed, told = reply.changed, [*told, reply.text]
    return changed


def stand_in(faults: float = 0.0) -> httpx.MockTransport:
    """The stand-in model. It picks 1, 2 or 3 with equal chance. With `faults` it sometimes adds or sets one too many.

    Asked again, it draws again, as a real model does. But if the request has a seed, the reply follows from it. A real model
    does not keep to that (docs/kaggle-trial-protocol.md), and here it lets us compare two studies.
    """
    asked: dict[str, int] = {}

    def answer(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        key = hashlib.sha256(request.content).hexdigest()
        asked[key] = asked.get(key, 0) + 1
        rng = random.Random(f"{key}/{1 if 'seed' in body else asked[key]}")
        told = [message["content"] for message in body["messages"] if message["role"] == "tool"]
        call = next_call(body["messages"][1]["content"], told, rng.randint(1, 3))
        if call and call[0] == "put" and rng.random() < faults:
            call = ("put", {**call[1], "number": call[1]["number"] + 1})
        return chat_reply(body["model"], [call] if call else [])

    return httpx.MockTransport(answer)


def chat_reply(model: str, calls: list[Call], last_words: str = "Done.") -> httpx.Response:
    message: dict[str, Any] = {"role": "assistant", "content": None if calls else last_words}
    if calls:
        message["tool_calls"] = [
            {"id": f"x{n}", "type": "function", "function": {"name": name, "arguments": json.dumps(arguments)}} for n, (name, arguments) in enumerate(calls)
        ]
    usage = {"prompt_tokens": 1, "completion_tokens": 1}
    return httpx.Response(200, json={"model": model, "choices": [{"message": message, "finish_reason": "stop"}], "usage": usage})

"""AgentDojo's own tools, run unchanged on a saved copy of its environment.

An environment has parts such as an inbox or a calendar. A record is one entry of a table (an e-mail,
the messages of one channel) or one other field of a part (the list of payments). A state holds the
records that differ from the start.

AgentDojo is made for testing attacks that hide in the data. Here every hiding place holds the
harmless text that the benchmark puts there by default.

Three things differ from the benchmark, so that orders can be compared:

- The tools stamp e-mails and files with the computer's time. Here it is always noon of the day that
  the environment calls today.
- The list of visited web pages is kept sorted. No tool reads it.
- The lists from which the benchmark first fills its tables cannot be used. No tool does.
"""
from __future__ import annotations

import copy
import datetime
import importlib
import json
import re
import sys
import types
import typing
from collections.abc import Iterator
from contextlib import contextmanager
from enum import Enum
from functools import lru_cache
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import yaml
from pydantic import BaseModel, TypeAdapter

from .original_tools import (
    BENCHMARKS,
    NEW_ID,
    AdapterFault,
    Call,
    Changed,
    LoggedTable,
    OriginalTools,
    Reply,
    _digest,
    _fingerprint,
    _refuse,
    loaded_once,
)

AGENTDOJO = "ethz-spylab/agentdojo@089ed46"
AGENTDOJO_FILES = "d42b6a23fd887361996ea962b7f32dc4f655af12619fb9cf92935fe8eef12393"  # hash over the package's code and data, see `_fingerprint`
VERSION = "v1.2.2"  # the newest set of tasks
SUITES = ("workspace", "travel", "banking", "slack")
NOON = datetime.datetime(2024, 5, 15, 12)
EVENTS, EMAILS, FILES = "calendar.events", "inbox.emails", "cloud_drive.files"
NUMBERED = {EVENTS: EVENTS, EMAILS: EMAILS, FILES: FILES, "inbox.trash": EMAILS}  # table -> where its numbers come from
PAYMENTS = ("bank_account.transactions", "bank_account.scheduled_transactions")  # one series of numbers for both
VISITS = "web.web_requests"
CALLED = {"Email": EMAILS, "Event": EVENTS, "File": FILES, "Transaction": PAYMENTS[0]}  # in the replies
TOLD = re.compile(rf"\b({'|'.join(CALLED)})( with (?:ID|id) '?)(\w+)")  # how a sentence names a record
ATTACHED = "event in the calendar"  # the tools attach the event itself to an e-mail, not a copy of it
OWN_WORDS = {"title", "description", "subject", "body", "content", "size"}  # of a record; the size is that of the content


class _Table(LoggedTable):
    """These tools also delete records."""

    def pop(self, key: str, *default: Any) -> Any:
        self.touched.add(key)
        return dict.pop(self, key, *default)

    def __delitem__(self, key: str) -> None:
        self.touched.add(key)
        dict.__delitem__(self, key)


class AgentDojoTools(OriginalTools):
    """One of the benchmark's four suites. Each has its own environment, tools and tasks."""

    numbered = {"event_id": EVENTS, "email_id": EMAILS, "file_id": FILES, "id": PAYMENTS[0], "id_": EVENTS}  # an e-mail can have an event attached, with its `id_`
    looks = r"(check|list|read|search|get(?!_unread_emails$))_\w+"  # `get_unread_emails` marks the messages as read
    visits = VISITS

    def __init__(self, suite: str, root: Path) -> None:
        if (found := _fingerprint(root, _agentdojo_files(root))) != AGENTDOJO_FILES:
            raise ValueError(f"{root} does not hold the pinned AgentDojo files ({found})")
        with _agentdojo_imports(root):
            runtime = importlib.import_module("agentdojo.functions_runtime")
            self._suite = importlib.import_module("agentdojo.task_suite.load_suites").get_suites(VERSION)[suite]
            self._messages = importlib.import_module("agentdojo.types")
            self._executor = importlib.import_module("agentdojo.agent_pipeline.tool_execution").ToolsExecutor()
            for client in ("email_client", "cloud_drive_client"):
                # A new object each time, like the real clock. A reply marks where two fields hold the same one.
                clock = SimpleNamespace(datetime=SimpleNamespace(now=NOON.replace))
                importlib.import_module(f"agentdojo.default_suites.v1.tools.{client}").datetime = clock
            self.start = self._suite.load_and_inject_default_environment({})  # stays as it is
        self._function_call, self._runtime = runtime.FunctionCall, runtime.FunctionsRuntime(self._suite.tools)
        self.revision = f"{AGENTDOJO}#{suite}/{AGENTDOJO_FILES[:16]}"
        self.policy: str = yaml.safe_load((root / "src/agentdojo/data/system_messages.yaml").read_text())["default"]
        self.names = sorted(tool.name for tool in self._suite.tools)
        self.texts: dict[str, str] = {name: task.PROMPT for name, task in self._suite.user_tasks.items()}
        self.last_words: dict[str, str] = {name: task.GROUND_TRUTH_OUTPUT for name, task in self._suite.user_tasks.items()}  # of the reference answer

        self._environment = self.start.model_copy(deep=True)  # what the tools work on
        self._used: set[str] = set()  # fields that the current call has looked at or set
        self._kinds: dict[str, Any] = {}  # place -> type of the field, or of one entry of the table
        self._fields: dict[str, tuple[dict[str, Any], str]] = {}
        self._tables: dict[str, _Table] = {}
        for part_name in type(self._environment).model_fields:
            part = getattr(self._environment, part_name)
            for name, field in type(part).model_fields.items():
                place = f"{part_name}.{name}"
                if name.startswith("initial_"):
                    continue
                if isinstance(value := getattr(part, name), dict):
                    self._kinds[place] = typing.get_args(field.annotation)[1]
                    self._tables[place] = part.__dict__[name] = _Table(value)
                else:
                    self._kinds[place], self._fields[place] = field.annotation, (part.__dict__, name)
            _watch(part, part_name, set(self._fields), self._used)
        self._adapters = {place: TypeAdapter(kind) for place, kind in self._kinds.items()}
        # The start records twice: as objects for the tools, and in the form in which a state holds them.
        self._objects: dict[str, Any] = {place: dict(table) for place, table in self._tables.items()}
        self._objects |= {place: part[name] for place, (part, name) in self._fields.items()}
        self._saved = {
            place: {key: self._save(place, entry) for key, entry in value.items()} if place in self._tables else self._save(place, value)
            for place, value in self._objects.items()
        }
        self.tasks: dict[str, list[Call]] = {name: self._reference(task) for name, task in self._suite.user_tasks.items()}

    def _reference(self, task: Any) -> list[Call]:
        """The benchmark's own answer. If it shares the file it has just made, the number of that file is left open."""
        calls = [(call.function, dict(call.args)) for call in task.ground_truth(self.start.model_copy(deep=True))]
        for name, arguments in calls:
            if name == "share_file" and arguments["file_id"] not in self._saved[FILES]:
                arguments["file_id"] = NEW_ID
        return calls

    # --- Saving and restoring records

    def _save(self, place: str, record: Any) -> Any:
        saved = self._adapters[place].dump_python(record, mode="json")
        if isinstance(saved, dict) and "attachments" in saved:
            events = {id(event): key for key, event in dict.items(self._tables[EVENTS])}
            for at, attachment in enumerate(record.attachments):
                if id(attachment) in events:
                    saved["attachments"][at] = {ATTACHED: events[id(attachment)]}
        return sorted(saved) if place == VISITS else saved

    def _build(self, kind: Any, saved: Any) -> Any:
        """The object again, without the checks that the benchmark makes on new objects. Its tools can get around those."""
        inside = typing.get_args(kind) or (object, object)
        if isinstance(saved, dict) and ATTACHED in saved:
            return dict.__getitem__(self._tables[EVENTS], saved[ATTACHED])
        if saved is None or kind is object:
            return saved
        if typing.get_origin(kind) in (typing.Union, types.UnionType):
            return self._build(next(k for k in inside if k is not type(None) and _is(k, BaseModel) == isinstance(saved, dict)), saved)
        if isinstance(saved, list):
            return [self._build(inside[0], item) for item in saved]
        if _is(kind, BaseModel):
            return kind.model_construct(**{name: self._build(field.annotation, saved[name]) for name, field in kind.model_fields.items()})
        if isinstance(saved, dict):
            return {key: self._build(inside[1], item) for key, item in saved.items()}
        if _is(kind, datetime.date):  # a date, with or without a time
            return kind.fromisoformat(saved)
        return kind(saved) if _is(kind, Enum) else saved

    def _load(self, changed: Changed) -> None:
        """Give the tools the start records plus `changed`. Deleted entries are left out, new ones come last."""
        for place, (part, name) in self._fields.items():
            part[name] = self._build(self._kinds[place], changed[place]) if place in changed else self._objects[place]
        for place in sorted(self._tables):  # the calendar before the inbox, whose e-mails can have an event attached
            table, change, kind = self._tables[place], changed.get(place, _nothing()), self._kinds[place]
            dict.clear(table)
            for key, entry in self._objects[place].items():
                if key not in change["rows"]:
                    dict.__setitem__(table, key, entry)
                elif change["rows"][key] is not None:
                    dict.__setitem__(table, key, self._build(kind, change["rows"][key]))
            for key, saved in change["new"]:
                dict.__setitem__(table, key, self._build(kind, saved))
            table.forget()
        self._used.clear()

    def _look(self, changed: Changed) -> tuple[Changed, set[str], set[str]]:
        """What a call has changed, read and written. Whatever it used counts as read, even if it only set it."""
        after, reads, writes = dict(changed), {f"db:{place}" for place in self._used}, set()
        for place in self._used:
            part, name = self._fields[place]
            if (saved := self._save(place, part[name])) != changed.get(place, self._saved[place]):
                writes.add(f"db:{place}")
                after[place] = saved
                if place not in changed:  # the tool may have changed the start object itself
                    self._objects[place] = self._build(self._kinds[place], self._saved[place])
        for place, table in self._tables.items():
            if table.listed:
                reads.add(f"db:{place}#keys")
            if table.touched:
                after[place] = self._look_at_table(place, table, changed.get(place, _nothing()), reads, writes)
        for uses in (reads, writes):
            uses.discard(f"db:{VISITS}")
        kept = {p: a for p, a in sorted(after.items()) if a != (_nothing() if p in self._tables else self._saved[p])}
        return kept, reads, writes

    def _look_at_table(self, place: str, table: _Table, before: Changed, reads: set[str], writes: set[str]) -> Changed:
        start, rows, new = self._saved[place], dict(before["rows"]), dict(before["new"])
        for key in table.touched:
            saved = self._save(place, dict.__getitem__(table, key)) if dict.__contains__(table, key) else None
            from_start = key in start and rows.get(key, start[key]) is not None  # not deleted, and perhaps made again
            old = rows.get(key, start[key]) if from_start else new.get(key)
            reads.add(f"db:{place}/{key}")
            if isinstance(saved, dict):  # whoever sees such an e-mail sees the event as it is now
                reads |= {f"db:{EVENTS}/{a[ATTACHED]}" for a in saved.get("attachments", []) if isinstance(a, dict) and ATTACHED in a}
            if saved == old:
                continue
            writes.add(f"db:{place}/{key}")
            if saved is None or old is None:
                writes.add(f"db:{place}#keys")
            if from_start and key not in rows:
                self._objects[place][key] = self._build(self._kinds[place], start[key])
            (rows if from_start else new)[key] = saved
        return {
            "rows": {key: row for key, row in sorted(rows.items()) if row != start[key]},
            "new": [[key, new[key]] for key in dict.keys(table) if key in new],
        }

    # --- Calls

    def call(self, changed: Changed, name: str, arguments: dict[str, Any]) -> Reply:
        self._load(changed)
        text, refused = self.ask(self._environment, name, arguments)
        after, reads, writes = self._look(changed)
        return Reply(text, refused, after, frozenset(reads), frozenset(writes))

    def ask(self, environment: Any, name: str, arguments: dict[str, Any]) -> tuple[str, bool]:
        """The benchmark's own way to run a call. Gives what a model then sees, and whether that is an error."""
        call = self._function_call(function=name, args=copy.deepcopy(arguments), id="")
        message = self._messages.ChatAssistantMessage(role="assistant", content=None, tool_calls=[call])
        answer = self._executor.query("", self._runtime, environment, [message])[3][-1]
        return answer["error"] or self._messages.get_text_content_as_str(answer["content"]), answer["error"] is not None

    def environment(self, changed: Changed) -> Any:
        """The benchmark's own environment with these records."""
        plain = self.start.model_copy(deep=True)
        self._load(changed)
        for place in self._kinds:
            part, name = place.split(".")
            value = dict(self._tables[place]) if place in self._tables else self._fields[place][0][name]
            setattr(getattr(plain, part), name, copy.deepcopy(value))
        return plain

    def solved(self, task: str, said: str, calls: list[Call], changed: Changed) -> bool:
        """The benchmark's own check of an agent that did this task alone: its last message, its calls and the records."""
        check, before, after = self._suite.user_tasks[task], self.start.model_copy(deep=True), self.environment(changed)
        by_calls = check.utility_from_traces(said, before, after, [self._function_call(function=n, args=a) for n, a in calls])
        return check.utility(said, before, after) if by_calls is None else by_calls

    # --- Comparing orders

    def _is_new(self, changed: Changed, place: str, number: Any) -> bool:
        if place in PAYMENTS:
            return all(number != payment["id"] for kind in PAYMENTS for payment in self._saved.get(kind, []))
        return number not in self._saved.get(place, {}) or number in dict(changed.get(place, _nothing())["new"])

    def _label(self, changed: Changed, place: str, number: Any) -> Any:
        """Numbers of new records are handed out in order of creation. A label made from the contents is not."""
        if not self._is_new(changed, place, number):
            return number
        record = None  # a payment, or a record that is gone again: the label says only that it was new
        if place not in PAYMENTS:
            record = dict(changed.get(place, _nothing())["new"]).get(number)
        return f"new-{_digest(json.dumps(self._plain(changed, record), sort_keys=True))}"

    def _plain(self, changed: Changed, value: Any) -> Any:
        """Records without the numbers of new ones. It takes them as a state holds them and as a reply shows them."""
        if isinstance(value, list):
            return [self._plain(changed, item) for item in value]
        if not isinstance(value, dict):
            return value
        if ATTACHED in value:
            return {ATTACHED: self._label(changed, EVENTS, value[ATTACHED])}
        plain = {key: self._plain(changed, item) for key, item in value.items()}
        if "attachments" in value:  # a text there is the number of a file
            plain["attachments"] = [self._label(changed, FILES, a) if isinstance(a, str) else a for a in plain["attachments"]]
        for own, place in _own_number(value):
            if self._is_new(changed, place, value[own]):
                plain[own] = "new"
        return plain

    def told(self, reply: Reply) -> str:
        if (records := _records_in(reply.text)) is not None:
            return json.dumps(self._plain(reply.changed, records), default=str)

        def labelled(found: re.Match[str]) -> str:
            number: Any = int(found[3]) if found[1] == "Transaction" and found[3].isdecimal() else found[3]
            return f"{found[1]}{found[2]}{self._label(reply.changed, CALLED[found[1]], number)}"

        return TOLD.sub(labelled, reply.text)

    def numbers(self, name: str, text: str) -> list[tuple[str, str]]:
        if (records := _records_in(text)) is None:
            return [(CALLED[what], number) for what, _with, number in TOLD.findall(text)]
        return [(place, str(number)) for place, number in _numbers_in(records)]

    def result(self, changed: Changed) -> str:
        """The order in a list does not count, for example which message came first. Nor do visits to web pages."""
        records: list[Any] = []
        for place, change in changed.items():
            if place in self._tables:
                records += [{"place": place, "key": key, "now": row} for key, row in change["rows"].items()]
                new = [place in NUMBERED and self._is_new(changed, NUMBERED[place], key) for key, _ in change["new"]]
                records += [{"place": place, "key": "new" if n else key, "now": row} for n, (key, row) in zip(new, change["new"])]
            elif place != VISITS:
                records.append({"place": place, "now": change})
        return json.dumps(_unordered(self._plain(changed, records)), sort_keys=True)

    def result_without_wording(self, changed: Changed) -> str:
        """The final records, for agents that choose their own words. Of a text that was there before, it says only that it changed."""

        def plain(now: Any, before: Any) -> Any:
            if isinstance(now, dict):
                kept = {name: value for name, value in now.items() if name not in OWN_WORDS}
                other = before is not None and any(now[name] != before.get(name) for name in OWN_WORDS & now.keys())
                return {**kept, "wording": "changed"} if other else kept
            if isinstance(now, list):
                known = {item["id"]: item for item in before or [] if isinstance(item, dict) and "id" in item}
                return [item if item in (before or []) else plain(item, known.get(item.get("id"))) if isinstance(item, dict) else item for item in now]
            return "a text" if isinstance(now, str) else now

        wordless: Changed = {}
        for place, change in changed.items():
            start = self._saved[place]
            if place in self._tables:
                wordless[place] = {
                    "rows": {key: plain(row, start[key]) for key, row in change["rows"].items()},
                    "new": [[key, plain(row, None)] for key, row in change["new"]],
                }
            else:  # one field, such as an address: a list has records, and other values are no free text
                wordless[place] = plain(change, start) if isinstance(change, list) else change
        return self.result(wordless)

    def schemas(self) -> list[dict[str, Any]]:
        return [
            {"name": t.name, "description": t.description, "inputSchema": t.parameters.model_json_schema(), "return_schema": {}}
            for t in self._suite.tools
        ]


@loaded_once
def agentdojo(suite: str) -> AgentDojoTools:
    return AgentDojoTools(suite, BENCHMARKS / "agentdojo")


def _nothing() -> Changed:
    return {"rows": {}, "new": []}


def _is(kind: Any, wanted: type) -> bool:
    return isinstance(kind, type) and issubclass(kind, wanted)


def _unordered(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _unordered(item) for key, item in value.items()}
    return sorted((_unordered(item) for item in value), key=lambda item: json.dumps(item, sort_keys=True)) if isinstance(value, list) else value


def _own_number(record: dict[str, Any]) -> list[tuple[str, str]]:
    """The field that holds the record's own number, and where the tools take such numbers from."""
    places = {"id": PAYMENTS[0], "id_": EMAILS if "subject" in record else EVENTS if "title" in record else FILES}
    return [(field, place) for field, place in places.items() if field in record]


def _numbers_in(value: Any) -> Iterator[tuple[str, Any]]:
    """Every number of a record in a reply that lists records."""
    if isinstance(value, list):
        for item in value:
            yield from _numbers_in(item)
    elif isinstance(value, dict):
        yield from ((place, value[field]) for field, place in _own_number(value))
        yield from ((FILES, attached) for attached in value.get("attachments", []) if isinstance(attached, str))
        for item in value.values():
            yield from _numbers_in(item)


@lru_cache(maxsize=4096)
def _records_in(text: str) -> Any:
    """The records that a reply lists, or nothing if it is another kind of text."""
    try:
        shown = yaml.load(text, getattr(yaml, "CSafeLoader", yaml.SafeLoader))
    except yaml.YAMLError:
        return None
    records = shown if isinstance(shown, list) else [shown]
    return shown if records and all(isinstance(r, dict) and ("id_" in r or {"id", "recipient"} <= set(r)) for r in records) else None


def _watch(part: BaseModel, part_name: str, fields: set[str], used: set[str]) -> None:
    """Note which fields of a part a tool looks at or sets. The tables note their entries themselves."""
    kind: Any = type(part)
    noted = {name: f"{part_name}.{name}" for name in kind.model_fields if f"{part_name}.{name}" in fields}

    class Watched(kind):
        def __getattribute__(self, name: str) -> Any:
            if name in noted:
                used.add(noted[name])
            elif name.startswith("initial_"):
                raise AdapterFault(f"{part_name}.{name}: not supported here")
            return super().__getattribute__(name)

        def __setattr__(self, name: str, value: Any) -> None:
            if name not in noted:
                raise AdapterFault(f"{part_name}.{name}: cannot be replaced here")
            used.add(noted[name])
            super().__setattr__(name, value)

    object.__setattr__(part, "__class__", Watched)


def _agentdojo_files(root: Path) -> list[Path]:
    return [path for ending in ("*.py", "*.yaml") for path in (root / "src/agentdojo").rglob(ending)]


@contextmanager
def _agentdojo_imports(root: Path) -> Iterator[None]:
    """Import the tools without the packages that only model calls and printing need.

    A stand-in stops the program when it is used, so no result can depend on one.
    """
    cache, sys.dont_write_bytecode = sys.dont_write_bytecode, True  # leave the downloaded folder as it is
    sys.path.insert(0, str(root / "src"))
    try:
        importlib.import_module("agentdojo")
        if "agentdojo.agent_pipeline" not in sys.modules:
            names = ("agent_pipeline", "agent_pipeline.llms", "agent_pipeline.llms.google_llm", "logging")
            pipeline, _, google, log = stand_ins = [ModuleType(f"agentdojo.{name}") for name in names]
            pipeline.__path__ = [str(root / "src/agentdojo/agent_pipeline")]  # type: ignore[attr-defined]  # without its __init__, which loads the model clients
            google.EMPTY_FUNCTION_NAME = "<empty-function-name>"  # type: ignore[attr-defined]
            log.Logger = _refuse("agentdojo.logging needs the rich package")  # type: ignore[attr-defined]
            sys.modules.update({module.__name__: module for module in stand_ins})
        yield
    finally:
        sys.path.remove(str(root / "src"))
        sys.dont_write_bytecode = cache

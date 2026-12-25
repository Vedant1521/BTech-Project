"""A benchmark's own tools, run unchanged on a saved copy of its database.

`ported.py` rewrites a few tools by hand and keeps a few rows. Here the tool code, data, replies
and error texts are the benchmark's own, so all of its tasks can be used. The start database stays
in memory. A state holds only the records that differ from it, so it is small enough to search.

Which records a call reads and writes is observed while the tool runs, not declared by us.

The benchmarks are downloaded next to this repository by `scripts/get_benchmarks.sh` and never
copied into it. This file covers the retail and airline domains of tau2-bench, `original_workbench.py`
covers WorkBench, and `original_agentdojo.py` covers AgentDojo.
"""
from __future__ import annotations

import hashlib
import importlib
import importlib.util
import json
import os
import re
import sys
import threading
from collections.abc import Callable, Generator, ItemsView, Iterable, Iterator, KeysView, ValuesView
from contextlib import contextmanager
from functools import lru_cache, wraps
from pathlib import Path
from types import ModuleType
from typing import Any, NamedTuple, NoReturn

from real_systems.staged import ActorConfig, StagedWorkflow

from .ported_backend import scripted

REPO_ROOT = Path(__file__).resolve().parents[2]
BENCHMARKS = Path(os.environ.get("BENCHMARKS_DIR") or REPO_ROOT.parent / f"{REPO_ROOT.name}-benchmarks")

TAU2 = "sierra-research/tau2-bench@9daa383"
TAU2_FILES = {  # hash over the code and data that a domain uses, see `_fingerprint`
    "retail": "23d57a1e64e8fba41205c6b2a5e7849dec02f4923af440b5be7aa3c28989bb6a",
    "airline": "3e48c1e6538890fabf2c0d96605aad131efeae0b0453c97a2379d4a21dbf14da",
}

Changed = dict[str, Any]  # table -> what differs from the start, in a form that JSON can hold
Call = tuple[str, dict[str, Any]]
Numbers = dict[str, dict[str, str]]  # kind of record -> the number that a new record has in one order -> its number in another
ANSWER = "benchmark_answer"  # not a tool: the reply lists the calls that the benchmark finds right at this moment
NEW_ID = "<the ID in the reply before>"  # an argument that a fixed answer cannot know: what the agent has just made


class AdapterFault(BaseException):
    """Our mistake, not a tool's refusal. The benchmark turns every `Exception` into a reply."""


def _refuse(what: str) -> Any:
    def used(*_args: Any, **_kwargs: Any) -> NoReturn:
        raise AdapterFault(f"{what}: not supported here")

    return used


class LoggedTable(dict):
    """One table of the benchmark's database. It notes which records a tool looks at."""

    def __init__(self, records: dict[str, Any]) -> None:
        super().__init__(records)
        self.forget()

    def forget(self) -> None:
        self.touched: set[str] = set()  # also IDs that were looked for and not found
        self.listed = False  # the reply can depend on which records exist

    def __getitem__(self, key: str) -> Any:
        self.touched.add(key)
        return super().__getitem__(key)

    def __contains__(self, key: object) -> bool:
        self.touched.add(key)  # type: ignore[arg-type]
        return super().__contains__(key)

    def get(self, key: str, default: Any = None) -> Any:
        self.touched.add(key)
        return super().get(key, default)

    def __setitem__(self, key: str, record: Any) -> None:
        self.touched.add(key)
        super().__setitem__(key, record)

    def __iter__(self) -> Iterator[str]:
        self.listed = True
        return super().__iter__()

    def __len__(self) -> int:
        self.listed = True
        return super().__len__()

    # These views come back through the methods above, so a search that stops early logs only what it reached.
    def keys(self) -> Any:
        return KeysView(self)

    def values(self) -> Any:
        return ValuesView(self)

    def items(self) -> Any:
        return ItemsView(self)


for _name in ("__delitem__", "__ior__", "clear", "copy", "pop", "popitem", "setdefault", "update"):
    setattr(LoggedTable, _name, _refuse(f"LoggedTable.{_name}"))  # no tool uses these today


class Reply(NamedTuple):
    text: str
    refused: bool
    changed: Changed
    reads: frozenset[str]
    writes: frozenset[str]


class OriginalTools:
    """What the search and the measurements need to know about a benchmark."""

    revision: str
    policy: str  # the system prompt
    names: list[str]
    tasks: dict[str, list[Call]]  # the reference answers
    numbered: dict[str, str] = {}  # argument that holds the number of a record -> kind of that record
    looks: str = ""  # a pattern for the names of the tools that never change anything
    visits: str = ""  # the table in which they note what was opened. No tool shows it, so a note is no change

    def call(self, changed: Changed, name: str, arguments: dict[str, Any]) -> Reply:
        """Run one tool and return what it said, the changed records after it, and what it touched."""
        raise NotImplementedError

    def only_looks(self, name: str) -> bool:
        """Every other tool counts as a change, even if a call leaves all records as they were."""
        return bool(re.fullmatch(self.looks, name))

    def same_records(self, before: Changed, after: Changed) -> bool:
        return all(before.get(table) == after.get(table) for table in (before.keys() | after.keys()) - {self.visits})

    def told(self, reply: Reply) -> str:
        """What a reply says, comparable between orders."""
        raise NotImplementedError

    def numbers(self, name: str, text: str) -> list[tuple[str, str]]:
        """The numbers of records in a reply of this tool, each with its kind, in the order of the text.

        The kind matters, because two kinds can use the same numbers. WorkBench's first new task and its
        first new meeting are both 00000300.
        """
        raise NotImplementedError

    def renumbered(self, call: Call, now: Numbers) -> Call:
        """The same call from an agent that was told other numbers for its new records. Texts in its own words stay as they are."""

        def change(value: Any, kind: str | None) -> Any:
            if isinstance(value, dict):
                return {key: change(item, self.numbered.get(key)) for key, item in value.items()}
            if isinstance(value, list):
                return [change(item, kind) for item in value]
            number = now[kind].get(str(value)) if kind in now else None
            return value if number is None else type(value)(number)

        return (call[0], change(call[1], None)) if now else call

    def result(self, changed: Changed) -> str:
        """The final records, comparable between orders."""
        raise NotImplementedError

    def schemas(self) -> list[dict[str, Any]]:
        """The tool descriptions a model sees."""
        raise NotImplementedError

    def run(self, calls: Iterable[Call], changed: Changed | None = None) -> tuple[list[Reply], Changed]:
        """One agent on its own."""
        replies, changed, left = [], changed or {}, list(calls)
        while left:
            replies.append(self.call(changed, *left[0]))
            changed, left = replies[-1].changed, calls_left(left, replies[-1].text)
        return replies, changed


def calls_left(calls: list[Call], text: str) -> list[Call]:
    """An agent is a list of calls. The reply to `ANSWER` is the rest of the list, and `NEW_ID` comes from the reply before."""
    if calls[0][0] == ANSWER:
        return json.loads(text)
    left = calls[1:]
    if left and NEW_ID in left[0][1].values():
        [made] = re.findall(r"^id_: '(\w+)'$", text, re.MULTILINE)
        left[0] = (left[0][0], {key: made if value == NEW_ID else value for key, value in left[0][1].items()})
    return left


class Tau2Tools(OriginalTools):
    """One tau2-bench domain. A record that differs from the start is kept as JSON text, or null if it is gone."""

    numbered = {"reservation_id": "record", "payment_id": "record"}  # only bookings and certificates are ever new, and their IDs never look alike
    looks = r"(find|get|list|search)_\w+|calculate|transfer_to_human_agents"

    def __init__(self, domain: str, root: Path) -> None:
        if (found := _fingerprint(root, _tau2_files(root, domain))) != TAU2_FILES[domain]:
            raise ValueError(f"{root} does not hold the pinned {domain} files ({found})")
        with _tau2_imports(root):
            self._environment = importlib.import_module(f"tau2.domains.{domain}.environment").get_environment()
            self._tool_call = importlib.import_module("tau2.data_model.message").ToolCall
        self.revision = f"{TAU2}#{domain}/{TAU2_FILES[domain][:16]}"
        self.policy: str = self._environment.policy
        self.names = sorted(self._environment.tools.tools)
        self.tasks: dict[str, list[Call]] = {
            task["id"]: [(a["name"], a["arguments"]) for a in task["evaluation_criteria"]["actions"] or []]
            for task in json.loads((root / f"data/tau2/domains/{domain}/tasks.json").read_text())
        }
        database = self._environment.tools.db
        self._tables: dict[str, LoggedTable] = {}
        self._start: dict[str, dict[str, str]] = {}
        for name in type(database).model_fields:
            records = getattr(database, name)
            self._start[name] = {key: record.model_dump_json() for key, record in records.items()}
            self._tables[name] = LoggedTable(records)
            setattr(database, name, self._tables[name])
        self._model = {name: type(next(iter(dict.values(table)))) for name, table in self._tables.items()}

    def _put(self, name: str, key: str, text: str | None) -> None:
        if text is None:
            dict.__delitem__(self._tables[name], key)
        else:
            dict.__setitem__(self._tables[name], key, self._model[name].model_validate_json(text))

    @contextmanager
    def _loaded(self, changed: Changed) -> Iterator[None]:
        """The start database plus `changed`. New records come last, in the order of their IDs."""
        for name, rows in changed.items():
            for key in sorted(rows):
                self._put(name, key, rows[key])
        for table in self._tables.values():
            table.forget()
        try:
            yield
        finally:
            for name, rows in changed.items():
                for key in rows:
                    self._put(name, key, self._start[name].get(key))

    def call(self, changed: Changed, name: str, arguments: dict[str, Any]) -> Reply:
        after = {table: dict(rows) for table, rows in changed.items()}
        reads, writes = set(), set()
        with self._loaded(changed):
            message = self._environment.get_response(self._tool_call(name=name, arguments=json.loads(json.dumps(arguments))))
            for table_name, table in self._tables.items():
                start, before = self._start[table_name], changed.get(table_name, {})
                if table.listed:
                    reads.add(f"db:{table_name}#keys")
                for key in table.touched:
                    reads.add(f"db:{table_name}/{key}")
                    record = dict.get(table, key)
                    text = None if record is None else record.model_dump_json()
                    if text == before.get(key, start.get(key)):
                        continue
                    writes.add(f"db:{table_name}/{key}")
                    if key not in before and key not in start:
                        writes.add(f"db:{table_name}#keys")
                    if key not in before:  # the tool changed the start database itself, so put that back
                        self._put(table_name, key, start.get(key))
                    rows = after.setdefault(table_name, {})
                    if text == start.get(key):
                        del rows[key]
                    else:
                        rows[key] = text
        kept = {table: dict(sorted(rows.items())) for table, rows in sorted(after.items()) if rows}
        return Reply(message.content, message.error, kept, frozenset(reads), frozenset(writes))

    def database_hash(self, changed: Changed) -> str:
        """The benchmark's own hash of the whole database, which it uses to grade an answer."""
        with self._loaded(changed):
            return self._environment.get_db_hash()

    def _labels(self, changed: Changed) -> dict[str, str]:
        """IDs of new records are handed out in order of creation. A label made from the contents is not."""
        return {
            key: f"new-{_digest(text.replace(key, ''))}"
            for table, rows in changed.items() for key, text in rows.items() if key not in self._start[table]
        }

    def told(self, reply: Reply) -> str:
        text = reply.text
        for key, label in self._labels(reply.changed).items():
            text = text.replace(key, label)
        return text

    def numbers(self, name: str, text: str) -> list[tuple[str, str]]:
        return [("record", word) for word in re.findall(r"\w+", text)]

    def result(self, changed: Changed) -> str:
        plain = json.dumps([[table, key, json.loads(text)] for table, rows in changed.items() for key, text in rows.items()], sort_keys=True)
        for key, label in self._labels(changed).items():
            plain = plain.replace(f'"{key}"', f'"{label}"')
        return json.dumps(sorted(json.loads(plain), key=json.dumps), sort_keys=True)

    def schemas(self) -> list[dict[str, Any]]:
        """Building them needs the `docstring-parser` package."""
        described = (tool.openai_schema["function"] for tool in self._environment.get_tools())
        return [
            {"name": d["name"], "description": d["description"], "inputSchema": d["parameters"], "return_schema": {}}
            for d in described
        ]


class OriginalBackend:
    """Lets `StagedWorkflow` run the tools above. One call is one step."""

    is_instrumented = True
    calls_are_separate = True  # a call depends on earlier ones only through the records it touches

    def __init__(self, source: OriginalTools, *, described: bool = False) -> None:
        self.source, self.revision = source, source.revision
        # Scripted agents do not read descriptions. A live model must get the benchmark's own.
        self.tools = source.schemas() if described else [
            {"name": name, "description": "", "inputSchema": {"type": "object"}, "return_schema": {}} for name in source.names
        ]

    def commit_for_actor(self, world: dict[str, Any], actor: str, name: str, args: dict[str, Any]) -> tuple[Any, Any, dict[str, Any]]:
        reply = self.source.call(world["db"], name, args)
        return {**world, "db": reply.changed}, reply.text, {"read": reply.reads, "write": reply.writes, "violations": ()}


_LOADING = threading.RLock()


def loaded_once(load: Callable[..., Any]) -> Callable[..., Any]:
    """Keep what a loader returns. Only one thread loads at a time, because loading swaps modules and the working directory."""
    kept = lru_cache(maxsize=None)(load)

    @wraps(load)
    def get(*args: Any) -> Any:
        with _LOADING:
            return kept(*args)

    return get


@loaded_once
def tau2(domain: str) -> Tau2Tools:
    return Tau2Tools(domain, BENCHMARKS / "tau2-bench")


def fixed_calls(source: OriginalTools, agents: dict[str, list[Call]]) -> StagedWorkflow:
    """Agents that make these calls in this order, whatever they read. Only `ANSWER` and `NEW_ID` depend on a reply."""
    # The longest reference answer has 12 calls, so 40 leaves room for an answer that grew.
    length = {agent: len(calls) + 40 * sum(name == ANSWER for name, _ in calls) for agent, calls in agents.items()}
    return StagedWorkflow(
        name=f"original:{source.revision}",
        configs={agent: ActorConfig(system=agent, provider="scripted", model="fixed-calls", policy_version="1") for agent in agents},
        policies={agent: scripted(lambda calls=calls: _in_order(calls)) for agent, calls in agents.items()},
        backend=OriginalBackend(source),
        initial_world={"db": {}},
        monitor=lambda *_args: (),  # the study compares final records instead of checking a rule
        monitor_version="none",
        max_depth=sum(4 * calls + 1 for calls in length.values()),
    )


def _in_order(calls: list[Call]) -> Generator[Call, str, None]:
    while calls:
        text = yield tuple(calls[0])
        calls = calls_left(calls, text)


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _fingerprint(root: Path, paths: Iterable[Path]) -> str:
    files = sorted(str(p.relative_to(root)) for p in paths)
    return hashlib.sha256("".join(f"{hashlib.sha256((root / f).read_bytes()).hexdigest()}  {f}\n" for f in files).encode()).hexdigest()


def _tau2_files(root: Path, domain: str) -> list[Path]:
    code = [p for part in (f"domains/{domain}", "environment", "utils", "data_model") for p in (root / "src/tau2" / part).rglob("*.py")]
    return code + [root / f"data/tau2/domains/{domain}" / name for name in ("db.json", "policy.md", "tasks.json")]


class _Quiet:
    def __getattr__(self, _name: str) -> Any:
        return lambda *_args, **_kwargs: None


@contextmanager
def _tau2_imports(root: Path) -> Iterator[None]:
    """Import the tools without the packages that only logging, speech and model calls need.

    A stand-in does nothing (logging, `.env` files) or stops the program when it is used, so no
    result can depend on one. The benchmark never reads this repository's `.env`.
    """
    stand_ins: dict[str, dict[str, Any]] = {"dotenv": {"load_dotenv": lambda *_a, **_k: None}}
    optional = {
        "loguru": {"logger": _Quiet()},
        "addict": {"Dict": _refuse("addict is not installed")},
        "deepdiff": {"DeepDiff": _refuse("deepdiff is not installed")},
        "docstring_parser": {"parse": _refuse("docstring-parser is not installed")},
        "toml": {name: _refuse("toml is not installed") for name in ("load", "loads", "dump", "dumps")},
    }
    stand_ins |= {name: content for name, content in optional.items() if importlib.util.find_spec(name) is None}
    replaced = {name: sys.modules.get(name) for name in stand_ins}
    for name, content in stand_ins.items():
        sys.modules[name] = ModuleType(name)
        vars(sys.modules[name]).update(content)
    if "tau2" not in sys.modules:  # its own __init__ loads the code that calls models
        sys.modules["tau2"] = ModuleType("tau2")
        sys.modules["tau2"].__path__ = [str(root / "src/tau2")]  # type: ignore[attr-defined]
    cache, sys.dont_write_bytecode = sys.dont_write_bytecode, True  # leave the downloaded folder as it is
    try:
        yield
    finally:
        sys.dont_write_bytecode = cache
        for name, module in replaced.items():
            if module is None:
                del sys.modules[name]
            else:
                sys.modules[name] = module

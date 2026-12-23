"""Shared-record tool backend for the workflows adapted from public benchmarks.

State is a set of tables of JSON records. Every access goes through `Records`, which logs
the fields a call touched and checks two hazards the same way for every workflow:

- stale_write: an agent changes a record that changed after the agent last saw it.
- refused_write: a call that changes state is refused. No task's calls are refused when it runs alone.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Callable, Generator

from exhaustive_ref.engine import ViolationSignature
from real_systems.tracing import AccessRecorder, TrackedDict, unwrap_tracked

Call = tuple[str, dict[str, Any]]
Agent = Callable[[], Generator[Call, Any, None]]


class Refused(Exception):
    """A tool declines a call. `reply` is what the agent is told."""

    def __init__(self, reply: Any) -> None:
        super().__init__(str(reply))
        self.reply = reply


def error(message: str) -> Refused:
    return Refused({"error": message})


@dataclass(frozen=True)
class Tool:
    run: Callable[..., Any]
    about: str
    args: dict[str, str]  # argument name -> JSON type; a trailing "?" marks it optional
    writes: bool = False

    def schema(self, name: str) -> dict[str, Any]:
        properties = {a: {"type": kind.rstrip("?")} for a, kind in self.args.items()}
        for prop in properties.values():
            if prop["type"] == "array":  # model providers reject an array without an item type
                prop["items"] = {"type": "string"}
        required = [a for a, kind in self.args.items() if not kind.endswith("?")]
        return {
            "name": name,
            "description": self.about,
            "inputSchema": {"type": "object", "properties": properties, "required": required, "additionalProperties": False},
            "return_schema": {},
        }


def _digest(record: Any) -> str:
    return hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()[:16]


class Records:
    """Logged access to the shared tables for one call by one agent.

    `fixed` holds tables that no tool can change. They stay out of the searched state.
    """

    def __init__(
        self, tables: dict[str, Any], seen: dict[str, str], recorder: AccessRecorder, fixed: dict[str, Any] | None = None
    ) -> None:
        self._world, self._fixed, self._seen, self._log = tables, fixed or {}, seen, recorder
        self._raw = {**self._fixed, **tables}
        self._tables = TrackedDict(self._raw, recorder, prefix="db:")
        self.stale: list[str] = []

    def _writable(self, table: str) -> None:
        if table in self._fixed:
            raise TypeError(f"{table} is declared as fixed")

    def has(self, table: str, key: str) -> bool:
        return key in self._tables[table]

    def keys(self, table: str) -> list[str]:
        """Which records exist, without reading their contents."""
        self._log.record_read(f"db:{table}#keys")
        return list(self._raw[table])

    def rows(self, table: str) -> dict[str, dict[str, Any]]:
        self.keys(table)
        return {key: unwrap_tracked(self._tables[table][key]) for key in list(self._tables[table])}

    def field(self, table: str, key: str, name: str) -> Any:
        return unwrap_tracked(self._tables[table][key][name])

    def get(self, table: str, key: str) -> dict[str, Any]:
        return unwrap_tracked(self._tables[table][key])

    def show(self, table: str, key: str) -> dict[str, Any]:
        """Read a record that the reply reveals to the agent."""
        record = self.get(table, key)
        self._seen[f"{table}/{key}"] = _digest(record)
        return record

    def _check_stale(self, table: str, key: str) -> bool:
        path = f"{table}/{key}"
        if path in self._seen and self._seen[path] != _digest(self.get(table, key)):
            self.stale.append(path)
        return path in self._seen

    def insert(self, table: str, key: str, record: dict[str, Any]) -> None:
        self._writable(table)
        if key in self._raw[table]:
            raise ValueError(f"{table}/{key} already exists")
        self._log.record_write(f"db:{table}#keys")
        self._tables[table][key] = record
        self._seen[f"{table}/{key}"] = _digest(record)

    def update(self, table: str, key: str, **fields: Any) -> None:
        self._writable(table)
        known = self._check_stale(table, key)
        for name, value in fields.items():
            self._tables[table][key][name] = value
        if known:
            self.show(table, key)

    def delete(self, table: str, key: str) -> None:
        self._writable(table)
        if self._check_stale(table, key):
            del self._seen[f"{table}/{key}"]
        self._log.record_write(f"db:{table}#keys")
        del self._tables[table][key]

    def create_table(self, table: str) -> None:
        self._tables[table] = {}
        self._world[table] = self._raw[table]


class RecordBackend:
    """Runs the tools above under `StagedWorkflow`. One call is one atomic step."""

    is_instrumented = True
    calls_are_separate = True  # what an agent has seen changes only with records that the footprint lists

    def __init__(self, workflow: str, revision: str, tools: dict[str, Tool], fixed: dict[str, Any]) -> None:
        self.workflow, self._tools, self._fixed = workflow, tools, fixed
        self.revision = f"{revision}/{_digest(fixed)}"  # binds the data that the state leaves out
        self.tools = [tool.schema(name) for name, tool in tools.items()]

    def commit_for_actor(self, world: dict[str, Any], actor: str, name: str, args: dict[str, Any]) -> tuple[Any, Any, dict[str, Any]]:
        recorder, tool = AccessRecorder(), self._tools[name]
        db = Records(world["db"], world["seen"][actor], recorder, self._fixed)
        hazards = []
        try:
            result = tool.run(db, **args)
        except Refused as refusal:
            result = refusal.reply
            if tool.writes:
                hazards.append(("refused_write", name))
        hazards += [("stale_write", path) for path in db.stale]
        log = recorder.to_footprint()
        return world, result, {
            "read": log.reads,
            "write": log.writes,
            "glob": log.globs,
            "violations": tuple(ViolationSignature(self.workflow, kind, actor, detail) for kind, detail in hazards),
        }


def scripted(agent: Agent) -> Callable[[dict[str, Any]], list[dict[str, Any]]]:
    """Turn a generator of calls into a policy that sees only the delivered replies."""

    def policy(request: dict[str, Any]) -> list[dict[str, Any]]:
        run = agent()
        try:
            call = next(run)
            for message in request["messages"]:
                call = run.send(message["result"])
        except StopIteration:
            return []
        return [{"name": call[0], "arguments": call[1]}]

    return policy

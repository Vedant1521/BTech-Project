"""Three-scope dynamic read/write/glob/guard/monitor footprint tracer.

Provides lightweight tracked container proxies (`TrackedMapping`, `TrackedSet`) and
`TraceRecorder` so transition logic, guards, and safety monitors automatically
record canonical field reads, writes, wildcard globs, algebraic ops, and
deliveries without hand-coded dependency strings.
"""
from __future__ import annotations

from collections.abc import Iterator, Mapping, MutableMapping, MutableSet, Set
from contextlib import contextmanager
from copy import deepcopy
from typing import Any

from dpor_explorer.models import EventFootprint


class TraceRecorder:
    """Collects reads, writes, globs, guard reads, monitor reads, and deliveries."""

    def __init__(self) -> None:
        self.reads: set[str] = set()
        self.writes: set[str] = set()
        self.guard_reads: set[str] = set()
        self.monitor_reads: set[str] = set()
        self.globs: set[str] = set()
        self.algebraic_ops: list[tuple[str, str, Any]] = []
        self.deliveries: list[tuple[str, Any]] = []
        self.instrumented: bool = True
        self._scope: str = "transition"

    @contextmanager
    def scope(self, name: str):
        if name not in ("transition", "guard", "monitor"):
            raise ValueError(f"Unknown trace scope {name!r}")
        prev = self._scope
        self._scope = name
        try:
            yield self
        finally:
            self._scope = prev

    def record_read(self, key: str) -> None:
        if self._scope == "guard":
            self.guard_reads.add(key)
        elif self._scope == "monitor":
            self.monitor_reads.add(key)
        else:
            self.reads.add(key)

    def record_write(self, key: str) -> None:
        if self._scope != "transition":
            # Guards and monitors must remain read-only; mutating inside one forces conservative handling.
            self.instrumented = False
        self.writes.add(key)

    def record_glob(self, pattern: str) -> None:
        self.globs.add(pattern)
        self.record_read(pattern)

    def record_algebraic(self, op_kind: str, target: str, value: Any) -> None:
        self.algebraic_ops.append((op_kind, target, value))

    def record_delivery(self, recipient: str, payload: Any) -> None:
        self.deliveries.append((recipient, payload))

    def mark_uninstrumented(self) -> None:
        self.instrumented = False

    def to_footprint(
        self,
        action_tag: str,
        *,
        coarse_reads: frozenset[str] | set[str] = (),
        coarse_writes: frozenset[str] | set[str] = (),
        recipient: str | None = None,
        deliveries: tuple[tuple[str, Any], ...] | None = None,
        complete_rw: bool = True,
    ) -> EventFootprint:
        final_deliveries = tuple(self.deliveries) if deliveries is None and self.deliveries else deliveries
        all_reads = frozenset(self.reads)
        all_writes = frozenset(self.writes)
        c_reads = frozenset(coarse_reads) if coarse_reads else all_reads | frozenset(self.globs)
        c_writes = frozenset(coarse_writes) if coarse_writes else all_writes
        return EventFootprint(
            coarse_reads=c_reads,
            coarse_writes=c_writes,
            field_reads=all_reads,
            field_writes=all_writes,
            lossy_final_writes=all_writes,
            certified_pair_tag=action_tag,
            instrumented=self.instrumented,
            recipient=recipient,
            deliveries=final_deliveries,
            guard_reads=frozenset(self.guard_reads),
            monitor_reads=frozenset(self.monitor_reads),
            globs=frozenset(self.globs),
            algebraic_ops=tuple(self.algebraic_ops),
            complete_rw=complete_rw and self.instrumented,
        )


class TrackedMapping(MutableMapping[str, Any]):
    """Read/write/glob tracking wrapper around nested dicts."""

    def __init__(
        self,
        data: dict[str, Any],
        recorder: TraceRecorder,
        *,
        prefix: str = "world",
        sep: str = ".",
        read_only: bool = False,
        aliases: Mapping[str, str] | None = None,
    ) -> None:
        self._data = data
        self._rec = recorder
        self._prefix = prefix
        self._sep = sep
        self._read_only = read_only
        self._aliases = dict(aliases or {})

    def _raw_key(self, k: str) -> str:
        base = f"{self._prefix}{self._sep}{k}" if self._prefix else str(k)
        return self._aliases.get(base, self._aliases.get(str(k), base))

    def _glob_key(self) -> str:
        return f"{self._prefix}{self._sep}*" if self._prefix else "*"

    def _wrap_child(self, k: str, val: Any) -> Any:
        sub_prefix = self._raw_key(k)
        if isinstance(val, dict):
            return TrackedMapping(
                val,
                self._rec,
                prefix=sub_prefix,
                sep=".",
                read_only=self._read_only,
                aliases=self._aliases,
            )
        if isinstance(val, set):
            return TrackedSet(val, self._rec, prefix=sub_prefix, read_only=self._read_only)
        return deepcopy(val) if self._read_only else val

    def __getitem__(self, key: str) -> Any:
        self._rec.record_read(self._raw_key(str(key)))
        return self._wrap_child(str(key), self._data[key])

    def get(self, key: str, default: Any = None) -> Any:
        self._rec.record_read(self._raw_key(str(key)))
        if key not in self._data:
            return default
        return self._wrap_child(str(key), self._data[key])

    def __contains__(self, key: object) -> bool:
        self._rec.record_read(self._raw_key(str(key)))
        return key in self._data

    def __setitem__(self, key: str, value: Any) -> None:
        if self._read_only:
            raise PermissionError(f"Read-only monitor/guard cannot mutate {self._raw_key(str(key))}")
        self._rec.record_write(self._raw_key(str(key)))
        self._data[key] = value

    def __delitem__(self, key: str) -> None:
        if self._read_only:
            raise PermissionError(f"Read-only monitor/guard cannot delete {self._raw_key(str(key))}")
        self._rec.record_write(self._raw_key(str(key)))
        del self._data[key]

    def __iter__(self) -> Iterator[str]:
        self._rec.record_glob(self._glob_key())
        return iter(self._data)

    def __len__(self) -> int:
        self._rec.record_glob(self._glob_key())
        return len(self._data)

    def raw_copy(self) -> dict[str, Any]:
        self._rec.record_glob(self._glob_key())
        return deepcopy(self._data)


class TrackedSet(MutableSet[Any]):
    """Read/write/glob tracking wrapper around sets (detects SET_ADD algebraic ops)."""

    def __init__(
        self,
        data: set[Any],
        recorder: TraceRecorder,
        *,
        prefix: str,
        read_only: bool = False,
    ) -> None:
        self._data = data
        self._rec = recorder
        self._prefix = prefix
        self._read_only = read_only

    def __contains__(self, item: object) -> bool:
        self._rec.record_read(f"{self._prefix}:{item}")
        return item in self._data

    def __iter__(self) -> Iterator[Any]:
        self._rec.record_glob(f"{self._prefix}:*")
        return iter(self._data)

    def __len__(self) -> int:
        self._rec.record_glob(f"{self._prefix}:*")
        return len(self._data)

    def add(self, value: Any) -> None:
        if self._read_only:
            raise PermissionError(f"Read-only scope cannot add to {self._prefix}")
        self._rec.record_write(f"{self._prefix}:{value}")
        self._rec.record_algebraic("SET_ADD", self._prefix, value)
        self._data.add(value)

    def discard(self, value: Any) -> None:
        if self._read_only:
            raise PermissionError(f"Read-only scope cannot discard from {self._prefix}")
        self._rec.record_write(f"{self._prefix}:{value}")
        self._data.discard(value)

"""Domain-agnostic resource, state, SQLite, filesystem, and HTTP tracers.

Provides automatic read/write footprint capture for arbitrary tools without
hand-annotated per-scenario footprint maps or hardcoded path/table regexes.
"""
from __future__ import annotations

import contextlib
import contextvars
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
from collections.abc import Iterator, MutableMapping, MutableSequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .gateway import TraceDerivedFootprint

_ACTIVE_FS_RECORDER: contextvars.ContextVar["_FsAuditState | None"] = contextvars.ContextVar(
    "_dpor_active_fs_recorder", default=None
)
_AUDIT_HOOK_INSTALLED = False


@dataclass
class _FsAuditState:
    root: Path
    reads: set[str]
    writes: set[str]


def _install_global_fs_audit_hook() -> None:
    global _AUDIT_HOOK_INSTALLED
    if _AUDIT_HOOK_INSTALLED:
        return

    def _hook(event: str, args: tuple[Any, ...]) -> None:
        rec = _ACTIVE_FS_RECORDER.get()
        if rec is None:
            return
        if event == "open" and len(args) >= 2:
            raw_path, mode = args[0], args[1]
            if not isinstance(raw_path, (str, bytes, os.PathLike)):
                return
            try:
                resolved = Path(os.fsdecode(raw_path)).resolve()
                rel = resolved.relative_to(rec.root).as_posix()
            except (OSError, ValueError):
                return
            if rel == ".git" or rel.startswith(".git/"):
                return
            mode_s = str(mode or "")
            is_write = any(ch in mode_s for ch in ("w", "a", "+", "x"))
            is_read = (not is_write) or ("+" in mode_s) or ("a" in mode_s)
            if not mode_s and len(args) >= 3 and isinstance(args[2], int):
                flags = args[2]
                write_flags = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
                is_write = bool(flags & write_flags)
                is_read = (flags & os.O_WRONLY) == 0 or bool(flags & os.O_RDWR)
            if is_write:
                rec.writes.add(f"fs:file:{rel}")
            if is_read:
                rec.reads.add(f"fs:file:{rel}")
        elif event in ("os.listdir", "os.scandir") and args:
            raw_path = args[0]
            if not isinstance(raw_path, (str, bytes, os.PathLike)):
                return
            try:
                resolved = Path(os.fsdecode(raw_path)).resolve()
                rel = resolved.relative_to(rec.root).as_posix()
            except (OSError, ValueError):
                return
            if rel == ".git" or rel.startswith(".git/"):
                return
            rec.reads.add(f"fs:dir:{rel}")

    sys.addaudithook(_hook)
    _AUDIT_HOOK_INSTALLED = True


class AccessRecorder:
    """Thread/context-local collector for read/write footprint tokens."""

    def __init__(self) -> None:
        self.reads: set[str] = set()
        self.writes: set[str] = set()
        self.details: list[str] = []

    def record_read(self, token: str) -> None:
        self.reads.add(token)

    def record_write(self, token: str) -> None:
        self.writes.add(token)

    def record_detail(self, detail: str) -> None:
        self.details.append(detail)

    def to_footprint(self) -> TraceDerivedFootprint:
        return TraceDerivedFootprint(
            reads=frozenset(self.reads),
            writes=frozenset(self.writes),
            details=tuple(self.details),
        )


def _wrap_tracked_value(val: Any, recorder: AccessRecorder, prefix: str) -> Any:
    if isinstance(val, TrackedDict) or isinstance(val, TrackedList):
        return val
    if isinstance(val, dict):
        return TrackedDict(val, recorder, prefix=f"{prefix}.")
    if isinstance(val, list):
        return TrackedList(val, recorder, prefix=prefix)
    return val


class TrackedList(MutableSequence[Any]):
    """Mutable list proxy automatically logging read/write tokens on access."""

    def __init__(self, data: list[Any], recorder: AccessRecorder, *, prefix: str) -> None:
        self._data = data
        self._recorder = recorder
        self._prefix = prefix

    def raw(self) -> list[Any]:
        return self._data

    def __len__(self) -> int:
        self._recorder.record_read(self._prefix)
        return len(self._data)

    def __getitem__(self, index: Any) -> Any:
        self._recorder.record_read(self._prefix)
        item = self._data[index]
        if isinstance(index, slice):
            return [_wrap_tracked_value(x, self._recorder, f"{self._prefix}[]") for x in item]
        return _wrap_tracked_value(item, self._recorder, f"{self._prefix}[{index}]")

    def __setitem__(self, index: Any, value: Any) -> None:
        self._recorder.record_write(self._prefix)
        self._data[index] = value.raw() if hasattr(value, "raw") else value

    def __delitem__(self, index: Any) -> None:
        self._recorder.record_write(self._prefix)
        del self._data[index]

    def insert(self, index: int, value: Any) -> None:
        self._recorder.record_write(self._prefix)
        self._data.insert(index, value.raw() if hasattr(value, "raw") else value)

    def __iter__(self) -> Iterator[Any]:
        self._recorder.record_read(self._prefix)
        return iter(self._data)

    def __eq__(self, other: object) -> bool:
        self._recorder.record_read(self._prefix)
        if isinstance(other, TrackedList):
            other._recorder.record_read(other._prefix)
            return self._data == other._data
        return self._data == other

    def __repr__(self) -> str:
        return repr(self._data)


class TrackedDict(MutableMapping[str, Any]):
    """Mutable dict proxy automatically logging key-level read/write footprint tokens."""

    def __init__(
        self,
        data: dict[str, Any],
        recorder: AccessRecorder,
        *,
        prefix: str = "mem:",
    ) -> None:
        self._data = data
        self._recorder = recorder
        self._prefix = prefix

    def raw(self) -> dict[str, Any]:
        return self._data

    def _tok(self, key: str) -> str:
        return f"{self._prefix}{key}"

    def _all_tok(self) -> str:
        return f"{self._prefix}#all"

    def __getitem__(self, key: str) -> Any:
        val = self._data[key]
        if isinstance(val, dict):
            return TrackedDict(val, self._recorder, prefix=f"{self._tok(key)}.")
        self._recorder.record_read(self._tok(key))
        return _wrap_tracked_value(val, self._recorder, self._tok(key))

    def get(self, key: str, default: Any = None) -> Any:
        if key not in self._data:
            self._recorder.record_read(self._tok(key))
            return default
        return self[key]

    def __contains__(self, key: object) -> bool:
        if isinstance(key, str):
            self._recorder.record_read(self._tok(key))
        else:
            self._recorder.record_read(self._all_tok())
        return key in self._data

    def __setitem__(self, key: str, value: Any) -> None:
        raw_val = value.raw() if hasattr(value, "raw") else value
        old_val = self._data.get(key)
        tok = self._tok(key)
        self._recorder.record_write(tok)
        if isinstance(old_val, dict):
            self._recorder.record_write(f"{tok}.#all")
            for sub_k in old_val:
                self._recorder.record_write(f"{tok}.{sub_k}")
        if isinstance(raw_val, dict):
            self._recorder.record_write(f"{tok}.#all")
            for sub_k in raw_val:
                self._recorder.record_write(f"{tok}.{sub_k}")
        self._data[key] = raw_val

    def __delitem__(self, key: str) -> None:
        old_val = self._data.get(key)
        tok = self._tok(key)
        self._recorder.record_write(tok)
        if isinstance(old_val, dict):
            self._recorder.record_write(f"{tok}.#all")
            for sub_k in old_val:
                self._recorder.record_write(f"{tok}.{sub_k}")
        del self._data[key]

    def __iter__(self) -> Iterator[str]:
        self._recorder.record_read(self._all_tok())
        return iter(self._data)

    def __len__(self) -> int:
        self._recorder.record_read(self._all_tok())
        return len(self._data)

    def clear(self) -> None:
        for k in list(self._data.keys()):
            self._recorder.record_write(self._tok(k))
        self._recorder.record_write(self._all_tok())
        self._data.clear()

    def snapshot_copy(self) -> dict[str, Any]:
        return unwrap_tracked(self)

    def __repr__(self) -> str:
        return repr(self._data)


def unwrap_tracked(val: Any) -> Any:
    """Convert TrackedDict/TrackedList into plain JSON-serializable values while recording reads."""
    if isinstance(val, TrackedDict):
        val._recorder.record_read(val._all_tok())
        if val._prefix.endswith("."):
            val._recorder.record_read(val._prefix[:-1])
        return {k: unwrap_tracked(val[k]) for k in list(val._data.keys())}
    if isinstance(val, TrackedList):
        val._recorder.record_read(val._prefix)
        return [unwrap_tracked(val[i]) for i in range(len(val._data))]
    if isinstance(val, dict):
        return {k: unwrap_tracked(v) for k, v in val.items()}
    if isinstance(val, list):
        return [unwrap_tracked(v) for v in val]
    return val


# ---------------------------------------------------------------------------
# General Parameter- & Schema-Aware SQLite Tracer
# ---------------------------------------------------------------------------

_DISALLOWED_SQL_RE = re.compile(
    r"\b(?:OR|JOIN|UNION|INTERSECT|EXCEPT|GROUP\s+BY|HAVING|LIKE|GLOB|IN|IS\s+(?:NOT\s+)?NULL|"
    r"LIMIT|OFFSET|EXISTS)\b|!=|<>|<|>|\b(?:COUNT|SUM|AVG|MIN|MAX)\s*\(",
    re.IGNORECASE,
)
_SELECT_WHERE_RE = re.compile(
    r"^\s*SELECT\b.+?\bFROM\s+([a-zA-Z_][a-zA-Z0-9_]*)\s+WHERE\s+(.+?)(?:\s+ORDER\s+BY\s+.+?)?\s*;?\s*$",
    re.IGNORECASE | re.DOTALL,
)
_UPDATE_WHERE_RE = re.compile(
    r"^\s*UPDATE\s+([a-zA-Z_][a-zA-Z0-9_]*)\s+SET\s+(.+?)\s+WHERE\s+(.+?)\s*;?\s*$",
    re.IGNORECASE | re.DOTALL,
)
_DELETE_WHERE_RE = re.compile(
    r"^\s*DELETE\s+FROM\s+([a-zA-Z_][a-zA-Z0-9_]*)\s+WHERE\s+(.+?)\s*;?\s*$",
    re.IGNORECASE | re.DOTALL,
)
_INSERT_INTO_RE = re.compile(
    r"^\s*INSERT\s+(?:OR\s+\w+\s+)?INTO\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*(?:\(([^)]+)\))?\s*VALUES\s*\(([^)]+)\)\s*;?\s*$",
    re.IGNORECASE | re.DOTALL,
)
_EQ_TERM_RE = re.compile(
    r"^\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*=\s*(\?|:[a-zA-Z_][a-zA-Z0-9_]*|'[^']*'|-?\d+)\s*$",
    re.IGNORECASE,
)


def _strip_sql_strings(text: str) -> str:
    return re.sub(r"'[^']*'", "''", text)


def _count_qmarks(text: str) -> int:
    return _strip_sql_strings(text).count("?")


def _resolve_sql_value(
    token: str,
    params: Any,
    qmark_index: int,
) -> tuple[bool, str, int]:
    tok = token.strip()
    if tok == "?":
        if isinstance(params, (list, tuple)) and qmark_index < len(params):
            return True, str(params[qmark_index]), qmark_index + 1
        return False, "", qmark_index + 1
    if tok.startswith(":"):
        key = tok[1:]
        if isinstance(params, dict) and key in params:
            return True, str(params[key]), qmark_index
        return False, "", qmark_index
    if tok.startswith("'") and tok.endswith("'") and len(tok) >= 2:
        return True, tok[1:-1], qmark_index
    if re.fullmatch(r"-?\d+", tok):
        return True, tok, qmark_index
    return False, "", qmark_index


class GeneralSqliteTracer:
    """Derives row- or table-level SQL footprints across arbitrary schemas & bound params."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self.reads: set[str] = set()
        self.writes: set[str] = set()
        self.details: list[str] = []
        self._current_sql: str = ""
        self._current_row_scope: tuple[str, str, str] | None = None  # (table, col, val)
        self._current_insert_pk: tuple[str, str] | None = None  # (table, pk_val)
        self._expanding: bool = False
        self._schema_cache: dict[str, tuple[list[str], set[str]]] = {}

    def _table_schema(self, table: str) -> tuple[list[str], set[str]]:
        if table in self._schema_cache:
            return self._schema_cache[table]
        self._expanding = True
        try:
            info = sqlite3.Connection.execute(
                self.conn, f"PRAGMA table_info({table})"
            ).fetchall()
            cols = [str(r[1]) for r in info]
            pk_cols = [str(r[1]) for r in info if int(r[5]) > 0]
            unique_cols: set[str] = set()
            if len(pk_cols) == 1:
                unique_cols.add(pk_cols[0].lower())
            for idx_row in sqlite3.Connection.execute(
                self.conn, f"PRAGMA index_list({table})"
            ).fetchall():
                if int(idx_row[2]) == 1:  # unique index
                    idx_name = str(idx_row[1])
                    idx_cols = sqlite3.Connection.execute(
                        self.conn, f"PRAGMA index_info({idx_name})"
                    ).fetchall()
                    if len(idx_cols) == 1 and idx_cols[0][2] is not None:
                        unique_cols.add(str(idx_cols[0][2]).lower())
            self._schema_cache[table] = (cols, unique_cols)
            return cols, unique_cols
        except sqlite3.Error:
            return [], set()
        finally:
            self._expanding = False

    def _expand_table_rows(self, table: str) -> list[str]:
        self._expanding = True
        try:
            cols, _ = self._table_schema(table)
            if not cols:
                return []
            info = sqlite3.Connection.execute(
                self.conn, f"PRAGMA table_info({table})"
            ).fetchall()
            pk_cols = [str(r[1]) for r in info if int(r[5]) > 0]
            key_col = pk_cols[0] if pk_cols else cols[0]
            rows = sqlite3.Connection.execute(
                self.conn, f"SELECT {key_col} FROM {table}"
            ).fetchall()
            return [str(r[0]) for r in rows]
        except sqlite3.Error:
            return []
        finally:
            self._expanding = False

    def _inspect_row_scope(
        self, sql: str, params: Any
    ) -> tuple[tuple[str, str, str] | None, tuple[str, str] | None]:
        cleaned = sql.strip()
        if _DISALLOWED_SQL_RE.search(_strip_sql_strings(cleaned)):
            return None, None

        m_ins = _INSERT_INTO_RE.match(cleaned)
        if m_ins:
            table = m_ins.group(1)
            cols, unique_cols = self._table_schema(table)
            col_names = (
                [c.strip() for c in m_ins.group(2).split(",")]
                if m_ins.group(2) is not None
                else cols
            )
            val_tokens = [v.strip() for v in m_ins.group(3).split(",")]
            if len(col_names) == len(val_tokens):
                q_idx = 0
                for col, vtok in zip(col_names, val_tokens):
                    ok, val, q_idx = _resolve_sql_value(vtok, params, q_idx)
                    if ok and col.lower() in unique_cols:
                        return None, (table.lower(), val)
            return None, None

        table = ""
        where_clause = ""
        q_idx = 0
        m_sel = _SELECT_WHERE_RE.match(cleaned)
        if m_sel:
            table, where_clause = m_sel.group(1), m_sel.group(2)
            pre_where = cleaned[: m_sel.start(2)]
            q_idx = _count_qmarks(pre_where)
        else:
            m_upd = _UPDATE_WHERE_RE.match(cleaned)
            if m_upd:
                table, where_clause = m_upd.group(1), m_upd.group(3)
                pre_where = cleaned[: m_upd.start(3)]
                q_idx = _count_qmarks(pre_where)
            else:
                m_del = _DELETE_WHERE_RE.match(cleaned)
                if m_del:
                    table, where_clause = m_del.group(1), m_del.group(2)
                    pre_where = cleaned[: m_del.start(2)]
                    q_idx = _count_qmarks(pre_where)
                else:
                    return None, None

        if "(" in _strip_sql_strings(where_clause) or ")" in _strip_sql_strings(where_clause):
            return None, None

        _cols, unique_cols = self._table_schema(table)
        if not unique_cols:
            return None, None

        terms = re.split(r"\s+\bAND\b\s+", where_clause.strip(), flags=re.IGNORECASE)
        matched_pk: tuple[str, str, str] | None = None
        for term in terms:
            mt = _EQ_TERM_RE.match(term)
            if not mt:
                return None, None
            col_name, rhs = mt.group(1), mt.group(2)
            ok, val, q_idx = _resolve_sql_value(rhs, params, q_idx)
            if ok and col_name.lower() in unique_cols and matched_pk is None:
                matched_pk = (table.lower(), col_name.lower(), val)
        return matched_pk, None

    def begin_sql(self, sql: str, params: Any = ()) -> None:
        self._current_sql = sql
        self._current_row_scope, self._current_insert_pk = self._inspect_row_scope(sql, params)
        self.details.append(sql.strip())

    def end_sql(self) -> None:
        self._current_sql = ""
        self._current_row_scope = None
        self._current_insert_pk = None

    def authorize(
        self,
        action: int,
        arg1: str | None,
        arg2: str | None,
        db_name: str | None,
        _trigger: str | None,
    ) -> int:
        if self._expanding:
            return sqlite3.SQLITE_OK
        if arg1 and arg1.startswith("sqlite_"):
            return sqlite3.SQLITE_OK

        if action == sqlite3.SQLITE_READ and arg1 and arg2:
            table, col = arg1, arg2
            self.reads.add(f"sql:{table}.#unparsed_write")
            if self._current_row_scope is not None and self._current_row_scope[0] == table.lower():
                self.reads.add(f"sql:{table}.{col}#row={self._current_row_scope[2]}")
            else:
                self.reads.add(f"sql:{table}.#table")
                for pk in self._expand_table_rows(table):
                    self.reads.add(f"sql:{table}.{col}#row={pk}")
        elif action == sqlite3.SQLITE_UPDATE and arg1 and arg2:
            table, col = arg1, arg2
            if self._current_row_scope is not None and self._current_row_scope[0] == table.lower():
                self.writes.add(f"sql:{table}.{col}#row={self._current_row_scope[2]}")
            else:
                self.writes.add(f"sql:{table}.#table")
                for pk in self._expand_table_rows(table):
                    self.writes.add(f"sql:{table}.{col}#row={pk}")
        elif action == sqlite3.SQLITE_INSERT and arg1:
            table = arg1
            self.writes.add(f"sql:{table}.#table")
            cols, _ = self._table_schema(table)
            if self._current_insert_pk is not None and self._current_insert_pk[0] == table.lower():
                pk = self._current_insert_pk[1]
                for c in cols:
                    self.writes.add(f"sql:{table}.{c}#row={pk}")
            else:
                for pk in self._expand_table_rows(table):
                    for c in cols:
                        self.writes.add(f"sql:{table}.{c}#row={pk}")
                self.writes.add(f"sql:{table}.#unparsed_write")
        elif action == sqlite3.SQLITE_DELETE and arg1:
            table = arg1
            cols, _ = self._table_schema(table)
            if self._current_row_scope is not None and self._current_row_scope[0] == table.lower():
                pk = self._current_row_scope[2]
                self.writes.add(f"sql:{table}.#table")
                for c in cols:
                    self.writes.add(f"sql:{table}.{c}#row={pk}")
            else:
                self.writes.add(f"sql:{table}.#table")
                for pk in self._expand_table_rows(table):
                    for c in cols:
                        self.writes.add(f"sql:{table}.{c}#row={pk}")
                self.writes.add(f"sql:{table}.#unparsed_write")

        return sqlite3.SQLITE_OK


class TracedSqliteConnection(sqlite3.Connection):
    """sqlite3.Connection capturing SQL + parameters for GeneralSqliteTracer."""

    _tracer: GeneralSqliteTracer | None = None

    def execute(self, sql: str, parameters: Any = ()) -> sqlite3.Cursor:
        if self._tracer is not None:
            self._tracer.begin_sql(sql, parameters)
            try:
                return super().execute(sql, parameters)
            finally:
                self._tracer.end_sql()
        return super().execute(sql, parameters)

    def executemany(self, sql: str, seq_of_parameters: Any) -> sqlite3.Cursor:
        if self._tracer is not None:
            param_list = list(seq_of_parameters)
            for p in param_list:
                self._tracer.begin_sql(sql, p)
                try:
                    super().execute(sql, p)
                finally:
                    self._tracer.end_sql()
            # Return an empty cursor for interface consistency after traced execution.
            return super().execute("SELECT 1 WHERE 0")
        return super().executemany(sql, seq_of_parameters)

    def executescript(self, sql_script: str) -> sqlite3.Cursor:
        if self._tracer is not None:
            self._tracer.begin_sql(sql_script, ())
            try:
                return super().executescript(sql_script)
            finally:
                self._tracer.end_sql()
        return super().executescript(sql_script)


def run_traced_sqlite(db_path: Path, fn: Any) -> tuple[Any, TraceDerivedFootprint]:
    """Execute `fn(conn)` on `db_path` with `cached_statements=0` and general tracing."""
    conn = sqlite3.connect(db_path, cached_statements=0, factory=TracedSqliteConnection)
    tracer = GeneralSqliteTracer(conn)
    conn._tracer = tracer
    conn.set_authorizer(tracer.authorize)
    try:
        result = fn(conn)
        conn.commit()
    finally:
        conn.set_authorizer(None)
        conn._tracer = None
        conn.close()
    return result, TraceDerivedFootprint(
        reads=frozenset(tracer.reads),
        writes=frozenset(tracer.writes),
        details=tuple(tracer.details),
    )


# ---------------------------------------------------------------------------
# General Workspace / Filesystem / Git / Subprocess Tracer
# ---------------------------------------------------------------------------


def snapshot_workspace_hashes(root: Path) -> dict[str, str]:
    """Return `{relative_posix_path: sha256}` for all non-`.git` files under `root`."""
    root_res = root.resolve()
    out: dict[str, str] = {}
    for p in sorted(root_res.rglob("*")):
        rel = p.relative_to(root_res).as_posix()
        if rel == ".git" or rel.startswith(".git/"):
            continue
        if p.is_file():
            out[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def snapshot_git_refs(repo: Path) -> dict[str, str]:
    """Return all Git refs + HEAD target for deterministic ref-diff footprinting."""
    if not (repo / ".git").exists():
        return {}
    refs: dict[str, str] = {}
    res = subprocess.run(
        ["git", "-C", str(repo), "show-ref"],
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
    )
    if res.returncode == 0:
        for line in res.stdout.splitlines():
            parts = line.strip().split(None, 1)
            if len(parts) == 2:
                refs[parts[1]] = parts[0]
    head_sym = subprocess.run(
        ["git", "-C", str(repo), "symbolic-ref", "-q", "HEAD"],
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
    )
    if head_sym.returncode == 0:
        refs["HEAD_SYM"] = head_sym.stdout.strip()
    head_sha = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--verify", "-q", "HEAD"],
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
    )
    if head_sha.returncode == 0:
        refs["HEAD_SHA"] = head_sha.stdout.strip()
    return refs


class WorkspaceTracer:
    """Automatic filesystem, Python-import, and Git ref read/write tracer."""

    def __init__(self, root: Path, recorder: AccessRecorder | None = None) -> None:
        self.root = root.resolve()
        self.recorder = recorder or AccessRecorder()
        self._pre_files = snapshot_workspace_hashes(self.root)
        self._pre_refs = snapshot_git_refs(self.root)

    @contextlib.contextmanager
    def capture_python_io(self) -> Iterator[None]:
        _install_global_fs_audit_hook()
        state = _FsAuditState(
            root=self.root,
            reads=self.recorder.reads,
            writes=self.recorder.writes,
        )
        token = _ACTIVE_FS_RECORDER.set(state)
        try:
            yield
        finally:
            _ACTIVE_FS_RECORDER.reset(token)

    def run_python_script(
        self,
        code: str,
        *,
        args: tuple[str, ...] = (),
        env_extra: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        """Run a Python snippet in a subprocess while auditing every opened workspace file."""
        wrapper = (
            "import json, os, pathlib, sys\n"
            "_root = pathlib.Path(sys.argv[1]).resolve()\n"
            "_trace_out = pathlib.Path(sys.argv[2])\n"
            "_code = sys.argv[3]\n"
            "_sys_argv = ['<traced>', *sys.argv[4:]]\n"
            "_reads, _writes, _dirs = set(), set(), set()\n"
            "def _hook(ev, ev_args):\n"
            "    if ev == 'open' and len(ev_args) >= 2 and isinstance(ev_args[0], (str, bytes, os.PathLike)):\n"
            "        try:\n"
            "            rel = pathlib.Path(os.fsdecode(ev_args[0])).resolve().relative_to(_root).as_posix()\n"
            "        except (OSError, ValueError):\n"
            "            return\n"
            "        if rel == '.git' or rel.startswith('.git/'): return\n"
            "        m = str(ev_args[1] or '')\n"
            "        is_w = any(c in m for c in 'wa+x')\n"
            "        is_r = (not is_w) or ('+' in m) or ('a' in m)\n"
            "        if not m and len(ev_args) >= 3 and isinstance(ev_args[2], int):\n"
            "            fl = ev_args[2]\n"
            "            is_w = bool(fl & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC))\n"
            "            is_r = (fl & os.O_WRONLY) == 0 or bool(fl & os.O_RDWR)\n"
            "        if is_w: _writes.add(rel)\n"
            "        if is_r: _reads.add(rel)\n"
            "    elif ev in ('os.listdir', 'os.scandir') and ev_args and isinstance(ev_args[0], (str, bytes, os.PathLike)):\n"
            "        try:\n"
            "            rel = pathlib.Path(os.fsdecode(ev_args[0])).resolve().relative_to(_root).as_posix()\n"
            "        except (OSError, ValueError):\n"
            "            return\n"
            "        if not (rel == '.git' or rel.startswith('.git/')):\n"
            "            _dirs.add(rel)\n"
            "sys.addaudithook(_hook)\n"
            "sys.argv = _sys_argv\n"
            "try:\n"
            "    exec(compile(_code, '<traced>', 'exec'), {'__name__': '__main__'})\n"
            "finally:\n"
            "    _trace_out.write_text(json.dumps({'reads': sorted(_reads), 'writes': sorted(_writes), 'dirs': sorted(_dirs)}), encoding='utf-8')\n"
        )
        env = {**os.environ, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", **(env_extra or {})}
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tf:
            trace_path = Path(tf.name)
        try:
            proc = subprocess.run(
                [sys.executable, "-c", wrapper, str(self.root), str(trace_path), code, *args],
                cwd=str(self.root),
                capture_output=True,
                text=True,
                env=env,
                stdin=subprocess.DEVNULL,
            )
            if trace_path.exists():
                payload = json.loads(trace_path.read_text(encoding="utf-8") or "{}")
                for r in payload.get("reads", ()):
                    self.recorder.record_read(f"fs:file:{r}")
                for w in payload.get("writes", ()):
                    self.recorder.record_write(f"fs:file:{w}")
                for d in payload.get("dirs", ()):
                    self.recorder.record_read(f"fs:dir:{d}")
        finally:
            trace_path.unlink(missing_ok=True)
        return proc

    def mark_opaque_read(self) -> None:
        """Conservative marker when an un-audited external tool reads workspace files."""
        self.recorder.record_read("fs:workspace:#all")

    def mark_opaque_write(self) -> None:
        self.recorder.record_write("fs:workspace:#all")

    def finalize(self) -> TraceDerivedFootprint:
        post_files = snapshot_workspace_hashes(self.root)
        all_paths = set(self._pre_files) | set(post_files)
        for rel in all_paths:
            if self._pre_files.get(rel) != post_files.get(rel):
                self.recorder.record_write(f"fs:file:{rel}")
                parent = str(Path(rel).parent.as_posix())
                self.recorder.record_write(f"fs:dir:{parent}")
                self.recorder.record_write("fs:workspace:#all")

        post_refs = snapshot_git_refs(self.root)
        for ref_key in set(self._pre_refs) | set(post_refs):
            if self._pre_refs.get(ref_key) != post_refs.get(ref_key):
                self.recorder.record_write(f"git:ref:{ref_key}")
        return self.recorder.to_footprint()


# ---------------------------------------------------------------------------
# General HTTP / ASGI Resource Tracer
# ---------------------------------------------------------------------------


class GeneralHttpTracer:
    """Generic HTTP verb + URL path resource tracer for any ASGI/FastAPI app."""

    def __init__(self, client: Any, recorder: AccessRecorder | None = None) -> None:
        self.client = client
        self.recorder = recorder or AccessRecorder()

    def request(
        self,
        verb: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        method = verb.upper()
        clean_path = "/" + "/".join(p for p in path.split("/") if p)
        parent = "/" + "/".join(p for p in clean_path.split("/") if p)[:-1]
        if method in ("GET", "HEAD"):
            self.recorder.record_read(f"http:{clean_path}")
            if params:
                qs = "&".join(f"{k}={v}" for k, v in sorted(params.items()))
                self.recorder.record_read(f"http:{clean_path}?{qs}")
            self.recorder.record_read(f"http:{clean_path}#collection")
        else:
            self.recorder.record_write(f"http:{clean_path}")
            if parent != "/":
                self.recorder.record_write(f"http:{parent}#collection")
            if method in ("PUT", "PATCH"):
                self.recorder.record_read(f"http:{clean_path}")
        self.recorder.record_detail(f"{method} {clean_path}")
        resp = self.client.request(method, path, json=json_body, params=params)
        if method == "POST":
            try:
                body = resp.json()
            except Exception:
                body = None
            created_id = None
            if isinstance(body, dict):
                created_id = body.get("id") or body.get("name") or (body.get("metadata") or {}).get("name")
            if created_id is not None:
                self.recorder.record_write(f"http:{clean_path}/{created_id}")
            else:
                self.recorder.record_write(f"http:{clean_path}#collection")
        return resp

"""Pair and workflow schema certificates cached persistently across runs.

Supports both finite isolated-instruction projections (`LocalProduct`) and
generalized shared-state workflow/operation certificates (`SchemaKey`) keyed by
implementation, schemas, reply contract, serializer, monitor, guards, and slice.
"""
from __future__ import annotations

from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
from functools import cache
import hashlib
import inspect
import json
from pathlib import Path
import sqlite3
import time
from typing import Any, Callable

from checkpoint_replay.snapshot import canonical_request_bytes
from exhaustive_ref.engine import ViolationSignature
from . import certification
from .product import Instruction, LocalProduct


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class SchemaKey:
    implementation: bytes
    schema: bytes
    reply_contract: bytes
    serializer: bytes
    monitor: bytes
    guards: bytes
    slice_spec: bytes

    def digest(self) -> str:
        return sha(canonical_request_bytes({k: sha(v) for k, v in asdict(self).items()}))


@cache
def source(fn: Any) -> bytes:
    """A callable's source stays fixed in one imported build. New processes rehash it."""
    try:
        return inspect.getsource(fn).encode("utf-8")
    except (OSError, TypeError):
        return repr(fn).encode("utf-8")


def _class_hierarchy_source(cls: type[Any]) -> bytes:
    parts: list[bytes] = []
    for base in cls.__mro__:
        if base is object:
            continue
        parts.append(f"{base.__module__}.{base.__qualname__}".encode("utf-8"))
        parts.append(source(base))
    return b"\n".join(parts)


def _stable_config_repr(value: Any) -> Any:
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(k): _stable_config_repr(v) for k, v in sorted(value.items(), key=lambda kv: str(kv[0]))}
    if isinstance(value, (list, tuple)):
        return [_stable_config_repr(v) for v in value]
    if isinstance(value, (set, frozenset)):
        return sorted(_stable_config_repr(v) for v in value)
    return repr(value)


def contract(program_a: tuple[Instruction, ...], program_b: tuple[Instruction, ...]) -> SchemaKey:
    return SchemaKey(
        implementation=source(LocalProduct) + source(certification.certify_swap),
        schema=source(Instruction),
        reply_contract=source(certification.transition_outcome),
        serializer=source(canonical_request_bytes),
        monitor=source(certification.ActionOutcome) + source(certification._merge_recipient_obs),
        guards=source(LocalProduct.enabled_actions),
        slice_spec=canonical_request_bytes([[asdict(i) for i in p] for p in (program_a, program_b)])
        + source(check_projection)
        + source(certification.LocalSwapDomain),
    )


def workflow_schema_key(
    workflow: Any,
    *,
    depth_limit: int | None = None,
    max_states: int = 5000,
) -> SchemaKey:
    """Build a 7-part content-addressed key for any finite/shared-state workflow."""
    cls = type(workflow)
    cfg = {
        k: _stable_config_repr(v)
        for k, v in vars(workflow).items()
        if not k.startswith("_") and not callable(v)
    }
    step_fn = getattr(cls, "step_with_footprint", None) or getattr(cls, "step", None)
    enabled_fn = getattr(cls, "enabled_actions", None)
    unfinished_fn = getattr(cls, "has_unfinished_work", None)
    return SchemaKey(
        implementation=_class_hierarchy_source(cls)
        + source(certification.certify_swap)
        + source(certification.WorkflowReachableDomain),
        schema=canonical_request_bytes(cfg),
        reply_contract=source(certification.transition_outcome) + source(step_fn),
        serializer=source(canonical_request_bytes),
        monitor=source(certification.ActionOutcome)
        + source(certification._merge_recipient_obs)
        + source(ViolationSignature),
        guards=source(enabled_fn) + source(unfinished_fn),
        slice_spec=json.dumps(
            {
                "class": f"{cls.__module__}.{cls.__qualname__}",
                "max_depth": getattr(workflow, "max_depth", None),
                "depth_limit": depth_limit,
                "max_states": max_states,
            },
            sort_keys=True,
        ).encode("utf-8"),
    )


class PairCache:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._mem: dict[str, bool] = {}
        self._bundle_mem: dict[str, frozenset[tuple[tuple[str, str], tuple[str, str]]]] = {}
        self._active_conn: sqlite3.Connection | None = None
        with self._connect() as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS certificates (id TEXT PRIMARY KEY, accepted INTEGER, checksum TEXT)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS pair_bundles (id TEXT PRIMARY KEY, payload TEXT, checksum TEXT)"
            )

    @contextmanager
    def session(self):
        """Hold one SQLite connection open across a batch, then close cleanly."""
        if self._active_conn is not None:
            yield self
            return
        with closing(sqlite3.connect(self.path)) as conn:
            self._active_conn = conn
            try:
                yield self
            finally:
                self._active_conn = None

    @contextmanager
    def _connect(self):
        if self._active_conn is not None:
            yield self._active_conn
            return
        with closing(sqlite3.connect(self.path)) as conn:
            yield conn

    def lookup(self, key: str) -> bool | None:
        if key in self._mem:
            return self._mem[key]
        with self._connect() as db, db:
            row = db.execute("SELECT accepted, checksum FROM certificates WHERE id=?", (key,)).fetchone()
        if row is None:
            return None
        verdict, checksum = row
        if verdict not in (0, 1) or checksum != sha(f"{key}:{verdict}".encode()):
            raise ValueError("Corrupt certificate cache")
        accepted = bool(verdict)
        self._mem[key] = accepted
        return accepted

    def resolve(self, key: str, compute: Callable[[], bool]) -> tuple[bool, bool]:
        verdict = self.lookup(key)
        if verdict is not None:
            return verdict, True
        verdict = compute()
        self.store(key, verdict)
        return verdict, False

    def store(self, key: str, accepted: bool) -> None:
        verdict = int(accepted)
        self._mem[key] = bool(verdict)
        with self._connect() as db, db:
            db.execute(
                "INSERT OR IGNORE INTO certificates VALUES (?, ?, ?)",
                (key, verdict, sha(f"{key}:{verdict}".encode())),
            )

    def lookup_pairs(self, key: str) -> frozenset[tuple[tuple[str, str], tuple[str, str]]] | None:
        if key in self._bundle_mem:
            return self._bundle_mem[key]
        with self._connect() as db, db:
            row = db.execute("SELECT payload, checksum FROM pair_bundles WHERE id=?", (key,)).fetchone()
        if row is None:
            return None
        payload, checksum = row
        if checksum != sha(f"{key}:{payload}".encode()):
            raise ValueError("Corrupt certificate bundle cache")
        raw_pairs = json.loads(payload)
        parsed = frozenset(
            ((str(a0), str(a1)), (str(b0), str(b1))) for (a0, a1), (b0, b1) in raw_pairs
        )
        self._bundle_mem[key] = parsed
        return parsed

    def store_pairs(
        self, key: str, pairs: frozenset[tuple[tuple[str, str], tuple[str, str]]]
    ) -> None:
        self._bundle_mem[key] = pairs
        payload = json.dumps(
            sorted([[list(a), list(b)] for a, b in pairs]),
            separators=(",", ":"),
        )
        with self._connect() as db, db:
            db.execute(
                "INSERT OR IGNORE INTO pair_bundles VALUES (?, ?, ?)",
                (key, payload, sha(f"{key}:{payload}".encode())),
            )

    def resolve_pairs(
        self,
        key: str,
        compute: Callable[[], frozenset[tuple[tuple[str, str], tuple[str, str]]]],
    ) -> tuple[frozenset[tuple[tuple[str, str], tuple[str, str]]], bool]:
        cached = self.lookup_pairs(key)
        if cached is not None:
            return cached, True
        pairs = compute()
        self.store_pairs(key, pairs)
        return pairs, False


def check_projection(a, b, telemetry=None):
    machine = LocalProduct("pair", {"left": a, "right": b})
    for i, left in enumerate(a):
        for j, right in enumerate(b):
            domain = certification.LocalSwapDomain(machine, (i, j), 2)
            cert = certification.certify_swap(domain, ("left", left.action), ("right", right.action))
            if telemetry is not None:
                telemetry["steps"] += domain.executions
            if not cert.certified:
                return False
    return True


def certify_product(workflow, cache=None, telemetry=None):
    """Return isolated actors, distinct projected-domain checks and cross-run hits."""
    if type(workflow) is not LocalProduct:
        raise TypeError("Pair projection requires local-product semantics")
    isolated = set(workflow.actors)
    checks = hits = 0
    local = {}
    for index, left in enumerate(workflow.actors):
        for j in range(index + 1, len(workflow.actors)):
            a, b = workflow.programs[index], workflow.programs[j]
            group = (a, b)
            if group not in local:
                if cache is None:
                    verdict, hit = check_projection(a, b, telemetry), False
                else:
                    verdict, hit = cache.resolve(
                        contract(a, b).digest(), lambda a=a, b=b: check_projection(a, b, telemetry)
                    )
                hits += int(hit)
                checks += int(not hit)
                local[group] = verdict
            if not local[group]:
                isolated.difference_update((left, workflow.actors[j]))
    return isolated, checks, hits


def certify_workflow_all_pairs_cached(
    workflow: Any,
    cache: PairCache | None = None,
    *,
    depth_limit: int | None = None,
    max_states: int = 5000,
) -> tuple[
    frozenset[tuple[tuple[str, str], tuple[str, str]]],
    tuple[certification.SwapCertificate, ...],
    float,
    int,
    int,
]:
    """Certify shared-state workflow pairs with optional persistent M15 schema caching."""
    t0 = time.perf_counter()
    if cache is None:
        pairs, certs, _ = certification.certify_workflow_all_pairs(
            workflow, depth_limit=depth_limit, max_states=max_states
        )
        return pairs, certs, (time.perf_counter() - t0) * 1000.0, 1, 0

    key = workflow_schema_key(workflow, depth_limit=depth_limit, max_states=max_states).digest()
    certs_box: list[tuple[certification.SwapCertificate, ...]] = [()]

    def _compute():
        pairs, certs, _ = certification.certify_workflow_all_pairs(
            workflow, depth_limit=depth_limit, max_states=max_states
        )
        certs_box[0] = certs
        return pairs

    pairs, hit = cache.resolve_pairs(key, _compute)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return pairs, certs_box[0], elapsed_ms, int(not hit), int(hit)

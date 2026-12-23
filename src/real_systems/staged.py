"""Bounded multi-actor runtime with four independently schedulable transport stages.

Stages per tool batch turn:
  1. `AgentDecide` — executes policy over only the actor's delivered `CanonicalRequest`.
  2. `ToolDispatch/<id>` — checks locks / dispatch preconditions.
  3. `EffectCommit/<id>` — applies `EffectBackend.commit` + `SafetyMonitor` under
     3-scope `TraceRecorder` (`transition`, `guard`, `monitor`, `globs`).
  4. `ObservationDeliver/<id>` — delivers ordered tool responses to actor & observers.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, dataclass
import hashlib
import json
import sqlite3
from typing import Any, Callable, Protocol, Sequence

from jsonschema import ValidationError, validators as _jsonschema_validators
from checkpoint_replay.runtime import FidelityReport, MismatchDetail, ReplayMode, RunOutcome, RunStatus, StepTrace
from checkpoint_replay.snapshot import (
    OpenFrontierError,
    RequestByteMismatchError,
    canonical_request_bytes,
)
from dpor_explorer.models import EventFootprint
from dpor_explorer.tracer import TraceRecorder, TrackedMapping
from exhaustive_ref.engine import ViolationSignature
from .tracing import TracedSqliteConnection, attach_sqlite_tracer


def pack(value: Any) -> bytes:
    return canonical_request_bytes(value)


class MalformedOutput(ValueError):
    pass


class EffectBackend(Protocol):
    """Protocol implemented by pluggable stateful tool backends (SQLite, Git, K8s, MCP)."""

    revision: str
    tools: list[dict[str, Any]]
    is_instrumented: bool

    def commit(self, world: Any, name: str, arguments: dict[str, Any]) -> tuple[Any, Any, dict[str, Any]]:
        """Execute `name(arguments)` on `world` -> `(updated_world, result_payload, access_dict)`."""


class FrozenPolicy:
    """Replay by full request identity (+ sample index). Raises typed frontier/mismatch errors."""

    def __init__(self, rows: Any) -> None:
        self.rows: dict[tuple[bytes, int], tuple[bytes, bytes]] = {}
        for row in rows:
            if len(row) == 2:
                request, calls = row
                sample_index = int(request.get("sample_index", 0)) if isinstance(request, dict) else 0
            elif len(row) == 3:
                request, sample_index, calls = row
                sample_index = int(sample_index)
            else:
                raise ValueError("FrozenPolicy row must be (request, calls) or (request, sample_index, calls)")
            raw = pack(request)
            digest = hashlib.sha256(raw).digest()
            entry = (raw, pack(calls))
            key = (digest, sample_index)
            if key in self.rows and self.rows[key] != entry:
                raise ValueError("Conflicting frozen response")
            self.rows[key] = entry

    def identity(self) -> str:
        return hashlib.sha256(
            pack(sorted((f"{d.hex()}#{idx}", v[1].hex()) for (d, idx), v in self.rows.items()))
        ).hexdigest()

    def __call__(self, request: dict[str, Any]) -> list[dict[str, Any]]:
        raw = pack(request)
        digest = hashlib.sha256(raw).digest()
        sample_index = int(request.get("sample_index", 0))
        key = (digest, sample_index)
        if key not in self.rows and (digest, 0) in self.rows:
            key = (digest, 0)
        if key not in self.rows:
            raise OpenFrontierError(digest.hex(), raw)
        saved, decision = self.rows[key]
        if saved != raw:
            raise RequestByteMismatchError(digest.hex())
        return json.loads(decision)


class SQLiteStore:
    """Effect-only key/value tools over real SQL with row-level & glob access tracing."""

    revision = "sqlite-json-kv/2"
    is_instrumented = True
    monitor_key_prefix = "kv.row"
    monitor_key_sep = ":"
    key_schema = {"type": "string", "minLength": 1}

    def __init__(self, *, include_scan_delete: bool = False, support_idempotency: bool = False) -> None:
        self.include_scan_delete = include_scan_delete
        self.support_idempotency = support_idempotency
        put_props: dict[str, Any] = {"key": self.key_schema, "value": {}}
        if support_idempotency:
            put_props["idempotency_key"] = {"type": "string"}
        self.tools = [
            {
                "name": "get",
                "inputSchema": {
                    "type": "object",
                    "properties": {"key": self.key_schema},
                    "required": ["key"],
                    "additionalProperties": False,
                },
                "return_schema": {},
            },
            {
                "name": "put",
                "inputSchema": {
                    "type": "object",
                    "properties": put_props,
                    "required": ["key", "value"],
                    "additionalProperties": False,
                },
                "return_schema": {"type": "object", "required": ["stored"]},
            },
        ]
        if include_scan_delete:
            self.tools.extend([
                {
                    "name": "delete",
                    "inputSchema": {
                        "type": "object",
                        "properties": {"key": self.key_schema},
                        "required": ["key"],
                        "additionalProperties": False,
                    },
                    "return_schema": {"type": "object", "required": ["deleted"]},
                },
                {
                    "name": "scan",
                    "inputSchema": {
                        "type": "object",
                        "properties": {"prefix": {"type": "string"}},
                        "additionalProperties": False,
                    },
                    "return_schema": {"type": "object", "required": ["keys"]},
                },
            ])

    def commit(self, world: dict[str, Any], name: str, args: dict[str, Any]) -> tuple[dict[str, Any], Any, dict[str, Any]]:
        keys: dict[str, Any] = {
            "read": set(),
            "write": set(),
            "glob": set(),
            "coarse_read": set(),
            "coarse_write": set(),
        }
        db = sqlite3.connect(":memory:", cached_statements=0, factory=TracedSqliteConnection)
        try:
            db.execute("CREATE TABLE kv (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            db.executemany("INSERT INTO kv VALUES (?,?)", ((k, pack(v).decode()) for k, v in world.items()))
            prefix_filter: str | None = None
            with attach_sqlite_tracer(db) as tracer:
                if name == "get":
                    row = db.execute("SELECT value FROM kv WHERE key=?", (args["key"],)).fetchone()
                    result = None if row is None else json.loads(row[0])
                elif name == "put":
                    idem = args.get("idempotency_key")
                    if idem is not None:
                        keys["read"].add(f"idem:{idem}")
                        keys["write"].add(f"idem:{idem}")
                    db.execute(
                        "INSERT OR REPLACE INTO kv VALUES (?,?)",
                        (args["key"], pack(args["value"]).decode()),
                    )
                    result = {"stored": args["key"]}
                elif name == "delete" and self.include_scan_delete:
                    cur = db.execute("DELETE FROM kv WHERE key=?", (args["key"],))
                    result = {"deleted": cur.rowcount > 0, "key": args["key"]}
                elif name == "scan" and self.include_scan_delete:
                    prefix_filter = str(args.get("prefix", ""))
                    rows = db.execute("SELECT key FROM kv ORDER BY key").fetchall()
                    matched = [r[0] for r in rows if r[0].startswith(prefix_filter)]
                    result = {"keys": matched}
                else:
                    raise KeyError(name)

            fp = tracer.to_footprint()
            keys["read"].update(fp.reads)
            keys["write"].update(fp.writes)
            keys["coarse_read"].update(fp.coarse_reads)
            keys["coarse_write"].update(fp.coarse_writes)
            for tok in fp.reads:
                if "#row=" in tok:
                    keys["read"].add(f"kv.row:{tok.split('#row=', 1)[1]}")
            for tok in fp.writes:
                if "#row=" in tok:
                    keys["write"].add(f"kv.row:{tok.split('#row=', 1)[1]}")
            if prefix_filter is not None:
                glob_tok = f"kv.row:{prefix_filter}*" if prefix_filter else "kv.row:*"
                keys["glob"].add(glob_tok)
                keys["read"].add(glob_tok)
                if not prefix_filter:
                    keys["glob"].update(fp.globs)
                else:
                    # Drop un-scoped sql:kv.* so disjoint prefix scans commute cleanly.
                    keys["read"].difference_update({"sql:kv.*", "sql:kv.#table", "sql:kv.#table_unparsed_barrier", "sql:kv.#unparsed_write"})
                    keys["read"] = {tok for tok in keys["read"] if "#row=" not in tok or tok.split("#row=", 1)[1].startswith(prefix_filter)}
            else:
                keys["glob"].update(fp.globs)
            updated = {k: json.loads(v) for k, v in db.execute("SELECT key,value FROM kv")}
            return updated, result, keys
        finally:
            db.close()


@dataclass(frozen=True)
class ActorConfig:
    system: str
    provider: str
    model: str
    policy_version: str
    temperature: float = 0.0
    sample_index: int = 0


class StagedWorkflow:
    """State is canonical JSON bytes; all policy calls take place strictly inside `AgentDecide`."""

    def __init__(
        self,
        *,
        name: str,
        configs: dict[str, ActorConfig],
        policies: dict[str, Callable[[dict[str, Any]], list[dict[str, Any]]]],
        backend: EffectBackend,
        initial_world: Any,
        monitor: Callable[..., Any],
        monitor_version: str,
        max_depth: int,
        observers: dict[str, Any] | None = None,
        barrier: bool = False,
        retry_after_commit: bool = False,
        timeout_after_commit: bool = False,
        world_seed: int = 0,
        policy_seed: int = 0,
        opaque_monitor: bool = False,
        initial_memory: dict[str, dict[str, Any]] | None = None,
        tool_bundle_version: str | None = None,
        mutators: Sequence[Any] = (),
        intervention_arm: str | None = None,
    ) -> None:
        if set(configs) != set(policies) or not configs or max_depth < 0:
            raise ValueError("Expected matching actor policies and a nonnegative bound")
        self.name, self.configs, self.policies = name, dict(configs), dict(policies)
        self.backend, self.monitor = backend, monitor
        self.max_depth, self.barrier, self.retry = max_depth, barrier, retry_after_commit
        self.timeout_after_commit = timeout_after_commit
        self.opaque_monitor = opaque_monitor
        self.tool_bundle_version = tool_bundle_version or getattr(backend, "revision", "unknown")
        self.mutators = tuple(mutators)
        self.intervention_arm = intervention_arm
        self.observers = {a: tuple(v) for a, v in (observers or {}).items()}
        if any(a not in configs or any(v not in configs for v in targets) for a, targets in self.observers.items()):
            raise ValueError("Unknown transport recipient")
        self.schemas = {s["name"]: deepcopy(s) for s in backend.tools}
        req_schemas = list(deepcopy(self.schemas).values())
        if self.mutators and self.intervention_arm == "schema_only":
            payload = {"tool_schemas": req_schemas}
            for mut in self.mutators:
                payload = mut.apply_schema(payload, arm="schema_only")
            req_schemas = payload["tool_schemas"]
        self._request_schemas = req_schemas
        self._validation_schemas = deepcopy(self.schemas)
        if self.mutators:
            for mut in self.mutators:
                tname = mut.spec.target_action
                if tname in self._validation_schemas:
                    ret_s = dict(self._validation_schemas[tname].get("return_schema", {}))
                    ret_s["additionalProperties"] = True
                    props = dict(ret_s.get("properties", {}))
                    if mut.spec.field_name in props and isinstance(props[mut.spec.field_name], dict):
                        cur_type = props[mut.spec.field_name].get("type")
                        if isinstance(cur_type, str):
                            props[mut.spec.field_name] = {**props[mut.spec.field_name], "type": [cur_type, "null"]}
                        elif isinstance(cur_type, list) and "null" not in cur_type:
                            props[mut.spec.field_name] = {**props[mut.spec.field_name], "type": [*cur_type, "null"]}
                    ret_s["properties"] = props
                    self._validation_schemas[tname]["return_schema"] = ret_s
        self._input_validators = {
            tname: _jsonschema_validators.validator_for(schema["inputSchema"])(schema["inputSchema"])
            for tname, schema in self.schemas.items()
        }
        self._return_validators = {
            tname: _jsonschema_validators.validator_for(schema["return_schema"])(schema["return_schema"])
            for tname, schema in self._validation_schemas.items()
        }
        init_mem = deepcopy(initial_memory or {})
        self.contract = pack(
            dict(
                banks={a: p.identity() for a, p in policies.items() if isinstance(p, FrozenPolicy)},
                world_seed=world_seed,
                policy_seed=policy_seed,
                actors={a: vars(v) for a, v in configs.items()},
                tools=list(self._request_schemas),
                backend=backend.revision,
                monitor=monitor_version,
                bound=max_depth,
                observers=self.observers,
                barrier=barrier,
                retry=retry_after_commit,
                timeout_after_commit=timeout_after_commit,
                intervention_arm=self.intervention_arm,
                mutators=[
                    {
                        "actor": m.spec.target_actor,
                        "action": m.spec.target_action,
                        "pointer": m.spec.json_pointer,
                        "field": m.spec.field_name,
                    }
                    for m in self.mutators
                ],
                serializer="canonical-json/v2",
            )
        )
        self.initial = pack(
            dict(
                world=initial_world,
                world_rng=[world_seed, 0],
                actors={
                    a: dict(
                        turn=0,
                        stopped=False,
                        control_point="ready",
                        private_memory=init_mem.get(a, {}),
                        inbox=[],
                        jobs=[],
                        policy_rng=[policy_seed, 0],
                    )
                    for a in configs
                },
                clock=0,
                committed={},
                idem_keys={},
                violations=[],
            )
        )
        self.fully_instrumented = bool(getattr(backend, "is_instrumented", True)) and not opaque_monitor
        self.complete_rw_contract = self.fully_instrumented

    def snapshot(self, state: bytes) -> bytes:
        envelope = {"contract": self.contract.hex(), "state": state.hex()}
        return pack({"payload": envelope, "sha256": hashlib.sha256(pack(envelope)).hexdigest()})

    def restore(self, snapshot: bytes) -> bytes:
        record = json.loads(snapshot)
        envelope = record["payload"]
        if hashlib.sha256(pack(envelope)).hexdigest() != record["sha256"]:
            raise ValueError("Snapshot digest mismatch")
        if envelope["contract"] != self.contract.hex():
            raise ValueError("Snapshot execution contract mismatch")
        raw = bytes.fromhex(envelope["state"])
        if pack(json.loads(raw)) != raw:
            raise ValueError("Noncanonical snapshot state")
        return raw

    def initial_state(self) -> bytes:
        return self.initial

    def enabled_actions(self, state: bytes) -> list[tuple[str, str]]:
        return self._enabled(json.loads(state)["actors"])

    def _enabled(self, actors: dict[str, Any]) -> list[tuple[str, str]]:
        active = [a for a in actors.values() if not a["stopped"]]
        floor = min((a["turn"] for a in active), default=0)
        choices = []
        for actor, lane in actors.items():
            jobs = lane["jobs"]
            if not jobs:
                if not lane["stopped"] and (not self.barrier or lane["turn"] == floor):
                    choices.append((actor, "AgentDecide"))
                continue
            for i, job in enumerate(jobs):
                stage = job["stage"]
                if stage != "ObservationDeliver" or i == 0:
                    choices.append((actor, f"{stage}/{job['id']}"))
        return choices

    def separate_calls(self, first: str, second: str) -> bool:
        """Two steps of one agent that belong to different calls of the same reply.

        They interact only through what their footprints record, if the backend promises that.
        Results are still delivered in the order of the calls.
        """
        if not getattr(self.backend, "calls_are_separate", False):
            return False
        (stage_a, _, job_a), (stage_b, _, job_b) = first.partition("/"), second.partition("/")
        return (
            job_a != job_b
            and job_a.partition(".")[0] == job_b.partition(".")[0] != ""
            and not stage_a == stage_b == "ObservationDeliver"
        )

    def request(self, actor: str, lane: dict[str, Any]) -> dict[str, Any]:
        return dict(
            version=2,
            actor=actor,
            **asdict(self.configs[actor]),
            control_point=lane.get("control_point", "ready"),
            private_memory=deepcopy(lane.get("private_memory", {})),
            tool_bundle_version=self.tool_bundle_version,
            turn=lane["turn"],
            messages=deepcopy(lane["inbox"]),
            tool_schemas=deepcopy(self._request_schemas),
        )

    def summarize(self, state: bytes) -> dict[str, Any]:
        data = json.loads(state)
        return {
            "clock": data["clock"],
            "world": data["world"],
            "violations": data["violations"],
            "actors": {a: {"turn": l["turn"], "stopped": l["stopped"], "jobs": len(l["jobs"])} for a, l in data["actors"].items()},
        }

    def step_with_footprint(
        self, state: bytes, actor: str, action: str
    ) -> tuple[bytes, Any, tuple[ViolationSignature, ...], EventFootprint]:
        data = json.loads(state)
        if (actor, action) not in self._enabled(data["actors"]):
            raise ValueError((actor, action))
        lane = data["actors"][actor]
        data["clock"] += 1
        rec = TraceRecorder()
        coarse_reads: set[str] = set()
        coarse_writes: set[str] = set()
        deliveries: list[tuple[str, Any]] = []
        violations: tuple[ViolationSignature, ...] = ()
        result: Any = None
        step_instrumented = True

        if action == "AgentDecide":
            rec.record_read(f"lane.{actor}")
            coarse_reads.add(f"lane.{actor}")
            calls = self.policies[actor](self.request(actor, lane))
            if not isinstance(calls, list):
                raise MalformedOutput("MALFORMED_MODEL_OUTPUT: expected a call batch")
            for i, call in enumerate(calls):
                if (
                    not isinstance(call, dict)
                    or set(call) != {"name", "arguments"}
                    or not isinstance(call["name"], str)
                    or call["name"] not in self.schemas
                ):
                    raise MalformedOutput("MALFORMED_MODEL_OUTPUT: unknown call")
                try:
                    self._input_validators[call["name"]].validate(call["arguments"])
                except ValidationError as exc:
                    raise MalformedOutput("MALFORMED_MODEL_OUTPUT: arguments") from exc
                lane["jobs"].append(dict(id=f"{lane['turn']}.{i}", stage="ToolDispatch", call=call, retried=False, timed_out=False))
            lane["stopped"] = not calls
            lane["control_point"] = "stopped" if not calls else f"dispatched_turn_{lane['turn']}"
            lane["policy_rng"][1] += 1
            lane["turn"] += 1
            result = calls
        else:
            stage, job_id = action.split("/", 1)
            job = next(j for j in lane["jobs"] if j["id"] == job_id)
            call = job["call"]
            identity = pack([actor, job_id]).hex()
            if stage == "ToolDispatch":
                rec.record_read(f"lane.{actor}.job.{job_id}")
                lock_fn = getattr(self.backend, "lock_group_for", None)
                if lock_fn is not None:
                    lock_name = lock_fn(call["name"], call["arguments"])
                    if lock_name:
                        rec.guard_reads.add(f"lock:{lock_name}")
                        rec.record_write(f"lock:{lock_name}")
                job["stage"] = "EffectCommit"
            elif stage == "EffectCommit":
                rec.record_read(f"lane.{actor}.job.{job_id}")
                idem_key = call["arguments"].get("idempotency_key")
                idem_map = data.setdefault("idem_keys", {})
                backend_inst = bool(getattr(self.backend, "is_instrumented", True))
                if not backend_inst or self.opaque_monitor:
                    step_instrumented = False
                    rec.mark_uninstrumented()

                if identity not in data["committed"]:
                    if idem_key is not None and str(idem_key) in idem_map:
                        rec.record_read(f"idem:{idem_key}")
                        result = idem_map[str(idem_key)]
                        data["committed"][identity] = result
                    else:
                        commit_for_actor = getattr(self.backend, "commit_for_actor", None)
                        if commit_for_actor is not None:
                            world, result, access = commit_for_actor(
                                data["world"], actor, call["name"], call["arguments"]
                            )
                        else:
                            world, result, access = self.backend.commit(
                                data["world"], call["name"], call["arguments"]
                            )
                        if not bool(access.get("instrumented", True)):
                            step_instrumented = False
                            rec.mark_uninstrumented()
                        if self.mutators:
                            matched_muts = [
                                m
                                for m in self.mutators
                                if m.spec.target_actor in (actor, "*") and m.spec.target_action == call["name"]
                            ]
                            if matched_muts:
                                eff_arm = self.intervention_arm or "rich"
                                raw_res_dict = dict(result) if isinstance(result, dict) else {"value": result}
                                for mut in matched_muts:
                                    w_ctx: Any = deepcopy(world)
                                    if eff_arm == "rich" and isinstance(world, dict) and not self.opaque_monitor:
                                        w_ctx = TrackedMapping(
                                            world,
                                            rec,
                                            prefix=getattr(self.backend, "monitor_key_prefix", "world"),
                                            sep=getattr(self.backend, "monitor_key_sep", "."),
                                            read_only=True,
                                            aliases=getattr(self.backend, "monitor_key_aliases", None),
                                        )
                                    try:
                                        raw_res_dict = mut.apply_reply(raw_res_dict, arm=eff_arm, world_context=w_ctx)
                                    except (TypeError, KeyError, AttributeError):
                                        raw_res_dict = mut.apply_reply(
                                            raw_res_dict, arm=eff_arm, world_context=deepcopy(world)
                                        )
                                result = raw_res_dict
                        self._return_validators[call["name"]].validate(result)
                        data["world"] = world
                        data["committed"][identity] = result
                        if idem_key is not None:
                            idem_map[str(idem_key)] = result
                            rec.record_write(f"idem:{idem_key}")
                        for k in access.get("read", ()):
                            rec.record_read(str(k))
                        for k in access.get("write", ()):
                            rec.record_write(str(k))
                        for g in access.get("glob", ()):
                            rec.record_glob(str(g))
                        for cg in access.get("guard_read", ()):
                            rec.guard_reads.add(str(cg))
                        rec.monitor_reads.update(str(m) for m in access.get("monitor_read", ()))
                        for deliv_rec in access.get("deliveries", ()):
                            if isinstance(deliv_rec, (tuple, list)) and len(deliv_rec) == 2:
                                deliveries.append((str(deliv_rec[0]), deliv_rec[1]))
                        coarse_reads.update(str(x) for x in access.get("coarse_read", access.get("read", ())))
                        coarse_writes.update(str(x) for x in access.get("coarse_write", access.get("write", ())))

                        # Scope: monitor (reads are traced in the backend's exact key namespace)
                        with rec.scope("monitor"):
                            mon_prefix = getattr(self.backend, "monitor_key_prefix", "world")
                            mon_sep = getattr(self.backend, "monitor_key_sep", ".")
                            mon_aliases = getattr(self.backend, "monitor_key_aliases", None)
                            world_view: Any = (
                                TrackedMapping(
                                    world,
                                    rec,
                                    prefix=mon_prefix,
                                    sep=mon_sep,
                                    read_only=True,
                                    aliases=mon_aliases,
                                )
                                if isinstance(world, dict) and not self.opaque_monitor
                                else deepcopy(world)
                            )
                            viols_iter = self.monitor(world_view, actor, call, result)
                            violations = tuple(dict.fromkeys((*access.get("violations", ()), *viols_iter)))
                        for v in violations:
                            data["violations"].append(
                                {
                                    "workflow": v.workflow,
                                    "invariant": v.invariant,
                                    "role": v.role,
                                    "detail": v.detail,
                                }
                            )
                result = data["committed"][identity]
                if self.timeout_after_commit and not job.get("timed_out", False):
                    job["timed_out"] = True
                    job["timeout_payload"] = {
                        "status": "timeout_after_commit",
                        "call": call["name"],
                        "idempotency_key": idem_key,
                        "note": "effect_may_have_committed",
                    }
                    job["stage"] = "ObservationDeliver"
                elif self.retry and not job["retried"]:
                    job.update(stage="ToolDispatch", retried=True)
                else:
                    job["stage"] = "ObservationDeliver"
            else:
                payload = job["timeout_payload"] if job.get("timed_out") else data["committed"][identity]
                rec.record_read(f"committed.{identity}")
                rec.record_read(f"lane.{actor}.job.{job_id}")
                message = dict(sender=actor, call=call, result=payload, id=job_id)
                recipients = tuple(dict.fromkeys((actor, *self.observers.get(actor, ()))))
                for recipient in recipients:
                    data["actors"][recipient]["inbox"].append(message)
                    deliveries.append((recipient, message))
                lane["jobs"].remove(job)
                result = message

        fp = rec.to_footprint(
            action,
            coarse_reads=frozenset(coarse_reads) if coarse_reads else frozenset(rec.reads) | frozenset(rec.globs),
            coarse_writes=frozenset(coarse_writes) if coarse_writes else frozenset(rec.writes),
            recipient=actor if not deliveries else deliveries[0][0],
            deliveries=tuple(deliveries),
            complete_rw=step_instrumented,
        )
        return pack(data), result, violations, fp

    def has_unfinished_work(self, state: bytes) -> bool:
        return any(not a["stopped"] for a in json.loads(state)["actors"].values())


def verify_staged_replay(
    *,
    case_name: str,
    workflow: StagedWorkflow,
    schedule: list[tuple[str, str]],
    prefix_len: int,
    frozen_workflow: StagedWorkflow | None = None,
) -> FidelityReport:
    """Run uninterrupted staged trajectory, restore snapshot at `prefix_len`, and compare."""
    if not (0 <= prefix_len <= len(schedule)):
        raise ValueError(f"Invalid prefix_len={prefix_len}")

    state_orig = workflow.initial_state()
    for actor, action in schedule[:prefix_len]:
        state_orig, _, _, _ = workflow.step_with_footprint(state_orig, actor, action)
    snap_bytes = workflow.snapshot(state_orig)

    orig_tail: list[tuple[str, str, Any, bytes]] = []
    cur = state_orig
    orig_status = RunStatus.COMPLETED
    for actor, action in schedule[prefix_len:]:
        if (actor, action) not in workflow.enabled_actions(cur):
            orig_status = RunStatus.INFEASIBLE_CONTINUATION
            break
        cur, obs, _, _ = workflow.step_with_footprint(cur, actor, action)
        orig_tail.append((actor, action, obs, cur))

    target_wf = frozen_workflow or workflow
    try:
        restored = target_wf.restore(snap_bytes)
    except Exception as exc:
        mismatch = MismatchDetail(prefix_len, "snapshot_restore", "valid", str(exc))
        return FidelityReport(case_name, ReplayMode.OBSERVATION_POLICY, prefix_len, False, 0, mismatch, orig_status, RunStatus.RESTORE_MISMATCH)

    if restored != state_orig:
        mismatch = MismatchDetail(prefix_len, "restored_state", state_orig, restored)
        return FidelityReport(case_name, ReplayMode.OBSERVATION_POLICY, prefix_len, False, 0, mismatch, orig_status, RunStatus.RESTORE_MISMATCH)

    rep_status = RunStatus.COMPLETED
    verified = 0
    for offset, (actor, action, exp_obs, exp_state) in enumerate(orig_tail, start=1):
        try:
            restored, act_obs, _, _ = target_wf.step_with_footprint(restored, actor, action)
        except OpenFrontierError:
            rep_status = RunStatus.OPEN_FRONTIER
            mismatch = MismatchDetail(prefix_len + offset, "open_frontier", exp_obs, None)
            return FidelityReport(case_name, ReplayMode.OBSERVATION_POLICY, prefix_len, False, verified, mismatch, orig_status, rep_status)
        except MalformedOutput:
            rep_status = RunStatus.MALFORMED_MODEL_OUTPUT
            mismatch = MismatchDetail(prefix_len + offset, "malformed_output", exp_obs, None)
            return FidelityReport(case_name, ReplayMode.OBSERVATION_POLICY, prefix_len, False, verified, mismatch, orig_status, rep_status)
        if act_obs != exp_obs or restored != exp_state:
            mismatch = MismatchDetail(prefix_len + offset, "replay_divergence", exp_obs, act_obs)
            return FidelityReport(case_name, ReplayMode.OBSERVATION_POLICY, prefix_len, False, verified, mismatch, orig_status, RunStatus.RESTORE_MISMATCH)
        verified += 1

    return FidelityReport(case_name, ReplayMode.OBSERVATION_POLICY, prefix_len, True, verified, None, orig_status, rep_status)

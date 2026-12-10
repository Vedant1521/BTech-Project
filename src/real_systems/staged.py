"""Bounded multi-actor runtime with four independently schedulable transport stages."""
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
import sqlite3

from jsonschema import validate, ValidationError
from checkpoint_replay.snapshot import canonical_request_bytes
from dpor_explorer.models import EventFootprint


def pack(value):
    return canonical_request_bytes(value)


class MalformedOutput(ValueError):
    pass


class FrozenPolicy:
    """Replay by full request identity. Unseen inputs are open-frontier errors."""
    def __init__(self, rows):
        self.rows = {}
        for request, calls in rows:
            raw = pack(request)
            digest = hashlib.sha256(raw).digest()
            entry = (raw, pack(calls))
            if digest in self.rows and self.rows[digest] != entry:
                raise ValueError("Conflicting frozen response")
            self.rows[digest] = entry

    def identity(self):
        return hashlib.sha256(pack(sorted((d.hex(), v[1].hex()) for d,v in self.rows.items()))).hexdigest()

    def __call__(self, request):
        raw = pack(request)
        saved, decision = self.rows[hashlib.sha256(raw).digest()]
        if saved != raw:
            raise ValueError("Frozen request bytes differ")
        return json.loads(decision)


class SQLiteStore:
    """Effect-only key/value tools over real SQL with traced column access."""
    revision = "sqlite-json-kv/1"
    key_schema = {"type": "string", "minLength": 1}
    tools = [
        {"name": "get", "inputSchema": {"type": "object", "properties": {"key": key_schema},
         "required": ["key"], "additionalProperties": False}, "return_schema": {}},
        {"name": "put", "inputSchema": {"type": "object", "properties": {"key": key_schema, "value": {}},
         "required": ["key", "value"], "additionalProperties": False},
         "return_schema": {"type": "object", "required": ["stored"]}},
    ]

    def commit(self, world, name, args):
        keys = {"read": set(), "write": set()}
        db = sqlite3.connect(":memory:")
        try:
            db.execute("CREATE TABLE kv (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            db.executemany("INSERT INTO kv VALUES (?,?)", ((k, pack(v).decode()) for k,v in world.items()))
            def observe(op, table, column, db_name, trigger):
                if op == sqlite3.SQLITE_READ:
                    keys["read"].add(f"{table}.{column}")
                elif op in (sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE):
                    keys["write"].add(f"{table}.{column or '*'}")
                return sqlite3.SQLITE_OK
            db.set_authorizer(observe)
            if name == "get":
                row = db.execute("SELECT value FROM kv WHERE key=?", (args["key"],)).fetchone()
                result = None if row is None else json.loads(row[0])
            elif name == "put":
                db.execute("INSERT OR REPLACE INTO kv VALUES (?,?)", (args["key"], pack(args["value"]).decode()))
                result = {"stored": args["key"]}
            else:
                raise KeyError(name)
            db.set_authorizer(None)
            updated = {k: json.loads(v) for k,v in db.execute("SELECT key,value FROM kv")}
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
    """State is canonical JSON bytes; all policy calls take place on AgentDecide."""
    def __init__(self, *, name, configs, policies, backend, initial_world, monitor, monitor_version,
                 max_depth, observers=None, barrier=False, retry_after_commit=False, world_seed=0, policy_seed=0):
        if set(configs) != set(policies) or not configs or max_depth < 0:
            raise ValueError("Expected matching actor policies and a nonnegative bound")
        self.name, self.configs, self.policies = name, dict(configs), dict(policies)
        self.backend, self.monitor = backend, monitor
        self.max_depth, self.barrier, self.retry = max_depth, barrier, retry_after_commit
        self.observers = {a: tuple(v) for a,v in (observers or {}).items()}
        if any(a not in configs or any(v not in configs for v in targets) for a,targets in self.observers.items()):
            raise ValueError("Unknown transport recipient")
        self.schemas = {s["name"]: deepcopy(s) for s in backend.tools}
        self.contract = pack(dict(banks={a: p.identity() for a,p in policies.items() if isinstance(p, FrozenPolicy)},
                                  world_seed=world_seed, policy_seed=policy_seed, actors={a: vars(v) for a,v in configs.items()}, tools=list(self.schemas.values()),
                                  backend=backend.revision, monitor=monitor_version, bound=max_depth,
                                  observers=self.observers, barrier=barrier, retry=retry_after_commit,
                                  serializer="canonical-json/v1"))
        self.initial = pack(dict(world=initial_world, world_rng=[world_seed,0], actors={a: dict(turn=0, stopped=False, inbox=[], jobs=[], policy_rng=[policy_seed,0])
                                 for a in configs}, clock=0, committed={}, violations=[]))

    def snapshot(self, state):
        envelope = {"contract": self.contract.hex(), "state": state.hex()}
        return pack({"payload": envelope, "sha256": hashlib.sha256(pack(envelope)).hexdigest()})

    def restore(self, snapshot):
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

    def initial_state(self):
        return self.initial

    def enabled_actions(self, state):
        actors = json.loads(state)["actors"]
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

    def request(self, actor, lane):
        from dataclasses import asdict
        return dict(version=2, actor=actor, **asdict(self.configs[actor]), turn=lane["turn"],
                    policy_rng=deepcopy(lane["policy_rng"]), messages=deepcopy(lane["inbox"]), tool_schemas=list(deepcopy(self.schemas).values()))

    def step_with_footprint(self, state, actor, action):
        if (actor, action) not in self.enabled_actions(state):
            raise ValueError((actor, action))
        data = json.loads(state)
        lane = data["actors"][actor]
        data["clock"] += 1
        reads, writes, deliveries, violations = set(), set(), [], ()
        result = None
        if action == "AgentDecide":
            calls = self.policies[actor](self.request(actor, lane))
            if not isinstance(calls, list):
                raise MalformedOutput("MALFORMED_MODEL_OUTPUT: expected a call batch")
            for i, call in enumerate(calls):
                if not isinstance(call, dict) or set(call) != {"name","arguments"} or not isinstance(call["name"], str) or call["name"] not in self.schemas:
                    raise MalformedOutput("MALFORMED_MODEL_OUTPUT: unknown call")
                try:
                    validate(call["arguments"], self.schemas[call["name"]]["inputSchema"])
                except ValidationError as exc:
                    raise MalformedOutput("MALFORMED_MODEL_OUTPUT: arguments") from exc
                lane["jobs"].append(dict(id=f"{lane['turn']}.{i}", stage="ToolDispatch", call=call, retried=False))
            lane["stopped"] = not calls
            lane["policy_rng"][1] += 1
            lane["turn"] += 1
            result = calls
        else:
            stage, job_id = action.split("/", 1)
            job = next(j for j in lane["jobs"] if j["id"] == job_id)
            call = job["call"]
            identity = pack([actor,job_id]).hex()
            if stage == "ToolDispatch":
                job["stage"] = "EffectCommit"
            elif stage == "EffectCommit":
                if identity not in data["committed"]:
                    world, result, access = self.backend.commit(data["world"], call["name"], call["arguments"])
                    validate(result, self.schemas[call["name"]]["return_schema"])
                    data["world"] = world
                    data["committed"][identity] = result
                    reads.update(access["read"])
                    writes.update(access["write"])
                    violations = tuple(self.monitor(world, actor, call, result))
                    data["violations"].extend([vars(v) for v in violations])
                result = data["committed"][identity]
                if self.retry and not job["retried"]:
                    job.update(stage="ToolDispatch", retried=True)
                else:
                    job["stage"] = "ObservationDeliver"
            else:
                message = dict(sender=actor, call=call, result=data["committed"][identity], id=job_id)
                for recipient in dict.fromkeys((actor, *self.observers.get(actor, ()))):
                    data["actors"][recipient]["inbox"].append(message)
                    deliveries.append((recipient, message))
                lane["jobs"].remove(job)
                result = message
        # Opaque user policies and monitors may read arbitrary parts of their input.
        fp = EventFootprint(frozenset(reads), frozenset(writes), frozenset(reads), frozenset(writes),
                            frozenset(writes), action, instrumented=False, deliveries=tuple(deliveries))
        return pack(data), result, violations, fp

    def has_unfinished_work(self, state):
        return any(not a["stopped"] for a in json.loads(state)["actors"].values())

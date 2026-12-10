"""Pair certificates for the finite isolated-instruction product.

Projection drops only other actors' private counters. Their enabledness,
outputs and monitor events cannot depend on either retained actor's counter.
"""
from contextlib import closing
from dataclasses import asdict, dataclass
import hashlib
from functools import cache
import inspect
from pathlib import Path
import sqlite3

from checkpoint_replay.snapshot import canonical_request_bytes
from . import certification
from .product import LocalProduct, Instruction


def sha(data):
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

    def digest(self):
        return sha(canonical_request_bytes({k: sha(v) for k, v in asdict(self).items()}))


@cache
def source(fn):
    """A callable's source stays fixed in one imported build. New processes rehash it."""
    return inspect.getsource(fn).encode("utf-8")


def contract(program_a, program_b):
    return SchemaKey(
        implementation=source(LocalProduct) + source(certification.certify_swap),
        schema=source(Instruction),
        reply_contract=source(certification.transition_outcome),
        serializer=source(canonical_request_bytes),
        monitor=source(certification.ActionOutcome) + source(certification._merge_recipient_obs),
        guards=source(LocalProduct.enabled_actions),
        slice_spec=canonical_request_bytes([[asdict(i) for i in p] for p in (program_a, program_b)])
                   + source(check_projection) + source(certification.LocalSwapDomain),
    )


class PairCache:
    def __init__(self, path):
        self.path = Path(path)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS certificates (id TEXT PRIMARY KEY, accepted INTEGER, checksum TEXT)")

    def lookup(self, key):
        with closing(sqlite3.connect(self.path)) as db, db:
            row = db.execute("SELECT accepted, checksum FROM certificates WHERE id=?", (key,)).fetchone()
        if row is None:
            return None
        verdict, checksum = row
        if verdict not in (0, 1) or checksum != sha(f"{key}:{verdict}".encode()):
            raise ValueError("Corrupt certificate cache")
        return bool(verdict)

    def resolve(self,key,compute):
        verdict=self.lookup(key)
        if verdict is not None:
            return verdict,True
        verdict=compute()
        self.store(key,verdict)
        return verdict,False

    def store(self, key, accepted):
        verdict = int(accepted)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT OR IGNORE INTO certificates VALUES (?, ?, ?)",
                       (key, verdict, sha(f"{key}:{verdict}".encode())))


def check_projection(a, b, telemetry=None):
    machine = LocalProduct("pair", {"left": a, "right": b})
    for i, left in enumerate(a):
        for j, right in enumerate(b):
            domain = certification.LocalSwapDomain(machine, (i, j), 2)
            cert=certification.certify_swap(domain, ("left", left.action), ("right", right.action))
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
                    verdict,hit=check_projection(a,b,telemetry),False
                else:
                    verdict,hit=cache.resolve(contract(a,b).digest(),lambda: check_projection(a,b,telemetry))
                hits += int(hit)
                checks += int(not hit)
                local[group] = verdict
            if not local[group]:
                isolated.difference_update((left, workflow.actors[j]))
    return isolated, checks, hits

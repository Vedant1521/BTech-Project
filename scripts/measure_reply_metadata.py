#!/usr/bin/env python3
"""How many different requests arise when tool replies also carry metadata? Scripted agents, no model.

  PYTHONHASHSEED=0 .venv/bin/python scripts/measure_reply_metadata.py --out runs/p1-reply-metadata/size.json

The six ported workflows are searched four times: with their own replies, with the time each returned
record was last changed, with a store revision that rises on each write, and with a number that rises
on each call, as a request time or ID would. Time is the number of calls made so far by all agents.
Only replies that read get last-changed times: many tools answer a write with a short text.
The agents never look at what was added, so their decisions stay the same by construction.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from exhaustive_ref.stateful import cached_decisions, search_states
from measure_search_cost import save
from workflow_specs.ported import PORTS, build_ported

KINDS = ("none", "records", "writes", "calls")
LIMIT_S = 50.0


def record_of(path: str) -> str | None:
    """`db:orders.7.status` belongs to the record `orders.7`; `db:orders#keys` belongs to none."""
    table, _, rest = path.removeprefix("db:").partition(".")
    record = rest.split(".")[0]
    return f"{table}.{record}" if record and record not in ("#all", "*") else None


class Numbered:
    """Adds a counter, or the last-changed times of the returned records, to every reply of a backend."""

    def __init__(self, inner: Any, kind: str) -> None:
        self._inner, self._kind = inner, kind

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    def commit_for_actor(self, world: dict[str, Any], actor: str, name: str, args: dict[str, Any]) -> tuple[Any, Any, dict[str, Any]]:
        before = json.dumps(world["db"], sort_keys=True)
        world, result, access = self._inner.commit_for_actor(world, actor, name, args)
        changed = json.dumps(world["db"], sort_keys=True) != before
        if changed or self._kind != "writes":
            world["number"] = world.get("number", 0) + 1
        if self._kind != "records":
            return world, {"result": result, "number": world.get("number", 0)}, access
        times = dict(world.get("times", {}))
        if changed:
            times |= {record: world["number"] for path in access["write"] if (record := record_of(path))}
        world["times"] = times
        returned = {record_of(path) for path in access["read"] if path.endswith(".#all")} - {None}
        if access["write"]:
            returned = set()
        return world, {"result": result, "changed_at": {record: times.get(record, 0) for record in sorted(returned)}}, access


def build_numbered(name: str, kind: str) -> Any:
    workflow = build_ported(name)
    if kind != "none":
        def plain(policy: Any) -> Any:
            return lambda request: policy({**request, "messages": [{**m, "result": m["result"]["result"]} for m in request["messages"]]})

        workflow.backend = Numbered(workflow.backend, kind)
        workflow.policies = {agent: plain(policy) for agent, policy in workflow.policies.items()}
    return workflow


def measure(job: tuple[str, str], limit_s: float = LIMIT_S) -> dict[str, Any]:
    name, kind = job
    workflow = build_numbered(name, kind)
    with cached_decisions(workflow) as cache:
        found = search_states(workflow, timeout_s=limit_s)
    requests, decisions = len(cache.requests), len(cache.distinct_decisions())
    return {
        "workflow": name, "added": kind, "requests": requests, "decisions": decisions, "ratio": round(requests / decisions, 2),
        "states": found.states, "finished": not found.timed_out,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--kinds", nargs="+", choices=KINDS, default=KINDS)
    parser.add_argument("--limit-s", type=float, default=LIMIT_S, help="seconds per search")
    args = parser.parse_args()
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")
    jobs = [(name, kind) for kind in args.kinds for name in sorted(PORTS, key=lambda name: -PORTS[name].depth())]
    with ProcessPoolExecutor(min(6, max(1, (os.cpu_count() or 2) - 2))) as pool:
        rows = list(pool.map(partial(measure, limit_s=args.limit_s), jobs))
    medians = {kind: round(statistics.median(r["ratio"] for r in rows if r["added"] == kind), 2) for kind in args.kinds}
    save(args.out, Path(__file__), {"label": "exploratory, scripted agents", "limit_s": args.limit_s, "rows": rows, "median_ratio": medians})
    for r in rows:
        print(f"{r['added']:8}{r['workflow']:20}requests {r['requests']:>4} decisions {r['decisions']:>3} ({r['ratio']}x) {'' if r['finished'] else 'stopped at the time limit, counts are partial'}")
    print(medians)


if __name__ == "__main__":
    main()

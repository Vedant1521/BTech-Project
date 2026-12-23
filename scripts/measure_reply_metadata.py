#!/usr/bin/env python3
"""How many different requests arise when tool replies also carry metadata? Scripted agents, no model.

  PYTHONHASHSEED=0 .venv/bin/python scripts/measure_reply_metadata.py --out runs/p1-reply-metadata/size.json

The six ported workflows are searched three times: with their own replies, with a store revision
that rises on each write, and with a number that rises on each call, as a time or request ID would.
The agents never look at the added number, so their decisions stay the same by construction.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from exhaustive_ref.stateful import cached_decisions, search_states
from measure_search_cost import save
from workflow_specs.ported import PORTS, build_ported

KINDS = ("none", "writes", "calls")
LIMIT_S = 50.0


class Numbered:
    """Adds a counter to every reply of a backend."""

    def __init__(self, inner: Any, kind: str) -> None:
        self._inner, self._kind = inner, kind

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    def commit_for_actor(self, world: dict[str, Any], actor: str, name: str, args: dict[str, Any]) -> tuple[Any, Any, dict[str, Any]]:
        before = json.dumps(world["db"], sort_keys=True)
        world, result, access = self._inner.commit_for_actor(world, actor, name, args)
        if self._kind == "calls" or json.dumps(world["db"], sort_keys=True) != before:
            world["number"] = world.get("number", 0) + 1
        return world, {"result": result, "number": world.get("number", 0)}, access


def build_numbered(name: str, kind: str) -> Any:
    workflow = build_ported(name)
    if kind != "none":
        def plain(policy: Any) -> Any:
            return lambda request: policy({**request, "messages": [{**m, "result": m["result"]["result"]} for m in request["messages"]]})

        workflow.backend = Numbered(workflow.backend, kind)
        workflow.policies = {agent: plain(policy) for agent, policy in workflow.policies.items()}
    return workflow


def measure(job: tuple[str, str]) -> dict[str, Any]:
    name, kind = job
    workflow = build_numbered(name, kind)
    with cached_decisions(workflow) as cache:
        found = search_states(workflow, timeout_s=LIMIT_S)
    requests, decisions = len(cache.requests), len(cache.distinct_decisions())
    return {
        "workflow": name, "added": kind, "requests": requests, "decisions": decisions, "ratio": round(requests / decisions, 2),
        "states": found.states, "finished": not found.timed_out,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")
    jobs = [(name, kind) for kind in KINDS for name in sorted(PORTS, key=lambda name: -PORTS[name].depth())]
    with ProcessPoolExecutor(min(6, max(1, (os.cpu_count() or 2) - 2))) as pool:
        rows = list(pool.map(measure, jobs))
    medians = {kind: round(statistics.median(r["ratio"] for r in rows if r["added"] == kind), 2) for kind in KINDS}
    save(args.out, Path(__file__), {"label": "exploratory, scripted agents", "limit_s": LIMIT_S, "rows": rows, "median_ratio": medians})
    for r in rows:
        print(f"{r['added']:8}{r['workflow']:20}requests {r['requests']:>4} decisions {r['decisions']:>3} ({r['ratio']}x) {'' if r['finished'] else 'stopped at the time limit, counts are partial'}")
    print(medians)


if __name__ == "__main__":
    main()

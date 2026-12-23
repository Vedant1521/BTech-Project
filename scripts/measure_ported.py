"""Size and request counts for the six workflows adapted from public benchmarks.

Usage: PYTHONHASHSEED=0 PYTHONPATH=src python3 scripts/measure_ported.py --out FILE

Stateful search gives the full answer. Each DPOR mode must find the same hazards. Policies are
scripted, so requests per decision here is only a first look at K1, which needs a live model.
Times are single runs with several workflows running side by side, so read them as rough.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from itertools import permutations
from pathlib import Path
from typing import Any, Iterator

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from dpor_explorer.explorer import explore_workflow
from exhaustive_ref.stateful import cached_decisions, search_states
from measure_search_cost import SOUND, count_tool_runs, save
from workflow_specs.ported import PORTS, build_ported

LIMIT_S = 180.0  # a run that reaches this is reported as incomplete, never as a result


def shared_state(state: bytes) -> str:
    return json.dumps(json.loads(state)["world"]["db"], sort_keys=True)


@contextmanager
def final_states(workflow: Any) -> Iterator[set[str]]:
    """Collect the shared state at the end of every explored run."""
    found: set[str] = set()
    original = workflow.enabled_actions

    def watch(state: bytes) -> Any:
        enabled = original(state)
        if not enabled:
            found.add(shared_state(state))
        return enabled

    workflow.enabled_actions = watch
    try:
        yield found
    finally:
        del workflow.enabled_actions


def one_at_a_time(workflow: Any) -> tuple[set[str], set[Any]]:
    """Final shared states and hazards when the agents run one after another, in every order."""
    results, hazards = set(), set()
    for order in permutations(workflow.configs):
        state = workflow.initial_state()
        for agent in order:
            while mine := [choice for choice in workflow.enabled_actions(state) if choice[0] == agent]:
                state, _reply, found, _footprint = workflow.step_with_footprint(state, *mine[0])
                hazards.update(found)
        results.add(shared_state(state))
    return results, hazards


def measure(name: str) -> dict[str, Any]:
    workflow = build_ported(name)
    runs = {"stateful": lambda: search_states(workflow, timeout_s=LIMIT_S)}
    for mode in SOUND:
        runs[mode.value] = lambda mode=mode: explore_workflow(workflow, mode, auto_certify=False, timeout_s=LIMIT_S)

    rows: list[dict[str, Any]] = []
    reference = requests = finals = None
    for method, run in runs.items():
        with cached_decisions(workflow) as cache, count_tool_runs(workflow) as tools, final_states(workflow) as ends:
            result = run()
        if reference is None:
            reference, requests, finals = result, cache.requests, set(ends)
        stateful = method == "stateful"
        rows.append({
            "method": method,
            "timed_out": result.timed_out,
            "schedules": result.schedules if stateful else result.schedules_explored,
            "steps": result.transitions if stateful else result.tool_calls,
            "tool_runs": tools[0],
            "model_calls_uncached": cache.lookups,
            "model_calls_cached": cache.model_calls,
            "same_requests_as_stateful": cache.requests == requests,
            "final_states": len(ends),
            "missing_final_states": len(finals - ends),
            "missing_hazards": len(reference.signatures - result.signatures),
            "unexpected_hazards": len(result.signatures - reference.signatures),
            "elapsed_ms": round(result.elapsed_ms, 1),
        })
        if stateful:
            decisions = cache.distinct_decisions()
    port = PORTS[name]
    serial_finals, serial_hazards = one_at_a_time(workflow)
    turns = {(r["actor"], r["turn"]) for r in map(json.loads, requests)}
    return {
        "workflow": name, "source": port.source, "suite": port.suite, "tasks": list(port.agents), "label": "adapted",
        "most_calls": [calls for _text, calls, _agent in port.agents.values()],
        "states": reference.states,
        "hazards": sorted([s.invariant, s.role, s.detail] for s in reference.signatures),
        # The rest also happen when the tasks simply run one after another, so they are not races.
        "hazards_needing_interleaving": sorted([s.invariant, s.role, s.detail] for s in reference.signatures - serial_hazards),
        "requests": len(requests),
        "decisions": len(decisions),
        "requests_per_decision": round(len(requests) / len(decisions), 2),
        # Reached only if an agent decides the same thing on every request it can see at a turn.
        "most_requests_per_decision": round(len(requests) / len(turns), 2),
        "final_states": len(finals),
        "final_states_no_serial_order_gives": len(finals - serial_finals),
        "methods": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")

    slowest_first = sorted(PORTS, key=lambda name: -PORTS[name].max_depth)
    with ProcessPoolExecutor(min(len(PORTS), max(1, (os.cpu_count() or 2) - 2))) as pool:
        results = sorted(pool.map(measure, slowest_first), key=lambda r: list(PORTS).index(r["workflow"]))

    wrong = [
        (r["workflow"], m["method"]) for r in results for m in r["methods"]
        if m["timed_out"] or m["missing_hazards"] or m["unexpected_hazards"] or not m["same_requests_as_stateful"]
    ]
    if wrong:
        raise SystemExit(f"Incomplete, or different from the stateful reference: {wrong}")
    medians = {key: statistics.median(r[key] for r in results) for key in ("requests_per_decision", "most_requests_per_decision")}
    save(args.out, Path(__file__), {"limit_s": LIMIT_S, "workflows": results, "medians": medians})

    for r in results:
        full, field = r["methods"][0], next(m for m in r["methods"] if m["method"] == "field_rw_dpor")
        print(
            f"{r['workflow']:20}states {r['states']:>6,} schedules {full['schedules']:.1e} | DPOR schedules {field['schedules']:>3} "
            f"tool runs {full['tool_runs']:>6,} -> {field['tool_runs']:>4} | requests {r['requests']:>3} decisions {r['decisions']:>3} "
            f"({r['requests_per_decision']}x, at most {r['most_requests_per_decision']}x) | hazards {len(r['hazards'])} (races {len(r['hazards_needing_interleaving'])}) | ends {r['final_states']} (non-serial {r['final_states_no_serial_order_gives']}) "
            f"| {full['elapsed_ms'] / 1000:.0f} s"
        )
        for m in r["methods"][1:]:
            if m["missing_final_states"]:
                print(f"{'':20}{m['method']} skips {m['missing_final_states']} of {full['final_states']} final states")
    print(f"medians: {medians}")


if __name__ == "__main__":
    main()

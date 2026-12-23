"""For which pairs of benchmark tasks can order matter, on the benchmark's own tools?

Both agents make exactly the calls of the benchmark's reference answer, whatever they read. No
model is called. So this says which pairs *meet* and what overlapping *can* do. It does not say
how a live agent would react.

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/measure_original_tasks.py --out runs/original-tasks/tau2.json
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from measure_search_cost import save
from workflow_specs.original_tools import TAU2_FILES, Call, Changed, tau2

CONTROLS = 300  # pairs per domain that share no written record, run in every order as a check


def every_order(domain: str, first: list[Call], second: list[Call]) -> dict[str, Any]:
    """Run two fixed lists of calls in every order, joining orders that reach the same records."""
    source, calls = tau2(domain), (first, second)
    replies: dict[tuple[int, int], set[str]] = {}  # (agent, call) -> what it was told, over all orders
    layer: dict[tuple[int, int], dict[str, Changed]] = {(0, 0): {"": {}}}
    for _ in range(len(first) + len(second)):
        following: dict[tuple[int, int], dict[str, Changed]] = {}
        for done, states in layer.items():
            for agent in (0, 1):
                if done[agent] == len(calls[agent]):
                    continue
                after = (done[0] + (agent == 0), done[1] + (agent == 1))
                for changed in states.values():
                    reply = source.call(changed, *calls[agent][done[agent]])
                    replies.setdefault((agent, done[agent]), set()).add(source.told(reply))
                    following.setdefault(after, {})[json.dumps(reply.changed)] = reply.changed
        layer = following
    ends = {source.result(changed) for states in layer.values() for changed in states.values()}
    in_turn = {source.result(source.run([*a, *b])[1]) for a, b in ((first, second), (second, first))}
    return {
        "results": len(ends),
        "results_never_in_turn": len(ends - in_turn),
        "some_reply_differs": any(len(texts) > 1 for texts in replies.values()),
    }


def alone(domain: str, task: str) -> dict[str, Any]:
    source = tau2(domain)
    calls = source.tasks[task]
    replies, changed = source.run(calls)
    refused = [name for (name, _), reply in zip(calls, replies) if reply.refused]
    return {
        "reads": frozenset().union(*(r.reads for r in replies)),
        "writes": frozenset().union(*(r.writes for r in replies)),
        "result": source.result(changed) if changed else "",
        "refused_lookups": sum(name.startswith(("get_", "find_")) for name in refused),
        "refused_changes": [name for name in refused if not name.startswith(("get_", "find_"))],
    }


def _alone(job: tuple[str, str]) -> dict[str, Any]:
    return alone(*job)


def _every_order(job: tuple[str, str, str]) -> dict[str, Any]:
    domain, a, b = job
    return every_order(domain, tau2(domain).tasks[a], tau2(domain).tasks[b])


def measure(domain: str, pool: ProcessPoolExecutor) -> dict[str, Any]:
    names = list(tau2(domain).tasks)
    tasks = dict(zip(names, pool.map(_alone, [(domain, name) for name in names], chunksize=4)))
    left_out = {name: task["refused_changes"] for name, task in tasks.items() if task["refused_changes"]}
    kept = [name for name in names if name not in left_out]

    same_job, both_write, meeting, apart = [], 0, [], []
    for a, b in combinations(kept, 2):
        one, other = tasks[a], tasks[b]
        if one["result"] and one["result"] == other["result"]:
            same_job.append([a, b])
            continue
        both_write += bool(one["writes"] & other["writes"])
        touches = one["writes"] & (other["reads"] | other["writes"]) or other["writes"] & one["reads"]
        (meeting if touches else apart).append((domain, a, b))

    found = list(pool.map(_every_order, meeting, chunksize=2))
    controls = random.Random(20261224).sample(apart, min(CONTROLS, len(apart)))
    for job, outcome in zip(controls, pool.map(_every_order, controls, chunksize=8)):
        if outcome["results"] != 1 or outcome["some_reply_differs"]:
            raise SystemExit(f"Order matters for {job}, although no written record is shared: {outcome}")

    pairs = len(meeting) + len(apart)
    counts = {
        "share_a_written_record": len(meeting),
        "both_write_one_record": both_write,
        "order_changes_a_reply": sum(f["some_reply_differs"] for f in found),
        "order_changes_the_result": sum(f["results"] > 1 for f in found),
        "result_never_in_turn": sum(f["results_never_in_turn"] > 0 for f in found),
    }
    return {
        "tasks": len(names),
        "left_out_because_the_reference_answer_is_refused_a_change": left_out,
        "tasks_with_a_refused_lookup": sum(t["refused_lookups"] > 0 for t in tasks.values()),
        "tasks_that_change_nothing": sum(not tasks[name]["writes"] for name in kept),
        "pairs_that_are_the_same_job": same_job,
        "other_pairs": pairs,
        "counts": counts,
        "percent": {name: round(100 * count / pairs, 2) for name, count in counts.items()},
        "controls_run": len(controls),
        "pairs_that_meet": [
            {"tasks": [a, b], **outcome} for (_, a, b), outcome in zip(meeting, found)
            if outcome["some_reply_differs"] or outcome["results"] > 1
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 3)) as pool:
        domains = {domain: measure(domain, pool) for domain in TAU2_FILES}
    save(args.out, Path(__file__), {"benchmark_files": TAU2_FILES, "domains": domains})
    print(json.dumps({d: {k: v for k, v in found.items() if k != "pairs_that_meet"} for d, found in domains.items()}, indent=1))


if __name__ == "__main__":
    main()

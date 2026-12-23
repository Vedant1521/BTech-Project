"""Run RECONTEST on the six reuse pairs and compare it with a fresh DPOR search.

Usage: PYTHONHASHSEED=0 PYTHONPATH=src python3 scripts/measure_reuse_baselines.py --out FILE

RECONTEST depends on the run it observes, so each pair is tried from every agent priority
order and from 64 seeded random schedules. A start "misses" when some violation that the new
version can reach is not found. Policies are scripted, so no hosted model is called.
"""
from __future__ import annotations

import argparse
import os
import random
import statistics
import sys
from itertools import permutations
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from dpor_explorer.explorer import ExplorerMode, explore_workflow
from dpor_explorer.heldout_runner import evaluate_single_policy_staged_reuse_patterns
from exhaustive_ref.stateful import search_states
from measure_search_cost import count_tool_runs, save
from workflow_specs.recontest import Pick, by_priority, run_recontest
from workflow_specs.unseen import build_unseen_sqlite_escrow_staged

SEEDS = 64


def reuse_pairs() -> list[tuple[Any, Any, tuple[str, ...]]]:
    """(old version, new version, edited tools) for the five recorded patterns and unseen U4."""
    pairs: list[tuple[Any, Any, tuple[str, ...]]] = []

    def collect(old: Any, new: Any, *, changed_actions: tuple[str, ...], **_unused: Any) -> dict[str, Any]:
        pairs.append((old, new, changed_actions))
        return {}

    evaluate_single_policy_staged_reuse_patterns(collect)
    old, new = (build_unseen_sqlite_escrow_staged(rich_epoch=rich) for rich in (False, True))
    return [*pairs, (old, new, ("get",))]


def random_pick(seed: int) -> Pick:
    rng = random.Random(seed)
    return lambda _state, enabled: rng.choice(enabled)


def measure(old: Any, new: Any, edited: tuple[str, ...]) -> list[dict[str, Any]]:
    before, after = search_states(old).signatures, search_states(new).signatures
    with count_tool_runs(new) as tools:
        fresh = explore_workflow(new, ExplorerMode.FIELD_RW_DPOR, auto_certify=False)
    if fresh.signatures != after:
        raise SystemExit(f"Fresh DPOR disagrees with the stateful reference on {new.name}")
    starts = {
        "priority_orders": [lambda order=order: by_priority(order) for order in permutations(sorted(new.configs))],
        "random_seeds": [lambda seed=seed: random_pick(seed) for seed in range(SEEDS)],
    }
    rows = []
    for order_pairs in (False, True):
        for kind, picks in starts.items():
            results = [run_recontest(old, new, pick, lambda s: s[1] in edited, order_pairs=order_pairs) for pick in picks]
            if any(r.signatures - after for r in results):
                raise SystemExit(f"RECONTEST reported an unreachable violation on {new.name}")
            rows.append({
                "workflow": new.name,
                "method": "recontest_plus_order_pairs" if order_pairs else "recontest_published",
                "starts": kind,
                "start_count": len(results),
                "violations_old": len(before),
                "violations_new": len(after),
                "introduced": len(after - before),
                "starts_that_miss": sum(bool(after - r.signatures) for r in results),
                "candidates_max": max(r.candidates for r in results),
                "infeasible_candidates": sum(r.candidates - r.feasible for r in results),
                "new_version_runs_median": statistics.median(r.runs for r in results),
                "new_version_runs_max": max(r.runs for r in results),
                "tool_runs_median": statistics.median(r.tool_runs for r in results),
                "fresh_dpor_schedules": fresh.schedules_explored,
                "fresh_dpor_tool_runs": tools[0],
            })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")
    rows = [row for pair in reuse_pairs() for row in measure(*pair)]
    save(args.out, Path(__file__), {"random_seeds": SEEDS, "rows": rows})
    for r in rows:
        print(
            f"{r['workflow']:28}{r['method']:28}{r['starts']:17}miss {r['starts_that_miss']:>2}/{r['start_count']:<3}"
            f"runs {r['new_version_runs_median']:g} (max {r['new_version_runs_max']}) tools {r['tool_runs_median']:g}"
            f" | fresh DPOR {r['fresh_dpor_schedules']} runs, {r['fresh_dpor_tool_runs']} tools"
        )


if __name__ == "__main__":
    main()

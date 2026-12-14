"""Run Stateless DPOR over real external systems (SQLite, Git+pytest, HTTP K8s)."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from real_systems.git_backend import GitSharedRepoBackend, GitSharedRepoProgram
from real_systems.k8s_http_backend import K8sSieveHttpBackend, K8sSieveHttpProgram
from real_systems.sqlite_backend import (
    SqliteRoutingBackend,
    SqliteRoutingProgram,
    SqliteShardBatchBackend,
    SqliteShardBatchProgram,
)
from real_systems.stateless_dpor import explore_real_system


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--scheduler",
        choices=("optimal", "sleep", "source", "persistent", "odpor_observers", "albert"),
        default="optimal",
    )
    args = parser.parse_args()
    mode_map = {
        "optimal": "field_rw_dpor",
        "sleep": "field_rw_dpor",
        "source": "source_dpor",
        "persistent": "persistent_dpor",
        "odpor_observers": "odpor_observers",
        "albert": "albert_odpor_cs_ob",
    }
    chosen_mode = mode_map[args.scheduler]
    benchmarks = [
        (
            SqliteRoutingBackend(rich_receipt=False, atomic_guard=False),
            SqliteRoutingProgram(include_capacity=False),
        ),
        (
            SqliteRoutingBackend(rich_receipt=True, atomic_guard=False),
            SqliteRoutingProgram(include_capacity=False),
        ),
        (
            SqliteRoutingBackend(rich_receipt=False, atomic_guard=True),
            SqliteRoutingProgram(include_capacity=False),
        ),
        (
            SqliteRoutingBackend(rich_receipt=False, atomic_guard=False, include_capacity=True),
            SqliteRoutingProgram(include_capacity=True),
        ),
        (
            SqliteShardBatchBackend(num_shards=3, steps_per_shard=2, faulty_shard0=True),
            SqliteShardBatchProgram(num_shards=3, steps_per_shard=2),
        ),
        (
            GitSharedRepoBackend(commit_bound_digest=False, num_writers=2),
            GitSharedRepoProgram(disjoint_branches=False, num_writers=2),
        ),
        (
            GitSharedRepoBackend(commit_bound_digest=True, num_writers=2),
            GitSharedRepoProgram(disjoint_branches=False, num_writers=2),
        ),
        (
            GitSharedRepoBackend(disjoint_branches=True, num_writers=3),
            GitSharedRepoProgram(disjoint_branches=True, num_writers=3),
        ),
        (
            K8sSieveHttpBackend(scenario="resize_pvc", rich_receipt=False),
            K8sSieveHttpProgram(scenario="resize_pvc"),
        ),
        (
            K8sSieveHttpBackend(scenario="resize_pvc", rich_receipt=True),
            K8sSieveHttpProgram(scenario="resize_pvc"),
        ),
        (
            K8sSieveHttpBackend(scenario="recreate", rich_receipt=False),
            K8sSieveHttpProgram(scenario="recreate"),
        ),
        (
            K8sSieveHttpBackend(scenario="recreate", rich_receipt=True),
            K8sSieveHttpProgram(scenario="recreate"),
        ),
    ]

    print(f"Scheduler: {args.scheduler}", flush=True)
    print(
        "| Real Backend | Exh Sched | DPOR Sched | Red% | Exh Calls | DPOR Calls | Exh Replays | DPOR Replays | Exh(ms) | DPOR(ms) | Sigs | Miss | Unexp |",
        flush=True,
    )
    print("| --- |" + " ---: |" * 12, flush=True)
    try:
        for backend, program in benchmarks:
            exh = explore_real_system(backend, program, use_dpor=False)
            dpor = explore_real_system(backend, program, use_dpor=True, mode=chosen_mode)
            red = (1.0 - dpor.schedules_explored / max(1, exh.schedules_explored)) * 100.0
            miss = len(exh.signatures - dpor.signatures)
            unexp = len(dpor.signatures - exh.signatures)
            print(
                f"| `{backend.name}` | {exh.schedules_explored} | {dpor.schedules_explored} "
                f"| {red:.1f}% | {exh.tool_calls_executed} | {dpor.tool_calls_executed} "
                f"| {exh.prefix_replays} | {dpor.prefix_replays} | {exh.elapsed_ms:.1f} | {dpor.elapsed_ms:.1f} | {len(exh.signatures)} | {miss} | {unexp} |",
                flush=True,
            )
            if miss or unexp:
                raise AssertionError(f"{backend.name}: missing={exh.signatures - dpor.signatures}, unexpected={dpor.signatures - exh.signatures}")
    finally:
        for backend, _ in benchmarks:
            if hasattr(backend, "close_seed"):
                backend.close_seed()


if __name__ == "__main__":
    main()

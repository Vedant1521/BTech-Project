"""Compare stateful search plus a decision cache with the DPOR modes on U1-U4.

Usage: PYTHONHASHSEED=0 PYTHONPATH=src python3 scripts/measure_search_cost.py --out FILE

Every row is checked against the stateful result. Model calls are counted twice: without a
cache (every agent decision reaches the model) and with an exact-match cache (one call per
distinct request). Policies are scripted, so no hosted model is called.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import random
import statistics
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dpor_explorer.explorer import ExplorerMode, explore_workflow
from dpor_explorer.schema_cache import certify_workflow_all_pairs_cached
from exhaustive_ref.stateful import cached_decisions, search_states
from live_agents.files import write_whole
from workflow_specs import unseen as u

SOUND = (
    ExplorerMode.SOURCE_DPOR,
    ExplorerMode.FIELD_RW_DPOR,
    ExplorerMode.ODPOR_OBSERVERS,
    ExplorerMode.ALBERT_ODPOR_CS_OB,
)
LIMIT_S = 2.0  # per run; a timed-out run is reported as incomplete, never as a result


def finite_cases() -> list[Any]:
    flags = ((False, False), (True, False), (True, True))
    return [
        *(u.MatchedUnseenK8sHpaWorkflow(rich_receipt=r, guard_generation=g) for r, g in flags),
        *(u.MatchedUnseenGitMergeQueueWorkflow(commit_bound_digest=r, guard_merge=g) for r, g in flags),
        *(u.MatchedUnseenMcpRefundWorkflow(rich_epoch=r, guard_epoch=g) for r, g in flags),
        *(u.MatchedUnseenSqliteEscrowWorkflow(rich_epoch=r) for r in (False, True)),
        *(u.MatchedUnseenSkuBatchWorkflow(num_skus=n, include_auditor=a) for a in (False, True) for n in (3, 4, 6, 8)),
        u.MatchedUnseenSkuBatchWorkflow(num_skus=10, include_auditor=False),
    ]


def staged_cases() -> list[tuple[Any, Callable[[], None]]]:
    cases: list[tuple[Any, Callable[[], None]]] = []
    for build in (u.build_unseen_k8s_staged, u.build_unseen_git_staged, u.build_unseen_mcp_staged):
        for arm in ("minimal", "rich"):
            built = build(arm=arm)
            cases.append((built[-1], built[1].close_seed if len(built) == 3 else lambda: None))
    cases += [(u.build_unseen_sqlite_escrow_staged(rich_epoch=r), lambda: None) for r in (False, True)]
    return cases


@contextmanager
def count_tool_runs(workflow: Any) -> Iterator[list[int]]:
    """Count committed tool effects, including any repeated by probing."""
    backend, runs = workflow.backend, [0]
    name = "commit_for_actor" if hasattr(backend, "commit_for_actor") else "commit"
    original = getattr(backend, name)

    def counted(*args: Any) -> Any:
        runs[0] += 1
        return original(*args)

    setattr(backend, name, counted)
    try:
        yield runs
    finally:
        delattr(backend, name)


def median_ms(runs: dict[str, Callable[[], Any]], repeats: int, rng: random.Random) -> dict[str, float]:
    """Median wall time per method, with the order shuffled in each repeat."""
    samples: dict[str, list[float]] = {name: [] for name in runs}
    for _ in range(repeats):
        for name in rng.sample(sorted(runs), len(runs)):
            started = time.perf_counter()
            runs[name]()
            samples[name].append((time.perf_counter() - started) * 1000.0)
    return {name: round(statistics.median(values), 3) for name, values in samples.items()}


def measure(workflow: Any, *, staged: bool, rng: random.Random) -> list[dict[str, Any]]:
    methods: dict[str, Callable[[], Any]] = {"stateful": lambda: search_states(workflow, timeout_s=LIMIT_S)}
    for mode in SOUND:
        methods[mode.value] = lambda mode=mode: explore_workflow(workflow, mode, auto_certify=False, timeout_s=LIMIT_S)
    if not staged:
        def certified() -> Any:
            pairs = certify_workflow_all_pairs_cached(workflow)[0]
            return explore_workflow(
                workflow, ExplorerMode.CERTIFIED_OBSERVER_DPOR,
                certified_action_pairs=pairs, auto_certify=False, timeout_s=LIMIT_S,
            )
        methods["certified_observer_dpor_cold"] = certified

    rows, reference, all_requests = [], None, None
    for name, run in methods.items():
        if staged:
            with cached_decisions(workflow) as cache, count_tool_runs(workflow) as tools:
                result = run()
            all_requests = all_requests if all_requests is not None else cache.requests
            llm = {
                "tool_runs": tools[0],
                "model_calls_uncached": cache.lookups,
                "model_calls_cached": cache.model_calls,
                "same_requests_as_stateful": cache.requests == all_requests,
                "distinct_decisions": len(cache.distinct_decisions()),
            }
        else:
            result, llm = run(), {}
        reference = reference if reference is not None else result
        stateful = name == "stateful"
        rows.append({
            "workflow": workflow.name, "method": name, "staged": staged,
            "schedules": result.schedules if stateful else result.schedules_explored,
            "states": result.states if stateful else None,
            "steps": result.transitions if stateful else result.tool_calls,
            "violations": len(result.signatures),
            "missing": len(reference.signatures - result.signatures),
            "unexpected": len(result.signatures - reference.signatures),
            "timed_out": result.timed_out,
            **llm,
        })
    quick = {row["method"]: methods[row["method"]] for row in rows if not row["timed_out"]}
    times = median_ms(quick, 3 if staged else 5, rng)
    for row in rows:
        row["median_ms"] = times.get(row["method"])
    return rows


def save(out: Path, script: Path, results: dict[str, Any]) -> None:
    """Write the results with the versions and source hashes that produced them."""
    import jsonschema

    sources = [Path(__file__).resolve(), script.resolve(), *sorted((ROOT / "src").rglob("*.py"))]
    record = {
        "python": sys.version.split()[0],
        "platform": f"{platform.system()} {platform.machine()}",
        "jsonschema": getattr(jsonschema, "__version__", "local stand-in that checks required keys only"),
        "revision": os.environ.get("OUR_COMMIT") or subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),  # Kaggle's machine has our files, but not git
        "sources": {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for p in sources},
        **results,
    }
    write_whole(out, json.dumps(record, indent=1, sort_keys=True) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")

    rng, rows = random.Random(20261223), []
    for workflow in finite_cases():
        rows += measure(workflow, staged=False, rng=rng)
    for workflow, close in staged_cases():
        try:
            rows += measure(workflow, staged=True, rng=rng)
        finally:
            close()
    wrong = [r for r in rows if not r["timed_out"] and (r["missing"] or r["unexpected"])]
    if wrong:
        raise SystemExit(f"Methods disagree with the stateful reference: {wrong}")

    save(args.out, Path(__file__), {"limit_s": LIMIT_S, "rows": rows})
    for r in rows:
        extra = f" tools {r['tool_runs']:>5} llm {r['model_calls_uncached']:>5}/{r['model_calls_cached']:<3} same={r['same_requests_as_stateful']}" if r["staged"] else ""
        print(f"{r['workflow'][:34]:35}{r['method'][:28]:29}sched {r['schedules']:>12,} steps {r['steps']:>7,} ms {r['median_ms']}{' TIMEOUT' if r['timed_out'] else ''}{extra}")


if __name__ == "__main__":
    main()

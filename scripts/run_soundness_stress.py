"""Compare the bounded explorers against independent searches across reproducible seeds.

By default footprints are inferred, which sends every mode to a plain sleep-set search. Use
`--own-footprints` to test race detection, backtracking and wakeup trees:

  PYTHONHASHSEED=0 python3 scripts/run_soundness_stress.py --own-footprints --seeds 20000 --out FILE
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
from test_randomized_dpor_soundness import FIXED_MISSES, RandomMultiAgentWorkflow, wrong_modes
from dpor_explorer.derived import InferredFootprintWorkflow, reachable_signatures
from dpor_explorer.explorer import ExplorerMode, explore_workflow
from exhaustive_ref.engine import enumerate_workflow


def own_footprints(job):
    kind, first, last = job
    totals, failures = Counter(), []
    for seed in range(first, last):
        wrong, counts = wrong_modes(seed, kind)
        totals.update(counts)
        failures += [{"seed": seed, "modes": wrong}] if wrong else []
    return kind, totals, failures


def run_own_footprints(seeds, workers, out):
    jobs = [(kind, first, min(first + 250, seeds)) for kind in FIXED_MISSES for first in range(0, seeds, 250)]
    result = {kind: {"seeds": seeds, "totals": Counter(), "failures": []} for kind in FIXED_MISSES}
    with ProcessPoolExecutor(workers) as pool:
        for kind, totals, failures in pool.map(own_footprints, jobs):
            result[kind]["totals"].update(totals)
            result[kind]["failures"] += failures
    sources = ("src/dpor_explorer/explorer.py", "src/exhaustive_ref/stateful.py", "tests/test_randomized_dpor_soundness.py")
    record = {
        "python": sys.version.split()[0],
        "sources": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in sources},
        "result": result,
    }
    text = json.dumps(record, indent=1, sort_keys=True) + "\n"
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text)
    print(text)
    return int(any(part["failures"] for part in result.values()))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=int, default=3000)
    parser.add_argument("--include-baselines", action="store_true")
    parser.add_argument("--own-footprints", action="store_true")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("--seeds must be positive")
    if args.own_footprints:
        return run_own_footprints(args.seeds, args.workers, args.out)
    modes = [ExplorerMode.FIELD_RW_DPOR, ExplorerMode.CERTIFIED_OBSERVER_DPOR]
    if args.include_baselines:
        modes = [
            ExplorerMode.PERSISTENT_DPOR,
            ExplorerMode.SOURCE_DPOR,
            ExplorerMode.FIELD_RW_DPOR,
            ExplorerMode.ODPOR_OBSERVERS,
            ExplorerMode.ALBERT_ODPOR_CS_OB,
            ExplorerMode.CERTIFIED_OBSERVER_DPOR,
        ]
    counts = Counter()
    failures = []
    for seed in range(args.seeds):
        wf = RandomMultiAgentWorkflow(seed)
        start = perf_counter()
        reference = enumerate_workflow(wf)
        counts["reference_ms"] += (perf_counter() - start) * 1000
        truth, _, oracle_steps, oracle_ms = reachable_signatures(wf)
        if truth != reference.signatures:
            raise AssertionError(f"seed {seed}: DFS/BFS disagreement")
        counts["reference_schedules"] += reference.schedule_count
        counts["buggy_instances"] += bool(truth)
        counts["reference_bfs_ms"] += oracle_ms
        counts["reference_bfs_transitions"] += oracle_steps
        start = perf_counter()
        inferred = InferredFootprintWorkflow(wf)
        counts["inference_ms"] += (perf_counter() - start) * 1000
        for mode in modes:
            start = perf_counter()
            try:
                result = explore_workflow(inferred, mode)
                if result.signatures != truth:
                    raise AssertionError("independent DFS mismatch")
            except AssertionError as exc:
                failures.append({"seed": seed, "mode": mode.value, "reason": str(exc)})
                continue
            counts[f"{mode.value}_total_ms"] += (perf_counter() - start) * 1000
            counts[f"{mode.value}_audit_ms"] += result.audit_ms
            counts[f"{mode.value}_schedules"] += result.schedules_explored
            counts[f"{mode.value}_search_tool_calls"] += result.tool_calls
    print(json.dumps({"seeds": args.seeds, "modes": [m.value for m in modes],
                      "totals": counts, "failed_instances": len({f["seed"] for f in failures}),
                      "failures": failures}, indent=2))
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())

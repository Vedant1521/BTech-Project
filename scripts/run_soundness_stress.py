"""Compare the bounded explorers against independent DFS across reproducible seeds."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
from test_randomized_dpor_soundness import RandomMultiAgentWorkflow
from dpor_explorer.derived import InferredFootprintWorkflow, reachable_signatures
from dpor_explorer.explorer import ExplorerMode, explore_workflow
from exhaustive_ref.engine import enumerate_workflow


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=int, default=3000)
    parser.add_argument("--include-baselines", action="store_true")
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("--seeds must be positive")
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

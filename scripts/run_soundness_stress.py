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
    parser.add_argument("--experimental-source", action="store_true")
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("--seeds must be positive")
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
        for mode in (ExplorerMode.FIELD_RW_DPOR, ExplorerMode.CERTIFIED_OBSERVER_DPOR):
            start = perf_counter()
            try:
                result = explore_workflow(inferred, mode, experimental_source=args.experimental_source)
                if result.signatures != truth:
                    raise AssertionError("independent DFS mismatch")
            except AssertionError as exc:
                failures.append({"seed": seed, "mode": mode.value, "reason": str(exc)})
                continue
            counts[f"{mode.value}_total_ms"] += (perf_counter() - start) * 1000
            counts[f"{mode.value}_audit_ms"] += result.audit_ms
            counts[f"{mode.value}_schedules"] += result.schedules_explored
            counts[f"{mode.value}_search_tool_calls"] += result.tool_calls
    print(json.dumps({"seeds": args.seeds, "experimental_source": args.experimental_source,
                      "totals": counts, "failed_instances": len({f["seed"] for f in failures}),
                      "failures": failures}, indent=2))
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())

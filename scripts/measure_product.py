"""Cold/warm/cache-off development benchmark for the projected writer schema."""
import argparse
import gc
import json
import math
from pathlib import Path
import random
from statistics import median
import subprocess
import sys
import tempfile
import time

import psutil

REPO_ROOT = Path(__file__).resolve().parents[1]
for _p in (REPO_ROOT / "src", REPO_ROOT / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from check_writer_scaling import product_writers
from dpor_explorer.explorer import ExplorerMode, explore_workflow
from dpor_explorer.heldout_models import MatchedH1SharedAdvisorySetWorkflow
from dpor_explorer.product import Instruction, LocalProduct
from dpor_explorer.schema_cache import PairCache, certify_workflow_all_pairs_cached
from workflow_specs.unseen import MatchedUnseenSkuBatchWorkflow


def _make_workflow(suite: str):
    if suite == "product":
        return product_writers(12)
    if suite == "heterogeneous":
        return LocalProduct(
            "hetero_writers_12",
            {f"w{i}": (Instruction(f"op_{i}"),) for i in range(12)},
        )
    if suite == "shared_state":
        return MatchedH1SharedAdvisorySetWorkflow(num_writers=3, include_reader=True, bug_on_partial_read=True)
    if suite == "unseen_sku":
        return MatchedUnseenSkuBatchWorkflow(num_skus=4, include_auditor=True, bug_on_partial_sku=True)
    raise ValueError(f"Unknown suite {suite!r}")


def worker(variant, suite: str = "product"):
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "certificates.db"
        wf = _make_workflow(suite)
        cache = PairCache(path) if variant in ("cold", "warm") else None
        if suite in ("shared_state", "unseen_sku"):
            if variant == "field":
                mode = ExplorerMode.ALBERT_ODPOR_CS_OB
            else:
                mode = ExplorerMode.CERTIFIED_OBSERVER_DPOR

            def run(memory=False):
                if variant == "cold":
                    if path.exists():
                        path.unlink()
                    c = PairCache(path)
                elif variant == "warm":
                    c = cache
                else:
                    c = None
                return explore_workflow(wf, mode, schema_cache=c, measure_memory=memory)
        else:
            mode = ExplorerMode.FIELD_RW_DPOR if variant == "field" else ExplorerMode.CERTIFIED_OBSERVER_DPOR

            def run(memory=False):
                if variant == "cold":
                    if path.exists():
                        path.unlink()
                    c = PairCache(path)
                elif variant == "warm":
                    c = cache
                else:
                    c = None
                return explore_workflow(wf, mode, schema_cache=c, measure_memory=memory)

        run()
        n = 1
        try:
            gc.disable()
            while True:
                start = time.perf_counter_ns()
                for _ in range(n):
                    res = run()
                duration = time.perf_counter_ns() - start
                if duration >= 50_000_000:
                    break
                n *= 2
        finally:
            gc.enable()
        process = psutil.Process()
        mem = process.memory_info()
        rss = getattr(mem, "peak_wset", None)
        result = dict(
            suite=suite,
            variant=variant,
            batch=n,
            duration_ns=duration,
            rss_bytes=mem.rss,
            peak_rss_bytes=rss,
            states=res.unique_states_visited,
            schedules=res.schedules_explored,
            checks=res.schema_checks,
            hits=res.schema_cache_hits,
            probe_calls=res.probe_tool_calls,
        )
        result["traced_peak_bytes"] = run(memory=True).peak_memory_bytes
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", choices=["field", "off", "cold", "warm"])
    parser.add_argument("--suite", choices=["product", "heterogeneous", "shared_state", "unseen_sku"], default="product")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.worker:
        print(json.dumps(worker(args.worker, suite=args.suite)))
        return
    if args.out is None:
        parser.error("supply --out for raw rows")
    rng = random.Random(917)
    order = ["field", "off", "cold", "warm"]
    rows = []
    for rep in range(15):
        if rep % len(order) == 0:
            rng.shuffle(order)
        shift = rep % len(order)
        for variant in order[shift:] + order[:shift]:
            raw = subprocess.check_output(
                [sys.executable, __file__, "--worker", variant, "--suite", args.suite],
                text=True,
            )
            rows.append(dict(repeat=rep, **json.loads(raw)))
    med = {v: median(r["duration_ns"] / r["batch"] for r in rows if r["variant"] == v) for v in order}
    marginal = med["off"] - med["warm"]
    crossover = max(1, math.ceil((med["cold"] - med["warm"]) / marginal)) if marginal > 0 else None
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(dict(seed=917, suite=args.suite, rows=rows, median_ns=med, break_even_runs=crossover), stream)
    print(json.dumps(dict(suite=args.suite, rows=len(rows), median_ns=med, break_even_runs=crossover)))


if __name__=="__main__":
    main()

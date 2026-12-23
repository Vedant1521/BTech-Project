"""How often do two benchmark tasks picked at random touch the same record?

Counts every pair of tasks that share one starting database, using the benchmarks' own
reference calls. No model is called. The study plan (docs/order-study-plan.md) uses the
result to decide how to sample workflows.

    PYTHONPATH=src python scripts/measure_task_overlap.py --out runs/task-overlap/report.json
"""
from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import json
import sys
from dataclasses import dataclass
from io import StringIO
from itertools import combinations
from pathlib import Path
from typing import Any

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src")]

from live_agents.upstream_texts import SOURCES, fetch

RETAIL_KEYS = ("order_id", "user_id", "product_id", "item_id")
WORKBENCH = {"calendar_tasks": "event_id", "crm_tasks": "customer_id"}


@dataclass(frozen=True)
class Task:
    reads: frozenset[str]  # records named by a read call
    writes: frozenset[str]  # records named by a call that changes data
    changes: str  # every write with its arguments, to spot the same job in other words


def workbench_task(outcome: str, key: str) -> Task:
    """WorkBench lists only the calls that change data, so what a task reads is unknown."""
    calls = [ast.parse(text, mode="eval").body for text in ast.literal_eval(outcome)]
    named = [{kw.arg: ast.literal_eval(kw.value) for kw in call.keywords} for call in calls]
    records = frozenset(f"{key}={args[key]}" for args in named if key in args)
    return Task(frozenset(), records, json.dumps(sorted(ast.unparse(call) for call in calls)))


def retail_task(actions: list[dict[str, Any]]) -> Task:
    reads, writes, changes = set(), set(), []
    for action in actions:
        records = {f"{key}={action['arguments'][key]}" for key in RETAIL_KEYS if key in action["arguments"]}
        if action["name"].startswith(("get_", "find_")):
            reads |= records
        elif action["name"].startswith(("return_", "exchange_", "modify_", "cancel_")):
            writes |= records
            changes.append(json.dumps(action["arguments"], sort_keys=True) + action["name"])
    return Task(frozenset(reads), frozenset(writes), json.dumps(sorted(changes)))


def load(texts: dict[str, str]) -> dict[str, list[Task]]:
    suites = {name: [workbench_task(row["outcome"], key) for row in csv.DictReader(StringIO(texts[name]))] for name, key in WORKBENCH.items()}
    suites["retail_tasks"] = [retail_task(task["evaluation_criteria"].get("actions") or []) for task in json.loads(texts["retail_tasks"])]
    return suites


def measure(tasks: list[Task]) -> dict[str, Any]:
    pairs = same_job = both_write = write_meets_read = 0
    for a, b in combinations(tasks, 2):
        if a.writes and a.changes == b.changes:
            same_job += 1
            continue
        pairs += 1
        both_write += bool(a.writes & b.writes)
        write_meets_read += bool(a.writes & (b.reads | b.writes) or b.writes & a.reads)
    return {
        "tasks": len(tasks), "tasks_that_change_nothing": sum(not t.writes for t in tasks), "pairs_that_are_the_same_job": same_job,
        "other_pairs": pairs, "both_write_one_record": both_write, "one_writes_what_the_other_touches": write_meets_read,
        "percent_both_write": round(100 * both_write / pairs, 2), "percent_one_writes": round(100 * write_meets_read / pairs, 2),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    suites = {name: measure(tasks) for name, tasks in load(fetch()).items()}
    script = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    result = {"script_sha256": script, "sources": {name: SOURCES[name] for name in suites}, "suites": suites}
    print(json.dumps(suites, indent=2))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

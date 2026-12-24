"""Had an agent been shown the other agent's change before it wrote?

An extra look at the live pilot. We thought of it after seeing the data, so it is not in
docs/live-pilot-protocol.md. For the same timed runs as in the pilot's report, every search of an
agent runs again on records that hold only that agent's own changes. If the reply is different,
the agent was shown something that the other one did. This is exact and needs no model call.

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/report_shown_changes.py runs/live-pilot/inkling
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from live_agents.k1 import NotRecorded
from measure_original_tasks import EveryOrder
from run_live_pilot import SEED, TIMED_RUNS, Job, Stored, Unfinished, replay, search
from workflow_specs.original_tools import Call, OriginalTools

BEFORE, AFTER, NEVER = "before its last change", "not before its last change", "never"


def shown(source: OriginalTools, calls: list[Call], told: list[str]) -> str:
    """When one agent was first told something that the other one did."""
    own: dict[str, Any] = {}
    first, last_change = None, -1
    for number, (call, text) in enumerate(zip(calls, told, strict=True)):
        reply = source.call(own, *call)
        own = json.loads(json.dumps(reply.changed, sort_keys=True))
        if reply.writes:
            last_change = number
        only_a_new_number = reply.text.isdigit() and text.isdigit()  # of a record that this agent has just created
        if first is None and reply.text != text and not only_a_new_number:
            first = number
    if first is None:
        return NEVER
    return BEFORE if first < last_change else AFTER


def count_runs(orders: EveryOrder, rng: random.Random, runs: int = TIMED_RUNS) -> dict[str, dict[str, int]]:
    """Timed runs by how they end and by when an agent was shown the other's change. The earlier agent counts."""
    results, orders.ends = orders.ends, {state: state for state in orders.ends}  # a timed run then gives its final state
    ended = Counter(orders.timed_run(rng)[0] for _ in range(runs))
    orders.ends = results
    found: dict[str, Counter[str]] = {"never in turn": Counter(), "also in turn": Counter()}
    for state, count in ended.items():
        _changed, *agents = json.loads(state)
        seen = []
        for agent, (_made, told) in enumerate(agents):
            calls = [orders.next_call(agent, told[:number]) for number in range(len(told))]
            seen.append(shown(orders.source, [call for call in calls if call], told))
        first = next(when for when in (BEFORE, AFTER, NEVER) if when in seen)
        found["also in turn" if results[state] in orders.in_turn else "never in turn"][first] += count
    return {end: dict(counts) for end, counts in found.items()}


def report_one(job: tuple[Stored, Job, int]) -> dict[str, Any]:
    stored, pair, reply_set = job
    try:
        orders = search(replay(stored), pair, reply_set)
    except (NotRecorded, Unfinished):
        return {"unfinished": True}
    return count_runs(orders, random.Random(f"{SEED}/{pair}/{reply_set}"))


def stored_run(folder: Path) -> tuple[dict[str, Any], list[tuple[Stored, Job, int]]]:
    """The report of a finished live pilot run, and every search behind it."""
    settings = json.loads((folder / "settings.json").read_text())
    pilot = json.loads((folder / "report.json").read_text())
    log = folder / "replies.jsonl"
    if hashlib.sha256(log.read_bytes()).hexdigest() != pilot["log_sha256"]:
        sys.exit("The replies are not the ones behind report.json.")
    stored = Stored(log, settings["model"], json.dumps(settings["options"]), 0)
    return pilot, [(stored, (pair["group"], *pair["tasks"]), reply_set) for pair in pilot["pairs"] for reply_set in range(len(pair["sets"]))]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run", type=Path, help="folder of a finished live pilot run with its replies")
    folder = parser.parse_args().run
    pilot, jobs = stored_run(folder)
    with ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        found = list(pool.map(report_one, jobs, chunksize=4))
    pairs, total = [], {}
    for (_stored, (group, *tasks), reply_set), counts in zip(jobs, found, strict=True):
        pairs.append({"group": group, "tasks": tasks, "set": reply_set, **counts})
        for end, by_time in counts.items():
            if isinstance(by_time, dict):
                total.setdefault(group, {}).setdefault(end, Counter()).update(by_time)
    out = {
        "label": "live pilot, not part of the study's data. Added after the run, so not in its protocol",
        "log_sha256": pilot["log_sha256"],
        "timed_runs_per_pair_and_set": TIMED_RUNS,
        "either_agent_was_shown_the_change_of_the_other": total,
        "pairs": pairs,
    }
    (folder / "shown-changes.json").write_text(json.dumps(out, indent=2, sort_keys=True) + "\n")
    for group, ends in total.items():
        print(group, {end: dict(by_time) for end, by_time in ends.items()})


if __name__ == "__main__":
    main()

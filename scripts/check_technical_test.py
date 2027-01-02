"""Is the program of the main study ready for the real model? The five conditions of docs/order-study-technical-test.md.

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/check_technical_test.py

It reads what the two sessions on Kaggle have left, works out every stage again from the stored replies and times, and
compares. It asks no model. The files also say how many runs went wrong. This script neither prints that nor puts it into
its record, because no rule of the main study may change because of it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path
from statistics import median
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from check_seeds import LOGS as TRIALS
from measure_search_cost import save
from rehearse_sessions import STAGES, compare, lines_of
from run_order_study import Context, Study, follow_stage
from run_own_model import busy_seconds, seed_of

OUT = ROOT / "runs/order-study/technical-test"
RECORD = ROOT / "runs/order-study-rehearsal/technical-test.json"
BUDGET = 4.4  # seconds for each request, as in docs/order-study-rules-draft.md


def worked_out_again(trial: Path, folder: Path) -> Path:
    """The same stages from the stored replies alone. There is no client, so a missing reply would be noticed."""
    shutil.copytree(trial, folder)
    label = json.loads((folder / "alone.json").read_text(encoding="utf-8"))["label"]
    settings = json.loads((folder / "settings.json").read_text(encoding="utf-8"))
    at = Context(folder, Study(**settings["study"]), settings["databases"], settings["model"], settings["options"], label=label)
    at.l2_sessions = ()  # all of them are here
    for stage in STAGES:
        before = (folder / f"{stage}.json").stat().st_mtime_ns
        follow_stage(at, stage)
        assert (folder / f"{stage}.json").stat().st_mtime_ns != before, "this is still the file from Kaggle"
    return folder


def seeds_sent_before() -> dict[str, set[int]]:
    """For each request and reply set of the two trials, its seed. It followed from both, and from nothing else."""
    return {line["key"]: {seed_of(line["key"])} for path in TRIALS for line in lines_of(path) if "message" in line}


def steps(trial: Path, replies: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Requests and time of each stage. The log is in the order in which the replies came, and every stage says how many there were at its end."""
    found, before = {}, 0
    for stage in STAGES:
        until = json.loads((trial / f"{stage}.json").read_text(encoding="utf-8"))["replies"]
        if some := replies[before:until]:
            found[stage] = {"requests": len(some), "seconds_per_request": round(busy_seconds(some) / len(some), 2)}
        before = max(before, until)
    return found


def facts_of(trial: Path) -> list[dict[str, Any]]:
    """What each session on Kaggle says about its machine."""
    found = []
    for path in sorted(trial.glob("machines/session-*/facts.json")):
        facts = json.loads(path.read_text(encoding="utf-8"))
        found.append({
            "session": path.parent.name, "problem": facts.get("problem"), "minutes": round(facts["seconds"]["everything"] / 60, 1), "minutes_to_get_ready": round(facts["seconds"]["get everything ready"] / 60, 1),
            "minutes_to_start_the_server": round(facts["seconds"]["start the server"] / 60, 1), "gpus": len(facts["machine"]["gpus"]), "servers_that_broke_down": facts.get("servers_that_broke_down", 0),
            "servers_that_did_not_start": facts.get("servers_that_did_not_start", []), "commit": facts["our_commit"],
        })
    return found


def check(trial: Path) -> dict[str, Any]:
    replies = [line for line in lines_of(trial / "replies.jsonl") if "message" in line]
    missing = [stage for stage in STAGES if not (trial / f"{stage}.json").exists()]
    if missing:
        return {"ready": False, "stages_that_are_missing": missing, "requests": len(replies), "sessions": facts_of(trial)}
    with tempfile.TemporaryDirectory() as folder:
        compared = compare(trial, worked_out_again(trial, Path(folder) / "again"))
    together, before = json.loads((trial / "together.json").read_text(encoding="utf-8")), seeds_sent_before()
    keys, machines, seconds = Counter(line["key"] for line in replies), together["machines_of_each_session"], busy_seconds(replies) / len(replies)
    conditions = {
        "1. it reaches the end": len(replies) == json.loads((trial / f"{STAGES[-1]}.json").read_text(encoding="utf-8"))["replies"],
        "2. it asks nothing twice": max(keys.values()) == 1 and len({line["machine"] for line in replies}) == 2,
        "3. our Mac finds the same numbers": not any(one["different"] or one["by_the_clock_and_different"] for one in compared.values()),
        "4. every reply is a new draw": not any(line["seed"] in before.get(line["key"], ()) for line in replies),
        "5. no overlapping run was cut off": not together["runs_that_were_cut_off"] and all(len(some) == 1 for some in machines) and len({some[0] for some in machines}) == len(machines),
    }
    return {
        "ready": all(conditions.values()), "conditions": conditions,
        "requests": len(replies), "seconds_per_request": round(seconds, 2), "within_the_budget": seconds <= BUDGET, "stages": steps(trial, replies),
        "median_seconds_until_the_reply": round(median(line["ms"] for line in replies) / 1000, 1), "replies_that_were_too_long": sum(line["finish_reason"] == "length" for line in replies),
        "requests_that_the_trials_had_also_sent": len(keys.keys() & before.keys()), "values_compared": {name: one["values"] for name, one in compared.items()},
        "different": {name: one["different"] for name, one in compared.items() if one["different"]}, "sessions": facts_of(trial),
        "log_sha256": {name: hashlib.sha256((trial / name).read_bytes()).hexdigest() for name in ("replies.jsonl", "together.jsonl")},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=OUT, help="the folder of the test")
    parser.add_argument("--record", type=Path, default=RECORD)
    args = parser.parse_args()
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")
    found = check(args.out.resolve())
    save(args.record, Path(__file__), found)
    print(json.dumps(found, indent=1))


if __name__ == "__main__":
    main()

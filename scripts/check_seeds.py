"""Does the same seed bring the same tool calls again in another trial? Then a study must not use the seeds of the trials before it.

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/check_seeds.py

The Kaggle trial and the live trial asked the same model, with the same settings, on the same kind of machine. Where both sent
the same request with the same number of the reply set, they also sent the same seed. This counts how often the two replies make
the same tool calls, and how often two replies do that whose seeds are different. It shows no reply. The replies are only on
our own machine, so nobody else can repeat this count. Its record is runs/order-study-sizing/seeds.json.
"""
from __future__ import annotations

import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path
from statistics import fmean
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from measure_search_cost import save

LOGS = [ROOT / "runs/kaggle-trial/qwen/replies.jsonl", ROOT / "runs/live-trial/live/replies.jsonl"]
RECORD = ROOT / "runs/order-study-sizing/seeds.json"


def calls_of(entry: dict[str, Any]) -> str:
    """Names and arguments. Blanks between the arguments do not count."""
    calls = []
    for call in entry["message"].get("tool_calls") or []:
        name, arguments = call["function"]["name"], call["function"]["arguments"]
        try:
            arguments = json.dumps(json.loads(arguments), sort_keys=True)
        except ValueError:
            pass
        calls.append([name, arguments])
    return json.dumps(calls)


def replies(lines: list[dict[str, Any]]) -> dict[str, dict[str, str]]:
    """For each request, what came back in each reply set."""
    found: dict[str, dict[str, str]] = defaultdict(dict)
    for entry in lines:
        if "message" in entry:
            request, _arm, reply_set = entry["key"].split("/")
            found[request][reply_set] = calls_of(entry)
    return found


def compare(one: list[dict[str, Any]], other: list[dict[str, Any]]) -> dict[str, Any]:
    """Only requests that the second trial also sent with other seeds. So both numbers are about the same requests: the first ones of each task."""
    before, after = replies(one), replies(other)
    same, different = [], []
    for request in before.keys() & after.keys():
        for reply_set in before[request].keys() & after[request].keys():
            others = [calls for number, calls in after[request].items() if number != reply_set]
            if others:
                same.append(before[request][reply_set] == after[request][reply_set])
                different.append(fmean(before[request][reply_set] == calls for calls in others))
    return {"replies_with_the_same_seed": len(same), "same_calls": sum(same), "same_calls_expected_with_another_seed": round(sum(different), 2)}


def main() -> None:
    logs = [[json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] for path in LOGS]
    save(RECORD, Path(__file__), {
        "log_sha256": {path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in LOGS},
        **compare(*logs),
    })
    print(json.dumps(compare(*logs), indent=1))


if __name__ == "__main__":
    main()

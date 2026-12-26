"""Compare a repeat of the December run with the frozen records, by the rules in docs/protocol-v2.2.md.

    python scripts/compare_confirmatory.py runs/confirmatory-v2.2 --write

Every value is compared. It is either the same, or allowed to change, or it breaks a rule.
"""
from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any, Iterator

ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT / "runs/confirmatory-v2.1"
CORRECTED = ROOT / "runs/corrections-2026-12-23/staged-funnel.json"
FILES = ("unseen-confirmatory", "m15-cache-summary", "staged-6arm-reuse", "real-systems", "m18-ranking", "m17-calibration", "m19-gate")
FUNNELS = {  # where the run keeps a family -> its name in the correction
    "routing_and_4cell/degraded": "routing_degraded",
    "routing_and_4cell/healthy": "routing_healthy",
    "u1": "U1_k8s_hpa",
    "u2": "U2_git_merge_queue",
    "u3": "U3_mcp_refund_escrow",
}
GATE = {"methods_claim_maintained": False, "retreat_triggered": True, "cert_vs_albert_schedule_wins": 0, "cert_vs_albert_schedule_ties": 13,
        "cert_vs_albert_schedule_losses": 2, "sound_missing_total": 0, "sound_unexpected_total": 0, "total_unseen_cases": 15}

MACHINE = re.compile(  # depends on the computer
    r"/(\w+_(ms|ns|kb|bytes)|batch|break_even_runs|m15_break_even_runs)(/|$)"
    r"|/timeout_control/exhaustive_(schedules|states)_at_cutoff$"
    r"|/timeout_control/reduced_comparisons/field_rw_dpor/schedules$"
    r"|^m19-gate/cert_vs_albert_(cold|warm)_time_wins$"
)
WORK = re.compile(r"^unseen-confirmatory/rows/.*/tool_calls$|/reuse/\w+/(fresh_new_tool_calls|sweeps/[^/]+/old_tool_calls)$")  # may only go up
NULL = "staged-6arm-reuse/reuse/invariant_null/"
MORE_ORDERS = re.compile(  # follows from the number of orders of `invariant_null`
    re.escape(NULL) + r"(random_(budget_schedules|misses|miss_rate)|impacted_replay_(schedules|calls)|sweeps/[^/]+/(old_schedules|replay_calls|categories/\w+))$"
)
ABSENT = "(absent)"


def _named(rows: list[Any], *keys: str) -> dict[str, Any]:
    """Rows by name, so that a row in another place is not a change."""
    named = {" ".join(str(row[key]) for key in keys): row for row in rows}
    assert len(named) == len(rows), f"two rows with the same {keys}"
    return named


def load(folder: Path) -> dict[str, Any]:
    data = {name: json.loads((folder / f"{name}.json").read_text(encoding="utf-8")) for name in FILES}
    unseen, staged = data["unseen-confirmatory"], data["staged-6arm-reuse"]
    unseen["rows"] = _named(unseen["rows"], "case", "mode")
    unseen["inferred_rows"] = _named(unseen["inferred_rows"], "case", "mode")
    unseen["timeout_control"]["reduced_comparisons"] = _named(unseen["timeout_control"]["reduced_comparisons"], "mode")
    data["real-systems"]["rows"] = _named(data["real-systems"]["rows"], "backend", "mode")
    for suite in data["m15-cache-summary"]["suites"].values():
        suite["rows"] = _named(suite["rows"], "variant", "repeat")
    reuse = _named([*staged["routing_and_4cell"].pop("reuse_4cell"), staged.pop("u4_staged_reuse")], "mechanism")
    for name, row in reuse.items():
        row["sweeps"] = {"-".join(sweep.pop("priority")): sweep for sweep in row["sweeps"]}
        reuse[name] = {key.replace("recontest_", "impacted_replay_"): value for key, value in row.items()}
    staged["reuse"] = reuse
    return data


def funnels(staged: dict[str, Any]) -> dict[str, Any]:
    """Take the funnels out of the staged results. The correction is their reference, not the old run."""
    found = {}
    for place, family in FUNNELS.items():
        *inside, start = place.split("/")
        home = staged[inside[0]] if inside else staged
        found[family] = {kind: _named(home.pop(f"{start}_{kind}"), "arm") for kind in ("funnel", "utility")}
    return found


def leaves(value: Any, path: str = "") -> Iterator[tuple[str, Any]]:
    if isinstance(value, dict) and value:
        for key, item in value.items():
            yield from leaves(item, f"{path}/{key}" if path else str(key))
    elif isinstance(value, list) and value:
        for index, item in enumerate(value):
            yield from leaves(item, f"{path}/{index}")
    else:
        yield path, value


def same(a: Any, b: Any) -> bool:
    if type(a) is float and type(b) is float:
        return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)  # another processor may round the last digit differently
    return type(a) is type(b) and a == b


def _verdict(path: str, before: Any, after: Any) -> str:
    """same, computer, work, orders, expected, or broken."""
    if path == NULL + "fresh_new_schedules":
        return "expected" if (before, after) == (3, 21) else "broken"
    if path in ("m19-gate/cert_vs_albert_schedule_ties", "m19-gate/cert_vs_albert_schedule_losses"):
        return "expected" if before == ABSENT and after == GATE[path.partition("/")[2]] else "broken"
    if MORE_ORDERS.search(path) and not same(before, after):
        return "orders"  # may be absent on one side: a kind of replay that did not occur
    if ABSENT in (before, after):
        return "broken"
    if MACHINE.search(path):
        return "computer"
    if same(before, after):
        return "same"
    if WORK.search(path) and after > before:
        return "work"
    return "broken"


def compare(old: dict[str, Any], new: dict[str, Any], corrected: dict[str, Any]) -> dict[str, Any]:
    """`old` and `new` come from load(), `corrected` is the record of 23 December. Changes `old` and `new`."""
    funnels(old["staged-6arm-reuse"])  # replaced by the correction
    reference = {family: {kind: _named(rows, "arm") for kind, rows in both.items()} for family, both in corrected["results"].items()}
    pairs = [("", old, new), ("funnels", reference, funnels(new["staged-6arm-reuse"]))]
    counts: Counter[str] = Counter()
    changed: dict[str, dict[str, list[Any]]] = {}
    per_file: dict[str, Counter[str]] = {}
    for start, before, after in pairs:
        a, b = dict(leaves(before, start)), dict(leaves(after, start))
        for path in sorted(a.keys() | b.keys()):
            values = [a.get(path, ABSENT), b.get(path, ABSENT)]
            verdict = _verdict(path, *values)
            counts[verdict] += 1
            per_file.setdefault(path.partition("/")[0], Counter())[verdict] += 1
            if verdict not in ("same", "computer"):
                changed.setdefault(verdict, {})[path] = values
    gate = {key: new["m19-gate"].get(key, ABSENT) for key in GATE}
    stands = not changed.get("broken") and gate == GATE and counts["expected"] == 3
    return {
        "values": sum(counts.values()),
        "counts": dict(sorted(counts.items())),
        "by_file": {name: dict(sorted(found.items())) for name, found in sorted(per_file.items())},
        "changed": changed,
        "gate": gate,
        "the_december_run_stands": stands,
    }


def times(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """Times on both computers, side by side. They support no claim."""
    result: dict[str, Any] = {}
    for name, data in (("december", old), ("repeat", new)):
        rows, gate = data["unseen-confirmatory"]["rows"], data["m19-gate"]
        certified = [row for row in rows.values() if row["mode"] == "certified_observer_dpor"]
        result[name] = {
            "certificate_cold_ms": [min(row["cert_cold_ms"] for row in certified), max(row["cert_cold_ms"] for row in certified)],
            "faster_than_albert_style_cold": gate["cert_vs_albert_cold_time_wins"],
            "faster_than_albert_style_warm": gate["cert_vs_albert_warm_time_wins"],
            "break_even_runs": gate["m15_break_even_runs"],
            "schedules_in_30_s": {
                "exhaustive": data["unseen-confirmatory"]["timeout_control"]["exhaustive_schedules_at_cutoff"],
                "field_rw_dpor": data["unseen-confirmatory"]["timeout_control"]["reduced_comparisons"]["field_rw_dpor"]["schedules"],
            },
        }
    return result


def report(folder: Path) -> dict[str, Any]:
    corrected = json.loads(CORRECTED.read_text(encoding="utf-8"))
    beside = times(load(OLD), load(folder))
    return {"rules": "docs/protocol-v2.2.md", **compare(load(OLD), load(folder), corrected), "times": beside}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--write", action="store_true", help="store the comparison as compared.json in the folder")
    args = parser.parse_args()
    found = report(args.folder)
    if args.write:
        (args.folder / "compared.json").write_text(json.dumps(found, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({key: found[key] for key in ("values", "counts", "by_file", "times")}, indent=1, ensure_ascii=False))
    for path, (before, after) in found["changed"].get("broken", {}).items():
        print(f"BREAKS A RULE  {path}: {before} -> {after}")
    print("The December run stands." if found["the_december_run_stands"] else "The December run does NOT stand as it is.")


if __name__ == "__main__":
    main()

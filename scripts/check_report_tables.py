"""Compare the counts in the BTech report's tables with what our code gives.

    python scripts/check_report_tables.py                      # the current code, about half a minute
    python scripts/check_report_tables.py --real               # also the 12 real backends, about three minutes
    python scripts/check_report_tables.py --at a137c1b --real  # an older version, in a temporary copy

The report's numbers are in runs/report-table-check/report.json, copied by hand. Only counts are compared,
because times depend on the computer. The live Groq and Gemini results cannot be repeated: their logs are missing.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Iterator

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "runs/report-table-check"
JOBS = {
    "m09": ["run_m09_baselines.py"],
    "m10": ["run_m10_pilot.py"],
    "m13": ["run_m13_m14_confirmatory.py"],
    "writers": ["check_writer_scaling.py"],
    "writers-opaque": ["check_writer_scaling.py", "--opaque"],
    "guarded": ["stress_guarded_workflows.py", "--seeds", "3000"],
    "stress-3000": ["run_soundness_stress.py", "--seeds", "3000"],
    "stress-10000": ["run_soundness_stress.py", "--seeds", "10000"],
    "stress-10000-source": ["run_soundness_stress.py", "--seeds", "10000", "--experimental-source"],
    **{
        f"cache-{suite}-{variant}": ["measure_product.py", "--suite", suite, "--worker", variant]
        for suite in ("product", "heterogeneous", "shared_state")
        for variant in ("field", "off", "cold", "warm")
    },
}
REAL = {f"real-{name}": ["run_real_systems.py", "--scheduler", name] for name in ("sleep", "source")}
MODES = {
    "exhaustive": "full search",
    "coarse_rw_dpor": "coarse",
    "field_rw_dpor": "field",
    "albert_odpor_cs_ob": "Albert",
    "certified_observer_dpor": "certified",
    "inferred_field_rw_dpor": "inferred field",
    "inferred_certified_dpor": "inferred certified",
    "lossy_state_only_diagnostic": "lossy",
}
Facts = dict[str, Any]


def run_jobs(root: Path, jobs: dict[str, list[str]], workers: int = 5) -> dict[str, str]:
    """Run each script in `root`. A script or option that this version lacks is left out."""
    env = {name: value for name, value in os.environ.items() if not name.endswith(("_API_KEY", "_API_TOKEN"))}
    env |= {"PYTHONPATH": "src", "PYTHONHASHSEED": "0", "PYTHONDONTWRITEBYTECODE": "1"}

    def one(command: list[str]) -> str | None:
        if not (root / "scripts" / command[0]).exists():
            return None
        done = subprocess.run([sys.executable, f"scripts/{command[0]}", *command[1:]], cwd=root, env=env,
                              capture_output=True, text=True, stdin=subprocess.DEVNULL)
        if done.returncode == 2 and "usage:" in done.stderr:
            return None
        if done.returncode:
            raise SystemExit(f"{' '.join(command)} failed:\n{done.stderr[-1500:]}")
        return done.stdout

    with ThreadPoolExecutor(workers) as pool:
        found = dict(zip(jobs, pool.map(one, jobs.values())))
    return {name: text for name, text in found.items() if text is not None}


def table_rows(text: str, columns: int) -> Iterator[list[str]]:
    for line in text.splitlines():
        cells = [cell.strip().strip("`") for cell in line.strip().strip("|").split("|")]
        if line.startswith("|") and len(cells) == columns and not cells[0].startswith("-"):
            yield cells


def evaluation_facts(text: str) -> Facts:
    """Tables on the 20 evaluation cases, on forks and on reuse."""
    facts: Facts = {}
    totals: dict[str, Counter] = {}
    for family, case, states, *_ in table_rows(text, 7):
        if family.startswith("H"):
            facts[f"cases / {case} / states"] = int(states)
    for row in table_rows(text, 15):
        if not row[0].startswith("H"):
            continue
        case, mode, orders, calls, missed = row[1], MODES[row[2]], int(row[3]), int(row[5]), int(row[11])
        facts[f"cases / {case} / {mode} orders"] = orders
        if mode == "lossy":
            facts[f"cases / {case} / lossy missed"] = missed
        if "@depth" not in case:
            totals.setdefault(mode, Counter()).update(orders=orders, calls=calls, missed=missed > 0)
    for mode, total in totals.items():
        facts |= {f"summary / {mode} / {what}": total[what] for what in ("orders", "calls", "missed")}
    forks: dict[str, list[tuple[int, str]]] = {}
    for family, violations, change in re.findall(r"^- `(H\w+)` `[^`]+`: min=.*?viols=(\d+/\d+)\).*delta_D=([+-]\d+)", text, re.M):
        forks.setdefault(family, []).append((int(change), violations))
    for family, found in forks.items():
        facts[f"forks / {family} / forks"] = len(found)
        facts[f"forks / {family} / changed by the field"] = sum(change == 1 for change, _ in found)
    for label, old, new, orders, default, other, fresh, rate in re.findall(
        r"`h\w+:(\w+)`: \|B0\|=(\d+), \|B1\|=(\d+), .*?old_dpor=(\d+) -> default_missed=(\d+).*?alt_missed=(\d+)"
        r".*?fresh_dpor=(\d+).*?miss_rate=([\d.]+)", text):
        names = ("bugs in the old version", "bugs in the new version", "old orders", "missed, default", "missed, other", "fresh orders")
        facts |= {f"reuse / {label} / {name}": int(value) for name, value in zip(names, (old, new, orders, default, other, fresh))}
        facts[f"reuse / {label} / random miss rate"] = float(rate)
    for label, old, new, fresh in re.findall(r"^- `(\w+)`: \|B0\|=(\d+), \|B1\|=(\d+), .*?fresh_dpor=(\d+)", text, re.M):
        facts |= {f"reuse / {label} / bugs in the old version": int(old), f"reuse / {label} / bugs in the new version": int(new),
                  f"reuse / {label} / fresh orders": int(fresh)}
    return facts


def stress_facts(text: str, name: str) -> Facts:
    record = json.loads(text)
    totals = record["totals"]
    if name == "guarded":
        return {f"stress / guarded / {what}": totals[key] for what, key in
                (("reference", "reference_schedules"), ("buggy", "instances_with_violation"), ("certified", "certified_observer_dpor"))}
    return {
        f"stress / {name} / reference": totals["reference_schedules"],
        f"stress / {name} / buggy": totals["buggy_instances"],
        f"stress / {name} / failed": record["failed_instances"],
        f"stress / {name} / field": totals["field_rw_dpor_schedules"],
        f"stress / {name} / certified": totals["certified_observer_dpor_schedules"],
    }


def collect(output: dict[str, str]) -> Facts:
    facts: Facts = {}
    for name, text in output.items():
        if name == "m09":
            missed = Counter({MODES[row[1]]: 0 for row in table_rows(text, 16) if row[1] in MODES})
            missed.update(MODES[row[1]] for row in table_rows(text, 16) if row[1] in MODES and int(row[6]))
            facts |= {f"pilot / {mode} / cases with a miss": count for mode, count in missed.items()}
        elif name == "m10":
            if found := re.search(r"Equal-size random suites: (\d+)/64 misses", text):
                facts["reuse / pilot dataset / random misses of 64"] = int(found[1])
        elif name == "m13":
            facts |= evaluation_facts(text)
        elif name.startswith("writers"):
            kind = "pairs tested without footprints" if name.endswith("opaque") else "pairs tested"
            for size, probes, states in re.findall(r"set_union_(\d+) certified_observer_dpor .* (\d+) probes (\d+) states", text):
                facts |= {f"caching / {size} writers / {kind}": int(probes)} | (
                    {} if name.endswith("opaque") else {f"caching / {size} writers / states": int(states)})
        elif name.startswith("cache-"):
            suite, variant = name.split("-")[1:]
            record = json.loads(text)
            facts |= {f"caching / {suite} / {variant} probes": record["probe_calls"], f"caching / {suite} / {variant} states": record["states"]}
        elif name.startswith("real-"):
            scheduler = name.split("-")[1]
            for row in table_rows(text, 13):
                if row[0].startswith("real_"):
                    case = row[0].removeprefix("real_")
                    facts |= {f"real / {case} / full search orders": int(row[1]), f"real / {case} / {scheduler} orders": int(row[2]),
                              f"real / {case} / {scheduler} calls": int(row[5]), f"real / {case} / {scheduler} restarts": int(row[7]),
                              f"real / {case} / {scheduler} missed": int(row[11])}
        else:
            facts |= stress_facts(text, name.removeprefix("stress-"))
    for what in ("full search orders", "sleep orders", "sleep calls", "sleep restarts", "source orders", "source calls", "source restarts"):
        cases = [value for key, value in facts.items() if key.startswith("real / ") and key.endswith(f" / {what}")]
        if cases:
            facts[f"real / all 12 / {what}"] = sum(cases)
    return facts


def compare(report: Facts, found: Facts) -> dict[str, dict[str, Any]]:
    """For each table: how many counts agree, which differ, and which this version does not give."""
    result: dict[str, dict[str, Any]] = {}
    for key, value in report.items():
        table = result.setdefault(key.split(" / ")[0], {"same": 0, "differ": {}, "not given": []})
        if key not in found:
            table["not given"].append(key)
        elif found[key] == value:
            table["same"] += 1
        else:
            table["differ"][key] = [value, found[key]]
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--at", metavar="COMMIT", help="check this version of the project instead of the current files")
    parser.add_argument("--real", action="store_true", help="also run the 12 real backends")
    parser.add_argument("--out", type=Path, help="store all counts of this version")
    args = parser.parse_args()
    jobs = JOBS | (REAL if args.real else {})
    if args.at:
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder) / "copy"
            subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(ROOT), str(copy)], check=True)
            subprocess.run(["git", "checkout", "-q", args.at], cwd=copy, check=True)
            found = collect(run_jobs(copy, jobs))
    else:
        found = collect(run_jobs(ROOT, jobs))
    if args.out:
        args.out.write_text(json.dumps(found, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    report = json.loads((FOLDER / "report.json").read_text(encoding="utf-8"))["counts"]
    for table, verdict in compare(report, found).items():
        print(f"{table}: {verdict['same']} the same, {len(verdict['differ'])} differ, {len(verdict['not given'])} not given")
        for key, (old, new) in verdict["differ"].items():
            print(f"    {key.split(' / ', 1)[1]}: {old} in the report, {new} here")


if __name__ == "__main__":
    main()

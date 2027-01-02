"""Do our stored results still come out of today's code? (docs/progress-checklist.md, steps 5.5 and 5.7)

    python scripts/repeat_results.py list              # which results were made by code that has changed since?
    python scripts/repeat_results.py run --quick       # repeat the results that take a minute or two
    python scripts/repeat_results.py run recorded-runs # repeat this one, about 35 minutes
    python scripts/repeat_results.py run --all --out runs/repeated-results/report.json

Each result is worked out again in a temporary copy of the last commit and compared with the stored file, value by
value. Times, notes about the code and the computer, and the counts of a search that ran out of time may differ,
everything else may not. No stored file is changed and no model is asked. Results from live models cannot be repeated here, only what was worked out from their replies.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Iterator, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
BENCHMARKS = Path(os.environ.get("BENCHMARKS_DIR") or ROOT.parent / f"{ROOT.name}-benchmarks")
MAY_DIFFER = re.compile(r"/(revision|sources|platform|python|jsonschema|seconds|\w*_(s|ms|ns|seconds|kb))(/|$)")


class Result(NamedTuple):
    stored: str  # under runs/
    command: list[str]  # OUT stands for the new file, FOLDER for its folder. Without either, the script writes in place
    needs: str = "nothing"  # or benchmarks, recorded runs, replies
    quick: bool = True


def of_a_pilot(model: str) -> dict[str, Result]:
    folder = f"live-pilot/{model}"
    kinds = ["predictions", "after-news", "write-checks", *(["shown-changes"] if model == "inkling" else [])]
    return {f"{model}-{kind}": Result(f"{folder}/{kind}.json", [f"report_{kind.replace('-', '_')}.py", f"runs/{folder}"], "replies") for kind in kinds}


FOUR = ("claude-opus-4.8", "gemini-3.5-flash", "glm-4.6", "qwen-3.5-flash")
TEN = (*FOUR, "claude-sonnet-4.6", "deepseek-v4-pro", "gpt-4.1", "gpt-5.1", "gpt-5.4-nano", "mistral-small-2603")

RESULTS = {
    # These three have time limits. So they come first, and the computer should have nothing else to do.
    "search-cost": Result("p0-search-baseline/search-cost.json", ["measure_search_cost.py", "--out", "OUT"], quick=False),
    "ported-workflows": Result("p1-ported-workflows/size.json", ["measure_ported.py", "--out", "OUT"], quick=False),
    "reply-metadata": Result("p1-reply-metadata/size.json", ["measure_reply_metadata.py", "--out", "OUT"], quick=False),
    "recorded-runs": Result("recorded-runs/report.json", ["study_recorded_runs.py", "FOLDER"], "recorded runs", quick=False),
    "recorded-intervals": Result("recorded-runs/intervals.json", ["check_recorded_intervals.py", "FOLDER"], "recorded runs", quick=False),
    "double-bookings": Result("recorded-runs/double-bookings.json", ["study_double_bookings.py", "OUT"], "recorded runs"),
    "later-task": Result("recorded-runs/later-task.json", ["study_later_task.py", "OUT"], "recorded runs"),
    "plain-dpor": Result("recorded-runs/plain-dpor.json", ["study_plain_dpor.py", "OUT"], "recorded runs", quick=False),
    **{f"original-{name}": Result(f"original-tasks/{name}.json", ["measure_original_tasks.py", name, "--out", "OUT"], "benchmarks")
       for name in ("tau2", "workbench", "agentdojo")},
    **of_a_pilot("inkling"),
    **of_a_pilot("lightning"),
    "task-overlap": Result("task-overlap/report.json", ["measure_task_overlap.py", "--out", "OUT"], "benchmarks"),
    "sizing-scripted-agents": Result("order-study-sizing/scripted-agents.json", ["size_order_study.py", "--out", "OUT"]),
    "sizing-one-reply-set": Result("order-study-sizing/one-reply-set.json", ["size_order_study.py", "--k1", "runs/k1-nemotron", "--out", "OUT"], "replies"),
    "sizing-precision": Result("order-study-sizing/precision.json", ["size_order_study.py", "--precision", "--out", "OUT"]),
    "sizing-forecast-test": Result("order-study-sizing/forecast-test.json", ["size_forecast_test.py"]),
    "sizing-forecast-again": Result("order-study-sizing/forecast-again.json", ["size_forecast_again.py"]),
    "sizing-forecast-own-times": Result("order-study-sizing/forecast-own-times.json", ["size_forecast_own_times.py"]),
    "sizing-one-guess": Result("order-study-sizing/one-guess.json", ["size_one_guess.py"]),
    "sizing-check-test": Result("order-study-sizing/check-test.json", ["size_check_test.py"], "recorded runs"),
    "sizing-without-risk": Result("order-study-sizing/without-risk.json", ["size_without_risk.py"], "recorded runs"),
    "sizing-changed-numbers": Result("order-study-sizing/changed-numbers.json", ["count_changed_numbers.py", *FOUR], "recorded runs"),
    "sizing-seeds": Result("order-study-sizing/seeds.json", ["check_seeds.py"], "replies"),
    "sizing-checks-after-news": Result("order-study-sizing/checks-after-news.json", ["size_checks_after_news.py"], "recorded runs", quick=False),
    "sizing-recorded-pairs": Result("order-study-sizing/recorded-pairs.json", ["check_recorded_pairs.py", *TEN], "recorded runs"),
    "sizing-repairs": Result("order-study-sizing/repairs.json", ["check_repairs.py"]),
    "double-bookings-by-request": Result("recorded-runs/double-bookings-by-request.json", ["check_double_bookings.py"], "recorded runs"),
    "study-intervals": Result("order-study/intervals.json", ["check_intervals.py", "--out", "OUT"], "benchmarks"),
    "random-workflows": Result("soundness-2026-12-24/own-footprints.json",
                               ["run_soundness_stress.py", "--own-footprints", "--seeds", "10000", "--out", "OUT"], quick=False),
    "recontest": Result("p0-reuse-baseline/recontest.json", ["measure_reuse_baselines.py", "--out", "OUT"]),
}


def values(entry: Any, place: str = "") -> Iterator[tuple[str, Any]]:
    """Every single value with its place in the file, and the length of every list."""
    if isinstance(entry, dict):
        cut_off = entry.get("timed_out") is True or entry.get("finished") is False
        for name, inside in entry.items():
            if not cut_off or isinstance(inside, (str, bool)):  # how far a search came until its time was up is no result
                yield from values(inside, f"{place}/{name}")
    elif isinstance(entry, list):
        yield f"{place}/length", len(entry)
        for number, inside in enumerate(entry):
            yield from values(inside, f"{place}/{number}")
    else:
        yield place, entry


def differences(old: Any, new: Any) -> tuple[int, dict[str, list[Any]]]:
    """How many values were compared, and which are not the same. Rounding in the last digits does not count."""
    before, after = ({place: value for place, value in values(entry) if not MAY_DIFFER.search(place)} for entry in (old, new))
    places = sorted(before.keys() | after.keys())
    missing = "not there"

    def same(a: Any, b: Any) -> bool:
        if isinstance(a, float) and isinstance(b, float):
            return a == b or math.isclose(a, b, rel_tol=1e-9)
        return type(a) is type(b) and a == b

    pairs = {place: [before.get(place, missing), after.get(place, missing)] for place in places}
    return len(places), {place: pair for place, pair in pairs.items() if not same(*pair)}


def changed_since(sources: dict[str, str], root: Path = ROOT) -> list[str]:
    """The files behind a result that no longer have the content that they had then."""
    def now(path: str) -> str | None:
        file = root / path
        return hashlib.sha256(file.read_bytes()).hexdigest() if file.is_file() else None

    return sorted(path for path, then in sources.items() if "/" in path and now(path) != then)


def stored_reports() -> Iterator[tuple[str, dict[str, Any]]]:
    listed = subprocess.run(["git", "ls-files", "-z", "runs"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    for name in filter(None, listed.split("\0")):
        if name.endswith(".json"):
            report = json.loads((ROOT / name).read_text(encoding="utf-8"))
            if isinstance(report, dict) and isinstance(report.get("sources"), dict):
                yield name.removeprefix("runs/"), report


def show_list() -> None:
    can_repeat = {result.stored: name for name, result in RESULTS.items()}
    for stored, report in stored_reports():
        changed = changed_since(report["sources"])
        state = f"{len(changed)} of {len(report['sources'])} files changed since" if changed else "made by today's code"
        print(f"{stored:50} {state:34} {can_repeat.get(stored, '')}")


def missing(needs: str) -> str | None:
    """What this computer lacks for a result, or None."""
    if needs == "benchmarks" and not BENCHMARKS.is_dir():
        return "needs scripts/get_benchmarks.sh"
    if needs == "recorded runs" and not (BENCHMARKS / "recorded-runs").is_dir():
        return "needs scripts/get_benchmarks.sh --recorded-runs"
    if needs == "replies" and not list((ROOT / "runs/live-pilot").glob("*/replies.jsonl")):
        return "needs the stored replies, which only exist on the computer that ran the live test"
    return None


def repeat(name: str, copy: Path) -> dict[str, Any]:
    result, started = RESULTS[name], time.monotonic()
    folder = copy.parent / name
    folder.mkdir()
    new = folder / Path(result.stored).name
    places = {"OUT": str(new), "FOLDER": str(folder)}
    command = [places.get(word, word) for word in result.command]
    if not places.keys() & set(result.command):
        new = copy / "runs" / result.stored
        new.unlink()  # otherwise a script that writes nothing would be compared with the old file
    env = {key: value for key, value in os.environ.items() if not key.endswith(("_API_KEY", "_API_TOKEN"))}
    env |= {"PYTHONPATH": "src", "PYTHONHASHSEED": "0", "PYTHONDONTWRITEBYTECODE": "1", "BENCHMARKS_DIR": str(BENCHMARKS)}
    done = subprocess.run([sys.executable, "-W", "ignore", f"scripts/{command[0]}", *command[1:]], cwd=copy, env=env,
                          capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if done.returncode or not new.exists():
        return {"problem": (done.stderr.strip() or "it wrote no result").splitlines()[-1]}
    stored = ROOT / "runs" / result.stored
    pairs = [(stored, new)]
    if "FOLDER" in result.command:  # such a script may write a second file, for example the list of all pairs at risk
        pairs += [(stored.parent / other.name, other) for other in folder.glob("*.json") if other != new and (stored.parent / other.name).exists()]
    compared, differ = 0, {}
    for before, after in pairs:
        number, found = differences(*(json.loads(file.read_text(encoding="utf-8")) for file in (before, after)))
        compared += number
        differ |= {f"{before.name}{place}": pair for place, pair in found.items()}
    return {"files": [f"{before.relative_to(ROOT / 'runs')}" for before, _ in pairs], "values_compared": compared, "differ": differ,
            "seconds": round(time.monotonic() - started)}


def run(names: list[str], workers: int) -> dict[str, dict[str, Any]]:
    lacking = {name: why for name in names if (why := missing(RESULTS[name].needs))}
    found: dict[str, dict[str, Any]] = {name: {"left_out": why} for name, why in lacking.items()}
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "copy"
        subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(ROOT), str(copy)], check=True)
        for replies in (ROOT / "runs").glob("*/**/replies.jsonl"):  # they are not in git
            place = copy / replies.relative_to(ROOT)
            if place.parent.is_dir():
                shutil.copy(replies, place)
        with ThreadPoolExecutor(workers) as pool:
            waiting = [name for name in names if name not in lacking]
            for name, outcome in zip(waiting, pool.map(lambda name: repeat(name, copy), waiting)):
                found[name] = outcome
                print(sentence(name, outcome), flush=True)
    for name, why in lacking.items():
        print(f"{name:24} left out: {why}")
    return found


def sentence(name: str, outcome: dict[str, Any]) -> str:
    if "problem" in outcome:
        return f"{name:24} DID NOT RUN: {outcome['problem']}"
    differ = outcome["differ"]
    examples = "".join(f"\n    {place}: {old} then, {new} now" for place, (old, new) in list(differ.items())[:8])
    return f"{name:24} {outcome['values_compared']:7} values, " + (f"{len(differ)} DIFFER{examples}" if differ else "all the same")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    running = commands.add_parser("run")
    running.add_argument("names", nargs="*", metavar="NAME", help=", ".join(RESULTS))
    running.add_argument("--quick", action="store_true", help="all that take a minute or two")
    running.add_argument("--all", action="store_true")
    running.add_argument("--workers", type=int, default=2, help="how many at the same time. Many of them use most of the processor already")
    running.add_argument("--out", type=Path, help="store the outcome")
    args = parser.parse_args()
    if args.command == "list":
        show_list()
        return 0
    if unknown := [name for name in args.names if name not in RESULTS]:
        parser.error(f"unknown: {', '.join(unknown)}")
    names = [name for name, result in RESULTS.items() if name in args.names or args.all or args.quick and result.quick]
    if not names:
        parser.error("name a result, or use --quick or --all")
    found = run(names, args.workers)
    if args.out:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps({"code": commit, "results": found}, indent=1) + "\n", encoding="utf-8")
    return int(any(outcome.get("differ") or "problem" in outcome for outcome in found.values()))


if __name__ == "__main__":
    sys.exit(main())

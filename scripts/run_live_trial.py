"""Two live agents that really act at the same time: is the forecast from their runs alone right? (docs/live-trial-protocol.md)

Step 4.39. The candidates are pairs of WorkBench tasks in which the public runs of another model foretell errors.
Our own model then does everything that follows:

    1. every task alone, in 3 reply sets. The pairs with the highest forecast from these runs are taken
    2. the tasks of these pairs alone again, in 5 fresh sets. Only these give the forecast that is tested
    3. both agents of each pair start at the same moment, each request is new, and a tool acts when its call arrives

It is a small version of question L2 in the draft of new rules, so the parts come from scripts/study_together.py.
On Kaggle, scripts/on_kaggle.py starts this program next to the server. The same command without --base-url asks
nothing and works the report out from the stored replies and times:

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/run_live_trial.py --out runs/live-trial/qwen

--candidates writes the list of pairs from the public runs, and --stand-in is a server without a model that repeats
these public runs, whatever it is told. So a rehearsal has a known outcome: the forecast is exactly right.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import sys
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache, partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import combinations
from pathlib import Path
from statistics import fmean
from typing import Any, NamedTuple

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from live_agents.k1 import Limits, ReplyLog
from measure_original_tasks import WORKERS
from measure_search_cost import save
from order_study import practice
from order_study.databases import database
from run_k1 import PROBE_TOOL, check_settings, probe
from run_live_pilot import collect
from run_own_model import LONGEST_REPLY_S, SeededReplies, speed
from study_after_news import foretell, judge_of, timing_of
from study_orders import Run, StudyOrders, run_alone, share_a_written_record, timed_steps
from study_pairs import Stored, alone_job, replay
from study_together import FRESH, Recorded, RunLog, TogetherJob, choose, compare, compare_pair

# These numbers are part of the rules.
PUBLIC_MODEL = "qwen-3.5-flash"  # the hosted version of the model that we run
LEAST = 0.05  # a pair with a lower forecast is not taken, from the public runs or from our own
SETS_ALONE, FRESH_SETS = 3, 5
MOST_PAIRS, SAME_KIND, FEWEST_PAIRS = 12, 2, 5
RUNS_TOGETHER = 240  # over all pairs, which take turns
TIMINGS = 200  # for the forecasts that do not know the times of the real runs
MOST_ATTEMPTS = 6000
SEED = "live-trial"
WHERE = "workbench"
CANDIDATES = ROOT / "runs" / "live-trial" / "candidates.json"
Pair = tuple[str, str]


# --- The candidates, from public runs


def candidates_from_public_runs() -> dict[str, Any]:
    from order_study.recorded import workbench_models, workbench_runs

    everything = json.loads((ROOT / "runs" / "recorded-runs" / "pairs-at-risk.json").read_text(encoding="utf-8"))
    pairs = [
        {"tasks": pair["tasks"], "templates": pair["templates"], "public_forecast": pair["chance"][PUBLIC_MODEL]}
        for pair in everything if pair["database"] == WHERE and pair["chance"].get(PUBLIC_MODEL, 0) >= LEAST
    ]
    tasks = sorted({task for pair in pairs for task in pair["tasks"]})
    done = {run.task: run for run in workbench_runs(PUBLIC_MODEL, workbench_models()[PUBLIC_MODEL], database(WHERE).tools.texts) if run.task in tasks}  # type: ignore[attr-defined]
    return {
        "public_runs_of": PUBLIC_MODEL, "pairs": sorted(pairs, key=lambda pair: (-pair["public_forecast"], pair["tasks"])),
        "public_runs": {task: {"calls": done[task].calls, "said": done[task].said} for task in tasks},
    }


def tasks_in(found: dict[str, Any]) -> list[str]:
    return sorted({task for pair in found["pairs"] for task in pair["tasks"]})


# --- Which pairs


def is_right(task: str, run: Run) -> bool:
    return database(WHERE).done(task, run.said, run.calls, run.changed)


class AloneJob(NamedTuple):
    stored: Stored
    pair: Pair
    sets: tuple[int, ...]


def forecast_alone(job: AloneJob) -> dict[str, Any] | None:
    """What the runs alone of these sets say, with reply times that do not come from this trial. Nothing if a reply is missing."""
    source, judge = database(WHERE), lru_cache(partial(judge_of, database(WHERE), job.pair))
    runs = [[alone_job((job.stored, WHERE, task, reply_set)) for reply_set in job.sets] for task in job.pair]
    if any(run is None for some in runs for run in some):
        return None
    timings = [timing_of(SEED, source, job.pair, number) for number in range(TIMINGS)]
    error = news = 0
    for one in runs[0]:
        for other in runs[1]:
            assert one and other
            if not share_a_written_record(one, other):
                continue
            said = foretell(source, one, other, timings, judge)
            news += len(said.news)
            error += len(said.in_error) if is_right(job.pair[0], one) and is_right(job.pair[1], other) else 0
    ways = len(job.sets) ** 2 * TIMINGS
    return {"database": WHERE, "tasks": list(job.pair), "error": error / ways, "news": news / ways, "right_alone": [sum(is_right(task, run) for run in some if run) for task, some in zip(job.pair, runs)]}


def choose_pairs(stored: Stored, tasks: list[str], pool: ProcessPoolExecutor) -> dict[str, Any] | None:
    """All pairs of the candidate tasks, not only the pairs that the public runs name. Rule 7 of the draft."""
    source = database(WHERE)
    jobs = [AloneJob(stored, pair, tuple(range(SETS_ALONE))) for pair in combinations(tasks, 2) if frozenset(pair) not in source.same_job]
    rows = list(pool.map(forecast_alone, jobs, chunksize=8))
    if any(row is None for row in rows):
        return None
    found = [row for row in rows if row]
    chosen = choose(found, source.kind, MOST_PAIRS, SAME_KIND, LEAST, random.Random(f"{SEED}/choose"))
    return {"pairs": chosen, "pairs_with_a_forecast": [row for row in sorted(found, key=lambda row: (-row["error"], row["tasks"])) if row["error"]]}


def runs_of(chosen: list[dict[str, Any]], runs: int = RUNS_TOGETHER) -> list[tuple[int, int]]:
    """The number of the run and of the pair. The pairs take turns, so if the time runs out, all have lost the same."""
    if len(chosen) < FEWEST_PAIRS:
        return []
    return [(number // len(chosen), number % len(chosen)) for number in range(-(-runs // len(chosen)) * len(chosen))]


# --- Ask the model


def ask(out: Path, settings: dict[str, Any], base_url: str, parallel: int) -> None:
    name, options, tasks = settings["model"], settings["options"], settings["tasks"]
    limits, source = Limits(0.0, MOST_ATTEMPTS, 0.0, 0.0), database(WHERE)  # ready before the threads start
    with httpx.Client(base_url=base_url, timeout=LONGEST_REPLY_S) as client:
        checked = out / "probe.json"
        if not checked.exists():
            problems = probe(out / "probe.jsonl", name, options, client, limits)
            if any(problems.values()):
                raise SystemExit(f"The server failed the check before the first task: {problems}")
            checked.write_text(json.dumps(problems, indent=1) + "\n", encoding="utf-8")
        model = SeededReplies(ReplyLog(out / "replies.jsonl"), name, options, client=client, limits=limits)

        def alone(some: list[str], sets: range) -> None:
            collect(lambda job: run_alone(source, source.agent(model, job[1], job[0])), [(reply_set, task) for reply_set in sets for task in some], parallel, model.log)

        alone(tasks, range(SETS_ALONE))
        with ProcessPoolExecutor(WORKERS) as pool:
            chosen = choose_pairs(stored_in(out, settings, model.log), tasks, pool)
        if chosen is None:
            raise SystemExit("Some runs alone miss a reply, so no pair can be chosen. Start this program again")
        pairs = chosen["pairs"]
        print(json.dumps(pairs, indent=1), flush=True)
        if not (runs := runs_of(pairs, settings["runs"])):
            print(f"Only {len(pairs)} pairs, and {FEWEST_PAIRS} are needed. No agents run together")
            return
        alone(sorted(task for pair in pairs for task in pair["tasks"]), range(FRESH, FRESH + FRESH_SETS))
        log = RunLog(out / "together.jsonl")
        collect(lambda job: log.follow(source, model, tuple(pairs[job[1]]["tasks"]), job[0]), runs, max(1, parallel // 2), model.log)  # type: ignore[arg-type]


def stored_in(out: Path, settings: dict[str, Any], log: ReplyLog) -> Stored:
    return Stored(out / "replies.jsonl", settings["model"], json.dumps(settings["options"]), log.attempts)


# --- Report, from what was stored


def right_ends(job: TogetherJob) -> int:
    """In how many overlapping runs are the final records right after either turn? Also after news, where nothing is foretold."""
    source, model = database(WHERE), replay(job.stored)
    judge, right = judge_of(source, job.tasks), 0
    assert judge
    for run in job.runs:
        orders = StudyOrders(source, tuple(source.agent(model, task, run["reply_set"]) for task in job.tasks), 0, every_order=False)  # type: ignore[arg-type]
        steps = timed_steps(orders, Recorded([(agent, moment, thinks) for agent, moment, thinks in run["acts"]], [0.0], ""))
        changed = orders.changed(orders.end(steps))
        right += judge(source.result(changed), [], [], {})
    return right


def rounded(value: Any) -> Any:
    """Another machine can differ in the last digits."""
    if isinstance(value, dict):
        return {name: rounded(one) for name, one in value.items()}
    if isinstance(value, (list, tuple)):
        return [rounded(one) for one in value]
    return round(value, 9) if isinstance(value, float) else value


def report(out: Path) -> dict[str, Any]:
    return dict(rounded(_report(out)))


def _report(out: Path) -> dict[str, Any]:
    settings = json.loads((out / "settings.json").read_text(encoding="utf-8"))
    log = ReplyLog(out / "replies.jsonl")
    stored, tasks = stored_in(out, settings, log), settings["tasks"]
    found: dict[str, Any] = {"model_answering": sorted({entry["model"] for entry in log.replies.values()}), "attempts": log.attempts, "speed": speed(list(log.replies.values()))}
    with ProcessPoolExecutor(WORKERS) as pool:
        jobs = [(stored, WHERE, task, reply_set) for task in tasks for reply_set in range(SETS_ALONE)]
        alone: dict[str, list[bool]] = defaultdict(list)
        for (_stored, _where, task, _set), run in zip(jobs, pool.map(alone_job, jobs)):
            alone[task].append(bool(run and is_right(task, run)))
        found |= {"right_alone": dict(alone), "tasks_done_in_two_of_three_sets": sum(sum(sets) >= 2 for sets in alone.values()), "tasks": len(tasks)}
        chosen = choose_pairs(stored, tasks, pool)
        if chosen is None:
            return {**found, "unfinished": "a run alone misses a reply, so no pair is chosen"}
        found |= {"pairs_with_a_forecast": chosen["pairs_with_a_forecast"], "pairs_chosen": len(chosen["pairs"])}
        planned, runs = runs_of(chosen["pairs"], settings["runs"]), RunLog(out / "together.jsonl")
        if not planned:
            return {**found, "verdict": f"not tested: only {len(chosen['pairs'])} pairs, and {FEWEST_PAIRS} are needed"}
        done: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for number, pair in planned:
            if run := runs.done.get(f"{WHERE}/{'/'.join(chosen['pairs'][pair]['tasks'])}/{number}"):
                done[pair].append(run)
        fresh = tuple(range(FRESH, FRESH + FRESH_SETS))
        work = [TogetherJob(stored, WHERE, tuple(pair["tasks"]), done[n], fresh, SEED) for n, pair in enumerate(chosen["pairs"])]
        if not all(job.runs for job in work):
            return {**found, "unfinished": "not every pair has a run"}
        rows = list(pool.map(compare_pair, work))
        ended = list(pool.map(right_ends, work))
        before = list(pool.map(forecast_alone, [AloneJob(stored, job.tasks, fresh) for job in work]))
    if any("unfinished" in row for row in rows) or any(row is None for row in before):
        return {**found, "unfinished": "a stored run misses a reply"}
    pairs = []
    for pair, row, good, said in zip(chosen["pairs"], rows, ended, before):
        assert said
        right = [int(text.split(" of ")[0]) / FRESH_SETS for text in row["right_alone_in_the_fresh_sets"]]
        pairs.append({
            **pair, **row, "forecast_without_their_times": said["error"], "forecast_of_news_without_their_times": said["news"],
            "right_ends": good, "right_ends_if_nobody_overlapped": right[0] * right[1],
        })
    summary = compare(pairs, by_the_middle=True)
    return {
        **found, "pairs": pairs, "summary": summary, "verdict": summary["errors"]["verdict"],
        "forecast_without_their_times": fmean(pair["forecast_without_their_times"] for pair in pairs),
        "right_ends": fmean(pair["right_ends"] / pair["runs"] for pair in pairs), "right_ends_if_nobody_overlapped": fmean(pair["right_ends_if_nobody_overlapped"] for pair in pairs),
        "runs_planned": len(planned), "runs_that_were_cut_off": sum(runs.starts.values()) - len(runs.done),
        "sha256": {name: hashlib.sha256((out / name).read_bytes()).hexdigest() for name in ("replies.jsonl", "together.jsonl")},
    }


# --- A server without a model


def stand_in(port: int, name: str) -> None:
    """It answers like llama.cpp's server, after a pause of up to 40 milliseconds that follows from the seed. It repeats the public runs."""
    known, texts = json.loads(CANDIDATES.read_text(encoding="utf-8"))["public_runs"], database(WHERE).tools.texts  # type: ignore[attr-defined]
    runs = {texts[task]: run for task, run in known.items()}

    def reply_to(body: dict[str, Any]) -> dict[str, Any]:
        talk = body["messages"]
        if body.get("tools") == [PROBE_TOOL]:
            wanted = talk[-1]["role"] == "user" and "P-17" in talk[-1]["content"]
            return dict(practice.chat_reply(name, [("parcel_status", {"parcel_id": "P-17"})] if wanted else [], "In transit, due Friday.").json())
        time.sleep(random.Random(body["seed"]).random() * 0.04)
        run = runs[talk[1]["content"]]
        return dict(practice.chat_reply(name, run["calls"][sum(message["role"] == "tool" for message in talk) :][:1], run["said"] or "Done.").json())

    class Answer(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.say({"status": "ok"})

        def do_POST(self) -> None:
            self.say(reply_to(json.loads(self.rfile.read(int(self.headers["Content-Length"])))))

        def say(self, data: dict[str, Any]) -> None:
            raw = json.dumps(data).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, *_args: Any) -> None:
            pass

    ThreadingHTTPServer(("127.0.0.1", port), Answer).serve_forever()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--base-url", help="ask this server. Without it, only the report is worked out")
    parser.add_argument("--model")
    parser.add_argument("--options", type=json.loads, default={}, help="JSON with the other request settings")
    parser.add_argument("--parallel", type=int, default=4, help="requests to send at once")
    parser.add_argument("--runs", type=int, default=RUNS_TOGETHER, help="overlapping runs over all pairs. Fewer only for tests")
    parser.add_argument("--candidates", action="store_true", help="write the list of candidate pairs")
    parser.add_argument("--stand-in", type=int, metavar="PORT", help="be a server without a model")
    args = parser.parse_args()
    if args.stand_in:
        stand_in(args.stand_in, args.model or "stand-in")
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")
    if args.candidates:
        save(CANDIDATES, Path(__file__), candidates_from_public_runs())
        return
    if not args.out:
        raise SystemExit("Say with --out where the replies are or shall go")
    out = args.out.resolve()  # loading WorkBench changes the working directory for a moment

    there = out / "report-from-there.json"
    if args.base_url:
        settings = {"model": args.model, "options": args.options, "tasks": tasks_in(json.loads(CANDIDATES.read_text(encoding="utf-8"))), "runs": args.runs}
        check_settings(out, settings)
        ask(out, settings, args.base_url, args.parallel)
        found = report(out)
        there.write_text(json.dumps(found, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    else:
        found = report(out)
        if there.exists() and json.loads(there.read_text(encoding="utf-8")) != json.loads(json.dumps(found)):
            raise SystemExit(f"The stored replies give another report here than in {there}")
        save(out / "report.json", Path(__file__), found)
    print(json.dumps({name: value for name, value in found.items() if name not in ("right_alone", "pairs", "pairs_with_a_forecast")}, indent=1))


if __name__ == "__main__":
    main()

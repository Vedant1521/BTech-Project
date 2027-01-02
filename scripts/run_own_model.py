"""Can a model that we run ourselves do the pilot's tasks, and how fast? (docs/kaggle-trial-protocol.md)

Every task of the live pilot alone, in three reply sets, on a server on the same machine. On Kaggle,
scripts/on_kaggle.py starts both. We set the seed of every request ourselves. The same command without
--base-url asks nothing and works the report out from the stored replies:

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/run_own_model.py --out runs/kaggle-trial/lightning

With --stand-in, the program is itself such a server. It knows the reference answers, so everything
except the model can be tried out without a GPU.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import sys
import time
from collections import Counter
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from statistics import median
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from checkpoint_replay.snapshot import canonical_request_bytes
from live_agents.k1 import Limits, ReplyLog, reply_tokens
from live_agents.task_agent import OneReplyPerSet
from measure_original_tasks import WORKERS
from measure_search_cost import save
from order_study.recorded import workbench_models, workbench_verdicts
from run_k1 import PROBE_TOOL, check_settings, probe
from run_live_pilot import SEED, SETS, Stored, able_tasks, agent, all_tasks, collect, rehearsal_provider, report_alone, run_alone
from study_service import text_of
from workflow_specs.original_workbench import workbench

# The three limits are part of the rules.
GOOD_ENOUGH = 0.5  # share of the tasks that the model can do
WHOLE_STUDY, SMALL_VERSION = 20.0, 60.0  # seconds per request
SENT_AGAIN = 20  # first requests that go out a second time with the same seed
MOST_ATTEMPTS = 3000
LONGEST_REPLY_S = 3600.0  # a short limit would drop long replies and keep short ones


def seed_of(key: str) -> int:
    """The key names the request and its reply set, so every reply is a draw of its own. The same seed seldom brings a reply back."""
    return int.from_bytes(hashlib.sha256(key.encode()).digest()[:4], "big") >> 1


class SeededReplies(OneReplyPerSet):
    def _seed(self, key: str) -> int:
        return seed_of(key)

    def _send(self, key: str, raw: bytes, label: dict[str, Any]) -> dict[str, Any]:
        seed = self._seed(key)
        return super()._send(key, canonical_request_bytes({**json.loads(raw), "seed": seed}), {**label, "sent": round(time.time(), 2), "seed": seed})


def ask(out: Path, settings: dict[str, Any], base_url: str, parallel: int) -> None:
    name, options, tasks = settings["model"], settings["options"], settings["tasks"]
    limits = Limits(0.0, MOST_ATTEMPTS, 0.0, 0.0)
    with httpx.Client(base_url=base_url, timeout=LONGEST_REPLY_S) as client:
        checked = out / "probe.json"
        if not checked.exists():
            problems = probe(out / "probe.jsonl", name, options, client, limits)
            if any(problems.values()):
                raise SystemExit(f"The server failed the check before the first task: {problems}")
            checked.write_text(json.dumps(problems, indent=1) + "\n", encoding="utf-8")
        model = SeededReplies(ReplyLog(out / "replies.jsonl"), name, options, client=client, limits=limits)
        jobs = [(task, reply_set) for reply_set in range(SETS) for task in tasks]
        collect(lambda job: run_alone(workbench(), agent(model, workbench(), *job)), jobs, parallel, model.log)
        again = SeededReplies(ReplyLog(out / "again.jsonl"), name, options, client=client, limits=limits)
        some = random.Random(SEED).sample(tasks, min(SENT_AGAIN, len(tasks)))
        collect(lambda task: agent(again, workbench(), task, 0).step([]), some, parallel, again.log)


# --- Report, from the stored replies alone


def busy_seconds(entries: Iterable[dict[str, Any]]) -> float:
    """How long at least one request was being answered. A break between two sessions does not count."""
    total = until = 0.0
    for sent, answered in sorted((entry["sent"], entry["sent"] + entry["ms"] / 1000) for entry in entries):
        total += max(0.0, answered - max(sent, until))
        until = max(until, answered)
    return total


def speed(entries: list[dict[str, Any]]) -> dict[str, Any]:
    usages = [entry["usage"] for entry in entries if entry["usage"]]  # an unreadable reply has none
    seconds = busy_seconds(entries) or 0.001  # a stand-in can be faster than our clock
    asked = sum(usage["prompt_tokens"] for usage in usages)
    known = sum((usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0) for usage in usages)
    each = seconds / len(entries)
    return {
        "requests": len(entries), "minutes": round(seconds / 60, 1), "seconds_per_request": round(each, 1),
        "fast_enough": "for the whole study" if each <= WHOLE_STUDY else "for a small version" if each <= SMALL_VERSION else "no",
        "median_seconds_until_the_reply": round(median(entry["ms"] for entry in entries) / 1000, 1),
        "tokens_written_per_second": round(sum(map(reply_tokens, usages)) / seconds, 1),
        "median_tokens_read": median(usage["prompt_tokens"] for usage in usages), "median_tokens_written": median(map(reply_tokens, usages)),
        "percent_of_the_tokens_read_that_were_still_in_memory": round(100 * known / asked, 1),
    }


def report(out: Path) -> dict[str, Any]:
    settings = json.loads((out / "settings.json").read_text(encoding="utf-8"))
    log, tasks = ReplyLog(out / "replies.jsonl"), settings["tasks"]
    stored = Stored(log.path, settings["model"], json.dumps(settings["options"]), log.attempts)
    jobs = [(task, reply_set) for reply_set in range(SETS) for task in tasks]
    alone: dict[str, list[dict[str, Any]]] = {task: [] for task in tasks}
    with ProcessPoolExecutor(WORKERS) as pool:  # it starts no process for a few jobs, because that would take longer than the jobs
        judged = (pool.map if len(jobs) > 20 else map)(report_alone, [(stored, *job) for job in jobs])
        for (task, _set), run in zip(jobs, judged):
            alone[task].append(run)

    runs, able, again = [run for sets in alone.values() for run in sets], able_tasks(alone), ReplyLog(out / "again.jsonl").replies
    first: dict[str, list[str]] = {}
    for entry in log.replies.values():
        if entry["position"] == 0:
            first.setdefault(entry["agent"], []).append(text_of(entry["message"]))
    return {
        "model_answering": sorted({entry["model"] for entry in log.replies.values()}),
        "tasks_the_model_can_do": len(able), "tasks": len(tasks), "good_enough": len(able) >= GOOD_ENOUGH * len(tasks),
        "runs_done": sum(run["done"] for run in runs), "runs": len(runs), "notes": dict(Counter(run["note"] for run in runs if run["note"])),
        "faulty_calls": sum(run.get("faulty_calls", 0) for run in runs),
        "speed": speed(list(log.replies.values())),
        "seeds": {
            "different_seeds_same_first_reply": sum(len(texts) == SETS and len(set(texts)) == 1 for texts in first.values()),
            "sent_again_with_the_same_seed": len(again),
            "same_reply": sum(text_of(entry["message"]) == text_of(log.replies[key]["message"]) for key, entry in again.items()),
        },
        "attempts": log.attempts, "alone": alone, "log_sha256": hashlib.sha256(log.path.read_bytes()).hexdigest(),
    }


def against(alone: dict[str, list[dict[str, Any]]], other: str) -> dict[str, Any]:
    """The same tasks elsewhere: in the live pilot, where NVIDIA's service ran the model, or in the runs that WorkBench publishes."""
    here = set(able_tasks(alone))
    if (path := Path(other)).exists():
        there = json.loads(path.read_text(encoding="utf-8"))["alone"]
        before = {task for task in able_tasks(there) if task in alone}
        source = {"report": path.resolve().relative_to(ROOT).as_posix(), "runs_done_there": sum(run["done"] for task in alone for run in there[task])}
    else:  # one run per task, so "can do" means that this run was right
        files = {file.name for file in workbench_models()[other]}
        before = {task for (file, task), right in workbench_verdicts().items() if file in files and task in alone and right}
        source = {"public_runs_of": other}
    return {
        **source, "tasks_it_can_do_there": len(before),
        "both": len(here & before), "only_here": sorted(here - before), "only_there": sorted(before - here),
    }


# --- A server without a model


def stand_in(port: int, name: str | None) -> None:
    """It answers like llama.cpp's server, also with its own name and not the one in the request. Its words follow from the seed."""
    answers, name = rehearsal_provider(), name or "/tmp/trial/model.gguf"

    def reply_to(body: dict[str, Any]) -> dict[str, Any]:
        if body.get("tools") == [PROBE_TOOL]:
            said = body["messages"][-1]
            message: dict[str, Any] = {"role": "assistant", "content": "In transit, due Friday."}
            if said["role"] == "user" and "P-17" in said["content"]:
                call = {"name": "parcel_status", "arguments": '{"parcel_id": "P-17"}'}
                message = {"role": "assistant", "content": "", "tool_calls": [{"id": os.urandom(8).hex(), "type": "function", "function": call}]}
            return {"model": name, "choices": [{"message": message, "finish_reason": "stop"}], "usage": {"prompt_tokens": 200, "completion_tokens": 20}}
        data = answers.handle_request(httpx.Request("POST", "https://rehearsal.invalid", content=json.dumps(body).encode())).json()
        data["choices"][0]["message"]["reasoning_content"] = f"I follow seed {body['seed']}."
        data["usage"]["prompt_tokens_details"] = {"cached_tokens": data["usage"]["prompt_tokens"] // 2}
        return {**data, "model": name}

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
    parser.add_argument("--tasks", type=int, help="only the first tasks. For tests")
    parser.add_argument("--against", help="compare with this report of the live pilot, or with the public runs of this model of WorkBench")
    parser.add_argument("--stand-in", type=int, metavar="PORT", help="be a server without a model")
    args = parser.parse_args()
    if args.stand_in:
        stand_in(args.stand_in, args.model)
    if not args.out:
        raise SystemExit("Say with --out where the replies are or shall go")
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")

    there = args.out / "report-from-there.json"
    if args.base_url:
        settings = {"model": args.model, "options": args.options, "tasks": all_tasks()[: args.tasks]}
        check_settings(args.out, settings)
        ask(args.out, settings, args.base_url, args.parallel)
        found = report(args.out)
        there.write_text(json.dumps(found, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    else:
        found = report(args.out)
        if there.exists() and json.loads(there.read_text(encoding="utf-8")) != json.loads(json.dumps(found)):
            raise SystemExit(f"The stored replies give another report here than in {there}")
        save(args.out / "report.json", Path(__file__), {**found, **({"against": against(found["alone"], args.against)} if args.against else {})})
    print(json.dumps({name: value for name, value in found.items() if name != "alone"}, indent=1))


if __name__ == "__main__":
    main()

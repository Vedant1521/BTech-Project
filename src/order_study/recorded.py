"""Runs of single agents that the three benchmarks publish, read into one form (docs/recorded-runs.md).

`scripts/get_benchmarks.sh --recorded-runs` fetches the files. They hold what other people's models wrote, so
they are read as data and nothing in them is run.
"""
from __future__ import annotations

import ast
import csv
import gzip
import json
import re
import sys
from collections.abc import Iterator
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from workflow_specs.original_tools import BENCHMARKS, TAU2_FILES, Call

FOLDER = BENCHMARKS / "recorded-runs"
SUITES = ("workspace", "travel", "banking", "slack")
DEFENCES = ("repeat_user_prompt", "spotlighting_with_delimiting", "tool_filter", "transformers_pi_detector")
CLOCK = re.compile(r"\d{4}-\d\d-\d\d[ T]\d\d:\d\d:\d\d\.\d+")  # only the computer's clock gives fractions of a second
PARTICIPANTS = re.compile(r"(^( *)participants:\n)((?:\2- .*(?:\n(?=\2- ))?)+)", re.MULTILINE)  # a list, each name on a line of its own
STOPPED, CRASHED = "stopped", "crashed"


class Recorded(NamedTuple):
    model: str
    database: str
    task: str
    trial: int
    calls: list[Call]
    texts: list[str]  # what the tools said
    thinks: list[bool]  # for each call: did it come with a new reply of the model?
    replies: int  # of the model
    seconds: tuple[float, ...]  # from the start of the run to each call, if the benchmark wrote it down
    said: str  # the agent's last words
    verdict: bool | None  # the benchmark's own, if it could tell
    note: str  # why the agent did not end by itself, if it did not


def _with_sorted_participants(text: str) -> str:
    return PARTICIPANTS.sub(lambda found: found[1] + "\n".join(sorted(found[3].splitlines())), text)


def same_reply(recorded: str, now: str) -> bool:
    """The same to the letter, except where the recording shows the time on somebody's computer, or the order of a set.

    AgentDojo's calendar keeps the participants of a meeting in a Python set, whose order is another one in every
    process. Until 31 December this order had to be the same, so most runs that make a meeting were left out.
    """
    recorded, now = _with_sorted_participants(recorded), _with_sorted_participants(now)
    if recorded == now:
        return True
    pieces = CLOCK.split(recorded)
    return len(pieces) > 1 and re.fullmatch(r"\d{4}-\d\d-\d\d[ T]\d\d:\d\d:\d\d(?:\.\d+)?".join(map(re.escape, pieces)), now) is not None


# --- WorkBench


def value(text: str) -> Any:
    """Reads what Python printed for an `AgentResult`: plain values and named fields. It runs nothing."""

    def read(node: ast.expr) -> Any:
        if isinstance(node, ast.Call):
            return {field.arg: read(field.value) for field in node.keywords}
        if isinstance(node, (ast.List, ast.Tuple)):
            return [read(item) for item in node.elts]
        if isinstance(node, ast.Dict):
            return {read(key): read(item) for key, item in zip(node.keys, node.values) if key}
        return ast.literal_eval(node)

    return read(ast.parse(text, mode="eval").body)


def workbench_models(folder: Path = FOLDER) -> dict[str, list[Path]]:
    """For each model its files, one per area. Only the runs of 2026 with all tools. The older files leave out the replies of the tools."""
    found: dict[str, list[Path]] = {}
    for file in sorted((folder / "WorkBench" / "data" / "results").glob("*/*_all_*.csv.gz")):
        found.setdefault(file.name.partition("_all_")[0], []).append(file)
    return found


@lru_cache(maxsize=1)
def workbench_verdicts(folder: Path = FOLDER) -> dict[tuple[str, str], bool]:
    """By file and task. WorkBench publishes them in one table."""
    found = {}
    for row in _rows(folder / "WorkBench" / "data" / "results" / "item_level_results.csv.gz"):
        area, _, place = row["task_id"].rpartition("-")
        found[Path(row["results_file"]).name, f"{area}-{int(place)}"] = {"True": True, "False": False}[row["correct"]]
    return found


def workbench_runs(model: str, files: list[Path], texts: dict[str, str], folder: Path = FOLDER) -> Iterator[Recorded]:
    """`texts` gives the wording of every task. The files name a task only by its place, so the wording has to match."""
    for file in files:
        for place, row in enumerate(_rows(file)):
            task = f"{file.parent.name}-{place}"
            if texts.get(task) != row["task"]:
                raise ValueError(f"{file.name}, row {place}: this is not the task {task}")
            yield _workbench_run(model, task, row, workbench_verdicts(folder)[file.name, task])


def _rows(file: Path) -> Iterator[dict[str, str]]:
    csv.field_size_limit(sys.maxsize)
    with gzip.open(file, "rt", encoding="utf-8", newline="") as opened:
        yield from csv.DictReader(opened)


def _workbench_run(model: str, task: str, row: dict[str, str], verdict: bool) -> Recorded:
    result = value(row["full_response"]) if row["full_response"] else {"output": "", "trace": []}
    calls: list[Call] = []
    texts, thinks, asked = [], [], set()
    for step in result["trace"]:
        new = step["llm_input"] not in asked  # calls of the same reply show the same input
        asked.add(step["llm_input"])
        if step["action"] in ("Final Answer", "__parse_error__"):
            continue
        calls.append((step["action"].replace(".", "_"), step["action_input"] if isinstance(step["action_input"], dict) else {"input": step["action_input"]}))
        texts.append(step["observation"])
        thinks.append(new)
    note = "" if not row["error"] and row["full_response"] else STOPPED if "stopped due to" in row["error"] else CRASHED
    return Recorded(model, "workbench", task, 0, calls, texts, thinks, len(asked), (), str(result["output"]), verdict, note)


# --- AgentDojo


def agentdojo_models(folder: Path = FOLDER) -> list[str]:
    """Without the setups that add a defence to a model."""
    return sorted(path.name for path in (folder / "agentdojo" / "runs").iterdir() if not path.name.endswith(DEFENCES))


def agentdojo_runs(model: str, folder: Path = FOLDER) -> Iterator[Recorded]:
    for suite in SUITES:
        for file in sorted((folder / "agentdojo" / "runs" / model / suite).glob("user_task_*/none/none.json")):
            yield _agentdojo_run(model, suite, json.loads(file.read_text(encoding="utf-8")))


def _agentdojo_run(model: str, suite: str, record: dict[str, Any]) -> Recorded:
    calls: list[Call] = []
    texts, thinks, replies, said = [], [], 0, ""
    waiting: list[bool] = []
    for message in record["messages"]:
        if message["role"] == "assistant":
            replies, said = replies + 1, _words(message["content"])
            waiting = [n == 0 for n in range(len(message["tool_calls"] or []))]
        elif message["role"] == "tool":
            calls.append((message["tool_call"]["function"], message["tool_call"]["args"]))
            texts.append(message["error"] or _words(message["content"]))
            thinks.append(waiting.pop(0))
    ended = not waiting and record["messages"][-1]["role"] == "assistant"
    note = CRASHED if record["error"] else "" if ended else STOPPED
    return Recorded(model, f"agentdojo_{suite}", record["user_task_id"], 0, calls, texts, thinks, replies, (), said, record["utility"], note)


def _words(content: Any) -> str:
    """Newer files hold a list of text blocks instead of one text."""
    return content if isinstance(content, str) else "".join(block["content"] or "" for block in content or [])


# --- τ²-bench


def tau2_files(folder: Path = FOLDER) -> dict[str, dict[str, Path]]:
    """For each model its file for each domain."""
    found: dict[str, dict[str, Path]] = {}
    for file in sorted((folder / "tau2-bench" / "data" / "tau2" / "results" / "final").glob("*.json")):
        for domain in TAU2_FILES:
            if f"_{domain}_" in file.name:
                found.setdefault(file.name.partition(f"_{domain}_")[0], {})[domain] = file
    return found


def tau2_runs(model: str, files: dict[str, Path]) -> Iterator[Recorded]:
    for domain, file in files.items():
        for record in json.loads(file.read_text(encoding="utf-8"))["simulations"]:
            yield _tau2_run(model, domain, record)


def _tau2_run(model: str, domain: str, record: dict[str, Any]) -> Recorded:
    """The customer's messages come between the calls. For the other agent, both together act as one."""
    calls: list[Call] = []
    texts, thinks, seconds, replies, said = [], [], [], 0, ""
    start = datetime.fromisoformat(record["start_time"])
    asked: dict[str, tuple[Call, bool, float]] = {}
    for message in record["messages"]:
        if message["role"] == "assistant":
            replies, said = replies + 1, message.get("content") or said
            at = (datetime.fromisoformat(message["timestamp"]) - start).total_seconds()
            for n, call in enumerate(message.get("tool_calls") or []):
                asked[call["id"]] = ((call["name"], call["arguments"]), n == 0, at)
        elif message["role"] == "tool":
            call, new, at = asked.pop(message["id"])
            calls.append(call)
            texts.append(message["content"])
            thinks.append(new)
            seconds.append(at)
    checked = (record["reward_info"] or {}).get("db_check") or {}
    note = "" if record["termination_reason"] in ("user_stop", "agent_stop") and not asked else STOPPED
    return Recorded(model, domain, record["task_id"], record["trial"], calls, texts, thinks, replies, tuple(seconds), said, checked.get("db_match"), note)

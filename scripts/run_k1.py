"""Run the K1 test in docs/k1-protocol.md with a live model, or rehearse it for free.

Rehearsal. Scripted agents answer through the same code. It reads the public upstream texts,
needs no key and sends nothing to a model provider:

  PYTHONHASHSEED=0 PYTHONPATH=src python3 scripts/run_k1.py --rehearse --out runs/k1-rehearsal

Live, with any provider that offers an OpenAI-style chat endpoint. Put the key in .env, which
git ignores, and write the model's name into the protocol first:

  PYTHONHASHSEED=0 PYTHONPATH=src python3 scripts/run_k1.py --out runs/k1-live --model NAME \\
      --base-url https://HOST/v1 --key-env KEY_NAME --usd-in PRICE --usd-out PRICE --max-usd LIMIT

Run the same command again to continue after a limit or a failure. Stored replies are not paid for twice.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, wait
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from dpor_explorer.explorer import ExplorerMode, explore_workflow
from exhaustive_ref.stateful import cached_decisions, search_states
from live_agents.k1 import ChatModel, Limits, NotRecorded, ProviderError, ReplyLog, SpendingLimit, build_live, ratios
from live_agents.providers import load_dotenv_quietly
from live_agents.upstream_texts import SOURCES, WorkflowText, fetch, upstream_texts
from measure_ported import one_at_a_time
from measure_search_cost import save
from workflow_specs.ported import PORTS, REFERENCE_WRITES

PROTOCOL = ROOT / "docs" / "k1-protocol.md"
GATE = 3.0
ENOUGH_TASKS = 12
MOST_UNREADABLE = 0.05


def explore(workflow: Any, limit_s: float | None = None) -> Any:
    with cached_decisions(workflow):
        return explore_workflow(workflow, ExplorerMode.FIELD_RW_DPOR, auto_certify=False, timeout_s=limit_s)


def rehearsal_provider(texts: dict[str, WorkflowText]) -> httpx.MockTransport:
    """A stand-in provider. The scripted agents answer, one tool call per reply."""
    scripts = {text.user[0]: PORTS[name].agents[agent][2] for name, workflow in texts.items() for agent, text in workflow.agents.items()}

    def result(content: str) -> Any:
        try:
            return json.loads(content)
        except ValueError:
            return content

    def answer(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        run = scripts[next(m["content"] for m in body["messages"] if m["role"] == "user")]()
        message: dict[str, Any] = {"role": "assistant", "content": "Done."}
        try:
            name, arguments = next(run)
            for told in body["messages"]:
                if told["role"] == "tool":
                    name, arguments = run.send(result(told["content"]))
            message = {"role": "assistant", "content": None, "tool_calls": [
                {"id": os.urandom(4).hex(), "type": "function", "function": {"name": name, "arguments": json.dumps(arguments)}}
            ]}
        except StopIteration:
            pass
        usage = {"prompt_tokens": len(request.content) // 4, "completion_tokens": len(json.dumps(message)) // 4}
        return httpx.Response(200, json={"model": body["model"], "choices": [{"message": message, "finish_reason": "stop"}], "usage": usage})

    return httpx.MockTransport(answer)


def collect(texts: dict[str, WorkflowText], model: ChatModel, parallel: int, limit_s: float | None = None) -> dict[str, str]:
    """Ask the model every request DPOR needs. Returns why a workflow stopped early, if it did."""

    def one(name: str) -> str:
        try:
            found = explore(build_live(name, texts[name], model)[0], limit_s)
        except (SpendingLimit, ProviderError) as reason:
            return str(reason)
        return "time limit" if found.timed_out else ""

    with ThreadPoolExecutor(parallel) as pool:
        jobs = {pool.submit(one, name): name for name in texts}
        running = set(jobs)
        while running:
            done, running = wait(running, timeout=20)
            print(f"{model.log.attempts} attempts, ${model.log.usd:.4f}, {len(running)} workflows still running", flush=True)
        return {name: job.result() for job, name in jobs.items()}


def makes_reference_changes(workflow: Any, name: str, agent: str) -> bool:
    """Does the agent make exactly the upstream changes when it runs alone?"""
    state, left = workflow.initial_state(), list(REFERENCE_WRITES[name, agent])
    while mine := [choice for choice in workflow.enabled_actions(state) if choice[0] == agent]:
        state, seen, hazards, _footprint = workflow.step_with_footprint(state, *mine[0])
        if hazards:
            return False
        for call in seen if mine[0][1] == "AgentDecide" else []:
            if PORTS[name].tools[call["name"]].writes:
                match = next((r for r in left if r[0] == call["name"] and all(call["arguments"].get(k) == v for k, v in r[1].items())), None)
                if match is None:
                    return False
                left.remove(match)
    return not left


def report(name: str, text: WorkflowText, log: Path, model: str, options: dict[str, Any], limit_s: float) -> dict[str, Any]:
    """Recompute one workflow from the log alone."""
    replay = ChatModel(ReplyLog(log), model, options)
    workflow, asked = build_live(name, text, replay)
    row: dict[str, Any] = {"workflow": name}
    try:
        reduced = explore(workflow, limit_s)
    except NotRecorded:
        return {**row, "status": "incomplete"}
    if reduced.timed_out:
        return {**row, "status": "time limit"}
    row.update(ratios(asked), status="complete", dpor_schedules=reduced.schedules_explored)

    checked, needed = build_live(name, text, replay)
    try:
        with cached_decisions(checked):
            full = search_states(checked, timeout_s=limit_s)
    except NotRecorded:
        return {**row, "status": "full search needs a request that DPOR never made"}
    row["full_search"] = "not finished" if full.timed_out else "agrees" if (full.signatures, set(needed)) == (reduced.signatures, set(asked)) else "disagrees"
    if row["full_search"] == "disagrees":
        row["status"] = "full search and DPOR disagree"
    if row["notes"].get("unreadable", 0) > MOST_UNREADABLE * row["requests"]:
        row["status"] = "too many unreadable replies"
    _finals, serial = one_at_a_time(workflow)
    row["hazards"] = sorted([s.invariant, s.role, s.detail] for s in reduced.signatures)
    row["hazards_needing_interleaving"] = sorted([s.invariant, s.role, s.detail] for s in reduced.signatures - serial)
    row["agents_making_reference_changes"] = [agent for agent in PORTS[name].agents if makes_reference_changes(workflow, name, agent)]
    return row


def verdict(rows: list[dict[str, Any]]) -> str:
    """The gate, exactly as the protocol fixes it."""
    stuck = [row["workflow"] for row in rows if row["status"] != "complete"]
    if stuck or {row["workflow"] for row in rows} != set(PORTS):
        return f"No verdict. Not complete: {', '.join(stuck) or 'some workflows were not run'}"
    done = sum(len(row["agents_making_reference_changes"]) for row in rows)
    if done < ENOUGH_TASKS:
        return f"Does not count. Only {done} of {len(REFERENCE_WRITES)} agents make the reference changes alone; the protocol needs {ENOUGH_TASKS}"
    median = statistics.median(row["requests_per_decision"] for row in rows)
    provisional = " (provisional: full search did not finish everywhere)" if any(row["full_search"] != "agrees" for row in rows) else ""
    return f"Median {median:.2f}, gate {GATE:.0f}: {'continue' if median >= GATE else 'switch to Fallback A'}{provisional}"


def check_settings(out: Path, settings: dict[str, Any]) -> None:
    """One folder holds one run. Continuing it with other settings would mix two."""
    path = out / "settings.json"
    if path.exists():
        if json.loads(path.read_text(encoding="utf-8")) != settings:
            raise SystemExit(f"{path} was written with other settings. Use a new --out folder")
        return
    out.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(settings, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--rehearse", action="store_true", help="scripted agents, no key, nothing sent to a provider")
    parser.add_argument("--model")
    parser.add_argument("--base-url")
    parser.add_argument("--key-env", help="name of the variable that holds the key; leave out for a local server")
    parser.add_argument("--usd-in", type=float, help="price per million prompt tokens")
    parser.add_argument("--usd-out", type=float, help="price per million reply tokens")
    parser.add_argument("--max-usd", type=float, help="spending limit for this folder, over all runs")
    parser.add_argument("--max-requests", type=int, default=1500, help="attempts for this folder, over all runs")
    parser.add_argument("--options", type=json.loads, default={"temperature": 0, "parallel_tool_calls": False, "max_completion_tokens": 2048},
                        help="JSON with the other request settings, for providers that need different ones")
    parser.add_argument("--parallel", type=int, default=6, help="workflows to run at once")
    parser.add_argument("--limit-s", type=float, default=1800.0, help="time limit for each search of one workflow")
    args = parser.parse_args()
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")

    if args.rehearse:
        model, base_url, headers = "scripted-rehearsal", "https://rehearsal.invalid/v1", {}
        limits = Limits(float("inf"), args.max_requests, args.usd_in or 0.0, args.usd_out or 0.0)
    else:
        missing = [f"--{name.replace('_', '-')}" for name in ("model", "base_url", "usd_in", "usd_out", "max_usd") if getattr(args, name) is None]
        if missing:
            raise SystemExit(f"A live run needs {', '.join(missing)}")
        if min(args.usd_in, args.usd_out, args.max_usd) < 0:
            raise SystemExit("Prices and limits cannot be negative")
        if f"**Model: {args.model}**" not in PROTOCOL.read_text(encoding="utf-8"):
            raise SystemExit(f'Write "**Model: {args.model}**" into {PROTOCOL.relative_to(ROOT)} and commit it before the first live call')
        load_dotenv_quietly(ROOT / ".env")
        if args.key_env and not os.environ.get(args.key_env):
            raise SystemExit(f"{args.key_env} is not set")
        model, base_url = args.model, args.base_url
        headers = {"Authorization": f"Bearer {os.environ[args.key_env]}"} if args.key_env else {}
        limits = Limits(args.max_usd, args.max_requests, args.usd_in, args.usd_out)

    texts = upstream_texts(fetch())
    check_settings(args.out, {
        "model": model, "base_url": base_url, "options": args.options, "texts": SOURCES,
        "protocol_sha256": hashlib.sha256(PROTOCOL.read_bytes()).hexdigest(),
    })
    log = args.out / "replies.jsonl"
    transport = rehearsal_provider(texts) if args.rehearse else None
    with httpx.Client(base_url=base_url, headers=headers, timeout=180.0, transport=transport) as client:
        stopped = collect(texts, ChatModel(ReplyLog(log), model, args.options, client=client, limits=limits), args.parallel, args.limit_s)
    for name, reason in stopped.items():
        if reason:
            print(f"{name} stopped: {reason}")

    print("Recomputing every number from the log ...", flush=True)
    with ProcessPoolExecutor(min(len(texts), max(1, (os.cpu_count() or 2) - 2))) as pool:
        jobs = [pool.submit(report, name, texts[name], log, model, args.options, args.limit_s) for name in PORTS]
        rows = [job.result() for job in jobs]
    replies = ReplyLog(log)
    models = sorted({entry["model"] for entry in replies.replies.values()})
    result = verdict(rows) if len(models) <= 1 else f"No verdict. More than one model answered: {models}"
    if args.rehearse:
        result = f"Rehearsal with scripted agents, not a K1 result. {result}"
    tokens = {kind: sum(entry["usage"].get(kind, 0) for entry in replies.replies.values()) for kind in ("prompt_tokens", "completion_tokens")}
    save(args.out / "report.json", Path(__file__), {
        "label": "rehearsal" if args.rehearse else "live", "verdict": result, "workflows": rows, "model_answering": models,
        "attempts": replies.attempts, "usd": round(replies.usd, 6), "tokens": tokens,
        "log_sha256": hashlib.sha256(log.read_bytes()).hexdigest(),
    })
    for row in rows:
        if "requests" not in row:
            print(f"{row['workflow']:20}{row['status']}")
            continue
        print(
            f"{row['workflow']:20}{row['status']} | requests {row['requests']:>4} decisions {row['decisions']:>4} "
            f"({row['requests_per_decision']}x, at most {row['most_possible']}x, tool calls only {row['requests_per_decision_with_tool_calls']}x) | full search {row.get('full_search', '-')} "
            f"| tasks {len(row.get('agents_making_reference_changes', []))}/3 | notes {row['notes']}"
        )
    print(f"{replies.attempts} attempts, {tokens['prompt_tokens']:,} prompt and {tokens['completion_tokens']:,} reply tokens, ${replies.usd:.4f}")
    print(result)


if __name__ == "__main__":
    main()

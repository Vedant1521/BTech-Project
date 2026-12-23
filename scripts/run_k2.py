#!/usr/bin/env python3
"""Run the K2 test (docs/k2-protocol.md) on the requests of a finished K1 run.

Rehearsal with scripted agents, which sends nothing to a provider:

  PYTHONHASHSEED=0 PYTHONPATH=src .venv/bin/python scripts/run_k2.py --rehearse --k1 runs/k1-rehearsal --out runs/k2-rehearsal

The live command is in the protocol. Run it with --probe first. Run it again to continue after a
limit or a failure. Stored draws are not paid for twice.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from live_agents.k1 import Limits, ProviderError, ReplyLog, SpendingLimit
from live_agents.k2 import ARMS, DRAWS, RepeatedModel, ask_all, pick_cases, summarise
from live_agents.upstream_texts import WorkflowText, fetch, upstream_texts
from measure_search_cost import save
from run_k1 import REPLY_TIMEOUT_S, add_provider_flags, check_settings, live_provider, rehearsal_provider

PROTOCOL = ROOT / "docs" / "k2-protocol.md"


def rehearsal(texts: dict[str, WorkflowText]) -> httpx.MockTransport:
    """The scripted agents of K1. They look only at the results, and give up when a tool is unavailable."""
    scripted = rehearsal_provider(texts).handler

    def answer(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        result: Any = None
        for message in body["messages"]:
            if message["role"] == "tool":
                result = json.loads(message["content"])["result"]
                message["content"] = result if isinstance(result, str) else json.dumps(result)
        if isinstance(result, dict) and result.get("error") == "The service is unavailable.":
            data = {"model": body["model"], "choices": [{"message": {"role": "assistant", "content": "Unavailable."}, "finish_reason": "stop"}]}
            return httpx.Response(200, json={**data, "usage": {"prompt_tokens": 1, "completion_tokens": 1}})
        return scripted(httpx.Request("POST", request.url, content=json.dumps(body)))

    return httpx.MockTransport(answer)


def finished_k1(folder: Path) -> tuple[ReplyLog, str, str]:
    """The K1 log, the model that wrote it and the log's hash. Refuses a run that is not complete."""
    log = folder / "replies.jsonl"
    record = json.loads((folder / "report.json").read_text(encoding="utf-8")) if (folder / "report.json").exists() else {}
    digest = hashlib.sha256(log.read_bytes()).hexdigest() if log.exists() else ""
    if record.get("log_sha256") != digest or any(row["status"] != "complete" for row in record["workflows"]):
        raise SystemExit(f"{folder} does not hold a complete K1 run")
    return ReplyLog(log), json.loads((folder / "settings.json").read_text(encoding="utf-8"))["model"], digest


def label(decision: str) -> str:
    """Tells decisions apart by tool and a short code. The report must not repeat what the model wrote."""
    if decision == "unreadable":
        return decision
    tools = "+".join(call["name"] for call in json.loads(decision)) or "no call"
    return f"{tools} {hashlib.sha256(decision.encode()).hexdigest()[:8]}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--k1", type=Path, required=True, help="folder of the finished K1 run")
    parser.add_argument("--out", type=Path, required=True)
    add_provider_flags(parser)
    parser.add_argument("--parallel", type=int, default=6, help="requests to send at once")
    args = parser.parse_args()
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")
    k1_log, k1_model, k1_digest = finished_k1(args.k1)
    if args.rehearse:
        model, base_url, headers = "scripted-rehearsal", "https://rehearsal.invalid/v1", {}
        limits, transport = Limits(float("inf"), args.max_requests, 0.0, 0.0), rehearsal(upstream_texts(fetch()))
    else:
        model, base_url, transport = args.model, args.base_url, None
        headers, limits = live_provider(args, PROTOCOL)
    check_settings(args.out, {
        "model": model, "base_url": base_url, "options": args.options, "draws": DRAWS, "k1_log_sha256": k1_digest,
        "protocol_sha256": hashlib.sha256(PROTOCOL.read_bytes()).hexdigest(),
    })

    cases, log, signed = pick_cases(k1_log), args.out / "replies.jsonl", model == k1_model
    with httpx.Client(base_url=base_url, headers=headers, timeout=REPLY_TIMEOUT_S, transport=transport) as client:
        try:
            ask_all(cases, RepeatedModel(ReplyLog(log), model, args.options, client=client, limits=limits), signed=signed, parallel=args.parallel)
        except (SpendingLimit, ProviderError) as reason:
            stored = ReplyLog(log)
            raise SystemExit(f"Stopped after {len(stored.replies)} of {len(cases) * len(ARMS) * DRAWS} draws, ${stored.usd:.4f}: {reason}") from None

    stored = ReplyLog(log)
    found = ask_all(cases, RepeatedModel(stored, model, args.options), signed=signed)  # from the log alone
    summary = summarise(found)
    answered = sorted({entry["model"].removeprefix("models/") for entry in stored.replies.values()} - {""})
    if answered != [model]:
        summary = {"status": f"no verdict: {model} was named, but {', '.join(answered)} answered"}
    save(args.out / "report.json", Path(__file__), {
        "label": "rehearsal" if args.rehearse else "live", "summary": summary, "model_answering": answered, "attempts": stored.attempts,
        "usd": round(stored.usd, 6), "log_sha256": hashlib.sha256(log.read_bytes()).hexdigest(),
        "cases": [{"workflow": c.workflow, "agent": c.agent, "position": c.position,
                   "decisions": {arm: sorted(Counter(map(label, found[c.workflow, c.agent][arm])).items()) for arm in ARMS}} for c in cases],
    })
    for arm, row in summary.get("arms", {}).items():
        print(f"{arm:14} usual decision {row['drop']:+.1%} less often (90% interval {row['low']:+.1%} to {row['high']:+.1%}){'  ignored' if arm in summary['ignored'] else ''}")
    print(f"{stored.attempts} attempts, ${stored.usd:.4f}")
    print(f"{'Rehearsal, not a K2 result. ' if args.rehearse else ''}{summary['status']}, passes: {summary.get('passes')}")


if __name__ == "__main__":
    main()

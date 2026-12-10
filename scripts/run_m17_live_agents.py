"""Run M17 live LLM agentic evaluation (`repeats >= 5`, multi-fork, LazyDecisionBank)."""
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from live_agents import (
    LazyDecisionBank,
    call_gemini_tool,
    call_groq_tool,
    call_openai_compat_tool,
    load_dotenv_quietly,
)
from live_agents.real_trials import run_real_trials
from live_agents.m17_workflows import run_m17_live_experiment


def _print_provider_report(res: dict[str, Any]) -> None:
    print("\n============================================================")
    print(
        f"PROVIDER: `{res['provider']}` | REQUESTED: `{res['requested_model']}` "
        f"| RESOLVED: `{', '.join(res['resolved_models'])}`"
    )
    print(
        f"Calls={res['total_calls']}, api_errors_excluded={res['api_or_parse_errors_excluded']}, "
        f"lazy_bank(hits={res['lazy_bank_hits']}, misses={res['lazy_bank_misses']}), "
        f"prompt_tokens={res['total_prompt_tokens']}, completion_tokens={res['total_completion_tokens']}, "
        f"api_latency_total={res['total_latency_ms']} ms"
    )
    print("============================================================")

    print("\n### 1. Live Multi-Fork Paired Decisions (Non-Circular Prompts, Repeats >= 5)")
    print(
        "| Scenario | Fork | Valid Repeats | Errs | D(min) | D(rich) | delta_D | Within-Min Flips | Within-Rich Flips | Resolved Model(s) |"
    )
    print("| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- | --- |")
    for pf in res["paired_results"]:
        d_m = f"{pf.d_minimal:.2f}" if pf.d_minimal is not None else "EXCL"
        d_r = f"{pf.d_rich:.2f}" if pf.d_rich is not None else "EXCL"
        dd = f"{pf.delta_d:+.2f}" if pf.delta_d is not None else "EXCL"
        print(
            f"| `{pf.scenario}` | `{pf.fork_id}` | {pf.repeats_per_arm} | {pf.api_errors_excluded} "
            f"| {d_m} | {d_r} | {dd} "
            f"| {pf.within_order_disagreements_min}/{pf.total_repeat_pairs_min} "
            f"| {pf.within_order_disagreements_rich}/{pf.total_repeat_pairs_rich} "
            f"| `{','.join(pf.resolved_models)}` |"
        )

    print("\n### 2. Bugs Found vs. Missed by Every Explorer (LazyDecisionBank-Driven)")
    print("| Scenario | Contract | Mode | Sched | States | Bugs Found | Bugs Missed |")
    print("| --- | --- | --- | ---: | ---: | --- | --- |")
    for row in res["approach_rows"]:
        found_s = "; ".join(row.bugs_found) if row.bugs_found else "none"
        miss_s = "; ".join(row.bugs_missed) if row.bugs_missed else "none"
        print(
            f"| `{row.scenario}` | `{row.contract}` | `{row.mode}` | "
            f"{row.schedules_explored} | {row.unique_states_visited} | "
            f"{found_s} | **{miss_s}** |"
        )

    print("\n### 3. Schedule Reuse (`B1 - T01`) Under LazyDecisionBank Live Choices")
    for rr in res["reuse_rows"]:
        print(
            f"- `{rr.scenario}`: B0={rr.b0_bugs or ('none',)}, B1={rr.b1_bugs}, "
            f"old_dpor={rr.old_dpor_schedules} -> default_T01_missed={rr.default_t01_missed or ('none',)}, "
            f"alt_T01_missed={rr.alt_t01_missed or ('none',)}, "
            f"fresh_dpor={rr.fresh_dpor_schedules} (missed={rr.fresh_dpor_missed or ('none',)})"
        )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--forks", type=int, default=3)
    parser.add_argument("--gemini-model", type=str, default="gemini-2.5-flash")
    parser.add_argument("--groq-model", type=str, default="openai/gpt-oss-120b")
    parser.add_argument("--openai-base-url", type=str, default="http://127.0.0.1:11434/v1")
    parser.add_argument("--openai-model", type=str, default="llama3.2")
    parser.add_argument("--openai-key-env", type=str, default="")
    parser.add_argument("--providers", nargs="+", default=["groq", "gemini"])
    parser.add_argument("--track", choices=["real", "template", "staged"], default="real")
    parser.add_argument("--decision-contract", choices=("names", "arguments"), default="names")
    parser.add_argument("--draws", type=int, default=3)
    parser.add_argument("--seed", type=int, default=20261208)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()

    load_dotenv_quietly(REPO_ROOT / ".env")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    runs_dir = args.output_dir or REPO_ROOT / "runs" / f"m17_{args.track}_{stamp}"
    runs_dir.mkdir(exist_ok=False, parents=True)

    configs = []
    if "groq" in args.providers and os.environ.get("GROQ_API_KEY"):
        def _groq_paced(sys_p: str, usr_p: str, tools: list[Any]) -> Any:
            time.sleep(0.75)
            return call_groq_tool(
                model=args.groq_model,
                system_prompt=sys_p,
                user_prompt=usr_p,
                tools=tools,
                temperature=0.2,
            )

        configs.append(("groq", args.groq_model, _groq_paced))

    if "gemini" in args.providers and os.environ.get("GEMINI_API_KEY"):
        def _gemini_paced(sys_p: str, usr_p: str, tools: list[Any]) -> Any:
            time.sleep(1.5)
            return call_gemini_tool(
                model=args.gemini_model,
                system_prompt=sys_p,
                user_prompt=usr_p,
                tools=tools,
                temperature=0.2,
            )

        configs.append(("gemini", args.gemini_model, _gemini_paced))

    if "http_openai" in args.providers:
        api_k = os.environ.get(args.openai_key_env) if args.openai_key_env else None

        def _http_openai(sys_p: str, usr_p: str, tools: list[Any]) -> Any:
            return call_openai_compat_tool(
                base_url=args.openai_base_url,
                model=args.openai_model,
                system_prompt=sys_p,
                user_prompt=usr_p,
                tools=tools,
                api_key=api_k,
                temperature=0.2,
            )

        configs.append(("http_openai", args.openai_model, _http_openai))

    if not configs:
        raise SystemExit("No requested GROQ_API_KEY, GEMINI_API_KEY, or http_openai provider configured.")

    all_reports: list[dict[str, Any]] = []
    out_path = runs_dir / "m17_live_report.json"
    if {config[0] for config in configs} != set(args.providers):
        raise SystemExit("Each requested provider needs a configured API key")
    for provider, model, fn in configs:
        if args.track == "staged":
            import httpx
            from live_agents.real_trials import run_staged_live_trials

            key_h = {"Authorization": f"Bearer {os.environ[args.openai_key_env]}"} if args.openai_key_env else {}
            base = args.openai_base_url if provider == "http_openai" else os.environ.get("OPENAI_BASE_URL", "http://127.0.0.1:11434/v1")
            with httpx.Client(base_url=base, headers=key_h, timeout=30.0) as client:
                staged_rep = run_staged_live_trials(client, model=model, runs_dir=runs_dir / provider)
            all_reports.append(staged_rep)
            out_path.write_text(json.dumps(all_reports, indent=2), encoding="utf-8")
            print(f"Saved {provider} multi-actor staged trials to {out_path}", flush=True)
            continue
        if args.track == "real":
            result = run_real_trials(provider, model, fn, runs_dir, args.repeats, args.draws, args.seed, args.decision_contract)
            all_reports.append(result)
            out_path.write_text(json.dumps(all_reports, indent=2), encoding="utf-8")
            (runs_dir / f"progress_{provider}.json").unlink(missing_ok=True)
            print(f"Saved {provider} backend trials to {out_path}", flush=True)
            continue
        print(f"\nRunning live evaluation for {provider} ({model})...", flush=True)
        bank_path = runs_dir / f"m17_lazy_bank_{provider}.json"
        bank = LazyDecisionBank(persist_path=bank_path, provider=provider, model=model)
        rep = run_m17_live_experiment(
            provider=provider,
            model=model,
            call_fn=fn,
            repeats_per_arm=args.repeats,
            forks_per_family=args.forks,
            bank=bank,
        )
        _print_provider_report(rep)
        all_reports.append(
            {
                "provider": rep["provider"],
                "requested_model": rep["requested_model"],
                "resolved_models": list(rep["resolved_models"]),
                "total_calls": rep["total_calls"],
                "api_or_parse_errors_excluded": rep["api_or_parse_errors_excluded"],
                "lazy_bank_hits": rep["lazy_bank_hits"],
                "lazy_bank_misses": rep["lazy_bank_misses"],
                "total_prompt_tokens": rep["total_prompt_tokens"],
                "total_completion_tokens": rep["total_completion_tokens"],
                "total_latency_ms": rep["total_latency_ms"],
                "paired_results": [asdict(x) for x in rep["paired_results"]],
                "approach_rows": [asdict(x) for x in rep["approach_rows"]],
                "reuse_rows": [asdict(x) for x in rep["reuse_rows"]],
                "raw_decisions": rep["raw_decisions"],
            }
        )
        out_path.write_text(json.dumps(all_reports, indent=2), encoding="utf-8")
        print(f"Checkpoint saved `{out_path}` ({len(all_reports)} provider(s)).", flush=True)

    print(f"\nSaved full live transcript & metrics manifest to `{out_path}` (git-ignored).", flush=True)


if __name__ == "__main__":
    main()

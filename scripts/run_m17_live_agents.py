"""Run M17 live LLM agentic evaluation on Groq (`openai/gpt-oss-120b`) and Gemini."""
from __future__ import annotations

import json
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from live_agents import (
    call_gemini_tool,
    call_groq_tool,
    load_dotenv_quietly,
)
from live_agents.m17_workflows import run_m17_live_experiment


def _print_provider_report(res: dict[str, Any]) -> None:
    print(f"\n============================================================")
    print(f"PROVIDER: `{res['provider']}` | REQUESTED MODEL: `{res['model']}`")
    print(
        f"Total live LLM calls={res['total_calls']}, errors={res['api_or_parse_errors']}, "
        f"prompt_tokens={res['total_prompt_tokens']}, completion_tokens={res['total_completion_tokens']}, "
        f"api_latency_total={res['total_latency_ms']} ms"
    )
    print("============================================================")

    print("\n### 1. Live Paired Fork Decisions (`1` Extra Field Effect + Repeat Stability)")
    for pf in res["paired_results"]:
        print(
            f"- `{pf.scenario}` (repeats/arm={pf.repeats_per_arm}): "
            f"D(minimal)={pf.d_minimal:.1f}, D(rich)={pf.d_rich:.1f}, delta_D={pf.delta_d:+.1f} | "
            f"within_order_flips: min={pf.within_order_disagreements_min}/{pf.total_repeat_comparisons}, "
            f"rich={pf.within_order_disagreements_rich}/{pf.total_repeat_comparisons}"
        )
        print(f"    min A->B={pf.min_ab_actions} vs B->A={pf.min_ba_actions}")
        print(f"    rich A->B={pf.rich_ab_actions} vs B->A={pf.rich_ba_actions}")
        if pf.scenario == "H1_cloud_fleet":
            print(
                f"    required_failover violations: minimal={pf.required_failover_min_viols}, "
                f"rich={pf.required_failover_rich_viols}"
            )

    print("\n### 2. Bugs Found vs. Missed by Every Explorer Approach (Driven by Live LLM Calls)")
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

    print("\n### 3. Schedule Reuse (`B1 - T01`) Under Live LLM Choices")
    for rr in res["reuse_rows"]:
        print(
            f"- `{rr.scenario}`: B0={rr.b0_bugs or ('none',)}, B1={rr.b1_bugs}, "
            f"old_dpor={rr.old_dpor_schedules} -> default_T01_missed={rr.default_t01_missed or ('none',)}, "
            f"alt_T01_missed={rr.alt_t01_missed or ('none',)}, "
            f"fresh_dpor={rr.fresh_dpor_schedules} (missed={rr.fresh_dpor_missed or ('none',)})"
        )


def main() -> None:
    loaded = load_dotenv_quietly(REPO_ROOT / ".env")
    runs_dir = REPO_ROOT / "runs"
    runs_dir.mkdir(exist_ok=True)

    configs = []
    if loaded.get("GROQ_API_KEY"):
        configs.append(
            (
                "groq",
                "openai/gpt-oss-120b",
                lambda sys_p, usr_p, tools: call_groq_tool(
                    model="openai/gpt-oss-120b",
                    system_prompt=sys_p,
                    user_prompt=usr_p,
                    tools=tools,
                    temperature=0.2,
                ),
            )
        )
    if loaded.get("GEMINI_API_KEY"):
        def _gemini_paced(sys_p: str, usr_p: str, tools: list[Any]) -> Any:
            time.sleep(0.35)
            return call_gemini_tool(
                model="gemini-2.5-flash",
                system_prompt=sys_p,
                user_prompt=usr_p,
                tools=tools,
                temperature=0.2,
            )

        configs.append(("gemini", "gemini-2.5-flash", _gemini_paced))

    if not configs:
        raise SystemExit("No GROQ_API_KEY or GEMINI_API_KEY found in .env or environment.")

    all_reports: list[dict[str, Any]] = []
    for provider, model, fn in configs:
        rep = run_m17_live_experiment(
            provider=provider,
            model=model,
            call_fn=fn,
            repeats_per_arm=2,
        )
        _print_provider_report(rep)
        all_reports.append(
            {
                "provider": rep["provider"],
                "model": rep["model"],
                "total_calls": rep["total_calls"],
                "api_or_parse_errors": rep["api_or_parse_errors"],
                "total_prompt_tokens": rep["total_prompt_tokens"],
                "total_completion_tokens": rep["total_completion_tokens"],
                "total_latency_ms": rep["total_latency_ms"],
                "paired_results": [asdict(x) for x in rep["paired_results"]],
                "approach_rows": [asdict(x) for x in rep["approach_rows"]],
                "reuse_rows": [asdict(x) for x in rep["reuse_rows"]],
                "raw_decisions": rep["raw_decisions"],
            }
        )

    out_path = runs_dir / "m17_live_report.json"
    out_path.write_text(json.dumps(all_reports, indent=2), encoding="utf-8")
    print(f"\nSaved full live transcript & metrics manifest to `{out_path}` (git-ignored).")


if __name__ == "__main__":
    main()

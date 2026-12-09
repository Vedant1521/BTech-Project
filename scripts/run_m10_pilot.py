"""Generate the M10 paired response pilot and schedule-reuse report."""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from dpor_explorer.pilot_m10 import (
    run_m10_cloud_paired_pilot,
    run_m10_schedule_reuse_pilot,
)


def main() -> None:
    cloud = run_m10_cloud_paired_pilot()
    reuse = run_m10_schedule_reuse_pilot()

    print("## M10 Part A: Cloud Paired Receipt Probe (4 Cells)")
    print("| Arm | Order | Drain Receipt | Eligible After | Maintenance Next Action | Violations |")
    print("| --- | --- | --- | --- | --- | --- |")
    for row in cloud["probe_traces"]:
        print(
            f"| `{row.arm}` | `{row.order}` | `{row.receipt}` "
            f"| `{row.eligible_after}` | `{row.next_action}` | `{row.violations or 'none'}` |"
        )

    print("\n## M10 Part A Controls & Saved-Route Extension")
    print("| Control | D->C Action | C->D Action | D | Status | Note |")
    print("| --- | --- | --- | ---: | --- | --- |")
    for c in cloud["controls"]:
        print(
            f"| `{c.name}` | `{c.order_ab_action}` | `{c.order_ba_action}` "
            f"| {c.disagreement_d if c.disagreement_d is not None else 'n/a'} | `{c.status}` | {c.note} |"
        )
    print("\n| Continuation | Legal | Stale publication | Fresh completion | Distinct signatures |")
    print("| --- | ---: | ---: | ---: | ---: |")
    summary = cloud["saved_route_summary"]
    for case in cloud["extension_records"]:
        print(f"| {case} | {summary[case + '_schedules']} | {summary[case + '_stale']} "
              f"| {summary[case + '_fresh_completions']} | {summary[case + '_sigs']} |")
    print("Canonical request sizes (minimal, padding, rich):",
          [(len(m.request_bytes), len(p.request_bytes), len(r.request_bytes))
           for m, p, r in zip(cloud["probe_traces"][:2], cloud["metadata_traces"], cloud["probe_traces"][2:])])

    print("\n## M10 Part B: Dataset-Release Schedule Reuse")
    print(f"- Old exhaustive `|B0|` = {reuse['B0_count']}, New exhaustive `|B1|` = {reuse['B1_count']}")
    print(
        f"- Fresh Certified DPOR on new version: schedules={reuse['fresh_dpor_schedules']}, "
        f"recovered={len(reuse['fresh_dpor_sigs'])}/{reuse['B1_count']}"
    )
    print(
        f"- Reuse keeping `E->V` representative: recovered={reuse['reuse_keep_E_first']['recovered']}, "
        f"missed={reuse['reuse_keep_E_first']['missed']} (`{reuse['reuse_keep_E_first']['trace']}`)"
    )
    print(
        f"- Reuse keeping `V->E` representative: recovered={reuse['reuse_keep_V_first']['recovered']}, "
        f"missed={reuse['reuse_keep_V_first']['missed']} (`{reuse['reuse_keep_V_first']['trace']}`)"
    )
    print(f"- Old certified schedules: {reuse['old_dpor_schedules']}; newly reachable: {len(reuse['B1_minus_B0'])}")
    print(f"- Equal-size random suites: {reuse['random_misses']}/{len(reuse['random_seeds'])} misses "
          f"(seeds {reuse['random_seeds'][0]}..{reuse['random_seeds'][-1]}). "
          f"Exact uniform population: {reuse['population_misses']}/{reuse['random_population']} miss.")
    draws = reuse["random_draws"]
    random_ns = sum(draw["replay_ns"] for draw in draws)
    print(f"- Replay costs (ns): E-first={reuse['reuse_keep_E_first']['replay_ns']}, "
          f"V-first={reuse['reuse_keep_V_first']['replay_ns']}, "
          f"all {len(draws)} random replays={random_ns}. "
          f"Inapplicable: retained={reuse['reused_inapplicable']}/2, "
          f"random={sum(not draw['applicable'] for draw in draws)}/{len(draws)}.")
    print(f"- Fresh search including certification: {reuse['fresh_search_ms']:.3f} ms "
          f"(certification {reuse['fresh_certification_ms']:.3f} ms).")
    print(f"- Controls: `{reuse['controls']}`")


if __name__ == "__main__":
    main()

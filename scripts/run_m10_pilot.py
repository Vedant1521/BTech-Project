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
            f"| {c.disagreement_d} | `{c.status}` | {c.note} |"
        )
    print(f"- Saved-route extension summary: `{cloud['saved_route_summary']}`")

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
    print(f"- Controls: `{reuse['controls']}`")


if __name__ == "__main__":
    main()

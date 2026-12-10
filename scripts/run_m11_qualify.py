"""Generate the M11 external workflow qualification report (PASC & Sieve)."""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from external_cases import qualify_pasc_offline, qualify_sieve_offline


def main() -> None:
    pasc_root = REPO_ROOT / "PASC"
    sieve_root = REPO_ROOT / "sieve"

    pasc = qualify_pasc_offline(pasc_root)
    ts = pasc["trace_summary"]
    print("## M11 External Qualification 1: PASC (Native Multi-Agent Git Workspace)")
    print(f"- Instance: `{ts.instance_id}` (`workspace_mode={ts.workspace_mode}`)")
    print(f"- Base commit: `{ts.base_commit[:8]}`, Final HEAD: `{ts.head_commits['agent_0'][:8]}`")
    print(f"- Realized commit order ({len(ts.commits)} commits): `{ts.interleaved_commit_order}`")
    print(f"- Silent baseline commits on same instance: `{ts.silent_commit_count}`")
    print(f"- `<peer_activity>` injections observed in trajectories: `{ts.agent_peer_injections}`")
    print(f"- `digest_published` events observed in orchestrator.log: `{ts.agent_digest_publishes}`")
    print(
        f"- Adapted scheduling projection of the recorded lock prefix: exhaustive={pasc['native_exh'].schedules_explored} "
        f"schedules, certified_dpor={pasc['native_dpor'].schedules_explored} schedules, "
        f"sig_match={pasc['native_exh'].signatures == pasc['native_dpor'].signatures}"
    )
    print(
        f"- Adapted stale-review (`ambient_l3`): exhaustive={pasc['ambient_exh'].schedules_explored} "
        f"schedules, sigs={len(pasc['ambient_exh'].signatures)}, "
        f"dpor_sigs={len(pasc['ambient_dpor'].signatures)}"
    )
    print(
        f"- Adapted stale-review (`commit_bound`): exhaustive={pasc['bound_exh'].schedules_explored} "
        f"schedules, sigs={len(pasc['bound_exh'].signatures)}, "
        f"dpor_sigs={len(pasc['bound_dpor'].signatures)}"
    )

    sieve = qualify_sieve_offline(sieve_root)
    art = sieve["artifacts"]
    cal = sieve["calibration"]
    print("\n## M11 External Qualification 2: Sieve (RabbitMQ Recreate Calibration & Adapted Cloud)")
    print(
        f"- Operator: `{art.operator_name}` (`commit={art.operator_commit[:7]}`, "
        f"k8s=`{art.kubernetes_version}`)"
    )
    print(f"- Oracle keys loaded: `{len(art.oracle_events)}`, masked patterns: `{art.checker_masks}`")
    print(f"- Clean reference check: `{len(cal.clean_inconsistencies)}` inconsistencies")
    print(
        f"- Controlled perturbation of the pinned history digest: `{len(cal.perturbed_inconsistencies)}` inconsistencies "
        f"(matches demo={cal.perturbed_counts_match_demo})"
    )
    for alarm in cal.perturbed_inconsistencies:
        print(f"  - {alarm}")
    print(
        f"- Adapted cloud (`timestamp_only`): exhaustive={sieve['ts_exh'].schedules_explored} "
        f"schedules, sigs={len(sieve['ts_exh'].signatures)}, "
        f"dpor_schedules={sieve['ts_dpor'].schedules_explored}, "
        f"sig_match={sieve['ts_exh'].signatures == sieve['ts_dpor'].signatures}"
    )
    print(
        f"- Adapted cloud (`owner_uid`): exhaustive={sieve['uid_exh'].schedules_explored} "
        f"schedules, sigs={len(sieve['uid_exh'].signatures)}, "
        f"dpor_schedules={sieve['uid_dpor'].schedules_explored}, "
        f"sig_match={sieve['uid_exh'].signatures == sieve['uid_dpor'].signatures}"
    )


if __name__ == "__main__":
    main()

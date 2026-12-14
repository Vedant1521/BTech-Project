"""Run the M13 & M14 Held-Out Confirmatory Experiment Report (`H1`, `H2`, `H3a`, `H3b`)."""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from dpor_explorer.heldout_runner import run_m13_scaling_suite, run_m14_confirmatory


def main() -> None:
    sieve_root = REPO_ROOT / "sieve"
    m13 = run_m13_scaling_suite(sieve_root if sieve_root.exists() else None)
    m14 = run_m14_confirmatory()

    print("## M13 · Swap Certification (M08 on Held-Out Domains)")
    cert = m13.certification
    print(
        f"- Checked `{len(cert.certificates)}` domains: certified=`{cert.certified_count}`, "
        f"rejected=`{cert.rejected_count}`, cert_time=`{cert.certification_ms:.3f} ms`"
    )
    for c in cert.certificates:
        reason = c.counterexample.reason if c.counterexample else "none"
        print(
            f"  - `{c.domain_name}` pair={c.pair}: certified=`{c.certified}` "
            f"(co_enabled={c.co_enabled_states}, reason=`{reason}`)"
        )

    if m13.sieve_calibration:
        print("\n## M13 · Native Upstream Sieve Held-Out Oracle Calibration (H3a)")
        for op_name, cal in m13.sieve_calibration.items():
            print(
                f"- `{op_name}`: tracked_keys=`{cal.tracked_keys}`, "
                f"controller_family=`{cal.controller_family_count}`, "
                f"clean_alarms=`{len(cal.clean_alarms)}`, "
                f"perturbed_alarms=`{len(cal.perturbed_alarms)}`"
            )

    print("\n## M13 · Footprint-Free Stateful BFS Oracle (`reachable_signatures`) Baseline")
    print("| Family | Case | Distinct (state, depth) | Transitions | Oracle(ms) | Miss | Unexp |")
    print("| --- | --- | ---: | ---: | ---: | ---: | ---: |")
    for o in m13.oracle_results:
        print(
            f"| {o.family} | `{o.case_name}` | {o.distinct_state_depths} | {o.transitions} "
            f"| {o.elapsed_ms:.3f} | {o.missing_signatures} | {o.unexpected_signatures} |"
        )

    print("\n## M13 · Bounded Coverage, Reduction, Time & Memory (`H1`, `H2`, `H3a`, `H3b`)")
    print(
        f"- Soundness audit (all sound modes): missing=`{m13.sound_missing_total}`, "
        f"unexpected=`{m13.sound_unexpected_total}`"
    )
    if any(row.timed_out for row in m13.case_results + m13.depth_bound_results):
        raise SystemExit("Incomplete held-out run; coverage and performance unverified")
    if m13.sound_missing_total or m13.sound_unexpected_total:
        raise SystemExit("Independent reference mismatch")
    print(f"- Lossy diagnostic missed cases ({len(m13.lossy_missed_cases)}): `{m13.lossy_missed_cases}`")
    print(
        "| Family | Case | Mode | Sched | Red% | Calls | Search(ms) | Audit(ms) | Cold(ms) | Amort5(ms) | Mem(KiB) | Miss | Unexp | Witness(ms) | Pract |"
    )
    print("|" + " --- |" * 15)
    for r in m13.case_results + m13.depth_bound_results:
        w_str = f"{r.first_witness_ms:.3f}" if r.first_witness_ms is not None else "-"
        print(
            f"| {r.family} | `{r.case_name}` | `{r.mode}` | {r.schedules_explored} | "
            f"{r.schedule_reduction*100:.1f}% | {r.tool_calls} | {r.elapsed_ms:.3f} | "
            f"{r.audit_ms:.3f} | {r.cold_total_ms:.3f} | {r.amortized5_total_ms:.3f} | {r.peak_memory_kb:.1f} | "
            f"{r.missing_signatures} | {r.unexpected_signatures} | {w_str} | {r.meets_practical_threshold} |"
        )

    tc = m13.timeout_control
    print(
        f"\n- Timeout Frontier Control (`{tc.case_name}`): timed_out=`{tc.timed_out}`, "
        f"completed_before_cutoff=`{tc.schedules_completed_before_cutoff}`, "
        f"explored_states=`{tc.explored_states_at_cutoff}`, elapsed=`{tc.elapsed_ms:.3f} ms` "
        f"({tc.note})"
    )

    print("\n## M14 · Independent M06 Fork Audit & Observation Funnel")
    for fa in m14.fork_audits:
        print(
            f"- `{fa.family}` (`{fa.minimal_name}` vs `{fa.rich_name}`): "
            f"prefixes={fa.total_prefixes_scanned}, legal={fa.paired_co_enabled_forks}, "
            f"eq_state={fa.equal_post_effect_state_forks}, "
            f"obs_diff(min/rich)={fa.changed_recipient_input_forks_min}/{fa.changed_recipient_input_forks_rich}, "
            f"act_diff(min/rich)={fa.changed_action_forks_min}/{fa.changed_action_forks_rich}, "
            f"viol_diff(min/rich)={fa.changed_outcome_forks_min}/{fa.changed_outcome_forks_rich}"
        )

    print("\n## M14 · Paired Decision Divergence `D(rich) - D(minimal)`")
    for pf in m14.paired_forks:
        print(
            f"- `{pf.family}` `{pf.pair_label}`: min=({pf.minimal_action_ab} vs {pf.minimal_action_ba}, "
            f"D_min={pf.d_minimal}, viols={pf.minimal_viols_ab}/{pf.minimal_viols_ba}) | "
            f"rich=({pf.rich_action_ab} vs {pf.rich_action_ba}, D_rich={pf.d_rich}, "
            f"viols={pf.rich_viols_ab}/{pf.rich_viols_ba}) | delta_D={pf.delta_d:+d} | "
            f"outcome_diverged={pf.minimal_outcome_diverged}/{pf.rich_outcome_diverged}"
        )

    print("\n## Development schedule reuse `B1 - T01` Across `H1`, `H2`, `H3a`, `H3b`")
    for rr in (*m14.reuse_rows, m14.zero_defect_control):
        print(
            f"- `{rr.family}` `{rr.workflow_label}`: |B0|={rr.b0_count}, |B1|={rr.b1_count}, "
            f"|B1-B0|={rr.newly_reachable_count}, old_dpor={rr.old_dpor_schedules} -> "
            f"default_missed={rr.rep_default_missed} (ratio={rr.rep_default_recall_ratio}), "
            f"alt_missed={rr.rep_alt_missed} (ratio={rr.rep_alt_recall_ratio}), "
            f"fresh_dpor={rr.fresh_dpor_schedules} (missed={rr.fresh_dpor_missed}), "
            f"random_k={rr.old_dpor_schedules}_miss_rate={rr.random_matched_miss_rate_10seeds:.2f} "
            f"adaptive_recovered/missed/classes={rr.adaptive_reuse_outcomes}"
        )
    print(f"- Inapplicable recipe control: `{m14.inapplicable_control_status}`")
    if m14.staged_reuse_patterns:
        print("\n## Single-Policy Staged `B1 - T01` Reuse Patterns (No Polarity Flips)")
        for pat in m14.staged_reuse_patterns:
            print(
                f"- `{pat['mechanism']}`: |B0|={pat['b0_count']}, |B1|={pat['b1_count']}, "
                f"|B1-B0|={pat['b1_minus_b0']}, fresh_dpor={pat['fresh_new_schedules']} "
                f"(missed={pat['fresh_new_missed']}), sweeps={len(pat['sweeps'])}"
            )


if __name__ == "__main__":
    main()

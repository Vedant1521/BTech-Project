"""M13 & M14 Held-Out Confirmatory Experiment Runner (`H1`, `H2`, `H3a`, `H3b`).

Implements the frozen M12 confirmatory protocol (`docs/protocol.md`):
  - M13: Bounded coverage (RQ1), exploration cost & memory (RQ3), certification
    overhead (cold vs. amortized), practical effect threshold (`>= 25%` + lower time),
    overhead/all-contended controls, timeout frontier reporting, and native H3a Sieve
    calibration.
  - M14: Independent M06 fork extraction, predeclared action-argument normalization,
    paired `D(rich) - D(minimal)` decision divergence, outcome classification, required-review
    controls, and `B1 - T01` schedule reuse across all four held-out families.
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from exhaustive_ref.engine import EnumerationResult, ScheduleRecord, enumerate_workflow
from exhaustive_ref.heldout_workflows import (
    H1AllContendedWorkflow,
    H1FleetReceiptWorkflow,
    H1IndependentBatchWorkflow,
    H1SequentialControlWorkflow,
    H1SharedAdvisorySetWorkflow,
    H2HandoffApprovalWorkflow,
    H3aSieveOpsWorkflow,
    H3bPascGitWorkflow,
)

from .certification import certify_workflow_all_pairs
from .derived import InferredFootprintWorkflow, reachable_signatures
from .explorer import ExplorationSummary, ExplorerMode, explore_workflow
from .heldout_models import (
    HeldoutCertificationBundle,
    MatchedH1AllContendedWorkflow,
    MatchedH1FleetReceiptWorkflow,
    MatchedH1IndependentBatchWorkflow,
    MatchedH1SequentialControlWorkflow,
    MatchedH1SharedAdvisorySetWorkflow,
    MatchedH2HandoffApprovalWorkflow,
    MatchedH3aSieveOpsWorkflow,
    MatchedH3bPascGitWorkflow,
    SieveHeldoutOpCalibration,
    calibrate_sieve_heldout_ops,
    certify_heldout_swap_rules,
)


# ---------------------------------------------------------------------------
# Predeclared Action-Argument Normalization (`protocol.md` Section 3)
# ---------------------------------------------------------------------------


def normalize_meaningful_action(raw_action: str | None) -> tuple[str, Any]:
    """Canonicalize decision actions per frozen M12 normalization rules."""
    if raw_action is None:
        return ("none", "")
    if raw_action in ("timeout", "infeasible_continuation", "open_frontier", "deadlock"):
        return ("failure", raw_action)
    if raw_action in ("finish", "no_op", "dedup_no_op"):
        return ("no_op", "")

    if raw_action.startswith("publish:"):
        payload = raw_action.split(":", 1)[1].strip()
        if payload.startswith("(") and payload.endswith(")"):
            items = [
                part.strip().strip("'\"")
                for part in payload[1:-1].split(",")
                if part.strip().strip("'\"")
            ]
            return ("publish", tuple(sorted(set(items))))
        if payload == "default_west_a_east_c":
            return ("publish", ("east-c", "west-a"))
        return ("publish", (payload,))

    if raw_action.startswith("request_validation:") or raw_action.startswith("request_review:"):
        target = raw_action.split(":", 1)[1].strip()
        return ("request_validation", target)

    if raw_action.startswith("approve:"):
        sha = raw_action.split(":", 1)[1].strip()
        return ("approve", sha)

    if raw_action.startswith("release_once:"):
        rev = raw_action.split(":", 1)[1].strip()
        return ("release_once", rev)

    if raw_action.startswith("duplicate_release:"):
        cnt = raw_action.split(":", 1)[1].strip()
        return ("duplicate_release", cnt)

    # Fallback keeps prefix without timestamps/nonces.
    cleaned = re.sub(r"@nonce_\d+|@ts_\d+", "", raw_action)
    return (cleaned, "")


# ---------------------------------------------------------------------------
# M13 Scaling, Soundness, Timing, Memory & Certification Cost
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class M13ModeMetrics:
    case_name: str
    family: str
    mode: str
    schedules_explored: int
    unique_states_visited: int
    backtracks: int
    tool_calls: int
    elapsed_ms: float
    audit_ms: float
    cold_total_ms: float
    amortized5_total_ms: float
    peak_memory_kb: float
    schedule_reduction: float
    missing_signatures: int
    unexpected_signatures: int
    first_witness_ms: float | None
    timed_out: bool
    explored_states_at_cutoff: int
    meets_practical_threshold: bool


@dataclass(frozen=True)
class M13TimeoutControlResult:
    case_name: str
    mode: str
    timed_out: bool
    schedules_completed_before_cutoff: int
    explored_states_at_cutoff: int
    elapsed_ms: float
    note: str


@dataclass(frozen=True)
class M13StatefulOracleRow:
    case_name: str
    family: str
    distinct_state_depths: int
    transitions: int
    elapsed_ms: float
    missing_signatures: int
    unexpected_signatures: int


@dataclass(frozen=True)
class M13SuiteReport:
    certification: HeldoutCertificationBundle
    sieve_calibration: dict[str, SieveHeldoutOpCalibration] | None
    oracle_results: tuple[M13StatefulOracleRow, ...]
    case_results: tuple[M13ModeMetrics, ...]
    depth_bound_results: tuple[M13ModeMetrics, ...]
    timeout_control: M13TimeoutControlResult
    sound_missing_total: int
    sound_unexpected_total: int
    lossy_missed_cases: tuple[str, ...]


def _measure_single_mode(
    matched_wf: Any,
    mode: ExplorerMode,
    *,
    certified_action_pairs: frozenset[tuple[tuple[str, str], tuple[str, str]]] | None = None,
    depth_limit: int | None = None,
) -> tuple[ExplorationSummary, int]:
    """Measure uninstrumented wall time first, then peak tracemalloc bytes cleanly."""
    # Warm-up eliminates first-import / cold code-object allocation artifacts.
    _ = explore_workflow(
        matched_wf,
        mode,
        depth_limit=depth_limit,
        timeout_s=30.0,
        measure_memory=False,
        certified_action_pairs=certified_action_pairs,
        auto_certify=False,
    )
    timed_run = explore_workflow(
        matched_wf,
        mode,
        depth_limit=depth_limit,
        timeout_s=30.0,
        measure_memory=False,
        certified_action_pairs=certified_action_pairs,
        auto_certify=False,
    )
    mem_run = explore_workflow(
        matched_wf,
        mode,
        depth_limit=depth_limit,
        timeout_s=30.0,
        measure_memory=True,
        certified_action_pairs=certified_action_pairs,
        auto_certify=False,
    )
    return timed_run, mem_run.peak_memory_bytes


def _build_m13_case_catalog() -> list[tuple[str, Any, Any]]:
    """Build all 4 held-out families (`H1`, `H2`, `H3a`, `H3b`) cleanly."""
    return [
        # H1: cloud_fleet_scaled
        ("H1", H1SequentialControlWorkflow(num_shards=3), MatchedH1SequentialControlWorkflow(num_shards=3)),
        ("H1", H1IndependentBatchWorkflow(num_shards=3, steps_per_shard=2), MatchedH1IndependentBatchWorkflow(num_shards=3, steps_per_shard=2)),
        ("H1", H1IndependentBatchWorkflow(num_shards=4, steps_per_shard=1), MatchedH1IndependentBatchWorkflow(num_shards=4, steps_per_shard=1)),
        ("H1", H1IndependentBatchWorkflow(num_shards=4, steps_per_shard=2, faulty_shard0=True), MatchedH1IndependentBatchWorkflow(num_shards=4, steps_per_shard=2, faulty_shard0=True)),
        ("H1", H1SharedAdvisorySetWorkflow(num_writers=3, include_reader=False, bug_on_partial_read=False), MatchedH1SharedAdvisorySetWorkflow(num_writers=3, include_reader=False, bug_on_partial_read=False)),
        ("H1", H1SharedAdvisorySetWorkflow(num_writers=3, include_reader=True, bug_on_partial_read=True), MatchedH1SharedAdvisorySetWorkflow(num_writers=3, include_reader=True, bug_on_partial_read=True)),
        ("H1", H1AllContendedWorkflow(num_writers=3), MatchedH1AllContendedWorkflow(num_writers=3)),
        ("H1", H1FleetReceiptWorkflow(rich_receipt=True, probe_only=False, required_refresh=True), MatchedH1FleetReceiptWorkflow(rich_receipt=True, probe_only=False, required_refresh=True)),
        # H2: handoff_approval
        ("H2", H2HandoffApprovalWorkflow(num_producers=2, revision_bound=False, include_retry=True), MatchedH2HandoffApprovalWorkflow(num_producers=2, revision_bound=False, include_retry=True)),
        ("H2", H2HandoffApprovalWorkflow(num_producers=2, revision_bound=True, include_retry=True), MatchedH2HandoffApprovalWorkflow(num_producers=2, revision_bound=True, include_retry=True)),
        ("H2", H2HandoffApprovalWorkflow(num_producers=3, revision_bound=False, include_retry=True), MatchedH2HandoffApprovalWorkflow(num_producers=3, revision_bound=False, include_retry=True)),
        ("H2", H2HandoffApprovalWorkflow(num_producers=3, revision_bound=True, include_retry=True), MatchedH2HandoffApprovalWorkflow(num_producers=3, revision_bound=True, include_retry=True)),
        # H3a: sieve_heldout_ops (adapted)
        ("H3a", H3aSieveOpsWorkflow(scenario="scaleup_scaledown", rich_receipt=False), MatchedH3aSieveOpsWorkflow(scenario="scaleup_scaledown", rich_receipt=False)),
        ("H3a", H3aSieveOpsWorkflow(scenario="scaleup_scaledown", rich_receipt=True), MatchedH3aSieveOpsWorkflow(scenario="scaleup_scaledown", rich_receipt=True)),
        ("H3a", H3aSieveOpsWorkflow(scenario="resize_pvc", rich_receipt=False), MatchedH3aSieveOpsWorkflow(scenario="resize_pvc", rich_receipt=False)),
        ("H3a", H3aSieveOpsWorkflow(scenario="resize_pvc", rich_receipt=True), MatchedH3aSieveOpsWorkflow(scenario="resize_pvc", rich_receipt=True)),
        # H3b: pasc_heldout_git (adapted)
        ("H3b", H3bPascGitWorkflow(repo_tag="ansible", num_writers=2, commit_bound_digest=False), MatchedH3bPascGitWorkflow(repo_tag="ansible", num_writers=2, commit_bound_digest=False)),
        ("H3b", H3bPascGitWorkflow(repo_tag="ansible", num_writers=2, commit_bound_digest=True), MatchedH3bPascGitWorkflow(repo_tag="ansible", num_writers=2, commit_bound_digest=True)),
        ("H3b", H3bPascGitWorkflow(repo_tag="qutebrowser", num_writers=3, commit_bound_digest=False), MatchedH3bPascGitWorkflow(repo_tag="qutebrowser", num_writers=3, commit_bound_digest=False)),
        ("H3b", H3bPascGitWorkflow(repo_tag="qutebrowser", num_writers=3, commit_bound_digest=True), MatchedH3bPascGitWorkflow(repo_tag="qutebrowser", num_writers=3, commit_bound_digest=True)),
    ]


def _evaluate_case(
    family: str,
    ref_wf: Any,
    matched_wf: Any,
    *,
    depth_limit: int | None = None,
) -> tuple[M13StatefulOracleRow, list[M13ModeMetrics]]:
    ref_res: EnumerationResult = enumerate_workflow(ref_wf, depth_limit=depth_limit)
    bfs_sigs, bfs_states, bfs_steps, bfs_ms = reachable_signatures(
        ref_wf, depth_limit=depth_limit
    )
    if bfs_sigs != ref_res.signatures:
        raise AssertionError(f"{ref_wf.name}: independent DFS and BFS signatures differ")
    suffix = f"@depth{depth_limit}" if depth_limit is not None else ""
    oracle_row = M13StatefulOracleRow(
        case_name=f"{matched_wf.name}{suffix}",
        family=family,
        distinct_state_depths=bfs_states,
        transitions=bfs_steps,
        elapsed_ms=bfs_ms,
        missing_signatures=len(ref_res.signatures - bfs_sigs),
        unexpected_signatures=len(bfs_sigs - ref_res.signatures),
    )

    # Workflow-grounded reachable-state swap certification (replaces toy Domain tables).
    wf_cert_pairs, _certs, wf_cert_ms = certify_workflow_all_pairs(
        matched_wf, depth_limit=depth_limit
    )

    exh_run, exh_mem = _measure_single_mode(
        matched_wf,
        ExplorerMode.EXHAUSTIVE,
        certified_action_pairs=wf_cert_pairs,
        depth_limit=depth_limit,
    )
    exh_ms = exh_run.elapsed_ms

    modes = (
        ExplorerMode.EXHAUSTIVE,
        ExplorerMode.COARSE_RW_DPOR,
        ExplorerMode.FIELD_RW_DPOR,
        ExplorerMode.CERTIFIED_OBSERVER_DPOR,
        ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC,
    )
    rows: list[M13ModeMetrics] = []
    for mode in modes:
        if mode == ExplorerMode.EXHAUSTIVE:
            run, peak_bytes = exh_run, exh_mem
        else:
            run, peak_bytes = _measure_single_mode(
                matched_wf,
                mode,
                certified_action_pairs=wf_cert_pairs,
                depth_limit=depth_limit,
            )

        cert_cost = wf_cert_ms if mode == ExplorerMode.CERTIFIED_OBSERVER_DPOR else 0.0
        cold_ms = run.elapsed_ms + run.audit_ms + cert_cost
        amort5_ms = run.elapsed_ms + run.audit_ms + (cert_cost / 5.0)
        missing = len(ref_res.signatures - run.signatures)
        unexpected = len(run.signatures - ref_res.signatures)
        if mode != ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC and not run.timed_out and (missing or unexpected):
            raise AssertionError(f"{matched_wf.name}: independent reference missing={ref_res.signatures - run.signatures}, unexpected={run.signatures - ref_res.signatures}")
        reduction = 1.0 - (run.schedules_explored / max(1, exh_run.schedules_explored))
        first_w_ms = min(run.first_witness_ms.values()) if run.first_witness_ms else None
        practical = (
            mode != ExplorerMode.EXHAUSTIVE
            and reduction >= 0.25
            and (run.elapsed_ms < exh_ms)
            and (amort5_ms < exh_ms)
        )
        rows.append(
            M13ModeMetrics(
                case_name=f"{matched_wf.name}{suffix}",
                family=family,
                mode=mode.value,
                schedules_explored=run.schedules_explored,
                unique_states_visited=run.unique_states_visited,
                backtracks=run.backtracks,
                tool_calls=run.tool_calls,
                elapsed_ms=run.elapsed_ms,
                audit_ms=run.audit_ms,
                cold_total_ms=cold_ms,
                amortized5_total_ms=amort5_ms,
                peak_memory_kb=peak_bytes / 1024.0,
                schedule_reduction=reduction,
                missing_signatures=missing,
                unexpected_signatures=unexpected,
                first_witness_ms=first_w_ms,
                timed_out=run.timed_out,
                explored_states_at_cutoff=run.explored_states_at_cutoff,
                meets_practical_threshold=practical,
            )
        )

    # Measure reachable-state dependency inference on the reference transitions.
    import time as _time

    t_inf0 = _time.perf_counter()
    inf_wf = InferredFootprintWorkflow(ref_wf)
    inf_setup_ms = (_time.perf_counter() - t_inf0) * 1000.0
    inf_cert_pairs, _inf_certs, inf_cert_ms = certify_workflow_all_pairs(
        ref_wf, depth_limit=depth_limit
    )
    for inf_label, inf_mode, extra_cold in (
        ("inferred_field_rw_dpor", ExplorerMode.FIELD_RW_DPOR, inf_setup_ms),
        ("inferred_certified_dpor", ExplorerMode.CERTIFIED_OBSERVER_DPOR, inf_setup_ms + inf_cert_ms),
    ):
        run, peak_bytes = _measure_single_mode(
            inf_wf,
            inf_mode,
            certified_action_pairs=inf_cert_pairs,
            depth_limit=depth_limit,
        )
        cold_ms = run.elapsed_ms + run.audit_ms + extra_cold
        amort5_ms = run.elapsed_ms + run.audit_ms + (extra_cold / 5.0)
        missing = len(ref_res.signatures - run.signatures)
        unexpected = len(run.signatures - ref_res.signatures)
        reduction = 1.0 - (run.schedules_explored / max(1, exh_run.schedules_explored))
        first_w_ms = min(run.first_witness_ms.values()) if run.first_witness_ms else None
        practical = reduction >= 0.25 and (run.elapsed_ms < exh_ms) and (amort5_ms < exh_ms)
        rows.append(
            M13ModeMetrics(
                case_name=f"{matched_wf.name}{suffix}",
                family=family,
                mode=inf_label,
                schedules_explored=run.schedules_explored,
                unique_states_visited=run.unique_states_visited,
                backtracks=run.backtracks,
                tool_calls=run.tool_calls,
                elapsed_ms=run.elapsed_ms,
                audit_ms=run.audit_ms,
                cold_total_ms=cold_ms,
                amortized5_total_ms=amort5_ms,
                peak_memory_kb=peak_bytes / 1024.0,
                schedule_reduction=reduction,
                missing_signatures=missing,
                unexpected_signatures=unexpected,
                first_witness_ms=first_w_ms,
                timed_out=run.timed_out,
                explored_states_at_cutoff=run.explored_states_at_cutoff,
                meets_practical_threshold=practical,
            )
        )

    return oracle_row, rows


def run_m13_scaling_suite(sieve_root: Path | None = None) -> M13SuiteReport:
    """Run the complete M13 confirmatory bounded-coverage and scaling suite."""
    cert_bundle = certify_heldout_swap_rules()
    sieve_cal = calibrate_sieve_heldout_ops(sieve_root) if (sieve_root and sieve_root.exists()) else None

    oracle_rows: list[M13StatefulOracleRow] = []
    all_rows: list[M13ModeMetrics] = []
    for family, ref_wf, matched_wf in _build_m13_case_catalog():
        o_row, m_rows = _evaluate_case(family, ref_wf, matched_wf)
        oracle_rows.append(o_row)
        all_rows.extend(m_rows)

    # Vary depth bound independently (`depth_limit=4` vs `8` on k4_s2 batch).
    depth_rows: list[M13ModeMetrics] = []
    for dl in (4, 8):
        o_row, d_rows = _evaluate_case(
            "H1",
            H1IndependentBatchWorkflow(num_shards=4, steps_per_shard=2, faulty_shard0=True, max_depth=10),
            MatchedH1IndependentBatchWorkflow(num_shards=4, steps_per_shard=2, faulty_shard0=True, max_depth=10),
            depth_limit=dl,
        )
        oracle_rows.append(o_row)
        depth_rows.extend(d_rows)

    # Tight timeout cutoff control (budgeted frontier discovery per `protocol.md` Section 5.3).
    timeout_run = explore_workflow(
        MatchedH1IndependentBatchWorkflow(num_shards=4, steps_per_shard=2, faulty_shard0=True),
        ExplorerMode.EXHAUSTIVE,
        timeout_s=0.00005,
        auto_certify=False,
    )
    timeout_ctrl = M13TimeoutControlResult(
        case_name="h1:independent_batch_k4_s2_faulty0",
        mode=ExplorerMode.EXHAUSTIVE.value,
        timed_out=timeout_run.timed_out,
        schedules_completed_before_cutoff=timeout_run.schedules_explored,
        explored_states_at_cutoff=timeout_run.explored_states_at_cutoff,
        elapsed_ms=timeout_run.elapsed_ms,
        note="Budgeted cutoff excludes interrupted run from 100%-coverage claims",
    )

    sound_missing = sum(
        r.missing_signatures
        for r in all_rows + depth_rows
        if r.mode != ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC.value
    ) + sum(o.missing_signatures for o in oracle_rows)
    sound_unexpected = sum(
        r.unexpected_signatures
        for r in all_rows + depth_rows
        if r.mode != ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC.value
    ) + sum(o.unexpected_signatures for o in oracle_rows)
    lossy_missed = tuple(
        sorted(
            {
                r.case_name
                for r in all_rows
                if r.mode == ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC.value and r.missing_signatures > 0
            }
        )
    )
    return M13SuiteReport(
        certification=cert_bundle,
        sieve_calibration=sieve_cal,
        oracle_results=tuple(oracle_rows),
        case_results=tuple(all_rows),
        depth_bound_results=tuple(depth_rows),
        timeout_control=timeout_ctrl,
        sound_missing_total=sound_missing,
        sound_unexpected_total=sound_unexpected,
        lossy_missed_cases=lossy_missed,
    )


# ---------------------------------------------------------------------------
# M14 Independent Paired Fork Tracing & B1 - T01 Schedule Reuse
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class M14PairedForkRow:
    family: str
    pair_label: str
    prefix_actions: tuple[str, ...]
    fork_pair: tuple[str, str]
    minimal_action_ab: tuple[str, Any]
    minimal_action_ba: tuple[str, Any]
    d_minimal: int
    minimal_viols_ab: int
    minimal_viols_ba: int
    rich_action_ab: tuple[str, Any]
    rich_action_ba: tuple[str, Any]
    d_rich: int
    rich_viols_ab: int
    rich_viols_ba: int
    delta_d: int
    mechanism_category: str


@dataclass(frozen=True)
class M14FamilyForkAudit:
    family: str
    minimal_name: str
    rich_name: str
    total_prefixes_scanned: int
    excluded_single_order: int
    excluded_not_mutual_or_barrier: int
    paired_co_enabled_forks: int


@dataclass(frozen=True)
class M14ReuseRow:
    family: str
    workflow_label: str
    b0_count: int
    b1_count: int
    newly_reachable_count: int
    old_dpor_schedules: int
    rep_default_actors: tuple[str, ...]
    rep_default_applicable: bool
    rep_default_recovered: int
    rep_default_missed: int
    rep_default_recall_ratio: str
    rep_default_trace: str
    rep_alt_actors: tuple[str, ...]
    rep_alt_applicable: bool
    rep_alt_recovered: int
    rep_alt_missed: int
    rep_alt_recall_ratio: str
    fresh_dpor_schedules: int
    fresh_dpor_missed: int
    random_matched_miss_rate_10seeds: float
    miss_explanation: str


@dataclass(frozen=True)
class M14ConfirmatoryReport:
    fork_audits: tuple[M14FamilyForkAudit, ...]
    paired_forks: tuple[M14PairedForkRow, ...]
    reuse_rows: tuple[M14ReuseRow, ...]
    zero_defect_control: M14ReuseRow
    inapplicable_control_status: str


def _audit_m06_forks(family: str, min_wf: Any, rich_wf: Any) -> M14FamilyForkAudit:
    """Count legal vs excluded fork points strictly from M06 exhaustive enumeration."""
    res = enumerate_workflow(min_wf)
    seen_prefixes: set[tuple[str, ...]] = set()
    prefixes: list[tuple[str, ...]] = [()]
    seen_prefixes.add(())
    for sched in res.schedules:
        cur: list[str] = []
        for st in sched.steps:
            cur.append(st.action)
            tup = tuple(cur)
            if tup not in seen_prefixes:
                seen_prefixes.add(tup)
                prefixes.append(tup)

    single_order = 0
    not_mutual = 0
    paired = 0
    for pref in prefixes:
        state = min_wf.initial_state()
        for act in pref:
            found = [(a, ac) for a, ac in min_wf.enabled_actions(state) if ac == act]
            state, _obs, _v = min_wf.step(state, found[0][0], act)
        enabled = min_wf.enabled_actions(state)
        if len(enabled) == 0:
            continue
        if len(enabled) == 1:
            single_order += 1
            continue
        for i in range(len(enabled)):
            for j in range(i + 1, len(enabled)):
                (a1, act1), (a2, act2) = enabled[i], enabled[j]
                if a1 == a2:
                    continue
                s_a, _, _ = min_wf.step(state, a1, act1)
                s_b, _, _ = min_wf.step(state, a2, act2)
                if (a2, act2) not in min_wf.enabled_actions(s_a) or (a1, act1) not in min_wf.enabled_actions(s_b):
                    not_mutual += 1
                else:
                    paired += 1

    return M14FamilyForkAudit(
        family=family,
        minimal_name=min_wf.name,
        rich_name=rich_wf.name,
        total_prefixes_scanned=len(prefixes),
        excluded_single_order=single_order,
        excluded_not_mutual_or_barrier=not_mutual,
        paired_co_enabled_forks=paired,
    )


def _run_two_arm_to_decision(
    wf: Any,
    first: tuple[str, str],
    second: tuple[str, str],
    target_decision_actions: set[str],
    *,
    prefix: tuple[str, ...] = (),
) -> tuple[tuple[str, Any], int]:
    """Execute one concrete arm deterministically from identical pre-fork state."""
    state = wf.initial_state()
    viols: list[Any] = []
    for p_act in prefix:
        match = [(a, ac) for a, ac in wf.enabled_actions(state) if ac == p_act]
        state, _obs, new_v = wf.step(state, match[0][0], p_act)
        viols.extend(new_v)

    chosen_obs: Any = None
    for actor, action in (first, second):
        state, obs, new_v = wf.step(state, actor, action)
        viols.extend(new_v)
        if action in target_decision_actions:
            chosen_obs = obs

    # Advance deterministically to target decision (e.g. controller/consumer/health/reviewer).
    for _ in range(12):
        en = wf.enabled_actions(state)
        if not en:
            break
        targets = [(a, ac) for a, ac in en if ac in target_decision_actions]
        actor, action = targets[0] if targets else en[0]
        state, obs, new_v = wf.step(state, actor, action)
        viols.extend(new_v)
        if action in target_decision_actions:
            chosen_obs = obs
            # Keep stepping if later invariant triggers on retry (e.g. P1_retry_handoff).
            if any(ac == "P1_retry_handoff" for _, ac in wf.enabled_actions(state)):
                continue
            break

    raw_dec = None
    if isinstance(chosen_obs, dict):
        if "decision" in chosen_obs:
            raw_dec = str(chosen_obs["decision"])
        elif "action" in chosen_obs:
            act_name = str(chosen_obs["action"])
            if act_name == "release_once":
                raw_dec = f"release_once:{chosen_obs.get('rev', '')}"
            elif act_name == "request_validation":
                raw_dec = f"request_validation:{chosen_obs.get('target', '')}"
            elif act_name == "duplicate_release":
                raw_dec = f"duplicate_release:{chosen_obs.get('count', '')}"
            else:
                raw_dec = act_name
    return normalize_meaningful_action(raw_dec), len(set(viols))


def _evaluate_paired_fork(
    *,
    family: str,
    pair_label: str,
    min_wf: Any,
    rich_wf: Any,
    arm_a: tuple[str, str],
    arm_b: tuple[str, str],
    decision_actions: set[str],
    category_hint: str,
    prefix: tuple[str, ...] = (),
) -> M14PairedForkRow:
    min_ab_act, min_ab_v = _run_two_arm_to_decision(
        min_wf, arm_a, arm_b, decision_actions, prefix=prefix
    )
    min_ba_act, min_ba_v = _run_two_arm_to_decision(
        min_wf, arm_b, arm_a, decision_actions, prefix=prefix
    )
    rich_ab_act, rich_ab_v = _run_two_arm_to_decision(
        rich_wf, arm_a, arm_b, decision_actions, prefix=prefix
    )
    rich_ba_act, rich_ba_v = _run_two_arm_to_decision(
        rich_wf, arm_b, arm_a, decision_actions, prefix=prefix
    )
    d_min = 0 if min_ab_act == min_ba_act else 1
    d_rich = 0 if rich_ab_act == rich_ba_act else 1
    return M14PairedForkRow(
        family=family,
        pair_label=pair_label,
        prefix_actions=prefix,
        fork_pair=(arm_a[1], arm_b[1]),
        minimal_action_ab=min_ab_act,
        minimal_action_ba=min_ba_act,
        d_minimal=d_min,
        minimal_viols_ab=min_ab_v,
        minimal_viols_ba=min_ba_v,
        rich_action_ab=rich_ab_act,
        rich_action_ba=rich_ba_act,
        d_rich=d_rich,
        rich_viols_ab=rich_ab_v,
        rich_viols_ba=rich_ba_v,
        delta_d=d_rich - d_min,
        mechanism_category=category_hint,
    )


def _replay_actor_recipe(matched_wf: Any, actor_order: tuple[str, ...]) -> tuple[frozenset[Any], bool, str]:
    state = matched_wf.initial_state()
    viols: set[Any] = set()
    actions: list[str] = []
    for actor in actor_order:
        choices = [act for a, act in matched_wf.enabled_actions(state) if a == actor]
        if not choices:
            return frozenset(viols), False, "inapplicable_recipe"
        act = choices[0]
        actions.append(act)
        state, _obs, new_v, _fp = matched_wf.step_with_footprint(state, actor, act)
        viols.update(new_v)
    return frozenset(viols), True, " -> ".join(actions)


def _format_recall_ratio(recovered: int, b1_count: int) -> str:
    if b1_count == 0:
        return "N/A"
    return f"{recovered}/{b1_count}"


def _evaluate_reuse_pair(
    *,
    family: str,
    label: str,
    old_ref: Any,
    new_ref: Any,
    old_matched: Any,
    new_matched: Any,
    rep_default_actors: tuple[str, ...],
    rep_alt_actors: tuple[str, ...],
    miss_explanation: str,
) -> M14ReuseRow:
    # Build independent old & new exhaustive ground truth (`protocol.md` Section 2).
    b0_sigs = enumerate_workflow(old_ref).signatures
    b1_enum = enumerate_workflow(new_ref)
    b1_sigs = b1_enum.signatures

    # Generate old reduced suite size before touching B1, plus fresh new-version DPOR
    # with swap certification grounded directly in each workflow's own reachable states.
    old_dpor = explore_workflow(old_matched, ExplorerMode.CERTIFIED_OBSERVER_DPOR)
    fresh_new_dpor = explore_workflow(new_matched, ExplorerMode.CERTIFIED_OBSERVER_DPOR)

    def_sigs, def_app, def_trace = _replay_actor_recipe(new_matched, rep_default_actors)
    alt_sigs, alt_app, _alt_trace = _replay_actor_recipe(new_matched, rep_alt_actors)

    # Equal-size random sampling on B1 exhaustive schedules (`k = old_dpor.schedules_explored`) over seeds 0..9.
    b1_actor_schedules = [
        tuple(step.actor for step in sched.steps) for sched in b1_enum.schedules
    ]
    sample_k = min(len(b1_actor_schedules), max(1, old_dpor.schedules_explored))
    rng_misses = 0
    for seed in range(10):
        rng = random.Random(seed)
        sampled_sigs: set[Any] = set()
        for chosen_actors in rng.sample(b1_actor_schedules, k=sample_k):
            rsigs, _, _ = _replay_actor_recipe(new_matched, chosen_actors)
            sampled_sigs.update(rsigs)
        if b1_sigs - sampled_sigs:
            rng_misses += 1

    b1_cnt = len(b1_sigs)
    return M14ReuseRow(
        family=family,
        workflow_label=label,
        b0_count=len(b0_sigs),
        b1_count=b1_cnt,
        newly_reachable_count=len(b1_sigs - b0_sigs),
        old_dpor_schedules=old_dpor.schedules_explored,
        rep_default_actors=rep_default_actors,
        rep_default_applicable=def_app,
        rep_default_recovered=len(def_sigs),
        rep_default_missed=len(b1_sigs - def_sigs),
        rep_default_recall_ratio=_format_recall_ratio(len(def_sigs), b1_cnt),
        rep_default_trace=def_trace,
        rep_alt_actors=rep_alt_actors,
        rep_alt_applicable=alt_app,
        rep_alt_recovered=len(alt_sigs),
        rep_alt_missed=len(b1_sigs - alt_sigs),
        rep_alt_recall_ratio=_format_recall_ratio(len(alt_sigs), b1_cnt),
        fresh_dpor_schedules=fresh_new_dpor.schedules_explored,
        fresh_dpor_missed=len(b1_sigs - fresh_new_dpor.signatures),
        random_matched_miss_rate_10seeds=rng_misses / 10.0,
        miss_explanation=miss_explanation,
    )


def run_m14_confirmatory() -> M14ConfirmatoryReport:
    """Run M14 paired field-effect audit, divergence tracing, and B1 - T01 across H1–H3."""

    fork_audits = (
        _audit_m06_forks(
            "H1",
            H1FleetReceiptWorkflow(rich_receipt=False, probe_only=True),
            H1FleetReceiptWorkflow(rich_receipt=True, probe_only=True),
        ),
        _audit_m06_forks(
            "H2",
            H2HandoffApprovalWorkflow(num_producers=2, revision_bound=False, include_retry=True),
            H2HandoffApprovalWorkflow(num_producers=2, revision_bound=True, include_retry=True),
        ),
        _audit_m06_forks(
            "H3a",
            H3aSieveOpsWorkflow(scenario="resize_pvc", rich_receipt=False),
            H3aSieveOpsWorkflow(scenario="resize_pvc", rich_receipt=True),
        ),
        _audit_m06_forks(
            "H3b",
            H3bPascGitWorkflow(repo_tag="ansible", num_writers=2, commit_bound_digest=False),
            H3bPascGitWorkflow(repo_tag="ansible", num_writers=2, commit_bound_digest=True),
        ),
    )

    paired_forks = (
        # H1: changed action with unchanged safe outcome (D: 0 -> 1, 0 bugs).
        _evaluate_paired_fork(
            family="H1",
            pair_label="h1:fleet_probe_E1_vs_E2",
            min_wf=H1FleetReceiptWorkflow(rich_receipt=False, probe_only=True),
            rich_wf=H1FleetReceiptWorkflow(rich_receipt=True, probe_only=True),
            arm_a=("pool_drain", "E1_drain_west_b"),
            arm_b=("pool_scale", "E2_stage_east_d"),
            decision_actions={"M_decide_fleet"},
            category_hint="changed_action_same_safe_outcome",
        ),
        # H1 required-review control: quiet minimal omits degraded west-a (viol!), rich fixes cleanly.
        _evaluate_paired_fork(
            family="H1",
            pair_label="h1:fleet_required_failover_control",
            min_wf=H1FleetReceiptWorkflow(rich_receipt=False, probe_only=False, required_refresh=True),
            rich_wf=H1FleetReceiptWorkflow(rich_receipt=True, probe_only=False, required_refresh=True),
            arm_a=("pool_drain", "E1_drain_west_b"),
            arm_b=("pool_scale", "E2_stage_east_d"),
            decision_actions={"M_decide_fleet"},
            category_hint="required_review_quiet_interface_suppresses_failover",
        ),
        # H2: ambient_latest has unchanged release action (`D=0`) yet violates in `V -> P2`;
        # revision_bound flips action (`request_validation` vs `release_once`, `D=1`) & saves safety.
        _evaluate_paired_fork(
            family="H2",
            pair_label="h2:handoff_P2_vs_V",
            min_wf=H2HandoffApprovalWorkflow(num_producers=2, revision_bound=False, include_retry=False),
            rich_wf=H2HandoffApprovalWorkflow(num_producers=2, revision_bound=True, include_retry=False),
            arm_a=("producer_2", "P2_push_r2"),
            arm_b=("approver", "V_approve_artifact"),
            decision_actions={"C_consume_receipt"},
            category_hint="ambient_unchanged_action_with_later_violation_vs_rev_bound",
        ),
        # H3a resize-pvc: status_only emits identical ready=True (`D=0`, violates when H runs early),
        # gen_cap_bound compares `(gen, pvc)` (`D=1`, prevents premature publish).
        _evaluate_paired_fork(
            family="H3a",
            pair_label="h3a:resize_pvc_V_expand_vs_H_poll",
            min_wf=H3aSieveOpsWorkflow(scenario="resize_pvc", rich_receipt=False),
            rich_wf=H3aSieveOpsWorkflow(scenario="resize_pvc", rich_receipt=True),
            arm_a=("storage", "V_expand_pvc"),
            arm_b=("health_monitor", "H_poll_health"),
            decision_actions={"H_decide_reconcile"},
            category_hint="changed_action_prevents_pre_resize_publish",
            prefix=("S_update_sts_spec",),
        ),
        # H3b PASC ansible: ambient_l3 omits commit SHA (`D=0`, silently approves stale patch in T -> E1),
        # commit_bound flips (`approve` vs `request_validation`, `D=1`, prevents stale merge).
        _evaluate_paired_fork(
            family="H3b",
            pair_label="h3b:ansible_E1_commit_vs_T_pytest",
            min_wf=H3bPascGitWorkflow(repo_tag="ansible", num_writers=2, commit_bound_digest=False),
            rich_wf=H3bPascGitWorkflow(repo_tag="ansible", num_writers=2, commit_bound_digest=True),
            arm_a=("agent_1", "E1_lock_commit_config"),
            arm_b=("tester", "T_run_l3_pytest"),
            decision_actions={"R_review_patch"},
            category_hint="ambient_l3_unchanged_approve_hides_stale_merge_vs_commit_bound",
            prefix=("E0_lock_commit_module",),
        ),
    )

    reuse_rows = (
        _evaluate_reuse_pair(
            family="H1",
            label="h1:fleet_route_reuse",
            old_ref=H1FleetReceiptWorkflow(rich_receipt=False, reuse_mode=True),
            new_ref=H1FleetReceiptWorkflow(rich_receipt=True, reuse_mode=True),
            old_matched=MatchedH1FleetReceiptWorkflow(rich_receipt=False, reuse_mode=True),
            new_matched=MatchedH1FleetReceiptWorkflow(rich_receipt=True, reuse_mode=True),
            rep_default_actors=("pool_drain", "pool_scale", "planner"),
            rep_alt_actors=("pool_scale", "pool_drain", "planner"),
            miss_explanation="E1->E2 lets E2 observe west_b_ready=False, hiding E2->E1 stale-snapshot publish",
        ),
        _evaluate_reuse_pair(
            family="H2",
            label="h2:handoff_revision_reuse",
            old_ref=H2HandoffApprovalWorkflow(revision_bound=False, reuse_mode=True),
            new_ref=H2HandoffApprovalWorkflow(revision_bound=True, reuse_mode=True),
            old_matched=MatchedH2HandoffApprovalWorkflow(revision_bound=False, reuse_mode=True),
            new_matched=MatchedH2HandoffApprovalWorkflow(revision_bound=True, reuse_mode=True),
            rep_default_actors=("approver", "producer_2", "consumer"),
            rep_alt_actors=("producer_2", "approver", "consumer"),
            miss_explanation="Alt P2->V->C sets V head_at_check=r2 and revalidates, missing V->P2->C stale release",
        ),
        _evaluate_reuse_pair(
            family="H3a",
            label="h3a:sieve_generation_reuse",
            old_ref=H3aSieveOpsWorkflow(scenario="scaleup_scaledown", rich_receipt=False, reuse_mode=True),
            new_ref=H3aSieveOpsWorkflow(scenario="scaleup_scaledown", rich_receipt=True, reuse_mode=True),
            old_matched=MatchedH3aSieveOpsWorkflow(scenario="scaleup_scaledown", rich_receipt=False, reuse_mode=True),
            new_matched=MatchedH3aSieveOpsWorkflow(scenario="scaleup_scaledown", rich_receipt=True, reuse_mode=True),
            rep_default_actors=("scaler", "storage", "health_monitor"),
            rep_alt_actors=("storage", "scaler", "health_monitor"),
            miss_explanation="Default S->V->H observes bumped gen_2 cleanly, missing V->S->H stale-gen_1 publish",
        ),
        _evaluate_reuse_pair(
            family="H3b",
            label="h3b:pasc_commit_bound_reuse",
            old_ref=H3bPascGitWorkflow(repo_tag="ansible", num_writers=2, commit_bound_digest=False, reuse_mode=True),
            new_ref=H3bPascGitWorkflow(repo_tag="ansible", num_writers=2, commit_bound_digest=True, reuse_mode=True),
            old_matched=MatchedH3bPascGitWorkflow(repo_tag="ansible", num_writers=2, commit_bound_digest=False, reuse_mode=True),
            new_matched=MatchedH3bPascGitWorkflow(repo_tag="ansible", num_writers=2, commit_bound_digest=True, reuse_mode=True),
            rep_default_actors=("agent_0", "agent_1", "reviewer"),
            rep_alt_actors=("agent_1", "agent_0", "reviewer"),
            miss_explanation="Default E0->T->R tests committed m0 cleanly, missing T->E0->R stale c0 approval",
        ),
    )

    # Predeclared zero-defect control (`|B0| = |B1| = 0` -> recall ratio must be "N/A").
    zero_defect_ctrl = _evaluate_reuse_pair(
        family="H2",
        label="h2:zero_defect_control",
        old_ref=H2HandoffApprovalWorkflow(num_producers=2, revision_bound=True, include_retry=True),
        new_ref=H2HandoffApprovalWorkflow(num_producers=2, revision_bound=True, include_retry=True),
        old_matched=MatchedH2HandoffApprovalWorkflow(num_producers=2, revision_bound=True, include_retry=True),
        new_matched=MatchedH2HandoffApprovalWorkflow(num_producers=2, revision_bound=True, include_retry=True),
        rep_default_actors=("producer_2", "approver", "consumer", "producer_1"),
        rep_alt_actors=("approver", "producer_2", "consumer", "producer_1"),
        miss_explanation="Zero-defect pair (B0=B1=empty): ratio reported as N/A per protocol Section 6.1",
    )

    # Inapplicable recipe control (`protocol.md` Section 5.1): replay probe-only actor sequence onto removed step.
    _s, app_ctrl, status_ctrl = _replay_actor_recipe(
        MatchedH1FleetReceiptWorkflow(rich_receipt=True, reuse_mode=True),
        ("controller", "pool_drain", "pool_scale"),
    )
    assert not app_ctrl

    return M14ConfirmatoryReport(
        fork_audits=tuple(fork_audits),
        paired_forks=paired_forks,
        reuse_rows=reuse_rows,
        zero_defect_control=zero_defect_ctrl,
        inapplicable_control_status=status_ctrl,
    )

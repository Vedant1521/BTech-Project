"""M13 & M14 historical development families (`H1`, `H2`, `H3a`, `H3b`).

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
from typing import Any, Callable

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

from workflow_specs.intervention import canonicalize_tool_call, evaluate_staged_reuse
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
    """Canonicalize decision actions via shared schema-driven canonicalizer."""
    return canonicalize_tool_call(raw_action).semantic_id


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
        ExplorerMode.ALBERT_ODPOR_CS_OB,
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

    # A completed control is a valid observation at the real cutoff.
    timeout_run = explore_workflow(
        MatchedH1IndependentBatchWorkflow(num_shards=4, steps_per_shard=2, faulty_shard0=True),
        ExplorerMode.EXHAUSTIVE,
        timeout_s=30.0,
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
    minimal_outcome_diverged: bool
    rich_outcome_diverged: bool


@dataclass(frozen=True)
class M14FamilyForkAudit:
    family: str
    minimal_name: str
    rich_name: str
    total_prefixes_scanned: int
    excluded_single_order: int
    excluded_not_mutual_or_barrier: int
    paired_co_enabled_forks: int
    one_version_only_edges: int
    equal_post_effect_state_forks: int = 0
    changed_recipient_input_forks_min: int = 0
    changed_recipient_input_forks_rich: int = 0
    changed_action_forks_min: int = 0
    changed_action_forks_rich: int = 0
    changed_outcome_forks_min: int = 0
    changed_outcome_forks_rich: int = 0
    cross_tab_min: tuple[tuple[str, int], ...] = ()
    cross_tab_rich: tuple[tuple[str, int], ...] = ()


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
    random_matched_miss_rate_64seeds: float
    miss_explanation: str
    priority_sweeps: tuple
    adaptive_reuse_outcomes: tuple
    fresh_dpor_elapsed_ms: float = 0.0
    fresh_dpor_tool_calls: int = 0
    best_missed: int = 0
    worst_missed: int = 0

    @property
    def random_matched_miss_rate_10seeds(self) -> float:
        return self.random_matched_miss_rate_64seeds


@dataclass(frozen=True)
class M14ConfirmatoryReport:
    fork_audits: tuple[M14FamilyForkAudit, ...]
    paired_forks: tuple[M14PairedForkRow, ...]
    reuse_rows: tuple[M14ReuseRow, ...]
    zero_defect_control: M14ReuseRow
    inapplicable_control_status: str
    staged_reuse_patterns: tuple[dict[str, Any], ...] = ()


def common_forks(family, minimal, rich, decisions):
    """Census over shared actor/action histories; retain both legal orders in both versions."""
    from itertools import combinations
    from workflow_specs.intervention import cross_tabulate_fork

    bound = min(minimal.max_depth, rich.max_depth)
    stack = [((), minimal.initial_state(), rich.initial_state())]
    scanned = single = excluded = unmatched = 0
    eq_state = obs_diff_min = obs_diff_rich = act_diff_min = act_diff_rich = out_diff_min = out_diff_rich = 0
    ct_min = {
        "same_action_same_outcome": 0,
        "same_action_diff_outcome": 0,
        "diff_action_same_outcome": 0,
        "diff_action_diff_outcome": 0,
    }
    ct_rich = dict(ct_min)
    rows = []
    while stack:
        prefix, left, right = stack.pop()
        scanned += 1
        if len(prefix) >= bound:
            continue
        lset, rset = set(minimal.enabled_actions(left)), set(rich.enabled_actions(right))
        common = sorted(lset & rset)
        unmatched += len(lset ^ rset)
        single += int(len(common) == 1)
        children = {}
        child_obs = {}
        for action in common:
            m_next, m_obs, _ = minimal.step(left, *action)
            r_next, r_obs, _ = rich.step(right, *action)
            children[action] = (m_next, r_next)
            child_obs[action] = (m_obs, r_obs)
            stack.append((prefix + (action,), m_next, r_next))
        for a, b in combinations(common, 2):
            if a[0] == b[0] or len(prefix) + 2 > bound or any(
                second not in wf.enabled_actions(children[first][idx])
                for first, second in ((a,b),(b,a))
                for idx, wf in enumerate((minimal, rich))
            ):
                excluded += 1
                continue
            m_ab_st, m_ab_obs, _ = minimal.step(children[a][0], *b)
            m_ba_st, m_ba_obs, _ = minimal.step(children[b][0], *a)
            r_ab_st, r_ab_obs, _ = rich.step(children[a][1], *b)
            r_ba_st, r_ba_obs, _ = rich.step(children[b][1], *a)
            if minimal.summarize(m_ab_st) == minimal.summarize(m_ba_st):
                eq_state += 1
            if (child_obs[a][0], m_ab_obs) != (child_obs[b][0], m_ba_obs):
                obs_diff_min += 1
            if (child_obs[a][1], r_ab_obs) != (child_obs[b][1], r_ba_obs):
                obs_diff_rich += 1

            row = _evaluate_paired_fork(family=family, pair_label=minimal.name,
                min_wf=minimal, rich_wf=rich, arm_a=a, arm_b=b, decision_actions=decisions,
                category_hint="common-prefix census", prefix=prefix)
            act_diff_min += row.d_minimal
            act_diff_rich += row.d_rich
            out_diff_min += int(row.minimal_outcome_diverged)
            out_diff_rich += int(row.rich_outcome_diverged)
            ct_min[cross_tabulate_fork(row.d_minimal, int(row.minimal_outcome_diverged))] += 1
            ct_rich[cross_tabulate_fork(row.d_rich, int(row.rich_outcome_diverged))] += 1
            rows.append(row)
    audit = M14FamilyForkAudit(
        family,
        minimal.name,
        rich.name,
        scanned,
        single,
        excluded,
        len(rows),
        unmatched,
        equal_post_effect_state_forks=eq_state,
        changed_recipient_input_forks_min=obs_diff_min,
        changed_recipient_input_forks_rich=obs_diff_rich,
        changed_action_forks_min=act_diff_min,
        changed_action_forks_rich=act_diff_rich,
        changed_outcome_forks_min=out_diff_min,
        changed_outcome_forks_rich=out_diff_rich,
        cross_tab_min=tuple(sorted(ct_min.items())),
        cross_tab_rich=tuple(sorted(ct_rich.items())),
    )
    return audit, rows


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
        state, _obs, new_v = wf.step(state, *p_act)
        viols.extend(new_v)

    chosen_obs: Any = None
    for actor, action in (first, second):
        state, obs, new_v = wf.step(state, actor, action)
        viols.extend(new_v)
        if action in target_decision_actions and chosen_obs is None:
            chosen_obs = obs

    # Advance deterministically to target decision (e.g. controller/consumer/health/reviewer).
    for _ in range(max(0, wf.max_depth - len(prefix) - 2)):
        en = wf.enabled_actions(state)
        if not en:
            break
        targets = [(a, ac) for a, ac in en if ac in target_decision_actions]
        actor, action = targets[0] if targets else en[0]
        state, obs, new_v = wf.step(state, actor, action)
        viols.extend(new_v)
        if action in target_decision_actions and chosen_obs is None:
            chosen_obs = obs
            # Suffix tie-breaking is identical for both arms.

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
    return normalize_meaningful_action(raw_dec), frozenset(viols)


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
        minimal_viols_ab=len(min_ab_v),
        minimal_viols_ba=len(min_ba_v),
        rich_action_ab=rich_ab_act,
        rich_action_ba=rich_ba_act,
        d_rich=d_rich,
        rich_viols_ab=len(rich_ab_v),
        rich_viols_ba=len(rich_ba_v),
        delta_d=d_rich - d_min,
        mechanism_category=category_hint,
        minimal_outcome_diverged=min_ab_v != min_ba_v,
        rich_outcome_diverged=rich_ab_v != rich_ba_v,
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
) -> M14ReuseRow:
    # Build independent old & new exhaustive ground truth (`protocol.md` Section 2).
    b0_sigs = enumerate_workflow(old_ref).signatures
    b1_enum = enumerate_workflow(new_ref)
    b1_sigs = b1_enum.signatures

    # Generate old reduced suite size before touching B1, plus fresh new-version DPOR
    # with swap certification grounded directly in each workflow's own reachable states.
    from itertools import permutations
    from collections import Counter
    mode = ExplorerMode.CERTIFIED_OBSERVER_DPOR
    native_old = enumerate_workflow(old_ref)
    actors = sorted({step.actor for schedule in native_old.schedules for step in schedule.steps})
    sweeps = []
    def replay(wf, recipe):
        state, failures, trace = wf.initial_state(), set(), []
        for actor, old_action in recipe:
            options = [ac for a, ac in wf.enabled_actions(state) if a == actor]
            if old_action in options:
                action = old_action
            elif len(options) == 1:
                action = options[0]
            else:
                return failures, trace, False
            state, _, new, _ = wf.step_with_footprint(state, actor, action)
            failures.update(new)
            trace.append((actor, action))
        return failures, trace, not wf.enabled_actions(state) or len(trace) >= wf.max_depth

    for priority in permutations(actors):
        old = explore_workflow(old_matched, mode, actor_priority=priority, record_recipes=True)
        if old.signatures != b0_sigs:
            raise ValueError("Old representative lost an exhaustive signature")
        covered, categories = set(), Counter()
        for recipe in old.recipes:
            failures, trace, complete = replay(new_matched, recipe)
            if not complete:
                category = "inapplicable_recipe"
            else:
                covered.update(failures)
                shifted = tuple(trace) != recipe
                if shifted:
                    category = "new_branch_exposure" if failures else "harmless_decision_shift"
                else:
                    category = "same_action_violation" if failures else "unchanged_safe"
            categories[category] += 1
        sweeps.append((priority, old.schedules_explored, frozenset(covered), dict(categories)))
    fresh_new_dpor = explore_workflow(new_matched, mode)
    if fresh_new_dpor.signatures != b1_sigs:
        raise ValueError("Fresh suite lost an exhaustive signature")
    rep_default_actors, sample_k, def_sigs, default_counts = sweeps[0]
    rep_alt_actors, _, alt_sigs, alt_counts = sweeps[-1]
    def_app = default_counts.get("inapplicable_recipe", 0) == 0
    alt_app = alt_counts.get("inapplicable_recipe", 0) == 0
    def_trace = repr(default_counts)
    rng_misses = 0
    # Online draws with replacement; every enabled action is equiprobable at each step.
    for seed in range(64):
        rng = random.Random(seed)
        covered = set()
        for _ in range(sample_k):
            state = new_matched.initial_state()
            for _ in range(new_matched.max_depth):
                enabled = sorted(new_matched.enabled_actions(state))
                if not enabled:
                    break
                state, _, failures, _ = new_matched.step_with_footprint(state, *rng.choice(enabled))
                covered.update(failures)
        rng_misses += bool(b1_sigs - covered)

    from .reuse import all_priority_outcomes
    categories, outcomes = all_priority_outcomes(old_matched, new_matched)
    adaptive = tuple(sorted((len(recovered), len(b1_sigs - recovered), tuple(zip(categories,counts)))
                            for recovered,counts in outcomes))
    if not all(any(h==len(recovered) and dict(counts)=={k:stats.get(k,0) for k in categories}
                   for h,_,counts in adaptive) for _,_,recovered,stats in sweeps):
        raise AssertionError("Adaptive tie envelope omitted a measured static priority")
    b1_cnt = len(b1_sigs)
    sweep_misses = [len(b1_sigs - r_sigs) for _, _, r_sigs, _ in sweeps]
    return M14ReuseRow(
        family=family,
        workflow_label=label,
        b0_count=len(b0_sigs),
        b1_count=b1_cnt,
        newly_reachable_count=len({(v.invariant,v.role,v.detail) for v in b1_sigs} -
                                  {(v.invariant,v.role,v.detail) for v in b0_sigs}),
        old_dpor_schedules=sample_k,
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
        random_matched_miss_rate_64seeds=rng_misses / 64.0,
        miss_explanation="All static actor priorities; online control samples uniform enabled choices (64 seeds)",
        priority_sweeps=tuple(sweeps), adaptive_reuse_outcomes=adaptive,
        fresh_dpor_elapsed_ms=fresh_new_dpor.elapsed_ms,
        fresh_dpor_tool_calls=fresh_new_dpor.tool_calls,
        best_missed=min(sweep_misses) if sweep_misses else 0,
        worst_missed=max(sweep_misses) if sweep_misses else 0,
    )


def run_m14_confirmatory() -> M14ConfirmatoryReport:
    """Run M14 paired field-effect audit, divergence tracing, and B1 - T01 across H1–H3."""

    cases = (
        ("H1", H1FleetReceiptWorkflow(rich_receipt=False, probe_only=True),
         H1FleetReceiptWorkflow(rich_receipt=True, probe_only=True), {"M_decide_fleet"}),
        ("H1", H1FleetReceiptWorkflow(rich_receipt=False, required_refresh=True),
         H1FleetReceiptWorkflow(rich_receipt=True, required_refresh=True), {"M_decide_fleet"}),
        ("H2", H2HandoffApprovalWorkflow(num_producers=2, revision_bound=False, include_retry=True),
         H2HandoffApprovalWorkflow(num_producers=2, revision_bound=True, include_retry=True), {"C_consume_receipt"}),
        ("H3a", H3aSieveOpsWorkflow(scenario="resize_pvc", rich_receipt=False),
         H3aSieveOpsWorkflow(scenario="resize_pvc", rich_receipt=True), {"H_decide_reconcile"}),
        ("H3b", H3bPascGitWorkflow(repo_tag="ansible", num_writers=2, commit_bound_digest=False),
         H3bPascGitWorkflow(repo_tag="ansible", num_writers=2, commit_bound_digest=True), {"R_review_patch"}),
    )
    fork_audits, paired_forks = [], []
    for family, minimal, rich, decisions in cases:
        audit, rows = common_forks(family, minimal, rich, decisions)
        fork_audits.append(audit)
        paired_forks.extend(rows)

    reuse_rows = (
        _evaluate_reuse_pair(
            family="H1",
            label="h1:fleet_route_reuse",
            old_ref=H1FleetReceiptWorkflow(rich_receipt=False, reuse_mode=False),
            new_ref=H1FleetReceiptWorkflow(rich_receipt=True, reuse_mode=False),
            old_matched=MatchedH1FleetReceiptWorkflow(rich_receipt=False, reuse_mode=False),
            new_matched=MatchedH1FleetReceiptWorkflow(rich_receipt=True, reuse_mode=False),
        ),
        _evaluate_reuse_pair(
            family="H2",
            label="h2:handoff_revision_reuse",
            old_ref=H2HandoffApprovalWorkflow(revision_bound=False, reuse_mode=False),
            new_ref=H2HandoffApprovalWorkflow(revision_bound=True, reuse_mode=False),
            old_matched=MatchedH2HandoffApprovalWorkflow(revision_bound=False, reuse_mode=False),
            new_matched=MatchedH2HandoffApprovalWorkflow(revision_bound=True, reuse_mode=False),
        ),
        _evaluate_reuse_pair(
            family="H3a",
            label="h3a:sieve_generation_reuse",
            old_ref=H3aSieveOpsWorkflow(scenario="scaleup_scaledown", rich_receipt=False, reuse_mode=False),
            new_ref=H3aSieveOpsWorkflow(scenario="scaleup_scaledown", rich_receipt=True, reuse_mode=False),
            old_matched=MatchedH3aSieveOpsWorkflow(scenario="scaleup_scaledown", rich_receipt=False, reuse_mode=False),
            new_matched=MatchedH3aSieveOpsWorkflow(scenario="scaleup_scaledown", rich_receipt=True, reuse_mode=False),
        ),
        _evaluate_reuse_pair(
            family="H3b",
            label="h3b:pasc_commit_bound_reuse",
            old_ref=H3bPascGitWorkflow(repo_tag="ansible", num_writers=2, commit_bound_digest=False, reuse_mode=False),
            new_ref=H3bPascGitWorkflow(repo_tag="ansible", num_writers=2, commit_bound_digest=True, reuse_mode=False),
            old_matched=MatchedH3bPascGitWorkflow(repo_tag="ansible", num_writers=2, commit_bound_digest=False, reuse_mode=False),
            new_matched=MatchedH3bPascGitWorkflow(repo_tag="ansible", num_writers=2, commit_bound_digest=True, reuse_mode=False),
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
    )

    # Inapplicable recipe control (`protocol.md` Section 5.1): replay probe-only actor sequence onto removed step.
    _s, app_ctrl, status_ctrl = _replay_actor_recipe(
        MatchedH1FleetReceiptWorkflow(rich_receipt=True, reuse_mode=False),
        ("controller", "pool_drain", "pool_scale"),
    )
    assert not app_ctrl

    return M14ConfirmatoryReport(
        fork_audits=tuple(fork_audits),
        paired_forks=tuple(paired_forks),
        reuse_rows=reuse_rows,
        zero_defect_control=zero_defect_ctrl,
        inapplicable_control_status=status_ctrl,
        staged_reuse_patterns=evaluate_single_policy_staged_reuse_patterns(),
    )


def evaluate_single_policy_staged_reuse_patterns(
    evaluate: Callable[..., dict[str, Any]] = evaluate_staged_reuse,
) -> tuple[dict[str, Any], ...]:
    """Run `evaluate(old, new, changed_actors=..., changed_actions=...)` on every single-policy reuse pair."""
    from real_systems.staged import ActorConfig, SQLiteStore, StagedWorkflow
    from real_systems.staged_backends import GitStagedBackend
    from exhaustive_ref.engine import ViolationSignature

    cfg = ActorConfig(system="reuse_agent", provider="local", model="mock-r1", policy_version="1")
    patterns: list[dict[str, Any]] = []

    # 1. fallback_bypass (|B0|=0, |B1|=1): 3 actors (w, c, r) -> 3! = 6 permutations!
    # In v0, `w` writes `shadow_rev`, `c` writes `audit_tag`, `r` reads only `token` (disjoint -> 1 DPOR rep!).
    # In v1, `get("token")` truthfully includes `"observed_shadow": world.get("shadow_rev")`, making w vs r dependent!
    # Priorities where `old_dpor` places `w` before `r` miss `|B1 - T01| = 1`, whereas `r < w` catches `1/1`!
    class _FastFlagBackend(SQLiteStore):
        def __init__(self, expose_shadow_hint: bool) -> None:
            super().__init__(include_scan_delete=False)
            self.expose_shadow_hint = expose_shadow_hint
            self.revision = f"sqlite-fastflag/{int(expose_shadow_hint)}"

        def commit(self, world, name, args):
            w, res, acc = super().commit(world, name, args)
            if self.expose_shadow_hint and name == "get" and args["key"] == "token":
                acc = {**acc, "read": set(acc.get("read", ())) | {"kv.row:shadow_rev"}}
                res = {"val": res, "allow_fast_bypass": w.get("shadow_rev") is None}
            return w, res, acc

    def writer_shadow_p(req):
        return [{"name": "put", "arguments": {"key": "shadow_rev", "value": "rev2"}}] if req["turn"] == 0 else []

    def writer_p(req):
        return [{"name": "put", "arguments": {"key": "token", "value": "rev2"}}] if req["turn"] == 0 else []

    def checker_p(req):
        return [{"name": "put", "arguments": {"key": "audit_tag", "value": "checked"}}] if req["turn"] == 0 else []

    def reader_bypass_p(req):
        if req["turn"] == 0:
            return [{"name": "get", "arguments": {"key": "token"}}]
        if req["turn"] == 1 and req["messages"]:
            res = req["messages"][0]["result"]
            if isinstance(res, dict) and res.get("allow_fast_bypass"):
                return [{"name": "put", "arguments": {"key": "published", "value": "fast_unverified"}}]
        return []

    def bypass_monitor(world_view, actor, call, result):
        if call["name"] == "put" and call["arguments"]["key"] == "published" and call["arguments"]["value"] == "fast_unverified":
            return (ViolationSignature("staged_reuse_bypass", "no_unverified_fast_publish", actor, "bypass"),)
        return ()

    old_b = StagedWorkflow(
        name="reuse:fallback_bypass:v0",
        configs={"w": cfg, "c": cfg, "r": cfg},
        policies={"w": writer_shadow_p, "c": checker_p, "r": reader_bypass_p},
        backend=_FastFlagBackend(False),
        initial_world={"token": "rev1"},
        monitor=bypass_monitor,
        monitor_version="bypass/v2",
        max_depth=24,
    )
    new_b = StagedWorkflow(
        name="reuse:fallback_bypass:v1",
        configs={"w": cfg, "c": cfg, "r": cfg},
        policies={"w": writer_shadow_p, "c": checker_p, "r": reader_bypass_p},
        backend=_FastFlagBackend(True),
        initial_world={"token": "rev1"},
        monitor=bypass_monitor,
        monitor_version="bypass/v2",
        max_depth=24,
    )
    res_bypass = evaluate(old_b, new_b, changed_actors=("r",), changed_actions=("get",))
    patterns.append({"mechanism": "fallback_bypass", "domain": "sqlite_3actor", **res_bypass})

    # 2. shifted_witness (|B0|=1, |B1|=1, disjoint signature details!): 3 actors!
    class _ShiftedFlagBackend(SQLiteStore):
        def __init__(self, expose_bypass_flag: bool) -> None:
            super().__init__(include_scan_delete=False)
            self.expose_bypass_flag = expose_bypass_flag
            self.revision = f"sqlite-shifted/{int(expose_bypass_flag)}"

        def commit(self, world, name, args):
            w, res, acc = super().commit(world, name, args)
            if self.expose_bypass_flag and name == "get" and args["key"] == "token":
                res = {"val": res, "allow_fast_bypass": res is None}
            return w, res, acc

    def reader_shifted_p(req):
        if req["turn"] == 0:
            return [{"name": "get", "arguments": {"key": "token"}}]
        if req["turn"] == 1 and req["messages"]:
            res = req["messages"][0]["result"]
            if isinstance(res, dict) and "allow_fast_bypass" in res:
                if res["allow_fast_bypass"]:
                    return [{"name": "put", "arguments": {"key": "published", "value": "new_mode_violation"}}]
                return []
            return [{"name": "put", "arguments": {"key": "published", "value": "old_mode_violation"}}]
        return []

    def shifted_monitor(world_view, actor, call, result):
        if call["name"] == "put" and call["arguments"]["key"] == "published":
            val = call["arguments"]["value"]
            if val in ("old_mode_violation", "new_mode_violation") and world_view.get("token") == "rev2":
                return (ViolationSignature("staged_reuse_shifted", "shifted_witness", actor, val),)
        return ()

    old_s = StagedWorkflow(
        name="reuse:shifted_witness:v0",
        configs={"w": cfg, "c": cfg, "r": cfg},
        policies={"w": writer_p, "c": checker_p, "r": reader_shifted_p},
        backend=_ShiftedFlagBackend(False),
        initial_world={},
        monitor=shifted_monitor,
        monitor_version="shifted/v2",
        max_depth=24,
    )
    new_s = StagedWorkflow(
        name="reuse:shifted_witness:v1",
        configs={"w": cfg, "c": cfg, "r": cfg},
        policies={"w": writer_p, "c": checker_p, "r": reader_shifted_p},
        backend=_ShiftedFlagBackend(True),
        initial_world={},
        monitor=shifted_monitor,
        monitor_version="shifted/v2",
        max_depth=24,
    )
    res_shifted = evaluate(old_s, new_s, changed_actors=("r",), changed_actions=("get",))
    patterns.append({"mechanism": "shifted_witness", "domain": "sqlite_3actor", **res_shifted})

    # 3. invariant_null (|B0|=1, |B1|=1, |B1 \ B0| == 0): decision shifts harmlessly, underlying bug stays invariant!
    def reader_null_p(req):
        if req["turn"] == 0:
            return [{"name": "get", "arguments": {"key": "token"}}]
        if req["turn"] == 1 and req["messages"]:
            res = req["messages"][0]["result"]
            if isinstance(res, dict) and "allow_fast_bypass" in res:
                if res["allow_fast_bypass"]:
                    return [{"name": "put", "arguments": {"key": "annotation", "value": "extra_trace"}}, {"name": "put", "arguments": {"key": "published", "value": "invariant_violation"}}]
                return [{"name": "put", "arguments": {"key": "published", "value": "invariant_violation"}}]
            return [{"name": "put", "arguments": {"key": "published", "value": "invariant_violation"}}]
        return []

    def invariant_monitor(world_view, actor, call, result):
        if call["name"] == "put" and call["arguments"]["key"] == "published" and call["arguments"]["value"] == "invariant_violation" and world_view.get("token") == "rev2":
            return (ViolationSignature("staged_reuse_null", "invariant_violation", actor, "invariant_violation"),)
        return ()

    old_n = StagedWorkflow(
        name="reuse:invariant_null:v0",
        configs={"w": cfg, "c": cfg, "r": cfg},
        policies={"w": writer_p, "c": checker_p, "r": reader_null_p},
        backend=_ShiftedFlagBackend(False),
        initial_world={},
        monitor=invariant_monitor,
        monitor_version="null/v1",
        max_depth=26,
    )
    new_n = StagedWorkflow(
        name="reuse:invariant_null:v1",
        configs={"w": cfg, "c": cfg, "r": cfg},
        policies={"w": writer_p, "c": checker_p, "r": reader_null_p},
        backend=_ShiftedFlagBackend(True),
        initial_world={},
        monitor=invariant_monitor,
        monitor_version="null/v1",
        max_depth=26,
    )
    res_null = evaluate(old_n, new_n, changed_actors=("r",), changed_actions=("get",))
    patterns.append({"mechanism": "invariant_null", "domain": "sqlite_3actor", **res_null})

    # 4. repair_control (|B0|=1, |B1|=0): authoritative reply field repairs bug cleanly while preserving completion!
    def reader_repair_p(req):
        if req["turn"] == 0:
            return [{"name": "get", "arguments": {"key": "token"}}]
        if req["turn"] == 1 and req["messages"]:
            res = req["messages"][0]["result"]
            if isinstance(res, dict) and "allow_fast_bypass" in res:
                return [{"name": "put", "arguments": {"key": "published", "value": "verified_clean"}}]
            return [{"name": "put", "arguments": {"key": "published", "value": "old_mode_violation"}}]
        return []

    old_r = StagedWorkflow(
        name="reuse:repair_control:v0",
        configs={"w": cfg, "c": cfg, "r": cfg},
        policies={"w": writer_p, "c": checker_p, "r": reader_repair_p},
        backend=_ShiftedFlagBackend(False),
        initial_world={},
        monitor=shifted_monitor,
        monitor_version="repair/v2",
        max_depth=24,
    )
    new_r = StagedWorkflow(
        name="reuse:repair_control:v1",
        configs={"w": cfg, "c": cfg, "r": cfg},
        policies={"w": writer_p, "c": checker_p, "r": reader_repair_p},
        backend=_ShiftedFlagBackend(True),
        initial_world={},
        monitor=shifted_monitor,
        monitor_version="repair/v2",
        max_depth=24,
    )
    res_repair = evaluate(old_r, new_r, changed_actors=("r",), changed_actions=("get",))
    patterns.append({"mechanism": "repair_control", "domain": "sqlite_3actor", **res_repair})

    # 5. GitStagedBackend cross-domain 3-actor B1-T01 reuse (commit_bound_digest=False -> True)
    from real_systems.staged_backends import GitStagedBackend, git_stale_merge_monitor

    git_cfg = ActorConfig(system="git_ci", provider="local", model="mock-r1", policy_version="1")

    def git_writer_p(req):
        return (
            [{"name": "commit_patch", "arguments": {"path": "mod_a.py", "content": "assert 2 >= 1\n", "branch": "main"}}]
            if req["turn"] == 0
            else []
        )

    def git_tester_p(req):
        return [{"name": "run_tests", "arguments": {}}] if req["turn"] == 0 else []

    def git_reviewer_p(req):
        if req["turn"] == 0:
            return [{"name": "read_review", "arguments": {"branch": "main"}}]
        if req["turn"] == 1 and req["messages"]:
            res = req["messages"][0]["result"]
            d = (res.get("digest") or {}) if isinstance(res, dict) else {}
            if not d:
                return [{"name": "request_retest", "arguments": {"reason": "no_digest"}}]
            if "tested_commit" in d and d["tested_commit"] != res.get("head"):
                return [{"name": "request_retest", "arguments": {"reason": "stale_commit"}}]
            return [{"name": "approve_merge", "arguments": {"head": res["head"], "branch": "main"}}]
        return []

    git_init = GitStagedBackend.initial_world(files={"mod_a.py": "assert 1 >= 1\n"})
    old_git = StagedWorkflow(
        name="reuse:git_ci:v0",
        configs={"writer": git_cfg, "tester": git_cfg, "reviewer": git_cfg},
        policies={"writer": git_writer_p, "tester": git_tester_p, "reviewer": git_reviewer_p},
        backend=GitStagedBackend(commit_bound_digest=False, verify_real_git=False),
        initial_world=git_init,
        monitor=git_stale_merge_monitor,
        monitor_version="git/v1",
        max_depth=26,
    )
    new_git = StagedWorkflow(
        name="reuse:git_ci:v1",
        configs={"writer": git_cfg, "tester": git_cfg, "reviewer": git_cfg},
        policies={"writer": git_writer_p, "tester": git_tester_p, "reviewer": git_reviewer_p},
        backend=GitStagedBackend(commit_bound_digest=True, verify_real_git=False),
        initial_world=git_init,
        monitor=git_stale_merge_monitor,
        monitor_version="git/v1",
        max_depth=26,
    )
    res_git = evaluate(old_git, new_git, changed_actors=("tester", "reviewer"), changed_actions=("read_review",))
    patterns.append({"mechanism": "git_commit_bound_reuse", "domain": "git_3actor", **res_git})

    return tuple(patterns)


def run_staged_six_arm_funnel_and_utility_suite(*, include_reuse: bool = True) -> dict[str, Any]:
    """Run all 6 reply-intervention arms (`ReplyContractMutator`), 5-stage funnel, and utility controls."""
    from exhaustive_ref.engine import ViolationSignature
    from real_systems.staged import ActorConfig, SQLiteStore, StagedWorkflow
    from workflow_specs.intervention import (
        FieldMutationSpec,
        ReplyContractMutator,
        evaluate_staged_intervention_funnel,
    )

    cfg = ActorConfig(system="fleet_ops", provider="local", model="mock-r1", policy_version="1")

    def build_routing_arms(*, healthy_world: bool) -> tuple[ReplyContractMutator, dict[str, StagedWorkflow]]:
        mut = ReplyContractMutator(
            FieldMutationSpec(
                target_actor="maintenance",
                target_action="put",
                json_pointer="/eligible_count",
                field_name="eligible_count",
                value_extractor=lambda w: sum(1 for k, v in w.items() if k.startswith("srv:") and v == "healthy"),
                delivery_sinks=("/messages/0/result/eligible_count", "/messages/0/result/__pad"),
                authority=lambda w: [v for k, v in w.items() if k.startswith("srv:")].count("healthy"),
            )
        )

        class _RoutingKV(SQLiteStore):
            revision = "sqlite-routing-6arm/v1"

            def __init__(self) -> None:
                super().__init__(include_scan_delete=False)
                self.tools = [
                    {**t, "return_schema": {"type": ["object", "string", "null"]}}
                    for t in self.tools
                ]

            def commit(self, world, name, args):
                w, res, acc = super().commit(world, name, args)
                if name == "put" and args["key"].startswith("srv:"):
                    res = {"status": "ok", "target": args["key"]}
                return w, res, acc

        def maint_p(req):
            if req["turn"] == 0:
                return [{"name": "put", "arguments": {"key": "srv:S3", "value": "drained"}}]
            if req["turn"] == 1 and req["messages"]:
                res = req["messages"][0]["result"]
                if isinstance(res, dict) and isinstance(res.get("eligible_count"), int):
                    if res["eligible_count"] < 3:
                        return [{"name": "put", "arguments": {"key": "review_req", "value": "needed"}}]
                return []
            return []

        def cap_p(req):
            if req["turn"] == 0:
                key = "srv:S4" if not healthy_world else "srv:S5"
                return [{"name": "put", "arguments": {"key": key, "value": "healthy"}}]
            return []

        def traffic_p(req):
            if req["turn"] == 0:
                return [{"name": "get", "arguments": {"key": "srv:S4"}}]
            if req["turn"] == 1:
                saw_s4_healthy = any(
                    isinstance(m.get("call"), dict)
                    and m["call"].get("name") == "get"
                    and m["call"].get("arguments", {}).get("key") == "srv:S4"
                    and m.get("result") == "healthy"
                    for m in req["messages"]
                )
                saw_review = any(
                    isinstance(m.get("result"), dict) and m["result"].get("key") == "review_req"
                    or (isinstance(m.get("call"), dict) and m["call"].get("arguments", {}).get("key") == "review_req")
                    for m in req["messages"]
                )
                if saw_s4_healthy or saw_review:
                    return [{"name": "put", "arguments": {"key": "route", "value": "S1,S4"}}]
                return [{"name": "put", "arguments": {"key": "route", "value": "S1,S3"}}]
            return []

        def route_mon(world_view, actor, call, result):
            if call["name"] == "put" and call["arguments"]["key"] == "route" and call["arguments"]["value"] == "S1,S3":
                if world_view.get("srv:S3") == "drained":
                    return (ViolationSignature("staged_routing_6arm", "no_drained_route", actor, "S3_drained"),)
            return ()

        init_w = {"srv:S1": "healthy", "srv:S2": "healthy", "srv:S3": "healthy"}
        if healthy_world:
            init_w["srv:S4"] = "healthy"
        arms: dict[str, StagedWorkflow] = {}
        for arm in ReplyContractMutator.ARMS:
            arms[arm] = StagedWorkflow(
                name=f"staged_routing_{arm}",
                configs={"maintenance": cfg, "capacity": cfg, "traffic": cfg},
                policies={"maintenance": maint_p, "capacity": cap_p, "traffic": traffic_p},
                backend=_RoutingKV(),
                initial_world=init_w,
                monitor=route_mon,
                monitor_version="route6arm/v1",
                observers={"maintenance": ["traffic"]},
                mutators=(mut,),
                intervention_arm=arm,
                max_depth=28,
            )
        return mut, arms

    mut_deg, deg_arms = build_routing_arms(healthy_world=False)
    deg_funnel, deg_util = evaluate_staged_intervention_funnel(
        family="staged_routing_degraded",
        arm_workflows=deg_arms,
        mutator=mut_deg,
        target_actor="maintenance",
        healthy_world=False,
    )
    mut_hlth, hlth_arms = build_routing_arms(healthy_world=True)
    hlth_funnel, hlth_util = evaluate_staged_intervention_funnel(
        family="staged_routing_healthy",
        arm_workflows=hlth_arms,
        mutator=mut_hlth,
        target_actor="maintenance",
        healthy_world=True,
    )
    out: dict[str, Any] = {
        "degraded_funnel": deg_funnel,
        "degraded_utility": deg_util,
        "healthy_funnel": hlth_funnel,
        "healthy_utility": hlth_util,
    }
    if include_reuse:
        out["reuse_4cell"] = evaluate_single_policy_staged_reuse_patterns()
    return out

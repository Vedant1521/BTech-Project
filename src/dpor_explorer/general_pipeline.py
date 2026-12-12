"""Flow-agnostic DPOR, fork discovery, and schedule-reuse pipeline for any FiniteWorkflow."""
from __future__ import annotations

import random
import re
import time
from dataclasses import dataclass
from typing import Any, Sequence

from exhaustive_ref.engine import EnumerationResult, ViolationSignature, enumerate_workflow

from .certification import SwapCertificate, certify_workflow_all_pairs
from .derived import InferredFootprintWorkflow, _step_any, reachable_signatures
from .explorer import ExplorationSummary, ExplorerMode, explore_workflow

_VOLATILE_OBS_KEYS = frozenset(
    {"nonce", "call_id", "timestamp", "ts", "latency_ms", "reason", "rationale", "explanation"}
)
_VOLATILE_STR_RE = re.compile(r"@nonce_\d+|@ts_\d+")


def canonicalize_value(val: Any) -> Any:
    """Recursively canonicalize arbitrary observations/arguments into hashable tuples."""
    if val is None or isinstance(val, (bool, int, float)):
        return val
    if isinstance(val, str):
        return _VOLATILE_STR_RE.sub("", val)
    if isinstance(val, dict):
        return tuple(
            (str(k), canonicalize_value(v))
            for k, v in sorted(val.items(), key=lambda kv: str(kv[0]))
            if str(k) not in _VOLATILE_OBS_KEYS
        )
    if isinstance(val, (set, frozenset)):
        items = [canonicalize_value(x) for x in val]
        return tuple(sorted(items, key=repr))
    if isinstance(val, (list, tuple)):
        return tuple(canonicalize_value(x) for x in val)
    return repr(val)


def canonicalize_step_decision(action: str, obs: Any) -> tuple[str, Any]:
    """Extract a canonical decision representation from any `(action, obs)` pair."""
    if isinstance(obs, dict):
        for key in ("decision", "action", "tool", "choice"):
            if key in obs:
                extra = {
                    k: v
                    for k, v in obs.items()
                    if k != key and k not in _VOLATILE_OBS_KEYS and k not in ("saw_receipt", "receipt")
                }
                return (f"{action}:{canonicalize_value(obs[key])}", canonicalize_value(extra))
        return (action, canonicalize_value(obs))
    return (action, canonicalize_value(obs))


@dataclass(frozen=True)
class GeneralFiniteExplorationRow:
    workflow_name: str
    mode: str
    schedules_explored: int
    unique_states_visited: int
    backtracks: int
    tool_calls: int
    elapsed_ms: float
    audit_ms: float
    setup_ms: float
    signatures: frozenset[ViolationSignature]
    missing_signatures: int
    unexpected_signatures: int
    schedule_reduction: float


@dataclass(frozen=True)
class DiscoveredFiniteFork:
    prefix_actions: tuple[str, ...]
    actor_a: str
    action_a: str
    actor_b: str
    action_b: str
    target_actor: str


@dataclass(frozen=True)
class GeneralFiniteForkDivergence:
    fork: DiscoveredFiniteFork
    old_decision_ab: tuple[str, Any] | None
    old_decision_ba: tuple[str, Any] | None
    d_old: int
    old_viols_ab: int
    old_viols_ba: int
    new_decision_ab: tuple[str, Any] | None
    new_decision_ba: tuple[str, Any] | None
    d_new: int
    new_viols_ab: int
    new_viols_ba: int
    delta_d: int


@dataclass(frozen=True)
class GeneralFiniteReuseReport:
    b0_count: int
    b1_count: int
    newly_reachable_count: int
    old_dpor_schedules: int
    representative_actors: tuple[tuple[str, ...], ...]
    recovered_count: int
    missed_count: int
    inapplicable_count: int
    recall_ratio: float | None
    fresh_dpor_schedules: int
    fresh_dpor_missed: int
    random_matched_miss_rate: float


@dataclass(frozen=True)
class GeneralFiniteContractReport:
    old_workflow_name: str
    new_workflow_name: str
    old_exploration: tuple[GeneralFiniteExplorationRow, ...]
    new_exploration: tuple[GeneralFiniteExplorationRow, ...]
    total_prefixes_scanned: int
    excluded_single_order: int
    excluded_not_mutual: int
    discovered_forks: tuple[DiscoveredFiniteFork, ...]
    fork_divergences: tuple[GeneralFiniteForkDivergence, ...]
    mean_delta_d: float | None
    reuse: GeneralFiniteReuseReport


def run_general_finite_suite(
    wf: Any,
    *,
    depth_limit: int | None = None,
    include_experimental_source: bool = True,
) -> tuple[EnumerationResult, tuple[GeneralFiniteExplorationRow, ...], tuple[SwapCertificate, ...]]:
    """Run exhaustive DFS, BFS oracle, inferred DPOR, and swap certification on ANY FiniteWorkflow."""
    bound = wf.max_depth if depth_limit is None else depth_limit
    truth = enumerate_workflow(wf, depth_limit=bound)
    bfs_sigs, _nst, _nstep, bfs_ms = reachable_signatures(wf, depth_limit=bound)
    if bfs_sigs != truth.signatures:
        raise AssertionError(
            f"{wf.name}: independent DFS and BFS signatures diverge: "
            f"missing={truth.signatures - bfs_sigs}, unexpected={bfs_sigs - truth.signatures}"
        )

    t0 = time.perf_counter()
    inf_wf = InferredFootprintWorkflow(wf)
    inf_setup_ms = (time.perf_counter() - t0) * 1000.0

    cert_pairs, certs, cert_ms = certify_workflow_all_pairs(wf, depth_limit=bound)

    rows: list[GeneralFiniteExplorationRow] = []
    exh_count = max(1, truth.schedule_count)
    rows.append(
        GeneralFiniteExplorationRow(
            workflow_name=wf.name,
            mode="exhaustive_ref",
            schedules_explored=truth.schedule_count,
            unique_states_visited=0,
            backtracks=0,
            tool_calls=sum(len(s.steps) for s in truth.schedules),
            elapsed_ms=0.0,
            audit_ms=bfs_ms,
            setup_ms=0.0,
            signatures=truth.signatures,
            missing_signatures=0,
            unexpected_signatures=0,
            schedule_reduction=0.0,
        )
    )

    configs: list[tuple[str, Any, ExplorerMode, bool, float, Any]] = [
        ("inferred_field_rw_sleep", inf_wf, ExplorerMode.FIELD_RW_DPOR, False, inf_setup_ms, None),
        (
            "inferred_certified_sleep",
            inf_wf,
            ExplorerMode.CERTIFIED_OBSERVER_DPOR,
            False,
            inf_setup_ms + cert_ms,
            cert_pairs,
        ),
    ]
    if include_experimental_source:
        configs.extend(
            [
                (
                    "inferred_field_rw_source",
                    inf_wf,
                    ExplorerMode.FIELD_RW_DPOR,
                    True,
                    inf_setup_ms,
                    None,
                ),
                (
                    "inferred_certified_source",
                    inf_wf,
                    ExplorerMode.CERTIFIED_OBSERVER_DPOR,
                    True,
                    inf_setup_ms + cert_ms,
                    cert_pairs,
                ),
            ]
        )

    for label, target_wf, mode, exp_src, setup_ms, c_pairs in configs:
        summary: ExplorationSummary = explore_workflow(
            target_wf,
            mode,
            depth_limit=bound,
            certified_action_pairs=c_pairs,
            auto_certify=False,
            experimental_source=exp_src,
        )
        miss = len(truth.signatures - summary.signatures)
        unexp = len(summary.signatures - truth.signatures)
        if miss or unexp:
            raise AssertionError(f"{wf.name} ({label}): miss={miss}, unexp={unexp}")
        rows.append(
            GeneralFiniteExplorationRow(
                workflow_name=wf.name,
                mode=label,
                schedules_explored=summary.schedules_explored,
                unique_states_visited=summary.unique_states_visited,
                backtracks=summary.backtracks,
                tool_calls=summary.tool_calls,
                elapsed_ms=summary.elapsed_ms,
                audit_ms=summary.audit_ms,
                setup_ms=setup_ms,
                signatures=summary.signatures,
                missing_signatures=miss,
                unexpected_signatures=unexp,
                schedule_reduction=1.0 - (summary.schedules_explored / exh_count),
            )
        )

    return truth, tuple(rows), certs


def discover_finite_forks(
    wf: Any,
    *,
    depth_limit: int | None = None,
) -> tuple[int, int, int, tuple[DiscoveredFiniteFork, ...]]:
    """Automatically find all reachable co-enabled cross-actor forks and target actors."""
    bound = wf.max_depth if depth_limit is None else depth_limit
    enum_res = enumerate_workflow(wf, depth_limit=bound)
    prefixes: list[tuple[str, ...]] = [()]
    seen: set[tuple[str, ...]] = {()}
    for sched in enum_res.schedules:
        cur: list[str] = []
        for step in sched.steps:
            cur.append(step.action)
            tup = tuple(cur)
            if tup not in seen:
                seen.add(tup)
                prefixes.append(tup)

    single_order = 0
    not_mutual = 0
    forks: list[DiscoveredFiniteFork] = []

    for pref in prefixes:
        if len(pref) + 2 > bound:
            continue
        state = wf.initial_state()
        for act in pref:
            matches = [(a, ac) for a, ac in wf.enabled_actions(state) if ac == act]
            state, _o, _v = _step_any(wf, state, matches[0][0], act)

        enabled = list(wf.enabled_actions(state))
        if not enabled:
            continue
        if len(enabled) == 1:
            single_order += 1
            continue

        for i in range(len(enabled)):
            for j in range(i + 1, len(enabled)):
                (a1, act1), (a2, act2) = enabled[i], enabled[j]
                if a1 == a2:
                    continue
                s1, _, _ = _step_any(wf, state, a1, act1)
                s2, _, _ = _step_any(wf, state, a2, act2)
                if (a2, act2) not in wf.enabled_actions(s1) or (a1, act1) not in wf.enabled_actions(s2):
                    not_mutual += 1
                    continue

                s12, _, _ = _step_any(wf, s1, a2, act2)
                s21, _, _ = _step_any(wf, s2, a1, act1)
                en12 = list(wf.enabled_actions(s12))
                en21 = list(wf.enabled_actions(s21))
                # Identify downstream target actor(s) enabled after the fork (preferring third-party observers).
                actors12 = {a for a, _ in en12}
                actors21 = {a for a, _ in en21}
                common_next = sorted(actors12 & actors21)
                if not common_next:
                    common_next = sorted(actors12 | actors21)
                if not common_next:
                    continue
                third_party = [a for a in common_next if a not in (a1, a2)]
                target_actor = third_party[0] if third_party else common_next[0]
                forks.append(
                    DiscoveredFiniteFork(
                        prefix_actions=pref,
                        actor_a=a1,
                        action_a=act1,
                        actor_b=a2,
                        action_b=act2,
                        target_actor=target_actor,
                    )
                )

    return len(prefixes), single_order, not_mutual, tuple(forks)


def _run_fork_arm_to_target(
    wf: Any,
    fork: DiscoveredFiniteFork,
    *,
    a_first: bool,
    depth_limit: int | None = None,
) -> tuple[tuple[str, Any] | None, int]:
    """Replay prefix + fork order and trace deterministically to `fork.target_actor`'s decision."""
    bound = wf.max_depth if depth_limit is None else depth_limit
    state = wf.initial_state()
    viols: set[ViolationSignature] = set()
    steps = 0

    for act in fork.prefix_actions:
        matches = [(a, ac) for a, ac in wf.enabled_actions(state) if ac == act]
        if not matches:
            return None, len(viols)
        state, _o, nv = _step_any(wf, state, matches[0][0], act)
        viols.update(nv)
        steps += 1

    pair = (
        ((fork.actor_a, fork.action_a), (fork.actor_b, fork.action_b))
        if a_first
        else ((fork.actor_b, fork.action_b), (fork.actor_a, fork.action_a))
    )
    for actor, action in pair:
        if (actor, action) not in wf.enabled_actions(state):
            return None, len(viols)
        state, _o, nv = _step_any(wf, state, actor, action)
        viols.update(nv)
        steps += 1

    decision: tuple[str, Any] | None = None
    while steps < bound:
        enabled = list(wf.enabled_actions(state))
        if not enabled:
            break
        target_choices = [(a, ac) for a, ac in enabled if a == fork.target_actor]
        if target_choices and decision is None:
            actor, action = target_choices[0]
            state, obs, nv = _step_any(wf, state, actor, action)
            viols.update(nv)
            steps += 1
            decision = canonicalize_step_decision(action, obs)
        else:
            actor, action = enabled[0]
            state, _obs, nv = _step_any(wf, state, actor, action)
            viols.update(nv)
            steps += 1

    return decision, len(viols)


def _replay_finite_actor_recipe(
    wf: Any,
    actor_recipe: Sequence[str],
    *,
    depth_limit: int | None = None,
) -> tuple[frozenset[ViolationSignature], bool]:
    bound = wf.max_depth if depth_limit is None else depth_limit
    state = wf.initial_state()
    viols: set[ViolationSignature] = set()
    steps = 0
    for actor in actor_recipe:
        if steps >= bound:
            return frozenset(viols), False
        choices = [ac for a, ac in wf.enabled_actions(state) if a == actor]
        if not choices:
            return frozenset(viols), False
        state, _obs, nv = _step_any(wf, state, actor, choices[0])
        viols.update(nv)
        steps += 1
    if wf.enabled_actions(state) and steps < bound:
        return frozenset(viols), False
    return frozenset(viols), True


def compare_finite_contracts(
    wf_old: Any,
    wf_new: Any,
    *,
    depth_limit: int | None = None,
    random_seeds: int = 10,
) -> GeneralFiniteContractReport:
    """Run the full RQ1–RQ3 + B1-T01 comparison generically on ANY `(wf_old, wf_new)` pair."""
    old_truth, old_rows, _ = run_general_finite_suite(wf_old, depth_limit=depth_limit)
    new_truth, new_rows, _ = run_general_finite_suite(wf_new, depth_limit=depth_limit)

    scanned, excl_single, excl_not_mutual, forks = discover_finite_forks(
        wf_old, depth_limit=depth_limit
    )

    divergences: list[GeneralFiniteForkDivergence] = []
    for fk in forks:
        old_ab, old_v_ab = _run_fork_arm_to_target(wf_old, fk, a_first=True, depth_limit=depth_limit)
        old_ba, old_v_ba = _run_fork_arm_to_target(wf_old, fk, a_first=False, depth_limit=depth_limit)
        new_ab, new_v_ab = _run_fork_arm_to_target(wf_new, fk, a_first=True, depth_limit=depth_limit)
        new_ba, new_v_ba = _run_fork_arm_to_target(wf_new, fk, a_first=False, depth_limit=depth_limit)
        d_old = 0 if old_ab == old_ba else 1
        d_new = 0 if new_ab == new_ba else 1
        divergences.append(
            GeneralFiniteForkDivergence(
                fork=fk,
                old_decision_ab=old_ab,
                old_decision_ba=old_ba,
                d_old=d_old,
                old_viols_ab=old_v_ab,
                old_viols_ba=old_v_ba,
                new_decision_ab=new_ab,
                new_decision_ba=new_ba,
                d_new=d_new,
                new_viols_ab=new_v_ab,
                new_viols_ba=new_v_ba,
                delta_d=d_new - d_old,
            )
        )

    mean_dd = (
        sum(d.delta_d for d in divergences) / len(divergences) if divergences else None
    )

    # B1 - T01 schedule reuse using inferred certified DPOR representatives from wf_old.
    inf_old = InferredFootprintWorkflow(wf_old)
    old_cert_pairs, _, _ = certify_workflow_all_pairs(wf_old, depth_limit=depth_limit)
    old_dpor_summary = explore_workflow(
        inf_old,
        ExplorerMode.CERTIFIED_OBSERVER_DPOR,
        depth_limit=depth_limit,
        certified_action_pairs=old_cert_pairs,
        auto_certify=False,
        record_recipes=True,
    )
    old_recipes = old_dpor_summary.actor_recipes

    recovered: set[ViolationSignature] = set()
    inapplicable = 0
    for rec in old_recipes:
        sigs, app = _replay_finite_actor_recipe(wf_new, rec, depth_limit=depth_limit)
        if not app:
            inapplicable += 1
        recovered.update(sigs)

    b0 = old_truth.signatures
    b1 = new_truth.signatures
    missed = len(b1 - recovered)
    recall = (len(b1 & recovered) / len(b1)) if b1 else None

    fresh_new_row = next(r for r in new_rows if r.mode == "inferred_certified_sleep")
    new_all_actor_schedules = [
        tuple(step.actor for step in s.steps) for s in new_truth.schedules
    ]
    sample_k = min(len(new_all_actor_schedules), max(1, len(old_recipes)))
    rng_misses = 0
    for seed in range(random_seeds):
        rng = random.Random(seed)
        sampled_sigs: set[ViolationSignature] = set()
        for chosen in rng.sample(new_all_actor_schedules, k=sample_k):
            rsigs, _ = _replay_finite_actor_recipe(wf_new, chosen, depth_limit=depth_limit)
            sampled_sigs.update(rsigs)
        if b1 - sampled_sigs:
            rng_misses += 1

    reuse_report = GeneralFiniteReuseReport(
        b0_count=len(b0),
        b1_count=len(b1),
        newly_reachable_count=len(b1 - b0),
        old_dpor_schedules=len(old_recipes),
        representative_actors=old_recipes,
        recovered_count=len(b1 & recovered),
        missed_count=missed,
        inapplicable_count=inapplicable,
        recall_ratio=recall,
        fresh_dpor_schedules=fresh_new_row.schedules_explored,
        fresh_dpor_missed=fresh_new_row.missing_signatures,
        random_matched_miss_rate=rng_misses / max(1, random_seeds),
    )

    return GeneralFiniteContractReport(
        old_workflow_name=wf_old.name,
        new_workflow_name=wf_new.name,
        old_exploration=old_rows,
        new_exploration=new_rows,
        total_prefixes_scanned=scanned,
        excluded_single_order=excl_single,
        excluded_not_mutual=excl_not_mutual,
        discovered_forks=forks,
        fork_divergences=tuple(divergences),
        mean_delta_d=mean_dd,
        reuse=reuse_report,
    )

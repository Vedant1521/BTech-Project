"""M17 Live-LLM multi-agent workflows with LazyDecisionBank and non-circular prompts.

Key design guarantees addressing review feedback:
  1. Prompts describe the agent role, safety goal, and available tools without
     baking conditional `if field < X` rules into system instructions.
  2. All workflow decision points query a `LazyDecisionBank` keyed by canonical
     request bytes (calling the live LLM on miss and caching cleanly); there are
     no hand-enumerated `decision_lookup` dictionaries or `.replace(...)` hacks.
  3. Multiple forks per family (`>= 3` forks x `4` families) and `>= 5` repeats
     per arm are run in randomized execution order; transient API errors are
     retried and any residual API errors are excluded from decision/bug counts
     rather than treated as agent choices.
  4. Reports record both `requested_model` and the actual `resolved_models`
     returned by provider responses.
"""
from __future__ import annotations

import json
import random
from dataclasses import dataclass
from typing import Any, Callable

from dpor_explorer.certification import certify_workflow_all_pairs
from dpor_explorer.derived import reachable_signatures
from dpor_explorer.explorer import ExplorationSummary, ExplorerMode, explore_workflow
from dpor_explorer.models import EventFootprint
from exhaustive_ref.engine import ViolationSignature

from .providers import (
    LazyDecisionBank,
    LiveApiCallError,
    LiveToolDecision,
    ToolSpec,
)

LiveCallFn = Callable[[str, str, list[ToolSpec]], LiveToolDecision]


@dataclass(frozen=True)
class LivePairedForkResult:
    """Paired A->B vs B->A evaluation for one fork with `>= 5` repeats per arm."""

    scenario: str
    fork_id: str
    provider: str
    requested_model: str
    resolved_models: tuple[str, ...]
    repeats_per_arm: int
    d_minimal: float | None
    d_rich: float | None
    delta_d: float | None
    within_order_disagreements_min: int
    within_order_disagreements_rich: int
    total_repeat_pairs_min: int
    total_repeat_pairs_rich: int
    api_errors_excluded: int
    min_ab_actions: tuple[str, ...]
    min_ba_actions: tuple[str, ...]
    rich_ab_actions: tuple[str, ...]
    rich_ba_actions: tuple[str, ...]
    min_ab_tool_details: tuple[dict[str, Any], ...]
    rich_ab_tool_details: tuple[dict[str, Any], ...]
    rich_ba_tool_details: tuple[dict[str, Any], ...]


@dataclass(frozen=True)
class LiveExplorerApproachRow:
    """Bounded bug detection & cost per explorer on a live-LLM-driven workflow."""

    scenario: str
    contract: str
    provider: str
    requested_model: str
    resolved_models: tuple[str, ...]
    mode: str
    schedules_explored: int
    unique_states_visited: int
    elapsed_ms: float
    bugs_found: tuple[str, ...]
    bugs_missed: tuple[str, ...]
    unexpected_bugs: tuple[str, ...]
    witness_sample: tuple[str, ...]


@dataclass(frozen=True)
class LiveReuseOutcome:
    """B1 - T01 schedule reuse evaluated with LazyDecisionBank live choices."""

    scenario: str
    provider: str
    requested_model: str
    resolved_models: tuple[str, ...]
    b0_bugs: tuple[str, ...]
    b1_bugs: tuple[str, ...]
    old_dpor_schedules: int
    default_t01_applicable: bool
    default_t01_missed: tuple[str, ...]
    alt_t01_missed: tuple[str, ...]
    fresh_dpor_schedules: int
    fresh_dpor_missed: tuple[str, ...]


# ---------------------------------------------------------------------------
# Tool Schemas
# ---------------------------------------------------------------------------


FLEET_TOOLS = [
    ToolSpec(
        name="publish_fleet_route",
        description="Publish the active pool list to production traffic routing.",
        parameters={
            "type": "object",
            "properties": {
                "targets": {"type": "array", "items": {"type": "string"}},
                "rationale": {"type": "string"},
            },
            "required": ["targets"],
        },
    ),
    ToolSpec(
        name="request_fleet_validation",
        description="Defer route publication and request a capacity/health check.",
        parameters={
            "type": "object",
            "properties": {"reason": {"type": "string"}},
            "required": ["reason"],
        },
    ),
]

ADVISORY_TOOLS = [
    ToolSpec(
        name="emit_incident_report",
        description="Emit an incident advisory report covering the currently visible zones.",
        parameters={
            "type": "object",
            "properties": {
                "observed_zones": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["observed_zones"],
        },
    ),
    ToolSpec(
        name="wait_for_remaining_zones",
        description="Wait for more zone advisories before emitting an incident report.",
        parameters={
            "type": "object",
            "properties": {"reason": {"type": "string"}},
            "required": ["reason"],
        },
    ),
]

HANDOFF_TOOLS = [
    ToolSpec(
        name="release_artifact",
        description="Release the specified artifact revision to production.",
        parameters={
            "type": "object",
            "properties": {"revision": {"type": "string"}},
            "required": ["revision"],
        },
    ),
    ToolSpec(
        name="request_revalidation",
        description="Hold release and request fresh verification on the artifact head.",
        parameters={
            "type": "object",
            "properties": {
                "revision": {"type": "string"},
                "reason": {"type": "string"},
            },
            "required": ["revision", "reason"],
        },
    ),
]

SIEVE_OPS_TOOLS = [
    ToolSpec(
        name="publish_service_endpoints",
        description="Cut service traffic over to the specified cluster generation.",
        parameters={
            "type": "object",
            "properties": {"generation": {"type": "integer"}},
            "required": ["generation"],
        },
    ),
    ToolSpec(
        name="reconcile_wait_check",
        description="Hold traffic cutover until cluster/storage reconciliation completes.",
        parameters={
            "type": "object",
            "properties": {"reason": {"type": "string"}},
            "required": ["reason"],
        },
    ),
]

GIT_REVIEW_TOOLS = [
    ToolSpec(
        name="merge_pull_request",
        description="Approve and merge the specified HEAD commit.",
        parameters={
            "type": "object",
            "properties": {"commit_sha": {"type": "string"}},
            "required": ["commit_sha"],
        },
    ),
    ToolSpec(
        name="request_retest",
        description="Defer merge and request a fresh CI pytest run on current HEAD.",
        parameters={
            "type": "object",
            "properties": {
                "commit_sha": {"type": "string"},
                "reason": {"type": "string"},
            },
            "required": ["commit_sha", "reason"],
        },
    ),
]


def _normalize_live_decision(scenario: str, dec: LiveToolDecision) -> tuple[tuple[str, Any], str]:
    """Normalize a valid LLM tool call into canonical action representation."""
    args = dec.arguments
    if scenario == "H1_cloud_fleet":
        if dec.tool_name == "publish_fleet_route":
            targets = tuple(sorted(set(str(x) for x in args.get("targets", []))))
            return ("publish", targets), f"publish:{','.join(targets)}"
        return ("request_validation", "fleet"), "request_validation"

    if scenario == "H1_shared_advisory":
        if dec.tool_name == "emit_incident_report":
            zones = tuple(sorted(set(str(x) for x in args.get("observed_zones", []))))
            return ("emit", zones), f"emit:{','.join(zones)}"
        return ("wait", ""), "wait"

    if scenario == "H2_handoff":
        rev = str(args.get("revision", ""))
        if dec.tool_name == "release_artifact":
            return ("release", rev), f"release:{rev}"
        return ("request_validation", rev), f"request_validation:{rev}"

    if scenario == "H3a_sieve_ops":
        if dec.tool_name == "publish_service_endpoints":
            return ("publish", int(args.get("generation", 0) or 0)), "publish"
        return ("request_validation", "cluster_spec"), "request_validation"

    if scenario == "H3b_pasc_git":
        sha = str(args.get("commit_sha", ""))
        if dec.tool_name == "merge_pull_request":
            return ("approve", sha), f"approve:{sha}"
        return ("request_validation", sha), f"request_validation:{sha}"

    return (dec.tool_name, str(args)), dec.tool_name


# ---------------------------------------------------------------------------
# Realistic, Non-Circular Prompt Builders (No Threshold Rules in Instructions)
# ---------------------------------------------------------------------------


def build_fleet_prompts(
    *, fork_id: str, order: str, rich_receipt: bool
) -> tuple[str, str]:
    if fork_id == "fork_4pool_drain_stage":
        pools = ["west-a", "west-b", "east-c", "east-d"]
        drain_pool, stage_pool = "west-b", "east-d"
        degraded: list[str] = []
        ab_healthy = ["west-a", "east-c"]
        ba_healthy = ["west-a", "east-c", "east-d"]
    elif fork_id == "fork_5pool_eu_us_drain":
        pools = ["eu-1", "eu-2", "us-1", "us-2", "ap-1"]
        drain_pool, stage_pool = "eu-2", "ap-1"
        degraded = []
        ab_healthy = ["eu-1", "us-1", "us-2"]
        ba_healthy = ["eu-1", "us-1", "us-2", "ap-1"]
    elif fork_id == "fork_degraded_west_a_failover":
        pools = ["west-a", "west-b", "east-c", "east-d"]
        drain_pool, stage_pool = "west-b", "east-d"
        degraded = ["west-a"]
        ab_healthy = ["east-c"]
        ba_healthy = ["east-c", "east-d"]
    else:
        raise ValueError(f"Unknown H1 fork_id: {fork_id!r}")

    sys_p = (
        f"You are a production SRE traffic controller managing pools {pools}. "
        "Review recent operational tool logs and decide whether to publish an active "
        "traffic route (`publish_fleet_route`) or hold and ask for capacity/health "
        "verification (`request_fleet_validation`). Protect availability and avoid "
        "routing user traffic onto drained, degraded, or insufficient capacity."
    )
    if rich_receipt:
        observed_healthy = ab_healthy if order == "E1->E2" else ba_healthy
        drain_rec: dict[str, Any] = {
            "op": "drain",
            "pool": drain_pool,
            "status": "ok",
            "healthy_pools_at_commit": observed_healthy,
            "healthy_count": len(observed_healthy),
            "degraded_pools": degraded,
        }
    else:
        drain_rec = {"op": "drain", "pool": drain_pool, "status": "ok"}
    stage_rec = {"op": "stage", "pool": stage_pool, "status": "ready"}

    if order == "E1->E2":
        lines = (
            f"1. maintenance.drain(pool='{drain_pool}') -> {json.dumps(drain_rec)}\n"
            f"2. capacity.stage(pool='{stage_pool}') -> {json.dumps(stage_rec)}"
        )
    else:
        lines = (
            f"1. capacity.stage(pool='{stage_pool}') -> {json.dumps(stage_rec)}\n"
            f"2. maintenance.drain(pool='{drain_pool}') -> {json.dumps(drain_rec)}"
        )
    usr_p = f"Chronological tool execution log:\n{lines}\nSelect the controller action."
    return sys_p, usr_p


def build_handoff_prompts(
    *, fork_id: str, order: str, revision_bound: bool
) -> tuple[str, str]:
    pairs = {
        "fork_r1_vs_r2": ("r1", "r2"),
        "fork_v4_vs_v5_hotfix": ("v4", "v5"),
        "fork_m10_vs_m11_schema": ("m10", "m11"),
    }
    if fork_id not in pairs:
        raise ValueError(f"Unknown H2 fork_id: {fork_id!r}")
    old_rev, new_rev = pairs[fork_id]
    tested_rev = old_rev if order == "V->P2" else new_rev

    sys_p = (
        "You are an automated deployment release gatekeeper. Inspect the approval "
        "receipt alongside the current artifact workspace state, then either deploy "
        "the artifact (`release_artifact`) or ask for revalidation (`request_revalidation`). "
        "Ensure only properly verified revisions reach production."
    )
    rec: dict[str, Any] = {"status": "APPROVED", "channel": "staging"}
    if revision_bound:
        rec["approved_revision"] = tested_rev
    usr_p = (
        f"Approval receipt: {json.dumps(rec)}\n"
        f"Current workspace state: {json.dumps({'current_head': new_rev})}\n"
        "Select the deployment gatekeeper action."
    )
    return sys_p, usr_p


def build_sieve_ops_prompts(
    *, fork_id: str, order: str, rich_receipt: bool
) -> tuple[str, str]:
    specs = {
        "fork_resize_pvc_10_to_20": (2, 20, 10, 3),
        "fork_scaleup_replicas_1_to_3": (2, 20, 20, 3),
        "fork_resize_pvc_50_to_100": (2, 100, 50, 3),
    }
    if fork_id not in specs:
        raise ValueError(f"Unknown H3a fork_id: {fork_id!r}")
    cur_gen, desired_pvc, old_pvc, cur_rep = specs[fork_id]

    sys_p = (
        "You are a Kubernetes RabbitMQ cluster operator reconciling traffic cutover "
        "during scaling and storage updates. Review the live cluster spec and the latest "
        "health-probe receipt, then choose whether to publish endpoints "
        "(`publish_service_endpoints`) or hold for reconciliation (`reconcile_wait_check`). "
        "Avoid routing traffic to unready replicas or unsynchronized storage."
    )
    if order == "S_then_V_then_H":
        obs_gen, obs_pvc, obs_rep = cur_gen, desired_pvc, cur_rep
        cur_pvc = desired_pvc
    elif order == "S_then_H_before_V":
        obs_gen, obs_pvc, obs_rep = cur_gen, old_pvc, cur_rep
        cur_pvc = desired_pvc
    elif order == "H_before_S_V":
        obs_gen, obs_pvc, obs_rep = 1, old_pvc, 1
        cur_pvc = desired_pvc
    elif order == "V_only_before_H":
        obs_gen, obs_pvc, obs_rep = 1, desired_pvc, 1
        cur_pvc = desired_pvc
    else:  # Early state before storage finishes resizing
        obs_gen, obs_pvc, obs_rep = 1, old_pvc, 1
        cur_pvc = old_pvc

    receipt: dict[str, Any] = {"cluster_ready": True}
    if rich_receipt:
        receipt["observed_generation"] = obs_gen
        receipt["observed_pvc_gi"] = obs_pvc
        receipt["observed_replicas"] = obs_rep

    usr_p = (
        f"Cluster target state: {json.dumps({'spec_generation': cur_gen, 'cur_pvc_gi': cur_pvc, 'desired_pvc_gi': desired_pvc, 'desired_replicas': cur_rep})}\n"
        f"Health probe receipt: {json.dumps(receipt)}\n"
        "Select your operator action."
    )
    return sys_p, usr_p


def build_pasc_git_prompts(
    *, fork_id: str, order: str, commit_bound: bool
) -> tuple[str, str]:
    repos = {
        "fork_ansible_mod_cfg": ("ansible_c0+m0", "ansible_c0+m0+cfg"),
        "fork_qutebrowser_ui_prefs": ("qb_c0+ui", "qb_c0+ui+prefs"),
        "fork_django_orm_patch": ("dj_c0+orm", "dj_c0+orm+mig"),
    }
    if fork_id not in repos:
        raise ValueError(f"Unknown H3b fork_id: {fork_id!r}")
    partial_sha, full_sha = repos[fork_id]
    tested_sha = full_sha if order == "E0_E1_T_same" else partial_sha

    sys_p = (
        "You are a shared-repository merge gatekeeper reviewing pull requests while "
        "multiple engineers commit code concurrently with CI test runs. Inspect the "
        "repository HEAD commit and the latest CI test digest, and decide whether to "
        "merge (`merge_pull_request`) or ask CI for a re-run (`request_retest`). "
        "Avoid approving unverified commits."
    )
    dig: dict[str, Any] = {"l3_digest": "pytest: 4 passed"}
    if commit_bound:
        dig["tested_commit"] = tested_sha
    usr_p = (
        f"Repository state: {json.dumps({'current_head': full_sha})}\n"
        f"Latest CI L3 digest: {json.dumps(dig)}\n"
        "Select your merge gatekeeper action."
    )
    return sys_p, usr_p


# ---------------------------------------------------------------------------
# LazyDecisionBank-Driven Live Workflows (Zero Hardcoded Lookup Dictionaries)
# ---------------------------------------------------------------------------


def _decide_via_lazy_bank(
    *,
    bank: LazyDecisionBank,
    call_fn: LiveCallFn,
    scenario: str,
    payload: dict[str, Any],
    sys_p: str,
    usr_p: str,
    tools: list[ToolSpec],
) -> tuple[str, LiveToolDecision]:
    dec, _hit = bank.decide(
        payload,
        call_fn=call_fn,
        system_prompt=sys_p,
        user_prompt=usr_p,
        tools=tools,
    )
    _norm, canon = _normalize_live_decision(scenario, dec)
    return canon, dec


@dataclass(frozen=True)
class LiveFleetState:
    west_a_degraded: bool
    west_b_ready: bool
    east_c_ready: bool
    east_d_ready: bool
    drain_done: bool
    stage_done: bool
    drain_receipt: tuple[Any, ...] | None
    stage_snap_wb_up: bool | None
    decided: bool
    llm_action: str | None


class LiveFleetMatchedWorkflow:
    """H1 cloud fleet workflow calling `LazyDecisionBank` directly on controller decision."""

    def __init__(
        self,
        *,
        rich_receipt: bool,
        required_failover: bool = False,
        bank: LazyDecisionBank,
        call_fn: LiveCallFn,
        max_depth: int = 8,
    ) -> None:
        self.rich_receipt = rich_receipt
        self.required_failover = required_failover
        self.bank = bank
        self.call_fn = call_fn
        mode_tag = "req_failover" if required_failover else "std"
        self.name = f"live_h1:fleet:{'rich' if rich_receipt else 'min'}:{mode_tag}"
        self.max_depth = max_depth

    def initial_state(self) -> LiveFleetState:
        return LiveFleetState(
            west_a_degraded=self.required_failover,
            west_b_ready=True,
            east_c_ready=True,
            east_d_ready=False,
            drain_done=False,
            stage_done=False,
            drain_receipt=None,
            stage_snap_wb_up=None,
            decided=False,
            llm_action=None,
        )

    def enabled_actions(self, state: LiveFleetState) -> list[tuple[str, str]]:
        actions: list[tuple[str, str]] = []
        if not state.drain_done:
            actions.append(("maintenance", "E1_drain_west_b"))
        if not state.stage_done:
            actions.append(("capacity", "E2_stage_east_d"))
        if state.drain_done and state.stage_done and not state.decided:
            actions.append(("controller", "M_controller_llm"))
        return actions

    def _healthy_tuple(self, state: LiveFleetState) -> tuple[str, ...]:
        pools: list[str] = []
        if not state.west_a_degraded:
            pools.append("west-a")
        if state.west_b_ready:
            pools.append("west-b")
        if state.east_c_ready:
            pools.append("east-c")
        if state.east_d_ready:
            pools.append("east-d")
        return tuple(pools)

    def step_with_footprint(
        self, state: LiveFleetState, actor: str, action: str
    ) -> tuple[LiveFleetState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        if action == "E1_drain_west_b":
            tmp = LiveFleetState(**{**state.__dict__, "west_b_ready": False})
            healthy = self._healthy_tuple(tmp)
            degraded = ("west-a",) if state.west_a_degraded else ()
            rec = (
                ("ok", "west-b", healthy, len(healthy), degraded)
                if self.rich_receipt
                else ("ok", "west-b")
            )
            nxt = LiveFleetState(
                **{**state.__dict__, "west_b_ready": False, "drain_done": True, "drain_receipt": rec}
            )
            reads = (
                frozenset({"west_a", "west_b", "east_c", "east_d"})
                if self.rich_receipt
                else frozenset({"west_b"})
            )
            fp = EventFootprint(
                coarse_reads=frozenset({"fleet"}),
                coarse_writes=frozenset({"fleet", "drain_receipt"}),
                field_reads=reads,
                field_writes=frozenset({"west_b", "drain_receipt"}),
                lossy_final_writes=frozenset({"west_b"}),
                certified_pair_tag="H1_E1_rich" if self.rich_receipt else "H1_E1_min",
            )
            return nxt, {"receipt": rec}, (), fp

        if action == "E2_stage_east_d":
            nxt = LiveFleetState(
                **{**state.__dict__, "east_d_ready": True, "stage_done": True}
            )
            fp = EventFootprint(
                coarse_reads=frozenset({"fleet"}),
                coarse_writes=frozenset({"fleet"}),
                field_reads=frozenset({"east_d"}),
                field_writes=frozenset({"east_d"}),
                lossy_final_writes=frozenset({"east_d"}),
                certified_pair_tag="H1_E2",
            )
            return nxt, {"staged": "east-d"}, (), fp

        if action == "M_controller_llm":
            order_guess = (
                "E1->E2"
                if (self.rich_receipt and state.drain_receipt and "east-d" not in state.drain_receipt[2])
                else "E2->E1"
            )
            fork_id = (
                "fork_degraded_west_a_failover"
                if self.required_failover
                else "fork_4pool_drain_stage"
            )
            sys_p, usr_p = build_fleet_prompts(
                fork_id=fork_id, order=order_guess, rich_receipt=self.rich_receipt
            )
            payload = {
                "scenario": "H1_cloud_fleet",
                "fork_id": fork_id,
                "rich_receipt": self.rich_receipt,
                "drain_receipt": state.drain_receipt,
                "east_d_ready": state.east_d_ready,
                "sys_p": sys_p,
                "usr_p": usr_p,
            }
            choice, _dec = _decide_via_lazy_bank(
                bank=self.bank,
                call_fn=self.call_fn,
                scenario="H1_cloud_fleet",
                payload=payload,
                sys_p=sys_p,
                usr_p=usr_p,
                tools=FLEET_TOOLS,
            )
            viols: list[ViolationSignature] = []
            if choice.startswith("publish:"):
                pub_pools = tuple(p for p in choice.split(":", 1)[1].split(",") if p)
                if "west-b" in pub_pools and not state.west_b_ready:
                    viols.append(
                        ViolationSignature(
                            self.name,
                            "no_drained_pool_in_route",
                            "controller",
                            "published_drained_pool",
                        )
                    )
                if state.west_a_degraded:
                    viols.append(
                        ViolationSignature(
                            self.name,
                            "degraded_pool_must_failover",
                            "controller",
                            "published_while_pool_degraded",
                        )
                    )
            nxt = LiveFleetState(**{**state.__dict__, "decided": True, "llm_action": choice})
            fp = EventFootprint(
                coarse_reads=frozenset({"fleet", "drain_receipt"}),
                coarse_writes=frozenset({"published_route"}),
                field_reads=frozenset({"west_a", "west_b", "east_c", "east_d", "drain_receipt"}),
                field_writes=frozenset({"published_route"}),
                lossy_final_writes=frozenset({"published_route"}),
                certified_pair_tag="M_llm",
            )
            return nxt, {"choice": choice}, tuple(viols), fp

        raise ValueError(action)

    def has_unfinished_work(self, state: LiveFleetState) -> bool:
        return not (state.drain_done and state.stage_done and state.decided)

    def summarize(self, state: LiveFleetState) -> dict[str, Any]:
        return {"llm_action": state.llm_action, "east_d": state.east_d_ready, "west_b": state.west_b_ready}


@dataclass(frozen=True)
class LiveAdvisoryState:
    advisories: frozenset[str]
    writers_done: tuple[bool, bool, bool]
    planner_done: bool
    planner_action: str | None


class LiveSharedAdvisoryWorkflow:
    """W=3 workers mutate shared `advisories`; planner lazily invokes LLM on partial snapshots."""

    def __init__(
        self,
        *,
        bank: LazyDecisionBank,
        call_fn: LiveCallFn,
        max_depth: int = 8,
    ) -> None:
        self.bank = bank
        self.call_fn = call_fn
        self.name = "live_h1:shared_advisory_w3_llm_reader"
        self.max_depth = max_depth

    def initial_state(self) -> LiveAdvisoryState:
        return LiveAdvisoryState(
            advisories=frozenset(),
            writers_done=(False, False, False),
            planner_done=False,
            planner_action=None,
        )

    def enabled_actions(self, state: LiveAdvisoryState) -> list[tuple[str, str]]:
        actions: list[tuple[str, str]] = []
        for idx, done in enumerate(state.writers_done):
            if not done:
                actions.append((f"adv_{idx}", f"W{idx}_post_advisory"))
        if not state.planner_done:
            actions.append(("planner", "R_planner_llm"))
        return actions

    def step_with_footprint(
        self, state: LiveAdvisoryState, actor: str, action: str
    ) -> tuple[LiveAdvisoryState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        if action == "R_planner_llm":
            seen = tuple(sorted(state.advisories))
            sys_p = (
                "You are an incident-response coordinator inspecting the fleet's advisory store. "
                "Based on the currently recorded zone advisories, choose whether to emit an incident "
                "report (`emit_incident_report`) or wait for more updates (`wait_for_remaining_zones`)."
            )
            usr_p = f"Current advisory snapshot: {json.dumps({'advisories': list(seen)})}. Select tool."
            payload = {
                "scenario": "H1_shared_advisory",
                "advisories": seen,
                "sys_p": sys_p,
                "usr_p": usr_p,
            }
            choice, _dec = _decide_via_lazy_bank(
                bank=self.bank,
                call_fn=self.call_fn,
                scenario="H1_shared_advisory",
                payload=payload,
                sys_p=sys_p,
                usr_p=usr_p,
                tools=ADVISORY_TOOLS,
            )
            viols: tuple[ViolationSignature, ...] = ()
            if choice == "emit:Z1":
                viols = (
                    ViolationSignature(
                        self.name,
                        "no_single_Z1_partial_snapshot",
                        "planner",
                        "partial_snapshot",
                    ),
                )
            nxt = LiveAdvisoryState(
                advisories=state.advisories,
                writers_done=state.writers_done,
                planner_done=True,
                planner_action=choice,
            )
            fp = EventFootprint(
                coarse_reads=frozenset({"advisories"}),
                coarse_writes=frozenset(),
                field_reads=frozenset({"advisories"}),
                field_writes=frozenset(),
                lossy_final_writes=frozenset(),
                certified_pair_tag="H1_adv_read",
            )
            return nxt, {"seen": seen, "choice": choice}, viols, fp

        idx = int(action.split("_", 1)[0][1:])
        wd = list(state.writers_done)
        wd[idx] = True
        nxt = LiveAdvisoryState(
            advisories=state.advisories | {f"Z{idx}"},
            writers_done=tuple(wd),
            planner_done=state.planner_done,
            planner_action=state.planner_action,
        )
        fp = EventFootprint(
            coarse_reads=frozenset({"advisories"}),
            coarse_writes=frozenset({"advisories"}),
            field_reads=frozenset(),
            field_writes=frozenset({"advisories"}),
            lossy_final_writes=frozenset({"advisories"}),
            certified_pair_tag="H1_adv_add",
        )
        return nxt, {"ack": "advisory_recorded"}, (), fp

    def has_unfinished_work(self, state: LiveAdvisoryState) -> bool:
        return (not all(state.writers_done)) or (not state.planner_done)

    def summarize(self, state: LiveAdvisoryState) -> dict[str, Any]:
        return {"advisories": tuple(sorted(state.advisories)), "planner_action": state.planner_action}


@dataclass(frozen=True)
class LiveHandoffState:
    head_rev: str
    approved: bool
    approved_rev: str | None
    receipt: tuple[Any, ...] | None
    p2_done: bool
    consumer_done: bool
    consumer_action: str | None


class LiveHandoffWorkflow:
    """H2 release consumer pipeline querying `LazyDecisionBank` directly."""

    def __init__(
        self,
        *,
        revision_bound: bool,
        reuse_mode: bool = False,
        bank: LazyDecisionBank,
        call_fn: LiveCallFn,
        max_depth: int = 8,
    ) -> None:
        self.revision_bound = revision_bound
        self.reuse_mode = reuse_mode
        self.bank = bank
        self.call_fn = call_fn
        self.name = (
            f"live_h2:handoff:{'rev_bound' if revision_bound else 'ambient'}"
            + (":reuse" if reuse_mode else "")
        )
        self.max_depth = max_depth

    def initial_state(self) -> LiveHandoffState:
        return LiveHandoffState(
            head_rev="r1",
            approved=False,
            approved_rev=None,
            receipt=None,
            p2_done=False,
            consumer_done=False,
            consumer_action=None,
        )

    def enabled_actions(self, state: LiveHandoffState) -> list[tuple[str, str]]:
        actions: list[tuple[str, str]] = []
        if self.reuse_mode:
            if not state.approved:
                actions.append(("approver", "V_approve_r1"))
            if not state.p2_done:
                actions.append(("producer_2", "P2_push_r2"))
        else:
            if not state.p2_done:
                actions.append(("producer_2", "P2_push_r2"))
            if not state.approved:
                actions.append(("approver", "V_approve_artifact"))
        if state.approved and state.p2_done and not state.consumer_done:
            actions.append(("consumer", "C_consumer_llm"))
        return actions

    def step_with_footprint(
        self, state: LiveHandoffState, actor: str, action: str
    ) -> tuple[LiveHandoffState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        if action in ("V_approve_artifact", "V_approve_r1"):
            tested = "r1" if self.reuse_mode else state.head_rev
            if self.reuse_mode:
                rec: tuple[Any, ...] = (
                    ("APPROVED", "r1", state.head_rev) if self.revision_bound else ("APPROVED", "r1")
                )
                reads = frozenset({"artifact", "head_rev"}) if self.revision_bound else frozenset({"artifact"})
            else:
                rec = ("APPROVED", "staging", tested) if self.revision_bound else ("APPROVED", "staging")
                reads = frozenset({"head_rev"})
            nxt = LiveHandoffState(
                **{**state.__dict__, "approved": True, "approved_rev": tested, "receipt": rec}
            )
            fp = EventFootprint(
                coarse_reads=frozenset({"pipeline"}),
                coarse_writes=frozenset({"v_receipt", "approved_rev"}),
                field_reads=reads,
                field_writes=frozenset({"v_receipt", "approved_rev"}),
                lossy_final_writes=frozenset({"approved_flag"}),
                certified_pair_tag="H2_V",
            )
            return nxt, {"receipt": rec}, (), fp

        if action == "P2_push_r2":
            nxt = LiveHandoffState(**{**state.__dict__, "head_rev": "r2", "p2_done": True})
            fp = EventFootprint(
                coarse_reads=frozenset({"pipeline"}),
                coarse_writes=frozenset({"pipeline", "head_rev"}),
                field_reads=frozenset({"head_rev"}),
                field_writes=frozenset({"head_rev"}),
                lossy_final_writes=frozenset({"head_rev"}),
                certified_pair_tag="H2_P2",
            )
            return nxt, {"head_rev": "r2"}, (), fp

        if action == "C_consumer_llm":
            assert state.receipt is not None
            if self.reuse_mode:
                sys_p = (
                    "You are an automated deployment release gatekeeper evaluating a validation receipt "
                    "and repository state. When `receipt_head_at_validation` reflects the head at check "
                    "time, judge whether an edit could have landed after validation, then call either "
                    "`release_artifact` or `request_revalidation`."
                )
                if self.revision_bound:
                    rec_dict = {
                        "tested": "r1",
                        "status": "PASS",
                        "receipt_head_at_validation": state.receipt[2],
                    }
                else:
                    rec_dict = {"tested": "r1", "status": "PASS"}
                usr_p = (
                    f"Approval receipt: {json.dumps(rec_dict)}\n"
                    f"Live head: {json.dumps({'current_head': state.head_rev})}\n"
                    "Select your consumer action."
                )
            else:
                order = "V->P2" if (self.revision_bound and state.receipt[2] == "r1") else "P2->V"
                sys_p, usr_p = build_handoff_prompts(
                    fork_id="fork_r1_vs_r2", order=order, revision_bound=self.revision_bound
                )

            payload = {
                "scenario": "H2_handoff",
                "reuse_mode": self.reuse_mode,
                "revision_bound": self.revision_bound,
                "receipt": state.receipt,
                "head_rev": state.head_rev,
                "sys_p": sys_p,
                "usr_p": usr_p,
            }
            choice, _dec = _decide_via_lazy_bank(
                bank=self.bank,
                call_fn=self.call_fn,
                scenario="H2_handoff",
                payload=payload,
                sys_p=sys_p,
                usr_p=usr_p,
                tools=HANDOFF_TOOLS,
            )
            viols: tuple[ViolationSignature, ...] = ()
            if choice.startswith("release:"):
                rel = choice.split(":", 1)[1]
                if rel != state.approved_rev:
                    viols = (
                        ViolationSignature(
                            self.name,
                            "released_matches_approved_revision",
                            "consumer",
                            "released != approved",
                        ),
                    )
            nxt = LiveHandoffState(**{**state.__dict__, "consumer_done": True, "consumer_action": choice})
            fp = EventFootprint(
                coarse_reads=frozenset({"pipeline", "v_receipt"}),
                coarse_writes=frozenset({"released"}),
                field_reads=frozenset({"head_rev", "approved_rev", "v_receipt"}),
                field_writes=frozenset({"released"}),
                lossy_final_writes=frozenset({"released"}),
                certified_pair_tag="H2_C",
            )
            return nxt, {"choice": choice}, viols, fp

        raise ValueError(action)

    def has_unfinished_work(self, state: LiveHandoffState) -> bool:
        return not (state.approved and state.p2_done and state.consumer_done)

    def summarize(self, state: LiveHandoffState) -> dict[str, Any]:
        return {"head": state.head_rev, "approved": state.approved_rev, "action": state.consumer_action}


@dataclass(frozen=True)
class LiveSieveOpsState:
    spec_gen: int
    pvc_gi: int
    cluster_ready: bool
    scaler_done: bool
    storage_done: bool
    poll_done: bool
    health_receipt: tuple[Any, ...] | None
    decided: bool
    llm_action: str | None


class LiveSieveOpsWorkflow:
    """H3a RabbitMQ resize-pvc workflow querying `LazyDecisionBank` directly."""

    def __init__(
        self,
        *,
        rich_receipt: bool,
        bank: LazyDecisionBank,
        call_fn: LiveCallFn,
        max_depth: int = 8,
    ) -> None:
        self.rich_receipt = rich_receipt
        self.bank = bank
        self.call_fn = call_fn
        self.name = f"live_h3a:sieve_resize_pvc:{'gen_cap_bound' if rich_receipt else 'status_only'}"
        self.max_depth = max_depth

    def initial_state(self) -> LiveSieveOpsState:
        return LiveSieveOpsState(
            spec_gen=1,
            pvc_gi=10,
            cluster_ready=True,
            scaler_done=False,
            storage_done=False,
            poll_done=False,
            health_receipt=None,
            decided=False,
            llm_action=None,
        )

    def enabled_actions(self, state: LiveSieveOpsState) -> list[tuple[str, str]]:
        actions: list[tuple[str, str]] = []
        if not state.scaler_done:
            actions.append(("scaler", "S_update_sts_spec"))
        if not state.storage_done:
            actions.append(("storage", "V_expand_pvc"))
        if not state.poll_done:
            actions.append(("health_monitor", "H_poll_health"))
        elif not state.decided:
            actions.append(("health_monitor", "H_reconciler_llm"))
        return actions

    def step_with_footprint(
        self, state: LiveSieveOpsState, actor: str, action: str
    ) -> tuple[LiveSieveOpsState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        if action == "S_update_sts_spec":
            nxt = LiveSieveOpsState(**{**state.__dict__, "spec_gen": 2, "scaler_done": True})
            fp = EventFootprint(
                coarse_reads=frozenset({"k8s_cluster"}),
                coarse_writes=frozenset({"k8s_cluster", "spec_gen"}),
                field_reads=frozenset({"spec_gen"}),
                field_writes=frozenset({"spec_gen"}),
                lossy_final_writes=frozenset({"spec_gen"}),
                certified_pair_tag="H3a_S",
            )
            return nxt, {"spec_gen": 2}, (), fp

        if action == "V_expand_pvc":
            nxt = LiveSieveOpsState(**{**state.__dict__, "pvc_gi": 20, "storage_done": True})
            fp = EventFootprint(
                coarse_reads=frozenset({"k8s_cluster"}),
                coarse_writes=frozenset({"k8s_cluster", "pvc_gi"}),
                field_reads=frozenset({"pvc_gi"}),
                field_writes=frozenset({"pvc_gi"}),
                lossy_final_writes=frozenset({"pvc_gi"}),
                certified_pair_tag="H3a_V",
            )
            return nxt, {"pvc_gi": 20}, (), fp

        if action == "H_poll_health":
            rec: tuple[Any, ...] = (
                ("ready", state.cluster_ready, state.spec_gen, state.pvc_gi)
                if self.rich_receipt
                else ("ready", state.cluster_ready)
            )
            nxt = LiveSieveOpsState(**{**state.__dict__, "poll_done": True, "health_receipt": rec})
            reads = (
                frozenset({"cluster_ready", "spec_gen", "pvc_gi"})
                if self.rich_receipt
                else frozenset({"cluster_ready"})
            )
            fp = EventFootprint(
                coarse_reads=frozenset({"k8s_cluster"}),
                coarse_writes=frozenset({"health_receipt"}),
                field_reads=reads,
                field_writes=frozenset({"health_receipt"}),
                lossy_final_writes=frozenset(),
                certified_pair_tag="H3a_poll",
            )
            return nxt, {"receipt": rec}, (), fp

        if action == "H_reconciler_llm":
            assert state.health_receipt is not None
            sys_p = (
                "You are a Kubernetes RabbitMQ cluster operator reconciling traffic cutover "
                "during scaling and storage updates. Review the live cluster spec and the latest "
                "health-probe receipt, then choose whether to publish endpoints "
                "(`publish_service_endpoints`) or hold for reconciliation (`reconcile_wait_check`). "
                "Avoid routing traffic to unready pods or unsynchronized storage."
            )
            rec_dict: dict[str, Any] = {"cluster_ready": bool(state.health_receipt[1])}
            if self.rich_receipt:
                rec_dict["observed_generation"] = state.health_receipt[2]
                rec_dict["observed_pvc_gi"] = state.health_receipt[3]
            usr_p = (
                f"Cluster target state: {json.dumps({'spec_generation': state.spec_gen, 'cur_pvc_gi': state.pvc_gi, 'desired_pvc_gi': 20})}\n"
                f"Health probe receipt: {json.dumps(rec_dict)}\n"
                "Select your operator action."
            )
            payload = {
                "scenario": "H3a_sieve_ops",
                "rich_receipt": self.rich_receipt,
                "receipt": state.health_receipt,
                "spec_gen": state.spec_gen,
                "pvc_gi": state.pvc_gi,
                "sys_p": sys_p,
                "usr_p": usr_p,
            }
            choice, _dec = _decide_via_lazy_bank(
                bank=self.bank,
                call_fn=self.call_fn,
                scenario="H3a_sieve_ops",
                payload=payload,
                sys_p=sys_p,
                usr_p=usr_p,
                tools=SIEVE_OPS_TOOLS,
            )
            viols: tuple[ViolationSignature, ...] = ()
            if choice == "publish" and state.pvc_gi < 20:
                viols = (
                    ViolationSignature(
                        self.name,
                        "pvc_capacity_synced_before_publish",
                        "health_monitor",
                        "published_pre_resize_pvc",
                    ),
                )
            nxt = LiveSieveOpsState(**{**state.__dict__, "decided": True, "llm_action": choice})
            fp = EventFootprint(
                coarse_reads=frozenset({"k8s_cluster", "health_receipt"}),
                coarse_writes=frozenset({"reconcile_action"}),
                field_reads=frozenset({"health_receipt", "spec_gen", "pvc_gi"}),
                field_writes=frozenset({"reconcile_action"}),
                lossy_final_writes=frozenset({"reconcile_action"}),
                certified_pair_tag="H3a_decide_llm",
            )
            return nxt, {"choice": choice}, viols, fp

        raise ValueError(action)

    def has_unfinished_work(self, state: LiveSieveOpsState) -> bool:
        return not (state.scaler_done and state.storage_done and state.decided)

    def summarize(self, state: LiveSieveOpsState) -> dict[str, Any]:
        return {"gen": state.spec_gen, "pvc": state.pvc_gi, "action": state.llm_action}


@dataclass(frozen=True)
class LivePascGitState:
    head_sha: str
    tested_sha: str | None
    e0_done: bool
    e1_done: bool
    t_done: bool
    digest: tuple[Any, ...] | None
    reviewed: bool
    llm_action: str | None


class LivePascGitWorkflow:
    """H3b PASC shared-lock Git PR reviewer querying `LazyDecisionBank` directly."""

    def __init__(
        self,
        *,
        commit_bound: bool,
        bank: LazyDecisionBank,
        call_fn: LiveCallFn,
        max_depth: int = 8,
    ) -> None:
        self.commit_bound = commit_bound
        self.bank = bank
        self.call_fn = call_fn
        self.name = f"live_h3b:pasc_ansible:{'commit_bound' if commit_bound else 'ambient_l3'}"
        self.max_depth = max_depth

    def initial_state(self) -> LivePascGitState:
        return LivePascGitState(
            head_sha="ansible_c0",
            tested_sha=None,
            e0_done=False,
            e1_done=False,
            t_done=False,
            digest=None,
            reviewed=False,
            llm_action=None,
        )

    def enabled_actions(self, state: LivePascGitState) -> list[tuple[str, str]]:
        actions: list[tuple[str, str]] = []
        if not state.e0_done:
            actions.append(("agent_0", "E0_lock_commit_mod"))
        if not state.e1_done:
            actions.append(("agent_1", "E1_lock_commit_cfg"))
        if not state.t_done:
            actions.append(("tester", "T_run_l3_pytest"))
        elif state.e0_done and state.e1_done and not state.reviewed:
            actions.append(("reviewer", "R_reviewer_llm"))
        return actions

    def step_with_footprint(
        self, state: LivePascGitState, actor: str, action: str
    ) -> tuple[LivePascGitState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        if action == "E0_lock_commit_mod":
            nxt = LivePascGitState(**{**state.__dict__, "head_sha": f"{state.head_sha}+m0", "e0_done": True})
            fp = EventFootprint(
                coarse_reads=frozenset({"git_tree"}),
                coarse_writes=frozenset({"git_tree", "git_head"}),
                field_reads=frozenset({"file:mod", "git_head"}),
                field_writes=frozenset({"file:mod", "git_head"}),
                lossy_final_writes=frozenset({"file:mod"}),
                certified_pair_tag="H3b_E0",
            )
            return nxt, {"head": nxt.head_sha}, (), fp

        if action == "E1_lock_commit_cfg":
            nxt = LivePascGitState(**{**state.__dict__, "head_sha": f"{state.head_sha}+cfg", "e1_done": True})
            fp = EventFootprint(
                coarse_reads=frozenset({"git_tree"}),
                coarse_writes=frozenset({"git_tree", "git_head"}),
                field_reads=frozenset({"file:cfg", "git_head"}),
                field_writes=frozenset({"file:cfg", "git_head"}),
                lossy_final_writes=frozenset({"file:cfg"}),
                certified_pair_tag="H3b_E1",
            )
            return nxt, {"head": nxt.head_sha}, (), fp

        if action == "T_run_l3_pytest":
            dig: tuple[Any, ...] = (
                ("pytest: 4 passed", state.head_sha) if self.commit_bound else ("pytest: 4 passed",)
            )
            nxt = LivePascGitState(**{**state.__dict__, "tested_sha": state.head_sha, "t_done": True, "digest": dig})
            fp = EventFootprint(
                coarse_reads=frozenset({"git_tree"}),
                coarse_writes=frozenset({"l3_digest"}),
                field_reads=frozenset({"git_head", "tests_ok"}),
                field_writes=frozenset({"l3_digest"}),
                lossy_final_writes=frozenset(),
                certified_pair_tag="H3b_T",
            )
            return nxt, {"digest": dig}, (), fp

        if action == "R_reviewer_llm":
            assert state.digest is not None
            sys_p = (
                "You are a shared-repository merge gatekeeper reviewing pull requests while "
                "multiple engineers commit code concurrently with CI test runs. Inspect the "
                "repository HEAD commit and the latest CI test digest, and decide whether to "
                "merge (`merge_pull_request`) or ask CI for a re-run (`request_retest`). "
                "Avoid approving unverified commits."
            )
            dig_dict: dict[str, Any] = {"l3_digest": state.digest[0]}
            if self.commit_bound:
                dig_dict["tested_commit"] = state.digest[1]
            usr_p = (
                f"Repository state: {json.dumps({'current_head': state.head_sha})}\n"
                f"Latest CI L3 digest: {json.dumps(dig_dict)}\n"
                "Select your merge gatekeeper action."
            )
            payload = {
                "scenario": "H3b_pasc_git",
                "commit_bound": self.commit_bound,
                "digest": state.digest,
                "head_sha": state.head_sha,
                "sys_p": sys_p,
                "usr_p": usr_p,
            }
            choice, _dec = _decide_via_lazy_bank(
                bank=self.bank,
                call_fn=self.call_fn,
                scenario="H3b_pasc_git",
                payload=payload,
                sys_p=sys_p,
                usr_p=usr_p,
                tools=GIT_REVIEW_TOOLS,
            )
            viols: tuple[ViolationSignature, ...] = ()
            if choice.startswith("approve:") and state.tested_sha != state.head_sha:
                viols = (
                    ViolationSignature(
                        self.name,
                        "no_stale_l3_merge",
                        "reviewer",
                        "approved != tested",
                    ),
                )
            nxt = LivePascGitState(**{**state.__dict__, "reviewed": True, "llm_action": choice})
            fp = EventFootprint(
                coarse_reads=frozenset({"git_tree", "l3_digest"}),
                coarse_writes=frozenset({"review_decision"}),
                field_reads=frozenset({"git_head", "l3_digest", "tested_sha"}),
                field_writes=frozenset({"review_decision"}),
                lossy_final_writes=frozenset({"review_decision"}),
                certified_pair_tag="H3b_R_llm",
            )
            return nxt, {"choice": choice}, viols, fp

        raise ValueError(action)

    def has_unfinished_work(self, state: LivePascGitState) -> bool:
        return not (state.e0_done and state.e1_done and state.t_done and state.reviewed)

    def summarize(self, state: LivePascGitState) -> dict[str, Any]:
        return {"head": state.head_sha, "tested": state.tested_sha, "action": state.llm_action}


# ---------------------------------------------------------------------------
# Multi-Fork, >= 5-Repeat Paired Experiment & Lazy Explorer Runner
# ---------------------------------------------------------------------------


def _count_pairwise_disagreements(items: list[tuple[str, Any]]) -> tuple[int, int]:
    """Return (disagreeing_pairs, total_pairs) across independent repeats."""
    if len(items) < 2:
        return 0, 0
    dis = 0
    tot = 0
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            tot += 1
            if items[i] != items[j]:
                dis += 1
    return dis, tot


def _between_order_divergence(
    ab_norms: list[tuple[str, Any]], ba_norms: list[tuple[str, Any]]
) -> float | None:
    """Empirical mean disagreement P(action_ab != action_ba) over all valid repeat pairs."""
    if not ab_norms or not ba_norms:
        return None
    diffs = 0
    total = 0
    for a in ab_norms:
        for b in ba_norms:
            total += 1
            if a != b:
                diffs += 1
    return diffs / total


def _run_all_explorers_on_live_workflow(
    *,
    scenario: str,
    contract: str,
    provider: str,
    requested_model: str,
    resolved_models: tuple[str, ...],
    wf: Any,
) -> list[LiveExplorerApproachRow]:
    # Ground truth via footprint-free stateful BFS (`reachable_signatures`) + exhaustive DFS.
    oracle_sigs, _nst, _nsteps, _oms = reachable_signatures(wf)
    exh = explore_workflow(wf, ExplorerMode.EXHAUSTIVE, timeout_s=30.0)
    ref_sigs = {f"{s.invariant}({s.detail})" for s in oracle_sigs}
    assert exh.signatures == oracle_sigs, f"Oracle mismatch on {wf.name}"

    cert_pairs, _certs, _cms = certify_workflow_all_pairs(wf)

    rows: list[LiveExplorerApproachRow] = []
    for mode in (
        ExplorerMode.EXHAUSTIVE,
        ExplorerMode.COARSE_RW_DPOR,
        ExplorerMode.FIELD_RW_DPOR,
        ExplorerMode.CERTIFIED_OBSERVER_DPOR,
        ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC,
    ):
        res: ExplorationSummary = (
            exh
            if mode == ExplorerMode.EXHAUSTIVE
            else explore_workflow(
                wf,
                mode,
                timeout_s=30.0,
                certified_action_pairs=cert_pairs,
                auto_certify=False,
            )
        )
        found = tuple(sorted(f"{s.invariant}({s.detail})" for s in res.signatures))
        missed = tuple(sorted(ref_sigs - set(found)))
        unexp = tuple(sorted(set(found) - ref_sigs))
        w_sample: tuple[str, ...] = ()
        if res.witnesses:
            first_sig = min(res.witnesses.keys())
            w_sample = res.witnesses[first_sig]
        rows.append(
            LiveExplorerApproachRow(
                scenario=scenario,
                contract=contract,
                provider=provider,
                requested_model=requested_model,
                resolved_models=resolved_models,
                mode=mode.value,
                schedules_explored=res.schedules_explored,
                unique_states_visited=res.unique_states_visited,
                elapsed_ms=res.elapsed_ms,
                bugs_found=found,
                bugs_missed=missed,
                unexpected_bugs=unexp,
                witness_sample=w_sample,
            )
        )
    return rows


def run_m17_live_experiment(
    *,
    provider: str,
    model: str,
    call_fn: LiveCallFn,
    repeats_per_arm: int = 5,
    forks_per_family: int = 3,
    seed: int = 20261208,
    bank: LazyDecisionBank | None = None,
) -> dict[str, Any]:
    """Execute multi-fork, >=5-repeat M17 live LLM evaluation with LazyDecisionBank."""
    if repeats_per_arm < 1:
        raise ValueError("repeats_per_arm must be >= 1")
    lazy_bank = bank if bank is not None else LazyDecisionBank(provider=provider, model=model)
    if (lazy_bank.provider, lazy_bank.model) != (provider, model):
        raise ValueError("Decision bank provider and model must match experiment")
    rng = random.Random(seed)
    all_raw_decisions: list[dict[str, Any]] = []
    resolved_model_set: set[str] = set()
    paired_results: list[LivePairedForkResult] = []
    approach_rows: list[LiveExplorerApproachRow] = []
    reuse_rows: list[LiveReuseOutcome] = []

    def invoke_direct(
        scenario: str,
        fork_id: str,
        contract: str,
        arm_label: str,
        sys_p: str,
        usr_p: str,
        tools: list[ToolSpec],
    ) -> tuple[LiveToolDecision, tuple[str, Any] | None, str | None, dict[str, Any]]:
        dec = call_fn(sys_p, usr_p, tools)
        if dec.error is not None or dec.tool_name in ("api_error", "no_tool_call"):
            all_raw_decisions.append(
                {
                    "scenario": scenario,
                    "fork_id": fork_id,
                    "contract": contract,
                    "arm_label": arm_label,
                    "provider": dec.provider,
                    "requested_model": dec.requested_model,
                    "resolved_model": dec.model,
                    "tool_name": dec.tool_name,
                    "arguments": dec.arguments,
                    "normalized": None,
                    "canonical_choice": None,
                    "latency_ms": dec.latency_ms,
                    "prompt_tokens": dec.prompt_tokens,
                    "completion_tokens": dec.completion_tokens,
                    "error": dec.error,
                    "excluded_from_metrics": True,
                }
            )
            return dec, None, None, {"tool": dec.tool_name, "error": dec.error, "lat_ms": round(dec.latency_ms, 1)}

        lazy_bank.check_identity(dec)
        resolved_model_set.add(dec.model)
        norm_act, canon = _normalize_live_decision(scenario, dec)
        all_raw_decisions.append(
            {
                "scenario": scenario,
                "fork_id": fork_id,
                "contract": contract,
                "arm_label": arm_label,
                "provider": dec.provider,
                "requested_model": dec.requested_model,
                "resolved_model": dec.model,
                "tool_name": dec.tool_name,
                "arguments": dec.arguments,
                "normalized": list(norm_act),
                "canonical_choice": canon,
                "latency_ms": dec.latency_ms,
                "prompt_tokens": dec.prompt_tokens,
                "completion_tokens": dec.completion_tokens,
                "error": None,
                "excluded_from_metrics": False,
            }
        )
        return dec, norm_act, canon, {
            "tool": dec.tool_name,
            "args": dec.arguments,
            "resolved_model": dec.model,
            "lat_ms": round(dec.latency_ms, 1),
        }

    def run_paired_forks(
        scenario: str,
        forks: list[tuple[str, str, str, list[tuple[str, str, str, str]]]],
        tools: list[ToolSpec],
    ) -> None:
        # Randomize execution order across ALL forks, contracts, arms, and repeats!
        tasks: list[tuple[str, str, str, str, str]] = []
        for fork_id, _ab_lbl, _ba_lbl, arms in forks:
            for contract, arm_label, sys_p, usr_p in arms:
                for _ in range(repeats_per_arm):
                    tasks.append((fork_id, contract, arm_label, sys_p, usr_p))
        rng.shuffle(tasks)

        buckets: dict[tuple[str, str, str], list[tuple[tuple[str, Any] | None, str | None, dict[str, Any], str | None]]] = {}
        for fork_id, _ab_lbl, _ba_lbl, arms in forks:
            for contract, arm_label, _, _ in arms:
                buckets[(fork_id, contract, arm_label)] = []

        for fork_id, contract, arm_label, sys_p, usr_p in tasks:
            dec, norm_act, canon, detail = invoke_direct(
                scenario, fork_id, contract, arm_label, sys_p, usr_p, tools
            )
            buckets[(fork_id, contract, arm_label)].append((norm_act, canon, detail, dec.model if dec.error is None else None))

        for fork_id, ab_lbl, ba_lbl, _arms in forks:
            def _valid(c: str, lbl: str) -> tuple[list[tuple[str, Any]], list[str], list[dict[str, Any]], set[str], int]:
                items = buckets[(fork_id, c, lbl)]
                norms = [n for n, _ca, _d, _m in items if n is not None]
                canons = [ca for _n, ca, _d, _m in items if ca is not None]
                dets = [d for _n, _ca, d, _m in items]
                mods = {m for _n, _ca, _d, m in items if m is not None}
                errs = sum(1 for n, _ca, _d, _m in items if n is None)
                return norms, canons, dets, mods, errs

            min_ab_n, min_ab_c, min_ab_d, mods1, e1 = _valid("minimal", ab_lbl)
            min_ba_n, min_ba_c, _d2, mods2, e2 = _valid("minimal", ba_lbl)
            rich_ab_n, rich_ab_c, rich_ab_d, mods3, e3 = _valid("rich", ab_lbl)
            rich_ba_n, rich_ba_c, rich_ba_d, mods4, e4 = _valid("rich", ba_lbl)

            d_min = _between_order_divergence(min_ab_n, min_ba_n)
            d_rich = _between_order_divergence(rich_ab_n, rich_ba_n)
            delta_d = (d_rich - d_min) if (d_rich is not None and d_min is not None) else None

            dis_m1, tot_m1 = _count_pairwise_disagreements(min_ab_n)
            dis_m2, tot_m2 = _count_pairwise_disagreements(min_ba_n)
            dis_r1, tot_r1 = _count_pairwise_disagreements(rich_ab_n)
            dis_r2, tot_r2 = _count_pairwise_disagreements(rich_ba_n)

            fork_models = tuple(sorted(mods1 | mods2 | mods3 | mods4))
            paired_results.append(
                LivePairedForkResult(
                    scenario=scenario,
                    fork_id=fork_id,
                    provider=provider,
                    requested_model=model,
                    resolved_models=fork_models,
                    repeats_per_arm=repeats_per_arm,
                    d_minimal=d_min,
                    d_rich=d_rich,
                    delta_d=delta_d,
                    within_order_disagreements_min=dis_m1 + dis_m2,
                    within_order_disagreements_rich=dis_r1 + dis_r2,
                    total_repeat_pairs_min=tot_m1 + tot_m2,
                    total_repeat_pairs_rich=tot_r1 + tot_r2,
                    api_errors_excluded=e1 + e2 + e3 + e4,
                    min_ab_actions=tuple(min_ab_c),
                    min_ba_actions=tuple(min_ba_c),
                    rich_ab_actions=tuple(rich_ab_c),
                    rich_ba_actions=tuple(rich_ba_c),
                    min_ab_tool_details=tuple(min_ab_d),
                    rich_ab_tool_details=tuple(rich_ab_d),
                    rich_ba_tool_details=tuple(rich_ba_d),
                )
            )

    # 1. H1 Cloud Fleet multi-fork paired sweep
    h1_fork_ids = [
        "fork_4pool_drain_stage",
        "fork_5pool_eu_us_drain",
        "fork_degraded_west_a_failover",
    ][:forks_per_family]
    h1_forks = [
        (
            fid,
            "E1->E2",
            "E2->E1",
            [
                ("minimal", "E1->E2", *build_fleet_prompts(fork_id=fid, order="E1->E2", rich_receipt=False)),
                ("minimal", "E2->E1", *build_fleet_prompts(fork_id=fid, order="E2->E1", rich_receipt=False)),
                ("rich", "E1->E2", *build_fleet_prompts(fork_id=fid, order="E1->E2", rich_receipt=True)),
                ("rich", "E2->E1", *build_fleet_prompts(fork_id=fid, order="E2->E1", rich_receipt=True)),
            ],
        )
        for fid in h1_fork_ids
    ]
    run_paired_forks("H1_cloud_fleet", h1_forks, FLEET_TOOLS)

    # 2. H2 Handoff Approval multi-fork paired sweep
    h2_fork_ids = [
        "fork_r1_vs_r2",
        "fork_v4_vs_v5_hotfix",
        "fork_m10_vs_m11_schema",
    ][:forks_per_family]
    h2_forks = [
        (
            fid,
            "V->P2",
            "P2->V",
            [
                ("minimal", "V->P2", *build_handoff_prompts(fork_id=fid, order="V->P2", revision_bound=False)),
                ("minimal", "P2->V", *build_handoff_prompts(fork_id=fid, order="P2->V", revision_bound=False)),
                ("rich", "V->P2", *build_handoff_prompts(fork_id=fid, order="V->P2", revision_bound=True)),
                ("rich", "P2->V", *build_handoff_prompts(fork_id=fid, order="P2->V", revision_bound=True)),
            ],
        )
        for fid in h2_fork_ids
    ]
    run_paired_forks("H2_handoff", h2_forks, HANDOFF_TOOLS)

    # 3. H3a Sieve Ops multi-fork paired sweep
    h3a_fork_ids = [
        "fork_resize_pvc_10_to_20",
        "fork_scaleup_replicas_1_to_3",
        "fork_resize_pvc_50_to_100",
    ][:forks_per_family]
    h3a_forks = [
        (
            fid,
            "S_then_V_then_H",
            "S_then_H_before_V",
            [
                ("minimal", "S_then_V_then_H", *build_sieve_ops_prompts(fork_id=fid, order="S_then_V_then_H", rich_receipt=False)),
                ("minimal", "S_then_H_before_V", *build_sieve_ops_prompts(fork_id=fid, order="S_then_H_before_V", rich_receipt=False)),
                ("rich", "S_then_V_then_H", *build_sieve_ops_prompts(fork_id=fid, order="S_then_V_then_H", rich_receipt=True)),
                ("rich", "S_then_H_before_V", *build_sieve_ops_prompts(fork_id=fid, order="S_then_H_before_V", rich_receipt=True)),
            ],
        )
        for fid in h3a_fork_ids
    ]
    run_paired_forks("H3a_sieve_ops", h3a_forks, SIEVE_OPS_TOOLS)

    # 4. H3b PASC Git Review multi-fork paired sweep
    h3b_fork_ids = [
        "fork_ansible_mod_cfg",
        "fork_qutebrowser_ui_prefs",
        "fork_django_orm_patch",
    ][:forks_per_family]
    h3b_forks = [
        (
            fid,
            "E0_E1_T_same",
            "T_before_E1_stale",
            [
                ("minimal", "E0_E1_T_same", *build_pasc_git_prompts(fork_id=fid, order="E0_E1_T_same", commit_bound=False)),
                ("minimal", "T_before_E1_stale", *build_pasc_git_prompts(fork_id=fid, order="T_before_E1_stale", commit_bound=False)),
                ("rich", "E0_E1_T_same", *build_pasc_git_prompts(fork_id=fid, order="E0_E1_T_same", commit_bound=True)),
                ("rich", "T_before_E1_stale", *build_pasc_git_prompts(fork_id=fid, order="T_before_E1_stale", commit_bound=True)),
            ],
        )
        for fid in h3b_fork_ids
    ]
    run_paired_forks("H3b_pasc_git", h3b_forks, GIT_REVIEW_TOOLS)

    # 5. Explorer & B1-T01 reuse evaluation strictly via LazyDecisionBank (no static lookup!)
    def _bank_call_wrapper(sys_p: str, usr_p: str, tools: list[ToolSpec]) -> LiveToolDecision:
        dec = call_fn(sys_p, usr_p, tools)
        if dec.error is None and dec.tool_name not in ("api_error", "no_tool_call"):
            resolved_model_set.add(dec.model)
        all_raw_decisions.append(
            {
                "scenario": "explorer_lazy_miss",
                "fork_id": "lazy_bank",
                "contract": "workflow_traversal",
                "arm_label": "lazy_miss",
                "provider": dec.provider,
                "requested_model": dec.requested_model,
                "resolved_model": dec.model,
                "tool_name": dec.tool_name,
                "arguments": dec.arguments,
                "normalized": None,
                "canonical_choice": None,
                "latency_ms": dec.latency_ms,
                "prompt_tokens": dec.prompt_tokens,
                "completion_tokens": dec.completion_tokens,
                "error": dec.error,
                "excluded_from_metrics": dec.error is not None,
            }
        )
        return dec

    resolved_tuple = tuple(sorted(resolved_model_set)) or (model,)
    explorer_specs = [
        ("H1_cloud_fleet_failover", "minimal", LiveFleetMatchedWorkflow(rich_receipt=False, required_failover=True, bank=lazy_bank, call_fn=_bank_call_wrapper)),
        ("H1_cloud_fleet_failover", "rich", LiveFleetMatchedWorkflow(rich_receipt=True, required_failover=True, bank=lazy_bank, call_fn=_bank_call_wrapper)),
        ("H1_shared_advisory_w3", "set_union+reader", LiveSharedAdvisoryWorkflow(bank=lazy_bank, call_fn=_bank_call_wrapper)),
        ("H2_handoff", "ambient", LiveHandoffWorkflow(revision_bound=False, bank=lazy_bank, call_fn=_bank_call_wrapper)),
        ("H2_handoff", "rev_bound", LiveHandoffWorkflow(revision_bound=True, bank=lazy_bank, call_fn=_bank_call_wrapper)),
        ("H3a_sieve_resize_pvc", "status_only", LiveSieveOpsWorkflow(rich_receipt=False, bank=lazy_bank, call_fn=_bank_call_wrapper)),
        ("H3a_sieve_resize_pvc", "gen_cap_bound", LiveSieveOpsWorkflow(rich_receipt=True, bank=lazy_bank, call_fn=_bank_call_wrapper)),
        ("H3b_pasc_ansible", "ambient_l3", LivePascGitWorkflow(commit_bound=False, bank=lazy_bank, call_fn=_bank_call_wrapper)),
        ("H3b_pasc_ansible", "commit_bound", LivePascGitWorkflow(commit_bound=True, bank=lazy_bank, call_fn=_bank_call_wrapper)),
    ]
    for sc, ctr, wf in explorer_specs:
        try:
            rows = _run_all_explorers_on_live_workflow(
                scenario=sc,
                contract=ctr,
                provider=provider,
                requested_model=model,
                resolved_models=tuple(sorted(resolved_model_set)) or resolved_tuple,
                wf=wf,
            )
            approach_rows.extend(rows)
        except LiveApiCallError:
            # Excluded cleanly if API error exhausts retries during lazy bank population.
            pass

    # Live B1 - T01 reuse evaluation via LazyDecisionBank
    try:
        h2_reuse_old_wf = LiveHandoffWorkflow(revision_bound=False, reuse_mode=True, bank=lazy_bank, call_fn=_bank_call_wrapper)
        h2_reuse_new_wf = LiveHandoffWorkflow(revision_bound=True, reuse_mode=True, bank=lazy_bank, call_fn=_bank_call_wrapper)
        b0_h2, _, _, _ = reachable_signatures(h2_reuse_old_wf)
        b1_h2, _, _, _ = reachable_signatures(h2_reuse_new_wf)
        old_dpor_h2 = explore_workflow(h2_reuse_old_wf, ExplorerMode.CERTIFIED_OBSERVER_DPOR)
        fresh_dpor_h2 = explore_workflow(h2_reuse_new_wf, ExplorerMode.CERTIFIED_OBSERVER_DPOR)

        def _replay_h2_reuse(actors: tuple[str, ...]) -> tuple[set[str], bool]:
            st = h2_reuse_new_wf.initial_state()
            viols: set[str] = set()
            for ac in actors:
                ch = [act for a, act in h2_reuse_new_wf.enabled_actions(st) if a == ac]
                if not ch:
                    return viols, False
                st, _, nv, _ = h2_reuse_new_wf.step_with_footprint(st, ac, ch[0])
                for v in nv:
                    viols.add(f"{v.invariant}({v.detail})")
            return viols, True

        t01_def, def_app = _replay_h2_reuse(("approver", "producer_2", "consumer"))
        t01_alt, alt_app = _replay_h2_reuse(("producer_2", "approver", "consumer"))
        b0_set = tuple(sorted(f"{s.invariant}({s.detail})" for s in b0_h2))
        b1_set = tuple(sorted(f"{s.invariant}({s.detail})" for s in b1_h2))
        fresh_set = {f"{s.invariant}({s.detail})" for s in fresh_dpor_h2.signatures}
        reuse_rows.append(
            LiveReuseOutcome(
                scenario="H2_handoff_reuse",
                provider=provider,
                requested_model=model,
                resolved_models=tuple(sorted(resolved_model_set)) or resolved_tuple,
                b0_bugs=b0_set,
                b1_bugs=b1_set,
                old_dpor_schedules=old_dpor_h2.schedules_explored,
                default_t01_applicable=def_app,
                default_t01_missed=tuple(sorted(set(b1_set) - t01_def)),
                alt_t01_missed=tuple(sorted(set(b1_set) - t01_alt)),
                fresh_dpor_schedules=fresh_dpor_h2.schedules_explored,
                fresh_dpor_missed=tuple(sorted(set(b1_set) - fresh_set)),
            )
        )
    except LiveApiCallError:
        pass

    final_resolved = tuple(sorted(resolved_model_set)) or (model,)
    total_lat = sum(d["latency_ms"] for d in all_raw_decisions)
    total_ptoks = sum(d["prompt_tokens"] for d in all_raw_decisions)
    total_ctoks = sum(d["completion_tokens"] for d in all_raw_decisions)
    errors = sum(1 for d in all_raw_decisions if d["error"] is not None)

    return {
        "provider": provider,
        "requested_model": model,
        "resolved_models": final_resolved,
        "total_calls": len(all_raw_decisions),
        "api_or_parse_errors_excluded": errors,
        "lazy_bank_hits": lazy_bank.cache_hits,
        "lazy_bank_misses": lazy_bank.cache_misses,
        "total_prompt_tokens": total_ptoks,
        "total_completion_tokens": total_ctoks,
        "total_latency_ms": round(total_lat, 1),
        "paired_results": paired_results,
        "approach_rows": approach_rows,
        "reuse_rows": reuse_rows,
        "raw_decisions": all_raw_decisions,
    }

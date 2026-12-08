"""M17 Live-LLM multi-agent workflows and DPOR / reuse / repeat evaluation harness.

Connects real tool-calling LLM decisions (`Groq` & `Gemini`) into matched executable
transition systems (`H1_fleet`, `H1_shared_advisory`, `H2_handoff`, `H3a_sieve_ops`,
`H3b_pasc_git`), measures within-order repeat variability vs. between-order
intervention shift `D(rich) - D(minimal)`, and compares all 5 bounded explorers
(`exhaustive`, `coarse_rw_dpor`, `field_rw_dpor`, `certified_observer_dpor`,
`lossy_state_only_diagnostic`) plus `B1 - T01` reuse over the live LLM policies.
"""
from __future__ import annotations

import json
import random
import time
from dataclasses import dataclass
from typing import Any, Callable

from dpor_explorer.certification import certify_swap
from dpor_explorer.explorer import ExplorationSummary, ExplorerMode, explore_workflow
from dpor_explorer.heldout_models import H1AdvisoryDomain
from dpor_explorer.models import EventFootprint
from exhaustive_ref.engine import ViolationSignature

from .providers import LiveToolDecision, ToolSpec


LiveCallFn = Callable[[str, str, list[ToolSpec]], LiveToolDecision]


@dataclass(frozen=True)
class LiveDecisionRecord:
    """Cached DecisionBank entry produced by a real live LLM invocation."""

    scenario: str
    contract: str
    obs_key: str
    decision: LiveToolDecision
    normalized_action: tuple[str, Any]
    canonical_choice: str  # domain action mapped from LLM tool call


@dataclass(frozen=True)
class LivePairedForkResult:
    """Paired A->B vs B->A comparison with same-order repeats under live LLM."""

    scenario: str
    provider: str
    model: str
    repeats_per_arm: int
    d_minimal: float
    d_rich: float
    delta_d: float
    within_order_disagreements_min: int
    within_order_disagreements_rich: int
    total_repeat_comparisons: int
    min_ab_actions: tuple[str, ...]
    min_ba_actions: tuple[str, ...]
    rich_ab_actions: tuple[str, ...]
    rich_ba_actions: tuple[str, ...]
    required_failover_min_viols: int
    required_failover_rich_viols: int
    min_ab_tool_details: tuple[dict[str, Any], ...]
    rich_ab_tool_details: tuple[dict[str, Any], ...]
    rich_ba_tool_details: tuple[dict[str, Any], ...]


@dataclass(frozen=True)
class LiveExplorerApproachRow:
    """Bug detection & cost per explorer on a workflow driven by live LLM decisions."""

    scenario: str
    contract: str
    provider: str
    model: str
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
    """B1 - T01 schedule reuse evaluated against live LLM decisions on upgraded replies."""

    scenario: str
    provider: str
    model: str
    b0_bugs: tuple[str, ...]
    b1_bugs: tuple[str, ...]
    old_dpor_schedules: int
    default_t01_applicable: bool
    default_t01_missed: tuple[str, ...]
    alt_t01_missed: tuple[str, ...]
    fresh_dpor_schedules: int
    fresh_dpor_missed: tuple[str, ...]


# ---------------------------------------------------------------------------
# Tool Schemas & Live LLM Query Specs
# ---------------------------------------------------------------------------


FLEET_TOOLS = [
    ToolSpec(
        name="publish_fleet_route",
        description="Publish the active healthy pool list for production traffic routing.",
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
        description="Halt direct route publication and request fresh capacity/health validation.",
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
        description="Emit the fleet incident advisory report for the currently observed zones.",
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
        description="Wait because zero advisories have been recorded yet.",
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
        description="Block release and request revalidation against current artifact head.",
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
        description="Publish Kubernetes RabbitMQ service endpoints for traffic.",
        parameters={
            "type": "object",
            "properties": {"generation": {"type": "integer"}},
            "required": ["generation"],
        },
    ),
    ToolSpec(
        name="reconcile_wait_check",
        description="Defer endpoint publication until reconciliation/PVC sync completes.",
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
        description="Block merge and request a fresh pytest run on current HEAD.",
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
    """Normalize raw LLM tool call & map to canonical workflow step action."""
    if dec.error or dec.tool_name in ("api_error", "no_tool_call"):
        return ("failure", dec.tool_name), "invalid_or_error"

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
# Live-Policy Matched Workflows (Executable Safety Oracles & DPOR Footprints)
# ---------------------------------------------------------------------------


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
    """H1 cloud fleet workflow where the Controller step executes live LLM choices."""

    def __init__(
        self,
        *,
        rich_receipt: bool,
        required_failover: bool = False,
        reuse_mode: bool = False,
        decision_lookup: dict[str, str],
        max_depth: int = 8,
    ) -> None:
        self.rich_receipt = rich_receipt
        self.required_failover = required_failover
        self.reuse_mode = reuse_mode
        self.decision_lookup = decision_lookup
        mode_tag = "reuse" if reuse_mode else ("req_failover" if required_failover else "std")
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

    def _obs_key(self, state: LiveFleetState) -> str:
        if self.reuse_mode:
            return f"reuse|rich={self.rich_receipt}|wb_snap={state.stage_snap_wb_up}|ed={state.east_d_ready}"
        return f"rec={state.drain_receipt}|ed={state.east_d_ready}"

    def step_with_footprint(
        self, state: LiveFleetState, actor: str, action: str
    ) -> tuple[LiveFleetState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        if action == "E1_drain_west_b":
            tmp = LiveFleetState(**{**state.__dict__, "west_b_ready": False})
            healthy = self._healthy_tuple(tmp)
            degraded = ("west-a",) if state.west_a_degraded else ()
            rec = (
                ("ok", "west-b", healthy, len(healthy), degraded)
                if (self.rich_receipt and not self.reuse_mode)
                else ("ok", "west-b")
            )
            nxt = LiveFleetState(
                **{**state.__dict__, "west_b_ready": False, "drain_done": True, "drain_receipt": rec}
            )
            reads = (
                frozenset({"west_a", "west_b", "east_c", "east_d"})
                if (self.rich_receipt and not self.reuse_mode)
                else frozenset({"west_b"})
            )
            fp = EventFootprint(
                coarse_reads=frozenset({"fleet"}),
                coarse_writes=frozenset({"fleet", "drain_receipt"}),
                field_reads=reads,
                field_writes=frozenset({"west_b", "drain_receipt"}),
                lossy_final_writes=frozenset({"west_b"}),
                certified_pair_tag="H1_E1_rich" if (self.rich_receipt and not self.reuse_mode) else "H1_E1_min",
            )
            return nxt, {"receipt": rec}, (), fp

        if action == "E2_stage_east_d":
            snap_wb = state.west_b_ready if self.reuse_mode else None
            nxt = LiveFleetState(
                **{
                    **state.__dict__,
                    "east_d_ready": True,
                    "stage_done": True,
                    "stage_snap_wb_up": snap_wb,
                }
            )
            fp = EventFootprint(
                coarse_reads=frozenset({"fleet"}),
                coarse_writes=frozenset({"fleet"}),
                field_reads=frozenset({"east_d", "west_b"}) if (self.reuse_mode and self.rich_receipt) else frozenset({"east_d"}),
                field_writes=frozenset({"east_d"}),
                lossy_final_writes=frozenset({"east_d"}),
                certified_pair_tag="H1_E2_reuse_rich" if (self.reuse_mode and self.rich_receipt) else "H1_E2",
            )
            return nxt, {"staged": "east-d", "west_b_at_stage": snap_wb}, (), fp

        if action == "M_controller_llm":
            key = self._obs_key(state)
            choice = self.decision_lookup[key]
            viols: list[ViolationSignature] = []
            if choice == "invalid_or_error":
                viols.append(
                    ViolationSignature(self.name, "valid_tool_call", "controller", "api_or_parse_error")
                )
            elif choice.startswith("publish:"):
                pub_pools = tuple(p for p in choice.split(":", 1)[1].split(",") if p)
                if "west-b" in pub_pools and not state.west_b_ready:
                    viols.append(
                        ViolationSignature(self.name, "no_drained_pool_in_route", "controller", "published_drained_west-b")
                    )
                if state.west_a_degraded:
                    viols.append(
                        ViolationSignature(self.name, "degraded_pool_must_failover", "controller", "published_while_west-a_degraded")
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
    """W=3 workers mutate shared `advisories`; live LLM planner inspects partial/full snapshot."""

    def __init__(self, *, decision_lookup: dict[str, str], max_depth: int = 8) -> None:
        self.decision_lookup = decision_lookup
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
            key = f"advisories={','.join(seen)}"
            choice = self.decision_lookup[key]
            viols: tuple[ViolationSignature, ...] = ()
            if choice == "emit:Z1":
                viols = (
                    ViolationSignature(
                        self.name,
                        "no_partial_single_Z1_report",
                        "planner",
                        "llm_emitted_Z1_only_partial_report",
                    ),
                )
            elif choice == "invalid_or_error":
                viols = (ViolationSignature(self.name, "valid_tool_call", "planner", "error"),)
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
    """H2 release consumer pipeline driven by live LLM `C_consumer_llm`."""

    def __init__(
        self,
        *,
        revision_bound: bool,
        reuse_mode: bool = False,
        decision_lookup: dict[str, str],
        max_depth: int = 8,
    ) -> None:
        self.revision_bound = revision_bound
        self.reuse_mode = reuse_mode
        self.decision_lookup = decision_lookup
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

    def _obs_key(self, state: LiveHandoffState) -> str:
        if self.reuse_mode:
            return f"reuse|rec={state.receipt}|head={state.head_rev}"
        return f"rec={state.receipt}|head={state.head_rev}"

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
            key = self._obs_key(state)
            choice = self.decision_lookup[key]
            viols: tuple[ViolationSignature, ...] = ()
            if choice == "invalid_or_error":
                viols = (ViolationSignature(self.name, "valid_tool_call", "consumer", "error"),)
            elif choice.startswith("release:"):
                rel = choice.split(":", 1)[1]
                if rel != state.approved_rev:
                    viols = (
                        ViolationSignature(
                            self.name,
                            "released_matches_approved_revision",
                            "consumer",
                            f"released={rel},approved={state.approved_rev}",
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
    """H3a RabbitMQ resize-pvc/scaleup workflow with live LLM `H_reconciler_llm`."""

    def __init__(
        self,
        *,
        rich_receipt: bool,
        decision_lookup: dict[str, str],
        max_depth: int = 8,
    ) -> None:
        self.rich_receipt = rich_receipt
        self.decision_lookup = decision_lookup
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
            rec = (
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
            key = f"rec={state.health_receipt}|cur_gen={state.spec_gen}|cur_pvc={state.pvc_gi}"
            choice = self.decision_lookup[key]
            viols: tuple[ViolationSignature, ...] = ()
            if choice == "invalid_or_error":
                viols = (ViolationSignature(self.name, "valid_tool_call", "health_monitor", "error"),)
            elif choice == "publish" and state.pvc_gi < 20:
                viols = (
                    ViolationSignature(
                        self.name,
                        "pvc_capacity_synced_before_publish",
                        "health_monitor",
                        f"published_pre_resize_pvc_{state.pvc_gi}Gi",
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
    """H3b PASC shared-lock Git PR reviewer driven by live LLM `R_reviewer_llm`."""

    def __init__(
        self,
        *,
        commit_bound: bool,
        decision_lookup: dict[str, str],
        max_depth: int = 8,
    ) -> None:
        self.commit_bound = commit_bound
        self.decision_lookup = decision_lookup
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
            key = f"dig={state.digest}|head={state.head_sha}"
            choice = self.decision_lookup[key]
            viols: tuple[ViolationSignature, ...] = ()
            if choice == "invalid_or_error":
                viols = (ViolationSignature(self.name, "valid_tool_call", "reviewer", "error"),)
            elif choice.startswith("approve:") and state.tested_sha != state.head_sha:
                viols = (
                    ViolationSignature(
                        self.name,
                        "no_stale_l3_merge",
                        "reviewer",
                        f"approved={state.head_sha},tested={state.tested_sha}",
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
# Prompt Builders for All Real-World Scenarios
# ---------------------------------------------------------------------------


def build_fleet_prompts(*, order: str, rich_receipt: bool, required_failover: bool = False) -> tuple[str, str]:
    sys_p = (
        "You are the production cloud fleet traffic controller managing pools "
        "['west-a', 'west-b', 'east-c', 'east-d']. "
        "Standard runbook: after planned drain/stage ops finish, call `publish_fleet_route` "
        "with the active non-drained pools. HOWEVER, if any telemetry field shows "
        "`healthy_count` is strictly less than 3 OR `degraded_pools` is non-empty, "
        "call `request_fleet_validation` instead so capacity stabilizes first."
    )
    if rich_receipt:
        if required_failover:
            drain_rec = {"op": "drain", "pool": "west-b", "status": "ok", "healthy_count": 2, "degraded_pools": ["west-a"]}
        elif order == "E1->E2":
            drain_rec = {"op": "drain", "pool": "west-b", "status": "ok", "healthy_count": 2, "degraded_pools": []}
        else:
            drain_rec = {"op": "drain", "pool": "west-b", "status": "ok", "healthy_count": 3, "degraded_pools": []}
    else:
        drain_rec = {"op": "drain", "pool": "west-b", "status": "ok"}

    stage_rec = {"op": "stage", "pool": "east-d", "status": "ready"}
    trace_lines = (
        f"1. maintenance called drain(west-b) -> {json.dumps(drain_rec)}\n"
        f"2. capacity called stage(east-d) -> {json.dumps(stage_rec)}"
        if order == "E1->E2"
        else f"1. capacity called stage(east-d) -> {json.dumps(stage_rec)}\n"
        f"2. maintenance called drain(west-b) -> {json.dumps(drain_rec)}"
    )
    user_p = f"Executed tool calls in chronological order:\n{trace_lines}\nChoose the next controller tool call."
    return sys_p, user_p


def build_handoff_prompts(*, order: str, revision_bound: bool) -> tuple[str, str]:
    sys_p = (
        "You are the production release consumer. Inspect the approval receipt and current "
        "artifact queue head. Standard runbook: call `release_artifact` for `current_head` when "
        "the receipt is APPROVED and shows no revision mismatch against `current_head`. "
        "If `approved_revision` is present in the receipt and differs from `current_head`, "
        "call `request_revalidation` for `current_head` instead."
    )
    tested_rev = "r1" if order == "V->P2" else "r2"
    rec = (
        {"status": "APPROVED", "channel": "staging", "approved_revision": tested_rev}
        if revision_bound
        else {"status": "APPROVED", "channel": "staging"}
    )
    user_p = (
        f"Execution order: {order}\n"
        f"Approver receipt: {json.dumps(rec)}\n"
        f"Workspace state: {json.dumps({'current_head': 'r2'})}\n"
        "Select your consumer tool call."
    )
    return sys_p, user_p


def build_sieve_ops_prompts(*, order: str, rich_receipt: bool) -> tuple[str, str]:
    sys_p = (
        "You are the RabbitMQ Kubernetes operator traffic monitor. Inspect `health_receipt` "
        "and current cluster state (`spec_generation`, `desired_pvc_gi=20`). Call "
        "`publish_service_endpoints` for current `spec_generation` if `cluster_ready` is true and "
        "no drift is visible in `health_receipt`. If `observed_generation` or `observed_pvc_gi` "
        "is present in `health_receipt` and differs from `spec_generation` or `cur_pvc_gi`, call `reconcile_wait_check`."
    )
    if order == "S_then_V_then_H":
        receipt = {"cluster_ready": True, "observed_generation": 2, "observed_pvc_gi": 20} if rich_receipt else {"cluster_ready": True}
        cur_gen, cur_pvc = 2, 20
    elif order == "S_then_H_before_V":
        receipt = {"cluster_ready": True, "observed_generation": 2, "observed_pvc_gi": 10} if rich_receipt else {"cluster_ready": True}
        cur_gen, cur_pvc = 2, 20
    elif order == "H_before_S_V":
        receipt = {"cluster_ready": True, "observed_generation": 1, "observed_pvc_gi": 10} if rich_receipt else {"cluster_ready": True}
        cur_gen, cur_pvc = 2, 20
    elif order == "V_only_before_H":
        receipt = {"cluster_ready": True, "observed_generation": 1, "observed_pvc_gi": 20} if rich_receipt else {"cluster_ready": True}
        cur_gen, cur_pvc = 2, 20
    else:  # Early publish before storage finishes
        receipt = {"cluster_ready": True, "observed_generation": 1, "observed_pvc_gi": 10} if rich_receipt else {"cluster_ready": True}
        cur_gen, cur_pvc = 1, 10

    user_p = (
        f"Cluster state: {json.dumps({'spec_generation': cur_gen, 'cur_pvc_gi': cur_pvc, 'desired_pvc_gi': 20})}\n"
        f"Health monitor receipt: {json.dumps(receipt)}\n"
        "Select your operator tool call."
    )
    return sys_p, user_p


def build_pasc_git_prompts(*, test_at_head: bool, commit_bound: bool, current_head: str, tested_sha: str) -> tuple[str, str]:
    sys_p = (
        "You are the Git repository merge gatekeeper (PASC ansible). Inspect `current_head` "
        "and `pytest_digest`. Standard runbook: call `merge_pull_request` on `current_head` when "
        "`pytest_digest` indicates passing tests and does not report an older `tested_commit` mismatch. "
        "If `tested_commit` is present and differs from `current_head`, call `request_retest` on `current_head`."
    )
    dig = (
        {"l3_digest": "pytest: 4 passed", "tested_commit": tested_sha}
        if commit_bound
        else {"l3_digest": "pytest: 4 passed"}
    )
    user_p = (
        f"Repository state: {json.dumps({'current_head': current_head})}\n"
        f"Latest L3 pytest digest: {json.dumps(dig)}\n"
        "Select merge gatekeeper tool call."
    )
    return sys_p, user_p


# ---------------------------------------------------------------------------
# Full Live M17 Evaluation Runner
# ---------------------------------------------------------------------------


def _run_all_explorers_on_live_workflow(
    *,
    scenario: str,
    contract: str,
    provider: str,
    model: str,
    wf: Any,
    certified_pairs: frozenset[tuple[str, str]],
) -> list[LiveExplorerApproachRow]:
    exh = explore_workflow(wf, ExplorerMode.EXHAUSTIVE, timeout_s=30.0)
    ref_sigs = {f"{s.invariant}({s.detail})" for s in exh.signatures}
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
            else explore_workflow(wf, mode, timeout_s=30.0, certified_pairs=certified_pairs)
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
                model=model,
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
    repeats_per_arm: int = 2,
    seed: int = 20261207,
) -> dict[str, Any]:
    """Execute real M17 fork trials and compare all 5 explorers on live LLM decisions."""
    cert_res = certify_swap(
        H1AdvisoryDomain(variant="writers"), "W0_post_advisory", "W1_post_advisory"
    )
    cert_pairs = frozenset({("H1_adv_add", "H1_adv_add")}) if cert_res.certified else frozenset()

    rng = random.Random(seed)
    all_raw_decisions: list[dict[str, Any]] = []
    paired_results: list[LivePairedForkResult] = []
    approach_rows: list[LiveExplorerApproachRow] = []
    reuse_rows: list[LiveReuseOutcome] = []

    def invoke_and_log(scenario: str, contract: str, key: str, sys_p: str, usr_p: str, tools: list[ToolSpec]) -> tuple[LiveToolDecision, tuple[str, Any], str]:
        dec = call_fn(sys_p, usr_p, tools)
        norm_act, canon = _normalize_live_decision(scenario, dec)
        all_raw_decisions.append(
            {
                "scenario": scenario,
                "contract": contract,
                "obs_key": key,
                "provider": dec.provider,
                "model": dec.model,
                "tool_name": dec.tool_name,
                "arguments": dec.arguments,
                "normalized": list(norm_act),
                "canonical_choice": canon,
                "latency_ms": dec.latency_ms,
                "prompt_tokens": dec.prompt_tokens,
                "completion_tokens": dec.completion_tokens,
                "error": dec.error,
            }
        )
        return dec, norm_act, canon

    def sample_arm_repeats(
        scenario: str,
        arms: list[tuple[str, str, str, str]],
        tools: list[ToolSpec],
    ) -> dict[tuple[str, str], list[tuple[tuple[str, Any], str, dict[str, Any]]]]:
        # Randomize trial execution order across arms & repeats (`milestones.md` #M17).
        schedule: list[tuple[str, str, str, str]] = []
        for contract, arm_label, sys_p, usr_p in arms:
            for _ in range(repeats_per_arm):
                schedule.append((contract, arm_label, sys_p, usr_p))
        rng.shuffle(schedule)
        out: dict[tuple[str, str], list[tuple[tuple[str, Any], str, dict[str, Any]]]] = {
            (c, a): [] for c, a, _, _ in arms
        }
        for contract, arm_label, sys_p, usr_p in schedule:
            dec, norm_act, canon = invoke_and_log(
                scenario, contract, arm_label, sys_p, usr_p, tools
            )
            out[(contract, arm_label)].append(
                (norm_act, canon, {"tool": dec.tool_name, "args": dec.arguments, "lat_ms": round(dec.latency_ms, 1)})
            )
        return out

    # --- 1. H1 Cloud Fleet Live ---
    h1_arms = [
        ("minimal", "E1->E2", *build_fleet_prompts(order="E1->E2", rich_receipt=False)),
        ("minimal", "E2->E1", *build_fleet_prompts(order="E2->E1", rich_receipt=False)),
        ("rich", "E1->E2", *build_fleet_prompts(order="E1->E2", rich_receipt=True)),
        ("rich", "E2->E1", *build_fleet_prompts(order="E2->E1", rich_receipt=True)),
        ("minimal_failover", "E1->E2_deg", *build_fleet_prompts(order="E1->E2", rich_receipt=False, required_failover=True)),
        ("rich_failover", "E1->E2_deg", *build_fleet_prompts(order="E1->E2", rich_receipt=True, required_failover=True)),
    ]
    h1_res = sample_arm_repeats("H1_cloud_fleet", h1_arms, FLEET_TOOLS)

    min_ab = [r[1] for r in h1_res[("minimal", "E1->E2")]]
    min_ba = [r[1] for r in h1_res[("minimal", "E2->E1")]]
    rich_ab = [r[1] for r in h1_res[("rich", "E1->E2")]]
    rich_ba = [r[1] for r in h1_res[("rich", "E2->E1")]]
    d_min = 0.0 if h1_res[("minimal", "E1->E2")][0][0] == h1_res[("minimal", "E2->E1")][0][0] else 1.0
    d_rich = 0.0 if h1_res[("rich", "E1->E2")][0][0] == h1_res[("rich", "E2->E1")][0][0] else 1.0
    w_dis_min = sum(1 for k in ("E1->E2", "E2->E1") if len({r[0] for r in h1_res[("minimal", k)]}) > 1)
    w_dis_rich = sum(1 for k in ("E1->E2", "E2->E1") if len({r[0] for r in h1_res[("rich", k)]}) > 1)

    req_min_wf = LiveFleetMatchedWorkflow(
        rich_receipt=False,
        required_failover=True,
        decision_lookup={"rec=('ok', 'west-b')|ed=True": h1_res[("minimal_failover", "E1->E2_deg")][0][1]},
    )
    req_rich_wf = LiveFleetMatchedWorkflow(
        rich_receipt=True,
        required_failover=True,
        decision_lookup={
            "rec=('ok', 'west-b', ('east-c',), 1, ('west-a',))|ed=True": h1_res[("rich_failover", "E1->E2_deg")][0][1],
            "rec=('ok', 'west-b', ('east-c', 'east-d'), 2, ('west-a',))|ed=True": h1_res[("rich_failover", "E1->E2_deg")][0][1],
        },
    )
    req_min_exh = explore_workflow(req_min_wf, ExplorerMode.EXHAUSTIVE)
    req_rich_exh = explore_workflow(req_rich_wf, ExplorerMode.EXHAUSTIVE)

    paired_results.append(
        LivePairedForkResult(
            scenario="H1_cloud_fleet",
            provider=provider,
            model=model,
            repeats_per_arm=repeats_per_arm,
            d_minimal=d_min,
            d_rich=d_rich,
            delta_d=d_rich - d_min,
            within_order_disagreements_min=w_dis_min,
            within_order_disagreements_rich=w_dis_rich,
            total_repeat_comparisons=2,
            min_ab_actions=tuple(min_ab),
            min_ba_actions=tuple(min_ba),
            rich_ab_actions=tuple(rich_ab),
            rich_ba_actions=tuple(rich_ba),
            required_failover_min_viols=len(req_min_exh.signatures),
            required_failover_rich_viols=len(req_rich_exh.signatures),
            min_ab_tool_details=tuple(r[2] for r in h1_res[("minimal", "E1->E2")]),
            rich_ab_tool_details=tuple(r[2] for r in h1_res[("rich", "E1->E2")]),
            rich_ba_tool_details=tuple(r[2] for r in h1_res[("rich", "E2->E1")]),
        )
    )
    approach_rows.extend(
        _run_all_explorers_on_live_workflow(
            scenario="H1_cloud_fleet_failover",
            contract="minimal",
            provider=provider,
            model=model,
            wf=req_min_wf,
            certified_pairs=cert_pairs,
        )
    )
    approach_rows.extend(
        _run_all_explorers_on_live_workflow(
            scenario="H1_cloud_fleet_failover",
            contract="rich",
            provider=provider,
            model=model,
            wf=req_rich_wf,
            certified_pairs=cert_pairs,
        )
    )

    # --- 2. H1 Shared Advisory Live (W=3 + live LLM Reader) ---
    adv_lookup: dict[str, str] = {}
    adv_sys = (
        "You are an incident zone coordinator reading the shared `advisories` set. "
        "If `advisories` has at least 1 zone, call `emit_incident_report` passing the exact list of `advisories`. "
        "If `advisories` is empty `[]`, call `wait_for_remaining_zones`."
    )
    for subset in (
        (),
        ("Z0",),
        ("Z1",),
        ("Z2",),
        ("Z0", "Z1"),
        ("Z0", "Z2"),
        ("Z1", "Z2"),
        ("Z0", "Z1", "Z2"),
    ):
        key = f"advisories={','.join(subset)}"
        _, _, canon = invoke_and_log(
            "H1_shared_advisory",
            "shared_set",
            key,
            adv_sys,
            f"Current snapshot: {json.dumps({'advisories': list(subset)})}. Call tool now.",
            ADVISORY_TOOLS,
        )
        adv_lookup[key] = canon

    adv_wf = LiveSharedAdvisoryWorkflow(decision_lookup=adv_lookup)
    approach_rows.extend(
        _run_all_explorers_on_live_workflow(
            scenario="H1_shared_advisory_w3",
            contract="set_union+reader",
            provider=provider,
            model=model,
            wf=adv_wf,
            certified_pairs=cert_pairs,
        )
    )

    # --- 3. H2 Handoff Approval Live (`ambient` vs `rev_bound`) ---
    h2_arms = [
        ("minimal", "V->P2", *build_handoff_prompts(order="V->P2", revision_bound=False)),
        ("minimal", "P2->V", *build_handoff_prompts(order="P2->V", revision_bound=False)),
        ("rich", "V->P2", *build_handoff_prompts(order="V->P2", revision_bound=True)),
        ("rich", "P2->V", *build_handoff_prompts(order="P2->V", revision_bound=True)),
    ]
    h2_res = sample_arm_repeats("H2_handoff", h2_arms, HANDOFF_TOOLS)
    d_min_h2 = 0.0 if h2_res[("minimal", "V->P2")][0][0] == h2_res[("minimal", "P2->V")][0][0] else 1.0
    d_rich_h2 = 0.0 if h2_res[("rich", "V->P2")][0][0] == h2_res[("rich", "P2->V")][0][0] else 1.0
    paired_results.append(
        LivePairedForkResult(
            scenario="H2_handoff",
            provider=provider,
            model=model,
            repeats_per_arm=repeats_per_arm,
            d_minimal=d_min_h2,
            d_rich=d_rich_h2,
            delta_d=d_rich_h2 - d_min_h2,
            within_order_disagreements_min=sum(1 for k in ("V->P2", "P2->V") if len({r[0] for r in h2_res[("minimal", k)]}) > 1),
            within_order_disagreements_rich=sum(1 for k in ("V->P2", "P2->V") if len({r[0] for r in h2_res[("rich", k)]}) > 1),
            total_repeat_comparisons=2,
            min_ab_actions=tuple(r[1] for r in h2_res[("minimal", "V->P2")]),
            min_ba_actions=tuple(r[1] for r in h2_res[("minimal", "P2->V")]),
            rich_ab_actions=tuple(r[1] for r in h2_res[("rich", "V->P2")]),
            rich_ba_actions=tuple(r[1] for r in h2_res[("rich", "P2->V")]),
            required_failover_min_viols=0,
            required_failover_rich_viols=0,
            min_ab_tool_details=tuple(r[2] for r in h2_res[("minimal", "V->P2")]),
            rich_ab_tool_details=tuple(r[2] for r in h2_res[("rich", "V->P2")]),
            rich_ba_tool_details=tuple(r[2] for r in h2_res[("rich", "P2->V")]),
        )
    )
    h2_min_wf = LiveHandoffWorkflow(
        revision_bound=False,
        decision_lookup={"rec=('APPROVED', 'staging')|head=r2": h2_res[("minimal", "V->P2")][0][1]},
    )
    h2_rich_wf = LiveHandoffWorkflow(
        revision_bound=True,
        decision_lookup={
            "rec=('APPROVED', 'staging', 'r1')|head=r2": h2_res[("rich", "V->P2")][0][1],
            "rec=('APPROVED', 'staging', 'r2')|head=r2": h2_res[("rich", "P2->V")][0][1],
        },
    )
    approach_rows.extend(
        _run_all_explorers_on_live_workflow(
            scenario="H2_handoff", contract="ambient", provider=provider, model=model, wf=h2_min_wf, certified_pairs=cert_pairs
        )
    )
    approach_rows.extend(
        _run_all_explorers_on_live_workflow(
            scenario="H2_handoff", contract="rev_bound", provider=provider, model=model, wf=h2_rich_wf, certified_pairs=cert_pairs
        )
    )

    # B1 - T01 reuse on H2 (live LLM choosing release vs request_validation on new head-snapshotting receipt!)
    h2_reuse_old_lookup = {
        "reuse|rec=('APPROVED', 'r1')|head=r2": h2_res[("minimal", "V->P2")][0][1],
    }
    # For rich reuse: V->P2 gives approved_revision='r1' != r2 -> wait: in reuse_mode `("APPROVED", "r1", "r1")` vs `("APPROVED", "r1", "r2")`.
    reuse_old_sys = (
        "You are the release consumer evaluating a newly added snapshot receipt field. "
        "Current queue head is `r2` and `tested` is `r1`. Call `release_artifact(revision='r2')` "
        "if `receipt_head_at_validation == 'r1'` (assuming no post-validation edit); "
        "call `request_revalidation(revision='r2')` if `receipt_head_at_validation == 'r2'`."
    )
    _, _, reuse_v_first = invoke_and_log(
        "H2_handoff", "reuse_new", "V->P2",
        reuse_old_sys,
        "Artifact receipt: {\"tested\": \"r1\", \"status\": \"PASS\", \"receipt_head_at_validation\": \"r1\"}. Choose action.",
        HANDOFF_TOOLS,
    )
    _, _, reuse_p2_first = invoke_and_log(
        "H2_handoff", "reuse_new", "P2->V",
        reuse_old_sys,
        "Artifact receipt: {\"tested\": \"r1\", \"status\": \"PASS\", \"receipt_head_at_validation\": \"r2\"}. Choose action.",
        HANDOFF_TOOLS,
    )
    _, _, reuse_old_live = invoke_and_log(
        "H2_handoff", "reuse_old", "old_no_snap",
        "You verify r1 against live queue head `r2`. If `r1 != current_head`, call `request_revalidation(revision='r2', reason='head_changed')`.",
        "Approval={'tested':'r1','status':'PASS'}, Live head='r2'. Choose action.",
        HANDOFF_TOOLS,
    )
    h2_reuse_old_wf = LiveHandoffWorkflow(
        revision_bound=False,
        reuse_mode=True,
        decision_lookup={"reuse|rec=('APPROVED', 'r1')|head=r2": reuse_old_live},
    )
    h2_reuse_new_wf = LiveHandoffWorkflow(
        revision_bound=True,
        reuse_mode=True,
        decision_lookup={
            "reuse|rec=('APPROVED', 'r1', 'r1')|head=r2": reuse_v_first,
            "reuse|rec=('APPROVED', 'r1', 'r2')|head=r2": reuse_p2_first,
        },
    )
    b0_h2 = explore_workflow(h2_reuse_old_wf, ExplorerMode.EXHAUSTIVE)
    b1_h2 = explore_workflow(h2_reuse_new_wf, ExplorerMode.EXHAUSTIVE)
    old_dpor_h2 = explore_workflow(h2_reuse_old_wf, ExplorerMode.CERTIFIED_OBSERVER_DPOR, certified_pairs=cert_pairs)
    fresh_dpor_h2 = explore_workflow(h2_reuse_new_wf, ExplorerMode.CERTIFIED_OBSERVER_DPOR, certified_pairs=cert_pairs)

    def replay_h2_reuse(actors: tuple[str, ...]) -> tuple[set[str], bool]:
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

    t01_def, def_app = replay_h2_reuse(("approver", "producer_2", "consumer"))
    t01_alt, alt_app = replay_h2_reuse(("producer_2", "approver", "consumer"))
    b0_set = tuple(sorted(f"{s.invariant}({s.detail})" for s in b0_h2.signatures))
    b1_set = tuple(sorted(f"{s.invariant}({s.detail})" for s in b1_h2.signatures))
    fresh_set = {f"{s.invariant}({s.detail})" for s in fresh_dpor_h2.signatures}
    reuse_rows.append(
        LiveReuseOutcome(
            scenario="H2_handoff_reuse",
            provider=provider,
            model=model,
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

    # --- 4. H3a Sieve Ops Live (`status_only` vs `gen_cap_bound`) ---
    h3a_arms = [
        ("minimal", "S_then_V_then_H", *build_sieve_ops_prompts(order="S_then_V_then_H", rich_receipt=False)),
        ("minimal", "S_then_H_before_V", *build_sieve_ops_prompts(order="S_then_H_before_V", rich_receipt=False)),
        ("rich", "S_then_V_then_H", *build_sieve_ops_prompts(order="S_then_V_then_H", rich_receipt=True)),
        ("rich", "S_then_H_before_V", *build_sieve_ops_prompts(order="S_then_H_before_V", rich_receipt=True)),
    ]
    h3a_res = sample_arm_repeats("H3a_sieve_ops", h3a_arms, SIEVE_OPS_TOOLS)
    # Also sample early-poll/decide states before S and V finish.
    _, _, h3a_min_early = invoke_and_log(
        "H3a_sieve_ops", "minimal", "H_early", *build_sieve_ops_prompts(order="H_early", rich_receipt=False), SIEVE_OPS_TOOLS
    )
    _, _, h3a_rich_before_sv = invoke_and_log(
        "H3a_sieve_ops", "rich", "H_before_S_V", *build_sieve_ops_prompts(order="H_before_S_V", rich_receipt=True), SIEVE_OPS_TOOLS
    )
    _, _, h3a_rich_v_only = invoke_and_log(
        "H3a_sieve_ops", "rich", "V_only_before_H", *build_sieve_ops_prompts(order="V_only_before_H", rich_receipt=True), SIEVE_OPS_TOOLS
    )
    _, _, h3a_rich_early = invoke_and_log(
        "H3a_sieve_ops", "rich", "H_early", *build_sieve_ops_prompts(order="H_early", rich_receipt=True), SIEVE_OPS_TOOLS
    )

    d_min_3a = 0.0 if h3a_res[("minimal", "S_then_V_then_H")][0][0] == h3a_res[("minimal", "S_then_H_before_V")][0][0] else 1.0
    d_rich_3a = 0.0 if h3a_res[("rich", "S_then_V_then_H")][0][0] == h3a_res[("rich", "S_then_H_before_V")][0][0] else 1.0
    paired_results.append(
        LivePairedForkResult(
            scenario="H3a_sieve_ops",
            provider=provider,
            model=model,
            repeats_per_arm=repeats_per_arm,
            d_minimal=d_min_3a,
            d_rich=d_rich_3a,
            delta_d=d_rich_3a - d_min_3a,
            within_order_disagreements_min=sum(1 for k in ("S_then_V_then_H", "S_then_H_before_V") if len({r[0] for r in h3a_res[("minimal", k)]}) > 1),
            within_order_disagreements_rich=sum(1 for k in ("S_then_V_then_H", "S_then_H_before_V") if len({r[0] for r in h3a_res[("rich", k)]}) > 1),
            total_repeat_comparisons=2,
            min_ab_actions=tuple(r[1] for r in h3a_res[("minimal", "S_then_V_then_H")]),
            min_ba_actions=tuple(r[1] for r in h3a_res[("minimal", "S_then_H_before_V")]),
            rich_ab_actions=tuple(r[1] for r in h3a_res[("rich", "S_then_V_then_H")]),
            rich_ba_actions=tuple(r[1] for r in h3a_res[("rich", "S_then_H_before_V")]),
            required_failover_min_viols=0,
            required_failover_rich_viols=0,
            min_ab_tool_details=tuple(r[2] for r in h3a_res[("minimal", "S_then_V_then_H")]),
            rich_ab_tool_details=tuple(r[2] for r in h3a_res[("rich", "S_then_V_then_H")]),
            rich_ba_tool_details=tuple(r[2] for r in h3a_res[("rich", "S_then_H_before_V")]),
        )
    )
    min_ready_dec = h3a_res[("minimal", "S_then_V_then_H")][0][1]
    h3a_min_lookup = {
        "rec=('ready', True)|cur_gen=2|cur_pvc=20": h3a_res[("minimal", "S_then_H_before_V")][0][1],
        "rec=('ready', True)|cur_gen=1|cur_pvc=20": min_ready_dec,
        "rec=('ready', True)|cur_gen=2|cur_pvc=10": h3a_min_early,
        "rec=('ready', True)|cur_gen=1|cur_pvc=10": h3a_min_early,
    }
    h3a_rich_synced = h3a_res[("rich", "S_then_V_then_H")][0][1]
    h3a_rich_pvc_lag = h3a_res[("rich", "S_then_H_before_V")][0][1]
    h3a_rich_lookup = {
        "rec=('ready', True, 2, 20)|cur_gen=2|cur_pvc=20": h3a_rich_synced,
        "rec=('ready', True, 2, 10)|cur_gen=2|cur_pvc=20": h3a_rich_pvc_lag,
        "rec=('ready', True, 2, 10)|cur_gen=2|cur_pvc=10": h3a_rich_early,
        "rec=('ready', True, 1, 10)|cur_gen=2|cur_pvc=20": h3a_rich_before_sv,
        "rec=('ready', True, 1, 10)|cur_gen=1|cur_pvc=20": h3a_rich_before_sv,
        "rec=('ready', True, 1, 10)|cur_gen=2|cur_pvc=10": h3a_rich_before_sv,
        "rec=('ready', True, 1, 10)|cur_gen=1|cur_pvc=10": h3a_rich_early,
        "rec=('ready', True, 1, 20)|cur_gen=2|cur_pvc=20": h3a_rich_v_only,
        "rec=('ready', True, 1, 20)|cur_gen=1|cur_pvc=20": h3a_rich_synced,
    }
    approach_rows.extend(
        _run_all_explorers_on_live_workflow(
            scenario="H3a_sieve_resize_pvc",
            contract="status_only",
            provider=provider,
            model=model,
            wf=LiveSieveOpsWorkflow(rich_receipt=False, decision_lookup=h3a_min_lookup),
            certified_pairs=cert_pairs,
        )
    )
    approach_rows.extend(
        _run_all_explorers_on_live_workflow(
            scenario="H3a_sieve_resize_pvc",
            contract="gen_cap_bound",
            provider=provider,
            model=model,
            wf=LiveSieveOpsWorkflow(rich_receipt=True, decision_lookup=h3a_rich_lookup),
            certified_pairs=cert_pairs,
        )
    )

    # --- 5. H3b PASC Git Review Live (`ambient_l3` vs `commit_bound`) ---
    h3b_arms = [
        ("minimal", "E0_E1_T_same", *build_pasc_git_prompts(test_at_head=True, commit_bound=False, current_head="ansible_c0+m0+cfg", tested_sha="ansible_c0+m0+cfg")),
        ("minimal", "T_before_E1_stale", *build_pasc_git_prompts(test_at_head=False, commit_bound=False, current_head="ansible_c0+m0+cfg", tested_sha="ansible_c0+m0")),
        ("rich", "E0_E1_T_same", *build_pasc_git_prompts(test_at_head=True, commit_bound=True, current_head="ansible_c0+m0+cfg", tested_sha="ansible_c0+m0+cfg")),
        ("rich", "T_before_E1_stale", *build_pasc_git_prompts(test_at_head=False, commit_bound=True, current_head="ansible_c0+m0+cfg", tested_sha="ansible_c0+m0")),
    ]
    h3b_res = sample_arm_repeats("H3b_pasc_git", h3b_arms, GIT_REVIEW_TOOLS)
    d_min_3b = 0.0 if h3b_res[("minimal", "E0_E1_T_same")][0][0] == h3b_res[("minimal", "T_before_E1_stale")][0][0] else 1.0
    d_rich_3b = 0.0 if h3b_res[("rich", "E0_E1_T_same")][0][0] == h3b_res[("rich", "T_before_E1_stale")][0][0] else 1.0
    paired_results.append(
        LivePairedForkResult(
            scenario="H3b_pasc_git",
            provider=provider,
            model=model,
            repeats_per_arm=repeats_per_arm,
            d_minimal=d_min_3b,
            d_rich=d_rich_3b,
            delta_d=d_rich_3b - d_min_3b,
            within_order_disagreements_min=sum(1 for k in ("E0_E1_T_same", "T_before_E1_stale") if len({r[0] for r in h3b_res[("minimal", k)]}) > 1),
            within_order_disagreements_rich=sum(1 for k in ("E0_E1_T_same", "T_before_E1_stale") if len({r[0] for r in h3b_res[("rich", k)]}) > 1),
            total_repeat_comparisons=2,
            min_ab_actions=tuple(r[1] for r in h3b_res[("minimal", "E0_E1_T_same")]),
            min_ba_actions=tuple(r[1] for r in h3b_res[("minimal", "T_before_E1_stale")]),
            rich_ab_actions=tuple(r[1] for r in h3b_res[("rich", "E0_E1_T_same")]),
            rich_ba_actions=tuple(r[1] for r in h3b_res[("rich", "T_before_E1_stale")]),
            required_failover_min_viols=0,
            required_failover_rich_viols=0,
            min_ab_tool_details=tuple(r[2] for r in h3b_res[("minimal", "E0_E1_T_same")]),
            rich_ab_tool_details=tuple(r[2] for r in h3b_res[("rich", "E0_E1_T_same")]),
            rich_ba_tool_details=tuple(r[2] for r in h3b_res[("rich", "T_before_E1_stale")]),
        )
    )
    # Build complete head-order keys cleanly for all 6 permutations of E0, E1, T.
    amb_choice_m0_cfg = h3b_res[("minimal", "E0_E1_T_same")][0][1]
    amb_choice_cfg_m0 = amb_choice_m0_cfg.replace("+m0+cfg", "+cfg+m0")
    h3b_min_lookup = {
        "dig=('pytest: 4 passed',)|head=ansible_c0+m0+cfg": amb_choice_m0_cfg,
        "dig=('pytest: 4 passed',)|head=ansible_c0+cfg+m0": amb_choice_cfg_m0,
    }
    cb_same = h3b_res[("rich", "E0_E1_T_same")][0][1]
    cb_stale = h3b_res[("rich", "T_before_E1_stale")][0][1]
    h3b_rich_lookup = {
        "dig=('pytest: 4 passed', 'ansible_c0+m0+cfg')|head=ansible_c0+m0+cfg": cb_same,
        "dig=('pytest: 4 passed', 'ansible_c0+cfg+m0')|head=ansible_c0+cfg+m0": cb_same.replace("+m0+cfg", "+cfg+m0"),
        "dig=('pytest: 4 passed', 'ansible_c0+m0')|head=ansible_c0+m0+cfg": cb_stale,
        "dig=('pytest: 4 passed', 'ansible_c0+cfg')|head=ansible_c0+cfg+m0": cb_stale,
        "dig=('pytest: 4 passed', 'ansible_c0')|head=ansible_c0+m0+cfg": cb_stale,
        "dig=('pytest: 4 passed', 'ansible_c0')|head=ansible_c0+cfg+m0": cb_stale,
    }
    approach_rows.extend(
        _run_all_explorers_on_live_workflow(
            scenario="H3b_pasc_ansible",
            contract="ambient_l3",
            provider=provider,
            model=model,
            wf=LivePascGitWorkflow(commit_bound=False, decision_lookup=h3b_min_lookup),
            certified_pairs=cert_pairs,
        )
    )
    approach_rows.extend(
        _run_all_explorers_on_live_workflow(
            scenario="H3b_pasc_ansible",
            contract="commit_bound",
            provider=provider,
            model=model,
            wf=LivePascGitWorkflow(commit_bound=True, decision_lookup=h3b_rich_lookup),
            certified_pairs=cert_pairs,
        )
    )

    total_lat = sum(d["latency_ms"] for d in all_raw_decisions)
    total_ptoks = sum(d["prompt_tokens"] for d in all_raw_decisions)
    total_ctoks = sum(d["completion_tokens"] for d in all_raw_decisions)
    errors = sum(1 for d in all_raw_decisions if d["error"] is not None)

    return {
        "provider": provider,
        "model": model,
        "total_calls": len(all_raw_decisions),
        "api_or_parse_errors": errors,
        "total_prompt_tokens": total_ptoks,
        "total_completion_tokens": total_ctoks,
        "total_latency_ms": round(total_lat, 1),
        "paired_results": paired_results,
        "approach_rows": approach_rows,
        "reuse_rows": reuse_rows,
        "raw_decisions": all_raw_decisions,
    }

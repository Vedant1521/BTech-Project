"""Matched held-out DPOR models, M08 swap domains, and H3a native Sieve calibration."""
from __future__ import annotations

import copy
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from exhaustive_ref.engine import ViolationSignature
from exhaustive_ref.heldout_workflows import (
    H1AdvisorySetState,
    H1AllContendedWorkflow,
    H1BatchState,
    H1ContendedState,
    H1FleetProbeState,
    H1FleetReceiptWorkflow,
    H1IndependentBatchWorkflow,
    H1SeqState,
    H1SequentialControlWorkflow,
    H1SharedAdvisorySetWorkflow,
    H2HandoffApprovalWorkflow,
    H2HandoffState,
    H3aSieveOpsState,
    H3aSieveOpsWorkflow,
    H3bPascGitState,
    H3bPascGitWorkflow,
)
from external_cases.sieve_qualify import compare_sieve_history_digests

from .certification import ActionOutcome, SwapCertificate, certify_swap
from .models import EventFootprint


# ---------------------------------------------------------------------------
# Matched Workflow Adapters (identical state & transitions, adding EventFootprint)
# ---------------------------------------------------------------------------


class MatchedH1SequentialControlWorkflow:
    def __init__(self, *, num_shards: int = 3, max_depth: int = 8) -> None:
        self._inner = H1SequentialControlWorkflow(num_shards=num_shards, max_depth=max_depth)
        self.name = self._inner.name
        self.max_depth = self._inner.max_depth

    def initial_state(self) -> H1SeqState:
        return self._inner.initial_state()

    def enabled_actions(self, state: H1SeqState) -> list[tuple[str, str]]:
        return self._inner.enabled_actions(state)

    def step_with_footprint(
        self, state: H1SeqState, actor: str, action: str
    ) -> tuple[H1SeqState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        nxt, obs, viols = self._inner.step(state, actor, action)
        fp = EventFootprint(
            coarse_reads=frozenset({"seq_stage"}),
            coarse_writes=frozenset({"seq_stage"}),
            field_reads=frozenset({"seq_stage"}),
            field_writes=frozenset({"seq_stage"}),
            lossy_final_writes=frozenset({"seq_stage"}),
            certified_pair_tag=f"H1_seq_{action}",
        )
        return nxt, obs, viols, fp

    def has_unfinished_work(self, state: H1SeqState) -> bool:
        return self._inner.has_unfinished_work(state)

    def summarize(self, state: H1SeqState) -> dict[str, Any]:
        return self._inner.summarize(state)


class MatchedH1IndependentBatchWorkflow:
    def __init__(
        self,
        *,
        num_shards: int = 3,
        steps_per_shard: int = 2,
        faulty_shard0: bool = False,
        max_depth: int = 12,
    ) -> None:
        self._inner = H1IndependentBatchWorkflow(
            num_shards=num_shards,
            steps_per_shard=steps_per_shard,
            faulty_shard0=faulty_shard0,
            max_depth=max_depth,
        )
        self.name = self._inner.name
        self.max_depth = self._inner.max_depth

    def initial_state(self) -> H1BatchState:
        return self._inner.initial_state()

    def enabled_actions(self, state: H1BatchState) -> list[tuple[str, str]]:
        return self._inner.enabled_actions(state)

    def step_with_footprint(
        self, state: H1BatchState, actor: str, action: str
    ) -> tuple[H1BatchState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        nxt, obs, viols = self._inner.step(state, actor, action)
        idx = int(action.split("_", 1)[0][1:])
        fp = EventFootprint(
            coarse_reads=frozenset({"fleet"}),
            coarse_writes=frozenset({"fleet", f"shard:{idx}"}),
            field_reads=frozenset({f"shard:{idx}"}),
            field_writes=frozenset({f"shard:{idx}"}),
            lossy_final_writes=frozenset({f"shard:{idx}"}),
            certified_pair_tag=f"H1_shard_{idx}",
        )
        return nxt, obs, viols, fp

    def has_unfinished_work(self, state: H1BatchState) -> bool:
        return self._inner.has_unfinished_work(state)

    def summarize(self, state: H1BatchState) -> dict[str, Any]:
        return self._inner.summarize(state)


class MatchedH1SharedAdvisorySetWorkflow:
    """Writers touch the SINGLE shared field `advisories`; only M08 commutes them."""

    def __init__(
        self,
        *,
        num_writers: int = 3,
        include_reader: bool = True,
        bug_on_partial_read: bool = True,
        max_depth: int = 8,
    ) -> None:
        self._inner = H1SharedAdvisorySetWorkflow(
            num_writers=num_writers,
            include_reader=include_reader,
            bug_on_partial_read=bug_on_partial_read,
            max_depth=max_depth,
        )
        self.name = self._inner.name
        self.max_depth = self._inner.max_depth

    def initial_state(self) -> H1AdvisorySetState:
        return self._inner.initial_state()

    def enabled_actions(self, state: H1AdvisorySetState) -> list[tuple[str, str]]:
        return self._inner.enabled_actions(state)

    def step_with_footprint(
        self, state: H1AdvisorySetState, actor: str, action: str
    ) -> tuple[H1AdvisorySetState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        nxt, obs, viols = self._inner.step(state, actor, action)
        if action == "R_summarize_advisories":
            fp = EventFootprint(
                coarse_reads=frozenset({"advisories"}),
                coarse_writes=frozenset(),
                field_reads=frozenset({"advisories"}),
                field_writes=frozenset(),
                lossy_final_writes=frozenset(),
                certified_pair_tag="H1_adv_read",
            )
        else:
            fp = EventFootprint(
                coarse_reads=frozenset({"advisories"}),
                coarse_writes=frozenset({"advisories"}),
                field_reads=frozenset(),
                field_writes=frozenset({"advisories"}),
                lossy_final_writes=frozenset({"advisories"}),
                certified_pair_tag="H1_adv_add",
            )
        return nxt, obs, viols, fp

    def has_unfinished_work(self, state: H1AdvisorySetState) -> bool:
        return self._inner.has_unfinished_work(state)

    def summarize(self, state: H1AdvisorySetState) -> dict[str, Any]:
        return self._inner.summarize(state)


class MatchedH1AllContendedWorkflow:
    def __init__(self, *, num_writers: int = 3, max_depth: int = 8) -> None:
        self._inner = H1AllContendedWorkflow(num_writers=num_writers, max_depth=max_depth)
        self.name = self._inner.name
        self.max_depth = self._inner.max_depth

    def initial_state(self) -> H1ContendedState:
        return self._inner.initial_state()

    def enabled_actions(self, state: H1ContendedState) -> list[tuple[str, str]]:
        return self._inner.enabled_actions(state)

    def step_with_footprint(
        self, state: H1ContendedState, actor: str, action: str
    ) -> tuple[H1ContendedState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        nxt, obs, viols = self._inner.step(state, actor, action)
        if action == "M_audit_log":
            fp = EventFootprint(
                coarse_reads=frozenset({"audit_log"}),
                coarse_writes=frozenset(),
                field_reads=frozenset({"audit_log"}),
                field_writes=frozenset(),
                lossy_final_writes=frozenset(),
                certified_pair_tag="H1_log_read",
            )
        else:
            fp = EventFootprint(
                coarse_reads=frozenset({"audit_log"}),
                coarse_writes=frozenset({"audit_log"}),
                field_reads=frozenset({"audit_log"}),
                field_writes=frozenset({"audit_log"}),
                lossy_final_writes=frozenset({"audit_log"}),
                certified_pair_tag="H1_log_append",
            )
        return nxt, obs, viols, fp

    def has_unfinished_work(self, state: H1ContendedState) -> bool:
        return self._inner.has_unfinished_work(state)

    def summarize(self, state: H1ContendedState) -> dict[str, Any]:
        return self._inner.summarize(state)


class MatchedH1FleetReceiptWorkflow:
    def __init__(
        self,
        *,
        rich_receipt: bool,
        probe_only: bool = True,
        required_refresh: bool = False,
        reuse_mode: bool = False,
        max_depth: int = 8,
    ) -> None:
        self._inner = H1FleetReceiptWorkflow(
            rich_receipt=rich_receipt,
            probe_only=probe_only,
            required_refresh=required_refresh,
            reuse_mode=reuse_mode,
            max_depth=max_depth,
        )
        self.rich_receipt = rich_receipt
        self.reuse_mode = reuse_mode
        self.name = self._inner.name
        self.max_depth = self._inner.max_depth

    def initial_state(self) -> H1FleetProbeState:
        return self._inner.initial_state()

    def enabled_actions(self, state: H1FleetProbeState) -> list[tuple[str, str]]:
        return self._inner.enabled_actions(state)

    def step_with_footprint(
        self, state: H1FleetProbeState, actor: str, action: str
    ) -> tuple[H1FleetProbeState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        nxt, obs, viols = self._inner.step(state, actor, action)
        if action == "E1_drain_west_b":
            f_reads = (
                frozenset({"west_a", "west_b", "east_c", "east_d"})
                if (self.rich_receipt and not self.reuse_mode)
                else frozenset({"west_b"})
            )
            fp = EventFootprint(
                coarse_reads=frozenset({"fleet"}),
                coarse_writes=frozenset({"fleet", "drain_receipt"}),
                field_reads=f_reads,
                field_writes=frozenset({"west_b", "drain_receipt"}),
                lossy_final_writes=frozenset({"west_b"}),
                certified_pair_tag="H1_E1_rich" if (self.rich_receipt and not self.reuse_mode) else "H1_E1_min",
            )
        elif action == "E2_stage_east_d":
            f_reads = (
                frozenset({"east_d", "west_b"})
                if (self.reuse_mode and self.rich_receipt)
                else frozenset({"east_d"})
            )
            fp = EventFootprint(
                coarse_reads=frozenset({"fleet"}),
                coarse_writes=frozenset({"fleet"}),
                field_reads=f_reads,
                field_writes=frozenset({"east_d"}),
                lossy_final_writes=frozenset({"east_d"}),
                certified_pair_tag="H1_E2_reuse_rich" if (self.reuse_mode and self.rich_receipt) else "H1_E2",
            )
        else:
            fp = EventFootprint(
                coarse_reads=frozenset({"fleet", "drain_receipt"}),
                coarse_writes=frozenset({"published_route"}),
                field_reads=frozenset({"west_a", "west_b", "east_c", "east_d", "drain_receipt"}),
                field_writes=frozenset({"published_route"}),
                lossy_final_writes=frozenset({"published_route"}),
                certified_pair_tag="H1_decide",
            )
        return nxt, obs, viols, fp

    def has_unfinished_work(self, state: H1FleetProbeState) -> bool:
        return self._inner.has_unfinished_work(state)

    def summarize(self, state: H1FleetProbeState) -> dict[str, Any]:
        return self._inner.summarize(state)


class MatchedH2HandoffApprovalWorkflow:
    def __init__(
        self,
        *,
        num_producers: int = 2,
        revision_bound: bool = False,
        include_retry: bool = True,
        required_revalidation: bool = False,
        reuse_mode: bool = False,
        max_depth: int = 10,
    ) -> None:
        self._inner = H2HandoffApprovalWorkflow(
            num_producers=num_producers,
            revision_bound=revision_bound,
            include_retry=include_retry,
            required_revalidation=required_revalidation,
            reuse_mode=reuse_mode,
            max_depth=max_depth,
        )
        self.revision_bound = revision_bound
        self.reuse_mode = reuse_mode
        self.name = self._inner.name
        self.max_depth = self._inner.max_depth

    def initial_state(self) -> H2HandoffState:
        return self._inner.initial_state()

    def enabled_actions(self, state: H2HandoffState) -> list[tuple[str, str]]:
        return self._inner.enabled_actions(state)

    def step_with_footprint(
        self, state: H2HandoffState, actor: str, action: str
    ) -> tuple[H2HandoffState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        nxt, obs, viols = self._inner.step(state, actor, action)
        if action == "V_approve_r1":
            fp = EventFootprint(
                coarse_reads=frozenset({"pipeline", "artifact"}),
                coarse_writes=frozenset({"v_receipt"}),
                field_reads=frozenset({"artifact", "head_rev"}) if self.revision_bound else frozenset({"artifact"}),
                field_writes=frozenset({"v_receipt"}),
                lossy_final_writes=frozenset({"v_receipt"}),
                certified_pair_tag="H2_V_rich" if self.revision_bound else "H2_V_old",
            )
        elif action == "V_approve_artifact":
            fp = EventFootprint(
                coarse_reads=frozenset({"pipeline", "head_rev"}),
                coarse_writes=frozenset({"v_receipt", "approved_rev"}),
                field_reads=frozenset({"head_rev"}),
                field_writes=frozenset({"v_receipt", "approved_rev"}),
                lossy_final_writes=frozenset({"approved_flag"}),
                certified_pair_tag="H2_V_approve",
            )
        elif action == "P2_push_r2":
            fp = EventFootprint(
                coarse_reads=frozenset({"pipeline"}),
                coarse_writes=frozenset({"pipeline", "head_rev"}),
                field_reads=frozenset({"head_rev"}),
                field_writes=frozenset({"head_rev"}),
                lossy_final_writes=frozenset({"head_rev"}),
                certified_pair_tag="H2_P2",
            )
        elif action == "P3_publish_sbom":
            fp = EventFootprint(
                coarse_reads=frozenset({"pipeline"}),
                coarse_writes=frozenset({"pipeline", "sbom"}),
                field_reads=frozenset({"sbom"}),
                field_writes=frozenset({"sbom"}),
                lossy_final_writes=frozenset({"sbom"}),
                certified_pair_tag="H2_P3_sbom",
            )
        elif action == "C_consume_receipt":
            fp = EventFootprint(
                coarse_reads=frozenset({"pipeline", "head_rev", "v_receipt"}),
                coarse_writes=frozenset({"released"}),
                field_reads=frozenset({"head_rev", "approved_rev", "v_receipt"}),
                field_writes=frozenset({"released"}),
                lossy_final_writes=frozenset({"released"}),
                certified_pair_tag="H2_C_consume",
            )
        else:  # P1_retry_handoff
            fp = EventFootprint(
                coarse_reads=frozenset({"pipeline", "released"}),
                coarse_writes=frozenset({"released"}),
                field_reads=frozenset({"released", "head_rev", "approved_rev"}),
                field_writes=frozenset({"released"}),
                lossy_final_writes=frozenset({"released"}),
                certified_pair_tag="H2_P1_retry",
            )
        return nxt, obs, viols, fp

    def has_unfinished_work(self, state: H2HandoffState) -> bool:
        return self._inner.has_unfinished_work(state)

    def summarize(self, state: H2HandoffState) -> dict[str, Any]:
        return self._inner.summarize(state)


class MatchedH3aSieveOpsWorkflow:
    def __init__(
        self,
        *,
        scenario: str = "scaleup_scaledown",
        rich_receipt: bool = False,
        required_resize_check: bool = False,
        reuse_mode: bool = False,
        max_depth: int = 8,
    ) -> None:
        self._inner = H3aSieveOpsWorkflow(
            scenario=scenario,
            rich_receipt=rich_receipt,
            required_resize_check=required_resize_check,
            reuse_mode=reuse_mode,
            max_depth=max_depth,
        )
        self.rich_receipt = rich_receipt
        self.reuse_mode = reuse_mode
        self.name = self._inner.name
        self.max_depth = self._inner.max_depth

    def initial_state(self) -> H3aSieveOpsState:
        return self._inner.initial_state()

    def enabled_actions(self, state: H3aSieveOpsState) -> list[tuple[str, str]]:
        return self._inner.enabled_actions(state)

    def step_with_footprint(
        self, state: H3aSieveOpsState, actor: str, action: str
    ) -> tuple[H3aSieveOpsState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        nxt, obs, viols = self._inner.step(state, actor, action)
        if action in ("S_scale_replicas", "S_update_sts_spec", "S_scale_or_bump_gen"):
            fp = EventFootprint(
                coarse_reads=frozenset({"k8s_cluster"}),
                coarse_writes=frozenset({"k8s_cluster", "generation", "cluster_ready"}),
                field_reads=frozenset({"generation"}),
                field_writes=frozenset({"generation", "cluster_ready"}),
                lossy_final_writes=frozenset({"generation", "cluster_ready"}),
                certified_pair_tag="H3a_scaler",
            )
        elif action in ("V_provision_standby_pvc", "V_expand_pvc"):
            fp = EventFootprint(
                coarse_reads=frozenset({"k8s_cluster"}),
                coarse_writes=frozenset({"k8s_cluster", "pvc_gi"}),
                field_reads=frozenset({"pvc_gi"}),
                field_writes=frozenset({"pvc_gi"}),
                lossy_final_writes=frozenset({"pvc_gi"}),
                certified_pair_tag="H3a_storage",
            )
        elif action == "V_check_or_expand_pvc":
            fp = EventFootprint(
                coarse_reads=frozenset({"k8s_cluster"}),
                coarse_writes=frozenset({"pvc_gi", "health_receipt"}),
                field_reads=frozenset({"pvc_gi", "generation"}) if self.rich_receipt else frozenset({"pvc_gi"}),
                field_writes=frozenset({"pvc_gi", "health_receipt"}),
                lossy_final_writes=frozenset({"pvc_gi"}),
                certified_pair_tag="H3a_V_rich" if self.rich_receipt else "H3a_V_old",
            )
        elif action == "H_poll_health":
            reads = (
                frozenset({"cluster_ready", "generation", "pvc_gi"})
                if self.rich_receipt
                else frozenset({"cluster_ready"})
            )
            fp = EventFootprint(
                coarse_reads=frozenset({"k8s_cluster"}),
                coarse_writes=frozenset({"health_receipt"}),
                field_reads=reads,
                field_writes=frozenset({"health_receipt"}),
                lossy_final_writes=frozenset(),  # Lossy ignores health poll observations!
                certified_pair_tag="H3a_poll",
            )
        else:  # H_decide_reconcile
            fp = EventFootprint(
                coarse_reads=frozenset({"k8s_cluster", "health_receipt"}),
                coarse_writes=frozenset({"reconcile_action"}),
                field_reads=frozenset({"health_receipt", "generation", "pvc_gi", "cluster_ready"}),
                field_writes=frozenset({"reconcile_action"}),
                lossy_final_writes=frozenset({"reconcile_action"}),
                certified_pair_tag="H3a_decide",
            )
        return nxt, obs, viols, fp

    def has_unfinished_work(self, state: H3aSieveOpsState) -> bool:
        return self._inner.has_unfinished_work(state)

    def summarize(self, state: H3aSieveOpsState) -> dict[str, Any]:
        return self._inner.summarize(state)


class MatchedH3bPascGitWorkflow:
    def __init__(
        self,
        *,
        repo_tag: str = "ansible",
        num_writers: int = 2,
        commit_bound_digest: bool = False,
        reuse_mode: bool = False,
        max_depth: int = 10,
    ) -> None:
        self._inner = H3bPascGitWorkflow(
            repo_tag=repo_tag,
            num_writers=num_writers,
            commit_bound_digest=commit_bound_digest,
            reuse_mode=reuse_mode,
            max_depth=max_depth,
        )
        self.commit_bound_digest = commit_bound_digest
        self.reuse_mode = reuse_mode
        self.name = self._inner.name
        self.max_depth = self._inner.max_depth

    def initial_state(self) -> H3bPascGitState:
        return self._inner.initial_state()

    def enabled_actions(self, state: H3bPascGitState) -> list[tuple[str, str]]:
        return self._inner.enabled_actions(state)

    def step_with_footprint(
        self, state: H3bPascGitState, actor: str, action: str
    ) -> tuple[H3bPascGitState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        nxt, obs, viols = self._inner.step(state, actor, action)
        if action in ("E0_lock_commit_patch", "E0_lock_commit_module"):
            fp = EventFootprint(
                coarse_reads=frozenset({"git_tree"}),
                coarse_writes=frozenset({"git_tree", "git_head"}),
                field_reads=frozenset({"file:module.py", "git_head"}),
                field_writes=frozenset({"file:module.py", "git_head"}),
                lossy_final_writes=frozenset({"file:module.py"}),
                certified_pair_tag="H3b_commit_mod",
            )
        elif action == "E1_lock_commit_config":
            fp = EventFootprint(
                coarse_reads=frozenset({"git_tree"}),
                coarse_writes=frozenset({"git_tree", "git_head"}),
                field_reads=frozenset({"file:config.py", "git_head"}),
                field_writes=frozenset({"file:config.py", "git_head"}),
                lossy_final_writes=frozenset({"file:config.py"}),
                certified_pair_tag="H3b_commit_cfg",
            )
        elif action == "E2_lock_commit_utils":
            fp = EventFootprint(
                coarse_reads=frozenset({"git_tree"}),
                coarse_writes=frozenset({"git_tree", "git_head"}),
                field_reads=frozenset({"file:utils.py", "git_head"}),
                field_writes=frozenset({"file:utils.py", "git_head"}),
                lossy_final_writes=frozenset({"file:utils.py"}),
                certified_pair_tag="H3b_commit_utl",
            )
        elif action == "T_run_l3_pytest":
            reads = (
                frozenset({"tests_ok", "git_head"})
                if (not self.reuse_mode or self.commit_bound_digest)
                else frozenset({"tests_ok"})
            )
            fp = EventFootprint(
                coarse_reads=frozenset({"git_tree"}),
                coarse_writes=frozenset({"l3_digest"}),
                field_reads=reads,
                field_writes=frozenset({"l3_digest"}),
                lossy_final_writes=frozenset(),  # Lossy ignores test-run commit observation!
                certified_pair_tag="H3b_pytest_bound" if (not self.reuse_mode or self.commit_bound_digest) else "H3b_pytest_amb",
            )
        else:  # R_review_patch
            fp = EventFootprint(
                coarse_reads=frozenset({"git_tree", "l3_digest"}),
                coarse_writes=frozenset({"review_decision"}),
                field_reads=frozenset({"git_head", "l3_digest", "tested_sha"}),
                field_writes=frozenset({"review_decision"}),
                lossy_final_writes=frozenset({"review_decision"}),
                certified_pair_tag="H3b_review",
            )
        return nxt, obs, viols, fp

    def has_unfinished_work(self, state: H3bPascGitState) -> bool:
        return self._inner.has_unfinished_work(state)

    def summarize(self, state: H3bPascGitState) -> dict[str, Any]:
        return self._inner.summarize(state)


# ---------------------------------------------------------------------------
# M08 Held-Out Finite Swap Domains & Runtime Certification
# ---------------------------------------------------------------------------


class H1AdvisoryDomain:
    """Finite domain for H1 shared_advisory_set: certifies W_i <-> W_j, rejects W_i <-> R."""

    is_instrumented = True

    def __init__(self, *, variant: str) -> None:
        self.variant = variant
        self.name = f"h1_advisory_domain:{variant}"

    def all_states(self) -> list[tuple[frozenset[str], bool, bool, int]]:
        if self.variant == "writers":
            return [
                (tags, False, False, 0)
                for tags in (frozenset(), frozenset({"Z2"}))
            ]
        return [
            (tags, False, False, 0)
            for tags in (frozenset(), frozenset({"Z1"}))
        ]

    def enabled(self, state: Any) -> frozenset[str]:
        _, a_done, b_done, _ = state
        if self.variant == "writers":
            return frozenset(a for a, d in (("W0_post_advisory", a_done), ("W1_post_advisory", b_done)) if not d)
        return frozenset(a for a, d in (("W0_post_advisory", a_done), ("R_summarize_advisories", b_done)) if not d)

    def execute(self, state: Any, action: str) -> ActionOutcome:
        tags, a_done, b_done, steps = state
        if action == "W0_post_advisory":
            return ActionOutcome((tags | {"Z0"}, True, b_done, steps + 1), (("adv_0", "ack"),), ())
        if action == "W1_post_advisory":
            return ActionOutcome((tags | {"Z1"}, a_done, True, steps + 1), (("adv_1", "ack"),), ())
        return ActionOutcome((tags, a_done, True, steps + 1), (("planner", tuple(sorted(tags))),), ())

    def canonical_state_key(self, state: Any) -> Any:
        return (tuple(sorted(state[0])), state[1], state[2])

    def remaining_bound(self, state: Any) -> int:
        return 2 - state[3]


class H1ContendedDomain:
    """Finite domain showing ordered append_global fails M08 joint_state_mismatch."""

    is_instrumented = True
    name = "h1_contended_domain"

    def all_states(self) -> list[tuple[tuple[str, ...], bool, bool, int]]:
        return [((), False, False, 0)]

    def enabled(self, state: Any) -> frozenset[str]:
        _, a_done, b_done, _ = state
        return frozenset(a for a, d in (("W0_append_global", a_done), ("W1_append_global", b_done)) if not d)

    def execute(self, state: Any, action: str) -> ActionOutcome:
        log, a_done, b_done, steps = state
        if action == "W0_append_global":
            entry = f"Z0@{len(log)}"
            return ActionOutcome((log + (entry,), True, b_done, steps + 1), (("writer_0", entry),), ())
        entry = f"Z1@{len(log)}"
        return ActionOutcome((log + (entry,), a_done, True, steps + 1), (("writer_1", entry),), ())

    def canonical_state_key(self, state: Any) -> Any:
        return (state[0], state[1], state[2])

    def remaining_bound(self, state: Any) -> int:
        return 2 - state[3]


class H1FleetSwapDomain:
    """Checks (E1_drain_west_b, E2_stage_east_d): certified when minimal, rejected when rich."""

    is_instrumented = True

    def __init__(self, *, rich_receipt: bool) -> None:
        self.rich_receipt = rich_receipt
        self.name = f"h1_fleet_swap:{'rich' if rich_receipt else 'minimal'}"

    def all_states(self) -> list[tuple[bool, bool, bool, bool, int]]:
        return [(True, False, False, False, 0)]

    def enabled(self, state: Any) -> frozenset[str]:
        _, _, d_done, s_done, _ = state
        return frozenset(a for a, d in (("E1_drain_west_b", d_done), ("E2_stage_east_d", s_done)) if not d)

    def execute(self, state: Any, action: str) -> ActionOutcome:
        wb, ed, d_done, s_done, steps = state
        if action == "E1_drain_west_b":
            payload: Any = ("drained", ed) if self.rich_receipt else "drained"
            return ActionOutcome((False, ed, True, s_done, steps + 1), (("pool_drain", payload),), ())
        return ActionOutcome((wb, True, d_done, True, steps + 1), (("pool_scale", "staged"),), ())

    def canonical_state_key(self, state: Any) -> Any:
        return state[:4]

    def remaining_bound(self, state: Any) -> int:
        return 2 - state[4]


class H3bGitSwapDomain:
    """Checks concurrent _step_lock commits: rejected because Git head_sha preserves order."""

    is_instrumented = True
    name = "h3b_git_commit_order"

    def all_states(self) -> list[tuple[str, bool, bool, int]]:
        return [("c0", False, False, 0)]

    def enabled(self, state: Any) -> frozenset[str]:
        _, w0, w1, _ = state
        return frozenset(a for a, d in (("E0_lock_commit_module", w0), ("E1_lock_commit_config", w1)) if not d)

    def execute(self, state: Any, action: str) -> ActionOutcome:
        head, w0, w1, steps = state
        if action == "E0_lock_commit_module":
            nh = f"{head}+m0"
            return ActionOutcome((nh, True, w1, steps + 1), (("agent_0", nh),), ())
        nh = f"{head}+cfg"
        return ActionOutcome((nh, w0, True, steps + 1), (("agent_1", nh),), ())

    def canonical_state_key(self, state: Any) -> Any:
        return (state[0], state[1], state[2])

    def remaining_bound(self, state: Any) -> int:
        return 2 - state[3]


@dataclass(frozen=True)
class HeldoutCertificationBundle:
    certificates: tuple[SwapCertificate, ...]
    certified_pair_tags: frozenset[tuple[str, str]]
    certification_ms: float
    certified_count: int
    rejected_count: int


def certify_heldout_swap_rules() -> HeldoutCertificationBundle:
    """Run M08 swap certification over held-out finite domains and measure cost."""
    t0 = time.perf_counter()
    checks: list[tuple[SwapCertificate, tuple[str, str] | None]] = [
        (
            certify_swap(H1AdvisoryDomain(variant="writers"), "W0_post_advisory", "W1_post_advisory"),
            ("H1_adv_add", "H1_adv_add"),
        ),
        (
            certify_swap(H1AdvisoryDomain(variant="reader"), "W0_post_advisory", "R_summarize_advisories"),
            ("H1_adv_add", "H1_adv_read"),
        ),
        (
            certify_swap(H1ContendedDomain(), "W0_append_global", "W1_append_global"),
            ("H1_log_append", "H1_log_append"),
        ),
        (
            certify_swap(H1FleetSwapDomain(rich_receipt=False), "E1_drain_west_b", "E2_stage_east_d"),
            ("H1_E1_min", "H1_E2"),
        ),
        (
            certify_swap(H1FleetSwapDomain(rich_receipt=True), "E1_drain_west_b", "E2_stage_east_d"),
            ("H1_E1_rich", "H1_E2"),
        ),
        (
            certify_swap(H3bGitSwapDomain(), "E0_lock_commit_module", "E1_lock_commit_config"),
            ("H3b_commit_mod", "H3b_commit_cfg"),
        ),
    ]
    cert_ms = (time.perf_counter() - t0) * 1000.0

    approved_tags: set[tuple[str, str]] = set()
    certs: list[SwapCertificate] = []
    for cert, tag_pair in checks:
        certs.append(cert)
        if cert.certified and tag_pair is not None:
            approved_tags.add(tag_pair)
            approved_tags.add((tag_pair[1], tag_pair[0]))

    certified_cnt = sum(1 for c in certs if c.certified)
    rejected_cnt = len(certs) - certified_cnt
    return HeldoutCertificationBundle(
        certificates=tuple(certs),
        certified_pair_tags=frozenset(approved_tags),
        certification_ms=cert_ms,
        certified_count=certified_cnt,
        rejected_count=rejected_cnt,
    )


# ---------------------------------------------------------------------------
# Native Sieve Held-Out Oracle Calibration (scaleup-scaledown & resize-pvc)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SieveHeldoutOpCalibration:
    op_name: str
    tracked_keys: int
    controller_family_count: int
    clean_alarms: tuple[str, ...]
    perturbed_alarms: tuple[str, ...]


def calibrate_sieve_heldout_ops(sieve_root: Path) -> dict[str, SieveHeldoutOpCalibration]:
    """Calibrate upstream Sieve `scaleup-scaledown` & `resize-pvc` oracles offline."""
    common_cfg = json.loads((sieve_root / "config.json").read_text(encoding="utf-8"))
    masks = tuple(common_cfg.get("state_update_summary_checker_mask", ()))
    op_dir = sieve_root / "examples" / "rabbitmq-operator" / "oracle"

    specs = {
        "scaleup-scaledown": (
            ("pod/default/rabbitmq-cluster-server-1", "DELETED", 1),
            ("statefulset/default/rabbitmq-cluster-server", "ADDED", 1),
            ("endpoints/default/rabbitmq-cluster", "ADDED", 1),  # masked check
        ),
        "resize-pvc": (
            ("persistentvolumeclaim/default/persistence-rabbitmq-cluster-server-0", "DELETED", 1),
            ("pod/default/rabbitmq-cluster-server-0", "DELETED", 1),
            ("statefulset/default/rabbitmq-cluster-server", "ADDED", 1),
            ("endpoints/default/rabbitmq-cluster", "DELETED", 1),  # masked check
        ),
    }

    results: dict[str, SieveHeldoutOpCalibration] = {}
    for op_name, deltas in specs.items():
        oracle_events = json.loads((op_dir / op_name / "event.json").read_text(encoding="utf-8"))
        ctrl_family = tuple(
            json.loads((op_dir / op_name / "controller_family.json").read_text(encoding="utf-8"))
        )
        clean = compare_sieve_history_digests(
            oracle_events, oracle_events, controller_family=ctrl_family, checker_masks=masks
        )
        perturbed = copy.deepcopy(oracle_events)
        for key, etype, delta in deltas:
            perturbed[key][etype] += delta
        pert_alarms = compare_sieve_history_digests(
            oracle_events, perturbed, controller_family=ctrl_family, checker_masks=masks
        )
        results[op_name] = SieveHeldoutOpCalibration(
            op_name=op_name,
            tracked_keys=len(oracle_events),
            controller_family_count=len(ctrl_family),
            clean_alarms=clean,
            perturbed_alarms=pert_alarms,
        )
    return results

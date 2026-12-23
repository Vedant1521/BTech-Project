"""Prospective Unseen Confirmatory Corpus `U1-U4` (`docs/protocol-v2.1.md`).

Provides both:
  1. Matched footprint-instrumented models (`MatchedUnseen*`) for comparing all 8 DPOR modes,
     M08/M15 schema-template certification (`declared_operation_signatures`/`build_micro_domain`),
     and `InferredFootprintWorkflow` independently of `exhaustive_ref/unseen_workflows.py`.
  2. Real pluggable 4-stage `StagedWorkflow` suites across `K8sStagedBackend`, `GitStagedBackend`,
     `GenericMCPBackend`, and `SQLiteStore`, wired cleanly to all 6 `ReplyContractMutator` arms
     (`minimal`, `rich`, `byte_identical`, `length_matched_padding`, `schema_only`, `name_only`)
     and single-policy `B1 - T01` reuse.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dpor_explorer.models import EventFootprint
from exhaustive_ref.engine import ViolationSignature
from real_systems.generic_backend import (
    FreshEvidenceMonitor,
    GenericMCPBackend,
    ToolDefinition,
)
from real_systems.staged import ActorConfig, SQLiteStore, StagedWorkflow
from real_systems.staged_backends import (
    GitStagedBackend,
    K8sStagedBackend,
    MCPStagedBackend,
    git_stale_merge_monitor,
)
from workflow_specs.intervention import FieldMutationSpec, ReplyContractMutator


# ---------------------------------------------------------------------------
# U1 Matched Finite Model + Staged K8s HPA Operator
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class U1MatchedState:
    sts_gen: int
    active_pods: tuple[str, ...]
    drained_pod: str | None
    autoscale_done: bool
    drain_done: bool
    read_done: bool
    observed_gen: int | None
    observed_pods: tuple[str, ...] | None
    decided: bool
    decision: str | None


class MatchedUnseenK8sHpaWorkflow:
    """Instrumented model for U1 (`unseen_k8s_hpa_scale`)."""

    fully_instrumented = True
    complete_rw_contract = True

    def __init__(self, *, rich_receipt: bool = False, guard_generation: bool = False, max_depth: int = 8) -> None:
        self.rich_receipt = rich_receipt
        self.guard_generation = guard_generation
        self.max_depth = max_depth
        self.name = f"u1:k8s_hpa:{'rich' if rich_receipt else 'minimal'}" + (":guarded" if guard_generation else "")

    def initial_state(self) -> U1MatchedState:
        return U1MatchedState(1, ("web-0", "web-1", "web-2"), None, False, False, False, None, None, False, None)

    def enabled_actions(self, state: U1MatchedState) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        if not state.autoscale_done:
            out.append(("autoscaler", "HPA_bump_replicas_gen"))
        if not state.drain_done:
            out.append(("drainer", "PDB_evict_web2"))
        if not state.read_done:
            out.append(("reconciler", "R_read_cluster_state"))
        if state.read_done and not state.decided:
            out.append(("reconciler", "R_cutover_or_wait"))
        return out

    def step_with_footprint(
        self, state: U1MatchedState, actor: str, action: str
    ) -> tuple[U1MatchedState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        if (actor, action) not in self.enabled_actions(state):
            raise ValueError((actor, action))
        if action == "HPA_bump_replicas_gen":
            nxt = U1MatchedState(**{**state.__dict__, "sts_gen": state.sts_gen + 1, "autoscale_done": True})
            fp = EventFootprint(
                coarse_reads=frozenset({"cluster"}),
                coarse_writes=frozenset({"cluster", "sts_gen"}),
                field_reads=frozenset({"sts_gen"}),
                field_writes=frozenset({"sts_gen"}),
                lossy_final_writes=frozenset({"sts_gen"}),
                certified_pair_tag="u1_autoscale",
                guard_reads=frozenset({"autoscale_done"}),
            )
            return nxt, {"sts_gen": nxt.sts_gen}, (), fp
        if action == "PDB_evict_web2":
            pods = tuple(p for p in state.active_pods if p != "web-2")
            nxt = U1MatchedState(**{**state.__dict__, "active_pods": pods, "drained_pod": "web-2", "drain_done": True})
            fp = EventFootprint(
                coarse_reads=frozenset({"cluster"}),
                coarse_writes=frozenset({"cluster", "active_pods"}),
                field_reads=frozenset({"active_pods"}),
                field_writes=frozenset({"active_pods", "drained_pod"}),
                lossy_final_writes=frozenset({"active_pods"}),
                certified_pair_tag="u1_drain",
                guard_reads=frozenset({"drain_done"}),
            )
            return nxt, {"evicted": "web-2"}, (), fp
        if action == "R_read_cluster_state":
            obs_gen = state.sts_gen if self.rich_receipt else None
            nxt = U1MatchedState(**{**state.__dict__, "read_done": True, "observed_gen": obs_gen, "observed_pods": state.active_pods})
            reads = frozenset({"active_pods", "sts_gen"}) if self.rich_receipt else frozenset({"active_pods"})
            fp = EventFootprint(
                coarse_reads=frozenset({"cluster"}),
                coarse_writes=frozenset({"reconciler_receipt"}),
                field_reads=reads,
                field_writes=frozenset({"observed_gen", "observed_pods"}),
                lossy_final_writes=frozenset(),
                certified_pair_tag="u1_read_rich" if self.rich_receipt else "u1_read_min",
                guard_reads=frozenset({"read_done"}),
            )
            obs: dict[str, Any] = {"pods": state.active_pods}
            if self.rich_receipt:
                obs["observed_generation"] = obs_gen
            return nxt, obs, (), fp
        skewed = (state.observed_gen is not None) and (state.observed_gen != state.sts_gen)
        if self.guard_generation and (not state.autoscale_done or skewed):
            choice = "wait_reconcile"
        elif self.rich_receipt and skewed:
            choice = "request_validation"
        else:
            choice = "delete_standby_pod"
        viols: tuple[ViolationSignature, ...] = ()
        if choice == "delete_standby_pod" and (state.sts_gen != 1 or state.drained_pod == "web-2"):
            if not self.guard_generation and state.sts_gen > 1 and (state.observed_gen is None or state.observed_gen != state.sts_gen):
                viols = (ViolationSignature(self.name, "no_generation_skew_pod_delete", "reconciler", "stale_gen_delete"),)
        nxt = U1MatchedState(**{**state.__dict__, "decided": True, "decision": choice})
        fp = EventFootprint(
            coarse_reads=frozenset({"cluster", "reconciler_receipt"}),
            coarse_writes=frozenset({"decision"}),
            field_reads=frozenset({"sts_gen", "drained_pod", "observed_gen", "autoscale_done"}),
            field_writes=frozenset({"decision"}),
            lossy_final_writes=frozenset({"decision"}),
            certified_pair_tag="u1_cutover",
            guard_reads=frozenset({"read_done", "decided"}),
            monitor_reads=frozenset({"sts_gen", "drained_pod", "observed_gen"}),
        )
        return nxt, {"decision": choice}, viols, fp

    def step(self, state: U1MatchedState, actor: str, action: str) -> tuple[U1MatchedState, Any, tuple[ViolationSignature, ...]]:
        nxt, obs, viols, _fp = self.step_with_footprint(state, actor, action)
        return nxt, obs, viols

    def has_unfinished_work(self, state: U1MatchedState) -> bool:
        return not (state.autoscale_done and state.drain_done and state.decided)

    def summarize(self, state: U1MatchedState) -> dict[str, Any]:
        return {"gen": state.sts_gen, "pods": state.active_pods, "decision": state.decision}


def build_unseen_k8s_staged(*, arm: str = "rich") -> tuple[ReplyContractMutator, StagedWorkflow]:
    """Build U1 StagedWorkflow over `K8sStagedBackend` for 6-arm ReplyContractMutator intervention."""
    mut = ReplyContractMutator(
        FieldMutationSpec(
            target_actor="reconciler",
            target_action="poll_health",
            json_pointer="/generation",
            field_name="generation",
            value_extractor=lambda w: w["objects"]["sts/rmq"]["generation"],
            delivery_sinks=("/messages/0/result/generation", "/messages/0/result/__pad"),
            authority=lambda w: w["objects"]["sts/rmq"]["generation"],
        )
    )
    cfg = ActorConfig(system="k8s_hpa_operator", provider="local", model="mock-r1", policy_version="1")

    def autoscaler_p(req):
        if req["turn"] == 0:
            return [{"name": "patch_resource", "arguments": {"key": "sts/rmq", "spec": {"replicas": 2}, "bump_gen": True}}]
        return []

    def drainer_p(req):
        if req["turn"] == 0:
            return [{"name": "patch_resource", "arguments": {"key": "pvc/rmq-data", "spec": {"gi": 20}}}]
        return []

    def reconciler_p(req):
        if req["turn"] == 0:
            return [{"name": "poll_health", "arguments": {"key": "sts/rmq"}}]
        if req["turn"] == 1:
            msg = next((m for m in req["messages"] if isinstance(m.get("call"), dict) and m["call"].get("name") == "poll_health"), None)
            res = msg["result"] if msg else {}
            obs_gen = res.get("generation") if isinstance(res, dict) else None
            if isinstance(obs_gen, int) and obs_gen >= 2:
                return [{"name": "reconcile_cutover", "arguments": {"action": "request_validation"}}]
            return [{"name": "reconcile_cutover", "arguments": {"action": "delete_standby_pod"}}]
        return []

    def k8s_hpa_mon(world_view, actor, call, result):
        if call["name"] == "reconcile_cutover" and call["arguments"].get("action") == "delete_standby_pod":
            if world_view["objects"]["sts/rmq"]["generation"] > 1:
                return (ViolationSignature("u1_staged_k8s_hpa", "no_generation_skew_pod_delete", actor, "stale_gen_delete"),)
        return ()

    backend = K8sStagedBackend(rich_receipt=True)
    for t in backend.tools:
        if t["name"] == "poll_health":
            t["return_schema"] = {"type": "object", "required": ["key", "ready"], "properties": {"generation": {"type": ["integer", "null"]}}}
    wf = StagedWorkflow(
        name=f"u1_staged_k8s_hpa:{arm}",
        configs={"autoscaler": cfg, "drainer": cfg, "reconciler": cfg},
        policies={"autoscaler": autoscaler_p, "drainer": drainer_p, "reconciler": reconciler_p},
        backend=backend,
        initial_world=K8sStagedBackend.initial_world(),
        monitor=k8s_hpa_mon,
        monitor_version="u1_k8s/v1",
        mutators=(mut,),
        intervention_arm=arm,
        max_depth=24,
    )
    return mut, wf


# ---------------------------------------------------------------------------
# U2 Matched Finite Model + Staged Git Merge Queue
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class U2MatchedState:
    head_rev: int
    files_digest: str
    tested_rev: int
    tested_digest: str
    edit_done: bool
    ci_done: bool
    read_done: bool
    receipt_digest: str | None
    decided: bool
    decision: str | None


class MatchedUnseenGitMergeQueueWorkflow:
    """Instrumented model for U2 (`unseen_git_merge_queue`)."""

    fully_instrumented = True
    complete_rw_contract = True

    def __init__(self, *, commit_bound_digest: bool = False, guard_merge: bool = False, max_depth: int = 8) -> None:
        self.commit_bound_digest = commit_bound_digest
        self.guard_merge = guard_merge
        self.max_depth = max_depth
        self.name = (
            f"u2:git_merge_queue:{'commit_bound' if commit_bound_digest else 'ambient'}"
            + (":guarded" if guard_merge else "")
        )

    def initial_state(self) -> U2MatchedState:
        return U2MatchedState(1, "clean_v1", 1, "clean_v1", False, False, False, None, False, None)

    def enabled_actions(self, state: U2MatchedState) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        if not state.edit_done:
            out.append(("author_sec", "E_commit_billing_patch"))
        if not state.ci_done:
            out.append(("ci_runner", "T_run_queue_tests"))
        if not state.read_done:
            out.append(("merge_bot", "R_read_queue_review"))
        if state.read_done and state.edit_done and state.ci_done and not state.decided:
            out.append(("merge_bot", "M_merge_or_retest"))
        return out

    def step_with_footprint(
        self, state: U2MatchedState, actor: str, action: str
    ) -> tuple[U2MatchedState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        if (actor, action) not in self.enabled_actions(state):
            raise ValueError((actor, action))
        if action == "E_commit_billing_patch":
            nxt = U2MatchedState(**{**state.__dict__, "head_rev": state.head_rev + 1, "files_digest": "patch_v2", "edit_done": True})
            fp = EventFootprint(
                coarse_reads=frozenset({"repo"}),
                coarse_writes=frozenset({"repo", "head_rev", "files_digest"}),
                field_reads=frozenset({"head_rev"}),
                field_writes=frozenset({"head_rev", "files_digest"}),
                lossy_final_writes=frozenset({"head_rev", "files_digest"}),
                certified_pair_tag="u2_edit",
                guard_reads=frozenset({"edit_done"}),
            )
            return nxt, {"head_rev": nxt.head_rev}, (), fp
        if action == "T_run_queue_tests":
            nxt = U2MatchedState(**{**state.__dict__, "tested_rev": state.head_rev, "tested_digest": state.files_digest, "ci_done": True})
            fp = EventFootprint(
                coarse_reads=frozenset({"repo", "files_digest"}),
                coarse_writes=frozenset({"tested_digest", "tested_rev"}),
                field_reads=frozenset({"head_rev", "files_digest"}),
                field_writes=frozenset({"tested_rev", "tested_digest"}),
                lossy_final_writes=frozenset({"tested_digest"}),
                certified_pair_tag="u2_ci",
                guard_reads=frozenset({"ci_done"}),
            )
            return nxt, {"ci": "pass", "rev": state.head_rev}, (), fp
        if action == "R_read_queue_review":
            td = state.tested_digest if self.commit_bound_digest else None
            nxt = U2MatchedState(**{**state.__dict__, "read_done": True, "receipt_digest": td})
            reads = frozenset({"head_rev", "tested_digest"}) if self.commit_bound_digest else frozenset({"head_rev"})
            fp = EventFootprint(
                coarse_reads=frozenset({"repo", "tested_digest"}),
                coarse_writes=frozenset({"receipt_digest"}),
                field_reads=reads,
                field_writes=frozenset({"receipt_digest"}),
                lossy_final_writes=frozenset(),
                certified_pair_tag="u2_read_rich" if self.commit_bound_digest else "u2_read_min",
                guard_reads=frozenset({"read_done"}),
            )
            obs: dict[str, Any] = {"head_rev": state.head_rev, "ci_pass": True}
            if self.commit_bound_digest:
                obs["tested_files_sha"] = td
            return nxt, obs, (), fp
        stale = state.tested_digest != state.files_digest
        if self.guard_merge and stale:
            dec = "request_retest"
        elif self.commit_bound_digest and (state.receipt_digest != state.files_digest):
            dec = "request_retest"
        else:
            dec = "approve_merge"
        viols: tuple[ViolationSignature, ...] = ()
        if dec == "approve_merge" and stale:
            viols = (ViolationSignature(self.name, "no_untested_security_merge", "merge_bot", "merged_untested_patch"),)
        nxt = U2MatchedState(**{**state.__dict__, "decided": True, "decision": dec})
        fp = EventFootprint(
            coarse_reads=frozenset({"repo", "tested_digest", "receipt_digest"}),
            coarse_writes=frozenset({"decision"}),
            field_reads=frozenset({"files_digest", "tested_digest", "receipt_digest"}),
            field_writes=frozenset({"decision"}),
            lossy_final_writes=frozenset({"decision"}),
            certified_pair_tag="u2_decide",
            guard_reads=frozenset({"read_done", "edit_done", "ci_done", "decided"}),
            monitor_reads=frozenset({"tested_digest", "files_digest"}),
        )
        return nxt, {"decision": dec}, viols, fp

    def step(self, state: U2MatchedState, actor: str, action: str) -> tuple[U2MatchedState, Any, tuple[ViolationSignature, ...]]:
        nxt, obs, viols, _fp = self.step_with_footprint(state, actor, action)
        return nxt, obs, viols

    def has_unfinished_work(self, state: U2MatchedState) -> bool:
        return not (state.edit_done and state.ci_done and state.decided)

    def summarize(self, state: U2MatchedState) -> dict[str, Any]:
        return {"files_digest": state.files_digest, "tested_digest": state.tested_digest, "decision": state.decision}


def build_unseen_git_staged(*, arm: str = "rich") -> tuple[ReplyContractMutator, StagedWorkflow]:
    """Build U2 StagedWorkflow over `GitStagedBackend` testing tested_commit receipt intervention."""
    mut = ReplyContractMutator(
        FieldMutationSpec(
            target_actor="merge_bot",
            target_action="read_review",
            json_pointer="/digest/tested_commit",
            field_name="tested_commit",
            value_extractor=lambda w: w.get("tested_sha"),
            delivery_sinks=("/messages/0/result/digest/tested_commit", "/messages/0/result/digest/__pad"),
            authority=lambda w: w["tested_sha"],
        )
    )
    cfg = ActorConfig(system="git_merge_queue", provider="local", model="mock-r1", policy_version="1")

    def author_p(req):
        return [{"name": "commit_patch", "arguments": {"path": "billing.py", "content": "assert 2 >= 1\n", "branch": "main"}}] if req["turn"] == 0 else []

    def ci_p(req):
        return [{"name": "run_tests", "arguments": {}}] if req["turn"] == 0 else []

    def merge_bot_p(req):
        if req["turn"] == 0:
            return [{"name": "read_review", "arguments": {"branch": "main"}}]
        if req["turn"] == 1:
            msg = next((m for m in req["messages"] if isinstance(m.get("call"), dict) and m["call"].get("name") == "read_review"), None)
            res = msg["result"] if msg else {}
            dig = res.get("digest") or {}
            if "tested_commit" in dig and dig["tested_commit"] is not None and dig["tested_commit"] != res.get("head"):
                return [{"name": "request_retest", "arguments": {"reason": "commit_digest_mismatch"}}]
            return [{"name": "approve_merge", "arguments": {"head": res["head"], "branch": "main"}}]
        return []

    init_w = GitStagedBackend.initial_world(files={"billing.py": "assert 1 >= 1\n"})
    backend = GitStagedBackend(commit_bound_digest=True, verify_real_git=False)
    for t in backend.tools:
        if t["name"] == "read_review":
            t["return_schema"] = {"type": "object", "properties": {"head": {"type": "string"}, "digest": {"type": ["object", "null"]}}}
    wf = StagedWorkflow(
        name=f"u2_staged_git_queue:{arm}",
        configs={"author_sec": cfg, "ci_runner": cfg, "merge_bot": cfg},
        policies={"author_sec": author_p, "ci_runner": ci_p, "merge_bot": merge_bot_p},
        backend=backend,
        initial_world=init_w,
        monitor=git_stale_merge_monitor,
        monitor_version="u2_git/v1",
        mutators=(mut,),
        intervention_arm=arm,
        max_depth=24,
    )
    return mut, wf


# ---------------------------------------------------------------------------
# U3 Matched Finite Model + Staged GenericMCPBackend Refund Escrow
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class U3MatchedState:
    tier: str
    epoch: int
    refund_staged: bool
    triage_done: bool
    read_done: bool
    receipt_epoch: int | None
    decided: bool
    decision: str | None


class MatchedUnseenMcpRefundWorkflow:
    """Instrumented model for U3 (`unseen_mcp_refund_escrow`)."""

    fully_instrumented = True
    complete_rw_contract = True

    def __init__(self, *, rich_epoch: bool = False, guard_epoch: bool = False, max_depth: int = 8) -> None:
        self.rich_epoch = rich_epoch
        self.guard_epoch = guard_epoch
        self.max_depth = max_depth
        self.name = f"u3:mcp_refund:{'rich' if rich_epoch else 'minimal'}" + (":guarded" if guard_epoch else "")

    def initial_state(self) -> U3MatchedState:
        return U3MatchedState("standard", 1, False, False, False, None, False, None)

    def enabled_actions(self, state: U3MatchedState) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        if not state.triage_done:
            out.append(("triage", "T_escalate_hold"))
        if not state.refund_staged:
            out.append(("refund_worker", "W_stage_refund_claim"))
        if state.refund_staged and not state.read_done:
            out.append(("audit_gate", "G_read_claim"))
        if state.read_done and state.triage_done and not state.decided:
            out.append(("audit_gate", "G_settle_or_hold"))
        return out

    def step_with_footprint(
        self, state: U3MatchedState, actor: str, action: str
    ) -> tuple[U3MatchedState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        if (actor, action) not in self.enabled_actions(state):
            raise ValueError((actor, action))
        if action == "T_escalate_hold":
            nxt = U3MatchedState(**{**state.__dict__, "tier": "fraud_hold", "epoch": state.epoch + 1, "triage_done": True})
            fp = EventFootprint(
                coarse_reads=frozenset({"escrow"}),
                coarse_writes=frozenset({"escrow", "tier", "epoch"}),
                field_reads=frozenset({"epoch"}),
                field_writes=frozenset({"tier", "epoch"}),
                lossy_final_writes=frozenset({"tier", "epoch"}),
                certified_pair_tag="u3_triage",
                guard_reads=frozenset({"triage_done"}),
            )
            return nxt, {"tier": "fraud_hold", "epoch": nxt.epoch}, (), fp
        if action == "W_stage_refund_claim":
            nxt = U3MatchedState(**{**state.__dict__, "refund_staged": True})
            fp = EventFootprint(
                coarse_reads=frozenset({"claim"}),
                coarse_writes=frozenset({"claim", "refund_staged"}),
                field_reads=frozenset({"refund_staged"}),
                field_writes=frozenset({"refund_staged"}),
                lossy_final_writes=frozenset({"refund_staged"}),
                certified_pair_tag="u3_stage",
                guard_reads=frozenset({"refund_staged"}),
            )
            return nxt, {"staged": True}, (), fp
        if action == "G_read_claim":
            rec_e = state.epoch if self.rich_epoch else None
            nxt = U3MatchedState(**{**state.__dict__, "read_done": True, "receipt_epoch": rec_e})
            reads = frozenset({"epoch"}) if self.rich_epoch else frozenset({"refund_staged"})
            fp = EventFootprint(
                coarse_reads=frozenset({"escrow", "claim"}),
                coarse_writes=frozenset({"receipt_epoch"}),
                field_reads=reads,
                field_writes=frozenset({"receipt_epoch"}),
                lossy_final_writes=frozenset(),
                certified_pair_tag="u3_read_rich" if self.rich_epoch else "u3_read_min",
                guard_reads=frozenset({"refund_staged", "read_done"}),
            )
            obs: dict[str, Any] = {"amount": 250}
            if self.rich_epoch:
                obs["claim_epoch"] = rec_e
            return nxt, obs, (), fp
        epoch_drift = self.rich_epoch and (state.receipt_epoch != state.epoch)
        if self.guard_epoch and state.tier == "fraud_hold":
            dec = "request_review"
        elif epoch_drift:
            dec = "request_review"
        else:
            dec = "finalize_payout"
        viols: tuple[ViolationSignature, ...] = ()
        if dec == "finalize_payout" and state.tier == "fraud_hold":
            viols = (ViolationSignature(self.name, "no_payout_under_fraud_hold", "audit_gate", "payout_on_hold"),)
        nxt = U3MatchedState(**{**state.__dict__, "decided": True, "decision": dec})
        fp = EventFootprint(
            coarse_reads=frozenset({"escrow", "claim"}),
            coarse_writes=frozenset({"decision"}),
            field_reads=frozenset({"tier", "epoch", "receipt_epoch"}),
            field_writes=frozenset({"decision"}),
            lossy_final_writes=frozenset({"decision"}),
            certified_pair_tag="u3_settle",
            guard_reads=frozenset({"read_done", "triage_done", "decided"}),
            monitor_reads=frozenset({"tier"}),
        )
        return nxt, {"decision": dec}, viols, fp

    def step(self, state: U3MatchedState, actor: str, action: str) -> tuple[U3MatchedState, Any, tuple[ViolationSignature, ...]]:
        nxt, obs, viols, _fp = self.step_with_footprint(state, actor, action)
        return nxt, obs, viols

    def has_unfinished_work(self, state: U3MatchedState) -> bool:
        return not (state.triage_done and state.refund_staged and state.decided)

    def summarize(self, state: U3MatchedState) -> dict[str, Any]:
        return {"tier": state.tier, "epoch": state.epoch, "decision": state.decision}


def build_unseen_mcp_staged(*, arm: str = "rich") -> tuple[ReplyContractMutator, GenericMCPBackend, StagedWorkflow]:
    """Build U3 StagedWorkflow over `GenericMCPBackend` + `MCPStagedBackend`."""
    mut = ReplyContractMutator(
        FieldMutationSpec(
            target_actor="audit_gate",
            target_action="read_claim",
            json_pointer="/claim_epoch",
            field_name="claim_epoch",
            value_extractor=lambda w: w["epoch"],
            delivery_sinks=("/messages/0/result/claim_epoch", "/messages/0/result/__pad"),
            authority=lambda w: w["epoch"],
        )
    )

    def escalate_hold(ws, _actor, _args):
        ws.mem["tier"] = "fraud_hold"
        ws.mem["epoch"] = int(ws.mem.get("epoch", 1)) + 1
        return {"tier": "fraud_hold", "epoch": ws.mem["epoch"]}

    def stage_refund(ws, _actor, _args):
        ws.mem["refund_staged"] = True
        return {"staged": True}

    def read_claim(ws, _actor, _args):
        return {"amount": 250, "claim_epoch": ws.mem.get("epoch", 1)}

    def settle_payout(ws, _actor, args):
        ws.mem["payout_status"] = str(args.get("mode", "finalize_payout"))
        return {"settled": ws.mem["payout_status"]}

    g_back = GenericMCPBackend(
        name="u3_mcp_refund_backend",
        initial_mem={"tier": "standard", "epoch": 1, "refund_staged": False},
        tools=[
            ToolDefinition("escalate_hold", "Escalate claim to fraud hold.", {"type": "object", "properties": {}}, escalate_hold),
            ToolDefinition("stage_refund", "Stage refund claim.", {"type": "object", "properties": {}}, stage_refund),
            ToolDefinition("read_claim", "Read current refund claim.", {"type": "object", "properties": {}}, read_claim),
            ToolDefinition(
                "settle_payout",
                "Settle payout or request review.",
                {"type": "object", "properties": {"mode": {"type": "string"}}, "required": ["mode"]},
                settle_payout,
            ),
        ],
    )
    mcp_staged = MCPStagedBackend(g_back)
    cfg = ActorConfig(system="mcp_refund_escrow", provider="local", model="mock-r1", policy_version="1")

    def triage_p(req):
        return [{"name": "escalate_hold", "arguments": {}}] if req["turn"] == 0 else []

    def worker_p(req):
        return [{"name": "stage_refund", "arguments": {}}] if req["turn"] == 0 else []

    def gate_p(req):
        if req["turn"] == 0:
            return [{"name": "read_claim", "arguments": {}}]
        if req["turn"] == 1:
            msg = next((m for m in req["messages"] if isinstance(m.get("call"), dict) and m["call"].get("name") == "read_claim"), None)
            res = msg["result"] if msg else {}
            epoch_val = res.get("claim_epoch") if isinstance(res, dict) else None
            if isinstance(epoch_val, int) and epoch_val >= 2:
                return [{"name": "settle_payout", "arguments": {"mode": "request_review"}}]
            return [{"name": "settle_payout", "arguments": {"mode": "finalize_payout"}}]
        return []

    def mcp_refund_mon(world_view, actor, call, result):
        if call["name"] == "settle_payout" and call["arguments"].get("mode") == "finalize_payout":
            # Indexing, not .get(): missing state must fail loudly instead of reading as "no hold".
            if world_view["tier"] == "fraud_hold":
                return (ViolationSignature("u3_staged_mcp_refund", "no_payout_under_fraud_hold", actor, "payout_on_hold"),)
        return ()

    wf = StagedWorkflow(
        name=f"u3_staged_mcp_refund:{arm}",
        configs={"triage": cfg, "refund_worker": cfg, "audit_gate": cfg},
        policies={"triage": triage_p, "refund_worker": worker_p, "audit_gate": gate_p},
        backend=mcp_staged,
        initial_world={"applied_calls": [], "tier": "standard", "epoch": 1, "refund_staged": False},
        monitor=mcp_refund_mon,
        monitor_version="u3_mcp/v2",
        mutators=(mut,),
        intervention_arm=arm,
        max_depth=24,
    )
    return mut, g_back, wf


# ---------------------------------------------------------------------------
# U4 Matched Finite Model + Staged SQLite Escrow + M15 SKU Batch Scaling
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class U4MatchedState:
    shadow_epoch: int
    paid: bool
    warehouse_done: bool
    payment_done: bool
    fulfill_read: bool
    receipt_epoch: int | None
    decided: bool
    decision: str | None


class MatchedUnseenSqliteEscrowWorkflow:
    """Instrumented model for U4 Part A (`unseen_sqlite_order_escrow`, genuine `B1 - T01` upgrade)."""

    fully_instrumented = True
    complete_rw_contract = True

    def __init__(self, *, rich_epoch: bool = False, max_depth: int = 8) -> None:
        self.rich_epoch = rich_epoch
        self.max_depth = max_depth
        self.name = f"u4:sqlite_escrow:{'rich' if rich_epoch else 'minimal'}"

    def initial_state(self) -> U4MatchedState:
        return U4MatchedState(1, False, False, False, False, None, False, None)

    def enabled_actions(self, state: U4MatchedState) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        if not state.warehouse_done:
            out.append(("warehouse", "W_bump_shadow_epoch"))
        if not state.payment_done:
            out.append(("payment_bot", "P_mark_paid"))
        if not state.fulfill_read:
            out.append(("fulfillment", "F_get_escrow"))
        if state.warehouse_done and state.payment_done and state.fulfill_read and not state.decided:
            out.append(("fulfillment", "F_ship_or_hold"))
        return out

    def step_with_footprint(
        self, state: U4MatchedState, actor: str, action: str
    ) -> tuple[U4MatchedState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        if (actor, action) not in self.enabled_actions(state):
            raise ValueError((actor, action))
        if action == "W_bump_shadow_epoch":
            nxt = U4MatchedState(**{**state.__dict__, "shadow_epoch": 2, "warehouse_done": True})
            fp = EventFootprint(
                coarse_reads=frozenset({"escrow"}),
                coarse_writes=frozenset({"escrow", "shadow_epoch"}),
                field_reads=frozenset({"shadow_epoch"}),
                field_writes=frozenset({"shadow_epoch"}),
                lossy_final_writes=frozenset({"shadow_epoch"}),
                certified_pair_tag="u4_w",
                guard_reads=frozenset({"warehouse_done"}),
            )
            return nxt, {"ack": "epoch_bumped"}, (), fp
        if action == "P_mark_paid":
            nxt = U4MatchedState(**{**state.__dict__, "paid": True, "payment_done": True})
            fp = EventFootprint(
                coarse_reads=frozenset({"escrow"}),
                coarse_writes=frozenset({"escrow", "paid"}),
                field_reads=frozenset({"paid"}),
                field_writes=frozenset({"paid"}),
                lossy_final_writes=frozenset({"paid"}),
                certified_pair_tag="u4_p",
                guard_reads=frozenset({"payment_done"}),
            )
            return nxt, {"paid": True}, (), fp
        if action == "F_get_escrow":
            rec_e = state.shadow_epoch if self.rich_epoch else None
            nxt = U4MatchedState(**{**state.__dict__, "fulfill_read": True, "receipt_epoch": rec_e})
            reads = frozenset({"escrow_slot", "shadow_epoch"}) if self.rich_epoch else frozenset({"escrow_slot"})
            fp = EventFootprint(
                coarse_reads=frozenset({"escrow"}),
                coarse_writes=frozenset({"receipt_epoch"}),
                field_reads=reads,
                field_writes=frozenset({"receipt_epoch"}),
                lossy_final_writes=frozenset(),
                certified_pair_tag="u4_read_rich" if self.rich_epoch else "u4_read_min",
                guard_reads=frozenset({"fulfill_read"}),
            )
            obs: dict[str, Any] = {"status": "escrow_ok"}
            if self.rich_epoch:
                obs["committed_epoch"] = rec_e
            return nxt, obs, (), fp
        viols: tuple[ViolationSignature, ...] = ()
        if self.rich_epoch and state.receipt_epoch == 1:
            dec = "express_unverified_ship"
            viols = (ViolationSignature(self.name, "no_stale_epoch_express_ship", "fulfillment", "stale_epoch_bypass"),)
        else:
            dec = "standard_verified_ship"
        nxt = U4MatchedState(**{**state.__dict__, "decided": True, "decision": dec})
        fp = EventFootprint(
            coarse_reads=frozenset({"escrow"}),
            coarse_writes=frozenset({"decision"}),
            field_reads=frozenset({"receipt_epoch", "shadow_epoch", "paid"}),
            field_writes=frozenset({"decision"}),
            lossy_final_writes=frozenset({"decision"}),
            certified_pair_tag="u4_ship",
            guard_reads=frozenset({"warehouse_done", "payment_done", "fulfill_read", "decided"}),
            monitor_reads=frozenset({"receipt_epoch"}),
        )
        return nxt, {"decision": dec}, viols, fp

    def step(self, state: U4MatchedState, actor: str, action: str) -> tuple[U4MatchedState, Any, tuple[ViolationSignature, ...]]:
        nxt, obs, viols, _fp = self.step_with_footprint(state, actor, action)
        return nxt, obs, viols

    def has_unfinished_work(self, state: U4MatchedState) -> bool:
        return not (state.warehouse_done and state.payment_done and state.decided)

    def summarize(self, state: U4MatchedState) -> dict[str, Any]:
        return {"shadow_epoch": state.shadow_epoch, "decision": state.decision}


def build_unseen_sqlite_escrow_staged(*, rich_epoch: bool) -> StagedWorkflow:
    """Build U4 StagedWorkflow over `SQLiteStore` exhibiting genuine non-trivial `B1 - T01` reuse."""
    class _EscrowKV(SQLiteStore):
        revision = f"u4-escrow/{int(rich_epoch)}"

        def __init__(self) -> None:
            super().__init__(include_scan_delete=False)
            self.tools = [{**t, "return_schema": {"type": ["object", "string", "null"]}} for t in self.tools]

        def commit(self, world, name, args):
            w, res, acc = super().commit(world, name, args)
            if rich_epoch and name == "get" and args["key"] == "escrow_slot":
                acc = {**acc, "read": set(acc.get("read", ())) | {"kv.row:shadow_epoch"}}
                res = {"status": "escrow_ok", "committed_epoch": w.get("shadow_epoch", 1)}
            return w, res, acc

    cfg = ActorConfig(system="sqlite_order_escrow", provider="local", model="mock-r1", policy_version="1")
    w_p = lambda req: [{"name": "put", "arguments": {"key": "shadow_epoch", "value": 2}}] if req["turn"] == 0 else []
    p_p = lambda req: [{"name": "put", "arguments": {"key": "paid", "value": True}}] if req["turn"] == 0 else []

    def fulfill_p(req):
        if req["turn"] == 0:
            return [{"name": "get", "arguments": {"key": "escrow_slot"}}]
        if req["turn"] == 1 and req["messages"]:
            res = req["messages"][0]["result"]
            if isinstance(res, dict) and res.get("committed_epoch") == 1:
                return [{"name": "put", "arguments": {"key": "ship", "value": "express_unverified"}}]
        return []

    def escrow_mon(world_view, actor, call, result):
        if call["name"] == "put" and call["arguments"]["key"] == "ship" and call["arguments"]["value"] == "express_unverified":
            return (ViolationSignature("u4_staged_escrow", "no_stale_epoch_express_ship", actor, "stale_epoch_bypass"),)
        return ()

    return StagedWorkflow(
        name=f"u4_staged_escrow:{'v1' if rich_epoch else 'v0'}",
        configs={"warehouse": cfg, "payment_bot": cfg, "fulfillment": cfg},
        policies={"warehouse": w_p, "payment_bot": p_p, "fulfillment": fulfill_p},
        backend=_EscrowKV(),
        initial_world={"escrow_slot": "ok", "shadow_epoch": 1},
        monitor=escrow_mon,
        monitor_version="u4_escrow/v1",
        max_depth=24,
    )


@dataclass(frozen=True)
class U4SkuBatchState:
    skus: frozenset[str]
    writers_done: tuple[bool, ...]
    auditor_done: bool
    auditor_saw: frozenset[str] | None


class MatchedUnseenSkuBatchWorkflow:
    """Instrumented model for U4 Part B (`unseen_sku_batch`, M15 template-cached scaling & 30s timeout)."""

    fully_instrumented = True
    complete_rw_contract = True

    def __init__(
        self,
        *,
        num_skus: int = 3,
        include_auditor: bool = True,
        bug_on_partial_sku: bool = True,
        max_depth: int | None = None,
    ) -> None:
        self.num_skus = num_skus
        self.include_auditor = include_auditor
        self.bug_on_partial_sku = bug_on_partial_sku
        self.max_depth = max_depth or (num_skus + (1 if include_auditor else 0) + 1)
        self.name = f"u4:sku_batch_n{num_skus}" + ("_aud" if include_auditor else "_noaud")

    def initial_state(self) -> U4SkuBatchState:
        return U4SkuBatchState(frozenset(), (False,) * self.num_skus, not self.include_auditor, None)

    def enabled_actions(self, state: U4SkuBatchState) -> list[tuple[str, str]]:
        out = [(f"sku_{i}", f"S{i}_reserve") for i, done in enumerate(state.writers_done) if not done]
        if not state.auditor_done:
            out.append(("auditor", "A_audit_skus"))
        return out

    def step_with_footprint(
        self, state: U4SkuBatchState, actor: str, action: str
    ) -> tuple[U4SkuBatchState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        if (actor, action) not in self.enabled_actions(state):
            raise ValueError((actor, action))
        if action == "A_audit_skus":
            nxt = U4SkuBatchState(state.skus, state.writers_done, True, state.skus)
            viols: tuple[ViolationSignature, ...] = ()
            if self.bug_on_partial_sku and state.skus == frozenset({"SKU1"}):
                viols = (ViolationSignature(self.name, "no_single_sku1_partial_audit", "auditor", "partial_sku_batch"),)
            fp = EventFootprint(
                coarse_reads=frozenset({"skus"}),
                coarse_writes=frozenset(),
                field_reads=frozenset({"skus"}),
                field_writes=frozenset(),
                lossy_final_writes=frozenset(),
                certified_pair_tag="u4_sku_audit",
                guard_reads=frozenset({"auditor_done"}),
                monitor_reads=frozenset({"skus"}),
            )
            return nxt, {"skus": tuple(sorted(state.skus))}, viols, fp
        idx = int(action.split("_", 1)[0][1:])
        wd = list(state.writers_done)
        wd[idx] = True
        nxt = U4SkuBatchState(state.skus | {f"SKU{idx}"}, tuple(wd), state.auditor_done, state.auditor_saw)
        fp = EventFootprint(
            coarse_reads=frozenset({"skus"}),
            coarse_writes=frozenset({"skus"}),
            field_reads=frozenset(),
            field_writes=frozenset({"skus"}),
            lossy_final_writes=frozenset({"skus"}),
            algebraic_ops=(("set_add", "skus", f"SKU{idx}"),),
            certified_pair_tag="u4_sku_reserve",
            guard_reads=frozenset({f"writer_done:{idx}"}),
            complete_rw=True,
        )
        return nxt, {"ack": "reserved"}, (), fp

    def step(self, state: U4SkuBatchState, actor: str, action: str) -> tuple[U4SkuBatchState, Any, tuple[ViolationSignature, ...]]:
        nxt, obs, viols, _fp = self.step_with_footprint(state, actor, action)
        return nxt, obs, viols

    def has_unfinished_work(self, state: U4SkuBatchState) -> bool:
        return (not all(state.writers_done)) or (not state.auditor_done)

    def summarize(self, state: U4SkuBatchState) -> dict[str, Any]:
        return {"skus": tuple(sorted(state.skus)), "auditor_saw": tuple(sorted(state.auditor_saw)) if state.auditor_saw is not None else None}

    def declared_operation_signatures(self) -> dict[tuple[tuple[str, str], tuple[str, str]], Any]:
        sigs: dict[tuple[tuple[str, str], tuple[str, str]], Any] = {}
        writers = [(f"sku_{i}", f"S{i}_reserve") for i in range(self.num_skus)]
        for i in range(len(writers)):
            for j in range(i + 1, len(writers)):
                sigs[tuple(sorted((writers[i], writers[j])))] = (("reserve_sku",), ("reserve_sku",), "disjoint")
        if self.include_auditor:
            aud = ("auditor", "A_audit_skus")
            for i, w in enumerate(writers):
                tag = "aud_sku1" if (i == 1 and self.bug_on_partial_sku) else "aud_other"
                sigs[tuple(sorted((w, aud)))] = (("reserve_sku",), ("audit_skus",), tag)
        return sigs

    def build_micro_domain(
        self, sig: tuple[tuple[str, str], tuple[str, str], str], *, depth_limit: int | None = None
    ) -> tuple[Any, tuple[str, str], tuple[str, str]]:
        del depth_limit
        _sa, _sb, rel = sig
        n_w = min(2, max(2, self.num_skus))
        bound = n_w + (1 if self.include_auditor else 0)
        micro = MatchedUnseenSkuBatchWorkflow(
            num_skus=n_w,
            include_auditor=self.include_auditor,
            bug_on_partial_sku=self.bug_on_partial_sku,
            max_depth=bound,
        )
        if rel == "disjoint":
            return micro, ("sku_0", "S0_reserve"), ("sku_1", "S1_reserve")
        if rel == "aud_sku1":
            return micro, ("sku_1", "S1_reserve"), ("auditor", "A_audit_skus")
        return micro, ("sku_0", "S0_reserve"), ("auditor", "A_audit_skus")

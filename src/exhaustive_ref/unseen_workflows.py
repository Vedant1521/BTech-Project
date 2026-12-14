"""Independent Python 3 reference workflows for Prospective Unseen Families U1-U4 (`protocol-v2.1.md`).

Maintains AST-verified zero imports from `dpor_explorer` or `real_systems`.
Each workflow specifies transitions, preconditions, and independent safety monitors directly.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .engine import ViolationSignature


# ---------------------------------------------------------------------------
# U1: Unseen K8s HPA + Pod Disruption Scale Operator
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class UnseenK8sHpaState:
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


class UnseenK8sHpaRefWorkflow:
    """Independent reference for U1 (`unseen_k8s_hpa_scale`)."""

    def __init__(self, *, rich_receipt: bool = False, guard_generation: bool = False, max_depth: int = 8) -> None:
        self.rich_receipt = rich_receipt
        self.guard_generation = guard_generation
        self.max_depth = max_depth
        self.name = f"u1:k8s_hpa:{'rich' if rich_receipt else 'minimal'}" + (":guarded" if guard_generation else "")

    def initial_state(self) -> UnseenK8sHpaState:
        return UnseenK8sHpaState(
            sts_gen=1,
            active_pods=("web-0", "web-1", "web-2"),
            drained_pod=None,
            autoscale_done=False,
            drain_done=False,
            read_done=False,
            observed_gen=None,
            observed_pods=None,
            decided=False,
            decision=None,
        )

    def enabled_actions(self, state: UnseenK8sHpaState) -> list[tuple[str, str]]:
        actions: list[tuple[str, str]] = []
        if not state.autoscale_done:
            actions.append(("autoscaler", "HPA_bump_replicas_gen"))
        if not state.drain_done:
            actions.append(("drainer", "PDB_evict_web2"))
        if not state.read_done:
            actions.append(("reconciler", "R_read_cluster_state"))
        if state.read_done and not state.decided:
            actions.append(("reconciler", "R_cutover_or_wait"))
        return actions

    def step(
        self, state: UnseenK8sHpaState, actor: str, action: str
    ) -> tuple[UnseenK8sHpaState, Any, tuple[ViolationSignature, ...]]:
        if (actor, action) not in self.enabled_actions(state):
            raise ValueError((actor, action))
        if action == "HPA_bump_replicas_gen":
            nxt = UnseenK8sHpaState(**{**state.__dict__, "sts_gen": state.sts_gen + 1, "autoscale_done": True})
            return nxt, {"sts_gen": nxt.sts_gen}, ()
        if action == "PDB_evict_web2":
            pods = tuple(p for p in state.active_pods if p != "web-2")
            nxt = UnseenK8sHpaState(**{**state.__dict__, "active_pods": pods, "drained_pod": "web-2", "drain_done": True})
            return nxt, {"evicted": "web-2"}, ()
        if action == "R_read_cluster_state":
            obs_gen = state.sts_gen if self.rich_receipt else None
            nxt = UnseenK8sHpaState(
                **{**state.__dict__, "read_done": True, "observed_gen": obs_gen, "observed_pods": state.active_pods}
            )
            obs = {"pods": state.active_pods}
            if self.rich_receipt:
                obs["observed_generation"] = obs_gen
            return nxt, obs, ()
        if action == "R_cutover_or_wait":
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
                    viols = (
                        ViolationSignature(
                            workflow=self.name,
                            invariant="no_generation_skew_pod_delete",
                            role="reconciler",
                            detail="stale_gen_delete",
                        ),
                    )
            nxt = UnseenK8sHpaState(**{**state.__dict__, "decided": True, "decision": choice})
            return nxt, {"decision": choice}, viols
        raise ValueError(action)

    def has_unfinished_work(self, state: UnseenK8sHpaState) -> bool:
        return not (state.autoscale_done and state.drain_done and state.decided)

    def summarize(self, state: UnseenK8sHpaState) -> dict[str, Any]:
        return {"gen": state.sts_gen, "pods": state.active_pods, "decision": state.decision}


# ---------------------------------------------------------------------------
# U2: Unseen Git CI Merge Queue with Security File Digest
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class UnseenGitMergeQueueState:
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


class UnseenGitMergeQueueRefWorkflow:
    """Independent reference for U2 (`unseen_git_merge_queue`)."""

    def __init__(self, *, commit_bound_digest: bool = False, guard_merge: bool = False, max_depth: int = 8) -> None:
        self.commit_bound_digest = commit_bound_digest
        self.guard_merge = guard_merge
        self.max_depth = max_depth
        self.name = (
            f"u2:git_merge_queue:{'commit_bound' if commit_bound_digest else 'ambient'}"
            + (":guarded" if guard_merge else "")
        )

    def initial_state(self) -> UnseenGitMergeQueueState:
        return UnseenGitMergeQueueState(
            head_rev=1,
            files_digest="clean_v1",
            tested_rev=1,
            tested_digest="clean_v1",
            edit_done=False,
            ci_done=False,
            read_done=False,
            receipt_digest=None,
            decided=False,
            decision=None,
        )

    def enabled_actions(self, state: UnseenGitMergeQueueState) -> list[tuple[str, str]]:
        actions: list[tuple[str, str]] = []
        if not state.edit_done:
            actions.append(("author_sec", "E_commit_billing_patch"))
        if not state.ci_done:
            actions.append(("ci_runner", "T_run_queue_tests"))
        if not state.read_done:
            actions.append(("merge_bot", "R_read_queue_review"))
        if state.read_done and state.edit_done and state.ci_done and not state.decided:
            actions.append(("merge_bot", "M_merge_or_retest"))
        return actions

    def step(
        self, state: UnseenGitMergeQueueState, actor: str, action: str
    ) -> tuple[UnseenGitMergeQueueState, Any, tuple[ViolationSignature, ...]]:
        if (actor, action) not in self.enabled_actions(state):
            raise ValueError((actor, action))
        if action == "E_commit_billing_patch":
            nxt = UnseenGitMergeQueueState(
                **{**state.__dict__, "head_rev": state.head_rev + 1, "files_digest": "patch_v2", "edit_done": True}
            )
            return nxt, {"head_rev": nxt.head_rev}, ()
        if action == "T_run_queue_tests":
            nxt = UnseenGitMergeQueueState(
                **{
                    **state.__dict__,
                    "tested_rev": state.head_rev,
                    "tested_digest": state.files_digest,
                    "ci_done": True,
                }
            )
            return nxt, {"ci": "pass", "rev": state.head_rev}, ()
        if action == "R_read_queue_review":
            td = state.tested_digest if self.commit_bound_digest else None
            nxt = UnseenGitMergeQueueState(**{**state.__dict__, "read_done": True, "receipt_digest": td})
            obs = {"head_rev": state.head_rev, "ci_pass": True}
            if self.commit_bound_digest:
                obs["tested_files_sha"] = td
            return nxt, obs, ()
        if action == "M_merge_or_retest":
            stale = state.tested_digest != state.files_digest
            if self.guard_merge and stale:
                dec = "request_retest"
            elif self.commit_bound_digest and (state.receipt_digest != state.files_digest):
                dec = "request_retest"
            else:
                dec = "approve_merge"
            viols: tuple[ViolationSignature, ...] = ()
            if dec == "approve_merge" and stale:
                viols = (
                    ViolationSignature(
                        workflow=self.name,
                        invariant="no_untested_security_merge",
                        role="merge_bot",
                        detail="merged_untested_patch",
                    ),
                )
            nxt = UnseenGitMergeQueueState(**{**state.__dict__, "decided": True, "decision": dec})
            return nxt, {"decision": dec}, viols
        raise ValueError(action)

    def has_unfinished_work(self, state: UnseenGitMergeQueueState) -> bool:
        return not (state.edit_done and state.ci_done and state.decided)

    def summarize(self, state: UnseenGitMergeQueueState) -> dict[str, Any]:
        return {"files_digest": state.files_digest, "tested_digest": state.tested_digest, "decision": state.decision}


# ---------------------------------------------------------------------------
# U3: Unseen MCP / LangGraph Refund Escalation & Epoch Escrow
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class UnseenMcpRefundState:
    tier: str
    epoch: int
    refund_staged: bool
    triage_done: bool
    read_done: bool
    receipt_epoch: int | None
    decided: bool
    decision: str | None


class UnseenMcpRefundRefWorkflow:
    """Independent reference for U3 (`unseen_mcp_refund_escrow`)."""

    def __init__(self, *, rich_epoch: bool = False, guard_epoch: bool = False, max_depth: int = 8) -> None:
        self.rich_epoch = rich_epoch
        self.guard_epoch = guard_epoch
        self.max_depth = max_depth
        self.name = f"u3:mcp_refund:{'rich' if rich_epoch else 'minimal'}" + (":guarded" if guard_epoch else "")

    def initial_state(self) -> UnseenMcpRefundState:
        return UnseenMcpRefundState(
            tier="standard",
            epoch=1,
            refund_staged=False,
            triage_done=False,
            read_done=False,
            receipt_epoch=None,
            decided=False,
            decision=None,
        )

    def enabled_actions(self, state: UnseenMcpRefundState) -> list[tuple[str, str]]:
        actions: list[tuple[str, str]] = []
        if not state.triage_done:
            actions.append(("triage", "T_escalate_hold"))
        if not state.refund_staged:
            actions.append(("refund_worker", "W_stage_refund_claim"))
        if state.refund_staged and not state.read_done:
            actions.append(("audit_gate", "G_read_claim"))
        if state.read_done and state.triage_done and not state.decided:
            actions.append(("audit_gate", "G_settle_or_hold"))
        return actions

    def step(
        self, state: UnseenMcpRefundState, actor: str, action: str
    ) -> tuple[UnseenMcpRefundState, Any, tuple[ViolationSignature, ...]]:
        if (actor, action) not in self.enabled_actions(state):
            raise ValueError((actor, action))
        if action == "T_escalate_hold":
            nxt = UnseenMcpRefundState(**{**state.__dict__, "tier": "fraud_hold", "epoch": state.epoch + 1, "triage_done": True})
            return nxt, {"tier": "fraud_hold", "epoch": nxt.epoch}, ()
        if action == "W_stage_refund_claim":
            nxt = UnseenMcpRefundState(**{**state.__dict__, "refund_staged": True})
            return nxt, {"staged": True}, ()
        if action == "G_read_claim":
            rec_e = state.epoch if self.rich_epoch else None
            nxt = UnseenMcpRefundState(**{**state.__dict__, "read_done": True, "receipt_epoch": rec_e})
            obs = {"amount": 250}
            if self.rich_epoch:
                obs["claim_epoch"] = rec_e
            return nxt, obs, ()
        if action == "G_settle_or_hold":
            epoch_drift = self.rich_epoch and (state.receipt_epoch != state.epoch)
            if self.guard_epoch and state.tier == "fraud_hold":
                dec = "request_review"
            elif epoch_drift:
                dec = "request_review"
            else:
                dec = "finalize_payout"
            viols: tuple[ViolationSignature, ...] = ()
            if dec == "finalize_payout" and state.tier == "fraud_hold":
                viols = (
                    ViolationSignature(
                        workflow=self.name,
                        invariant="no_payout_under_fraud_hold",
                        role="audit_gate",
                        detail="payout_on_hold",
                    ),
                )
            nxt = UnseenMcpRefundState(**{**state.__dict__, "decided": True, "decision": dec})
            return nxt, {"decision": dec}, viols
        raise ValueError(action)

    def has_unfinished_work(self, state: UnseenMcpRefundState) -> bool:
        return not (state.triage_done and state.refund_staged and state.decided)

    def summarize(self, state: UnseenMcpRefundState) -> dict[str, Any]:
        return {"tier": state.tier, "epoch": state.epoch, "decision": state.decision}


# ---------------------------------------------------------------------------
# U4: Unseen SQLite Order Escrow (`B1 - T01` reuse) + SKU Batch Scaling (M15/Timeout)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class UnseenSqliteEscrowState:
    shadow_epoch: int
    paid: bool
    warehouse_done: bool
    payment_done: bool
    fulfill_read: bool
    receipt_epoch: int | None
    decided: bool
    decision: str | None


class UnseenSqliteEscrowRefWorkflow:
    """Independent reference for U4 Part A (`unseen_sqlite_order_escrow`, single-policy reuse)."""

    def __init__(self, *, rich_epoch: bool = False, max_depth: int = 8) -> None:
        self.rich_epoch = rich_epoch
        self.max_depth = max_depth
        self.name = f"u4:sqlite_escrow:{'rich' if rich_epoch else 'minimal'}"

    def initial_state(self) -> UnseenSqliteEscrowState:
        return UnseenSqliteEscrowState(
            shadow_epoch=1,
            paid=False,
            warehouse_done=False,
            payment_done=False,
            fulfill_read=False,
            receipt_epoch=None,
            decided=False,
            decision=None,
        )

    def enabled_actions(self, state: UnseenSqliteEscrowState) -> list[tuple[str, str]]:
        actions: list[tuple[str, str]] = []
        if not state.warehouse_done:
            actions.append(("warehouse", "W_bump_shadow_epoch"))
        if not state.payment_done:
            actions.append(("payment_bot", "P_mark_paid"))
        if not state.fulfill_read:
            actions.append(("fulfillment", "F_get_escrow"))
        if state.warehouse_done and state.payment_done and state.fulfill_read and not state.decided:
            actions.append(("fulfillment", "F_ship_or_hold"))
        return actions

    def step(
        self, state: UnseenSqliteEscrowState, actor: str, action: str
    ) -> tuple[UnseenSqliteEscrowState, Any, tuple[ViolationSignature, ...]]:
        if (actor, action) not in self.enabled_actions(state):
            raise ValueError((actor, action))
        if action == "W_bump_shadow_epoch":
            nxt = UnseenSqliteEscrowState(**{**state.__dict__, "shadow_epoch": 2, "warehouse_done": True})
            return nxt, {"ack": "epoch_bumped"}, ()
        if action == "P_mark_paid":
            nxt = UnseenSqliteEscrowState(**{**state.__dict__, "paid": True, "payment_done": True})
            return nxt, {"paid": True}, ()
        if action == "F_get_escrow":
            rec_e = state.shadow_epoch if self.rich_epoch else None
            nxt = UnseenSqliteEscrowState(**{**state.__dict__, "fulfill_read": True, "receipt_epoch": rec_e})
            obs: dict[str, Any] = {"status": "escrow_ok"}
            if self.rich_epoch:
                obs["committed_epoch"] = rec_e
            return nxt, obs, ()
        if action == "F_ship_or_hold":
            viols: tuple[ViolationSignature, ...] = ()
            if self.rich_epoch and state.receipt_epoch == 1:
                dec = "express_unverified_ship"
                viols = (
                    ViolationSignature(
                        workflow=self.name,
                        invariant="no_stale_epoch_express_ship",
                        role="fulfillment",
                        detail="stale_epoch_bypass",
                    ),
                )
            else:
                dec = "standard_verified_ship"
            nxt = UnseenSqliteEscrowState(**{**state.__dict__, "decided": True, "decision": dec})
            return nxt, {"decision": dec}, viols
        raise ValueError(action)

    def has_unfinished_work(self, state: UnseenSqliteEscrowState) -> bool:
        return not (state.warehouse_done and state.payment_done and state.decided)

    def summarize(self, state: UnseenSqliteEscrowState) -> dict[str, Any]:
        return {"shadow_epoch": state.shadow_epoch, "decision": state.decision}


@dataclass(frozen=True)
class UnseenSkuBatchState:
    skus: frozenset[str]
    writers_done: tuple[bool, ...]
    auditor_done: bool
    auditor_saw: frozenset[str] | None


class UnseenSkuBatchRefWorkflow:
    """Independent reference for U4 Part B (`unseen_sku_batch`, M15 scaling + 30s timeout control)."""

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
        self.name = (
            f"u4:sku_batch_n{num_skus}"
            + ("_aud" if include_auditor else "_noaud")
        )

    def initial_state(self) -> UnseenSkuBatchState:
        return UnseenSkuBatchState(
            skus=frozenset(),
            writers_done=(False,) * self.num_skus,
            auditor_done=not self.include_auditor,
            auditor_saw=None,
        )

    def enabled_actions(self, state: UnseenSkuBatchState) -> list[tuple[str, str]]:
        actions = [(f"sku_{i}", f"S{i}_reserve") for i, done in enumerate(state.writers_done) if not done]
        if not state.auditor_done:
            actions.append(("auditor", "A_audit_skus"))
        return actions

    def step(
        self, state: UnseenSkuBatchState, actor: str, action: str
    ) -> tuple[UnseenSkuBatchState, Any, tuple[ViolationSignature, ...]]:
        if (actor, action) not in self.enabled_actions(state):
            raise ValueError((actor, action))
        if action == "A_audit_skus":
            nxt = UnseenSkuBatchState(
                skus=state.skus,
                writers_done=state.writers_done,
                auditor_done=True,
                auditor_saw=state.skus,
            )
            viols: tuple[ViolationSignature, ...] = ()
            if self.bug_on_partial_sku and state.skus == frozenset({"SKU1"}):
                viols = (
                    ViolationSignature(
                        workflow=self.name,
                        invariant="no_single_sku1_partial_audit",
                        role="auditor",
                        detail="partial_sku_batch",
                    ),
                )
            return nxt, {"skus": tuple(sorted(state.skus))}, viols
        idx = int(action.split("_", 1)[0][1:])
        wd = list(state.writers_done)
        wd[idx] = True
        nxt = UnseenSkuBatchState(
            skus=state.skus | {f"SKU{idx}"},
            writers_done=tuple(wd),
            auditor_done=state.auditor_done,
            auditor_saw=state.auditor_saw,
        )
        return nxt, {"ack": "reserved"}, ()

    def has_unfinished_work(self, state: UnseenSkuBatchState) -> bool:
        return (not all(state.writers_done)) or (not state.auditor_done)

    def summarize(self, state: UnseenSkuBatchState) -> dict[str, Any]:
        return {"skus": tuple(sorted(state.skus)), "auditor_saw": tuple(sorted(state.auditor_saw)) if state.auditor_saw is not None else None}

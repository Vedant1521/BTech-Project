"""Independent held-out finite reference workflows for M13–M14 (H1, H2, H3a, H3b).

All classes implement `exhaustive_ref.engine.FiniteWorkflow` using pure Python
stdlib and `ViolationSignature` only — strictly zero imports from `dpor_explorer`
so exhaustive ground-truth enumeration and M14 fork discovery remain independent.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .engine import ViolationSignature


# ---------------------------------------------------------------------------
# H1: cloud_fleet_scaled
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class H1SeqState:
    stage: int


class H1SequentialControlWorkflow:
    """Strictly sequential 3-shard drain control (`1` legal schedule)."""

    def __init__(self, *, num_shards: int = 3, max_depth: int = 8) -> None:
        self.num_shards = num_shards
        self.name = f"h1:sequential_control_k{num_shards}"
        self.max_depth = max_depth

    def initial_state(self) -> H1SeqState:
        return H1SeqState(stage=0)

    def enabled_actions(self, state: H1SeqState) -> list[tuple[str, str]]:
        if state.stage < self.num_shards:
            return [(f"shard_{state.stage}", f"S{state.stage}_drain_seq")]
        if state.stage == self.num_shards:
            return [("planner", "P_finalize_fleet")]
        return []

    def step(
        self, state: H1SeqState, actor: str, action: str
    ) -> tuple[H1SeqState, Any, tuple[ViolationSignature, ...]]:
        nxt = H1SeqState(stage=state.stage + 1)
        if action == "P_finalize_fleet":
            return nxt, {"finalized": True, "shards": self.num_shards}, ()
        return nxt, {"ack": "seq_ok", "stage": state.stage}, ()

    def has_unfinished_work(self, state: H1SeqState) -> bool:
        return state.stage <= self.num_shards

    def summarize(self, state: H1SeqState) -> dict[str, Any]:
        return {"stage": state.stage}


@dataclass(frozen=True)
class H1BatchState:
    progress: tuple[int, ...]


class H1IndependentBatchWorkflow:
    """K disjoint fleet shards executing 1 or 2 local steps per shard."""

    def __init__(
        self,
        *,
        num_shards: int = 3,
        steps_per_shard: int = 2,
        faulty_shard0: bool = False,
        max_depth: int = 12,
    ) -> None:
        self.num_shards = num_shards
        self.steps_per_shard = steps_per_shard
        self.faulty_shard0 = faulty_shard0
        self.name = (
            f"h1:independent_batch_k{num_shards}_s{steps_per_shard}"
            + ("_faulty0" if faulty_shard0 else "")
        )
        self.max_depth = max_depth

    def initial_state(self) -> H1BatchState:
        return H1BatchState(progress=(0,) * self.num_shards)

    def enabled_actions(self, state: H1BatchState) -> list[tuple[str, str]]:
        actions: list[tuple[str, str]] = []
        for idx, step_num in enumerate(state.progress):
            if step_num < self.steps_per_shard:
                act = f"S{idx}_stage_drain" if step_num == 0 else f"S{idx}_commit_drain"
                actions.append((f"shard_{idx}", act))
        return actions

    def step(
        self, state: H1BatchState, actor: str, action: str
    ) -> tuple[H1BatchState, Any, tuple[ViolationSignature, ...]]:
        idx = int(action.split("_", 1)[0][1:])
        prog = list(state.progress)
        prog[idx] += 1
        nxt = H1BatchState(progress=tuple(prog))
        viols: tuple[ViolationSignature, ...] = ()
        if self.faulty_shard0 and idx == 0 and prog[0] == self.steps_per_shard:
            viols = (
                ViolationSignature(
                    workflow=self.name,
                    invariant="shard0_quorum_preserved",
                    role="shard_0",
                    detail="drained_below_floor",
                ),
            )
        return nxt, {"ack": "shard_ok", "shard": idx, "step": prog[idx]}, viols

    def has_unfinished_work(self, state: H1BatchState) -> bool:
        return any(s < self.steps_per_shard for s in state.progress)

    def summarize(self, state: H1BatchState) -> dict[str, Any]:
        return {"progress": state.progress}


@dataclass(frozen=True)
class H1AdvisorySetState:
    advisories: frozenset[str]
    writers_done: tuple[bool, ...]
    reader_done: bool
    reader_saw: tuple[str, ...] | None


class H1SharedAdvisorySetWorkflow:
    """W workers insert tags into a SINGLE shared set `advisories` with constant acks.

    Even fine-grained field R/W DPOR cannot commute two writers because both write
    the exact same field `advisories`; only algebraic M08 certification commutes them
    while keeping `reader` dependent so partial-read bugs stay preserved.
    """

    def __init__(
        self,
        *,
        num_writers: int = 3,
        include_reader: bool = True,
        bug_on_partial_read: bool = True,
        max_depth: int = 8,
    ) -> None:
        self.num_writers = num_writers
        self.include_reader = include_reader
        self.bug_on_partial_read = bug_on_partial_read
        self.name = (
            f"h1:shared_advisory_w{num_writers}"
            + ("_reader" if include_reader else "_noreader")
        )
        self.max_depth = max_depth

    def initial_state(self) -> H1AdvisorySetState:
        return H1AdvisorySetState(
            advisories=frozenset(),
            writers_done=(False,) * self.num_writers,
            reader_done=not self.include_reader,
            reader_saw=None,
        )

    def enabled_actions(self, state: H1AdvisorySetState) -> list[tuple[str, str]]:
        actions: list[tuple[str, str]] = []
        for idx, done in enumerate(state.writers_done):
            if not done:
                actions.append((f"adv_{idx}", f"W{idx}_post_advisory"))
        if not state.reader_done:
            actions.append(("planner", "R_summarize_advisories"))
        return actions

    def step(
        self, state: H1AdvisorySetState, actor: str, action: str
    ) -> tuple[H1AdvisorySetState, Any, tuple[ViolationSignature, ...]]:
        if action == "R_summarize_advisories":
            seen = tuple(sorted(state.advisories))
            nxt = H1AdvisorySetState(
                advisories=state.advisories,
                writers_done=state.writers_done,
                reader_done=True,
                reader_saw=seen,
            )
            viols: tuple[ViolationSignature, ...] = ()
            # Default order puts W0->W1->W2 before R; partial subset ("Z1",) requires backtracking.
            if self.bug_on_partial_read and seen == ("Z1",):
                viols = (
                    ViolationSignature(
                        workflow=self.name,
                        invariant="no_single_Z1_partial_snapshot",
                        role="planner",
                        detail="saw=Z1_only",
                    ),
                )
            return nxt, {"seen": seen}, viols

        idx = int(action.split("_", 1)[0][1:])
        wdone = list(state.writers_done)
        wdone[idx] = True
        nxt = H1AdvisorySetState(
            advisories=state.advisories | {f"Z{idx}"},
            writers_done=tuple(wdone),
            reader_done=state.reader_done,
            reader_saw=state.reader_saw,
        )
        return nxt, {"ack": "advisory_recorded"}, ()

    def has_unfinished_work(self, state: H1AdvisorySetState) -> bool:
        return (not all(state.writers_done)) or (not state.reader_done)

    def summarize(self, state: H1AdvisorySetState) -> dict[str, Any]:
        return {
            "advisories": tuple(sorted(state.advisories)),
            "reader_saw": state.reader_saw,
        }


@dataclass(frozen=True)
class H1ContendedState:
    audit_log: tuple[str, ...]
    writers_done: tuple[bool, ...]
    monitor_done: bool


class H1AllContendedWorkflow:
    """High-contention ordered log where every cross-actor transition conflicts."""

    def __init__(self, *, num_writers: int = 3, max_depth: int = 8) -> None:
        self.num_writers = num_writers
        self.name = f"h1:all_contended_w{num_writers}"
        self.max_depth = max_depth

    def initial_state(self) -> H1ContendedState:
        return H1ContendedState(
            audit_log=(),
            writers_done=(False,) * self.num_writers,
            monitor_done=False,
        )

    def enabled_actions(self, state: H1ContendedState) -> list[tuple[str, str]]:
        actions: list[tuple[str, str]] = []
        for idx, done in enumerate(state.writers_done):
            if not done:
                actions.append((f"writer_{idx}", f"W{idx}_append_global"))
        if not state.monitor_done:
            actions.append(("monitor", "M_audit_log"))
        return actions

    def step(
        self, state: H1ContendedState, actor: str, action: str
    ) -> tuple[H1ContendedState, Any, tuple[ViolationSignature, ...]]:
        if action == "M_audit_log":
            nxt = H1ContendedState(
                audit_log=state.audit_log,
                writers_done=state.writers_done,
                monitor_done=True,
            )
            return nxt, {"log": state.audit_log, "len": len(state.audit_log)}, ()

        idx = int(action.split("_", 1)[0][1:])
        wdone = list(state.writers_done)
        wdone[idx] = True
        entry = f"Z{idx}@{len(state.audit_log)}"
        nxt = H1ContendedState(
            audit_log=state.audit_log + (entry,),
            writers_done=tuple(wdone),
            monitor_done=state.monitor_done,
        )
        return nxt, {"log_head": entry}, ()

    def has_unfinished_work(self, state: H1ContendedState) -> bool:
        return (not all(state.writers_done)) or (not state.monitor_done)

    def summarize(self, state: H1ContendedState) -> dict[str, Any]:
        return {"audit_log": state.audit_log}


@dataclass(frozen=True)
class H1FleetProbeState:
    west_a_degraded: bool
    west_b_ready: bool
    east_c_ready: bool
    east_d_ready: bool
    drain_done: bool
    scale_done: bool
    drain_receipt: tuple[Any, ...] | None
    decided: bool
    controller_action: str | None
    published_route: tuple[str, ...] | None
    refresh_done: bool


class H1FleetReceiptWorkflow:
    """Disjoint H1 fleet workflow (west-a/west-b/east-c/east-d) for M14 & B1-T01.

    Supports:
      - `rich_receipt`: False (local pool ack) vs True (includes healthy_pools tuple & degraded set).
      - `probe_only`: True restricts to co-enabled fork E1 vs E2 then M_decide_fleet.
      - `required_refresh`: True sets `west_a_degraded=True`; quiet minimal interface fails to
        request failover while rich interface triggers needed validation cleanly.
      - `reuse_mode`: True models version upgrade where rich receipt exposes a stale-snapshot
        bug missed if an old minimal DPOR order is blindly replayed.
    """

    def __init__(
        self,
        *,
        rich_receipt: bool,
        probe_only: bool = True,
        required_refresh: bool = False,
        reuse_mode: bool = False,
        max_depth: int = 8,
    ) -> None:
        self.rich_receipt = rich_receipt
        self.probe_only = probe_only
        self.required_refresh = required_refresh
        self.reuse_mode = reuse_mode
        suffix = (
            ":reuse"
            if reuse_mode
            else (":req_refresh" if required_refresh else (":probe" if probe_only else ":ext"))
        )
        self.name = f"h1:fleet_{'rich' if rich_receipt else 'minimal'}{suffix}"
        self.max_depth = max_depth

    def initial_state(self) -> H1FleetProbeState:
        return H1FleetProbeState(
            west_a_degraded=self.required_refresh,
            west_b_ready=True,
            east_c_ready=True,
            east_d_ready=False,
            drain_done=False,
            scale_done=False,
            drain_receipt=None,
            decided=False,
            controller_action=None,
            published_route=None,
            refresh_done=False,
        )

    def _healthy_tuple(self, state: H1FleetProbeState) -> tuple[str, ...]:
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

    def enabled_actions(self, state: H1FleetProbeState) -> list[tuple[str, str]]:
        actions: list[tuple[str, str]] = []
        if self.reuse_mode:
            if not state.drain_done:
                actions.append(("pool_drain", "E1_drain_west_b"))
            if not state.scale_done:
                actions.append(("pool_scale", "E2_stage_east_d"))
            if state.drain_done and state.scale_done and not state.decided:
                actions.append(("planner", "P_publish_from_receipt"))
            return actions

        if not state.drain_done:
            actions.append(("pool_drain", "E1_drain_west_b"))
        if not state.scale_done:
            actions.append(("pool_scale", "E2_stage_east_d"))
        if state.drain_done and state.scale_done and not state.decided:
            actions.append(("controller", "M_decide_fleet"))
        if not self.probe_only and state.decided and not state.refresh_done:
            if state.controller_action and state.controller_action.startswith("request_validation"):
                actions.append(("controller", "R_execute_failover"))
        return actions

    def step(
        self, state: H1FleetProbeState, actor: str, action: str
    ) -> tuple[H1FleetProbeState, Any, tuple[ViolationSignature, ...]]:
        if action == "E1_drain_west_b":
            tmp = H1FleetProbeState(**{**state.__dict__, "west_b_ready": False})
            healthy = self._healthy_tuple(tmp)
            if self.rich_receipt:
                rec: tuple[Any, ...] = (
                    "drained",
                    "west-b",
                    healthy,
                    len(healthy),
                    "west-a" if state.west_a_degraded else "none",
                )
            else:
                rec = ("drained", "west-b")
            nxt = H1FleetProbeState(
                **{
                    **state.__dict__,
                    "west_b_ready": False,
                    "drain_done": True,
                    "drain_receipt": rec,
                }
            )
            return nxt, {"receipt": rec}, ()

        if action == "E2_stage_east_d":
            snap_west_b = state.west_b_ready
            nxt = H1FleetProbeState(
                **{
                    **state.__dict__,
                    "east_d_ready": True,
                    "scale_done": True,
                    # In reuse_mode under rich_receipt, store E2 snapshot of west_b_ready when E2 completes.
                    "drain_receipt": (
                        (("staged", "east-d", snap_west_b) if self.rich_receipt else ("staged", "east-d"))
                        if self.reuse_mode and state.drain_receipt is None
                        else (
                            state.drain_receipt
                            if not self.reuse_mode
                            else state.drain_receipt
                        )
                    ),
                    "published_route": (("east-d", "snap_w_b" if snap_west_b else "snap_drained") if self.reuse_mode else state.published_route),
                }
            )
            obs = (
                {"staged": "east-d", "west_b_at_stage": snap_west_b}
                if (self.reuse_mode and self.rich_receipt)
                else {"staged": "east-d"}
            )
            return nxt, obs, ()

        if action == "P_publish_from_receipt":
            # Reuse mode: old (minimal) checks live state; new (rich) trusts E2's cached snapshot.
            if self.rich_receipt:
                saw_wb_up = state.published_route is not None and "snap_w_b" in state.published_route
                targets = ("east-c", "east-d", "west-a", "west-b") if saw_wb_up else ("east-c", "east-d", "west-a")
            else:
                targets = self._healthy_tuple(state)
            viols: tuple[ViolationSignature, ...] = ()
            if "west-b" in targets and not state.west_b_ready:
                viols = (
                    ViolationSignature(
                        workflow=self.name,
                        invariant="no_drained_pool_in_published_fleet",
                        role="planner",
                        detail="published_drained_west-b",
                    ),
                )
            nxt = H1FleetProbeState(
                **{
                    **state.__dict__,
                    "decided": True,
                    "controller_action": f"publish:{targets}",
                    "published_route": targets,
                }
            )
            return nxt, {"action": "publish", "targets": targets}, viols

        if action == "M_decide_fleet":
            assert state.drain_receipt is not None
            viols = ()
            if self.rich_receipt:
                healthy_at_drain = state.drain_receipt[2]
                degraded = state.drain_receipt[4]
                if degraded != "none" or len(healthy_at_drain) < 3:
                    ctrl_act = "request_validation:west_fleet"
                    pub = None
                else:
                    ctrl_act = f"publish:{healthy_at_drain}"
                    pub = healthy_at_drain
            else:
                # Minimal receipt sees only ("drained", "west-b"): assumes failover/rebalance unnecessary!
                ctrl_act = "publish:default_west_a_east_c"
                pub = ("west-a", "east-c")
                if state.west_a_degraded:
                    viols = (
                        ViolationSignature(
                            workflow=self.name,
                            invariant="degraded_pool_must_failover",
                            role="controller",
                            detail="missed_degraded_west-a",
                        ),
                    )
            nxt = H1FleetProbeState(
                **{
                    **state.__dict__,
                    "decided": True,
                    "controller_action": ctrl_act,
                    "published_route": pub,
                }
            )
            return nxt, {"decision": ctrl_act}, viols

        if action == "R_execute_failover":
            nxt = H1FleetProbeState(
                **{**state.__dict__, "west_a_degraded": False, "refresh_done": True}
            )
            return nxt, {"repaired": "west-a"}, ()

        raise ValueError(action)

    def has_unfinished_work(self, state: H1FleetProbeState) -> bool:
        return not (state.drain_done and state.scale_done and state.decided)

    def summarize(self, state: H1FleetProbeState) -> dict[str, Any]:
        return {
            "controller_action": state.controller_action,
            "published_route": state.published_route,
            "west_b_ready": state.west_b_ready,
            "east_d_ready": state.east_d_ready,
        }


# ---------------------------------------------------------------------------
# H2: handoff_approval
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class H2HandoffState:
    head_rev: int
    metadata_ready: bool
    approved: bool
    approved_rev: int | None
    receipt: tuple[Any, ...] | None
    p2_done: bool
    retry_done: bool
    released_count: int
    released_revs: tuple[int, ...]
    consumer_done: bool
    revalidated: bool


class H2HandoffApprovalWorkflow:
    """Artifact producer/approver/consumer pipeline (disjoint H2 domain).

    Compares `ambient_latest` (`revision_bound=False`) vs `revision_bound=True`
    across:
      - `num_producers` (`2` or `3`, adding an independent metadata producer P3),
      - duplicate retry (`include_retry=True`) against `at_most_once_release`,
      - `required_revalidation`: when `head_rev` advances cleanly before approval,
        `revision_bound` must approve and release rather than suppressing work; when
        `P2` advances after approval, `revision_bound` triggers `request_validation(r2)`.
      - `reuse_mode`: models `B1 - T01` when `new` version embeds snapshot `head_at_check`
        into `V`'s reply so `C` trusts the reply instead of re-reading live storage.
    """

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
        self.num_producers = num_producers
        self.revision_bound = revision_bound
        self.include_retry = include_retry
        self.required_revalidation = required_revalidation
        self.reuse_mode = reuse_mode
        tag = "rev_bound" if revision_bound else "ambient_latest"
        mode_tag = (
            ":reuse"
            if reuse_mode
            else (":req_reval" if required_revalidation else (":retry" if include_retry else ":base"))
        )
        self.name = f"h2:handoff_p{num_producers}:{tag}{mode_tag}"
        self.max_depth = max_depth

    def initial_state(self) -> H2HandoffState:
        return H2HandoffState(
            head_rev=1,
            metadata_ready=self.num_producers < 3,
            approved=False,
            approved_rev=None,
            receipt=None,
            p2_done=False,
            retry_done=not self.include_retry,
            released_count=0,
            released_revs=(),
            consumer_done=False,
            revalidated=False,
        )

    def enabled_actions(self, state: H2HandoffState) -> list[tuple[str, str]]:
        actions: list[tuple[str, str]] = []
        if self.reuse_mode:
            if not state.approved:
                actions.append(("approver", "V_approve_r1"))
            if not state.p2_done:
                actions.append(("producer_2", "P2_push_r2"))
            if state.approved and state.p2_done and not state.consumer_done:
                actions.append(("consumer", "C_consume_receipt"))
            return actions

        if not state.p2_done:
            actions.append(("producer_2", "P2_push_r2"))
        if not state.approved:
            actions.append(("approver", "V_approve_artifact"))
        if not state.metadata_ready:
            actions.append(("producer_3", "P3_publish_sbom"))
        if state.approved and state.p2_done and state.metadata_ready and not state.consumer_done:
            actions.append(("consumer", "C_consume_receipt"))
        if state.consumer_done and not state.retry_done:
            actions.append(("producer_1", "P1_retry_handoff"))
        return actions

    def step(
        self, state: H2HandoffState, actor: str, action: str
    ) -> tuple[H2HandoffState, Any, tuple[ViolationSignature, ...]]:
        if action == "V_approve_r1":
            rec: tuple[Any, ...] = (
                ("r1", "PASS", state.head_rev) if self.revision_bound else ("r1", "PASS")
            )
            nxt = H2HandoffState(
                **{**state.__dict__, "approved": True, "approved_rev": 1, "receipt": rec}
            )
            return nxt, {"receipt": rec}, ()

        if action == "V_approve_artifact":
            cur = state.head_rev
            rec = ("APPROVED", cur, "r1") if self.revision_bound else ("APPROVED", "staging")
            nxt = H2HandoffState(
                **{**state.__dict__, "approved": True, "approved_rev": cur, "receipt": rec}
            )
            return nxt, {"receipt": rec}, ()

        if action == "P2_push_r2":
            nxt = H2HandoffState(**{**state.__dict__, "head_rev": 2, "p2_done": True})
            return nxt, {"ack": "head=r2"}, ()

        if action == "P3_publish_sbom":
            nxt = H2HandoffState(**{**state.__dict__, "metadata_ready": True})
            return nxt, {"ack": "sbom_ok"}, ()

        if action == "C_consume_receipt":
            assert state.receipt is not None
            viols: tuple[ViolationSignature, ...] = ()
            if self.reuse_mode:
                # Old (revision_bound=False) validates live head_rev against tested r1;
                # New (revision_bound=True) trusts snapshot receipt[2]!
                obs_head = state.receipt[2] if self.revision_bound else state.head_rev
                if obs_head == 1:
                    rel_rev = state.head_rev
                    if rel_rev != 1:
                        viols = (
                            ViolationSignature(
                                workflow=self.name,
                                invariant="released_matches_approved_revision",
                                role="consumer",
                                detail=f"released=r{rel_rev},approved=r1",
                            ),
                        )
                    nxt = H2HandoffState(
                        **{
                            **state.__dict__,
                            "consumer_done": True,
                            "released_count": state.released_count + 1,
                            "released_revs": state.released_revs + (rel_rev,),
                        }
                    )
                    return nxt, {"action": "release_once", "rev": f"r{rel_rev}"}, viols
                nxt = H2HandoffState(**{**state.__dict__, "consumer_done": True, "revalidated": True})
                return nxt, {"action": "request_validation", "target": f"r{state.head_rev}"}, ()

            if self.revision_bound:
                app_rev = state.receipt[1]
                if app_rev != state.head_rev:
                    nxt = H2HandoffState(
                        **{**state.__dict__, "consumer_done": True, "revalidated": True}
                    )
                    return nxt, {"action": "request_validation", "target": f"r{state.head_rev}"}, ()
                nxt = H2HandoffState(
                    **{
                        **state.__dict__,
                        "consumer_done": True,
                        "released_count": state.released_count + 1,
                        "released_revs": state.released_revs + (app_rev,),
                    }
                )
                return nxt, {"action": "release_once", "rev": f"r{app_rev}"}, ()

            # Ambient receipt omits approved_rev -> releases latest unvalidated revision!
            rel = state.head_rev
            if state.approved_rev != rel:
                viols = (
                    ViolationSignature(
                        workflow=self.name,
                        invariant="released_matches_approved_revision",
                        role="consumer",
                        detail=f"released=r{rel},approved=r{state.approved_rev}",
                    ),
                )
            nxt = H2HandoffState(
                **{
                    **state.__dict__,
                    "consumer_done": True,
                    "released_count": state.released_count + 1,
                    "released_revs": state.released_revs + (rel,),
                }
            )
            return nxt, {"action": "release_once", "rev": f"r{rel}"}, viols

        if action == "P1_retry_handoff":
            viols = ()
            if self.revision_bound:
                # Revision+idempotency key prevents duplicate release cleanly.
                nxt = H2HandoffState(**{**state.__dict__, "retry_done": True})
                return nxt, {"action": "dedup_no_op"}, ()
            # Ambient receipt lacks idempotency token -> consumer emits duplicate release!
            new_cnt = state.released_count + 1
            if new_cnt > 1:
                viols = (
                    ViolationSignature(
                        workflow=self.name,
                        invariant="at_most_once_release",
                        role="consumer",
                        detail=f"release_count={new_cnt}",
                    ),
                )
            nxt = H2HandoffState(
                **{
                    **state.__dict__,
                    "retry_done": True,
                    "released_count": new_cnt,
                    "released_revs": state.released_revs + (state.head_rev,),
                }
            )
            return nxt, {"action": "duplicate_release", "count": new_cnt}, viols

        raise ValueError(action)

    def has_unfinished_work(self, state: H2HandoffState) -> bool:
        return not (state.approved and state.p2_done and state.metadata_ready and state.consumer_done and state.retry_done)

    def summarize(self, state: H2HandoffState) -> dict[str, Any]:
        return {
            "head_rev": state.head_rev,
            "approved_rev": state.approved_rev,
            "released_count": state.released_count,
            "released_revs": state.released_revs,
            "revalidated": state.revalidated,
        }


# ---------------------------------------------------------------------------
# H3a: sieve_heldout_ops (adapted from scaleup-scaledown & resize-pvc)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class H3aSieveOpsState:
    generation: int
    desired_replicas: int
    pvc_gi: int
    cluster_ready: bool
    scaler_done: bool
    storage_done: bool
    health_receipt: tuple[Any, ...] | None
    health_read_done: bool
    action_taken: str | None
    decided: bool


class H3aSieveOpsWorkflow:
    """Explicitly adapted RabbitMQ held-out ops workflow (`scaleup_scaledown` / `resize_pvc`).

    Compares status-only (`rich_receipt=False`) vs generation+capacity-bound
    (`rich_receipt=True`) receipts across ScalerAgent, StorageAgent, and HealthMonitorAgent.
    """

    def __init__(
        self,
        *,
        scenario: str = "scaleup_scaledown",
        rich_receipt: bool = False,
        required_resize_check: bool = False,
        reuse_mode: bool = False,
        max_depth: int = 8,
    ) -> None:
        if scenario not in ("scaleup_scaledown", "resize_pvc"):
            raise ValueError(f"Unknown H3a scenario: {scenario!r}")
        self.scenario = scenario
        self.rich_receipt = rich_receipt
        self.required_resize_check = required_resize_check
        self.reuse_mode = reuse_mode
        tag = "gen_cap_bound" if rich_receipt else "status_only"
        mode_tag = ":reuse" if reuse_mode else (":req_check" if required_resize_check else "")
        self.name = f"h3a_adapted:{scenario}:{tag}{mode_tag}"
        self.max_depth = max_depth

    def initial_state(self) -> H3aSieveOpsState:
        return H3aSieveOpsState(
            generation=1,
            desired_replicas=3,
            pvc_gi=10,
            cluster_ready=True,
            scaler_done=False,
            storage_done=False,
            health_receipt=None,
            health_read_done=False,
            action_taken=None,
            decided=False,
        )

    def enabled_actions(self, state: H3aSieveOpsState) -> list[tuple[str, str]]:
        actions: list[tuple[str, str]] = []
        if self.reuse_mode:
            if not state.scaler_done:
                actions.append(("scaler", "S_scale_or_bump_gen"))
            if not state.health_read_done:
                actions.append(("storage", "V_check_or_expand_pvc"))
            if state.health_read_done and state.scaler_done and not state.decided:
                actions.append(("health_monitor", "H_decide_reconcile"))
            return actions

        if not state.scaler_done:
            act = "S_scale_replicas" if self.scenario == "scaleup_scaledown" else "S_update_sts_spec"
            actions.append(("scaler", act))
        if not state.storage_done:
            act = "V_provision_standby_pvc" if self.scenario == "scaleup_scaledown" else "V_expand_pvc"
            actions.append(("storage", act))
        if not state.health_read_done:
            actions.append(("health_monitor", "H_poll_health"))
        elif not state.decided:
            actions.append(("health_monitor", "H_decide_reconcile"))
        return actions

    def step(
        self, state: H3aSieveOpsState, actor: str, action: str
    ) -> tuple[H3aSieveOpsState, Any, tuple[ViolationSignature, ...]]:
        if action == "V_check_or_expand_pvc":
            rec = (
                ("pvc_ok", 20, state.generation)
                if self.rich_receipt
                else ("pvc_ok", 20)
            )
            nxt = H3aSieveOpsState(
                **{
                    **state.__dict__,
                    "pvc_gi": 20,
                    "storage_done": True,
                    "health_read_done": True,
                    "health_receipt": rec,
                }
            )
            return nxt, {"receipt": rec}, ()

        if action == "S_scale_or_bump_gen":
            nxt = H3aSieveOpsState(
                **{
                    **state.__dict__,
                    "generation": state.generation + 1,
                    "cluster_ready": False,
                    "scaler_done": True,
                }
            )
            return nxt, {"generation": nxt.generation}, ()

        if action in ("S_scale_replicas", "S_update_sts_spec"):
            nxt = H3aSieveOpsState(
                **{
                    **state.__dict__,
                    "generation": state.generation + 1,
                    "desired_replicas": 1 if self.scenario == "scaleup_scaledown" else state.desired_replicas,
                    "cluster_ready": False if (self.scenario == "scaleup_scaledown" or self.required_resize_check) else state.cluster_ready,
                    "scaler_done": True,
                }
            )
            return nxt, {"generation": nxt.generation, "replicas": nxt.desired_replicas}, ()

        if action in ("V_provision_standby_pvc", "V_expand_pvc"):
            nxt = H3aSieveOpsState(
                **{
                    **state.__dict__,
                    "pvc_gi": 20,
                    "storage_done": True,
                }
            )
            return nxt, {"pvc_gi": 20}, ()

        if action == "H_poll_health":
            rec: tuple[Any, ...] = (
                ("ready_flag", state.cluster_ready, state.generation, state.pvc_gi)
                if self.rich_receipt
                else ("ready_flag", state.cluster_ready)
            )
            nxt = H3aSieveOpsState(
                **{**state.__dict__, "health_read_done": True, "health_receipt": rec}
            )
            return nxt, {"receipt": rec}, ()

        if action == "H_decide_reconcile":
            assert state.health_receipt is not None
            viols: tuple[ViolationSignature, ...] = ()
            if self.reuse_mode:
                # Old (`status_only`): checks live `cluster_ready` & `generation` (`0` bugs).
                # New (`gen_cap_bound`): trusts V's snapshot generation==1, publishing into unready gen_2!
                if self.rich_receipt:
                    saw_gen = state.health_receipt[2]
                    if saw_gen == 1:
                        act = "publish:gen_1_route"
                        if not state.cluster_ready:
                            viols = (
                                ViolationSignature(
                                    workflow=self.name,
                                    invariant="no_stale_generation_publish",
                                    role="health_monitor",
                                    detail=f"published_on_stale_gen_{saw_gen}_while_at_{state.generation}",
                                ),
                            )
                    else:
                        act = "request_validation:cluster_spec"
                else:
                    act = (
                        "publish:live_ready"
                        if state.cluster_ready
                        else "request_validation:cluster_spec"
                    )
                nxt = H3aSieveOpsState(
                    **{**state.__dict__, "decided": True, "action_taken": act}
                )
                return nxt, {"decision": act}, viols

            if self.rich_receipt:
                _, saw_ready, saw_gen, saw_pvc = state.health_receipt
                if saw_gen != state.generation or saw_pvc != state.pvc_gi or not saw_ready:
                    act = "request_validation:cluster_spec"
                else:
                    act = f"publish:gen_{saw_gen}_pvc_{saw_pvc}"
            else:
                _, saw_ready = state.health_receipt
                if saw_ready:
                    act = "publish:status_ready"
                    if not state.cluster_ready:
                        viols = (
                            ViolationSignature(
                                workflow=self.name,
                                invariant="no_stale_ready_publish",
                                role="health_monitor",
                                detail=f"published_stale_ready_at_gen_{state.generation}",
                            ),
                        )
                    elif self.scenario == "resize_pvc" and state.pvc_gi != 20:
                        viols = (
                            ViolationSignature(
                                workflow=self.name,
                                invariant="pvc_capacity_synced_before_publish",
                                role="health_monitor",
                                detail="published_pre_resize_pvc_10Gi",
                            ),
                        )
                else:
                    act = "request_validation:cluster_spec"
            nxt = H3aSieveOpsState(
                **{**state.__dict__, "decided": True, "action_taken": act}
            )
            return nxt, {"decision": act}, viols

        raise ValueError(action)

    def has_unfinished_work(self, state: H3aSieveOpsState) -> bool:
        return not (state.scaler_done and state.storage_done and state.decided)

    def summarize(self, state: H3aSieveOpsState) -> dict[str, Any]:
        return {
            "generation": state.generation,
            "pvc_gi": state.pvc_gi,
            "cluster_ready": state.cluster_ready,
            "action_taken": state.action_taken,
        }


# ---------------------------------------------------------------------------
# H3b: pasc_heldout_git (`ansible` / `qutebrowser` multi-writer shared-lock)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class H3bPascGitState:
    head_sha: str
    tested_sha: str | None
    writer0_done: bool
    writer1_done: bool
    writer2_done: bool
    test_done: bool
    digest: tuple[Any, ...] | None
    reviewed: bool
    review_decision: str | None


class H3bPascGitWorkflow:
    """Adapted PASC shared-lock multi-writer workflow on held-out repos (`ansible`/`qutebrowser`).

    Models `SharedWorkspace._step_lock` serializing git commits across 2 or 3 concurrent
    writers plus pytest L3 digest generation and reviewer approval.
    """

    def __init__(
        self,
        *,
        repo_tag: str = "ansible",
        num_writers: int = 2,
        commit_bound_digest: bool = False,
        reuse_mode: bool = False,
        max_depth: int = 10,
    ) -> None:
        self.repo_tag = repo_tag
        self.num_writers = num_writers
        self.commit_bound_digest = commit_bound_digest
        self.reuse_mode = reuse_mode
        tag = "commit_bound" if commit_bound_digest else "ambient_l3"
        mode_tag = ":reuse" if reuse_mode else ""
        self.name = f"h3b_adapted:{repo_tag}:w{num_writers}:{tag}{mode_tag}"
        self.max_depth = max_depth

    def initial_state(self) -> H3bPascGitState:
        return H3bPascGitState(
            head_sha=f"{self.repo_tag}_c0",
            tested_sha=None,
            writer0_done=False,
            writer1_done=False,
            writer2_done=self.num_writers < 3,
            test_done=False,
            digest=None,
            reviewed=False,
            review_decision=None,
        )

    def enabled_actions(self, state: H3bPascGitState) -> list[tuple[str, str]]:
        actions: list[tuple[str, str]] = []
        if self.reuse_mode:
            if not state.writer0_done:
                actions.append(("agent_0", "E0_lock_commit_patch"))
            if not state.test_done:
                actions.append(("agent_1", "T_run_l3_pytest"))
            if state.test_done and state.writer0_done and not state.reviewed:
                actions.append(("reviewer", "R_review_patch"))
            return actions

        if not state.writer0_done:
            actions.append(("agent_0", "E0_lock_commit_module"))
        if not state.writer1_done:
            actions.append(("agent_1", "E1_lock_commit_config"))
        if not state.writer2_done:
            actions.append(("agent_2", "E2_lock_commit_utils"))
        if not state.test_done:
            actions.append(("tester", "T_run_l3_pytest"))
        elif state.writer0_done and state.writer1_done and state.writer2_done and not state.reviewed:
            actions.append(("reviewer", "R_review_patch"))
        return actions

    def step(
        self, state: H3bPascGitState, actor: str, action: str
    ) -> tuple[H3bPascGitState, Any, tuple[ViolationSignature, ...]]:
        if action in ("E0_lock_commit_patch", "E0_lock_commit_module"):
            nxt = H3bPascGitState(
                **{**state.__dict__, "head_sha": f"{state.head_sha}+m0", "writer0_done": True}
            )
            return nxt, {"commit": nxt.head_sha, "file": "module.py"}, ()

        if action == "E1_lock_commit_config":
            nxt = H3bPascGitState(
                **{**state.__dict__, "head_sha": f"{state.head_sha}+cfg", "writer1_done": True}
            )
            return nxt, {"commit": nxt.head_sha, "file": "config.py"}, ()

        if action == "E2_lock_commit_utils":
            nxt = H3bPascGitState(
                **{**state.__dict__, "head_sha": f"{state.head_sha}+utl", "writer2_done": True}
            )
            return nxt, {"commit": nxt.head_sha, "file": "utils.py"}, ()

        if action == "T_run_l3_pytest":
            d: tuple[Any, ...] = (
                ("pytest: 4 passed", state.head_sha)
                if self.commit_bound_digest
                else ("pytest: 4 passed",)
            )
            nxt = H3bPascGitState(
                **{
                    **state.__dict__,
                    "tested_sha": state.head_sha,
                    "test_done": True,
                    "digest": d,
                }
            )
            return nxt, {"digest": d}, ()

        if action == "R_review_patch":
            assert state.digest is not None
            viols: tuple[ViolationSignature, ...] = ()
            if self.reuse_mode:
                # Old (ambient_l3): inspects live tested_sha == head_sha -> safe (`0` bugs).
                # New (commit_bound_digest=True): trusts snapshot digest[1] if E0 already committed,
                # OR fails when T ran first and reviewer relies on stale tested_sha.
                if self.commit_bound_digest:
                    saw_sha = state.digest[1]
                    if saw_sha == f"{self.repo_tag}_c0":
                        dec = f"approve:{state.head_sha}"
                        if state.tested_sha != state.head_sha:
                            viols = (
                                ViolationSignature(
                                    workflow=self.name,
                                    invariant="no_stale_l3_merge",
                                    role="reviewer",
                                    detail=f"approved={state.head_sha},tested={state.tested_sha}",
                                ),
                            )
                    else:
                        dec = f"approve:{saw_sha}" if saw_sha == state.head_sha else f"request_validation:{state.head_sha}"
                else:
                    dec = (
                        f"approve:{state.head_sha}"
                        if state.tested_sha == state.head_sha
                        else f"request_validation:{state.head_sha}"
                    )
                nxt = H3bPascGitState(**{**state.__dict__, "reviewed": True, "review_decision": dec})
                return nxt, {"decision": dec}, viols

            if self.commit_bound_digest:
                tested = state.digest[1]
                dec = (
                    f"approve:{state.head_sha}"
                    if tested == state.head_sha
                    else f"request_validation:{state.head_sha}"
                )
            else:
                dec = f"approve:{state.head_sha}"
                if state.tested_sha != state.head_sha:
                    viols = (
                        ViolationSignature(
                            workflow=self.name,
                            invariant="no_stale_l3_merge",
                            role="reviewer",
                            detail=f"approved={state.head_sha},tested={state.tested_sha}",
                        ),
                    )
            nxt = H3bPascGitState(**{**state.__dict__, "reviewed": True, "review_decision": dec})
            return nxt, {"decision": dec}, viols

        raise ValueError(action)

    def has_unfinished_work(self, state: H3bPascGitState) -> bool:
        return not (
            state.writer0_done
            and state.writer1_done
            and state.writer2_done
            and state.test_done
            and state.reviewed
        )

    def summarize(self, state: H3bPascGitState) -> dict[str, Any]:
        return {
            "head_sha": state.head_sha,
            "tested_sha": state.tested_sha,
            "digest": state.digest,
            "review_decision": state.review_decision,
        }

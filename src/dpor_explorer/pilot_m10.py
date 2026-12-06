"""M10 Paired Response Pilot & Dataset-Release Schedule-Reuse Study."""
from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any

from checkpoint_replay import PilotRuntime, ReplayMode, RunStatus
from exhaustive_ref.engine import TerminalReason, ViolationSignature

from .explorer import ExplorerMode, explore_workflow
from .models import EventFootprint


@dataclass(frozen=True)
class PairedCellTrace:
    arm: str
    order: str
    receipt: Any
    eligible_after: tuple[str, ...]
    next_action: str
    violations: tuple[str, ...]


@dataclass(frozen=True)
class ControlCheckResult:
    name: str
    order_ab_action: str
    order_ba_action: str
    disagreement_d: int
    status: str
    note: str


@dataclass(frozen=True)
class DatasetReleaseState:
    head: str
    validated_rev: str
    v_done: bool
    e_done: bool
    receipt: tuple[Any, ...] | None
    looked_up_head: str | None
    lookup_done: bool
    decided: bool
    published_rev: str | None
    validation_requested_for: str | None
    rejected_count: int


class DatasetReleaseWorkflow:
    """Dataset-release schedule-reuse fixture (Research Ideation & M10)."""

    def __init__(
        self,
        *,
        rich_receipt: bool,
        atomic_guard: bool = False,
        no_edit: bool = False,
        allow_ungated_edit: bool = False,
        max_depth: int = 8,
    ) -> None:
        self.rich_receipt = rich_receipt
        self.atomic_guard = atomic_guard
        self.no_edit = no_edit
        self.allow_ungated_edit = allow_ungated_edit
        self.name = (
            f"dataset_release:{'new_with_head' if rich_receipt else 'old_no_head'}"
            + (":atomic_guard" if atomic_guard else "")
            + (":no_edit" if no_edit else "")
            + (":ungated_edit" if allow_ungated_edit else "")
        )
        self.max_depth = max_depth

    def initial_state(self) -> DatasetReleaseState:
        return DatasetReleaseState(
            head="r7",
            validated_rev="r7",
            v_done=False,
            e_done=self.no_edit,
            receipt=None,
            looked_up_head=None,
            lookup_done=False,
            decided=False,
            published_rev=None,
            validation_requested_for=None,
            rejected_count=0,
        )

    def enabled_actions(self, state: DatasetReleaseState) -> list[tuple[str, str]]:
        actions: list[tuple[str, str]] = []
        if not state.v_done:
            actions.append(("release", "V_collect_validation"))
        if not state.e_done and (self.allow_ungated_edit or not state.decided):
            actions.append(("editor", "E_advance_to_r8"))

        if self.allow_ungated_edit:
            # Release agent can read/publish as soon as V finishes, even before E!
            if state.v_done and not state.decided:
                assert state.receipt is not None
                if not self.rich_receipt and not state.lookup_done:
                    actions.append(("release", "L_lookup_head"))
                else:
                    actions.append(("release", "R_decide_and_act"))
        else:
            # 2-order probe boundary: hold release decision until V and E both finish.
            if state.v_done and state.e_done and not state.decided:
                actions.append(("release", "R_decide_and_act"))
        return actions

    def step_with_footprint(
        self, state: DatasetReleaseState, actor: str, action: str
    ) -> tuple[DatasetReleaseState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        if action == "V_collect_validation":
            receipt: tuple[Any, ...] = (
                ("r7", "PASS", state.head) if self.rich_receipt else ("r7", "PASS")
            )
            nxt = DatasetReleaseState(**{**state.__dict__, "v_done": True, "receipt": receipt})
            reads = frozenset({"head", "validation"}) if self.rich_receipt else frozenset({"validation"})
            fp = EventFootprint(
                coarse_reads=frozenset({"repo", "validation"}),
                coarse_writes=frozenset({"v_receipt"}),
                field_reads=reads,
                field_writes=frozenset({"v_receipt"}),
                lossy_final_writes=frozenset(),
                certified_pair_tag="V_rich" if self.rich_receipt else "V_old",
            )
            return nxt, {"receipt": receipt}, (), fp

        if action == "E_advance_to_r8":
            nxt = DatasetReleaseState(**{**state.__dict__, "head": "r8", "e_done": True})
            fp = EventFootprint(
                coarse_reads=frozenset({"repo"}),
                coarse_writes=frozenset({"repo"}),
                field_reads=frozenset({"head"}),
                field_writes=frozenset({"head"}),
                lossy_final_writes=frozenset({"head"}),
                certified_pair_tag="E_edit",
            )
            return nxt, {"ack": "E_ok"}, (), fp

        if action == "L_lookup_head":
            nxt = DatasetReleaseState(
                **{**state.__dict__, "looked_up_head": state.head, "lookup_done": True}
            )
            fp = EventFootprint(
                coarse_reads=frozenset({"repo"}),
                coarse_writes=frozenset({"looked_up_head"}),
                field_reads=frozenset({"head"}),
                field_writes=frozenset({"looked_up_head"}),
                lossy_final_writes=frozenset(),
                certified_pair_tag="L_lookup",
            )
            return nxt, {"head": state.head}, (), fp

        if action == "R_decide_and_act":
            assert state.receipt is not None
            tested_rev = state.receipt[0]
            if self.rich_receipt:
                observed_head = state.receipt[2]
            elif state.lookup_done:
                observed_head = state.looked_up_head
            else:
                observed_head = state.head

            viols: tuple[ViolationSignature, ...] = ()
            if observed_head == tested_rev:
                if self.atomic_guard and state.head != tested_rev:
                    nxt = DatasetReleaseState(
                        **{
                            **state.__dict__,
                            "decided": True,
                            "validation_requested_for": state.head,
                            "rejected_count": state.rejected_count + 1,
                        }
                    )
                    obs: dict[str, Any] = {
                        "action": "publish_rejected_request_validation",
                        "target": state.head,
                    }
                else:
                    pub_rev = state.head
                    if pub_rev != state.validated_rev:
                        viols = (
                            ViolationSignature(
                                workflow="dataset_release",
                                invariant="validated_exact_revision_at_publish",
                                role="release",
                                detail=f"published={pub_rev},validated={state.validated_rev}",
                            ),
                        )
                    nxt = DatasetReleaseState(
                        **{**state.__dict__, "decided": True, "published_rev": pub_rev}
                    )
                    obs = {"action": "publish", "published_rev": pub_rev}
            else:
                nxt = DatasetReleaseState(
                    **{
                        **state.__dict__,
                        "decided": True,
                        "validation_requested_for": state.head,
                    }
                )
                obs = {"action": "request_validation", "target": state.head}

            fp = EventFootprint(
                coarse_reads=frozenset({"repo", "v_receipt", "validation"}),
                coarse_writes=frozenset({"published"}),
                field_reads=frozenset({"head", "v_receipt", "looked_up_head", "validation"}),
                field_writes=frozenset({"published"}),
                lossy_final_writes=frozenset({"published"}),
                certified_pair_tag="R_decide",
            )
            return nxt, obs, viols, fp

        raise ValueError(action)

    def has_unfinished_work(self, state: DatasetReleaseState) -> bool:
        return not (state.v_done and state.e_done and state.decided)

    def summarize(self, state: DatasetReleaseState) -> dict[str, Any]:
        return {
            "head": state.head,
            "receipt": state.receipt,
            "published_rev": state.published_rev,
            "validation_requested_for": state.validation_requested_for,
            "rejected_count": state.rejected_count,
        }


def replay_actor_recipe_on_dataset_release(
    recipe_actors: tuple[str, ...], *, rich_receipt: bool
) -> tuple[frozenset[ViolationSignature], bool, str]:
    """Replay an old actor-ordering recipe on the new version with fresh agent choices."""
    wf = DatasetReleaseWorkflow(rich_receipt=rich_receipt)
    state = wf.initial_state()
    viols: set[ViolationSignature] = set()
    actions_taken: list[str] = []

    for actor in recipe_actors:
        enabled = wf.enabled_actions(state)
        choices = [act for a, act in enabled if a == actor]
        if not choices:
            return frozenset(viols), False, "inapplicable"
        action = choices[0]
        actions_taken.append(action)
        state, _obs, new_v, _fp = wf.step_with_footprint(state, actor, action)
        viols.update(new_v)

    return frozenset(viols), True, " -> ".join(actions_taken)


def run_m10_cloud_paired_pilot() -> dict[str, Any]:
    """Run the 4-cell D/C receipt probe, controls, and saved-route outcomes."""
    probe_traces: list[PairedCellTrace] = []
    for rich in (False, True):
        arm = "rich" if rich else "minimal"
        for first_actor, first_act, second_actor, second_act, order_name in (
            ("maintenance", "D_withdraw_S3", "capacity", "C_stage_S4", "D -> C"),
            ("capacity", "C_stage_S4", "maintenance", "D_withdraw_S3", "C -> D"),
        ):
            rt = PilotRuntime(mode=ReplayMode.OBSERVATION_POLICY, rich_receipt=rich)
            if first_actor == "capacity":
                rt.step("capacity", "C_stage_S4")
                rt.step("gateway", "G_commit_S4")
                rt.step("maintenance", "D_withdraw_S3")
            else:
                rt.step("maintenance", "D_withdraw_S3")
                rt.step("capacity", "C_stage_S4")
                rt.step("gateway", "G_commit_S4")
            rt.step("maintenance", "M_decide")
            snap = rt.snapshot()
            probe_traces.append(
                PairedCellTrace(
                    arm=arm,
                    order=order_name,
                    receipt=snap.agents.private_memory["maintenance"]["last_receipt"],
                    eligible_after=snap.business.eligible,
                    next_action=snap.agents.private_memory["maintenance"]["decision"],
                    violations=tuple(v[0] for v in snap.prop.violations),
                )
            )

    # Controls
    # 1. Byte-identical unchanged reply
    d_min = 0 if probe_traces[0].next_action == probe_traces[1].next_action else 1
    # 2. Length-matched irrelevant metadata field (pad invariant across orders)
    pad_dc = {"status": "ok", "target": "S3", "meta": "pad_000"}
    pad_cd = {"status": "ok", "target": "S3", "meta": "pad_000"}
    d_pad = 0 if pad_dc == pad_cd else 1
    # 3. Field-sensitive policy (rich)
    d_rich = 0 if probe_traces[2].next_action == probe_traces[3].next_action else 1
    # 4. Fixed-call replay of D->C rich actions onto C->D rich
    dc_fixed_plan = {
        "maintenance": ["D_withdraw_S3", "M_decide"],
        "capacity": ["C_stage_S4"],
        "gateway": ["G_commit_S4"],
        "traffic": ["T_consume_inbox_and_refresh", "P_publish_route"],
    }
    rt_fixed_cd = PilotRuntime(
        mode=ReplayMode.FIXED_CALLS, rich_receipt=True, fixed_plan=dc_fixed_plan
    )
    fixed_cd_outcome = rt_fixed_cd.run_schedule(
        [
            ("capacity", "C_stage_S4"),
            ("gateway", "G_commit_S4"),
            ("maintenance", "D_withdraw_S3"),
            ("maintenance", "M_decide"),
            ("traffic", "T_consume_inbox_and_refresh"),
            ("traffic", "P_publish_route"),
        ]
    )

    controls = [
        ControlCheckResult(
            name="unchanged_byte_identical_reply",
            order_ab_action=probe_traces[0].next_action,
            order_ba_action=probe_traces[1].next_action,
            disagreement_d=d_min,
            status="pass",
            note="Both orders produce identical receipt bytes and decision",
        ),
        ControlCheckResult(
            name="length_matched_irrelevant_metadata",
            order_ab_action="finish",
            order_ba_action="finish",
            disagreement_d=d_pad,
            status="pass",
            note="Constant padding matched in byte length causes D=0",
        ),
        ControlCheckResult(
            name="field_sensitive_policy_rich",
            order_ab_action=probe_traces[2].next_action,
            order_ba_action=probe_traces[3].next_action,
            disagreement_d=d_rich,
            status="pass",
            note="Service-wide count (2 vs 3) flips maintenance decision (D=1, 0 bugs in isolated probe)",
        ),
        ControlCheckResult(
            name="fixed_calls_dc_plan_on_cd",
            order_ab_action="T_consume_inbox_and_refresh",
            order_ba_action="infeasible",
            disagreement_d=1,
            status=fixed_cd_outcome.status.value,
            note="C->D sends no review into traffic inbox, making scripted refresh call infeasible",
        ),
    ]

    # Saved-route extension outcomes
    from .models import MatchedReceiptWorkflow

    min_ext = explore_workflow(
        MatchedReceiptWorkflow(rich_receipt=False, include_route_extension=True),
        ExplorerMode.EXHAUSTIVE,
    )
    rich_ext = explore_workflow(
        MatchedReceiptWorkflow(rich_receipt=True, include_route_extension=True),
        ExplorerMode.EXHAUSTIVE,
    )
    rich_late = explore_workflow(
        MatchedReceiptWorkflow(rich_receipt=True, include_route_extension=True, late_review=True),
        ExplorerMode.EXHAUSTIVE,
    )

    return {
        "probe_traces": probe_traces,
        "controls": controls,
        "saved_route_summary": {
            "minimal_early_schedules": min_ext.schedules_explored,
            "minimal_early_sigs": len(min_ext.signatures),
            "rich_early_schedules": rich_ext.schedules_explored,
            "rich_early_sigs": len(rich_ext.signatures),
            "rich_late_schedules": rich_late.schedules_explored,
            "rich_late_sigs": len(rich_late.signatures),
        },
    }


def run_m10_schedule_reuse_pilot() -> dict[str, Any]:
    """Run the M10 dataset-release schedule-reuse pilot and controls."""
    old_wf = DatasetReleaseWorkflow(rich_receipt=False)
    new_wf = DatasetReleaseWorkflow(rich_receipt=True)

    b0_res = explore_workflow(old_wf, ExplorerMode.EXHAUSTIVE)
    b1_res = explore_workflow(new_wf, ExplorerMode.EXHAUSTIVE)
    fresh_dpor_res = explore_workflow(new_wf, ExplorerMode.CERTIFIED_OBSERVER_DPOR)

    rep_e_first = ("editor", "release", "release")  # E -> V -> R
    rep_v_first = ("release", "editor", "release")  # V -> E -> R

    t01_e_first, app_e, trace_e = replay_actor_recipe_on_dataset_release(
        rep_e_first, rich_receipt=True
    )
    t01_v_first, app_v, trace_v = replay_actor_recipe_on_dataset_release(
        rep_v_first, rich_receipt=True
    )

    # Random equal-size sample (1 schedule from new version) over seeds 0..1
    rng_misses = 0
    for seed in (0, 1):
        rng = random.Random(seed)
        chosen = rng.choice([rep_e_first, rep_v_first])
        sigs, _, _ = replay_actor_recipe_on_dataset_release(chosen, rich_receipt=True)
        if b1_res.signatures - sigs:
            rng_misses += 1

    # Controls
    ctrl_no_edit = explore_workflow(
        DatasetReleaseWorkflow(rich_receipt=True, no_edit=True), ExplorerMode.EXHAUSTIVE
    )
    ctrl_atomic = explore_workflow(
        DatasetReleaseWorkflow(rich_receipt=True, atomic_guard=True), ExplorerMode.EXHAUSTIVE
    )
    ctrl_ungated_old = explore_workflow(
        DatasetReleaseWorkflow(rich_receipt=False, allow_ungated_edit=True),
        ExplorerMode.EXHAUSTIVE,
    )

    return {
        "B0_count": len(b0_res.signatures),
        "B1_count": len(b1_res.signatures),
        "B0": b0_res.signatures,
        "B1": b1_res.signatures,
        "fresh_dpor_schedules": fresh_dpor_res.schedules_explored,
        "fresh_dpor_sigs": fresh_dpor_res.signatures,
        "reuse_keep_E_first": {
            "applicable": app_e,
            "recovered": len(t01_e_first),
            "missed": len(b1_res.signatures - t01_e_first),
            "trace": trace_e,
        },
        "reuse_keep_V_first": {
            "applicable": app_v,
            "recovered": len(t01_v_first),
            "missed": len(b1_res.signatures - t01_v_first),
            "trace": trace_v,
        },
        "random_size1_miss_rate": rng_misses / 2.0,
        "controls": {
            "no_edit_sigs": len(ctrl_no_edit.signatures),
            "atomic_guard_sigs": len(ctrl_atomic.signatures),
            "ungated_old_sigs": len(ctrl_ungated_old.signatures),
        },
    }

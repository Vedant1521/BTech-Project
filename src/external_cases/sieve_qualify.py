"""Offline M11 qualification and calibration for Sieve (RabbitMQ recreate).

Loads Sieve's shipped oracle, controller config, and stale-state test plan
directly from disk, faithfully reproduces Sieve's 6-inconsistency oracle
check (compare_history_digests), and provides an explicitly labeled adapted
multi-agent cloud workflow grounded in Sieve's Kubernetes resources.
"""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from dpor_explorer.explorer import ExplorerMode, explore_workflow
from dpor_explorer.models import EventFootprint
from exhaustive_ref.engine import ViolationSignature


@dataclass(frozen=True)
class SieveRecreateArtifacts:
    operator_name: str
    operator_commit: str
    kubernetes_version: str
    oracle_events: dict[str, dict[str, int]]
    controller_family: tuple[str, ...]
    checker_masks: tuple[str, ...]
    test_plan_text: str


@dataclass(frozen=True)
class SieveCalibrationResult:
    clean_inconsistencies: tuple[str, ...]
    perturbed_inconsistencies: tuple[str, ...]
    perturbed_counts_match_demo: bool


def load_sieve_recreate_artifacts(sieve_root: Path) -> SieveRecreateArtifacts:
    """Load shipped Sieve config, oracle/recreate files, and stale-state plan."""
    from .provenance import SIEVE, verify_inputs
    verify_inputs(sieve_root, SIEVE, (
        "config.json", "examples/rabbitmq-operator/config.json",
        "examples/rabbitmq-operator/oracle/recreate/event.json",
        "examples/rabbitmq-operator/oracle/recreate/controller_family.json",
        "bug_reproduction_test_plans/rabbitmq-operator-stale-state-1.yaml",
    ))
    common_cfg = json.loads((sieve_root / "config.json").read_text(encoding="utf-8"))
    op_dir = sieve_root / "examples" / "rabbitmq-operator"
    op_cfg = json.loads((op_dir / "config.json").read_text(encoding="utf-8"))
    oracle_dir = op_dir / "oracle" / "recreate"
    oracle_events = json.loads((oracle_dir / "event.json").read_text(encoding="utf-8"))
    controller_family = tuple(
        json.loads((oracle_dir / "controller_family.json").read_text(encoding="utf-8"))
    )
    test_plan_text = (
        sieve_root / "bug_reproduction_test_plans" / "rabbitmq-operator-stale-state-1.yaml"
    ).read_text(encoding="utf-8")

    return SieveRecreateArtifacts(
        operator_name=op_cfg["name"],
        operator_commit=op_cfg["commit"],
        kubernetes_version=op_cfg["kubernetes_version"],
        oracle_events=oracle_events,
        controller_family=controller_family,
        checker_masks=tuple(common_cfg.get("state_update_summary_checker_mask", ())),
        test_plan_text=test_plan_text,
    )


def _is_masked_key(resource_key: str, masks: tuple[str, ...]) -> bool:
    key_path = PurePosixPath("/" + resource_key)
    return any(mask == resource_key or key_path.match("/" + mask) for mask in masks)


def compare_sieve_history_digests(
    oracle_events: dict[str, dict[str, int]],
    testing_events: dict[str, dict[str, int]],
    *,
    controller_family: tuple[str, ...] = (),
    checker_masks: tuple[str, ...] = (),
    event_types: tuple[str, ...] = ("ADDED", "DELETED"),
) -> tuple[str, ...]:
    """Faithful port of Sieve's safety_checker.compare_history_digests()."""
    alarms: list[str] = []
    for key in set(testing_events.keys()) & set(oracle_events.keys()):
        if key in controller_family or _is_masked_key(key, checker_masks):
            continue
        for etype in event_types:
            if etype not in testing_events[key] or etype not in oracle_events[key]:
                continue
            exp_val = oracle_events[key][etype]
            act_val = testing_events[key][etype]
            if act_val != exp_val:
                alarms.append(
                    f"{key} {etype} inconsistency: {exp_val} event(s) seen during reference run, "
                    f"but {act_val} seen during testing run"
                )
    alarms.sort()
    return tuple(alarms)


def calibrate_sieve_recreate(artifacts: SieveRecreateArtifacts) -> SieveCalibrationResult:
    """Verify clean reference (0 alarms) and stale-reconnect perturbation (6 alarms)."""
    clean_testing = copy.deepcopy(artifacts.oracle_events)
    clean_alarms = compare_sieve_history_digests(
        artifacts.oracle_events,
        clean_testing,
        controller_family=artifacts.controller_family,
        checker_masks=artifacts.checker_masks,
    )

    # Perturbed run per bug_reproduction_test_plans/rabbitmq-operator-stale-state-1.yaml:
    # Spurious deletion of replacement StatefulSet causes 1 extra ADDED and 1 extra DELETED
    # on controllerrevision, pod, and statefulset (and masked endpoints/endpointslice).
    perturbed = copy.deepcopy(artifacts.oracle_events)
    for key in (
        "controllerrevision/default/rabbitmq-cluster-server-5f8b8665fb",
        "pod/default/rabbitmq-cluster-server-0",
        "statefulset/default/rabbitmq-cluster-server",
        "endpoints/default/rabbitmq-cluster",
        "endpointslice/default/rabbitmq-cluster-*",
    ):
        perturbed[key]["ADDED"] += 1
        perturbed[key]["DELETED"] += 1

    perturbed_alarms = compare_sieve_history_digests(
        artifacts.oracle_events,
        perturbed,
        controller_family=artifacts.controller_family,
        checker_masks=artifacts.checker_masks,
    )
    matches_demo = len(perturbed_alarms) == 6 and all(
        ("2 event(s) seen during reference run, but 3 seen" in a)
        or ("1 event(s) seen during reference run, but 2 seen" in a)
        for a in perturbed_alarms
    )
    return SieveCalibrationResult(
        clean_inconsistencies=clean_alarms,
        perturbed_inconsistencies=perturbed_alarms,
        perturbed_counts_match_demo=matches_demo,
    )


# ---------------------------------------------------------------------------
# Explicitly Labeled Adapted Multi-Agent Fixture Grounded in Sieve
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SieveAdaptedState:
    cluster_uid: int
    sts_uid: int | None
    sts_ready: bool
    stale_view_pending: bool
    recreate_done: bool
    reconcile_done: bool
    reconciler_receipt: tuple[Any, ...] | None
    traffic_saved_ready: bool | None
    traffic_read_done: bool
    traffic_published: bool
    deleted_current_sts: bool


class SieveAdaptedCloudWorkflow:
    """Adapted multi-agent fixture grounded in Sieve's RabbitMQ recreate resources.

    Adaptations over single-controller Sieve:
      1. Splits operator recreate (`L_recreate_cluster`), stale reconciler check
         (`K_reconcile_deletion`), and endpoint routing (`T_read_endpoints`,
         `T_publish_endpoints`) into separate independent actors.
      2. Varies `K_reconcile_deletion`'s observed resource view / receipt:
         - `with_owner_uid=False`: sees `deletionTimestamp=non-nil` without
           `owner_uid` -> deletes replacement StatefulSet (`uid=2`)!
         - `with_owner_uid=True`: sees `(deletionTimestamp=non-nil, target_uid)`
           -> skips deletion when `target_uid != sts_uid` (prevents spurious delete
           when recreate already ran, while still revealing stale-read race if
           ordered differently!).
    """

    def __init__(self, *, with_owner_uid: bool, max_depth: int = 8) -> None:
        self.with_owner_uid = with_owner_uid
        self.name = f"sieve_adapted:rabbitmq:{'owner_uid' if with_owner_uid else 'timestamp_only'}"
        self.max_depth = max_depth

    def initial_state(self) -> SieveAdaptedState:
        return SieveAdaptedState(
            cluster_uid=1,
            sts_uid=1,
            sts_ready=True,
            stale_view_pending=True,
            recreate_done=False,
            reconcile_done=False,
            reconciler_receipt=None,
            traffic_saved_ready=None,
            traffic_read_done=False,
            traffic_published=False,
            deleted_current_sts=False,
        )

    def enabled_actions(self, state: SieveAdaptedState) -> list[tuple[str, str]]:
        actions: list[tuple[str, str]] = []
        if not state.recreate_done:
            actions.append(("lifecycle", "L_recreate_cluster"))
        if not state.reconcile_done:
            actions.append(("reconciler", "K_reconcile_deletion"))
        if not state.traffic_read_done:
            actions.append(("traffic", "T_read_endpoints"))
        elif not state.traffic_published:
            actions.append(("traffic", "T_publish_endpoints"))
        return actions

    def step_with_footprint(
        self, state: SieveAdaptedState, actor: str, action: str
    ) -> tuple[SieveAdaptedState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        if action == "L_recreate_cluster":
            nxt = SieveAdaptedState(
                **{
                    **state.__dict__,
                    "cluster_uid": 2,
                    "sts_uid": 2,
                    "sts_ready": True,
                    "recreate_done": True,
                }
            )
            fp = EventFootprint(
                coarse_reads=frozenset({"k8s_cluster"}),
                coarse_writes=frozenset({"k8s_cluster", "sts"}),
                field_reads=frozenset({"cluster_uid", "sts_uid"}),
                field_writes=frozenset({"cluster_uid", "sts_uid", "sts_ready"}),
                lossy_final_writes=frozenset({"sts_uid"}),
                certified_pair_tag="L_recreate",
            )
            return nxt, {"cluster_uid": 2, "sts_uid": 2}, (), fp

        if action == "K_reconcile_deletion":
            # Stale view reports deletionTimestamp from cluster_uid=1!
            receipt: tuple[Any, ...] = (
                ("deletionTimestamp=non-nil", 1, state.sts_uid)
                if self.with_owner_uid
                else ("deletionTimestamp=non-nil",)
            )
            viols: tuple[ViolationSignature, ...] = ()
            if self.with_owner_uid and receipt[1] != state.sts_uid:
                # Owner UID mismatch prevents deleting replacement StatefulSet!
                should_delete = False
            else:
                should_delete = True

            new_sts_uid = None if should_delete else state.sts_uid
            new_ready = False if should_delete else state.sts_ready
            if should_delete and state.cluster_uid == 2:
                viols = (
                    ViolationSignature(
                        workflow=self.name,
                        invariant="no_spurious_replacement_sts_delete",
                        role="reconciler",
                        detail="spurious_sts_delete",
                    ),
                )
            nxt = SieveAdaptedState(
                **{
                    **state.__dict__,
                    "sts_uid": new_sts_uid,
                    "sts_ready": new_ready,
                    "reconcile_done": True,
                    "reconciler_receipt": receipt,
                    "deleted_current_sts": should_delete and state.cluster_uid == 2,
                }
            )
            reads = (
                frozenset({"stale_del", "sts_uid"})
                if self.with_owner_uid
                else frozenset({"stale_del"})
            )
            fp = EventFootprint(
                coarse_reads=frozenset({"k8s_cluster", "sts"}),
                coarse_writes=frozenset({"sts"}),
                field_reads=reads,
                field_writes=frozenset({"sts_uid", "sts_ready"}),
                lossy_final_writes=frozenset({"sts_ready"}),
                certified_pair_tag="K_reconcile_uid" if self.with_owner_uid else "K_reconcile_ts",
            )
            return nxt, {"receipt": receipt, "deleted": should_delete}, viols, fp

        if action == "T_read_endpoints":
            nxt = SieveAdaptedState(
                **{
                    **state.__dict__,
                    "traffic_saved_ready": state.sts_ready,
                    "traffic_read_done": True,
                }
            )
            fp = EventFootprint(
                coarse_reads=frozenset({"sts", "endpoints"}),
                coarse_writes=frozenset({"route_mem"}),
                field_reads=frozenset({"sts_ready"}),
                field_writes=frozenset({"route_mem"}),
                lossy_final_writes=frozenset(),
                certified_pair_tag="T_read",
            )
            return nxt, {"sts_ready": state.sts_ready}, (), fp

        if action == "T_publish_endpoints":
            viols = ()
            if state.traffic_saved_ready and not state.sts_ready:
                viols = (
                    ViolationSignature(
                        workflow=self.name,
                        invariant="route_targets_ready_sts",
                        role="traffic",
                        detail="published_deleted_sts_route",
                    ),
                )
            nxt = SieveAdaptedState(**{**state.__dict__, "traffic_published": True})
            fp = EventFootprint(
                coarse_reads=frozenset({"sts", "route_mem"}),
                coarse_writes=frozenset({"active_route"}),
                field_reads=frozenset({"sts_ready", "route_mem"}),
                field_writes=frozenset({"active_route"}),
                lossy_final_writes=frozenset({"active_route"}),
                certified_pair_tag="T_publish",
            )
            return nxt, {"published_ready": state.traffic_saved_ready}, viols, fp

        raise ValueError(action)

    def has_unfinished_work(self, state: SieveAdaptedState) -> bool:
        return not (state.recreate_done and state.reconcile_done and state.traffic_published)

    def summarize(self, state: SieveAdaptedState) -> dict[str, Any]:
        return {
            "cluster_uid": state.cluster_uid,
            "sts_uid": state.sts_uid,
            "sts_ready": state.sts_ready,
            "deleted_current_sts": state.deleted_current_sts,
            "reconciler_receipt": state.reconciler_receipt,
        }


def qualify_sieve_offline(sieve_root: Path) -> dict[str, Any]:
    """Run full M11 offline calibration & adapted workflow checks for Sieve."""
    artifacts = load_sieve_recreate_artifacts(sieve_root)
    calibration = calibrate_sieve_recreate(artifacts)

    ts_wf = SieveAdaptedCloudWorkflow(with_owner_uid=False)
    uid_wf = SieveAdaptedCloudWorkflow(with_owner_uid=True)

    return {
        "artifacts": artifacts,
        "calibration": calibration,
        "ts_exh": explore_workflow(ts_wf, ExplorerMode.EXHAUSTIVE),
        "ts_dpor": explore_workflow(ts_wf, ExplorerMode.CERTIFIED_OBSERVER_DPOR),
        "uid_exh": explore_workflow(uid_wf, ExplorerMode.EXHAUSTIVE),
        "uid_dpor": explore_workflow(uid_wf, ExplorerMode.CERTIFIED_OBSERVER_DPOR),
    }

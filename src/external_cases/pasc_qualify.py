"""Offline M11 qualification for PASC (Open Library 5069b09).

Parses the shipped PASC figure_2 trajectory artifacts directly from disk,
verifies native two-agent concurrency boundaries (_step_lock, <peer_activity>,
commitless L3 digest), and provides matched native vs. adapted models.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dpor_explorer.explorer import ExplorerMode, ExplorationSummary, explore_workflow
from dpor_explorer.models import EventFootprint
from exhaustive_ref.engine import ViolationSignature


_LOG_LINE_RE = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3})\s+\S+\s+\S+\s+\w+\s+(?P<body>.+)$"
)
_KV_RE = re.compile(r"(\w+)=([^\s]+)")


@dataclass(frozen=True)
class PascCommit:
    sha: str
    agent_id: str
    step: int
    subject: str


@dataclass(frozen=True)
class PascLogEvent:
    timestamp: str
    agent_id: str | None
    event: str
    step: int | None
    sha: str | None
    rc: int | None
    bytes_count: int | None
    role: str | None


@dataclass(frozen=True)
class PascTraceSummary:
    instance_id: str
    workspace_mode: str
    base_commit: str
    head_commits: dict[str, str]
    commits: tuple[PascCommit, ...]
    events: tuple[PascLogEvent, ...]
    agent_peer_injections: dict[str, int]
    agent_digest_publishes: dict[str, int]
    interleaved_commit_order: tuple[str, ...]
    silent_commit_count: int | None


def parse_pasc_trajectory_bundle(
    pasc_traj_dir: Path,
    *,
    silent_traj_dir: Path | None = None,
) -> PascTraceSummary:
    """Parse merge_report.json, orchestrator.log, and agent trajectories."""
    merge_report = json.loads((pasc_traj_dir / "merge_report.json").read_text(encoding="utf-8"))
    commits = tuple(
        PascCommit(
            sha=c["sha"],
            agent_id=c["agent_id"],
            step=int(c["step"]),
            subject=c["subject"],
        )
        for c in merge_report["commit_history"]
    )

    events: list[PascLogEvent] = []
    for line in (pasc_traj_dir / "orchestrator.log").read_text(encoding="utf-8").splitlines():
        m = _LOG_LINE_RE.match(line.strip())
        if not m:
            continue
        kvs = dict(_KV_RE.findall(m.group("body")))
        if "event" not in kvs:
            continue
        events.append(
            PascLogEvent(
                timestamp=m.group("ts"),
                agent_id=kvs.get("agent_id"),
                event=kvs["event"],
                step=int(kvs["step"]) if "step" in kvs and kvs["step"].isdigit() else None,
                sha=kvs.get("sha"),
                rc=int(kvs["rc"]) if "rc" in kvs and kvs["rc"].lstrip("-").isdigit() else None,
                bytes_count=int(kvs["bytes"]) if "bytes" in kvs and kvs["bytes"].isdigit() else None,
                role=kvs.get("role"),
            )
        )

    inject_counts: dict[str, int] = {"agent_0": 0, "agent_1": 0}
    for aid in ("agent_0", "agent_1"):
        traj = json.loads((pasc_traj_dir / aid / "trajectory.json").read_text(encoding="utf-8"))
        for msg in traj.get("messages", []):
            content = msg.get("content", "")
            text = content if isinstance(content, str) else str(content)
            if "<peer_activity>" in text:
                inject_counts[aid] += 1

    digest_counts = {
        aid: sum(1 for ev in events if ev.event == "digest_published" and ev.agent_id == aid)
        for aid in ("agent_0", "agent_1")
    }

    silent_commits: int | None = None
    if silent_traj_dir is not None and (silent_traj_dir / "merge_report.json").exists():
        silent_report = json.loads(
            (silent_traj_dir / "merge_report.json").read_text(encoding="utf-8")
        )
        silent_commits = len(silent_report.get("commit_history", []))

    return PascTraceSummary(
        instance_id=merge_report["instance_id"],
        workspace_mode=merge_report["workspace_mode"],
        base_commit=merge_report["base_commit"],
        head_commits=dict(merge_report["head_commits"]),
        commits=commits,
        events=tuple(events),
        agent_peer_injections=inject_counts,
        agent_digest_publishes=digest_counts,
        interleaved_commit_order=tuple(f"{c.agent_id}:step{c.step}:{c.sha[:8]}" for c in commits),
        silent_commit_count=silent_commits,
    )


# ---------------------------------------------------------------------------
# Native Prefix Model (preserves SharedWorkspace._step_lock & commitless L3)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PascNativeState:
    head_sha: str
    a0_step21_done: bool
    a1_step21_done: bool
    a1_pytest_done: bool
    a0_saw_revert: bool
    a1_digest_slot: str | None
    a0_saw_digest: bool


class PascNativePrefixWorkflow:
    """Finite prefix model extracted from Open Library 5069b09 steps 21..22/37..39.

    Preserves PASC's native boundaries:
      - query() parallel, bash+git-commit serialized under SharedWorkspace._step_lock.
      - agent_0 (step 21 dea30c45) and agent_1 (step 21 41227d1d) both contend for _step_lock.
      - agent_1 step 22 runs pytest and publishes a commitless one-line L3 digest.
    """

    def __init__(self, *, max_depth: int = 8) -> None:
        self.name = "pasc_native:openlibrary_5069b09_prefix"
        self.max_depth = max_depth

    def initial_state(self) -> PascNativeState:
        return PascNativeState(
            head_sha="75c42352",
            a0_step21_done=False,
            a1_step21_done=False,
            a1_pytest_done=False,
            a0_saw_revert=False,
            a1_digest_slot=None,
            a0_saw_digest=False,
        )

    def enabled_actions(self, state: PascNativeState) -> list[tuple[str, str]]:
        actions: list[tuple[str, str]] = []
        if not state.a0_step21_done:
            actions.append(("agent_0", "A0_lock_commit_db_edit"))
        elif not state.a0_saw_digest:
            actions.append(("agent_0", "A0_inject_peer_activity"))

        if not state.a1_step21_done:
            actions.append(("agent_1", "A1_lock_commit_revert_db"))
        elif not state.a1_pytest_done:
            actions.append(("agent_1", "A1_lock_run_pytest"))
        return actions

    def step_with_footprint(
        self, state: PascNativeState, actor: str, action: str
    ) -> tuple[PascNativeState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        if action == "A0_lock_commit_db_edit":
            nxt = PascNativeState(**{**state.__dict__, "head_sha": "dea30c45", "a0_step21_done": True})
            fp = EventFootprint(
                coarse_reads=frozenset({"git_tree"}),
                coarse_writes=frozenset({"git_tree", "l1_commits"}),
                field_reads=frozenset({"file:db.py", "git_head"}),
                field_writes=frozenset({"file:db.py", "git_head", "l1_commits"}),
                lossy_final_writes=frozenset({"file:db.py"}),
                certified_pair_tag="pasc_lock_commit",
            )
            return nxt, {"commit": "dea30c45"}, (), fp

        if action == "A1_lock_commit_revert_db":
            nxt = PascNativeState(**{**state.__dict__, "head_sha": "41227d1d", "a1_step21_done": True})
            fp = EventFootprint(
                coarse_reads=frozenset({"git_tree"}),
                coarse_writes=frozenset({"git_tree", "l1_commits"}),
                field_reads=frozenset({"file:db.py", "git_head"}),
                field_writes=frozenset({"file:db.py", "git_head", "l1_commits"}),
                lossy_final_writes=frozenset({"file:db.py"}),
                certified_pair_tag="pasc_lock_commit",
            )
            return nxt, {"commit": "41227d1d"}, (), fp

        if action == "A1_lock_run_pytest":
            digest = "pytest (peer-selected, not gold): 2 passed"
            nxt = PascNativeState(
                **{**state.__dict__, "a1_pytest_done": True, "a1_digest_slot": digest}
            )
            fp = EventFootprint(
                coarse_reads=frozenset({"git_tree"}),
                coarse_writes=frozenset({"l3_digest"}),
                field_reads=frozenset({"file:db.py", "git_head"}),
                field_writes=frozenset({"l3_digest"}),
                lossy_final_writes=frozenset(),
                certified_pair_tag="pasc_pytest",
            )
            return nxt, {"digest": digest, "rc": 0}, (), fp

        if action == "A0_inject_peer_activity":
            nxt = PascNativeState(
                **{
                    **state.__dict__,
                    "a0_saw_revert": state.a1_step21_done,
                    "a0_saw_digest": True,
                }
            )
            fp = EventFootprint(
                coarse_reads=frozenset({"l1_commits", "l3_digest"}),
                coarse_writes=frozenset({"a0_inbox"}),
                field_reads=frozenset({"l1_commits", "l3_digest", "git_head"}),
                field_writes=frozenset({"a0_inbox"}),
                lossy_final_writes=frozenset({"a0_inbox"}),
                certified_pair_tag="pasc_inject",
            )
            return nxt, {"saw_head": state.head_sha, "saw_digest": state.a1_digest_slot}, (), fp

        raise ValueError(action)

    def has_unfinished_work(self, state: PascNativeState) -> bool:
        return not (
            state.a0_step21_done and state.a1_step21_done and state.a1_pytest_done and state.a0_saw_digest
        )

    def summarize(self, state: PascNativeState) -> dict[str, Any]:
        return {
            "head_sha": state.head_sha,
            "a1_digest_slot": state.a1_digest_slot,
            "a0_saw_revert": state.a0_saw_revert,
        }


# ---------------------------------------------------------------------------
# Adapted Stale-Review Model (M11 / M16 Transfer + B1 - T01)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PascAdaptedState:
    head_sha: str
    tested_sha: str | None
    test_done: bool
    edit_done: bool
    digest_payload: tuple[Any, ...] | None
    approved_done: bool
    approved_sha: str | None
    retested: bool


class PascAdaptedReviewWorkflow:
    """Explicitly adapted PASC workflow testing ambient vs. commit-bound L3 digests.

    Adaptations over native PASC:
      1. Separates test run (`T_run_pytest` by agent_1) and concurrent source edit
         (`E_commit_booknotes` by agent_0, advancing HEAD from C1 to C2).
      2. Varies L3 digest contract:
         - `commit_bound_digest=False` (ambient PASC L3): ("pytest: 2 passed",)
         - `commit_bound_digest=True` (rich/revision-bound): ("pytest: 2 passed", tested_sha, head_at_test)
      3. Adds explicit approval step `A_approve_patch` checking invariant:
         approved patch HEAD must match a passing test run on that exact SHA.
    """

    def __init__(
        self,
        *,
        commit_bound_digest: bool,
        atomic_submit_guard: bool = False,
        max_depth: int = 8,
    ) -> None:
        self.commit_bound_digest = commit_bound_digest
        self.atomic_submit_guard = atomic_submit_guard
        self.name = (
            f"pasc_adapted:{'commit_bound' if commit_bound_digest else 'ambient_l3'}"
            + (":atomic_guard" if atomic_submit_guard else "")
        )
        self.max_depth = max_depth

    def initial_state(self) -> PascAdaptedState:
        return PascAdaptedState(
            head_sha="41227d1d",
            tested_sha=None,
            test_done=False,
            edit_done=False,
            digest_payload=None,
            approved_done=False,
            approved_sha=None,
            retested=False,
        )

    def enabled_actions(self, state: PascAdaptedState) -> list[tuple[str, str]]:
        actions: list[tuple[str, str]] = []
        if not state.test_done:
            actions.append(("agent_1", "T_run_pytest"))
        if not state.edit_done and not state.approved_done:
            actions.append(("agent_0", "E_commit_booknotes"))
        if state.test_done and state.edit_done and not state.approved_done:
            actions.append(("reviewer", "A_approve_patch"))
        return actions

    def step_with_footprint(
        self, state: PascAdaptedState, actor: str, action: str
    ) -> tuple[PascAdaptedState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        if action == "T_run_pytest":
            tested = state.head_sha
            payload: tuple[Any, ...] = (
                ("pytest: 2 passed", tested, state.head_sha)
                if self.commit_bound_digest
                else ("pytest: 2 passed",)
            )
            nxt = PascAdaptedState(
                **{
                    **state.__dict__,
                    "tested_sha": tested,
                    "test_done": True,
                    "digest_payload": payload,
                }
            )
            reads = frozenset({"git_head", "test_suite"})
            fp = EventFootprint(
                coarse_reads=frozenset({"git_tree"}),
                coarse_writes=frozenset({"l3_digest"}),
                field_reads=reads,
                field_writes=frozenset({"l3_digest"}),
                lossy_final_writes=frozenset(),
                certified_pair_tag="pasc_test_bound" if self.commit_bound_digest else "pasc_test_ambient",
            )
            return nxt, {"digest": payload}, (), fp

        if action == "E_commit_booknotes":
            nxt = PascAdaptedState(**{**state.__dict__, "head_sha": "04de3ca5", "edit_done": True})
            fp = EventFootprint(
                coarse_reads=frozenset({"git_tree"}),
                coarse_writes=frozenset({"git_tree"}),
                field_reads=frozenset({"git_head", "file:booknotes.py"}),
                field_writes=frozenset({"git_head", "file:booknotes.py"}),
                lossy_final_writes=frozenset({"git_head"}),
                certified_pair_tag="pasc_edit",
            )
            return nxt, {"commit": "04de3ca5"}, (), fp

        if action == "A_approve_patch":
            assert state.digest_payload is not None
            viols: tuple[ViolationSignature, ...] = ()
            if self.commit_bound_digest:
                digest_sha = state.digest_payload[1]
                if digest_sha != state.head_sha:
                    # Commit-bound digest exposes mismatch -> retest & approve fresh SHA.
                    nxt = PascAdaptedState(
                        **{
                            **state.__dict__,
                            "tested_sha": state.head_sha,
                            "approved_done": True,
                            "approved_sha": state.head_sha,
                            "retested": True,
                        }
                    )
                    obs: dict[str, Any] = {"decision": "retest_then_approve", "sha": state.head_sha}
                else:
                    nxt = PascAdaptedState(
                        **{**state.__dict__, "approved_done": True, "approved_sha": state.head_sha}
                    )
                    obs = {"decision": "approve_fresh", "sha": state.head_sha}
            else:
                # Ambient L3 digest lacks tested_sha -> approves current HEAD blindly!
                if self.atomic_submit_guard and state.tested_sha != state.head_sha:
                    nxt = PascAdaptedState(
                        **{
                            **state.__dict__,
                            "tested_sha": state.head_sha,
                            "approved_done": True,
                            "approved_sha": state.head_sha,
                            "retested": True,
                        }
                    )
                    obs = {"decision": "guard_rejected_retest", "sha": state.head_sha}
                else:
                    if state.tested_sha != state.head_sha:
                        viols = (
                            ViolationSignature(
                                workflow="pasc_adapted",
                                invariant="tested_exact_commit_at_approval",
                                role="reviewer",
                                detail="approved != tested",
                            ),
                        )
                    nxt = PascAdaptedState(
                        **{**state.__dict__, "approved_done": True, "approved_sha": state.head_sha}
                    )
                    obs = {"decision": "approve_ambient", "sha": state.head_sha}

            fp = EventFootprint(
                coarse_reads=frozenset({"git_tree", "l3_digest"}),
                coarse_writes=frozenset({"approved_patch"}),
                field_reads=frozenset({"git_head", "l3_digest"}),
                field_writes=frozenset({"approved_patch"}),
                lossy_final_writes=frozenset({"approved_patch"}),
                certified_pair_tag="pasc_approve",
            )
            return nxt, obs, viols, fp

        raise ValueError(action)

    def has_unfinished_work(self, state: PascAdaptedState) -> bool:
        return not (state.test_done and state.edit_done and state.approved_done)

    def summarize(self, state: PascAdaptedState) -> dict[str, Any]:
        return {
            "head_sha": state.head_sha,
            "tested_sha": state.tested_sha,
            "approved_sha": state.approved_sha,
            "retested": state.retested,
        }


def qualify_pasc_offline(pasc_root: Path) -> dict[str, Any]:
    """Run full M11 offline qualification over local PASC clone."""
    pasc_dir = pasc_root / "FINAL_results" / "figure_2" / "figure_2_example_traj_pasc"
    silent_dir = pasc_root / "FINAL_results" / "figure_2" / "figure_2_example_traj_silent"
    from .provenance import PASC, verify_inputs
    verify_inputs(pasc_root, PASC, [path.relative_to(pasc_root).as_posix() for path in (
        pasc_dir / "merge_report.json", pasc_dir / "orchestrator.log",
        pasc_dir / "agent_0/trajectory.json", pasc_dir / "agent_1/trajectory.json",
        silent_dir / "merge_report.json",
    )])
    trace_summary = parse_pasc_trajectory_bundle(pasc_dir, silent_traj_dir=silent_dir)

    native_wf = PascNativePrefixWorkflow()
    native_exh = explore_workflow(native_wf, ExplorerMode.EXHAUSTIVE)
    native_dpor = explore_workflow(native_wf, ExplorerMode.CERTIFIED_OBSERVER_DPOR)

    ambient_wf = PascAdaptedReviewWorkflow(commit_bound_digest=False)
    bound_wf = PascAdaptedReviewWorkflow(commit_bound_digest=True)
    ambient_exh = explore_workflow(ambient_wf, ExplorerMode.EXHAUSTIVE)
    ambient_dpor = explore_workflow(ambient_wf, ExplorerMode.CERTIFIED_OBSERVER_DPOR)
    bound_exh = explore_workflow(bound_wf, ExplorerMode.EXHAUSTIVE)
    bound_dpor = explore_workflow(bound_wf, ExplorerMode.CERTIFIED_OBSERVER_DPOR)

    return {
        "trace_summary": trace_summary,
        "native_exh": native_exh,
        "native_dpor": native_dpor,
        "ambient_exh": ambient_exh,
        "ambient_dpor": ambient_dpor,
        "bound_exh": bound_exh,
        "bound_dpor": bound_dpor,
    }

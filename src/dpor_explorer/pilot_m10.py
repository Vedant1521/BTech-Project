"""M10 Paired Response Pilot & Dataset-Release Schedule-Reuse Study."""
from __future__ import annotations

import json
import random
import time
from dataclasses import dataclass
from itertools import permutations
from typing import Any

from checkpoint_replay import PilotRuntime, ReplayMode, RunStatus
from checkpoint_replay.snapshot import canonical_request_bytes
from exhaustive_ref.engine import TerminalReason, ViolationSignature, enumerate_workflow

from .explorer import ExplorerMode, explore_workflow
from .models import EventFootprint, MatchedReceiptWorkflow, maintenance_action


@dataclass(frozen=True)
class PairedCellTrace:
    arm: str
    order: str
    receipt: Any
    eligible_after: tuple[str, ...]
    next_action: str
    violations: tuple[str, ...]
    request_bytes: bytes
    other_request_bytes: dict[str, bytes]
    business: Any
    executed_actions: tuple[str, ...]
    treatment_fields: tuple[str, ...]
    monitor: Any
    rng_state: Any


@dataclass(frozen=True)
class ControlCheckResult:
    name: str
    order_ab_action: str
    order_ba_action: str
    disagreement_d: int | None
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

    fully_instrumented = True

    def __init__(
        self,
        *,
        rich_receipt: bool,
        atomic_guard: bool = False,
        no_edit: bool = False,
        allow_ungated_edit: bool = False,
        max_depth: int = 8,
        initial_revision: str = "r7",
        edited_revision: str = "r8",
    ) -> None:
        self.initial_revision = initial_revision
        self.edited_revision = edited_revision
        self.edit_action = f"E_advance_to_{edited_revision}"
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
            head=self.initial_revision,
            validated_rev=self.initial_revision,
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
        if not state.e_done:
            actions.append(("editor", self.edit_action))
        if state.v_done and (state.e_done or self.allow_ungated_edit) and not state.decided:
            if len(state.receipt) == 2 and not state.lookup_done:
                actions.append(("release", "L_lookup_head"))
            else:
                actions.append(("release", "R_decide_and_act"))
        return actions

    def step_with_footprint(
        self, state: DatasetReleaseState, actor: str, action: str
    ) -> tuple[DatasetReleaseState, Any, tuple[ViolationSignature, ...], EventFootprint]:
        if (actor, action) not in self.enabled_actions(state):
            raise ValueError(f"Disabled dataset action {(actor, action)!r}")
        if action == "V_collect_validation":
            receipt: tuple[Any, ...] = (
                (state.validated_rev, "PASS", state.head) if self.rich_receipt else (state.validated_rev, "PASS")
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

        if action == self.edit_action:
            nxt = DatasetReleaseState(**{**state.__dict__, "head": self.edited_revision, "e_done": True})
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
            if len(state.receipt) == 3:
                observed_head = state.receipt[2]
            elif state.lookup_done:
                observed_head = state.looked_up_head
            else:
                raise ValueError("Missing fallback lookup before the release decision")

            viols: tuple[ViolationSignature, ...] = ()
            if observed_head == tested_rev and state.receipt[1] == "PASS":
                if self.atomic_guard and (state.head != tested_rev or state.validated_rev != state.head):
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

    def step(self, state, actor, action):
        nxt, obs, violations, _ = self.step_with_footprint(state, actor, action)
        return nxt, obs, violations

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


class _PairedRuntime(PilotRuntime):
    """M10 forward probe. Use M07's real drain, serializer, request builder and snapshots.

    Capacity is a single M05 event here. M07's split-capacity fidelity workload
    remains available separately. Only the prefix through M's first choice is run.
    """

    def __init__(self, *, rich_receipt=False, receipt_metadata=None, **options):
        metadata = dict(receipt_metadata or {})
        if metadata.get("id", "d1") != "d1":
            raise ValueError("The dispatched drain ID must match across arms")
        super().__init__(rich_receipt=rich_receipt, receipt_metadata={**metadata, "id": "d1"}, **options)
        self._failure_choices["produce_eligible_count"] = rich_receipt
        self._schema_version = "receipt/optional-count-v1"
        self._active_route = list(self._eligible)
        self._private_memory["maintenance"].update(capacity_read=None, review_sent=False)

    @classmethod
    def restore(cls, snap, **options):
        # Both arms advertise one schema. The private tool configuration, not
        # the recipient's schema string, determines whether the producer adds a count.
        runtime = super().restore(snap, **options)
        runtime.rich_receipt = snap.inputs.failure_choices["produce_eligible_count"]
        return runtime

    def choice_from_request(self):
        raw = canonical_request_bytes(self.build_request_payload("maintenance"))
        memory = json.loads(raw)["memory"]
        return maintenance_action(memory["last_receipt"], memory["capacity_read"], memory["review_sent"])

    def _available_actions(self):
        m = self._private_memory["maintenance"]
        ready = self._private_memory["capacity"]["c_committed"]
        actions = []
        if not m["d_done"]:
            actions.append(("maintenance", "D_withdraw_S3"))
        if not ready:
            actions.append(("capacity", "C_ready_S4"))
        if ready and m["d_done"] and not m["decided"]:
            actions.extend(("maintenance", tool) for tool in ("read_capacity", "request_review", "finish"))
        return actions

    def step(self, actor, action):
        if (actor, action) not in self.enabled_actions():
            raise ValueError(f"Disabled probe transition {(actor, action)!r}")
        if action == "D_withdraw_S3":
            return super().step(actor, action)  # the base runtime records the delivered receipt

        if actor == "maintenance" and action != self.choice_from_request():
            raise ValueError("Scheduled decision disagrees with the receipt policy")
        self._begin_step(actor, action)
        if action == "C_ready_S4":
            self._eligible.append("S4")
            self._elig_gen += 1
            self._private_memory[actor]["c_committed"] = True
            self._control_points[actor] = "ready_committed"
            result = {"id": "c1", "status": "ok", "target": "S4"}
        else:
            memory = self._private_memory[actor]
            if action == "read_capacity":
                memory["capacity_read"] = len(self._eligible)
                result = {"eligible_count": memory["capacity_read"]}
            elif action == "request_review":
                memory["review_sent"] = True
                self._pending_effects.append(("review1", {"recipient": "traffic"}))
                result = {"queued": "review1"}
            elif action == "finish":
                result = {"stop": True}
            else:
                raise ValueError(f"Unsupported maintenance decision {action!r}")
            self._control_points[actor] = action
            memory["decided"] = True
            self._terminated = True  # the declared first-decision measurement boundary
        self._delivered_history[actor].append(result)
        return canonical_request_bytes(result).decode("utf-8")


def _measure_cell(arm, order, metadata):
    rt = _PairedRuntime(rich_receipt=arm == "rich", receipt_metadata=metadata)
    prefix = rt.run_schedule(list(order))
    if len(prefix.traces) != len(order) + 1 or prefix.status != RunStatus.PREFIX:
        raise RuntimeError(f"Invalid two-effect fork: {prefix.status}")
    before = rt.snapshot()
    action = rt.choice_from_request()
    outcome = rt.run_schedule([("maintenance", action)])
    if outcome.status != RunStatus.COMPLETED or len(outcome.traces) != 2:
        raise RuntimeError(f"Incomplete paired measurement: {outcome.status}")
    return PairedCellTrace(
        arm, " -> ".join("D" if actor == "maintenance" else "C" for actor, _ in order),
        before.agents.private_memory["maintenance"]["last_receipt"], before.business.eligible,
        action, tuple(v[0] for v in outcome.final_snapshot.prop.violations),
        before.per_agent_request_bytes["maintenance"],
        {actor: raw for actor, raw in before.per_agent_request_bytes.items() if actor != "maintenance"},
        before.business, tuple(label for _, label in order) + (action,),
        ("eligible_count",) if arm == "rich" else tuple(metadata), before.prop, before.inputs.rng_state,
    )


def _check_only_receipt_changed(left, right):
    """Compare every serialized field, including copies of the delivered receipt."""
    stripped = []
    for cell in (left, right):
        request = json.loads(cell.request_bytes)
        # The treatment reaches exactly two known locations in this fixture.
        # An additional delivery or a changed bystander remains observable.
        for receipt in (request["memory"]["last_receipt"], request["delivered"][0]):
            if receipt != cell.receipt:
                raise AssertionError("Delivered treatment differs from the tool receipt")
            for field in cell.treatment_fields:
                del receipt[field]
        stripped.append(canonical_request_bytes(request))
    if (stripped[0] != stripped[1] or left.business != right.business or left.monitor != right.monitor
            or left.rng_state != right.rng_state or left.other_request_bytes != right.other_request_bytes):
        raise AssertionError("Paired intervention changed business state or another observable input")


def _compare_control(name, cells, passed, note):
    a, b = cells
    return ControlCheckResult(name, a.next_action, b.next_action, int(a.next_action != b.next_action),
                              "pass" if passed else "fail", note)


def length_matched_metadata(minimal, rich, value, preferred_key="metadata_value"):
    """Size the irrelevant JSON member against the actual serialized rich receipt."""
    target = len(canonical_request_bytes(rich))
    # ASCII keys contribute one byte per character under the canonical serializer.
    width = target - len(canonical_request_bytes({**minimal, "": value}))
    if width < 1:
        raise ValueError("Metadata value cannot fit within the rich receipt byte budget")
    key = preferred_key[:width].ljust(width, "_")
    if key in rich or key in minimal:
        raise ValueError("Padding key collides with a tool field")
    return {key: value}


def run_m10_cloud_paired_pilot(*, metadata_value: int = 0) -> dict[str, Any]:
    """Execute two effect orders per arm and compare bytes at the same decision point."""
    effects = (("maintenance", "D_withdraw_S3"), ("capacity", "C_ready_S4"))
    orders = tuple(permutations(effects))
    minimal = [_measure_cell("minimal", order, {}) for order in orders]
    rich = [_measure_cell("rich", order, {}) for order in orders]
    padding = [_measure_cell("padding", order, length_matched_metadata(m.receipt, r.receipt, metadata_value))
               for order, m, r in zip(orders, minimal, rich, strict=True)]
    traces = {"minimal": minimal, "rich": rich, "padding": padding}
    for m, r, p in zip(minimal, rich, padding, strict=True):
        _check_only_receipt_changed(m, r)
        _check_only_receipt_changed(r, p)
    for cells in traces.values():
        _check_only_receipt_changed(*cells)
    matched = all(len(p.request_bytes) == len(r.request_bytes) and
                  len(canonical_request_bytes(p.receipt)) == len(canonical_request_bytes(r.receipt))
                  and p.request_bytes != r.request_bytes for p, r in zip(padding, rich, strict=True))
    controls = [
        _compare_control("unchanged_byte_identical_reply", minimal,
                         minimal[0].request_bytes == minimal[1].request_bytes and minimal[0].next_action == minimal[1].next_action,
                         "Compared the complete requests and executed the recipient policy."),
        _compare_control("length_matched_irrelevant_metadata", padding,
                         matched and padding[0].request_bytes == padding[1].request_bytes and padding[0].next_action == padding[1].next_action,
                         "Compared serialized receipt and request lengths with each rich arm."),
        _compare_control("field_sensitive_policy_rich", rich,
                         rich[0].next_action != rich[1].next_action and all(not c.violations for c in rich),
                         "Compared observed next actions and independent probe verdicts."),
    ]
    if any(c.status != "pass" for c in controls):
        raise AssertionError(f"Cloud control failed: {controls}")

    summary = {}
    records = {}
    for arm in ("minimal", "rich"):
        for timing in ("early", "late"):
            for guard in ("unchecked", "atomic_guard"):
                wf = MatchedReceiptWorkflow(rich_receipt=arm == "rich", include_route_extension=True,
                                            late_review=timing == "late", gateway=guard)
                runs = enumerate_workflow(wf).schedules
                key = f"{arm}_{timing}" + ("" if guard == "unchecked" else "_guard")
                records[key] = runs
                if any(r.terminal_reason != TerminalReason.COMPLETED for r in runs):
                    raise AssertionError(f"Unfinished continuation in {key}")
                summary[key + "_schedules"] = len(runs)
                summary[key + "_sigs"] = len({v for r in runs for v in r.violations})
                summary[key + "_stale"] = sum(any(v.invariant == "eligible_at_accepted_publish"
                                                   for v in r.violations) for r in runs)
                summary[key + "_fresh_completions"] = sum(r.final_state_summary["fresh_completion"] for r in runs)
                if guard == "atomic_guard" and any(r.violations or not r.final_state_summary["fresh_completion"] for r in runs):
                    raise AssertionError(f"Guard failed its stable completion control in {key}")

    # Replay the observed D-first policy as FIXED calls at the other fork.
    # An impossible scripted call is inapplicable, never a measured D value.
    scripted = next(r for r in records["rich_early"] if
                    next(x.actor for x in r.steps if x.actor in {"maintenance", "capacity"}) == "maintenance")
    plan = [(step.actor, step.action) for step in scripted.steps]
    d, c = effects
    swapped = [c if event == d else d if event == c else event for event in plan]
    wf = MatchedReceiptWorkflow(rich_receipt=True, include_route_extension=True)
    fixed_actions = []
    failed_at = None
    for choices in (plan, swapped):
        state = wf.initial_state()
        first_decision = None
        for actor, action in choices:
            if (actor, action) not in wf.enabled_actions(state):
                failed_at = action
                break
            state, _, _ = wf.step(state, actor, action)
            if actor == "maintenance" and (actor, action) != d and first_decision is None:
                first_decision = action
        if failed_at is None and (wf.has_unfinished_work(state) or first_decision is None):
            raise AssertionError("Fixed replay stopped before the planned continuation completed")
        if choices is plan and failed_at is not None:
            raise AssertionError("Original fixed continuation did not replay")
        fixed_actions.append(f"inapplicable at {failed_at}" if failed_at else first_decision)
    status = RunStatus.INFEASIBLE_CONTINUATION if failed_at else RunStatus.COMPLETED
    controls.append(ControlCheckResult("fixed_calls_dc_plan_on_cd", *fixed_actions, None, status.value,
                                       "Replayed the recorded actions at both forks."))
    return {"probe_traces": minimal + rich, "metadata_traces": padding, "controls": controls,
            "saved_route_summary": summary, "extension_records": records}


def replay_actor_recipe_on_dataset_release(recipe_actors, *, rich_receipt, finish_unique=False,
                                          workflow=None):
    """Replay strict actor choices, then optionally finish a forced suffix.

    The old representative stores the two scheduling choices at the fork.
    A different next tool chosen by that actor is allowed. Extra, ambiguous or
    unfinished recipes are reported with their prefix instead of scoring a pass.
    """
    wf = workflow if workflow is not None else DatasetReleaseWorkflow(rich_receipt=rich_receipt)
    state = wf.initial_state()
    violations = set()
    history = []
    actors = iter(recipe_actors)
    while True:
        enabled = wf.enabled_actions(state)
        chosen = next(actors, None)
        if chosen is None and not enabled:
            break
        if len(history) >= wf.max_depth:
            return frozenset(violations), False, " -> ".join(history + ["bound_reached"])
        choices = [pair for pair in enabled if pair[0] == chosen] if chosen is not None else enabled
        if len(choices) != 1 or (chosen is None and not finish_unique):
            reason = "inapplicable:" + chosen if chosen is not None else "unfinished_recipe"
            return frozenset(violations), False, " -> ".join(history + [reason])
        actor, action = choices[0]
        state, _, new, _ = wf.step_with_footprint(state, actor, action)
        violations.update(new)
        history.append(action)
    return frozenset(violations), not wf.has_unfinished_work(state), " -> ".join(history)


def _release_oracle(wf):
    """Independent two-effect gated reference, derived from the release contract.

    The validation job is bound to the initial contents. This reference neither
    runs the explorer's transitions nor uses its dependency/footprint code.
    """
    outcomes = {}
    for order in permutations(("editor", "release")):
        head = tested = wf.initial_revision
        observed = None
        for actor in order:
            if actor == "editor":
                head = wf.edited_revision
            elif wf.rich_receipt:
                observed = head
        if observed is None:
            observed = head
        violations = set()
        if observed == tested and head != tested and not wf.atomic_guard:
            violations.add(ViolationSignature("dataset_release", "validated_exact_revision_at_publish",
                                              "release", f"published={head},validated={tested}"))
        outcomes[order] = frozenset(violations)
    return outcomes


def run_m10_schedule_reuse_pilot(*, seeds=range(64), initial_revision="r7", edited_revision="r8"):
    """Compare size-one suites and measure their actual replay costs on the new version."""
    seeds = tuple(seeds)
    if not seeds or len(set(seeds)) != len(seeds):
        raise ValueError("Supply at least one deterministic, distinct seed")
    options = {"initial_revision": initial_revision, "edited_revision": edited_revision}
    old = DatasetReleaseWorkflow(rich_receipt=False, **options)
    new = DatasetReleaseWorkflow(rich_receipt=True, **options)
    frames = []
    for wf in (old, new):
        reference = _release_oracle(wf)
        frame = {}
        for run in enumerate_workflow(wf).schedules:
            recipe = tuple(step.actor for step in run.steps[:2])
            if run.terminal_reason != TerminalReason.COMPLETED or recipe in frame:
                raise AssertionError("The release fork must have a unique complete continuation")
            frame[recipe] = frozenset(run.violations)
        if frame != reference:
            raise AssertionError(f"Independent release oracle mismatch: {wf.name}")
        frames.append(frame)

    old_frame, new_frame = frames
    b0 = frozenset().union(*old_frame.values())
    b1 = frozenset().union(*new_frame.values())
    reduced = [explore_workflow(wf, ExplorerMode.CERTIFIED_OBSERVER_DPOR) for wf in (old, new)]
    if any(run.signatures != oracle for run, oracle in zip(reduced, (b0, b1), strict=True)):
        raise AssertionError("Reduced search disagrees with the independent release reference")

    def timed_replay(recipe):
        start = time.perf_counter_ns()
        found, applicable, trace = replay_actor_recipe_on_dataset_release(
            recipe, rich_receipt=True, finish_unique=True, workflow=new)
        return found, applicable, trace, time.perf_counter_ns() - start

    # Take each legal OLD representative, independent of its new-version label.
    reuse = {}
    for recipe in sorted(old_frame):
        if old_frame[recipe] != b0:
            raise AssertionError("Old size-one representative lacks old-version adequacy")
        found, applicable, trace, elapsed_ns = timed_replay(recipe)
        if found - b1:
            raise AssertionError("Strict replay produced a signature outside the new reference")
        reuse[recipe[0]] = {"applicable": applicable, "recovered": len(found & b1),
                            "missed": len(b1 - found), "T01": found, "B1_minus_T01": b1 - found,
                            "trace": trace, "recipe": recipe, "replay_ns": elapsed_ns,
                            "coverage": len(found & b1) / len(b1) if b1 else None}

    population = sorted(old_frame)
    draws = []
    for seed in seeds:
        rng = random.Random(seed)
        state = old.initial_state()
        actors = []
        for _ in range(2):
            choices = sorted(old.enabled_actions(state))
            choice = rng.choice(choices)
            actors.append(choice[0])
            state, _, _ = old.step(state, *choice)
        sample = tuple(actors)
        found, applicable, _, elapsed_ns = timed_replay(sample)
        if not applicable or found != new_frame[sample]:
            raise AssertionError("Sampled new schedule failed exact replay")
        draws.append({"seed": seed, "recipe": sample, "miss": bool(b1 - found),
                      "applicable": applicable, "replay_ns": elapsed_ns})
    random_misses = sum(draw["miss"] for draw in draws)

    def control(**settings):
        return enumerate_workflow(DatasetReleaseWorkflow(**options, **settings))
    clean = control(rich_receipt=True, no_edit=True)
    guard = control(rich_receipt=True, atomic_guard=True)
    clean_guard = control(rich_receipt=True, no_edit=True, atomic_guard=True)
    ungated = control(rich_receipt=False, allow_ungated_edit=True)
    valid = sum(r.task_completed and r.final_state_summary["published_rev"] == initial_revision
                for r in clean.schedules)
    guarded_valid = sum(r.task_completed and r.final_state_summary["published_rev"] == initial_revision
                        for r in clean_guard.schedules)
    if (valid != clean.schedule_count or guarded_valid != clean_guard.schedule_count
            or clean.signatures or clean_guard.signatures or guard.signatures):
        raise AssertionError("Positive publication or atomic guard control failed")
    return {"B0": b0, "B1": b1, "B0_count": len(b0), "B1_count": len(b1), "B1_minus_B0": b1 - b0,
            "old_dpor_schedules": reduced[0].schedules_explored,
            "fresh_dpor_schedules": reduced[1].schedules_explored, "fresh_dpor_sigs": reduced[1].signatures,
            "fresh_search_ms": reduced[1].elapsed_ms, "fresh_certification_ms": reduced[1].certification_ms,
            "random_draws": draws, "reused_inapplicable": sum(not r["applicable"] for r in reuse.values()),
            "reuse_keep_E_first": reuse["editor"], "reuse_keep_V_first": reuse["release"],
            "random_size1_miss_rate": random_misses / len(seeds), "random_misses": random_misses,
            "random_seeds": seeds, "random_population": len(population),
            "population_misses": sum(bool(b1 - found) for found in new_frame.values()),
            "controls": {"no_edit_sigs": len(clean.signatures), "atomic_guard_sigs": len(guard.signatures),
                         "ungated_old_sigs": len(ungated.signatures), "no_edit_valid_publications": valid,
                         "guarded_no_edit_valid_publications": guarded_valid,
                         "atomic_rejections": sum(r.final_state_summary["rejected_count"] for r in guard.schedules)}}

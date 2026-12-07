"""Checkpoint adapter for the atomic M05 incident model.

M06 supplies the transition oracle. M07 adds recipient-specific requests,
transport, deterministic inputs and a sticky monitor for restore testing.
"""
from __future__ import annotations

import copy
from dataclasses import replace

from exhaustive_ref.incident import ReceiptProbeWorkflow

from .runtime import PilotRuntime
from .snapshot import canonical_request_bytes


class IncidentReplayRuntime(PilotRuntime):
    def __init__(self, *, include_route_extension=True, paired=True, late_review=False,
                 gateway="unchecked", admission=False, clean=False, **runtime_options):
        super().__init__(**runtime_options)
        self._fixture_options = dict(include_route_extension=include_route_extension, paired=paired,
                                     late_review=late_review, gateway=gateway, admission=admission, clean=clean)
        self._case = self._make_case()
        self._state = self._case.initial_state()
        self._active_route = list(self._state.active_route)
        self._schema_version = "incident-receipt/optional-count-v1"
        self._tool_version = "incident/m05"
        self._private_memory = {actor: {} for actor in self._control_points}
        self._sync_control_points()

    def _make_case(self):
        return ReceiptProbeWorkflow(rich_receipt=self.rich_receipt, max_depth=self.max_steps,
                                    **self._fixture_options)

    def _available_actions(self):
        return self._case.enabled_actions(self._state)

    def _sync_control_points(self):
        # A caller sees its local program position and received bytes. The
        # recipient learns of a queued review only at gateway delivery.
        phase = self._state.maintenance
        if phase in {"read_capacity", "request_review", "finish"}:
            phase = "choose_after_receipt"
        self._control_points.update(maintenance=phase, capacity=self._state.capacity,
                                    traffic=self._state.traffic,
                                    gateway="admission_done" if self._state.q_done else "ready")

    def snapshot(self, faulty=None):
        snap = super().snapshot(faulty)
        return replace(snap, workflow_state=(self._state, tuple(sorted(self._fixture_options.items()))))

    @classmethod
    def restore(cls, snap, **options):
        rt = super().restore(snap, **options)
        rt._state, frozen_options = snap.workflow_state
        rt._fixture_options = dict(frozen_options)
        rt._case = rt._make_case()
        return rt

    def step(self, actor, action):
        self._begin_step(actor, action)
        state, reply, failures = self._case.step(self._state, actor, action)
        self._state = state
        self._eligible = list(state.eligible)
        self._active_route = list(state.active_route)
        self._elig_gen, self._route_ver = state.generation, state.route_version
        self._sync_control_points()
        self._private_memory[actor]["last_action"] = action
        self._private_memory[actor]["last_reply"] = copy.deepcopy(reply)
        self._delivered_history[actor].append(copy.deepcopy(reply))
        if action == "request_review":
            self._pending_effects.append(("review1", {"recipient": "traffic"}))
        elif action == "G_deliver_review":
            self._pending_effects.remove(("review1", {"recipient": "traffic"}))
            self.enqueue_inbox("traffic", reply)
            self._delivered_history["traffic"].append(copy.deepcopy(reply))
        elif actor == "traffic" and state.review == "handled":
            self._ordered_inboxes["traffic"].clear()
        for failure in failures:
            signature = (failure.invariant, failure.role, failure.detail)
            if signature not in self._violations:
                self._violations.append(signature)
        self._terminated = not self._case.has_unfinished_work(state)
        return canonical_request_bytes(reply).decode("utf-8")

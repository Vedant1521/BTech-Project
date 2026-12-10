"""Footprint-free exact stateful oracle and reachable-state dependency inference."""
from __future__ import annotations

from itertools import combinations
import time
from collections import deque
from typing import Any

from exhaustive_ref.engine import ViolationSignature

from .models import EventFootprint


def _step_any(
    wf: Any, state: Any, actor: str, action: str
) -> tuple[Any, Any, tuple[ViolationSignature, ...]]:
    """Execute one step on either a FiniteWorkflow or MatchedWorkflow."""
    if hasattr(wf, "step_with_footprint"):
        nxt, obs, viols, _fp = wf.step_with_footprint(state, actor, action)
        return nxt, obs, viols
    return wf.step(state, actor, action)


def reachable_signatures(
    wf: Any, depth_limit: int | None = None
) -> tuple[frozenset[ViolationSignature], int, int, float]:
    """Compute exact bounded violation signatures via BFS over (state, depth).

    Costs O(#distinct (state, depth)) transitions rather than O(#schedules),
    without requiring read/write footprints or independence rules.
    Returns (signatures, distinct_state_depth_pairs, transitions_executed, elapsed_ms).
    """
    bound = wf.max_depth if depth_limit is None else depth_limit
    t0 = time.perf_counter()
    init = (wf.initial_state(), 0)
    seen: set[tuple[Any, int]] = {init}
    q: deque[tuple[Any, int]] = deque([init])
    sigs: set[ViolationSignature] = set()
    steps = 0

    while q:
        state, depth = q.popleft()
        if depth >= bound:
            continue
        for actor, action in wf.enabled_actions(state):
            nxt, _obs, viols = _step_any(wf, state, actor, action)
            steps += 1
            sigs.update(viols)
            key = (nxt, depth + 1)
            if key not in seen:
                seen.add(key)
                q.append(key)

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return frozenset(sigs), len(seen), steps, elapsed_ms


class InferredFootprintWorkflow:
    """Encode semantic dependencies observed over the bounded reachable domain.

    One conflict token per dependent pair. Both orders must retain the same
    action-local replies and violations, joint state, and enabledness.
    """
    def __init__(self, wf: Any) -> None:
        self.wf = wf
        self.name = wf.name
        self.max_depth = wf.max_depth
        self._opaque = set()
        self._tokens: dict[tuple[str, str], set[str]] = {}
        self._actor_alternatives: set[tuple[str, str]] = set()
        self.complete_horizon = True
        self._collect()
        self._footprints = {}
        for label, names in self._tokens.items():
            tokens = frozenset(names)
            self._footprints[label] = EventFootprint(tokens, tokens, tokens, tokens, tokens, "reachable")
        empty = frozenset()
        self._independent = EventFootprint(empty, empty, empty, empty, empty, "reachable")

    def _conflict(self, a: tuple[str, str], b: tuple[str, str]) -> None:
        if a[0] != b[0]:
            token = repr(tuple(sorted((a, b))))
            self._tokens.setdefault(a, set()).add(token)
            self._tokens.setdefault(b, set()).add(token)

    def _collect(self) -> None:
        initial = self.wf.initial_state()
        queue = deque([(initial, 0)])
        distances = {initial: 0}
        transitions = {}

        def semantic_edge(state, action):
            if not hasattr(self.wf, "step_with_footprint"):
                return self.wf.step(state, *action)
            nxt, obs, violations, fp = self.wf.step_with_footprint(state, *action)
            if not fp.instrumented:
                self._opaque.add(action)
            deliveries = fp.deliveries if fp.deliveries is not None else ((fp.recipient or action[0], obs),)
            return nxt, deliveries, violations

        def successors(state):
            if state not in transitions:
                transitions[state] = {a: semantic_edge(state,a) for a in self.wf.enabled_actions(state)}
            return transitions[state]

        while queue:
            state, depth = queue.popleft()
            if depth >= self.max_depth:
                if self.wf.enabled_actions(state):
                    self.complete_horizon = False
                continue
            edges = successors(state)
            enabled = edges.keys()
            for a, (nxt, _, _) in edges.items():
                for changed in enabled ^ set(self.wf.enabled_actions(nxt)):
                    self._conflict(a, changed)
                if nxt not in distances:
                    distances[nxt] = depth + 1
                    queue.append((nxt, depth + 1))
                elif distances[nxt] != depth + 1:
                    # No path-length guarantee for cyclic or unlayered domains.
                    self.complete_horizon = False
            for a, b in combinations(sorted(enabled), 2):
                if a[0] == b[0]:
                    self._actor_alternatives.update((a, b))
                    continue
                sa, oa, va = edges[a]
                sb, ob, vb = edges[b]
                if b not in self.wf.enabled_actions(sa) or a not in self.wf.enabled_actions(sb):
                    continue  # Disabling already recorded above.
                if depth + 1 >= self.max_depth:
                    self._conflict(a, b)
                    continue
                sab, ob2, vb2 = successors(sa)[b]
                sba, oa2, va2 = successors(sb)[a]
                before = set(enabled) - {a,b}
                after_a = set(self.wf.enabled_actions(sa)) - {a,b}
                after_b = set(self.wf.enabled_actions(sb)) - {a,b}
                after_both = set(self.wf.enabled_actions(sab)) - {a,b}
                if ((after_a - before) - after_both or (after_b - before) - after_both
                        or before - after_a != after_b - after_both
                        or before - after_b != after_a - after_both):
                    self._conflict(a, b)
                if tuple(va)+tuple(vb2) != tuple(vb)+tuple(va2):
                    self._conflict(a,b)
                if hasattr(self.wf, "step_with_footprint"):
                    from .certification import _merge_recipient_obs
                    if _merge_recipient_obs(oa,ob2) != _merge_recipient_obs(ob,oa2):
                        self._conflict(a,b)
                if (sab, oa, ob, va, vb) != (sba, oa2, ob2, va2, vb2):
                    self._conflict(a, b)

    def has_actor_alternative(self, choice: tuple[str, str]) -> bool:
        return choice in self._actor_alternatives

    def globally_independent(self, choice: tuple[str, str]) -> bool:
        """A forced actor step that commutes with other actors across the domain."""
        return not self._opaque and choice not in self._tokens and not self.has_actor_alternative(choice)

    def initial_state(self) -> Any:
        return self.wf.initial_state()

    def enabled_actions(self, state: Any) -> list[tuple[str, str]]:
        return list(self.wf.enabled_actions(state))

    def has_unfinished_work(self, state: Any) -> bool:
        return self.wf.has_unfinished_work(state)

    def summarize(self, state: Any) -> dict[str, Any]:
        return self.wf.summarize(state)

    def step_with_footprint(self, state: Any, actor: str, action: str):
        from dataclasses import replace
        fp = self._footprints.get((actor,action), self._independent)
        if hasattr(self.wf, "step_with_footprint"):
            nxt, obs, violations, actual = self.wf.step_with_footprint(state,actor,action)
            fp = replace(fp, instrumented=actual.instrumented, deliveries=actual.deliveries, recipient=actual.recipient)
        else:
            nxt, obs, violations = self.wf.step(state,actor,action)
        return nxt, obs, violations, fp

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
        self._tokens: dict[tuple[str, str], set[str]] = {}
        self._collect()

    def _conflict(self, a: tuple[str, str], b: tuple[str, str]) -> None:
        if a[0] != b[0]:
            token = repr(tuple(sorted((a, b))))
            self._tokens.setdefault(a, set()).add(token)
            self._tokens.setdefault(b, set()).add(token)

    def _collect(self) -> None:
        initial = self.wf.initial_state()
        queue = deque([(initial, 0)])
        seen = {initial}
        while queue:
            state, depth = queue.popleft()
            if depth >= self.max_depth:
                continue
            enabled = set(self.wf.enabled_actions(state))
            successors = {a: _step_any(self.wf, state, *a) for a in enabled}
            for a, (nxt, _, _) in successors.items():
                for changed in enabled ^ set(self.wf.enabled_actions(nxt)):
                    self._conflict(a, changed)
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append((nxt, depth + 1))
            for a, b in combinations(sorted(enabled), 2):
                if a[0] == b[0]:
                    continue
                sa, oa, va = successors[a]
                sb, ob, vb = successors[b]
                if b not in self.wf.enabled_actions(sa) or a not in self.wf.enabled_actions(sb):
                    continue  # Disabling already recorded above.
                if depth + 1 >= self.max_depth:
                    self._conflict(a, b)
                    continue
                sab, ob2, vb2 = _step_any(self.wf, sa, *b)
                sba, oa2, va2 = _step_any(self.wf, sb, *a)
                if (sab, oa, ob, va, vb) != (sba, oa2, ob2, va2, vb2):
                    self._conflict(a, b)

    def initial_state(self) -> Any:
        return self.wf.initial_state()

    def enabled_actions(self, state: Any) -> list[tuple[str, str]]:
        return list(self.wf.enabled_actions(state))

    def has_unfinished_work(self, state: Any) -> bool:
        return self.wf.has_unfinished_work(state)

    def summarize(self, state: Any) -> dict[str, Any]:
        return self.wf.summarize(state)

    def step_with_footprint(self, state: Any, actor: str, action: str):
        nxt, obs, violations = _step_any(self.wf, state, actor, action)
        tokens = frozenset(self._tokens.get((actor, action), ()))
        return nxt, obs, violations, EventFootprint(tokens, tokens, tokens, tokens, tokens, "reachable")

"""Footprint-free exact stateful oracle and perturbation-inferred footprints."""
from __future__ import annotations

import dataclasses as dc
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


def leaves(obj: Any, prefix: tuple[Any, ...] = ()) -> Any:
    """Yield (path_tuple, leaf_value) pairs across dataclasses and small flag/int tuples."""
    if dc.is_dataclass(obj) and not isinstance(obj, type):
        for f in dc.fields(obj):
            yield from leaves(getattr(obj, f.name), prefix + (f.name,))
    elif (
        isinstance(obj, tuple)
        and 0 < len(obj) <= 8
        and all(isinstance(x, (bool, int)) for x in obj)
    ):
        for idx, val in enumerate(obj):
            yield prefix + (idx,), val
    else:
        yield prefix, obj


def with_leaf(obj: Any, path: tuple[Any, ...], value: Any) -> Any:
    """Return a copy of `obj` with leaf at `path` replaced by `value`."""
    if not path:
        return value
    head, rest = path[0], path[1:]
    if dc.is_dataclass(obj):
        return dc.replace(obj, **{head: with_leaf(getattr(obj, head), rest, value)})
    items = list(obj)
    items[head] = with_leaf(items[head], rest, value)
    return tuple(items)


class InferredFootprintWorkflow:
    """Wrap any FiniteWorkflow and infer read/write footprints by perturbing step().

    Samples alternative leaf values observed across reachable states and checks
    whether changing a leaf alters enabledness, returned observation, violations,
    or other next-state leaves. Sound only relative to sampled reachable alternatives,
    so outputs should always be audited against `reachable_signatures`.
    """

    def __init__(self, wf: Any, max_alts: int = 6) -> None:
        self.wf = wf
        self.name = wf.name
        self.max_depth = wf.max_depth
        self.max_alts = max_alts
        self.alts: dict[tuple[Any, ...], list[Any]] = {}
        self._cache: dict[tuple[Any, str, str], tuple[Any, Any, tuple[ViolationSignature, ...], EventFootprint]] = {}
        self._collect()

    def _collect(self) -> None:
        init = self.wf.initial_state()
        seen_states: set[Any] = {init}
        q: deque[tuple[Any, int]] = deque([(init, 0)])
        while q:
            state, depth = q.popleft()
            for path, val in leaves(state):
                bucket = self.alts.setdefault(path, [])
                if val not in bucket and len(bucket) < self.max_alts:
                    bucket.append(val)
            if depth >= self.max_depth:
                continue
            for actor, action in self.wf.enabled_actions(state):
                nxt, _obs, _viols = _step_any(self.wf, state, actor, action)
                if nxt not in seen_states:
                    seen_states.add(nxt)
                    q.append((nxt, depth + 1))

    def initial_state(self) -> Any:
        return self.wf.initial_state()

    def enabled_actions(self, state: Any) -> list[tuple[str, str]]:
        return list(self.wf.enabled_actions(state))

    def has_unfinished_work(self, state: Any) -> bool:
        return bool(self.wf.has_unfinished_work(state))

    def summarize(self, state: Any) -> dict[str, Any]:
        return dict(self.wf.summarize(state))

    def footprint(
        self, state: Any, actor: str, action: str
    ) -> tuple[Any, Any, tuple[ViolationSignature, ...], EventFootprint]:
        key = (state, actor, action)
        cached = self._cache.get(key)
        if cached is not None:
            return cached

        nxt, obs, viols = _step_any(self.wf, state, actor, action)
        ln = dict(leaves(nxt))
        ls = dict(leaves(state))
        write_paths = {p for p in ls if ln.get(p) != ls[p]}
        writes = {".".join(map(str, p)) for p in write_paths}
        reads: set[str] = set()

        for p, cur in ls.items():
            for alt in self.alts.get(p, ()):
                if alt == cur:
                    continue
                s2 = with_leaf(state, p, alt)
                name = ".".join(map(str, p))
                if (actor, action) not in self.wf.enabled_actions(s2):
                    reads.add(name)
                    break
                try:
                    n2, o2, v2 = _step_any(self.wf, s2, actor, action)
                except Exception:
                    reads.add(name)
                    break
                if o2 != obs or v2 != viols:
                    reads.add(name)
                    break
                l2 = dict(leaves(n2))
                if set(l2.keys()) != set(ln.keys()) or (
                    p not in write_paths and l2.get(p) != alt
                ) or any(l2.get(q) != ln.get(q) for q in ln if q != p):
                    reads.add(name)
                    break

        w_set = frozenset(writes)
        r_set = frozenset(reads)
        fp = EventFootprint(
            coarse_reads=r_set,
            coarse_writes=w_set,
            field_reads=r_set,
            field_writes=w_set,
            lossy_final_writes=w_set,
            certified_pair_tag=f"inf:{actor}:{action}",
        )
        res = (nxt, obs, viols, fp)
        self._cache[key] = res
        return res

    def step_with_footprint(
        self, state: Any, actor: str, action: str
    ) -> tuple[Any, Any, tuple[ViolationSignature, ...], EventFootprint]:
        return self.footprint(state, actor, action)

I read the whole codebase. The results look weak on real systems because the correctness-critical parts are hand-authored, so the experiments mostly confirm what the author wrote in. Below are the problems, then the first two fixes, which I built and ran.

What is hardcoded
Footprints are declared by hand. Every step_with_footprint writes out coarse_reads, field_reads and so on by hand. A wrong declaration silently makes DPOR unsound. H3a shows it already: the declared footprints are more conservative than they need to be, as the inferred ones below show.
Certification is disconnected from the workflow. certify_swap runs on separate toy Domain classes with two or three states. Those results reach the explorer through string tags in _CERTIFIED_COMMUTING_TAGS. Nothing checks that the real transition function behaves like the toy.
Agent policies are written as if statements. For example, M_decide_fleet contains if len(healthy) < 3. So D(rich) − D(minimal) = +1 in every family follows from the code, and test_m13 asserts it. This is circular.
The M17 live runs are not really live.
The system prompts say "if healthy_count < 3 call validation", and the observation is hand-built to contain that number. That measures instruction-following, not agent behaviour under reordering.
decision_lookup dicts are enumerated by hand, including .replace("+m0+cfg", "+cfg+m0") hacks. An unlisted state raises KeyError.
Each family uses one fork, [0] of two repeats.
A Gemini HTTP 429 is counted as a decision, so H3a minimal shows d_minimal=1 from a quota error.
The report says gemini-2.5-flash, but the responses came from a different model version.
Signatures embed path-specific values. The H3b detail strings contain SHAs, so one root defect shows up as four signatures.
Nothing touches a real system. Every "adapted" case is a Python re-implementation of the target.
Fixes built and tested

I wrote derived.py and run_derived.py and ran them on all 20 M13 cases against your independent enumerate_workflow.

Fix 1: a footprint-free exact oracle (reachable_signatures). The bounded bug set equals the violations emitted by any reachable transition, so a BFS over (state, depth) computes it exactly. It matched ground truth on 20 of 20 cases. Examples:

independent_batch_k4_s2_faulty0 has 2520 schedules and 81 states, solved in about 1 ms.
qutebrowser:w3 has 24 schedules and 89 states.

This changes the story:

Schedule count is a poor cost metric.
It is a baseline protocol.md doesn't have, and a reviewer will ask for it.
DPOR only matters where states can't be hashed, which is true of real systems.

Fix 2: footprints inferred from the real step() (InferredFootprintWorkflow). It perturbs each state leaf with values seen in reachable states and checks whether the output, the next state or enabledness changes. That gives the read and write sets, with no declarations. Signatures matched truth on 20 of 20 cases. On H3a it explored 2 to 6 schedules where the hand-written footprints needed 6 to 9, because the hand-written reads were over-declared. Caveat: this is only sound for the alternative values it sampled, so keep it audited against Fix 1.

Next steps, in priority order
Lazy decision bank for M17. Key by canonical request bytes, as DecisionBank already does. On a miss, call the agent and cache the result. Retry or exclude API errors instead of counting them. Use real prompts, with no rule baked into the system prompt, and many forks per family with at least 5 repeats.
Stateless DPOR on real systems. Interpose a proxy or MCP gateway so each tool call is a scheduling point. Re-execute prefixes from a snapshot (git worktree, SQLite copy, container commit). Derive footprints from traces: git touched files, Kubernetes verb and resource key, SQL read and write sets.
Check certificates on the workflow's own reachable states. Replace the hand-listed all_states() with states collected by exploring the actual workflow.
Normalize signatures by role, not by value. For example, approved != tested, not the specific SHAs.
Drop the circular tests. Assert soundness against the oracle on randomly generated workflows. Don't assert that the paper's hypothesis holds.

### derived.py
"""Footprint-free oracle + footprints inferred from the real step() code."""
from __future__ import annotations
import dataclasses as dc
import time
from collections import deque
from typing import Any
from .models import EventFootprint

# ---------- 1. Stateful exact oracle (no footprints, no independence) ----------
def reachable_signatures(wf, depth_limit=None):
    """Bounded bug set = union of violations emitted by any reachable transition.
    Every transition lies on some complete path, so this equals exhaustive-enumeration
    signatures, but costs O(#distinct (state, depth)) not O(#schedules)."""
    bound = wf.max_depth if depth_limit is None else depth_limit
    t0 = time.perf_counter()
    seen = {(wf.initial_state(), 0)}
    q = deque(seen); sigs = set(); steps = 0
    while q:
        s, d = q.popleft()
        if d >= bound: continue
        for actor, act in wf.enabled_actions(s):
            nxt, _o, v, *_ = _step(wf, s, actor, act); steps += 1
            sigs.update(v)
            k = (nxt, d + 1)
            if k not in seen: seen.add(k); q.append(k)
    return frozenset(sigs), len(seen), steps, (time.perf_counter() - t0) * 1e3

def _step(wf, s, a, ac):
    if hasattr(wf, "step_with_footprint"): return wf.step_with_footprint(s, a, ac)
    n, o, v = wf.step(s, a, ac); return n, o, v

# ---------- 2. Footprint inference by perturbation ----------
def leaves(o, p=()):
    if dc.is_dataclass(o) and not isinstance(o, type):
        for f in dc.fields(o): yield from leaves(getattr(o, f.name), p + (f.name,))
    elif isinstance(o, tuple) and 0 < len(o) <= 8 and all(isinstance(x, (bool, int)) for x in o):
        for i, x in enumerate(o): yield p + (i,), x
    else: yield p, o

def with_leaf(o, p, v):
    if not p: return v
    h, r = p[0], p[1:]
    if dc.is_dataclass(o): return dc.replace(o, **{h: with_leaf(getattr(o, h), r, v)})
    l = list(o); l[h] = with_leaf(l[h], r, v); return tuple(l)

class InferredFootprintWorkflow:
    """Wraps any workflow; footprints come from perturbing the real transition
    function, not from hand-written read/write sets."""
    def __init__(self, wf, max_alts=6):
        self.wf, self.name, self.max_depth, self.max_alts = wf, wf.name, wf.max_depth, max_alts
        self.alts: dict[tuple, list] = {}; self._cache = {}
        self._collect()
    def _collect(self):
        seen = {self.wf.initial_state()}; q = deque(seen)
        while q:
            s = q.popleft()
            for p, v in leaves(s):
                l = self.alts.setdefault(p, [])
                if v not in l and len(l) < self.max_alts: l.append(v)
            for a, ac in self.wf.enabled_actions(s):
                n = _step(self.wf, s, a, ac)[0]
                if n not in seen: seen.add(n); q.append(n)
    def initial_state(self): return self.wf.initial_state()
    def enabled_actions(self, s): return self.wf.enabled_actions(s)
    def has_unfinished_work(self, s): return self.wf.has_unfinished_work(s)
    def summarize(self, s): return self.wf.summarize(s)
    def footprint(self, s, actor, ac):
        key = (s, actor, ac)
        if key in self._cache: return self._cache[key]
        n, o, v, *_ = _step(self.wf, s, actor, ac)
        ln = dict(leaves(n)); ls = dict(leaves(s))
        writes = {".".join(map(str, p)) for p in ls if ln.get(p) != ls[p]}
        reads = set()
        for p, cur in ls.items():
            for alt in self.alts.get(p, ()):
                if alt == cur: continue
                s2 = with_leaf(s, p, alt)
                name = ".".join(map(str, p))
                if (actor, ac) not in self.wf.enabled_actions(s2): reads.add(name); break
                try: n2, o2, v2, *_ = _step(self.wf, s2, actor, ac)
                except Exception: reads.add(name); break
                if o2 != o or v2 != v: reads.add(name); break
                l2 = dict(leaves(n2))
                if any(l2.get(q) != ln.get(q) for q in ln if q != p): reads.add(name); break
        fs = lambda x: frozenset(x)
        fp = EventFootprint(fs(reads), fs(writes), fs(reads), fs(writes), fs(writes), f"inf:{actor}:{ac}")
        self._cache[key] = (n, o, v, fp); return self._cache[key]
    def step_with_footprint(self, s, actor, ac): return self.footprint(s, actor, ac)

### run_derived.py
import sys; sys.path.insert(0,'.')
from dpor_explorer.heldout_runner import _build_m13_case_catalog
from dpor_explorer.explorer import explore_workflow, ExplorerMode as M
from dpor_explorer.derived import reachable_signatures, InferredFootprintWorkflow
from exhaustive_ref.engine import enumerate_workflow
print(f"{'case':44}{'exh_sch':>8}{'oracle_st':>10}{'oracle_ms':>10}{'hand_fld':>9}{'infer_fld':>10}{'sig=?':>7}{'inf_sound':>10}")
for fam, ref, matched in _build_m13_case_catalog():
    truth = enumerate_workflow(ref).signatures
    sigs, nst, nstep, ms = reachable_signatures(matched)
    hand = explore_workflow(matched, M.FIELD_RW_DPOR)
    inf_wf = InferredFootprintWorkflow(matched)
    inf = explore_workflow(inf_wf, M.FIELD_RW_DPOR)
    exh = enumerate_workflow(ref).schedule_count
    print(f"{matched.name:44}{exh:8}{nst:10}{ms:10.2f}{hand.schedules_explored:9}{inf.schedules_explored:10}{str(sigs==truth):>7}{str(inf.signatures==truth):>10}")
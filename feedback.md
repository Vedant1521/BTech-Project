> Problems I found
Inferred footprints can be unsound. I ran your random-workflow test over 1500 seeds against my version of derived.py. 8 workflows lost bugs, including seed 50, which is inside your 60-seed range. The cause is conjunctive guards (A and B), where changing either one alone changes nothing. A second check that perturbs two leaves at once fixes some failures but kills most of the reduction, and 4 failures remain. Don't claim soundness from 60 seeds.
The decision rule is still hardcoded in the real backends. review_merge in git_backend.py and the request_validation branch in k8s_http_backend.py contain the if that decides what the "agent" does. The backends are real, but the agent policy is scripted, so this is the same circularity as before. Tools should only execute effects, and an LLM should make the decision.
The forks are renamed copies. fork_django_orm_patch and fork_qutebrowser_ui_prefs look like template variants. Your protocol says renamed variants count as one family, so each family has n=1 independent unit, not 3.
The 25 cross-order pairs per fork are not independent. They come from 5×5 samples. The statistics need to treat the fork or family as the unit, for example with a permutation test or a clustered bootstrap.
A silent model alias. gemini-2.5-flash resolved to gemini-3.5-flash-lite. You now record that, but runs should fail unless the resolved model is the one you pinned.

> What we can do next
Replace the hardcoded policy with an LLM-driven agent program. Build a RealAgentProgram whose next_request asks the LLM, keyed through the lazy bank by actor and response history. This puts real backends, real agents and stateless DPOR into one pipeline, and the bank keeps prefix replays deterministic. This is the most valuable step.
Make footprint inference safe. Find unsound cases with random-workflow tests over thousands of seeds. Add a mutation control: break the inference on purpose and confirm the test catches it. Infer reads from pairs of reachable states instead of arbitrary leaf combinations. Audit every run against the BFS oracle where states are hashable.
Redo the statistics at the right level. Do a permutation test or clustered bootstrap with the fork as the unit. Report the repeat-noise floor next to each effect, and report how precisely each family's effect can be estimated.
Add truly independent forks. Use different repos, services and receipt designs, not renamed copies.
Normalize signatures by role everywhere, including the SQLite and K8s backends.

> Verdict
I read your four unpasted files and ran your derived.py on 1,500 random workflows. The real problem is in the explorer, not the footprints, and there are two further sources of false results in the M17 setup.

1. The explorer's backtracking loses bugs, regardless of footprints

Your derived.py passes your 60-seed test but fails 4 of 1,500 seeds (493, 752, 1329, 1392). Each time the exhaustive search finds a bug that DPOR misses, so DPOR is unsound on those workflows. Your 60-seed test can't see this, because the failure rate is about 0.3%.

I then isolated the cause with three experiments:

Exact independence still fails. I replaced the inferred footprints with the exact independence relation, including enabling and disabling effects. The same 4 workflows still lose bugs.
Sleep sets alone are sound. Under the same relation, a plain sleep-set search (no DPOR backtracking) recovers every bug on all 4 seeds.
Taking each footprint as the union over all reachable states changes nothing, and removing the sleep-set shortcut in the race check doesn't either.

So the Source-DPOR backtracking in explorer.py is incomplete. I haven't found the exact line. dpor_explorer_bug_repro.py reproduces it, and soundness_stress.py is the 1,500-seed run.

What to do:

Make sleep-sets-only the default sound mode. Keep Source-DPOR as an experimental mode until it is fixed.
Check it against a reference. Compare against a known-good Source-DPOR (Nidhugg, or a direct port of Algorithm 1 from the paper) on a few thousand seeds.
Fail closed. Wherever states are hashable, compare every DPOR run to reachable_signatures and report any mismatch. On real systems, mark runs "unaudited".
2. False results in the M17 live setup
One sampled answer becomes the "policy". In the explorer workflows, LazyDecisionBank stores the first LLM response for each request and reuses it. The bugs found are for one random draw of a stochastic agent. Sample k responses per request and report how often a violation occurs, or whether any sampled action can cause one.
The bank key can collide across models. The key is only the request payload, with no provider, model, temperature, system-prompt hash or tool-schema hash. Your two bank files have identical key sets. They are separate files, so nothing collides today. If they are ever shared, a Groq answer would silently serve a Gemini run. Add all of those fields to the key and fail if the resolved model differs from the pinned one.
The prompt receipts are hand-built. For example ab_healthy and ba_healthy are typed into build_fleet_prompts per fork, not produced by running the tools. Generate them by executing both orders on the real backends in real_systems/ and serializing the actual tool results.
The decision rule still lives in backend code. review_merge in git_backend.py and the request_validation branch in k8s_http_backend.py contain the if that decides what the agent does. Make the tools effect-only and let the LLM decide.
The forks are renamed copies. Treat each family as one unit. Add forks from genuinely different repos and services.
The 5×5 pair statistics are not independent. Use a permutation test or a clustered bootstrap with the fork as the unit. Declare the endpoints before the runs, and correct for multiple comparisons across 4 families.
Positive: repeats do go through invoke_direct and bypass the bank, so they are independent calls. The system prompts no longer state the threshold rule.
3. Footprint inference

Your version of the inference is better than mine (4 failures against 8), but the unsound cases are still there until the explorer is fixed. Keep the mandatory audit against the oracle.

4. Statements to avoid in the paper
"DPOR preserves all bugs." Say it only for audited instances, and give the measured miss rate.
Any effect size from a single family or from model-dependent reuse (one model has a bug in the new version, the other has none).

My suggested order is: fix or bisect the explorer first, then the bank key and k-sampling, then the effect-only tools, then the statistics. Want me to start by finding the exact bug in the Source-DPOR backtracking, or by implementing the new bank key and k-sampling?


##### derived.py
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

##### run_derived.py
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

#### dpor_explorer_bug_repro.py
import sys; sys.path.insert(0,'../src')
import itertools
import test_randomized_dpor_soundness as T
from collections import deque
from dpor_explorer.derived import _step_any
from dpor_explorer.models import EventFootprint
from dpor_explorer.explorer import explore_workflow, ExplorerMode as M
from exhaustive_ref.engine import enumerate_workflow

class Sem:
    """Footprints encoding the EXACT semantic dependence relation (label-level, all reachable states)."""
    def __init__(s, wf):
        s.wf=wf; s.name=wf.name; s.max_depth=wf.max_depth
        init=wf.initial_state(); seen={init}; q=deque([init]); labels=set(); dep=set()
        while q:
            st=q.popleft(); en=wf.enabled_actions(st)
            labels.update(en)
            for (a1,x1),(a2,x2) in itertools.combinations(en,2):
                if a1==a2: continue
                n1,o1,v1=_step_any(wf,st,a1,x1); n2,o2,v2=_step_any(wf,st,a2,x2)
                ok = (a2,x2) in wf.enabled_actions(n1) and (a1,x1) in wf.enabled_actions(n2)
                if ok:
                    n12,o12,v12=_step_any(wf,n1,a2,x2); n21,o21,v21=_step_any(wf,n2,a1,x1)
                    ok = n12==n21 and o12==o2 and o21==o1 and v1==v1 and set(v1)|set(v12)==set(v2)|set(v21) and v12==v2 and v21==v1
                if not ok: dep.add(frozenset(((a1,x1),(a2,x2))))
            for a,x in en:
                n=_step_any(wf,st,a,x)[0]
                en_n=wf.enabled_actions(n)
                for (b,y) in en_n:
                    if b!=a and (b,y) not in en: dep.add(frozenset(((a,x),(b,y))))   # a enables b
                for (b,y) in en:
                    if b!=a and (b,y) not in en_n: dep.add(frozenset(((a,x),(b,y))))  # a disables b
                if n not in seen: seen.add(n); q.append(n)
        s.dep=dep; s.labels=labels
    def initial_state(s): return s.wf.initial_state()
    def enabled_actions(s,st): return s.wf.enabled_actions(st)
    def has_unfinished_work(s,st): return s.wf.has_unfinished_work(st)
    def summarize(s,st): return s.wf.summarize(st)
    def step_with_footprint(s,st,a,x):
        n,o,v=_step_any(s.wf,st,a,x)
        toks=frozenset(f"{sorted(p)}" for p in s.dep if (a,x) in p)
        fp=EventFootprint(toks,toks,toks,toks,toks,f"sem:{a}:{x}")
        return n,o,v,fp
for seed in (493,752,1329,1392):
    wf=T.RandomMultiAgentWorkflow(seed); ex=enumerate_workflow(wf)
    r=explore_workflow(Sem(wf),M.FIELD_RW_DPOR)
    print(seed,"exh sigs",len(ex.signatures),"dpor w/ exact semantic independence sigs",len(r.signatures),"sched",r.schedules_explored,"/",ex.schedule_count)

def sleep_only(sem):
    wf=sem.wf; sigs=set(); n=[0]
    def dfs(st,sleep,d,viols):
        en=wf.enabled_actions(st)
        if not en or d>=wf.max_depth:
            n[0]+=1; sigs.update(viols); return
        done=[]
        cand=[e for e in en if e not in sleep]
        if not cand: return
        for e in cand:
            nx,o,v=_step_any(wf,st,*e)
            ns={s for s in (set(sleep)|set(done)) if s[0]!=e[0] and frozenset((s,e)) not in sem.dep}
            dfs(nx,ns,d+1,viols|set(v)); done.append(e)
    dfs(wf.initial_state(),set(),0,set()); return sigs,n[0]
print("--- sleep-sets only with the same exact independence ---")
for seed in (493,752,1329,1392):
    wf=T.RandomMultiAgentWorkflow(seed); ex=enumerate_workflow(wf)
    sg,n=sleep_only(Sem(wf)); print(seed,"exh",len(ex.signatures),"sleep-only",len(sg),"sched",n,"/",ex.schedule_count)

##### soundness_stress.py
import sys; sys.path.insert(0,'../src')
import test_randomized_dpor_soundness as T
from dpor_explorer.derived import InferredFootprintWorkflow, UnionFootprintWorkflow, reachable_signatures
from dpor_explorer.explorer import explore_workflow, ExplorerMode as M
from exhaustive_ref.engine import enumerate_workflow
bad=[]; N=1500; bugs=0; red=0
for seed in range(N):
    wf=T.RandomMultiAgentWorkflow(seed)
    ex=enumerate_workflow(wf)
    if reachable_signatures(wf)[0]!=ex.signatures: bad.append(("oracle",seed))
    bugs+=bool(ex.signatures)
    r=explore_workflow(UnionFootprintWorkflow(wf),M.FIELD_RW_DPOR)
    red+= r.schedules_explored<ex.schedule_count
    if r.signatures!=ex.signatures: bad.append(("infer",seed,len(ex.signatures),len(r.signatures)))
print("seeds",N,"with_bugs",bugs,"with_reduction",red,"failures",len(bad)); print(bad[:15])
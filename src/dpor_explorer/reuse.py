"""Exact old-suite coverage envelope over adaptive local DPOR tie orders."""
from functools import lru_cache
from itertools import permutations
from .certification import LocalSwapDomain, certify_swap


def all_priority_outcomes(old, new):
    """Enumerate distinct (recovered set, classifications) without listing equivalent suites.

    Each old prefix can choose any sibling order independently. After a sibling
    has been searched it enters that prefix's sleep set. Combining child reports
    by union and addition is exact because siblings choose their tie orders freely.
    Memory is proportional to the distinct summaries encountered, which can be
    exponential. This routine targets finite development fixtures.
    """
    labels=("inapplicable_recipe","new_branch_exposure","harmless_decision_shift",
            "same_action_violation","unchanged_safe")
    empty=(frozenset(),(0,)*len(labels))
    @lru_cache(None)
    def edge(state,key):
        return old.step_with_footprint(state,*key)[0]
    @lru_cache(None)
    def approved(state,depth,a,b):
        return a[0]!=b[0] and depth>=2 and certify_swap(LocalSwapDomain(old,state,depth),a,b).certified
    @lru_cache(None)
    def visit(state,target,remaining,sleep,seen,shifted):
        actions=tuple(old.enabled_actions(state))
        if not actions or not remaining:
            applicable=(target is not None and (not new.enabled_actions(target) or old.max_depth-remaining>=new.max_depth))
            index=0 if not applicable else (1 if seen else 2) if shifted else (3 if seen else 4)
            counts=tuple(int(i==index) for i in range(len(labels)))
            return frozenset(((seen if applicable else frozenset(),counts),))
        awake=tuple(a for a in actions if a not in sleep)
        if not awake:
            return frozenset((empty,))
        summaries=set()
        for order in permutations(awake):
            local=set(sleep)
            accum={empty}
            for a in order:
                next_target=None
                new_seen=seen
                different=shifted
                if target is not None and old.max_depth-remaining<new.max_depth:
                    options=[k for k in new.enabled_actions(target) if k[0]==a[0]]
                    k=a if a in options else options[0] if len(options)==1 else None
                    if k is not None:
                        next_target,_,failures,_=new.step_with_footprint(target,*k)
                        new_seen=seen.union(failures)
                        different=shifted or k!=a
                child_sleep=frozenset(b for b in local if b in actions and approved(state,remaining,a,b))
                child=visit(edge(state,a),next_target,remaining-1,child_sleep,new_seen,different)
                accum={(left|right,tuple(x+y for x,y in zip(lc,rc,strict=True)))
                       for left,lc in accum for right,rc in child}
                local.add(a)
            summaries.update(accum)
        return frozenset(summaries)
    return labels,visit(old.initial_state(),new.initial_state(),old.max_depth,frozenset(),frozenset(),False)

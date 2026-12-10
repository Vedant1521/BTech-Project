"""Seeded bounded coverage check with delayed guards, routed deliveries and opaque steps."""
import argparse
from collections import Counter
import json
from pathlib import Path
from random import Random
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from dpor_explorer.explorer import ExplorerMode, explore_workflow
from dpor_explorer.derived import reachable_signatures
from dpor_explorer.models import EventFootprint
from exhaustive_ref.engine import ViolationSignature, enumerate_workflow


class GuardedActions:
    """Three link transitions, a competing disable, and one conditional observer."""
    def __init__(self, seed):
        rng = Random(seed)
        self.name = f"guarded-{seed}"
        self.max_depth = 5
        self.target = tuple(rng.randrange(3) for _ in range(5))
        self.actor = tuple(str(i) for i in rng.sample(range(5),5))
        self.opaque = rng.randrange(5)
        self.multi = rng.randrange(5)
        self.bit = rng.randrange(2)
        self.value = rng.randrange(2)

    def initial_state(self):
        return (0, (0,0,0), ((),(),()))

    def enabled_actions(self, state):
        done = state[0]
        # 0 -> 1 -> 2 -> inspect(3); disable(4) can invalidate the last guard.
        predicates = (True, done & 1, done & 2, done & 4 and not done & 16, True)
        return [(self.actor[i],str(i)) for i, guard in enumerate(predicates) if guard and not done & (1<<i)]

    def apply(self,state,index):
        done, cells, inboxes = state
        address = (self.target[index] + cells[self.bit]) % 3
        reply = (index, cells[address])
        result = list(cells)
        result[address] = (result[address] + 1 + self.value) % 3
        recipients = [self.target[index]]
        if index == self.multi:
            recipients.append((recipients[0]+1)%3)
        messages = list(inboxes)
        for recipient in recipients:
            messages[recipient] += (reply,)
        failures = ()
        if index == 3 or (index == 4 and cells[address] == 2):
            failures = (ViolationSignature(self.name,"guarded_monitor",self.actor[index],str(cells[address])),)
        return (done | (1<<index),tuple(result),tuple(messages)), reply, failures, recipients,address

    def step(self,state,actor,action):
        return self.apply(state,int(action))[:3]

    def step_with_footprint(self,state,actor,action):
        target,obs,errors,recips,idx = self.apply(state,int(action))
        keys=frozenset({f"cell/{idx}"})
        fp=EventFootprint(keys,keys,keys,keys,keys,action,instrumented=int(action)!=self.opaque,
                          deliveries=tuple((str(r),obs) for r in recips))
        return target,obs,errors,fp

    def summarize(self,state):
        return {"done":state[0]}

    def has_unfinished_work(self,state):
        return bool(self.enabled_actions(state))


def run(count):
    totals=Counter()
    for seed in range(count):
        wf=GuardedActions(seed)
        bound=1+seed%5
        expected=enumerate_workflow(wf,depth_limit=bound)
        oracle=reachable_signatures(wf,depth_limit=bound)[0]
        if expected.signatures!=oracle:
            raise AssertionError(("DFS/BFS mismatch",seed))
        totals["reference_schedules"]+=expected.schedule_count
        totals["instances_with_violation"]+=bool(oracle)
        for mode in (ExplorerMode.COARSE_RW_DPOR,ExplorerMode.FIELD_RW_DPOR,ExplorerMode.CERTIFIED_OBSERVER_DPOR):
            result=explore_workflow(wf,mode,depth_limit=bound)
            actual_terms={r for r,n in result.terminal_counts.items() if n}
            ref_terms={r for r,n in expected.terminal_counts.items() if n}
            if result.signatures!=oracle or actual_terms!=ref_terms:
                raise AssertionError((seed,bound,mode))
            totals[mode.value]+=result.schedules_explored
    print(json.dumps(dict(seeds=count,totals=totals),sort_keys=True))


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seeds",type=int,default=3000)
    run(p.parse_args().seeds)

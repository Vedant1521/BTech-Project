"""Schedule a configured multi-actor SQLite workflow, freezing each observed decision."""
import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import random
import sys

import httpx
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from live_agents.staged_policy import LiveRealAgentProgram
from real_systems.staged import ActorConfig,FrozenPolicy,SQLiteStore,StagedWorkflow


def run(config):
    rows={a:[] for a in config["actors"]}
    def record(policy,actor):
        def call(request):
            decision=policy(request)
            rows[actor].append((request,decision))
            return decision
        return call
    configs={a:ActorConfig(**v["config"]) for a,v in config["actors"].items()}
    with ExitStack() as pool:
        policies={}
        for actor,entry in config["actors"].items():
            kind=entry["kind"]
            if kind=="fixed":
                turns=entry["turns"]
                def decide(request,turns=turns):
                    return turns[request["turn"]] if request["turn"]<len(turns) else []
            elif kind=="frozen":
                decide=FrozenPolicy(entry["rows"])
            elif kind=="http":
                headers={"Authorization": "Bearer "+os.environ[entry["api_key_env"]]} if "api_key_env" in entry else {}
                client=pool.enter_context(httpx.Client(base_url=entry["base_url"],headers=headers,timeout=30))
                decide=LiveRealAgentProgram(client)
            else:
                raise ValueError("Unknown policy kind")
            policies[actor]=record(decide,actor)
        options=dict(name=config["name"],configs=configs,backend=SQLiteStore(),
                     initial_world=config["world"], monitor=lambda *args:(),monitor_version="none",
                     max_depth=config["max_depth"],observers=config.get("observers",{}),
                     retry_after_commit=config.get("retry_after_commit",False),barrier=config.get("barrier",False),
                     world_seed=config.get("world_seed",0),policy_seed=config.get("policy_seed",0))
        workflow=StagedWorkflow(**options,policies=policies)
        rng=random.Random(config["scheduler_seed"])
        state=workflow.initial_state()
        events=[]
        for _ in range(workflow.max_depth):
            choices=workflow.enabled_actions(state)
            if not choices:
                break
            actor,action=rng.choice(choices)
            state,obs,_,_=workflow.step_with_footprint(state,actor,action)
            events.append((actor,action,obs,state))
        frozen=StagedWorkflow(**options,policies={a:FrozenPolicy(v) for a,v in rows.items()})
        replay=frozen.initial_state()
        for actor,action,obs,expected in events:
            replay,actual,_,_=frozen.step_with_footprint(replay,actor,action)
            if actual!=obs or replay!=expected:
                raise ValueError("Recorded continuation diverged")
        return dict(schedule=[(a,x) for a,x,_,_ in events],terminal="bound" if workflow.enabled_actions(state)
                    else "completed",state=json.loads(state),response_banks=rows,replay="matched")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config",type=Path)
    args=parser.parse_args()
    print(json.dumps(run(json.loads(args.config.read_text(encoding="utf-8"))),ensure_ascii=False))

from pathlib import Path
import json
import sys
import unittest

import httpx
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from real_systems.staged import ActorConfig, FrozenPolicy, MalformedOutput, SQLiteStore, StagedWorkflow
from live_agents.staged_policy import LiveRealAgentProgram


def build(policies, **changes):
    args = dict(name="two-agent-store", configs={a:ActorConfig("Use the shared store", "local", "mock-r1", "1")
                for a in policies}, policies=policies, backend=SQLiteStore(), initial_world={},
                monitor=lambda *args: (), monitor_version="empty/1", max_depth=36, observers={"writer":["reader"]})
    args.update(changes)
    return StagedWorkflow(**args)


class StagedTests(unittest.TestCase):
    def test_batch_retry_broadcast_restore_and_frozen_replay(self):
        calls = []
        def choose(request):
            calls.append(request)
            if request["turn"] == 0 and request["actor"] == "writer":
                return [{"name":"put","arguments":{"key":key,"value":{"rows":[key,"é"]}}} for key in ("a","b")]
            if request["turn"] == 0 or (request["actor"] == "reader" and request["turn"] == 1):
                return [{"name":"get","arguments":{"key":"a"}}]
            return []

        wf = build({a:choose for a in ("writer","reader")}, retry_after_commit=True, barrier=True)
        state = wf.initial_state()
        original = state
        steps = []
        banks = {"reader":[], "writer":[]}
        while wf.enabled_actions(state):
            options = wf.enabled_actions(state)
            self.assertEqual(wf.enabled_actions(state), options)
            a, action = max(options)
            nxt, resp, _, fp = wf.step_with_footprint(state, a, action)
            if action == "AgentDecide":
                banks[a].append((calls[-1], resp))
            if fp.field_writes:
                self.assertTrue(any("kv" in key for key in fp.field_writes))
            steps.append((a,action,nxt))
            state = wf.restore(wf.snapshot(nxt))
        data = json.loads(state)
        self.assertEqual(len(data["committed"]),4)
        self.assertEqual(set(data["world"]), {"a","b"})
        self.assertEqual([m["id"] for m in data["actors"]["reader"]["inbox"] if m["sender"]=="writer"],["0.0","0.1"])
        self.assertEqual([v["turn"] for v in calls if v["actor"]=="reader"],[0,1,2])
        frozen = build({a:FrozenPolicy(rows) for a,rows in banks.items()}, retry_after_commit=True, barrier=True)
        state = original
        for a,step,expected in steps:
            state = frozen.step_with_footprint(state,a,step)[0]
            self.assertEqual(state,expected)
        with self.assertRaisesRegex(ValueError,"contract mismatch"):
            frozen.restore(wf.snapshot(state))

    def test_strict_http_identity_arguments_and_explicit_stop(self):
        def response(model, name, arguments):
            def handler(req):
                body = json.loads(req.content)
                self.assertEqual(body["model"], "mock-r1")
                return httpx.Response(200,json={"model":model,"choices":[{"message":{"tool_calls":[
                    {"function":{"name":name,"arguments":arguments}}]}}]})
            return handler
        for model, name, arguments, error in [
            ("mock-r1","get",'{"key":"a"}',None), ("mock-r1","stop","{}",None),
            ("wrong","get","{}",ValueError), ("mock-r1","put",'{"key":7}',MalformedOutput),
            ("mock-r1","get","{",MalformedOutput)]:
            with self.subTest(name=name,model=model,arguments=arguments), httpx.Client(base_url="http://test/v1/",
                    transport=httpx.MockTransport(response(model,name,arguments))) as client:
                prog = LiveRealAgentProgram(client)
                wf = build({"reader":prog,"writer":prog})
                if error is None:
                    _,out,_,_ = wf.step_with_footprint(wf.initial_state(),"reader","AgentDecide")
                    self.assertEqual(bool(out),name!="stop")
                else:
                    with self.assertRaises(error):
                        wf.step_with_footprint(wf.initial_state(),"reader","AgentDecide")

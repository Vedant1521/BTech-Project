from pathlib import Path
import importlib.util
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))


@unittest.skipUnless(importlib.util.find_spec("langgraph"),"Install the locked langgraph extra")
class LangGraphCalibration(unittest.TestCase):
    def test_native_batch_and_saved_staged_state(self):
        from langgraph.checkpoint.memory import InMemorySaver
        from real_systems.langgraph_adapter import run_tool_batch,save_staged,restore_staged
        from real_systems.staged import SQLiteStore,ActorConfig,StagedWorkflow
        def count(items:list[int])->int:
            """Count items delivered in the ordered batch."""
            return len(items)
        saver=InMemorySaver()
        results=run_tool_batch([count],[dict(name="count",args={"items":items},id=str(i),type="tool_call")
                               for i,items in enumerate(([2,1],[]))],saver=saver,thread="batch")
        self.assertEqual([r.content for r in results],["2","0"])
        wf=StagedWorkflow(name="calibration",configs={"a":ActorConfig("read","mock","1","fixture")},
             policies={"a":lambda req:[{"name":"get","arguments":{"key":"a"}}]},backend=SQLiteStore(),
             initial_world={"a":3},monitor=lambda *x:(),monitor_version="1",max_depth=4)
        state=wf.step_with_footprint(wf.initial_state(),"a","AgentDecide")[0]
        cfg=save_staged(saver,wf,state,"pending")
        self.assertEqual(wf.enabled_actions(restore_staged(saver,wf,cfg)),[("a","ToolDispatch/0.0")])

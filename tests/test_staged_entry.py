from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from run_staged_workflow import run


class StagedEntry(unittest.TestCase):
    def test_two_actor_edit_and_read_frozen_replay(self):
        actors={a:{"kind":"fixed","config":dict(system="Use supplied tools",provider="fixed",
                model="plan",policy_version="1"),"turns":[batch]} for a,batch in {
                "editor":[dict(name="put",arguments=dict(key="a",value=5))],
                "reader":[dict(name="get",arguments=dict(key="a"))]}.items()}
        output=run(dict(name="kv",actors=actors,world={},max_depth=22,scheduler_seed=2))
        self.assertEqual(output["replay"],"matched")
        self.assertEqual(output["state"]["world"],{"a":5})
        self.assertEqual(output["terminal"],"completed")

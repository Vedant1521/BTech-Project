import importlib.util
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from dpor_explorer.ranking import FEATURES,connected_groups,evaluate


class RankingGate(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec("sklearn"),"Install the locked ranking extra: uv sync --locked --extra ranking")
    def test_offline_protocol_controls(self):
        rows=[dict(family=str(g),repository=str(g),before_fork=True,label=y,execution_ms=1,
                   features={k:y+g for k in FEATURES}) for g in range(4) for y in (0,1)]
        scores=evaluate(rows)
        self.assertEqual({s["method"] for s in scores},{"ranker","shuffled_score","conflict_count"})
        self.assertTrue(all(s["discovery_or_censor_ms"]>=s["score_ms"] for s in scores))
        rows[0]["repository"]="1"
        self.assertEqual(connected_groups(rows)[0],connected_groups(rows)[3])
        rows[0]["features"]["bug_id"]=1
        with self.assertRaisesRegex(ValueError,"pre-fork"):
            evaluate(rows)

from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from live_agents.statistics import paired_binary,signed_rank,summarize_families


class FamilyStatistics(unittest.TestCase):
    def test_exact_controls(self):
        self.assertEqual(paired_binary([(1,0)]*3)["mcnemar_p"],.25)
        ci=paired_binary([(1,1),(0,0)])["newcombe95"]
        self.assertAlmostEqual(ci[0],-ci[1])
        self.assertEqual(signed_rank([1,1,1,0]),.25)
        stats=summarize_families([("A","i",0,0),("A","j",0,0),("B","i",1,0),("C","i",2,0)],resamples=800)
        self.assertEqual(stats["mean_paired_delta"],1)
        self.assertEqual(stats["families"],3)
        self.assertIsNotNone(stats["bca95_family"])

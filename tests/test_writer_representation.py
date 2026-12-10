from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from check_writer_scaling import SetWriters, bit_writers
from dpor_explorer.bitmodel import BitOp, BitWorkflow
from dpor_explorer.explorer import ExplorerMode, explore_workflow


class WriterRefinement(unittest.TestCase):
    def test_all_bitmask_states_and_transitions(self):
        oracle=SetWriters(12)
        actual=bit_writers(12)
        transitions=0
        for state in range(1<<12):
            options=oracle.enabled_actions(state)
            self.assertEqual(options,actual.enabled_actions(state))
            self.assertEqual(oracle.has_unfinished_work(state),actual.has_unfinished_work(state))
            for key in options:
                self.assertEqual(oracle.step_with_footprint(state,*key)[:3],actual.step_with_footprint(state,*key)[:3])
                transitions+=1
        self.assertEqual(transitions,24576)
        for mode in (ExplorerMode.FIELD_RW_DPOR,ExplorerMode.CERTIFIED_OBSERVER_DPOR):
            r=explore_workflow(actual,mode)
            self.assertEqual((r.unique_states_visited,r.schedules_explored,r.swap_probes),(13,1,0))

    def test_future_guard_and_observation_remove_singleton(self):
        machine=BitWorkflow("interacting",[BitOp("a","set",require_clear=1,set_bits=1),
            BitOp("b","report",require_set=1,require_clear=2,set_bits=2,observe_bits=1)],0,2)
        self.assertFalse(machine.persistent_choices())

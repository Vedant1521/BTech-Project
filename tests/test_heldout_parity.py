from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from dpor_explorer.heldout_runner import _build_m13_case_catalog


class MatchedParity(unittest.TestCase):
    def test_every_reachable_development_transition_has_raw_parity(self):
        for family, ref, traced in _build_m13_case_catalog():
            with self.subTest(family=family,case=ref.name):
                stack=[(ref.initial_state(),traced.initial_state(),0)]
                seen=set()
                while stack:
                    state, matched, depth=stack.pop()
                    if (state,depth) in seen:
                        continue
                    seen.add((state,depth))
                    self.assertEqual(state,matched)
                    actions=ref.enabled_actions(state)
                    self.assertEqual(set(actions),set(traced.enabled_actions(matched)))
                    if depth>=ref.max_depth:
                        continue
                    for act in actions:
                        raw=ref.step(state,*act)
                        actual=traced.step_with_footprint(matched,*act)
                        self.assertEqual(raw,actual[:3])
                        stack.append((raw[0],actual[0],depth+1))

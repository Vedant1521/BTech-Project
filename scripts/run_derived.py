"""Compare footprint-free stateful BFS oracle and inferred footprints on M13 cases."""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from dpor_explorer.derived import InferredFootprintWorkflow, reachable_signatures
from dpor_explorer.explorer import ExplorerMode, explore_workflow
from dpor_explorer.heldout_runner import _build_m13_case_catalog
from exhaustive_ref.engine import enumerate_workflow


def main() -> None:
    print(
        f"{'case':44}{'exh_sch':>8}{'oracle_st':>10}{'oracle_ms':>10}"
        f"{'hand_fld':>9}{'infer_fld':>10}{'sig=?':>7}{'inf_sound':>10}"
    )
    for _fam, ref, matched in _build_m13_case_catalog():
        truth_res = enumerate_workflow(ref)
        truth = truth_res.signatures
        sigs, nst, _nstep, ms = reachable_signatures(matched)
        hand = explore_workflow(matched, ExplorerMode.FIELD_RW_DPOR)
        inf_wf = InferredFootprintWorkflow(matched)
        inf = explore_workflow(inf_wf, ExplorerMode.FIELD_RW_DPOR)
        print(
            f"{matched.name:44}{truth_res.schedule_count:8}{nst:10}{ms:10.2f}"
            f"{hand.schedules_explored:9}{inf.schedules_explored:10}"
            f"{str(sigs == truth):>7}{str(inf.signatures == truth):>10}"
        )
        if any(actual != truth for actual in (sigs, hand.signatures, inf.signatures)):
            raise SystemExit(f"{matched.name}: signature mismatch with independent exhaustive DFS")


if __name__ == "__main__":
    main()

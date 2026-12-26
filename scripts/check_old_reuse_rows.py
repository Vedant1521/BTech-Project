"""Four rows on schedule reuse in the BTech report: does the new reply field cause the bug, or the changed agent?

    python scripts/check_old_reuse_rows.py

The rows come from commit a137c1b (9 December 2026), and later versions refuse this setting. So the script takes
that version into a temporary copy. It runs the old and the new workflow in every order, and then the new
workflow with the old way of making the last decision. Result: runs/report-table-check/reuse-split.json
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
COMMIT = "a137c1b"
OUT = ROOT / "runs/report-table-check/reuse-split.json"
ROWS = {  # family -> class, settings of the old version, settings of the new version, the last decision
    "H1": ("H1FleetReceiptWorkflow", {"rich_receipt": False}, {"rich_receipt": True}, "P_publish_from_receipt"),
    "H2": ("H2HandoffApprovalWorkflow", {"revision_bound": False}, {"revision_bound": True}, "C_consume_receipt"),
    "H3a": ("H3aSieveOpsWorkflow", {"scenario": "scaleup_scaledown", "rich_receipt": False},
            {"scenario": "scaleup_scaledown", "rich_receipt": True}, "H_decide_reconcile"),
    "H3b": ("H3bPascGitWorkflow", {"repo_tag": "ansible", "num_writers": 2, "commit_bound_digest": False},
            {"repo_tag": "ansible", "num_writers": 2, "commit_bound_digest": True}, "R_review_patch"),
}


class Mixed:
    """The tools and replies of one workflow, with the last decision of another."""

    def __init__(self, tools: Any, decides: Any, last_action: str) -> None:
        self.tools, self.decides, self.last_action = tools, decides, last_action

    def __getattr__(self, name: str) -> Any:
        return getattr(self.tools, name)

    def step(self, state: Any, actor: str, action: str) -> Any:
        return (self.decides if action == self.last_action else self.tools).step(state, actor, action)


def bugs(workflow: Any, enumerate_workflow: Any) -> list[str]:
    return sorted(signature.detail for signature in enumerate_workflow(workflow).signatures)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=OUT)
    out = parser.parse_args().out
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "copy"
        subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(ROOT), str(copy)], check=True)
        subprocess.run(["git", "checkout", "-q", COMMIT], cwd=copy, check=True)
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(copy / "src"))
        from exhaustive_ref import heldout_workflows
        from exhaustive_ref.engine import enumerate_workflow

        rows = {}
        for family, (name, before, after, last_action) in ROWS.items():
            kind = getattr(heldout_workflows, name)
            old, new = kind(**before, reuse_mode=True), kind(**after, reuse_mode=True)
            rows[family] = {
                "old version": bugs(old, enumerate_workflow),
                "new version": bugs(new, enumerate_workflow),
                "new field, old way of deciding": bugs(Mixed(new, old, last_action), enumerate_workflow),
            }
            if family == "H1":  # in the others, the new decision needs the new field and cannot run without it
                rows[family]["no new field, new way of deciding"] = bugs(Mixed(old, new, last_action), enumerate_workflow)
    out.write_text(json.dumps({"commit": COMMIT, "bugs found in all orders": rows}, indent=1) + "\n", encoding="utf-8")
    for family, found in rows.items():
        print(family, {what: len(names) for what, names in found.items()})


if __name__ == "__main__":
    main()

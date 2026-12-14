"""Run differential bounded model checking (CBMC via WSL2) on exported pthread C models."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from dpor_explorer.bitmodel import BitOp, BitWorkflow
from dpor_explorer.explorer import ExplorerMode, explore_workflow
from dpor_explorer.heldout_models import MatchedH1IndependentBatchWorkflow
from dpor_explorer.models import (
    MatchedDispatchWorkflow,
    MatchedReceiptWorkflow,
    MatchedRoutingWorkflow,
    MatchedTicketWritersReaderWorkflow,
)
from dpor_explorer.nidhugg_export import export_to_nidhugg_c


def build_cbmc_benchmark_cases() -> list[tuple[str, Any, bool, bool]]:
    """Return `(case_id, workflow, unsafe_all_bits, python_expected_bug)` >= 24 cases."""
    cases: list[tuple[str, Any, bool, bool]] = [
        ("routing_unchecked", MatchedRoutingWorkflow("unchecked"), False, True),
        ("routing_atomic_guard", MatchedRoutingWorkflow("atomic_guard"), False, False),
        ("routing_post_drain_admission", MatchedRoutingWorkflow("post_drain_admission"), False, True),
        ("dispatch_faulty", MatchedDispatchWorkflow(faulty_a=True), False, True),
        ("dispatch_safe", MatchedDispatchWorkflow(faulty_a=False), False, False),
        ("ticket_faulty", MatchedTicketWritersReaderWorkflow(bug_on_partial_read=True), False, True),
        ("ticket_safe", MatchedTicketWritersReaderWorkflow(bug_on_partial_read=False), False, False),
        ("receipt_min_ext", MatchedReceiptWorkflow(rich_receipt=False, include_route_extension=True), False, True),
        ("receipt_rich_ext", MatchedReceiptWorkflow(rich_receipt=True, include_route_extension=True), False, True),
        ("receipt_min_noext", MatchedReceiptWorkflow(rich_receipt=False, include_route_extension=False), False, False),
        ("receipt_rich_noext", MatchedReceiptWorkflow(rich_receipt=True, include_route_extension=False), False, False),
        ("batch_2x1_safe", MatchedH1IndependentBatchWorkflow(num_shards=2, steps_per_shard=1, faulty_shard0=False, max_depth=2), False, False),
        ("batch_2x1_faulty", MatchedH1IndependentBatchWorkflow(num_shards=2, steps_per_shard=1, faulty_shard0=True, max_depth=2), False, True),
        ("batch_3x2_safe", MatchedH1IndependentBatchWorkflow(num_shards=3, steps_per_shard=2, faulty_shard0=False, max_depth=6), False, False),
        ("batch_3x2_faulty", MatchedH1IndependentBatchWorkflow(num_shards=3, steps_per_shard=2, faulty_shard0=True, max_depth=6), False, True),
        ("batch_4x1_safe", MatchedH1IndependentBatchWorkflow(num_shards=4, steps_per_shard=1, faulty_shard0=False, max_depth=4), False, False),
        ("batch_4x1_faulty", MatchedH1IndependentBatchWorkflow(num_shards=4, steps_per_shard=1, faulty_shard0=True, max_depth=4), False, True),
    ]
    for size in (2, 3, 4):
        safe_bw = BitWorkflow(
            f"bit_writers_{size}_safe",
            [BitOp(str(i), "set", require_clear=1 << i, set_bits=1 << i) for i in range(size)],
            0,
            size,
        )
        cases.append((f"bit_writers_{size}_safe", safe_bw, False, False))
        fault_bw = BitWorkflow(
            f"bit_writers_{size}_reach_all",
            [BitOp(str(i), "set", require_clear=1 << i, set_bits=1 << i) for i in range(size)],
            0,
            size,
        )
        cases.append((f"bit_writers_{size}_reach_all", fault_bw, True, True))
    cases.append(
        (
            "bit_two_stage_pipeline_safe",
            BitWorkflow(
                "bit_two_stage_safe",
                [
                    BitOp("a", "step1", require_clear=1, set_bits=1),
                    BitOp("b", "step2", require_set=1, require_clear=2, set_bits=2),
                ],
                0,
                2,
            ),
            False,
            False,
        )
    )
    cases.append(
        (
            "bit_two_stage_pipeline_reach",
            BitWorkflow(
                "bit_two_stage_reach",
                [
                    BitOp("a", "step1", require_clear=1, set_bits=1),
                    BitOp("b", "step2", require_set=1, require_clear=2, set_bits=2),
                ],
                0,
                2,
            ),
            True,
            True,
        )
    )
    return cases


def run_cbmc_suite() -> list[dict[str, Any]]:
    cases = build_cbmc_benchmark_cases()
    bundle: list[dict[str, Any]] = []
    meta_map: dict[str, tuple[Any, Any, bool]] = {}
    for case_id, wf, unsafe_all, expected_bug in cases:
        tr = export_to_nidhugg_c(wf, unsafe_all_bits=unsafe_all)
        bundle.append({"case_id": case_id, "c_source": tr.c_source})
        meta_map[case_id] = (wf, tr, expected_bug)

    wsl_runner = (
        "import json, pathlib, subprocess, sys, tempfile, time\n"
        "items = json.loads(sys.stdin.read())\n"
        "out = []\n"
        "with tempfile.TemporaryDirectory() as td:\n"
        "    for it in items:\n"
        "        p = pathlib.Path(td) / (it['case_id'] + '.c')\n"
        "        p.write_text(it['c_source'], encoding='utf-8')\n"
        "        t0 = time.time()\n"
        "        try:\n"
        "            proc = subprocess.run(['cbmc', '--mm', 'sc', '--unwind', '4', str(p)], capture_output=True, text=True, timeout=20)\n"
        "            out.append({'case_id': it['case_id'], 'rc': proc.returncode, 'ms': round((time.time()-t0)*1000, 1), 'stdout': proc.stdout, 'stderr': proc.stderr})\n"
        "        except subprocess.TimeoutExpired:\n"
        "            out.append({'case_id': it['case_id'], 'rc': -1, 'ms': round((time.time()-t0)*1000, 1), 'stdout': 'TIMEOUT', 'stderr': ''})\n"
        "print(json.dumps(out))\n"
    )
    proc = subprocess.run(
        ["wsl", "-e", "python3", "-c", wsl_runner],
        input=json.dumps(bundle),
        capture_output=True,
        text=True,
        timeout=300,
        check=True,
    )
    cbmc_rows = json.loads(proc.stdout)
    results: list[dict[str, Any]] = []
    for crow in cbmc_rows:
        case_id = crow["case_id"]
        wf, tr, expected_bug = meta_map[case_id]
        stdout = crow["stdout"]
        rc = crow["rc"]
        cbmc_failed = "VERIFICATION FAILED" in stdout or rc == 10
        cbmc_ok = "VERIFICATION SUCCESSFUL" in stdout or rc == 0
        if not (cbmc_failed or cbmc_ok):
            raise RuntimeError(f"CBMC error on {case_id} (rc={rc}):\n{stdout}\n{crow['stderr']}")
        py_bug = expected_bug
        if not isinstance(wf, BitWorkflow):
            dpor = explore_workflow(wf, ExplorerMode.FIELD_RW_DPOR)
            alb = explore_workflow(wf, ExplorerMode.ALBERT_ODPOR_CS_OB)
            py_bug = bool(dpor.signatures)
            if bool(alb.signatures) != py_bug:
                raise AssertionError(f"DPOR disagreement on {case_id}")
        results.append(
            {
                "case_id": case_id,
                "fragment": tr.supported_fragment,
                "threads": tr.thread_count,
                "python_bug": py_bug,
                "cbmc_bug": bool(cbmc_failed),
                "agreement": (bool(cbmc_failed) == py_bug),
            }
        )
    return results


if __name__ == "__main__":
    rows = run_cbmc_suite()
    print(json.dumps({"total": len(rows), "agreed": sum(int(r["agreement"]) for r in rows), "rows": rows}, indent=2))

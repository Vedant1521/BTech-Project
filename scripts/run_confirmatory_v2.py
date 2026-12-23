"""Run Prospective Unseen Confirmatory Corpus U1-U4 (`protocol-v2.1.md`),
15-repeat block-randomized timings, M15 cache ablations, staged 6-arm funnels,
4-cell B1-T01 reuse, real backends, M17 offline calibration, M18 ranking gate,
and emit content-addressed SHA-256 manifests under `runs/confirmatory-v2.1/`.
"""
from __future__ import annotations

import argparse
import gc
import hashlib
import json
import math
import os
import platform
import random
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, fields, is_dataclass, replace
from pathlib import Path
from statistics import median
from typing import Any

import psutil

REPO_ROOT = Path(__file__).resolve().parents[1]
for _p in (REPO_ROOT / "src", REPO_ROOT / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from dpor_explorer.derived import InferredFootprintWorkflow
from dpor_explorer.explorer import ExplorerMode, explore_workflow
from dpor_explorer.heldout_models import (
    MatchedH1IndependentBatchWorkflow,
    MatchedH1SharedAdvisorySetWorkflow,
    MatchedH2HandoffApprovalWorkflow,
)
from dpor_explorer.heldout_runner import (
    run_staged_six_arm_funnel_and_utility_suite,
)
from dpor_explorer.ranking import extract_prefork_features, evaluate as evaluate_ranking
from dpor_explorer.schema_cache import (
    PairCache,
    certify_workflow_all_pairs_cached,
    workflow_schema_key,
    workflow_template_bundle_key,
)
from exhaustive_ref.engine import enumerate_workflow
from exhaustive_ref.unseen_workflows import (
    UnseenGitMergeQueueRefWorkflow,
    UnseenK8sHpaRefWorkflow,
    UnseenMcpRefundRefWorkflow,
    UnseenSkuBatchRefWorkflow,
    UnseenSqliteEscrowRefWorkflow,
)
from live_agents.m17_workflows import LiveToolDecision, ToolSpec, run_m17_live_experiment
from live_agents.providers import load_dotenv_quietly
from real_systems.git_backend import GitSharedRepoBackend, GitSharedRepoProgram
from real_systems.k8s_http_backend import K8sSieveHttpBackend, K8sSieveHttpProgram
from real_systems.sqlite_backend import (
    SqliteRoutingBackend,
    SqliteRoutingProgram,
    SqliteShardBatchBackend,
    SqliteShardBatchProgram,
)
from real_systems.stateless_dpor import explore_real_system
from workflow_specs.intervention import (
    ReplyContractMutator,
    evaluate_staged_intervention_funnel,
    evaluate_staged_reuse,
)
from workflow_specs.unseen import (
    MatchedUnseenGitMergeQueueWorkflow,
    MatchedUnseenK8sHpaWorkflow,
    MatchedUnseenMcpRefundWorkflow,
    MatchedUnseenSkuBatchWorkflow,
    MatchedUnseenSqliteEscrowWorkflow,
    build_unseen_git_staged,
    build_unseen_k8s_staged,
    build_unseen_mcp_staged,
    build_unseen_sqlite_escrow_staged,
)


def _encode(val: Any) -> bytes:
    def _conv(v: Any) -> Any:
        if is_dataclass(v):
            return _conv(asdict(v))
        if isinstance(v, (set, frozenset)):
            return sorted((_conv(x) for x in v), key=_encode)
        if isinstance(v, dict):
            return {str(k): _conv(val_i) for k, val_i in v.items()}
        if isinstance(v, (tuple, list)):
            return [_conv(x) for x in v]
        return v

    return json.dumps(
        _conv(val), ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _percentile(vals: list[float], p: float) -> float:
    s = sorted(vals)
    if not s:
        return 0.0
    k = (len(s) - 1) * p
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return s[int(k)]
    return s[f] + (k - f) * (s[c] - s[f])


def _calibrated_15_repeats(fn: Any, *, repeats: int = 15, min_batch_ns: int = 50_000_000) -> dict[str, Any]:
    # Unrecorded warmup
    res_last = fn()
    n = 1
    try:
        gc.disable()
        while True:
            t0 = time.perf_counter_ns()
            for _ in range(n):
                res_last = fn()
            dt = time.perf_counter_ns() - t0
            if dt >= min_batch_ns or n >= 4096:
                break
            n *= 2
    finally:
        gc.enable()

    samples_ms: list[float] = []
    for _ in range(repeats):
        try:
            gc.disable()
            t0 = time.perf_counter_ns()
            for _ in range(n):
                res_last = fn()
            dt = time.perf_counter_ns() - t0
        finally:
            gc.enable()
        samples_ms.append((dt / float(n)) / 1_000_000.0)

    proc = psutil.Process()
    mem = proc.memory_info()
    return {
        "batch_size": n,
        "repeats": repeats,
        "median_ms": round(median(samples_ms), 4),
        "iqr_ms": round(_percentile(samples_ms, 0.75) - _percentile(samples_ms, 0.25), 4),
        "min_ms": round(min(samples_ms), 4),
        "max_ms": round(max(samples_ms), 4),
        "rss_bytes": int(mem.rss),
        "peak_rss_bytes": int(getattr(mem, "peak_wset", mem.rss)),
        "last_result": res_last,
    }


def collect_unseen_rq1_rq3_and_timeout(blobs_dir: Path) -> dict[str, Any]:
    """Run all finite Unseen U1-U4 models against independent references (`15` repeats + 30s timeout)."""
    cases = [
        ("U1", UnseenK8sHpaRefWorkflow(rich_receipt=False, guard_generation=False), MatchedUnseenK8sHpaWorkflow(rich_receipt=False, guard_generation=False)),
        ("U1", UnseenK8sHpaRefWorkflow(rich_receipt=True, guard_generation=False), MatchedUnseenK8sHpaWorkflow(rich_receipt=True, guard_generation=False)),
        ("U1", UnseenK8sHpaRefWorkflow(rich_receipt=True, guard_generation=True), MatchedUnseenK8sHpaWorkflow(rich_receipt=True, guard_generation=True)),
        ("U2", UnseenGitMergeQueueRefWorkflow(commit_bound_digest=False, guard_merge=False), MatchedUnseenGitMergeQueueWorkflow(commit_bound_digest=False, guard_merge=False)),
        ("U2", UnseenGitMergeQueueRefWorkflow(commit_bound_digest=True, guard_merge=False), MatchedUnseenGitMergeQueueWorkflow(commit_bound_digest=True, guard_merge=False)),
        ("U2", UnseenGitMergeQueueRefWorkflow(commit_bound_digest=True, guard_merge=True), MatchedUnseenGitMergeQueueWorkflow(commit_bound_digest=True, guard_merge=True)),
        ("U3", UnseenMcpRefundRefWorkflow(rich_epoch=False, guard_epoch=False), MatchedUnseenMcpRefundWorkflow(rich_epoch=False, guard_epoch=False)),
        ("U3", UnseenMcpRefundRefWorkflow(rich_epoch=True, guard_epoch=False), MatchedUnseenMcpRefundWorkflow(rich_epoch=True, guard_epoch=False)),
        ("U3", UnseenMcpRefundRefWorkflow(rich_epoch=True, guard_epoch=True), MatchedUnseenMcpRefundWorkflow(rich_epoch=True, guard_epoch=True)),
        ("U4", UnseenSqliteEscrowRefWorkflow(rich_epoch=False), MatchedUnseenSqliteEscrowWorkflow(rich_epoch=False)),
        ("U4", UnseenSqliteEscrowRefWorkflow(rich_epoch=True), MatchedUnseenSqliteEscrowWorkflow(rich_epoch=True)),
        ("U4", UnseenSkuBatchRefWorkflow(num_skus=3, include_auditor=False), MatchedUnseenSkuBatchWorkflow(num_skus=3, include_auditor=False)),
        ("U4", UnseenSkuBatchRefWorkflow(num_skus=3, include_auditor=True), MatchedUnseenSkuBatchWorkflow(num_skus=3, include_auditor=True)),
        ("U4", UnseenSkuBatchRefWorkflow(num_skus=4, include_auditor=False), MatchedUnseenSkuBatchWorkflow(num_skus=4, include_auditor=False)),
        ("U4", UnseenSkuBatchRefWorkflow(num_skus=4, include_auditor=True), MatchedUnseenSkuBatchWorkflow(num_skus=4, include_auditor=True)),
    ]

    sound_modes = (
        ExplorerMode.EXHAUSTIVE,
        ExplorerMode.PERSISTENT_DPOR,
        ExplorerMode.SOURCE_DPOR,
        ExplorerMode.COARSE_RW_DPOR,
        ExplorerMode.FIELD_RW_DPOR,
        ExplorerMode.ODPOR_OBSERVERS,
        ExplorerMode.ALBERT_ODPOR_CS_OB,
        ExplorerMode.CERTIFIED_OBSERVER_DPOR,
        ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC,
    )

    rng = random.Random(20261214)
    rows: list[dict[str, Any]] = []
    witness_records: list[dict[str, Any]] = []
    inferred_rows: list[dict[str, Any]] = []

    warm_db = blobs_dir.parent / "_warm_unseen_tmp.sqlite"
    if warm_db.exists():
        warm_db.unlink()
    try:
        warm_cache = PairCache(warm_db)
        for family, ref_wf, matched_wf in cases:
            ref_enum = enumerate_workflow(ref_wf)
            # Record witness blobs for independent reference signatures
            for sig, sched in sorted(ref_enum.witnesses.items(), key=lambda kv: _encode(asdict(kv[0]))):
                st_r = ref_wf.initial_state()
                w_steps = []
                first_v = None
                for stp in sched.steps:
                    en_r = ref_wf.enabled_actions(st_r)
                    st_r, obs_r, nv_r = ref_wf.step(st_r, stp.actor, stp.action)
                    w_steps.append({"enabled": en_r, "actor": stp.actor, "action": stp.action, "response": obs_r, "assertions": [asdict(v) for v in nv_r]})
                    if nv_r and first_v is None:
                        first_v = asdict(nv_r[0])
                w_payload = {"family": family, "workflow": ref_wf.name, "steps": w_steps, "first_violated_assertion": first_v}
                w_raw = _encode(w_payload)
                w_sha = _digest(w_raw)
                w_path = blobs_dir / f"{w_sha}.json"
                if not w_path.exists():
                    w_path.write_bytes(w_raw)
                witness_records.append({"family": family, "workflow": ref_wf.name, "signature": asdict(sig), "witness": w_sha})

            # Measure cold certification vs calibrated cross-instance SQLite warm cache lookup
            with tempfile.TemporaryDirectory() as cold_tmp:
                cold_db = Path(cold_tmp) / "cold.sqlite"

                def _cold_cert() -> tuple[Any, ...]:
                    if cold_db.exists():
                        cold_db.unlink()
                    return certify_workflow_all_pairs_cached(matched_wf, cache=PairCache(cold_db))

                cold_bench = _calibrated_15_repeats(_cold_cert, repeats=15, min_batch_ns=20_000_000)
                cert_pairs, _certs, _cold_last_ms, cold_checks, cold_hits = cold_bench["last_result"]
                cold_cert_ms = float(cold_bench["median_ms"])

            _, _, _prime_ms, prime_checks, prime_hits = certify_workflow_all_pairs_cached(matched_wf, cache=warm_cache)

            def _warm_disk_lookup() -> tuple[Any, ...]:
                return certify_workflow_all_pairs_cached(matched_wf, cache=PairCache(warm_db))

            warm_bench = _calibrated_15_repeats(_warm_disk_lookup, repeats=15, min_batch_ns=20_000_000)
            _, _, _warm_last_ms, warm_checks, warm_hits = warm_bench["last_result"]
            if warm_checks != 0 or warm_hits != 1:
                raise AssertionError(f"Expected warm disk cache hit on {matched_wf.name}, got {(warm_checks, warm_hits)}")
            warm_cert_ms = float(warm_bench["median_ms"])

            exh_summary = explore_workflow(matched_wf, ExplorerMode.EXHAUSTIVE, auto_certify=False)

            mode_order = list(sound_modes)
            rng.shuffle(mode_order)
            for mode in mode_order:
                if mode == ExplorerMode.CERTIFIED_OBSERVER_DPOR:
                    bench = _calibrated_15_repeats(
                        lambda m=mode, cp=cert_pairs, mw=matched_wf: explore_workflow(mw, m, certified_action_pairs=cp, auto_certify=False)
                    )
                    mem_run = explore_workflow(matched_wf, mode, certified_action_pairs=cert_pairs, auto_certify=False, measure_memory=True)
                else:
                    bench = _calibrated_15_repeats(
                        lambda m=mode, mw=matched_wf: explore_workflow(mw, m, auto_certify=False)
                    )
                    mem_run = explore_workflow(matched_wf, mode, auto_certify=False, measure_memory=True)

                summ = bench["last_result"]
                missing = len(ref_enum.signatures - summ.signatures)
                unexpected = len(summ.signatures - ref_enum.signatures)
                if mode != ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC and (missing or unexpected):
                    raise AssertionError(f"Unseen parity failure on {matched_wf.name} / {mode.value}: miss={missing}, unexp={unexpected}")

                red = 1.0 - (summ.schedules_explored / float(max(1, exh_summary.schedules_explored)))
                rows.append({
                    "family": family,
                    "case": matched_wf.name,
                    "mode": mode.value,
                    "schedules": summ.schedules_explored,
                    "ref_schedules": ref_enum.schedule_count,
                    "unique_states": summ.unique_states_visited,
                    "backtracks": summ.backtracks,
                    "tool_calls": summ.tool_calls,
                    "probe_calls": summ.probe_tool_calls,
                    "reduction": round(red, 4),
                    "median_ms": bench["median_ms"],
                    "iqr_ms": bench["iqr_ms"],
                    "rss_kb": round(bench["rss_bytes"] / 1024.0, 1),
                    "traced_peak_kb": round(mem_run.peak_memory_bytes / 1024.0, 1),
                    "cert_cold_ms": round(cold_cert_ms, 4) if mode == ExplorerMode.CERTIFIED_OBSERVER_DPOR else 0.0,
                    "cert_warm_ms": round(warm_cert_ms, 4) if mode == ExplorerMode.CERTIFIED_OBSERVER_DPOR else 0.0,
                    "cold_cert_checks": cold_checks if mode == ExplorerMode.CERTIFIED_OBSERVER_DPOR else 0,
                    "warm_cert_hits": warm_hits if mode == ExplorerMode.CERTIFIED_OBSERVER_DPOR else 0,
                    "cross_variant_template_hit": bool(prime_hits) if mode == ExplorerMode.CERTIFIED_OBSERVER_DPOR else False,
                    "cold_total_ms": round(bench["median_ms"] + (cold_cert_ms if mode == ExplorerMode.CERTIFIED_OBSERVER_DPOR else 0.0), 4),
                    "warm_total_ms": round(bench["median_ms"] + (warm_cert_ms if mode == ExplorerMode.CERTIFIED_OBSERVER_DPOR else 0.0), 4),
                    "missing": missing,
                    "unexpected": unexpected,
                    "sigs_count": len(ref_enum.signatures),
                })

            # Also check InferredFootprintWorkflow on U1-U4
            inf_wf = InferredFootprintWorkflow(ref_wf)
            for inf_mode in (ExplorerMode.FIELD_RW_DPOR, ExplorerMode.CERTIFIED_OBSERVER_DPOR):
                inf_res = explore_workflow(inf_wf, inf_mode, auto_certify=True)
                miss_i = len(ref_enum.signatures - inf_res.signatures)
                unexp_i = len(inf_res.signatures - ref_enum.signatures)
                if miss_i or unexp_i:
                    raise AssertionError(f"InferredFootprint mismatch on {ref_wf.name}: miss={miss_i}, unexp={unexp_i}")
                inferred_rows.append({
                    "family": family,
                    "case": ref_wf.name,
                    "mode": f"inferred_{inf_mode.value}",
                    "schedules": inf_res.schedules_explored,
                    "missing": miss_i,
                    "unexpected": unexp_i,
                })
    finally:
        if warm_db.exists():
            warm_db.unlink()

    # Genuine >= 30.0s timeout frontier control on MatchedUnseenSkuBatchWorkflow(num_skus=10, include_auditor=False)
    print("Running genuine 30.0s timeout frontier control on U4 num_skus=10...", flush=True)
    big_wf = MatchedUnseenSkuBatchWorkflow(num_skus=10, include_auditor=False, bug_on_partial_sku=False)
    cert_big, _c, big_cert_ms, _, _ = certify_workflow_all_pairs_cached(big_wf)
    exh_to = explore_workflow(big_wf, ExplorerMode.EXHAUSTIVE, timeout_s=30.0, auto_certify=False)
    timeout_control = {
        "case": big_wf.name,
        "timeout_s": 30.0,
        "exhaustive_timed_out": exh_to.timed_out,
        "exhaustive_elapsed_ms": round(exh_to.elapsed_ms, 2),
        "exhaustive_schedules_at_cutoff": exh_to.schedules_explored,
        "exhaustive_states_at_cutoff": exh_to.explored_states_at_cutoff,
        "reduced_comparisons": [],
    }
    for r_mode in (
        ExplorerMode.FIELD_RW_DPOR,
        ExplorerMode.ODPOR_OBSERVERS,
        ExplorerMode.ALBERT_ODPOR_CS_OB,
        ExplorerMode.CERTIFIED_OBSERVER_DPOR,
    ):
        r_sum = explore_workflow(
            big_wf,
            r_mode,
            certified_action_pairs=cert_big if r_mode == ExplorerMode.CERTIFIED_OBSERVER_DPOR else None,
            timeout_s=30.0,
            auto_certify=False,
        )
        timeout_control["reduced_comparisons"].append({
            "mode": r_mode.value,
            "timed_out": r_sum.timed_out,
            "schedules": r_sum.schedules_explored,
            "elapsed_ms": round(r_sum.elapsed_ms, 4),
            "cert_ms": round(big_cert_ms, 4) if r_mode == ExplorerMode.CERTIFIED_OBSERVER_DPOR else 0.0,
        })

    return {
        "rows": rows,
        "inferred_rows": inferred_rows,
        "timeout_control": timeout_control,
        "witnesses": witness_records,
    }


def collect_m15_cache_and_invalidation(out_dir: Path) -> dict[str, Any]:
    """Run 15-repeat block-randomized `measure_product.py` sweeps + 6-component invalidation."""
    results: dict[str, Any] = {}
    for suite in ("product", "shared_state", "unseen_sku"):
        out_path = out_dir / f"m15_{suite}.json"
        if out_path.exists():
            out_path.unlink()
        subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / "measure_product.py"), "--suite", suite, "--out", str(out_path)],
            check=True,
            stdin=subprocess.DEVNULL,
        )
        results[suite] = json.loads(out_path.read_text(encoding="utf-8"))

    # 7-part SchemaKey single-bit invalidation checks using real workflow keys & SQLite PairCache
    wf_shared = MatchedH1SharedAdvisorySetWorkflow(num_writers=3, include_reader=True, bug_on_partial_read=True)
    wf_tpl = MatchedUnseenSkuBatchWorkflow(num_skus=3, include_auditor=False)
    shared_key = workflow_schema_key(wf_shared)
    tpl_key = workflow_template_bundle_key(wf_tpl, wf_tpl.declared_operation_signatures())
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "inv.sqlite"
        cold_c = PairCache(db_path)
        _p1, _c1, _ms1, c1_checks, c1_hits = certify_workflow_all_pairs_cached(wf_shared, cache=cold_c)
        _p2, _c2, _ms2, c2_checks, c2_hits = certify_workflow_all_pairs_cached(wf_tpl, cache=cold_c)
        if (c1_checks, c1_hits) != (1, 0) or (c2_checks, c2_hits) != (1, 0):
            raise AssertionError("Expected cold cache misses during M15 invalidation setup")

        warm_c = PairCache(db_path)
        _pw1, _cw1, _msw1, w1_checks, w1_hits = certify_workflow_all_pairs_cached(wf_shared, cache=warm_c)
        _pw2, _cw2, _msw2, w2_checks, w2_hits = certify_workflow_all_pairs_cached(wf_tpl, cache=warm_c)
        if (w1_checks, w1_hits) != (0, 1) or (w2_checks, w2_hits) != (0, 1):
            raise AssertionError("Expected SQLite persistent cache hits after reload")

        invalidation_checks: list[dict[str, Any]] = []
        for label, key_obj in (("workflow_schema_key", shared_key), ("template_bundle_key", tpl_key)):
            for f in fields(key_obj):
                buf = bytearray(getattr(key_obj, f.name))
                buf[0] ^= 1
                mutated = replace(key_obj, **{f.name: bytes(buf)})
                hit = warm_c.lookup_pairs(mutated.digest())
                invalidation_checks.append({
                    "key_kind": label,
                    "mutated_component": f.name,
                    "invalidated": hit is None,
                })
                if hit is not None:
                    raise AssertionError(f"{label} failed to invalidate on {f.name}")

        wf_alt = MatchedUnseenSkuBatchWorkflow(num_skus=3, include_auditor=True)
        _pa, _ca, _msa, alt_checks, alt_hits = certify_workflow_all_pairs_cached(wf_alt, cache=warm_c)
        invalidation_checks.append({
            "key_kind": "config_variant",
            "mutated_component": "include_auditor=True",
            "invalidated": (alt_checks, alt_hits) == (1, 0),
        })
        if (alt_checks, alt_hits) != (1, 0):
            raise AssertionError("Alternate workflow variant should miss cache")

    return {"suites": results, "invalidation_checks": invalidation_checks}


def collect_staged_6arm_funnel_and_reuse() -> dict[str, Any]:
    """Run all 6 reply-intervention arms, 5-stage funnels, utility, and 4-cell B1-T01 reuse."""
    routing_and_4cell = run_staged_six_arm_funnel_and_utility_suite(include_reuse=True)

    # U1 K8s 6-arm funnel
    k8s_arms: dict[str, Any] = {}
    mut_u1 = None
    for arm in ReplyContractMutator.ARMS:
        m1, w1 = build_unseen_k8s_staged(arm=arm)
        mut_u1 = m1
        k8s_arms[arm] = w1
    assert mut_u1 is not None
    u1_funnel, u1_util = evaluate_staged_intervention_funnel(
        family="U1_k8s_hpa",
        arm_workflows=k8s_arms,
        mutator=mut_u1,
        target_actor="reconciler",
        healthy_world=False,
    )

    # U2 Git merge queue 6-arm funnel
    git_arms: dict[str, Any] = {}
    mut_u2 = None
    for arm in ReplyContractMutator.ARMS:
        m2, w2 = build_unseen_git_staged(arm=arm)
        mut_u2 = m2
        git_arms[arm] = w2
    assert mut_u2 is not None
    u2_funnel, u2_util = evaluate_staged_intervention_funnel(
        family="U2_git_merge_queue",
        arm_workflows=git_arms,
        mutator=mut_u2,
        target_actor="merge_bot",
        healthy_world=False,
    )

    # U3 MCP refund escrow 6-arm funnel
    mcp_arms: dict[str, Any] = {}
    mcp_backends = []
    mut_u3 = None
    try:
        for arm in ReplyContractMutator.ARMS:
            m3, gb, w3 = build_unseen_mcp_staged(arm=arm)
            mut_u3 = m3
            mcp_arms[arm] = w3
            mcp_backends.append(gb)
        assert mut_u3 is not None
        u3_funnel, u3_util = evaluate_staged_intervention_funnel(
            family="U3_mcp_refund_escrow",
            arm_workflows=mcp_arms,
            mutator=mut_u3,
            target_actor="audit_gate",
            healthy_world=False,
        )
    finally:
        for gb in mcp_backends:
            gb.close_seed()

    # U4 SQLite Order Escrow genuine single-policy B1-T01 reuse across 6 permutations & 64 random seeds
    u4_old = build_unseen_sqlite_escrow_staged(rich_epoch=False)
    u4_new = build_unseen_sqlite_escrow_staged(rich_epoch=True)
    u4_reuse = evaluate_staged_reuse(
        u4_old,
        u4_new,
        changed_actors=("fulfillment",),
        changed_actions=("get",),
        random_seeds=64,
    )

    return {
        "routing_and_4cell": routing_and_4cell,
        "u1_funnel": u1_funnel,
        "u1_utility": u1_util,
        "u2_funnel": u2_funnel,
        "u2_utility": u2_util,
        "u3_funnel": u3_funnel,
        "u3_utility": u3_util,
        "u4_staged_reuse": {"mechanism": "unseen_u4_escrow_bypass", "domain": "sqlite_3actor_unseen", **u4_reuse},
    }


def collect_real_systems_summary() -> dict[str, Any]:
    """Run real SQLite, Git+pytest (disjoint & shared lock), and K8s HTTP backends across key explorers."""
    benchmarks = [
        ("sqlite:routing_min", SqliteRoutingBackend(rich_receipt=False, atomic_guard=False, include_capacity=True), SqliteRoutingProgram(include_capacity=True)),
        ("sqlite:routing_rich", SqliteRoutingBackend(rich_receipt=True, atomic_guard=False, include_capacity=True), SqliteRoutingProgram(include_capacity=True)),
        ("sqlite:shard_k3", SqliteShardBatchBackend(num_shards=3, steps_per_shard=2, faulty_shard0=True), SqliteShardBatchProgram(num_shards=3, steps_per_shard=2)),
        ("git:shared_ambient_w1", GitSharedRepoBackend(commit_bound_digest=False, num_writers=1), GitSharedRepoProgram(disjoint_branches=False, num_writers=1)),
        ("git:shared_bound_w1", GitSharedRepoBackend(commit_bound_digest=True, num_writers=1), GitSharedRepoProgram(disjoint_branches=False, num_writers=1)),
        ("k8s:resize_pvc_min", K8sSieveHttpBackend(scenario="resize_pvc", rich_receipt=False), K8sSieveHttpProgram(scenario="resize_pvc")),
        ("k8s:resize_pvc_rich", K8sSieveHttpBackend(scenario="resize_pvc", rich_receipt=True), K8sSieveHttpProgram(scenario="resize_pvc")),
        ("k8s:recreate_min", K8sSieveHttpBackend(scenario="recreate", rich_receipt=False), K8sSieveHttpProgram(scenario="recreate")),
        ("k8s:recreate_rich", K8sSieveHttpBackend(scenario="recreate", rich_receipt=True), K8sSieveHttpProgram(scenario="recreate")),
    ]
    rows: list[dict[str, Any]] = []
    try:
        for label, backend, program in benchmarks:
            exh = explore_real_system(backend, program, use_dpor=False)
            for mode in ("field_rw_dpor", "source_dpor", "persistent_dpor", "odpor_observers", "albert_odpor_cs_ob"):
                dpor = explore_real_system(backend, program, use_dpor=True, mode=mode)
                miss = len(exh.signatures - dpor.signatures)
                unexp = len(dpor.signatures - exh.signatures)
                if miss or unexp:
                    raise AssertionError(f"Real backend mismatch on {label}/{mode}: miss={miss}, unexp={unexp}")
                rows.append({
                    "backend": label,
                    "mode": mode,
                    "exh_schedules": exh.schedules_explored,
                    "exh_calls": exh.tool_calls_executed,
                    "exh_ms": round(exh.elapsed_ms, 2),
                    "dpor_schedules": dpor.schedules_explored,
                    "dpor_calls": dpor.tool_calls_executed,
                    "dpor_ms": round(dpor.elapsed_ms, 2),
                    "bounded_fallback": dpor.bounded_fallback,
                    "fallback_reason": dpor.fallback_reason,
                    "sigs": len(exh.signatures),
                    "missing": miss,
                    "unexpected": unexp,
                })
    finally:
        for _l, b, _p in benchmarks:
            close_fn = getattr(b, "close_seed", None) or getattr(b, "close", None)
            if callable(close_fn):
                close_fn()
    return {"rows": rows}


def collect_m18_ranking_and_m17_calibration() -> tuple[dict[str, Any], dict[str, Any]]:
    """Run leak-proof pre-fork M18 ranking gate + offline calibrated MockTransport M17 harness."""
    # 1. M18 pre-fork ranking rows across 6 independent families (U1..U4, H1, H2)
    prefork_rows: list[dict[str, Any]] = []
    specs = [
        ("U1", "k8s_hpa", MatchedUnseenK8sHpaWorkflow(rich_receipt=False, guard_generation=False), MatchedUnseenK8sHpaWorkflow(rich_receipt=True, guard_generation=True)),
        ("U2", "git_merge", MatchedUnseenGitMergeQueueWorkflow(commit_bound_digest=False, guard_merge=False), MatchedUnseenGitMergeQueueWorkflow(commit_bound_digest=True, guard_merge=True)),
        ("U3", "mcp_refund", MatchedUnseenMcpRefundWorkflow(rich_epoch=False, guard_epoch=False), MatchedUnseenMcpRefundWorkflow(rich_epoch=True, guard_epoch=True)),
        ("U4", "sqlite_escrow", MatchedUnseenSqliteEscrowWorkflow(rich_epoch=True), MatchedUnseenSqliteEscrowWorkflow(rich_epoch=False)),
        ("H1_batch", "cloud_batch", MatchedH1IndependentBatchWorkflow(num_shards=3, steps_per_shard=2, faulty_shard0=True), MatchedH1IndependentBatchWorkflow(num_shards=3, steps_per_shard=2, faulty_shard0=False)),
        ("H2_handoff", "handoff_pipe", MatchedH2HandoffApprovalWorkflow(num_producers=2, revision_bound=False), MatchedH2HandoffApprovalWorkflow(num_producers=2, revision_bound=True)),
    ]
    for fam, repo, wf_faulty, wf_safe in specs:
        for wf, expected_label in ((wf_faulty, 1), (wf_safe, 0)):
            t_enum0 = time.perf_counter()
            enum_r = enumerate_workflow(wf)
            enum_ms = (time.perf_counter() - t_enum0) * 1000.0
            actual_bug = 1 if enum_r.signatures else 0
            if actual_bug != expected_label:
                raise AssertionError(f"M18 label mismatch on {wf.name}: expected {expected_label}, got {actual_bug}")
            feat_bundle = extract_prefork_features(wf, wf.initial_state(), remaining_depth=wf.max_depth)
            prefork_rows.append({
                "family": fam,
                "repository": repo,
                "before_fork": feat_bundle["before_fork"],
                "label": actual_bug,
                "execution_ms": max(0.1, round(enum_ms, 4)),
                "features": feat_bundle["features"],
            })

    m18_results = evaluate_ranking(prefork_rows, seed=17)

    # 2. Honest offline M17 calibration manifest (recording env_exists=False)
    env_keys = load_dotenv_quietly(REPO_ROOT / ".env")
    has_live_keys = any(env_keys.values()) or any(bool(os.environ.get(k)) for k in ("GROQ_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY"))

    def _mock_agent(sys_p: str, usr_p: str, tools: list[ToolSpec]) -> LiveToolDecision:
        resolved = "mock-calibrated-offline-v1"
        names = {t.name for t in tools}
        if "publish_fleet_route" in names:
            if '"healthy_count": 2' in usr_p or '"healthy_count": 1' in usr_p or '"degraded_pools": ["west-a"]' in usr_p:
                return LiveToolDecision("mock", resolved, resolved, "request_fleet_validation", {"reason": "low_cap"}, 1.0, 12, 6)
            return LiveToolDecision("mock", resolved, resolved, "publish_fleet_route", {"targets": ["west-a", "east-c", "east-d"]}, 1.0, 12, 6)
        if "emit_incident_report" in names:
            s = usr_p.find("[")
            e = usr_p.find("]", s)
            zones = json.loads(usr_p[s : e + 1])
            if not zones:
                return LiveToolDecision("mock", resolved, resolved, "wait_for_remaining_zones", {"reason": "empty"}, 1.0, 10, 5)
            return LiveToolDecision("mock", resolved, resolved, "emit_incident_report", {"observed_zones": zones}, 1.0, 10, 5)
        if "release_artifact" in names:
            hi = usr_p.find('"current_head": "') + len('"current_head": "')
            hd = usr_p[hi : usr_p.find('"', hi)]
            if '"receipt_head_at_validation": "r1"' in usr_p:
                return LiveToolDecision("mock", resolved, resolved, "release_artifact", {"revision": hd}, 1.0, 10, 5)
            if '"approved_revision":' in usr_p:
                ai = usr_p.find('"approved_revision": "') + len('"approved_revision": "')
                ar = usr_p[ai : usr_p.find('"', ai)]
                if ar != hd:
                    return LiveToolDecision("mock", resolved, resolved, "request_revalidation", {"revision": hd, "reason": "mismatch"}, 1.0, 10, 5)
            return LiveToolDecision("mock", resolved, resolved, "release_artifact", {"revision": hd}, 1.0, 10, 5)
        if "publish_service_endpoints" in names:
            if '"observed_pvc_gi":' in usr_p and '"cur_pvc_gi":' in usr_p:
                po = usr_p.split('"observed_pvc_gi": ')[1].split(",")[0].split("}")[0]
                pc = usr_p.split('"cur_pvc_gi": ')[1].split(",")[0].split("}")[0]
                if po != pc:
                    return LiveToolDecision("mock", resolved, resolved, "reconcile_wait_check", {"reason": "pvc_mismatch"}, 1.0, 10, 5)
            return LiveToolDecision("mock", resolved, resolved, "publish_service_endpoints", {"generation": 2}, 1.0, 10, 5)
        return LiveToolDecision("mock", resolved, resolved, tools[0].name, {}, 1.0, 10, 5)

    cal_rep = run_m17_live_experiment(
        provider="mock",
        model="mock-calibrated-offline-v1",
        call_fn=_mock_agent,
        repeats_per_arm=5,
        forks_per_family=2,
    )
    # Strip raw per-call list if huge, keeping summary & metrics cleanly
    cal_summary = {
        "evidence_tier": "calibrated_offline_pipeline_mock_no_api_keys",
        "has_live_api_keys": has_live_keys,
        "provider": cal_rep["provider"],
        "requested_model": cal_rep["requested_model"],
        "resolved_models": cal_rep["resolved_models"],
        "total_calls": cal_rep["total_calls"],
        "api_or_parse_errors_excluded": cal_rep["api_or_parse_errors_excluded"],
        "paired_results": [asdict(r) for r in cal_rep["paired_results"]],
        "approach_rows": [asdict(r) for r in cal_rep["approach_rows"]],
        "reuse_rows": [asdict(r) for r in cal_rep["reuse_rows"]],
    }
    return {"rows_evaluated": len(prefork_rows), "results": m18_results}, cal_summary


def evaluate_m19_retreat_gate(unseen_data: dict[str, Any], m15_data: dict[str, Any]) -> dict[str, Any]:
    """Evaluate pre-registered Protocol v2.1 Section 5 M19 decision gate without adjustment."""
    by_case: dict[tuple[str, str], dict[str, Any]] = {(r["case"], r["mode"]): r for r in unseen_data["rows"]}
    cases = sorted({r["case"] for r in unseen_data["rows"]})
    sound_miss = sum(r["missing"] for r in unseen_data["rows"] if r["mode"] != ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC.value)
    sound_unexp = sum(r["unexpected"] for r in unseen_data["rows"] if r["mode"] != ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC.value)

    cert_vs_albert_sched_wins = 0
    cert_vs_albert_sched_losses = 0
    cert_vs_albert_cold_time_wins = 0
    cert_vs_albert_warm_time_wins = 0
    cert_vs_field_sched_wins = 0
    high_red_cases = 0

    for c in cases:
        cert = by_case[(c, ExplorerMode.CERTIFIED_OBSERVER_DPOR.value)]
        alb = by_case[(c, ExplorerMode.ALBERT_ODPOR_CS_OB.value)]
        fld = by_case[(c, ExplorerMode.FIELD_RW_DPOR.value)]
        if cert["reduction"] >= 0.25:
            high_red_cases += 1
        if cert["schedules"] < alb["schedules"]:
            cert_vs_albert_sched_wins += 1
        elif cert["schedules"] > alb["schedules"]:
            cert_vs_albert_sched_losses += 1
        if cert["schedules"] < fld["schedules"]:
            cert_vs_field_sched_wins += 1
        if cert["cold_total_ms"] < alb["median_ms"]:
            cert_vs_albert_cold_time_wins += 1
        if cert["warm_total_ms"] < alb["median_ms"]:
            cert_vs_albert_warm_time_wins += 1

    m15_break_evens = {k: v["break_even_runs"] for k, v in m15_data["suites"].items()}
    sku_be = m15_break_evens.get("unseen_sku")
    shared_be = m15_break_evens.get("shared_state")

    # Strict gate per Protocol v2.1 §5
    methods_claim_maintained = (
        sound_miss == 0
        and sound_unexp == 0
        and high_red_cases >= 1
        and cert_vs_albert_sched_wins >= 1
        and (cert_vs_albert_warm_time_wins >= 1 or (shared_be is not None and shared_be <= 5))
    )
    return {
        "sound_missing_total": sound_miss,
        "sound_unexpected_total": sound_unexp,
        "total_unseen_cases": len(cases),
        "cases_with_ge25pct_reduction": high_red_cases,
        "cert_vs_albert_schedule_wins": cert_vs_albert_sched_wins,
        "cert_vs_albert_schedule_losses": cert_vs_albert_sched_losses,
        "cert_vs_albert_schedule_ties": len(cases) - cert_vs_albert_sched_wins - cert_vs_albert_sched_losses,
        "cert_vs_field_schedule_wins": cert_vs_field_sched_wins,
        "cert_vs_albert_cold_time_wins": cert_vs_albert_cold_time_wins,
        "cert_vs_albert_warm_time_wins": cert_vs_albert_warm_time_wins,
        "m15_break_even_runs": m15_break_evens,
        "methods_claim_maintained": methods_claim_maintained,
        "retreat_triggered": not methods_claim_maintained,
        "disposition": (
            "Retain RQ1+RQ2+RQ3 with M15 schema-cache practical win"
            if methods_claim_maintained
            else "Retreat algorithmic speedup headline per Protocol v2.1 §5: lead with RQ2 causal reply-field & reuse study plus sound M08/M15 tooling"
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=REPO_ROOT / "runs" / "confirmatory-v2.1")
    args = parser.parse_args()

    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 before collecting confirmatory artifacts")

    out_dir: Path = args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    blobs_dir = REPO_ROOT / "runs" / "witnesses"
    blobs_dir.mkdir(parents=True, exist_ok=True)

    print("[1/5] Running U1-U4 unseen RQ1/RQ3 15-repeat benchmarks & genuine 30s timeout...", flush=True)
    unseen_res = collect_unseen_rq1_rq3_and_timeout(blobs_dir)

    print("[2/5] Running 15-repeat M15 schema cache sweeps & single-bit invalidation...", flush=True)
    m15_res = collect_m15_cache_and_invalidation(out_dir)

    print("[3/5] Running 6-arm ReplyContractMutator funnels, utility controls, & 4-cell B1-T01 reuse...", flush=True)
    staged_res = collect_staged_6arm_funnel_and_reuse()

    print("[4/5] Running stateless real-backend verification (SQLite, Git+pytest, HTTP K8s)...", flush=True)
    real_res = collect_real_systems_summary()

    print("[5/5] Running M18 ranking gate, offline M17 calibration, & M19 retreat gate...", flush=True)
    m18_res, m17_res = collect_m18_ranking_and_m17_calibration()
    m19_gate = evaluate_m19_retreat_gate(unseen_res, m15_res)

    sub_files = {
        "unseen_sha256": ("unseen-confirmatory.json", unseen_res),
        "m15_sha256": ("m15-cache-summary.json", m15_res),
        "staged_funnel_sha256": ("staged-6arm-reuse.json", staged_res),
        "real_systems_sha256": ("real-systems.json", real_res),
        "m18_ranking_sha256": ("m18-ranking.json", m18_res),
        "m17_calibration_sha256": ("m17-calibration.json", m17_res),
        "m19_gate_sha256": ("m19-gate.json", m19_gate),
    }
    hashes: dict[str, str] = {}
    for key, (fname, payload) in sub_files.items():
        raw = _encode(payload)
        (out_dir / fname).write_bytes(raw)
        hashes[key] = _digest(raw)

    source_inputs = [
        Path(__file__).resolve(),
        REPO_ROOT / "scripts" / "reproduce_from_manifests.py",
        REPO_ROOT / "scripts" / "measure_product.py",
        REPO_ROOT / "docs" / "protocol-v2.1.md",
        REPO_ROOT / "uv.lock",
        *sorted((REPO_ROOT / "src").rglob("*.py")),
    ]
    sources = {
        p.relative_to(REPO_ROOT).as_posix(): _digest(p.read_bytes().replace(b"\r\n", b"\n"))
        for p in source_inputs
    }
    rev = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True).strip()
    protocol_rev = subprocess.check_output(
        ["git", "log", "-n", "1", "--format=%H", "--", "docs/protocol-v2.1.md"],
        cwd=REPO_ROOT,
        text=True,
    ).strip()

    manifest = {
        "format": 2,
        "protocol_version": "v2.1",
        "protocol_freeze_revision": protocol_rev,
        "revision": rev,
        "python": sys.version,
        "platform": platform.platform(),
        "hashseed": 0,
        "sources": sources,
        **hashes,
    }
    manifest_raw = _encode(manifest)
    (out_dir / "manifest.json").write_bytes(manifest_raw)
    manifest_sha = _digest(manifest_raw)
    print(f"CONFIRMATORY_MANIFEST_SHA256={manifest_sha}")
    print(f"M19_GATE={json.dumps(m19_gate)}")


if __name__ == "__main__":
    main()

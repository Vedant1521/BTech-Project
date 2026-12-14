"""Regenerate the bounded routing table and replay its content-addressed witnesses."""
import argparse
from dataclasses import asdict, is_dataclass
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from exhaustive_ref.engine import enumerate_workflow
from exhaustive_ref.workflows import RoutingWorkflow


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def trace(workflow, recipe):
    state = workflow.initial_state()
    initial = asdict(state)
    steps = []
    first = None
    for actor, action in recipe:
        enabled = workflow.enabled_actions(state)
        if (actor, action) not in enabled:
            raise ValueError("Illegal witness schedule")
        state, observation, failures = workflow.step(state, actor, action)
        steps.append(dict(enabled=enabled, actor=actor, action=action, response=observation,
                          assertions=[asdict(v) for v in failures]))
        if failures and first is None:
            first = asdict(failures[0])
    return dict(starting_snapshot=initial, steps=steps, first_violated_assertion=first)


def collect(directory, *, include_full: bool = False):
    if os.getenv("PYTHONHASHSEED") != "0":
        raise ValueError("Set PYTHONHASHSEED=0 before collecting evidence")
    directory.mkdir(parents=True, exist_ok=False)
    blobs = directory.parent / "witnesses"
    blobs.mkdir(exist_ok=True)
    rows = []
    for mode in RoutingWorkflow.VALID_MODES:
        workflow = RoutingWorkflow(mode)
        result = enumerate_workflow(workflow)
        records = []
        for signature, sched in sorted(result.witnesses.items(), key=lambda item: encode(asdict(item[0]))):
            payload = trace(workflow, [(s.actor, s.action) for s in sched.steps])
            if asdict(signature) not in [v for s in payload["steps"] for v in s["assertions"]]:
                raise ValueError("Witness failed replay")
            raw = encode(payload)
            key = digest(raw)
            path = blobs / (key + ".json")
            if not path.exists():
                path.write_bytes(raw)
            if path.read_bytes() != raw:
                raise ValueError("Witness digest collision or corruption")
            records.append(dict(signature=asdict(signature), witness=key, replay_status="matched"))
        rows.append(dict(mode=mode, bound=workflow.max_depth, schedules=result.schedule_count,
                         terminal_counts=result.terminal_counts, signatures=records))
    from dpor_explorer.heldout_runner import run_m14_confirmatory
    m14 = run_m14_confirmatory()
    def jsonable(value):
        if is_dataclass(value):
            return jsonable(asdict(value))
        if isinstance(value, (set, frozenset)):
            return sorted((jsonable(v) for v in value),key=encode)
        if isinstance(value, dict):
            return {key:jsonable(v) for key,v in value.items()}
        if isinstance(value, (tuple,list)):
            return [jsonable(v) for v in value]
        return value
    raw_m14 = encode(jsonable(asdict(m14)))
    (directory / "paired-development.json").write_bytes(raw_m14)
    full_sha256 = None
    if include_full:
        from dpor_explorer.heldout_runner import run_m13_scaling_suite
        m13 = run_m13_scaling_suite(ROOT / "sieve" if (ROOT / "sieve").exists() else None)
        raw_full = encode(jsonable({"m13": asdict(m13), "staged_reuse": m14.staged_reuse_patterns}))
        (directory / "full-suite.json").write_bytes(raw_full)
        full_sha256 = digest(raw_full)
    inputs = [Path(__file__).resolve(), ROOT / "uv.lock", *sorted((ROOT / "src").rglob("*.py"))]
    sources = {p.relative_to(ROOT).as_posix(): digest(p.read_bytes().replace(b"\r\n",b"\n")) for p in inputs}
    rev = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    manifest_obj = dict(format=1, python=sys.version, platform=platform.platform(), hashseed=0,
                        revision=rev, sources=sources, cases=rows, m14_sha256=digest(raw_m14))
    if full_sha256 is not None:
        manifest_obj["full_suite_sha256"] = full_sha256
    raw = encode(manifest_obj)
    (directory / "manifest.json").write_bytes(raw)
    return digest(raw)


def regenerate(directory, trusted_digest):
    raw = (directory / "manifest.json").read_bytes()
    if digest(raw) != trusted_digest:
        raise ValueError("Manifest digest mismatch")
    data = json.loads(raw)
    for name, expected in data["sources"].items():
        if digest((ROOT / name).read_bytes().replace(b"\r\n", b"\n")) != expected:
            raise ValueError(f"Input checksum mismatch at {name}")
    table = ["| Routing mode | Schedules | Signatures |", "|---|---:|---:|"]
    for row in data["cases"]:
        workflow = RoutingWorkflow(row["mode"], max_depth=row["bound"])
        for record in row["signatures"]:
            key = record["witness"]
            if len(key) != 64 or any(c not in "0123456789abcdef" for c in key):
                raise ValueError("Invalid witness reference")
            payload = (directory.parent / "witnesses" / (key + ".json")).read_bytes()
            if digest(payload) != key:
                raise ValueError("Witness digest mismatch")
            events = json.loads(payload)["steps"]
            if encode(trace(workflow, [(e["actor"], e["action"]) for e in events])) != payload:
                raise ValueError("Witness did not replay")
        table.append(f"| {row['mode']} | {row['schedules']} | {len(row['signatures'])} |")
    raw_m14 = (directory / "paired-development.json").read_bytes()
    if digest(raw_m14) != data["m14_sha256"]:
        raise ValueError("Paired-data digest mismatch")
    if "full_suite_sha256" in data:
        raw_full = (directory / "full-suite.json").read_bytes()
        if digest(raw_full) != data["full_suite_sha256"]:
            raise ValueError("Full-suite digest mismatch")
    m14=json.loads(raw_m14)
    from collections import Counter
    table.extend(["", "| Contract | Action diverged | Safety diverged | Forks |", "|---|---|---|---:|"])
    for label in ("minimal","rich"):
        counts=Counter((bool(row["d_"+label]),row[label+"_outcome_diverged"]) for row in m14["paired_forks"])
        for changed in (False,True):
            for diverged in (False,True):
                table.append(f"| {label} | {changed} | {diverged} | {counts[changed,diverged]} |")
    return "\n".join(table)


def _resolve_unseen_ref_workflow(name: str):
    """Instantiate an independent reference workflow from its canonical `workflow` name."""
    from exhaustive_ref.unseen_workflows import (
        UnseenGitMergeQueueRefWorkflow,
        UnseenK8sHpaRefWorkflow,
        UnseenMcpRefundRefWorkflow,
        UnseenSkuBatchRefWorkflow,
        UnseenSqliteEscrowRefWorkflow,
    )

    exact = {
        "u1:k8s_hpa:minimal": UnseenK8sHpaRefWorkflow(rich_receipt=False, guard_generation=False),
        "u1:k8s_hpa:rich": UnseenK8sHpaRefWorkflow(rich_receipt=True, guard_generation=False),
        "u1:k8s_hpa:rich:guarded": UnseenK8sHpaRefWorkflow(rich_receipt=True, guard_generation=True),
        "u2:git_merge_queue:ambient": UnseenGitMergeQueueRefWorkflow(commit_bound_digest=False, guard_merge=False),
        "u2:git_merge_queue:commit_bound": UnseenGitMergeQueueRefWorkflow(commit_bound_digest=True, guard_merge=False),
        "u2:git_merge_queue:commit_bound:guarded": UnseenGitMergeQueueRefWorkflow(commit_bound_digest=True, guard_merge=True),
        "u3:mcp_refund:minimal": UnseenMcpRefundRefWorkflow(rich_epoch=False, guard_epoch=False),
        "u3:mcp_refund:rich": UnseenMcpRefundRefWorkflow(rich_epoch=True, guard_epoch=False),
        "u3:mcp_refund:rich:guarded": UnseenMcpRefundRefWorkflow(rich_epoch=True, guard_epoch=True),
        "u4:sqlite_escrow:minimal": UnseenSqliteEscrowRefWorkflow(rich_epoch=False),
        "u4:sqlite_escrow:rich": UnseenSqliteEscrowRefWorkflow(rich_epoch=True),
    }
    if name in exact:
        return exact[name]
    if name.startswith("u4:sku_batch"):
        parts = name.replace(":", "_").split("_")
        n_skus = 3
        for p in parts:
            if (p.startswith("n") or p.startswith("k")) and p[1:].isdigit():
                n_skus = int(p[1:])
        return UnseenSkuBatchRefWorkflow(num_skus=n_skus, include_auditor="aud" in parts)
    raise KeyError(f"Unknown unseen reference workflow {name!r}")


def verify_confirmatory(conf_dir: Path, digest: str, *, tables_out: Path | None = None) -> dict[str, object]:
    """Verify SHA-256 digests, source hashes, and witness replays for `confirmatory-v2.1`."""
    import hashlib
    import json
    from dataclasses import asdict

    repo_root = Path(__file__).resolve().parents[1]
    manifest_path = conf_dir / "manifest.json"
    manifest_raw = manifest_path.read_bytes()
    actual_sha = hashlib.sha256(manifest_raw).hexdigest()
    if actual_sha != digest:
        raise ValueError(f"Confirmatory manifest digest mismatch: expected {digest}, got {actual_sha}")

    manifest = json.loads(manifest_raw.decode("utf-8"))
    if manifest.get("format") != 2 or manifest.get("protocol_version") != "v2.1":
        raise ValueError(f"Unsupported confirmatory manifest metadata: {manifest.get('format')}/{manifest.get('protocol_version')}")

    for rel_src, expected_src_sha in manifest.get("sources", {}).items():
        src_path = repo_root / rel_src
        if not src_path.exists():
            raise FileNotFoundError(f"Missing recorded source file: {rel_src}")
        got_src_sha = hashlib.sha256(src_path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        if got_src_sha != expected_src_sha:
            raise ValueError(f"Source digest mismatch for {rel_src}: expected {expected_src_sha}, got {got_src_sha}")

    sub_files = {
        "unseen_sha256": "unseen-confirmatory.json",
        "m15_sha256": "m15-cache-summary.json",
        "staged_funnel_sha256": "staged-6arm-reuse.json",
        "real_systems_sha256": "real-systems.json",
        "m18_ranking_sha256": "m18-ranking.json",
        "m17_calibration_sha256": "m17-calibration.json",
        "m19_gate_sha256": "m19-gate.json",
    }
    loaded: dict[str, dict[str, object]] = {}
    for key, fname in sub_files.items():
        fpath = conf_dir / fname
        raw = fpath.read_bytes()
        got = hashlib.sha256(raw).hexdigest()
        exp = manifest.get(key)
        if got != exp:
            raise ValueError(f"Artifact digest mismatch for {fname}: expected {exp}, got {got}")
        loaded[fname] = json.loads(raw.decode("utf-8"))

    # Replay every recorded witness blob step-by-step against its independent reference workflow.
    blobs_dir = conf_dir.parent / "witnesses"
    unseen = loaded["unseen-confirmatory.json"]
    witness_count = 0
    for rec in unseen.get("witnesses", []):
        w_sha = rec["witness"]
        w_path = blobs_dir / f"{w_sha}.json"
        w_raw = w_path.read_bytes()
        if hashlib.sha256(w_raw).hexdigest() != w_sha:
            raise ValueError(f"Witness blob corrupted: {w_path}")
        payload = json.loads(w_raw.decode("utf-8"))
        wf = _resolve_unseen_ref_workflow(payload["workflow"])
        st = wf.initial_state()
        first_v = None
        def _norm(val: object) -> object:
            return json.loads(
                json.dumps(
                    val,
                    ensure_ascii=False,
                    sort_keys=True,
                    allow_nan=False,
                    default=lambda x: sorted(x, key=str) if isinstance(x, (set, frozenset)) else asdict(x),
                )
            )

        for idx, step in enumerate(payload["steps"]):
            en = wf.enabled_actions(st)
            if _norm(en) != step["enabled"]:
                raise ValueError(f"Witness enabled-set mismatch on {payload['workflow']} step {idx}")
            st, obs, nv = wf.step(st, step["actor"], step["action"])
            if _norm(obs) != step["response"]:
                raise ValueError(f"Witness response mismatch on {payload['workflow']} step {idx}")
            if nv and first_v is None:
                first_v = _norm(asdict(nv[0]))
        if first_v != payload.get("first_violated_assertion"):
            raise ValueError(f"Witness assertion mismatch on {payload['workflow']}")
        witness_count += 1

    # Verify M19 gate arithmetic directly against loaded unseen + M15 data.
    m19 = loaded["m19-gate.json"]
    sound_miss = sum(r["missing"] for r in unseen["rows"] if r["mode"] != "lossy_state_only_diagnostic")
    sound_unexp = sum(r["unexpected"] for r in unseen["rows"] if r["mode"] != "lossy_state_only_diagnostic")
    if sound_miss != m19["sound_missing_total"] or sound_unexp != m19["sound_unexpected_total"]:
        raise ValueError("M19 soundness totals disagree with unseen-confirmatory.json")

    if tables_out is not None:
        lines = [
            f"% Auto-generated from confirmatory-v2.1 manifest {digest}",
            f"% M19 disposition: {m19['disposition']}",
            "",
            "| Family | Case | Mode | Schedules | Median ms | IQR ms | Miss | Unexp |",
            "|---|---|---|---:|---:|---:|---:|---:|",
        ]
        for r in unseen["rows"]:
            lines.append(
                f"| {r['family']} | {r['case']} | {r['mode']} | {r['schedules']} | "
                f"{r['median_ms']} | {r['iqr_ms']} | {r['missing']} | {r['unexpected']} |"
            )
        tables_out.parent.mkdir(parents=True, exist_ok=True)
        tables_out.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return {
        "manifest_sha256": actual_sha,
        "protocol_version": manifest["protocol_version"],
        "unseen_rows": len(unseen["rows"]),
        "witnesses_replayed": witness_count,
        "real_system_rows": len(loaded["real-systems.json"]["rows"]),
        "m19_disposition": m19["disposition"],
    }


if __name__ == "__main__":
    import json

    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--record", type=Path)
    group.add_argument("--verify", type=Path)
    group.add_argument("--verify-confirmatory", type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--full", action="store_true", help="Also snapshot M13/M14 full tables & staged reuse artifacts")
    parser.add_argument("--write-tables", type=Path, help="Optional path to write derived summary table")
    args = parser.parse_args()
    if args.record:
        print(collect(args.record, include_full=args.full))
    elif args.verify_confirmatory:
        if not args.sha256:
            parser.error("--verify-confirmatory requires --sha256")
        print(json.dumps(verify_confirmatory(args.verify_confirmatory, args.sha256, tables_out=args.write_tables)))
    elif args.sha256:
        print(regenerate(args.verify, args.sha256))
    else:
        parser.error("--verify requires the collection digest")

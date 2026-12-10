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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--record", type=Path)
    group.add_argument("--verify", type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--full", action="store_true", help="Also snapshot M13/M14 full tables & staged reuse artifacts")
    args = parser.parse_args()
    if args.record:
        print(collect(args.record, include_full=args.full))
    elif args.sha256:
        print(regenerate(args.verify, args.sha256))
    else:
        parser.error("--verify requires the collection digest")

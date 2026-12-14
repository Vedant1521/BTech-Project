"""Tests for confirmatory-v2.1 manifest verification, witness replay, and tamper rejection."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
for _p in (REPO_ROOT / "src", REPO_ROOT / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from exhaustive_ref.engine import enumerate_workflow
from exhaustive_ref.unseen_workflows import UnseenK8sHpaRefWorkflow, UnseenSkuBatchRefWorkflow
from reproduce_from_manifests import _resolve_unseen_ref_workflow, verify_confirmatory


def _enc(obj: object) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


class ConfirmatoryManifestTests(unittest.TestCase):
    def _build_fixture(self, root: Path) -> tuple[Path, str, Path]:
        conf_dir = root / "confirmatory-v2.1"
        witness_dir = root / "witnesses"
        conf_dir.mkdir(parents=True, exist_ok=True)
        witness_dir.mkdir(parents=True, exist_ok=True)

        wf = UnseenK8sHpaRefWorkflow(rich_receipt=False, guard_generation=False)
        enum_r = enumerate_workflow(wf)
        witness_records = []
        w_path = None
        for sig, sched in sorted(enum_r.witnesses.items(), key=lambda kv: str(kv[0])):
            st = wf.initial_state()
            steps = []
            first_v = None
            for stp in sched.steps:
                en = wf.enabled_actions(st)
                st, obs, nv = wf.step(st, stp.actor, stp.action)
                steps.append({
                    "enabled": [list(x) for x in en],
                    "actor": stp.actor,
                    "action": stp.action,
                    "response": obs,
                    "assertions": [asdict(v) for v in nv],
                })
                if nv and first_v is None:
                    first_v = asdict(nv[0])
            w_raw = _enc({"family": "U1", "workflow": wf.name, "steps": steps, "first_violated_assertion": first_v})
            w_sha = _sha(w_raw)
            w_path = witness_dir / f"{w_sha}.json"
            w_path.write_bytes(w_raw)
            witness_records.append({"family": "U1", "workflow": wf.name, "signature": asdict(sig), "witness": w_sha})

        assert w_path is not None
        sub = {
            "unseen_sha256": (
                "unseen-confirmatory.json",
                {
                    "rows": [
                        {
                            "family": "U1",
                            "case": wf.name,
                            "mode": "certified_observer_dpor",
                            "schedules": 6,
                            "median_ms": 1.0,
                            "iqr_ms": 0.1,
                            "missing": 0,
                            "unexpected": 0,
                        }
                    ],
                    "witnesses": witness_records,
                },
            ),
            "m15_sha256": ("m15-cache-summary.json", {"suites": {}}),
            "staged_funnel_sha256": ("staged-6arm-reuse.json", {}),
            "real_systems_sha256": ("real-systems.json", {"rows": []}),
            "m18_ranking_sha256": ("m18-ranking.json", {"rows": []}),
            "m17_calibration_sha256": ("m17-calibration.json", {"evidence_tier": "calibrated_offline_pipeline_mock_no_api_keys"}),
            "m19_gate_sha256": (
                "m19-gate.json",
                {
                    "sound_missing_total": 0,
                    "sound_unexpected_total": 0,
                    "disposition": "test",
                },
            ),
        }
        hashes: dict[str, str] = {}
        for key, (fname, payload) in sub.items():
            raw = _enc(payload)
            (conf_dir / fname).write_bytes(raw)
            hashes[key] = _sha(raw)

        proto = REPO_ROOT / "docs" / "protocol-v2.1.md"
        manifest = {
            "format": 2,
            "protocol_version": "v2.1",
            "sources": {"docs/protocol-v2.1.md": _sha(proto.read_bytes().replace(b"\r\n", b"\n"))},
            **hashes,
        }
        m_raw = _enc(manifest)
        (conf_dir / "manifest.json").write_bytes(m_raw)
        return conf_dir, _sha(m_raw), w_path

    def test_verify_confirmatory_witness_replay_and_tamper_rejection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            conf_dir, digest, w_path = self._build_fixture(Path(tmp))
            tables = Path(tmp) / "tables.md"
            summary = verify_confirmatory(conf_dir, digest, tables_out=tables)
            self.assertEqual(summary["manifest_sha256"], digest)
            self.assertEqual(summary["witnesses_replayed"], 1)
            self.assertIn("u1:k8s_hpa:minimal", tables.read_text(encoding="utf-8"))
            self.assertEqual(_resolve_unseen_ref_workflow("u4:sku_batch_n3_aud").name, UnseenSkuBatchRefWorkflow(num_skus=3, include_auditor=True).name)
            self.assertEqual(_resolve_unseen_ref_workflow("u4:sku_batch_n4_noaud").name, UnseenSkuBatchRefWorkflow(num_skus=4, include_auditor=False).name)

            # CLI invocation must succeed identically.
            proc = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "scripts" / "reproduce_from_manifests.py"),
                    "--verify-confirmatory",
                    str(conf_dir),
                    "--sha256",
                    digest,
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(json.loads(proc.stdout)["manifest_sha256"], digest)

            # 1-byte tamper in witness blob rejects cleanly.
            orig_w = w_path.read_bytes()
            w_path.write_bytes(orig_w[:-1] + (b"X" if orig_w[-1:] != b"X" else b"Y"))
            with self.assertRaises(ValueError):
                verify_confirmatory(conf_dir, digest)
            w_path.write_bytes(orig_w)

            # 1-byte tamper in artifact file rejects cleanly.
            unseen_p = conf_dir / "unseen-confirmatory.json"
            orig_u = unseen_p.read_bytes()
            unseen_p.write_bytes(orig_u + b" ")
            with self.assertRaises(ValueError):
                verify_confirmatory(conf_dir, digest)
            unseen_p.write_bytes(orig_u)

            # Wrong manifest digest rejects cleanly.
            with self.assertRaises(ValueError):
                verify_confirmatory(conf_dir, "0" * 64)


if __name__ == "__main__":
    unittest.main()

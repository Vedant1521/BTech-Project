from pathlib import Path
import os
import sys
import tempfile
import unittest
import subprocess

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from reproduce_from_manifests import regenerate


class WitnessIntegrity(unittest.TestCase):
    def test_one_byte_witness_tamper_breaks_reproduction(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "run"
            args=[sys.executable,str(ROOT/"scripts"/"reproduce_from_manifests.py"),"--record",str(directory)]
            key=subprocess.check_output(args,env={**os.environ,"PYTHONHASHSEED":"0"},text=True).strip()
            self.assertIn("| unchecked | 3 | 1 |", regenerate(directory, key))
            path = next((directory.parent / "witnesses").glob("*.json"))
            data = bytearray(path.read_bytes())
            data[len(data)//2] ^= 1
            path.write_bytes(data)
            with self.assertRaisesRegex(ValueError, "Witness digest mismatch"):
                regenerate(directory, key)

    def test_full_manifest_collection_and_tamper_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "full_run"
            args = [sys.executable, str(ROOT / "scripts" / "reproduce_from_manifests.py"), "--record", str(directory), "--full"]
            key = subprocess.check_output(args, env={**os.environ, "PYTHONHASHSEED": "0"}, text=True).strip()
            output = regenerate(directory, key)
            self.assertIn("| unchecked | 3 | 1 |", output)
            full_path = directory / "full-suite.json"
            self.assertTrue(full_path.exists())
            data = bytearray(full_path.read_bytes())
            data[len(data) // 2] ^= 1
            full_path.write_bytes(bytes(data))
            with self.assertRaisesRegex(ValueError, "Full-suite digest mismatch"):
                regenerate(directory, key)

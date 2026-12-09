import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.verify_findings import digest, verify


class EvidenceIntegrity(unittest.TestCase):
    def test_one_byte_change_is_detected(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            output = root / "run.txt"
            output.write_bytes(b"ok")
            raw = json.dumps({"checks": [{"file": output.name, "sha256": digest(b"ok"), "exit_code": 0}]}).encode()
            (root / "manifest.json").write_bytes(raw)
            verify(root, digest(raw))
            output.write_bytes(b"oK")
            with self.assertRaisesRegex(ValueError, "Output digest"):
                verify(root, digest(raw))
            (root / "manifest.json").write_bytes(raw + b" ")
            with self.assertRaisesRegex(ValueError, "Manifest digest"):
                verify(root, digest(raw))

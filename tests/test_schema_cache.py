from dataclasses import fields, replace
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from dpor_explorer.product import Instruction, LocalProduct
from dpor_explorer.schema_cache import contract, PairCache, certify_product, check_projection


class SchemaCache(unittest.TestCase):
    def test_cold_warm_and_each_dependency_bit(self):
        machine = LocalProduct("pair", {a: (Instruction("x"),) for a in ("a", "b", "c")})
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "rules.db"
            cache = PairCache(db)
            self.assertEqual(certify_product(machine, cache), (set(machine.actors), 1, 0))
            self.assertEqual(certify_product(machine, PairCache(db)), (set(machine.actors), 0, 1))
            self.assertEqual(certify_product(machine), (set(machine.actors), 1, 0))
            key = contract(*machine.programs[:2])
            for field in fields(key):
                data = bytearray(getattr(key, field.name))
                data[0] ^= 1
                changed = replace(key, **{field.name: bytes(data)})
                self.assertIsNone(cache.lookup(changed.digest()), field.name)
                calls={"steps":0}
                compute=lambda:check_projection(*machine.programs[:2],calls)
                self.assertEqual(cache.resolve(changed.digest(),compute),(True,False))
                self.assertGreater(calls["steps"],0)
                self.assertEqual(cache.resolve(changed.digest(),compute),(True,True))

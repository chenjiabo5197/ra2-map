"""Byte-for-byte regression hashes for the three shipped variants.

Any refactor that changes generated map content (layout, objects, triggers,
overlay, compression output) must update these hashes deliberately.
"""
import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from missions.snow_echo import Mission, generate
from missions.south_bay import SouthBay
from missions.grand_bay import GrandBay

GOLDEN = {
    'default': ('f86547489e7b1ce7a1e3f04c45817532105e30fde3b18dfa78074a792033a5c4', 130779),
    'defense': ('1daabce19de47dc0bee3625ff878b8b8c025da463af76e29e2d4fbe559de87d5', 132617),
    'large': ('040e045f31976a51a2949872a6a48d3a2acf3da1395e28c73a772c02c50f559a', 487948),
}


class GoldenTest(unittest.TestCase):
    def test_variant_outputs_unchanged(self):
        with TemporaryDirectory() as folder:
            for name, cls in (('default', Mission), ('defense', SouthBay), ('large', GrandBay)):
                with self.subTest(variant=name):
                    path = Path(folder) / f'{name}.map'
                    generate(path, cls)
                    data = path.read_bytes()
                    expected = GOLDEN[name]
                    self.assertEqual((hashlib.sha256(data).hexdigest(), len(data)), expected)


if __name__ == '__main__':
    unittest.main(verbosity=2)

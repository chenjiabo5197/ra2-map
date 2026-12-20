"""Byte-for-byte regression hashes for the three shipped variants.

Any refactor that changes generated map content (layout, objects, triggers,
overlay, compression output) must update these hashes deliberately.
"""
import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from missions.registry import VARIANTS, for_class, select
from missions.snow_echo import generate
from missions.grand_bay import GrandBay
from missions.south_bay import SouthBay

GOLDEN = {
    'default': ('f86547489e7b1ce7a1e3f04c45817532105e30fde3b18dfa78074a792033a5c4', 130779),
    'defense': ('1daabce19de47dc0bee3625ff878b8b8c025da463af76e29e2d4fbe559de87d5', 132617),
    'large': ('4a642f24e921a37fa8eae0ad2d1c54a8e26795d41b7857a78567c74d8e4ff430', 505016),
}


class GoldenTest(unittest.TestCase):
    def test_variant_selection(self):
        self.assertEqual([select().key, select(defense=True).key, select(large=True).key],
                         ['default','defense','large'])
        self.assertEqual(len({spec.out for spec in VARIANTS.values()}), len(VARIANTS))
        for key,spec in VARIANTS.items():
            self.assertEqual(key, spec.key)
            self.assertIs(for_class(spec.cls), spec)
        self.assertIsNot(GrandBay.waves, SouthBay.waves)
        self.assertIsNot(GrandBay.waves[0][2], SouthBay.waves[0][2])

    def test_unknown_variant_is_rejected(self):
        class Typo(GrandBay):
            variant = 'largge'
        with self.assertRaisesRegex(ValueError, 'largge'):
            for_class(Typo)

    def test_variant_outputs_unchanged(self):
        self.assertEqual(VARIANTS.keys(), GOLDEN.keys())
        with TemporaryDirectory() as folder:
            for name, spec in VARIANTS.items():
                with self.subTest(variant=name):
                    path = Path(folder) / f'{name}.map'
                    generate(path, spec.cls)
                    data = path.read_bytes()
                    expected = GOLDEN[name]
                    self.assertEqual((hashlib.sha256(data).hexdigest(), len(data)), expected)


if __name__ == '__main__':
    unittest.main(verbosity=2)

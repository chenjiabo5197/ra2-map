"""Byte-for-byte regression hashes for all shipped variants.

Any refactor that changes generated map content (layout, objects, triggers,
overlay, compression output) must update these hashes deliberately.
"""
import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from missions.registry import MISSIONS, for_class, lookup, select, variants
from missions.pipeline import checked_generate
from missions.levels.grand_bay import GrandBay
from missions.levels.rich_start import RichStart

GOLDEN = {
    1: {
        'rich-start': ('83a543ed0a9b02da22ad8f571425eb6f3ccb1e810b7287da522827796d547114',509562),
        'large': ('4a642f24e921a37fa8eae0ad2d1c54a8e26795d41b7857a78567c74d8e4ff430', 505016),
    },
    2: {
        'default': ('a2541d2ed160c34b547dd2f250da184c86621d7749555b59dc3c2b29024a5358',563425),
    },
}


class GoldenTest(unittest.TestCase):
    def test_first_mission_defaults_to_south_bay(self):
        self.assertEqual(set(MISSIONS[1]),{'large','rich-start'})
        self.assertIs(lookup(1,'rich-start').cls,RichStart)
        spec = lookup(1,'large')
        self.assertIs(spec.cls,GrandBay)
        self.assertIs(lookup(1),spec)
        self.assertIs(select(),spec)
        self.assertIs(select(large=True),spec)
        with self.assertRaises(ValueError):
            lookup(1,'defense')

    def test_unknown_variant_is_rejected(self):
        class Typo(GrandBay):
            variant = 'largge'
        with self.assertRaisesRegex(ValueError, 'largge'):
            for_class(Typo)

    def test_variant_outputs_unchanged(self):
        self.assertEqual(MISSIONS.keys(),GOLDEN.keys())
        for number,group in MISSIONS.items():
            self.assertEqual(group.keys(),GOLDEN[number].keys())
        self.assertEqual(len({v.out for v in variants()}),sum(map(len,MISSIONS.values())))
        with TemporaryDirectory() as folder:
            for spec in variants():
                number = spec.cls.number
                with self.subTest(mission=number,variant=spec.key):
                    self.assertIs(for_class(spec.cls),spec)
                    self.assertIs(lookup(number,spec.key),spec)
                    path = Path(folder)/spec.filename
                    checked_generate(path,spec.cls)
                    data = path.read_bytes()
                    self.assertEqual((hashlib.sha256(data).hexdigest(),len(data)),
                                     GOLDEN[number][spec.key])


if __name__ == '__main__':
    unittest.main(verbosity=2)

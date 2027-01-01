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
from missions.levels.rich_assault import RichAssault, RichSortie
from missions.levels.rich_defense import RichDefense

GOLDEN = {
    1: {
        'rich-start': ('1de71487ecd469d81885e80b7c34b0f13504a73190c94463bc65008c38bd60ef',630673),
        'rich-assault': ('587cf498d619a161ad9a1bfe503a2d7399c1a0fe6c9d042227bfaea478e600b3',637202),
        'rich-defense': ('6affc97618b7ef8c9ed9c1cf081cc7c393efab43f602d981ce32baa8b1401c01',658295),
        'rich-sortie': ('b2c5ccade50748b6992ee888a526d191f3f0af3a9b2a34960746ca61470801fe',637201),
        'large': ('4a642f24e921a37fa8eae0ad2d1c54a8e26795d41b7857a78567c74d8e4ff430', 505016),
    },
    2: {
        'default': ('6695b5398053b7283c0f716270adfa5f24eee2897bc5b2c842329ded44ce1a45',563424),
    },
}


class GoldenTest(unittest.TestCase):
    def test_first_mission_defaults_to_south_bay(self):
        self.assertEqual(set(MISSIONS[1]),{'large','rich-start','rich-assault','rich-sortie','rich-defense'})
        self.assertIs(lookup(1,'rich-start').cls,RichStart)
        self.assertIs(lookup(1,'rich-assault').cls,RichAssault)
        self.assertIs(lookup(1,'rich-sortie').cls,RichSortie)
        self.assertIs(lookup(1,'rich-defense').cls,RichDefense)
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

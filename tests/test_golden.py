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
        'rich-defense': ('30e56bf7e25e197ccfa78389fd23270c7c2865e30856a6b3aba323228dc8f78f',687074),
        'rich-sortie': ('b2c5ccade50748b6992ee888a526d191f3f0af3a9b2a34960746ca61470801fe',637201),
        'large': ('9a2248963f620c2f8c191a16ad3ead0d9e17bd4d32215c24501169097e3d5be3', 505020),
    },
    2: {
        'default': ('2190bc62b5498344b9ef340a187c9819d4e15f92e103d99c634713dcebb08b99',563414),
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

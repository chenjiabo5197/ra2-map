"""Byte-for-byte regression hashes for all shipped variants.

Any refactor that changes generated map content (layout, objects, triggers,
overlay, compression output) must update these hashes deliberately.
"""
import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from missions.registry import MISSIONS, VARIANTS, for_class, lookup, select, variants
from missions.pipeline import checked_generate
from missions.grand_bay import GrandBay
from missions.south_bay import SouthBay

ECHO = {
    'default': ('f86547489e7b1ce7a1e3f04c45817532105e30fde3b18dfa78074a792033a5c4', 130779),
    'defense': ('1daabce19de47dc0bee3625ff878b8b8c025da463af76e29e2d4fbe559de87d5', 132617),
    'fronts': ('160f59e5a94b87f36058ae754b1118a5cc1ad27ecb3f381ce1eab0e9917b7147', 503480),
    'fronts-global': ('df852037cc808166be39b6a3374385be66758070b3ff941ac52e98c35c392f47', 503479),
    'fronts-coordinated': ('825203a98949f7be48a52450fb6e71671dfc038958e3afded8965cdd71860806', 509559),
    'large': ('4a642f24e921a37fa8eae0ad2d1c54a8e26795d41b7857a78567c74d8e4ff430', 505016),
}


GOLDEN = {
    1: ECHO,
    2: {
        'default': ('a2541d2ed160c34b547dd2f250da184c86621d7749555b59dc3c2b29024a5358',563425),
    },
}


class GoldenTest(unittest.TestCase):
    def test_variant_selection(self):
        self.assertEqual([select().key, select(defense=True).key, select(large=True).key],
                         ['default','defense','large'])
        self.assertEqual([select(fronts=x).key for x in 'ABC'],
                         ['fronts','fronts-global','fronts-coordinated'])
        with self.assertRaises(ValueError):
            select(fronts='A',large=True)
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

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
from missions.levels.rich_defense import RichDefense, RichEscort
from missions.levels.bay_intercept import RichIntercept
from missions.levels.bay_fleet import RichFleet, RichSector, RichSectorOnce, RichSectorReady, RichSectorCover
from missions.levels.bay_push import RichSectorPush
from missions.levels.bay_relief import RichSectorRelief
from missions.levels.bay_lakes import RichSectorLakes
from missions.levels.bay_rally import RichSectorRally, RichSectorWatch
from missions.levels.bay_screen import RichSectorScreen

GOLDEN = {
    1: {
        'rich-fleet': ('f7c7128e0e6c4a7d0cbfed07aaf4d7f8389f792095b84622034ea9d81cf5bf21',699950),
        'rich-sector': ('a0a7179dd9b5c47464ab397a0d0ea8ee69e986042bb6f79baf4788db9659d0a7',681895),
        'rich-sector-once': ('dd72cba9839a9fbed3bad8ca69e2749317a36f1f80a710d12e89f724b1991fb1',681914),
        'rich-sector-ready': ('79b01ff60c1f105e600d29f3fc49c2b653056206c647ff256da7fd120824e65e',681915),
        'rich-sector-cover': ('3bd9aea32dcf86948b2fae543fa3061cb1612e21e0a309f01281100e23c9e879',684209),
        'rich-sector-push': ('49a398411765b3f0a76a471bd4bd126100c555c653d127e473620972f5031bc3',684996),
        'rich-sector-relief': ('72e4c5cd49fbd5796541f3db1477f12404e3e3e98710a82b95c20fa5551f0c17',685029),
        'rich-sector-lakes': ('56a87f532008b4a3a8176b6ae7b4dc64098ae6cafeb7abd21fad3ad467e7ba02',692690),
        'rich-sector-rally': ('63f49c60eb73b1b880cfb9ea8fcefffd8674fbc945db158c2de3ebe757da641c',692744),
        'rich-sector-watch': ('97b0bc6407afa906460dd31a850982d8aa3290933bb1422deabd3b4d6bc0d97d',692734),
        'rich-sector-screen': ('46e0d25d7cbd56ec96f3fa4a0382d213755e3cd057cbe7ff8e99593fa6622b81',693576),
        'rich-start': ('1de71487ecd469d81885e80b7c34b0f13504a73190c94463bc65008c38bd60ef',630673),
        'rich-assault': ('587cf498d619a161ad9a1bfe503a2d7399c1a0fe6c9d042227bfaea478e600b3',637202),
        'rich-defense': ('30e56bf7e25e197ccfa78389fd23270c7c2865e30856a6b3aba323228dc8f78f',687074),
        'rich-intercept': ('de7c8d7a0c4790e35e5aaaa0bb7157b7c78ffa1fb6f588df556ecc3fcabd4f58',687099),
        'rich-escort': ('0cfe61321367b6d0bad1b74bfd30925531040b66358df237ff58a760b22d8dac',687673),
        'rich-sortie': ('b2c5ccade50748b6992ee888a526d191f3f0af3a9b2a34960746ca61470801fe',637201),
        'large': ('9a2248963f620c2f8c191a16ad3ead0d9e17bd4d32215c24501169097e3d5be3', 505020),
    },
    2: {
        'default': ('2190bc62b5498344b9ef340a187c9819d4e15f92e103d99c634713dcebb08b99',563414),
    },
}


class GoldenTest(unittest.TestCase):
    def test_first_mission_defaults_to_south_bay(self):
        self.assertEqual(set(MISSIONS[1]),{'large','rich-start','rich-assault','rich-sortie','rich-defense',
                                           'rich-escort','rich-intercept','rich-fleet','rich-sector','rich-sector-once',
                                           'rich-sector-ready','rich-sector-cover','rich-sector-push',
                                           'rich-sector-relief','rich-sector-lakes','rich-sector-rally','rich-sector-watch',
                                           'rich-sector-screen'})
        self.assertIs(lookup(1,'rich-fleet').cls,RichFleet)
        self.assertIs(lookup(1,'rich-sector').cls,RichSector)
        self.assertIs(lookup(1,'rich-sector-once').cls,RichSectorOnce)
        self.assertIs(lookup(1,'rich-sector-ready').cls,RichSectorReady)
        self.assertIs(lookup(1,'rich-sector-cover').cls,RichSectorCover)
        self.assertIs(lookup(1,'rich-sector-push').cls,RichSectorPush)
        self.assertIs(lookup(1,'rich-sector-relief').cls,RichSectorRelief)
        self.assertIs(lookup(1,'rich-sector-lakes').cls,RichSectorLakes)
        self.assertIs(lookup(1,'rich-sector-rally').cls,RichSectorRally)
        self.assertIs(lookup(1,'rich-sector-watch').cls,RichSectorWatch)
        self.assertIs(lookup(1,'rich-sector-screen').cls,RichSectorScreen)
        self.assertIs(lookup(1,'rich-start').cls,RichStart)
        self.assertIs(lookup(1,'rich-assault').cls,RichAssault)
        self.assertIs(lookup(1,'rich-sortie').cls,RichSortie)
        self.assertIs(lookup(1,'rich-defense').cls,RichDefense)
        self.assertIs(lookup(1,'rich-intercept').cls,RichIntercept)
        self.assertIs(lookup(1,'rich-escort').cls,RichEscort)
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

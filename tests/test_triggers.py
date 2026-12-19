"""Trigger id allocation must survive more waves than the default six."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from ra2map import maplib as ml
from ra2map.triggers import TriggerIds
from missions.snow_echo import generate
from missions.grand_bay import GrandBay


class TenWaves(GrandBay):
    # Ten enemy waves plus the allied reserve used to push the reserve onto id 20,
    # colliding with the Soviet production trigger. Allocation now prevents that.
    waves = [(200 + 100*i, 0 if i % 2 == 0 else 3, [(2, 'HTNK')]) for i in range(10)]
    counterattacks = ()  # this fixture tests wave id allocation, not the late counterattacks


class TriggerIdsTest(unittest.TestCase):
    def test_claim_detects_duplicate(self):
        ids = TriggerIds()
        ids.claim(10, 'Wave 1')
        with self.assertRaisesRegex(ValueError, 'already claimed'):
            ids.claim(10, 'Allied reserve')

    def test_claim_block_skips_occupied(self):
        ids = TriggerIds()
        ids.claim(10, 'Wave 1')
        self.assertEqual(ids.claim_block(3, 'Production', 10), 11)
        with self.assertRaisesRegex(ValueError, 'already claimed'):
            ids.claim(12, 'Other')

    def test_unallocated_trigger_is_rejected(self):
        ids = TriggerIds()
        with self.assertRaisesRegex(ValueError, 'not allocated'):
            ids.check(20)

    def test_ten_waves_do_not_collide_with_production(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'ten.map'
            generate(path, TenWaves)
            m = ml.Map(path)
            sec = lambda name: dict(ml.entries(m.sec[name]))
            triggers, events, actions = sec('Triggers'), sec('Events'), sec('Actions')
            tags = {row.split(',')[2] for row in sec('Tags').values()}
            self.assertEqual(set(triggers), set(events))
            self.assertEqual(set(triggers), set(actions))
            self.assertEqual(set(triggers), tags)
            # 7 objectives + 11 waves + 5 production + 4 garrison relief triggers.
            self.assertEqual(len(triggers), 27)
            rows = {k: row.split(',') for k, row in actions.items()}
            wave_ids = {k for k, row in rows.items() if '80' in row[1::8]}
            self.assertEqual(len(wave_ids), 11)
            factory_ids = {k for k, row in rows.items() if '4' in row[1::8]}
            self.assertEqual(len(factory_ids), 8)
            self.assertTrue(wave_ids.isdisjoint(factory_ids))
            # Every loop referenced by action 53 is itself a factory trigger.
            loops = {row[i+2] for row in rows.values()
                     for i in range(1, len(row), 8) if row[i] == '53'}
            self.assertEqual(len(loops), 2)
            self.assertLessEqual(loops, factory_ids)
            # Action 54 must only cut triggers that actually exist.
            cuts = {row[i+2] for row in rows.values()
                    for i in range(1, len(row), 8) if row[i] == '54'}
            self.assertLessEqual(cuts, set(triggers))


if __name__ == '__main__':
    unittest.main(verbosity=2)

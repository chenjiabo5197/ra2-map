"""Factory request timing, pairing, queue pressure and command validation."""

from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from io import StringIO
from itertools import combinations_with_replacement, product
from math import lcm, sqrt
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from missions import attack_audit as audit
from missions import factory_audit as factory
from missions.pipeline import checked_generate
from missions.registry import lookup
from missions.simulation.orders import times
from missions.trials import configure


ARMOR = audit.Order('Armor', 'Arabs', '进攻', 60, 360, ('5,HTNK',), ('0,1',), True)


class TimingTest(unittest.TestCase):
    def test_exclusive_stop_closes_only_not_yet_requested_teams(self):
        stopped = replace(ARMOR,stop=420)
        once = replace(ARMOR,first=420,period=None)
        self.assertIsNone(audit.first_overlap(stopped,once))
        self.assertEqual(audit.first_overlap(once,replace(stopped,stop=421)),420)
        self.assertEqual(audit.requested_units([stopped],500),(1,{'HTNK':5}))
        self.assertEqual(factory.pressure([stopped],500).requests,1)

    def test_queue_accounts_for_same_type_pairs_and_single_factory_loss(self):
        one = replace(ARMOR, period=None)
        two = replace(one,first=61,force=('2,V3',))
        self.assertEqual(factory.service(one,False), 5*542)
        self.assertEqual(factory.service(one,True), 3*433)
        self.assertEqual(factory.service(two,True), 2*482)
        self.assertEqual(factory.pressure([one,two],61),factory.Pressure(2,3674,2695,2695,3659))
        tesla = replace(one,force=('4,TTNK',))
        self.assertEqual(factory.missing([tesla]),set())
        self.assertEqual([factory.service(tesla,dual) for dual in (False,True)],[2804,2804])
        self.assertEqual(factory.service(tesla,False,triple=True),880)
        with self.assertRaisesRegex(ValueError,'缺少北岭三厂'):
            factory.service(two,False,triple=True)
        with self.assertRaisesRegex(ValueError,'同时套用'):
            factory.service(one,True,triple=True)
        self.assertEqual(factory.missing([replace(one,force=('1,UNKNOWN',))]),{'UNKNOWN'})
        self.assertEqual(factory.gap(90,100,one),30)

    def test_mid_team_loss_and_rebuild_follow_batch_start_not_request_time(self):
        first = replace(ARMOR,period=None)
        next_team = replace(first,first=61,force=('2,HTNK',))
        group = [first,next_team]
        loss = factory.FactoryLoss(61,120)
        self.assertFalse(loss.active(61*factory.FRAMES-1))
        self.assertTrue(loss.active(61*factory.FRAMES))
        self.assertFalse(loss.active(120*factory.FRAMES))
        # Two together, one alone, two together. The waiting team starts after repair.
        self.assertEqual(list(factory.production_queue(group,200,True,loss=loss)),[
            (first,900,900,2308),(next_team,915,2308,2741)])
        for at,dual in ((0,False),(60,False),(200,True)):
            self.assertEqual(list(factory.production_queue(group,200,True,loss=factory.FactoryLoss(at))),
                             list(factory.production_queue(group,200,dual)))
        self.assertEqual(factory.loss_impact(group,146,loss),factory.Impact(0,0,0,None))
        self.assertEqual(factory.loss_impact(group,147,loss),factory.Impact(1,0,1,None))
        self.assertEqual(factory.loss_impact(group,183,loss),factory.Impact(2,2,1,183))
        guard = replace(next_team,role='补防')
        self.assertEqual(factory.loss_impact([first,guard],180,loss),factory.Impact(1,1,1,None))
        self.assertEqual(factory.loss_impact([guard],200,factory.FactoryLoss(0,1)),
                         factory.Impact(0,0,0,1))

    def test_loss_options_reject_unknown_shore_or_inconsistent_times_before_building(self):
        base = ['1','--variant','rich-assault','--until','4300']
        crossing = [*base,'--react-at','3000','--react-line','14']
        for args in ([*base,'--react-line','14'], [*base,'--loss-at','3360'],
                     [*crossing,'--restore-at','4100'], [*crossing,'--loss-at','4400'],
                     [*crossing,'--loss-at','3360','--restore-at','3360'],
                     [*crossing,'--loss-at','3360','--restore-at','4400'],
                     ['1','--variant','rich-start','--react-at','3000','--react-line','15']):
            with (self.subTest(args=args), redirect_stderr(StringIO()),
                  patch.object(audit, 'report') as report, self.assertRaises(SystemExit)):
                audit.main(args)
            report.assert_not_called()

    def test_invalid_branch_options_fail_before_building(self):
        for args in (['--branch-timeout','60'], ['2','--branch-timeout','60'],
                     ['1','--variant','rich-start','--branch-timeout','0']):
            with (self.subTest(args=args), redirect_stderr(StringIO()),
                  patch.object(audit, 'report') as report, self.assertRaises(SystemExit)):
                audit.main(args)
            report.assert_not_called()

    def test_land_distances_obstacles_and_diagonals(self):
        land = set(product(range(3), repeat=2))
        goal = (0, 0)
        self.assertAlmostEqual(audit.land_distances(land, goal)[2, 2], 2*sqrt(2))
        self.assertEqual(audit.land_distances(land-{(0, 1)}, goal)[1, 1], 2)
        self.assertEqual(audit.land_distances(land-{(1, 1)}, goal)[2, 2], 4)
        self.assertNotIn((1, 1), audit.land_distances(land-{(1, 0), (0, 1)}, goal))
        self.assertEqual(audit.land_distances(land-{goal}, goal), {})

    def test_air_pairing_preserves_rate_and_waits_for_both_orders(self):
        for p, g, first in product((360, 600, 900, 1200), (360, 450), (5, 2490)):
            air = replace(ARMOR, first=first, period=p)
            armor = replace(ARMOR, first=1050, period=g)
            plan = audit.paired_air(air, armor, 140)
            if p < g:
                self.assertFalse(plan)
                continue
            cycle = lcm(p, g)
            self.assertEqual(len(plan)*p, cycle)
            self.assertEqual({o.period for o in plan}, {cycle})
            starts = [o.first for o in plan]
            self.assertGreaterEqual(starts[0], first)
            for tick, following in zip(starts, starts[1:]+[starts[0]+cycle]):
                self.assertGreaterEqual(tick+140, armor.first)
                self.assertEqual((tick+140-armor.first) % g, 0)
                self.assertGreaterEqual(following-tick, g)
                self.assertLess(abs(following-tick-p), g)
        self.assertFalse(audit.paired_air(replace(ARMOR, first=None), ARMOR, 140))
        self.assertFalse(audit.paired_air(replace(ARMOR, period=None), ARMOR, 140))

    def test_first_overlap_matches_enumeration(self):
        schedules = [replace(ARMOR, first=f, period=p)
                     for f, p in product((0, 1, 11, 93), (None, 1, 3, 4, 6, 11))]
        for a, b in combinations_with_replacement(schedules, 2):
            end = max(a.first, b.first) + lcm(a.period or 1, b.period or 1) + 1
            def times(o):
                return {o.first} if o.period is None else set(range(o.first, end, o.period))
            expected = min(times(a) & times(b), default=None)
            self.assertEqual(audit.first_overlap(a, b), expected, (a, b))
            self.assertEqual(audit.first_overlap(b, a), expected, (b, a))

    def test_owner_site_and_unknown_time(self):
        landing = replace(ARMOR, name='Landing', force=('1,SAPC','3,HTNK'))
        fleet = replace(ARMOR, name='Fleet', force=('2,SUB',))
        orders = [ARMOR, landing, fleet, replace(ARMOR, owner='Russians'),
                  replace(ARMOR, first=None), replace(ARMOR, force=('2,E2',))]
        self.assertEqual(sorted(audit.overlaps(orders)), [
            (60,'Arabs','NAWEAP','Armor','Landing'),
            (60,'Arabs','NAYARD','Landing','Fleet'),
        ])

    def test_nominal_slots_stop_at_the_inclusive_timer_and_exclude_unknowns(self):
        orders = [ARMOR, replace(ARMOR, first=None), replace(ARMOR, role='补防'),
                  replace(ARMOR, role='支援'), replace(ARMOR, period=None, force=('1,SAPC','3,HTNK'))]
        self.assertEqual(audit.requested_units(orders, 59), (0, {}))
        self.assertEqual(audit.requested_units(orders, 419), (2, {'SAPC':1,'HTNK':8}))
        self.assertEqual(audit.requested_units(orders, 420), (3, {'SAPC':1,'HTNK':13}))

    def test_guard_options_respect_one_shots_and_the_search_window(self):
        guard = replace(ARMOR, role='补防', name='Post', first=60, period=60)
        once = replace(ARMOR, name='Once', first=61, period=None)
        self.assertEqual(audit.relief_gap(65, once), 4)
        self.assertEqual(audit.stagger([guard, ARMOR], 1), {})
        self.assertEqual(audit.stagger([guard, once, replace(ARMOR, period=None)], 1), {'Post':59})
        self.assertEqual(audit.stagger([replace(guard, period=None), ARMOR], 30), {})

    def test_evidence_requires_matching_script_and_force(self):
        self.assertEqual(ARMOR.contrast, 'rhino5')
        self.assertIsNone(replace(ARMOR, restricted=False).contrast)
        self.assertIsNone(replace(ARMOR, script=('3,1','0,1')).contrast)
        self.assertIsNone(replace(ARMOR, force=('2,V3',), script=('0,9','0,1')).contrast)

    def test_each_recorded_contrast_still_matches_the_trial_export(self):
        with TemporaryDirectory() as tmp:
            for signature, case in audit.OPEN_CASES.items():
                with self.subTest(case=case):
                    cls = configure(case)
                    m, _, _ = checked_generate(Path(tmp)/'all01t.map', cls)
                    matches = [o for o in audit.read_orders(m, cls)
                               if (o.force, o.script)==signature and not o.restricted]
                    self.assertEqual(len(matches), 1)

    def test_invalid_published_version_does_not_skip_other_versions_or_rebuild(self):
        with TemporaryDirectory() as tmp:
            specs = [replace(lookup(n), out=Path(tmp)/str(n)) for n in (1, 2)]
            errors = StringIO()
            with (patch.object(audit, 'variants', return_value=specs),
                  redirect_stderr(errors), redirect_stdout(StringIO()),
                  self.assertRaises(SystemExit) as error):
                audit.main(['--published','--stagger','30'])
            self.assertNotEqual(error.exception.code, 0)
            self.assertEqual(errors.getvalue().count('校验失败'), 2)
            self.assertEqual(list(Path(tmp).iterdir()), [])


if __name__ == '__main__':
    unittest.main()

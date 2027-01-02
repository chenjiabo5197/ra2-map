"""Factory request timing. No installed game, published maps or live logs required."""
from contextlib import redirect_stderr, redirect_stdout
from collections import Counter
from dataclasses import replace
from fractions import Fraction
from io import StringIO
from itertools import combinations_with_replacement, product
from math import isfinite, lcm, sqrt
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from missions import attack_audit as audit
from missions import bay_candidate
from missions import factory_audit as factory
from missions import sortie_report
from missions.air_audit import check_air_timing, sync_trial
from missions.pipeline import checked_generate, verify
from missions.registry import lookup
from missions.simulation.orders import times
from missions.trials import configure
from missions.validators.common import sections, trigger_tables
from ra2map.terrain import xy


ARMOR = audit.Order('Armor', 'Arabs', '进攻', 60, 360, ('5,HTNK',), ('0,1',), True)


class TimingTest(unittest.TestCase):
    def test_replay_compares_entry_bytes_even_for_the_same_variant(self):
        from missions.analysis.sorties import report_reference
        from ra2map.publication import digest
        from ra2map.recording.identity import save_metadata

        with TemporaryDirectory() as folder:
            spec = replace(lookup(1,'rich-defense'),out=Path(folder))
            path = spec.out/spec.filename
            log = spec.out/'old.r2log'
            path.write_bytes(b'first edition')
            def check():
                with redirect_stdout(StringIO()) as buf:
                    self.assertEqual(report_reference(log,spec),path)
                return buf.getvalue()
            self.assertIn('未记录入口哈希',check())
            old = digest(path)
            save_metadata(log,dict(schema=1,entry=dict(variant=spec.key,sha256=old)),{})
            self.assertIn('入口与参考图一致',check())
            path.write_bytes(b'same scripts, different waypoints')
            message = check()
            for expected in ('哈希不同',old,digest(path),'巡逻往返','不能据此验收'):
                self.assertIn(expected,message)

    def test_sentry_shortfall_and_patrol_use_a_single_sample_and_vehicle(self):
        from missions.analysis.sorties import Tracker
        name = 'Lab sentries 2'
        tracker = Tracker({'A':(name,'Russians',Counter(HTNK=2,HTK=1))},(0,0),8,
                          defenses={name},routes={name:((10,10),(24,10),(10,10))})
        def observe(frame,crew,count=None):
            data = [(kind,(x,10),None) for ident,kind,x in crew]
            tracker.observe(frame,{7:('A',len(crew) if count is None else count)},{7:data},
                            observations={7:[(ident,300,False) for ident,_,_ in crew]})
        observe(1,[(1,'HTK',10)])
        team, = tracker.sorties
        self.assertEqual(team.missing,Counter(HTNK=2))
        observe(2,[(2,'HTNK',10),(3,'HTNK',10)])
        self.assertEqual(team.missing,Counter(HTK=1))
        self.assertIsNone(team.full)
        observe(3,[(1,'HTK',24),(2,'HTNK',10),(3,'HTNK',18)])
        self.assertEqual(team.full,3)
        self.assertFalse(team.missing)
        observe(4,[(2,'HTNK',24)],count=3)
        observe(5,[(2,'HTNK',10),(3,'HTNK',24)])
        self.assertFalse(team.circuit)
        observe(6,[(2,'HTNK',24)])
        observe(7,[(3,'HTNK',10)])
        self.assertFalse(team.circuit)
        observe(8,[(2,'HTNK',12)])
        self.assertEqual(team.circuit,(2,(3,6,8)))

    def test_launcher_entry_counts_only_current_valid_armor_and_freezes_first_contact(self):
        from missions.analysis.sorties import Tracker, report_support
        tracker = Tracker({'S':('West siege','Arabs',Counter(V3=2,HTNK=2)),
                           'H':('North heavy','Russians',Counter(APOC=1)),
                           'G':('Guard','Arabs',Counter(HTNK=1))},(0,0),8,defenses={'Guard'})
        teams = {1:('S',4),2:('H',1),3:('G',1)}
        tank = ('HTNK',(7,0),None)
        heavy = ('APOC',(6,0),None)
        distant = ('V3',(16,0),None)
        close = ('V3',(15,0),None)
        tracker.observe(10,teams,{1:[tank,tank,distant,distant],2:[heavy],3:[tank]})
        siege = tracker.sorties[0]
        self.assertIsNone(siege.launcher_entry)
        tracker.observe(11,teams,{1:[tank,close,close],2:[heavy],3:[tank]})
        self.assertIsNone(siege.launcher_entry)
        tracker.observe(12,teams,{1:[tank,('HTNK',(6,0),None),close,close],
                                  2:[('APOC',(8,0),None)],3:[tank]})
        tracker.observe(13,teams,{1:[tank,tank,close,close],2:[heavy],3:[tank]})
        self.assertEqual((siege.launcher_entry,siege.nearby_armor),(12,('同队','North heavy')))
        self.assertEqual(siege.rhino_entry,10)
        with redirect_stdout(StringIO()) as result:
            report_support(tracker.sorties,0,8)
        self.assertIn('首次抵近有装甲在旁 1 / 1',result.getvalue())
        self.assertIn('West siege@10',result.getvalue())

    def test_air_damage_window_uses_same_member_health_and_only_frontal_tanks(self):
        from missions.analysis.sorties import Tracker, air_windows
        tracker = Tracker({'A':('North air','Russians',Counter(ZEP=1))},(0,0),8)
        for f,ident,hp in [(10,20,2000),(11,21,1500),(12,21,1400),(19,21,1350)]:
            tracker.observe(f,{1:('A',1)},{1:[('ZEP',(12,0),None)]},
                            observations={1:[(ident,hp,False)]})
        teams = tracker.sorties + [sortie_report.Sortie('West armor',1,armor_near={11,12,21}),
                                   sortie_report.Sortie('East armor',1,armor_near={12,19}),
                                   sortie_report.Sortie('East siege',1,armor_near={15})]
        self.assertEqual(list(air_windows(teams,0)),[(12,19,2)])
        self.assertEqual(list(air_windows(teams,0,8)),[(20,27,1)])
        self.assertEqual(list(air_windows(teams,12)),[])

    def test_air_damage_before_assembly_does_not_start_a_later_window(self):
        from missions.analysis.sorties import Tracker, air_windows
        tracker = Tracker({'A':('North air','Russians',Counter(ZEP=2))},(0,0),8)
        for f,hp in enumerate(((1000,),(800,),(800,1000)),1):
            tracker.observe(f,{1:('A',len(hp))},{1:[('ZEP',(30,0),None)]*len(hp)},
                            observations={1:[(i,v,False) for i,v in enumerate(hp,10)]})
        self.assertEqual(tracker.sorties[0].full,3)
        self.assertEqual(list(air_windows(tracker.sorties,0)),[])

    def test_siege_tank_does_not_supply_the_launchers_target_or_arrival(self):
        from missions.analysis.sorties import Tracker, report_contacts, report_support
        tracker = Tracker({'S':('East siege','Arabs',Counter(V3=1,HTNK=1))},(0,0),8)
        tracker.observe(10,{1:('S',2)},{1:[('HTNK',(1,0),'SREF#7'),('V3',(16,0),'GAPILL#9')]},
                        observations={1:[(61,400,True),(62,150,False)]})
        with redirect_stdout(StringIO()) as result:
            report_contacts(tracker.sorties,0,{})
            report_support(tracker.sorties,0,8)
        self.assertIn('East siege HTNK 1 1 1 0 SREF#7→SREF#7',result.getvalue())
        self.assertIn('East siege V3 1 1 0 0 GAPILL#9→GAPILL#9',result.getvalue())
        self.assertIn("分界帧后满编但未见 V3 抵近 {'East siege': 1}",result.getvalue())

    def test_assembly_uses_first_full_roster_and_waits_for_an_actual_launcher(self):
        from missions.analysis.sorties import Tracker, formation_lags
        tracker = Tracker({'S':('West siege','Arabs',Counter(V3=1,HTNK=1))},(0,0),8)
        tank = ('HTNK',(6,0),None)
        tracker.observe(10,{1:('S',0)},{},observations={1:[]})
        for frame,ident,x in ((40,2,18),(48,3,15)):
            tracker.observe(frame,{1:('S',2)},{1:[tank,('V3',(x,0),None)]},
                            observations={1:[(1,400,False),(ident,150,False)]})
        keys = [('Arabs','HTNK',1),('Arabs','V3',2),('Arabs','V3',3)]
        factory = dict(zip(keys,[5,20,25]))
        deployed = dict(zip(keys,[15,35,45]))
        self.assertEqual(list(formation_lags(tracker.sorties,factory,deployed,0)),
                         [('West siege',30,10,5,8)])
        self.assertFalse(list(formation_lags(tracker.sorties,factory,deployed,40)))
        factory['Russians','V3',2] = factory.pop(keys[1])
        self.assertEqual(list(formation_lags(tracker.sorties,factory,deployed,0)),
                         [('West siege',30,None,5,8)])

    def test_response_ranges_follow_targets_and_weapons_in_the_same_sample(self):
        from struct import pack_into
        from types import SimpleNamespace
        from missions.analysis.sorties import Tracker, members, report_responses
        def obj(owner,target,x):
            data = bytearray(1456)
            for offset,value in ((436,owner),(552,target),(1220,4),(108,300),(136,x*256),(140,2560)):
                pack_into('<I',data,offset,value)
            return data
        tracker = Tracker({'A':('Counter raid 14','Confederation',Counter(HTNK=1,V3=1))},(20,10),8)
        for frame,x,owner,count in ((100,30,5,2),(101,15,5,1),(102,11,9,2),(103,27,5,2)):
            targets = {}
            detail = SimpleNamespace(objects={8:f'GAPOWR#20({x},10)'})
            row = SimpleNamespace(records={(8,1056):obj(owner,0,x)})
            vehicles = [(obj(9,8,p),kind,(p,10)) for p,kind in ((10,'V3'),(20,'HTNK'))]
            group = members(row,detail,5,{4:9},vehicles,positions=targets)
            tracker.observe(frame,{4:('A',count)},group,positions=targets)
        raid, = tracker.sorties
        self.assertEqual(raid.engagements['V3','GAPOWR'],(100,(17,103,'GAPOWR#20(27,10)')))
        self.assertEqual(raid.engagements['HTNK','GAPOWR'][1][0],7)
        with redirect_stdout(StringIO()) as out:
            report_responses([raid],{'Intercept 14':14})
        self.assertIn('拦截队首见 未见',out.getvalue())
        self.assertIn('V3→GAPOWR',out.getvalue())

    def test_replay_counts_confirmed_members_and_separates_reused_addresses(self):
        tracker = sortie_report.Tracker({'A':('escort','Arabs',Counter(HTNK=1,HTK=1))},(20,32),8)
        tank = ('HTNK',(12,32),None)
        flak = ('HTK',(11,32),'GAPILE#123')
        tracker.observe(20,{8:('A',0)},{})
        tracker.observe(25,{8:('A',2)},{8:[tank]})
        self.assertEqual(tracker.mismatches,1)
        tracker.observe(30,{8:('A',2)},{8:[tank,tank]})
        first = tracker.sorties[0]
        self.assertIsNone(first.full)
        tracker.observe(35,{},{},partial=True)
        tracker.observe(38,{8:('A',2)},{8:[tank,flak]})
        tracker.observe(40,{},{})
        tracker.observe(50,{8:('A',1)},{8:[flak]})
        self.assertEqual([s.first for s in tracker.sorties],[20,50])
        self.assertEqual((first.full,first.near,first.target),(38,{30,38},(38,'GAPILE#123')))
        self.assertEqual(first.joined,{'HTNK':30,'HTK':38})
        self.assertFalse(tracker.sorties[1].near)

    def test_readiness_separates_delays_ties_and_timeout_branches(self):
        teams = [sortie_report.Sortie('Heavy follow 1',100,full=400),
                 sortie_report.Sortie('Heavy follow 2',250),
                 sortie_report.Sortie('East escort',105,full=240,joined={'HTK':240}),
                 sortie_report.Sortie('East escort',240)]
        with redirect_stdout(StringIO()) as result:
            sortie_report.readiness(teams,{('Russians','APOC'):250})
        self.assertIn('APOC 本方首次在造 250',result.getvalue())
        self.assertIn('晚 150 帧',result.getvalue())
        self.assertIn('同次采样，先后未知',result.getvalue())
        teams[0].name = 'V3 fallback 1'
        teams[2].full = 209
        with redirect_stdout(StringIO()) as result:
            sortie_report.readiness(teams,{})
        self.assertIn('跳过先后比较',result.getvalue())
        self.assertIn('早 31 帧',result.getvalue())

    def test_late_contacts_match_both_target_directions_and_exclude_invalid_samples(self):
        from collections import defaultdict
        from struct import pack_into
        from types import SimpleNamespace
        from missions.analysis.sorties import Tracker, members, contact_groups
        def record(owner,ident,team,target,hp):
            unit = bytearray(1456)
            for offset,value in ((436,owner),(16,ident),(1220,team),(552,target),(108,hp)):
                pack_into('<I',unit,offset,value)
            return unit
        tracker = Tracker({'A':('East armor','Confederation',Counter(HTNK=1))},(10,10),8)
        detail = SimpleNamespace(objects={10:'HTNK#1(10,10)',20:'MTNK#2(20,10)',30:'SREF#3(22,10)'})
        for frame,x,health,target,lock,count in ((1,20,400,20,0,1),(2,10,100,30,10,2),
                                                (3,18,300,30,10,1),(4,17,200,0,0,1)):
            tank = record(9,1,55,target,health)
            prism = record(5,3,0,lock,150)
            row = SimpleNamespace(records={(10,1456):tank,(20,1456):record(5,2,0,0,300),
                                           (30,1456):prism})
            facts = defaultdict(list)
            units = members(row,detail,5,{55:9},[(tank,'HTNK',(x,10)),(prism,'SREF',(22,10))],facts)
            tracker.observe(frame,{55:('A',count)},units,observations=facts)
            if frame==2:
                self.assertFalse(tracker.sorties[0].contacts[1].prism)
        team, = contact_groups(tracker.sorties,2)['East armor']
        c = team.contacts[1]
        self.assertEqual((c.first,c.last,c.near),('MTNK#2','SREF#3',3))
        self.assertTrue(c.prism and c.lost_hp)
        self.assertFalse(contact_groups(tracker.sorties,3))

    def test_siege_uses_full_frame_and_air_reports_individual_factory_arrivals(self):
        from missions.analysis.sorties import Tracker, Sortie, contact_groups, report_contacts
        tracker = Tracker({'A':('North air','Russians',Counter(ZEP=2))},(10,10),8)
        for frame,x in ((10,30),(20,12)):
            tracker.observe(frame,{7:('A',2)},{7:[('ZEP',(11,10),None),('ZEP',(x,10),None)]},
                            observations={7:[(51,2000,False),(52,2000,False)]})
        sorties = tracker.sorties+[Sortie('East siege',1,full=13),Sortie('West siege',12)]
        self.assertEqual(set(contact_groups(sorties,10)),{'East siege'})
        with redirect_stdout(StringIO()) as result:
            report_contacts(sorties,10,{51:'(108,99)',52:'(88,117)'})
        self.assertIn('(108,99)#51=10 (88,117)#52=20',result.getvalue())

    def test_building_damage_only_counts_adjacent_observations_of_the_same_id(self):
        from missions.analysis.sorties import BuildingDamage, summarize
        damage = BuildingDamage()
        damage.observe(1,[('Tower#1',600),('Plant#2',750)])
        damage.observe(4,[('Tower#1',450),('Plant#2',0)])
        damage.observe(8,[('Tower#1',600),('Plant#2',350)])
        damage.observe(9,[('Tower#1',500),('Plant#3',100)])
        damage.observe(10,[])
        damage.observe(11,[('Tower#1',200)])
        self.assertEqual(damage.drops,{'Tower#1':(4,9,450)})
        runs = [sortie_report.Sortie('West armor',1,full=3,near={4,5},target=(3,'Tower#1')),
                sortie_report.Sortie('West armor',8)]
        with redirect_stdout(StringIO()) as result:
            summarize(runs,damage)
        self.assertIn('West armor 2 1 1 1',result.getvalue())
        self.assertIn('Tower#1 4 9 450 200',result.getvalue())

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


class PatrolAuditTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = lookup(1,'rich-defense')
        with TemporaryDirectory() as tmp:
            cls.map,_,_ = checked_generate(Path(tmp)/cls.spec.filename,cls.spec.cls)

    def test_escort_comparison_preserves_every_order_and_all_other_sentries(self):
        control = self.spec.cls
        candidate = lookup(1,'rich-escort').cls
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/self.spec.filename
            checked_generate(path,control)
            before = path.read_bytes()
            # The control has no extra rear wells. Compare the armor independently.
            with patch.object(candidate,'player_oil',()), self.assertRaisesRegex(ValueError,'armor recruitment'):
                verify(path,candidate)
            mission,_,_ = checked_generate(path,candidate)
            after = path.read_bytes()
            with self.assertRaisesRegex(ValueError,'armor recruitment'):
                verify(path,control)
            wells = {p:(h,row[6]) for _,h,n,p,row in mission.objects if n=='CAOILD'}
            self.assertEqual(len(wells),14)
            self.assertEqual(set(wells.values()),{('Neutral House','None')})
            rear = {xy(u,v,mission.w) for u,v in candidate.player_oil}
            self.assertEqual(len(rear),8)
            self.assertTrue(rear<=wells.keys())
            x,y = min(rear)
            well = f'Neutral House,CAOILD,256,{x},{y},64,None'.encode()
            for changed in (well.replace(b'Neutral',b'Alliance'),well.replace(b'None',b'02000300')):
                path.write_bytes(after.replace(well,changed,1))
                with self.assertRaisesRegex(ValueError,'oil derricks must start neutral'):
                    verify(path,candidate)
        # Exclude only the added structures. All trigger and order bytes must match.
        for key,row in sections(mission)('Structures').items():
            fields = row.split(',')
            if fields[1]=='CAOILD' and tuple(map(int,fields[3:5])) in rear:
                after = after.replace(f'{key}={row}\n'.encode(),b'',1)
        changes = Counter()
        for old,new in zip(before.replace(b'; South Bay | rich-defense',b'; South Bay | rich-escort',1)
                              .splitlines(keepends=True),after.splitlines(keepends=True),strict=True):
            if old==new:
                continue
            self.assertTrue(old.rstrip().endswith(b',1,0'))
            self.assertEqual(new,old.rstrip()[:-3]+b'0,0'+old[len(old.rstrip()):])
            house,kind,*_ = old.decode().split('=',1)[1].split(',')
            changes[house,kind]+=1
        self.assertEqual(changes,{('Arabs House','HTK'):3,('Confederation House','HTK'):3,
                                  ('Russians House','APOC'):3})

    def test_no_surviving_defenders_can_trigger_an_infinite_queue(self):
        cls = self.spec.cls
        breaches = {wp:0 for wp in cls.perimeter_patrols}
        orders = list(audit.read_orders(self.map,cls,600,breaches=breaches))
        guards = [o for o in orders if o.role=='补防']
        self.assertEqual(len(guards),33)
        self.assertTrue(all(o.period is None for o in guards))
        self.assertEqual(sum(o.first is None for o in guards),9)
        def slots(o):
            return sum(int(row.split(',')[0]) for row in o.force)
        self.assertEqual(sum(map(slots,guards)),131)
        for horizon in (8000,16000,32000):
            self.assertEqual(sum(len(times(o,horizon))*slots(o) for o in guards),95)
        self.assertEqual(len({o.script[0] for o in guards}),33)
        self.assertEqual(sum(o.force==('4,E2','2,FLAKT') for o in guards),12)
        self.assertTrue(all(any(o.name==name and o.period for o in orders)
                            for name in ('West armor','East armor','North heavy','North air')))

    def test_alarm_enables_separate_patrol_even_after_direct_reinforcement(self):
        idle = list(audit.read_orders(self.map,self.spec.cls))
        patrols = [o for o in idle if o.name.startswith('Perimeter patrol ')]
        self.assertEqual(len(patrols),6)
        self.assertTrue(all(not times(o,10000) for o in patrols))
        orders = list(audit.read_orders(self.map,self.spec.cls,breaches={14:3000,17:3000,24:3600}))
        by_name = {o.name:o for o in orders}
        intercept = by_name['Intercept 14']
        self.assertEqual((intercept.force,list(times(intercept,5000))),(('4,HTNK',),[3000]))
        patrol = by_name['Perimeter patrol 14']
        self.assertEqual((patrol.force,list(times(patrol,32000))),(('3,HTNK',),[3180]))
        self.assertNotIn('Intercept 17',by_name)
        north = by_name['Perimeter patrol 17']
        self.assertEqual((north.force,north.first,north.period),(('2,TTNK',),3220,None))
        dogs = by_name['Perimeter patrol 24']
        self.assertEqual(dogs.sites,{'NAHAND'})
        self.assertEqual(audit.budget([dogs],3839,399),({},None))
        self.assertEqual(audit.budget([dogs],3840,399),({'补防':400},3840))
        self.assertNotIn(dogs,factory.factories(orders)[dogs.owner])

    def test_readback_reports_correct_queue_and_rejects_inland_shore_loss(self):
        args = ['1','--variant','rich-defense','--published','--queue','--trips','180','130',
                '--react-at','3000','--react-line','24','--lab-at','600','--until','4300']
        with patch.object(audit,'verify_published',return_value=(self.map,[],[])), redirect_stdout(StringIO()) as out:
            audit.main(args)
        self.assertIn('Perimeter patrol 24  单次 3240  编制 2,DOG',out.getvalue())
        with redirect_stderr(StringIO()),self.assertRaises(SystemExit):
            audit.main([*args,'--loss-at','3300'])


class CoastalAuditTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mission = lookup(1,'rich-assault').cls
        with TemporaryDirectory() as tmp:
            cls.map,_,_ = checked_generate(Path(tmp)/'all01t.map',cls.mission)

    def scenario(self,line,at=3000):
        orders = list(audit.read_orders(self.map,self.mission,600,breaches={line:at}))
        return audit.resolve_trips(self.map,self.mission,orders,(180,130))[0]

    def test_north_triplets_recompute_both_followups_without_changing_the_coasts(self):
        orders = list(audit.read_orders(self.map,self.mission,403,breaches={14:2289}))
        notes,queue = audit.northern_batches(self.map,self.mission,orders,(113,119),5000)
        self.assertEqual(notes,[(1475,113,'Heavy follow 1',1648),(2195,119,'Heavy follow 2',2374)])
        self.assertTrue(all(o.owner=='Russians' for o,*_ in queue))
        self.assertEqual([(tick,start,end) for o,tick,start,end in queue
                          if o.name.startswith('Heavy follow')],
                         [(24720,24720,26138),(35610,36010,37428)])
        self.assertEqual((len(queue),sum(start-tick for _,tick,start,_ in queue)),(21,400))
        # First and last possible successful arrival, with each relevant air slot or no lab.
        for lab in (None,0,403,600):
            plan = list(audit.read_orders(self.map,self.mission,lab))
            for trips in ((0,0),(159,0),(159,159),(180,119)):
                notes,queue = audit.northern_batches(self.map,self.mission,plan,trips,2500)
                heavy = [(tick,end) for o,tick,_,end in queue if o.name.startswith('Heavy follow')]
                if trips[0]>160:
                    self.assertEqual(notes[0][2],'V3 fallback 1')
                    self.assertEqual(len(heavy),1)
                else:
                    self.assertGreaterEqual(heavy[1][0]-heavy[0][1],6997)

    def test_replay_requires_matching_scout_scripts_and_escort_forces(self):
        sec = sections(self.map)
        rules = {}
        for key in sec('TeamTypes').values():
            team = sec(key)
            force = sec(team['TaskForce'])
            script = sec(team['Script'])
            members = ' '.join('×'.join(reversed(force[str(i)].split(',')))
                               for i in range(6) if str(i) in force)
            steps = '→'.join(script[str(i)] for i in range(50) if str(i) in script)
            rules[key] = f'{members} 脚本 {team["Script"]} [{steps}]'
        expected = sortie_report.definitions(self.map,self.mission,rules)
        self.assertEqual(expected['03030018'],('East escort','Confederation',{'HTNK':3,'HTK':1}))
        self.assertNotIn('03030028',expected)
        for key in ('03030022','03030018'):
            with patch.dict(rules,{key:rules[key][:-2]}),self.assertRaisesRegex(ValueError,key):
                sortie_report.definitions(self.map,self.mission,rules)

    def test_sortie_changes_only_the_original_28_vehicle_flags(self):
        spec = lookup(1,'rich-sortie')
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/spec.filename
            other = checked_generate(path,spec.cls)[0]
            with self.assertRaisesRegex(ValueError,'armor recruitment'):
                verify(path,self.mission)
            after = path.read_bytes().splitlines(keepends=True)
            checked_generate(path,self.mission)
            with self.assertRaisesRegex(ValueError,'armor recruitment'):
                verify(path,spec.cls)
            before = path.read_bytes().splitlines(keepends=True)
        changed = Counter()
        for old,new in zip(before,after,strict=True):
            if old == new:
                continue
            if old.startswith(b'; South Bay |'):
                self.assertEqual(new,old.replace(b'rich-assault',b'rich-sortie'))
                continue
            self.assertTrue(old.rstrip().endswith(b',1,0'))
            self.assertEqual(new,old.rstrip()[:-3]+b'0,0'+old[len(old.rstrip()):])
            side,unit,*_ = old.decode().split('=',1)[1].split(',')
            changed[side.split()[0],unit] += 1
        self.assertEqual(changed,{('Arabs','HTNK'):5,('Arabs','HTK'):3,
                                  ('Confederation','HTNK'):5,('Confederation','HTK'):3,
                                  ('Russians','HTNK'):8,('Russians','HTK'):1,('Russians','APOC'):3})
        self.assertEqual(list(audit.read_orders(other,spec.cls,600,breaches={14:3000})),
                         list(audit.read_orders(self.map,self.mission,600,breaches={14:3000})))
        with patch.object(audit,'report') as report, redirect_stdout(StringIO()):
            audit.main(['1','--variant','rich-sortie','--trips','130','130','--until','5000',
                        '--react-at','2200','--react-line','14','--loss-at','3000'])
            self.assertEqual(report.call_args.args,(spec,))

    def test_factory_teams_cannot_take_each_others_members(self):
        # The original 5-tank attacks and infantry let a later guard take their members.
        # Check the file independently of the production configuration.
        sec = sections(self.map)
        teams = {sec(key)['Name']:key for key in sec('TeamTypes').values()
                 if sec(key)['Autocreate']=='yes' and sec(key)['House'] in self.mission.enemy_countries}
        for label in ('West armor','East armor','West infantry','East infantry',
                      'West armor post','East armor post','Lab sentries','HQ sentries',
                      'Counter raid 14','Intercept 14','Mine relief 18'):
            self.assertIn(label,teams)
        for name,key in teams.items():
            self.assertEqual((sec(key)['Recruiter'],sec(key)['AreTeamMembersRecruitable']),('no','no'),name)
        infantry = [row for kind,h,n,p,row in self.map.objects if kind=='Infantry'
                    and h.removesuffix(' House') in self.mission.enemy_countries and n in ('E2','FLAKT')]
        self.assertEqual(len(infantry),70)
        self.assertTrue(all(row[-2:]==['0','0'] for row in infantry))
        for name,flag in (('East armor','AreTeamMembersRecruitable'),('West armor post','Recruiter')):
            key = teams[name]
            with self.subTest(name=name), patch.dict(self.map.sec,{key:self.map.sec[key].replace(
                    flag+'=no',flag+'=yes')}):
                with self.assertRaisesRegex(ValueError,'factory recruitment|permits transfers'):
                    self.mission.validator(self.map,lookup(1,'rich-assault'))

    def test_waiting_for_relief_does_not_require_taking_a_team_member(self):
        groups = factory.factories(audit.read_orders(self.map,self.mission,403))
        for owner,first in (('Arabs',761),('Confederation',0)):
            group = groups[owner]
            waits,attack = factory.role_waits(group,1200,True)
            self.assertEqual((attack,waits['进攻']),(first,first))
            self.assertEqual(sum(waits.values()),factory.pressure(group,1200,True).wait)
            self.assertIsNone(factory.role_waits(group,1000,True)[1])
        group = factory.factories(self.scenario(14))['Arabs']
        waits,_ = factory.role_waits(group,4300,True)
        self.assertGreater(waits['支援'],0)
        self.assertEqual(sum(waits.values()),factory.pressure(group,4300,True).wait)

    def test_responding_base_retains_its_own_queue(self):
        for line,owner,other in ((14,'Arabs','Confederation'),(15,'Confederation','Arabs')):
            orders = self.scenario(line)
            groups = factory.factories(orders)
            self.assertIn(f'Intercept {line}',{o.name for o in groups[owner]})
            self.assertIn(f'Counter raid {line} follow',{o.name for o in groups[other]})
            self.assertEqual(sum(o.stop is not None for o in orders),1)
            intact = audit.response_timing(groups,line,8600)
            damaged = audit.response_timing(groups,line,8600,factory.FactoryLoss(3000))
            intercept = f'Intercept {line}'
            if line==14:
                self.assertEqual(intact,{'Intercept 14':(3000,3001,3059),
                                         'Counter raid 14':(3000,3059,3117),
                                         'Counter raid 14 follow':(3720,3721,3779)})
            self.assertGreater(damaged.pop(intercept)[2],intact.pop(intercept)[2])
            self.assertEqual(intact,damaged)
            self.assertNotIn(f'Counter raid {line} follow',audit.response_timing(groups,line,3719))

    def test_breach_timing_changes_completion_and_recurring_collisions(self):
        for line in (14,15):
            same = clashes = guards = 0
            for t in range(3000,3720):
                orders = self.scenario(line,t)
                groups = factory.factories(orders)
                times = audit.response_timing(groups,line,t+720)
                same += times[f'Intercept {line}'][2] == times[f'Counter raid {line}'][2]
                follow = next(o for o in orders if o.name==f'Counter raid {line} follow')
                peers = [o for o in groups[follow.owner] if o is not follow
                         and audit.first_overlap(o,follow) is not None]
                clashes += bool(peers)
                guards += any(o.role=='补防' for o in peers)
            self.assertEqual((same,clashes,guards),(345,28,24))

    def test_recurring_demand_matches_complete_cycles_after_handoffs(self):
        for line in (14,15):
            groups = factory.factories(self.scenario(line))
            for group,dual in product(groups.values(),(False,True)):
                cycle = lcm(*(o.period for o in group if o.period))
                busy = factory.pressure(group,5000+cycle,dual).busy - factory.pressure(group,5000,dual).busy
                load = factory.recurring_load(group,dual)
                self.assertEqual(load,Fraction(busy,cycle*factory.FRAMES))
                self.assertEqual(load<1,dual)
                self.assertLess(factory.recurring_load(group,dual,guards=False),1)
        no_air = factory.factories(audit.read_orders(self.map,self.mission))['Russians']
        self.assertLess(factory.recurring_load(no_air,False),1)

    def test_long_run_load_and_coastal_factory_losses_from_export(self):
        for line,owner,expected,peak,recovery in (
                (14,'Arabs',{8:719,9:1},(1,3),(123,404)),
                (15,'Confederation',{4:720},(2,2),(94,410))):
            group = factory.factories(self.scenario(line))[owner]
            losses = range(3000,3720)
            sustained = [factory.loss_impact(group,12900,factory.FactoryLoss(t)) for t in losses]
            self.assertEqual(Counter(r.intact-r.damaged for r in sustained),expected)
            repaired = [factory.loss_impact(group,12900,factory.FactoryLoss(t,t+720)) for t in losses]
            self.assertTrue(all(r.intact==r.damaged for r in repaired))
            gaps = [r.peak_gap for r in repaired]
            delays = [r.recovered-t-720 for t,r in zip(losses,repaired)]
            self.assertEqual((min(gaps),max(gaps)),peak)
            self.assertEqual((min(delays),max(delays)),recovery)
            without_guards = [o for o in group if o.role!='补防']
            light = [factory.loss_impact(without_guards,12900,factory.FactoryLoss(t)) for t in losses]
            self.assertEqual({r.intact-r.damaged for r in light},{1})

    def test_published_coastal_report_distinguishes_pending_and_recovered_orders(self):
        for line,owner in ((14,'Arabs'),(15,'Confederation')):
            output = StringIO()
            with redirect_stdout(output), patch.object(audit,'verify_published',return_value=(self.map,[],[])):
                audit.main(['1','--variant','rich-assault','--published','--lab-at','600',
                            '--trips','180','130','--react-at','3000','--react-line',str(line),
                            '--loss-at','3360','--restore-at','4080','--until','8600'])
            self.assertIn(f'{owner} 在 3360 拆掉一厂',output.getvalue())
            self.assertIn(f'Counter raid {line} follow  首单 3720',output.getvalue())
            self.assertNotIn('Counter raid 15 follow' if line==14 else 'Counter raid 14 follow',
                             output.getvalue())
            self.assertIn('重建后全部订单追平计时 '+('4450' if line==14 else '4456'),output.getvalue())
        output = StringIO()
        with redirect_stdout(output), patch.object(audit,'verify_published',return_value=(self.map,[],[])):
            audit.main(['1','--variant','rich-assault','--published','--react-at','1200',
                        '--react-line','14','--queue','--until','2000'])
        self.assertIn('Counter raid 14  1200 / 1206 / 1264',output.getvalue())
        self.assertIn('截至 2000 尚未到续攻首单 2640',output.getvalue())

class RichStartAuditTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.spec = replace(lookup(1,'rich-start'), out=Path(tmp.name))
        cls.path = cls.spec.out/cls.spec.filename
        cls.map, _, _ = checked_generate(cls.path, cls.spec.cls)
        cls.orders = list(audit.read_orders(cls.map, cls.spec.cls))

    def test_rich_funds_are_per_house_before_difficulty_grants(self):
        sec = sections(self.map)
        self.assertEqual(sec('Alliance House')['Credits'], '80')
        for owner in ('Arabs', 'Confederation', 'Russians', 'French'):
            self.assertEqual(int(sec(owner+' House')['Credits'])*100, 200_000, owner)
        self.assertEqual(self.spec.cls.economy_targets, (800_000, 810_000, 830_000))

    def test_rich_assault_preserves_the_bay_and_resolves_both_rounds_from_the_export(self):
        cls = lookup(1,'rich-assault').cls
        with TemporaryDirectory() as tmp:
            m,_,_ = checked_generate(Path(tmp)/'all01t.map',cls)
        # Exclude the initiative logic and its renumbered team records only.
        changed = {k for k in m.sec.keys() | self.map.sec.keys()
                   if not k.isdigit() and m.sec.get(k)!=self.map.sec.get(k)}
        self.assertEqual(changed,{'TaskForces','ScriptTypes','TeamTypes','VariableNames',
                                  'Triggers','Tags','Events','Actions'})
        self.assertEqual(cls.waves,self.spec.cls.waves)
        self.assertEqual(cls.production.deadlines,[2489,3209])
        self.assertEqual(audit.verify_branches(m,cls.rounds),75)
        self.assertEqual(cls.production.air_clock.starts(600),(2710,3430))
        orders = list(audit.read_orders(m,cls,600))
        current = {o.name:o for o in orders}
        self.assertEqual({n for n in current if not current[n].restricted and n in
                          {o.name for o in self.orders if o.restricted}},
                         {'West armor','East armor','Counter raid 14','North air'})
        self.assertFalse(current['Tesla scout 1'].restricted)
        self.assertTrue(current['Tesla scout 2'].restricted)
        self.assertEqual([current[n].first for n in ('North tesla','North heavy')],[2850,3210])
        self.assertEqual({o.name:o.period for o in orders if o.role=='补防'},
                         {o.name:o.period for o in self.orders if o.role=='补防'})
        for a,b in product((130,180),repeat=2):
            resolved,notes = audit.resolve_trips(m,cls,orders,(a,b))
            self.assertEqual(notes,[(1603,a,'Heavy follow 1' if a==130 else 'V3 fallback 1',
                                     1793 if a==130 else 1823),
                                    (2323,b,'Heavy follow 2' if b==130 else 'V3 fallback 2',
                                     2513 if b==130 else 2543)])
            self.assertEqual(list(audit.overlaps(resolved)),[])
            count,units = audit.requested_units(resolved,4300)
            self.assertEqual((count,sum(units.values())),(67,275-2*(a==180)-2*(b==180)))
        # A heavy first follow-up occupies the single remaining northern factory.
        _,notes = audit.resolve_trips(m,cls,orders,(130,130),dual=False)
        self.assertEqual(notes[1][0],2365)
        with self.assertRaisesRegex(ValueError,'同刻'):
            audit.resolve_trips(m,cls,orders,(160,130))
        early = {o.name:o for o in audit.read_orders(m,cls,600,breaches={14:1000,15:3000})}
        self.assertEqual(early['Counter raid 14 follow'].first,2640)
        self.assertEqual(early['Counter raid 15 follow'].first,3720)
        self.assertEqual(list(factory.times(early['East power raid'],4300)),[])
        self.assertEqual(list(factory.times(early['West miners raid'],4300)),[2640])
        output = StringIO()
        with redirect_stdout(output), patch.object(audit,'verify_published',return_value=(m,[],[])):
            audit.main(['1','--variant','rich-assault','--published','--lab-at','600',
                        '--trips','180','130','--until','4300','--queue'])
        self.assertIn('已知进攻请求 67 次  编制名额 273',output.getvalue())
        self.assertIn('Arabs  名额总价 106800  首次超过启动金 —',output.getvalue())
        resolved,_ = audit.resolve_trips(m,cls,orders,(180,130))
        west = [o for o in resolved if o.owner=='Arabs']
        credits = int(sections(m)('Arabs House')['Credits'])*100
        self.assertEqual(factory.budget(west,8000,credits)[1],7230)
        self.assertIn('双厂同型成对  请求 30  累计等待帧 11316',output.getvalue())

    def test_response_delay_across_lab_times_trips_and_factory_loss(self):
        cls = lookup(1,'rich-assault').cls

        class OriginalDelay(cls):
            production = replace(cls.production,assaults=tuple(
                replace(o,first=360) if o.request_deadline is not None else o
                for o in cls.production.assaults))

        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'all01t.map'
            old = checked_generate(path,OriginalDelay)[0]
            new = checked_generate(path,cls)[0]
        self.assertEqual({k for k in old.sec if old.sec[k]!=new.sec[k]},{'Events'})
        waits,departures = Counter(),Counter()
        for lab in (None,0,300,600,900,1200,1800):
            orders = list(audit.read_orders(new,cls,lab))
            for dual,a,b in product((False,True),(105,130,155,180),(105,130,155,180)):
                def scenario(m):
                    plan,notes = audit.resolve_trips(m,cls,orders,(a,b),dual=dual)
                    wait = sum(factory.pressure(group,4300,dual).wait
                               for owner,group in factory.factories(plan).items()
                               if owner in ('Russians','Arabs'))
                    return wait,notes[1][0]
                previous,late = scenario(old)
                current,early = scenario(new)
                waits['less' if current<previous else 'more' if current>previous else 'equal'] += 1
                departures['early' if early<late else 'late' if early>late else 'equal'] += 1
        self.assertEqual(waits,{'less':161,'more':63})
        self.assertEqual(departures,{'early':168,'equal':56})

    def test_only_factory_requests_and_exact_contrasts(self):
        self.assertEqual(sum(o.role=='进攻' for o in self.orders), 13)
        self.assertEqual(sum(o.role=='补防' for o in self.orders), 6)
        self.assertEqual({o.name:o.contrast for o in self.orders if o.contrast},
                         {'West armor':'rhino5', 'East armor':'rhino5',
                          'North air':'kirov3', 'Counter raid 14':'flankloop'})
        self.assertNotIn('Intercept 17', {o.name for o in self.orders})
        self.assertTrue(all(o.first is None for o in self.orders if o.role=='支援'))
        self.assertEqual(sorted(t for t,*_ in audit.overlaps(self.orders)),
                         [2430,2550,2850,3570,3990,4080,6750,9120])

    def test_laboratory_scenario_is_optional_and_restarts_the_timer(self):
        air = next(o for o in self.orders if o.name=='North air')
        self.assertIsNone(air.first)
        late = list(audit.read_orders(self.map, self.spec.cls, lab_at=600))
        self.assertIn(replace(air, first=2490, period=900), late)
        extra = set(audit.overlaps(late)) - set(audit.overlaps(self.orders))
        self.assertEqual(extra, {(2490,'Russians','NAWEAP','North heavy','North air'),
                                 (4290,'Russians','NAWEAP','North tesla','North air')})
        for lab, expected in ((None,(65,269,0)),(600,(68,278,9)),(2000,(66,272,3))):
            orders = audit.read_orders(self.map, self.spec.cls, lab_at=lab)
            count, units = audit.requested_units(orders, 4300)
            self.assertEqual((count, sum(units.values()), units['ZEP']), expected)

    def test_routes_keep_factories_separate_and_only_north_has_air_orders(self):
        attacks = [o for o in self.orders if o.role == '进攻']
        rows = list(audit.factory_routes(self.map, self.spec.cls, attacks))
        self.assertEqual(len(rows), 7)
        self.assertEqual({uv for _,uv,_,_,air in rows if air is not None},
                         {(88,20), (69,19), (97,47)})
        for owner, _, road, stationary, air in rows:
            self.assertTrue(isfinite(road) and road <= stationary)
            self.assertEqual(air is not None, owner == 'Russians')

    def test_north_air_pairing_across_every_armor_phase(self):
        armor = next(o for o in self.orders if o.name == 'West armor')
        air = next(o for o in audit.read_orders(self.map, self.spec.cls, 0) if o.name == 'North air')
        for lab_at in range(armor.period):
            current = replace(air, first=air.first+lab_at)
            plan = audit.paired_air(current, armor, 140)
            self.assertEqual(plan[1].first-plan[0].first, 720)
            self.assertEqual(plan[0].first+plan[0].period-plan[1].first, 1080)
            self.assertTrue(0 <= plan[0].first-current.first < armor.period)
            for peer in self.orders:
                if peer.owner == air.owner and peer.sites & air.sites and peer.name != air.name:
                    self.assertTrue(all(audit.first_overlap(p, peer) is None for p in plan))

    def test_stagger_changes_only_four_guard_events(self):
        changes = audit.stagger(self.orders, 30)
        self.assertEqual(changes, {'West armor post':504,'East armor post':576,
                                   'West inner post':768,'East inner post':800})
        alt = audit.trial(self.spec.cls, changes)
        with TemporaryDirectory() as tmp:
            m, _, _ = checked_generate(Path(tmp)/self.spec.filename, alt)
        self.assertFalse(list(audit.overlaps(audit.read_orders(m, alt))))
        self.assertEqual(self.map.sec.keys(), m.sec.keys())
        self.assertEqual([k for k in m.sec if self.map.sec[k]!=m.sec[k]], ['Events'])
        old, new = sections(self.map), sections(m)
        modified = {old('Triggers')[k].split(',')[2]:v for k,v in new('Events').items()
                    if v!=old('Events')[k]}
        self.assertEqual(modified, {n+' relief':f'1,13,0,{p}' for n,p in changes.items()})

    def test_shifting_first_relief_preserves_frequency_and_demand(self):
        sites = Counter((h,n) for kind,h,n,_,_ in self.map.objects if kind=='Structures')
        changes = factory.shift_starts(self.orders,sites,30,4300)
        self.assertEqual(changes,{'West armor post':533,'East armor post':578,
                                  'West inner post':735,'East inner post':795})
        cls = audit.trial(self.spec.cls, changes, first_only=True)
        with TemporaryDirectory() as tmp:
            m,_,_ = checked_generate(Path(tmp)/self.spec.filename,cls)
        audit.verify_trial(self.map,m,changes,(),first_only=True)
        new = list(audit.read_orders(m,cls))
        self.assertEqual(new,[replace(o,first=changes.get(o.name,o.first)) for o in self.orders])
        self.assertFalse(list(audit.overlaps(new)))
        for owner,until,dual in product(('Arabs','Confederation'),(4300,8600,12900),(True,False)):
            a,b = (factory.pressure(factory.factories(orders)[owner],until,dual)
                   for orders in (self.orders,new))
            self.assertEqual((a.requests,a.busy),(b.requests,b.busy))
            self.assertLess(b.wait,a.wait)

    def test_combined_screen_only_adds_declared_guards_and_shifts_first_relief(self):
        original = self.path.read_bytes()
        m,before,after = bay_candidate.candidate(self.map)
        self.assertEqual(original,self.path.read_bytes())
        self.assertEqual(before,self.orders)
        self.assertEqual(len(list(audit.overlaps(before))),8)
        self.assertFalse(list(audit.overlaps(after)))
        for until in (4300,8600,12900):
            self.assertEqual(audit.requested_units(before,until),audit.requested_units(after,until))
        def units(level):
            return Counter((h,n,p) for k,h,n,p,_ in level.objects if k=='Units')
        source = units(self.map)
        for u,v in bay_candidate.MOVES:
            del source['French House','AEGIS',xy(u,v,m.w)]
        for u,v in (*bay_candidate.MOVES.values(),bay_candidate.CRUISER):
            source['French House','AEGIS',xy(u,v,m.w)] += 1
        for u,v in bay_candidate.TRACKS:
            h = self.spec.cls.owner_at(bay_candidate.NORTH,u)
            source[h+' House','HTK',xy(u,v,m.w)] += 1
        self.assertEqual(units(m),source)
        def structures(level):
            return Counter((h,n,p) for k,h,n,p,_ in level.objects if k=='Structures')
        buildings = structures(self.map)
        for u,v in bay_candidate.FLAK:
            h = self.spec.cls.owner_at(bay_candidate.NORTH,u)
            buildings[h+' House','NAFLAK',xy(u,v,m.w)] += 1
        self.assertEqual(structures(m),buildings)
        self.assertGreater(min(bay_candidate.Grid(m).opening.values()),0)

    def test_synchronized_air_uses_one_team_and_waits_for_the_next_slot(self):
        cls = sync_trial(self.spec.cls,140)
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/self.spec.filename
            m,_,_ = checked_generate(path,cls)
            sec = sections(m)
            self.assertEqual(sec('TeamTypes'),sections(self.map)('TeamTypes'))
            replay = check_air_timing(m,cls.production)
            self.assertEqual(replay.run(600,6300),[2710,3430,4510,5230])
            self.assertEqual(replay.run(600,3000,clear=False),[2490])
            self.assertFalse(replay.run(None,10000))
            self.assertEqual(replay.run(820,3100),[2710])
            self.assertEqual(replay.run(820,3100,ready_first=False),[3070])
            attacks = list(audit.read_orders(m,cls,lab_at=600))
            self.assertEqual(audit.requested_units(attacks,4300)[1]['ZEP'],6)
            self.assertEqual(set(audit.overlaps(attacks)),set(audit.overlaps(self.orders)))
            triggers,_,_,actions,_,_ = trigger_tables(sec)
            keys = {row.split(',')[2]:k for k,row in triggers.items()}
            builds = [actions[k][0][2] for k in replay.keys if actions[k][0][0]=='4']
            self.assertEqual((len(builds),len(set(builds))), (4,1))
            original = path.read_bytes()
            for name,section,old,new in (
                    ('North air discard','Actions','1,57,0,','1,56,0,'),
                    ('North air phase 2','Events','13,0,720','13,0,721'),
                    ('North air repeat','Events','13,0,1800','13,0,900')):
                key = keys[name]
                source = sec(section)[key]
                damaged = original.replace(f'{key}={source}'.encode(),
                                           f'{key}={source.replace(old,new)}'.encode())
                self.assertNotEqual(damaged,original)
                path.write_bytes(damaged)
                with self.assertRaisesRegex(ValueError,'air clock'):
                    verify(path,cls)

    def test_target_changes_do_not_spread_to_miner_raid_or_local_intercept(self):
        targets = {o.name for o in self.orders if o.contrast}
        cls = audit.trial(self.spec.cls, {}, targets)
        with TemporaryDirectory() as tmp:
            m, _, _ = checked_generate(Path(tmp)/self.spec.filename, cls)
        audit.verify_trial(self.map, m, {}, targets)
        new = list(audit.read_orders(m, cls))
        self.assertEqual(new, [replace(o, restricted=False) if o.name in targets else o
                               for o in self.orders])
        self.assertEqual(cls.flank_target_overrides, {14:False})
        self.assertFalse(self.spec.cls.flank_target_overrides)
        sec = sections(m)
        teams = {sec(k)['Name']:k for k in sec('TeamTypes').values()}
        for name in ('Counter raid 15', 'Intercept 14', 'East power raid'):
            self.assertEqual(sec(teams[name])['OnlyTargetHouseEnemy'], 'yes')
        key = teams['Counter raid 15']
        with patch.dict(m.sec, {key:m.sec[key].replace('OnlyTargetHouseEnemy=yes','OnlyTargetHouseEnemy=no')}):
            with self.assertRaisesRegex(ValueError,'地图字段'):
                audit.verify_trial(self.map, m, {}, targets)
        for overrides in ({999:False}, {14:'no'}):
            with patch.object(cls, 'flank_target_overrides', overrides), self.assertRaisesRegex(ValueError,'flank'):
                cls()

    def test_two_rounds_have_distinct_signals_deadlines_and_original_loops(self):
        source = audit.trial(self.spec.cls, audit.stagger(self.orders, 30),
                             {o.name for o in self.orders if o.contrast})
        cls, rounds = audit.branch_trial(source, 240)
        with TemporaryDirectory() as tmp:
            m, _, _ = checked_generate(Path(tmp)/self.spec.filename, cls)
        self.assertEqual(audit.verify_branches(m, rounds), 75)
        current = {o.name:o for o in audit.read_orders(m, cls)}
        self.assertEqual(len(current), len(self.orders)+6)
        self.assertEqual(cls.production.deadlines, [2489,3209])
        self.assertEqual(list(audit.branch_windows(cls, current, rounds[0])), [
            ('Heavy follow 1', 1770, 2488, [(1890,'Lab sentries'),(2130,'Tesla scout 2')]),
            ('V3 fallback 1', 2010, 2488, [(2016,'West armor post'),(2130,'West armor'),
                                           (2175,'West siege')]),
        ])
        for name in ('North tesla','North heavy'):
            old = next(o for o in self.orders if o.name==name)
            self.assertEqual(current[name], replace(old, first=old.first+2*old.period))
        for i, branch in enumerate(rounds):
            scout, follow, reserve = (current[n] for n in (branch.scout, branch.advance, branch.fallback))
            self.assertEqual(scout.first, 1410+720*i)
            self.assertEqual((follow.owner, follow.force), ('Russians', ('4,APOC',)))
            self.assertEqual((reserve.owner, reserve.force), ('Arabs', ('2,V3',)))
            self.assertTrue(all(o.period is None for o in (scout,follow,reserve)))
            self.assertIsNone(follow.first)
            self.assertIsNone(reserve.first)
            for name, start, end, collisions in audit.branch_windows(cls, current, branch):
                first = {}
                for tick in range(start, end+1):
                    for peer in current.values():
                        if (peer.first is None or peer.owner!=current[name].owner or
                                not peer.sites & current[name].sites or peer.first>tick):
                            continue
                        if tick==peer.first or (peer.period and (tick-peer.first)%peer.period==0):
                            first.setdefault(peer.name, tick)
                self.assertEqual(collisions, sorted((t,n) for n,t in first.items()))
        sec = sections(m)
        for name in ('Structures','Units','Infantry','CellTags','Waypoints','Map','IsoMapPack5'):
            self.assertEqual(m.sec[name], self.map.sec[name])
        triggers,_,events,_,_,_ = trigger_tables(sec)
        keys = {row.split(',')[2]:k for k,row in triggers.items()}
        for field in (1,-1):  # Rewire Arrival or Closed to the other round.
            a,b = (keys[r.advance] for r in rounds)
            self.assertNotEqual(events[a][field], events[b][field])
            orig = sec('Events')[a]
            fields = list(events[a])
            fields[field] = events[b][field]
            altered = str(len(fields))+','+','.join(','.join(row) for row in fields)
            broken = m.sec['Events'].replace(a+'='+orig, a+'='+altered)
            with patch.dict(m.sec, {'Events':broken}), self.assertRaisesRegex(ValueError,'分支错误'):
                audit.verify_branches(m, rounds)
        with self.assertRaisesRegex(ValueError,'cannot fire'):
            audit.branch_trial(source, 719)[0].production.arrival_flags()

    def test_response_keeps_the_opposite_raid_and_switches_only_after_crossing(self):
        sites = Counter((h,n) for kind,h,n,_,_ in self.map.objects if kind=='Structures')
        changes = factory.shift_starts(self.orders,sites,30,4300)
        shifted = audit.trial(self.spec.cls,changes,{o.name for o in self.orders if o.contrast},
                              first_only=True)
        branched, rounds = audit.branch_trial(sync_trial(shifted,140),240)
        cls = audit.response_trial(branched)
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/self.spec.filename
            m,_,_ = checked_generate(path,cls)
            sec = sections(m)
            self.assertEqual(audit.verify_branches(m,rounds),75)
            check_air_timing(m,cls.production)
            flags = {v:k for k,v in sec('VariableNames').items()}
            west, east, opened = (flags[name+',0'] for name in ('Breach14','Breach15','RaidWindow1920'))
            tr,_,ev,ac,_,_ = trigger_tables(sec)
            keys = {v.split(',')[2]:k for k,v in tr.items()}
            self.assertEqual(len(tr),len(keys))
            for n in (14,15):
                self.assertIn(f'Intercept {n}',keys)
                self.assertEqual(ac[keys[f'Counter raid {n}']],ac[keys[f'Counter raid {n} follow']])
            original = path.read_bytes()
            for label,old,new in (('East power raid repeat',f'37,0,{west}',f'37,0,{east}'),
                                  ('Counter raid 15 follow',f'36,0,{opened}',f'36,0,{west}')):
                key = keys[label]
                src = f"{key}={sec('Events')[key]}"
                path.write_bytes(original.replace(src.encode(),src.replace(old,new).encode()))
                with self.assertRaises(ValueError):
                    verify(path,cls)
        for line,old,other in ((14,'East power raid','West miners raid'),
                               (15,'West miners raid','East power raid')):
            for tick in (0,1200,1919,1920,1921,2639,2640,2641,3000,3359,3360,3361,5000):
                orders = {o.name:o for o in audit.read_orders(m,cls,600,breaches={line:tick})}
                self.assertEqual(orders[old].stop,tick)
                self.assertIsNone(orders[other].stop)
                self.assertEqual(orders[f'Intercept {line}'].first,tick)
                instant = orders[f'Counter raid {line}']
                follow = orders[instant.name+' follow']
                self.assertEqual((instant.first,instant.period),(tick,None))
                self.assertEqual((follow.first,follow.period),(max(2640,tick+720),720))
                self.assertEqual((follow.owner,follow.force,follow.script,follow.restricted),
                                 (orders[old].owner,('4,HTNK',),instant.script,line==15))
                self.assertIsNone(audit.first_overlap(orders[old],follow))
                for horizon in (2640,4300,8600):
                    n,_ = audit.requested_units([orders[old],follow],horizon)
                    self.assertLessEqual(n,audit.requested_units([orders[other]],horizon)[0])
        both = {o.name:o for o in audit.read_orders(m,cls,breaches={14:1300,15:3000})}
        self.assertEqual(both['Counter raid 14 follow'].first,2640)
        self.assertEqual(both['Counter raid 15 follow'].first,3720)

    def test_published_report_never_replaces_the_source(self):
        before = self.path.read_bytes()
        output = StringIO()
        with redirect_stdout(output):
            audit.report(self.spec, published=True, window=30, routes=True, open_targets=True,
                         branch_timeout=240)
        self.assertIn('跨基地同刻请求', output.getvalue())
        self.assertIn('临时放宽选敌 4 队', output.getvalue())
        self.assertIn('75 种信号组合通过', output.getvalue())
        self.assertIn('8 → 0 对', output.getvalue())
        self.assertIn('偏移 +180，2 轮后重复', output.getvalue())
        self.assertNotIn('循环间隔', output.getvalue())
        with redirect_stdout(output), patch.object(audit, 'lookup', return_value=self.spec):
            audit.main(['1','--variant','rich-start','--published','--lab-at','600',
                        '--lead','140','--until','4300'])
        self.assertIn('已知进攻请求 68 次  编制名额 278', output.getvalue())
        self.assertIn('候选 [2710, 3430]  循环间隔 [720, 1080]', output.getvalue())
        self.assertNotIn('对 West miners raid', output.getvalue())
        self.assertNotIn('对 West escort', output.getvalue())
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.spec.out.iterdir()), [self.path])


if __name__ == '__main__':
    unittest.main()

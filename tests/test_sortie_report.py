"""Replay evidence for team assembly, combat, crew changes and map identity."""

from contextlib import redirect_stdout
from collections import Counter
from dataclasses import replace
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from missions import factory_audit as factory
from missions import sortie_report
from missions.registry import lookup


class SortieReportTest(unittest.TestCase):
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

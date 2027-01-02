"""Read the paired exercises back as the engine will receive them."""

from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from missions.analysis.joint import Contacts, FleetEntries, RaidFlights, ShoreBattle
from missions.attack_audit import read_orders
from missions.checks import sections, trigger_tables
from missions.levels.bay_lakes import RichSectorLakes
from missions.pipeline import checked_generate
from missions.registry import LAB
from missions.simulation.factories import FRAMES, production_queue
from missions.trials import configure
from tests.trial_support import TrialTestCase


class JointTrials(TrialTestCase):
    def test_same_rhythm_as_south_bay_without_queuing_before_the_cutoff(self):
        cls = configure('jointpush')
        m,_,_ = checked_generate(self.path,cls)
        orders = {o.name:o for o in read_orders(m,cls,None)}
        large = {o.name:o for o in RichSectorLakes.production.assaults}
        air,armor = orders['Kirov sortie'],orders['Rhino assault']
        self.assertEqual(armor.first-air.first,RichSectorLakes.production.air_pair.lead)
        self.assertEqual((air.period,armor.period),(1080,1080))
        for name,source in [('Kirov sortie','North air'),('Rhino assault','West armor'),
                            ('V3 siege','West siege'),('Tesla column','North tesla'),
                            ('Tesla support','North tesla support')]:
            self.assertEqual(orders[name].force,tuple(f'{n},{unit}' for n,unit in large[source].force))
        self.assertEqual(orders['V3 siege'].script,('3,24','0,7','0,1'))
        self.assertIn(m.wp[24],cls.deck)
        for owner,expected in [('Russians',[90,600,1170,1320,1776,2040]),('Arabs',[155,310,1235])]:
            group = [o for o in orders.values() if o.owner==owner]
            queue = list(production_queue(group,cls.trial_end,dual=owner=='Arabs',triple=owner=='Russians'))
            self.assertEqual([t for _,t,_,_ in queue],[FRAMES*t for t in expected])
            self.assertTrue(all(t==start and end<cls.trial_end*FRAMES for _,t,start,end in queue))

    def test_different_tasks_and_unchanged_scout(self):
        cls = configure('jointrelief')
        m,_,_ = checked_generate(self.path,cls)
        sec = sections(m)
        tr,_,events,actions,_,_ = trigger_tables(sec)
        times = []
        for key,ops in actions.items():
            if ops[0][0]!='80':
                continue
            times.append(int(events[key][0][2]))
            team = sec(ops[0][2])
            force = sec(team['TaskForce'])['0']
            script = tuple(v for k,v in sec(team['Script']).items() if k.isdigit())
            self.assertEqual(script,{'1,MTNK':('3,3','3,1','3,3','3,1','3,3','5,1'),
                                     '1,SREF':('3,3','3,18','0,1'),'3,DEST':('0,1',),
                                     '2,CARRIER':('1,30','3,12')}[force])
            self.assertEqual(team['OnlyTargetHouseEnemy'],'yes' if force=='1,MTNK' else 'no')
            self.assertEqual(tr[key].split(',')[0],cls.player)
        self.assertEqual(sorted(times),[15,360,420,430,430,430,430])
        orders = {o.name:o for o in read_orders(m,cls,None,breaches={1:31})}
        self.assertEqual(orders['Counter raid 1'].script,('0,9','0,1'))
        self.assertEqual(orders['Intercept 1'].script[-1],'6,3')
        self.assertEqual(orders['Perimeter patrol 1'].first,211)
        old = configure('flankrelief')
        self.assertEqual(old.reserve_tasks,{})
        self.assertEqual(old.flank_clear_defenses,{1})

    def test_independent_hulls_and_defense_first_raid(self):
        cls = configure('jointspread')
        m,_,_ = checked_generate(self.path,cls)
        sec = sections(m)
        _,_,events,actions,_,_ = trigger_tables(sec)
        boats = []
        for key,ops in actions.items():
            if ops[0][0]!='80':
                continue
            team = sec(ops[0][2])
            force = sec(team['TaskForce'])['0']
            if force in ('1,MTNK','1,SREF'):
                continue
            wp = ord(team['Waypoint'])-ord('A')
            script = tuple(v for k,v in sec(team['Script']).items() if k.isdigit())
            self.assertEqual(script,('0,1',) if force=='1,DEST' else ('1,30',f'3,{wp}'))
            boats.append((int(events[key][0][2]),force,m.wp[wp]))
        self.assertCountEqual(boats,[(360,'1,DEST',p) for p in ((67,26),(66,23),(70,25))]
                              +[(420,'1,CARRIER',p) for p in ((79,38),(83,36))])
        orders = {o.name:o for o in read_orders(m,cls,None,breaches={1:31})}
        self.assertEqual(orders['Counter raid 1'].script,('0,7','0,9','0,1'))
        for pos in (cls.points[11],(52,15)):
            with self.assertRaisesRegex(ValueError,'overlapping fleet entries'):
                checked_generate(self.path,type('Overlap',(cls,),dict(points={**cls.points,13:pos})))

    def test_jointcover_only_moves_one_scorpion_for_the_air_cover_comparison(self):
        before,_,_ = checked_generate(self.path,configure('jointspread'))
        after,_,_ = checked_generate(self.path,configure('jointcover'))
        self.assertEqual(before.sec.keys(),after.sec.keys())
        for section in before.sec.keys()-{'Units'}:
            self.assertEqual(before.sec[section],after.sec[section],section)
        changes = [(a,b) for a,b in zip(before.objects,after.objects,strict=True) if a!=b]
        (old,new), = changes
        self.assertEqual((old[2],old[3],new[2],new[3]),('HYD',(76,41),'HYD',(74,33)))
        self.assertEqual(old[4][:3]+old[4][5:],new[4][:3]+new[4][5:])

    def test_scorpion_assignments_are_resolved_within_each_strike_sample(self):
        fight = ShoreBattle()
        defenders = {1:((False,'HYD',10),400,3),2:((False,'HYD',11),400,4)}
        group = {**defenders,4:((True,'CARRIER',20),700,0)}
        fight.observe(5,group)
        group[3] = (True,'HORNET',21),75,0
        fight.observe(6,group)
        group[4] = (True,'HORNET',22),75,0
        fight.observe(7,group)
        group[2] = (False,'HYD',11),400,3
        fight.observe(8,group)
        del group[3]
        fight.observe(9,group)
        self.assertEqual(fight.strike_samples,4)
        self.assertEqual(fight.focus[11],{'CARRIER':1,'HORNET':2,'?':1})
        self.assertEqual(fight.air_pairs,[(7,2),(8,1)])

    def test_hull_overlap_uses_same_sample_same_kind_and_positive_health(self):
        fleet = FleetEntries()
        a,b = (67,26),(66,23)
        fleet.observe(3,[('DEST',1,a,600),('DEST',2,b,600),('CARRIER',3,a,765)])
        fleet.observe(8,[('DEST',1,a,370),('DEST',2,a,350)])
        fleet.observe(9,[('DEST',1,a,1),('DEST',2,a,1)])
        fleet.observe(12,[('DEST',1,a,0),('DEST',2,a,1)])
        self.assertEqual(fleet.first['DEST',2],(3,b,600))
        self.assertEqual(fleet.last['DEST',1],9)
        self.assertEqual(fleet.low['DEST',1],1)
        self.assertEqual(fleet.samples,{'DEST':3})
        self.assertEqual(fleet.stacked,{'DEST':2})
        self.assertEqual(fleet.shared_hp,{'DEST':1})

    def test_only_timed_trials_set_the_end_flag_on_timeout(self):
        for case,end in [('jointpush',2180),('jointrelief',1100),('jointspread',1100),
                         ('jointcover',1100),('flankrelief',None)]:
            cls = configure(case)
            m,_,_ = checked_generate(self.path,cls)
            tr,_,events,actions,_,_ = trigger_tables(sections(m))
            timers = [k for k,row in tr.items() if row.split(',')[2]=='End observation']
            self.assertEqual(len(timers),int(end is not None))
            for key in timers:
                self.assertEqual(events[key],[('13','0',str(end))])
                self.assertEqual(actions[key][0][:3],('56','0','0'))
                with patch.dict(m.sec,{'Events':m.sec['Events'].replace(f'13,0,{end}',f'13,0,{end-1}')}):
                    with self.assertRaisesRegex(ValueError,'trigger payload'):
                        cls.validator(m,LAB)

    def test_reject_changes_to_assembly_carrier_and_target(self):
        for case,name,old,new in [('jointpush','V3 siege','3,24','53,0'),
                                  ('jointrelief','Counter raid 1','0,9','0,7'),
                                  ('jointrelief','Allied reserve 7','1,30','1,7')]:
            cls = configure(case)
            m,_,_ = checked_generate(self.path,cls)
            sec = sections(m)
            key, = [sec(k)['Script'] for k in sec('TeamTypes').values() if sec(k)['Name']==name]
            with patch.dict(m.sec,{key:m.sec[key].replace(old,new)}):
                with self.assertRaisesRegex(ValueError,'target|script mismatch'):
                    cls.validator(m,LAB)
        for bad in ({22:(1,None)},{12:(1,30)},{12:(None,97)},{0:(0,None)}):
            with self.assertRaisesRegex(ValueError,'reserve'):
                type('BadTask',(configure('jointrelief'),),{'reserve_tasks':bad})()

    def test_reject_blocked_landing_and_changed_prism_schedule(self):
        cls = configure('jointrelief')
        for changes,message in [
                (dict(points={**cls.points,11:(54,16)}),'blocked or uncovered fleet entry'),
                (dict(extra_reserves=((123,0,((1,'SREF'),),(3,18)),*cls.extra_reserves[1:])),
                 'Allied task')]:
            with self.assertRaisesRegex(ValueError,message):
                checked_generate(self.path,type('BadFleet',(cls,),changes))

    def test_raid_flight_matches_first_sighting_and_keeps_original_target(self):
        flights = RaidFlights()
        first = [(2,(59,67),'GAPOWR#8')]
        flights.observe(10,first,[
            ((2,11),(59.5,67),50,False), ((2,12),(65,67),50,False),
            ((3,13),(59.5,67),50,True), ((2,14),(59.5,67),75,True)])
        second = [(2,(59,67),'GAPOWR#9')]
        flights.observe(20,second,[
            ((2,11),(65,67),25,True), ((2,12),(59,67),50,True), ((2,15),(59,67),50,False)])
        flights.observe(30,first+second,[((2,16),(59,67),50,True)])
        self.assertEqual(flights.targets,{(2,11):'GAPOWR#8',(2,15):'GAPOWR#9'})
        self.assertEqual(flights.locks,{(2,11)})
        self.assertEqual(flights.last,{(2,11):20,(2,15):20})

    def test_missing_final_aircraft_sample_cannot_prove_disappearance(self):
        flights = RaidFlights()
        launcher = [(2,(59,67),'GAPOWR#8')]
        a = ((2,11),(59,67),50,True)
        b = ((2,12),(59,67),50,False)
        flights.observe(10,launcher,[a,b])
        flights.observe(20,launcher,[b])
        flights.sample(SimpleNamespace(frame=30,records={}),None,1,[])
        def check(end,counts):
            with redirect_stdout(StringIO()) as buf:
                flights.report(end)
            self.assertIn(counts,buf.getvalue())
        check(30,'末帧前消失 1 其中防空车选中过 1 末帧仍在空中 0 末帧缺读未决 1')
        flights.observe(40,launcher,[b])
        check(40,'末帧前消失 1 其中防空车选中过 1 末帧仍在空中 1 末帧缺读未决 0')
        flights.observe(50,launcher,[])
        check(50,'末帧前消失 2 其中防空车选中过 1 末帧仍在空中 0 末帧缺读未决 0')

    def test_four_live_vehicles_must_lock_one_identified_target_in_the_same_sample(self):
        contacts = Contacts()
        team = ('Counter raid 1',466)
        other = ('Counter raid 1',500)
        target = 'GAPILL#1019309'
        crew = [(kind,i,(1,1),200,target) for i,kind in enumerate(('HTNK','HTNK','V3','V3'),1)]
        for frame,last in enumerate([('V3',4,(1,1),200,'GAPILL#1019310'),
                                     ('V3',4,(1,1),200,None),('V3',4,(1,1),0,target),crew[2]],1):
            contacts.observe(frame,[(team,'1',crew[:3]+[last])],None)
        contacts.observe(10,[(team,'1',crew[:2]),(other,'1',crew[2:])],None)
        self.assertFalse(contacts.shared_targets)
        self.assertEqual(contacts.locks['HTNK',target],1)
        self.assertEqual(contacts.locks['V3',target],1)
        contacts.observe(3693,[(team,'1',crew)],None)
        contacts.observe(3700,[(team,'1',crew),(other,'1',crew)],None)
        self.assertEqual(contacts.shared_targets,{(team,target):3693,(other,target):3700})

    def test_contact_requires_same_crew_and_adjacent_observations(self):
        events = Contacts()
        mark = (50.5,67.5)
        def sample(frame,hp,second,air=2000):
            events.observe(frame,[
                (('V3 siege',1),'0',[('V3',10,mark,150,'GAPILL#8'),('V3',11,second,150,None),
                                     ('HTNK',12,(52.5,67.5),hp,None),('HTNK',13,mark,400,None)]),
                (('Rhino assault',2),'0',[('HTNK',14,mark,hp,None)]),
                (('Kirov sortie',3),'0',[('ZEP',15,mark,air,None)])],mark)
        sample(10,400,(42,55))
        self.assertIsNone(events.assembled)
        sample(20,380,mark,1990)
        self.assertEqual(events.assembled,20)
        self.assertEqual(events.cover,{12:(20,2.0)})
        self.assertEqual(events.locks,{('V3','GAPILL#8'):10})
        events.observe(30,[],mark)
        sample(40,200,mark,1000)
        self.assertEqual(events.overlap,[20])

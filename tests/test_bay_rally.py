"""South Bay assembly points and the factory time available before ground orders."""
from collections import Counter
from dataclasses import replace
from math import lcm
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from missions.air_audit import check_air_timing
from missions.analysis.sorties import Tracker, air_drop_gaps, air_windows, assembly_points
from missions.levels.bay_lakes import RichSectorLakes
from missions.levels.bay_rally import RichSectorRally, RichSectorWatch
from missions.levels.rich_start import NORTH
from missions.pipeline import checked_generate
from missions.registry import lookup
from missions.simulation.combined_arms import scenarios
from missions.simulation.factories import FRAMES, TRIPLES, factories, production_queue
from missions.simulation.orders import read_orders
from missions.simulation.ground import patrol_cycle
from missions.simulation.relief import approach_gap, loops, separation
from missions.simulation.timing import overlaps
from missions.validators.common import inspect_layout, sections
from missions.validators.grand_bay import assembly_areas


class RallyTest(unittest.TestCase):
    def test_western_watch_preserves_the_queue_and_uses_separate_stopping_areas(self):
        with TemporaryDirectory() as folder:
            m,_,_ = checked_generate(Path(folder)/'all01t.map',RichSectorWatch)
        old = self.new
        self.assertEqual({s for s in old.sec.keys()|m.sec.keys() if old.sec.get(s)!=m.sec.get(s)},
                         {'Units','Waypoints'})
        self.assertEqual(m.wp,{**old.wp,57:(139,216),58:(143,221),89:(135,218)})
        units = sections(old)('Units')
        changes = [(units[k],v) for k,v in sections(m)('Units').items() if units[k]!=v]
        self.assertEqual([a.split(',')[3:5] for a,_ in changes],[['147','220'],['146','213']])
        for a,b in changes:
            self.assertEqual(b,a.replace(',Area Guard,',',Guard,'))
            self.assertTrue(b.endswith(',0,0'))
        clear,(front,side) = loops(m,RichSectorWatch)
        third = Counter(patrol_cycle(clear,(m.wp[57],m.wp[58])))
        reserve = patrol_cycle(clear,(m.wp[60],m.wp[61]))
        self.assertTrue(set(third).isdisjoint(set(front)|set(side)|set(reserve)|{m.wp[89]}))
        self.assertGreater(separation(third,front)[1],.85)
        self.assertGreater(separation(third,side)[1],.8)
        for speed in (.065,.085,.105):
            self.assertLess(abs(approach_gap(m,RichSectorWatch,clear,speed)[1]),110)
        # An earlier candidate cut off the westbound column when all stops filled.
        with patch.dict(m.wp,{57:(141,220),58:(139,216),89:(137,220)}), \
             patch.dict(RichSectorWatch.patrol_points,{57:(44,96),58:(45,93),89:(42,94)}):
            with self.assertRaisesRegex(ValueError,'parked western guards|stationary guards'):
                RichSectorWatch.validator(m,lookup(1,'rich-sector-watch'))

    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'all01t.map'
            cls.old,_,_ = checked_generate(path,RichSectorLakes)
            cls.new,_,_ = checked_generate(path,RichSectorRally)

    def test_only_waypoints_four_scripts_and_lab_clocks_change(self):
        before,after = self.old,self.new
        sec = sections(after)
        teams = {sec(t)['Name']:sec(t) for t in sec('TeamTypes').values()}
        names = ('West siege','East siege','Counter raid 14','Counter raid 15')
        self.assertEqual({k for k in before.sec.keys()|after.sec.keys() if before.sec.get(k)!=after.sec.get(k)},
                         {'Events','Waypoints',*(teams[n]['Script'] for n in names)})
        self.assertEqual(after.wp,{**before.wp,90:(189,202),91:(200,191),92:(195,192),93:(184,205)})
        timers = {k for k,v in sec('Events').items() if sections(before)('Events')[k]!=v}
        self.assertEqual({sec('Triggers')[k].split(',')[2] for k in timers},{'North air ready','North air slot'})
        def orders(m,cls):
            return {o.name:o for o in read_orders(m,cls,600,breaches={14:5100,15:5600})}
        previous = orders(before,RichSectorLakes)
        current = orders(after,RichSectorRally)
        for name,script in [('West siege',('3,90','0,7','0,1')),('East siege',('3,91','0,6','0,1')),
                            ('Counter raid 14',('3,92','0,7','0,9','0,1')),
                            ('Counter raid 15',('3,93','0,3','0,1'))]:
            for suffix in ('',' follow') if name.startswith('Counter') else ('',):
                old,new = previous[name+suffix],current[name+suffix]
                self.assertEqual(new.script,script)
                self.assertEqual((new.first,new.period,new.force,new.restricted),
                                 (old.first,old.period,old.force,old.restricted))

    def test_assembly_rejects_shared_pads_and_wrong_side(self):
        m = self.new
        layout = inspect_layout(m,sections(m),RichSectorRally)
        for point in (m.wp[90],m.wp[91]):
            with patch.dict(m.wp,{93:point}), self.assertRaisesRegex(ValueError,'assembly'):
                assembly_areas(m,RichSectorRally,layout.land-layout.occupied)
        with self.assertRaisesRegex(ValueError,'counter raid assembly'):
            type('MissingWaypoint',(RichSectorRally,),dict(flank_assembly={14:97}))()

    def test_release_alone_is_not_assembly_and_escort_is_same_team_only(self):
        points = assembly_points(self.new,RichSectorRally)
        self.assertEqual(set(points),{'West siege','East siege','Counter raid 14','Counter raid 15'})
        name = 'Counter raid 14'
        x,y = points[name]
        tracker = Tracker({1:(name,'Confederation',Counter(V3=2,HTNK=2))},self.new.wp[6],8,assembly=points)
        def observe(frame,step,offset,hp,count=4):
            group = [('HTNK',(195,192),None)]*2+[('V3',(195,192),None)]*2
            positions = {1:(x,y),2:(x+1,y),3:(x,y+1),4:(x+offset,y)}
            tracker.observe(frame,{9:(1,count)},{9:group},steps={9:step},exact=positions,
                            observations={9:[(1,hp,False),(2,400,False),(3,150,False),(4,150,False)]})
        observe(10,0,3.1,400)
        observe(20,1,2,350,count=3)
        observe(30,1,3.1,340)
        s, = tracker.sorties
        self.assertIsNone(s.assembled)
        self.assertEqual(s.released,30)
        self.assertEqual(s.first_hits,{1:(30,1.0)})
        observe(40,1,3,320)
        self.assertEqual(s.assembled,40)
        self.assertEqual(s.first_hits,{1:(30,1.0)})

    def test_nearby_damage_is_separate_from_time_window_overlap(self):
        t = Tracker({1:('North air','Russians',Counter(ZEP=1)),
                     2:('East armor','Confederation',Counter(HTNK=1))},(20,20),8)
        def sample(frame,x,hp,near):
            air = [('ZEP',(int(x),20),None)]
            armor = [('HTNK',(20 if near else 40,20),None)]
            t.observe(frame,{8:(1,1),9:(2,1)},{8:air,9:armor},exact={7:(x,20.5)},
                      observations={8:[(7,hp,False)],9:[(6,400,False)]})
        sample(10,38.5,2000,False)
        sample(20,35.6,1980,True)
        self.assertEqual(list(air_windows(t.sorties,0)),[(20,20,1)])
        self.assertEqual(list(air_drop_gaps(t.sorties,0)),[None])
        sample(30,35.5,1900,False)
        sample(50,32.5,1900,True)
        self.assertEqual(list(air_drop_gaps(t.sorties,0)),[10])
        self.assertEqual(list(air_drop_gaps(t.sorties,0,20)),[0])
        self.assertEqual(list(air_drop_gaps(t.sorties,20)),[])

    def test_lab_clock_retains_every_slot_and_regular_ground_capacity(self):
        check_air_timing(self.new,RichSectorRally.production)
        old,new = (c.production.air_clock for c in (RichSectorLakes,RichSectorRally))
        self.assertEqual((new.step,new.cycle,new.offsets),(old.step,old.cycle,old.offsets))
        for lab in range(2*old.cycle):
            self.assertEqual(new.starts(lab),tuple(t+7 for t in old.starts(lab)))
        self.assertEqual(RichSectorRally.production.air_pair.lead*FRAMES-TRIPLES['ZEP'],110)

    def test_middle_alarm_over_a_complete_northern_cycle(self):
        # Only the two northern alarm orders move. Start late enough that
        # both scout branches are finished and all recurring clocks are live.
        start = 5400
        def northern(m,cls):
            return factories(read_orders(m,cls,152,breaches={17:start}))[NORTH]
        old,new = northern(self.old,RichSectorLakes),northern(self.new,RichSectorRally)
        cycle = lcm(*(o.period or 1 for o in new))
        self.assertEqual(cycle,10800)
        def finish(group,offset):
            shifted = [replace(o,first=o.first+offset)
                       if o.name in ('Intercept 17','Perimeter patrol 17') else o for o in group]
            queue = production_queue(shifted,start+cycle+720,triple=True)
            return {(o.name,t):end for o,t,_,end in queue if not o.name.startswith('North air')}
        affected = 0
        for offset in range(cycle):
            before,after = finish(old,offset),finish(new,offset)
            self.assertEqual(before.keys(),after.keys())
            delay = max(after[k]-end for k,end in before.items())
            affected += delay>0
            self.assertLessEqual(delay,105)
        self.assertLessEqual(affected,1368)

    def test_ground_delay_under_breaches_and_reduced_factory_counts(self):
        def finish(plan,n):
            queue = production_queue(factories(plan)[NORTH],10800,dual=n==2,triple=n==3)
            return {(o.name,t):end for o,t,_,end in queue if not o.name.startswith('North air')}
        plans = list(zip(scenarios(self.old,RichSectorLakes),scenarios(self.new,RichSectorRally),strict=True))
        self.assertEqual(len(plans),32)
        affected = delayed = 0
        for old,new in plans:
            self.assertFalse(list(overlaps(new)))
            for n in (1,2,3):
                a,b = finish(old,n),finish(new,n)
                self.assertEqual(a.keys(),b.keys())
                if n==3:
                    count = sum(b[k]>end for k,end in a.items())
                    affected += count>0
                    delayed += count
                for key,end in a.items():
                    delay = b[key]-end
                    self.assertLessEqual(delay,40 if n==3 else 105)
                    if n==3 and delay>0:
                        self.assertIn(key, (('Intercept 17',6800*FRAMES),('North heavy',6810*FRAMES)))
        self.assertLessEqual(affected,2)
        self.assertLessEqual(delayed,4)

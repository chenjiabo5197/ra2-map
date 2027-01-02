"""Reaction teams and cross-shore raids, with no local game or recordings."""
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from missions.analysis.sorties import Tracker, post_routes, report_responses
from missions.levels.bay_push import RichSectorPush
from missions.levels.bay_relief import RichSectorRelief
from missions.pipeline import checked_generate
from missions.simulation.ground import patrol_cycle
from missions.simulation.orders import read_orders
from missions.simulation.relief import approach_gap, loops, separation
from missions.validators.common import sections


class ReliefTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'all01t.map'
            cls.before,_,_ = checked_generate(path,RichSectorPush)
            cls.after,_,_ = checked_generate(path,RichSectorRelief)

    def test_only_reaction_waypoints_two_scripts_and_one_force_change(self):
        m,old = self.after,self.before
        sec = sections(m)
        teams = {sec(t)['Name']:sec(t) for t in sec('TeamTypes').values()}
        first,raid = teams['Intercept 14'],teams['Counter raid 14']
        self.assertEqual({s for s in m.sec.keys()|old.sec.keys() if m.sec.get(s)!=old.sec.get(s)},
                         {'Waypoints',first['Script'],raid['Script'],raid['TaskForce']})
        self.assertEqual({n for n in m.wp.keys()|old.wp.keys() if m.wp.get(n)!=old.wp.get(n)},
                         {26,27,28,60,61,77,78,89})
        self.assertEqual(m.wp[89],old.wp[77])
        def orders(data,variant):
            return {o.name:o for o in read_orders(data,variant,600,breaches={14:6112,15:7200})}
        previous = orders(old,RichSectorPush)
        current = orders(m,RichSectorRelief)
        self.assertEqual({k for k in current if current[k]!=previous[k]},
                         {'Intercept 14','Counter raid 14','Counter raid 14 follow'})
        self.assertEqual(current['Intercept 14'].script,
                         ('3,89','5,130','3,77','5,2','3,78','5,2','6,3'))
        for name in ('Counter raid 14','Counter raid 14 follow'):
            order = current[name]
            self.assertEqual(order.force,('2,V3','2,HTNK'))
            self.assertEqual(order.script,('0,7','0,9','0,1'))
            self.assertFalse(order.restricted)
            self.assertEqual((order.first,order.period),(previous[name].first,previous[name].period))

    def test_patrol_spacing_covers_all_phases_and_keeps_the_relief_path_separate(self):
        _,prior = loops(self.before,RichSectorPush)
        clear,cycles = loops(self.after,RichSectorRelief)
        self.assertLess(separation(*prior)[1],.3)
        maximum,ratio,overlap = separation(*cycles)
        self.assertLess(maximum,6)
        self.assertEqual((ratio,overlap),(1,0))
        extra = set(patrol_cycle(clear,(self.after.wp[60],self.after.wp[61])))
        self.assertTrue(extra.isdisjoint(cycles[0]+cycles[1]))
        for speed in (.065,.085,.105):
            direct,staged = approach_gap(self.after,RichSectorRelief,clear,speed)
            self.assertLess(abs(staged),abs(direct))
        route = post_routes(self.after,RichSectorRelief)['Intercept 14']
        self.assertEqual(route,tuple(self.after.wp[i] for i in (77,78,77)))

    def test_stationary_vehicles_and_sequential_locks_do_not_count_as_coordination(self):
        lines = {'Intercept 14':14,'Perimeter patrol 14':14}
        expected = {i:(name,'Arabs',Counter(HTNK=1)) for i,name in enumerate(lines)}
        tracker = Tracker(expected,(1,1),8,defenses=lines,
                          routes={'Intercept 14':((0,0),(2,0),(0,0))})
        def observe(f,x,a,b):
            tracker.observe(f,{0:(0,1),1:(1,1)},
                            {0:[('HTNK',(x,0),a)],1:[('HTNK',(5,1),b)]},
                            observations={0:[(7,400,True)],1:[(8,400,False)]})
        observe(1,1,'SREF#11(3,4)',None)
        observe(2,1,None,'SREF#11(3,4)')
        observe(3,1,None,None)
        self.assertFalse(tracker.sorties[0].circuit)
        observe(4,0,'SREF#11(3,4)','SREF#12(3,5)')
        observe(5,2,'SREF#11(3,4)','SREF#11(3,4)')
        observe(6,0,None,None)
        self.assertEqual(tracker.sorties[0].circuit,(7,(4,5,6)))
        output = StringIO()
        with redirect_stdout(output):
            report_responses(tracker.sorties,lines)
        self.assertIn('同时选中光棱的采样数 2 其中同车 1',output.getvalue())

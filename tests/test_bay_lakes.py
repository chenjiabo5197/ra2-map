"""Check the complete map and local naval coverage, independently of any saved game."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from missions.analysis.lakes import Battle
from missions.levels.bay_lakes import RichSectorLakes
from missions.levels.bay_relief import RichSectorRelief
from missions.pipeline import checked_generate
from missions.simulation.air import contact_segments, network
from missions.simulation.fleet import Screen
from missions.simulation.lakes import carrier_runs, landings, protection, waves
from missions.validators.common import sections


class LakeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'all01t.map'
            cls.before,_,_ = checked_generate(path,RichSectorRelief)
            cls.after,_,_ = checked_generate(path,RichSectorLakes)
        cls.screen = Screen(cls.after)

    def test_only_isolated_water_receives_new_nonrecruitable_ships(self):
        self.assertEqual(self.before.tiles,self.after.tiles)
        self.assertEqual(self.before.wp,self.after.wp)
        self.assertIs(RichSectorLakes.production,RichSectorRelief.production)
        for key in ('Triggers','Tags','Events','Actions','TeamTypes','ScriptTypes','TaskForces'):
            self.assertEqual(sections(self.before)(key),sections(self.after)(key))
        before = {tuple(row) for *_,row in self.before.objects}
        added = [(h,n,p,r) for _,h,n,p,r in self.after.objects if tuple(r) not in before]
        self.assertEqual(len(self.after.objects)-len(self.before.objects),len(added))
        self.assertEqual(Counter(n for _,n,_,_ in added),{'SUB':52,'DEST':28,'HYD':38})
        for owner,n,p,r in added:
            self.assertNotEqual(owner,'Alliance House')
            self.assertEqual(sum(p in lake for lake in self.screen.lakes),1)
            self.assertEqual((r[7],r[-2:]),('None',['0','0']))
            if n!='SUB':
                self.assertEqual(r[6],'Guard')

    def test_reaction_group_can_leave_without_exposing_an_entire_fleet(self):
        mobile = {p for _,_,n,p,r in self.after.objects if n=='SUB' and r[6]=='Area Guard'}
        old = Screen(self.before)
        for lake in self.screen.lakes:
            self.assertEqual(len(lake & mobile),5)
            self.assertTrue(all(len(ships)>=2 for ships in protection(self.screen,lake).values()))
            original = dict(landings(old,lake))
            fresh = dict(landings(self.screen,lake))
            self.assertGreater(len(fresh),len(original)*.65)
            self.assertGreater(sum(original[p][0]==0 for p in fresh),0)
            self.assertGreater(sum(a>=2 for a,b in fresh.values()),len(fresh)*.9)
            self.assertTrue(all(a for a,b in fresh.values()))
            remaining = dict(landings(self.screen,lake,lost=mobile))
            self.assertGreater(remaining.keys(),fresh.keys())
            self.assertNotIn((0,0),remaining.values())
            short = dict(landings(self.screen,lake,6,mobile))
            self.assertEqual(short.keys(),remaining.keys())
            self.assertTrue(all(short[p][0]<=remaining[p][0] for p in short))

    def test_contact_distance_ends_at_release(self):
        # From (0,0) to (20,0), AA starts at x=8. The last 5 cells are excluded.
        self.assertEqual(list(contact_segments(((0,0),(20,0)),{(20,0):'HYD'},5)),
                         [((20,0),'HYD',-7,0)])

    def test_local_air_access_after_cruiser_losses(self):
        guns = [p for p,n in network(self.after).items() if n=='GTGCAN']
        for lake in self.screen.lakes:
            runs = list(carrier_runs(self.screen,lake,guns))
            self.assertTrue(any(not hyd for _,_,_,hyd in runs))
            self.assertTrue(any(not aegis and hyd for _,_,aegis,hyd in runs))
            self.assertGreater(sum(hyd>0 for _,_,_,hyd in runs),len(runs)*.75)

    def test_successive_losses_do_not_reuse_the_same_escort(self):
        first,second,third = waves(self.screen)
        self.assertEqual(first[2],first[3])
        for _,_,fresh,remaining in (second,third):
            self.assertTrue(all(a>=b for a,b in zip(fresh,remaining)))
        self.assertNotEqual(second[2],second[3])

    def test_replay_resolves_addresses_per_sample_and_deduplicates_locks(self):
        battle = Battle()
        sub = False,'SUB',1
        plane = True,'ASW',2
        ship = True,'CARRIER',3
        escort = False,'HYD',4
        battle.observe(5,{10:(sub,600,20),30:(escort,400,10)})
        self.assertFalse(battle.targets)
        battle.observe(6,{10:(sub,500,0),20:(plane,30,10),30:(escort,400,20)})
        battle.observe(7,{10:(sub,300,0),20:(plane,30,10)})
        battle.observe(8,{10:(sub,400,20),20:(ship,800,0)})
        self.assertEqual(battle.targets,{(plane,sub):6,(escort,plane):6,(sub,ship):8})
        self.assertEqual((battle.first[sub],battle.last[sub],battle.low[sub]),(5,8,300))

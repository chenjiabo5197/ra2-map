"""Check the complete map and local naval coverage, independently of any saved game."""
from collections import Counter
from pathlib import Path
from struct import pack_into
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from missions.analysis.lakes import Battle, ShoreBattle
from ra2map import live
from missions.levels.bay_lakes import RichSectorLakes
from missions.levels.bay_rally import RichSectorWatch
from missions.levels.bay_relief import RichSectorRelief
from missions.levels.bay_screen import RichSectorScreen
from missions.pipeline import checked_generate
from missions.simulation.air import contact_segments, network
from missions.simulation.fleet import Screen
from missions.simulation.lakes import carrier_runs, comparison, hull_distance, landings, overlap, protection, waves
from missions.validators.common import sections


class LakeScreenTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'all01t.map'
            cls.before,_,_ = checked_generate(path,RichSectorWatch)
            cls.after,_,_ = checked_generate(path,RichSectorScreen)
        cls.screen = Screen(cls.after)

    def test_only_inner_stationary_sentries_change(self):
        self.assertEqual(self.before.tiles,self.after.tiles)
        self.assertEqual(self.before.wp,self.after.wp)
        self.assertIs(RichSectorScreen.production,RichSectorWatch.production)
        for key in ('Triggers','Tags','Events','Actions','TeamTypes','ScriptTypes','TaskForces'):
            self.assertEqual(sections(self.before)(key),sections(self.after)(key))
        old,new = (Counter(tuple(r) for *_,r in m.objects) for m in (self.before,self.after))
        for diff,hyd in ((old-new,25),(new-old,38)):
            self.assertEqual(Counter(r[1] for r in diff.elements()),{'HYD':hyd,'SUB':3})
            for r in diff:
                self.assertNotEqual(r[0],'Alliance House')
                self.assertEqual((r[6],r[7],r[-2:]),('Guard','None',('0','0')))
                self.assertTrue(any((int(r[3]),int(r[4])) in lake for lake in self.screen.lakes))

    def test_two_escorts_need_a_shared_window_away_from_hulls(self):
        self.assertEqual(overlap([]),0)
        self.assertEqual(overlap([(-12,-6),(-6,0)]),1)
        self.assertEqual(overlap([(-12,-2),(-8,0),(-8,-2)]),3)
        self.assertEqual(hull_distance((6,1),(0,0),True),5)
        self.assertGreater(hull_distance((6,1),(0,0),False),6)

    def test_late_damage_stays_with_the_same_shore_target(self):
        battle = ShoreBattle()
        building,kind = bytearray(1056),bytearray(100)
        pack_into('<I',building,0,live.BUILDING)
        pack_into('<ii',building,136,60*256,39*256)
        pack_into('<I',building,1048,2)
        pack_into('<I',kind,0,live.BUILDING_TYPE)
        kind[36:42] = b'NAFLAK'
        units = {3:((True,'HORNET',10),50,1)}
        for frame,uid,hp in ((10,1,900),(61,1,500),(80,2,100),(200,1,50)):
            pack_into('<I',building,16,uid)
            pack_into('<I',building,108,hp)
            row = SimpleNamespace(frame=frame,records={(1,1056):building,(2,100):kind})
            battle.shore_locks(row,units if frame==10 else {})
        target, = battle.shore.values()
        self.assertEqual((target.last,target.locked_low,target.low,target.seen),(10,900,500,61))

    def test_each_lake_improves_on_matching_launches_and_targets(self):
        rows = list(comparison(self.before,self.after))
        self.assertEqual(Counter(k for k,_,_ in rows),{'guns':4,'fleet':4,'cruisers':4})
        for kind,i,(old,new) in rows:
            with self.subTest(kind=kind,lake=i):
                self.assertEqual(old['routes'],new['routes'])
                self.assertGreater(old['routes'],1000)
                for metric in ('simultaneous','after_loss','buffered'):
                    self.assertGreater(new[metric],old[metric])
                if kind=='guns':
                    self.assertGreater(new['simultaneous'],new['routes']*.6)

    def test_asw_cover_and_torpedo_contacts_after_pursuit(self):
        mobile = {p for _,_,n,p,r in self.after.objects if n=='SUB' and r[6]=='Area Guard'}
        old = Screen(self.before)
        for lake in self.screen.lakes:
            guard = protection(self.screen,lake)
            self.assertGreaterEqual(min(map(len,guard.values())),2)
            self.assertGreaterEqual(sum(len(v)>=3 for v in guard.values()),12)
            original = dict(landings(old,lake))
            fresh = dict(landings(self.screen,lake))
            self.assertGreater(len(fresh),len(original)*.95)
            self.assertGreater(sum(a>=2 for a,b in fresh.values()),len(fresh)*.9)
            self.assertTrue(all(a for a,b in fresh.values()))
            self.assertEqual(len(lake & mobile),5)
            self.assertTrue(all(a for _,(a,b) in landings(self.screen,lake,lost=mobile)))
            for lost in ((),mobile):
                self.assertTrue(all(a or b for _,(a,b) in landings(self.screen,lake,6,lost)))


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

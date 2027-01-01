"""Offline damage, supply, and convoy checks without a generated or installed map."""
from contextlib import redirect_stdout
from dataclasses import replace
from io import StringIO
from itertools import combinations
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from missions.attack_audit import Order
from missions.bay_candidate import exposure
from missions.breach_audit import Battle, Grid, cuts
from missions.combat_audit import AirModel, through, windows
from missions.experiments.air import EAST_FLAK, FIRST_FLAK_PAIR, FLAK_SCREEN, FORWARD_FLAK_PAIR
from missions.factory_audit import budget, pressure, times
from missions.prism_audit import Corridor, GroundModel
from missions.screen_audit import losses, moved
from ra2map.terrain import xy


class BreachTest(unittest.TestCase):
    def test_six_observed_direct_strikes(self):
        # Match reactor damage only, not flight timing or a confirmed kill.
        def outcome(start, guns, lag):
            model = AirModel(flak_delay=lag)
            batteries = {xy(u,v,64):n for n,u,v in guns}
            return through(list(windows([start,(51,36)],batteries,model)),1,model)

        south = (FIRST_FLAK_PAIR[1:],FIRST_FLAK_PAIR,FORWARD_FLAK_PAIR,FLAK_SCREEN)
        east = (FORWARD_FLAK_PAIR, FORWARD_FLAK_PAIR+EAST_FLAK)
        fit = [d for d in range(0,101) if
               [outcome((69,72),guns,d) for guns in south]==[1,1,0,0] and
               [outcome((67,26),guns,d) for guns in east]==[1,0]]
        self.assertEqual(fit,list(range(50,57)))
        for lag,expected in ((52,5),(55,2),(56,0)):
            groups = combinations(EAST_FLAK,4)
            self.assertEqual(sum(not outcome((67,26),group,lag) for group in groups),expected)

    def test_minimum_cuts_match_direct_simulation(self):
        model = AirModel(flak_delay=5,sam_delay=5)
        contacts = [(0,'NAFLAK',-45,-30),(0,'NAFLAK',-29,-10),
                    (1,'HTK',-50,-2),(2,'AEGIS',-12,-1),(3,'NASAM',-7,-1)]
        for n in range(len(contacts)+1):
            sample = contacts[:n]
            sites = sorted({c[0] for c in sample})
            for k in range(3):
                expected = [pair for pair in combinations(sites,k) if through(sample,1,model,pair)]
                if expected:
                    break
            self.assertEqual(cuts(sample,model),expected)

    def test_one_sortie_one_target_and_partial_damage(self):
        a,b = (1,1),(2,2)
        sky = SimpleNamespace(sites={a:'AEGIS',b:'AEGIS'},batteries={a:'AEGIS',b:'AEGIS'})
        sky.best = lambda p,n,lost: (n,'direct')
        battle = Battle(sky,SimpleNamespace(sites={}), SimpleNamespace(offline=lambda lost:set()))
        self.assertEqual(battle.strike(a,3).remaining,200)
        self.assertEqual(battle.hp[b],800)
        self.assertFalse(battle.lost)
        self.assertEqual(battle.strike(a,1).remaining,0)
        self.assertEqual(battle.lost,{a})
        with self.assertRaises(ValueError):
            battle.strike(a,4)
        self.assertEqual(sky.sites[a],'AEGIS')

    def test_ship_move_leaves_original_contacts_unchanged(self):
        def make(m,model):
            return SimpleNamespace(m=m,model=model,sites={1:'AEGIS',2:'GTGCAN'},
                                   batteries={1:'AEGIS'},paths={})

        sky = make(None,AirModel())
        sky.paths[2] = ['old approach']
        with patch('missions.screen_audit.Airspace',side_effect=make):
            new = moved(sky,(1,),(3,))
            with self.assertRaises(ValueError):
                moved(sky,(1,),(2,))
        self.assertEqual(new.batteries,{3:'AEGIS'})
        self.assertEqual(new.paths,{})
        self.assertEqual(sky.batteries,{1:'AEGIS'})
        self.assertEqual(sky.paths[2],['old approach'])

    def test_pair_results_do_not_add_different_routes_to_one_target(self):
        ships = range(4)
        contacts = [(i,'AEGIS',-100,-1) for i in ships if i!=3]
        sky = SimpleNamespace(targets=[7],sites={7:'GTGCAN'},model=AirModel(),
                              routes=lambda p: [('left',contacts),('right',contacts)])
        with redirect_stdout(StringIO()):
            results = losses(sky,ships)
        self.assertEqual(len(results),7)
        self.assertEqual(results[0,1],{7})
        self.assertFalse(results[0,3])
        for pair,exposed in results.items():
            self.assertEqual(exposed,{7} if through(contacts,8,lost=pair)>=5 else set())

    def test_combined_scan_matches_all_loss_combinations(self):
        ships = range(4)
        contacts = [(i,'AEGIS',-100,-1) for i in ships if i!=3]
        sky = SimpleNamespace(targets=[7],sites={7:'GTGCAN'},model=AirModel(),
                              routes=lambda p: [('left',contacts),('right',contacts)])
        models = [AirModel(interval=d) for d in (3,6,15)]
        total,worst,weak = exposure(sky,ships,None,models)
        self.assertEqual(total,2)
        expected = [max(through(contacts,8,m,lost) for n in range(3)
                        for lost in combinations(ships,n)) for m in models]
        self.assertEqual(worst,expected)
        self.assertEqual(weak,[{7} if n>=5 else set() for n in expected])
        with self.assertRaises(ValueError):
            exposure(sky,ships,None,[AirModel(speed=.2)])

    def test_power_loss_is_local_and_can_recover(self):
        grid = Grid.__new__(Grid)
        grid.opening = {'A':2000,'B':0}
        grid.sites = {0:'NANRCT',1:'NAPOWR',2:'GTGCAN',3:'NAFLAK',4:'NALASR',5:'TESLA'}
        grid.owner = {p:'B' if p==5 else 'A' for p in grid.sites}
        self.assertEqual(grid.outage('A'),{0,1})
        self.assertEqual(grid.offline({0}),set())
        self.assertEqual(grid.offline({0,1}),{2,3})
        self.assertEqual(grid.margins({0,1,2,3})['A'],0)
        self.assertFalse(grid.offline({0,1,2,3}))

    def test_ground_carries_alarm_and_tower_health(self):
        road = Corridor.__new__(Corridor)
        road.goal = (21,0)
        gun = (11,0)
        road.sites = {gun:'GTGCAN',road.goal:'NANRCT'}
        road.mobile = set()
        path = [(i,0) for i in range(13)]
        road.paths = [path]
        road.near = {p:list(road.sites) for p in path}
        road.alarms = {path[0]:15}
        hp, alarms = {gun:900,road.goal:1000},set()
        # Short flight time makes the first shell hit before the tank moves.
        model = GroundModel(flight=5)
        first = road.wave(1,model,hp,alarms)
        self.assertIn(15,first.first)
        self.assertEqual(hp[gun],700)
        second = road.wave(1,model,hp,alarms,unpowered={gun})
        self.assertNotIn(15,second.first)
        self.assertNotIn('炮击',second.first)
        self.assertTrue(second.reached)
        self.assertEqual(hp[gun],100)

    def test_budget_with_cancelled_and_unknown_orders(self):
        o = Order('armor','A','进攻',60,100,('2,HTNK','1,HTK'),(),False,260)
        guard = replace(o,role='补防',period=None,first=160,force=('2,E2',))
        self.assertEqual(list(times(o,300)),[60,160])
        self.assertEqual(budget([o,guard,replace(o,first=None)],300,4600),
                         ({'进攻':4600,'补防':200},160))
        self.assertEqual(budget([o],60,2300),({'进攻':2300},None))
        sample = replace(o,force=('4,TTNK',))
        self.assertEqual(pressure([sample],60,single={'TTNK':709}).busy,2836)

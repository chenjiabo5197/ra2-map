"""Ground and air attack models are deliberately separate from live acceptance."""
from math import dist
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from missions.combat_audit import (AirModel, front, network, raids, ranking, screen,
                                   stress_front, through, windows)
from missions.experiments.air import FIRST_FLAK_PAIR, FLAK_SCREEN, FORWARD_FLAK_PAIR
from missions.levels.rich_start import RichStart
from missions.pipeline import checked_generate
from missions.prism_audit import Corridor, route
from ra2map.terrain import xy


class CombatTest(unittest.TestCase):
    def test_simultaneous_flight_shares_contact_but_not_damage(self):
        model = AirModel(interval=0)
        contacts = list(windows([(67,26),(51,36)],{(56,25):'AEGIS'},model))
        self.assertEqual(through(contacts,8,model),7)
        self.assertEqual(through(contacts,1,model),0)
        self.assertEqual(through(contacts,8,model,{(56,25)}),8)
        self.assertEqual(through([(0,'AEGIS',-52,-1)],8,model),8)
        self.assertEqual(through([(0,'AEGIS',-68,-1)],8,model),7)
        with self.assertRaises(ValueError):
            through([],8,AirModel(interval=-1))

    def test_single_plane_matches_four_direct_lab_outcomes(self):
        # Fit only the yes/no release outcome. No large-map timing measured.
        for guns,expected in ((FIRST_FLAK_PAIR[1:],1),(FIRST_FLAK_PAIR,1),
                              (FORWARD_FLAK_PAIR,0),(FLAK_SCREEN,0)):
            batteries = {xy(u,v,64):n for n,u,v in guns}
            contacts = list(windows([(69,72),(51,36)],batteries,AirModel()))
            self.assertEqual(through(contacts,1),expected,guns)

    def test_eastern_approach_passes_the_river_pair(self):
        batteries = {xy(u,v,64):n for n,u,v in FORWARD_FLAK_PAIR}
        contacts = list(windows([(67,26),(51,36)],batteries,AirModel()))
        self.assertEqual(contacts,[])
        self.assertEqual(through(contacts,1),1)

    def test_release_cutoff_and_overlapping_contacts(self):
        gun = {(15,0):'NAFLAK'}
        model = AirModel(speed=.1)
        direct = list(windows([(0,0),(30,0)],gun,model))
        turn = list(windows([(0,0),(10,0),(30,0)],gun,model))
        self.assertEqual(direct,turn)
        self.assertEqual(direct[0][-1],-1)
        self.assertFalse(list(windows([(0,0),(30,0)],{(37,0):'NAFLAK'},model)))
        self.assertEqual(through(direct,1),0)
        self.assertEqual(through(direct,1,lost=gun),1)

    def test_stress_uses_live_targets_and_counts_both_route_sets(self):
        from types import SimpleNamespace
        from missions.simulation.air import approaches, buildings
        from ra2map.render_minimap import center

        house = RichStart.enemy_countries[0]+' House'
        m = SimpleNamespace(w=168,inside=lambda p:True,objects=[
            ('Structures',RichStart.player+' House','GAAIRC',xy(76,142,168),()),
            ('Structures',house,'GTGCAN',xy(80,97,168),()),
            ('Structures',house,'GTGCAN',xy(130,91,168),()),
        ])
        middle,east = buildings(m)
        lost = (set(),{middle},set())
        samples,hits = stress_front(m,{'首轮后':lost})
        airport = center(m.objects[0][3],'GAAIRC')
        self.assertEqual(samples,sum(1 for target in (middle,east) for alt in (False,True)
                                     for _ in approaches(m,airport,target,alt)))
        self.assertEqual(hits['八机'],{middle:8,east:8})
        self.assertEqual(hits['十六机同时进入'],{middle:16,east:16})
        self.assertEqual(hits['首轮后'],{east:8})

    def test_ground_routes_cannot_cut_a_corner(self):
        with self.assertRaises(ValueError):
            route({(1,1),(2,2)},(1,1),(2,2),0)

    def test_screen_and_alerts_in_generated_south_bay(self):
        with TemporaryDirectory() as folder:
            m,_,_ = checked_generate(Path(folder)/'all01t.map',RichStart)
        sites = network(m)
        guns = front(m,sites)
        ships,tracks = screen(m,sites)
        self.assertEqual((len(guns),len(ships),len(tracks)),(36,42,63))
        actual = list(raids(m,sites,sizes=(1,8),targets=guns))
        self.assertEqual(len(actual),36*37)
        self.assertEqual(max(ranking(actual,0).values()),0)
        self.assertLess(max(ranking(actual,1).values()),5)
        stripped = raids(m,sites,sizes=(8,),targets=guns,lost=ships|tracks)
        self.assertGreaterEqual(min(ranking(stripped,0).values()),5)
        for i,wp in enumerate((14,17,15)):
            road = Corridor(m,i)
            for path in road.paths:
                self.assertTrue(all(q in road.land for q in path))
                self.assertTrue(all(dist(a,b)<=1.42 for a,b in zip(path,path[1:])))
                self.assertLessEqual(dist(path[-1],road.goal),10)
            wave = next(road.assault(10))
            self.assertIn(wp,wave.first)
            self.assertIn('预备队',wave.first)
            self.assertFalse(wave.reached)
            self.assertFalse(wave.destroyed['GTGCAN'])
            first,second = road.assault(30,waves=2)
            self.assertNotIn(wp,second.first)
            self.assertTrue(first.lost.isdisjoint(second.lost))

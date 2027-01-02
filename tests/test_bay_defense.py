"""South Bay defense layout, firing ranges, power and interception routes."""

from collections import Counter
from dataclasses import replace
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from missions.defense_audit import (
    BeforeFortification, additions, approaches, audit, cannon_losses, coverage,
    disk, ground_coverage, power, probe, straight_hits, stress,
)
from missions.registry import lookup
from ra2map.placement import factory_exit
from ra2map.terrain import box, xy
from missions.levels.rich_start import RichStart
from missions.levels.rich_defense import RichDefense
from missions.levels.bay_intercept import RichIntercept
from missions.simulation.ground import patrol_cycle, repair_overlap
from missions.pipeline import checked_generate
from missions.validators.common import flood, inspect_layout, sections, trigger_tables, verify_foundations
from ra2map import maplib as ml, render_minimap as rm


class BayDefenseTest(unittest.TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = Path(d.name)/'echo.map'

    def test_approaches_prefer_a_detour_and_keep_blocked_targets_separate(self):
        cells = {(x,y) for x in range(5) for y in range(3)}
        cover = coverage([((2,0),1), ((2,1),0)])
        self.assertEqual(cover[(2,1)],2)
        routes = approaches(cells,(0,0),{'goal':(5,0),'blocked':(8,0)},1,cover)
        self.assertNotIn('blocked',routes)
        self.assertEqual(routes['goal'].peak,0)
        self.assertIn((2,2),routes['goal'].path)
        self.assertEqual(routes['goal'].path[-1],(4,0))
        self.assertEqual(approaches(cells-{(2,2)},(0,0),{1:(4,0)},0,cover)[1].peak,1)

    def test_direct_flight_stops_at_release_and_includes_tangency(self):
        guns = [((5,2),2), ((9,0),1), ((-3,0),1)]
        self.assertEqual(straight_hits((0,0),(10,0),3,guns),1)
        self.assertEqual(straight_hits((0,0),(10,0),2,guns),2)
        self.assertEqual(straight_hits((0,0),(0,0),2,guns),0)

    def test_depth_defense_covers_the_repair_stop_and_responds_after_a_spy(self):
        m,_,_ = checked_generate(self.path,RichDefense)
        sec = sections(m)
        guns = [rm.center(p,n) for _,_,n,p,_ in m.objects if n=='GTGCAN']
        self.assertEqual(len(guns),95)
        self.assertEqual(m.wp[26],xy(49,98,m.w))
        self.assertGreaterEqual(ground_coverage((p,'GTGCAN') for p in guns)[m.wp[26]],2)
        self.assertEqual(sum(v.startswith('GTGCAN,') for v in sec('French House').values()),6)
        self.assertTrue(all(total-load>=2000 for _,load,total in power(m,RichDefense)))
        triggers = {row.split(',')[2]:k for k,row in sec('Triggers').items()}
        for wp in (14,15,17,24,25,16):
            alarm = triggers[f'Intercept {wp}']
            loop = triggers[f'Perimeter patrol {wp}']
            self.assertIn(f',53,2,{loop},',sec('Actions')[alarm])
            self.assertEqual(sec('Triggers')[loop].split(',')[3],'1')
            self.assertEqual(sec('Actions')[loop].split(',')[1],'4')
        # A wrong destination can still be legal land. Validate the actual script.
        team = sec('Actions')[triggers['Perimeter patrol 14']].split(',')[3]
        script = sec(team)['Script']
        m.sec[script] = m.sec[script].replace('3,26','3,27')
        with self.assertRaisesRegex(ValueError,'force or script mismatch'):
            RichDefense.validator(m,lookup(1,'rich-defense'))

    def test_intercept_changes_only_west_patrol_and_forward_loss_response(self):
        base,_,_ = checked_generate(self.path,RichDefense)
        m,_,_ = checked_generate(self.path,RichIntercept)
        before,after = sections(base),sections(m)
        teams = {after(k)['Name']:k for k in after('TeamTypes').values()}
        reserve = after(teams['West armor post reserve 2'])
        changed = {k for k in set(base.sec)|set(m.sec) if base.sec.get(k)!=m.sec.get(k)}
        self.assertEqual(changed,{'Units','Waypoints',reserve['Script']})
        self.assertEqual({i for i,p in m.wp.items() if base.wp.get(i)!=p},{26,27,28,60,61,77})
        self.assertEqual(set(base.wp)-set(m.wp),set())
        self.assertEqual([after(reserve['Script'])[str(i)] for i in range(7)],
                         ['3,60','5,2','3,61','5,2','3,77','5,2','6,1'])
        changes = []
        for i,line in before('Units').items():
            old,new = line.split(','),after('Units')[i].split(',')
            if old!=new:
                self.assertEqual(old[:7]+old[8:],new[:7]+new[8:])
                changes.append((new[1],tuple(map(int,new[3:5])),old[7],new[7]))
        self.assertEqual(len(changes),2)
        tag = changes[0][2]
        self.assertNotEqual(tag,'None')
        self.assertEqual(changes,[('HTK',xy(48,68,m.w),tag,'None'),
                                  ('HTNK',xy(43,99,m.w),'None',tag)])
        self.assertEqual(after('Units').keys(),before('Units').keys())
        land = inspect_layout(m,after,RichIntercept)
        clear = land.land-land.occupied
        # Block even the cells beside each three-tank team. All nine paired
        # stops must leave a route for the other factory orders.
        def pad(wp):
            x,y = m.wp[wp]
            return set(box(x-1,y-1,3,3))
        parked = set().union(*(pad(g.destination) for g in RichIntercept.production.guards if not g.via))
        exits = {factory_exit(*p) for _,_,n,p,_ in m.objects if n=='NAWEAP'}
        rallies = {m.wp[i] for i in RichIntercept.rallies}
        for a,b in product((26,27,28),(60,61,77)):
            open_cells = flood(clear-parked-pad(a)-pad(b),m.wp[6])
            self.assertLessEqual(exits|rallies,open_cells,(a,b))

        # A breach and a sentry loss each request one local team. Both must
        # work independently of player unit types, position and repair timing.
        triggers,_,events,actions,bound,modes = trigger_tables(after)
        by_name = {v.split(',')[2]:k for k,v in triggers.items()}
        alarm = by_name['Intercept 14']
        patrol = by_name['Perimeter patrol 14']
        self.assertIn(('53','2',patrol),[a[:3] for a in actions[alarm]])
        self.assertEqual(events[bound[tag]],[('48','0','0')])
        for request,name,wps in [(patrol,'Perimeter patrol 14',(26,27,28)),
                                 (bound[tag],'West armor post reserve 2',(60,61,77))]:
            self.assertEqual(modes[request],'0')
            self.assertEqual([a[:3] for a in actions[request]],[('4','1',teams[name])])
            self.assertTrue(patrol_cycle(clear,[m.wp[i] for i in wps]))

    def test_repair_overlap_counts_each_start_once_across_the_wrap(self):
        cycle = [(0,0),(1,0),(2,0),(3,0),(1,0)]
        for frames in (1,2,3,5,9):
            hits = [max(abs(x),abs(x-2))<=1 for x,_ in cycle]
            possible = sum(any(hits[(start+i)%5] for i in range(frames)) for start in range(5))
            self.assertEqual(repair_overlap(cycle,(0,0),(2,0),frames,1),possible/5)
        self.assertEqual(repair_overlap(cycle,(0,0),(3,0),10,1),0)

    def test_depth_depots_leave_the_observed_chrono_miner_route_clear(self):
        from ra2map.placement import FOUNDATIONS
        from ra2map.terrain import box
        m,_,_ = checked_generate(self.path,RichDefense)
        # Full CMIN #1075503, frames 46479–46575. Raw XY, including both
        # sampled cells on the old repair pad and the last destination.
        route = {(123,141),(124,140),(125,139),(126,138),(125,137),(127,137)}
        depots = [p for _,owner,n,p,_ in m.objects if owner=='Russians House' and n=='NADEPT']
        self.assertEqual(len(depots),3)
        for p in depots:
            self.assertTrue(route.isdisjoint(box(*p,*FOUNDATIONS['NADEPT'])))
        plan = sections(m)('Russians House').values()
        self.assertCountEqual([v for v in plan if v.startswith('NADEPT,')],
                              [f'NADEPT,{x},{y}' for x,y in depots])

    def test_depth_reserved_station_cannot_cut_off_a_factory_or_reuse_a_stop(self):
        from missions.validators.grand_bay import verify_dispersal
        from missions.validators.common import inspect_layout
        m,_,_ = checked_generate(self.path,RichDefense)
        layout = inspect_layout(m,sections(m),RichDefense)
        free = layout.land-layout.occupied
        for wp,site,reason in ((59,(44,53),'block factory'),(52,(141,50),'block factory'),
                               (76,(84,76),'shared')):
            with self.subTest(wp=wp):
                before = m.wp[wp]
                m.wp[wp] = xy(*site,m.w)
                with self.assertRaisesRegex(ValueError,reason):
                    verify_dispersal(m,RichDefense,free)
                m.wp[wp] = before

    def test_depth_air_reinforcement_improves_defense_without_changing_routes(self):
        from missions.simulation.air import AirModel, front, network, raids, ranking, losses, screen
        from ra2map.placement import factory_exit
        from missions.validators.common import inspect_layout

        class Previous(RichDefense):
            air_reinforcements = {}

        old = checked_generate(self.path,Previous)[0]
        current = checked_generate(self.path,RichDefense)[0]
        for section in ('CellTags','Triggers','Actions','Events','Tags','TeamTypes','Waypoints'):
            self.assertEqual(old.sec[section],current.sec[section],section)
        self.assertEqual((old.overlay,old.terrain),(current.overlay,current.terrain))
        def objects(m):
            return Counter((k,h,n,p,tuple(row)) for k,h,n,p,row in m.objects)
        self.assertFalse(objects(old)-objects(current))
        extra = objects(current)-objects(old)
        self.assertTrue(all(h in {c+' House' for c in RichDefense.enemy_countries}
                            for _,h,_,_,_ in extra))
        self.assertEqual(Counter(n for _,_,n,_,_ in extra),
                         dict(NAFLAK=42,NASAM=41,AEGIS=23,HTK=99,NAPOWR=17,GAPOWR=8))
        layout = inspect_layout(current,sections(current),RichDefense)
        clear = flood(layout.land-layout.occupied,current.wp[6],diagonal=True)
        self.assertTrue(all(p in clear for i,p in current.wp.items() if 14<=i<=42))
        self.assertTrue(all(factory_exit(*p) in clear for _,_,n,p,_ in current.objects if n=='NAWEAP'))

        before,after = network(old),network(current)
        guns = front(current,after)
        self.assertEqual(set(guns),set(front(old,before)))
        self.assertEqual(len(guns),65)
        original = ranking(raids(old,before,sizes=(8,),targets=guns),0)
        self.assertEqual(losses(old,original),(9,6,8))
        for alternate in (False,True):
            runs = list(raids(current,after,sizes=(1,8,16),targets=guns,alternate=alternate))
            self.assertEqual({r.target for r in runs},set(guns))
            # Compare the reinforcement to the earlier layout. A successful
            # flight or an opening after a loss is a legitimate outcome.
            best = ranking(runs,1)
            self.assertLess(sum(losses(current,best)),sum(losses(old,original)))
            tight = raids(current,after,AirModel(interval=0),sizes=(8,),targets=guns,alternate=alternate)
            self.assertEqual(set(ranking(tight,0)),set(guns))
        intact = ranking(raids(current,after,sizes=(8,),targets=guns),0)
        for lost in screen(current,after):
            hits = ranking(raids(current,after,sizes=(8,),targets=guns,lost=lost),0)
            self.assertGreaterEqual(sum(hits.values()),sum(intact.values()))

    def test_depth_defense_single_loss_and_power_cut(self):
        m,_,_ = checked_generate(self.path,RichDefense)
        result = stress(m,RichDefense)
        self.assertEqual(result['intact']['prism'],0)
        self.assertEqual(result['uncovered blind cells'],0)
        self.assertEqual(result['prism loss 1']['breaches'],0)
        self.assertGreaterEqual(result['GTGCAN']['min_release'],5)
        for plant in ('NAPOWR','GAPOWR'):
            self.assertGreaterEqual(result[plant]['min_release'],4)
        for country in RichDefense.enemy_countries:
            self.assertGreaterEqual(result[country+' offline']['cannon_AA'],2)

    def test_rich_start_defense_probe_is_temporary_and_keeps_routes_open(self):
        spec = replace(lookup(1,'rich-start'),cls=BeforeFortification)
        m,_,_ = checked_generate(self.path,spec.cls)
        original = self.path.read_bytes()
        tank,air,direct = audit(m,spec.cls)
        self.assertEqual((len(tank),len(air),len(direct)),(16,16,16))
        self.assertEqual([sum(r.peak==0 for r in table.values()) for table in (tank,air)],[16,11])
        self.assertEqual(sum(v==0 for v in direct.values()),2)
        self.assertTrue(all(load>supply for _,load,supply in power(m,spec.cls,10)))
        extra = additions(m,spec.cls,10)
        self.assertEqual(len(extra),477)
        candidate = probe(spec,extra)
        self.assertTrue(all(load<supply for _,load,supply in power(candidate,spec.cls)))
        tank,air,direct = audit(candidate,spec.cls)
        for table in (tank,air):
            self.assertEqual(table.keys(),direct.keys())
            self.assertGreaterEqual(min(r.peak for r in table.values()),2)
        self.assertEqual(len(direct),16)
        self.assertGreaterEqual(min(direct.values()),2)
        self.assertEqual(self.path.read_bytes(),original)

    def test_grand_cannon_has_a_minimum_range(self):
        cover = ground_coverage([((0,0),'GTGCAN')])
        self.assertEqual([cover[(x,0)] for x in (0,2,3,15,16)],[0,0,1,1,0])

    def test_cannon_loss_search_matches_reopening_each_foundation(self):
        # Check the shared search against a fresh flood for each subset of losses.
        guns = {(x+.5,y+.5):{(x+i,y+j) for i in (0,1) for j in (0,1)}
                for x,y in [(20,5),(23,8),(25,2),(41,6)]}
        towers = {p:'GTGCAN' for p in guns}
        towers[(24,5)] = 'NAFLAK'
        land = {(x,y) for x in range(52) for y in range(11)}-set.union(*guns.values())-{(24,5)}
        losses = list(cannon_losses(land,(0,4),towers,{},guns))
        self.assertEqual(len(losses),14)
        self.assertTrue(any(total>0 for _,total in losses))
        for lost,total in losses:
            active = {p:n for p,n in towers.items() if p not in lost}
            area = land.union(*(guns[p] for p in lost))-ground_coverage(active.items()).keys()
            safe = flood(area,(0,4),diagonal=True)
            self.assertEqual(total,sum(not safe.isdisjoint(disk(p,10)) for p in active),lost)

    def test_west_power_plant_occupies_its_third_column(self):
        # Original crash site, raw XY. The old placement pad missed both cells.
        plant = ('Structures','Arabs House','NAPOWR',(94,193),[])
        sam = ('Structures','French House','NASAM',(96,193),[])
        tank = ('Units','Arabs House','HTNK',(96,194),[])
        for obj in (sam,tank):
            with self.assertRaisesRegex(ValueError,'foundation overlap.*NAPOWR'):
                verify_foundations([plant,obj])
        # The relocated plant and the single-cell launcher leave (96,194) clear.
        verify_foundations([(*plant[:3],xy(33,59,168),[]),sam,tank])

    def test_rich_start_layered_defenses_and_local_reserves(self):
        m,_,_ = checked_generate(self.path,RichStart)
        countries = {c+' House' for c in RichStart.enemy_countries}
        buildings = Counter(n for k,h,n,p,row in m.objects if k=='Structures' and h in countries)
        self.assertEqual([buildings[n] for n in ('NALASR','TESLA','NAFLAK','NAPOWR')],[154,90,268,176])
        self.assertEqual([buildings[n] for n in ('GTGCAN','NASAM','ATESLA')],[60,94,98])
        roles = Counter(row[6] for k,h,n,p,row in m.objects
                        if k!='Structures' and h in countries and row[-2:]==['0','0'])
        self.assertEqual(roles,{'Guard':185,'Area Guard':120})
        self.assertFalse(any(row[-2:] != ['0','0'] for k,h,n,p,row in m.objects
                             if k=='Infantry' and h in countries and n in ('E2','FLAKT')))
        screen = Counter((h,n) for _,h,n,p,r in m.objects if n in ('AEGIS','HTK')
                         and r[6]=='Guard' and r[-2:]==['0','0'] and
                         (n=='AEGIS' or ml.project(*p,m.w)[1]>=92))
        self.assertEqual(screen,{('French House','AEGIS'):42,('Arabs House','HTK'):30,
                                 ('Confederation House','HTK'):21,('Russians House','HTK'):12})
        self.assertTrue(all(load+2000<=supply for _,load,supply in power(m,RichStart)))
        sec = sections(m)
        french = Counter(n for _,h,n,p,row in m.objects if h=='French House')
        self.assertEqual([french[n] for n in ('GTGCAN','NASAM','GAPOWR','CMIN','MTNK','FV')],[30,94,105,2,4,2])
        self.assertEqual((french['GACNST'],french['GAAIRC']),(2,2))
        self.assertIn(('French',16235,21000),list(power(m,RichStart)))
        self.assertEqual(sec('French House')['NodeCount'],'112')
        front = Counter()
        for _,house,n,p,_ in m.objects:
            u,v = ml.project(*p,m.w)
            if n=='GTGCAN' and v>=70:
                front[RichStart.owner_at('Russians',u),house=='French House'] += 1
        self.assertEqual(front,{(c,fr):6 for c in ('Arabs','Russians','Confederation') for fr in (True,False)})
        cannons = ground_coverage((rm.center(p,n),n) for _,h,n,p,_ in m.objects if n=='GTGCAN')
        self.assertFalse(cannons[m.wp[6]])
        self.assertFalse(any(cannons[p] for k,h,n,p,row in m.objects if h=='Alliance House'))
        for house in countries-{'French House'}:
            nodes = [v.split(',')[0] for k,v in sec(house).items() if k.isdigit()]
            self.assertEqual((nodes.count('TESLA'),nodes.count('NAFLAK'),nodes.count('NALASR')),(2,2,0))
        self.assertEqual(len(RichStart.production.guards),6)
        self.assertEqual(len(RichStart.alarm_lines),6)
        results = stress(m,RichStart)
        self.assertFalse(any(results['intact'].values()))
        self.assertEqual(len(results['front direct AA']),12)
        self.assertGreaterEqual(min(results['front direct AA']),5)
        for name in ('NAPOWR','NAFLAK','TESLA'):
            self.assertEqual(results[name]['uncovered'],0)
            self.assertGreaterEqual(results[name]['min_direct'],2 if name=='NAFLAK' else 5)
        self.assertFalse(results['prism before road alarm'])
        self.assertFalse(results['prism after road alarm'])
        self.assertFalse(results['prism range 11 vs reduced defenses'])
        for n,total in ((1,60),(2,1770),(3,34220)):
            self.assertEqual(results[f'prism loss {n}']['tested'],total)
            self.assertLessEqual(results[f'prism loss {n}']['breaches'],2 if n==3 else 0)
        self.assertEqual(results['uncovered blind cells'],0)
        self.assertGreater(results['prism cannons offline']['NALASR'],0)
        self.assertGreaterEqual(results['GTGCAN']['min_release'],5)
        for name in ('GTGCAN','NASAM','NAFLAK','GAPOWR','NAPOWR','ATESLA','TESLA'):
            self.assertEqual(results[name]['single']+results[name]['uncovered'],0)
            self.assertGreaterEqual(results[name]['min_release'],3)
        for name in RichStart.enemy_countries:
            self.assertEqual(results[name+' offline']['prism'],0)
            self.assertEqual(results[name+' offline']['air'],0)
            self.assertGreaterEqual(results[name+' offline']['cannon_AA'],2)
        for name in ('Arabs','Confederation','Russians'):
            self.assertEqual(results[name+' breach']['tank'],0)
        for margin in (0,-1):
            tank,air,direct = audit(m,RichStart,margin)
            self.assertEqual(len(direct),18)
            self.assertGreaterEqual(min(direct.values()),5)
            for routes in (tank,air):
                self.assertEqual(routes.keys(),direct.keys())
                self.assertGreaterEqual(min(r.peak for r in routes.values()),2)

    def test_rich_start_relaxes_targeting_only_for_the_two_v3_siege_teams(self):
        m,_,_ = checked_generate(self.path,RichStart)
        sec = sections(m)
        teams = [sec(k) for k in sec('TeamTypes').values()]
        launchers = {t['Name']:(t['House'],sec(t['Script'])['0'],t['OnlyTargetHouseEnemy'])
                     for t in teams if sec(t['TaskForce'])['0']=='2,V3'}
        self.assertEqual(launchers,{
            'West siege':('Arabs','0,7','no'),
            'East siege':('Confederation','0,7','no'),
            'East power raid':('Confederation','0,9','yes'),
        })
        self.assertEqual({o.name for o in RichStart.production.assaults if not o.only_target_house_enemy},
                         {'West siege','East siege'})

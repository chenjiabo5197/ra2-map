"""Offline regression tests for the packaged map, renderer, and mission rules."""
from pathlib import Path
from collections import Counter
from itertools import product
from tempfile import TemporaryDirectory
import unittest

from missions.snow_echo import generate
from dataclasses import replace
from missions.defense_audit import (BeforeFortification, additions, approaches, audit, cannon_losses,
                                     coverage, disk, ground_coverage, power, probe, straight_hits, stress)
from missions.registry import lookup
from ra2map.placement import factory_exit
from ra2map.terrain import box, xy
from missions.levels.grand_bay import GrandBay
from missions.levels.rich_start import RichStart
from missions.levels.rich_defense import RichDefense
from missions.levels.bay_intercept import RichIntercept
from missions.simulation.ground import patrol_cycle, repair_overlap
from missions.pipeline import checked_generate
from missions.probe_echo import candidates, trial
from missions.validators.common import flood, inspect_layout, sections, trigger_tables, verify_foundations
from missions.verify_echo import verify, groups
from ra2map import maplib as ml, render_minimap as rm


class EchoTest(unittest.TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = Path(d.name)/'echo.map'

    def test_overlay(self):
        full = bytearray(range(256))*1024
        self.assertEqual(ml.unpack_overlay(ml.pack_overlay(full)), full)
        # A short literal, relative copy, two absolute copies and fill.
        codes = bytes([130,65,66,16,2,192,0,0,255,3,0,1,0,254,4,0,88,128])
        self.assertEqual(ml.lcw_decode(codes,16),b'ABABABABABABXXXX')
        with self.assertRaises(ValueError):
            ml.lcw_decode(bytes([0,0,128]),3)
        with self.assertRaises(ValueError):
            ml.unpack_overlay('1=AAAA')

    def test_map_round_trip(self):
        generate(self.path)
        m = ml.Map(self.path)
        data = self.path.read_bytes().replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')
        self.path.write_bytes(data)
        text,blocks = ml.read_map(self.path)
        ml.write_map(self.path,text,ml.compress(ml.decompress(blocks)))
        actual = ml.Map(self.path)
        self.assertEqual(actual.tiles,m.tiles)
        self.assertEqual(actual.objects,m.objects)
        self.assertEqual(actual.overlay,m.overlay)

    def test_half_rows(self):
        self.assertEqual(ml.cell(str(ml.code(xy(55.5,93.5,168)))),(150,206))
        with self.assertRaisesRegex(ValueError,'whole map cell'):
            ml.code(xy(55.5,93,168))
        generate(self.path)
        m = ml.Map(self.path)
        p = next(q for q in m.tiles if sum(q)%2==0 and m.inside(q) and m.kind(q)=='snow')
        before = rm.render(m,6,terrain_only=True)
        m.tiles[p]['index']=314
        after = rm.render(m,6,terrain_only=True)
        self.assertNotEqual(before.getpixel(rm.pixels(m,p,6)),after.getpixel(rm.pixels(m,p,6)))

    def test_flak_tracks_escort_instead_of_loading_armor(self):
        generate(self.path)
        original = self.path.read_bytes()
        data = ml.Map(self.path)
        escorts = []
        for _,key in ml.entries(data.sec['TeamTypes']):
            team = dict(ml.entries(data.sec[key]))
            force = dict(ml.entries(data.sec[team['TaskForce']]))
            if not team['Name'].startswith('Wave ') or not any(v.endswith(',HTK') for v in force.values()):
                continue
            escorts.append(team['Name'])
            with self.subTest(wave=team['Name']):
                self.assertEqual(team['Full'], 'no')
                block = data.sec[key].encode('latin1')
                self.path.write_bytes(original.replace(block, block.replace(b'Full=no', b'Full=yes')))
                with self.assertRaisesRegex(ValueError, 'HTK escorts require Full=no'):
                    verify(self.path)
        self.assertEqual(escorts, ['Wave 2','Wave 3','Wave 4','Wave 6'])

    def test_mission(self):
        mission=generate(self.path)
        data,paths,times=verify(self.path)
        self.assertEqual((mission.tiles,mission.ore,mission.trees),(data.tiles,data.overlay,data.terrain))
        self.assertEqual(len(paths),6)
        self.assertEqual(rm.render(data,4,True).size,(624,640))
        self.assertEqual(rm.render(data).size,(672,720))
        first=self.path.read_bytes()
        generate(self.path)
        self.assertEqual(self.path.read_bytes(),first)
        for old,new in [(b'36,0,2,32,0,10',b'36,0,1,32,0,10'),(b'80,1,03030000',b'80,1,03999999')]:
            with self.subTest(old=old):
                self.path.write_bytes(first.replace(old,new))
                with self.assertRaises(ValueError):
                    verify(self.path)

    def test_defense_routes_and_reserve(self):
        mission = generate(self.path)
        data, paths, times = verify(self.path)
        self.assertEqual(data.tiles, mission.tiles)
        self.assertEqual(data.overlay, mission.ore)
        self.assertTrue(all(route[-2:]==[11,6] for route in paths))
        self.assertEqual(min(times),165)
        self.assertTrue(all(b-a>=130 for a,b in zip(sorted(times),sorted(times)[1:])))
        original = self.path.read_bytes()
        for old,new,error in [
                (b'1,13,0,960',b'1,13,0,720','reserve timing'),
                (b'0=2,SREF',b'0=1,SREF','force or script mismatch .*Allied reserve')]:
            with self.subTest(old=old):
                self.assertIn(old, original)
                self.path.write_bytes(original.replace(old,new,1))
                with self.assertRaisesRegex(ValueError,error):
                    verify(self.path)

    def test_large_south_bay(self):
        mission = generate(self.path, GrandBay)
        data, paths, times = verify(self.path, large=True)
        self.assertEqual(data.local,(6,10,156,160))
        self.assertEqual(len(data.tiles),60300)
        self.assertEqual((data.tiles,data.overlay,data.terrain),
                         (mission.tiles,mission.ore,mission.trees))
        self.assertEqual(sorted(times),[t for t,_,_ in GrandBay.waves])
        self.assertTrue(all(route[-2:]==[11,6] for route in paths))
        self.assertEqual(rm.render(data,4,True).size,(624,640))
        # Corrupt the exported terrain to catch edge detours and blocked plots.
        text,blocks = ml.read_map(self.path)
        for issue in ('land detour','rear expansion plot obstructed','convoy route too narrow'):
            with self.subTest(issue=issue):
                tiles = ml.parse_tiles(ml.decompress(blocks))
                for t in tiles:
                    p = t['x'],t['y']
                    u,v = ml.project(*p,data.w)
                    if issue=='land detour' and 22<=u<=23 and 100<=v<=140:
                        t.update(index=0,sub=0,level=0)
                    if issue=='rear expansion plot obstructed' and p==xy(64,151,data.w):
                        t.update(index=314,sub=0,level=0)
                    if issue=='convoy route too narrow' and p==(data.wp[1][0]+2,data.wp[1][1]):
                        t.update(index=314,sub=0,level=0)
                ml.write_map(self.path,text,ml.compress(ml.serialize_tiles(tiles)))
                with self.assertRaisesRegex(ValueError,issue):
                    verify(self.path,large=True)

    def test_outposts_preserve_the_rest_of_the_mission(self):
        class BeforeExpansion(GrandBay):
            outposts = ()

        generate(self.path,BeforeExpansion)
        before = ml.Map(self.path)
        generate(self.path,GrandBay)
        after = ml.Map(self.path)
        # Adding outposts also extends the Soviet base plan that points at them.
        self.assertEqual({s for s in before.sec.keys() | after.sec.keys()
                          if before.sec.get(s)!=after.sec.get(s)},
                         {'Structures','IsoMapPack5','Russians House'})
        self.assertEqual({p:t for p,t in before.tiles.items() if ml.project(*p,before.w)[1]>=73},
                         {p:t for p,t in after.tiles.items() if ml.project(*p,after.w)[1]>=73})
        def soviet_buildings(m):
            return Counter(n for k,h,n,_,_ in m.objects if k=='Structures' and h=='Russians House')
        delta = soviet_buildings(after)-soviet_buildings(before)
        self.assertEqual(delta,Counter(n for n,_,_ in GrandBay.outposts))
        self.assertTrue({'NACNST','NAWEAP','NADEPT','NAREFN','NAHAND','NARADR'}<=delta.keys())
        self.assertTrue(all(delta[name]==0 for name in ('NATECH','NANRCT','NAPOWR')))

    def test_trial_and_site_selection(self):
        base = GrandBay()
        base.layout()
        with self.assertRaisesRegex(ValueError,'occupied'):
            base.foundation('NAHAND',*base.points[7])
        site = next(candidates(base,'NAHAND',41,48))
        counts,waves = trial(GrandBay,[site])
        self.assertEqual(waves,6)
        self.assertEqual(counts['NAHAND'],1+sum(n=='NAHAND' for n,_,_ in
                                                 [*base.defenses,*base.outposts]))
        self.assertNotIn(site,GrandBay.outposts)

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

    def test_production_and_reactor_timing(self):
        """Trace exported orders, not engine travel or factory completion times."""
        generate(self.path,GrandBay)
        m = ml.Map(self.path)
        sec = lambda name: dict(ml.entries(m.sec[name]))
        actions = {k:groups(row,8) for k,row in sec('Actions').items()}
        events = {k:groups(row,3) for k,row in sec('Events').items()}
        delays = {k:int(rows[0][2]) for k,rows in events.items() if rows[0][0]=='13'}
        repeat = {v.split(',')[2] for v in sec('Tags').values() if v.startswith('2,')}
        reactors = {int(actions[k][0][2]):k for k in actions if events[k]==[('48','0','0')]
                    and actions[k][0][0]=='56'}
        end = 4300

        def simulate(losses, lab=None):
            due = {}
            for key,delay in delays.items():
                if sec('Triggers')[key].split(',')[3]!='0':
                    continue
                if ('36','0','3') in events[key]:
                    if lab is None:
                        continue
                    # kirovlab restarted the initial timer when the lab appeared.
                    # Apply that scenario here, without predicting factory output.
                    delay += lab
                due[key] = delay
            due.update({reactors[side]:time for side,time in losses.items()})
            orders = []
            while due:
                key = min(due,key=due.get)
                now = due.pop(key)
                if now>end:
                    break
                if key in repeat:
                    self.assertGreater(delays[key],0)
                    due[key] = now+delays[key]
                for op,_,arg,*_ in actions[key]:
                    if op=='53':
                        due[arg] = now+delays[arg]
                    elif op=='54':
                        due.pop(arg,None)
                    elif op=='4':
                        team = sec(arg)
                        if team['Reinforce']=='no' and team['Aggressive']=='yes':
                            orders.append((now,team['Name']))
                    elif op=='80' and now not in (800,1350):
                        self.assertLessEqual(now,960,'free reinforcement after the opening')
            return sorted(orders)

        opening = sorted((t,o.name) for o in GrandBay.production.assaults
                         for t in range(o.first,end+1,o.period))
        self.assertEqual(simulate({},lab=0),opening)
        self.assertEqual(len({name for _,name in opening}),11)
        self.assertEqual(len({t for t,_ in opening}),len(opening))
        ground = [o for o in opening if o[1]!='North air']
        self.assertEqual(simulate({}),ground)
        expected = sorted(ground + [(2490,'North air'),(3690,'North air')])
        self.assertEqual(simulate({},lab=600),expected)
        self.assertEqual(simulate({},lab=2000),sorted(ground + [(3890,'North air')]))
        for losses in ({0:500},{1:1220},{2:500},{2:2100},{0:900,1:940},{0:1450,1:1750,2:2200}):
            with self.subTest(losses=losses):
                self.assertEqual(simulate(losses,lab=600),expected)

    def test_perimeter_covers_ice_shoulders(self):
        generate(self.path,GrandBay)
        m = ml.Map(self.path)
        original = self.path.read_bytes()
        damaged = original
        for cell,tag in ml.entries(m.sec['CellTags']):
            if m.kind(ml.cell(cell))=='ice':
                damaged = damaged.replace(f'{cell}={tag}\n'.encode(),b'')
        self.assertTrue(len(damaged)<len(original))
        self.path.write_bytes(damaged)
        with self.assertRaisesRegex(ValueError,'uncovered perimeter route'):
            verify(self.path,large=True)

    def test_damaged_support_orders(self):
        generate(self.path,GrandBay)
        original = self.path.read_bytes()
        for source,replacement,error in [
                (b'Harvester=1',b'Harvester=6','native miner replacement'),
                (b'0=11,10',b'0=11,9','force or script mismatch .*Replace miner'),
                (b'1,SENGINEER',b'1,ENGINEER','force or script mismatch .*Secure oil 18'),
                (b'0=1,18',b'0=1,19','force or script mismatch .*Secure oil 18'),
                (b'=1,1,0,1\n',b'=1,1,0,8\n','trigger payload .*Intercept 14'),
                (b'CanPassiveAquire=yes',b'CanPassiveAquire=no','Kirov engagement'),
                (b'0=0,3\n1=0,1',b'0=0,1\n1=0,1','attack target'),
                (b'0=0,9\n1=0,1',b'0=0,1\n1=0,1','attack target'),
                (b'0=0,2\n1=0,1',b'0=3,16\n1=0,1','attack target'),
                (b'1=0,8\n',b'1=0,0\n','bad garrison patrol')]:
            with self.subTest(source=source):
                self.assertIn(source,original)
                self.path.write_bytes(original.replace(source,replacement,1))
                with self.assertRaisesRegex(ValueError,error):
                    verify(self.path,large=True)

    def test_damaged_economy(self):
        generate(self.path,GrandBay)
        original = self.path.read_bytes()
        m = ml.Map(self.path)
        sec = lambda name: dict(ml.entries(m.sec[name]))
        depots = [v for v in sec('Triggers').values() if v.split(',')[4:7]==['0','1','1']]
        self.assertEqual(len(depots),2)
        mask = depots[0].encode()
        for source,replacement,error in [
                (mask,mask.replace(b',0,1,1,0',b',0,0,1,0'),'wrong economy'),
                (b'ProduceCashStartup=5000',b'ProduceCashStartup=10000','ore depot rules'),
                (b'PurifierBonus=25%',b'PurifierBonus=50%','campaign economy'),
                (b'1,14,0,8,0,0,0,0,A',b'1,14,0,1,0,0,0,0,A','ore depot transfer')]:
            with self.subTest(source=source):
                self.assertIn(source,original)
                self.path.write_bytes(original.replace(source,replacement,1))
                with self.assertRaisesRegex(ValueError,error):
                    verify(self.path,large=True)

    def test_damaged_production_rules(self):
        generate(self.path,GrandBay)
        original = self.path.read_bytes()
        m = ml.Map(self.path)
        sec = lambda name: dict(ml.entries(m.sec[name]))
        actions = {k:groups(row,8) for k,row in sec('Actions').items()}
        loops = sorted({a[2] for rows in actions.values() for a in rows if a[0]=='53'})
        self.assertEqual(len(loops),11)
        for source,replacement,error in [
                (b',Harvest,0200',b',Guard,0200','inactive Soviet miner'),
                (b'3,3,0,8,0',b'3,3,0,1,0','production not started'),
                (b'2,West armor repeat 1',b'0,West armor repeat 1','repeat mode'),
                (f'53,2,{loops[0]}'.encode(),f'53,2,{loops[1]}'.encode(),
                 'recurring production|wrong initial trigger state'),
                (b'1,56,0,0,0,0,0,0,A',f'2,56,0,0,0,0,0,0,A,54,2,{loops[0]},0,0,0,0,A'.encode(),
                 'reactors must not disable'),
                (b'2,West sentries relief 1',b'0,West sentries relief 1','repeat mode'),
                (b'Max=2',b'Max=1','factory recruitment'),
                (b'1,32,0,6',b'1,32,0,7','expected one Allied lab watch'),
                (b'2,13,0,1890,36,0,3',b'1,13,0,1890','tech condition'),
                (b'Autocreate=yes',b'Autocreate=no','factory recruitment')]:
            with self.subTest(source=source):
                self.assertIn(source,original)
                self.path.write_bytes(original.replace(source,replacement,1))
                with self.assertRaisesRegex(ValueError,error):
                    verify(self.path,large=True)

    def test_damaged_rebuild_plan(self):
        generate(self.path,GrandBay)
        original = self.path.read_bytes()
        m = ml.Map(self.path)
        house = dict(ml.entries(m.sec['Russians House']))
        first = f"000={house['000']}".encode()
        duplicate = f"000={house['001']}".encode()
        for replacement,error in [(b'; missing node','base plan count'),
                                  (duplicate,'duplicate or unexpected base node')]:
            with self.subTest(error=error):
                self.assertIn(first,original)
                self.path.write_bytes(original.replace(first,replacement,1))
                with self.assertRaisesRegex(ValueError,error):
                    verify(self.path,large=True)

    def test_damaged_counterattack(self):
        generate(self.path,GrandBay)
        original = self.path.read_bytes()
        m = ml.Map(self.path)
        sec = lambda name: dict(ml.entries(m.sec[name]))
        name,timer,_,_ = GrandBay.counterattacks[0]
        team, = [k for k in sec('TeamTypes').values() if sec(k)['Name']==name]
        block = m.sec[team].encode('latin1')
        self.assertIn(b'Full=no',block)
        self.path.write_bytes(original.replace(block, block.replace(b'Full=no',b'Full=yes')))
        with self.assertRaisesRegex(ValueError,'HTK escorts require Full=no'):
            verify(self.path, large=True)
        # Both timers are individually legal, but each belongs to its own route.
        event = f'1,13,0,{timer}'.encode()
        other = f'1,13,0,{GrandBay.counterattacks[1][1]}'.encode()
        self.assertIn(event,original)
        self.path.write_bytes(original.replace(event,other,1))
        with self.assertRaisesRegex(ValueError,'counterattack timing'):
            verify(self.path, large=True)


if __name__=='__main__':
    unittest.main(verbosity=2)

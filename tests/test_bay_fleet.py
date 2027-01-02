"""South Bay ship placement and the recorded two-stage fleet transfer."""
from collections import Counter
from dataclasses import replace
from math import dist
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from missions.levels.bay_intercept import RichIntercept
from missions.levels.bay_fleet import RichSector, RichSectorOnce, RichSectorReady, RichSectorCover
from missions.levels.rich_defense import RichEscort
from missions.pipeline import checked_generate, verify
from missions.registry import lookup
from missions.simulation.fleet import Screen, air_options, clear_water, paired_screen, simultaneous, verify_screen
from missions.simulation.ground import patrol_cycle
from missions.simulation.orders import read_orders, times
from missions.validators.common import flood, inspect_layout, sections, trigger_tables
from ra2map.maplib import project
from ra2map.placement import FOUNDATIONS
from ra2map.terrain import box


class FleetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = lookup(1,'rich-fleet')
        with TemporaryDirectory() as folder:
            path = Path(folder)/cls.spec.filename
            cls.m,_,_ = checked_generate(path,cls.spec.cls)
            cls.data = path.read_bytes()
            cls.control,_,_ = checked_generate(path,RichEscort)
            cls.sector,_,_ = checked_generate(path,RichSector)
            cls.sector_data = path.read_bytes()
            cls.cover,_,_ = checked_generate(path,RichSectorCover)

    def test_only_added_ships_and_western_response(self):
        m = self.m
        self.assertEqual(m.tiles,self.control.tiles)
        self.assertEqual(m.overlay,self.control.overlay)
        self.assertEqual(m.terrain,self.control.terrain)
        self.assertEqual(self.spec.cls.production,RichIntercept.production)
        self.assertEqual(self.spec.cls.production.assaults,RichEscort.production.assaults)
        self.assertEqual(self.spec.cls.patrol_points,RichIntercept.patrol_points)
        self.assertEqual(self.spec.cls.player_oil,RichEscort.player_oil)
        self.assertEqual(len(self.spec.cls.player_oil),8)
        def unchanged(level):
            # The one-shot reserve tag moves between two western vehicles.
            return [(k,h,n,p,r[:7]+r[8:] if k=='Units' else r)
                    for k,h,n,p,r in level.objects if n not in ('DEST','SUB')]
        self.assertEqual(unchanged(m),unchanged(self.control))
        navy = [(h,n,r) for _,h,n,_,r in m.objects if n in ('DEST','SUB')]
        self.assertEqual(Counter(n for h,n,r in navy),{'SUB':164,'DEST':27})
        for h,n,r in navy:
            self.assertNotEqual(h,'Alliance House')
            self.assertEqual((r[2],r[6],r[7],r[-2:]),('256','Guard','None',['0','0']))
            self.assertEqual(h=='French House',n=='DEST')

    def test_lakes_have_supported_cruisers_and_room_to_land(self):
        new = Screen(self.sector)
        self.assertEqual(Screen(self.control).guards['AEGIS'],new.guards['AEGIS'])
        self.assertEqual(len(new.guards['SUB']),36)
        self.assertEqual(len(new.guards['DEST']),12)
        for lake in new.lakes:
            options = list(new.landing_options(lake))
            self.assertTrue(any(n for _,n,_ in options))
            self.assertTrue(any(not exposed for _,_,exposed in options))
            self.assertTrue(any(new.contacts(p) for p in lake & new.guards['AEGIS']))
        with self.assertRaisesRegex(ValueError,'lack support'):
            verify_screen(self.control)

    def test_naval_patrols_are_local_one_shots_from_separate_yards(self):
        m = self.sector
        screen = Screen(m)
        sec = sections(m)
        triggers,_,events,actions,bound,modes = trigger_tables(sec)
        player, = [i for i,n in sec('Countries').items() if n==RichSector.player]
        alarms = {p:r[7] for _,_,n,p,r in m.objects if n=='AEGIS' and r[7]!='None'}
        self.assertEqual(alarms.keys(),screen.outer)
        self.assertEqual(len(set(alarms.values())),2)
        mobile = {p for _,_,n,p,r in m.objects if n=='SUB' and r[6]=='Area Guard'}
        self.assertEqual(len(mobile),10)
        self.assertTrue(all(lake & mobile for lake in screen.lakes))
        responses = list(screen.patrols(m,RichSector))
        self.assertEqual({owner for owner,*_ in responses},{'Arabs','Confederation'})
        for owner,stops,path,ships in responses:
            key, = {bound[alarms[p]] for p in ships}
            self.assertEqual((events[key],modes[key]),([('44','0',player)],'0'))
            self.assertEqual(triggers[key].split(',')[0],owner)
            build, = actions[key]
            self.assertEqual(build[:2],('4','1'))
            team = sec(build[2])
            self.assertEqual((team['House'],team['OnlyTargetHouseEnemy']),(owner,'no'))
            force = sec(team['TaskForce'])
            self.assertEqual([v for k,v in force.items() if k.isdigit()],['2,HYD','1,SUB'])
            self.assertEqual(len(stops),3)
            self.assertTrue(set(stops)<=set(path)<=screen.free)
            self.assertTrue(any(v.startswith('NAYARD,') for v in sec(owner+' House').values()))
        for start,via in RichSector.approaches.items():
            self.assertEqual([m.wp[i] for i in via],[self.control.wp[i] for i in RichEscort.approaches[start]])
        alarm = next(g for g in RichSector.production.guards if g.on_attack)
        for conflict in ({'once_at':60},{'first_at':90},{'period':30},{'on_loss':('SUB',1,1)}):
            with self.assertRaisesRegex(ValueError,'attack alarm'):
                replace(alarm,**conflict)

    def test_single_batch_only_gates_two_local_ship_orders_and_disables_replacements(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/self.spec.filename
            m,_,_ = checked_generate(path,RichSectorOnce)
            data = path.read_bytes()
        old,sec = sections(self.sector),sections(m)
        triggers,_,events,actions,_,modes = trigger_tables(sec)
        keys = {k for k,v in triggers.items() if 'bay patrol relief' in v}
        self.assertEqual({triggers[k].split(',')[0] for k in keys},{'Arabs','Confederation'})
        teams = {actions[k][0][2] for k in keys}
        self.assertEqual(len(keys),2)
        self.assertEqual(len(teams),2)
        self.assertEqual({k for k in m.sec.keys()|self.sector.sec.keys()
                          if m.sec.get(k)!=self.sector.sec.get(k)},teams|{'Events'})
        self.assertEqual({k for k,v in sec('Events').items() if old('Events')[k]!=v},keys)
        for k in keys:
            self.assertEqual((events[k],modes[k]),([('44','0','1'),('32','0','61')],'0'))
            team = actions[k][0][2]
            self.assertEqual(sec(team),dict(old(team),Reinforce='no'))
            self.assertEqual(sec(team)['House'],triggers[k].split(',')[0])
        self.assertIn(b'rich-sector-once',data)
        self.assertEqual(list(read_orders(m,RichSectorOnce,600,breaches={14:5000})),
                         list(read_orders(self.sector,RichSector,600,breaches={14:5000})))
        orders = [o for o in read_orders(m,RichSectorOnce) if o.name.endswith('bay patrol')]
        self.assertEqual([(o.role,o.first,o.period) for o in orders],[('补防',None,None)]*2)
        with self.assertRaisesRegex(ValueError,'naval garrison'):
            replace(RichSectorOnce.production.guards[-1],factory='NAWEAP')

    def test_northern_sentries_are_independent_without_reordering_the_guards(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/self.spec.filename
            base,_,_ = checked_generate(path,RichSectorOnce)
            fixed,_,_ = checked_generate(path,RichSectorReady)
            data = path.read_bytes()
        self.assertEqual({k for k in base.sec.keys()|fixed.sec.keys()
                          if base.sec.get(k)!=fixed.sec.get(k)},{'Units'})
        changed = Counter()
        for before,after in zip(base.objects,fixed.objects,strict=True):
            if before==after:
                continue
            category,owner,kind,pos,row = before
            self.assertEqual((category,owner,row[-2:]),('Units','Russians House',['1','0']))
            self.assertEqual(after,(category,owner,kind,pos,[*row[:-2],'0','0']))
            changed[kind] += 1
        self.assertEqual(changed,Counter(HTNK=8,HTK=1))
        self.assertIn(b'rich-sector-ready',data)
        guards = [g for g in RichSectorReady.production.guards if g.rally==17 and g.once_at]
        self.assertEqual([g.once_at for g in guards],[630,1260,1890])
        self.assertTrue(all(g.force==((2,'HTNK'),(1,'HTK')) and g.reinforce for g in guards))
        self.assertEqual(len([g for g in RichSectorReady.production.guards
                              if g.factory=='NAYARD' and g.needs_shipyard and not g.reinforce]),2)

    def test_full_sentry_orders_leave_the_northern_attack_schedule_intact(self):
        from missions.levels.rich_start import NORTH
        from missions.simulation.combined_arms import scenarios
        from missions.simulation.factories import factories, production_queue
        with TemporaryDirectory() as folder:
            m,_,_ = checked_generate(Path(folder)/self.spec.filename,RichSectorReady)
        plans = list(scenarios(m,RichSectorReady))
        self.assertEqual(len(plans),32)
        for plan in plans:
            group = factories(plan)[NORTH]
            other = [o for o in group if not o.name.startswith('Lab sentries')]
            full = list(production_queue(group,5800,triple=True))
            self.assertEqual([(t,b,e) for o,t,b,e in full if o not in other],
                             [(9450,9450,9942),(18900,18900,19392),(28350,28350,28842)])
            self.assertEqual([row for row in full if row[0] in other],
                             list(production_queue(other,5800,triple=True)))

    def test_miswired_aegis_alarm_is_rejected(self):
        tags = {r[7] for _,_,n,p,r in self.sector.objects if n=='AEGIS' and r[7]!='None'}
        a,b = sorted(t.encode() for t in tags)
        with TemporaryDirectory() as folder:
            path = Path(folder)/self.spec.filename
            path.write_bytes(self.sector_data.replace(b',Guard,'+a+b',',b',Guard,'+b+b',',1))
            with self.assertRaisesRegex(ValueError,'attack attachments'):
                verify(path,RichSector)

    def test_escort_alarm_includes_both_sides_of_the_alliance_but_only_one_bay(self):
        m = self.cover
        screen = Screen(m)
        sec = sections(m)
        triggers,_,events,actions,bound,modes = trigger_tables(sec)
        tagged = {p:r[7] for _,_,n,p,r in m.objects if n in screen.guards and r[7]!='None'}
        self.assertEqual(len(set(tagged.values())),2)
        self.assertTrue(all(tagged.keys().isdisjoint(lake) for lake in screen.lakes))
        for owner,stops,path,ships in screen.patrols(m,RichSectorCover):
            local = flood(screen.sea,stops[0]) & set.union(*screen.guards.values())
            tag, = {tagged[p] for p in ships}
            self.assertEqual({p for p in tagged if tagged[p]==tag},local)
            self.assertEqual(len(local),36)
            self.assertTrue(set(path)<=screen.free)
            k = bound[tag]
            self.assertEqual((triggers[k].split(',')[0],modes[k]),(owner,'0'))
            self.assertEqual(events[k],[('44','0','1'),('32','0','61'),('32','0','13')])
            action, = actions[k]
            team = sec(action[2])
            self.assertEqual((action[0],team['House'],team['Reinforce']),('4',owner,'no'))
            force = sec(team['TaskForce'])
            self.assertEqual([v for i,v in force.items() if i.isdigit()],['2,HYD','1,SUB'])
        with self.assertRaisesRegex(ValueError,'shipyard check'):
            replace(RichSectorCover.production.guards[-1],needs_shipyard=False)

    def test_cover_preserves_land_response_and_improves_both_sonar_assumptions(self):
        old,new = Screen(self.sector),Screen(self.cover)
        self.assertEqual(RichSectorCover.production.assaults,RichSectorReady.production.assaults)
        self.assertEqual(RichSectorCover.armor_recruitment,RichSectorReady.armor_recruitment)
        self.assertEqual(RichSectorCover.reserve_recruitment,RichSectorReady.reserve_recruitment)
        for alarm in ({14:6869},{15:6869},{14:5000,15:6500,17:6800}):
            self.assertEqual(list(read_orders(self.cover,RichSectorCover,600,breaches=alarm)),
                             list(read_orders(self.sector,RichSector,600,breaches=alarm)))
        for lake in old.lakes:
            for n in old.guards:
                self.assertEqual(lake & old.guards[n],lake & new.guards[n])
        self.assertEqual(new.home,old.home)
        self.assertEqual(len(new.guards['HYD']),12)
        jointly_guarded = lambda s: sum(min(pair)>0 for pair in s.close_cover().values())
        self.assertGreater(jointly_guarded(new),jointly_guarded(old))
        for opts in ({},{'sensor':7,'diagonal':True}):
            before,after = old.approaches(**opts),new.approaches(**opts)
            self.assertLess(sum(map(len,after.values())),sum(map(len,before.values())))
            for coast in (lambda s:s.west,lambda s:s.outer-s.west):
                self.assertLess(len(coast(new)&after.keys()),len(coast(old)&before.keys()))

    def test_standing_scorpions_contribute_but_clearing_the_bay_still_matters(self):
        screen = Screen(self.cover)
        damaged = set(screen.approaches())
        scores = paired_screen(self.cover,{'full':(set(),set()),'exposed':(damaged,set()),
            'escorts':(screen.outer,set()),'clear':(screen.outer|screen.guards['HYD'],set())})
        releases = {key:sum(n>=5 for n in counts.values()) for key,counts in scores.items()}
        self.assertEqual(releases['exposed'],releases['full'])
        self.assertLess(releases['full'],releases['escorts'])
        self.assertLess(releases['escorts'],releases['clear'])

    def test_local_damage_and_delayed_air_cover(self):
        m = self.sector
        screen = Screen(m)
        accessible = screen.approaches()
        self.assertTrue(screen.approaches(reach=5).keys()<=accessible.keys())
        self.assertTrue(accessible.keys()<=screen.approaches(sensor=7,diagonal=True).keys())
        scenarios = {'intact':(set(),set())}
        for owner,stops,path,ships in screen.patrols(m,RichSector):
            self.assertTrue(0<len(ships & accessible.keys())<len(ships))
            lost = {c for c in ships if any(dist(p,c)<=7 and clear_water(p,c,screen.sea) for p in path)}
            scenarios[owner] = lost,set()
            for i,(x,y) in enumerate(stops):
                scenarios[owner,i] = lost,{(x-1,y),(x+1,y)}
        scores = paired_screen(m,scenarios)
        self.assertEqual(scores['intact'],air_options(m,set(),alternate=True,sizes=(8,))[8])
        def options(key):
            return {p for p,n in scores[key].items() if n>=5}
        for owner in ('Arabs','Confederation'):
            new = options(owner)-options('intact')
            self.assertTrue(new)
            # Timing should matter, while some gains survive the patrol.
            self.assertTrue(any(0<len(options((owner,i)) & new)<len(new) for i in range(3)))

    def test_sector_relief_uses_factories_and_preserves_the_player_opening(self):
        def player(m):
            # Additional factory orders shift auto-allocated depot IDs. Compare
            # the actual transfer trigger, timing and recipient at each depot.
            trig,_,events,actions,bound,modes = trigger_tables(sections(m))
            rows = []
            for kind,h,n,p,row in m.objects:
                if h not in ('Alliance House','Neutral House'):
                    continue
                if kind=='Structures' and h=='Neutral House' and n in ('CAFARM01','CAFARM02'):
                    k = bound[row[6]]
                    row = [*row[:6],(trig[k],events[k],actions[k],modes[k]),*row[7:]]
                rows.append((kind,h,n,p,row))
            return rows
        self.assertEqual(player(self.sector),player(self.m))
        self.assertEqual(self.m.overlay,self.sector.overlay)
        self.assertEqual(self.m.terrain,self.sector.terrain)
        self.assertEqual(RichSector.production.air_clock,RichEscort.production.air_clock)
        self.assertEqual(RichSector.production.credits,RichEscort.production.credits)
        self.assertEqual(RichSector.waves,RichEscort.waves)
        sec = sections(self.sector)
        trig,_,_,actions,_,mode = trigger_tables(sec)
        intercepts = {v.split(',')[2]:k for k,v in trig.items() if v.split(',')[2].startswith('Intercept ')}
        self.assertEqual(set(intercepts),{f'Intercept {wp}' for wp in RichSector.rallies})
        for name,k in intercepts.items():
            self.assertEqual(mode[k],'0')
            self.assertEqual(actions[k][0][0],'4')
            team = sec(actions[k][0][2])
            self.assertEqual(team['Name'],name)
            self.assertEqual(team['House'],RichSector.command_for(int(name.split()[-1])))
        self.assertEqual(RichSector.patrol_points.keys()-RichEscort.patrol_points.keys(),
                         {i for pair in RichSector.intercept_routes.values() for i in pair})
        self.assertTrue(all(g.period is None for g in RichSector.production.guards))

    def test_outer_intercepts_return_to_local_posts_without_replacement(self):
        sec = sections(self.sector)
        teams = {sec(k)['Name']:sec(k) for k in sec('TeamTypes').values()}
        for wp,front,rear in ((14,77,78),(15,79,80),(17,81,82)):
            team = teams[f'Intercept {wp}']
            self.assertEqual((team['Reinforce'],team['AreTeamMembersRecruitable']),('no','no'))
            self.assertEqual([v for k,v in sec(team['Script']).items() if k.isdigit()],
                             [f'3,{front}','5,2',f'3,{rear}','5,2','6,1'])
            self.assertGreater(project(*self.sector.wp[front],self.sector.w)[1],
                               project(*self.sector.wp[rear],self.sector.w)[1])

    def test_forward_sections_support_more_guns_before_an_alarm(self):
        def support(m,cls,line,station):
            layout = inspect_layout(m,sections(m),cls)
            g, = [g for g in cls.production.guards if g.station==station]
            self.assertEqual(g.rally,line)
            self.assertIsNotNone(g.once_at)
            def route_cells(route):
                return set(patrol_cycle(layout.land-layout.occupied,[m.wp[i] for i in route]))
            cycle = route_cells((station,*g.via))
            if line in cls.intercept_routes:
                self.assertTrue(cycle.isdisjoint(route_cells(cls.intercept_routes[line])))
                self.assertTrue(cycle.isdisjoint(route_cells(cls.perimeter_patrols[line].route)))
            guns = []
            for _,_,kind,p,_ in m.objects:
                u,v = project(*p,m.w)
                if kind=='GTGCAN' and v>80 and (14 if u<75 else 15 if u>95 else 17)==line:
                    guns.append(box(*p,*FOUNDATIONS[kind]))
            return sum(any(dist(q,r)<=8 for q in gun for r in cycle) for gun in guns)
        for wp,station in ((14,55),(15,62),(17,69)):
            self.assertGreater(support(self.sector,RichSector,wp,station),
                               support(self.control,RichEscort,wp,station))

    def test_counter_raids_replace_one_lane_and_keep_the_other_independent(self):
        for line,prior,other,force,target in (
                (14,'East power raid','West miners raid',('1,V3','3,HTNK'),'0,9'),
                (15,'West miners raid','East power raid',('4,HTNK',),'0,3')):
            for tick in (500,2640,5964):
                orders = {o.name:o for o in read_orders(self.sector,RichSector,600,breaches={line:tick})}
                raid = orders[f'Counter raid {line}']
                follow = orders[raid.name+' follow']
                self.assertEqual((raid.force,raid.script),(force,(target,'0,1')))
                self.assertEqual((raid.first,raid.period,follow.first,follow.period),
                                 (tick,None,max(2640,tick+720),720))
                self.assertEqual((follow.force,follow.script),(raid.force,raid.script))
                self.assertEqual(raid.owner,orders[prior].owner)
                self.assertNotEqual(raid.owner,orders[f'Intercept {line}'].owner)
                self.assertTrue(all(t<tick for t in times(orders[prior],12000)))
                self.assertIsNone(orders[other].stop)

    def test_sector_coastal_siege_redistributes_the_same_factory_orders(self):
        from missions.simulation.combined_arms import SHORE
        from missions.simulation.orders import requested_units
        old = {o.name:o for o in RichEscort.production.assaults}
        new = {o.name:o for o in RichSector.production.assaults}
        self.assertEqual(new.keys(),old.keys())
        self.assertEqual({k for k in old if old[k]!=new[k]},set(SHORE))
        self.assertEqual(len(SHORE),6)
        self.assertEqual(RichSector.rounds,RichEscort.rounds)
        self.assertEqual(RichSector.intercepts[17],(((2,'APOC'),),False))
        orders = {o.name:o for o in read_orders(self.sector,RichSector) if o.name in SHORE}
        for coast,first,target,escort_time,escort_target in (
                ('West',1373,7,1830,6),('East',1768,6,1385,7)):
            armor,siege,escort = (orders[coast+' '+k] for k in ('armor','siege','escort'))
            self.assertEqual({armor.owner,siege.owner,escort.owner},{RichSector.command_for(new[siege.name].lane)})
            self.assertEqual((armor.first,armor.period,armor.force),(1050,360,('4,HTNK',)))
            self.assertEqual((siege.first,siege.period,siege.force),(first,720,('2,V3','2,HTNK')))
            self.assertEqual((escort.first,escort.period,escort.force),(escort_time,720,('3,HTNK','1,HTK')))
            self.assertFalse(siege.restricted)
            self.assertEqual(siege.script,(f'0,{target}','0,1'))
            self.assertEqual(escort.script,(f'0,{escort_target}','0,1'))
            opening,initial = requested_units((armor,siege,escort),1199)
            self.assertEqual((opening,initial),(1,Counter(HTNK=4)))
            for cycles in (1,3,12):
                count,units = requested_units((armor,siege,escort),1199+720*cycles)
                self.assertEqual(count-opening,4*cycles)
                self.assertEqual(units-initial,Counter(HTNK=13*cycles,V3=2*cycles,HTK=cycles))
        changes = (RichSector.armor_recruitment | RichSector.reserve_recruitment).keys() - (
            RichEscort.armor_recruitment | RichEscort.reserve_recruitment).keys()
        self.assertEqual(Counter((n,RichSector.owner_at('Russians',u)) for n,u,_ in changes),
                         {('HTNK','Arabs'):5,('HTNK','Confederation'):5})

    def test_sector_stagger_with_and_without_paired_v3(self):
        from missions.simulation.combined_arms import gaps, previous, scenarios
        from missions.simulation.factories import FactoryLoss
        from missions.simulation.timing import overlaps
        def within(orders,**options):
            rows = [abs(g) for role,g,_ in gaps(orders,**options) if role=='siege']
            self.assertEqual(len(rows),22)
            return sum(x<=450 for x in rows)
        plans = list(scenarios(self.sector,RichSector))
        self.assertEqual(len(plans),32)
        for plan in plans:
            self.assertFalse(list(overlaps(plan)))
            for paired in (True,False):
                self.assertGreater(within(plan,paired=paired),within(list(previous(plan)),paired=paired))
            self.assertLess(within(plan,loss=FactoryLoss(5000)),within(plan))

    def test_both_arms_of_a_breach_can_still_get_a_factory(self):
        from missions.simulation.combined_arms import alarm_waits
        for line in (14,15):
            rows = list(alarm_waits(self.sector,RichSector,line))
            for name in (f'Intercept {line}',f'Counter raid {line}'):
                prior,current = ([w for label,n,w in rows if n==name and label==wanted]
                                  for wanted in ('原排期','协同版'))
                self.assertEqual((len(prior),len(current)),(48,48))
                self.assertLess(sum(current),sum(prior))
                self.assertGreater(current.count(0),0)

    def test_disabling_a_flank_opens_air_options(self):
        m = self.sector
        screen = Screen(m)
        before = air_options(m,set())[8]
        self.assertEqual(len(before),65)
        for lost in (screen.west,screen.outer-screen.west):
            after = air_options(m,lost)[8]
            self.assertTrue(any(before[p]<5<=after[p] for p in before))

    def test_no_shooting_through_land_or_counting_a_shared_boat_twice(self):
        water = {(0,0),(1,1),(2,2)}
        self.assertTrue(clear_water((0,0),(2,2),water))
        self.assertFalse(clear_water((0,0),(2,2),water-{(1,1)}))
        self.assertEqual(simultaneous([{1,2},{1},{1}]),2)
        self.assertEqual(simultaneous([{1,2},{1},{2,3}]),3)
        self.assertEqual(simultaneous([set(),set()]),0)

    def test_corrupt_destroyer_fails_readback(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/self.spec.filename
            corrupt = self.data.replace(b'French House,DEST,256,',b'French House,DEST,100,',1)
            self.assertNotEqual(corrupt,self.data)
            path.write_bytes(corrupt)
            with self.assertRaisesRegex(ValueError,'health'):
                verify(path,self.spec.cls)

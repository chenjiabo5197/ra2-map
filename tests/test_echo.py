"""Offline regression tests for the packaged map, renderer, and mission rules."""
from pathlib import Path
from collections import Counter
from dataclasses import replace
from tempfile import TemporaryDirectory
import unittest

from missions.snow_echo import OUTPUT_ROOT, Mission, generate, W, H, LOCAL, xy
from missions.grand_bay import GrandBay
from missions.fronts import CoordinatedFronts, Fronts, GlobalFronts
from missions.probe_echo import candidates, trial
from missions.south_bay import SouthBay
from missions.verify_echo import verify, groups, verify_coordinated_orders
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
        # A clean checkout has no maps. Also exercise the historical sample if installed.
        source = self.path.with_name('generated.map')
        generate(source)
        sample = OUTPUT_ROOT / '对照测试' / 'A_完全原始.map'
        for path in (source,sample) if sample.is_file() else (source,):
            with self.subTest(source=path.name):
                m = ml.Map(path)
                if path==sample:
                    self.assertEqual(len(m.tiles),8330)
                    self.assertEqual(len(m.overlay),8)
                    self.assertEqual(m.overlay[93,110],(30,3))
                    self.assertEqual(rm.render(m).size,(240,280))
                    self.assertEqual(rm.render(m,4,True).size,(212,220))
                data = path.read_bytes().replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')
                self.path.write_bytes(data)
                text,blocks = ml.read_map(self.path)
                ml.write_map(self.path,text,ml.compress(ml.decompress(blocks)))
                actual = ml.Map(self.path)
                self.assertEqual(actual.tiles,m.tiles)
                self.assertEqual(actual.objects,m.objects)
                self.assertEqual(actual.overlay,m.overlay)

    def test_half_rows(self):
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
            if not any(v.endswith(',HTK') for v in force.values()):
                continue
            escorts.append(team['Name'])
            with self.subTest(wave=team['Name']):
                self.assertEqual(team['Full'], 'no')
                block = data.sec[key].encode('latin1')
                self.path.write_bytes(original.replace(block, block.replace(b'Full=no', b'Full=yes')))
                with self.assertRaisesRegex(ValueError, 'HTK escorts require Full=no'):
                    verify(self.path)
        self.assertEqual(escorts, ['Wave 2','Wave 3','Wave 4'])

    def test_mission(self):
        mission=generate(self.path)
        data,paths,times=verify(self.path)
        self.assertEqual((mission.tiles,mission.ore,mission.trees),(data.tiles,data.overlay,data.terrain))
        self.assertEqual(len(paths),6)
        self.assertEqual(rm.render(data,4,True).size,(LOCAL[2]*4,LOCAL[3]*4))
        self.assertEqual(rm.render(data).size,(W*4,H*4))
        first=self.path.read_bytes()
        generate(self.path)
        self.assertEqual(self.path.read_bytes(),first)
        for old,new in [(b'36,0,2,32,0,10',b'36,0,1,32,0,10'),(b'80,1,03030000',b'80,1,03999999')]:
            with self.subTest(old=old):
                self.path.write_bytes(first.replace(old,new))
                with self.assertRaises(ValueError):
                    verify(self.path)

    def test_defense_routes_and_reserve(self):
        mission = generate(self.path, SouthBay)
        data, paths, times = verify(self.path, defense=True)
        self.assertEqual(data.tiles, mission.tiles)
        self.assertEqual(data.overlay, mission.ore)
        self.assertTrue(all(route[-2:]==[11,6] for route in paths))
        self.assertTrue(min(times)>min(t for t,_,_ in Mission.waves))
        self.assertTrue(all(b-a>=130 for a,b in zip(sorted(times),sorted(times)[1:])))
        original = self.path.read_bytes()
        for old,new,error in [
                (b'54,2,01000010',b'54,2,01000011','wrong reinforcement cutoff'),
                (b'1,13,0,960',b'1,13,0,720','reserve timing'),
                (b'0=2,SREF',b'0=1,SREF','allied reserve'),
                (b'Full=no',b'Full=yes','HTK escorts require Full=no')]:
            with self.subTest(old=old):
                self.assertIn(old, original)
                self.path.write_bytes(original.replace(old,new,1))
                with self.assertRaisesRegex(ValueError,error):
                    verify(self.path,defense=True)

    def test_defense_no_back_door(self):
        generate(self.path, SouthBay)
        text,blocks = ml.read_map(self.path)
        tiles = ml.parse_tiles(ml.decompress(blocks))
        # Carve a path through the western bay. The check must catch even this narrow detour.
        for t in tiles:
            u,v = ml.project(t['x'],t['y'],W)
            if 14<=u<=15 and 54<=v<=72:
                t.update(index=0,sub=0,level=0)
        ml.write_map(self.path,text,ml.compress(ml.serialize_tiles(tiles)))
        with self.assertRaisesRegex(ValueError,'land detour'):
            verify(self.path,defense=True)

    def test_large_south_bay(self):
        mission = generate(self.path, GrandBay)
        data, paths, times = verify(self.path, large=True)
        self.assertEqual(data.local[2:], (2*LOCAL[2],2*LOCAL[3]))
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

    def test_global_ai_pair(self):
        generate(self.path,Fronts)
        first = self.path.read_bytes()
        m,paths,times = verify(self.path,fronts='A')
        self.assertEqual(sorted(times),[r[0] for r in GrandBay.waves])
        self.assertEqual(len(paths),6)
        self.assertEqual(len(m.overlay),1511)
        generate(self.path,GlobalFronts)
        verify(self.path,fronts='B')
        self.assertEqual(first.count(b'IgnoreGlobalAITriggers=yes'),1)
        self.assertEqual(self.path.read_bytes(),first.replace(
            b'IgnoreGlobalAITriggers=yes',b'IgnoreGlobalAITriggers=no'))

    def test_independent_bases(self):
        generate(self.path,Fronts)
        m = ml.Map(self.path)
        sec = lambda name: dict(ml.entries(m.sec[name]))
        countries = ['Arabs','Confederation','Russians']
        for place,owner in enumerate(countries):
            house = owner+' House'
            counts = Counter(n for _,h,n,p,f in m.objects if h==house)
            self.assertEqual((counts['NACNST'],counts['NANRCT'],counts['NAREFN']),(1,1,2))
            self.assertEqual((counts['NAWEAP'],counts['HARV']),[(2,3),(2,3),(3,2)][place])
            self.assertEqual(sec(house)['Credits'],['60','60','80'][place])
            self.assertEqual(sec(house)['NodeCount'],['11','11','16'][place])
            self.assertEqual(set(sec(house)['Allies'].split(',')),{c+' House' for c in countries})
        teams = {sec(k)['Name']:sec(k) for k in sec('TeamTypes').values()}
        self.assertEqual({n for n,t in teams.items() if t['AreTeamMembersRecruitable']=='yes'},
                         {'West armor','East armor','West infantry','East infantry'})
        self.assertEqual(sec(teams['North air']['TaskForce'])['0'],'2,ZEP')
        self.assertEqual(teams['North air']['House'],'Russians')
        triggers = sec('Triggers')
        actions = sec('Actions')
        for wp,side,op in [(14,'Arabs','4'),(15,'Confederation','4'),(17,'Russians','80')]:
            key, = [k for k,v in triggers.items() if v.split(',')[2]==f'Intercept {wp}']
            self.assertEqual(triggers[key].split(',')[0],side)
            self.assertEqual(groups(actions[key],8)[0][0],op)
        self.assertEqual(sum(n=='CAOILD' for _,_,n,_,_ in m.objects),6)
        self.assertFalse(any(f[7]!='None' for _,_,n,_,f in m.objects if n=='HARV'))

    def test_damaged_fronts(self):
        generate(self.path,Fronts)
        data = self.path.read_bytes()
        for old,new,expected in [
                (b'IgnoreGlobalAITriggers=yes',b'IgnoreGlobalAITriggers=no','global AI mode'),
                (b'Allies=Russians House,Arabs House,Confederation House',
                 b'Allies=Russians House','incorrect Soviet alliance'),
                (b'Allies=Alliance House',b'Allies=Alliance House,Arabs House','wrong player alliance'),
                (b'Color=Orange',b'Color=DarkRed','wrong Soviet color'),
                (b'ProduceCashStartup=3000',b'ProduceCashStartup=5000','ore depot rules'),
                (b'1,14,0,6,0,0,0,0,A',b'1,14,0,8,0,0,0,0,A','depot transfer'),
                (b'Name=West armor\nHouse=Arabs',b'Name=West armor\nHouse=Russians','factory recruitment'),
                (b'AreTeamMembersRecruitable=yes',b'AreTeamMembersRecruitable=no','factory recruitment'),
                (b'0=2,ZEP',b'0=1,ZEP','assault composition'),
                (b'Prerequisite=NACNST',b'Prerequisite=NATECH,NACNST','reactor rebuild dependency'),
                (b',Harvest,None',b',Harvest,02000070','miner loss tags')]:
            with self.subTest(rule=old):
                self.assertTrue(old in data)
                self.path.write_bytes(data.replace(old,new,1))
                with self.assertRaisesRegex(ValueError,expected):
                    verify(self.path,fronts='A')

    def test_coordinated_assaults(self):
        """Count requested units, not completed production or arrivals."""
        def schedule(variant, lab):
            generate(self.path,variant)
            m = ml.Map(self.path)
            sec = lambda name:dict(ml.entries(m.sec[name]))
            events = {k:groups(v,3) for k,v in sec('Events').items()}
            actions = {k:groups(v,8) for k,v in sec('Actions').items()}
            orders = {}
            for k,rows in actions.items():
                if len(rows)!=2 or rows[1][0]!='53':
                    continue
                self.assertEqual(rows[0][0],'4')
                team = sec(rows[0][2])
                units = Counter()
                for i,entry in sec(team['TaskForce']).items():
                    if i.isdigit():
                        n,unit = entry.split(',')
                        units[unit] += int(n)
                start = int(events[k][0][2])
                if ('36','0','3') in events[k]:
                    if lab is None:
                        continue
                    start = max(lab,start)
                period = int(events[rows[1][2]][0][2])
                for when in range(start,4301,period):
                    orders.setdefault(when,Counter()).update(units)
            return m,orders

        original,baseline = schedule(Fronts,600)
        m,orders = schedule(CoordinatedFronts,600)
        verify(self.path,fronts='C')
        self.assertEqual((m.tiles,m.overlay,m.terrain),(original.tiles,original.overlay,original.terrain))
        self.assertEqual([o for o in m.objects if o[2]!='HARV'],
                         [o for o in original.objects if o[2]!='HARV'])
        self.assertEqual(min(orders),990)
        for t in range(1050,4301,360):
            self.assertEqual(orders[t]['HTNK'],10)
        self.assertEqual(orders[1410]['TTNK'],4)
        self.assertEqual(orders[1455],Counter(V3=4))
        self.assertEqual(orders[1770]['APOC'],4)
        self.assertEqual(orders[1830],Counter(HTNK=6,HTK=2))
        self.assertEqual(orders[2640],Counter(HTNK=3,V3=2))
        self.assertEqual([t for t,f in orders.items() if f['ZEP']],[1890,2790,3690])
        self.assertEqual(sum(baseline.values(),Counter()).total(),212)
        self.assertEqual(sum(orders.values(),Counter()).total(),278)
        _,no_lab = schedule(CoordinatedFronts,None)
        self.assertFalse(any(f['ZEP'] for f in no_lab.values()))
        self.assertEqual(no_lab[1455],orders[1455])

    def test_coordinated_responses(self):
        generate(self.path,CoordinatedFronts)
        m = ml.Map(self.path)
        sec = lambda name:dict(ml.entries(m.sec[name]))
        tags = {k:v.split(',')[2] for k,v in sec('Tags').items()}
        events = {k:groups(v,3) for k,v in sec('Events').items()}
        actions = {k:groups(v,8) for k,v in sec('Actions').items()}
        alarms = [tags[f[7]] for _,_,n,_,f in m.objects if n=='HARV']
        self.assertEqual((len(alarms),len(set(alarms))),(8,6))
        for k in set(alarms):
            self.assertEqual(events[k],[('44','0','1')])
            self.assertEqual(actions[k][0][0],'4')
        for wp,owner,target in [(14,'Confederation','0,9'),(15,'Arabs','0,3')]:
            k, = [key for key,v in sec('Triggers').items() if v.split(',')[2]==f'Intercept {wp}']
            self.assertEqual([a[0] for a in actions[k]],['4','56'])
            reaction, = [a for a,ev in events.items() if ev==[('36','0',actions[k][1][2])]]
            request, = actions[reaction]
            self.assertEqual(request[0],'4')
            team = sec(request[2])
            self.assertEqual(team['House'],owner)
            self.assertEqual(sec(team['Script'])['0'],target)
        self.assertEqual(sum(a[0]=='80' for rows in actions.values() for a in rows),10)

    def test_later_queue_collision(self):
        orders = CoordinatedFronts.production.assaults
        # Only the repeats conflict: 1830 + 660 == 1050 + 4 * 360.
        with self.assertRaisesRegex(ValueError,'overlapping factory orders'):
            verify_coordinated_orders([replace(o,period=660) if o.name=='West escort' else o
                                       for o in orders])

    def test_damaged_coordinated_orders(self):
        generate(self.path,CoordinatedFronts)
        original = self.path.read_bytes()
        for a,b,reason in [
                (b'HarvestersPerRefinery=2',b'HarvestersPerRefinery=1','native miner replacement'),
                (b'1,44,0,1',b'1,44,0,8','miner attack event'),
                (b',56,0,4,',b',56,0,5,','flank signal'),
                (b'0=2,V3',b'0=2,HTNK','assault composition'),
                (b'1,13,0,1455',b'1,13,0,1456','production timing'),
                (b'0=3,ZEP',b'0=1,ZEP','assault composition')]:
            with self.subTest(row=a):
                self.assertIn(a,original)
                self.path.write_bytes(original.replace(a,b,1))
                with self.assertRaisesRegex(ValueError,reason):
                    verify(self.path,fronts='C')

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
                    delay = max(delay,lab)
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

        expected = sorted((t,o.name) for o in GrandBay.production.assaults
                          for t in range(o.first,end+1,o.period))
        self.assertEqual(simulate({},lab=600),expected)
        self.assertEqual(simulate({}),[o for o in expected if o[1]!='North air'])
        self.assertEqual([t for t,name in simulate({},lab=2000) if name=='North air'],[2000,3200])
        self.assertEqual(len({name for _,name in expected}),11)
        self.assertEqual(len({t for t,_ in expected}),len(expected))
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
                (b'0=11,10',b'0=11,9','support force or script'),
                (b'1,SENGINEER',b'1,ENGINEER','support force or script'),
                (b'0=1,18',b'0=1,19','support force or script'),
                (b'=1,1,0,1\n',b'=1,1,0,8\n','wrong perimeter event'),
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
                (b'1,32,0,6',b'1,32,0,7','missing Allied lab watch'),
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

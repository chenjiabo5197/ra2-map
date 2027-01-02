"""通用试验场 · 基础与过桥"""

from contextlib import redirect_stdout
from dataclasses import replace
from io import StringIO
from unittest.mock import patch

from PIL import Image, ImageDraw
from ra2map.maplib import cell
from ra2map.render_minimap import render
from ra2map.terrain import wood_bridge, xy
from missions.build import main
from missions.checks import flood, inspect_layout, sections
from missions.experiments import collect_cases
from missions.experiments.joint import RELIEF_CASES, SPREAD_CASES
from missions.pipeline import checked_generate, verify
from missions.registry import LAB, for_class, variants
from missions.trials import CASES, PADS, configure
from tests.trial_support import TrialTestCase


class CommonTrialTest(TrialTestCase):
    feint_raids = ('guardfeint','guarddeep','guardopen','guardthree','guardlimit','guardlate')
    fort_cases = ('guardfort','guardcoil',*feint_raids)
    eagle_cases = ('airguard','airsolo','airpair','airfront','airflank','airnear','aireast','aircoast',
                   'airgroup','airlayer','airten','airsplit')
    defense_cases = ('guard8','guard8mine',*fort_cases,*eagle_cases)

    def test_catalog_preserves_order_and_rejects_duplicates_across_topics(self):
        base = {'base': CASES['base']}
        self.assertEqual(list(collect_cases(base, {'oil': CASES['oil']})), ['base', 'oil'])
        with self.assertRaisesRegex(ValueError, 'duplicate trial names.*base'):
            collect_cases(base, {'base': CASES['oil']})

    def test_same_field_and_player_for_every_setup(self):
        self.assertEqual(LAB.filename,'all01t.map')
        self.assertNotIn(LAB.out,{v.out for v in variants()})

        def fixed(m,owners,guards=(),island=None):
            extra = {('Units','Alliance House',name,xy(u,v,m.w)) for name,u,v in guards}
            tiles = m.tiles
            if island:
                tiles = {**tiles,**{p:dict(tiles[p],index=i,sub=s) for p,(i,s) in island.items()}}
            return (m.w,m.h,m.local,tiles,m.overlay,m.terrain,
                    [obj for obj in m.objects if obj[1] not in owners and obj[:4] not in extra],
                    sections(m)('Alliance House'))

        base,_,_ = checked_generate(self.path,configure())
        for case,extra in [*((case,()) for case in CASES), ('base',tuple(PADS))]:
            with self.subTest(case=case,extra=extra):
                cls = configure(case,extra)
                self.assertEqual(for_class(cls).out,LAB.out)
                m,routes,times = checked_generate(self.path,cls)
                owners = {country+' House' for country in cls.enemy_countries}
                reinforced = ('split5guard','branch2guard','branch2hold','branch2escort',
                              'flankrelay','flankearly','kirovloop','kirov3','kirov3loop','kirovlab',
                              'shared','sharedguard','splitair','airclock','jointpush')
                self.assertEqual(bool(cls.bridge_guards),case in reinforced)
                guarded_raids = ('isleraid','yardrebuild','yardcut')
                island_raids = (*guarded_raids,'yardclear','landcut','landonce','landcheck','landresume','yardhold')
                coast_landings = ('coastland','coastpower','coaststop','coastshift','coastsignal','coasttimeout',
                                  'coastontime')
                self.assertEqual(bool(cls.naval_guards),case in ('asw','yardpatrol',*guarded_raids))
                self.assertEqual(bool(cls.naval_island),case in (
                    'shipisle','islepair','coastraid','coastpoint',*coast_landings,*island_raids))
                self.assertEqual(fixed(m,owners,cls.bridge_guards+cls.naval_guards),
                                 fixed(base,owners,island=cls.naval_island))
                extra_points = {24:(51,68)} if case in (*self.feint_cases,*self.loss_cases) else {}
                landing = ('landfall','landraid','landraid3','landv3','landv3loop','landv3near',
                           'searaid','seareturn','seareuse',
                           *coast_landings,*island_raids)
                if case=='embark' or case in landing:
                    extra_points[24] = (56,35)
                if case=='yardpatrol':
                    extra_points.update({24:(61,26),25:(86,47)})
                if case in landing:
                    extra_points[25] = (76,55)
                if case in ('coastraid','coastpoint'):
                    extra_points[24] = (86,51)
                if case=='coastpoint':
                    extra_points.update({25:(84,67),26:(76,65)})
                if case in coast_landings:
                    extra_points.update({26:(86,51),27:(84,67),28:(76,65)})
                if case in ('bridgepost','bridgewatch',*self.loss_cases):
                    extra_points[25] = (44,65)
                if case in ('guard8','guard8mine'):
                    extra_points.update({20:(66,71),21:(68,69),22:(70,67),23:(72,65),0:(68,73),
                                         10:(70,71),14:(72,69),15:(74,67),24:(42,69),25:(44,65)})
                if case in self.fort_cases:
                    extra_points.update({20:(66,71),21:(68,69),22:(70,67),23:(72,65),0:(74,63),
                                         10:(76,61),11:(68,73),13:(70,71),14:(72,69),15:(74,67),
                                         9:(40,63),24:(42,69),25:(44,65)})
                if case in self.feint_raids:
                    extra_points.update({26:(51,68) if case=='guardfeint' else (47,68),27:(51,66)})
                if case=='jointpush':
                    extra_points[24] = (50,67)
                if case=='flankrally':
                    extra_points[30] = (50,67)
                if case in ('flankrelief','flankrally',*RELIEF_CASES):
                    extra_points.update({i:xy(u,v,m.w) for i,(u,v) in enumerate(
                        ((22,14),(20,19),(20,23),(18,22),(23,21),(23,18)),24)})
                if case in RELIEF_CASES:
                    extra_points.update({0:(68,73),10:(70,71),14:(72,69),15:(74,67),30:(60,39)})
                if case in SPREAD_CASES:
                    extra_points.update({13:(66,23),21:(70,25),22:(83,36)})
                if case=='guardlimit':
                    extra_points.update({i:xy(u,v,m.w) for i,(u,v) in enumerate(
                        ((15,15),(22,14),(16,19),(20,23),(25,21),(23,18)),28)})
                self.assertEqual(m.wp,{**base.wp,**extra_points})
                if case=='intercept':
                    self.assertEqual((routes,times),([[19,3],[22,3]],[180,270]))
                else:
                    self.assertFalse(routes or times)
                nodes = 2 if case in ('dual6','powercombo') else int(
                    case in self.factory_cases + self.bridge_cases + ('power','yardpatrol') or
                    (case in island_raids and case!='isleraid'))
                nodes = 1 if case in RELIEF_CASES else 3 if case=='jointpush' else nodes
                self.assertEqual(sections(m)('Russians House')['NodeCount'],str(nodes))
                buildings = {n for k,h,n,_,_ in m.objects if k=='Structures' and h=='Russians House'}
                self.assertEqual(buildings,{'NACNST','NANRCT',*CASES[case].buildings,*extra}
                                 | ({'NAFLAK'} if case in (*self.eagle_cases,*RELIEF_CASES) else set()))

    def test_single_response_and_no_carryover(self):
        for case in ('miners','intercept','restock','recovery','economy','oil','base'):
            with self.subTest(case=case):
                m,_,_ = checked_generate(self.path,configure(case))
                sec = sections(m)
                self.assertEqual('CellTags' in m.sec,case=='intercept')
                stock_check = case in ('recovery','restock')
                loss_time = '120' if stock_check else {'miners':'60','economy':'360'}.get(case)
                self.assertEqual(sum(n=='HARV' for _,_,n,_,_ in m.objects),2 if loss_time else 0)
                self.assertEqual('IQ' in m.sec,bool(loss_time))
                for name in ('AITriggerTypes','AITriggerTypesEnable'):
                    self.assertEqual(name in m.sec,stock_check)
                self.assertEqual('TeamDelays' in sec('General'),stock_check)
                self.assertEqual('UseMinDefenseRule' in sec('General'),case=='restock')
                self.assertEqual(len(sec('TeamTypes')),4 if stock_check else {'oil':1,'intercept':4,'economy':2}.get(case,0))
                losses = {k for k,a in sec('Actions').items() if a=='1,32,0,0,0,0,0,0,A'}
                self.assertEqual(len(losses),2 if loss_time else 0)
                if loss_time:
                    if not stock_check:
                        self.assertEqual(sec('IQ')['Harvester'],'1')
                        self.assertEqual(sec('General')['HarvestersPerRefinery'],'2')
                    self.assertTrue(all(sec('Events')[k]=='1,13,0,'+loss_time for k in losses))
                    attached = {sec('Tags')[f[7]].split(',')[2] for _,_,n,_,f in m.objects if n=='HARV'}
                    self.assertEqual(attached,losses)
                elif case=='oil':
                    self.assertIn('1,13,0,10',sec('Events').values())
                    team, = sec('TeamTypes').values()
                    self.assertEqual(sec(sec(team)['Script'])['0'],'1,2')
                elif case=='intercept':
                    self.assertEqual(len(set(sec('CellTags').values())),1)
                    self.assertEqual(len(sec('CellTags')),12)
                    self.assertTrue({cell(k) for k in sec('CellTags')}<=configure().deck.keys())
                    self.assertIn('1,1,0,1',sec('Events').values())
                    team, = [sec(t) for t in sec('TeamTypes').values() if sec(t)['House']=='Alliance']
                    self.assertEqual(sec(team['TaskForce'])['0'],'1,MTNK')
                    script = sec(team['Script'])
                    self.assertEqual([script[str(i)] for i in range(5)],['3,3','3,1','3,3','3,1','3,3'])

    def test_only_crossing_is_a_three_lane_wood_bridge(self):
        cls = configure('miners',PADS)
        m,_,_ = checked_generate(self.path,cls)
        layout = inspect_layout(m,sections(m),cls)
        for x,tile in enumerate((94,74,75,76,77,74,75,76,77,74,75,92),46):
            self.assertEqual([m.overlay[x,y] for y in (66,67,68)],[(tile,f) for f in range(3)])
        for y in (66,67,68):
            self.assertTrue(all((x,y) in layout.land-layout.occupied for x in range(43,61)))
        self.assertIn(m.wp[1],flood(layout.land-layout.occupied,m.wp[20]))
        self.assertNotIn(m.wp[1],flood(layout.land-cls.deck.keys(),m.wp[3],diagonal=True))
        m.overlay[50,67] = (77,0)
        with self.assertRaisesRegex(ValueError,'bridge overlay'):
            cls.validator(m,LAB)
        self.assertEqual(wood_bridge((1,2),(1,4))[2,3],(83,2))
        with self.assertRaises(ValueError):
            wood_bridge((1,2),(4,6))

    def test_ready_to_observe_without_base_building(self):
        for case,wp in [('base',98),('oil',21),('mineguard',4),('minesentry',4),('minecombo',4),('minezero',4),
                        ('mineshared',4),*((name,98) for name in self.defense_cases),
                        *((name,98) for name in self.bridge_cases),
                        ('miners',4),('staggered',4),('manual',4),('orders',4),('intercept',98),
                        ('economy',1),('recovery',4),('restock',4),*((name,8) for name in self.factory_cases)]:
            with self.subTest(case=case):
                m,_,_ = checked_generate(self.path,configure(case))
                sec = sections(m)
                self.assertEqual(sec('Alliance House')['Credits'],'160')
                split = case in ('split4','split5','split5guard','splitair','airclock','branch2split',
                                 'branch2siege','branch2guard','branch2hold','branch2escort','bridgepost') + self.bridge_cases
                defense = case in self.defense_cases
                funds = '500' if split or defense else '1000' if case in self.factory_cases else '400'
                self.assertEqual(sec('Russians House')['Credits'],funds)
                for diff in ('Easy','Hard'):
                    self.assertEqual(sec('General')['CampaignMoneyDelta'+diff],'0')
                self.assertEqual(sec('SpecialFlags')['DestroyableBridges'],'no')
                opening, = [a for a in sec('Actions').values() if a.startswith('3,112,')]
                self.assertTrue(opening.startswith(f'3,112,0,{wp},'))
                self.assertTrue(opening.endswith(',16,0,0,0,0,0,0,A'))
                own = [n for k,h,n,_,_ in m.objects if h=='Alliance House' and k=='Structures']
                self.assertEqual([own.count(n) for n in ('GAPILL','ATESLA','GAPOWR')],[2,2,4])
                self.assertEqual([f[6] for _,_,n,_,f in m.objects if n=='CMIN'],['Harvest'])

    def test_briefing_labels_allied_buildings_and_trial_instructions(self):
        cls = configure('bridgepriority')
        plan = CASES[cls.case]
        m,paths,times = checked_generate(self.path,cls)
        preview = render(m,12,True)
        # Inspect the labels without depending on the local font or rasterizer.
        with patch.object(ImageDraw.ImageDraw,'text',autospec=True) as draw:
            chart, = cls.charts(LAB,m,preview,paths,times)
        self.assertEqual(chart[0],'作战简报.png')
        labels = [call.args[2] for call in draw.call_args_list]
        for label in ('建造厂','矿厂','重工','机场','船厂',plan.title,*plan.steps,plan.footer):
            self.assertIn(label,labels)
        self.assertIn(f'{plan.subtitle}    /    {cls.case.upper()}',labels)

    def test_lab_cli_reuses_one_output_and_checks_equipment(self):
        with patch('missions.registry.LAB',replace(LAB,out=self.folder)), redirect_stdout(StringIO()):
            main(['--lab','miners','--probe'])
            self.assertFalse(list(self.folder.iterdir()))
            main(['--lab','--ai','naweap','NAYARD'])
            first = self.path.read_bytes()
            main(['--lab','--ai','NAWEAP','NAYARD','--verify'])
            self.assertEqual(first,self.path.read_bytes())
            with self.assertRaisesRegex(ValueError,'wrong AI equipment'):
                verify(self.path,configure())
            main(['--lab'])
            self.assertNotIn(b'NAWEAP',self.path.read_bytes())
            self.assertEqual(list(self.folder.rglob('*.map')),[self.path])
            with Image.open(self.folder/'作战简报.png') as chart:
                chart.verify()

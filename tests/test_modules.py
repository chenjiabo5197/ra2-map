"""A temporary new level exercises reusable features without importing either shipped map."""
from contextlib import redirect_stdout
from dataclasses import replace
from io import StringIO
from itertools import combinations
from math import dist
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image
from ra2map.maplib import cell
from ra2map.terrain import box, uv, wood_bridge, xy
from missions.build import main
from missions.checks import flood, inspect_layout, sections, trigger_tables
from missions.core import Campaign
from missions.objectives import Objectives
from missions.pipeline import checked_generate, verify
from missions.production import Assault, Garrison, MinerRestock, Production
from missions.registry import LAB, MISSIONS, Variant, for_class, variants
from missions.trials import CASES, PADS, configure


class Outpost(Campaign):
    number = 90
    title = '哨站测试'
    labels = {'NALASR':'机枪碉堡'}
    width, height, local = 44,48,(3,5,38,38)
    points = {0:(20,18),1:(20,27),7:(30,14),8:(14,18),98:(21,35),99:(22,35)}
    goals = Objectives(destroy=(('NALASR',7,'PostLost'),))
    base = (('GACNST',16,35),)
    defenses = (('NACNST',10,10),('NAWEAP',17,10),('NAHAND',24,10))
    scattered = 0


class ModulesTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.entry = Variant('default',Outpost,self.folder,filename='trial.map')
        registry = patch.dict(MISSIONS,{Outpost.number:{'default':self.entry}})
        registry.start()
        self.addCleanup(registry.stop)

    def export(self,cls):
        m,_,_ = checked_generate(self.folder/'test.map',cls)
        return m,sections(m)

    def test_armor_recruitment_only_overrides_the_named_vehicle_at_its_site(self):
        class Posts(Outpost):
            armor = (('HTNK',13,18),('HTNK',17,18))
            armor_recruitment = {armor[0]:(0,0)}
        m,_ = self.export(Posts)
        self.assertEqual([row[-2:] for _,_,n,_,row in m.objects if n=='HTNK'],[['0','0'],['1','0']])
        for site,flags in [(('APOC',13,18),(0,0)),(Posts.armor[0],(2,0)),(Posts.armor[0],(0,))]:
            with self.subTest(site=site,flags=flags), self.assertRaisesRegex(ValueError,'recruitment'):
                class InvalidPost(Posts):
                    armor_recruitment = {site:flags}
                self.export(InvalidPost)

    def test_armor_health_applies_only_to_the_selected_vehicle(self):
        class Posts(Outpost):
            armor = (('HTNK',13,18),('HTNK',17,18),('HTNK',20,18))
            armor_health = {armor[0]:1,armor[1]:256}
        m,_ = self.export(Posts)
        self.assertEqual([row[2] for _,_,n,_,row in m.objects if n=='HTNK'],['1','256','256'])
        for hp in (0,-1,257,True,147.5,'147'):
            with self.subTest(hp=hp), patch.object(Posts,'armor_health',{Posts.armor[0]:hp}):
                with self.assertRaisesRegex(ValueError,'initial health'):
                    self.export(Posts)
        with patch.object(Posts,'armor_health',{('HTNK',14,18):147}):
            with self.assertRaisesRegex(ValueError,'preplaced armor'):
                self.export(Posts)

    def test_armor_guard_assignment_is_per_vehicle_and_keeps_recruitment(self):
        class Posts(Outpost):
            armor = (('HTNK',13,18),('HTNK',17,18))
            armor_recruitment = {armor[0]:(0,0)}
            armor_on_guard = (armor[0],)
        m,_ = self.export(Posts)
        tanks = [(row[6],*row[-2:]) for _,_,n,_,row in m.objects if n=='HTNK']
        self.assertEqual(tanks,[('Guard','0','0'),('Area Guard','1','0')])
        class UnknownPost(Posts):
            armor_on_guard = (('APOC',13,18),)
        with self.assertRaisesRegex(ValueError,'Guard assignment'):
            self.export(UnknownPost)

    def test_one_file_level_and_commands(self):
        with redirect_stdout(StringIO()):
            main(['90','--probe'])
            main(['90','--suggest','NAFLAK','12','13'])
            main(['90','--add','NAFLAK','12','13'])
            self.assertFalse(list(self.folder.iterdir()))
            main(['90'])
            paths = {p.name:p.read_bytes() for p in self.folder.iterdir()}
            main(['90','--verify'])
            self.assertEqual(paths,{p.name:p.read_bytes() for p in self.folder.iterdir()})
        self.assertEqual(set(paths),{'trial.map','作战简报.png','preview.png','完整地图.png','地形与资源.png'})
        self.assertTrue(paths['trial.map'].startswith(Outpost.header.encode('ascii')))
        for p in self.folder.glob('*.png'):
            with Image.open(p) as im:
                im.verify()

    def test_new_level_has_no_implicit_teams_or_economy(self):
        m,sec = self.export(Outpost)
        self.assertEqual(sec('VariableNames'),{'0':'PostLost,0'})
        self.assertFalse(sec('TeamTypes'))
        self.assertTrue({'CellTags','ZEP','IQ','General'}.isdisjoint(m.sec))
        self.assertEqual(sec('Russians House')['NodeCount'],'0')

    def test_mine_guards_without_depots_or_alarms(self):
        class Mines(Outpost):
            production = Production(miners_per_refinery=2)
            mine_posts = {8:(Outpost.points[8],((13,15),(14,15)))}
        m,sec = self.export(Mines)
        self.assertNotIn('CellTags',m.sec)
        self.assertNotIn('ZEP',m.sec)
        self.assertEqual(sec('General'),{'HarvestersPerRefinery':'2'})
        self.assertEqual(sec('IQ')['Harvester'],'1')
        self.assertEqual(len(sec('TeamTypes')),1)
        self.assertIn('1,44,0,1',sec('Events').values())
        self.assertEqual(len([a for a in sec('Actions').values() if a.startswith('1,4,1,')]),1)

    def test_reserve_attack_requires_a_team_and_target_category(self):
        class Raid(Outpost):
            reserve_target = 3
        with self.assertRaisesRegex(ValueError,'reserve target'):
            self.export(Raid)
        Raid.reserve = (60,0,((1,'MTNK'),))
        Raid.approaches = {0:()}
        for value in (0,12,True,3.0):
            with self.subTest(value=value),patch.object(Raid,'reserve_target',value):
                with self.assertRaisesRegex(ValueError,'reserve target'):
                    self.export(Raid)

    def test_scripted_replacement_without_other_support(self):
        class Replace(Outpost):
            production = Production(miners_per_refinery=None)
            scripted_miners = True
            miner_rally = 8
            miners = ((13,15),(14,15))
        m,sec = self.export(Replace)
        self.assertTrue({'General','IQ','CellTags','ZEP'}.isdisjoint(m.sec))
        team, = sec('TeamTypes').values()
        self.assertEqual(sec(team)['Waypoint'],'I')
        self.assertEqual(sec(sec(team)['Script'])['0'],'11,10')
        self.assertEqual(sum(team in row for row in sec('Actions').values()),2)

    def test_stock_check_is_independent_of_initial_miners_and_other_orders(self):
        class Stock(Outpost):
            defenses = (*Outpost.defenses,('NAREFN',33,10))
            production = Production(miners_per_refinery=None,miner_restock=MinerRestock(8,1,450))
        m,sec = self.export(Stock)
        self.assertFalse(any(n=='HARV' for _,_,n,_,_ in m.objects))
        rule, = sec('AITriggerTypes').values()
        self.assertEqual(rule.split(',')[6],'01'+'0'*62)
        self.assertEqual(sec('General'),{'TeamDelays':'450,450,450'})
        self.assertEqual(len(sec('TeamTypes')),1)
        Stock.production = replace(Stock.production,miners_per_refinery=2)
        with self.assertRaisesRegex(ValueError,'one miner replacement'):
            self.export(Stock)

    def test_conditional_air_order_without_alarms(self):
        class Air(Outpost):
            air_alert = 8
            defenses = (*Outpost.defenses,('NATECH',33,9))
            production = Production(assaults=(
                Assault('Air',0,500,700,((1,'ZEP'),),needs_lab=True),
            ))
        m,sec = self.export(Air)
        self.assertNotIn('CellTags',m.sec)
        self.assertIn('ZEP',m.sec)
        self.assertEqual(sec('VariableNames')['1'],'AlliedLabSeen,0')
        self.assertIn('2,13,0,500,36,0,1',sec('Events').values())

    def test_simultaneous_one_shot_and_recurring_orders_with_a_guard(self):
        class Orders(Outpost):
            production = Production(assaults=(
                Assault('First',0,60,None,((1,'HTNK'),),only_target_house_enemy=False),
                Assault('Repeat',0,60,120,((2,'HTNK'),)),
            ),guards=(Garrison('Support',8,'NAHAND',((2,'E2'),)),),miners_per_refinery=None)
        m,sec = self.export(Orders)
        self.assertEqual({sec(k)['Name']:sec(k)['OnlyTargetHouseEnemy'] for k in sec('TeamTypes').values()},
                         {'First':'no','Repeat':'yes','Support':'yes'})
        _,_,events,actions,_,modes = trigger_tables(sec)
        orders = [(sec(ops[0][2])['Name'],events[k],modes[k],[a[0] for a in ops])
                  for k,ops in actions.items() if ops[0][0]=='4']
        self.assertEqual(len(orders),4)
        self.assertIn(('First',[('13','0','60')],'0',['4']),orders)
        self.assertIn(('Repeat',[('13','0','60')],'0',['4','53']),orders)
        self.assertIn(('Repeat',[('13','0','120')],'2',['4']),orders)
        self.assertEqual([name for name,_,mode,_ in orders if mode=='2'].count('Support'),1)

    def test_guard_and_intercept_without_mining(self):
        class Land(Outpost):
            production = Production(guards=(Garrison('Post',0,'NAHAND',((3,'E2'),)),),
                                    miners_per_refinery=None)
            alarm_lines = ((0,3,40.5,24),)
            alarm_origins = {0:98}
            intercepts = {0:(((2,'HTNK'),),False)}
        m,sec = self.export(Land)
        self.assertTrue(sec('CellTags'))
        self.assertNotIn('IQ',m.sec)
        self.assertEqual(len(sec('TeamTypes')),2)

    def test_oil_without_alarm_lines(self):
        class Oil(Outpost):
            production = Production()
            neutral = (('CAOILD',30,24),)
            oil_targets = {9:(30,24)}
            oil_rallies = {9:8}
        m,sec = self.export(Oil)
        self.assertNotIn('CellTags',m.sec)
        team, = sec('TeamTypes').values()
        self.assertEqual(sec(team)['Waypoint'],'I')
        self.assertEqual(sec(sec(team)['Script'])['0'],'1,9')

    def test_missing_production_building(self):
        class Unsupported(Outpost):
            defenses = (('NACNST',10,10),)
            production = Production(assaults=(Assault('Tank',0,240,360,((2,'HTNK'),)),))
        with self.assertRaisesRegex(ValueError,'lacks NAWEAP'):
            self.export(Unsupported)

    def test_depots_without_assaults_or_alarms(self):
        class Income(Outpost):
            production = Production(credits=200,depots=tuple((u,24) for u in range(7,31,3)))
        m,sec = self.export(Income)
        self.assertNotIn('CellTags',m.sec)
        self.assertEqual(sec('General')['PurifierBonus'],'25%')
        self.assertEqual(sum('Ore depot' in s for s in sec('Triggers').values()),6)
        self.assertFalse(sec('TeamTypes'))

    def test_miner_replacement_requires_a_factory(self):
        class Unsupported(Outpost):
            defenses = (('NACNST',10,10),)
            production = Production(miners_per_refinery=None)
            scripted_miners = True
            miners = ((13,15),)
            miner_rally = 8
        with self.assertRaisesRegex(ValueError,'lacks NAWEAP'):
            self.export(Unsupported)

    def test_invalid_team_waypoint_is_rejected(self):
        class BadLane(Outpost):
            points = {**Outpost.points,26:(13,16)}
            waves = ((180,26,((2,'HTNK'),)),)
            approaches = {26:(1,)}
        with self.assertRaisesRegex(ValueError,'team waypoint'):
            self.export(BadLane)

    def test_simultaneous_waves_on_separate_lanes(self):
        class Split(Outpost):
            waves = ((180,0,((2,'HTNK'),)),(180,8,((3,'E2'),)))
            approaches = {0:(1,),8:(1,)}
        _,sec = self.export(Split)
        self.assertEqual({sec(k)['Waypoint'] for k in sec('TeamTypes').values()},{'A','I'})

    def test_allied_reserves_share_a_start_with_independent_routes_among_enemy_orders(self):
        class Mixed(Outpost):
            waves = ((60,8,((2,'HTNK'),)),)
            reserve = (30,0,((1,'MTNK'),))
            extra_reserves = ((90,0,((2,'E1'),),(8,1)),)
            approaches = {0:(1,),8:(1,)}
            counterattacks = (('Counter',120,8,((1,'HTK'),)),)
            counter_routes = {8:(0,)}
        _,sec = self.export(Mixed)
        _,_,events,actions,_,_ = trigger_tables(sec)
        arrivals = {}
        for k,ops in actions.items():
            if ops[0][0]=='80':
                team = sec(ops[0][2])
                steps = [v for i,v in sec(team['Script']).items() if i.isdigit()]
                arrivals[int(events[k][0][2])] = (team['House'],team['Waypoint'],steps)
        self.assertEqual(arrivals,{30:('Alliance','A',['3,1','5,1']),
                                   60:('Russians','I',['3,1','0,0']),
                                   90:('Alliance','A',['3,8','3,1','5,1']),
                                   120:('Russians','I',['3,0','0,0'])})

    def test_waves_without_reserve_or_production(self):
        class Waves(Outpost):
            waves = ((180,0,((2,'HTNK'),(1,'HTK'))),)
            approaches = {0:(1,)}
        _,sec = self.export(Waves)
        team, = sec('TeamTypes').values()
        self.assertEqual(sec(team)['Full'],'no')
        self.assertEqual(sec(sec(team)['Script'])['0'],'3,1')


class ProvingGroundTest(unittest.TestCase):
    feint_cases = ('bridgefeint','bridgehold','bridgepair')
    front_cases = ('bridgesentry','bridgefront')
    loss_cases = ('bridgeloss','bridgestay','bridgerelief','bridgeshared','bridgepriority','bridgefirst','bridgeequal')
    bridge_cases = ('flank','flankloop','flankguard','bridgewatch',*loss_cases,*front_cases,*feint_cases)
    factory_cases = ('rebuild','powercombo','tempo','tempo40','trio','six','mixed','mixed6','heavy6','dual6','split4',
                     'rhino4','rhino4open','rhino5','split5','split5guard',
                     'v3','v3pair','v3strict','v3escort','v3follow',
                     'kirov','kirovwp','kirovopen','kirovdirect','kirovloop','kirov3','kirov3loop','kirovlab',
                     'shared','sharedguard','splitair','bridgepost')

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.path = self.folder/LAB.filename

    def test_same_field_and_player_for_every_setup(self):
        self.assertEqual(LAB.filename,'all01t.map')
        self.assertNotIn(LAB.out,{v.out for v in variants()})

        def fixed(m,owners,bridge_guards=()):
            extra = {('Units','Alliance House',name,xy(u,v,m.w)) for name,u,v in bridge_guards}
            return (m.w,m.h,m.local,m.tiles,m.overlay,m.terrain,
                    [obj for obj in m.objects if obj[1] not in owners and obj[:4] not in extra],
                    sections(m)('Alliance House'))

        base,_,_ = checked_generate(self.path,configure())
        for case,extra in [*((case,()) for case in CASES), ('base',tuple(PADS))]:
            with self.subTest(case=case,extra=extra):
                cls = configure(case,extra)
                self.assertEqual(for_class(cls).out,LAB.out)
                m,routes,times = checked_generate(self.path,cls)
                owners = {country+' House' for country in cls.enemy_countries}
                reinforced = ('split5guard','kirovloop','kirov3','kirov3loop','kirovlab','shared','sharedguard','splitair')
                self.assertEqual(bool(cls.bridge_guards),case in reinforced)
                self.assertEqual(fixed(m,owners,cls.bridge_guards),fixed(base,owners))
                extra_points = {24:(51,68)} if case in (*self.feint_cases,*self.loss_cases) else {}
                if case in ('bridgepost','bridgewatch',*self.loss_cases):
                    extra_points[25] = (44,65)
                self.assertEqual(m.wp,{**base.wp,**extra_points})
                if case=='intercept':
                    self.assertEqual((routes,times),([[19,3],[22,3]],[180,270]))
                else:
                    self.assertFalse(routes or times)
                nodes = 2 if case in ('dual6','powercombo') else int(case in self.factory_cases + self.bridge_cases + ('power',))
                self.assertEqual(sections(m)('Russians House')['NodeCount'],str(nodes))
                buildings = {n for k,h,n,_,_ in m.objects if k=='Structures' and h=='Russians House'}
                self.assertEqual(buildings,{'NACNST','NANRCT',*CASES[case].buildings,*extra})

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

    def test_mineguard_times_only_the_raider_and_shares_one_factory_response(self):
        cls = configure('mineguard')
        m,_,_ = checked_generate(self.path,cls)
        sec = sections(m)
        triggers,_,events,actions,bound,modes = trigger_tables(sec)
        self.assertTrue({'CellTags','AITriggerTypes','AITriggerTypesEnable'}.isdisjoint(m.sec))
        self.assertEqual(sec('General')['HarvestersPerRefinery'],'2')
        self.assertEqual([n for k,h,n,_,_ in m.objects if h=='Russians House' and k!='Structures'],
                         ['HARV','HARV'])
        self.assertEqual(sum(n=='NAWEAP' for _,_,n,_,_ in m.objects),1)
        tag, = {row[7] for _,_,n,_,row in m.objects if n=='HARV'}
        alarm = bound[tag]
        raid, = [k for k,ops in actions.items() if ops[0][0]=='80']
        self.assertEqual({k for k,ops in actions.items() for a in ops if a[0] in ('4','7','80')},
                         {raid,alarm})
        self.assertEqual((modes[raid],modes[alarm]),('0','0'))
        self.assertEqual(events[raid],[('13','0','60')])
        self.assertEqual(events[alarm],[('44','0','1')])
        self.assertEqual([a[:3] for a in actions[alarm][1:]],[('19','7','WarningAlarm')])
        for key,side,op,wp,force,script,auto,enemy in [
            (raid,'Alliance','80','X','1,MTNK',['0,3'],'no','no'),
            (alarm,'Russians','4','E','3,HTNK',['3,4','0,8','0,1'],'yes','yes')]:
            action = actions[key][0]
            team = sec(action[2])
            self.assertEqual((action[0],action[7],team['Waypoint']),(op,wp,wp))
            self.assertEqual((triggers[key].split(',')[0],team['House']),(side,side))
            self.assertEqual((team['Autocreate'],team['OnlyTargetHouseEnemy']),(auto,enemy))
            self.assertEqual(sec(team['TaskForce'])['0'],force)
            self.assertEqual([v for i,v in sec(team['Script']).items() if i.isdigit()],script)
        self.assertIsNone(configure('intercept').reserve_target)

    def test_mineguard_rejects_unrelated_attacks_free_tanks_or_a_corrupt_raid(self):
        cls = configure('mineguard')
        m,_,_ = checked_generate(self.path,cls)
        original = self.path.read_bytes()
        sec = sections(m)
        tag, = {row[7] for _,_,n,_,row in m.objects if n=='HARV'}
        raider, = [t for t in sec('TeamTypes').values() if sec(t)['House']=='Alliance']
        for section,old,new,reason in [
            ('Units',f'Harvest,{tag}','Harvest,None','mine tag'),
            ('Units','Guard,None',f'Guard,{tag}','wrong mine alarm attachments'),
            ('Units',f'Harvest,{tag}',f'Guard,{tag}','wrong mine alarm attachments'),
            ('Events','1,44,0,1','1,44,0,8','trigger payload'),
            ('Events','1,44,0,1','1,13,0,90','trigger payload'),
            ('Actions','=2,4,1,','=2,80,1,','trigger payload'),
            ('Actions','WarningAlarm','OtherAlarm','trigger payload'),
            ('Tags',tag+'=0,',tag+'=2,','trigger owner or state'),
            (raider,'OnlyTargetHouseEnemy=no','OnlyTargetHouseEnemy=yes','team recruitment'),
            (sec(raider)['Script'],'0=0,3','0=0,1','force or script mismatch')]:
            with self.subTest(change=old):
                body = m.sec[section].encode('latin1')
                self.assertIn(old.encode(),body)
                self.path.write_bytes(original.replace(body,body.replace(old.encode(),new.encode(),1),1))
                with self.assertRaisesRegex(ValueError,reason):
                    verify(self.path,cls)

    def test_minesentry_replaces_only_factory_relief_with_a_local_rhino(self):
        old,_,_ = checked_generate(self.path,configure('mineguard'))
        m,_,_ = checked_generate(self.path,configure('minesentry'))
        before,after = sections(old),sections(m)
        # Compare the full map, allowing only the previous relief team, alarm and vehicles to differ.
        alarm, = [k for k,v in before('Events').items() if v=='1,44,0,1']
        tag, = [k for k,v in before('Tags').items() if v.endswith(','+alarm)]
        team = before('Actions')[alarm].split(',')[3]
        deleted = {'TeamTypes':team,'ScriptTypes':before(team)['Script'],
                   'TaskForces':before(team)['TaskForce']}
        changed = {k for k in old.sec.keys() | m.sec.keys() if old.sec.get(k)!=m.sec.get(k)}
        self.assertEqual(changed,{'Units','Events','Triggers','Actions','Tags',*deleted,*deleted.values()})
        self.assertTrue(set(deleted.values()).isdisjoint(m.sec))
        for section in ('Events','Triggers','Actions','Tags'):
            self.assertEqual(after(section),{k:v for k,v in before(section).items() if k not in (alarm,tag)})
        for section,key in deleted.items():
            self.assertEqual(after(section),{k:v for k,v in before(section).items() if v!=key})
        tank = 'Russians House,HTNK,256,47,50,144,Area Guard,None,0,-1,0,-1,1,0'
        self.assertEqual(m.wp[4],(47,50))
        self.assertCountEqual(after('Units').values(),
                              [tank]+[v.replace(tag,'None') for v in before('Units').values()])
        raider, = after('TeamTypes').values()
        self.assertEqual(after(raider)['House'],'Alliance')

    def test_minesentry_rejects_a_moved_retasked_or_missing_guard_and_stale_miner_tags(self):
        trial = configure('minesentry')
        checked_generate(self.path,trial)
        raw = self.path.read_bytes()
        row, = [line for line in raw.splitlines() if b'=Russians House,HTNK,' in line]
        for change in (b'',row.replace(b'47,50',b'46,50'),row.replace(b'Area Guard',b'Hunt'),
                       row[:-1]+b'1',row.replace(b'None',b'02000070')):
            with self.subTest(change=change):
                self.path.write_bytes(raw.replace(row,change))
                with self.assertRaisesRegex(ValueError,'one area guard'):
                    verify(self.path,trial)
        self.path.write_bytes(raw.replace(b'144,Harvest,None',b'144,Harvest,02000070',1))
        with self.assertRaisesRegex(ValueError,'unexpected miner tag'):
            verify(self.path,trial)

    def test_minecombo_adds_only_the_original_sentry_to_the_factory_trial(self):
        relief,_,_ = checked_generate(self.path,configure('mineguard'))
        post,_,_ = checked_generate(self.path,configure('minesentry'))
        both,_,_ = checked_generate(self.path,configure('minecombo'))
        changed = {k for k in relief.sec.keys() | both.sec.keys() if relief.sec.get(k)!=both.sec.get(k)}
        self.assertEqual(changed,{'Units'})
        sentinel, = [v for v in sections(post)('Units').values() if ',HTNK,' in v]
        units = sections(both)('Units')
        self.assertCountEqual(units.values(),[*sections(relief)('Units').values(),sentinel])
        # Preserve the deployment order and all vehicle fields except the original miners' alarm.
        tag, = {row[7] for _,_,n,_,row in both.objects if n=='HARV'}
        self.assertNotEqual(tag,'None')
        self.assertEqual({k:v.replace(tag,'None') for k,v in units.items()},sections(post)('Units'))

    def test_minecombo_requires_both_an_independent_sentry_and_a_shared_alarm(self):
        trial = configure('minecombo')
        for case,reason in [('mineguard','one area guard'),('minesentry','unbound miner')]:
            with self.subTest(missing_from=case):
                checked_generate(self.path,configure(case))
                with self.assertRaisesRegex(ValueError,reason):
                    verify(self.path,trial)
        m,_,_ = checked_generate(self.path,trial)
        tag, = {row[7] for _,_,n,_,row in m.objects if n=='HARV'}
        raw = self.path.read_bytes()
        self.path.write_bytes(raw.replace(b'Area Guard,None',b'Area Guard,'+tag.encode(),1))
        with self.assertRaisesRegex(ValueError,'wrong mine alarm attachments'):
            verify(self.path,trial)

    def test_minezero_changes_only_the_first_sentry_recruitment_flag(self):
        base,trial = configure('minecombo'),configure('minezero')
        checked_generate(self.path,base)
        old = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError,'recruitment 0,0'):
            verify(self.path,trial)
        checked_generate(self.path,trial)
        new = self.path.read_bytes()
        before = b'Russians House,HTNK,256,47,50,144,Area Guard,None,0,-1,0,-1,1,0'
        after = before[:-3]+b'0,0'
        self.assertEqual(old.count(before),1)
        self.assertEqual(new,old.replace(b'| minecombo |',b'| minezero |',1).replace(before,after,1))
        with self.assertRaisesRegex(ValueError,'recruitment 1,0'):
            verify(self.path,base)
        self.path.write_bytes(new.replace(after,after[:-1]+b'1',1))
        with self.assertRaisesRegex(ValueError,'recruitment 0,0'):
            verify(self.path,trial)

    def check_added_rhino_loop(self,baseline,combined):
        old,_,_ = checked_generate(self.path,configure(baseline))
        loop,_,_ = checked_generate(self.path,configure('rhino5'))
        trial = configure(combined)
        m,paths,_ = checked_generate(self.path,trial)
        self.assertFalse(paths)
        self.assertEqual(trial.production,replace(configure(baseline).production,
                                                  assaults=configure('rhino5').production.assaults))
        for key in ('Infantry','Structures','Waypoints','General','Russians House','Alliance House'):
            self.assertEqual(m.sec[key],old.sec[key])
        self.assertEqual(m.sec.get('IQ'),old.sec.get('IQ'))
        # The additional production triggers move the loss tag on the original guard.
        def units(scene):
            if not trial.production.guards:
                return scene.sec['Units']
            tag, = [row[7] for _,_,name,_,row in scene.objects if name=='HTNK']
            sec = sections(scene)
            _,_,events,_,bound,modes = trigger_tables(sec)
            self.assertEqual((events[bound[tag]],modes[bound[tag]]),([('48','0','0')],'0'))
            return scene.sec['Units'].replace(tag,'<loss>')

        self.assertEqual(units(m),units(old))

        # Team numbers shift when a new order is inserted. Compare the referenced definitions.
        def teams(scene):
            sec = sections(scene)
            result = {}
            for key in sec('TeamTypes').values():
                data = dict(sec(key))
                result[data['Name']] = dict(data,Script=sec(data['Script']),TaskForce=sec(data['TaskForce']))
            return result

        self.assertEqual(teams(m),{**teams(old),**teams(loop)})
        return old,m

    def test_mineshared_combines_the_rhino5_order_with_minezero_on_one_factory(self):
        _,m = self.check_added_rhino_loop('minezero','mineshared')
        self.assertEqual([h for _,h,n,_,_ in m.objects if n=='NAWEAP'],['Russians House'])
        sec = sections(m)
        triggers,_,events,actions,bound,modes = trigger_tables(sec)
        tag, = {row[7] for _,_,n,_,row in m.objects if n=='HARV'}
        alarm = bound[tag]
        first, = [k for k,ops in actions.items() if any(op[0]=='53' for op in ops)]
        repeat = actions[first][1][2]
        raid, = [k for k,ops in actions.items() if ops[0][0]=='80']
        self.assertEqual(events[raid],events[first])
        self.assertEqual(events[first],[('13','0','60')])
        self.assertEqual(events[repeat],[('13','0','360')])
        self.assertEqual(events[alarm],[('44','0','1')])
        self.assertEqual((modes[first],modes[repeat],modes[alarm]),('0','2','0'))
        self.assertEqual(actions[repeat],actions[first][:1])
        self.assertEqual({k for k,ops in actions.items() if ops[0][0]=='4'},{first,repeat,alarm})
        for k,force in ((first,'5,HTNK'),(alarm,'3,HTNK')):
            team = sec(actions[k][0][2])
            self.assertEqual((triggers[k].split(',')[0],team['House']),('Russians','Russians'))
            self.assertEqual(sec(team['TaskForce'])['0'],force)

    def test_mineshared_rejects_mixed_up_orders_and_recruitment_changes(self):
        trial = configure('mineshared')
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        by_force = {sec(sec(t)['TaskForce'])['0']:t for t in sec('TeamTypes').values()}
        attack,relief = by_force['5,HTNK'],by_force['3,HTNK']
        for section,old,new,error in [
                ('Actions',f'2,4,1,{relief},',f'2,4,1,{attack},','reused team'),
                ('Actions',f'1,4,1,{attack},',f'1,4,1,{relief},','broken recurring'),
                (attack,'Recruiter=no','Recruiter=yes','shared mine factory'),
                (relief,'Priority=9','Priority=5','team recruitment'),
                (relief,'AreTeamMembersRecruitable=no','AreTeamMembersRecruitable=yes','team recruitment')]:
            self.assertIn(old,m.sec[section])
            with self.subTest(change=old), patch.dict(m.sec,{section:m.sec[section].replace(old,new)}):
                with self.assertRaisesRegex(ValueError,error):
                    trial.validator(m,LAB)

    def test_staggered_changes_only_second_initial_miner_timer(self):
        baseline,trial = configure('miners'),configure('staggered')
        m,_,_ = checked_generate(self.path,baseline)
        sec = sections(m)
        first,second = [sec('Tags')[row[7]].split(',')[2]
                        for _,_,name,_,row in m.objects if name=='HARV']
        original = self.path.read_bytes().splitlines()[1:]
        with self.assertRaisesRegex(ValueError,'trigger payload'):
            verify(self.path,trial)
        m,_,_ = checked_generate(self.path,trial)
        events = sections(m)('Events')
        self.assertEqual((events[first],events[second]),('1,13,0,60','1,13,0,360'))
        original[original.index(f'{second}=1,13,0,60'.encode())] = f'{second}=1,13,0,360'.encode()
        self.assertEqual(self.path.read_bytes().splitlines()[1:],original)
        with self.assertRaisesRegex(ValueError,'trigger payload'):
            verify(self.path,baseline)
        for times in ((60,), (60,0), (60,360,420)):
            with self.subTest(times=times), patch.object(trial,'miner_loss_time',times):
                with self.assertRaisesRegex(ValueError,'positive loss time'):
                    checked_generate(self.path,trial)

    def test_unload_changes_only_the_replacement_script(self):
        baseline,trial = configure('orders'),configure('unload')
        checked_generate(self.path,baseline)
        original = self.path.read_bytes().splitlines()[1:]
        self.assertEqual(original.count(b'0=11,10'),1)
        original[original.index(b'0=11,10')] = b'0=58,15'
        with self.assertRaisesRegex(ValueError,'force or script mismatch'):
            verify(self.path,trial)
        checked_generate(self.path,trial)
        self.assertEqual(self.path.read_bytes().splitlines()[1:],original)
        with self.assertRaisesRegex(ValueError,'force or script mismatch'):
            verify(self.path,baseline)

    def test_single_changes_only_first_loss_to_one_timed_request(self):
        baseline,trial = configure('unload'),configure('single')
        m,_,_ = checked_generate(self.path,baseline)
        sec = sections(m)
        tags = [row[7] for _,_,name,_,row in m.objects if name=='HARV']
        first,second = [sec('Tags')[tag].split(',')[2] for tag in tags]
        original = self.path.read_bytes().splitlines()[1:]
        original[original.index(f'{first}=1,48,0,0'.encode())] = f'{first}=1,13,0,60'.encode()
        with self.assertRaisesRegex(ValueError,'trigger payload'):
            verify(self.path,trial)
        m,_,_ = checked_generate(self.path,trial)
        self.assertEqual(self.path.read_bytes().splitlines()[1:],original)
        sec = sections(m)
        _,_,ev,ac,_,modes = trigger_tables(sec)
        self.assertEqual(ev[second],[('48','0','0')])
        self.assertEqual(ac[first],ac[second])
        self.assertEqual(modes[first],'0')
        self.assertEqual([k for k,ops in ac.items() if any(op[0]=='4' for op in ops)],
                         [first,second])
        self.assertFalse(any(op[0]=='32' for ops in ac.values() for op in ops))
        with self.assertRaisesRegex(ValueError,'trigger payload'):
            verify(self.path,baseline)

    def test_manual_miner_loss_requests_only_when_configured(self):
        for case in ('manual','orders'):
            with self.subTest(case=case):
                cls = configure(case)
                m,_,_ = checked_generate(self.path,cls)
                sec = sections(m)
                triggers,_,events,actions,bound,modes = trigger_tables(sec)
                tags = [row[7] for _,_,name,_,row in m.objects if name=='HARV']
                self.assertEqual(len(tags),2)
                self.assertNotIn('AITriggerTypes',m.sec)
                self.assertNotIn('AITriggerTypesEnable',m.sec)
                self.assertNotIn('TeamDelays',sec('General'))
                ops = [a[0] for group in actions.values() for a in group]
                self.assertFalse({'7','32','80','107'} & set(ops))
                self.assertEqual(sec('Basic')['IgnoreGlobalAITriggers'],'yes')
                if case=='manual':
                    self.assertEqual(tags,['None','None'])
                    self.assertEqual(sec('General')['HarvestersPerRefinery'],'2')
                    self.assertEqual(sec('IQ')['Harvester'],'1')
                    self.assertFalse(sec('TeamTypes'))
                    self.assertNotIn('4',ops)
                    continue
                self.assertNotIn('HarvestersPerRefinery',sec('General'))
                self.assertGreater(int(sec('IQ')['Harvester']),int(sec('Russians House')['IQ']))
                self.assertEqual(ops.count('4'),2)
                self.assertEqual(len(set(tags)),2)
                key, = sec('TeamTypes').values()
                team = sec(key)
                self.assertEqual((team['House'],team['Max'],team['Autocreate']),('Russians','2','yes'))
                self.assertEqual(sec(team['TaskForce'])['0'],'1,HARV')
                self.assertEqual(sec(team['Script'])['0'],'11,10')
                for tag in tags:
                    k = bound[tag]
                    self.assertEqual((triggers[k].split(',')[0],modes[k]),('Russians','0'))
                    self.assertEqual(events[k],[('48','0','0')])
                    self.assertEqual(actions[k],[('4','1',key,'0','0','0','0','E')])
                with patch.dict(m.sec,{'IQ':'Harvester=1'}):
                    with self.assertRaisesRegex(ValueError,'native replacement'):
                        cls.validator(m,LAB)

    def test_economy_uses_factories_and_delays_armor_until_after_miner_losses(self):
        m,_,_ = checked_generate(self.path,configure('economy'))
        sec = sections(m)
        enemy = [(k,n,f) for k,h,n,_,f in m.objects if h=='Russians House']
        self.assertEqual({n for k,n,_ in enemy if k=='Structures'},
                         {'NANRCT','NACNST','NAHAND','NAWEAP','NAREFN'})
        self.assertEqual([(n,f[6]) for k,n,f in enemy if k!='Structures'],[('HARV','Harvest')]*2)
        self.assertIn(('Neutral House',m.wp[2]),[(h,p) for _,h,n,p,_ in m.objects if n=='CAOILD'])
        triggers,_,events,actions,_,modes = trigger_tables(sec)
        self.assertFalse({'7','14','80','107'} & {a[0] for ops in actions.values() for a in ops})

        def order_at(time):
            key, = [k for k,v in events.items() if v==[('13','0',str(time))]]
            self.assertEqual(modes[key],'0')
            build = actions[key][0]
            self.assertEqual(build[:2],('4','1'))
            team = sec(build[2])
            self.assertEqual((team['House'],team['Autocreate']),('Russians','yes'))
            return key,sec(team['TaskForce'])['0'],sec(team['Script'])

        _,force,script = order_at(10)
        self.assertEqual((force,script['0']),('1,SENGINEER','1,2'))
        first,force,script = order_at(1080)
        self.assertEqual(force,'1,HTNK')
        self.assertEqual([script[str(i)] for i in range(3)],['3,1','3,19','0,1'])
        request,enable = actions[first]
        self.assertEqual(enable[:2],('53','2'))
        loop = enable[2]
        self.assertEqual((triggers[loop].split(',')[3],modes[loop]),('1','2'))
        self.assertEqual(events[loop],[('13','0','360')])
        self.assertEqual(actions[loop],[request])

    def test_recovery_checks_live_miner_count_and_accelerates_tank_orders(self):
        m,_,_ = checked_generate(self.path,configure('recovery'))
        sec = sections(m)
        self.assertEqual(sec('Basic')['IgnoreGlobalAITriggers'],'yes')
        self.assertGreater(int(sec('IQ')['Harvester']),int(sec('Russians House')['IQ']))
        self.assertNotIn('HarvestersPerRefinery',sec('General'))
        self.assertEqual(sec('General')['TeamDelays'],'300,300,300')
        (rule,row), = sec('AITriggerTypes').items()
        self.assertEqual(sec('AITriggerTypesEnable'),{rule:'yes'})
        fields = row.split(',')
        self.assertEqual(fields[2:6],['Russians','1','1','HARV'])
        self.assertEqual(bytes.fromhex(fields[6]),bytes([2])+bytes(31))
        self.assertEqual(fields[-3:],['1']*3)
        team = sec(fields[1])
        self.assertEqual((team['Max'],team['Priority']),('1','10'))
        self.assertEqual(sec(team['TaskForce'])['0'],'1,HARV')
        self.assertEqual(sec(team['Script'])['0'],'58,15')
        _,_,events,actions,_,modes = trigger_tables(sec)
        self.assertFalse({'7','14','80','107'} & {a[0] for ops in actions.values() for a in ops})
        self.assertFalse(any(fields[1] in row for row in sec('Actions').values()))
        tank, = [k for k,ops in actions.items() if ops[0][0]=='4' and len(ops)==2]
        request,enable = actions[tank]
        loop = enable[2]
        self.assertEqual((events[tank],events[loop]),([('13','0','360')],[('13','0','180')]))
        self.assertEqual((modes[loop],actions[loop]),('2',[request]))
        armor = sec(request[2])
        self.assertEqual(sec(armor['TaskForce'])['0'],'1,HTNK')
        self.assertLess(int(armor['Priority']),int(team['Priority']))
        self.assertEqual([sec(armor['Script'])[str(i)] for i in range(3)],['3,1','3,19','0,1'])

    def test_restock_changes_only_minimum_defense_rule(self):
        baseline,trial = configure('recovery'),configure('restock')
        checked_generate(self.path,baseline)
        original = self.path.read_bytes().splitlines()[1:]  # First line names the trial.
        with self.assertRaisesRegex(ValueError,'minimum defense rule'):
            verify(self.path,trial)
        m,_,_ = checked_generate(self.path,trial)
        self.assertEqual(sections(m)('General')['UseMinDefenseRule'],'no')
        changed = self.path.read_bytes().splitlines()[1:]
        changed.remove(b'UseMinDefenseRule=no')
        self.assertEqual(changed,original)
        with self.assertRaisesRegex(ValueError,'minimum defense rule'):
            verify(self.path,baseline)
        guard, = [key for key in sections(m)('TeamTypes').values() if 'Reinforce=yes' in m.sec[key]]
        with patch.dict(m.sec,{guard:m.sec[guard]+'\nIsBaseDefense=yes'}):
            with self.assertRaisesRegex(ValueError,'base defense team'):
                trial.validator(m,LAB)

    def test_power_loss_only_destroys_the_reactor_and_keeps_the_exercise_running(self):
        trial = configure('power')
        m,paths,times = checked_generate(self.path,trial)
        sec = sections(m)
        self.assertFalse(paths or times or sec('TeamTypes'))
        red = 'Russians House'
        sites = {n:(p,row[6]) for k,h,n,p,row in m.objects if k=='Structures' and h==red}
        self.assertEqual(set(sites),{'NACNST','NANRCT','NATECH'})
        self.assertFalse(any(h==red and k!='Structures' for k,h,_,_,_ in m.objects))
        self.assertEqual((sec(red)['Credits'],sec(red)['NodeCount']),('1000','1'))
        (x,y),tag = sites['NANRCT']
        self.assertEqual(sec(red)['000'],f'NANRCT,{x},{y}')
        self.assertEqual(sites['NATECH'][1],'None')
        triggers,_,events,actions,bound,modes = trigger_tables(sec)
        loss,end = bound[tag],bound[sites['NACNST'][1]]
        self.assertEqual((triggers[loss].split(',')[0],modes[loss],events[loss]),
                         ('Russians','0',[('13','0','180')]))
        self.assertEqual(actions[loss],[('32','0','0','0','0','0','0','A')])
        self.assertEqual(events[end],[('48','0','0')])
        self.assertEqual(actions[end][0][:3],('56','0','0'))
        self.assertEqual(sum(a[0]=='32' for ops in actions.values() for a in ops),1)
        self.assertFalse(any(a[0] in ('4','7','54','80') for ops in actions.values() for a in ops))
        self.assertEqual(configure().goals.destroy[0][:2],('NANRCT',7))

    def test_power_trial_rejects_a_missing_lab_or_modified_power_rules(self):
        trial = configure('power')
        m,_,_ = checked_generate(self.path,trial)
        for site,rule in [('NANRCT','Prerequisite=NACNST'),('NANRCT','Power=0'),('NATECH','Power=0')]:
            with self.subTest(site=site,rule=rule),patch.dict(m.sec,{site:m.sec[site]+'\n'+rule}):
                with self.assertRaisesRegex(ValueError,'power trial rule override'):
                    trial.validator(m,LAB)
        with patch.object(trial,'defenses',tuple(site for site in trial.defenses if site[0]!='NATECH')):
            with self.assertRaisesRegex(ValueError,'power trial needs a Soviet lab'):
                checked_generate(self.path,trial)

    def test_rebuild_destroys_only_the_original_factory_and_keeps_tank_orders(self):
        cls = configure('rebuild')
        m,paths,_ = checked_generate(self.path,cls)
        sec = sections(m)
        self.assertFalse(paths)
        red = 'Russians House'
        self.assertEqual(sec(red)['Credits'],'1000')
        self.assertEqual(sec(red)['NodeCount'],'1')
        (p,tag), = [(pos,row[6]) for kind,h,n,pos,row in m.objects
                    if kind=='Structures' and h==red and n=='NAWEAP']
        self.assertEqual(sec(red)['000'],f'NAWEAP,{p[0]},{p[1]}')
        self.assertIn(m.wp[8],box(*p,4,4))
        self.assertEqual([n for k,h,n,_,_ in m.objects if h==red and k!='Structures'],['HARV','HARV'])
        _,_,events,actions,bound,modes = trigger_tables(sec)
        loss = bound[tag]
        self.assertEqual((modes[loss],events[loss]),('0',[('13','0','180')]))
        self.assertEqual(actions[loss],[('32','0','0','0','0','0','0','A')])
        self.assertEqual(sum(a[0]=='32' for ops in actions.values() for a in ops),1)
        self.assertFalse(any(a[0] in ('7','54','80') for ops in actions.values() for a in ops))
        first, = [k for k,ops in actions.items() if ops[0][0]=='4' and len(ops)==2]
        build,enable = actions[first]
        loop = enable[2]
        self.assertEqual((events[first],events[loop]),([('13','0','60')],[('13','0','180')]))
        self.assertEqual((modes[loop],actions[loop]),('2',[build]))
        self.assertEqual(list(sec('TeamTypes').values()),[build[2]])
        self.assertEqual(sec(sec(build[2])['TaskForce'])['0'],'1,HTNK')

    def test_powercombo_loses_both_buildings_and_keeps_the_rebuild_order_loop(self):
        baseline,_,_ = checked_generate(self.path,configure('rebuild'))
        m,paths,times = checked_generate(self.path,configure('powercombo'))
        sec = sections(m)
        red = 'Russians House'
        self.assertFalse(paths or times)
        self.assertEqual((sec(red)['NodeCount'],sec(red)['000'],sec(red)['001']),
                         ('2','NANRCT,50,35','NAWEAP,36,49'))
        tags = {n:row[6] for k,h,n,_,row in m.objects if k=='Structures' and h==red}
        self.assertEqual(set(tags),{'NACNST','NANRCT','NAHAND','NAWEAP','NAREFN','NATECH'})
        self.assertEqual([n for k,h,n,_,_ in m.objects if h==red and k!='Structures'],['HARV','HARV'])
        _,_,events,actions,bound,modes = trigger_tables(sec)
        losses = {bound[tags[n]] for n in ('NANRCT','NAWEAP')}
        self.assertEqual(len(losses),2)
        self.assertEqual(losses,{k for k,ops in actions.items() if any(a[0]=='32' for a in ops)})
        for key in losses:
            self.assertEqual((modes[key],events[key]),('0',[('13','0','180')]))
            self.assertEqual(actions[key],[('32','0','0','0','0','0','0','A')])
        end = bound[tags['NACNST']]
        self.assertEqual((events[end],actions[end][0][0]),([('48','0','0')],'56'))
        self.assertFalse(any(a[0] in ('7','54','80') for ops in actions.values() for a in ops))
        # Preserve the production requests, unit composition and route from the single-loss trial.
        for key in ('Units','TeamTypes','TaskForces','ScriptTypes'):
            self.assertEqual(m.sec[key],baseline.sec[key])
        team, = sec('TeamTypes').values()
        for key in (team,sec(team)['TaskForce'],sec(team)['Script']):
            self.assertEqual(m.sec[key],baseline.sec[key])
        def requests(table):
            _,_,events,actions,_,modes = trigger_tables(table)
            return {k:(events[k],ops,modes[k]) for k,ops in actions.items() if ops[0][0]=='4'}
        self.assertEqual(requests(sec),requests(sections(baseline)))

    def test_powercombo_rejects_reversed_nodes_staggered_loss_and_factory_override(self):
        trial = configure('powercombo')
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        _,_,_,_,bound,_ = trigger_tables(sec)
        tag, = [row[6] for _,_,name,_,row in m.objects if name=='NAWEAP']
        original = self.path.read_bytes()
        for before,after,error in [
            ('000=NANRCT,50,35\n001=NAWEAP,36,49','000=NAWEAP,36,49\n001=NANRCT,50,35','dependency order'),
            (bound[tag]+'=1,13,0,180',bound[tag]+'=1,13,0,181','trigger payload')]:
            with self.subTest(change=before):
                content = original.replace(b'\r\n',b'\n')
                self.assertEqual(content.count(before.encode()),1)
                self.path.write_bytes(content.replace(before.encode(),after.encode()))
                with self.assertRaisesRegex(ValueError,error):
                    verify(self.path,trial)
        with patch.dict(m.sec,{'NAWEAP':'Prerequisite=NACNST'}):
            with self.assertRaisesRegex(ValueError,'power trial rule override'):
                trial.validator(m,LAB)

    def test_tempo_only_shortens_repeat_after_removing_factory_loss(self):
        baseline,trial = configure('rebuild'),configure('tempo')
        with patch.object(baseline,'defense_loss_times',{}):
            checked_generate(self.path,baseline)
        original = self.path.read_bytes().splitlines()[1:]
        with self.assertRaisesRegex(ValueError,'wrong production timing'):
            verify(self.path,trial)
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        _,_,events,actions,_,modes = trigger_tables(sec)
        self.assertFalse(any(a[0] in ('7','32','54','80') for ops in actions.values() for a in ops))
        first, = [k for k,ops in actions.items() if ops[0][0]=='4' and len(ops)==2]
        build,enable = actions[first]
        loop = enable[2]
        self.assertEqual((modes[first],modes[loop],actions[loop]),('0','2',[build]))
        self.assertEqual(events[first],[('13','0','60')])
        self.assertEqual(events[loop],events[first])
        self.assertEqual(list(sec('TeamTypes').values()),[build[2]])
        self.assertEqual(sec(sec(build[2])['TaskForce'])['0'],'1,HTNK')
        old = f'{loop}=1,13,0,180'.encode()
        original[original.index(old)] = f'{loop}=1,13,0,60'.encode()
        self.assertEqual(self.path.read_bytes().splitlines()[1:],original)

    def test_tempo40_changes_only_the_repeat_interval(self):
        baseline,trial = configure('tempo'),configure('tempo40')
        m,_,_ = checked_generate(self.path,baseline)
        _,_,events,actions,_,modes = trigger_tables(sections(m))
        loop, = [k for k,ops in actions.items() if modes[k]=='2' and ops[0][0]=='4']
        self.assertEqual(events[loop],[('13','0','60')])
        expected = self.path.read_bytes().splitlines()[1:]
        expected[expected.index(f'{loop}=1,13,0,60'.encode())] = f'{loop}=1,13,0,40'.encode()
        with self.assertRaisesRegex(ValueError,'wrong production timing'):
            verify(self.path,trial)
        checked_generate(self.path,trial)
        self.assertEqual(self.path.read_bytes().splitlines()[1:],expected)
        with self.assertRaisesRegex(ValueError,'wrong production timing'):
            verify(self.path,baseline)

    def test_trio_requests_one_three_tank_team_at_the_same_average_rate(self):
        self.check_tank_team('tempo40',1,'trio',3)

    def test_six_doubles_team_size_and_period_without_changing_the_route(self):
        self.check_tank_team('trio',3,'six',6)

    def test_mixed_adds_one_flak_track_to_the_same_factory_team(self):
        self.check_mixed_team('trio','mixed',3,3,1)

    def test_mixed6_replaces_two_rhinos_without_changing_the_six_vehicle_schedule(self):
        self.check_mixed_team('six','mixed6',6,4,2)

    def test_heavy6_only_changes_the_force_after_adding_the_battle_lab(self):
        baseline = configure('mixed6',('NATECH',))
        trial = configure('heavy6')
        checked_generate(self.path,baseline)
        expected = self.path.read_bytes().splitlines()[1:]
        start = expected.index(b'0=4,HTNK')
        self.assertEqual(expected[start+1],b'1=2,HTK')
        expected[start:start+2] = [b'0=2,APOC',b'1=3,HTNK',b'2=1,HTK']
        m,paths,_ = checked_generate(self.path,trial)
        self.assertFalse(paths)
        self.assertEqual(self.path.read_bytes().splitlines()[1:],expected)
        buildings = [n for k,h,n,_,_ in m.objects if k=='Structures' and h=='Russians House']
        self.assertEqual((buildings.count('NAWEAP'),buildings.count('NATECH')),(1,1))
        with self.assertRaisesRegex(ValueError,'wrong assault composition'):
            verify(self.path,baseline)
        with patch.object(trial,'defenses',tuple(site for site in trial.defenses if site[0]!='NATECH')):
            with self.assertRaisesRegex(ValueError,'lacks NATECH for APOC'):
                checked_generate(self.path,trial)

    def test_rhino4_requests_four_tanks_once_without_a_rally_script(self):
        trial = configure('rhino4')
        m,paths,_ = checked_generate(self.path,trial)
        self.assertFalse(paths)
        sec = sections(m)
        _,_,events,actions,_,modes = trigger_tables(sec)
        team, = sec('TeamTypes').values()
        data = sec(team)
        request, = [k for k,ops in actions.items() if ops[0][0]=='4']
        self.assertEqual((events[request],modes[request]),([('13','0','60')],'0'))
        self.assertEqual(actions[request],[('4','1',team,'0','0','0','0','B')])
        self.assertFalse(any(a[0] in ('7','53','80') for ops in actions.values() for a in ops))
        self.assertEqual((data['House'],data['Max'],data['Full'],data['OnlyTargetHouseEnemy']),
                         ('Russians','2','no','yes'))
        force,script = sec(data['TaskForce']),sec(data['Script'])
        self.assertEqual([v for k,v in force.items() if k.isdigit()],['4,HTNK'])
        self.assertEqual([v for k,v in script.items() if k.isdigit()],['0,1'])
        self.assertFalse(any(n=='HTNK' for _,_,n,_,_ in m.objects))
        with patch.dict(m.terrain,{(40,50):'TREE06'}):
            with self.assertRaisesRegex(ValueError,'blocked factory route'):
                trial.validator(m,LAB)

    def test_rhino4open_only_relaxes_target_selection(self):
        self.check_target_selection('rhino4','rhino4open')

    def test_rhino5_repeats_the_same_five_tank_order_with_open_targeting(self):
        trial = configure('rhino5')
        m,paths,_ = checked_generate(self.path,trial)
        self.assertFalse(paths)
        sec = sections(m)
        triggers,_,events,actions,_,modes = trigger_tables(sec)
        team, = sec('TeamTypes').values()
        data = sec(team)
        force,script = sec(data['TaskForce']),sec(data['Script'])
        self.assertEqual([v for k,v in force.items() if k.isdigit()],['5,HTNK'])
        self.assertEqual([v for k,v in script.items() if k.isdigit()],['0,1'])
        self.assertEqual((data['Max'],data['Full'],data['OnlyTargetHouseEnemy'],
                          data['AreTeamMembersRecruitable']),('2','no','no','yes'))
        first, = [k for k,ops in actions.items() if ops[0][0]=='4' and modes[k]=='0']
        build,enable = actions[first]
        loop = enable[2]
        self.assertEqual(build,('4','1',team,'0','0','0','0','B'))
        self.assertEqual((enable[0],modes[loop],actions[loop]),('53','2',[build]))
        self.assertEqual(triggers[loop].split(',')[3],'1')
        self.assertEqual((events[first],events[loop]),([('13','0','60')],[('13','0','360')]))
        self.assertFalse(any(a[0] in ('7','80') for ops in actions.values() for a in ops))
        self.assertFalse(any(n=='HTNK' for _,_,n,_,_ in m.objects))
        for field,old,new,error in [
            (team,'AreTeamMembersRecruitable=yes','AreTeamMembersRecruitable=no','factory recruitment'),
            (team,'OnlyTargetHouseEnemy=no','OnlyTargetHouseEnemy=yes','OnlyTargetHouseEnemy'),
            ('Events',f'{loop}=1,13,0,360',f'{loop}=1,13,0,60','wrong production timing')]:
            with self.subTest(change=old), patch.dict(m.sec,{field:m.sec[field].replace(old,new)}):
                with self.assertRaisesRegex(ValueError,error):
                    trial.validator(m,LAB)

    def test_v3_requests_one_factory_launcher_against_base_defenses(self):
        trial = configure('v3')
        m,paths,times = checked_generate(self.path,trial)
        self.assertFalse(paths or times or trial.bridge_guards)
        sec = sections(m)
        _,_,events,actions,_,modes = trigger_tables(sec)
        key, = sec('TeamTypes').values()
        team = sec(key)
        start, = [k for k,ops in actions.items() if ops[0][0]=='4']
        self.assertEqual((events[start],modes[start]),([('13','0','60')],'0'))
        self.assertEqual(actions[start],[('4','1',key,'0','0','0','0','B')])
        self.assertFalse(any(a[0] in ('7','53','80') for ops in actions.values() for a in ops))
        self.assertEqual((team['House'],team['Max'],team['OnlyTargetHouseEnemy']),('Russians','1','no'))
        self.assertEqual(sec(team['TaskForce'])['0'],'1,V3')
        script = team['Script']
        self.assertEqual([v for k,v in sec(script).items() if k.isdigit()],['0,7','0,1'])
        self.assertFalse(any(n=='V3' for _,_,n,_,_ in m.objects))
        with patch.dict(m.sec,{script:m.sec[script].replace('0,7','0,9')}):
            with self.assertRaisesRegex(ValueError,'bad production attack target'):
                trial.validator(m,LAB)
        with patch.dict(m.sec,{'V3Launcher':'Range=30'}):
            with self.assertRaisesRegex(ValueError,'V3 rule override'):
                trial.validator(m,LAB)
        with patch.object(trial,'defenses',tuple(site for site in trial.defenses if site[0]!='NARADR')):
            with self.assertRaisesRegex(ValueError,'lacks NARADR for V3'):
                checked_generate(self.path,trial)

    def check_v3_force_change(self,case,*rows):
        baseline,trial = configure('v3'),configure(case)
        checked_generate(self.path,baseline)
        expected = self.path.read_bytes().splitlines()[1:]  # Ignore the case name in the header.
        index = expected.index(b'0=1,V3')
        expected[index:index+1] = rows
        with self.assertRaisesRegex(ValueError,'wrong assault composition'):
            verify(self.path,trial)
        m,_,_ = checked_generate(self.path,trial)
        self.assertEqual(self.path.read_bytes().splitlines()[1:],expected)
        with self.assertRaisesRegex(ValueError,'wrong assault composition'):
            verify(self.path,baseline)
        return m,trial

    def test_v3_pair_only_doubles_the_single_launcher_request(self):
        self.check_v3_force_change('v3pair',b'0=2,V3')

    def test_v3_strict_only_enables_target_restriction_for_the_pair(self):
        self.check_target_selection('v3strict','v3pair')

    def test_v3_escort_only_adds_three_rhinos_to_the_same_team(self):
        m,trial = self.check_v3_force_change('v3escort',b'0=1,V3',b'1=3,HTNK')
        sec = sections(m)
        key, = sec('TeamTypes').values()
        force = sec(key)['TaskForce']
        with patch.dict(m.sec,{force:m.sec[force].replace('1=3,HTNK','1=3,HTK')}):
            with self.assertRaisesRegex(ValueError,'wrong assault composition'):
                trial.validator(m,LAB)

    def test_v3_follow_splits_the_escort_into_two_staggered_factory_orders(self):
        old,_,_ = checked_generate(self.path,configure('v3escort'))
        trial = configure('v3follow')
        m,paths,times = checked_generate(self.path,trial)
        self.assertFalse(paths or times or trial.bridge_guards)
        for section in ('Units','Structures','Waypoints','Russians House','Alliance House'):
            self.assertEqual(m.sec[section],old.sec[section])
        self.assertEqual([h for _,h,n,_,_ in m.objects if n=='NAWEAP'],['Russians House'])
        sec = sections(m)
        _,_,events,actions,_,modes = trigger_tables(sec)
        self.assertFalse(any(a[0] in ('7','53','80') for ops in actions.values() for a in ops))
        starts = [k for k,ops in actions.items() if ops[0][0]=='4']
        self.assertEqual(len(starts),2)
        orders = {}
        for k in starts:
            build, = actions[k]
            key = build[2]
            team = sec(key)
            self.assertEqual((modes[k],build),('0',('4','1',key,'0','0','0','0','B')))
            self.assertEqual((team['House'],team['Max'],team['Priority'],team['OnlyTargetHouseEnemy']),
                             ('Russians','1','5','no'))
            force = [v for i,v in sec(team['TaskForce']).items() if i.isdigit()]
            self.assertEqual([v for i,v in sec(team['Script']).items() if i.isdigit()],['0,7','0,1'])
            orders[tuple(force)] = events[k]
        self.assertEqual(orders,{('3,HTNK',):[('13','0','60')],('1,V3',):[('13','0','150')]})

    def test_v3_follow_rejects_simultaneous_requests_and_a_merged_team(self):
        trial = configure('v3follow')
        m,_,_ = checked_generate(self.path,trial)
        with patch.dict(m.sec,{'Events':m.sec['Events'].replace('13,0,150','13,0,60')}):
            with self.assertRaisesRegex(ValueError,'wrong production timing'):
                trial.validator(m,LAB)
        checked_generate(self.path,configure('v3escort'))
        with self.assertRaises(ValueError):
            verify(self.path,trial)

    def test_kirov_requests_one_airship_without_a_player_lab_or_ground_move(self):
        trial = configure('kirov')
        m,paths,_ = checked_generate(self.path,trial)
        self.assertFalse(paths)
        sec = sections(m)
        triggers,_,events,actions,_,modes = trigger_tables(sec)
        team, = sec('TeamTypes').values()
        data = sec(team)
        request, = [k for k,ops in actions.items() if ops[0][0]=='4']
        self.assertEqual(events[request],[('13','0','60')])
        self.assertEqual(modes[request],'0')
        self.assertEqual(actions[request],[('4','1',team,'0','0','0','0','B')])
        self.assertFalse(any(a[0] in ('7','53','80') for ops in actions.values() for a in ops))
        self.assertEqual(triggers[request].split(',')[0],data['House'])
        self.assertEqual((data['House'],data['Max'],data['Full'],data['OnlyTargetHouseEnemy']),
                         ('Russians','1','no','yes'))
        self.assertEqual(sec(data['TaskForce'])['0'],'1,ZEP')
        script = sec(data['Script'])
        self.assertEqual([script[k] for k in script if k.isdigit()],['0,2','0,1'])
        self.assertFalse(any(n in ('ZEP','GATECH') for _,_,n,_,_ in m.objects))
        with patch.dict(m.sec,{'ZEP':m.sec['ZEP'].replace('OpportunityFire=yes','OpportunityFire=no')}):
            with self.assertRaisesRegex(ValueError,'Kirov attack settings'):
                trial.validator(m,LAB)
        with patch.dict(m.sec,{'Actions':m.sec['Actions'].replace(f'1,4,1,{team},',f'1,80,1,{team},')}):
            with self.assertRaisesRegex(ValueError,'broken one-shot production order'):
                trial.validator(m,LAB)
        with patch.object(trial,'defenses',tuple(site for site in trial.defenses if site[0]!='NATECH')):
            with self.assertRaisesRegex(ValueError,'lacks NATECH for ZEP'):
                checked_generate(self.path,trial)

    def test_kirovwp_only_inserts_one_move_before_the_same_attack(self):
        self.check_kirov_waypoint('kirov','kirovwp')

    def check_kirov_waypoint(self,direct,via):
        baseline,trial = configure(direct),configure(via)
        checked_generate(self.path,baseline)
        original = self.path.read_bytes().splitlines()[1:]
        start = original.index(b'0=0,2')
        self.assertEqual(original[start+1],b'1=0,1')
        original[start:start+2] = [b'0=3,1',b'1=0,2',b'2=0,1']
        with self.assertRaisesRegex(ValueError,'bad production attack target'):
            verify(self.path,trial)
        m,_,_ = checked_generate(self.path,trial)
        self.assertEqual(m.wp[1],(42,65))
        self.assertEqual(self.path.read_bytes().splitlines()[1:],original)
        with self.assertRaisesRegex(ValueError,'bad production attack target'):
            verify(self.path,baseline)

    def test_kirovopen_only_relaxes_target_selection_and_keeps_the_well_neutral(self):
        self.check_target_selection('kirovwp','kirovopen')

    def test_kirovdirect_removes_the_move_and_keeps_open_target_selection(self):
        self.check_kirov_waypoint('kirovdirect','kirovopen')
        self.check_target_selection('kirov','kirovdirect')

    def test_kirovloop_repeats_direct_sortie_with_allied_air_defense(self):
        posts = [(59,70),(62,69),(63,68),(61,72),(59,64),(62,63),(62,65),(65,64)]
        self.check_kirov_loop('kirovdirect','kirovloop',1,360,posts,9)

    def test_kirov3loop_repeats_full_team_and_reinforces_both_flanks(self):
        posts = [(55,72),(58,71),(61,64),(65,62),(66,65)]
        self.check_kirov_loop('kirov3','kirov3loop',3,900,posts,22)

    def test_kirovlab_only_gates_first_order_on_player_lab(self):
        old,_,_ = checked_generate(self.path,configure('kirov3loop'))
        trial = configure('kirovlab')
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        changes = {k for k in m.sec.keys() | old.sec.keys() if m.sec.get(k)!=old.sec.get(k)}
        self.assertEqual(changes,{'VariableNames','Triggers','Tags','Events','Actions'})
        self.assertEqual(sec('VariableNames'),{**sections(old)('VariableNames'),'1':'AlliedLabSeen,0'})
        triggers,_,events,actions,_,modes = trigger_tables(sec)
        watch, = [k for k,e in events.items() if e==[('32','0','6')]]
        self.assertEqual((triggers[watch].split(',')[0],modes[watch]),('Alliance','0'))
        self.assertEqual(actions[watch],[('56','0','1','0','0','0','0','A')])
        first, = [k for k,ops in actions.items() if ops[0][0]=='4' and modes[k]=='0']
        build,enable = actions[first]
        loop = enable[2]
        self.assertEqual(events[first],[('13','0','60'),('36','0','1')])
        self.assertEqual(events[loop],[('13','0','900')])
        self.assertEqual((enable[0],modes[loop],actions[loop]),('53','2',[build]))
        self.assertEqual(triggers[loop].split(',')[3],'1')
        self.assertEqual(sec(build[2])['House'],'Russians')
        self.assertEqual(sec(sec(build[2])['TaskForce'])['0'],'3,ZEP')
        with patch.dict(m.sec,{'Events':m.sec['Events'].replace('2,13,0,60,36,0,1','1,13,0,60')}):
            with self.assertRaisesRegex(ValueError,'wrong production timing or tech condition'):
                trial.validator(m,LAB)
        with patch('missions.trials.LAB_SITE',trial.points[15]):
            with self.assertRaisesRegex(ValueError,'blocked Allied lab site'):
                trial.validator(m,LAB)

    def test_shared_factory_repeats_two_independent_teams_with_reinforced_defense(self):
        baseline = configure('kirov3loop')
        trial = configure('shared')
        old,_,_ = checked_generate(self.path,baseline)
        m,paths,_ = checked_generate(self.path,trial)
        self.assertFalse(paths)
        self.assertEqual(trial.production.assaults,(
            baseline.production.assaults[0],
            replace(configure('rhino5').production.assaults[0],period=900)))
        self.assertEqual(m.sec['Structures'],old.sec['Structures'])
        self.assertEqual([h for _,h,n,_,_ in m.objects if n=='NAWEAP'],['Russians House'])
        self.assertFalse(any(n in ('HTNK','ZEP','GATECH') for _,_,n,_,_ in m.objects))
        sec = sections(m)
        triggers,_,events,actions,_,modes = trigger_tables(sec)
        self.assertFalse(any(a[0] in ('7','80') for ops in actions.values() for a in ops))
        starts = [k for k,ops in actions.items() if ops[0][0]=='4' and modes[k]=='0']
        self.assertEqual(len(starts),2)
        teams = {}
        for first in starts:
            build,enable = actions[first]
            team,loop = build[2],enable[2]
            self.assertEqual((events[first],events[loop]),([('13','0','60')],[('13','0','900')]))
            self.assertEqual((enable[0],modes[loop],actions[loop]),('53','2',[build]))
            self.assertEqual(triggers[loop].split(',')[3],'1')
            data = sec(team)
            self.assertEqual((data['House'],data['Priority'],data['OnlyTargetHouseEnemy']),
                             ('Russians','5','no'))
            teams[sec(data['TaskForce'])['0']] = (team,loop)
        self.assertEqual(set(teams),{'3,ZEP','5,HTNK'})
        air,air_loop = teams['3,ZEP']
        ground,ground_loop = teams['5,HTNK']
        self.assertNotEqual(air_loop,ground_loop)
        with patch.dict(m.sec,{'Actions':m.sec['Actions'].replace(
                f'{ground_loop}=1,4,1,{ground},',f'{ground_loop}=1,4,1,{air},')}):
            with self.assertRaisesRegex(ValueError,'broken recurring production order'):
                trial.validator(m,LAB)

        units = sec('Units').copy()
        for key,value in sections(old)('Units').items():
            self.assertEqual(units.pop(key),value)
        tanks = [(57,70),(60,69),(61,70),(62,71),(63,64),(64,65),(65,66),(65,68)]
        left = [(55,76),(56,73),(59,74),(59,72),(56,75),(62,73)]
        self.assertCountEqual(units.values(),[
            f'Alliance House,{name},256,{x},{y},32,Guard,None,0,-1,0,-1,1,0'
            for name,positions in [('MTNK',tanks),('FV',left)] for x,y in positions])
        for pos,label in [(tanks[0],'tank'),(left[0],'air')]:
            with patch.object(m,'objects',[o for o in m.objects if o[3]!=pos]):
                with self.assertRaisesRegex(ValueError,f'Allied {label} defense'):
                    trial.validator(m,LAB)

    def test_sharedguard_only_repositions_the_tank_screen_and_air_defense(self):
        baseline,trial = configure('shared'),configure('sharedguard')
        old,_,_ = checked_generate(self.path,baseline)
        m,_,_ = checked_generate(self.path,trial)
        changes = {k for k in m.sec.keys() | old.sec.keys() if m.sec.get(k)!=old.sec.get(k)}
        self.assertEqual(changes,{'Units'})
        before,after = sections(old)('Units'),sections(m)('Units')
        self.assertEqual(before.keys(),after.keys())
        gate = m.wp[19]
        moved = {'MTNK':0,'FV':0}
        for key,row in after.items():
            if row==before[key]:
                continue
            a,b = before[key].split(','),row.split(',')
            self.assertEqual(a[:3]+a[5:],b[:3]+b[5:])
            self.assertEqual((b[0],b[6]),('Alliance House','Guard'))
            start,end = (dist(gate,tuple(map(int,r[3:5]))) for r in (a,b))
            moved[b[1]] += 1
            if b[1]=='MTNK':
                self.assertLess(end,start)
            else:
                self.assertGreater(end,start)
        self.assertEqual(moved,{'MTNK':5,'FV':22})
        aa = [p for _,_,n,p,_ in m.objects if n=='FV']
        tanks = [p for _,_,n,p,_ in m.objects if n=='MTNK']
        self.assertEqual((len(aa),len(tanks)),(28,16))
        self.assertIn(xy(33,35,m.w),aa)
        self.assertEqual(sum(uv(p,m.w)[0]<=28 for p in aa),16)
        self.assertEqual(sum(dist(p,gate)<=6 for p in tanks),8)
        self.assertTrue(all(dist(p,gate)>6 for p in aa))
        self.assertTrue(all(dist(a,b)>=2 for a,b in combinations(aa,2)))
        with self.assertRaisesRegex(ValueError,'wrong Allied tank defense'):
            trial.validator(old,LAB)

    def check_kirov_loop(self,baseline,case,size,period,posts,total):
        trial = configure(case)
        old,_,_ = checked_generate(self.path,configure(baseline))
        m,_,_ = checked_generate(self.path,trial)
        changes = {key for key in m.sec.keys() | old.sec.keys() if m.sec.get(key)!=old.sec.get(key)}
        self.assertEqual(changes,{'Units','Triggers','Tags','Events','Actions'})
        sec = sections(m)
        units = sec('Units').copy()
        for key,value in sections(old)('Units').items():
            self.assertEqual(units.pop(key),value)
        self.assertCountEqual(units.values(),[
            f'Alliance House,FV,256,{x},{y},32,Guard,None,0,-1,0,-1,1,0' for x,y in posts])
        self.assertEqual(sum(n=='FV' for _,_,n,_,_ in m.objects),total)
        self.assertFalse(any(n in ('ZEP','GATECH') for _,_,n,_,_ in m.objects))
        triggers,_,events,actions,_,modes = trigger_tables(sec)
        team, = sec('TeamTypes').values()
        self.assertEqual((sec(team)['Max'],sec(team)['OnlyTargetHouseEnemy']),('1','no'))
        self.assertEqual(sec(sec(team)['TaskForce'])['0'],f'{size},ZEP')
        first, = [k for k,ops in actions.items() if ops[0][0]=='4' and modes[k]=='0']
        build,enable = actions[first]
        loop = enable[2]
        self.assertEqual(build,('4','1',team,'0','0','0','0','B'))
        self.assertEqual((enable[:2],modes[loop],actions[loop]),(('53','2'),'2',[build]))
        self.assertEqual(triggers[loop].split(',')[3],'1')
        self.assertEqual((events[first],events[loop]),([('13','0','60')],[('13','0',str(period))]))
        self.assertFalse(any(a[0] in ('7','80') for ops in actions.values() for a in ops))
        with patch.dict(m.sec,{'Events':m.sec['Events'].replace(f'{loop}=1,13,0,{period}',f'{loop}=1,13,0,60')}):
            with self.assertRaisesRegex(ValueError,'wrong production timing'):
                trial.validator(m,LAB)
        m.objects = [obj for obj in m.objects if obj[3]!=posts[0]]
        with self.assertRaisesRegex(ValueError,'Allied air defense'):
            trial.validator(m,LAB)

    def test_kirov3_requests_one_team_and_extends_the_previous_air_defense(self):
        direct,_,_ = checked_generate(self.path,configure('kirovdirect'))
        loop,_,_ = checked_generate(self.path,configure('kirovloop'))
        trial = configure('kirov3')
        m,paths,_ = checked_generate(self.path,trial)
        self.assertFalse(paths)
        sec = sections(m)
        team, = sec('TeamTypes').values()
        force = sec(team)['TaskForce']
        # Keep the single request, targeting, terrain and all other sections unchanged.
        self.assertEqual({**m.sec,'Units':direct.sec['Units'],force:direct.sec[force]},direct.sec)
        self.assertEqual(m.sec[force],direct.sec[force].replace('1,ZEP','3,ZEP'))
        self.assertEqual(sec(force)['0'],'3,ZEP')
        _,_,events,actions,_,modes = trigger_tables(sec)
        request, = [k for k,ops in actions.items() if ops[0][0]=='4']
        self.assertEqual((events[request],modes[request]),([('13','0','60')],'0'))
        self.assertEqual(actions[request],[('4','1',team,'0','0','0','0','B')])
        self.assertFalse(any(a[0] in ('7','53','80') for ops in actions.values() for a in ops))
        self.assertFalse(any(n in ('ZEP','GATECH') for _,_,n,_,_ in m.objects))
        units = sec('Units').copy()
        for key,value in sections(loop)('Units').items():
            self.assertEqual(units.pop(key),value)
        flanks = [(55,74),(58,73),(58,77),(61,76),(66,67),(67,64),(66,71),(68,69)]
        self.assertCountEqual(units.values(),[
            f'Alliance House,FV,256,{x},{y},32,Guard,None,0,-1,0,-1,1,0' for x,y in flanks])
        self.assertEqual(sum(n=='FV' for _,_,n,_,_ in m.objects),17)
        with patch.dict(m.sec,{force:direct.sec[force]}):
            with self.assertRaisesRegex(ValueError,'wrong assault composition'):
                trial.validator(m,LAB)
        m.objects = [obj for obj in m.objects if obj[3]!=flanks[-1]]
        with self.assertRaisesRegex(ValueError,'Allied air defense'):
            trial.validator(m,LAB)

    def check_target_selection(self,restricted,relaxed):
        baseline,trial = configure(restricted),configure(relaxed)
        checked_generate(self.path,baseline)
        expected = self.path.read_bytes().splitlines()[1:]
        self.assertEqual(expected.count(b'OnlyTargetHouseEnemy=yes'),1)
        expected[expected.index(b'OnlyTargetHouseEnemy=yes')] = b'OnlyTargetHouseEnemy=no'
        with self.assertRaisesRegex(ValueError,'OnlyTargetHouseEnemy'):
            verify(self.path,trial)
        m,_,_ = checked_generate(self.path,trial)
        self.assertEqual(self.path.read_bytes().splitlines()[1:],expected)
        with self.assertRaisesRegex(ValueError,'OnlyTargetHouseEnemy'):
            verify(self.path,baseline)
        sec = sections(m)
        team, = sec('TeamTypes').values()
        self.assertEqual(sec(team)['Aggressive'],'yes')
        with patch.dict(m.sec,{team:m.sec[team].replace('OnlyTargetHouseEnemy=no','')}):
            with self.assertRaisesRegex(ValueError,'OnlyTargetHouseEnemy'):
                trial.validator(m,LAB)
        self.assertEqual([(h,p) for _,h,n,p,_ in m.objects if n=='CAOILD'],[('Neutral House',(35,72))])
        m.objects = [(k,'Alliance House' if n=='CAOILD' else h,n,p,f) for k,h,n,p,f in m.objects]
        with self.assertRaisesRegex(ValueError,'oil well must start neutral'):
            trial.validator(m,LAB)

    def test_dual6_adds_one_factory_and_node_to_the_same_house_without_extra_orders(self):
        baseline,trial = configure('heavy6'),configure('dual6')
        checked_generate(self.path,baseline)
        with self.assertRaisesRegex(ValueError,'wrong AI equipment'):
            verify(self.path,trial)
        expected = self.path.read_bytes().splitlines()[1:]
        expected[expected.index(b'NodeCount=1')] = b'NodeCount=2'
        expected.insert(expected.index(b'000=NAWEAP,36,49')+1,b'001=NAWEAP,42,55')
        # Adding a Soviet building shifts only the neutral oil well's row number.
        factory, = [line for line in expected if b'=Russians House,NAWEAP,' in line]
        well, = [line for line in expected if b'=Neutral House,CAOILD,' in line]
        idx = expected.index(well)
        key,oil = well.split(b'=',1)
        expected[idx:idx+1] = [key+b'='+factory.split(b'=',1)[1].replace(b',36,49,',b',42,55,'),
                               str(int(key)+1).encode()+b'='+oil]
        m,_,_ = checked_generate(self.path,trial)
        self.assertEqual(self.path.read_bytes().splitlines()[1:],expected)
        with self.assertRaisesRegex(ValueError,'wrong AI equipment'):
            verify(self.path,baseline)
        with self.assertRaisesRegex(ValueError,'NADEPT pad'):
            configure('dual6',('NADEPT',))
        for p in ((40,50),(46,56)):
            with patch.dict(m.terrain,{p:'TREE06'}):
                with self.assertRaisesRegex(ValueError,'blocked factory route'):
                    trial.validator(m,LAB)

    def test_split4_owns_independent_bases_and_meets_at_the_same_bridge(self):
        trial,m,teams = self.check_split_bases('split4',160)
        sec = sections(m)
        for country,wp in (('Russians',1),('Arabs',23)):
            team = sec(teams[country])
            force,script = sec(team['TaskForce']),sec(team['Script'])
            self.assertEqual((force['0'],force['1']),('3,HTNK','1,HTK'))
            self.assertEqual([script[str(i)] for i in range(3)],[f'3,{wp}','3,19','0,1'])
        with patch.dict(m.terrain,{(45,60):'TREE06'}):
            with self.assertRaisesRegex(ValueError,'north rally'):
                trial.validator(m,LAB)

    def test_split5_repeats_the_direct_five_tank_order_for_each_house(self):
        trial,m,teams = self.check_split_bases('split5',360)
        sec = sections(m)
        for key in teams.values():
            team = sec(key)
            force,script = sec(team['TaskForce']),sec(team['Script'])
            self.assertEqual([v for k,v in force.items() if k.isdigit()],['5,HTNK'])
            self.assertEqual([v for k,v in script.items() if k.isdigit()],['0,1'])
            self.assertEqual((team['Max'],team['Full'],team['OnlyTargetHouseEnemy'],
                              team['AreTeamMembersRecruitable']),('2','no','no','yes'))
            with patch.dict(m.sec,{key:m.sec[key].replace('OnlyTargetHouseEnemy=no','OnlyTargetHouseEnemy=yes')}):
                with self.assertRaisesRegex(ValueError,'OnlyTargetHouseEnemy'):
                    trial.validator(m,LAB)
        self.assertEqual([(h,p) for _,h,n,p,_ in m.objects if n=='CAOILD'],[('Neutral House',(35,72))])
        with self.assertRaisesRegex(ValueError,'wrong production timing|OnlyTargetHouseEnemy'):
            verify(self.path,configure('split4'))

    def test_split5guard_only_adds_eight_allied_tanks_flanking_the_exit(self):
        baseline = configure('split5')
        guarded = configure('split5guard')
        old,_,_ = checked_generate(self.path,baseline)
        with self.assertRaisesRegex(ValueError,'Allied tank defense'):
            verify(self.path,guarded)
        m,_,_ = checked_generate(self.path,guarded)
        with self.assertRaisesRegex(ValueError,'Allied tank defense'):
            verify(self.path,baseline)
        # Compare every map section, including both factories and all order timings.
        self.assertEqual({**m.sec,'Units':old.sec['Units']},old.sec)
        units = sections(m)('Units')
        for key,value in sections(old)('Units').items():
            self.assertEqual(units.pop(key),value)
        flanks = {(x,y) for x in (59,61,63) for y in (64,70)} | {(62,65),(62,69)}
        self.assertCountEqual(units.values(),[
            f'Alliance House,MTNK,256,{x},{y},32,Guard,None,0,-1,0,-1,1,0' for x,y in flanks])
        layout = inspect_layout(m,sections(m),guarded)
        self.assertTrue(set(box(58,66,5,3))<=layout.land-layout.occupied)
        with patch.dict(m.terrain,{(60,68):'TREE06'}):
            with self.assertRaisesRegex(ValueError,'south bridge exit'):
                guarded.validator(m,LAB)

    def test_splitair_staggers_independent_factories_and_keeps_the_screen(self):
        baseline = configure('sharedguard')
        old,_,_ = checked_generate(self.path,baseline)
        trial,m,teams = self.check_split_bases('splitair',900,orange_first=200,red_lab=True)
        air,ground = baseline.production.assaults
        self.assertEqual(trial.production.assaults,(air,replace(ground,lane=23,first=200)))
        self.assertEqual(trial.bridge_guards,baseline.bridge_guards)
        self.assertEqual([obj for obj in m.objects if obj[1]=='Alliance House'],
                         [obj for obj in old.objects if obj[1]=='Alliance House'])
        sec = sections(m)
        for country,unit,commands in [('Russians','3,ZEP',['0,2','0,1']),('Arabs','5,HTNK',['0,1'])]:
            team = sec(teams[country])
            self.assertEqual(sec(team['TaskForce'])['0'],unit)
            self.assertEqual([v for k,v in sec(team['Script']).items() if k.isdigit()],commands)
            self.assertEqual(team['OnlyTargetHouseEnemy'],'no')
        with patch.dict(m.sec,{'Events':m.sec['Events'].replace('1,13,0,200','1,13,0,60')}):
            with self.assertRaisesRegex(ValueError,'wrong production timing'):
                trial.validator(m,LAB)
        with self.assertRaisesRegex(ValueError,'second base'):
            configure('splitair',('NAFLAK',))

    def check_split_bases(self,case,period,*,orange_first=60,red_lab=False):
        trial = configure(case)
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        triggers,_,events,actions,_,modes = trigger_tables(sec)
        self.assertFalse(any(a[0] in ('7','32','54','80') for ops in actions.values() for a in ops))
        teams = {sec(k)['House']:k for k in sec('TeamTypes').values()}
        self.assertEqual(set(teams),{'Russians','Arabs'})
        for country,color,wp,origin in (('Russians','DarkRed',1,'36,49'),('Arabs','Orange',23,'42,55')):
            house = country+' House'
            data = sec(house)
            self.assertEqual((data['Color'],data['Credits'],data['NodeCount'],data['000']),
                             (color,'500','1','NAWEAP,'+origin))
            self.assertEqual(set(data['Allies'].split(',')),{'Russians House','Arabs House'})
            expected = ['NACNST','NANRCT','NAHAND','NAWEAP','NAREFN','HARV']
            if red_lab and country=='Russians':
                expected.append('NATECH')
            self.assertCountEqual([n for _,h,n,_,_ in m.objects if h==house],expected)
            self.assertEqual(sec(teams[country])['Waypoint'],chr(65+wp))
            first, = [k for k,a in actions.items() if a[0][:3]==('4','1',teams[country]) and modes[k]=='0']
            build,enable = actions[first]
            loop = enable[2]
            self.assertEqual((enable[0],modes[loop],actions[loop]),('53','2',[build]))
            start = orange_first if country=='Arabs' else 60
            self.assertEqual((events[first],events[loop]),([('13','0',str(start))],[('13','0',str(period))]))
            self.assertTrue(all(triggers[k].split(',')[0]==country for k in (first,loop)))
        with patch.dict(m.sec,{'Arabs House':m.sec['Arabs House'].replace('Russians House,','')}):
            with self.assertRaisesRegex(ValueError,'trial alliance'):
                trial.validator(m,LAB)
        for exit_cell in ((40,50),(46,56)):
            with patch.dict(m.terrain,{exit_cell:'TREE06'}):
                with self.assertRaisesRegex(ValueError,'blocked factory route'):
                    trial.validator(m,LAB)
        with self.assertRaisesRegex(ValueError,'second base'):
            configure(case,('NADEPT',))
        return trial,m,teams

    def check_mixed_team(self,previous,case,old_count,rhinos,flak):
        baseline,trial = configure(previous),configure(case)
        period = 40*(rhinos+flak)
        checked_generate(self.path,baseline)
        expected = self.path.read_bytes().splitlines()[1:]
        m,paths,_ = checked_generate(self.path,trial)
        self.assertFalse(paths)
        sec = sections(m)
        _,_,events,actions,_,modes = trigger_tables(sec)
        team, = sec('TeamTypes').values()
        data = sec(team)
        force = sec(data['TaskForce'])
        self.assertEqual((force['0'],force['1']),(f'{rhinos},HTNK',f'{flak},HTK'))
        self.assertEqual((data['Full'],data['Max'],data['Autocreate']),('no','2','yes'))
        script = sec(data['Script'])
        self.assertEqual([script[str(i)] for i in range(3)],['3,1','3,19','0,1'])
        first, = [k for k,ops in actions.items() if ops[0][0]=='4' and modes[k]=='0']
        build,enable = actions[first]
        loop = enable[2]
        self.assertEqual((build[2],actions[loop],modes[loop]),(team,[build],'2'))
        self.assertEqual((events[first],events[loop]),([('13','0','60')],[('13','0',str(period))]))

        # Only change the repeat interval if the number of vehicles changed.
        i = expected.index(f'0={old_count},HTNK'.encode())
        expected[i:i+1] = [f'0={rhinos},HTNK'.encode(),f'1={flak},HTK'.encode()]
        if old_count!=rhinos+flak:
            expected[expected.index(f'{loop}=1,13,0,{40*old_count}'.encode())] = f'{loop}=1,13,0,{period}'.encode()
        original = self.path.read_bytes()
        self.assertEqual(original.splitlines()[1:],expected)
        for old,new,message in [(f'1={flak},HTK'.encode(),f'1={flak},HTNK'.encode(),'wrong assault composition'),
                                (b'Full=no',b'Full=yes','factory recruitment settings')]:
            with self.subTest(change=old):
                self.path.write_bytes(original.replace(old,new,1))
                with self.assertRaisesRegex(ValueError,message):
                    verify(self.path,trial)

    def check_tank_team(self,previous,old_count,case,count):
        baseline,trial = configure(previous),configure(case)
        checked_generate(self.path,baseline)
        expected = self.path.read_bytes().splitlines()[1:]
        with self.assertRaisesRegex(ValueError,'wrong production timing'):
            verify(self.path,trial)
        m,paths,_ = checked_generate(self.path,trial)
        self.assertFalse(paths)
        sec = sections(m)
        _,_,events,actions,_,modes = trigger_tables(sec)
        team, = sec('TeamTypes').values()
        force = sec(sec(team)['TaskForce'])
        self.assertEqual([v for k,v in force.items() if k.isdigit()],[f'{count},HTNK'])
        loop, = [k for k,ops in actions.items() if modes[k]=='2' and ops[0][0]=='4']
        self.assertEqual(actions[loop][0][2],team)
        self.assertEqual(events[loop],[('13','0',str(40*count))])
        self.assertEqual(trial.production.assaults[0].period*old_count,
                         baseline.production.assaults[0].period*count)
        expected[expected.index(f'0={old_count},HTNK'.encode())] = f'0={count},HTNK'.encode()
        expected[expected.index(f'{loop}=1,13,0,{40*old_count}'.encode())] = f'{loop}=1,13,0,{40*count}'.encode()
        self.assertEqual(self.path.read_bytes().splitlines()[1:],expected)
        with patch.dict(m.overlay,{m.wp[1]:(102,0)}):
            with self.assertRaisesRegex(ValueError,'north rally'):
                trial.validator(m,LAB)

    def test_rebuild_rejects_bad_funds_site_timer_or_shared_tag(self):
        cls = configure('rebuild')
        m,_,_ = checked_generate(self.path,cls)
        original = self.path.read_bytes()
        rows = {n:','.join(row) for k,h,n,_,row in m.objects if k=='Structures' and h=='Russians House'}
        tag = rows['NAWEAP'].split(',')[6]
        loss = sections(m)('Tags')[tag].split(',')[2]
        for old,new,error in [
            ('Credits=1000','Credits=400','inactive factory owner'),
            ('000=NAWEAP,36,49','000=NAWEAP,36,48','base node'),
            (loss+'=1,13,0,180',loss+'=1,13,0,10','trigger payload'),
            (rows['NAWEAP'],rows['NAWEAP'].replace(tag,'None'),'missing timed building loss tag'),
            (rows['NACNST'],rows['NACNST'].replace(',None,',f',{tag},',1),'shared timed building loss tag')]:
            with self.subTest(change=old):
                self.assertEqual(original.count(old.encode()),1)
                self.path.write_bytes(original.replace(old.encode(),new.encode()))
                with self.assertRaisesRegex(ValueError,error):
                    verify(self.path,cls)

    def test_bridgepost_requests_one_factory_rhino_at_the_previous_sentry_site(self):
        old,_,_ = checked_generate(self.path,configure('bridgefront'))
        trial = configure('bridgepost')
        m,paths,times = checked_generate(self.path,trial)
        self.assertFalse(paths or times or trial.production.assaults)
        self.assertNotIn('CellTags',m.sec)
        for key in ('Structures','Infantry','Alliance House','Russians House','Arabs House','General'):
            self.assertEqual(m.sec[key],old.sec[key],key)
        before,sec = sections(old),sections(m)
        tank = 'Russians House,HTNK,256,44,65,144,Guard,None,0,-1,0,-1,0,0'
        self.assertCountEqual(before('Units').values(),[*sec('Units').values(),tank])
        self.assertEqual(m.wp,{**old.wp,25:(44,65)})
        team, = sec('TeamTypes').values()
        order = sec(team)
        self.assertEqual([order[k] for k in ('House','Waypoint','Max','Autocreate','Reinforce')],
                         ['Russians','Z','1','yes','yes'])
        self.assertEqual(sec(order['TaskForce'])['0'],'1,HTNK')
        self.assertEqual([v for i,v in sec(order['Script']).items() if i.isdigit()],
                         ['3,25','0,8','5,2','6,1'])
        _,_,events,actions,_,modes = trigger_tables(sec)
        (timer,op), = [(k,op) for k,ops in actions.items() for op in ops if op[0] in ('4','7','80')]
        self.assertEqual((events[timer],modes[timer]),([('13','0','90')],'2'))
        self.assertEqual(op,('4','1',team,'0','0','0','0','Z'))
        layout = inspect_layout(m,sec,trial)
        moves = layout.land-layout.occupied
        self.assertIn(m.wp[25],flood(moves-trial.deck.keys(),(40,50)))
        self.assertIn(m.wp[19],flood(moves-set(box(43,64,3,3)),(40,50)))

    def test_bridgepost_rejects_preplaced_armor_or_changes_to_the_factory_order(self):
        trial = configure('bridgepost')
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        team, = sec('TeamTypes').values()
        for key,old,new,error in ((team,'Recruiter=no','Recruiter=yes','post recruitment'),
                                  (team,'Reinforce=yes','Reinforce=no','recruitment settings'),
                                  (team,'House=Russians','House=Arabs','recruitment settings'),
                                  ('Events','=1,13,0,90','=1,13,0,180','relief timing'),
                                  (sec(team)['TaskForce'],'1,HTNK','2,HTNK','garrison force'),
                                  (sec(team)['Script'],'3,25','3,1','garrison patrol')):
            self.assertIn(old,m.sec[key])
            with self.subTest(change=new), patch.dict(m.sec,{key:m.sec[key].replace(old,new)}):
                with self.assertRaisesRegex(ValueError,error):
                    trial.validator(m,LAB)
        trial.armor = (('HTNK',20,19),)
        with self.assertRaisesRegex(ValueError,'only miners'):
            checked_generate(self.path,trial)

    def test_bridgeloss_links_only_the_original_guard_to_a_single_factory_request(self):
        pair,_,_ = checked_generate(self.path,configure('bridgepair'))
        trial = configure('bridgeloss')
        m,paths,times = checked_generate(self.path,trial)
        self.assertFalse(paths or times or trial.production.assaults)
        self.assertNotIn('CellTags',m.sec)
        for key in ('Structures','Infantry','Alliance House','Russians House','Arabs House','General'):
            self.assertEqual(m.sec[key],pair.sec[key],key)
        sec = sections(m)
        triggers,_,events,actions,bound,modes = trigger_tables(sec)
        tag, = [f[7] for _,_,n,_,f in m.objects if n=='HTNK']
        self.assertEqual(m.sec['Units'].replace(tag,'None'),pair.sec['Units'])
        self.assertEqual(m.wp,{**pair.wp,25:(44,65)})
        key = bound[tag]
        self.assertEqual((triggers[key].split(',')[0],events[key],modes[key]),
                         ('Russians',[('48','0','0')],'0'))
        build, = [op for ops in actions.values() for op in ops if op[0]=='4']
        self.assertEqual(actions[key],[build])
        team = sec(build[2])
        self.assertEqual(build,('4','1',build[2],'0','0','0','0','Z'))
        self.assertEqual((team['House'],team['Waypoint'],sec(team['TaskForce'])['0']),
                         ('Russians','Z','1,HTNK'))
        self.assertEqual([sec(team['Script'])[str(i)] for i in range(4)],['3,25','0,8','5,2','6,1'])
        raids = {int(events[k][0][2]):sec(op[2]) for k,ops in actions.items() for op in ops if op[0]=='80'}
        self.assertEqual(sorted(raids),[15,120,225])
        for delay,raid in raids.items():
            self.assertEqual((raid['House'],sec(raid['TaskForce'])['0']),('Alliance','1,MTNK'))
            route = [v for i,v in sec(raid['Script']).items() if i.isdigit()]
            self.assertEqual(route,['3,3','3,24','3,3','5,1'] if delay==120 else
                                   ['3,3','3,1','3,3','3,1','3,3','5,1'])
        layout = inspect_layout(m,sec,trial)
        moves = layout.land-layout.occupied
        self.assertIn(m.wp[25],flood((moves | {m.wp[25]})-trial.deck.keys(),(40,50)))
        self.assertIn(m.wp[19],flood(moves-set(box(43,64,3,3)),(40,50)))

    def test_bridgeloss_rejects_wrong_tags_repeat_timer_and_direct_reinforcement(self):
        trial = configure('bridgeloss')
        m,_,_ = checked_generate(self.path,trial)
        tag, = [f[7] for _,_,n,_,f in m.objects if n=='HTNK']
        key = trigger_tables(sections(m))[4][tag]
        raw = self.path.read_bytes()
        for old,new in [(f'Guard,{tag}','Guard,None'),('Harvest,None',f'Harvest,{tag}'),
                        (f'{tag}=0,',f'{tag}=2,'),(f'{key}=1,48,0,0',f'{key}=1,13,0,90'),
                        (f'{key}=1,4,1,',f'{key}=1,80,1,'),(f'{key}=Russians,',f'{key}=Arabs,'),
                        ('1,13,0,225','1,13,0,120')]:
            self.assertIn(old.encode(),raw)
            with self.subTest(change=new):
                self.path.write_bytes(raw.replace(old.encode(),new.encode(),1))
                with self.assertRaises(ValueError):
                    verify(self.path,trial)

    def test_bridgeloss_rejects_conflicting_or_missing_sources(self):
        trial = configure('bridgeloss')
        guard, = trial.production.guards
        for guards in [(replace(guard,period=90),),(guard,guard),(replace(guard,on_loss=('HTNK',22,22)),),
                       (replace(guard,rally=23),)]:
            with self.subTest(guards=guards), self.assertRaisesRegex(ValueError,'garrison'):
                trial.production = replace(trial.production,guards=guards)
                checked_generate(self.path,trial)

    def test_bridgestay_changes_only_the_replacement_tanks_attack_step(self):
        before,_,_ = checked_generate(self.path,configure('bridgeloss'))
        m,_,_ = checked_generate(self.path,configure('bridgestay'))
        sec = sections(m)
        _,_,events,actions,bound,modes = trigger_tables(sec)
        tag, = [f[7] for _,_,n,_,f in m.objects if n=='HTNK']
        key = bound[tag]
        self.assertEqual((events[key],modes[key]),([('48','0','0')],'0'))
        build, = actions[key]
        team = sec(build[2])
        self.assertEqual((build[0],team['House'],team['Aggressive'],team['OnlyTargetHouseEnemy']),
                         ('4','Russians','yes','yes'))
        script = team['Script']
        changed = {k for k in before.sec.keys() | m.sec.keys() if before.sec.get(k)!=m.sec.get(k)}
        self.assertEqual(changed,{script})
        for getter,steps in [(sections(before),['3,25','0,8','5,2','6,1']),(sec,['3,25','5,2','6,1'])]:
            self.assertEqual([step for i,step in getter(script).items() if i.isdigit()],steps)

    def test_bridgestay_rejects_attack_broken_guard_or_wrong_return(self):
        trial = configure('bridgestay')
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        team, = [key for key in sec('TeamTypes').values() if sec(key)['House']=='Russians']
        script = sec(team)['Script']
        for old,new in [('1=5,2','1=0,8'),('1=5,2','1=5,0'),('2=6,1','2=6,2'),('0=3,25','0=3,1')]:
            self.assertIn(old,m.sec[script])
            with self.subTest(change=new), patch.dict(m.sec,{script:m.sec[script].replace(old,new)}):
                with self.assertRaisesRegex(ValueError,'garrison patrol'):
                    trial.validator(m,LAB)

    def test_bridgerelief_changes_only_the_original_sentry_health(self):
        full = configure('bridgestay')
        damaged = configure('bridgerelief')
        checked_generate(self.path,full)
        baseline = self.path.read_bytes()
        original = b'Russians House,HTNK,256,44,65,144,Guard,'
        self.assertEqual(baseline.count(original),1)
        with self.assertRaisesRegex(ValueError,'initial health'):
            verify(self.path,damaged)
        checked_generate(self.path,damaged)
        expected = baseline.replace(b'| bridgestay |',b'| bridgerelief |',1)
        self.assertEqual(self.path.read_bytes(),expected.replace(original,original.replace(b'256',b'147')))
        with self.assertRaisesRegex(ValueError,'initial health'):
            verify(self.path,full)

    def test_bridgeshared_adds_the_rhino5_loop_to_the_same_red_factory(self):
        old,m = self.check_added_rhino_loop('bridgerelief','bridgeshared')
        for key in ('Arabs House','IsoMapPack5','OverlayPack','OverlayDataPack','VariableNames'):
            self.assertEqual(m.sec[key],old.sec[key])
        self.assertNotIn('CellTags',m.sec)
        self.assertCountEqual([h for _,h,n,_,_ in m.objects if n=='NAWEAP'],['Russians House','Arabs House'])
        sec = sections(m)
        triggers,_,events,actions,bound,modes = trigger_tables(sec)
        guard, = [row for _,_,n,_,row in m.objects if n=='HTNK']
        self.assertEqual(guard[2:7],['147','44','65','144','Guard'])
        loss = bound[guard[7]]
        first, = [k for k,ops in actions.items() if any(op[0]=='53' for op in ops)]
        build,enable = actions[first]
        loop = enable[2]
        self.assertEqual((events[first],events[loop]),([('13','0','60')],[('13','0','360')]))
        self.assertEqual((actions[loop],modes[first],modes[loop]),([build],'0','2'))
        self.assertEqual({k for k,ops in actions.items() if ops[0][0]=='4'},{loss,first,loop})
        self.assertEqual(sorted(int(events[k][0][2]) for k,ops in actions.items() if ops[0][0]=='80'),
                         [15,120,225])
        for key,force,wp,recruit in [(first,'5,HTNK','B','yes'),(loss,'1,HTNK','Z','no')]:
            team = sec(actions[key][0][2])
            self.assertEqual((triggers[key].split(',')[0],team['House']),('Russians','Russians'))
            self.assertEqual((sec(team['TaskForce'])['0'],team['Waypoint']), (force,wp))
            self.assertEqual((team['Priority'],team['AreTeamMembersRecruitable']),('5',recruit))

    def test_bridgeshared_rejects_wrong_team_owner_or_recruitment(self):
        trial = configure('bridgeshared')
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        _,_,events,actions,bound,_ = trigger_tables(sec)
        loop, = [k for k,v in events.items() if v==[('13','0','360')]]
        loss, = [bound[row[7]] for _,_,n,_,row in m.objects if n=='HTNK']
        attack,guard = actions[loop][0][2],actions[loss][0][2]
        for key,old,new,error in (
                ('Actions',f'{loop}=1,4,1,{attack},',f'{loop}=1,4,1,{guard},','broken recurring'),
                ('Actions',f'{loss}=1,4,1,{guard},',f'{loss}=1,4,1,{attack},','relief trigger count'),
                ('Triggers',f'{loss}=Russians',f'{loss}=Arabs','wrong production owner'),
                (attack,'Recruiter=no','Recruiter=yes','bridge sentry'),
                (guard,'AreTeamMembersRecruitable=no','AreTeamMembersRecruitable=yes','factory recruitment'),
                (guard,'Priority=5','Priority=9','factory recruitment')):
            self.assertIn(old,m.sec[key])
            with self.subTest(change=new), patch.dict(m.sec,{key:m.sec[key].replace(old,new)}):
                with self.assertRaisesRegex(ValueError,error):
                    trial.validator(m,LAB)

    def check_bridge_guard_priority(self,equal,raised):
        control = configure(equal)
        trial = configure(raised)
        m,_,_ = checked_generate(self.path,control)
        _,_,_,actions,bound,_ = trigger_tables(sections(m))
        loss, = [bound[f[7]] for _,_,n,_,f in m.objects if n=='HTNK']
        guard = actions[loss][0][2]
        baseline = self.path.read_bytes()
        before,header,after = baseline.partition(f'[{guard}]'.encode())
        self.assertTrue(header)
        self.assertEqual(sections(m)(guard)['Priority'],'5')
        with self.assertRaisesRegex(ValueError,'factory recruitment'):
            verify(self.path,trial)

        updated,_,_ = checked_generate(self.path,trial)
        self.assertEqual(sections(updated)(guard)['Priority'],'9')
        expected = before.replace(f'| {equal} |'.encode(),f'| {raised} |'.encode(),1)
        self.assertEqual(self.path.read_bytes(),expected+header+after.replace(b'Priority=5',b'Priority=9',1))
        with self.assertRaisesRegex(ValueError,'factory recruitment'):
            verify(self.path,control)

    def check_bridge_assault_delay(self,early,late,priority):
        control = configure(early)
        trial = configure(late)
        m,_,_ = checked_generate(self.path,control)
        _,_,events,actions,_,_ = trigger_tables(sections(m))
        first, = [k for k,ops in actions.items() if any(op[0]=='53' for op in ops)]
        self.assertEqual(events[first],[('13','0','60')])
        baseline = self.path.read_bytes()
        old = f'{first}=1,13,0,60\n'.encode()
        self.assertEqual(baseline.count(old),1)
        with self.assertRaisesRegex(ValueError,'production timing'):
            verify(self.path,trial)

        updated,_,_ = checked_generate(self.path,trial)
        sec = sections(updated)
        _,_,events,actions,bound,_ = trigger_tables(sec)
        build,enable = actions[first]
        loss, = [bound[f[7]] for _,_,n,_,f in updated.objects if n=='HTNK']
        self.assertEqual((events[first],events[enable[2]]),([('13','0','130')],[('13','0','360')]))
        self.assertEqual((sec(build[2])['Priority'],sec(actions[loss][0][2])['Priority']),('5',priority))
        expected = baseline.replace(f'| {early} |'.encode(),f'| {late} |'.encode(),1)
        self.assertEqual(self.path.read_bytes(),expected.replace(old,f'{first}=1,13,0,130\n'.encode(),1))
        with self.assertRaisesRegex(ValueError,'production timing'):
            verify(self.path,control)

    def test_bridgepriority_changes_only_the_loss_teams_priority(self):
        self.check_bridge_guard_priority('bridgeshared','bridgepriority')

    def test_bridgefirst_delays_only_the_first_assault_request(self):
        self.check_bridge_assault_delay('bridgepriority','bridgefirst','9')

    def test_bridgeequal_matches_both_priority_and_timing_controls(self):
        self.check_bridge_guard_priority('bridgeequal','bridgefirst')
        self.check_bridge_assault_delay('bridgeshared','bridgeequal','5')

    def test_garrison_priority_requires_a_non_negative_integer(self):
        guard, = configure('bridgepriority').production.guards
        self.assertEqual(replace(guard,priority=0).priority,0)
        for priority in (-1,True,9.5,'9'):
            with self.subTest(priority=priority), self.assertRaisesRegex(ValueError,'garrison priority'):
                replace(guard,priority=priority)

    def test_bridgewatch_uses_one_factory_order_before_one_delayed_crossing(self):
        empty,_,_ = checked_generate(self.path,configure('bridgepost'))
        trial = configure('bridgewatch')
        m,paths,times = checked_generate(self.path,trial)
        self.assertFalse(paths or times or trial.production.assaults or trial.armor)
        self.assertNotIn('CellTags',m.sec)
        self.assertEqual(m.wp,empty.wp)
        for key in ('Units','Structures','Infantry','Alliance House','Russians House','Arabs House',
                    'General','IsoMapPack5','OverlayPack','OverlayDataPack'):
            self.assertEqual(m.sec[key],empty.sec[key],key)
        sec = sections(m)
        tr,_,events,actions,_,modes = trigger_tables(sec)
        self.assertEqual(len(sec('TeamTypes')),2)
        for op,at,owner,wp,force,steps in [
                ('4',90,'Russians','Z','1,HTNK',['3,25','5,2','6,1']),
                ('80',225,'Alliance','U','1,MTNK',['3,3','3,1','3,3','3,1','3,3','5,1'])]:
            key, = [k for k,ops in actions.items() if ops[0][0]==op]
            self.assertEqual((events[key],modes[key]),([('13','0',str(at))],'0'))
            order = actions[key][0]
            team = sec(order[2])
            self.assertEqual((tr[key].split(',')[0],team['House'],order[7]),(owner,owner,wp))
            self.assertEqual(sec(team['TaskForce'])['0'],force)
            self.assertEqual([v for i,v in sec(team['Script']).items() if i.isdigit()],steps)
            if op=='4':
                self.assertEqual([team[k] for k in ('Reinforce','Autocreate','Aggressive','OnlyTargetHouseEnemy')],
                                 ['yes']*4)

    def test_bridgewatch_rejects_repeat_early_raid_or_injected_tank(self):
        trial = configure('bridgewatch')
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        _,_,_,actions,bound,_ = trigger_tables(sec)
        order, = [k for k,ops in actions.items() if ops[0][0]=='4']
        tag, = [t for t,k in bound.items() if k==order]
        script = sec(actions[order][0][2])['Script']
        for key,old,new,error in [('Tags',f'{tag}=0,',f'{tag}=2,','repeat mode'),
                                  ('Events','=1,13,0,90','=1,13,0,180','relief timing'),
                                  ('Events','=1,13,0,225','=1,13,0,15','reserve timing'),
                                  ('Actions',f'{order}=1,4,',f'{order}=1,80,','relief trigger count'),
                                  (script,'1=5,2','1=0,8','garrison patrol')]:
            self.assertIn(old,m.sec[key])
            with self.subTest(change=new), patch.dict(m.sec,{key:m.sec[key].replace(old,new)}):
                with self.assertRaisesRegex(ValueError,error):
                    trial.validator(m,LAB)
        trial.armor = (('HTNK',20,19),)
        with self.assertRaisesRegex(ValueError,'only miners'):
            checked_generate(self.path,trial)

    def test_bridgewatch_prevents_conflicting_timers_or_loss_conditions(self):
        trial = configure('bridgewatch')
        guard, = trial.production.guards
        for options in (dict(period=90),dict(on_loss=('HTNK',21,22)),dict(once_at=0),
                        dict(once_at=-1),dict(once_at=True)):
            with self.subTest(options=options), self.assertRaisesRegex(ValueError,'one-shot garrison'):
                replace(guard,**options).relief_period(0)

    def test_recovery_sends_infantry_off_the_bridge_and_leaves_one_tank_source(self):
        cls = configure('recovery')
        m,_,_ = checked_generate(self.path,cls)
        sec = sections(m)
        self.assertEqual(len(CASES['recovery'].steps),6)
        _,_,events,actions,_,modes = trigger_tables(sec)
        guard, = [k for k,v in events.items() if v==[('13','0','240')]]
        order, = actions[guard]
        self.assertEqual((modes[guard],order[:2]),('2',('4','1')))
        team = sec(order[2])
        self.assertEqual((team['House'],team['Max'],team['Reinforce']),('Russians','1','yes'))
        self.assertEqual(sec(team['TaskForce'])['0'],'3,E2')
        self.assertEqual([sec(team['Script'])[str(i)] for i in range(4)],['3,23','0,8','5,2','6,1'])
        layout = inspect_layout(m,sec,cls)
        x,y = m.wp[23]
        post = set(box(x-1,y-1,3,3))
        land = layout.land-layout.occupied
        self.assertTrue(post<=flood(land-cls.deck.keys(),m.wp[1])-m.overlay.keys())
        self.assertIn(m.wp[19],flood(land-post,m.wp[1]))
        self.assertEqual(sum(n=='NAWEAP' for _,_,n,_,_ in m.objects),1)
        self.assertEqual(sec('Russians House')['NodeCount'],'0')
        self.assertFalse(any(n in ('HTNK','E2') for _,_,n,_,_ in m.objects))
        self.assertEqual(sum('1,HTNK' in sec(f).values() for f in sec('TaskForces').values()),1)

    def test_recovery_rejects_guard_on_bridge_or_without_repeat_interval(self):
        for change,error in [({'rally':18},'north bank'),({'period':0},'period must be positive')]:
            with self.subTest(change=change):
                cls = configure('recovery')
                guard, = cls.production.guards
                cls.production = replace(cls.production,guards=(replace(guard,**change),))
                with self.assertRaisesRegex(ValueError,error):
                    checked_generate(self.path,cls)

    def test_recovery_rejects_disabled_rule_wrong_counts_and_invalid_script(self):
        cls = configure('recovery')
        m,_,_ = checked_generate(self.path,cls)
        sec = sections(m)
        rule, = sec('AITriggerTypes').values()
        script = sec(rule.split(',')[1])['Script']
        for name,old,new in [('AITriggerTypesEnable','=yes','=no'),('AITriggerTypes',',1,HARV,',',0,HARV,'),
                             ('AITriggerTypes',',0200000000000000',',0200000001000000'),
                             ('General','300,300,300','300,300,0'),('IQ','Harvester=6','Harvester=1'),
                             (script,'58,15','58,16')]:
            with self.subTest(field=old),patch.dict(m.sec,{name:m.sec[name].replace(old,new)}):
                with self.assertRaisesRegex(ValueError,'miner'):
                    cls.validator(m,LAB)

    def test_economy_rejects_a_captured_well_or_missing_north_ore(self):
        cls = configure('economy')
        m,_,_ = checked_generate(self.path,cls)
        original = m.objects
        m.objects = [(k,'Russians House' if n=='CAOILD' else h,n,p,f) for k,h,n,p,f in original]
        with self.assertRaisesRegex(ValueError,'oil well must start neutral'):
            cls.validator(m,LAB)
        m.objects = original
        layout = inspect_layout(m,sections(m),cls)
        north = flood(layout.land-cls.deck.keys(),m.wp[1])
        m.overlay = {p:v for p,v in m.overlay.items() if p not in north}
        with self.assertRaisesRegex(ValueError,'mining route'):
            cls.validator(m,LAB)

    def test_bridge_alarm_and_tower_targets_are_independent(self):
        cls = configure('intercept')
        m,_,_ = checked_generate(self.path,cls)
        sec = sections(m)
        factories = {n for k,h,n,_,_ in m.objects if k=='Structures' and h=='Russians House'}
        self.assertTrue({'NAHAND','NAWEAP'}<=factories)
        _,_,events,actions,bound,modes = trigger_tables(sec)
        alarm, = {bound[tag] for tag in sec('CellTags').values()}
        self.assertEqual((modes[alarm],events[alarm]),('0',[('1','0','1')]))
        request,sound = actions[alarm]
        self.assertEqual(request[0],'4')
        self.assertEqual(sound[:3],('19','7','WarningAlarm'))
        infantry = sec(request[2])
        self.assertEqual((infantry['House'],sec(infantry['TaskForce'])['0']),('Russians','3,E2'))
        layout = inspect_layout(m,sec,cls)
        south = flood(layout.land-layout.occupied-cls.deck.keys(),m.wp[3])
        tank_teams = set()
        for time,wp,letter in [('180',19,'T'),('270',22,'W')]:
            timer, = [k for k,v in events.items() if v==[('13','0',time)]]
            targets, = actions[timer]
            self.assertEqual((modes[timer],targets[0],targets[7]),('0','80',letter))
            tank_teams.add(targets[2])
            tanks = sec(targets[2])
            self.assertEqual((tanks['House'],sec(tanks['TaskForce'])['0']),('Russians','1,HTNK'))
            self.assertEqual(sec(tanks['Script'])['0'],'3,3')
            self.assertIn(m.wp[wp],south)
        self.assertEqual(len(tank_teams),2)
        self.assertNotEqual(m.wp[19],m.wp[22])

    def test_flank_uses_one_bridge_alarm_for_two_houses_without_timed_attacks(self):
        trial = configure('flank')
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        split,_,_ = checked_generate(self.path,configure('split5'))
        for key in ('Units','Structures','Infantry','Waypoints','Russians House','Arabs House','Alliance House','General'):
            self.assertEqual(m.sec.get(key),split.sec.get(key),key)
        bridge,_,_ = checked_generate(self.path,configure('intercept'))
        self.assertEqual(sec('CellTags'),sections(bridge)('CellTags'))
        self.assertEqual(len(sec('CellTags')),12)
        triggers,_,events,actions,bound,modes = trigger_tables(sec)
        alarm, = {bound[tag] for tag in sec('CellTags').values()}
        self.assertEqual(events[alarm],[('1','0','1')])
        request,sound,signal = actions[alarm]
        self.assertEqual(sound[:3],('19','7','WarningAlarm'))
        self.assertEqual(signal[:2],('56','0'))
        self.assertEqual(sec('VariableNames')[signal[2]],'Breach1,0')
        counter, = [k for k,v in events.items() if v==[('36','0',signal[2])]]
        raid, = actions[counter]
        self.assertEqual({k for k,ops in actions.items() for op in ops if op[0]=='4'},{alarm,counter})
        for k,op,house,force,script,target in (
                (alarm,request,'Russians','3,E2',['3,1','0,1'],'yes'),
                (counter,raid,'Arabs','4,HTNK',['0,9','0,1'],'no')):
            self.assertEqual((modes[k],triggers[k].split(',')[0],op[0]),('0',house,'4'))
            team = sec(op[2])
            self.assertEqual((team['House'],team['OnlyTargetHouseEnemy']),(house,target))
            self.assertEqual(sec(team['TaskForce'])['0'],force)
            self.assertEqual([v for i,v in sec(team['Script']).items() if i.isdigit()],script)
        (timer,reserve), = [(k,op) for k,ops in actions.items() for op in ops if op[0]=='80']
        self.assertEqual(events[timer],[('13','0','15')])
        allied = sec(reserve[2])
        self.assertEqual((allied['House'],sec(allied['TaskForce'])['0']),('Alliance','1,MTNK'))
        self.assertEqual([v for i,v in sec(allied['Script']).items() if i.isdigit()],
                         ['3,3','3,1','3,3','3,1','3,3','5,1'])

    def test_flank_rejects_broken_signal_wrong_owner_and_target(self):
        trial = configure('flank')
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        _,_,events,actions,_,_ = trigger_tables(sec)
        counter, = [k for k,v in events.items() if v==[('36','0','1')]]
        raid = actions[counter][0][2]
        for key,old,new,reason in (
                ('Events',f'{counter}=1,36,0,1',f'{counter}=1,36,0,2','event 36'),
                ('Triggers',f'{counter}=Arabs',f'{counter}=Russians','trigger owner or state'),
                (raid,'OnlyTargetHouseEnemy=no','OnlyTargetHouseEnemy=yes','team recruitment'),
                (sec(raid)['Script'],'0=0,9','0=0,1','force or script mismatch')):
            with self.subTest(key=key), patch.dict(m.sec,{key:m.sec[key].replace(old,new)}):
                with self.assertRaisesRegex(ValueError,reason):
                    trial.validator(m,LAB)

    def test_flankloop_adds_only_red_recurring_orders_to_the_bridge_alarm(self):
        old,m = self.check_added_rhino_loop('flank','flankloop')
        for key in ('Arabs House','CellTags','VariableNames'):
            self.assertEqual(m.sec[key],old.sec[key])
        sec = sections(m)
        triggers,_,events,actions,bound,modes = trigger_tables(sec)
        alarm, = {bound[tag] for tag in sec('CellTags').values()}
        _,sound,signal = actions[alarm]
        self.assertEqual((events[alarm],signal[0]),([('1','0','1')],'56'))
        self.assertEqual(sound[:3],('19','7','WarningAlarm'))
        counter, = [k for k,v in events.items() if v==[('36','0',signal[2])]]
        first, = [k for k,ops in actions.items() if any(op[0]=='53' for op in ops)]
        build,enable = actions[first]
        repeat = enable[2]
        self.assertEqual((events[first],events[repeat]),([('13','0','60')],[('13','0','360')]))
        self.assertEqual((actions[repeat],modes[repeat]),([build],'2'))
        self.assertEqual({k for k,ops in actions.items() if ops[0][0]=='4'},{first,repeat,alarm,counter})
        for k,owner,force in ((first,'Russians','5,HTNK'),(alarm,'Russians','3,E2'),(counter,'Arabs','4,HTNK')):
            team = sec(actions[k][0][2])
            self.assertEqual((modes[k],triggers[k].split(',')[0],team['House']),('0',owner,owner))
            self.assertEqual(sec(team['TaskForce'])['0'],force)
        drop, = [op for ops in actions.values() for op in ops if op[0]=='80']
        self.assertEqual(sec(drop[2])['House'],'Alliance')

    def test_flankloop_rejects_swapped_teams_and_wrong_factory_owner(self):
        trial = configure('flankloop')
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        _,_,events,actions,_,_ = trigger_tables(sec)
        repeat, = [k for k,v in events.items() if v==[('13','0','360')]]
        counter, = [k for k,v in events.items() if v==[('36','0','1')]]
        red,orange = actions[repeat][0][2],actions[counter][0][2]
        for key,old,new,error in (
                ('Actions',f'{repeat}=1,4,1,{red},',f'{repeat}=1,4,1,{orange},','broken recurring'),
                ('Actions',f'{counter}=1,4,1,{orange},',f'{counter}=1,4,1,{red},','reused team'),
                ('Triggers',f'{repeat}=Russians',f'{repeat}=Arabs','wrong production owner'),
                (orange,'AreTeamMembersRecruitable=no','AreTeamMembersRecruitable=yes','team recruitment')):
            with self.subTest(change=old), patch.dict(m.sec,{key:m.sec[key].replace(old,new)}):
                with self.assertRaisesRegex(ValueError,error):
                    trial.validator(m,LAB)

    def test_bridgesentry_keeps_the_crossing_and_only_one_independent_guard(self):
        old,_,_ = checked_generate(self.path,configure('flankloop'))
        trial = configure('bridgesentry')
        m,paths,times = checked_generate(self.path,trial)
        self.assertFalse(paths or times)
        before,sec = sections(old),sections(m)
        for key in ('Structures','Infantry','Waypoints','General','Russians House','Arabs House','Alliance House'):
            self.assertEqual(old.sec[key],m.sec[key],key)
        tank = 'Russians House,HTNK,256,44,65,144,Area Guard,None,0,-1,0,-1,0,0'
        self.assertCountEqual(sec('Units').values(),[*before('Units').values(),tank])
        self.assertNotIn('CellTags',m.sec)
        self.assertEqual(sec('VariableNames'),{'0':'End exercise,0'})
        team, = sec('TeamTypes').values()
        self.assertEqual(sec(team)['House'],'Alliance')
        for key in (team,sec(team)['Script'],sec(team)['TaskForce']):
            self.assertEqual(sec(key),before(key))
        _,_,events,actions,_,_ = trigger_tables(sec)
        self.assertFalse(any(op[0] in ('4','7','53') for ops in actions.values() for op in ops))
        timer, = [k for k,ops in actions.items() if ops[0][:3]==('80','1',team)]
        self.assertEqual(events[timer],[('13','0','15')])
        layout = inspect_layout(m,sec,trial)
        moves = layout.land-layout.occupied
        self.assertIn(m.wp[1],flood(moves,m.wp[20]))
        self.assertTrue(all((x,y) in moves for x in range(43,61) for y in (66,67,68)))

    def test_bridgesentry_rejects_a_missing_moved_reassigned_or_recruitable_guard(self):
        for case in ('flankguard',*self.loss_cases,*self.front_cases,*self.feint_cases):
            trial = configure(case)
            checked_generate(self.path,trial)
            raw = self.path.read_bytes()
            row, = [line for line in raw.splitlines() if b'=Russians House,HTNK,' in line]
            task,other = b'Area Guard',b'Guard'
            if case in ('bridgehold','bridgefront','bridgepair',*self.loss_cases):
                task,other = other,task
            for change in (b'',row.replace(b'44,65',b'44,66'),row.replace(b'Russians',b'Arabs'),
                           row.replace(task,other),row[:-3]+b'1,0',row[:-1]+b'1'):
                with self.subTest(case=case,change=change):
                    self.path.write_bytes(raw.replace(row,change))
                    reason = 'one '+task.decode().lower()
                    if case in self.loss_cases and change.split(b',')[:5]!=row.split(b',')[:5]:
                        reason = 'garrison loss tag'
                    with self.assertRaisesRegex(ValueError,reason):
                        verify(self.path,trial)

    def test_bridgefeint_changes_only_the_turn_and_the_reserve_route(self):
        old,_,_ = checked_generate(self.path,configure('bridgesentry'))
        trial = configure('bridgefeint')
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        team, = sec('TeamTypes').values()
        script = sec(team)['Script']
        changed = {k for k in old.sec.keys() | m.sec.keys() if old.sec.get(k)!=m.sec.get(k)}
        self.assertEqual(changed,{'Waypoints',script})
        self.assertEqual(m.wp,{**old.wp,24:(51,68)})
        self.assertIn(m.wp[24],trial.deck)
        self.assertEqual(sec(script),{'Name':'Allied reserve','0':'3,3','1':'3,24','2':'3,3','3':'5,1'})
        layout = inspect_layout(m,sec,trial)
        moves = layout.land-layout.occupied
        south = flood(moves-trial.deck.keys(),m.wp[3])
        self.assertIn(m.wp[24],flood(south | (moves & trial.deck.keys()),m.wp[3]))

    def test_bridgefeint_rejects_a_moved_turn_or_missing_retreat(self):
        trial = configure('bridgefeint')
        checked_generate(self.path,trial)
        raw = self.path.read_bytes()
        for key,change,error in ((b'24=68051',b'24=67052','waypoint positions'),
                                 (b'1=3,24',b'1=3,1','script mismatch'),
                                 (b'2=3,3',b'2=3,1','script mismatch')):
            with self.subTest(change=change):
                self.assertIn(key,raw)
                self.path.write_bytes(raw.replace(key,change))
                with self.assertRaisesRegex(ValueError,error):
                    verify(self.path,trial)

    def check_guard_change(self,control,case):
        old,_,_ = checked_generate(self.path,configure(control))
        m,_,_ = checked_generate(self.path,configure(case))
        original = 'Russians House,HTNK,256,44,65,144,Area Guard,None,0,-1,0,-1,0,0'
        self.assertEqual(old.sec['Units'].count(original),1)
        units = old.sec['Units'].replace(original,original.replace('Area Guard','Guard'))
        self.assertEqual(m.sec,{**old.sec,'Units':units})
        with self.assertRaisesRegex(ValueError,'one area guard'):
            verify(self.path,configure(control))
        return m

    def test_bridgehold_changes_only_the_sentry_mission_in_bridgefeint(self):
        self.check_guard_change('bridgefeint','bridgehold')

    def test_bridgefront_keeps_the_straight_run_and_the_guard_from_bridgehold(self):
        feint,_,_ = checked_generate(self.path,configure('bridgehold'))
        m = self.check_guard_change('bridgesentry','bridgefront')
        sec = sections(m)
        team, = sec('TeamTypes').values()
        script = sec(team)['Script']
        changed = {k for k in feint.sec.keys() | m.sec.keys() if feint.sec.get(k)!=m.sec.get(k)}
        self.assertEqual(changed,{'Waypoints',script})
        self.assertNotIn(24,m.wp)
        self.assertEqual(m.wp[1],(42,65))
        self.assertEqual(sec(script),{'Name':'Allied reserve','0':'3,3','1':'3,1','2':'3,3',
                                      '3':'3,1','4':'3,3','5':'5,1'})

    def test_bridgefront_rejects_an_early_turn_even_on_a_reachable_tile(self):
        trial = configure('bridgefront')
        checked_generate(self.path,trial)
        raw = self.path.read_bytes()
        self.assertIn(b'\n1=3,1\n',raw)
        self.path.write_bytes(raw.replace(b'\n1=3,1\n',b'\n1=3,18\n',1))
        with self.assertRaisesRegex(ValueError,'script mismatch'):
            verify(self.path,trial)

    def test_bridgepair_matches_both_single_runs_and_keeps_one_guard(self):
        front,_,_ = checked_generate(self.path,configure('bridgefront'))
        hold,_,_ = checked_generate(self.path,configure('bridgehold'))
        m,paths,times = checked_generate(self.path,configure('bridgepair'))
        self.assertFalse(paths or times)
        self.assertEqual(m.wp,hold.wp)
        self.assertNotIn('CellTags',m.sec)
        sec = sections(m)
        for key in ('Units','Infantry','Structures','Russians House','Arabs House','Alliance House'):
            self.assertEqual(m.sec[key],front.sec[key],key)
        _,_,events,actions,_,_ = trigger_tables(sec)
        arrivals = {int(events[k][0][2]):sec(ops[0][2]) for k,ops in actions.items() if ops[0][0]=='80'}
        self.assertEqual(set(arrivals),{15,120})
        self.assertEqual(len(sec('TeamTypes')),2)
        for timer,control in ((15,front),(120,hold)):
            team = arrivals[timer]
            expected = sections(control)
            original, = expected('TeamTypes').values()
            self.assertEqual((team['House'],team['Waypoint']),('Alliance','U'))
            for field in ('Script','TaskForce'):
                actual = sec(team[field])
                reference = expected(expected(original)[field])
                self.assertEqual(actual,{**reference,'Name':team['Name']})

    def test_bridgepair_rejects_overlapping_timers_and_a_second_straight_run(self):
        trial = configure('bridgepair')
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        _,_,events,actions,_,_ = trigger_tables(sec)
        second, = [k for k,v in events.items() if v==[('13','0','120')]]
        script = sec(actions[second][0][2])['Script']
        for key,old,new,error in (('Events',f'{second}=1,13,0,120',f'{second}=1,13,0,15','reserve timing'),
                                  (script,'1=3,24','1=3,1','script mismatch')):
            self.assertIn(old,m.sec[key])
            with self.subTest(key=key), patch.dict(m.sec,{key:m.sec[key].replace(old,new)}):
                with self.assertRaisesRegex(ValueError,error):
                    trial.validator(m,LAB)

    def test_flankguard_changes_only_the_units_in_flankloop(self):
        old,_,_ = checked_generate(self.path,configure('flankloop'))
        post,_,_ = checked_generate(self.path,configure('bridgesentry'))
        trial = configure('flankguard')
        m,_,_ = checked_generate(self.path,trial)
        changed = {k for k in old.sec.keys() | m.sec.keys() if old.sec.get(k)!=m.sec.get(k)}
        self.assertEqual(changed,{'Units'})
        self.assertEqual(m.sec['Units'],post.sec['Units'])
        sec = sections(m)
        self.assertIn('Russians House,HTNK,256,44,65,144,Area Guard,None,0,-1,0,-1,0,0',
                      sec('Units').values())
        # The lone raider crossed this tile before first contact in bridgesentry.
        self.assertIn((51,68),{cell(k) for k in sec('CellTags')})
        layout = inspect_layout(m,sec,trial)
        parked = layout.land-(layout.occupied-{(44,65)})-{(46,66)}
        for lane in (67,68):
            route = parked-{p for p in trial.deck if p[1]!=lane}
            self.assertTrue({(40,50),(46,56),m.wp[1],m.wp[23]}<=flood(route,m.wp[19]))

    def test_flankguard_rejects_changes_to_factory_team_recruitment(self):
        trial = configure('flankguard')
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        tanks = {sec(t)['House']:t for t in sec('TeamTypes').values()
                 if sec(sec(t)['TaskForce'])['0'].endswith(',HTNK')}
        for key,old,new in ((tanks['Russians'],'Recruiter=no','Recruiter=yes'),
                            (tanks['Arabs'],'Prebuild=no','Prebuild=yes')):
            self.assertIn(old,m.sec[key])
            with self.subTest(key=key,new=new), patch.dict(m.sec,{key:m.sec[key].replace(old,new)}):
                with self.assertRaisesRegex(ValueError,'bridge sentry'):
                    trial.validator(m,LAB)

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
                        ('mineshared',4),*((name,98) for name in self.bridge_cases),
                        ('miners',4),('staggered',4),('manual',4),('orders',4),('intercept',98),
                        ('economy',1),('recovery',4),('restock',4),*((name,8) for name in self.factory_cases)]:
            with self.subTest(case=case):
                m,_,_ = checked_generate(self.path,configure(case))
                sec = sections(m)
                self.assertEqual(sec('Alliance House')['Credits'],'160')
                split = case in ('split4','split5','split5guard','splitair','bridgepost') + self.bridge_cases
                funds = '500' if split else '1000' if case in self.factory_cases else '400'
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

"""A temporary new level exercises reusable features without importing either shipped map."""
from contextlib import redirect_stdout
from dataclasses import replace
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image
from ra2map.maplib import cell
from ra2map.terrain import box, wood_bridge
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

    def test_waves_without_reserve_or_production(self):
        class Waves(Outpost):
            waves = ((180,0,((2,'HTNK'),(1,'HTK'))),)
            approaches = {0:(1,)}
        _,sec = self.export(Waves)
        team, = sec('TeamTypes').values()
        self.assertEqual(sec(team)['Full'],'no')
        self.assertEqual(sec(sec(team)['Script'])['0'],'3,1')


class ProvingGroundTest(unittest.TestCase):
    factory_cases = ('rebuild','tempo','tempo40','trio','six')

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.path = self.folder/LAB.filename

    def test_same_field_and_player_for_every_setup(self):
        self.assertEqual(LAB.filename,'all01t.map')
        self.assertNotIn(LAB.out,{v.out for v in variants()})

        def fixed(m):
            return (m.w,m.h,m.local,m.wp,m.tiles,m.overlay,m.terrain,
                    [obj for obj in m.objects if obj[1]!='Russians House'],
                    sections(m)('Alliance House'))

        base,_,_ = checked_generate(self.path,configure())
        for case,extra in [*((case,()) for case in CASES), ('base',tuple(PADS))]:
            with self.subTest(case=case,extra=extra):
                cls = configure(case,extra)
                self.assertEqual(for_class(cls).out,LAB.out)
                m,routes,times = checked_generate(self.path,cls)
                self.assertEqual(fixed(m),fixed(base))
                if case=='intercept':
                    self.assertEqual((routes,times),([[19,3],[22,3]],[180,270]))
                else:
                    self.assertFalse(routes or times)
                self.assertEqual(sections(m)('Russians House')['NodeCount'],'1' if case in self.factory_cases else '0')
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
        for case,wp in [('base',98),('oil',21),('miners',4),('staggered',4),('manual',4),('orders',4),('intercept',98),
                        ('economy',1),('recovery',4),('restock',4),*((name,8) for name in self.factory_cases)]:
            with self.subTest(case=case):
                m,_,_ = checked_generate(self.path,configure(case))
                sec = sections(m)
                self.assertEqual(sec('Alliance House')['Credits'],'160')
                self.assertEqual(sec('Russians House')['Credits'],'1000' if case in self.factory_cases else '400')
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

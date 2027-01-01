"""通用试验场 · 经济与补车"""

from dataclasses import replace
from unittest.mock import patch

from ra2map.terrain import box
from missions.checks import flood, inspect_layout, sections, trigger_tables
from missions.pipeline import checked_generate, verify
from missions.registry import LAB
from missions.trials import CASES, configure
from tests.trial_support import TrialTestCase


class EconomyTrialTest(TrialTestCase):
    def test_north_reserve_leaves_allied_ore_and_bridge_unchanged(self):
        cls = configure('airclock')  # Two AI refineries share the north bank.
        m,_,_ = checked_generate(self.path,cls)
        layout = inspect_layout(m,sections(m),cls)
        land = layout.land-cls.deck.keys()
        north,south = (flood(land,m.wp[wp]) for wp in (1,3))
        original = cls()
        original.layout()  # Original distribution, before filling the reserve.
        fields = m.overlay.keys()-cls.deck.keys()
        self.assertEqual((len(fields & north),len(fields & south)),(308,70))
        self.assertEqual({p:m.overlay[p] for p in fields & south},
                         {p:v for p,v in original.ore.items() if p in south})
        self.assertTrue(original.ore.keys()<=fields<=north|south)
        self.assertTrue(all(102<=m.overlay[p][0]<=113 and m.overlay[p][1]==11 for p in fields & north))
        self.assertEqual({p:m.overlay[p] for p in cls.deck},cls.deck)
        drills = [p for p,n in m.terrain.items() if n=='TIBTRE01']
        self.assertEqual(len(drills),4)
        with patch.dict(m.terrain,{drills[0]:'TREE06'}),self.assertRaisesRegex(ValueError,'ore drills'):
            cls.validator(m,LAB)
        m.overlay = {p:v for p,v in m.overlay.items() if p not in north or p in original.ore}
        with self.assertRaisesRegex(ValueError,'north mining route'):
            cls.validator(m,LAB)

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

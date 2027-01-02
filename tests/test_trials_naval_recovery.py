"""通用试验场 · 船厂损失、重建与重工续产"""

from dataclasses import replace
from unittest.mock import patch

from missions.checks import sections, trigger_tables
from missions.pipeline import checked_generate, verify
from missions.registry import LAB
from missions.trials import configure
from ra2map.naval import SHIPS

from tests.trial_support import TrialTestCase


class RecoveryTrialTest(TrialTestCase):
    def test_yardpatrol_matches_bay_order_and_preserves_two_land_orders(self):
        from missions.levels.bay_fleet import RichSectorCover
        trial = configure('yardpatrol')
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        triggers,_,events,actions,bound,modes = trigger_tables(sec)
        patrol,late = trial.production.guards
        for g in RichSectorCover.production.guards:
            if g.factory=='NAYARD':
                self.assertEqual(patrol,replace(g,rally=12,via=(24,25),name=patrol.name,on_attack=patrol.on_attack))
        self.assertEqual(late,replace(patrol,name=late.name,on_attack=(),once_at=360))
        ships = [(h,n,r[7]) for _,h,n,_,r in m.objects if n in SHIPS]
        self.assertEqual([(h,n) for h,n,_ in ships],
                         [('Russians House','SAPC')]+[('Alliance House','DEST')]*4)
        alarm = bound[ships[0][2]]
        self.assertEqual(events[alarm],[('44','0','1'),('32','0','61'),('32','0','13')])
        self.assertEqual(modes[alarm],'0')
        team = actions[alarm][0][2]
        self.assertEqual((sec(team)['Reinforce'],sec(team)['Autocreate']),('no','yes'))
        self.assertEqual(sum(n=='NAWEAP' and h=='Russians House' for _,h,n,_,_ in m.objects),2)
        requests = {v.split(',')[2]:events[k] for k,v in triggers.items() if actions[k][0][0]=='4'}
        self.assertEqual(requests[late.name+' relief'],[('13','0','360'),('32','0','61'),('32','0','13')])
        self.assertEqual(len(requests),6)
        for o,t in zip(trial.production.assaults,('96','196'),strict=True):
            self.assertEqual(requests[o.name],[('13','0',t)])
            self.assertEqual(requests[o.name+' repeat'],[('13','0','200')])
        for section,before,after,error in (
                (team,'Reinforce=no','Reinforce=yes','recruitment settings'),
                ('Events','44,0,1,32,0,61','44,0,1,32,0,23','attack alarm'),
                ('Events','44,0,1,32,0,61,32,0,13','44,0,1,32,0,61,32,0,14','attack alarm'),
                ('Events','13,0,360,32,0,61','13,0,360,32,0,14','relief timing')):
            with self.subTest(section=section),patch.dict(m.sec,{section:m.sec[section].replace(before,after)}):
                with self.assertRaisesRegex(ValueError,error):
                    trial.validator(m,LAB)
        with patch.object(trial,'defense_loss_times',{k:v+1 for k,v in trial.defense_loss_times.items()}):
            with self.assertRaisesRegex(ValueError,'patrol loss schedule'):
                checked_generate(self.path,trial)

    def test_yardhold_only_changes_the_allied_target_strength(self):
        base,trial = configure('landresume'),configure('yardhold')
        before,_,_ = checked_generate(self.path,base)
        self.assertNotIn('GAYARD',before.sec)
        with self.assertRaisesRegex(ValueError,'target shipyard strength'):
            verify(self.path,trial)
        m,_,_ = checked_generate(self.path,trial)
        changed = {k for k in m.sec.keys() | before.sec.keys() if m.sec.get(k)!=before.sec.get(k)}
        self.assertEqual(changed,{'GAYARD'})
        self.assertEqual(sections(m)('GAYARD'),{'Strength':'6000'})
        with self.assertRaisesRegex(ValueError,'naval rule override'):
            verify(self.path,base)
        for key,value in (('GAYARD','Strength=1500'),('GAYARD','Strength=6000\nArmor=wood'),
                          ('NAYARD','Strength=6000')):
            with self.subTest(key=key,value=value),patch.dict(m.sec,{key:value}):
                with self.assertRaisesRegex(ValueError,'override'):
                    trial.validator(m,LAB)

    def test_landresume_keeps_the_checked_orders_and_allows_factory_reconstruction(self):
        base,trial = configure('landcheck'),configure('landresume')
        before,_,_ = checked_generate(self.path,base)
        m,_,_ = checked_generate(self.path,trial)
        changed = {k for k in m.sec.keys() | before.sec.keys() if m.sec.get(k)!=before.sec.get(k)}
        self.assertEqual(changed,{'Structures','Triggers','Tags','Events','Actions'})
        sec = sections(m)
        house = sec('Russians House')
        self.assertEqual((house['NodeCount'],house['000']),('1','NAWEAP,36,49'))
        tags = {n:row[6] for kind,h,n,_,row in m.objects if kind=='Structures' and h=='Russians House'}
        for name in ('NACNST','NAHAND','NAREFN','NAYARD'):
            self.assertEqual(tags[name],'None')
        _,_,events,actions,bound,modes = trigger_tables(sec)
        loss = bound[tags['NAWEAP']]
        self.assertEqual({k for k,ops in actions.items() if any(a[0]=='32' for a in ops)},{loss})
        self.assertEqual((modes[loss],events[loss]),('0',[('13','0','405')]))
        def orders(version):
            _,_,ev,ac,_,mode = trigger_tables(sections(version))
            return {k:(mode[k],ev[k],ops) for k,ops in ac.items() if ops[0][0]=='4'}
        self.assertEqual(orders(m),orders(before))
        with patch.object(trial,'defenses',base.defenses):
            with self.assertRaisesRegex(ValueError,'reconstruction prerequisite'):
                checked_generate(self.path,trial)

    def test_landcheck_requires_the_war_factory_only_for_the_two_landing_triggers(self):
        base,trial = configure('landcut'),configure('landcheck')
        before,_,_ = checked_generate(self.path,base)
        with self.assertRaisesRegex(ValueError,'production timing'):
            verify(self.path,trial)
        m,_,_ = checked_generate(self.path,trial)
        changed = {k for k in m.sec.keys() | before.sec.keys() if m.sec.get(k)!=before.sec.get(k)}
        self.assertEqual(changed,{'Events'})
        sec = sections(m)
        landing, = [k for k in sec('TeamTypes').values() if sec(k)['Waypoint']=='Y']
        triggers,_,events,actions,_,modes = trigger_tables(sec)
        guarded = {k for k,ops in actions.items() if ops[0][:3]==('4','1',landing)}
        original = sections(before)('Events')
        self.assertEqual({k for k,v in sec('Events').items() if v!=original[k]},guarded)
        self.assertCountEqual([modes[k] for k in guarded],['0','2'])
        for key in guarded:
            self.assertEqual(triggers[key].split(',')[0],'Russians')
            delay = '360' if modes[key]=='2' else '60'
            self.assertEqual(events[key],[('13','0',delay),('32','0','14')])
            field = f'{key}=2,13,0,{delay},32,0,14'
            for bad in (f'{key}=1,13,0,{delay}',field.replace(',0,14',',0,15')):
                with self.subTest(bad=bad),patch.dict(m.sec,{'Events':m.sec['Events'].replace(field,bad)}):
                    with self.assertRaisesRegex(ValueError,'production timing'):
                        trial.validator(m,LAB)

    def test_landonce_removes_only_the_repeat_request_for_the_landing_team(self):
        base,trial = configure('landcut'),configure('landonce')
        before,_,_ = checked_generate(self.path,base)
        with self.assertRaises(ValueError):
            verify(self.path,trial)
        m,_,_ = checked_generate(self.path,trial)
        changed = {k for k in m.sec.keys() | before.sec.keys() if m.sec.get(k)!=before.sec.get(k)}
        self.assertEqual(changed,{'Triggers','Tags','Events','Actions'})
        fleet,landing = base.production.assaults
        self.assertEqual(trial.production.assaults,(fleet,replace(landing,period=None)))
        sec = sections(before)
        team, = [k for k in sec('TeamTypes').values() if sec(k)['Waypoint']=='Y']
        _,_,events,actions,bound,modes = trigger_tables(sec)
        start, = [k for k,ops in actions.items() if ops[0][:3]==('4','1',team) and modes[k]=='0']
        loop = actions[start][1][2]
        tag, = [k for k,trigger in bound.items() if trigger==loop]
        self.assertEqual(events[start],[('13','0','60')])
        for section in ('Triggers','Tags','Events'):
            expected = sec(section)
            del expected[tag if section=='Tags' else loop]
            self.assertEqual(sections(m)(section),expected)
        actions[start] = actions.pop(loop)
        self.assertEqual(trigger_tables(sections(m))[3],actions)
        with self.assertRaises(ValueError):
            verify(self.path,base)

    def test_landcut_moves_the_second_loss_and_rebuild_node_to_the_factory(self):
        before,_,_ = checked_generate(self.path,configure('yardclear'))
        trial = configure('landcut')
        m,_,_ = checked_generate(self.path,trial)
        changed = {k for k in m.sec.keys() | before.sec.keys() if m.sec.get(k)!=before.sec.get(k)}
        self.assertEqual(changed,{'Russians House','Structures','Triggers','Tags'})
        for section in ('Triggers','Tags'):
            self.assertEqual(m.sec[section],before.sec[section].replace('Initial NAYARD loss','Initial NAWEAP loss'))
        sec = sections(m)
        house = sec('Russians House')
        self.assertEqual((house['NodeCount'],house['000']),('1','NAWEAP,36,49'))
        tags = {n:row[6] for kind,h,n,_,row in m.objects if kind=='Structures' and h=='Russians House'}
        self.assertEqual(tags['NAYARD'],'None')
        _,_,events,actions,bound,modes = trigger_tables(sec)
        for site,delay in (('NACNST','360'),('NAWEAP','405')):
            key = bound[tags[site]]
            self.assertEqual((modes[key],events[key]),('0',[('13','0',delay)]))
            self.assertEqual(actions[key],[('32','0','0','0','0','0','0','A')])
        original = self.path.read_bytes()
        self.path.write_bytes(original.replace(b'000=NAWEAP,36,49',b'000=NAYARD,66,25'))
        with self.assertRaisesRegex(ValueError,'rebuild plan'):
            verify(self.path,trial)

    def test_yardclear_only_removes_the_guard_from_yardcut(self):
        guarded,clear = configure('yardcut'),configure('yardclear')
        before,_,_ = checked_generate(self.path,guarded)
        with self.assertRaisesRegex(ValueError,'destroyer guard'):
            verify(self.path,clear)
        m,_,_ = checked_generate(self.path,clear)
        changed = {k for k in m.sec.keys() | before.sec.keys() if m.sec.get(k)!=before.sec.get(k)}
        self.assertEqual(changed,{'Units'})
        units = sections(before)('Units')
        key, = [k for k,v in units.items() if v.startswith('Alliance House,DEST,256,80,41,32,Guard,')]
        del units[key]
        self.assertEqual(sections(m)('Units'),units)
        with self.assertRaisesRegex(ValueError,'destroyer guard'):
            verify(self.path,guarded)

    def test_yardcut_keeps_shipyard_rebuild_node_and_orders_after_conyard_loss(self):
        base,trial = configure('yardrebuild'),configure('yardcut')
        before,_,_ = checked_generate(self.path,base)
        m,paths,times = checked_generate(self.path,trial)
        self.assertFalse(paths or times)
        changed = {k for k in m.sec.keys() | before.sec.keys() if m.sec.get(k)!=before.sec.get(k)}
        self.assertEqual(changed,{'Structures','Triggers','Tags','Events','Actions'})
        sec = sections(m)
        self.assertEqual(sec('Russians House')['000'],'NAYARD,66,25')
        tags = {n:row[6] for kind,h,n,_,row in m.objects if kind=='Structures' and h=='Russians House'}
        _,_,events,actions,bound,modes = trigger_tables(sec)
        losses = {k for k,ops in actions.items() if any(a[0]=='32' for a in ops)}
        self.assertEqual(losses,{bound[tags['NACNST']],bound[tags['NAYARD']]})
        for site,delay in (('NACNST','360'),('NAYARD','405')):
            key = bound[tags[site]]
            self.assertEqual((modes[key],events[key]),('0',[('13','0',delay)]))
            self.assertEqual(actions[key],[('32','0','0','0','0','0','0','A')])
        def production_orders(version):
            _,_,ev,ops,_,mode = trigger_tables(sections(version))
            return {k:(mode[k],ev[k],op) for k,op in ops.items() if op[0][0]=='4'}
        orders = production_orders(m)
        self.assertEqual(sum(mode=='2' for mode,_,_ in orders.values()),2)
        self.assertEqual(orders,production_orders(before))
        with self.assertRaises(ValueError):
            verify(self.path,base)
        original = self.path.read_bytes()
        timer = f"{bound[tags['NACNST']]}=1,13,0,360".encode()
        self.path.write_bytes(original.replace(timer,timer.replace(b'360',b'420')))
        with self.assertRaisesRegex(ValueError,'trigger payload'):
            verify(self.path,trial)

    def test_yardrebuild_only_destroys_the_initial_shipyard_and_keeps_both_loops(self):
        base,trial = configure('isleraid'),configure('yardrebuild')
        before,_,_ = checked_generate(self.path,base)
        m,paths,times = checked_generate(self.path,trial)
        self.assertFalse(paths or times)
        changed = {k for k in m.sec.keys() | before.sec.keys() if m.sec.get(k)!=before.sec.get(k)}
        self.assertEqual(changed,{'Russians House','Structures','Triggers','Tags','Events','Actions'})
        sec = sections(m)
        house = sec('Russians House')
        self.assertEqual((house['NodeCount'],house['000']),('1','NAYARD,66,25'))
        (pos,tag), = [(p,row[6]) for _,h,n,p,row in m.objects if h=='Russians House' and n=='NAYARD']
        self.assertEqual(pos,(66,25))
        self.assertEqual(m.sec['Structures'].replace(tag,'None'),before.sec['Structures'])
        _,_,events,actions,bound,modes = trigger_tables(sec)
        loss = bound[tag]
        self.assertEqual((modes[loss],events[loss]),('0',[('13','0','405')]))
        self.assertEqual(actions[loss],[('32','0','0','0','0','0','0','A')])
        for section in ('Triggers','Tags','Events','Actions'):
            rows = sec(section)
            del rows[tag if section=='Tags' else loss]
            self.assertEqual(rows,sections(before)(section))
        original = self.path.read_bytes()
        for old,new,error in ((b'000=NAYARD,66,25',b'000=NAYARD,67,25','rebuild plan'),
                              (b'=1,13,0,405',b'=1,13,0,420','trigger payload')):
            with self.subTest(old=old):
                self.assertEqual(original.count(old),1)
                self.path.write_bytes(original.replace(old,new))
                with self.assertRaisesRegex(ValueError,error):
                    verify(self.path,trial)

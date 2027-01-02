"""通用试验场 · 桥头常备队、战损补位与招募优先级"""

from dataclasses import replace
from unittest.mock import patch

from ra2map.terrain import box
from missions.checks import flood, inspect_layout, sections, trigger_tables
from missions.pipeline import checked_generate, verify
from missions.registry import LAB
from missions.trials import configure

from tests.trial_support import TrialTestCase


class BridgeGarrisonTrialTest(TrialTestCase):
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
        self.assertIn(m.wp[25],flood(moves-trial.deck.keys(),(41,50)))
        self.assertIn(m.wp[19],flood(moves-set(box(43,64,3,3)),(41,50)))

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
        self.assertIn(m.wp[25],flood((moves | {m.wp[25]})-trial.deck.keys(),(41,50)))
        self.assertIn(m.wp[19],flood(moves-set(box(43,64,3,3)),(41,50)))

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

    def test_bridgelock_only_withdraws_permission_to_recruit_from_the_five_tank_team(self):
        baseline,_,_ = checked_generate(self.path,configure('bridgepriority'))
        sec = sections(baseline)
        attack, = [key for key in sec('TeamTypes').values()
                   if sec(key)['AreTeamMembersRecruitable']=='yes']
        self.assertEqual(sec(attack)['Name'],'Rhino assault')
        before = self.path.read_bytes().replace(b'| bridgepriority |',b'| bridgelock |',1)
        trial = configure('bridgelock')
        m,_,_ = checked_generate(self.path,trial)
        self.assertEqual(self.path.read_bytes(),before.replace(b'AreTeamMembersRecruitable=yes',
                                                              b'AreTeamMembersRecruitable=no',1))
        with patch.dict(m.sec,{attack:baseline.sec[attack]}):
            with self.assertRaisesRegex(ValueError,'factory recruitment'):
                trial.validator(m,LAB)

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

"""通用试验场 · 桥头拦截与联防"""

from unittest.mock import patch

from ra2map.maplib import cell
from missions.analysis.joint import Contacts, FirstCrossing
from missions.attack_audit import read_orders, requested_units
from missions.checks import flood, inspect_layout, sections, trigger_tables
from missions.pipeline import checked_generate, verify
from missions.registry import LAB
from missions.trials import configure
from tests.trial_support import TrialTestCase


class BridgeTrialTest(TrialTestCase):
    def test_flankrally_separates_first_contact_from_assembly(self):
        cls = configure('flankrally')
        m,_,_ = checked_generate(self.path,cls)
        orders = {o.name:o for o in read_orders(m,cls,None,breaches={1:31})}
        self.assertEqual({n:o.first for n,o in orders.items()},
                         {'Intercept 1':31,'Perimeter patrol 1':211,'Counter raid 1':31})
        raid = orders['Counter raid 1']
        self.assertEqual((raid.script,raid.force,raid.restricted),
                         (('3,30','0,7','0,9','0,1'),('2,V3','2,HTNK'),False))
        self.assertEqual(m.wp[30],(50,67))
        self.assertNotIn(30,cls.perimeter_patrols[1].route)
        self.assertEqual([r[6] for k,h,n,p,r in m.objects if n=='HTNK'],['Guard'])
        for override in (dict(flank_assembly={}),dict(trial_end=100),
                         dict(armor_on_guard=()),dict(armor_recruitment={})):
            with self.assertRaises(ValueError):
                checked_generate(self.path,type('BadRally',(cls,),override))

        first = FirstCrossing(m,cls)
        first.observe(5,[('HTNK',1,(44,65),400,False,False,None),
                         ('MTNK',2,(57,78),300,True,False,None)],opening=True)
        first.observe(230,[('MTNK',3,m.wp[20],300,True,True,None)])
        first.observe(490,[('MTNK',3,m.wp[30],210,True,False,'HTNK#1'),
                           ('HTNK',4,(44,65),400,False,True,'MTNK#3')])
        self.assertEqual((first.guard,first.scout),(1,3))
        self.assertEqual(first.hits,{'灰熊':(490,m.wp[30],210)})
        self.assertNotIn('驻军选敌',first.first)
        self.assertNotIn('灰熊抵北岸',first.first)
        first.observe(520,[('MTNK',3,m.wp[1],210,True,False,None)])
        self.assertEqual(first.first['灰熊抵北岸'],520)

    def test_escort_observation_needs_living_members_of_the_same_team(self):
        contacts = Contacts()
        mark = (50.5,67.5)
        crew = [('V3',1,mark,150,None),('V3',2,mark,150,None),
                ('HTNK',3,mark,400,None),('HTNK',4,mark,400,None)]
        def sample(frame,members):
            contacts.observe(frame,[(('Counter raid 1',3),'0',members)],mark)
        sample(10,crew[:-1]+[('HTNK',4,mark,0,None)])
        self.assertIsNone(contacts.assembled)
        sample(20,crew)
        sample(30,crew[:3]+[('HTNK',4,(60,67.5),350,None)])
        sample(40,crew[2:])
        self.assertEqual(contacts.assembled,20)
        self.assertEqual(contacts.escort[4]['超过8格'],1)
        self.assertEqual(contacts.escort[4]['未见同队V3'],1)
        self.assertEqual(contacts.cover[4],(30,9.5))

    def test_flankrelief_stages_once_then_loops_with_a_separate_raid(self):
        cls = configure('flankrelief')
        m,_,_ = checked_generate(self.path,cls)
        sec = sections(m)
        orders = {o.name:o for o in read_orders(m,cls,None,breaches={1:47})}
        first,late,raid = (orders[name+' 1'] for name in ('Intercept','Perimeter patrol','Counter raid'))
        self.assertEqual((first.first,late.first,raid.first),(47,227,47))
        self.assertEqual(first.script,('3,24','5,130','3,25','5,2','3,26','5,2','6,3'))
        self.assertEqual(raid.script,('0,7','0,9','0,1'))
        self.assertEqual(raid.force,('2,V3','2,HTNK'))
        self.assertNotEqual(first.owner,raid.owner)
        self.assertFalse(any(o.period for o in (first,late,raid)))
        for order,step,wrong in ((first,'6,3','6,1'),(raid,'0,7','0,9')):
            code, = [sec(t)['Script'] for t in sec('TeamTypes').values() if sec(t)['Name']==order.name]
            with patch.dict(m.sec,{code:m.sec[code].replace(step,wrong)}):
                with self.assertRaisesRegex(ValueError,'force or script mismatch'):
                    cls.validator(m,LAB)

    def test_flankrelay_switches_an_active_raid_to_repeated_counterattacks(self):
        cls = configure('flankrelay')
        m,_,_ = checked_generate(self.path,cls)
        baseline,_,_ = checked_generate(self.path,configure('split5guard'))
        for key in ('Units','Structures','Infantry','Waypoints','OverlayPack','OverlayDataPack'):
            self.assertEqual(m.sec[key],baseline.sec[key])
        sec = sections(m)
        tr,_,events,actions,bound,modes = trigger_tables(sec)
        names = {row.split(',')[2]:k for k,row in tr.items()}
        alarm, = {bound[tag] for tag in sec('CellTags').values()}
        breach = actions[alarm][-1][2]
        window = actions[names['Open raid window 60']][0][2]
        self.assertEqual(sec('VariableNames')[breach],'Breach1,0')
        self.assertEqual(sec('VariableNames')[window],'RaidWindow60,0')
        drop, = [k for k,ops in actions.items() if any(a[0]=='80' for a in ops)]
        self.assertEqual(events[drop],[('13','0','660')])
        start,loop = names['Orange miners raid'],names['Orange miners raid repeat']
        now,follow = names['Counter raid 1'],names['Counter raid 1 follow']
        self.assertEqual(events[start],[('13','0','420'),('37','0',breach)])
        self.assertEqual(actions[start][1][:3],('53','2',loop))
        self.assertEqual(events[loop],[('13','0','360'),('37','0',breach)])
        self.assertEqual(events[now],[('36','0',breach)])
        self.assertEqual(events[follow],[('13','0','360'),('36','0',window),('36','0',breach)])
        self.assertEqual((modes[start],modes[loop],modes[now],modes[follow]),('0','2','0','2'))
        self.assertEqual(actions[loop],actions[start][:1])
        self.assertEqual(actions[follow],actions[now])
        for k,count,target in ((start,3,3),(now,4,9)):
            team = sec(actions[k][0][2])
            self.assertEqual((team['House'],team['Max'],team['OnlyTargetHouseEnemy']),('Arabs','1','no'))
            self.assertEqual(sec(team['TaskForce'])['0'],f'{count},HTNK')
            self.assertEqual(sec(team['Script'])['0'],f'0,{target}')
        # Disallow a repeat without a breach or a regular raid after the switch.
        for k,condition in ((loop,'37'),(follow,'36')):
            old = k+'='+sec('Events')[k]
            new = old.replace(f',{condition},0,{breach}',f',{condition},0,{window}')
            self.assertNotEqual(old,new)
            with patch.dict(m.sec,{'Events':m.sec['Events'].replace(old,new)}),self.assertRaises(ValueError):
                cls.validator(m,LAB)

    def test_flankearly_only_advances_the_crossing_and_skips_the_first_raid(self):
        late = configure('flankrelay')
        m,_,_ = checked_generate(self.path,late)
        _,_,_,actions,_,_ = trigger_tables(sections(m))
        drop, = [k for k,ops in actions.items() if any(a[0]=='80' for a in ops)]
        expected = self.path.read_bytes().splitlines()[1:]
        expected[expected.index(f'{drop}=1,13,0,660'.encode())] = f'{drop}=1,13,0,15'.encode()
        early = configure('flankearly')
        m,_,_ = checked_generate(self.path,early)
        self.assertEqual(self.path.read_bytes().splitlines()[1:],expected)
        with self.assertRaises(ValueError):
            verify(self.path,late)
        orders = {o.name:o for o in read_orders(m,early,breaches={1:30})}
        self.assertEqual(orders['Counter raid 1'].first,30)
        self.assertEqual(requested_units([orders['Orange miners raid']],780),(0,{}))
        follow = orders['Counter raid 1 follow']
        self.assertEqual((follow.first,follow.period),(420,360))
        self.assertEqual(requested_units([follow],780),(2,{'HTNK':8}))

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
            self.assertTrue({(41,50),(47,56),m.wp[1],m.wp[23]}<=flood(route,m.wp[19]))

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

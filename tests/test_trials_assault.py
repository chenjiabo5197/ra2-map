"""通用试验场 · 地面进攻与 V3"""

from dataclasses import replace
from unittest.mock import patch

from ra2map.terrain import box
from missions.attack_branches import verify_branches
from missions.checks import inspect_layout, sections, trigger_tables
from missions.experiments.assault import BRANCH_ROUNDS
from missions.levels.rich_start import RichStart
from missions.pipeline import checked_generate, verify
from missions.registry import LAB
from missions.trials import configure
from tests.trial_support import TrialTestCase


class AssaultTrialTest(TrialTestCase):
    def test_gather_before_attack_is_a_script_step_not_an_extra_trigger(self):
        trial = configure('v3gather')
        order, = trial.production.assaults
        with self.assertRaisesRegex(ValueError,'subsequent attack'):
            replace(order,target=None)
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        key, = sec('TeamTypes').values()
        team = sec(key)
        self.assertEqual((team['OnlyTargetHouseEnemy'],team['Priority'],team['Max']),('no','6','1'))
        force = sec(team['TaskForce'])
        self.assertEqual([v for i,v in force.items() if i.isdigit()],['2,V3','2,HTNK'])
        script = team['Script']
        self.assertEqual([v for i,v in sec(script).items() if i.isdigit()],['53,0','0,7','0,1'])
        _,_,_,actions,_,_ = trigger_tables(sec)
        self.assertEqual([a[0] for ops in actions.values() for a in ops if a[0] in ('4','7','53','80')],['4'])
        with patch.dict(m.sec,{script:m.sec[script].replace('0=53,0','0=54,0')}):
            with self.assertRaisesRegex(ValueError,'bad production attack target'):
                trial.validator(m,LAB)

    def test_branch2siege_keeps_both_branches_and_adds_one_regular_orange_loop(self):
        self.check_orange_loop('branch2split','branch2siege','Orange siege',105,6,'no',['2,V3'])

    def test_branch2escort_adds_only_the_west_escort_loop_at_the_original_offset(self):
        self.check_orange_loop('branch2hold','branch2escort','Orange escort',480,5,'yes',['3,HTNK','1,HTK'])
        west = {o.name:o for o in RichStart.production.assaults}
        siege,escort = configure('branch2escort').production.assaults[-2:]
        offset = west['West escort'].first - west['West siege'].first
        self.assertEqual(escort,replace(west['West escort'],name='Orange escort',
                                       lane=siege.lane,first=siege.first+offset))

    def check_orange_loop(self,original,combined,name,first,priority,restricted,force):
        base,_,_ = checked_generate(self.path,configure(original))
        m,_,_ = checked_generate(self.path,configure(combined))
        self.assertEqual(verify_branches(m,BRANCH_ROUNDS),75)
        old,sec = sections(base),sections(m)
        tables = {'TeamTypes','TaskForces','ScriptTypes','Triggers','Actions','Events','Tags'}
        for key in tables:
            self.assertLessEqual(old(key).items(),sec(key).items(),key)
        for key in base.sec.keys()-tables:
            self.assertEqual(m.sec[key],base.sec[key],key)
        new, = set(sec('TeamTypes').values())-set(old('TeamTypes').values())
        team = sec(new)
        self.assertEqual(m.sec.keys()-base.sec.keys(),{new,team['Script'],team['TaskForce']})
        self.assertEqual((team['House'],team['Waypoint'],team['Max'],team['Priority']),('Arabs','X','1',str(priority)))
        self.assertEqual((team['OnlyTargetHouseEnemy'],team['AreTeamMembersRecruitable']),(restricted,'no'))
        self.assertEqual([v for i,v in sec(team['TaskForce']).items() if i.isdigit()],force)
        script = sec(team['Script'])
        self.assertEqual([v for i,v in script.items() if i.isdigit()],['0,7','0,1'])
        tr,_,events,actions,_,modes = trigger_tables(sec)
        names = {row.split(',')[2]:k for k,row in tr.items()}
        start,loop = names[name],names[name+' repeat']
        self.assertEqual(set(tr)-old('Triggers').keys(),{start,loop})
        self.assertEqual((events[start],events[loop]),([('13','0',str(first))],[('13','0','720')]))
        self.assertEqual((modes[start],modes[loop]),('0','2'))
        self.assertEqual(actions[start][1][:3],('53','2',loop))
        self.assertEqual(actions[start][:1],actions[loop])
        self.assertEqual(actions[loop],[('4','1',new,'0','0','0','0','X')])

    def test_branch2split_only_hands_timeout_v3_orders_to_orange(self):
        base,_,_ = checked_generate(self.path,configure('branch2open'))
        trial = configure('branch2split')
        m,_,_ = checked_generate(self.path,trial)
        self.assertEqual(verify_branches(m,BRANCH_ROUNDS),75)
        self.assertEqual((m.tiles,m.overlay,m.wp),(base.tiles,base.overlay,base.wp))
        self.assertEqual([o for o in m.objects if o[1]=='Alliance House'],
                         [o for o in base.objects if o[1]=='Alliance House'])
        old,sec = sections(base),sections(m)
        self.assertEqual(old('VariableNames'),sec('VariableNames'))
        tr,_,events,actions,_,_ = trigger_tables(sec)
        prev,_,tests,requests,_,_ = trigger_tables(old)
        fallbacks = {b.fallback for b in BRANCH_ROUNDS}
        teams = list(sec('TeamTypes').values())
        self.assertEqual(len(teams),7)
        for key in teams:
            data = old(key)
            name = data['Name']
            trigger, = [k for k,row in prev.items() if row.split(',')[2]==name]
            self.assertEqual(events[trigger],tests[trigger])
            self.assertEqual(sec(data['Script']),old(data['Script']))
            self.assertEqual(sec(data['TaskForce']),old(data['TaskForce']))
            if name in fallbacks:
                self.assertEqual(sec(key),dict(data,House='Arabs',Waypoint='X'))
                self.assertEqual(tr[trigger].split(',')[0],'Arabs')
                self.assertEqual(actions[trigger],[('4','1',key,'0','0','0','0','X')])
            else:
                self.assertEqual(sec(key),data)
                self.assertEqual((tr[trigger],actions[trigger]),(prev[trigger],requests[trigger]))
        self.assertEqual(sum(sec(k)['House']=='Arabs' for k in teams),2)
        for owner in ('Russians House','Arabs House'):
            sites = [n for _,h,n,_,_ in m.objects if h==owner]
            self.assertEqual((sites.count('NAWEAP'),sites.count('NARADR')),(1,1))
        orange = next(k for k in teams if sec(k)['House']=='Arabs')
        with patch.dict(m.sec,{orange:m.sec[orange].replace('House=Arabs','House=Russians')}),self.assertRaises(ValueError):
            trial.validator(m,LAB)

    def test_branch2open_only_relaxes_the_first_tesla_scout(self):
        original,trial = configure('branch2'),configure('branch2open')
        m,_,_ = checked_generate(self.path,original)
        sec = sections(m)
        first, = [key for key in sec('TeamTypes').values() if sec(key)['Name']==BRANCH_ROUNDS[0].scout]
        self.assertEqual(sec(first)['OnlyTargetHouseEnemy'],'yes')
        before = self.path.read_bytes().splitlines(keepends=True)[1:]
        i = before.index(f'[{first}]\n'.encode())
        index = before.index(b'OnlyTargetHouseEnemy=yes\n',i)
        before[index] = b'OnlyTargetHouseEnemy=no\n'
        with self.assertRaisesRegex(ValueError,'OnlyTargetHouseEnemy'):
            verify(self.path,trial)
        after,_,_ = checked_generate(self.path,trial)
        self.assertEqual(before,self.path.read_bytes().splitlines(keepends=True)[1:])
        self.assertEqual(verify_branches(after,BRANCH_ROUNDS),75)
        with self.assertRaisesRegex(ValueError,'OnlyTargetHouseEnemy'):
            verify(self.path,original)

    def test_branch2_uses_two_clocks_on_the_same_route_and_a_late_control(self):
        trial = configure('branch2')
        m,paths,_ = checked_generate(self.path,trial)
        self.assertFalse(paths)
        self.assertEqual(verify_branches(m,BRANCH_ROUNDS),75)
        sec = sections(m)
        triggers,_,events,actions,_,modes = trigger_tables(sec)
        by_name = {row.split(',')[2]:k for k,row in triggers.items()}
        self.assertFalse(any(a[0] in ('7','80') for ops in actions.values() for a in ops))

        def check_order(name,delay,unit):
            k = by_name[name]
            self.assertEqual((events[k][0],modes[k]),(('13','0',str(delay)),'0'))
            team = sec(actions[k][0][2])
            self.assertEqual((team['House'],sec(team['TaskForce'])['0']),('Russians',unit))
            return sec(team['Script'])

        for i,(branch,timeout) in enumerate(zip(BRANCH_ROUNDS,(2,160),strict=True)):
            script = check_order(branch.scout,60+720*i,'4,TTNK')
            self.assertEqual(script['1'],'3,1')
            self.assertEqual(events[by_name[branch.scout+' timeout']][0],('13','0',str(timeout)))
            check_order(branch.advance,360,'4,APOC')
            check_order(branch.fallback,360,'2,V3')
            self.assertEqual(branch.deadline,1139+720*i)
        check_order('Late Rhino',1050,'1,HTNK')
        late = by_name['Late Rhino']
        self.assertEqual(events[late][1:],events[by_name[BRANCH_ROUNDS[0].fallback]][1:])
        # A first-round timeout must never get the second round's longer window.
        close = [actions[by_name[f'Close follow-ups {b.deadline}']][0][2] for b in BRANCH_ROUNDS]
        changed = m.sec['Events'].replace(late+'='+sec('Events')[late],
                                          late+'='+sec('Events')[late].replace('37,0,'+close[0],'37,0,'+close[1]))
        with patch.dict(m.sec,{'Events':changed}),self.assertRaisesRegex(ValueError,'timing'):
            trial.validator(m,LAB)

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
        # The fifth factory column is occupied. The next cell is the exit.
        with patch.dict(m.terrain,{(40,50):'TREE06'}):
            with self.assertRaisesRegex(ValueError,'overlap at NAWEAP'):
                trial.validator(m,LAB)
        with patch.dict(m.terrain,{(41,50):'TREE06'}):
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
        self.check_bridge_guards('split5','split5guard')

    def test_branch2guard_keeps_all_eight_orders_and_changes_only_the_bridge_guards(self):
        m = self.check_bridge_guards('branch2siege','branch2guard')
        self.assertEqual(len(sections(m)('TeamTypes')),8)
        self.assertEqual(verify_branches(m,BRANCH_ROUNDS),75)

    def test_branch2hold_changes_only_the_allied_construction_yard_strength(self):
        base,trial = configure('branch2guard'),configure('branch2hold')
        before,_,_ = checked_generate(self.path,base)
        self.assertNotIn('GACNST',before.sec)
        with self.assertRaisesRegex(ValueError,'construction yard'):
            verify(self.path,trial)
        m,_,_ = checked_generate(self.path,trial)
        changed = {k for k in m.sec.keys() | before.sec.keys() if m.sec.get(k)!=before.sec.get(k)}
        self.assertEqual(changed,{'GACNST'})
        self.assertEqual(sections(m)('GACNST'),{'Strength':'30000'})
        self.assertEqual(verify_branches(m,BRANCH_ROUNDS),75)
        with self.assertRaisesRegex(ValueError,'construction yard'):
            verify(self.path,base)
        for key,value in (('GACNST','Strength=1000'),('GACNST','Strength=30000\nArmor=wood'),
                          ('NACNST','Strength=30000'),('GAYARD','Strength=30000')):
            with self.subTest(key=key,value=value),patch.dict(m.sec,{key:value}):
                with self.assertRaisesRegex(ValueError,'override'):
                    trial.validator(m,LAB)

    def check_bridge_guards(self,original,reinforced):
        baseline = configure(original)
        guarded = configure(reinforced)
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
        return m

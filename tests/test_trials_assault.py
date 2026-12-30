"""通用试验场 · 地面进攻与 V3"""

from unittest.mock import patch

from ra2map.terrain import box
from missions.checks import inspect_layout, sections, trigger_tables
from missions.pipeline import checked_generate, verify
from missions.registry import LAB
from missions.trials import configure
from tests.trial_support import TrialTestCase


class AssaultTrialTest(TrialTestCase):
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

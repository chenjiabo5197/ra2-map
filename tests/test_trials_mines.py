"""通用试验场 · 护矿与反扑"""

from unittest.mock import patch

from missions.checks import sections, trigger_tables
from missions.pipeline import checked_generate, verify
from missions.registry import LAB
from missions.trials import configure
from tests.trial_support import TrialTestCase


class MinesTrialTest(TrialTestCase):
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

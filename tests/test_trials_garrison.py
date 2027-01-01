"""通用试验场 · 驻防与补位"""

from dataclasses import replace
from unittest.mock import patch

from ra2map.maplib import cell
from ra2map.terrain import box
from missions.checks import flood, inspect_layout, sections, trigger_tables
from missions.pipeline import checked_generate, verify
from missions.registry import LAB
from missions.trials import configure
from tests.trial_support import TrialTestCase


class GarrisonTrialTest(TrialTestCase):
    def test_guardlimit_repeats_the_route_and_attack_but_not_the_patrol_request(self):
        from missions.simulation.orders import read_orders, times
        cls = configure('guardlimit')
        m,_,_ = checked_generate(self.path,cls)
        orders = list(read_orders(m,cls,breaches={1:100}))
        posts = [o for o in orders if o.name.startswith('Post ')]
        self.assertEqual([(o.first,o.period,o.script[0]) for o in posts],
                         [(15,None,'3,28'),(90,None,'3,29'),(165,None,'3,30')])
        self.assertTrue(all(o.force==('4,E2','2,FLAKT') for o in posts))
        patrol, = [o for o in orders if o.name=='Perimeter patrol 1']
        self.assertEqual(list(times(patrol,10000)),[190])
        self.assertEqual(patrol.script,('3,31','5,2','3,32','5,2','3,33','5,2','6,1'))
        attacks = [o for o in orders if o.role=='进攻']
        self.assertEqual([(o.force,o.period) for o in attacks],[(('6,HTNK',),240)])
        sec = sections(m)
        tags = [k for k,v in sec('Tags').items() if 'Perimeter patrol 1 ' in v]
        self.assertEqual(len(tags),1)
        m.sec['Tags'] = m.sec['Tags'].replace(tags[0]+'=0,',tags[0]+'=2,')
        with self.assertRaises(ValueError):
            cls.validator(m,LAB)

    def test_guardlate_changes_only_the_last_ten_allied_arrival_times(self):
        baseline,_,_ = checked_generate(self.path,configure('guardthree'))
        control = self.path.read_bytes().replace(b'| guardthree |',b'| guardlate |',1)
        _,_,events,actions,_,_ = trigger_tables(sections(baseline))
        expected = control
        changed = []
        for key,ops in actions.items():
            # The Soviet production loop also uses 240. Only move the Allied arrivals.
            if ops[0][0]!='80' or int(events[key][0][2])<240:
                continue
            old = events[key][0][2]
            changed.append(old)
            new = {'240':'335','252':'347'}[old]
            expected = expected.replace(f'{key}=1,13,0,{old}'.encode(),f'{key}=1,13,0,{new}'.encode(),1)
        self.assertCountEqual(changed,['240']*2+['252']*8)
        trial = configure('guardlate')
        checked_generate(self.path,trial)
        self.assertEqual(self.path.read_bytes(),expected)
        self.path.write_bytes(control)
        with self.assertRaises(ValueError):
            verify(self.path,trial)

    def test_guardthree_repeats_each_raid_without_extra_soviet_orders(self):
        baseline,_,_ = checked_generate(self.path,configure('guardopen'))
        trial = configure('guardthree')
        m,_,_ = checked_generate(self.path,trial)
        self.assertEqual((m.objects,m.wp),(baseline.objects,baseline.wp))
        self.assertEqual(m.sec['CellTags'],baseline.sec['CellTags'])

        def soviet_teams(field):
            sec = sections(field)
            teams = {}
            for key in sec('TeamTypes').values():
                team = sec(key)
                if team['House']=='Russians':
                    # The extra raids move the team IDs, but not the orders they describe.
                    teams[team['Name']] = {k:sec(v) if k in ('TaskForce','Script') else v
                                           for k,v in team.items()}
            return teams

        self.assertEqual(soviet_teams(m),soviet_teams(baseline))
        sec = sections(m)
        _,_,events,actions,_,modes = trigger_tables(sec)
        self.assertEqual(sum(ops[0][0]=='4' for ops in actions.values()),6)
        arrivals,announcements = [],[]
        for key,ops in actions.items():
            if ops[0][0]!='80':
                continue
            timer,letter = int(events[key][0][2]),ops[0][7]
            team = sec(ops[0][2])
            self.assertEqual((modes[key],team['House'],team['OnlyTargetHouseEnemy']),('0','Alliance','no'))
            self.assertEqual(sec(team['TaskForce'])['0'],'1,SREF' if letter in 'LNOP' else '1,MTNK')
            steps = [v for k,v in sec(team['Script']).items() if k.isdigit()]
            self.assertEqual(steps,['3,3','3,26','3,3','0,3'] if letter in 'UV' else ['3,27','0,3'])
            arrivals.append((timer,letter))
            announcements.extend(timer for op in ops if op[0]=='21')
        self.assertCountEqual(arrivals,[(t if wp in 'UV' else t+12,wp)
                                        for t in (60,150,240) for wp in 'UVWXAKLNOP'])
        self.assertCountEqual(announcements,[60,72,150,162,240,252])
        raw = self.path.read_bytes()
        self.path.write_bytes(raw.replace(b'=1,13,0,252',b'=1,13,0,162',1))
        with self.assertRaises(ValueError):
            verify(self.path,trial)

    def test_guardopen_only_relaxes_intercept_target_selection(self):
        checked_generate(self.path,configure('guarddeep'))
        control = self.path.read_bytes().replace(b'| guarddeep |',b'| guardopen |',1)
        before,section = control.split(b'[03030014]',1)
        trial = configure('guardopen')
        m,_,_ = checked_generate(self.path,trial)
        intercept = sections(m)('03030014')
        self.assertEqual((intercept['Name'],intercept['OnlyTargetHouseEnemy']),('Intercept 1','no'))
        self.assertEqual(self.path.read_bytes(),before+b'[03030014]'+section.replace(
            b'OnlyTargetHouseEnemy=yes',b'OnlyTargetHouseEnemy=no',1))
        self.path.write_bytes(control)
        with self.assertRaisesRegex(ValueError,'03030014'):
            verify(self.path,trial)

    def test_guarddeep_changes_only_the_turn_and_reaches_the_forward_coil(self):
        baseline,_,_ = checked_generate(self.path,configure('guardfeint'))
        original = self.path.read_bytes()
        trial = configure('guarddeep')
        m,_,_ = checked_generate(self.path,trial)
        expected = original.replace(b'| guardfeint |',b'| guarddeep |',1)
        self.assertEqual(self.path.read_bytes(),expected.replace(b'26=68051',b'26=68047',1))
        self.assertEqual(m.wp[26],(47,68))
        self.assertIn(m.wp[26],trial.deck)
        cx,cy = min(p for _,_,n,p,_ in m.objects if n=='TESLA')
        def distance_squared(point):
            x,y = point
            return (x-cx)**2+(y-cy)**2
        self.assertGreater(distance_squared(baseline.wp[26]),7**2)
        self.assertLess(distance_squared(m.wp[26]),7**2)
        self.path.write_bytes(expected)
        with self.assertRaises(ValueError):
            verify(self.path,trial)

    def test_guardfeint_separates_the_turnaround_and_the_miner_raid(self):
        baseline,_,_ = checked_generate(self.path,configure('guardcoil'))
        trial = configure('guardfeint')
        m,_,_ = checked_generate(self.path,trial)
        self.assertEqual(m.objects,baseline.objects)
        self.assertEqual(m.wp,{**baseline.wp,26:(51,68),27:(51,66)})
        sec = sections(m)
        _,_,events,actions,_,modes = trigger_tables(sec)
        raids = {ops[0][7]:(k,sec(ops[0][2])) for k,ops in actions.items() if ops[0][0]=='80'}
        self.assertEqual(set(raids),set('UVWXAKLNOP'))
        self.assertEqual(m.sec['Actions'].count('EVA_ReinforcementsHaveArrived'),2)
        for letter,(key,team) in raids.items():
            lead = letter in 'UV'
            self.assertEqual(events[key],[('13','0','60' if lead else '72')])
            self.assertEqual((team['House'],modes[key],team['OnlyTargetHouseEnemy']),('Alliance','0','no'))
            self.assertEqual(sec(team['TaskForce'])['0'],'1,SREF' if letter in 'LNOP' else '1,MTNK')
            steps = [v for k,v in sec(team['Script']).items() if k.isdigit()]
            self.assertEqual(steps,['3,3','3,26','3,3','0,3'] if lead else ['3,27','0,3'])
        for code in ('03030010','03030011','03030012','03030013','03030014'):
            self.assertEqual(m.sec[code],baseline.sec[code])
        raw = self.path.read_bytes()
        for old,new in ((b'1=3,26',b'1=3,27'),(b'0=3,27',b'0=3,26'),(b'1=0,3',b'1=0,1')):
            self.assertIn(old,raw)
            self.path.write_bytes(raw.replace(old,new,1))
            with self.assertRaises(ValueError):
                verify(self.path,trial)

    def test_guardcoil_moves_only_the_rear_coil_without_repaving_the_bridge(self):
        checked_generate(self.path,configure('guardfort'))
        baseline = self.path.read_bytes()
        trial = configure('guardcoil')
        m,_,_ = checked_generate(self.path,trial)
        expected = baseline.replace(b'| guardfort |',b'| guardcoil |',1)
        expected = expected.replace(b'TESLA,256,36,63,',b'TESLA,256,46,63,',1)
        self.assertEqual(self.path.read_bytes(),expected)
        coils = {p for _,_,n,p,_ in m.objects if n=='TESLA'}
        self.assertEqual(coils,{(46,63),(50,57)})
        cx,cy = min(coils)
        entrance = [(x,y) for x,y in trial.deck if x<=50]
        self.assertEqual(len(entrance),15)
        self.assertTrue(all((x-cx)**2+(y-cy)**2<=7**2 for x,y in entrance))
        self.path.write_bytes(baseline.replace(b'| guardfort |',b'| guardcoil |',1))
        with self.assertRaisesRegex(ValueError,'equipment|coil'):
            verify(self.path,trial)

    def test_guardfort_separates_factory_defense_attack_and_mixed_raid(self):
        control,_,_ = checked_generate(self.path,configure('guard8mine'))
        trial = configure('guardfort')
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        _,_,events,actions,bound,modes = trigger_tables(sec)
        self.assertEqual([(n,p) for _,_,n,p,_ in m.objects if n=='HTNK'],
                         [(n,p) for _,_,n,p,_ in control.objects if n=='HTNK'])
        for name,positions in [('NAWEAP',[(36,49),(42,55)]),('TESLA',[(36,63),(50,57)]),
                               ('NALASR',[(45,62)]),('NAFLAK',[(40,67)])]:
            self.assertCountEqual([p for _,h,n,p,_ in m.objects if h=='Russians House' and n==name],positions)
        raids = {k:sec(ops[0][2]) for k,ops in actions.items() if ops[0][0]=='80'}
        self.assertEqual(len(raids),10)
        self.assertEqual(m.sec['Actions'].count('EVA_ReinforcementsHaveArrived'),1)
        self.assertCountEqual([sec(t['TaskForce'])['0'] for t in raids.values()],['1,MTNK']*6+['1,SREF']*4)
        for k,team in raids.items():
            self.assertEqual((events[k],modes[k],team['House']),([('13','0','60')],'0','Alliance'))
            self.assertEqual((sec(team['Script'])['0'],team['OnlyTargetHouseEnemy']),('0,1','no'))
        requests = {k:sec(ops[0][2]) for k,ops in actions.items() if ops[0][0]=='4'}
        self.assertEqual(len(requests),6)
        self.assertTrue(all(t['House']=='Russians' for t in requests.values()))
        for delay,mode,force,priority,steps in [
                (10,'0','2,HTNK','9',['3,9','5,2','6,1']),
                (60,'0','6,HTNK','5',['0,1']),(240,'2','6,HTNK','5',['0,1'])]:
            k, = [k for k in requests if events[k]==[('13','0',str(delay))]]
            t = requests[k]
            self.assertEqual((modes[k],sec(t['TaskForce'])['0'],t['Priority']),(mode,force,priority))
            self.assertEqual([v for i,v in sec(t['Script']).items() if i.isdigit()],steps)
        alarm, = {bound[tag] for tag in sec('CellTags').values()}
        self.assertEqual(sec(requests[alarm]['TaskForce'])['0'],'4,HTNK')
        self.assertEqual(sum(events[k]==[('48','0','0')] for k in requests),2)
        layout = inspect_layout(m,sec,trial)
        free = layout.land-layout.occupied
        starts = {m.wp[wp] for _,wp,_,_ in trial.reserve_orders()}
        for p in starts:
            self.assertIn(m.wp[1],flood(free-(starts-{p}),p))
        for exit_cell in ((41,50),(47,56)):
            self.assertIn(m.wp[9],flood(free-trial.deck.keys(),exit_cell))
            self.assertIn(m.wp[19],flood(free-set(box(39,62,3,3)),exit_cell))

    def test_guardfort_rejects_wrong_tower_and_mixed_team(self):
        trial = configure('guardfort')
        m,_,_ = checked_generate(self.path,trial)
        raw = self.path.read_bytes()
        for old,new in [(b'TESLA,256,36,63',b'NALASR,256,36,63'),(b'1,SREF',b'1,MTNK'),
                        (b'6,HTNK',b'4,HTNK'),(b'2,HTNK',b'1,HTNK')]:
            self.assertIn(old,raw)
            with self.subTest(change=old):
                self.path.write_bytes(raw.replace(old,new,1))
                with self.assertRaises(ValueError):
                    verify(self.path,trial)

    def test_guard8_separates_the_raid_front_posts_and_crossing_response(self):
        trial = configure('guard8')
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        _,_,events,actions,bound,modes = trigger_tables(sec)
        self.assertEqual(sum(n=='MTNK' and row[6]=='Guard' for _,_,n,_,row in m.objects),8)
        raids = {k:ops[0] for k,ops in actions.items() if ops[0][0]=='80'}
        self.assertCountEqual([op[7] for op in raids.values()],'UVWXAKOP')
        self.assertEqual(len({op[2] for op in raids.values()}),8)
        self.assertEqual(m.sec['Actions'].count('EVA_ReinforcementsHaveArrived'),1)
        for k,op in raids.items():
            self.assertEqual((events[k],modes[k]),([('13','0','60')],'0'))
            team = sec(op[2])
            self.assertEqual((team['House'],team['OnlyTargetHouseEnemy'],sec(team['TaskForce'])['0'],
                              sec(team['Script'])['0']),('Alliance','no','1,MTNK','0,1'))

        sentries = {p:row for _,_,n,p,row in m.objects if n=='HTNK'}
        self.assertEqual({p for p,row in sentries.items() if row[6]=='Area Guard'},
                         {(39,64),(40,61),(36,63)})
        self.assertTrue(all(row[2]=='256' and row[-2:]==['0','0'] for row in sentries.values()))
        alarm, = {bound[tag] for tag in sec('CellTags').values()}
        self.assertEqual(len(sec('CellTags')),12)
        self.assertEqual(events[alarm],[('1','0','1')])
        requests = {alarm:('8','4,HTNK',['3,1','0,1'])}
        for wp in (24,25):
            row = sentries[m.wp[wp]]
            k = bound[row[7]]
            self.assertEqual((row[6],events[k]),('Guard',[('48','0','0')]))
            requests[k] = ('9','1,HTNK',[f'3,{wp}','5,2','6,1'])
        self.assertEqual(len(requests),3)
        self.assertEqual({k for k,ops in actions.items() if ops[0][0]=='4'},requests.keys())
        for k,(priority,force,steps) in requests.items():
            team = sec(actions[k][0][2])
            self.assertEqual((modes[k],team['House'],team['Priority'],sec(team['TaskForce'])['0']),
                             ('0','Russians',priority,force))
            self.assertEqual([v for i,v in sec(team['Script']).items() if i.isdigit()],steps)

        layout = inspect_layout(m,sec,trial)
        free = layout.land-layout.occupied
        alarm_cells = {cell(key) for key in sec('CellTags')}
        self.assertNotIn(m.wp[1],flood(free-alarm_cells,m.wp[3],diagonal=True))
        starts = {m.wp[wp] for _,wp,_,_ in trial.reserve_orders()}
        for start in starts:
            self.assertIn(m.wp[1],flood(free-(starts-{start}),start))
        for lost,standing in [(24,25),(25,24)]:
            x,y = m.wp[standing]
            clear = (free | {m.wp[lost]})-trial.deck.keys()-set(box(x-1,y-1,3,3))
            self.assertIn(m.wp[lost],flood(clear,(41,50)))

    def test_guard8mine_changes_only_two_area_guard_positions(self):
        control,trial = configure('guard8'),configure('guard8mine')
        checked_generate(self.path,control)
        baseline = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError,'north bank defenders'):
            verify(self.path,trial)
        m,_,_ = checked_generate(self.path,trial)
        expected = baseline.replace(b'| guard8 |',b'| guard8mine |',1)
        for old,new in [(b'39,64',b'45,52'),(b'36,63',b'47,50')]:
            pattern = b'HTNK,256,'+old+b',144,Area Guard'
            self.assertEqual(baseline.count(pattern),1)
            expected = expected.replace(pattern,pattern.replace(old,new))
        self.assertEqual(self.path.read_bytes(),expected)
        with self.assertRaisesRegex(ValueError,'north bank defenders'):
            verify(self.path,control)
        layout = inspect_layout(m,sections(m),trial)
        clear = layout.land-layout.occupied-trial.deck.keys()
        # The raiders passed along this column in guard8. Leave it open to both sides.
        self.assertTrue({(48,y) for y in range(48,61)}<=flood(clear,m.wp[1]))
        self.assertIn((48,46),flood(clear,(41,50)))

    def test_guard8_rejects_staggered_raids_weaker_intercept_and_recruitable_rear(self):
        trial = configure('guard8')
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        _,_,_,actions,bound,_ = trigger_tables(sec)
        alarm, = {bound[tag] for tag in sec('CellTags').values()}
        intercept = sec(actions[alarm][0][2])
        for key,old,new,error in [('Events','=1,13,0,60','=1,13,0,61','reserve timing'),
                                  (intercept['TaskForce'],'4,HTNK','3,HTNK','force or script mismatch')]:
            self.assertIn(old,m.sec[key])
            with self.subTest(change=new), patch.dict(m.sec,{key:m.sec[key].replace(old,new,1)}):
                with self.assertRaisesRegex(ValueError,error):
                    trial.validator(m,LAB)
        m.objects = [(k,h,n,p,[*row[:-2],'1','0'] if n=='HTNK' and row[6]=='Area Guard' else row)
                     for k,h,n,p,row in m.objects]
        with self.assertRaisesRegex(ValueError,'north bank defenders'):
            trial.validator(m,LAB)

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

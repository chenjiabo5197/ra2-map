"""通用试验场 · 阵地防守与机动"""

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

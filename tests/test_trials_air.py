"""通用试验场 · 黑鹰航线与防空"""

from math import dist

from missions.checks import sections, trigger_tables
from missions.pipeline import checked_generate, verify
from missions.trials import configure

from tests.trial_support import TrialTestCase


class AirTrialTest(TrialTestCase):
    def test_airguard_sends_one_black_eagle_through_the_flak_screen(self):
        trial = configure('airguard')
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        _,_,events,actions,_,modes = trigger_tables(sec)
        key, = [k for k,ops in actions.items() if ops[0][0]=='80']
        team, = sec('TeamTypes').values()
        self.assertEqual((events[key],modes[key]),([('13','0','60')],'0'))
        self.assertEqual(actions[key][0],('80','1',team,'0','0','0','0','U'))
        data = sec(team)
        self.assertEqual((data['House'],data['Full'],data['OnlyTargetHouseEnemy']),('Alliance','yes','no'))
        self.assertEqual(sec(data['TaskForce'])['0'],'1,BEAG')
        self.assertEqual([v for k,v in sec(data['Script']).items() if k.isdigit()],['1,7','3,20'])
        guns = [p for _,_,n,p,_ in m.objects if n=='NAFLAK']
        self.assertEqual(len(guns),5)
        # Geometry only. At a nominal range of 12 all five cover this section of a direct approach.
        start,end = m.wp[20],m.wp[7]
        for remaining in (18,6):
            point = tuple(y+(x-y)*remaining/dist(start,end) for x,y in zip(start,end))
            self.assertTrue(all(dist(p,point)<=12 for p in guns))
        raw = self.path.read_bytes()
        for old,new in ((b'1,BEAG',b'2,BEAG'),(b'0=1,7',b'0=1,6'),(b'1=3,20',b'1=3,19'),
                        (b'Full=yes',b'Full=no'),(b'OnlyTargetHouseEnemy=no',b'OnlyTargetHouseEnemy=yes')):
            self.assertIn(old,raw)
            self.path.write_bytes(raw.replace(old,new,1))
            with self.assertRaises(ValueError):
                verify(self.path,trial)
        for attrs in ({'reserve_target':9},{'reserve_strike':100}):
            with self.assertRaisesRegex(ValueError,'reserve strike'):
                type('BadStrike',(trial,),attrs)()

    def check_flak_subset(self,case,positions):
        original,_,_ = checked_generate(self.path,configure('airguard'))
        trial = configure(case)
        m,_,_ = checked_generate(self.path,trial)
        raw = self.path.read_bytes()
        self.assertEqual([p for _,_,n,p,_ in m.objects if n=='NAFLAK'],positions)
        # Deleting guns also renumbers the remaining structures.
        def other_sections(board):
            return {k:v for k,v in board.sec.items() if k!='Structures'}
        self.assertEqual(other_sections(original),other_sections(m))
        kept = {f',NAFLAK,256,{x},{y},' for x,y in positions}
        self.assertEqual(list(sections(m)('Structures').values()),
                         [row for row in sections(original)('Structures').values()
                          if ',NAFLAK,' not in row or any(gun in row for gun in kept)])
        self.path.write_bytes(raw.replace(b'NAFLAK,256,62,43,',b'NAFLAK,256,59,42,',1))
        with self.assertRaisesRegex(ValueError,'wrong flak coverage'):
            verify(self.path,trial)

    def test_airsolo_only_removes_four_flak_cannons(self):
        self.check_flak_subset('airsolo',[(62,43)])

    def test_airpair_keeps_the_first_two_guns_to_acquire_the_eagle(self):
        self.check_flak_subset('airpair',[(52,43),(62,43)])

    def test_airfront_only_moves_the_two_airpair_guns(self):
        checked_generate(self.path,configure('airpair'))
        original = self.path.read_bytes()
        trial = configure('airfront')
        m,_,_ = checked_generate(self.path,trial)
        raw = self.path.read_bytes()
        self.assertEqual([p for _,_,n,p,_ in m.objects if n=='NAFLAK'],[(51,56),(60,47)])
        self.assertEqual(raw,original.replace(b'| airpair |',b'| airfront |',1)
                         .replace(b'NAFLAK,256,52,43,',b'NAFLAK,256,51,56,',1)
                         .replace(b'NAFLAK,256,62,43,',b'NAFLAK,256,60,47,',1))
        self.path.write_bytes(raw.replace(b'NAFLAK,256,51,56,',b'NAFLAK,256,52,43,',1))
        with self.assertRaisesRegex(ValueError,'wrong flak coverage'):
            verify(self.path,trial)

    def test_airflank_only_adds_two_offshore_turns_before_the_attack(self):
        checked_generate(self.path,configure('airfront'))
        direct = self.path.read_bytes()
        trial = configure('airflank')
        m,_,_ = checked_generate(self.path,trial)
        raw = self.path.read_bytes()
        self.assertEqual(raw,direct.replace(b'| airfront |',b'| airflank |',1)
                         .replace(b'0=1,7\n1=3,20\n',b'0=3,12\n1=3,11\n2=1,7\n3=3,20\n',1))
        self.assertTrue(all(m.kind(m.wp[k])=='water' for k in (12,11)))
        # The planned inbound segments clear both nominal 12-cell circles.
        # The engine may cut turns or choose a different approach.
        for _,_,name,p,_ in m.objects:
            if name!='NAFLAK':
                continue
            for start,end in ((20,12),(12,11),(11,7)):
                a,b = m.wp[start],m.wp[end]
                dx,dy = b[0]-a[0],b[1]-a[1]
                t = ((p[0]-a[0])*dx+(p[1]-a[1])*dy)/(dx*dx+dy*dy)
                t = max(0,min(1,t))
                self.assertGreater(dist(p,(a[0]+t*dx,a[1]+t*dy)),12)
        self.path.write_bytes(raw.replace(b'0=3,12\n',b'0=3,11\n',1))
        with self.assertRaisesRegex(ValueError,'force or script mismatch'):
            verify(self.path,trial)

    def test_offshore_entry_requires_a_pure_aircraft_strike(self):
        for case,settings in (
                ('airflank',dict(reserve=(60,20,((1,'MTNK'),)))),
                ('aireast',dict(reserve=(60,11,((1,'MTNK'),)))),
                ('aireast',dict(reserve=(60,11,((1,'BEAG'),(1,'MTNK'))))),
                ('aireast',dict(reserve_strike=None))):
            with self.subTest(case=case,settings=settings), self.assertRaisesRegex(ValueError,'unreachable route'):
                checked_generate(self.path,type('BadRoute',(configure(case),),settings))

    def test_aircraft_entry_and_route_are_fixed_for_each_strike(self):
        for case,start,via in (('airflank',12,(11,)),('aireast',20,()),('aireast',11,(12,))):
            trial = type('BadRoute',(configure(case),),
                         dict(reserve=(60,start,((1,'BEAG'),)),approaches={start:via}))
            with self.subTest(case=case,start=start), self.assertRaisesRegex(ValueError,'Black Eagle strike'):
                checked_generate(self.path,trial)

    def test_aireast_moves_the_direct_strike_to_the_second_offshore_point(self):
        checked_generate(self.path,configure('airfront'))
        direct = self.path.read_bytes()
        trial = configure('aireast')
        m,_,_ = checked_generate(self.path,trial)
        self.assertEqual(self.path.read_bytes(),direct.replace(b'| airfront |',b'| aireast |',1)
                         .replace(b'1=3,20\n',b'1=3,11\n',1)
                         .replace(b'Waypoint=U\n',b'Waypoint=L\n',1)
                         .replace(b',U,17,0,20,',b',L,17,0,11,',1))
        self.assertEqual(m.wp[11],(67,26))
        self.assertEqual(m.kind(m.wp[11]),'water')
        sec = sections(m)
        team, = sec('TeamTypes').values()
        script = sec(sec(team)['Script'])
        self.assertEqual([script[k] for k in ('0','1')],['1,7','3,11'])
        self.assertNotIn('CloseEnough',sec('General'))
        self.assertNotIn('2',script)

    def test_airgroup_tracks_one_formation_against_a_guard_cruiser(self):
        old,_,_ = checked_generate(self.path,configure('aireast'))
        cls = configure('airgroup')
        m,_,_ = checked_generate(self.path,cls)
        self.assertEqual((m.tiles,m.overlay,m.terrain),(old.tiles,old.overlay,old.terrain))
        self.assertEqual([r for r in m.objects if r[2]!='AEGIS'],old.objects)
        team, = sections(m)('TeamTypes').values()
        orders = sections(m)(team)
        self.assertEqual(sections(m)(orders['TaskForce'])['0'],'8,BEAG')
        script = sections(m)(orders['Script'])
        self.assertEqual((script['0'],script['1']),('1,7','3,11'))
        raw = self.path.read_bytes()
        for a,b in ((b'8,BEAG',b'1,BEAG'),(b'AEGIS,256,56,25,144,Guard',b'AEGIS,256,56,25,144,Area Guard'),
                    (b'AEGIS,256,56,25',b'AEGIS,256,57,25')):
            self.assertIn(a,raw)
            self.path.write_bytes(raw.replace(a,b,1))
            with self.assertRaises(ValueError):
                verify(self.path,cls)

    def test_airlayer_only_adds_the_five_coastal_guns_to_airgroup(self):
        control,_,_ = checked_generate(self.path,configure('airgroup'))
        cls = configure('airlayer')
        m,_,_ = checked_generate(self.path,cls)
        self.assertEqual({k:v for k,v in m.sec.items() if k!='Structures'},
                         {k:v for k,v in control.sec.items() if k!='Structures'})
        coast = {(53,32),(56,35),(57,36),(58,37),(59,38)}
        guns = [o for o in m.objects if o[2]=='NAFLAK' and o[3] in coast]
        self.assertEqual({p for _,_,_,p,_ in guns},coast)
        self.assertEqual([o for o in m.objects if o not in guns],control.objects)
        original = self.path.read_bytes()
        for before,after in ((b'8,BEAG',b'1,BEAG'),(b'AEGIS,256,56,25',b'AEGIS,256,57,25'),
                             (b'NAFLAK,256,53,32,',b'NAFLAK,256,52,43,')):
            self.assertIn(before,original)
            self.path.write_bytes(original.replace(before,after,1))
            with self.assertRaises(ValueError):
                verify(self.path,cls)

    def test_airten_only_extends_coast_and_covers_the_observed_cluster(self):
        old,_,_ = checked_generate(self.path,configure('airlayer'))
        cls = configure('airten')
        m,_,_ = checked_generate(self.path,cls)
        self.assertEqual({k:v for k,v in m.sec.items() if k!='Structures'},
                         {k:v for k,v in old.sec.items() if k!='Structures'})
        additions = [o for o in m.objects if o not in old.objects]
        self.assertEqual([o[2] for o in additions],['NAFLAK']*5)
        self.assertEqual([o for o in m.objects if o not in additions],old.objects)
        self.assertEqual({o[3] for o in additions},{(60,39),(56,37),(54,35),(52,31),(57,38)})
        for _,_,_,p,_ in additions:
            for cell in ((63,28),(61,30),(58,31),(56,32)):
                self.assertLessEqual(dist(p,cell),12)
        raw = self.path.read_bytes()
        self.path.write_bytes(raw.replace(b'NAFLAK,256,60,39,',b'NAFLAK,256,52,43,',1))
        with self.assertRaisesRegex(ValueError,'wrong flak coverage'):
            verify(self.path,cls)

    def test_airsplit_staggers_two_fours_without_changing_the_defense(self):
        old,_,_ = checked_generate(self.path,configure('airten'))
        cls = configure('airsplit')
        m,_,_ = checked_generate(self.path,cls)
        self.assertEqual((m.objects,m.wp,m.tiles,m.overlay,m.terrain),
                         (old.objects,old.wp,old.tiles,old.overlay,old.terrain))
        self.assertEqual(list(cls.reserve_orders()),[(t,11,((4,'BEAG'),),()) for t in (60,62)])
        sec = sections(m)
        teams = list(sec('TeamTypes').values())
        self.assertEqual(len(set(teams)),2)
        for key in teams:
            team = sec(key)
            self.assertEqual(sec(team['TaskForce'])['0'],'4,BEAG')
            script = sec(team['Script'])
            self.assertEqual((script['0'],script['1']),('1,7','3,11'))
        raw = self.path.read_bytes()
        for before,after in ((b'1,13,0,62',b'1,13,0,60'),(b'4,BEAG',b'8,BEAG'),
                             (b'Full=yes',b'Full=no')):
            self.assertIn(before,raw)
            self.path.write_bytes(after.join(raw.rsplit(before,1)))
            with self.assertRaises(ValueError):
                verify(self.path,cls)

    def test_aircoast_only_adds_five_guns_covering_the_eastern_approach(self):
        control,_,_ = checked_generate(self.path,configure('aireast'))
        trial = configure('aircoast')
        m,_,_ = checked_generate(self.path,trial)
        self.assertEqual({k:v for k,v in m.sec.items() if k!='Structures'},
                         {k:v for k,v in control.sec.items() if k!='Structures'})
        east = {(53,32),(56,35),(57,36),(58,37),(59,38)}
        river = {(51,56),(60,47)}
        added = [obj for obj in m.objects if obj[2]=='NAFLAK' and obj[3] in east]
        self.assertEqual({obj[3] for obj in added},east)
        self.assertEqual([obj for obj in m.objects if obj not in added],control.objects)
        # Flight cells from the unprotected eastern strike, before the return step.
        for point in ((64,28),(61,29),(58,31),(56,32),(54,34)):
            self.assertTrue(all(dist(point,p)<=12 for p in east))
            self.assertTrue(all(dist(point,p)>12 for p in river))
        raw = self.path.read_bytes()
        self.path.write_bytes(raw.replace(b'NAFLAK,256,53,32,',b'NAFLAK,256,52,43,',1))
        with self.assertRaisesRegex(ValueError,'wrong flak coverage'):
            verify(self.path,trial)

    def test_airnear_only_changes_the_move_completion_distance(self):
        control = configure('airflank')
        checked_generate(self.path,control)
        original = self.path.read_bytes()
        trial = configure('airnear')
        m,_,_ = checked_generate(self.path,trial)
        raw = self.path.read_bytes()
        self.assertEqual(sections(m)('General')['CloseEnough'],'6')
        self.assertEqual(raw.replace(b'CloseEnough=6\n',b'',1),
                         original.replace(b'| airflank |',b'| airnear |',1))
        with self.assertRaisesRegex(ValueError,'CloseEnough'):
            verify(self.path,control)
        for replacement in (b'',b'CloseEnough=3\n'):
            self.path.write_bytes(raw.replace(b'CloseEnough=6\n',replacement,1))
            with self.assertRaisesRegex(ValueError,'CloseEnough'):
                verify(self.path,trial)

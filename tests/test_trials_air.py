"""通用试验场 · 空袭与地空协同"""

from dataclasses import replace
from itertools import combinations
from math import dist
from unittest.mock import patch

from ra2map.terrain import uv, xy
from missions.air_audit import check_air_timing
from missions.checks import sections, trigger_tables
from missions.pipeline import checked_generate, verify
from missions.registry import LAB
from missions.trials import configure
from tests.trial_support import TrialTestCase


class AirTrialTest(TrialTestCase):
    def test_airclock_late_lab_discards_old_slots_without_extra_teams(self):
        source,_,_ = checked_generate(self.path,configure('splitair'))
        cls = configure('airclock')
        m,_,_ = checked_generate(self.path,cls)
        sec, old = sections(m),sections(source)
        self.assertEqual(m.tiles,source.tiles)
        self.assertEqual(m.objects,source.objects)
        for name in ('TeamTypes','ScriptTypes','TaskForces'):
            self.assertEqual(sec(name),old(name))
            for key in sec(name).values():
                self.assertEqual(sec(key),old(key))
        replay = check_air_timing(m,cls.production)
        self.assertFalse(replay.run(None,4000))
        self.assertEqual(replay.run(250,3000),[420,1140,2220,2940])
        self.assertEqual(replay.run(250,500,clear=False),[310])
        self.assertEqual(replay.run(361,1000),[780])
        self.assertEqual(replay.run(360,1000,ready_first=False),[780])
        self.assertEqual(replay.run(360,1000),[420])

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

    def test_kirov_requests_one_airship_without_a_player_lab_or_ground_move(self):
        trial = configure('kirov')
        m,paths,_ = checked_generate(self.path,trial)
        self.assertFalse(paths)
        sec = sections(m)
        triggers,_,events,actions,_,modes = trigger_tables(sec)
        team, = sec('TeamTypes').values()
        data = sec(team)
        request, = [k for k,ops in actions.items() if ops[0][0]=='4']
        self.assertEqual(events[request],[('13','0','60')])
        self.assertEqual(modes[request],'0')
        self.assertEqual(actions[request],[('4','1',team,'0','0','0','0','B')])
        self.assertFalse(any(a[0] in ('7','53','80') for ops in actions.values() for a in ops))
        self.assertEqual(triggers[request].split(',')[0],data['House'])
        self.assertEqual((data['House'],data['Max'],data['Full'],data['OnlyTargetHouseEnemy']),
                         ('Russians','1','no','yes'))
        self.assertEqual(sec(data['TaskForce'])['0'],'1,ZEP')
        script = sec(data['Script'])
        self.assertEqual([script[k] for k in script if k.isdigit()],['0,2','0,1'])
        self.assertFalse(any(n in ('ZEP','GATECH') for _,_,n,_,_ in m.objects))
        with patch.dict(m.sec,{'ZEP':m.sec['ZEP'].replace('OpportunityFire=yes','OpportunityFire=no')}):
            with self.assertRaisesRegex(ValueError,'Kirov attack settings'):
                trial.validator(m,LAB)
        with patch.dict(m.sec,{'Actions':m.sec['Actions'].replace(f'1,4,1,{team},',f'1,80,1,{team},')}):
            with self.assertRaisesRegex(ValueError,'broken one-shot production order'):
                trial.validator(m,LAB)
        with patch.object(trial,'defenses',tuple(site for site in trial.defenses if site[0]!='NATECH')):
            with self.assertRaisesRegex(ValueError,'lacks NATECH for ZEP'):
                checked_generate(self.path,trial)

    def test_kirovwp_only_inserts_one_move_before_the_same_attack(self):
        self.check_kirov_waypoint('kirov','kirovwp')

    def check_kirov_waypoint(self,direct,via):
        baseline,trial = configure(direct),configure(via)
        checked_generate(self.path,baseline)
        original = self.path.read_bytes().splitlines()[1:]
        start = original.index(b'0=0,2')
        self.assertEqual(original[start+1],b'1=0,1')
        original[start:start+2] = [b'0=3,1',b'1=0,2',b'2=0,1']
        with self.assertRaisesRegex(ValueError,'bad production attack target'):
            verify(self.path,trial)
        m,_,_ = checked_generate(self.path,trial)
        self.assertEqual(m.wp[1],(42,65))
        self.assertEqual(self.path.read_bytes().splitlines()[1:],original)
        with self.assertRaisesRegex(ValueError,'bad production attack target'):
            verify(self.path,baseline)

    def test_kirovopen_only_relaxes_target_selection_and_keeps_the_well_neutral(self):
        self.check_target_selection('kirovwp','kirovopen')

    def test_kirovdirect_removes_the_move_and_keeps_open_target_selection(self):
        self.check_kirov_waypoint('kirovdirect','kirovopen')
        self.check_target_selection('kirov','kirovdirect')

    def test_kirovloop_repeats_direct_sortie_with_allied_air_defense(self):
        posts = [(59,70),(62,69),(63,68),(61,72),(59,64),(62,63),(62,65),(65,64)]
        self.check_kirov_loop('kirovdirect','kirovloop',1,360,posts,9)

    def test_kirov3loop_repeats_full_team_and_reinforces_both_flanks(self):
        posts = [(55,72),(58,71),(61,64),(65,62),(66,65)]
        self.check_kirov_loop('kirov3','kirov3loop',3,900,posts,22)

    def test_kirovlab_only_gates_first_order_on_player_lab(self):
        old,_,_ = checked_generate(self.path,configure('kirov3loop'))
        trial = configure('kirovlab')
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        changes = {k for k in m.sec.keys() | old.sec.keys() if m.sec.get(k)!=old.sec.get(k)}
        self.assertEqual(changes,{'VariableNames','Triggers','Tags','Events','Actions'})
        self.assertEqual(sec('VariableNames'),{**sections(old)('VariableNames'),'1':'AlliedLabSeen,0'})
        triggers,_,events,actions,_,modes = trigger_tables(sec)
        watch, = [k for k,e in events.items() if e==[('32','0','6')]]
        self.assertEqual((triggers[watch].split(',')[0],modes[watch]),('Alliance','0'))
        self.assertEqual(actions[watch],[('56','0','1','0','0','0','0','A')])
        first, = [k for k,ops in actions.items() if ops[0][0]=='4' and modes[k]=='0']
        build,enable = actions[first]
        loop = enable[2]
        self.assertEqual(events[first],[('13','0','60'),('36','0','1')])
        self.assertEqual(events[loop],[('13','0','900')])
        self.assertEqual((enable[0],modes[loop],actions[loop]),('53','2',[build]))
        self.assertEqual(triggers[loop].split(',')[3],'1')
        self.assertEqual(sec(build[2])['House'],'Russians')
        self.assertEqual(sec(sec(build[2])['TaskForce'])['0'],'3,ZEP')
        with patch.dict(m.sec,{'Events':m.sec['Events'].replace('2,13,0,60,36,0,1','1,13,0,60')}):
            with self.assertRaisesRegex(ValueError,'wrong production timing or tech condition'):
                trial.validator(m,LAB)
        with patch('missions.trials.LAB_SITE',trial.points[15]):
            with self.assertRaisesRegex(ValueError,'blocked Allied lab site'):
                trial.validator(m,LAB)

    def test_shared_factory_repeats_two_independent_teams_with_reinforced_defense(self):
        baseline = configure('kirov3loop')
        trial = configure('shared')
        old,_,_ = checked_generate(self.path,baseline)
        m,paths,_ = checked_generate(self.path,trial)
        self.assertFalse(paths)
        self.assertEqual(trial.production.assaults,(
            baseline.production.assaults[0],
            replace(configure('rhino5').production.assaults[0],period=900)))
        self.assertEqual(m.sec['Structures'],old.sec['Structures'])
        self.assertEqual([h for _,h,n,_,_ in m.objects if n=='NAWEAP'],['Russians House'])
        self.assertFalse(any(n in ('HTNK','ZEP','GATECH') for _,_,n,_,_ in m.objects))
        sec = sections(m)
        triggers,_,events,actions,_,modes = trigger_tables(sec)
        self.assertFalse(any(a[0] in ('7','80') for ops in actions.values() for a in ops))
        starts = [k for k,ops in actions.items() if ops[0][0]=='4' and modes[k]=='0']
        self.assertEqual(len(starts),2)
        teams = {}
        for first in starts:
            build,enable = actions[first]
            team,loop = build[2],enable[2]
            self.assertEqual((events[first],events[loop]),([('13','0','60')],[('13','0','900')]))
            self.assertEqual((enable[0],modes[loop],actions[loop]),('53','2',[build]))
            self.assertEqual(triggers[loop].split(',')[3],'1')
            data = sec(team)
            self.assertEqual((data['House'],data['Priority'],data['OnlyTargetHouseEnemy']),
                             ('Russians','5','no'))
            teams[sec(data['TaskForce'])['0']] = (team,loop)
        self.assertEqual(set(teams),{'3,ZEP','5,HTNK'})
        air,air_loop = teams['3,ZEP']
        ground,ground_loop = teams['5,HTNK']
        self.assertNotEqual(air_loop,ground_loop)
        with patch.dict(m.sec,{'Actions':m.sec['Actions'].replace(
                f'{ground_loop}=1,4,1,{ground},',f'{ground_loop}=1,4,1,{air},')}):
            with self.assertRaisesRegex(ValueError,'broken recurring production order'):
                trial.validator(m,LAB)

        units = sec('Units').copy()
        for key,value in sections(old)('Units').items():
            self.assertEqual(units.pop(key),value)
        tanks = [(57,70),(60,69),(61,70),(62,71),(63,64),(64,65),(65,66),(65,68)]
        left = [(55,76),(56,73),(59,74),(59,72),(56,75),(62,73)]
        self.assertCountEqual(units.values(),[
            f'Alliance House,{name},256,{x},{y},32,Guard,None,0,-1,0,-1,1,0'
            for name,positions in [('MTNK',tanks),('FV',left)] for x,y in positions])
        for pos,label in [(tanks[0],'tank'),(left[0],'air')]:
            with patch.object(m,'objects',[o for o in m.objects if o[3]!=pos]):
                with self.assertRaisesRegex(ValueError,f'Allied {label} defense'):
                    trial.validator(m,LAB)

    def test_sharedguard_only_repositions_the_tank_screen_and_air_defense(self):
        baseline,trial = configure('shared'),configure('sharedguard')
        old,_,_ = checked_generate(self.path,baseline)
        m,_,_ = checked_generate(self.path,trial)
        changes = {k for k in m.sec.keys() | old.sec.keys() if m.sec.get(k)!=old.sec.get(k)}
        self.assertEqual(changes,{'Units'})
        before,after = sections(old)('Units'),sections(m)('Units')
        self.assertEqual(before.keys(),after.keys())
        gate = m.wp[19]
        moved = {'MTNK':0,'FV':0}
        for key,row in after.items():
            if row==before[key]:
                continue
            a,b = before[key].split(','),row.split(',')
            self.assertEqual(a[:3]+a[5:],b[:3]+b[5:])
            self.assertEqual((b[0],b[6]),('Alliance House','Guard'))
            start,end = (dist(gate,tuple(map(int,r[3:5]))) for r in (a,b))
            moved[b[1]] += 1
            if b[1]=='MTNK':
                self.assertLess(end,start)
            else:
                self.assertGreater(end,start)
        self.assertEqual(moved,{'MTNK':5,'FV':22})
        aa = [p for _,_,n,p,_ in m.objects if n=='FV']
        tanks = [p for _,_,n,p,_ in m.objects if n=='MTNK']
        self.assertEqual((len(aa),len(tanks)),(28,16))
        self.assertIn(xy(33,35,m.w),aa)
        self.assertEqual(sum(uv(p,m.w)[0]<=28 for p in aa),16)
        self.assertEqual(sum(dist(p,gate)<=6 for p in tanks),8)
        self.assertTrue(all(dist(p,gate)>6 for p in aa))
        self.assertTrue(all(dist(a,b)>=2 for a,b in combinations(aa,2)))
        with self.assertRaisesRegex(ValueError,'wrong Allied tank defense'):
            trial.validator(old,LAB)

    def check_kirov_loop(self,baseline,case,size,period,posts,total):
        trial = configure(case)
        old,_,_ = checked_generate(self.path,configure(baseline))
        m,_,_ = checked_generate(self.path,trial)
        changes = {key for key in m.sec.keys() | old.sec.keys() if m.sec.get(key)!=old.sec.get(key)}
        self.assertEqual(changes,{'Units','Triggers','Tags','Events','Actions'})
        sec = sections(m)
        units = sec('Units').copy()
        for key,value in sections(old)('Units').items():
            self.assertEqual(units.pop(key),value)
        self.assertCountEqual(units.values(),[
            f'Alliance House,FV,256,{x},{y},32,Guard,None,0,-1,0,-1,1,0' for x,y in posts])
        self.assertEqual(sum(n=='FV' for _,_,n,_,_ in m.objects),total)
        self.assertFalse(any(n in ('ZEP','GATECH') for _,_,n,_,_ in m.objects))
        triggers,_,events,actions,_,modes = trigger_tables(sec)
        team, = sec('TeamTypes').values()
        self.assertEqual((sec(team)['Max'],sec(team)['OnlyTargetHouseEnemy']),('1','no'))
        self.assertEqual(sec(sec(team)['TaskForce'])['0'],f'{size},ZEP')
        first, = [k for k,ops in actions.items() if ops[0][0]=='4' and modes[k]=='0']
        build,enable = actions[first]
        loop = enable[2]
        self.assertEqual(build,('4','1',team,'0','0','0','0','B'))
        self.assertEqual((enable[:2],modes[loop],actions[loop]),(('53','2'),'2',[build]))
        self.assertEqual(triggers[loop].split(',')[3],'1')
        self.assertEqual((events[first],events[loop]),([('13','0','60')],[('13','0',str(period))]))
        self.assertFalse(any(a[0] in ('7','80') for ops in actions.values() for a in ops))
        with patch.dict(m.sec,{'Events':m.sec['Events'].replace(f'{loop}=1,13,0,{period}',f'{loop}=1,13,0,60')}):
            with self.assertRaisesRegex(ValueError,'wrong production timing'):
                trial.validator(m,LAB)
        m.objects = [obj for obj in m.objects if obj[3]!=posts[0]]
        with self.assertRaisesRegex(ValueError,'Allied air defense'):
            trial.validator(m,LAB)

    def test_kirov3_requests_one_team_and_extends_the_previous_air_defense(self):
        direct,_,_ = checked_generate(self.path,configure('kirovdirect'))
        loop,_,_ = checked_generate(self.path,configure('kirovloop'))
        trial = configure('kirov3')
        m,paths,_ = checked_generate(self.path,trial)
        self.assertFalse(paths)
        sec = sections(m)
        team, = sec('TeamTypes').values()
        force = sec(team)['TaskForce']
        # Keep the single request, targeting, terrain and all other sections unchanged.
        self.assertEqual({**m.sec,'Units':direct.sec['Units'],force:direct.sec[force]},direct.sec)
        self.assertEqual(m.sec[force],direct.sec[force].replace('1,ZEP','3,ZEP'))
        self.assertEqual(sec(force)['0'],'3,ZEP')
        _,_,events,actions,_,modes = trigger_tables(sec)
        request, = [k for k,ops in actions.items() if ops[0][0]=='4']
        self.assertEqual((events[request],modes[request]),([('13','0','60')],'0'))
        self.assertEqual(actions[request],[('4','1',team,'0','0','0','0','B')])
        self.assertFalse(any(a[0] in ('7','53','80') for ops in actions.values() for a in ops))
        self.assertFalse(any(n in ('ZEP','GATECH') for _,_,n,_,_ in m.objects))
        units = sec('Units').copy()
        for key,value in sections(loop)('Units').items():
            self.assertEqual(units.pop(key),value)
        flanks = [(55,74),(58,73),(58,77),(61,76),(66,67),(67,64),(66,71),(68,69)]
        self.assertCountEqual(units.values(),[
            f'Alliance House,FV,256,{x},{y},32,Guard,None,0,-1,0,-1,1,0' for x,y in flanks])
        self.assertEqual(sum(n=='FV' for _,_,n,_,_ in m.objects),17)
        with patch.dict(m.sec,{force:direct.sec[force]}):
            with self.assertRaisesRegex(ValueError,'wrong assault composition'):
                trial.validator(m,LAB)
        m.objects = [obj for obj in m.objects if obj[3]!=flanks[-1]]
        with self.assertRaisesRegex(ValueError,'Allied air defense'):
            trial.validator(m,LAB)

    def test_splitair_staggers_independent_factories_and_keeps_the_screen(self):
        baseline = configure('sharedguard')
        old,_,_ = checked_generate(self.path,baseline)
        trial,m,teams = self.check_split_bases('splitair',900,orange_first=200,red_lab=True)
        air,ground = baseline.production.assaults
        self.assertEqual(trial.production.assaults,(air,replace(ground,lane=23,first=200)))
        self.assertEqual(trial.bridge_guards,baseline.bridge_guards)
        self.assertEqual([obj for obj in m.objects if obj[1]=='Alliance House'],
                         [obj for obj in old.objects if obj[1]=='Alliance House'])
        sec = sections(m)
        for country,unit,commands in [('Russians','3,ZEP',['0,2','0,1']),('Arabs','5,HTNK',['0,1'])]:
            team = sec(teams[country])
            self.assertEqual(sec(team['TaskForce'])['0'],unit)
            self.assertEqual([v for k,v in sec(team['Script']).items() if k.isdigit()],commands)
            self.assertEqual(team['OnlyTargetHouseEnemy'],'no')
        with patch.dict(m.sec,{'Events':m.sec['Events'].replace('1,13,0,200','1,13,0,60')}):
            with self.assertRaisesRegex(ValueError,'wrong production timing'):
                trial.validator(m,LAB)
        with self.assertRaisesRegex(ValueError,'second base'):
            configure('splitair',('NAFLAK',))

"""通用试验场 · 基洛夫、地空协同与实验室时钟"""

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


class KirovTrialTest(TrialTestCase):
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

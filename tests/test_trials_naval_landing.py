"""通用试验场 · 运输、登陆、返航与混编车队"""

from dataclasses import replace
from unittest.mock import patch

from missions.checks import sections, trigger_tables
from missions.pipeline import checked_generate, verify
from missions.registry import LAB
from missions.trials import configure

from tests.trial_support import TrialTestCase


class LandingTrialTest(TrialTestCase):
    def test_isleraid_combines_mixed_fleet_detour_guard_and_reusable_landing(self):
        base,trial = configure('seareuse'),configure('isleraid')
        before,_,_ = checked_generate(self.path,base)
        m,paths,times = checked_generate(self.path,trial)
        self.assertFalse(paths or times)
        self.assertEqual(trial.naval_island,configure('islepair').naval_island)
        self.assertEqual(trial.naval_guards,configure('asw').naval_guards)
        self.assertEqual((m.wp,m.sec['Structures']),(before.wp,before.sec['Structures']))
        fleet,landing = trial.production.assaults
        self.assertEqual(landing,base.production.assaults[1])
        self.assertEqual((fleet.first,fleet.period,landing.first,landing.period),(60,360,60,360))
        sec = sections(m)
        teams = {sec(k)['Waypoint']:k for k in sec('TeamTypes').values()}
        self.assertEqual(set(teams),{'M','Y'})
        for key in (teams['Y'],sec(teams['Y'])['TaskForce'],sec(teams['Y'])['Script']):
            self.assertEqual(m.sec[key],before.sec[key])
        naval = sec(teams['M'])
        force = naval['TaskForce']
        self.assertEqual([v for i,v in sec(force).items() if i.isdigit()],['2,HYD','1,SUB'])
        self.assertEqual([v for i,v in sec(naval['Script']).items() if i.isdigit()],['3,12','0,1'])
        original = self.path.read_bytes()
        for old,new,error in (
                (b'1=1,SUB',b'1=1,HYD','wrong assault composition'),
                (b',DEST,256,80,41,',b',DEST,256,81,41,','destroyer guard')):
            with self.subTest(old=old):
                self.assertEqual(original.count(old),1)
                self.path.write_bytes(original.replace(old,new))
                with self.assertRaisesRegex(ValueError,error):
                    verify(self.path,trial)
        with patch.dict(m.tiles[72,32],sub=0):
            with self.assertRaisesRegex(ValueError,'malformed navigation island'):
                trial.validator(m,LAB)

    def test_seareuse_only_allows_recruiting_members_of_the_landing_team(self):
        base,trial = configure('seareturn'),configure('seareuse')
        checked_generate(self.path,base)
        original = self.path.read_bytes().splitlines()[1:]
        with self.assertRaisesRegex(ValueError,'factory recruitment settings'):
            verify(self.path,trial)
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        teams = {sec(k)['Waypoint']:sec(k) for k in sec('TeamTypes').values()}
        self.assertEqual(teams['M']['AreTeamMembersRecruitable'],'no')
        self.assertEqual(teams['Y']['TransportsReturnOnUnload'],'yes')
        self.assertEqual(teams['Y']['Recruiter'],'no')
        self.assertEqual(teams['Y']['AreTeamMembersRecruitable'],'yes')
        lines = self.path.read_bytes().splitlines()[1:]
        lines[lines.index(b'AreTeamMembersRecruitable=yes')] = b'AreTeamMembersRecruitable=no'
        self.assertEqual(lines,original)
        with self.assertRaisesRegex(ValueError,'factory recruitment settings'):
            verify(self.path,base)

    def test_seareturn_changes_only_the_landing_teams_return_flag(self):
        base,trial = configure('searaid'),configure('seareturn')
        before,_,_ = checked_generate(self.path,base)
        original = self.path.read_bytes().splitlines()[1:]
        with self.assertRaisesRegex(ValueError,'wrong TransportsReturnOnUnload'):
            verify(self.path,trial)
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        team, = [k for k in sec('TeamTypes').values() if sec(k)['Waypoint']=='Y']
        flag = 'TransportsReturnOnUnload=yes'
        self.assertEqual(sec(team),{**sections(before)(team),'TransportsReturnOnUnload':'yes'})
        lines = self.path.read_bytes().splitlines()[1:]
        lines.remove(flag.encode())
        self.assertEqual(lines,original)
        with self.assertRaisesRegex(ValueError,'wrong TransportsReturnOnUnload'):
            verify(self.path,base)
        with patch.dict(m.sec,{team:m.sec[team].replace(flag,'TransportsReturnOnUnload=no')}):
            with self.assertRaisesRegex(ValueError,'wrong TransportsReturnOnUnload'):
                trial.validator(m,LAB)

    def test_transport_return_requires_loading_and_unloading(self):
        for case in ('transport','embark'):
            trial = configure(case)
            order, = trial.production.assaults
            production = replace(trial.production,assaults=(replace(order,return_on_unload=True),))
            with self.subTest(case=case),patch.object(trial,'production',production):
                with self.assertRaisesRegex(ValueError,'transport return requires pickup and unload'):
                    checked_generate(self.path,trial)

    def test_searaid_shares_one_shipyard_between_two_separate_loops(self):
        ships,landing,both = map(configure,('shiploop','landraid3','searaid'))
        baseline,_,_ = checked_generate(self.path,landing)
        m,paths,times = checked_generate(self.path,both)
        self.assertFalse(paths or times or both.naval_island or both.naval_guards)
        self.assertEqual(both.production,replace(landing.production,assaults=(
            ships.production.assaults[0],replace(landing.production.assaults[0],period=360))))
        for section in ('Structures','Units','Infantry','Waypoints','Russians House','IsoMapPack5'):
            self.assertEqual(m.sec[section],baseline.sec[section])
        sec = sections(m)
        triggers,_,events,actions,_,modes = trigger_tables(sec)
        starts = [k for k,ops in actions.items() if any(a[0]=='53' for a in ops)]
        self.assertEqual(len(starts),2)
        self.assertFalse(any(a[0] in ('7','80') for ops in actions.values() for a in ops))
        schedules = {}
        for start in starts:
            build,enable = actions[start]
            repeat = enable[2]
            team = sec(build[2])
            self.assertEqual((team['House'],team['OnlyTargetHouseEnemy']),('Russians','no'))
            self.assertEqual((build[0],actions[repeat]),('4',[build]))
            self.assertEqual((events[start],modes[start],modes[repeat]),([('13','0','60')],'0','2'))
            self.assertEqual(triggers[repeat].split(',')[3],'1')
            force,steps = (tuple(v for i,v in sec(team[part]).items() if i.isdigit())
                           for part in ('TaskForce','Script'))
            schedules[build[7]] = (force,steps,events[repeat])
        self.assertEqual(schedules,{
            'M':(('1,HYD',),('3,12','0,1'),[('13','0','90')]),
            'Y':(('1,SAPC','3,HTNK'),('3,24','14,0','3,12','3,25','8,2','0,1'),[('13','0','360')])})
        with patch.dict(m.sec,{'Events':m.sec['Events'].replace('=1,13,0,360','=1,13,0,90')}):
            with self.assertRaisesRegex(ValueError,'wrong production timing'):
                both.validator(m,LAB)
        for point,tile,error in [((78,38),734,'blocked launch route'),((77,55),314,'blocked south bank landing')]:
            with self.subTest(point=point),patch.dict(m.tiles[point],index=tile):
                with self.assertRaisesRegex(ValueError,error):
                    both.validator(m,LAB)

    def test_landraid3_changes_only_rhino_count_in_the_landing_attack(self):
        solo,trio = configure('landraid'),configure('landraid3')
        checked_generate(self.path,solo)
        original = self.path.read_bytes().splitlines()[1:]
        with self.assertRaisesRegex(ValueError,'wrong assault composition'):
            verify(self.path,trio)
        m,paths,times = checked_generate(self.path,trio)
        self.assertFalse(paths or times)
        sec = sections(m)
        key, = sec('TeamTypes').values()
        team = sec(key)
        self.assertEqual([v for k,v in sec(team['TaskForce']).items() if k.isdigit()],
                         ['1,SAPC','3,HTNK'])
        original[original.index(b'1=1,HTNK')] = b'1=3,HTNK'
        self.assertEqual(self.path.read_bytes().splitlines()[1:],original)
        with self.assertRaisesRegex(ValueError,'wrong assault composition'):
            verify(self.path,solo)

    def test_landv3_loads_four_mixed_vehicles_before_attacking_defenses(self):
        base,trial = configure('landraid3'),configure('landv3')
        before,_,_ = checked_generate(self.path,base)
        m,paths,times = checked_generate(self.path,trial)
        self.assertFalse(paths or times or trial.naval_guards)
        sec = sections(m)
        key, = sec('TeamTypes').values()
        team = sec(key)
        force,script = team['TaskForce'],team['Script']
        self.assertEqual([v for i,v in sec(force).items() if i.isdigit()],
                         ['1,SAPC','2,V3','2,HTNK'])
        self.assertEqual([v for i,v in sec(script).items() if i.isdigit()],
                         ['3,24','14,0','3,12','3,25','8,2','0,7','0,1'])
        self.assertEqual(team['OnlyTargetHouseEnemy'],'no')
        self.assertEqual(team['Autocreate'],'yes')
        changed = {k for k in before.sec.keys() | m.sec.keys() if before.sec.get(k)!=m.sec.get(k)}
        self.assertEqual(changed,{force,script,key,'Triggers','Tags'})
        for part in ('V3','V3Launcher','V3ROCKET'):
            with self.subTest(part=part),patch.dict(m.sec,{part:'Size=1'}):
                with self.assertRaisesRegex(ValueError,'V3 rule override'):
                    trial.validator(m,LAB)

    def test_landv3loop_repeats_the_same_mixed_order_with_return_and_recruitment(self):
        base,trial = configure('landv3'),configure('landv3loop')
        order, = base.production.assaults
        self.assertEqual(trial.production.assaults,(
            replace(order,period=360,return_on_unload=True,recruitable=True),))
        before,_,_ = checked_generate(self.path,base)
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        key, = sec('TeamTypes').values()
        changed = {k for k in before.sec.keys() | m.sec.keys() if before.sec.get(k)!=m.sec.get(k)}
        self.assertEqual(changed,{key,'Triggers','Tags','Events','Actions'})
        self.assertEqual(sec(key),{**sections(before)(key),'TransportsReturnOnUnload':'yes',
                                   'AreTeamMembersRecruitable':'yes'})
        _,_,events,actions,_,modes = trigger_tables(sec)
        start, = [k for k,v in actions.items() if v[0][:3]==('4','1',key) and modes[k]=='0']
        loop = actions[start][1][2]
        self.assertEqual(events[start],[('13','0','60')])
        self.assertEqual(events[loop],[('13','0','360')])
        self.assertEqual(modes[loop],'2')
        self.assertEqual(actions[loop],actions[start][:1])

    def test_landv3near_changes_only_blocked_move_distance(self):
        base,trial = configure('landv3loop'),configure('landv3near')
        checked_generate(self.path,base)
        original = self.path.read_bytes().splitlines()[1:]
        with self.assertRaisesRegex(ValueError,'CloseEnough'):
            verify(self.path,trial)
        m,_,_ = checked_generate(self.path,trial)
        lines = self.path.read_bytes().splitlines()[1:]
        self.assertEqual(sections(m)('General')['CloseEnough'],'3')
        lines.remove(b'CloseEnough=3')
        self.assertEqual(lines,original)
        with self.assertRaisesRegex(ValueError,'CloseEnough'):
            verify(self.path,base)
        with patch.dict(m.sec,{'General':m.sec['General'].replace('CloseEnough=3','CloseEnough=2.25')}):
            with self.assertRaisesRegex(ValueError,'CloseEnough'):
                trial.validator(m,LAB)

    def test_landraid_only_appends_free_targeting_after_disembarkation(self):
        landing,raid = configure('landfall'),configure('landraid')
        baseline,_,_ = checked_generate(self.path,landing)
        original = self.path.read_bytes().splitlines()[1:]
        with self.assertRaisesRegex(ValueError,'bad production attack target'):
            verify(self.path,raid)
        m,paths,times = checked_generate(self.path,raid)
        self.assertFalse(paths or times)
        lines = self.path.read_bytes().splitlines()[1:]
        sec = sections(m)
        key, = sec('TeamTypes').values()
        script = sec(key)['Script']
        self.assertEqual(sec(key)['OnlyTargetHouseEnemy'],'no')
        self.assertEqual([v for k,v in sec(script).items() if k.isdigit()],
                         ['3,24','14,0','3,12','3,25','8,2','0,1'])
        self.assertEqual(m.sec,{**baseline.sec,script:baseline.sec[script].replace(
            '4=8,2\n','4=8,2\n5=0,1\n')})
        original.insert(original.index(b'4=8,2')+1,b'5=0,1')
        self.assertEqual(lines,original)
        with self.assertRaisesRegex(ValueError,'bad production attack target'):
            verify(self.path,landing)
        for steps in ('4=0,1\n5=8,2','4=8,0\n5=0,1','4=8,2\n5=0,6'):
            with self.subTest(steps=steps),patch.dict(m.sec,{script:m.sec[script].replace(
                    '4=8,2\n5=0,1',steps)}):
                with self.assertRaisesRegex(ValueError,'bad production attack target'):
                    raid.validator(m,LAB)

    def test_landfall_only_extends_the_loaded_route_to_a_clear_south_bank(self):
        pickup,landing = configure('embark'),configure('landfall')
        baseline,_,_ = checked_generate(self.path,pickup)
        m,paths,times = checked_generate(self.path,landing)
        self.assertFalse(paths or times)
        self.assertEqual(m.wp,{**baseline.wp,25:(76,55)})
        sec = sections(m)
        key, = sec('TeamTypes').values()
        script = sec(key)['Script']
        self.assertEqual({k for k in baseline.sec.keys() | m.sec.keys()
                          if baseline.sec.get(k)!=m.sec.get(k)},{script,'Waypoints'})
        self.assertEqual([v for k,v in sec(script).items() if k.isdigit()],
                         ['3,24','14,0','3,12','3,25','8,2'])
        for step in ('8,0','14,0','0,1'):
            with self.subTest(step=step),patch.dict(m.sec,{script:m.sec[script].replace('8,2',step)}):
                with self.assertRaisesRegex(ValueError,'bad production attack target'):
                    landing.validator(m,LAB)
        with patch.dict(m.tiles[77,55],index=314):
            with self.assertRaisesRegex(ValueError,'blocked south bank landing'):
                landing.validator(m,LAB)
        for site,error in (((52,26),'separate land destination'),((20,21),'south bank landing')):
            with patch.object(landing,'points',{**landing.points,25:site}):
                with self.assertRaisesRegex(ValueError,error):
                    checked_generate(self.path,landing)
        single = configure('transport')
        invalid = replace(single.production.assaults[0],unload_at=1)
        with patch.object(single,'production',replace(single.production,assaults=(invalid,))):
            with self.assertRaisesRegex(ValueError,'unload requires a pickup'):
                checked_generate(self.path,single)

    def test_embark_requests_a_tank_and_a_boat_at_a_clear_land_pickup(self):
        empty,load = configure('transport'),configure('embark')
        baseline,_,_ = checked_generate(self.path,empty)
        m,paths,times = checked_generate(self.path,load)
        self.assertFalse(paths or times or load.naval_guards or load.naval_island)
        self.assertEqual(m.tiles,baseline.tiles)
        self.assertEqual(m.wp,{**baseline.wp,24:(56,35)})
        self.assertEqual(m.sec['Units'],baseline.sec['Units'])
        sec = sections(m)
        key, = sec('TeamTypes').values()
        team = sec(key)
        self.assertEqual((team['Full'],team['Autocreate'],team['Waypoint']),('no','yes','Y'))
        _,_,events,actions,_,modes = trigger_tables(sec)
        start, = [k for k,ops in actions.items() if ops[0][0]=='4']
        self.assertEqual((events[start],modes[start]),([('13','0','60')],'0'))
        self.assertEqual(actions[start],[('4','1',key,'0','0','0','0','Y')])
        for part,steps in [('TaskForce',['1,SAPC','1,HTNK']),('Script',['3,24','14,0','3,12'])]:
            self.assertEqual([v for i,v in sec(team[part]).items() if i.isdigit()],steps)
        script = team['Script']
        for step in ('43,0','8,2','3,12'):
            with self.subTest(step=step),patch.dict(m.sec,{script:m.sec[script].replace('14,0',step)}):
                with self.assertRaisesRegex(ValueError,'bad production attack target'):
                    load.validator(m,LAB)
        with patch.dict(m.tiles[57,35],index=314):
            with self.assertRaisesRegex(ValueError,'blocked transport pickup'):
                load.validator(m,LAB)
        with patch.dict(m.tiles[41,50],index=314):
            with self.assertRaisesRegex(ValueError,'blocked factory route.*41, 50'):
                load.validator(m,LAB)
        with patch.dict(m.sec,{'HTNK':'Size=1'}):
            with self.assertRaisesRegex(ValueError,'pickup rule override'):
                load.validator(m,LAB)
        for factory,unit in (('NAWEAP','HTNK'),('NAYARD','SAPC')):
            with patch.object(load,'defenses',tuple(s for s in load.defenses if s[0]!=factory)):
                with self.assertRaisesRegex(ValueError,f'lacks {factory} for {unit}'):
                    checked_generate(self.path,load)

    def test_only_the_explicit_pickup_order_can_mix_water_and_land_units(self):
        load = configure('embark')
        order, = load.production.assaults
        for changes,error in (
                (dict(load_at_rally=False),'wrong deployment surface'),
                (dict(lane=12),'land pickup'),
                (dict(via=(1,)),'water route'),
                (dict(force=((1,'SAPC'),(5,'HTNK'))),'transport capacity'),
                (dict(force=((1,'SAPC'),(2,'V3'),(3,'HTNK'))),'transport capacity'),
                (dict(force=((1,'SAPC'),(1,'HYD'))),'unsupported transport cargo'),
                (dict(force=((1,'SAPC'),)),'one transport'),
                (dict(force=((2,'SAPC'),(1,'HTNK'))),'one transport'),
                (dict(attack_waypoints=(13,)),'unload before attack orders'),
                (dict(target=1),'unload before attack orders')):
            prod = replace(load.production,assaults=(replace(order,**changes),))
            with self.subTest(changes=changes),patch.object(load,'production',prod):
                with self.assertRaisesRegex(ValueError,error):
                    checked_generate(self.path,load)

    def test_transport_orders_one_empty_sapc_to_the_river_mouth(self):
        single,boat = configure('shipyard'),configure('transport')
        baseline,_,_ = checked_generate(self.path,single)
        m,paths,times = checked_generate(self.path,boat)
        self.assertFalse(paths or times or boat.naval_guards or boat.naval_island)
        self.assertEqual(boat.production,replace(single.production,assaults=(
            replace(single.production.assaults[0],name='Empty transport',force=((1,'SAPC'),),target=None),)))
        self.assertEqual(m.tiles,baseline.tiles)
        for section in ('Structures','Units','Infantry','Waypoints','Russians House'):
            self.assertEqual(m.sec[section],baseline.sec[section])
        sec = sections(m)
        key, = sec('TeamTypes').values()
        team = sec(key)
        self.assertEqual((team['Full'],team['Autocreate'],team['Waypoint']),('no','yes','M'))
        for part,steps in [('TaskForce',['1,SAPC']),('Script',['3,12'])]:
            self.assertEqual([v for i,v in sec(team[part]).items() if i.isdigit()],steps)
        script = team['Script']
        for step in ('0,1','14,0','8,2'):
            with self.subTest(step=step),patch.dict(m.sec,{script:m.sec[script]+f'\n1={step}'}):
                with self.assertRaisesRegex(ValueError,'bad production attack target'):
                    boat.validator(m,LAB)
        with patch.dict(m.sec,{'SAPC':'Passengers=20'}):
            with self.assertRaisesRegex(ValueError,'naval rule override'):
                boat.validator(m,LAB)
        with patch.object(boat,'defenses',tuple(s for s in boat.defenses if s[0]!='NAYARD')):
            with self.assertRaisesRegex(ValueError,'lacks NAYARD for SAPC'):
                checked_generate(self.path,boat)

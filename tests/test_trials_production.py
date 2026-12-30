"""通用试验场 · 重建、复产与编队"""

from unittest.mock import patch

from ra2map.terrain import box
from missions.checks import sections, trigger_tables
from missions.pipeline import checked_generate, verify
from missions.registry import LAB
from missions.trials import configure
from tests.trial_support import TrialTestCase


class ProductionTrialTest(TrialTestCase):
    def test_power_loss_only_destroys_the_reactor_and_keeps_the_exercise_running(self):
        trial = configure('power')
        m,paths,times = checked_generate(self.path,trial)
        sec = sections(m)
        self.assertFalse(paths or times or sec('TeamTypes'))
        red = 'Russians House'
        sites = {n:(p,row[6]) for k,h,n,p,row in m.objects if k=='Structures' and h==red}
        self.assertEqual(set(sites),{'NACNST','NANRCT','NATECH'})
        self.assertFalse(any(h==red and k!='Structures' for k,h,_,_,_ in m.objects))
        self.assertEqual((sec(red)['Credits'],sec(red)['NodeCount']),('1000','1'))
        (x,y),tag = sites['NANRCT']
        self.assertEqual(sec(red)['000'],f'NANRCT,{x},{y}')
        self.assertEqual(sites['NATECH'][1],'None')
        triggers,_,events,actions,bound,modes = trigger_tables(sec)
        loss,end = bound[tag],bound[sites['NACNST'][1]]
        self.assertEqual((triggers[loss].split(',')[0],modes[loss],events[loss]),
                         ('Russians','0',[('13','0','180')]))
        self.assertEqual(actions[loss],[('32','0','0','0','0','0','0','A')])
        self.assertEqual(events[end],[('48','0','0')])
        self.assertEqual(actions[end][0][:3],('56','0','0'))
        self.assertEqual(sum(a[0]=='32' for ops in actions.values() for a in ops),1)
        self.assertFalse(any(a[0] in ('4','7','54','80') for ops in actions.values() for a in ops))
        self.assertEqual(configure().goals.destroy[0][:2],('NANRCT',7))

    def test_power_trial_rejects_a_missing_lab_or_modified_power_rules(self):
        trial = configure('power')
        m,_,_ = checked_generate(self.path,trial)
        for site,rule in [('NANRCT','Prerequisite=NACNST'),('NANRCT','Power=0'),('NATECH','Power=0')]:
            with self.subTest(site=site,rule=rule),patch.dict(m.sec,{site:m.sec[site]+'\n'+rule}):
                with self.assertRaisesRegex(ValueError,'power trial rule override'):
                    trial.validator(m,LAB)
        with patch.object(trial,'defenses',tuple(site for site in trial.defenses if site[0]!='NATECH')):
            with self.assertRaisesRegex(ValueError,'power trial needs a Soviet lab'):
                checked_generate(self.path,trial)

    def test_rebuild_destroys_only_the_original_factory_and_keeps_tank_orders(self):
        cls = configure('rebuild')
        m,paths,_ = checked_generate(self.path,cls)
        sec = sections(m)
        self.assertFalse(paths)
        red = 'Russians House'
        self.assertEqual(sec(red)['Credits'],'1000')
        self.assertEqual(sec(red)['NodeCount'],'1')
        (p,tag), = [(pos,row[6]) for kind,h,n,pos,row in m.objects
                    if kind=='Structures' and h==red and n=='NAWEAP']
        self.assertEqual(sec(red)['000'],f'NAWEAP,{p[0]},{p[1]}')
        self.assertIn(m.wp[8],box(*p,4,4))
        self.assertEqual([n for k,h,n,_,_ in m.objects if h==red and k!='Structures'],['HARV','HARV'])
        _,_,events,actions,bound,modes = trigger_tables(sec)
        loss = bound[tag]
        self.assertEqual((modes[loss],events[loss]),('0',[('13','0','180')]))
        self.assertEqual(actions[loss],[('32','0','0','0','0','0','0','A')])
        self.assertEqual(sum(a[0]=='32' for ops in actions.values() for a in ops),1)
        self.assertFalse(any(a[0] in ('7','54','80') for ops in actions.values() for a in ops))
        first, = [k for k,ops in actions.items() if ops[0][0]=='4' and len(ops)==2]
        build,enable = actions[first]
        loop = enable[2]
        self.assertEqual((events[first],events[loop]),([('13','0','60')],[('13','0','180')]))
        self.assertEqual((modes[loop],actions[loop]),('2',[build]))
        self.assertEqual(list(sec('TeamTypes').values()),[build[2]])
        self.assertEqual(sec(sec(build[2])['TaskForce'])['0'],'1,HTNK')

    def test_powercombo_loses_both_buildings_and_keeps_the_rebuild_order_loop(self):
        baseline,_,_ = checked_generate(self.path,configure('rebuild'))
        m,paths,times = checked_generate(self.path,configure('powercombo'))
        sec = sections(m)
        red = 'Russians House'
        self.assertFalse(paths or times)
        self.assertEqual((sec(red)['NodeCount'],sec(red)['000'],sec(red)['001']),
                         ('2','NANRCT,50,35','NAWEAP,36,49'))
        tags = {n:row[6] for k,h,n,_,row in m.objects if k=='Structures' and h==red}
        self.assertEqual(set(tags),{'NACNST','NANRCT','NAHAND','NAWEAP','NAREFN','NATECH'})
        self.assertEqual([n for k,h,n,_,_ in m.objects if h==red and k!='Structures'],['HARV','HARV'])
        _,_,events,actions,bound,modes = trigger_tables(sec)
        losses = {bound[tags[n]] for n in ('NANRCT','NAWEAP')}
        self.assertEqual(len(losses),2)
        self.assertEqual(losses,{k for k,ops in actions.items() if any(a[0]=='32' for a in ops)})
        for key in losses:
            self.assertEqual((modes[key],events[key]),('0',[('13','0','180')]))
            self.assertEqual(actions[key],[('32','0','0','0','0','0','0','A')])
        end = bound[tags['NACNST']]
        self.assertEqual((events[end],actions[end][0][0]),([('48','0','0')],'56'))
        self.assertFalse(any(a[0] in ('7','54','80') for ops in actions.values() for a in ops))
        # Preserve the production requests, unit composition and route from the single-loss trial.
        for key in ('Units','TeamTypes','TaskForces','ScriptTypes'):
            self.assertEqual(m.sec[key],baseline.sec[key])
        team, = sec('TeamTypes').values()
        for key in (team,sec(team)['TaskForce'],sec(team)['Script']):
            self.assertEqual(m.sec[key],baseline.sec[key])
        def requests(table):
            _,_,events,actions,_,modes = trigger_tables(table)
            return {k:(events[k],ops,modes[k]) for k,ops in actions.items() if ops[0][0]=='4'}
        self.assertEqual(requests(sec),requests(sections(baseline)))

    def test_powercombo_rejects_reversed_nodes_staggered_loss_and_factory_override(self):
        trial = configure('powercombo')
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        _,_,_,_,bound,_ = trigger_tables(sec)
        tag, = [row[6] for _,_,name,_,row in m.objects if name=='NAWEAP']
        original = self.path.read_bytes()
        for before,after,error in [
            ('000=NANRCT,50,35\n001=NAWEAP,36,49','000=NAWEAP,36,49\n001=NANRCT,50,35','dependency order'),
            (bound[tag]+'=1,13,0,180',bound[tag]+'=1,13,0,181','trigger payload')]:
            with self.subTest(change=before):
                content = original.replace(b'\r\n',b'\n')
                self.assertEqual(content.count(before.encode()),1)
                self.path.write_bytes(content.replace(before.encode(),after.encode()))
                with self.assertRaisesRegex(ValueError,error):
                    verify(self.path,trial)
        with patch.dict(m.sec,{'NAWEAP':'Prerequisite=NACNST'}):
            with self.assertRaisesRegex(ValueError,'power trial rule override'):
                trial.validator(m,LAB)

    def test_tempo_only_shortens_repeat_after_removing_factory_loss(self):
        baseline,trial = configure('rebuild'),configure('tempo')
        with patch.object(baseline,'defense_loss_times',{}):
            checked_generate(self.path,baseline)
        original = self.path.read_bytes().splitlines()[1:]
        with self.assertRaisesRegex(ValueError,'wrong production timing'):
            verify(self.path,trial)
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        _,_,events,actions,_,modes = trigger_tables(sec)
        self.assertFalse(any(a[0] in ('7','32','54','80') for ops in actions.values() for a in ops))
        first, = [k for k,ops in actions.items() if ops[0][0]=='4' and len(ops)==2]
        build,enable = actions[first]
        loop = enable[2]
        self.assertEqual((modes[first],modes[loop],actions[loop]),('0','2',[build]))
        self.assertEqual(events[first],[('13','0','60')])
        self.assertEqual(events[loop],events[first])
        self.assertEqual(list(sec('TeamTypes').values()),[build[2]])
        self.assertEqual(sec(sec(build[2])['TaskForce'])['0'],'1,HTNK')
        old = f'{loop}=1,13,0,180'.encode()
        original[original.index(old)] = f'{loop}=1,13,0,60'.encode()
        self.assertEqual(self.path.read_bytes().splitlines()[1:],original)

    def test_tempo40_changes_only_the_repeat_interval(self):
        baseline,trial = configure('tempo'),configure('tempo40')
        m,_,_ = checked_generate(self.path,baseline)
        _,_,events,actions,_,modes = trigger_tables(sections(m))
        loop, = [k for k,ops in actions.items() if modes[k]=='2' and ops[0][0]=='4']
        self.assertEqual(events[loop],[('13','0','60')])
        expected = self.path.read_bytes().splitlines()[1:]
        expected[expected.index(f'{loop}=1,13,0,60'.encode())] = f'{loop}=1,13,0,40'.encode()
        with self.assertRaisesRegex(ValueError,'wrong production timing'):
            verify(self.path,trial)
        checked_generate(self.path,trial)
        self.assertEqual(self.path.read_bytes().splitlines()[1:],expected)
        with self.assertRaisesRegex(ValueError,'wrong production timing'):
            verify(self.path,baseline)

    def test_trio_requests_one_three_tank_team_at_the_same_average_rate(self):
        self.check_tank_team('tempo40',1,'trio',3)

    def test_six_doubles_team_size_and_period_without_changing_the_route(self):
        self.check_tank_team('trio',3,'six',6)

    def test_mixed_adds_one_flak_track_to_the_same_factory_team(self):
        self.check_mixed_team('trio','mixed',3,3,1)

    def test_mixed6_replaces_two_rhinos_without_changing_the_six_vehicle_schedule(self):
        self.check_mixed_team('six','mixed6',6,4,2)

    def test_heavy6_only_changes_the_force_after_adding_the_battle_lab(self):
        baseline = configure('mixed6',('NATECH',))
        trial = configure('heavy6')
        checked_generate(self.path,baseline)
        expected = self.path.read_bytes().splitlines()[1:]
        start = expected.index(b'0=4,HTNK')
        self.assertEqual(expected[start+1],b'1=2,HTK')
        expected[start:start+2] = [b'0=2,APOC',b'1=3,HTNK',b'2=1,HTK']
        m,paths,_ = checked_generate(self.path,trial)
        self.assertFalse(paths)
        self.assertEqual(self.path.read_bytes().splitlines()[1:],expected)
        buildings = [n for k,h,n,_,_ in m.objects if k=='Structures' and h=='Russians House']
        self.assertEqual((buildings.count('NAWEAP'),buildings.count('NATECH')),(1,1))
        with self.assertRaisesRegex(ValueError,'wrong assault composition'):
            verify(self.path,baseline)
        with patch.object(trial,'defenses',tuple(site for site in trial.defenses if site[0]!='NATECH')):
            with self.assertRaisesRegex(ValueError,'lacks NATECH for APOC'):
                checked_generate(self.path,trial)

    def test_dual6_adds_one_factory_and_node_to_the_same_house_without_extra_orders(self):
        baseline,trial = configure('heavy6'),configure('dual6')
        checked_generate(self.path,baseline)
        with self.assertRaisesRegex(ValueError,'wrong AI equipment'):
            verify(self.path,trial)
        expected = self.path.read_bytes().splitlines()[1:]
        expected[expected.index(b'NodeCount=1')] = b'NodeCount=2'
        expected.insert(expected.index(b'000=NAWEAP,36,49')+1,b'001=NAWEAP,42,55')
        # Adding a Soviet building shifts only the neutral oil well's row number.
        factory, = [line for line in expected if b'=Russians House,NAWEAP,' in line]
        well, = [line for line in expected if b'=Neutral House,CAOILD,' in line]
        idx = expected.index(well)
        key,oil = well.split(b'=',1)
        expected[idx:idx+1] = [key+b'='+factory.split(b'=',1)[1].replace(b',36,49,',b',42,55,'),
                               str(int(key)+1).encode()+b'='+oil]
        m,_,_ = checked_generate(self.path,trial)
        self.assertEqual(self.path.read_bytes().splitlines()[1:],expected)
        with self.assertRaisesRegex(ValueError,'wrong AI equipment'):
            verify(self.path,baseline)
        with self.assertRaisesRegex(ValueError,'NADEPT pad'):
            configure('dual6',('NADEPT',))
        for p in ((40,50),(46,56)):
            with patch.dict(m.terrain,{p:'TREE06'}):
                with self.assertRaisesRegex(ValueError,'blocked factory route'):
                    trial.validator(m,LAB)

    def test_split4_owns_independent_bases_and_meets_at_the_same_bridge(self):
        trial,m,teams = self.check_split_bases('split4',160)
        sec = sections(m)
        for country,wp in (('Russians',1),('Arabs',23)):
            team = sec(teams[country])
            force,script = sec(team['TaskForce']),sec(team['Script'])
            self.assertEqual((force['0'],force['1']),('3,HTNK','1,HTK'))
            self.assertEqual([script[str(i)] for i in range(3)],[f'3,{wp}','3,19','0,1'])
        with patch.dict(m.terrain,{(45,60):'TREE06'}):
            with self.assertRaisesRegex(ValueError,'north rally'):
                trial.validator(m,LAB)

    def check_mixed_team(self,previous,case,old_count,rhinos,flak):
        baseline,trial = configure(previous),configure(case)
        period = 40*(rhinos+flak)
        checked_generate(self.path,baseline)
        expected = self.path.read_bytes().splitlines()[1:]
        m,paths,_ = checked_generate(self.path,trial)
        self.assertFalse(paths)
        sec = sections(m)
        _,_,events,actions,_,modes = trigger_tables(sec)
        team, = sec('TeamTypes').values()
        data = sec(team)
        force = sec(data['TaskForce'])
        self.assertEqual((force['0'],force['1']),(f'{rhinos},HTNK',f'{flak},HTK'))
        self.assertEqual((data['Full'],data['Max'],data['Autocreate']),('no','2','yes'))
        script = sec(data['Script'])
        self.assertEqual([script[str(i)] for i in range(3)],['3,1','3,19','0,1'])
        first, = [k for k,ops in actions.items() if ops[0][0]=='4' and modes[k]=='0']
        build,enable = actions[first]
        loop = enable[2]
        self.assertEqual((build[2],actions[loop],modes[loop]),(team,[build],'2'))
        self.assertEqual((events[first],events[loop]),([('13','0','60')],[('13','0',str(period))]))

        # Only change the repeat interval if the number of vehicles changed.
        i = expected.index(f'0={old_count},HTNK'.encode())
        expected[i:i+1] = [f'0={rhinos},HTNK'.encode(),f'1={flak},HTK'.encode()]
        if old_count!=rhinos+flak:
            expected[expected.index(f'{loop}=1,13,0,{40*old_count}'.encode())] = f'{loop}=1,13,0,{period}'.encode()
        original = self.path.read_bytes()
        self.assertEqual(original.splitlines()[1:],expected)
        for old,new,message in [(f'1={flak},HTK'.encode(),f'1={flak},HTNK'.encode(),'wrong assault composition'),
                                (b'Full=no',b'Full=yes','factory recruitment settings')]:
            with self.subTest(change=old):
                self.path.write_bytes(original.replace(old,new,1))
                with self.assertRaisesRegex(ValueError,message):
                    verify(self.path,trial)

    def check_tank_team(self,previous,old_count,case,count):
        baseline,trial = configure(previous),configure(case)
        checked_generate(self.path,baseline)
        expected = self.path.read_bytes().splitlines()[1:]
        with self.assertRaisesRegex(ValueError,'wrong production timing'):
            verify(self.path,trial)
        m,paths,_ = checked_generate(self.path,trial)
        self.assertFalse(paths)
        sec = sections(m)
        _,_,events,actions,_,modes = trigger_tables(sec)
        team, = sec('TeamTypes').values()
        force = sec(sec(team)['TaskForce'])
        self.assertEqual([v for k,v in force.items() if k.isdigit()],[f'{count},HTNK'])
        loop, = [k for k,ops in actions.items() if modes[k]=='2' and ops[0][0]=='4']
        self.assertEqual(actions[loop][0][2],team)
        self.assertEqual(events[loop],[('13','0',str(40*count))])
        self.assertEqual(trial.production.assaults[0].period*old_count,
                         baseline.production.assaults[0].period*count)
        expected[expected.index(f'0={old_count},HTNK'.encode())] = f'0={count},HTNK'.encode()
        expected[expected.index(f'{loop}=1,13,0,{40*old_count}'.encode())] = f'{loop}=1,13,0,{40*count}'.encode()
        self.assertEqual(self.path.read_bytes().splitlines()[1:],expected)
        with patch.dict(m.overlay,{m.wp[1]:(102,0)}):
            with self.assertRaisesRegex(ValueError,'north rally'):
                trial.validator(m,LAB)

    def test_rebuild_rejects_bad_funds_site_timer_or_shared_tag(self):
        cls = configure('rebuild')
        m,_,_ = checked_generate(self.path,cls)
        original = self.path.read_bytes()
        rows = {n:','.join(row) for k,h,n,_,row in m.objects if k=='Structures' and h=='Russians House'}
        tag = rows['NAWEAP'].split(',')[6]
        loss = sections(m)('Tags')[tag].split(',')[2]
        for old,new,error in [
            ('Credits=1000','Credits=400','inactive factory owner'),
            ('000=NAWEAP,36,49','000=NAWEAP,36,48','base node'),
            (loss+'=1,13,0,180',loss+'=1,13,0,10','trigger payload'),
            (rows['NAWEAP'],rows['NAWEAP'].replace(tag,'None'),'missing timed building loss tag'),
            (rows['NACNST'],rows['NACNST'].replace(',None,',f',{tag},',1),'shared timed building loss tag')]:
            with self.subTest(change=old):
                self.assertEqual(original.count(old.encode()),1)
                self.path.write_bytes(original.replace(old.encode(),new.encode()))
                with self.assertRaisesRegex(ValueError,error):
                    verify(self.path,cls)

"""South Bay patrols, coastal factory queues and responses to a breach."""

from contextlib import redirect_stderr, redirect_stdout
from collections import Counter
from fractions import Fraction
from io import StringIO
from itertools import product
from math import lcm
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from missions import attack_audit as audit
from missions import factory_audit as factory
from missions import sortie_report
from missions.pipeline import checked_generate, verify
from missions.registry import lookup
from missions.simulation.orders import times
from missions.validators.common import sections
from ra2map.terrain import xy


class PatrolAuditTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = lookup(1,'rich-defense')
        with TemporaryDirectory() as tmp:
            cls.map,_,_ = checked_generate(Path(tmp)/cls.spec.filename,cls.spec.cls)

    def test_escort_comparison_preserves_every_order_and_all_other_sentries(self):
        control = self.spec.cls
        candidate = lookup(1,'rich-escort').cls
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/self.spec.filename
            checked_generate(path,control)
            before = path.read_bytes()
            # The control has no extra rear wells. Compare the armor independently.
            with patch.object(candidate,'player_oil',()), self.assertRaisesRegex(ValueError,'armor recruitment'):
                verify(path,candidate)
            mission,_,_ = checked_generate(path,candidate)
            after = path.read_bytes()
            with self.assertRaisesRegex(ValueError,'armor recruitment'):
                verify(path,control)
            wells = {p:(h,row[6]) for _,h,n,p,row in mission.objects if n=='CAOILD'}
            self.assertEqual(len(wells),14)
            self.assertEqual(set(wells.values()),{('Neutral House','None')})
            rear = {xy(u,v,mission.w) for u,v in candidate.player_oil}
            self.assertEqual(len(rear),8)
            self.assertTrue(rear<=wells.keys())
            x,y = min(rear)
            well = f'Neutral House,CAOILD,256,{x},{y},64,None'.encode()
            for changed in (well.replace(b'Neutral',b'Alliance'),well.replace(b'None',b'02000300')):
                path.write_bytes(after.replace(well,changed,1))
                with self.assertRaisesRegex(ValueError,'oil derricks must start neutral'):
                    verify(path,candidate)
        # Exclude only the added structures. All trigger and order bytes must match.
        for key,row in sections(mission)('Structures').items():
            fields = row.split(',')
            if fields[1]=='CAOILD' and tuple(map(int,fields[3:5])) in rear:
                after = after.replace(f'{key}={row}\n'.encode(),b'',1)
        changes = Counter()
        for old,new in zip(before.replace(b'; South Bay | rich-defense',b'; South Bay | rich-escort',1)
                              .splitlines(keepends=True),after.splitlines(keepends=True),strict=True):
            if old==new:
                continue
            self.assertTrue(old.rstrip().endswith(b',1,0'))
            self.assertEqual(new,old.rstrip()[:-3]+b'0,0'+old[len(old.rstrip()):])
            house,kind,*_ = old.decode().split('=',1)[1].split(',')
            changes[house,kind]+=1
        self.assertEqual(changes,{('Arabs House','HTK'):3,('Confederation House','HTK'):3,
                                  ('Russians House','APOC'):3})

    def test_no_surviving_defenders_can_trigger_an_infinite_queue(self):
        cls = self.spec.cls
        breaches = {wp:0 for wp in cls.perimeter_patrols}
        orders = list(audit.read_orders(self.map,cls,600,breaches=breaches))
        guards = [o for o in orders if o.role=='补防']
        self.assertEqual(len(guards),33)
        self.assertTrue(all(o.period is None for o in guards))
        self.assertEqual(sum(o.first is None for o in guards),9)
        def slots(o):
            return sum(int(row.split(',')[0]) for row in o.force)
        self.assertEqual(sum(map(slots,guards)),131)
        for horizon in (8000,16000,32000):
            self.assertEqual(sum(len(times(o,horizon))*slots(o) for o in guards),95)
        self.assertEqual(len({o.script[0] for o in guards}),33)
        self.assertEqual(sum(o.force==('4,E2','2,FLAKT') for o in guards),12)
        self.assertTrue(all(any(o.name==name and o.period for o in orders)
                            for name in ('West armor','East armor','North heavy','North air')))

    def test_alarm_enables_separate_patrol_even_after_direct_reinforcement(self):
        idle = list(audit.read_orders(self.map,self.spec.cls))
        patrols = [o for o in idle if o.name.startswith('Perimeter patrol ')]
        self.assertEqual(len(patrols),6)
        self.assertTrue(all(not times(o,10000) for o in patrols))
        orders = list(audit.read_orders(self.map,self.spec.cls,breaches={14:3000,17:3000,24:3600}))
        by_name = {o.name:o for o in orders}
        intercept = by_name['Intercept 14']
        self.assertEqual((intercept.force,list(times(intercept,5000))),(('4,HTNK',),[3000]))
        patrol = by_name['Perimeter patrol 14']
        self.assertEqual((patrol.force,list(times(patrol,32000))),(('3,HTNK',),[3180]))
        self.assertNotIn('Intercept 17',by_name)
        north = by_name['Perimeter patrol 17']
        self.assertEqual((north.force,north.first,north.period),(('2,TTNK',),3220,None))
        dogs = by_name['Perimeter patrol 24']
        self.assertEqual(dogs.sites,{'NAHAND'})
        self.assertEqual(audit.budget([dogs],3839,399),({},None))
        self.assertEqual(audit.budget([dogs],3840,399),({'补防':400},3840))
        self.assertNotIn(dogs,factory.factories(orders)[dogs.owner])

    def test_readback_reports_correct_queue_and_rejects_inland_shore_loss(self):
        args = ['1','--variant','rich-defense','--published','--queue','--trips','180','130',
                '--react-at','3000','--react-line','24','--lab-at','600','--until','4300']
        with patch.object(audit,'verify_published',return_value=(self.map,[],[])), redirect_stdout(StringIO()) as out:
            audit.main(args)
        self.assertIn('Perimeter patrol 24  单次 3240  编制 2,DOG',out.getvalue())
        with redirect_stderr(StringIO()),self.assertRaises(SystemExit):
            audit.main([*args,'--loss-at','3300'])


class CoastalAuditTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mission = lookup(1,'rich-assault').cls
        with TemporaryDirectory() as tmp:
            cls.map,_,_ = checked_generate(Path(tmp)/'all01t.map',cls.mission)

    def scenario(self,line,at=3000):
        orders = list(audit.read_orders(self.map,self.mission,600,breaches={line:at}))
        return audit.resolve_trips(self.map,self.mission,orders,(180,130))[0]

    def test_north_triplets_recompute_both_followups_without_changing_the_coasts(self):
        orders = list(audit.read_orders(self.map,self.mission,403,breaches={14:2289}))
        notes,queue = audit.northern_batches(self.map,self.mission,orders,(113,119),5000)
        self.assertEqual(notes,[(1475,113,'Heavy follow 1',1648),(2195,119,'Heavy follow 2',2374)])
        self.assertTrue(all(o.owner=='Russians' for o,*_ in queue))
        self.assertEqual([(tick,start,end) for o,tick,start,end in queue
                          if o.name.startswith('Heavy follow')],
                         [(24720,24720,26138),(35610,36010,37428)])
        self.assertEqual((len(queue),sum(start-tick for _,tick,start,_ in queue)),(21,400))
        # First and last possible successful arrival, with each relevant air slot or no lab.
        for lab in (None,0,403,600):
            plan = list(audit.read_orders(self.map,self.mission,lab))
            for trips in ((0,0),(159,0),(159,159),(180,119)):
                notes,queue = audit.northern_batches(self.map,self.mission,plan,trips,2500)
                heavy = [(tick,end) for o,tick,_,end in queue if o.name.startswith('Heavy follow')]
                if trips[0]>160:
                    self.assertEqual(notes[0][2],'V3 fallback 1')
                    self.assertEqual(len(heavy),1)
                else:
                    self.assertGreaterEqual(heavy[1][0]-heavy[0][1],6997)

    def test_replay_requires_matching_scout_scripts_and_escort_forces(self):
        sec = sections(self.map)
        rules = {}
        for key in sec('TeamTypes').values():
            team = sec(key)
            force = sec(team['TaskForce'])
            script = sec(team['Script'])
            members = ' '.join('×'.join(reversed(force[str(i)].split(',')))
                               for i in range(6) if str(i) in force)
            steps = '→'.join(script[str(i)] for i in range(50) if str(i) in script)
            rules[key] = f'{members} 脚本 {team["Script"]} [{steps}]'
        expected = sortie_report.definitions(self.map,self.mission,rules)
        self.assertEqual(expected['03030018'],('East escort','Confederation',{'HTNK':3,'HTK':1}))
        self.assertNotIn('03030028',expected)
        for key in ('03030022','03030018'):
            with patch.dict(rules,{key:rules[key][:-2]}),self.assertRaisesRegex(ValueError,key):
                sortie_report.definitions(self.map,self.mission,rules)

    def test_sortie_changes_only_the_original_28_vehicle_flags(self):
        spec = lookup(1,'rich-sortie')
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/spec.filename
            other = checked_generate(path,spec.cls)[0]
            with self.assertRaisesRegex(ValueError,'armor recruitment'):
                verify(path,self.mission)
            after = path.read_bytes().splitlines(keepends=True)
            checked_generate(path,self.mission)
            with self.assertRaisesRegex(ValueError,'armor recruitment'):
                verify(path,spec.cls)
            before = path.read_bytes().splitlines(keepends=True)
        changed = Counter()
        for old,new in zip(before,after,strict=True):
            if old == new:
                continue
            if old.startswith(b'; South Bay |'):
                self.assertEqual(new,old.replace(b'rich-assault',b'rich-sortie'))
                continue
            self.assertTrue(old.rstrip().endswith(b',1,0'))
            self.assertEqual(new,old.rstrip()[:-3]+b'0,0'+old[len(old.rstrip()):])
            side,unit,*_ = old.decode().split('=',1)[1].split(',')
            changed[side.split()[0],unit] += 1
        self.assertEqual(changed,{('Arabs','HTNK'):5,('Arabs','HTK'):3,
                                  ('Confederation','HTNK'):5,('Confederation','HTK'):3,
                                  ('Russians','HTNK'):8,('Russians','HTK'):1,('Russians','APOC'):3})
        self.assertEqual(list(audit.read_orders(other,spec.cls,600,breaches={14:3000})),
                         list(audit.read_orders(self.map,self.mission,600,breaches={14:3000})))
        with patch.object(audit,'report') as report, redirect_stdout(StringIO()):
            audit.main(['1','--variant','rich-sortie','--trips','130','130','--until','5000',
                        '--react-at','2200','--react-line','14','--loss-at','3000'])
            self.assertEqual(report.call_args.args,(spec,))

    def test_factory_teams_cannot_take_each_others_members(self):
        # The original 5-tank attacks and infantry let a later guard take their members.
        # Check the file independently of the production configuration.
        sec = sections(self.map)
        teams = {sec(key)['Name']:key for key in sec('TeamTypes').values()
                 if sec(key)['Autocreate']=='yes' and sec(key)['House'] in self.mission.enemy_countries}
        for label in ('West armor','East armor','West infantry','East infantry',
                      'West armor post','East armor post','Lab sentries','HQ sentries',
                      'Counter raid 14','Intercept 14','Mine relief 18'):
            self.assertIn(label,teams)
        for name,key in teams.items():
            self.assertEqual((sec(key)['Recruiter'],sec(key)['AreTeamMembersRecruitable']),('no','no'),name)
        infantry = [row for kind,h,n,p,row in self.map.objects if kind=='Infantry'
                    and h.removesuffix(' House') in self.mission.enemy_countries and n in ('E2','FLAKT')]
        self.assertEqual(len(infantry),70)
        self.assertTrue(all(row[-2:]==['0','0'] for row in infantry))
        for name,flag in (('East armor','AreTeamMembersRecruitable'),('West armor post','Recruiter')):
            key = teams[name]
            with self.subTest(name=name), patch.dict(self.map.sec,{key:self.map.sec[key].replace(
                    flag+'=no',flag+'=yes')}):
                with self.assertRaisesRegex(ValueError,'factory recruitment|permits transfers'):
                    self.mission.validator(self.map,lookup(1,'rich-assault'))

    def test_waiting_for_relief_does_not_require_taking_a_team_member(self):
        groups = factory.factories(audit.read_orders(self.map,self.mission,403))
        for owner,first in (('Arabs',761),('Confederation',0)):
            group = groups[owner]
            waits,attack = factory.role_waits(group,1200,True)
            self.assertEqual((attack,waits['进攻']),(first,first))
            self.assertEqual(sum(waits.values()),factory.pressure(group,1200,True).wait)
            self.assertIsNone(factory.role_waits(group,1000,True)[1])
        group = factory.factories(self.scenario(14))['Arabs']
        waits,_ = factory.role_waits(group,4300,True)
        self.assertGreater(waits['支援'],0)
        self.assertEqual(sum(waits.values()),factory.pressure(group,4300,True).wait)

    def test_responding_base_retains_its_own_queue(self):
        for line,owner,other in ((14,'Arabs','Confederation'),(15,'Confederation','Arabs')):
            orders = self.scenario(line)
            groups = factory.factories(orders)
            self.assertIn(f'Intercept {line}',{o.name for o in groups[owner]})
            self.assertIn(f'Counter raid {line} follow',{o.name for o in groups[other]})
            self.assertEqual(sum(o.stop is not None for o in orders),1)
            intact = audit.response_timing(groups,line,8600)
            damaged = audit.response_timing(groups,line,8600,factory.FactoryLoss(3000))
            intercept = f'Intercept {line}'
            if line==14:
                self.assertEqual(intact,{'Intercept 14':(3000,3001,3059),
                                         'Counter raid 14':(3000,3059,3117),
                                         'Counter raid 14 follow':(3720,3721,3779)})
            self.assertGreater(damaged.pop(intercept)[2],intact.pop(intercept)[2])
            self.assertEqual(intact,damaged)
            self.assertNotIn(f'Counter raid {line} follow',audit.response_timing(groups,line,3719))

    def test_breach_timing_changes_completion_and_recurring_collisions(self):
        for line in (14,15):
            same = clashes = guards = 0
            for t in range(3000,3720):
                orders = self.scenario(line,t)
                groups = factory.factories(orders)
                times = audit.response_timing(groups,line,t+720)
                same += times[f'Intercept {line}'][2] == times[f'Counter raid {line}'][2]
                follow = next(o for o in orders if o.name==f'Counter raid {line} follow')
                peers = [o for o in groups[follow.owner] if o is not follow
                         and audit.first_overlap(o,follow) is not None]
                clashes += bool(peers)
                guards += any(o.role=='补防' for o in peers)
            self.assertEqual((same,clashes,guards),(345,28,24))

    def test_recurring_demand_matches_complete_cycles_after_handoffs(self):
        for line in (14,15):
            groups = factory.factories(self.scenario(line))
            for group,dual in product(groups.values(),(False,True)):
                cycle = lcm(*(o.period for o in group if o.period))
                busy = factory.pressure(group,5000+cycle,dual).busy - factory.pressure(group,5000,dual).busy
                load = factory.recurring_load(group,dual)
                self.assertEqual(load,Fraction(busy,cycle*factory.FRAMES))
                self.assertEqual(load<1,dual)
                self.assertLess(factory.recurring_load(group,dual,guards=False),1)
        no_air = factory.factories(audit.read_orders(self.map,self.mission))['Russians']
        self.assertLess(factory.recurring_load(no_air,False),1)

    def test_long_run_load_and_coastal_factory_losses_from_export(self):
        for line,owner,expected,peak,recovery in (
                (14,'Arabs',{8:719,9:1},(1,3),(123,404)),
                (15,'Confederation',{4:720},(2,2),(94,410))):
            group = factory.factories(self.scenario(line))[owner]
            losses = range(3000,3720)
            sustained = [factory.loss_impact(group,12900,factory.FactoryLoss(t)) for t in losses]
            self.assertEqual(Counter(r.intact-r.damaged for r in sustained),expected)
            repaired = [factory.loss_impact(group,12900,factory.FactoryLoss(t,t+720)) for t in losses]
            self.assertTrue(all(r.intact==r.damaged for r in repaired))
            gaps = [r.peak_gap for r in repaired]
            delays = [r.recovered-t-720 for t,r in zip(losses,repaired)]
            self.assertEqual((min(gaps),max(gaps)),peak)
            self.assertEqual((min(delays),max(delays)),recovery)
            without_guards = [o for o in group if o.role!='补防']
            light = [factory.loss_impact(without_guards,12900,factory.FactoryLoss(t)) for t in losses]
            self.assertEqual({r.intact-r.damaged for r in light},{1})

    def test_published_coastal_report_distinguishes_pending_and_recovered_orders(self):
        for line,owner in ((14,'Arabs'),(15,'Confederation')):
            output = StringIO()
            with redirect_stdout(output), patch.object(audit,'verify_published',return_value=(self.map,[],[])):
                audit.main(['1','--variant','rich-assault','--published','--lab-at','600',
                            '--trips','180','130','--react-at','3000','--react-line',str(line),
                            '--loss-at','3360','--restore-at','4080','--until','8600'])
            self.assertIn(f'{owner} 在 3360 拆掉一厂',output.getvalue())
            self.assertIn(f'Counter raid {line} follow  首单 3720',output.getvalue())
            self.assertNotIn('Counter raid 15 follow' if line==14 else 'Counter raid 14 follow',
                             output.getvalue())
            self.assertIn('重建后全部订单追平计时 '+('4450' if line==14 else '4456'),output.getvalue())
        output = StringIO()
        with redirect_stdout(output), patch.object(audit,'verify_published',return_value=(self.map,[],[])):
            audit.main(['1','--variant','rich-assault','--published','--react-at','1200',
                        '--react-line','14','--queue','--until','2000'])
        self.assertIn('Counter raid 14  1200 / 1206 / 1264',output.getvalue())
        self.assertIn('截至 2000 尚未到续攻首单 2640',output.getvalue())

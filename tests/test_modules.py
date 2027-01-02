"""A temporary new level exercises reusable features without importing either shipped map."""

from contextlib import redirect_stdout
from dataclasses import replace
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image
from missions.build import main
from missions.checks import sections, trigger_tables
from missions.core import Campaign
from missions.mechanics.coordination import AirPair
from missions.objectives import Objectives
from missions.pipeline import checked_generate, verify_published
from missions.production import Assault, Garrison, MinerRestock, Production
from missions.registry import MISSIONS, Variant


class Outpost(Campaign):
    number = 90
    title = '哨站测试'
    labels = {'NALASR':'机枪碉堡'}
    width, height, local = 44,48,(3,5,38,38)
    points = {0:(20,18),1:(20,27),7:(30,14),8:(14,18),98:(21,35),99:(22,35)}
    goals = Objectives(destroy=(('NALASR',7,'PostLost'),))
    base = (('GACNST',16,35),)
    defenses = (('NACNST',10,10),('NAWEAP',17,10),('NAHAND',24,10))
    scattered = 0


class ModulesTest(unittest.TestCase):
    def test_foundation_center_accepts_only_whole_game_cells(self):
        from ra2map.placement import anchor
        self.assertEqual(anchor('NASAM',78.5,100.5,168),(180,190))
        self.assertTrue(all(type(v) is int for v in anchor('NASAM',78.5,100.5,168)))
        with self.assertRaisesRegex(ValueError,'between map cells'):
            anchor('NASAM',78,100.5,168)

    def test_unit_half_steps_serialize_as_whole_game_cells(self):
        campaign = Outpost()
        campaign.unit(campaign.player,'MTNK',20.5,18.5)
        self.assertEqual(campaign.units[-1].split(',')[3:5],['40','42'])
        with self.assertRaisesRegex(ValueError,'between map cells'):
            campaign.unit(campaign.player,'MTNK',20,18.5)

    def test_air_clock_rejects_unsupported_orders_and_preserves_mean_period(self):
        air = Assault('Air',0,1890,1200,((1,'ZEP'),),target=2,needs_lab=True)
        armor = Assault('Column',0,1050,450,((4,'HTNK'),))
        pair = AirPair('Air','Column',140)
        clock = pair.resolve((air,armor))
        self.assertEqual(clock.starts(600),(2710,3610,4960))
        self.assertEqual(clock.cycle,len(clock.offsets)*air.period)
        for invalid in (replace(air,period=None),replace(air,needs_lab=False),
                        replace(air,period=300),replace(air,via=(1,))):
            with self.assertRaises(ValueError):
                pair.resolve((invalid,armor))
        for invalid in (replace(pair,lead=-1),replace(pair,lead=450),replace(pair,armor='Absent')):
            with self.assertRaises(ValueError):
                invalid.resolve((air,armor))

    def test_shifted_guard_starts_once_then_uses_the_original_period(self):
        guard = Garrison('Post',0,'NAHAND',((2,'E2'),),first_at=310,period=300)
        class Shift(Outpost):
            production = Production(guards=(guard,),miners_per_refinery=None)
        _,sec = self.export(Shift)
        tr,_,ev,ac,_,modes = trigger_tables(sec)
        keys = {row.split(',')[2]:k for k,row in tr.items()}
        start,loop = keys['Post relief'],keys['Post relief repeat']
        self.assertEqual((ev[start],ev[loop]),([('13','0','310')],[('13','0','300')]))
        self.assertEqual((modes[start],modes[loop]),('0','2'))
        self.assertEqual(ac[start][1][:3],('53','2',loop))
        self.assertEqual(ac[loop],ac[start][:1])
        for change in (dict(first_at=0),dict(once_at=30),dict(on_loss=('HTNK',1,2))):
            with self.assertRaisesRegex(ValueError,'first_at'):
                replace(guard,**change)

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.entry = Variant('default',Outpost,self.folder,filename='trial.map')
        registry = patch.dict(MISSIONS,{Outpost.number:{'default':self.entry}})
        registry.start()
        self.addCleanup(registry.stop)

    def export(self,cls):
        m,_,_ = checked_generate(self.folder/'test.map',cls)
        return m,sections(m)

    def test_armor_recruitment_only_overrides_the_named_vehicle_at_its_site(self):
        class Posts(Outpost):
            armor = (('HTNK',13,18),('HTNK',17,18))
            armor_recruitment = {armor[0]:(0,0)}
        m,_ = self.export(Posts)
        self.assertEqual([row[-2:] for _,_,n,_,row in m.objects if n=='HTNK'],[['0','0'],['1','0']])
        for site,flags in [(('APOC',13,18),(0,0)),(Posts.armor[0],(2,0)),(Posts.armor[0],(0,))]:
            with self.subTest(site=site,flags=flags), self.assertRaisesRegex(ValueError,'recruitment'):
                class InvalidPost(Posts):
                    armor_recruitment = {site:flags}
                self.export(InvalidPost)

    def test_armor_health_applies_only_to_the_selected_vehicle(self):
        class Posts(Outpost):
            armor = (('HTNK',13,18),('HTNK',17,18),('HTNK',20,18))
            armor_health = {armor[0]:1,armor[1]:256}
        m,_ = self.export(Posts)
        self.assertEqual([row[2] for _,_,n,_,row in m.objects if n=='HTNK'],['1','256','256'])
        for hp in (0,-1,257,True,147.5,'147'):
            with self.subTest(hp=hp), patch.object(Posts,'armor_health',{Posts.armor[0]:hp}):
                with self.assertRaisesRegex(ValueError,'initial health'):
                    self.export(Posts)
        with patch.object(Posts,'armor_health',{('HTNK',14,18):147}):
            with self.assertRaisesRegex(ValueError,'preplaced armor'):
                self.export(Posts)

    def test_armor_guard_assignment_is_per_vehicle_and_keeps_recruitment(self):
        class Posts(Outpost):
            armor = (('HTNK',13,18),('HTNK',17,18))
            armor_recruitment = {armor[0]:(0,0)}
            armor_on_guard = (armor[0],)
        m,_ = self.export(Posts)
        tanks = [(row[6],*row[-2:]) for _,_,n,_,row in m.objects if n=='HTNK']
        self.assertEqual(tanks,[('Guard','0','0'),('Area Guard','1','0')])
        class UnknownPost(Posts):
            armor_on_guard = (('APOC',13,18),)
        with self.assertRaisesRegex(ValueError,'Guard assignment'):
            self.export(UnknownPost)

    def test_one_file_level_and_commands(self):
        with redirect_stdout(StringIO()):
            main(['90','--probe'])
            main(['90','--suggest','NAFLAK','12','13'])
            main(['90','--add','NAFLAK','12','13'])
            self.assertFalse(list(self.folder.iterdir()))
            main(['90'])
            paths = {p.name:p.read_bytes() for p in self.folder.iterdir()}
            main(['90','--verify'])
            self.assertEqual(paths,{p.name:p.read_bytes() for p in self.folder.iterdir()})
        self.assertEqual(set(paths),{'manifest.json','trial.map','作战简报.png','preview.png','完整地图.png','地形与资源.png'})
        self.assertTrue(paths['trial.map'].startswith(Outpost.header.encode('ascii')))
        for p in self.folder.glob('*.png'):
            with Image.open(p) as im:
                im.verify()

    def test_published_preview_must_match_its_map(self):
        with redirect_stdout(StringIO()):
            main(['90'])
        spec = next(iter(MISSIONS[90].values()))
        (self.folder/'preview.png').write_bytes(b'other revision')
        with self.assertRaisesRegex(ValueError,'preview.png'):
            verify_published(spec)
        # Legacy folders without a manifest still receive normal map validation.
        (self.folder/'manifest.json').unlink()
        verify_published(spec)

    def test_new_level_has_no_implicit_teams_or_economy(self):
        m,sec = self.export(Outpost)
        self.assertEqual(sec('VariableNames'),{'0':'PostLost,0'})
        self.assertFalse(sec('TeamTypes'))
        self.assertTrue({'CellTags','ZEP','IQ','General'}.isdisjoint(m.sec))
        self.assertEqual(sec('Russians House')['NodeCount'],'0')

    def test_mine_guards_without_depots_or_alarms(self):
        class Mines(Outpost):
            production = Production(miners_per_refinery=2)
            mine_posts = {8:(Outpost.points[8],((13,15),(14,15)))}
        m,sec = self.export(Mines)
        self.assertNotIn('CellTags',m.sec)
        self.assertNotIn('ZEP',m.sec)
        self.assertEqual(sec('General'),{'HarvestersPerRefinery':'2'})
        self.assertEqual(sec('IQ')['Harvester'],'1')
        self.assertEqual(len(sec('TeamTypes')),1)
        self.assertIn('1,44,0,1',sec('Events').values())
        self.assertEqual(len([a for a in sec('Actions').values() if a.startswith('1,4,1,')]),1)

    def test_reserve_attack_requires_a_team_and_target_category(self):
        class Raid(Outpost):
            reserve_target = 3
        with self.assertRaisesRegex(ValueError,'reserve target'):
            self.export(Raid)
        Raid.reserve = (60,0,((1,'MTNK'),))
        Raid.approaches = {0:()}
        for value in (0,12,True,3.0):
            with self.subTest(value=value),patch.object(Raid,'reserve_target',value):
                with self.assertRaisesRegex(ValueError,'reserve target'):
                    self.export(Raid)

    def test_scripted_replacement_without_other_support(self):
        class Replace(Outpost):
            production = Production(miners_per_refinery=None)
            scripted_miners = True
            miner_rally = 8
            miners = ((13,15),(14,15))
        m,sec = self.export(Replace)
        self.assertTrue({'General','IQ','CellTags','ZEP'}.isdisjoint(m.sec))
        team, = sec('TeamTypes').values()
        self.assertEqual(sec(team)['Waypoint'],'I')
        self.assertEqual(sec(sec(team)['Script'])['0'],'11,10')
        self.assertEqual(sum(team in row for row in sec('Actions').values()),2)

    def test_stock_check_is_independent_of_initial_miners_and_other_orders(self):
        class Stock(Outpost):
            defenses = (*Outpost.defenses,('NAREFN',33,10))
            production = Production(miners_per_refinery=None,miner_restock=MinerRestock(8,1,450))
        m,sec = self.export(Stock)
        self.assertFalse(any(n=='HARV' for _,_,n,_,_ in m.objects))
        rule, = sec('AITriggerTypes').values()
        self.assertEqual(rule.split(',')[6],'01'+'0'*62)
        self.assertEqual(sec('General'),{'TeamDelays':'450,450,450'})
        self.assertEqual(len(sec('TeamTypes')),1)
        Stock.production = replace(Stock.production,miners_per_refinery=2)
        with self.assertRaisesRegex(ValueError,'one miner replacement'):
            self.export(Stock)

    def test_conditional_air_order_without_alarms(self):
        class Air(Outpost):
            air_alert = 8
            defenses = (*Outpost.defenses,('NATECH',33,9))
            production = Production(assaults=(
                Assault('Air',0,500,700,((1,'ZEP'),),needs_lab=True),
            ))
        m,sec = self.export(Air)
        self.assertNotIn('CellTags',m.sec)
        self.assertIn('ZEP',m.sec)
        self.assertEqual(sec('VariableNames')['1'],'AlliedLabSeen,0')
        self.assertIn('2,13,0,500,36,0,1',sec('Events').values())

    def test_war_factory_condition_applies_to_each_order_but_lab_only_to_first(self):
        class Conditional(Outpost):
            defenses = (*Outpost.defenses,('NATECH',33,9))
            production = Production(assaults=(
                Assault('Armor',0,60,None,((1,'HTNK'),),needs_war_factory=True),
                Assault('Air',0,500,700,((1,'ZEP'),),needs_lab=True,needs_war_factory=True),
            ))
        _,sec = self.export(Conditional)
        events = sec('Events').values()
        self.assertIn('2,13,0,60,32,0,14',events)
        self.assertIn('3,13,0,500,36,0,1,32,0,14',events)
        self.assertIn('2,13,0,700,32,0,14',events)

    def test_yard_loss_flag_is_shared_and_independent_of_lab_and_war_factory(self):
        class Conditional(Outpost):
            defenses = (*Outpost.defenses,('NATECH',33,9))
            production = Production(assaults=(
                Assault('Armor',0,60,None,((1,'HTNK'),),stop_on_allied_yard_loss=True),
                Assault('Air',0,500,700,((1,'ZEP'),),needs_lab=True,needs_war_factory=True,
                        stop_on_allied_yard_loss=True),
            ))
        _,sec = self.export(Conditional)
        self.assertEqual(sec('VariableNames'),{'0':'PostLost,0','1':'AlliedLabSeen,0','2':'AlliedYardLost,0'})
        events = list(sec('Events').values())
        self.assertEqual(events.count('1,57,0,23'),1)
        self.assertIn('2,13,0,60,37,0,2',events)
        self.assertIn('4,13,0,500,36,0,1,32,0,14,37,0,2',events)
        self.assertIn('3,13,0,700,32,0,14,37,0,2',events)

    def test_yard_loss_can_start_orders_without_an_order_that_stops(self):
        order = Assault('Follow up',0,60,360,((1,'HTNK'),),
                        start_after_allied_yard_loss=True,needs_war_factory=True)
        class FollowUp(Outpost):
            production = Production(assaults=(order,),miners_per_refinery=None)
        _,sec = self.export(FollowUp)
        self.assertEqual(sec('VariableNames')['1'],'AlliedYardLost,0')
        events = list(sec('Events').values())
        self.assertEqual(events.count('1,57,0,23'),1)
        self.assertIn('3,13,0,60,36,0,1,32,0,14',events)
        self.assertIn('2,13,0,360,32,0,14',events)
        with self.assertRaisesRegex(ValueError,'conflicting Allied yard loss'):
            replace(order,stop_on_allied_yard_loss=True)

    def test_arrival_is_shared_by_followers_and_only_gates_the_first_request(self):
        scout = Assault('Scout',0,30,None,((1,'HTNK'),),via=(0,1))
        follow = Assault('Support',0,60,360,((1,'HTNK'),),after_arrival_of=scout.name)
        class Advance(Outpost):
            production = Production(assaults=(follow,scout,replace(follow,name='Rear',first=90,period=None)),
                                    miners_per_refinery=None)
        _,sec = self.export(Advance)
        self.assertEqual(sec('VariableNames'),{'0':'PostLost,0','1':'Arrival1,0'})
        events = sec('Events').values()
        self.assertIn('2,13,0,60,36,0,1',events)
        self.assertIn('2,13,0,90,36,0,1',events)
        self.assertIn('1,13,0,360',events)
        script, = [sec(k) for k in sec('ScriptTypes').values() if sec(k)['Name']=='Scout']
        self.assertEqual([v for i,v in script.items() if i.isdigit()],['3,0','3,1','39,1','0,1'])
        for orders,error in (
                ((follow,),'named order with a route'),
                ((follow,replace(scout,via=())),'named order with a route'),
                ((replace(follow,via=(1,)),replace(scout,after_arrival_of=follow.name)),'cyclic arrival')):
            with self.subTest(error=error),self.assertRaisesRegex(ValueError,error):
                Advance.production = replace(Advance.production,assaults=orders)
                self.export(Advance)

    def test_arrival_and_timeout_orders_share_one_decision_across_followers(self):
        scout = Assault('Scout',0,30,None,((1,'HTNK'),),via=(0,1),arrival_timeout=45)
        follow = Assault('Support',0,60,360,((1,'HTNK'),),after_arrival_of=scout.name)
        reserve = Assault('Reserve',0,90,440,((1,'HTNK'),),after_timeout_of=scout.name)
        class Route(Outpost):
            production = Production(assaults=(follow,scout,reserve,replace(reserve,name='Rear',first=150)),
                                    miners_per_refinery=None)
        _,sec = self.export(Route)
        self.assertEqual(sec('VariableNames'),{'0':'PostLost,0','1':'Arrival1,0',
                                               '2':'Departure1,0','3':'TimedOut1,0'})
        events = list(sec('Events').values())
        self.assertEqual(events.count('3,13,0,45,36,0,2,37,0,1'),1)
        self.assertIn('3,13,0,60,36,0,1,37,0,3',events)
        self.assertIn('2,13,0,90,36,0,3',events)
        self.assertIn('2,13,0,150,36,0,3',events)
        self.assertEqual(events.count('1,13,0,440'),2)
        self.assertIn('1,13,0,360',events)
        for change in (dict(period=360),dict(arrival_timeout=0),dict(via=())):
            with self.subTest(change=change),self.assertRaisesRegex(ValueError,'one-shot route'):
                replace(scout,**change)
        with self.assertRaisesRegex(ValueError,'arrival or timeout'):
            replace(follow,after_timeout_of=scout.name)
        for orders,error in (
                ((reserve,),'no arrival timeout'),
                ((reserve,replace(scout,arrival_timeout=None)),'no arrival timeout'),
                ((replace(reserve,via=(1,)),replace(scout,after_arrival_of=reserve.name)),'cyclic arrival')):
            with self.subTest(error=error),self.assertRaisesRegex(ValueError,error):
                Route.production = replace(Route.production,assaults=orders)
                self.export(Route)

    def test_followups_share_a_deadline_independent_of_the_route_timer(self):
        scout = Assault('Scout',0,30,None,((1,'HTNK'),),via=(1,),arrival_timeout=45)
        advance = Assault('Advance',0,60,None,((1,'HTNK'),),
                          after_arrival_of=scout.name,request_deadline=200)
        fallback = Assault('Fallback',0,90,None,((1,'HTNK'),),
                           after_timeout_of=scout.name,request_deadline=200)
        class Route(Outpost):
            production = Production(assaults=(scout,advance,fallback),miners_per_refinery=None)
        _,sec = self.export(Route)
        triggers,_,events,actions,_,modes = trigger_tables(sec)
        keys = {row.split(',')[2]:k for k,row in triggers.items()}
        timer = keys['Close follow-ups 200']
        self.assertEqual(sec('VariableNames')['4'],'Closed200,0')
        self.assertEqual(events[timer],[('13','0','200')])
        self.assertEqual(actions[timer][0][:3],('56','0','4'))
        self.assertEqual(modes[timer],'0')
        for order in (advance,fallback):
            self.assertEqual(events[keys[order.name]][-1],('37','0','4'))
        self.assertEqual(events[keys['Scout']],[('13','0','30')])
        self.assertNotIn(('37','0','4'),events[keys['Scout timeout']])
        for change in (dict(period=90),dict(request_deadline=60),dict(request_deadline=199.5),
                       dict(after_arrival_of=None)):
            with self.subTest(change=change),self.assertRaisesRegex(ValueError,'deadline'):
                replace(advance,**change)
        for order,at in ((advance,90),(fallback,165)):
            prod = replace(Route.production,assaults=(scout,replace(order,request_deadline=at)))
            with self.assertRaisesRegex(ValueError,'cannot fire'):
                prod.arrival_flags()

    def test_attack_waypoints_can_stand_alone_and_must_exist(self):
        order = Assault('Strike',0,60,None,((1,'HTNK'),),target=None,attack_waypoints=(7,8))
        class Strike(Outpost):
            production = Production(assaults=(order,),miners_per_refinery=None)
        _,sec = self.export(Strike)
        team, = sec('TeamTypes').values()
        script = sec(sec(team)['Script'])
        self.assertEqual([v for i,v in script.items() if i.isdigit()],['1,7','1,8'])
        Strike.production = replace(Strike.production,assaults=(replace(order,attack_waypoints=(7,9)),))
        with self.assertRaisesRegex(ValueError,'missing attack waypoint 9'):
            self.export(Strike)

    def test_movement_only_order_has_no_attack_and_requires_a_route(self):
        move = Assault('Move',0,60,None,((1,'HTNK'),),target=None,via=(0,1))
        class March(Outpost):
            production = Production(assaults=(move,),miners_per_refinery=None)
        _,sec = self.export(March)
        team, = sec('TeamTypes').values()
        script = sec(sec(team)['Script'])
        self.assertEqual([v for i,v in script.items() if i.isdigit()],['3,0','3,1'])
        March.production = replace(March.production,assaults=(replace(move,via=()),))
        with self.assertRaisesRegex(ValueError,'movement-only order needs a waypoint'):
            self.export(March)

    def test_simultaneous_one_shot_and_recurring_orders_with_a_guard(self):
        class Orders(Outpost):
            production = Production(assaults=(
                Assault('First',0,60,None,((1,'HTNK'),),only_target_house_enemy=False),
                Assault('Repeat',0,60,120,((2,'HTNK'),)),
            ),guards=(Garrison('Support',8,'NAHAND',((2,'E2'),)),),miners_per_refinery=None)
        m,sec = self.export(Orders)
        self.assertEqual({sec(k)['Name']:sec(k)['OnlyTargetHouseEnemy'] for k in sec('TeamTypes').values()},
                         {'First':'no','Repeat':'yes','Support':'yes'})
        _,_,events,actions,_,modes = trigger_tables(sec)
        orders = [(sec(ops[0][2])['Name'],events[k],modes[k],[a[0] for a in ops])
                  for k,ops in actions.items() if ops[0][0]=='4']
        self.assertEqual(len(orders),4)
        self.assertIn(('First',[('13','0','60')],'0',['4']),orders)
        self.assertIn(('Repeat',[('13','0','60')],'0',['4','53']),orders)
        self.assertIn(('Repeat',[('13','0','120')],'2',['4']),orders)
        self.assertEqual([name for name,_,mode,_ in orders if mode=='2'].count('Support'),1)

    def test_guard_and_intercept_without_mining(self):
        class Land(Outpost):
            production = Production(guards=(Garrison('Post',0,'NAHAND',((3,'E2'),)),),
                                    miners_per_refinery=None)
            alarm_lines = ((0,3,40.5,24),)
            alarm_origins = {0:98}
            intercepts = {0:(((2,'HTNK'),),False)}
        m,sec = self.export(Land)
        self.assertTrue(sec('CellTags'))
        self.assertNotIn('IQ',m.sec)
        self.assertEqual(len(sec('TeamTypes')),2)

    def test_oil_without_alarm_lines(self):
        class Oil(Outpost):
            production = Production()
            neutral = (('CAOILD',30,24),)
            oil_targets = {9:(30,24)}
            oil_rallies = {9:8}
        m,sec = self.export(Oil)
        self.assertNotIn('CellTags',m.sec)
        team, = sec('TeamTypes').values()
        self.assertEqual(sec(team)['Waypoint'],'I')
        self.assertEqual(sec(sec(team)['Script'])['0'],'1,9')

    def test_missing_production_building(self):
        class Unsupported(Outpost):
            defenses = (('NACNST',10,10),)
            production = Production(assaults=(Assault('Tank',0,240,360,((2,'HTNK'),)),))
        with self.assertRaisesRegex(ValueError,'lacks NAWEAP'):
            self.export(Unsupported)

    def test_depots_without_assaults_or_alarms(self):
        class Income(Outpost):
            production = Production(credits=200,depots=tuple((u,24) for u in range(7,31,3)))
        m,sec = self.export(Income)
        self.assertNotIn('CellTags',m.sec)
        self.assertEqual(sec('General')['PurifierBonus'],'25%')
        self.assertEqual(sum('Ore depot' in s for s in sec('Triggers').values()),6)
        self.assertFalse(sec('TeamTypes'))

    def test_miner_replacement_requires_a_factory(self):
        class Unsupported(Outpost):
            defenses = (('NACNST',10,10),)
            production = Production(miners_per_refinery=None)
            scripted_miners = True
            miners = ((13,15),)
            miner_rally = 8
        with self.assertRaisesRegex(ValueError,'lacks NAWEAP'):
            self.export(Unsupported)

    def test_invalid_team_waypoint_is_rejected(self):
        class BadLane(Outpost):
            points = {**Outpost.points,26:(13,16)}
            waves = ((180,26,((2,'HTNK'),)),)
            approaches = {26:(1,)}
        with self.assertRaisesRegex(ValueError,'team waypoint'):
            self.export(BadLane)

    def test_simultaneous_waves_on_separate_lanes(self):
        class Split(Outpost):
            waves = ((180,0,((2,'HTNK'),)),(180,8,((3,'E2'),)))
            approaches = {0:(1,),8:(1,)}
        _,sec = self.export(Split)
        self.assertEqual({sec(k)['Waypoint'] for k in sec('TeamTypes').values()},{'A','I'})

    def test_allied_reserves_share_a_start_with_independent_routes_among_enemy_orders(self):
        class Mixed(Outpost):
            waves = ((60,8,((2,'HTNK'),)),)
            reserve = (30,0,((1,'MTNK'),))
            extra_reserves = ((90,0,((2,'E1'),),(8,1)),)
            approaches = {0:(1,),8:(1,)}
            counterattacks = (('Counter',120,8,((1,'HTK'),)),)
            counter_routes = {8:(0,)}
        _,sec = self.export(Mixed)
        _,_,events,actions,_,_ = trigger_tables(sec)
        arrivals = {}
        for k,ops in actions.items():
            if ops[0][0]=='80':
                team = sec(ops[0][2])
                steps = [v for i,v in sec(team['Script']).items() if i.isdigit()]
                arrivals[int(events[k][0][2])] = (team['House'],team['Waypoint'],steps)
        self.assertEqual(arrivals,{30:('Alliance','A',['3,1','5,1']),
                                   60:('Russians','I',['3,1','0,0']),
                                   90:('Alliance','A',['3,8','3,1','5,1']),
                                   120:('Russians','I',['3,0','0,0'])})

    def test_waves_without_reserve_or_production(self):
        class Waves(Outpost):
            waves = ((180,0,((2,'HTNK'),(1,'HTK'))),)
            approaches = {0:(1,)}
        _,sec = self.export(Waves)
        team, = sec('TeamTypes').values()
        self.assertEqual(sec(team)['Full'],'no')
        self.assertEqual(sec(sec(team)['Script'])['0'],'3,1')

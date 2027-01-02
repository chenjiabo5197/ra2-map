"""通用试验场 · 攻港、对岸打击与战术切换"""

from dataclasses import replace
from math import dist
from unittest.mock import patch

from missions.checks import flood, inspect_layout, nearby, sections, trigger_tables
from missions.pipeline import checked_generate, verify
from missions.registry import LAB
from missions.trials import configure

from tests.trial_support import TrialTestCase


class CoastTrialTest(TrialTestCase):
    def test_coastraid_combines_mixed_fleet_with_a_separate_coastal_bombardment(self):
        trial = configure('coastraid')
        m,paths,times = checked_generate(self.path,trial)
        self.assertFalse(paths or times or trial.naval_guards)
        fleet,dread = trial.production.assaults
        self.assertEqual(fleet,configure('yardhold').production.assaults[0])
        self.assertEqual(dread,replace(configure('dread').production.assaults[0],
                         name='Coast bombardment',first=720,period=960,via=(12,24),target=9))
        self.assertEqual(trial.naval_island,configure('islepair').naval_island)
        self.assertFalse({'GAYARD','GAPOWR','DRED','DredLauncher','DMISL'} & m.sec.keys())
        sec = sections(m)
        ship, = [sec(k) for k in sec('TeamTypes').values() if sec(k)['Name']==dread.name]
        self.assertEqual(sec(ship['TaskForce'])['0'],'1,DRED')
        self.assertEqual([v for k,v in sec(ship['Script']).items() if k.isdigit()],
                         ['3,12','3,24','0,9','0,1'])
        with patch.dict(m.sec,{'GAPOWR':'Strength=5000'}):
            with self.assertRaisesRegex(ValueError,'power plant rule override'):
                trial.validator(m,LAB)
        for wp,error in ((13,'blocked coastal'),(12,'power plants in nominal range')):
            with self.subTest(wp=wp),patch.object(trial,'points',{**trial.points,24:trial.points[wp]}):
                with self.assertRaisesRegex(ValueError,error):
                    checked_generate(self.path,trial)

    def test_coastpoint_only_replaces_the_category_with_two_plant_waypoints(self):
        before,_,_ = checked_generate(self.path,configure('coastraid'))
        trial = configure('coastpoint')
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        ship, = [sec(k) for k in sec('TeamTypes').values() if sec(k)['Name']=='Coast bombardment']
        script = ship['Script']
        changed = {k for k in m.sec.keys() | before.sec.keys() if m.sec.get(k)!=before.sec.get(k)}
        self.assertEqual(changed,{'Waypoints',script})
        self.assertEqual(m.wp,{**before.wp,25:(84,67),26:(76,65)})
        self.assertEqual([v for k,v in sec(script).items() if k.isdigit()],
                         ['3,12','3,24','1,25','1,26','0,1'])
        with patch.dict(m.sec,{script:m.sec[script].replace('1,25','1,26')}):
            with self.assertRaisesRegex(ValueError,'bad production attack target'):
                trial.validator(m,LAB)
        for point in (trial.points[26],trial.points[24],(10,38)):
            with self.subTest(point=point),patch.object(trial,'points',{**trial.points,25:point}):
                with self.assertRaisesRegex(ValueError,'two distinct coastal power plants'):
                    checked_generate(self.path,trial)

    def test_coastland_shares_one_shipyard_between_bombardment_and_recurring_landings(self):
        base,trial = configure('coastpoint'),configure('coastland')
        before,_,_ = checked_generate(self.path,base)
        m,paths,times = checked_generate(self.path,trial)
        self.assertFalse(paths or times or trial.defense_loss_times or trial.naval_guards)
        fleet,dread,pickup = trial.production.assaults
        self.assertEqual(fleet,base.production.assaults[0])
        self.assertEqual(dread,replace(base.production.assaults[1],via=(12,26),attack_waypoints=(27,28)))
        self.assertEqual([m.wp[i] for i in (26,27,28)],[before.wp[i] for i in (24,25,26)])
        self.assertEqual(pickup,replace(configure('landcheck').production.assaults[1],first=750))
        self.assertEqual(sum(n=='NAYARD' for _,_,n,_,_ in m.objects),1)
        sec = sections(m)
        teams = {sec(k)['Name']:sec(k) for k in sec('TeamTypes').values()}
        def script(order):
            return [v for k,v in sec(teams[order.name]['Script']).items() if k.isdigit()]
        self.assertEqual(script(dread),['3,12','3,26','1,27','1,28','0,1'])
        self.assertEqual(script(pickup),['3,24','14,0','3,12','3,25','8,2','0,1'])
        self.assertEqual(teams[pickup.name]['TransportsReturnOnUnload'],'yes')
        self.assertEqual(teams[pickup.name]['AreTeamMembersRecruitable'],'yes')
        for wp,other,error in ((26,13,'blocked coastal'),(27,25,'two distinct coastal power plants')):
            with self.subTest(wp=wp),patch.object(trial,'points',{**trial.points,wp:trial.points[other]}):
                with self.assertRaisesRegex(ValueError,error):
                    checked_generate(self.path,trial)

    def test_coastpower_only_adds_a_power_priority_after_unloading(self):
        base,trial = configure('coastland'),configure('coastpower')
        before,_,_ = checked_generate(self.path,base)
        with self.assertRaisesRegex(ValueError,'bad production attack target'):
            verify(self.path,trial)
        m,_,_ = checked_generate(self.path,trial)
        with self.assertRaisesRegex(ValueError,'bad production attack target'):
            verify(self.path,base)
        sec = sections(m)
        _,dread,landing = trial.production.assaults
        self.assertEqual(landing,replace(base.production.assaults[-1],target=9))
        script, = [sec(k)['Script'] for k in sec('TeamTypes').values() if sec(k)['Name']==landing.name]
        changed = {k for k in m.sec.keys() | before.sec.keys() if m.sec.get(k)!=before.sec.get(k)}
        self.assertEqual(changed,{script})
        self.assertEqual([v for k,v in sec(script).items() if k.isdigit()],
                         ['3,24','14,0','3,12','3,25','8,2','0,9','0,1'])
        layout = inspect_layout(m,sec,trial)
        south = flood(layout.land-layout.occupied-trial.deck.keys(),m.wp[landing.unload_at])
        coastal = {m.wp[wp] for wp in dread.attack_waypoints}
        inland = {p:cells for n,p,cells,_,h in layout.objects
                  if n=='GAPOWR' and h==trial.player+' House' and p not in coastal}
        self.assertEqual(set(inland),{(49,92),(62,83)})
        for cells in inland.values():
            self.assertTrue(nearby(cells,south,1) & south)
            self.assertGreater(min(dist(p,m.wp[dread.via[-1]]) for p in cells),25)

    def test_coaststop_only_conditions_fleet_requests_on_the_players_yard(self):
        base,trial = configure('coastpower'),configure('coaststop')
        before,_,_ = checked_generate(self.path,base)
        m,_,_ = checked_generate(self.path,trial)
        changed = {k for k in m.sec.keys() | before.sec.keys() if m.sec.get(k)!=before.sec.get(k)}
        self.assertEqual(changed,{'VariableNames','Triggers','Tags','Events','Actions'})
        sec = sections(m)
        triggers,_,events,actions,_,modes = trigger_tables(sec)
        lost, = [k for k,v in sec('VariableNames').items() if v=='AlliedYardLost,0']
        watch, = [k for k,v in events.items() if v==[('57','0','23')]]
        self.assertEqual((triggers[watch].split(',')[0],modes[watch]),(trial.player,'0'))
        self.assertEqual(actions[watch],[('56','0',lost,'0','0','0','0','A')])
        fleet, = [k for k in sec('TeamTypes').values() if sec(k)['Name']=='Mixed fleet']
        gated = {k for k,ops in actions.items() if ops[0][:3]==('4','1',fleet)}
        self.assertCountEqual([modes[k] for k in gated],['0','2'])
        _,_,old_events,old_actions,_,_ = trigger_tables(sections(before))
        self.assertEqual({k:v for k,v in actions.items() if k!=watch},old_actions)
        for k,v in old_events.items():
            self.assertEqual(events[k],v+([('37','0',lost)] if k in gated else []))
        for section,old,new,error in (
                ('Triggers',watch+'=Alliance',watch+'=Russians','owner or state'),
                ('Actions',watch+'=1,56,0,'+lost,watch+'=1,56,0,0','trigger payload'),
                ('Events','360,37,0,'+lost,'360,36,0,'+lost,'production timing')):
            with self.subTest(section=section),patch.dict(m.sec,{section:m.sec[section].replace(old,new)}):
                with self.assertRaisesRegex(ValueError,error):
                    trial.validator(m,LAB)

    def test_coastshift_uses_the_same_port_loss_to_start_bombardment_and_recurring_landings(self):
        base,trial = configure('coaststop'),configure('coastshift')
        before,_,_ = checked_generate(self.path,base)
        m,_,_ = checked_generate(self.path,trial)
        changed = {k for k in m.sec.keys() | before.sec.keys() if m.sec.get(k)!=before.sec.get(k)}
        self.assertEqual(changed,{'Triggers','Tags','Events','Actions'})
        sec = sections(m)
        _,_,events,actions,_,modes = trigger_tables(sec)
        lost, = [k for k,v in sec('VariableNames').items() if v=='AlliedYardLost,0']
        orders = {}
        for k,ops in actions.items():
            if ops[0][0]=='4':
                name = sec(ops[0][2])['Name']
                orders[name,modes[k]] = events[k]
        before_loss = ('37','0',lost)
        after_loss = ('36','0',lost)
        factory = ('32','0','14')
        self.assertEqual(orders,{
            ('Mixed fleet','0'):[('13','0','60'),before_loss],
            ('Mixed fleet','2'):[('13','0','360'),before_loss],
            ('Coast bombardment','0'):[('13','0','60'),after_loss],
            ('Rhino pickup','0'):[('13','0','90'),after_loss,factory],
            ('Rhino pickup','2'):[('13','0','360'),factory],
        })
        for delay in ('60','90'):
            condition = delay+',36,0,'+lost
            bad = m.sec['Events'].replace(condition,delay+',37,0,'+lost)
            with self.subTest(delay=delay),patch.dict(m.sec,{'Events':bad}):
                with self.assertRaisesRegex(ValueError,'production timing'):
                    trial.validator(m,LAB)

    def test_coastsignal_moves_only_the_landing_start_to_the_dreadnought_arrival(self):
        base,trial = configure('coastshift'),configure('coastsignal')
        before,_,_ = checked_generate(self.path,base)
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        teams = {sec(k)['Name']:k for k in sec('TeamTypes').values()}
        script = sec(teams['Coast bombardment'])['Script']
        changed = {k for k in m.sec.keys() | before.sec.keys() if m.sec.get(k)!=before.sec.get(k)}
        self.assertEqual(changed,{'Events','VariableNames',script})
        self.assertEqual(sec('VariableNames'),{**sections(before)('VariableNames'),'2':'Arrival1,0'})
        self.assertEqual([v for i,v in sec(script).items() if i.isdigit()],
                         ['3,12','3,26','39,2','1,27','1,28','0,1'])
        _,_,events,actions,_,modes = trigger_tables(sec)
        start, = [k for k,ops in actions.items()
                  if ops[0][:3]==('4','1',teams['Rhino pickup']) and modes[k]=='0']
        old = trigger_tables(sections(before))[2]
        self.assertEqual(events,{**old,start:[('13','0','90'),('36','0','2'),('32','0','14')]})
        with patch.dict(m.sec,{script:m.sec[script].replace('39,2','39,1')}):
            with self.assertRaisesRegex(ValueError,'bad production attack target'):
                trial.validator(m,LAB)
        with patch.dict(m.sec,{'Events':before.sec['Events']}):
            with self.assertRaisesRegex(ValueError,'production timing'):
                trial.validator(m,LAB)

    def test_coasttimeout_latches_a_late_arrival_before_requesting_v3_instead_of_landings(self):
        base,trial = configure('coastsignal'),configure('coasttimeout')
        fleet,dread,pickup = base.production.assaults
        pair, = configure('v3pair').production.assaults
        self.assertEqual(trial.production.assaults,(
            fleet,replace(dread,arrival_timeout=20),pickup,
            replace(pair,after_timeout_of=dread.name,needs_war_factory=True)))
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        teams = {sec(k)['Name']:k for k in sec('TeamTypes').values()}
        script = sec(teams[dread.name])['Script']
        self.assertEqual([v for i,v in sec(script).items() if i.isdigit()],
                         ['39,3','3,12','3,26','39,2','1,27','1,28','0,1'])
        _,_,events,actions,_,modes = trigger_tables(sec)
        watch, = [k for k,v in actions.items() if v[0][:3]==('56','0','4')]
        self.assertEqual(events[watch],[('13','0','20'),('36','0','3'),('37','0','2')])
        self.assertEqual(modes[watch],'0')
        def request(name,mode='0'):
            k, = [k for k,v in actions.items() if v[0][:3]==('4','1',teams[name]) and modes[k]==mode]
            return events[k]
        factory = ('32','0','14')
        self.assertEqual(request(pickup.name),[('13','0','90'),('36','0','2'),('37','0','4'),factory])
        self.assertEqual(request(pickup.name,'2'),[('13','0','360'),factory])
        self.assertEqual(request(pair.name),[('13','0','60'),('36','0','4'),factory])
        for section,old,new,error in (
                (script,'39,3','39,2','bad production attack target'),
                ('Events','36,0,3,37,0,2','36,0,3,36,0,2','trigger payload'),
                ('Actions',watch+'=1,56,0,4',watch+'=1,56,0,3','arrival timeout'),
                ('Events','37,0,4,32','36,0,4,32','production timing'),
                ('Events','60,36,0,4','60,36,0,2','production timing')):
            with self.subTest(old=old),patch.dict(m.sec,{section:m.sec[section].replace(old,new)}):
                with self.assertRaisesRegex(ValueError,error):
                    trial.validator(m,LAB)

    def test_coastontime_changes_only_the_departure_deadline(self):
        short,long = configure('coasttimeout'),configure('coastontime')
        before,_,_ = checked_generate(self.path,short)
        with self.assertRaisesRegex(ValueError,'trigger payload'):
            verify(self.path,long)
        after,_,_ = checked_generate(self.path,long)
        with self.assertRaisesRegex(ValueError,'trigger payload'):
            verify(self.path,short)
        changed = {k for k in before.sec.keys() | after.sec.keys() if before.sec.get(k)!=after.sec.get(k)}
        self.assertEqual(changed,{'Events'})
        events = sections(before)('Events')
        watch, = [k for k,v in events.items() if v=='3,13,0,20,36,0,3,37,0,2']
        self.assertEqual(sections(after)('Events'),{**events,watch:'3,13,0,60,36,0,3,37,0,2'})

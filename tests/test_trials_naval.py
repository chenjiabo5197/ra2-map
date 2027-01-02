"""通用试验场 · 海军生产与出港"""

from dataclasses import replace
from math import dist
from unittest.mock import patch

from missions.checks import flood, inspect_layout, nearby, sections, trigger_tables, wide_track
from missions.pipeline import checked_generate, verify
from missions.registry import LAB
from missions.trials import configure
from ra2map.naval import SHIPS
from ra2map.terrain import box
from tests.trial_support import TrialTestCase


class NavalTrialTest(TrialTestCase):
    def test_yardpatrol_matches_bay_order_and_preserves_two_land_orders(self):
        from missions.levels.bay_fleet import RichSectorCover
        trial = configure('yardpatrol')
        m,_,_ = checked_generate(self.path,trial)
        sec = sections(m)
        triggers,_,events,actions,bound,modes = trigger_tables(sec)
        patrol,late = trial.production.guards
        for g in RichSectorCover.production.guards:
            if g.factory=='NAYARD':
                self.assertEqual(patrol,replace(g,rally=12,via=(24,25),name=patrol.name,on_attack=patrol.on_attack))
        self.assertEqual(late,replace(patrol,name=late.name,on_attack=(),once_at=360))
        ships = [(h,n,r[7]) for _,h,n,_,r in m.objects if n in SHIPS]
        self.assertEqual([(h,n) for h,n,_ in ships],
                         [('Russians House','SAPC')]+[('Alliance House','DEST')]*4)
        alarm = bound[ships[0][2]]
        self.assertEqual(events[alarm],[('44','0','1'),('32','0','61'),('32','0','13')])
        self.assertEqual(modes[alarm],'0')
        team = actions[alarm][0][2]
        self.assertEqual((sec(team)['Reinforce'],sec(team)['Autocreate']),('no','yes'))
        self.assertEqual(sum(n=='NAWEAP' and h=='Russians House' for _,h,n,_,_ in m.objects),2)
        requests = {v.split(',')[2]:events[k] for k,v in triggers.items() if actions[k][0][0]=='4'}
        self.assertEqual(requests[late.name+' relief'],[('13','0','360'),('32','0','61'),('32','0','13')])
        self.assertEqual(len(requests),6)
        for o,t in zip(trial.production.assaults,('96','196'),strict=True):
            self.assertEqual(requests[o.name],[('13','0',t)])
            self.assertEqual(requests[o.name+' repeat'],[('13','0','200')])
        for section,before,after,error in (
                (team,'Reinforce=no','Reinforce=yes','recruitment settings'),
                ('Events','44,0,1,32,0,61','44,0,1,32,0,23','attack alarm'),
                ('Events','44,0,1,32,0,61,32,0,13','44,0,1,32,0,61,32,0,14','attack alarm'),
                ('Events','13,0,360,32,0,61','13,0,360,32,0,14','relief timing')):
            with self.subTest(section=section),patch.dict(m.sec,{section:m.sec[section].replace(before,after)}):
                with self.assertRaisesRegex(ValueError,error):
                    trial.validator(m,LAB)
        with patch.object(trial,'defense_loss_times',{k:v+1 for k,v in trial.defense_loss_times.items()}):
            with self.assertRaisesRegex(ValueError,'patrol loss schedule'):
                checked_generate(self.path,trial)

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

    def test_yardhold_only_changes_the_allied_target_strength(self):
        base,trial = configure('landresume'),configure('yardhold')
        before,_,_ = checked_generate(self.path,base)
        self.assertNotIn('GAYARD',before.sec)
        with self.assertRaisesRegex(ValueError,'target shipyard strength'):
            verify(self.path,trial)
        m,_,_ = checked_generate(self.path,trial)
        changed = {k for k in m.sec.keys() | before.sec.keys() if m.sec.get(k)!=before.sec.get(k)}
        self.assertEqual(changed,{'GAYARD'})
        self.assertEqual(sections(m)('GAYARD'),{'Strength':'6000'})
        with self.assertRaisesRegex(ValueError,'naval rule override'):
            verify(self.path,base)
        for key,value in (('GAYARD','Strength=1500'),('GAYARD','Strength=6000\nArmor=wood'),
                          ('NAYARD','Strength=6000')):
            with self.subTest(key=key,value=value),patch.dict(m.sec,{key:value}):
                with self.assertRaisesRegex(ValueError,'override'):
                    trial.validator(m,LAB)

    def test_landresume_keeps_the_checked_orders_and_allows_factory_reconstruction(self):
        base,trial = configure('landcheck'),configure('landresume')
        before,_,_ = checked_generate(self.path,base)
        m,_,_ = checked_generate(self.path,trial)
        changed = {k for k in m.sec.keys() | before.sec.keys() if m.sec.get(k)!=before.sec.get(k)}
        self.assertEqual(changed,{'Structures','Triggers','Tags','Events','Actions'})
        sec = sections(m)
        house = sec('Russians House')
        self.assertEqual((house['NodeCount'],house['000']),('1','NAWEAP,36,49'))
        tags = {n:row[6] for kind,h,n,_,row in m.objects if kind=='Structures' and h=='Russians House'}
        for name in ('NACNST','NAHAND','NAREFN','NAYARD'):
            self.assertEqual(tags[name],'None')
        _,_,events,actions,bound,modes = trigger_tables(sec)
        loss = bound[tags['NAWEAP']]
        self.assertEqual({k for k,ops in actions.items() if any(a[0]=='32' for a in ops)},{loss})
        self.assertEqual((modes[loss],events[loss]),('0',[('13','0','405')]))
        def orders(version):
            _,_,ev,ac,_,mode = trigger_tables(sections(version))
            return {k:(mode[k],ev[k],ops) for k,ops in ac.items() if ops[0][0]=='4'}
        self.assertEqual(orders(m),orders(before))
        with patch.object(trial,'defenses',base.defenses):
            with self.assertRaisesRegex(ValueError,'reconstruction prerequisite'):
                checked_generate(self.path,trial)

    def test_landcheck_requires_the_war_factory_only_for_the_two_landing_triggers(self):
        base,trial = configure('landcut'),configure('landcheck')
        before,_,_ = checked_generate(self.path,base)
        with self.assertRaisesRegex(ValueError,'production timing'):
            verify(self.path,trial)
        m,_,_ = checked_generate(self.path,trial)
        changed = {k for k in m.sec.keys() | before.sec.keys() if m.sec.get(k)!=before.sec.get(k)}
        self.assertEqual(changed,{'Events'})
        sec = sections(m)
        landing, = [k for k in sec('TeamTypes').values() if sec(k)['Waypoint']=='Y']
        triggers,_,events,actions,_,modes = trigger_tables(sec)
        guarded = {k for k,ops in actions.items() if ops[0][:3]==('4','1',landing)}
        original = sections(before)('Events')
        self.assertEqual({k for k,v in sec('Events').items() if v!=original[k]},guarded)
        self.assertCountEqual([modes[k] for k in guarded],['0','2'])
        for key in guarded:
            self.assertEqual(triggers[key].split(',')[0],'Russians')
            delay = '360' if modes[key]=='2' else '60'
            self.assertEqual(events[key],[('13','0',delay),('32','0','14')])
            field = f'{key}=2,13,0,{delay},32,0,14'
            for bad in (f'{key}=1,13,0,{delay}',field.replace(',0,14',',0,15')):
                with self.subTest(bad=bad),patch.dict(m.sec,{'Events':m.sec['Events'].replace(field,bad)}):
                    with self.assertRaisesRegex(ValueError,'production timing'):
                        trial.validator(m,LAB)

    def test_landonce_removes_only_the_repeat_request_for_the_landing_team(self):
        base,trial = configure('landcut'),configure('landonce')
        before,_,_ = checked_generate(self.path,base)
        with self.assertRaises(ValueError):
            verify(self.path,trial)
        m,_,_ = checked_generate(self.path,trial)
        changed = {k for k in m.sec.keys() | before.sec.keys() if m.sec.get(k)!=before.sec.get(k)}
        self.assertEqual(changed,{'Triggers','Tags','Events','Actions'})
        fleet,landing = base.production.assaults
        self.assertEqual(trial.production.assaults,(fleet,replace(landing,period=None)))
        sec = sections(before)
        team, = [k for k in sec('TeamTypes').values() if sec(k)['Waypoint']=='Y']
        _,_,events,actions,bound,modes = trigger_tables(sec)
        start, = [k for k,ops in actions.items() if ops[0][:3]==('4','1',team) and modes[k]=='0']
        loop = actions[start][1][2]
        tag, = [k for k,trigger in bound.items() if trigger==loop]
        self.assertEqual(events[start],[('13','0','60')])
        for section in ('Triggers','Tags','Events'):
            expected = sec(section)
            del expected[tag if section=='Tags' else loop]
            self.assertEqual(sections(m)(section),expected)
        actions[start] = actions.pop(loop)
        self.assertEqual(trigger_tables(sections(m))[3],actions)
        with self.assertRaises(ValueError):
            verify(self.path,base)

    def test_landcut_moves_the_second_loss_and_rebuild_node_to_the_factory(self):
        before,_,_ = checked_generate(self.path,configure('yardclear'))
        trial = configure('landcut')
        m,_,_ = checked_generate(self.path,trial)
        changed = {k for k in m.sec.keys() | before.sec.keys() if m.sec.get(k)!=before.sec.get(k)}
        self.assertEqual(changed,{'Russians House','Structures','Triggers','Tags'})
        for section in ('Triggers','Tags'):
            self.assertEqual(m.sec[section],before.sec[section].replace('Initial NAYARD loss','Initial NAWEAP loss'))
        sec = sections(m)
        house = sec('Russians House')
        self.assertEqual((house['NodeCount'],house['000']),('1','NAWEAP,36,49'))
        tags = {n:row[6] for kind,h,n,_,row in m.objects if kind=='Structures' and h=='Russians House'}
        self.assertEqual(tags['NAYARD'],'None')
        _,_,events,actions,bound,modes = trigger_tables(sec)
        for site,delay in (('NACNST','360'),('NAWEAP','405')):
            key = bound[tags[site]]
            self.assertEqual((modes[key],events[key]),('0',[('13','0',delay)]))
            self.assertEqual(actions[key],[('32','0','0','0','0','0','0','A')])
        original = self.path.read_bytes()
        self.path.write_bytes(original.replace(b'000=NAWEAP,36,49',b'000=NAYARD,66,25'))
        with self.assertRaisesRegex(ValueError,'rebuild plan'):
            verify(self.path,trial)

    def test_yardclear_only_removes_the_guard_from_yardcut(self):
        guarded,clear = configure('yardcut'),configure('yardclear')
        before,_,_ = checked_generate(self.path,guarded)
        with self.assertRaisesRegex(ValueError,'destroyer guard'):
            verify(self.path,clear)
        m,_,_ = checked_generate(self.path,clear)
        changed = {k for k in m.sec.keys() | before.sec.keys() if m.sec.get(k)!=before.sec.get(k)}
        self.assertEqual(changed,{'Units'})
        units = sections(before)('Units')
        key, = [k for k,v in units.items() if v.startswith('Alliance House,DEST,256,80,41,32,Guard,')]
        del units[key]
        self.assertEqual(sections(m)('Units'),units)
        with self.assertRaisesRegex(ValueError,'destroyer guard'):
            verify(self.path,guarded)

    def test_yardcut_keeps_shipyard_rebuild_node_and_orders_after_conyard_loss(self):
        base,trial = configure('yardrebuild'),configure('yardcut')
        before,_,_ = checked_generate(self.path,base)
        m,paths,times = checked_generate(self.path,trial)
        self.assertFalse(paths or times)
        changed = {k for k in m.sec.keys() | before.sec.keys() if m.sec.get(k)!=before.sec.get(k)}
        self.assertEqual(changed,{'Structures','Triggers','Tags','Events','Actions'})
        sec = sections(m)
        self.assertEqual(sec('Russians House')['000'],'NAYARD,66,25')
        tags = {n:row[6] for kind,h,n,_,row in m.objects if kind=='Structures' and h=='Russians House'}
        _,_,events,actions,bound,modes = trigger_tables(sec)
        losses = {k for k,ops in actions.items() if any(a[0]=='32' for a in ops)}
        self.assertEqual(losses,{bound[tags['NACNST']],bound[tags['NAYARD']]})
        for site,delay in (('NACNST','360'),('NAYARD','405')):
            key = bound[tags[site]]
            self.assertEqual((modes[key],events[key]),('0',[('13','0',delay)]))
            self.assertEqual(actions[key],[('32','0','0','0','0','0','0','A')])
        def production_orders(version):
            _,_,ev,ops,_,mode = trigger_tables(sections(version))
            return {k:(mode[k],ev[k],op) for k,op in ops.items() if op[0][0]=='4'}
        orders = production_orders(m)
        self.assertEqual(sum(mode=='2' for mode,_,_ in orders.values()),2)
        self.assertEqual(orders,production_orders(before))
        with self.assertRaises(ValueError):
            verify(self.path,base)
        original = self.path.read_bytes()
        timer = f"{bound[tags['NACNST']]}=1,13,0,360".encode()
        self.path.write_bytes(original.replace(timer,timer.replace(b'360',b'420')))
        with self.assertRaisesRegex(ValueError,'trigger payload'):
            verify(self.path,trial)

    def test_yardrebuild_only_destroys_the_initial_shipyard_and_keeps_both_loops(self):
        base,trial = configure('isleraid'),configure('yardrebuild')
        before,_,_ = checked_generate(self.path,base)
        m,paths,times = checked_generate(self.path,trial)
        self.assertFalse(paths or times)
        changed = {k for k in m.sec.keys() | before.sec.keys() if m.sec.get(k)!=before.sec.get(k)}
        self.assertEqual(changed,{'Russians House','Structures','Triggers','Tags','Events','Actions'})
        sec = sections(m)
        house = sec('Russians House')
        self.assertEqual((house['NodeCount'],house['000']),('1','NAYARD,66,25'))
        (pos,tag), = [(p,row[6]) for _,h,n,p,row in m.objects if h=='Russians House' and n=='NAYARD']
        self.assertEqual(pos,(66,25))
        self.assertEqual(m.sec['Structures'].replace(tag,'None'),before.sec['Structures'])
        _,_,events,actions,bound,modes = trigger_tables(sec)
        loss = bound[tag]
        self.assertEqual((modes[loss],events[loss]),('0',[('13','0','405')]))
        self.assertEqual(actions[loss],[('32','0','0','0','0','0','0','A')])
        for section in ('Triggers','Tags','Events','Actions'):
            rows = sec(section)
            del rows[tag if section=='Tags' else loss]
            self.assertEqual(rows,sections(before)(section))
        original = self.path.read_bytes()
        for old,new,error in ((b'000=NAYARD,66,25',b'000=NAYARD,67,25','rebuild plan'),
                              (b'=1,13,0,405',b'=1,13,0,420','trigger payload')):
            with self.subTest(old=old):
                self.assertEqual(original.count(old),1)
                self.path.write_bytes(original.replace(old,new))
                with self.assertRaisesRegex(ValueError,error):
                    verify(self.path,trial)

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

    def test_shipisle_obstructs_the_observed_track_but_keeps_the_east_channel(self):
        single,isle = configure('shipyard'),configure('shipisle')
        baseline,_,_ = checked_generate(self.path,single)
        with self.assertRaisesRegex(ValueError,'missing or malformed navigation island'):
            verify(self.path,isle)
        m,_,_ = checked_generate(self.path,isle)
        with self.assertRaisesRegex(ValueError,'unexpected island'):
            verify(self.path,single)
        self.assertEqual({k for k in baseline.sec.keys() | m.sec.keys()
                          if baseline.sec.get(k)!=m.sec.get(k)},{'IsoMapPack5'})
        # Two overlapping 6x6 patches, including complete 2x2 shoreline stamps.
        changed = {p for p in m.tiles if m.tiles[p]!=baseline.tiles[p]}
        self.assertEqual(changed,set(box(69,31,6,6)) | set(box(71,33,6,6)))
        self.assertTrue(all(baseline.kind(p)=='water' for p in changed))
        self.assertEqual(sum(m.kind(p)=='shore' for p in changed),48)
        self.assertEqual(sum(m.kind(p)=='ice' for p in changed),8)
        self.assertEqual([m.kind(p) for p in ((68,29),(72,32),(76,36),(79,38))],
                         ['water','shore','shore','water'])
        layout = inspect_layout(m,sections(m),isle)
        yard, = [cells for name,cells,_ in layout.buildings if name=='NAYARD']
        track = wide_track(layout.sea)
        east = {p for p in track if not 19<=layout.coords[p][1]<=23 or layout.coords[p][0]>53}
        self.assertTrue(nearby(yard,layout.sea,3) & flood(east,m.wp[12]))
        with patch.dict(m.tiles[72,32],sub=0):
            with self.assertRaisesRegex(ValueError,'malformed navigation island'):
                isle.validator(m,LAB)
        with patch.dict(m.tiles[78,29],index=734):
            with self.assertRaisesRegex(ValueError,'blocked launch route'):
                isle.validator(m,LAB)

    def test_islepair_combines_the_same_island_and_the_same_pair_order(self):
        solo,pair,both = map(configure,('shipisle','shippair','islepair'))
        isle,_,_ = checked_generate(self.path,solo)
        straight,_,_ = checked_generate(self.path,pair)
        m,paths,times = checked_generate(self.path,both)
        self.assertFalse(paths or times or both.naval_guards)
        self.assertEqual(m.tiles,isle.tiles)
        self.assertEqual(m.sec,{**straight.sec,'IsoMapPack5':isle.sec['IsoMapPack5']})
        key, = sections(isle)('TeamTypes').values()
        force = sections(isle)(key)['TaskForce']
        self.assertEqual(m.sec,{**isle.sec,force:isle.sec[force].replace('0=1,HYD','0=2,HYD')})
        with self.assertRaisesRegex(ValueError,'wrong assault composition'):
            verify(self.path,solo)
        with self.assertRaisesRegex(ValueError,'unexpected island'):
            verify(self.path,pair)

    def test_dreadnought_uses_one_order_with_original_weapons_and_a_lab(self):
        single,dread = configure('shipyard'),configure('dread')
        baseline,_,_ = checked_generate(self.path,single)
        m,paths,times = checked_generate(self.path,dread)
        self.assertFalse(paths or times or dread.naval_guards)
        self.assertEqual(dread.production,replace(single.production,assaults=(
            replace(single.production.assaults[0],name='Dreadnought launch',force=((1,'DRED'),)),)))
        for section in ('Units','Infantry','Waypoints','Russians House','Alliance House','Events','Actions'):
            self.assertEqual(m.sec[section],baseline.sec[section])
        self.assertEqual(m.tiles,baseline.tiles)
        self.assertEqual([(h,p) for _,h,n,p,_ in m.objects if n=='NATECH'],[('Russians House',(35,62))])
        sec = sections(m)
        key, = sec('TeamTypes').values()
        self.assertEqual(sec(sec(key)['TaskForce'])['0'],'1,DRED')
        self.assertEqual(sec(key)['OnlyTargetHouseEnemy'],'no')
        for name in ('DRED','DredLauncher','DMISL','NATECH'):
            with self.subTest(name=name),patch.dict(m.sec,{name:'Range=50'}):
                with self.assertRaisesRegex(ValueError,'rule override'):
                    dread.validator(m,LAB)
        with patch.object(dread,'defenses',tuple(site for site in dread.defenses if site[0]!='NATECH')):
            with self.assertRaisesRegex(ValueError,'lacks NATECH for DRED'):
                checked_generate(self.path,dread)
        with patch.object(dread,'points',{**dread.points,12:(52,23)}):
            with self.assertRaisesRegex(ValueError,'outside nominal bombardment range'):
                checked_generate(self.path,dread)

    def test_asw_adds_only_one_allied_guard_beside_the_submarine_route(self):
        solo,guard = configure('submarine'),configure('asw')
        checked_generate(self.path,solo)
        baseline = self.path.read_bytes().splitlines()[1:]
        with self.assertRaisesRegex(ValueError,'destroyer guard'):
            verify(self.path,guard)
        m,_,_ = checked_generate(self.path,guard)
        lines = self.path.read_bytes().splitlines()[1:]
        dest, = [line for line in lines if b',DEST,' in line]
        self.assertEqual(dest.split(b'=',1)[1],b'Alliance House,DEST,256,80,41,32,Guard,None,0,-1,0,-1,1,0')
        lines.remove(dest)
        self.assertEqual(lines,baseline)
        with self.assertRaisesRegex(ValueError,'destroyer guard'):
            verify(self.path,solo)
        with patch.dict(m.sec,{'ASWLauncher':'Range=99'}):
            with self.assertRaisesRegex(ValueError,'naval rule override'):
                guard.validator(m,LAB)
        original = self.path.read_bytes()
        for wrong in (dest.replace(b',Guard,',b',Sleep,'),dest.replace(b',80,41,',b',81,41,'),
                      dest.replace(b',256,',b',128,'),dest.replace(b',DEST,',b',AEGIS,')):
            self.path.write_bytes(original.replace(dest,wrong))
            with self.subTest(row=wrong),self.assertRaisesRegex(ValueError,'destroyer guard'):
                verify(self.path,guard)

    def test_submarine_changes_only_the_ship_and_its_name(self):
        single,sub = configure('shipyard'),configure('submarine')
        original,_,_ = checked_generate(self.path,single)
        with self.assertRaisesRegex(ValueError,'production timing|assault composition'):
            verify(self.path,sub)
        m,paths,times = checked_generate(self.path,sub)
        self.assertFalse(paths or times)
        self.assertEqual(m.sec,{key:value.replace('Sea Scorpion launch','Submarine launch')
                                .replace('1,HYD','1,SUB') for key,value in original.sec.items()})
        sec = sections(m)
        key, = sec('TeamTypes').values()
        self.assertEqual(sec(sec(key)['TaskForce'])['0'],'1,SUB')
        self.assertEqual([p for _,_,n,p,_ in m.objects if n=='GAYARD'],[(94,53)])
        self.assertFalse(any(n in SHIPS for _,_,n,_,_ in m.objects))
        for name in ('SUB','SubTorpedo','GAYARD'):
            with self.subTest(name=name),patch.dict(m.sec,{name:'Strength=1'}):
                with self.assertRaisesRegex(ValueError,'naval rule override'):
                    sub.validator(m,LAB)
        with patch.object(sub,'defenses',tuple(site for site in sub.defenses if site[0]!='NAYARD')):
            with self.assertRaisesRegex(ValueError,'lacks NAYARD for SUB'):
                checked_generate(self.path,sub)

    def test_shippair_changes_only_the_size_of_one_order(self):
        single,pair = configure('shipyard'),configure('shippair')
        checked_generate(self.path,single)
        baseline = self.path.read_bytes().splitlines()[1:]
        with self.assertRaisesRegex(ValueError,'wrong assault composition'):
            verify(self.path,pair)
        m,paths,times = checked_generate(self.path,pair)
        self.assertFalse(paths or times or pair.naval_guards)
        lines = self.path.read_bytes().splitlines()[1:]
        self.assertEqual(baseline.count(b'0=1,HYD'),1)
        self.assertEqual(lines,[b'0=2,HYD' if line==b'0=1,HYD' else line for line in baseline])
        sec = sections(m)
        team, = sec('TeamTypes').values()
        self.assertEqual(sec(sec(team)['TaskForce'])['0'],'2,HYD')
        self.assertEqual((sec(team)['Max'],sec(team)['Full']),('1','no'))
        with self.assertRaisesRegex(ValueError,'wrong assault composition'):
            verify(self.path,single)

    def test_shiploop_adds_only_a_repeat_to_the_same_ship_order(self):
        once,loop = configure('shipyard'),configure('shiploop')
        original,_,_ = checked_generate(self.path,once)
        with self.assertRaisesRegex(ValueError,'recurring production order'):
            verify(self.path,loop)
        m,paths,times = checked_generate(self.path,loop)
        self.assertFalse(paths or times)
        self.assertEqual(loop.production,replace(once.production,
                         assaults=(replace(once.production.assaults[0],period=90),)))
        changed = {k for k in original.sec.keys() | m.sec.keys() if original.sec.get(k)!=m.sec.get(k)}
        self.assertEqual(changed,{'Triggers','Tags','Events','Actions'})
        sec = sections(m)
        triggers,_,events,actions,_,modes = trigger_tables(sec)
        team, = sec('TeamTypes').values()
        self.assertEqual(sec(team)['Max'],'1')
        start, = [k for k,ops in actions.items() if any(a[0]=='53' for a in ops)]
        build,enable = actions[start]
        repeat = enable[2]
        self.assertEqual(build,('4','1',team,'0','0','0','0','M'))
        self.assertEqual(actions[repeat],[build])
        self.assertEqual((events[start],events[repeat]),([('13','0','60')],[('13','0','90')]))
        self.assertEqual((modes[start],modes[repeat]),('0','2'))
        self.assertEqual(triggers[repeat].split(',')[3],'1')
        self.assertFalse(any(a[0] in ('7','80') for ops in actions.values() for a in ops))
        with patch.dict(m.sec,{'Events':m.sec['Events'].replace(f'{repeat}=1,13,0,90',f'{repeat}=1,13,0,60')}):
            with self.assertRaisesRegex(ValueError,'wrong production timing'):
                loop.validator(m,LAB)
        with patch.dict(m.tiles[(78,38)],index=734):
            with self.assertRaisesRegex(ValueError,'blocked launch route'):
                loop.validator(m,LAB)
        with self.assertRaisesRegex(ValueError,'recurring production order'):
            verify(self.path,once)

    def test_single_ship_order_and_open_water_destination(self):
        trial = configure('shipyard')
        m,paths,times = checked_generate(self.path,trial)
        self.assertFalse(paths or times)
        self.assertEqual((m.wp[11],m.wp[12]),((67,26),(79,38)))
        self.assertEqual([p for _,_,n,p,_ in m.objects if n=='NAYARD'],[(66,25)])
        self.assertCountEqual([n for _,h,n,_,_ in m.objects if h=='Russians House'],
                              ['NACNST','NANRCT','NAREFN','NARADR','NAYARD','HARV','HARV'])
        self.assertFalse(any(n in SHIPS for _,_,n,_,_ in m.objects))
        sec = sections(m)
        self.assertEqual(sec('Russians House')['Credits'],'1000')
        self.assertTrue(any(a.startswith('3,112,0,11,') for a in sec('Actions').values()))
        _,_,events,actions,_,modes = trigger_tables(sec)
        key, = sec('TeamTypes').values()
        team = sec(key)
        order, = [k for k,ops in actions.items() if ops[0][0]=='4']
        self.assertEqual((events[order],modes[order]),([('13','0','60')],'0'))
        self.assertEqual(actions[order],[('4','1',key,'0','0','0','0','M')])
        self.assertFalse(any(a[0] in ('7','53','80') for ops in actions.values() for a in ops))
        self.assertEqual((team['House'],team['Waypoint'],team['Max'],team['OnlyTargetHouseEnemy']),
                         ('Russians','M','1','no'))
        self.assertEqual(sec(team['TaskForce'])['0'],'1,HYD')
        script = team['Script']
        self.assertEqual([v for k,v in sec(script).items() if k.isdigit()],['3,12','0,1'])
        with patch.dict(m.sec,{script:m.sec[script].replace('3,12','3,11')}):
            with self.assertRaisesRegex(ValueError,'bad production attack target'):
                trial.validator(m,LAB)
        with patch.dict(m.sec,{'HYD':'Prerequisite=NAYARD'}):
            with self.assertRaisesRegex(ValueError,'naval rule override'):
                trial.validator(m,LAB)
        with self.assertRaises(ValueError):
            verify(self.path,configure('base',trial.equipment))

    def test_missing_technology_and_blocked_route(self):
        trial = configure('shipyard')
        for name in ('NARADR','NAYARD'):
            with self.subTest(name=name),patch.object(trial,'defenses',tuple(
                    site for site in trial.defenses if site[0]!=name)):
                with self.assertRaisesRegex(ValueError,f'lacks {name} for HYD'):
                    checked_generate(self.path,trial)
        m,_,_ = checked_generate(self.path,trial)
        for site,error in (((70,26),'blocked shipyard exit'),((78,38),'blocked launch route')):
            with self.subTest(site=site),patch.dict(m.tiles[site],index=734):
                with self.assertRaisesRegex(ValueError,error):
                    trial.validator(m,LAB)

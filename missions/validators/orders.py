"""Read production, reinforcements and objective graphs from an exported scenario."""
from itertools import product
from ra2map import maplib as ml
from ra2map.naval import SHIPS
from ra2map.placement import FOUNDATIONS
from ra2map.terrain import box, uv, xy
from missions.mechanics.defense import on_perimeter
from missions.settings import BLUE, RED
from missions.validators.common import flood, require, trigger_tables, verify_economy
from .factories import check_production_sites, production_site, verify_air_clock, verify_factories


def verify_orders(m,sec,home,sea,cls,*,objective_check=None):
    orders = _OrderChecks(m,sec,home,sea,cls)
    orders.verify_progress(objective_check)
    orders.verify_waves()
    orders.verify_support()
    orders.verify_alarms()
    orders.verify_registry()


class _OrderChecks:
    """Consume each trigger and team once across objectives, factories and support."""

    def __init__(self,m,sec,home,sea,cls):
        self.m, self.sec, self.cls = m, sec, cls
        self.home, self.sea = home, sea
        self.triggers,tags,self.ev,self.ac,self.bound,self.modes = trigger_tables(sec)
        self.owners = {name:i for i,name in sec('Countries').items()}
        self.sites = [(n,p,f[6],h) for k,h,n,p,f in m.objects if k=='Structures']
        masks = (verify_economy(m,sec,self.triggers,tags,self.ev,self.ac,cls,north_of=cls.depot_limit)
                 if cls.production and cls.production.depot_groups() else {})
        self.used = set(masks)
        for k in masks:
            require(self.modes[k]=='0' and self.triggers[k].split(',')[3]=='0','bad depot tag')
        for rows in self.ac.values():
            for op,kind,arg,*rest in rows:
                require(op!='54','orders must survive losses: reactors must not disable orders')
                if op=='53':
                    require(arg in self.triggers,'missing loop')
                if op=='17':
                    require(int(arg) in m.wp,'missing reveal waypoint')

    def check(self,k,owner,events,ops,repeat=False,disabled=False):
        require(k in self.triggers and k not in self.used,f'duplicate or missing trigger {k}')
        self.used.add(k)
        fields = self.triggers[k].split(',')
        require(fields[0]==owner and fields[3:7]==[str(int(disabled)),'1','1','1']
                and self.modes[k]==('2' if repeat else '0'),f'trigger owner or state {k}')
        require(self.ev[k]==[(str(op),'0',str(arg)) for op,arg in events] and
                self.ac[k]==[tuple(str(v) for v in row) for row in ops],f'trigger payload {k} ({fields[2]})')

    @staticmethod
    def act(op,arg=0,kind=0,wp='A'):
        return op,kind,arg,0,0,0,0,wp

    @staticmethod
    def unique(keys,role):
        hits = list(keys)
        require(len(hits)==1,f'expected one {role}')
        return hits[0]

    def single_event(self,op,arg):
        return self.unique((k for k in self.ev if self.ev[k]==[(str(op),'0',str(arg))]),f'event {op}/{arg}')

    def verify_progress(self,objective_check):
        m,sec,cls = self.m, self.sec, self.cls
        goals = cls.goals
        # A capture objective can validate its own winning event. All other orders
        # still pass through the same owner, payload, team and timing checks.
        if objective_check is not None:
            objective_check(m,cls,self.bound,self.ev,self.ac,self.check)
            names = list(cls.progress)
        else:
            flags = []
            for i,(name,wp,_) in enumerate(goals.targets+goals.protect):
                tag,h = self.unique(((tag,h) for n,p,tag,h in self.sites if n==name and
                                m.wp[wp] in box(*p,*FOUNDATIONS[n])),name)
                protected = i>=len(goals.targets)
                owner = BLUE if protected else cls.owner_at(RED,uv(m.wp[wp],m.w)[0])
                require(tag in self.bound and h==owner+' House','objective ownership')
                if protected or i<len(goals.destroy):
                    require(sec(name)['Capturable']=='no' and sec(name)['Unsellable']=='yes','objective rules')
                k = self.bound[tag]
                if protected:
                    ops = [self.act(68)]
                else:
                    ops = [self.act(56,i)]
                    if i>=len(goals.destroy):
                        ops.append(self.act(17,goals.reveal_on_loss[i-len(goals.destroy)][3]))
                    else:
                        flags.append(self.ac[k][0][2])
                self.check(k,BLUE,[(48,0)],ops)

            names = [name for _,_,name in goals.targets]
        self.names = names
        variables = sec('VariableNames')
        lab = None
        if cls.production and cls.production.watch_lab:
            lab = len(names)
            names.append('AlliedLabSeen')
            notice = [self.act(56,lab)]
            if cls.air_alert is not None:
                notice.append(self.act(17,cls.air_alert))
            self.check(self.unique((k for k in self.ev if self.ev[k]==[('32','0','6')]),'Allied lab watch'),BLUE,[(32,6)],notice)
        yard_lost = None
        if cls.production and cls.production.watch_allied_yard:
            yard_lost = len(names)
            names.append('AlliedYardLost')
            self.check(self.single_event(57,23),cls.player,[(57,23)],[self.act(56,yard_lost)])
        arrivals, departures, timeouts, closed = {}, {}, {}, {}
        if cls.production:
            for name,flag in cls.production.arrival_flags().items():
                arrivals[name] = len(names)
                names.append(flag)
            for i,order in enumerate(cls.production.assaults):
                if order.arrival_timeout is None:
                    continue
                departures[order.name] = len(names)
                timeouts[order.name] = len(names)+1
                names.extend((f'Departure{i}',f'TimedOut{i}'))
                notice = self.act(56,timeouts[order.name])
                watch = self.unique((k for k,rows in self.ac.items() if rows==[tuple(map(str,notice))]),
                               'arrival timeout')
                self.check(watch,cls.command_for(order.lane),
                      [(13,order.arrival_timeout),(36,departures[order.name]),(37,arrivals[order.name])],
                      [notice])
            for deadline in cls.production.deadlines:
                closed[deadline] = len(names)
                names.append(f'Closed{deadline}')
                notice = self.act(56,closed[deadline])
                watch = self.unique((k for k,rows in self.ac.items() if rows==[tuple(map(str,notice))]),
                               'follow-up deadline')
                self.check(watch,cls.player,[(13,deadline)],[notice])
        names.extend(f'Breach{rally}' for rally,*_ in cls.alarm_lines if rally in cls.flank_responses)
        if cls.production:
            for timer in cls.production.raid_windows:
                notice = self.act(56,len(names))
                names.append(f'RaidWindow{timer}')
                watch = self.unique((k for k,rows in self.ac.items() if rows==[tuple(map(str,notice))]),'raid window')
                self.check(watch,cls.player,[(13,timer)],[notice])
            if cls.production.air_pair:
                names.extend(('AirReady','ArmorSlot'))
        require(variables=={str(i):name+',0' for i,name in enumerate(names)},'progress flags')
        if objective_check is None:
            win = self.unique((k for k,rows in self.ac.items() if any(a[0]=='67' for a in rows)),'victory')
            require(len(self.ev[win])==len(flags) and set(self.ev[win])=={('36','0',i) for i in flags},'victory conditions')
            self.check(win,BLUE,[(36,v) for _,_,v in self.ev[win]],
                  [self.act(113,1),self.act(21,'EVA_MissionAccomplished',6),self.act(67)])
            # Exact set equality above also covers missions too large to enumerate exhaustively.
            if len(variables)<=12:
                for state in product((False,True),repeat=len(variables)):
                    require(all(state[int(v)] for _,_,v in self.ev[win])==all(state[:len(flags)]),
                            'bad victory combination')
        self.check(self.single_event(11,self.owners[BLUE]),BLUE,[(11,self.owners[BLUE])],[self.act(68)])
        begin = self.unique((k for k,a in self.ac.items() if a[0][0]=='112'),'introduction')
        focus = goals.focus if goals else 98
        require(focus in m.wp and (focus==98 or 0<=focus<26),'camera waypoint')
        camera = 'CU' if focus==98 else chr(65+focus)
        sight = [self.act(16)] if goals and goals.reveal_all else [self.act(17,wp) for wp in cls.reveal]
        self.check(begin,BLUE,[(13,0)],[self.act(112,focus,wp=camera),self.act(21,'EVA_EstablishBattlefieldControl',6),
                                    *sight])
        self.teams = set()
        if cls.production:
            factory,self.teams = verify_factories(m,sec,self.triggers,self.ev,self.ac,cls,lab,self.home,self.sea,
                                             yard_lost=yard_lost,arrivals=arrivals,
                                             departures=departures,timeouts=timeouts,closed=closed)
            require(self.used.isdisjoint(factory),'overlapping trigger roles')
            self.used.update(factory)
        self.scripts = {sec(t)['Script'] for t in self.teams}
        self.forces = {sec(t)['TaskForce'] for t in self.teams}

    def team(self,k,owner,wp,force,script,*,direct=False,guard=False,limit=1,priority=5,recruit=False,
             civilian=False,only_target_house_enemy=True,airborne=False):
        m, sec = self.m, self.sec
        key = self.ac[k][0][2]
        require(key in sec('TeamTypes').values() and key not in self.teams,'missing or reused team')
        t = sec(key)
        self.teams.add(key)
        self.scripts.add(t['Script'])
        self.forces.add(t['TaskForce'])
        require(t['Script'] in sec('ScriptTypes').values() and
                t['TaskForce'] in sec('TaskForces').values(),'unregistered team data')
        require(t['House']==owner and t['Waypoint']==chr(65+wp) and t['Max']==str(limit)
                and t['Priority']==str(priority) and t['Autocreate']==('no' if direct else 'yes')
                and t['Reinforce']==('yes' if guard else 'no') and t['Suicide']=='no'
                and t['Aggressive']==('no' if civilian else 'yes')
                and t['OnlyTargetHouseEnemy']==('no' if civilian or not only_target_house_enemy else 'yes')
                and t['AreTeamMembersRecruitable']==('yes' if recruit else 'no'),
                f'team recruitment {key}')
        if not direct:
            check_production_sites(m,owner,force)
        if not direct or any(unit in ('HTK','ENGINEER') for _,unit in force):
            require(t['Full']=='no',f'{key}: HTK escorts require Full=no' if any(u=='HTK' for _,u in force)
                    else f'{key} requires Full=no')
        for section,expected in ((t['TaskForce'],[f'{n},{u}' for n,u in force]),(t['Script'],script)):
            require({i:v for i,v in sec(section).items() if i.isdigit()}==
                    {str(i):v for i,v in enumerate(expected)},
                    f'force or script mismatch {key} ({t["Name"]})')
        require(all(n>0 and (airborne or (unit in SHIPS)==(m.wp[wp] in self.sea)) for n,unit in force),
                'wrong deployment surface')
        return self.act(80 if direct else 4,key,1,t['Waypoint'])

    def verify_waves(self):
        m,cls = self.m, self.cls
        # Match by event and delivery type, including the reserve and timed counterattack.
        announced = set()
        def reinforcement(t,wp,force,via,role='wave'):
            friendly = role=='reserve'
            owner = BLUE if friendly else cls.command_for(wp)
            k = self.unique((k for k,a in self.ac.items() if a[0][0]=='80' and self.ev[k]==[('13','0',str(t))]
                        and a[0][7]==chr(65+wp) and self.triggers[k].split(',')[0]==owner),
                       f'{role} timing at {t} from {wp}')
            attack = '0,1' if cls.production else '0,0'
            area = self.sea if force[0][1] in SHIPS else self.home
            target,strike = cls.reserve_task(wp) if friendly else (None,None)
            if friendly:
                attack = '5,1' if target is None else f'0,{target}'
            # Only an all-aircraft strike may use sea cells for both entry and turns.
            airborne = strike is not None and all(unit=='BEAG' for _,unit in force)
            if airborne:
                area = self.home | self.sea
            require(all(m.wp[v] in area for v in (wp,*via)),f'unreachable route from {wp}')
            script = [f'3,{v}' for v in via]
            if strike is not None:
                require(strike in m.wp and target is None,'invalid reserve strike waypoint')
                script.extend([f'1,{strike}',f'3,{wp}'])
            else:
                script.append(attack)
            ops = [self.team(k,owner,wp,force,script,direct=True,airborne=airborne,
                        only_target_house_enemy=target is None and strike is None)]
            if friendly:
                ops.append(self.act(17,wp))
                if t not in announced:
                    ops.append(self.act(21,'EVA_ReinforcementsHaveArrived',6))
                    announced.add(t)
            self.check(k,owner,[(13,t)],ops)

        for t,wp,force in cls.waves:
            reinforcement(t,wp,force,cls.approaches[wp])
        for t,wp,force,via in cls.reserve_orders():
            reinforcement(t,wp,force,via,'reserve')
        for _,t,wp,force in cls.counterattacks:
            reinforcement(t,wp,force,cls.counter_routes[wp],'counterattack')

    def verify_support(self):
        m,cls,sec = self.m, self.cls, self.sec
        if getattr(cls,'trial_end',None) is not None:
            end = self.unique((k for k,row in self.triggers.items() if row.split(',')[2]=='End observation'),
                              'trial timer')
            self.check(end,BLUE,[(13,cls.trial_end)],[self.act(56,0)])
        for (name,u,v),delay in cls.defense_loss_times.items():
            owner = cls.owner_at(RED,u)
            tag = self.unique((t for n,p,t,h in self.sites if n==name and h==owner+' House' and
                          xy(u,v,m.w) in box(*p,*FOUNDATIONS[n])),f'timed {name} site')
            require(tag in self.bound,'missing timed building loss tag')
            # Destroy Attached Object must not take another building or a unit with it.
            require(sum(row[6 if kind=='Structures' else 8 if kind=='Infantry' else 7]==tag
                        for kind,_,_,_,row in m.objects)==1,'shared timed building loss tag')
            self.check(self.bound[tag],owner,[(13,delay)],[self.act(32)])

        miners = {p:row[7] for _,_,name,p,row in m.objects if name=='HARV'}
        for site,time in zip(cls.miners,cls.miner_loss_times()):
            tag = miners.get(xy(*site,m.w))
            require(tag in self.bound,'missing timed miner loss tag')
            require(sum(row[7]==tag for kind,_,_,_,row in m.objects if kind=='Units')==1,
                    'shared timed miner loss tag')
            self.check(self.bound[tag],cls.owner_at(RED,site[0]),[(13,time)],[self.act(32)])
        if cls.scripted_miners:
            wp = cls.miner_rally
            owner = cls.command_for(wp)
            build = None
            for i,site in enumerate(cls.miners):
                tag = miners.get(xy(*site,m.w))
                require(tag in self.bound,'miner loss tags')
                k = self.bound[tag]
                if build is None:
                    build = self.team(k,owner,wp,((1,'HARV'),),cls.miner_script,limit=len(cls.miners),
                                 civilian=True,priority=10)
                self.check(k,owner,[cls.miner_order_event(i)],[build])
        for i,wp in enumerate(cls.oil_targets):
            require(any(n=='CAOILD' and p==m.wp[wp] for _,_,n,p,_ in m.objects),'missing oil target')
            rally = cls.oil_rallies[wp]
            owner = cls.command_for(rally)
            k = self.unique((k for k,a in self.ac.items() if a[0][0]=='4' and
                        sec(a[0][2])['Name']==f'Secure oil {wp}'),'oil order')
            build = self.team(k,owner,rally,((1,'SENGINEER'),),[f'1,{wp}'],civilian=True)
            self.check(k,owner,[(13,cls.oil_first+150*i)],[build])
        for wp,(_,posts) in cls.mine_posts.items():
            owner = cls.command_for(wp)
            tag = self.unique({miners.get(xy(*site,m.w)) for site in posts},'mine tag')
            require(tag in self.bound,'unbound miner')
            attached = [(kind,h,n,p,row[6]) for kind,h,n,p,row in m.objects
                        if row[6 if kind=='Structures' else 8 if kind=='Infantry' else 7]==tag]
            expected = [('Units',owner+' House','HARV',xy(*site,m.w),'Harvest') for site in posts]
            require(sorted(attached)==sorted(expected),'wrong mine alarm attachments')
            require(m.wp[wp] in self.home,'unreachable mine rally')
            k = self.bound[tag]
            build = self.team(k,owner,wp,((3,'HTNK'),),[f'3,{wp}','0,8','0,1'],priority=9)
            ops = [build]
            if cls.alarm_sound:
                ops.append(self.act(19,cls.alarm_sound,7))
            self.check(k,owner,[(44,self.owners[BLUE])],ops)

    def verify_alarms(self):
        m,cls,sec = self.m, self.cls, self.sec
        alarm = {ml.cell(p):tag for p,tag in sec('CellTags').items()} if 'CellTags' in m.sec else {}
        for wp,*bounds in cls.alarm_lines:
            area = self.sea if wp in cls.naval_alarms else self.home
            start = cls.alarm_origins.get(wp)
            occupied = {p for kind,_,_,p,_ in m.objects if kind!='Structures'}
            owner = cls.command_for(wp)
            cells = {p for p in area-occupied if on_perimeter(*uv(p,m.w),*bounds)}
            require(cells and cells<=alarm.keys() and (start is None or
                    m.wp[wp] not in flood(area-cells,m.wp[start],diagonal=True)),
                    'alarm bypass')
            tag = self.unique({alarm.pop(p) for p in cells},'intercept tag')
            require(tag in self.bound,'unknown intercept')
            k = self.bound[tag]
            force,direct = cls.intercepts[wp]
            script = ['0,1'] if direct else [f'3,{wp}','0,1']
            if len(bounds)==4:
                require(not direct, 'inner defense must use a local factory')
                script = [f'3,{wp}','5,2','6,1']
            elif wp in cls.intercept_routes:
                route = cls.intercept_routes[wp]
                require(not direct and len(set(route))==2 and
                        all(m.wp.get(i) in self.home-occupied for i in route),'invalid interception route')
                script = []
                if wp in cls.intercept_staging:
                    post,ticks = cls.intercept_staging[wp]
                    require(m.wp.get(post) in self.home-occupied and post not in route and ticks>0,
                            'invalid interception staging post')
                    script.extend([f'3,{post}',f'5,{ticks}'])
                restart = len(script)+1
                script.extend(op for i in route for op in (f'3,{i}','5,2'))
                script.append(f'6,{restart}')
            ops = [self.team(k,owner,wp,force,script,priority=8,direct=direct,
                        only_target_house_enemy=cls.intercept_only_target_house_enemy)]
            if cls.alarm_sound:
                ops.append(self.act(19,cls.alarm_sound,7))
            if wp in cls.flank_responses:
                lane,target = cls.flank_responses[wp]
                signal = self.names.index(f'Breach{wp}')
                ops.append(self.act(56,signal))
                response = self.single_event(36,signal)
                other = cls.command_for(lane)
                targets = (7,target,1) if wp in cls.flank_clear_defenses else (target,1)
                raid = [f'0,{t}' for t in targets]
                if wp in cls.flank_assembly:
                    stop = cls.flank_assembly[wp]
                    require(m.wp.get(stop) in self.home-occupied,'blocked counter raid assembly')
                    raid.insert(0,f'3,{stop}')
                build = self.team(response,other,lane,cls.flank_force(wp),raid,priority=8,
                             only_target_house_enemy=cls.flank_restricted(wp))
                self.check(response,other,[(36,signal)],[build])
                order = cls.production.handoffs.get(wp)
                if order:
                    require(lane==order.lane,'wrong breach handoff lane')
                    window = self.names.index(f'RaidWindow{order.first-order.period}')
                    follow = self.unique((t for t,rows in self.ac.items() if t!=response and rows==self.ac[response]),
                                    'counter raid follow')
                    self.check(follow,other,[(13,order.period),(36,window),(36,signal)],[build],repeat=True)
            patrol = cls.perimeter_patrols.get(wp)
            if patrol:
                label = f'Perimeter patrol {wp}'
                loop = self.unique((i for i,row in self.triggers.items() if row.split(',')[2]==label),label)
                ops.append(self.act(53,loop,2))
                steps = []
                for stop in patrol.route:
                    require(m.wp.get(stop) in self.home-occupied,'blocked patrol stop')
                    steps.extend([f'3,{stop}','5,2'])
                build = self.team(loop,owner,wp,patrol.force,[*steps,'6,1'],priority=7,
                             guard=True,only_target_house_enemy=False)
                self.check(loop,owner,[(13,patrol.delay)],[build],disabled=True)
            self.check(k,owner,[(1,self.owners[BLUE])],ops)
        require(not alarm and self.used==self.triggers.keys(),'unexpected alarms or triggers')

    def verify_registry(self):
        sec,teams = self.sec, self.teams
        for name,keys in (('TeamTypes',teams),('ScriptTypes',self.scripts),('TaskForces',self.forces)):
            require(set(sec(name).values())==keys and len(keys)==len(teams)==len(sec(name)),
                    f'orphaned {name}')

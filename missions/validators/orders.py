"""Read production, reinforcements and objective graphs from an exported scenario."""
from itertools import product

from ra2map import maplib as ml
from ra2map.naval import SHIPS
from ra2map.placement import FOUNDATIONS
from ra2map.terrain import box, uv, xy
from missions.mechanics.defense import on_perimeter
from missions.settings import BLUE, RED
from missions.validators.common import flood, require, trigger_tables, verify_economy


def production_site(unit):
    """Factory type for a Soviet task force member, including naval transport cargo."""
    if unit in SHIPS:
        return 'NAYARD'
    if unit in ('E2','FLAKT','SHK','SENGINEER','DOG'):
        return 'NAHAND'
    return 'NAWEAP'


def check_production_sites(m,owner,force):
    factories = {n for k,h,n,_,_ in m.objects if k=='Structures' and h==owner+' House'}
    for _,unit in force:
        factory = production_site(unit)
        require(factory in factories,f'{owner} lacks {factory} for {unit}')
        if unit in ('APOC','DRED','ZEP'):
            require('NATECH' in factories,f'{owner} lacks NATECH for {unit}')
        if unit in ('V3','HYD'):
            require('NARADR' in factories,f'{owner} lacks NARADR for {unit}')


def verify_air_clock(clock, owner, sec, triggers, events, actions, consume, lab):
    """Check every signal, owner, phase and reference, including disabled repeats."""
    names = {}
    for k,row in triggers.items():
        label = row.split(',')[2]
        names.setdefault(label,[]).append(k)

    def key(suffix):
        hits = names.get(clock.name+suffix,[])
        require(len(hits)==1, f'missing or duplicate air clock {suffix}')
        return hits[0]

    variables = {v:k for k,v in sec('VariableNames').items()}
    ready, pulse = variables['AirReady,0'], variables['ArmorSlot,0']
    build = actions[key('')][0]
    require(build[:2]==('4','1') and sec(build[2])['Name']==clock.name, 'wrong air clock team')

    def check(suffix, tests, ops, *, repeat=False, disabled=False):
        k = key(suffix)
        consume(k,owner,repeat,disabled)
        require(events[k]==[(str(op),'0',str(arg)) for op,arg in tests] and actions[k]==ops,
                f'bad air clock payload {suffix}')

    def op(code,arg):
        return (str(code),'2' if code==53 else '0',str(arg),'0','0','0','0','A')

    check(' ready',[(13,clock.warmup),(36,lab)],[op(56,ready)])
    check(' slot',[(13,clock.first)],[op(56,pulse),op(53,key(' slot repeat'))])
    check(' slot repeat',[(13,clock.step)],[op(56,pulse)],repeat=True,disabled=True)
    check(' discard',[(36,pulse),(37,ready)],[op(57,pulse)],repeat=True)
    launch = [build,op(53,key(' repeat'))]
    check(' repeat',[(13,clock.cycle)],[build],repeat=True,disabled=True)
    for i,delta in enumerate(clock.offsets[1:],2):
        phase = f' phase {i}'
        launch.append(op(53,key(phase)))
        check(phase,[(13,delta)],[build,op(53,key(phase+' repeat'))],disabled=True)
        check(phase+' repeat',[(13,clock.cycle)],[build],repeat=True,disabled=True)
    check('',[(36,pulse),(36,ready)],launch)
    return key('')


def verify_factories(m,sec,triggers,ev,ac,variant,lab,home,sea,*,yard_lost,arrivals,departures,timeouts,closed):
    """Find each starter by order name and event. Different houses may order simultaneously."""
    production = variant.production
    owners = {name:k for k,name in sec('Countries').items()}
    used = set()
    trigger_tags = {row.split(',')[2]:tag for tag,row in sec('Tags').items()}
    modes = {k:sec('Tags')[tag].split(',')[0] for k,tag in trigger_tags.items()}

    def consume(k,owner,repeat=False,disabled=False):
        require(k not in used and triggers[k].split(',')[0]==owner,'wrong production owner')
        require(triggers[k].split(',')[3:7]==[str(int(disabled)),'1','1','1'],'wrong initial trigger state')
        require(modes[k]==('2' if repeat else '0'),'wrong trigger repeat mode')
        used.add(k)

    for country in variant.enemy_countries:
        starts = [k for k,rows in ev.items() if rows==[('13','0','0')] and
                  [a[:3] for a in ac[k]]==[(op,'0',owners[country]) for op in ('3','13','74')]]
        require(len(starts)==1,'Soviet production not started')
        consume(starts[0],country)
    clock = production.air_clock
    if clock:
        order = next(o for o in production.assaults if o.name==clock.name)
        air_start = verify_air_clock(clock,variant.command_for(order.lane),sec,triggers,ev,ac,consume,lab)
    paired = {}
    for k,rows in ac.items():
        # Area alarms enable their own patrols, validated with their cell tags below.
        if k in used or (ev[k] and ev[k][0][0]=='1'):
            continue
        refs = [a[2] for a in rows if a[0]=='53']
        if refs:
            require(len(refs)==1 and refs[0] in ac,'missing loop')
            paired[k] = refs[0]
    shifted = sum(g.first_at is not None for g in production.guards)
    require(len(paired)==len(set(paired.values()))==production.loop_count-int(clock is not None)+shifted,
            'broken recurring production order')
    teams = set()

    def numbered_rows(section):
        rows = {i:v for i,v in sec(section).items() if i.isdigit()}
        keys = [str(i) for i in range(len(rows))]
        require(rows.keys()==set(keys),f'non-contiguous indices in {section}')
        return [rows[i] for i in keys]

    def orders(key, guard, owner, limit=1, recruitable=False, priority=5, civilian=False,
               *, only_target_house_enemy=True, return_on_unload=False):
        require(key in sec('TeamTypes').values() and key not in teams,'factory team registration')
        teams.add(key)
        t = sec(key)
        require(t['House']==owner and t['Autocreate']=='yes' and t['Max']==str(limit) and
                t['Full']=='no' and t['Aggressive']==('no' if civilian else 'yes') and t['Suicide']=='no' and
                t['Priority']==str(priority) and t['Reinforce']==('yes' if guard else 'no') and
                t['AreTeamMembersRecruitable']==('yes' if recruitable else 'no'),
                'factory recruitment settings')
        require(t.get('OnlyTargetHouseEnemy')==('no' if civilian or not only_target_house_enemy else 'yes'),
                f'wrong OnlyTargetHouseEnemy for {key}')
        require(t.get('TransportsReturnOnUnload')==('yes' if return_on_unload else None),
                f'wrong TransportsReturnOnUnload for {key}')
        require(t['Script'] in sec('ScriptTypes').values() and t['TaskForce'] in sec('TaskForces').values(),
                'unregistered production script or force')
        force = [r.split(',') for r in numbered_rows(t['TaskForce'])]
        require(force and all(int(count)>0 for count,_ in force),'empty production order')
        check_production_sites(m,owner,force)
        units = {n for _,n in force}
        require('HTK' not in units or t['Full']=='no','HTK escorts require Full=no')
        script = numbered_rows(t['Script'])
        return tuple((int(count),name) for count,name in force),script

    # Multiple houses may receive simultaneous orders. Match each trigger
    # by its actual TeamType, so two requests in one factory don't get mixed up.
    require(len({o.name for o in production.assaults})==len(production.assaults),
            'duplicate assault names')
    for order in production.assaults:
        tests = [('13','0',str(order.first))]
        if order.needs_lab:
            tests.append(('36','0',str(lab)))
        if order.start_after_allied_yard_loss:
            tests.append(('36','0',str(yard_lost)))
        if order.after_arrival_of is not None:
            tests.append(('36','0',str(arrivals[order.after_arrival_of])))
            if order.after_arrival_of in timeouts:
                tests.append(('37','0',str(timeouts[order.after_arrival_of])))
        if order.after_timeout_of is not None:
            tests.append(('36','0',str(timeouts[order.after_timeout_of])))
        if order.request_deadline is not None:
            tests.append(('37','0',str(closed[order.request_deadline])))
        conditions = [('32','0','14')] if order.needs_war_factory else []
        if order.stop_on_allied_yard_loss:
            conditions.append(('37','0',str(yard_lost)))
        if order.handoff_on_breach is not None:
            flag = f'Breach{order.handoff_on_breach},0'
            require(flag in sec('VariableNames').values(),'missing handoff signal')
            conditions.append(('37','0',next(k for k,v in sec('VariableNames').items() if v==flag)))
        tests.extend(conditions)
        lane = order.lane
        owner = variant.command_for(lane)
        if clock and order.name==clock.name:
            start = air_start
        else:
            starters = paired if order.period is not None else (k for k in ac if k not in paired and modes[k]=='0')
            hits = [k for k in starters if ev[k]==tests and ac[k] and ac[k][0][2] in sec('TeamTypes').values()
                    and sec(ac[k][0][2]).get('Name')==order.name]
            require(len(hits)==1,'wrong production timing or tech condition')
            start = hits[0]
            consume(start,owner)
            if order.period is None:
                require(len(ac[start])==1 and ac[start][0][:2]==('4','1'),'broken one-shot production order')
            else:
                loop = paired[start]
                require(order.period>0 and ev[loop]==[('13','0',str(order.period)),*conditions],
                        'wrong production timing or factory condition')
                require(len(ac[start])==2 and ac[start][0][:2]==('4','1') and
                        ac[start][1][:3]==('53','2',loop) and ac[loop]==ac[start][:1],
                        'broken recurring production order')
                consume(loop,owner,True,True)
        key = ac[start][0][2]
        force,script = orders(key,False,owner,order.limit,order.recruitable,order.priority,
                              only_target_house_enemy=order.only_target_house_enemy,
                              return_on_unload=order.return_on_unload)
        require(force==order.force and order.limit>0,'wrong assault composition')
        require(not order.return_on_unload or (order.load_at_rally and order.unload_at is not None),
                'transport return requires pickup and unload')
        expected = []
        if order.load_at_rally:
            # Stock HTNK and V3 both take three of the SAPC's twelve spaces.
            require(force[0]==(1,'SAPC') and len(force)>1,'expected one transport followed by cargo')
            cargo = force[1:]
            require(all(unit in ('HTNK','V3') for _,unit in cargo),'unsupported transport cargo')
            require(sum(count*3 for count,_ in cargo)<=12,'transport capacity exceeded')
            require(order.unload_at is not None or (order.target is None and not order.attack_waypoints),
                    'transport must unload before attack orders')
            require(m.wp.get(lane) in home and order.via and all(m.wp.get(wp) in sea for wp in order.via),
                    'transport needs a land pickup and a water route')
            expected.extend((f'3,{lane}','14,0'))
        else:
            for wp in (lane,*order.via):
                require(wp in m.wp and all((unit in SHIPS)==(m.kind(m.wp[wp])=='water')
                                            for _,unit in force),'wrong deployment surface')
        if order.name in departures:
            expected.append(f'39,{departures[order.name]}')
        expected.extend(f'3,{wp}' for wp in order.via)
        if order.name in arrivals:
            expected.append(f'39,{arrivals[order.name]}')
        if order.unload_at is not None:
            require(order.load_at_rally and order.unload_at!=lane and m.wp.get(order.unload_at) in home,
                    'transport needs a separate land destination')
            expected.extend((f'3,{order.unload_at}','8,2'))
        require(all(wp in m.wp for wp in order.attack_waypoints),'missing attack waypoint')
        expected.extend(f'1,{wp}' for wp in order.attack_waypoints)
        if order.target is None:
            require(expected,'movement-only order needs a waypoint')
        else:
            expected.append(f'0,{order.target}')
            if order.target!=1:
                expected.append('0,1')
        require(ac[start][0][7]==sec(key)['Waypoint']==chr(65+lane)
                and script==expected,'bad production attack target')

    stock = production.miner_restock
    if stock:
        owner = variant.command_for(stock.rally)
        rules = sec('AITriggerTypes')
        require(len(rules)==1 and sec('AITriggerTypesEnable')=={k:'yes' for k in rules},
                'expected one enabled miner rule')
        fields = next(iter(rules.values())).split(',')
        require(len(fields)==18 and fields[2:6]==[owner,'1','1','HARV']
                and fields[6]==stock.target.to_bytes(4,'little').hex().ljust(64,'0')
                and fields[7:]==['5000']*3+['0','0','2','0','<none>','1','1','1'],
                'wrong miner count condition or AI settings')
        require('HarvestersPerRefinery' not in sec('General') and sec('IQ').get('Harvester')==str(production.iq+1)
                and sec('General').get('TeamDelays')==','.join([str(stock.interval)]*3),
                'wrong miner stock check timing or native replacement')
        key = fields[1]
        force,script = orders(key,False,owner,priority=10,civilian=True)
        require(force==((1,'HARV'),) and script==['58,15'] and sec(key)['Recruiter']=='no'
                and sec(key)['Waypoint']==chr(65+stock.rally) and stock.rally in m.wp
                and any(h==owner+' House' and n=='NAREFN' for _,h,n,_,_ in m.objects),
                'wrong miner order or missing refinery')
    else:
        require('AITriggerTypes' not in m.sec and 'AITriggerTypesEnable' not in m.sec,
                'stale local AI rules')
    for i,g in enumerate(production.guards):
        hits = [k for k,rows in ac.items() if k not in paired.values()
                and rows[0][0]=='4' and rows[0][2] in sec('TeamTypes').values()
                and sec(rows[0][2]).get('Name')==g.name]
        require(len(hits)==1,'garrison relief trigger count')
        k = hits[0]
        owner = variant.command_for(g.rally)
        period = g.relief_period(i)
        if g.on_loss is None:
            delay = g.first_at or period or g.once_at
            require(ev[k]==[('13','0',str(delay))],'wrong garrison relief timing')
        else:
            require(g.period is None and ev[k]==[('48','0','0')],'wrong garrison loss event')
            name,u,v = g.on_loss
            tag = trigger_tags[k]
            tag_field = {'Structures':6,'Units':7,'Infantry':8}
            attached = [(kind,h,n,p) for kind,h,n,p,f in m.objects
                        if f[tag_field[kind]]==tag]
            require(attached==[('Units',owner+' House',name,xy(u,v,m.w))],
                    'garrison loss tag must be exclusive to the original vehicle')
        consume(k,owner,period is not None and g.first_at is None)
        key = ac[k][0][2]
        build = ('4','1',key,'0','0','0','0',chr(65+g.rally))
        if g.first_at is not None:
            loop = paired.get(k)
            require(loop and ac[k]==[build,('53','2',loop,'0','0','0','0','A')]
                    and ac[loop]==[build] and ev[loop]==[('13','0',str(period))],
                    'wrong garrison repeat')
            consume(loop,owner,True,True)
        else:
            require(ac[k]==[build],'wrong garrison request')
        force,script = orders(key,True,owner,priority=g.priority)
        require(force==g.force,'wrong garrison force')
        patrol = [f'3,{g.rally}','5,2','6,1']
        if g.attack_base_threats:
            patrol.insert(1,'0,8')
        for waypoint in g.via:
            require(m.wp.get(waypoint) in home,'unreachable garrison stop')
            patrol[-2:-2] = ['5,2',f'3,{waypoint}']
        require(script==patrol,'bad garrison patrol')
        require(g.rally in m.wp and chr(65+g.rally)==ac[k][0][7]==sec(key)['Waypoint'] and
                all((u in SHIPS)==(m.kind(m.wp[g.rally])=='water') for _,u in force),
                'garrison rally waypoint mismatch')
        require(any(h==owner+' House' and n==g.factory for _,h,n,_,_ in m.objects),
                'missing garrison factory')
    return used,teams


def verify_orders(m,sec,home,sea,cls,*,objective_check=None):
    triggers,tags,ev,ac,bound,modes = trigger_tables(sec)
    owners = {name:i for i,name in sec('Countries').items()}
    masks = (verify_economy(m,sec,triggers,tags,ev,ac,cls,north_of=cls.depot_limit)
             if cls.production and cls.production.depot_groups() else {})
    used = set(masks)
    for k in masks:
        require(modes[k]=='0' and triggers[k].split(',')[3]=='0','bad depot tag')
    for rows in ac.values():
        for op,kind,arg,*rest in rows:
            require(op!='54','orders must survive losses: reactors must not disable orders')
            if op=='53':
                require(arg in triggers,'missing loop')
            if op=='17':
                require(int(arg) in m.wp,'missing reveal waypoint')

    def check(k,owner,events,ops,repeat=False,disabled=False):
        require(k in triggers and k not in used,f'duplicate or missing trigger {k}')
        used.add(k)
        fields = triggers[k].split(',')
        require(fields[0]==owner and fields[3:7]==[str(int(disabled)),'1','1','1']
                and modes[k]==('2' if repeat else '0'),f'trigger owner or state {k}')
        require(ev[k]==[(str(op),'0',str(arg)) for op,arg in events] and
                ac[k]==[tuple(str(v) for v in row) for row in ops],f'trigger payload {k} ({fields[2]})')

    def act(op,arg=0,kind=0,wp='A'):
        return op,kind,arg,0,0,0,0,wp

    def unique(keys,role):
        hits = list(keys)
        require(len(hits)==1,f'expected one {role}')
        return hits[0]

    def single_event(op,arg):
        return unique((k for k in ev if ev[k]==[(str(op),'0',str(arg))]),f'event {op}/{arg}')

    goals = cls.goals
    sites = [(n,p,f[6],h) for k,h,n,p,f in m.objects if k=='Structures']
    # A capture objective can validate its own winning event. All other orders
    # still pass through the same owner, payload, team and timing checks.
    if objective_check is not None:
        objective_check(m,cls,bound,ev,ac,check)
        names = list(cls.progress)
    else:
        flags = []
        for i,(name,wp,_) in enumerate(goals.targets+goals.protect):
            tag,h = unique(((tag,h) for n,p,tag,h in sites if n==name and
                            m.wp[wp] in box(*p,*FOUNDATIONS[n])),name)
            protected = i>=len(goals.targets)
            owner = BLUE if protected else cls.owner_at(RED,uv(m.wp[wp],m.w)[0])
            require(tag in bound and h==owner+' House','objective ownership')
            if protected or i<len(goals.destroy):
                require(sec(name)['Capturable']=='no' and sec(name)['Unsellable']=='yes','objective rules')
            k = bound[tag]
            if protected:
                ops = [act(68)]
            else:
                ops = [act(56,i)]
                if i>=len(goals.destroy):
                    ops.append(act(17,goals.reveal_on_loss[i-len(goals.destroy)][3]))
                else:
                    flags.append(ac[k][0][2])
            check(k,BLUE,[(48,0)],ops)

        names = [name for _,_,name in goals.targets]
    variables = sec('VariableNames')
    lab = None
    if cls.production and cls.production.watch_lab:
        lab = len(names)
        names.append('AlliedLabSeen')
        notice = [act(56,lab)]
        if cls.air_alert is not None:
            notice.append(act(17,cls.air_alert))
        check(unique((k for k in ev if ev[k]==[('32','0','6')]),'Allied lab watch'),BLUE,[(32,6)],notice)
    yard_lost = None
    if cls.production and cls.production.watch_allied_yard:
        yard_lost = len(names)
        names.append('AlliedYardLost')
        check(single_event(57,23),cls.player,[(57,23)],[act(56,yard_lost)])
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
            notice = act(56,timeouts[order.name])
            watch = unique((k for k,rows in ac.items() if rows==[tuple(map(str,notice))]),
                           'arrival timeout')
            check(watch,cls.command_for(order.lane),
                  [(13,order.arrival_timeout),(36,departures[order.name]),(37,arrivals[order.name])],
                  [notice])
        for deadline in cls.production.deadlines:
            closed[deadline] = len(names)
            names.append(f'Closed{deadline}')
            notice = act(56,closed[deadline])
            watch = unique((k for k,rows in ac.items() if rows==[tuple(map(str,notice))]),
                           'follow-up deadline')
            check(watch,cls.player,[(13,deadline)],[notice])
    names.extend(f'Breach{rally}' for rally,*_ in cls.alarm_lines if rally in cls.flank_responses)
    if cls.production:
        for timer in cls.production.raid_windows:
            notice = act(56,len(names))
            names.append(f'RaidWindow{timer}')
            watch = unique((k for k,rows in ac.items() if rows==[tuple(map(str,notice))]),'raid window')
            check(watch,cls.player,[(13,timer)],[notice])
        if cls.production.air_pair:
            names.extend(('AirReady','ArmorSlot'))
    require(variables=={str(i):name+',0' for i,name in enumerate(names)},'progress flags')
    if objective_check is None:
        win = unique((k for k,rows in ac.items() if any(a[0]=='67' for a in rows)),'victory')
        require(len(ev[win])==len(flags) and set(ev[win])=={('36','0',i) for i in flags},'victory conditions')
        check(win,BLUE,[(36,v) for _,_,v in ev[win]],
              [act(113,1),act(21,'EVA_MissionAccomplished',6),act(67)])
        # Exact set equality above also covers missions too large to enumerate exhaustively.
        if len(variables)<=12:
            for state in product((False,True),repeat=len(variables)):
                require(all(state[int(v)] for _,_,v in ev[win])==all(state[:len(flags)]),
                        'bad victory combination')
    check(single_event(11,owners[BLUE]),BLUE,[(11,owners[BLUE])],[act(68)])
    begin = unique((k for k,a in ac.items() if a[0][0]=='112'),'introduction')
    focus = goals.focus if goals else 98
    require(focus in m.wp and (focus==98 or 0<=focus<26),'camera waypoint')
    camera = 'CU' if focus==98 else chr(65+focus)
    sight = [act(16)] if goals and goals.reveal_all else [act(17,wp) for wp in cls.reveal]
    check(begin,BLUE,[(13,0)],[act(112,focus,wp=camera),act(21,'EVA_EstablishBattlefieldControl',6),
                                *sight])
    teams = set()
    if cls.production:
        factory,teams = verify_factories(m,sec,triggers,ev,ac,cls,lab,home,sea,
                                         yard_lost=yard_lost,arrivals=arrivals,
                                         departures=departures,timeouts=timeouts,closed=closed)
        require(used.isdisjoint(factory),'overlapping trigger roles')
        used.update(factory)
    scripts = {sec(t)['Script'] for t in teams}
    forces = {sec(t)['TaskForce'] for t in teams}

    def team(k,owner,wp,force,script,*,direct=False,guard=False,limit=1,priority=5,recruit=False,
             civilian=False,only_target_house_enemy=True,airborne=False):
        key = ac[k][0][2]
        require(key in sec('TeamTypes').values() and key not in teams,'missing or reused team')
        t = sec(key)
        teams.add(key)
        scripts.add(t['Script'])
        forces.add(t['TaskForce'])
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
        require(all(n>0 and (airborne or (unit in SHIPS)==(m.wp[wp] in sea)) for n,unit in force),
                'wrong deployment surface')
        return act(80 if direct else 4,key,1,t['Waypoint'])

    # Match by event and delivery type, including the reserve and timed counterattack.
    announced = set()
    def reinforcement(t,wp,force,via,role='wave'):
        friendly = role=='reserve'
        owner = BLUE if friendly else cls.command_for(wp)
        k = unique((k for k,a in ac.items() if a[0][0]=='80' and ev[k]==[('13','0',str(t))]
                    and a[0][7]==chr(65+wp) and triggers[k].split(',')[0]==owner),
                   f'{role} timing at {t} from {wp}')
        attack = '0,1' if cls.production else '0,0'
        area = sea if force[0][1] in SHIPS else home
        target = cls.reserve_target if friendly else None
        if friendly:
            attack = '5,1' if target is None else f'0,{target}'
        strike = cls.reserve_strike if friendly else None
        # Only an all-aircraft strike may use sea cells for both entry and turns.
        airborne = strike is not None and all(unit=='BEAG' for _,unit in force)
        if airborne:
            area = home | sea
        require(all(m.wp[v] in area for v in (wp,*via)),f'unreachable route from {wp}')
        script = [f'3,{v}' for v in via]
        if strike is not None:
            require(strike in m.wp and target is None,'invalid reserve strike waypoint')
            script.extend([f'1,{strike}',f'3,{wp}'])
        else:
            script.append(attack)
        ops = [team(k,owner,wp,force,script,direct=True,airborne=airborne,
                    only_target_house_enemy=target is None and strike is None)]
        if friendly:
            ops.append(act(17,wp))
            if t not in announced:
                ops.append(act(21,'EVA_ReinforcementsHaveArrived',6))
                announced.add(t)
        check(k,owner,[(13,t)],ops)

    for t,wp,force in cls.waves:
        reinforcement(t,wp,force,cls.approaches[wp])
    for t,wp,force,via in cls.reserve_orders():
        reinforcement(t,wp,force,via,'reserve')
    for _,t,wp,force in cls.counterattacks:
        reinforcement(t,wp,force,cls.counter_routes[wp],'counterattack')

    for (name,u,v),delay in cls.defense_loss_times.items():
        owner = cls.owner_at(RED,u)
        tag = unique((t for n,p,t,h in sites if n==name and h==owner+' House' and
                      xy(u,v,m.w) in box(*p,*FOUNDATIONS[n])),f'timed {name} site')
        require(tag in bound,'missing timed building loss tag')
        # Destroy Attached Object must not take another building or a unit with it.
        require(sum(row[6 if kind=='Structures' else 8 if kind=='Infantry' else 7]==tag
                    for kind,_,_,_,row in m.objects)==1,'shared timed building loss tag')
        check(bound[tag],owner,[(13,delay)],[act(32)])

    miners = {p:row[7] for _,_,name,p,row in m.objects if name=='HARV'}
    for site,time in zip(cls.miners,cls.miner_loss_times()):
        tag = miners.get(xy(*site,m.w))
        require(tag in bound,'missing timed miner loss tag')
        require(sum(row[7]==tag for kind,_,_,_,row in m.objects if kind=='Units')==1,
                'shared timed miner loss tag')
        check(bound[tag],cls.owner_at(RED,site[0]),[(13,time)],[act(32)])
    if cls.scripted_miners:
        wp = cls.miner_rally
        owner = cls.command_for(wp)
        build = None
        for i,site in enumerate(cls.miners):
            tag = miners.get(xy(*site,m.w))
            require(tag in bound,'miner loss tags')
            k = bound[tag]
            if build is None:
                build = team(k,owner,wp,((1,'HARV'),),cls.miner_script,limit=len(cls.miners),
                             civilian=True,priority=10)
            check(k,owner,[cls.miner_order_event(i)],[build])
    for i,wp in enumerate(cls.oil_targets):
        require(any(n=='CAOILD' and p==m.wp[wp] for _,_,n,p,_ in m.objects),'missing oil target')
        rally = cls.oil_rallies[wp]
        owner = cls.command_for(rally)
        k = unique((k for k,a in ac.items() if a[0][0]=='4' and
                    sec(a[0][2])['Name']==f'Secure oil {wp}'),'oil order')
        build = team(k,owner,rally,((1,'SENGINEER'),),[f'1,{wp}'],civilian=True)
        check(k,owner,[(13,cls.oil_first+150*i)],[build])
    for wp,(_,sites) in cls.mine_posts.items():
        owner = cls.command_for(wp)
        tag = unique({miners.get(xy(*site,m.w)) for site in sites},'mine tag')
        require(tag in bound,'unbound miner')
        attached = [(kind,h,n,p,row[6]) for kind,h,n,p,row in m.objects
                    if row[6 if kind=='Structures' else 8 if kind=='Infantry' else 7]==tag]
        expected = [('Units',owner+' House','HARV',xy(*site,m.w),'Harvest') for site in sites]
        require(sorted(attached)==sorted(expected),'wrong mine alarm attachments')
        require(m.wp[wp] in home,'unreachable mine rally')
        k = bound[tag]
        build = team(k,owner,wp,((3,'HTNK'),),[f'3,{wp}','0,8','0,1'],priority=9)
        ops = [build]
        if cls.alarm_sound:
            ops.append(act(19,cls.alarm_sound,7))
        check(k,owner,[(44,owners[BLUE])],ops)

    alarm = {ml.cell(p):tag for p,tag in sec('CellTags').items()} if 'CellTags' in m.sec else {}
    for wp,*bounds in cls.alarm_lines:
        area = sea if wp in cls.naval_alarms else home
        start = cls.alarm_origins.get(wp)
        occupied = {p for kind,_,_,p,_ in m.objects if kind!='Structures'}
        owner = cls.command_for(wp)
        cells = {p for p in area-occupied if on_perimeter(*uv(p,m.w),*bounds)}
        require(cells and cells<=alarm.keys() and (start is None or
                m.wp[wp] not in flood(area-cells,m.wp[start],diagonal=True)),
                'alarm bypass')
        tag = unique({alarm.pop(p) for p in cells},'intercept tag')
        require(tag in bound,'unknown intercept')
        k = bound[tag]
        force,direct = cls.intercepts[wp]
        script = ['0,1'] if direct else [f'3,{wp}','0,1']
        if len(bounds)==4:
            require(not direct, 'inner defense must use a local factory')
            script = [f'3,{wp}','5,2','6,1']
        ops = [team(k,owner,wp,force,script,priority=8,direct=direct,
                    only_target_house_enemy=cls.intercept_only_target_house_enemy)]
        if cls.alarm_sound:
            ops.append(act(19,cls.alarm_sound,7))
        if wp in cls.flank_responses:
            lane,target = cls.flank_responses[wp]
            signal = names.index(f'Breach{wp}')
            ops.append(act(56,signal))
            response = single_event(36,signal)
            other = cls.command_for(lane)
            build = team(response,other,lane,((4,'HTNK'),),[f'0,{target}','0,1'],priority=8,
                         only_target_house_enemy=cls.flank_restricted(wp))
            check(response,other,[(36,signal)],[build])
            order = cls.production.handoffs.get(wp)
            if order:
                require(lane==order.lane,'wrong breach handoff lane')
                window = names.index(f'RaidWindow{order.first-order.period}')
                follow = unique((t for t,rows in ac.items() if t!=response and rows==ac[response]),
                                'counter raid follow')
                check(follow,other,[(13,order.period),(36,window),(36,signal)],[build],repeat=True)
        patrol = cls.perimeter_patrols.get(wp)
        if patrol:
            label = f'Perimeter patrol {wp}'
            loop = unique((i for i,row in triggers.items() if row.split(',')[2]==label),label)
            ops.append(act(53,loop,2))
            steps = []
            for stop in patrol.route:
                require(m.wp.get(stop) in home-occupied,'blocked patrol stop')
                steps.extend([f'3,{stop}','5,2'])
            build = team(loop,owner,wp,patrol.force,[*steps,'6,1'],priority=7,
                         guard=True,only_target_house_enemy=False)
            check(loop,owner,[(13,patrol.period)],[build],repeat=True,disabled=True)
        check(k,owner,[(1,owners[BLUE])],ops)
    require(not alarm and used==triggers.keys(),'unexpected alarms or triggers')
    for name,keys in (('TeamTypes',teams),('ScriptTypes',scripts),('TaskForces',forces)):
        require(set(sec(name).values())==keys and len(keys)==len(teams)==len(sec(name)),
                f'orphaned {name}')

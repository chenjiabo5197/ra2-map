"""Read back factory requirements, order payloads, and production timers."""
from ra2map.naval import SHIPS
from ra2map.terrain import xy
from missions.validators.common import require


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

    def orders(key, reinforce, owner, limit=1, recruitable=False, priority=5, civilian=False,
               *, only_target_house_enemy=True, return_on_unload=False):
        require(key in sec('TeamTypes').values() and key not in teams,'factory team registration')
        teams.add(key)
        t = sec(key)
        require(t['House']==owner and t['Autocreate']=='yes' and t['Max']==str(limit) and
                t['Full']=='no' and t['Aggressive']==('no' if civilian else 'yes') and t['Suicide']=='no' and
                t['Priority']==str(priority) and t['Reinforce']==('yes' if reinforce else 'no') and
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
                # Use the deck, not the water beneath it. Occupancy and approach clearance
                # are separate route checks, including occupied ports and rally points.
                require(wp in m.wp,'wrong deployment surface')
                water = m.wp[wp] not in variant.deck and m.kind(m.wp[wp])=='water'
                require(all((unit in SHIPS)==water for _,unit in force),'wrong deployment surface')
        if order.name in departures:
            expected.append(f'39,{departures[order.name]}')
        expected.extend(f'3,{wp}' for wp in order.via)
        if order.name in arrivals:
            expected.append(f'39,{arrivals[order.name]}')
        if order.unload_at is not None:
            require(order.load_at_rally and order.unload_at!=lane and m.wp.get(order.unload_at) in home,
                    'transport needs a separate land destination')
            expected.extend((f'3,{order.unload_at}','8,2'))
        if order.gather_before_attack:
            expected.append('53,0')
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
        conditions = [('32','0','61')] if g.needs_shipyard else []
        if g.needs_radar:
            conditions.append(('32','0','13'))
        if g.on_attack:
            require(period is None and ev[k]==[('44','0',owners[variant.player]),*conditions],
                    'wrong garrison attack alarm')
            tag = trigger_tags[k]
            field = {'Structures':6,'Units':7,'Infantry':8}
            attached = [(kind,h,n,p) for kind,h,n,p,f in m.objects if f[field[kind]]==tag]
            expected = [('Units',country+' House',n,xy(u,v,m.w)) for country,n,u,v in g.on_attack]
            require(sorted(attached)==sorted(expected),'wrong garrison attack attachments')
        elif g.on_loss is None:
            delay = g.first_at or period or g.once_at
            require(ev[k]==[('13','0',str(delay)),*conditions],'wrong garrison relief timing')
        else:
            require(g.period is None and ev[k]==[('48','0','0'),*conditions],'wrong garrison loss event')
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
                    and ac[loop]==[build] and ev[loop]==[('13','0',str(period)),*conditions],
                    'wrong garrison repeat')
            consume(loop,owner,True,True)
        else:
            require(ac[k]==[build],'wrong garrison request')
        force,script = orders(key,g.reinforce,owner,priority=g.priority,only_target_house_enemy=g.only_target_house_enemy)
        require(force==g.force,'wrong garrison force')
        station = g.destination
        area = sea if g.factory=='NAYARD' else home
        require(m.wp.get(station) in area,'unreachable garrison station')
        patrol = [f'3,{station}','5,2','6,1']
        if g.attack_base_threats:
            patrol.insert(1,'0,8')
        for waypoint in g.via:
            require(m.wp.get(waypoint) in area,'unreachable garrison stop')
            patrol[-2:-2] = ['5,2',f'3,{waypoint}']
        require(script==patrol,'bad garrison patrol')
        require(g.rally in m.wp and chr(65+g.rally)==ac[k][0][7]==sec(key)['Waypoint'] and
                all((u in SHIPS)==(m.kind(m.wp[g.rally])=='water') for _,u in force),
                'garrison rally waypoint mismatch')
        require(any(h==owner+' House' and n==g.factory for _,h,n,_,_ in m.objects),
                'missing garrison factory')
    return used,teams

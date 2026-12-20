"""Static checks against the actual exported mission, independent of the generator's in-memory state."""
from collections import Counter, deque
from itertools import combinations, product
from math import gcd
from ra2map import maplib as ml
from .registry import add_modes, for_class, select
from .snow_echo import FOUNDATIONS, box, generate, xy, W, H, LOCAL


def require(test, message):
    if not test:
        raise ValueError(message)


def groups(row, width):
    count,*items = row.split(',')
    require(len(items)==int(count)*width, f'bad argument count {row}')
    return [tuple(items[i:i+width]) for i in range(0,len(items),width)]


def around(p):
    x,y = p
    return [(x+1,y),(x-1,y),(x,y+1),(x,y-1)]


def wide_track(land):
    """Centers with 5 by 5 clearance from static obstacles in raw map cells."""
    return {(x,y) for x,y in land if all(q in land for q in box(x-2,y-2,5,5))}


def flood(passable, start, *, diagonal=False):
    require(start in passable, f'blocked starting point {start}')
    seen = {start}
    todo = deque([start])
    while todo:
        x,y = todo.popleft()
        for q in (box(x-1,y-1,3,3) if diagonal else around((x,y))):
            if q in passable and q not in seen:
                seen.add(q)
                todo.append(q)
    return seen


def verify_gate(m, land, buildings, enemies):
    # Give a hypothetical flanking unit every advantage: it can move diagonally and
    # ignore buildings, cliffs, shores, trees and LocalSize. Only deep water stops it.
    start = m.wp[98]
    gx,gy = ml.project(*m.wp[6],m.w)
    def pos(p):
        u,v = ml.project(*p,m.w)
        return u-gx,v-gy
    outside_gate = {p for p in m.tiles if m.kind(p)!='water' and
                    not (-5<=pos(p)[0]<=6 and -1.5<=pos(p)[1]<=.5)}
    home = flood(outside_gate,start,diagonal=True)
    require(all(m.wp[i] not in home for i in (0,3,11)), 'land detour around the gate')
    require(all(m.wp[i] in home for i in (12,13)), 'reserve arrives outside base')
    # In the real layout, keep a central column clear even with both pillboxes standing.
    width = Counter(v for u,v in map(pos,land) if abs(u)<=1.5)
    for v in range(-12,19):
        require(width[v/2]>=3, f'narrow or obstructed gate at {gy+v/2}')
    safe = flood({p for p in land if pos(p)[1]>=2}, start)
    clear = land - {p for kind,_,_,p,_ in m.objects if kind!='Structures'}
    reserve_path = flood(clear,m.wp[12])
    require(all(m.wp[i] in reserve_path for i in (13,6,11)), 'reserve blocked by initial units')
    for i in (0,3,12):
        x,y = m.wp[i]
        require(set(box(x-2,y-2,5,5))<=clear, f'spawn zone blocked at waypoint {i}')
    for name,cells,_ in buildings:
        if name in {'GACNST','GAREFN','GAWEAP','GAPILE','GAPOWR','GAAIRC'}:
            require(cells<=home and any(q in safe for p in cells for q in around(p)),
                    f'{name} is outside the defended area')
    rear_ore = [idx for p,(idx,_) in m.overlay.items() if p in safe]
    require(rear_ore.count(30)>=20 and len(rear_ore)-rear_ore.count(30)>=110, 'rear resources')
    defenders = Counter(n for kind,house,n,p,_ in m.objects if house=='Alliance House')
    for name,count in {'ATESLA':2,'GAPILL':2,'CMIN':2,'GAREFN':2,'GAWEAP':1,'GAPOWR':3}.items():
        require(defenders[name]>=count, f'missing base support {name}')
    for kind,house,n,p,_ in m.objects:
        if house in enemies:
            require(p not in home,'enemy behind defensive line')
        if n=='CMIN':
            require(p in safe,'miner outside gate')
        if n in ('ATESLA','GAPILL') and house=='Alliance House':
            require(abs(pos(p)[0])<=3 and 0<=pos(p)[1]<=5,'defense away from gate')
    return safe


def verify_industry(m, sec, land, occupied, variant, country):
    # Check mining and reconstruction separately. A nearby allied factory
    # cannot supply a missing production chain or a construction yard.
    multi = len(variant.enemy_countries)>1
    house = country+' House'
    red = [(k,n,p,f) for k,h,n,p,f in m.objects if h==house]
    houses = sec(house)
    money = variant.funds[country] if multi else 200
    require(houses['IQ']=='5' and houses['Credits']==str(money) and houses['Country']==country and
            houses['TechLevel']=='10' and houses['PlayerControl']=='no','inactive Soviet economy')
    require(set(houses['Allies'].split(','))=={c+' House' for c in variant.enemy_countries},
            'incorrect Soviet alliance')
    buildings = Counter(n for k,n,_,_ in red if k=='Structures')
    minimum = ({'NAREFN':2,'NAWEAP':2,'NAHAND':2,'NACNST':1,'NARADR':1} if multi else
               {'NAREFN':6,'NAWEAP':7,'NAHAND':10,'NACNST':1,'NARADR':1})
    require(all(buildings[n]>=count for n,count in minimum.items()),'missing Soviet production buildings')
    if multi:
        require(houses.get('Color')==variant.colors[country],'wrong Soviet color')
        require(buildings['NANRCT']==1 and buildings['NATECH']==int(country=='Russians')
                and sec('NANRCT').get('Prerequisite')=='NACNST','reactor rebuild dependency')
        for _,name,p,_ in red:
            u,_ = ml.project(*p,m.w)
            require(variant.owner_at('Russians',u)==country,f'wrong sector for {name}')
    order = ('NANRCT','NACNST','NAWEAP','NAHAND','NAREFN','NADEPT','NARADR')
    sites = {(name,pos) for kind,name,pos,_ in red if kind=='Structures' and name in order}
    keys = sorted(k for k in houses if k.isdigit())
    require(houses.get('NodeCount')==str(len(sites)) and
            keys==[f'{i:03d}' for i in range(len(sites))],'base plan count or numbering mismatch')
    previous = -1
    for key in keys:
        row = houses[key].split(',')
        require(len(row)==3 and row[1].isdigit() and row[2].isdigit(),f'bad base node {key}')
        site = (row[0],(int(row[1]),int(row[2])))
        require(site in sites,f'duplicate or unexpected base node {key}')
        sites.remove(site)
        rank = order.index(row[0])
        require(rank>=previous,'base plan out of dependency order')
        previous = rank
    miners = {p for k,n,p,_ in red if k=='Units' and n=='HARV'}
    drills = {p for p,n in m.terrain.items() if n=='TIBTRE01'}
    require(len(miners)>=(2 if multi else 8) and all(f[6]=='Harvest' for _,n,_,f in red if n=='HARV'),
            'inactive Soviet miner')
    require(len(drills)>=6 and sec('Basic')['TiberiumGrowthEnabled']=='yes' and
            sec('SpecialFlags')['TiberiumGrows']=='yes','ore regeneration disabled')

    def near(points, steps):
        seen = set(points)
        edge = seen.copy()
        for _ in range(steps):
            edge = {q for p in edge for q in around(p) if q in land and q not in seen}
            seen.update(edge)
        return seen

    serviced = set()
    clear = land - occupied
    for _,n,p,_ in red:
        if n not in ('NAWEAP','NAREFN','NAHAND'):
            continue
        x,y = p
        w,h = FOUNDATIONS[n]
        require(len(set(box(x,y+h,w,1)) & clear)>=2,f'obstructed exit {n} {p}')
        if n=='NAREFN':
            area = near(box(x,y,w,h),16)
            require(area & miners and len(area & m.overlay.keys())>=20,f'isolated refinery {p}')
            require(any(q in area for d in drills for q in around(d)),f'no ore drill near {p}')
            serviced.update(area & miners)
    require(serviced==miners and all(near([p],14) & m.overlay.keys() for p in miners),
            'no short mining route')


def verify_economy(m, sec, triggers, tags, ev, ac, variant):
    # Compute both per-house ore bonuses and the total initial grant, including
    # transfers. Each conditional building needs its own one-shot trigger.
    general = sec('General')
    groups = variant.production.depot_groups()
    bonus = 50 if len(groups)>1 else 25
    require(general.get('CampaignMoneyDeltaEasy')==general.get('CampaignMoneyDeltaHard')=='0'
            and general.get('PurifierBonus')==f'{bonus}%', 'wrong campaign economy')
    countries = {v:k for k,v in sec('Countries').items()}
    buildings = {p:(h,n,f[6]) for kind,h,n,p,f in m.objects
                 if kind=='Structures' and n in {g[1] for g in groups}}
    masks = {}
    totals = [0,0,0]
    for owner,name,grant,fixed,sites in groups:
        silo = sec(name)
        require(silo.get('OrePurifier')=='yes' and silo.get('Powered')=='no'
                and silo.get('NeedsEngineer')=='no' and silo.get('ProduceCashStartup')==str(grant)
                and silo.get('ProduceCashAmount')=='0' and silo.get('Capturable')=='no'
                and silo.get('Unsellable')=='yes','wrong ore depot rules')
        active = [0,0,0]
        w,h = FOUNDATIONS[name]
        for i,(u,v) in enumerate(sites):
            x,y = xy(u,v,m.w)
            pos = x-(w-1)//2,y-(h-1)//2
            require(pos in buildings and v<65,'missing or misplaced ore depot')
            house,kind,tag = buildings.pop(pos)
            require(kind==name,'wrong ore depot type')
            if i<fixed:
                require(house==owner+' House' and tag=='None','unexpected Soviet depot tag')
                continue
            require(house=='Neutral House' and tag in tags,'unattached ore depot')
            key = tags[tag].split(',')[2]
            require(key not in masks and ev[key]==[('13','0','0')]
                    and ac[key]==[('14','0',countries[owner],'0','0','0','0','A')]
                    and triggers[key].startswith(owner+','),'invalid ore depot transfer')
            mask = tuple(triggers[key].split(',')[4:7])
            require(mask in (('0','1','1'),('0','0','1')),'invalid ore depot difficulty')
            masks[key] = mask
            for level,bit in enumerate(mask):
                active[level] += int(bit)
        for level,extra in enumerate(active):
            totals[level] += int(sec(owner+' House')['Credits'])*100 + extra*grant
            require(100+(fixed+extra)*bonus==(150,200,300)[level],
                    f'wrong economy at difficulty {level} for {owner}')
    transfers = {k for k,rows in ac.items() if any(a[0]=='14' for a in rows)}
    require(not buildings and transfers==masks.keys(),'wrong ore depot count')
    require(totals==[20000,30000,50000],'wrong economy across Soviet bases')
    return masks


def verify_support(m, sec, triggers, ev, ac, reachable, occupied, variant):
    """Trace each one-shot support request back to the object, timer or entry cells."""
    player, = [i for i,v in sec('Countries').items() if v=='Alliance']
    require(sec('IQ').get('Harvester')=='1' and
            sec('General').get('HarvestersPerRefinery')==str(variant.production.miners_per_refinery),
            'missing native miner replacement')
    require(sec('ZEP').get('CanPassiveAquire')==sec('ZEP').get('OpportunityFire')=='yes',
            'inactive Kirov engagement')
    tags = {k:v.split(',')[2] for k,v in sec('Tags').items()}
    used = set()

    def check(k, force, script, wp, civilian, limit=1, direct=False, extra=(), priority=None):
        owner = variant.command_for(wp)
        op = '80' if direct else '4'
        require(k in ac and k not in used and len(ac[k])==1+len(extra) and ac[k][0][:2]==(op,'1')
                and tuple(a[:3] for a in ac[k][1:])==extra
                and triggers[k].startswith(owner+','),'invalid support order')
        used.add(k)
        team = ac[k][0][2]
        require(team in sec('TeamTypes').values(),'unregistered support order')
        t = sec(team)
        if priority is not None:
            require(t.get('Priority')==str(priority),'wrong support priority')
        require(t['TaskForce'] in sec('TaskForces').values() and t['Script'] in sec('ScriptTypes').values()
                and t['House']==owner and t['Max']==str(limit) and t['Autocreate']==('no' if direct else 'yes')
                and t['Full']=='no' and t['Reinforce']=='no'
                and t['Aggressive']==t['OnlyTargetHouseEnemy']==('no' if civilian else 'yes')
                and t['Waypoint']==ac[k][0][7]==chr(65+wp),'support recruitment settings')
        rows = lambda section:[v for i,v in sec(section).items() if i.isdigit()]
        require(rows(t['TaskForce'])==[force] and rows(t['Script'])==script,
                'wrong support force or script')

    miners = [f[7] for kind,h,n,p,f in m.objects if n=='HARV']
    oil = {p for kind,h,n,p,_ in m.objects if h=='Neutral House' and n=='CAOILD'}
    if variant.scripted_miners:
        require(len(set(miners))==len(miners)==8,'missing miner loss tags')
        for tag in miners:
            require(tag in tags and ev[tags[tag]]==[('48','0','0')],'miner loss event')
            check(tags[tag],'1,HARV',['11,10'],16,True,8)
    else:
        if variant.mine_posts:
            remaining = {p:(h,f[7]) for _,h,n,p,f in m.objects if n=='HARV'}
            for wp,(rally,sites) in variant.mine_posts.items():
                x,y = xy(*rally,m.w)
                require(m.wp.get(wp)==(x,y) and set(box(x-1,y-1,3,3))<=reachable-occupied,
                        'blocked mine relief rally')
                alarms = set()
                for site in sites:
                    owner,tag = remaining.pop(xy(*site,m.w),(None,None))
                    require(owner==variant.command_for(wp)+' House' and tag in tags
                            and max(abs(a-b) for a,b in zip(site,rally))<=6,'invalid mine alarm')
                    alarms.add(tags[tag])
                require(len(alarms)==1 and ev[next(iter(alarms))]==[('44','0',player)],
                        'wrong miner attack event')
                check(next(iter(alarms)),'3,HTNK',[f'3,{wp}','0,8','0,1'],wp,False,priority=9)
            require(not remaining and len(miners)==8,'unprotected starting miner')
        else:
            require(miners==['None']*8,'unexpected miner loss tags')
        require(oil=={xy(u,v,m.w) for n,u,v in variant.neutral if n=='CAOILD'}
                and len(oil)==6 and not ({18,19,20}-variant.mine_posts.keys()).intersection(m.wp)
                and sum(n=='CAOILD' for _,_,n,_,_ in m.objects)==6,'unexpected oil layout')
        for tf in sec('TaskForces').values():
            require(all(v.split(',')[-1] not in ('HARV','SENGINEER','ENGINEER')
                        for i,v in sec(tf).items() if i.isdigit()),'scripted miner or engineer in native trial')
    for i,wp in enumerate(variant.oil_targets):
        require(m.wp.get(wp) in oil and ml.project(*m.wp[wp],m.w)==variant.oil_targets[wp],
                'wrong oil derrick target')
        hits = [k for k,rows in ev.items() if rows==[('13','0',str(240+150*i))]
                and len(ac[k])==1 and ac[k][0][0]=='4']
        require(len(hits)==1,'missing engineer order')
        check(hits[0],'1,SENGINEER',[f'1,{wp}'],14+i,True)
    sectors = {}
    alarms = set()
    for cell,tag in sec('CellTags').items():
        p = ml.cell(cell)
        require(p in reachable and p not in occupied and tag in tags,'invalid perimeter cell')
        alarms.add(p)
        u,v = ml.project(*p,m.w)
        lines = [wp for wp,left,right,y in variant.alarm_lines if left<=u<=right and y<=v<y+2]
        require(len(lines)==1,'perimeter outside northern defense')
        sectors.setdefault(lines[0],set()).add(tags[tag])
    require(set(sectors)=={14,15,17},'missing perimeter')
    for rally,keys in sectors.items():
        require(len(keys)==1,'wrong perimeter event')
        alarm, = keys
        require(ev[alarm]==[('1','0',player)],'wrong perimeter event')
        force,direct = variant.intercepts[rally]
        (count,unit), = force
        script = ['0,1'] if direct else [f'3,{rally}','0,1']
        extra = ()
        if rally in variant.flank_responses:
            lane,target = variant.flank_responses[rally]
            require(variant.command_for(lane)!=variant.command_for(rally),'counter raid must switch banks')
            signals = [i for i,name in sec('VariableNames').items() if name==f'Breach{rally},0']
            require(len(signals)==1,'missing breach signal')
            signal = signals[0]
            extra = (('56','0',signal),)
            setters = [k for k,rows in ac.items() for a in rows if a[:3]==extra[0]]
            raids = [k for k,rows in ev.items() if rows==[('36','0',signal)]]
            require(setters==[alarm] and len(raids)==1,'broken flank signal')
            check(raids[0],'4,HTNK',[f'0,{target}','0,1'],lane,False,priority=8)
        check(alarm,f'{count},{unit}',script,rally,False,direct=direct,
              extra=extra,priority=8)
    # A moving unit can leave a hole, and the shoulders of the roads are ice.
    # Try all eight directions with units removed and alarm tiles blocked.
    bypass = flood(reachable-alarms,m.wp[6],diagonal=True)
    require(all(m.wp[i] not in bypass for i in (14,15,16,17)),'uncovered perimeter route')
    return used


def verify_coordinated_orders(orders):
    """Check synchronization and avoid simultaneous orders for a single production queue."""
    require(len(orders)==13 and all(o.period>0 and o.first>960 for o in orders),
            'invalid coordinated schedule')
    ground = [o for o in orders if not o.needs_lab]
    for a,b in combinations(ground,2):
        if a.lane==b.lane and (a.force[0][1]=='E2')==(b.force[0][1]=='E2'):
            # Two arithmetic progressions can coincide even if their first requests differ.
            require((a.first-b.first)%gcd(a.period,b.period)!=0,'overlapping factory orders')
    for kind,units in [('HTNK',5),('V3',2)]:
        pair = [o for o in ground if o.force==((units,kind),) and o.target in (1,7)]
        require({o.lane for o in pair}=={0,3} and len({(o.first,o.period) for o in pair})==1,
                'unsynchronized coastal attack')
    require({(o.lane,o.target) for o in ground if o.limit==1 and o.first>2000}=={(0,3),(3,9)},
            'missing coordinated economy raids')


def verify_production(m, sec, triggers, ev, ac, reachable, occupied, guards, variant):
    production = variant.production
    support = verify_support(m,sec,triggers,ev,ac,reachable,occupied,variant)
    # Only the production loops start disabled. Their first orders enable them once.
    owners = {name:k for k,name in sec('Countries').items()}
    require(sec('Basic')['IgnoreGlobalAITriggers']==('yes' if variant.ignore_global_ai else 'no'),
            'unexpected global AI mode')
    for country in variant.enemy_countries:
        starts = [k for k,rows in ev.items() if rows==[('13','0','0')] and
                  [a[:3] for a in ac[k]]==[(op,'0',owners[country]) for op in ('3','13','74')]]
        require(len(starts)==1,'Soviet production not started')
        require(triggers[starts[0]].startswith(country+','),'wrong production owner')
    factory = {k for k,rows in ac.items() if any(a[0]=='4' for a in rows)} - support
    require(len(factory)==2*len(production.assaults)+len(guards),'wrong factory triggers')
    # Pair each recurring starter with the loop it enables through action 53.
    paired = {}
    for k in factory:
        refs = [a[2] for a in ac[k] if a[0]=='53']
        if refs:
            require(len(refs)==1 and refs[0] in factory,'broken recurring production order')
            paired[k] = refs[0]
    require(len(paired)==len(set(paired.values()))==len(production.assaults)
            and factory==set(paired)|set(paired.values())|guards,'broken recurring production order')
    watchers = [k for k,rows in ac.items() if any(a[:3]==('56','0','3') for a in rows)]
    require(len(watchers)==1 and triggers[watchers[0]].startswith('Alliance,')
            and ev[watchers[0]]==[('32','0','6')]
            and [a[:3] for a in ac[watchers[0]]]==[('56','0','3'),('17','0','16')],
            'missing Allied lab watch')
    teams = set()

    def orders(key, guard, owner, limit=1, recruitable=False, priority=5):
        require(key in sec('TeamTypes').values() and key not in teams,'factory team registration')
        teams.add(key)
        t = sec(key)
        require(t['House']==owner and t['Autocreate']=='yes' and t['Max']==str(limit) and
                t['Full']=='no' and t['Aggressive']=='yes' and t['Suicide']=='no' and
                t['Priority']==str(priority) and t['Reinforce']==('yes' if guard else 'no') and
                t['AreTeamMembersRecruitable']==('yes' if recruitable else 'no'),
                'factory recruitment settings')
        require(t['Script'] in sec('ScriptTypes').values() and t['TaskForce'] in sec('TaskForces').values(),
                'unregistered production script or force')
        force = [r.split(',') for i,r in sec(t['TaskForce']).items() if i.isdigit()]
        require(force and all(int(count)>0 for count,_ in force),'empty production order')
        units = {n for _,n in force}
        require('HTK' not in units or t['Full']=='no','HTK escorts require Full=no')
        script = [r for i,r in sec(t['Script']).items() if i.isdigit()]
        return tuple((int(count),name) for count,name in force),script

    # Multiple houses may receive simultaneous orders. Match each trigger
    # by its actual TeamType, so two requests in one factory don't get mixed up.
    require(len({o.name for o in production.assaults})==len(production.assaults),
            'duplicate assault names')
    if variant.variant=='fronts-coordinated':
        verify_coordinated_orders(production.assaults)
    else:
        require(len(production.assaults)==len({o.first for o in production.assaults})==11,
                'expected eleven distinct opening orders')
        require(sorted((o.target,o.first,o.limit) for o in production.assaults if o.target in (3,9))
                ==[(3,2770,1),(9,3140,1)],'missing late economy raids')
    for order in production.assaults:
        tests = [('13','0',str(order.first))]
        if order.needs_lab:
            tests.append(('36','0','3'))
        hits = [k for k in paired if ev[k]==tests and ac[k][0][2] in sec('TeamTypes').values()
                and sec(ac[k][0][2]).get('Name')==order.name]
        require(len(hits)==1,'wrong production timing or tech condition')
        start = hits[0]
        loop = paired[start]
        require(order.period>0 and ev[loop]==[('13','0',str(order.period))],'wrong production timing')
        require(len(ac[start])==2 and ac[start][0][:2]==('4','1') and
                ac[start][1][:3]==('53','2',loop) and ac[loop]==ac[start][:1],
                'broken recurring production order')
        lane = order.lane
        require(lane in (0,3,16) and order.needs_lab==(order.force[0][1]=='ZEP'),'unknown attack lane')
        owner = variant.command_for(lane)
        require(all(triggers[k].startswith(owner+',') for k in (start,loop)),'wrong assault owner')
        key = ac[start][0][2]
        force,script = orders(key,False,owner,order.limit,order.recruitable,order.priority)
        require(owner=='Russians' or not any(u in ('APOC','TTNK','ZEP') for _,u in force),
                'advanced unit assigned outside northern command')
        require(1<=order.limit<=2 and force==order.force and sum(n for n,_ in force)<=5,
                'wrong assault composition')
        target = order.target
        if any(u=='V3' for _,u in force):
            require(force==((2,'V3'),) and owner!='Russians' and order.limit==1 and
                    any(h==owner+' House' and n=='NARADR' for _,h,n,_,_ in m.objects),
                    'invalid siege production')
        allowed = {'V3':(7,9),'TTNK':(7,9),'APOC':(6,),'ZEP':(2,),'HTNK':(1,3,6,7,9)}
        require(target in allowed.get(force[0][1],(1,)),'invalid assault target')
        expected_script = ['0,1'] if target==1 else [f'0,{target}','0,1']
        require(ac[start][0][7]==sec(key)['Waypoint']==chr(65+lane)
                and script==expected_script,'bad production attack target')

    require('AITriggerTypes' not in m.sec and 'AITriggerTypesEnable' not in m.sec,
            'stale local AI rules')
    # Garrison relief now uses mission triggers with Action 4, the same path as armor orders.
    # A repeat tag keeps requesting the team; Max=1 refills it only after the squad dies.
    require(sorted(int(ev[k][0][2]) for k in guards)==[600,660,720,780],
            'wrong garrison relief timing')
    rallies = set()
    for key in guards:
        key_team = ac[key][0][2]
        owner = triggers[key].split(',')[0]
        force,script = orders(key_team,True,owner)
        units = {unit for _,unit in force}
        wp = ac[key][0][7]
        require((units=={'E2','FLAKT'}) or (units<={'HTNK','HTK'}),
                'wrong garrison force')
        require(len(script)==4 and script[0].startswith('3,') and script[1:]==['0,8','5,2','6,1'],
                'bad garrison patrol')
        rally = int(script[0].split(',')[1])
        require(rally in variant.rallies and chr(65+rally)==wp and variant.command_for(rally)==owner,
                'garrison rally waypoint mismatch')
        rallies.add(rally)
        x,y = m.wp[rally]
        require(set(box(x-1,y-1,3,3))<=reachable-occupied and ml.project(x,y,m.w)[1]<65,
                'blocked garrison rally')
    require(rallies=={14,15,16,17},'missing garrison rally')


def verify(path, *, defense=False, large=False, fronts=None):
    spec = select(defense=defense,large=large,fronts=fronts)
    return _verify(path, spec, spec.cls)


def _verify(path, spec, variant):
    """Read the export against the selected layout and the declared wave schedule."""
    defense,large = spec.defense,spec.large
    m = ml.Map(path)
    sec = lambda name:dict(ml.entries(m.sec[name]))
    size = (168,180,(6,10,156,160)) if large else (W,H,LOCAL)
    require((m.w,m.h,m.local,m.theater)==(*size,'SNOW'),'unexpected map properties')
    require(len(m.tiles)==(m.w*2-1)*m.h,'terrain count')
    for p,t in m.tiles.items():
        u,v = ml.project(*p,m.w)
        require(0<=u<=m.w-1 and 0<=v<m.h and m.kind(p)!='unknown',f'bad tile {t}')
    require(set(m.terrain).isdisjoint(m.overlay),'tree on ore')
    require(all(p in m.tiles and m.inside(p) for p in (*m.terrain,*m.overlay,*m.wp.values())),
            'object outside playable area')
    require(all((idx==30 or 102<=idx<=113) and 0<=f<=11 for idx,f in m.overlay.values()),'resource encoding')
    require(sec('Basic')['Player']=='Alliance House' and sec('Alliance House')['PlayerControl']=='yes'
            and sec('Alliance House')['Credits']==('80' if defense else '60'),'wrong player')
    require(sec('Alliance House').get('Allies')=='Alliance House','wrong player alliance')
    require(sec('NANRCT')['Capturable']=='no' and sec('NATECH')['Capturable']=='yes','objective rules')
    require(sec('Basic')['NextScenario']=='','unexpected campaign link')
    require(('CellTags' in m.sec)==large and 'Digest' not in m.sec,'unexpected map sections')
    enemies = {c+' House' for c in variant.enemy_countries}
    for house in sec('Houses').values():
        if house in enemies and large:
            continue  # Soviet base plan is checked in verify_industry.
        require(sec(house)['NodeCount']=='0','stale AI base plan')
    # Occupancy is conservative. A tree and the entire shore are barriers for this check.
    land = {p for p,t in m.tiles.items() if m.inside(p) and t['level']==0
            and m.kind(p) not in {'shore','water','cliff','unknown'}} - m.terrain.keys()
    occupied = set()
    buildings = []
    units = []
    for kind,house,name,p,f in m.objects:
        require(house in sec('Houses').values(),f'unknown house {house}')
        if kind=='Structures':
            cells = set(box(*p,*FOUNDATIONS[name]))
            buildings.append((name,cells,f[6]))
            land -= cells
        else:
            cells = {p}
            units.append((name,p))
        require(not cells & occupied, f'overlap at {name} {p}')
        require(not cells & m.terrain.keys() and not cells & m.overlay.keys(), f'blocked {name}')
        require(all(m.inside(c) and m.tiles[c]['level']==0 and m.kind(c) not in ('water','cliff','shore')
                    for c in cells),f'bad foundation {name}')
        occupied.update(cells)
    start = next(p for name,p in units if name=='ENGINEER')
    reachable = flood(land,start)
    for name,footprint,_ in buildings:
        require(any(n in reachable for p in footprint for n in around(p)),f'unreachable {name}')
    require(all(p in reachable for _,p in units),'isolated unit')
    require(all(p in reachable for p in m.overlay),'isolated ore')
    if defense:
        safe = verify_gate(m, land, buildings, enemies)
        if large:
            for country in variant.enemy_countries:
                verify_industry(m,sec,land,occupied,variant,country)
            from .grand_bay import GrandBay
            for left,right,top,bottom in GrandBay.expansion_plots:
                plot = {p for p in m.tiles if left<=ml.project(*p,m.w)[0]<=right
                        and top<=ml.project(*p,m.w)[1]<=bottom}
                require(plot<=safe and plot.isdisjoint(occupied) and plot.isdisjoint(m.overlay)
                        and all(m.kind(p) in ('snow','grass') for p in plot),
                        'rear expansion plot obstructed')
    # The two roads and central causeway are checked independently, no edge bypass.
    top,bottom = (66,102) if large else (33,52)
    lanes = [(28,57,52),(78,90,84),(102,144,139)] if large else [(11,24,18),(32,41,36),(51,65,57)]
    coords = {p:ml.project(*p,m.w) for p in (wide_track(land) if large else land)}
    if large:
        for origin,lo,hi in [(0,6,85),(3,79,161)]:
            side = {p for p,(u,v) in coords.items() if lo<=u<=hi and v<=114}
            route = flood(side,m.wp[origin])
            require(all(m.wp[i] in route for i in (origin+1,origin+2,11)),
                    f'convoy route too narrow from {origin}')
    for lo,hi,a in lanes:
        strip = {p for p,(u,v) in coords.items() if lo<=u<=hi and top<=v<=bottom}
        require(strip, f'missing crossing {a}')
        entry = min(strip,key=lambda p:abs(coords[p][0]-a)+abs(coords[p][1]-top-1))
        require(coords[entry][1]<top+3 and any(coords[p][1]>=bottom-2 for p in flood(strip,entry)),
                f'blocked crossing {a}')

    tags, triggers, events, actions = map(sec,['Tags','Triggers','Events','Actions'])
    require(triggers.keys()==events.keys()==actions.keys()=={v.split(',')[2] for v in tags.values()},
            'unmatched trigger sections')
    expected = 7 + len(variant.waves) + int(defense) + len(variant.counterattacks)
    if large:
        production = variant.production
        expected += (len(enemies) + 2*len(production.assaults) + len(production.guards)
                     + int(production.watch_lab) + sum(3*g[3] for g in production.depot_groups())
                     + len(variant.miners)*int(variant.scripted_miners)
                     + len(variant.oil_targets) + len(variant.alarm_lines)
                     + len(variant.mine_posts) + len(variant.flank_responses))
    require(len(tags)==len(triggers)==expected,'trigger count')
    ev = {k:groups(v,3) for k,v in events.items()}
    ac = {k:groups(v,8) for k,v in actions.items()}
    loops = ({a[2] for rows in ac.values() for a in rows if a[0]=='53'}
             if large else set())
    depot_masks = verify_economy(m,sec,triggers,tags,ev,ac,variant) if large else {}
    garrison = set()
    if large:
        require(len(loops)==len(variant.production.assaults),'broken recurring production order')
        for k,rows in ev.items():
            if (k not in loops and len(rows)==1 and rows[0][:2]==('13','0')
                    and len(ac[k])==1 and ac[k][0][:2]==('4','1')
                    and ac[k][0][2] in sec('TeamTypes').values()
                    and sec(ac[k][0][2]).get('Reinforce')=='yes'):
                garrison.add(k)
        require(len(garrison)==4,'garrison relief trigger count')
    repeating = loops|garrison
    for k,v in triggers.items():
        require(v.split(',')[0] in sec('Countries').values(),f'unknown trigger owner {k}')
        mask = depot_masks.get(k,('1','1','1'))
        require(v.split(',')[3:7]==[str(int(k in loops)),*mask],f'wrong initial trigger state {k}')
    for row in tags.values():
        mode,_,key = row.split(',')
        require(mode==('2' if key in repeating else '0'),'wrong trigger repeat mode')
    reactors = {}
    lab_tagged = False
    for name,cells,tag in buildings:
        if large and name in {g[1] for g in variant.production.depot_groups()}:
            continue  # All depot tags and owners checked by verify_economy.
        if tag=='None':
            require(name not in ('NANRCT','NATECH'), f'missing objective tag on {name}')
            continue
        k = tags[tag].split(',')[2]
        require(ev[k]==[('48','0','0')],f'unexpected destruction event {k}')
        if name=='NANRCT':
            require(ac[k][0][0]=='56','reactor flag')
            reactors[ac[k][0][2]] = k
        else:
            require(name=='NATECH' and ac[k][0][0]=='68','lab failure rule')
            lab_tagged = True
    goal = Counter(n for n,_,_ in buildings)
    flags = set(reactors)
    require(lab_tagged and goal['NATECH']==1 and goal['NANRCT']==3 and sorted(flags)==['0','1','2'],'objectives')
    extras = {str(i) for i in range(4,4+len(variant.flank_responses))} if large else set()
    require(flags | ({'3'} if large else set()) | extras==sec('VariableNames').keys(),'unknown variable')
    require(all(value.endswith(',0') for value in sec('VariableNames').values()),'nonzero initial goal')
    require(any(('11','0','1') in ev[k] and a[0][0]=='68' for k,a in ac.items()),'missing player loss')
    win, = [k for k,a in ac.items() if any(row[0]=='67' for row in a)]
    require(triggers[win].startswith('Alliance,'),'wrong winner')
    require(set(ev[win])=={('32','0','10'),*(('36','0',i) for i in flags)},'wrong victory conditions')
    for states in product([False,True],repeat=4):
        result = all(states[3] if test=='32' else states[int(arg)] for test,_,arg in ev[win])
        require(result==all(states),f'bad victory combination {states}')
    require(set(m.wp).issuperset({98,99}), 'camera waypoints')
    times = []
    paths = []
    launches = {0:set(), 3:set(), 16:set()}
    reserves = []
    counters = []
    for k,rows in ac.items():
        for op,kind,arg,_,_,_,_,wp in rows:
            if op=='17':
                require(int(arg) in m.wp,'reveal waypoint')
            if op!='80':
                continue
            if large and ev[k][0][0]=='1':
                # The directly spawned central interception is verified against CellTags.
                require(k in {tags[tag].split(',')[2] for tag in sec('CellTags').values()},
                        'unbound interception')
                continue
            require(arg in sec('TeamTypes').values() and ev[k][0][0]=='13','bad reinforcement')
            team = sec(arg)
            friendly = team['House']=='Alliance'
            if large and not friendly:
                require(wp in ('A','D','Q','R'),'unknown Soviet spawn')
            require(team['Waypoint']==wp and ((defense and friendly) or
                    (not friendly and team['House']==variant.command_for(ord(wp)-65)))
                    and triggers[k].split(',')[0]==team['House'],'wrong spawn')
            require(team['Script'] in sec('ScriptTypes').values() and
                    team['TaskForce'] in sec('TaskForces').values(),'missing wave data')
            force = [v.split(',') for i,v in sec(team['TaskForce']).items() if i.isdigit()]
            if any(unit=='HTK' for _,unit in force):
                require(team.get('Full')=='no', f'{arg}: HTK escorts require Full=no')
            script = sec(team['Script'])
            route = [ord(wp)-65]+[int(v.split(',')[1]) for v in script.values() if v.startswith('3,')]
            require(all(m.wp[i] in reachable for i in route),'wave cannot reach base')
            require(all(m.wp[i] not in occupied for i in route),'blocked waypoint')
            if friendly:
                require(route==[12,13] and sorted(force)==[['2','MTNK'],['2','SREF']]
                        and script['1']=='5,1' and '0,0' not in script.values(),'allied reserve')
                reserves.append(int(ev[k][0][2]))
                continue
            counter = large and route[0] in (16,17)
            if counter:
                require(route in ([16,11,6],[17,11,6]) and script.get('2')=='0,1',
                        'bad counterattack route')
                require(force and all(int(n)>0 and unit in {'HTNK','HTK','APOC'}
                                      for n,unit in force),'invalid counterattack force')
                counters.append((int(ev[k][0][2]),route[0],tuple((int(n),u) for n,u in force)))
                continue
            require(force and all(int(n)>0 and unit in {'E2','FLAKT','HTNK','HTK','V3','APOC'}
                                  for n,unit in force),'empty or invalid task force')
            routes = ([0,1,2,11,6],[3,4,5,11,6]) if defense else ([0,1,2,6],[3,4,5,6])
            attack = '0,1' if large else '0,0'
            require(route in routes and script.get(str(len(route)-1))==attack,'wrong route')
            if defense:
                require(all(unit!='V3' for _,unit in force),'siege launcher in defensive variant')
            launches[route[0]].add(k)
            times.append(int(ev[k][0][2]))
            paths.append(route)
    schedule = sorted((t,side) for t,side,_ in variant.waves)
    actual = sorted((t,path[0]) for t,path in zip(times,paths))
    require(actual==schedule and len(set(map(tuple,paths)))==2,'wave times or lanes')
    expected_counters = [(t,side,tuple(force)) for _,t,side,force in variant.counterattacks]
    require(sorted(counters)==sorted(expected_counters),'counterattack timing, lane or force')
    if defense:
        if large:
            require(not any(row[0]=='54' for rows in ac.values() for row in rows),
                    'reactors must not disable production or reinforcement')
            verify_production(m,sec,triggers,ev,ac,reachable,occupied,garrison,variant)
        require(variant.reserve and reserves==[variant.reserve[0]] and reserves[0]>max(times),
                'reserve timing')
        require(len(set(times))==len(times) and
                all(side==(0,3)[i%2] for i,(_,side) in enumerate(actual)), 'wave sides must alternate')
        for j,side in enumerate((0,3,16)):
            disabled = {row[2] for row in ac[reactors[str(j)]] if row[0]=='54'}
            require(disabled==(set() if large else launches[side]), 'wrong reinforcement cutoff')
    return m, paths, times


def checked_generate(path, variant):
    """Use the same export and read-back checks for trials and published previews."""
    spec = for_class(variant)
    mission = generate(path,variant)
    data,paths,times = _verify(path,spec,variant)
    require((data.tiles,data.overlay,data.terrain)==(mission.tiles,mission.ore,mission.trees),
            'map round-trip mismatch')
    return data,paths,times


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser()
    add_modes(parser)
    spec = select(**vars(parser.parse_args()))
    data,paths,times = _verify(spec.out/'all01t.map', spec, spec.cls)
    print('PASS',len(data.tiles),'tiles,',len(data.overlay),'resources,',len(data.terrain),
          'terrain objects,',len(data.objects),'objects,',len(paths),'scripted waves, 3 northern crossings, 16 goal states')
    if spec.defense:
        print('PASS single entrance, rear economy, allied counterattack')
        if not spec.large:
            print('PASS 2 reinforcement cutoffs')
    if spec.large:
        print('PASS two rear expansion plots, 5x5 clearance on 3 northern crossings and both approaches')
        if spec.cls.scripted_miners:
            print('PASS miner replacement, three oil targets, three perimeter alarms, no reactor cutoffs')
        else:
            print('PASS three independent bases, six neutral wells, native miner trial, three alarms, '
                  'no reactor cutoffs, global AI', 'off' if spec.cls.ignore_global_ai else 'on')
        print('PASS economic targets by difficulty: 20000/150%, 30000/200%, 50000/300% (static)')
        if spec.cls.mine_posts:
            print(f'PASS {len(spec.cls.mine_posts)} miner alarms, {len(spec.cls.flank_responses)} cross-front raids')
        print(f'PASS Soviet mining routes, factory exits, rebuild plan, {len(spec.cls.production.assaults)} recurring orders, '
              f'four garrison requests, {len(spec.cls.counterattacks)} timed counterattacks')

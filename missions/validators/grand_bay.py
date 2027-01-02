"""Static checks against the actual exported mission, independent of the generator's in-memory state."""
from collections import Counter
from itertools import product
from ra2map import maplib as ml
from missions.validators.common import (around, flood, inspect_layout, nearby, require, sections,
                                        verify_rebuild, wide_track)
from missions.validators.orders import verify_orders
from missions.settings import BLUE, RED
from ra2map.placement import FOUNDATIONS, PADS, factory_exit
from ra2map.terrain import box, xy


def verify_gate(m, land, objects, enemies):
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
    for name,_,cells,building,house in objects:
        if building and house=='Alliance House' and name in {'GACNST','GAREFN','GAWEAP','GAPILE','GAPOWR','GAAIRC'}:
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
        if n=='CMIN' and house=='Alliance House':
            require(p in safe,'miner outside gate')
        if n in ('ATESLA','GAPILL') and house=='Alliance House':
            require(abs(pos(p)[0])<=3 and 0<=pos(p)[1]<=5,'defense away from gate')
    return safe


def verify_industry(m, sec, land, variant, country):
    house = country+' House'
    red = [(k,n,p,f) for k,h,n,p,f in m.objects if h==house]
    houses = sec(house)
    require(houses['IQ']=='5' and houses['Credits']==str(variant.production.credits) and houses['Country']==country and
            houses['TechLevel']=='10' and houses['PlayerControl']=='no','inactive enemy economy')
    require(set(houses['Allies'].split(','))=={c+' House' for c in variant.enemy_countries},
            'incorrect enemy alliance')
    buildings = Counter(n for k,n,_,_ in red if k=='Structures')
    if country=='French':
        miner,refinery = 'CMIN','GAREFN'
        expected_miners = {xy(u,v,m.w) for u,v in variant.french_miners}
        require(all(buildings[n] for n in variant.french_rebuild),'missing French support base')
        verify_rebuild(m,sec,country,variant.french_rebuild,
                       selected=getattr(variant,'french_batteries',()))
    else:
        miner,refinery = 'HARV','NAREFN'
        expected_miners = {xy(u,v,m.w) for u,v in variant.miners if variant.owner_at(RED,u)==country}
        expected = Counter(n for n,u,_ in (*variant.defenses,*variant.outposts)
                           if variant.owner_at(RED,u)==country)
        minimum = {n:expected[n] for n in ('NAREFN','NAWEAP','NAHAND','NACNST','NARADR')}
        require(all(buildings[n]>=count for n,count in minimum.items()),'missing Soviet production buildings')
        verify_rebuild(m,sec,country,variant.rebuild_order,
                       selected=getattr(variant,'core_defenses',{}).get(country,()))
    miners = {p for k,n,p,_ in red if k=='Units' and n==miner}
    drills = {p for p,n in m.terrain.items() if n=='TIBTRE01'}
    require(miners==expected_miners and all(f[6]=='Harvest' for _,n,_,f in red if n==miner),
            'inactive French miner' if country=='French' else 'inactive Soviet miner')
    require(len(drills)>=6 and sec('Basic')['TiberiumGrowthEnabled']=='yes' and
            sec('SpecialFlags')['TiberiumGrows']=='yes','ore regeneration disabled')

    serviced = set()
    for _,n,p,_ in red:
        if n==refinery:
            # The refinery occupies 4x3. Its 4x4 placement pad reserves a
            # clear exit row, which still costs one step on the mining route.
            foundation = set(box(*p,*FOUNDATIONS[n]))
            apron = set(box(*p,*PADS[n]))-foundation
            area = nearby(foundation,land | apron,16)
            require(area & miners and len(area & m.overlay.keys())>=20,f'isolated refinery {p}')
            require(any(q in area for d in drills for q in around(d)),f'no ore drill near {p}')
            serviced.update(area & miners)
    require(serviced==miners and all(nearby([p],land,14) & m.overlay.keys() for p in miners),
            'no short mining route')


def check_capture(m,cls,bound,ev,ac,check):
    """The lab must survive. Destroying each original reactor records permanent progress."""
    buildings = [(h,n,p,f[6]) for k,h,n,p,f in m.objects if k=='Structures']
    require(Counter(n for _,n,_,_ in buildings if n in ('NANRCT','NATECH'))==
            Counter(NANRCT=3,NATECH=1),'objectives')
    depots = {g[1] for g in cls.production.depot_groups()}
    require(all(tag=='None' or n in depots|{'NANRCT','NATECH'} for _,n,_,tag in buildings),
            'unexpected building tag')
    for i,wp in enumerate((7,8,9,10)):
        name = 'NATECH' if wp==10 else 'NANRCT'
        owner = cls.owner_at(RED,cls.points[wp][0])+' House'
        tags = [tag for h,n,p,tag in buildings if n==name and h==owner
                and m.wp[wp] in box(*p,*FOUNDATIONS[n])]
        require(len(tags)==1 and tags[0] in bound,f'missing objective tag on {name}')
        ops = [(68,0,0,0,0,0,0,'A')] if wp==10 else [(56,0,i,0,0,0,0,'A')]
        check(bound[tags[0]],BLUE,[(48,0)],ops)
    winners = [k for k,actions in ac.items() if any(a[0]=='67' for a in actions)]
    require(len(winners)==1,'wrong winner')
    win = winners[0]
    events = [(36,i) for i in range(3)]+[(32,10)]
    check(win,BLUE,events,[(113,0,1,0,0,0,0,'A'),(21,6,'EVA_MissionAccomplished',0,0,0,0,'A'),
                           (67,0,0,0,0,0,0,'A')])
    for state in product((False,True),repeat=4):
        won = all(state[3] if test=='32' else state[int(arg)] for test,_,arg in ev[win])
        require(won==all(state),'bad victory combination')


def assembly_areas(m,cls,clear):
    """Allow all four assault groups to wait without closing the approaches."""
    siege = [o for o in cls.production.assaults if o.name in ('West siege','East siege')]
    require(len(siege)==2 and all(len(o.via)==1 and not o.gather_before_attack for o in siege)
            and cls.flank_assembly.keys()==cls.flank_responses.keys(),
            'each siege and counter raid needs one explicit assembly point')
    stops = [(o.lane,o.via[0]) for o in siege]
    stops.extend((cls.flank_responses[line][0],wp) for line,wp in cls.flank_assembly.items())
    occupied = set()
    for lane,wp in stops:
        x,y = m.wp[wp]
        u,v = ml.project(x,y,m.w)
        require(105<=v<120 and ((lane==0 and u<82) or (lane==3 and u>82)),
                'assembly on the wrong approach')
        pad = set(box(x-2,y-2,5,5))
        require(pad<=clear and pad.isdisjoint(occupied) and pad.isdisjoint(m.overlay),
                'blocked or shared assembly area')
        occupied.update(pad)
    return occupied


def verify_dispersal(m,cls,clear):
    """Even with no casualties, parked squads must leave the attack routes open."""
    stops = [wp for p in cls.perimeter_patrols.values() for wp in p.route]
    stops.extend(wp for route in cls.intercept_routes.values() for wp in route)
    stops.extend(post for post,_ in cls.intercept_staging.values())
    parked = set()
    for guard in cls.production.guards:
        if guard.factory=='NAYARD':
            require(guard.on_attack and not guard.attack_base_threats and guard.via,
                    'fleet patrol needs one local alarm and a return route')
            continue
        require(guard.once_at is not None or guard.on_loss is not None,
                'unbounded garrison in defense in depth')
        stops.extend((guard.destination,*guard.via))
        if not guard.via:
            x,y = m.wp[guard.destination]
            pad = set(box(x-1,y-1,3,3))
            require(not pad & parked and len((pad & clear)-m.overlay.keys())>=8,
                    'crowded garrison station')
            parked.update(pad)
    destinations = {m.wp[i] for i in stops}
    require(len(destinations)==len(stops) and destinations<=clear-m.overlay.keys(),
            'shared or obstructed guard destination')
    if cls.flank_assembly:
        parked.update(assembly_areas(m,cls,clear-parked))
    passage = flood(clear-parked,m.wp[6])
    exits = {factory_exit(*p) for _,_,n,p,_ in m.objects if n=='NAWEAP'}
    require(exits<=passage and destinations-parked<=passage and
            all(m.wp[i] in passage for i in cls.rallies),'guards block factory or patrol route')


def verify_support(m,sec,reachable,occupied,cls):
    require(sec('IQ').get('Harvester')=='1' and
            sec('General').get('HarvestersPerRefinery')==str(cls.production.miners_per_refinery),
            'missing native miner replacement')
    require(sec('ZEP').get('CanPassiveAquire')==sec('ZEP').get('OpportunityFire')=='yes',
            'inactive Kirov engagement')
    oil = {p for _,h,n,p,row in m.objects if n=='CAOILD' and h=='Neutral House' and row[6]=='None'}
    require(len(oil)==sum(n=='CAOILD' for _,_,n,_,_ in m.objects),
            'oil derricks must start neutral without transfer tags')
    if 'CAOILD' in m.sec:
        require(sec('CAOILD').get('Capturable','yes').lower() in ('yes','true','1'),
                'oil derricks must be capturable')
    require(all(m.wp[wp] in oil for wp in cls.oil_targets),'wrong oil derrick target')
    alarms = {ml.cell(cell) for cell in sec('CellTags')}
    require(alarms<=reachable-occupied,'invalid perimeter cell')
    bypass = flood(reachable-alarms,m.wp[6],diagonal=True)
    require(all(m.wp[i] not in bypass for i in cls.rallies),'uncovered perimeter route')
    require({g.rally for g in cls.production.guards if g.factory!='NAYARD'}==set(cls.rallies),
            'missing garrison rally')
    if cls.perimeter_patrols:
        verify_dispersal(m,cls,reachable-occupied)
    for rally in cls.rallies:
        x,y = m.wp[rally]
        require(set(box(x-1,y-1,3,3))<=reachable-occupied and ml.project(x,y,m.w)[1]<65,
                'blocked garrison rally')
    for order in cls.production.assaults:
        unit = order.force[0][1]
        require(order.lane in (0,3,16) and order.needs_lab==(unit=='ZEP'),'unknown attack lane')
        owner = cls.command_for(order.lane)
        require(owner==RED or not any(u in ('APOC','TTNK','ZEP') for _,u in order.force),
                'advanced unit assigned outside northern command')
        paired = getattr(cls,'paired_siege',False) and order.name in ('West siege','East siege')
        if paired or any(u=='V3' for _,u in order.force):
            expected = ((2,'V3'),(2,'HTNK')) if paired else ((2,'V3'),)
            require(order.force==expected and owner!=RED and order.limit==1,
                    'invalid coastal siege order')
            if paired:
                require(not order.only_target_house_enemy and order.period==720 and
                        (order.lane,order.target)==((0,7) if order.name=='West siege' else (3,6)),
                        'invalid joint siege route or target')
        require(1<=order.limit<=2 and sum(n for n,_ in order.force)<=5,'wrong assault composition')
        allowed = {'TTNK':(7,9),'V3':(7,9),'APOC':(6,),'ZEP':(2,),'HTNK':(1,3,6,7,9)}
        require(paired or order.target in allowed.get(unit,(1,)),'invalid assault target')
    if cls.scripted_miners:
        orders = cls.production.assaults
        require(len(orders)==len({o.first for o in orders})==11,'expected eleven distinct opening orders')
        require(sorted((o.target,o.first,o.limit) for o in orders if o.target in (3,9))
                ==[(3,2770,1),(9,3140,1)],'missing late economy raids')


def inspect_echo(m, variant):
    """Read the export against the selected layout and the declared wave schedule."""
    sec = sections(m)
    size = (168,180,(6,10,156,160))
    require((m.w,m.h,m.local,m.theater)==(*size,'SNOW'),'unexpected map properties')
    layout = inspect_layout(m,sec,variant)
    points = {**variant.points,**variant.rallies,**variant.oil_targets,**getattr(variant,'patrol_points',{})}
    points.update({wp:site for wp,(site,_) in variant.mine_posts.items()})
    require(m.wp=={wp:xy(*site,m.w) for wp,site in points.items()},'waypoint positions')
    require(sec('Alliance House').get('Allies')=='Alliance House','wrong player alliance')
    require(sec('NANRCT')['Capturable']=='no' and sec('NATECH')['Capturable']=='yes','objective rules')
    require('CellTags' in m.sec and 'Digest' not in m.sec,'unexpected map sections')
    enemies = {c+' House' for c in variant.enemy_countries}
    for house in sec('Houses').values():
        if house in enemies:
            continue  # Each enemy base plan is checked in verify_industry.
        require(sec(house)['NodeCount']=='0','stale AI base plan')
    land,occupied = layout.land,layout.occupied
    buildings,units = layout.buildings,layout.units
    start = next(p for name,p in units if name=='ENGINEER')
    reachable = flood(land,start)
    for name,footprint,_ in buildings:
        if name=='NAYARD':
            require(getattr(variant,'shipyards',None),'unexpected shipyard')
            continue
        require(any(n in reachable for p in footprint for n in around(p)),f'unreachable {name}')
    for name,p in units:
        if name=='AEGIS' or name in getattr(variant,'naval_guards',{}):
            require('French' in variant.enemy_countries and set(box(p[0]-1,p[1]-1,3,3))<=layout.sea,
                    f'naval guard outside open water: {name} {p}')
        else:
            require(p in reachable,'isolated unit')
    require(all(p in reachable for p in m.overlay),'isolated ore')
    safe = verify_gate(m, land, layout.objects, enemies)
    for country in variant.enemy_countries:
        verify_industry(m,sec,land,variant,country)
    for left,right,top,bottom in variant.expansion_plots:
        plot = {p for p in m.tiles if left<=ml.project(*p,m.w)[0]<=right
                and top<=ml.project(*p,m.w)[1]<=bottom}
        require(plot<=safe and plot.isdisjoint(occupied) and plot.isdisjoint(m.overlay)
                and all(m.kind(p) in ('snow','grass') for p in plot),
                'rear expansion plot obstructed')
    # The two roads and central causeway are checked independently, no edge bypass.
    top,bottom = (66,102)
    lanes = [(28,57,52),(78,90,84),(102,144,139)]
    coords = {p:ml.project(*p,m.w) for p in wide_track(land)}
    if getattr(variant,'reinforcements_at_start',()):
        # New sentries must leave space for both northern counterattacks even if
        # all starting vehicles and infantry hold their cells.
        clear = land-occupied
        if variant.flank_assembly:
            clear -= assembly_areas(m,variant,clear)
        for wp in getattr(variant,'watch_posts',()):
            # Keep all three stopping areas occupied at once, including the
            # 130-tick wait. Check the main column and the local side roads.
            x,y = m.wp[wp]
            pad = set(box(x-1,y-1,3,3))
            require(pad<=clear and pad.isdisjoint(m.overlay),'blocked western watch post')
            clear -= pad
        if getattr(variant,'watch_posts',()):
            local = flood(clear,m.wp[6])
            require(all(m.wp[i] in local for i in (*variant.intercept_routes[14],
                    *variant.perimeter_patrols[14].route,55,56,60,61)),
                    'parked western guards obstruct a patrol')
        centers = {p for p in clear if all(q in clear for q in box(p[0]-1,p[1]-1,3,3))}
        convoy = flood(centers,m.wp[11])
        if variant.flank_assembly:
            require(m.wp[6] in convoy,'waiting teams obstruct the gate')
        require(all(m.wp[i] in convoy for origin in (0,3)
                    for i in (origin,*variant.approaches[origin][:2],16,17)),
                'stationary guards obstruct a vehicle column')
    for origin,lo,hi in [(0,6,85),(3,79,161)]:
        side = {p for p,(u,v) in coords.items() if lo<=u<=hi and v<=114}
        route = flood(side,m.wp[origin])
        require(all(m.wp[i] in route for i in variant.approaches[origin][:3]),
                f'convoy route too narrow from {origin}')
    for lo,hi,a in lanes:
        strip = {p for p,(u,v) in coords.items() if lo<=u<=hi and top<=v<=bottom}
        require(strip, f'missing crossing {a}')
        entry = min(strip,key=lambda p:abs(coords[p][0]-a)+abs(coords[p][1]-top-1))
        require(coords[entry][1]<top+3 and any(coords[p][1]>=bottom-2 for p in flood(strip,entry)),
                f'blocked crossing {a}')

    production = variant.production
    expected = (7 + len(variant.waves) + int(variant.reserve is not None) + len(variant.counterattacks)
                + len(enemies) + len(production.assaults) + production.loop_count + len(production.guards)
                + sum(o.arrival_timeout is not None for o in production.assaults) + len(production.deadlines)
                + (production.air_clock.extra_count if production.air_pair else 0)
                + sum(g.first_at is not None for g in production.guards)
                + len(production.raid_windows) + len(production.handoffs)
                + int(production.watch_lab) + sum(3*g[3] for g in production.depot_groups())
                + (len(variant.miners) if variant.scripted_miners else len(variant.mine_posts))
                + len(variant.oil_targets) + len(variant.alarm_lines) + len(variant.flank_responses)
                + len(variant.perimeter_patrols))
    require(len(sec('Triggers'))==expected,'trigger count')
    verify_support(m,sec,reachable,occupied,variant)
    verify_orders(m,sec,reachable,layout.sea,variant,objective_check=check_capture)
    schedule = sorted(variant.waves)
    times = [t for t,_,_ in schedule]
    require(variant.reserve and variant.reserve[0]>max(times),'reserve timing')
    require(variant.reserve[1]==12 and sorted(variant.reserve[2])==[(2,'MTNK'),(2,'SREF')],
            'wrong Allied reserve')
    require(len(set(times))==len(times) and all(wp==(0,3)[i%2] for i,(_,wp,_) in enumerate(schedule)),
            'wave sides must alternate')
    require(all(unit in ('E2','FLAKT','HTNK','HTK','APOC') for _,_,force in schedule for _,unit in force),
            'invalid opening force')
    west,east = (83,84) if getattr(variant,'shipyards',None) else (2,5)
    require(variant.approaches=={0:(1,west,11,6),3:(4,east,11,6),12:(13,)}
            and variant.counter_routes=={16:(11,6),17:(11,6)},'wrong route')
    require(all(m.wp[wp] not in occupied for wp in (*variant.approaches,*variant.counter_routes,
                1,west,4,east,6,11,13)),'blocked waypoint')

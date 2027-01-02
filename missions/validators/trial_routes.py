"""Read back routes and factory exits using the trial layout and reserved posts."""
from math import dist
from ra2map.naval import SHIPS
from ra2map.terrain import box, xy
from ra2map.placement import factory_exit
from missions.attack_branches import verify_branches
from missions.checks import flood, nearby, require, wide_track
from missions.settings import RED
from missions.experiments.common import ORANGE, FACTORY, RHINO_LOOP_ORDER
from missions.experiments.assault import BRANCH_CASES, BRANCH_ROUNDS, V3_CASES
from missions.experiments.naval import (
    BLOCKADE, CONSTRUCTION_YARD, DESTROYER, ISLAND, LATE_PATROL, PATROL, PICKET, SHIP_ORDERS, SHIPYARD,
)
from missions.experiments.air import KIROV_CASES
from missions.experiments.bridge import FLANK_CASES, ORANGE_RAID, RELAY_DELAYS
from missions.experiments.joint import (
    PUSH, PRISM_RUNS, FLEET, SPREAD_CASES, SPREAD_FLEET, SCREEN, COVER_SCREEN, SHORE,
)


def check_assaults(trial):
    m, cls, sec = trial.m, trial.trial, trial.sec
    if cls.case=='mineshared':
        # The single preplaced sentry was checked above. Both orders use this same factory.
        require(cls.production.assaults==(RHINO_LOOP_ORDER,) and
                sum(n=='NAWEAP' and h in trial.setups for _,h,n,_,_ in m.objects)==1,
            'expected one factory shared by mine relief and the five-tank loop')
    if trial.sentry or trial.base_defense:
        label = 'bridge sentry' if trial.bridge_sentry else 'base defense' if trial.base_defense else 'shared mine factory'
        for key in sec('TeamTypes').values():
            team = sec(key)
            if team['House'] in cls.enemy_countries:
                require(team.get('Group')==sec(team['TaskForce']).get('Group')=='-1'
                        and team.get('Recruiter')=='no' and team.get('Prebuild')=='no',
                        f'wrong recruitment settings for {label}')
    else:
        require(all(n=='HARV' or (cls.case=='yardpatrol' and n=='SAPC')
                    for k,h,n,_,_ in m.objects if h in trial.setups and k!='Structures'),
                'only miners may be preplaced for the production trial')
    if any(unit=='V3' for order in cls.production.assaults for _,unit in order.force):
        require(not {'V3','V3Launcher','V3ROCKET'} & m.sec.keys(),
                'unexpected V3 rule override')
    if cls.case in V3_CASES:
        expected_teams = 2 if cls.case=='v3follow' else 1
        require(not cls.waves and len(sec('TeamTypes'))==expected_teams and
                sum(n=='NAWEAP' and h in trial.setups for _,h,n,_,_ in m.objects)==1,
                'wrong factory or team count in V3 trial')
    if cls.case in BRANCH_CASES:
        factories = sorted(h for _,h,n,_,_ in m.objects if n=='NAWEAP' and h in trial.setups)
        expected = BRANCH_CASES[cls.case]
        owners = (RED,ORANGE) if any(o.lane==23 for o in expected) else (RED,)
        require(cls.production.assaults==expected and not cls.waves
                and len(sec('TeamTypes'))==len(expected) and m.wp[1]==(42,65)
                and factories==sorted(country+' House' for country in owners),
                'wrong factories or orders for two independent rounds and a late control')
        verify_branches(m,BRANCH_ROUNDS)
        if cls.case in ('branch2hold','branch2escort'):
            require('GACNST' in m.sec and sec('GACNST')=={'Strength':'30000'} and
                    sum(h==cls.player+' House' and n=='GACNST' for _,h,n,_,_ in m.objects)==1,
                    'wrong Allied construction yard strength or unexpected override')
        else:
            require('GACNST' not in m.sec,'unexpected Allied construction yard override')
        require(not {'NACNST','GAYARD'} & m.sec.keys(),'unexpected yard override in branch trial')
    if cls.case in KIROV_CASES:
        require(sec('ZEP').get('CanPassiveAquire')==sec('ZEP').get('OpportunityFire')=='yes',
                'wrong Kirov attack settings')
    if cls.case in FLANK_CASES or any(unit!='ZEP' and unit not in SHIPS
                                     for order in cls.production.assaults if not order.load_at_rally
                                     for _,unit in order.force):
        require(m.wp[19] in flood(trial.moves,m.wp[1]),
                'blocked tank route to the south bank')


def check_shipyard(trial):
    m, cls, layout = trial.m, trial.trial, trial.layout
    orders = SHIP_ORDERS[cls.case]
    guards = (PATROL,LATE_PATROL) if cls.case=='yardpatrol' else ()
    require(not cls.waves and len(trial.sec('TeamTypes'))==len(orders)+len(guards)
            and cls.production.assaults==orders and cls.production.guards==guards,
            'unexpected naval orders')
    expected = []
    if cls.case in ('asw','isleraid','yardrebuild','yardcut'):
        name,u,v = DESTROYER
        expected.append((cls.player+' House',name,xy(u,v,m.w),'256','Guard','None'))
    if cls.case=='yardpatrol':
        tags = [f[7] for _,h,n,_,f in m.objects if n=='SAPC' and h==RED+' House' and f[-2:]==['0','0']]
        require(len(tags)==1 and tags[0]!='None','missing transport alarm')
        expected.append((RED+' House','SAPC',xy(*PICKET[1:],m.w),'256','Guard',tags[0]))
        expected.extend((cls.player+' House',n,xy(u,v,m.w),'256','Guard','None') for n,u,v in BLOCKADE)
    ships = [(h,n,p,f[2],f[6],f[7]) for _,h,n,p,f in m.objects if n in SHIPS]
    require(ships==expected,'wrong starting ships or destroyer guard')
    rules = {'HYD','SUB','SubTorpedo','NAYARD','GAYARD','NARADR','DEST','ASW','ASWLauncher',
             'DRED','DredLauncher','DMISL','SAPC'}
    if cls.case=='yardhold':
        require('GAYARD' in m.sec and trial.sec('GAYARD')=={'Strength':'6000'},
                'wrong Allied target shipyard strength or unexpected override')
        rules.remove('GAYARD')
    require(rules.isdisjoint(m.sec),'unexpected naval rule override')
    yards = [cells for n,_,cells,_,h in layout.objects if n=='NAYARD' and h==RED+' House']
    require(len(yards)==1 and m.wp[11] in yards[0],'expected one Soviet shipyard under the camera')
    rebuild_factory = cls.case in ('landresume','yardhold')
    factory_loss = rebuild_factory or cls.case in ('landcut','landonce','landcheck')
    if factory_loss or cls.case in ('yardrebuild','yardcut','yardclear'):
        site = FACTORY if factory_loss else SHIPYARD
        losses = {site:405}
        if not rebuild_factory and cls.case!='yardrebuild':
            losses[CONSTRUCTION_YARD] = 360
        require(cls.defense_loss_times==losses and cls.rebuild_order==(site[0],),
                'wrong naval trial loss schedule or rebuild plan')
        prerequisites = {'NACNST','NANRCT','NAREFN'}
        if rebuild_factory:
            prerequisites.add('NAHAND')
        require(prerequisites<={n for n,_,_,_,h in layout.objects if h==RED+' House'},
                'missing Soviet reconstruction prerequisite in naval trial')
    water = layout.sea - layout.occupied - m.terrain.keys()
    if cls.naval_island:
        require(all((m.tiles[p]['index'],m.tiles[p]['sub'])==tile for p,tile in ISLAND.items()),
                'missing or malformed navigation island')
        require(flood(layout.flat-layout.sea,(72,32),diagonal=True)==ISLAND.keys(),
                'navigation island connected to shore or port')
    else:
        require(ISLAND.keys()<=layout.sea,'unexpected island on direct launch route')
    lane = wide_track(water)
    require(m.wp[12] in lane and nearby(yards[0],water,3) & flood(lane,m.wp[12]),
            'blocked launch route to the river mouth')
    if cls.case=='yardpatrol':
        require(cls.defense_loss_times=={CONSTRUCTION_YARD:90,SHIPYARD:120}
                and cls.rebuild_order==('NAYARD',) and len(trial.setups)==1
                and sum(n=='NAWEAP' and h==RED+' House' for n,_,_,_,h in layout.objects)==2
                and not {'HTNK','NAWEAP'} & m.sec.keys(),'wrong patrol loss schedule or tank factories')
        require({m.wp[24],m.wp[25]}<=flood(lane,m.wp[12])
                and m.wp[24]==xy(49,11,m.w) and m.wp[25]==xy(51,34,m.w),
                'blocked or displaced patrol route')
        check_factory_exits(trial)
    for order in orders:
        if not order.load_at_rally:
            continue
        require(not {'HTNK','NAWEAP'} & m.sec.keys(),'unexpected pickup rule override')
        pickup = m.wp[order.lane]
        banks = trial.moves-cls.deck.keys()
        north = flood(banks,m.wp[1])
        require(pickup in wide_track(north-m.overlay.keys()),'blocked transport pickup')
        factory, = [p for n,p,_,_,h in layout.objects if n=='NAWEAP' and h==RED+' House']
        require(factory_exit(*factory) in north,'blocked Rhino route to pickup')
        shore = {p for p in layout.flat if m.kind(p)=='shore'}-m.terrain.keys()-cls.deck.keys()
        channel = flood(lane,m.wp[12])
        def beach_access(site,bank):
            return nearby({site},(bank|shore|water)-m.overlay.keys(),12) & channel
        require(beach_access(pickup,north),'blocked beach at transport pickup')
        if order.unload_at is not None:
            landing = m.wp[order.unload_at]
            south = flood(banks,m.wp[3])
            require(landing in wide_track(south-m.overlay.keys()),'blocked south bank landing')
            require(beach_access(landing,south),'blocked beach at transport landing')
    dread = next((o for o in orders if o.force==((1,'DRED'),)),None)
    if dread:
        require(trial.sec('NATECH')=={'Capturable':'yes','Unsellable':'yes'},
                'unexpected lab rule override')
        # DredLauncher has a nominal range of 8–25 cells. Check the actual port,
        # leaving target selection and firing distance to the engine.
        ports = [cells for n,_,cells,_,h in layout.objects if n=='GAYARD' and h==cls.player+' House']
        require(len(ports)==1 and m.wp[13] in ports[0],'missing bombardment reference port')
        center = tuple(sum(axis)/len(ports[0]) for axis in zip(*ports[0]))
        require(8 <= dist(m.wp[12],center) <= 25,
                'port outside nominal bombardment range')
        if len(dread.via)>1:
            firing_point = m.wp[dread.via[-1]]
            require(firing_point in flood(lane,m.wp[12]),'blocked coastal bombardment route')
            plants = set()
            for n,p,cells,_,h in layout.objects:
                if n=='GAPOWR' and h==cls.player+' House':
                    center = tuple(sum(axis)/len(cells) for axis in zip(*cells))
                    if 8 <= dist(firing_point,center) <= 25:
                        plants.add(p)
            require(len(plants)>=2,'fewer than two power plants in nominal range')
            if dread.attack_waypoints:
                targets = {m.wp.get(wp) for wp in dread.attack_waypoints}
                require(len(targets)==2 and targets<=plants,'expected two distinct coastal power plants')
            require('GAPOWR' not in m.sec,'unexpected power plant rule override')


def check_flank(trial):
    m, cls, sec, layout = trial.m, trial.trial, trial.sec, trial.layout
    relief = cls.case in ('flankrelief','flankrally')
    orders = () if cls.case=='flank' or relief else (RHINO_LOOP_ORDER,)
    if cls.case in RELAY_DELAYS:
        orders = (ORANGE_RAID,)
        require(cls.reserve==(RELAY_DELAYS[cls.case],20,((1,'MTNK'),)) and cls.flank_responses=={1:(23,9)}
                and not cls.flank_restricted(1),'wrong crossing or counter raid in handoff trial')
    require(not cls.waves and cls.production.assaults==orders and len(sec('TeamTypes'))==3+len(orders)+int(relief),
            'unexpected order in bridge response trial')
    north = flood(trial.moves-cls.deck.keys(),m.wp[1])
    if relief:
        require(cls.intercept_staging=={1:(24,130)} and cls.intercept_routes=={1:(25,26)}
                and cls.intercepts=={1:(((4,'HTNK'),),False)}
                and cls.flank_responses=={1:(23,9)} and not cls.flank_restricted(1)
                and cls.flank_force(1)==((2,'V3'),(2,'HTNK')) and cls.flank_clear_defenses=={1}
                and not {'V3','V3Launcher','V3ROCKET'} & m.sec.keys(),'wrong relief trial orders')
        patrol = cls.perimeter_patrols[1]
        require((patrol.delay,patrol.force,patrol.route)==(180,((3,'HTNK'),),(27,28,29))
                and len({m.wp[i] for i in range(24,30)} & north)==6,'blocked relief trial post')
        if cls.case=='flankrally':
            require(cls.flank_assembly=={1:30} and m.wp[30]==(50,67) and m.wp[30] in cls.deck
                    and cls.trial_end==900 and tuple(cls.reserve_orders())==((15,20,((1,'MTNK'),),(3,1,3,1,3)),)
                    and not {'HTNK','MTNK','GAPILL','ATESLA'} & m.sec.keys(),
                    'wrong bridge sentry or counter raid assembly trial')
    barracks, = [cells for n,_,cells,_,h in layout.objects if n=='NAHAND' and h==RED+' House']
    require(nearby(barracks,north,1) & north and m.wp[23] in north,
            'blocked bridge response route')
    if trial.bridge_sentry:
        # In bridgesentry the guard stopped on the first plank at (46,66).
        # Check each of the two remaining lanes independently.
        exits = {factory_exit(x,y) for name,(x,y),_,_,h in layout.objects if name=='NAWEAP' and h in trial.setups}
        for lane in (67,68):
            route = (trial.moves | {trial.station}) - {p for p in cls.deck if p[1]!=lane}
            require(exits | {m.wp[1],m.wp[23]} <= flood(route,m.wp[19]),
                    f'blocked bridge lane {lane} after interception')


def check_factory_exits(trial):
    m, cls, layout = trial.m, trial.trial, trial.layout
    clear = flood(trial.moves-cls.deck.keys(),m.wp[1])-m.overlay.keys()
    for order in cls.production.assaults:
        if not order.via:
            continue
        x,y = m.wp[order.lane]
        # Shift the second 5x5 area one cell away from the factory and ore.
        dx,dy = (-3,-1) if order.lane==23 else (-2,-2)
        require(set(box(x+dx,y+dy,5,5))<=clear,'tank team needs clear space at the north rally')
    # The former +4 sample is still inside a 5x3 war factory.
    for name,(x,y),_,_,house in layout.objects:
        if name=='NAWEAP' and house in trial.setups:
            require(factory_exit(x,y) in clear,f'blocked factory route to bridge at {(x,y)}')


def check_joint(trial):
    """Check the timed exercises independently of the common order parser."""
    m,cls,sec = trial.m,trial.trial,trial.sec
    check_factory_exits(trial)
    plants = [h for _,h,n,_,_ in m.objects if n=='NAWEAP']
    red,orange = RED+' House',ORANGE+' House'
    require(not cls.waves and sec('GACNST')=={'Strength':'30000'} and
            not {'HTNK','V3','V3ROCKET','TTNK','SREF','CARRIER','DEST','HYD','SUB','ASW','HORNET',
                 'GAPOWR','ATESLA','GAPILL'} & m.sec.keys(),'unexpected joint combat rule override')
    require(any(h=='Neutral House' and n=='CAOILD' and p==m.wp[2] for _,h,n,p,_ in m.objects),
            'missing neutral oil well')
    if cls.case=='jointpush':
        require(plants.count(red)==3 and plants.count(orange)==2 and len(plants)==5
                and cls.production.assaults==PUSH and not cls.production.air_pair
                and len(sec('TeamTypes'))==5 and cls.trial_end==2180,
                'wrong factories or orders for combined assault')
        require(sec('ZEP')=={'CanPassiveAquire':'yes','OpportunityFire':'yes'}
                and m.wp[24]==(50,67) and m.wp[24] in cls.deck
                and m.wp[24] in flood(trial.moves,m.wp[23]),'wrong bridge assembly or Kirov setup')
        return
    spread = cls.case in SPREAD_CASES
    fleet = SPREAD_FLEET if spread else FLEET
    require(sorted(plants)==sorted((red,orange)) and cls.trial_end==1100 and len(sec('TeamTypes'))==8+len(fleet)
            and not cls.production.assaults and cls.intercept_staging=={1:(24,130)}
            and cls.intercept_routes=={1:(25,26)} and cls.intercepts=={1:(((4,'HTNK'),),False)}
            and cls.flank_responses=={1:(23,9)} and not cls.flank_restricted(1)
            and cls.flank_force(1)==((2,'V3'),(2,'HTNK')) and cls.flank_clear_defenses==({1} if spread else set()),
            'wrong joint interception or power raid')
    patrol = cls.perimeter_patrols[1]
    north = flood(trial.moves-cls.deck.keys(),m.wp[1])
    require((patrol.delay,patrol.force,patrol.route)==(180,((3,'HTNK'),),(27,28,29))
            and len({m.wp[i] for i in range(24,30)} & north)==6,'wrong joint patrol')
    scout = (15,20,((1,'MTNK'),),(3,1,3,1,3))
    require(tuple(cls.reserve_orders())==(scout,*PRISM_RUNS,*fleet)
            and cls.reserve_task(20)==(None,None)
            and all(cls.reserve_task(wp)==((None,30) if force[0][1]=='CARRIER' else (1,None))
                    for _,wp,force,_ in (*PRISM_RUNS,*fleet)),
            'wrong Allied task or schedule')
    south = flood(trial.moves-cls.deck.keys(),m.wp[3])
    require(len({m.wp[wp] for _,wp,_,_ in PRISM_RUNS}&south)==4 and m.wp[18] in cls.deck,
            'blocked prism deployment')
    ships = [(h,n,p,f[2],f[6],f[-2:]) for _,h,n,p,f in m.objects if n in SHIPS]
    screen = COVER_SCREEN if cls.case=='jointcover' else SCREEN
    require(ships==[(red,n,xy(u,v,m.w),'256','Guard' if i else 'Area Guard',['0','0'])
                    for i,(n,u,v) in enumerate(screen)],'wrong naval screen')
    if cls.case=='jointcover':
        moved = ships[-1][2]
        require(all(dist(moved,m.wp[wp])>6 for _,wp,_,_ in fleet)
                and all(dist(moved,m.wp[wp])<=11 for _,wp,force,_ in fleet if force[0][1]=='CARRIER'),
                'Scorpion too close to a hull or too far from the carrier launch')
    require(m.wp[30]==xy(*SHORE[1:],m.w)
            and all(dist(m.wp[wp],m.wp[30])<=25 for _,wp,force,_ in fleet if force[0][1]=='CARRIER')
            and any(h==red and n==SHORE[0] and p==m.wp[30] for _,h,n,p,_ in m.objects),
            'wrong carrier shore target')
    water = trial.layout.sea-trial.layout.occupied
    entries = []
    for _,wp,_,_ in fleet:
        x,y = m.wp[wp]
        require(set(box(x-2,y-2,5,5))<=water
                and all(any(dist(m.wp[wp],p)<=radius for _,name,p,*_ in ships if name==kind)
                        for kind,radius in (('SUB',7),('DEST',8),('HYD',12))),
                'blocked or uncovered fleet entry')
        require(all(dist(m.wp[wp],p)>=3 for p in entries),'overlapping fleet entries')
        entries.append(m.wp[wp])
    require(set(entries)<=flood(wide_track(water),m.wp[11]),'separated fleet entries')

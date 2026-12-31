"""Map checks specific to the proving ground."""

from math import dist

from ra2map.maplib import cell
from ra2map.naval import SHIPS
from ra2map.terrain import box, uv, xy
from ra2map.placement import FOUNDATIONS
from missions.checks import flood, nearby, require, sections, wide_track
from missions.settings import GRAY, RED
from missions.experiments.common import (
    BRIDGE_SENTRY, ORANGE, REACTOR, FACTORY, BRIDGE_GUARD, RHINO_LOOP_ORDER, bridge_attack,
)
from missions.experiments.production import TANK_GROUPS
from missions.experiments.assault import V3_CASES
from missions.experiments.naval import CONSTRUCTION_YARD, DESTROYER, ISLAND, SHIP_ORDERS, SHIPYARD
from missions.experiments.air import KIROV_CASES
from missions.experiments.mines import MINE_RAIDS
from missions.experiments.bridge import FLANK_CASES, BRIDGE_FEINT_CASES, BRIDGE_FRONT_CASES
from missions.experiments.garrison import (
    BRIDGE_RELIEF_HEALTH, BRIDGE_FIRST_CASES, BRIDGE_SHARED_CASES, BRIDGE_RELIEF_CASES,
    BRIDGE_LOSS_CASES, BRIDGE_POST_CASES, BRIDGE_FIRST_ORDER, BRIDGE_SENTRY_CASES, NORMAL_GUARD_CASES,
)
from missions.experiments import GROUND_ATTACK_CASES


def validate_trial(m, cls, lab_site):
    # The pipeline resolves its variant through missions.trials at import time.
    from missions.pipeline import standard_checks
    if cls.case=='kirovlab':
        require(not any(n=='GATECH' for _,_,n,_,_ in m.objects),'preplaced Allied lab')
    layout = standard_checks(m,cls)
    _TrialChecks(m, cls, layout).verify(lab_site)


class _TrialChecks:
    """All checks for one map share the same layout, houses and traversable cells."""

    def __init__(self, m, cls, layout):
        self.m = m
        self.trial = cls
        self.layout = layout
        self.sec = sections(m)
        self.moves = layout.land - layout.occupied
        self.bridge_sentry = cls.case in BRIDGE_SENTRY_CASES
        self.bridge_post = cls.case in BRIDGE_POST_CASES
        self.loss = cls.case in BRIDGE_LOSS_CASES
        self.watch = cls.case=='bridgewatch'
        self.sentry = self.bridge_sentry or (cls.case in MINE_RAIDS and bool(cls.armor))
        self.station = xy(*BRIDGE_SENTRY[1:],m.w) if self.bridge_sentry or self.bridge_post else m.wp[4]
        # Check sites per owner. A correct total can conceal a swapped factory.
        objectives = tuple((n,*cls.points[wp]) for n,wp,_ in cls.goals.targets)
        self.setups = {RED+' House':((*cls.defenses,*objectives),cls.miners)}
        if cls.partner_sites:
            self.setups[ORANGE+' House'] = (cls.partner_sites,cls.partner_miners)

    def verify(self, lab_site):
        cls = self.trial
        self.check_ground()
        crossing = self.bridge_sentry or self.watch
        if cls.alarm_lines or crossing:
            south = self.check_deployment()
        self.check_allies(lab_site)
        self.check_equipment()
        self.check_miners()
        if cls.case in MINE_RAIDS or self.bridge_sentry:
            self.check_sentry()
        # A misplaced sentry can itself block the entrance. Report its position first.
        if crossing:
            self.check_crossing(south)
        if cls.case in MINE_RAIDS:
            self.check_mine_route()

        # Exclude guard posts before testing through traffic.
        self.reserve_posts()
        if self.bridge_post:
            self.check_bridge_post()
        if cls.production.miner_restock:
            require(all(self.sec(key).get('IsBaseDefense','no')=='no' for key in self.sec('TeamTypes').values()),
                    'unexpected base defense team in miner comparison')
        if cls.production.assaults or cls.case in FLANK_CASES or self.bridge_post:
            self.check_assaults()
        if cls.case in SHIP_ORDERS:
            self.check_shipyard()
        if cls.case in FLANK_CASES:
            self.check_flank()
        if cls.case in TANK_GROUPS or cls.case in GROUND_ATTACK_CASES + FLANK_CASES or self.bridge_post:
            self.check_factory_exits()

    def check_ground(self):
        m, cls, sec, layout = self.m, self.trial, self.sec, self.layout
        require(sec('General').get('CampaignMoneyDeltaEasy')==sec('General').get('CampaignMoneyDeltaHard')=='0',
                'difficulty changes trial funds')
        require(sec('General').get('UseMinDefenseRule')==('no' if cls.skip_min_defense else None)
                and 'MinimumAIDefensiveTeams' not in sec('General'),
                'wrong minimum defense rule for this exercise')
        require(sec('SpecialFlags').get('DestroyableBridges')=='no','bridge must survive the exercise')
        banks = {p for p in layout.flat if m.kind(p)=='shore'}
        require(m.wp[1] not in flood((layout.land|banks)-cls.deck.keys(),m.wp[3],diagonal=True),
                'land route bypasses the bridge')
        require(m.wp[1] in flood(layout.land-layout.occupied,m.wp[20]),'bridge approach is blocked')
        water = flood({p for p in layout.flat if m.kind(p)=='water'},m.wp[12])
        require(any(uv(p,m.w)[0]<6 for p in water),'missing river or blocked river mouth')

    def check_deployment(self):
        m, cls, layout = self.m, self.trial, self.layout
        south = flood(layout.land-layout.occupied-cls.deck.keys(),m.wp[3])
        require(m.wp[20] in south and all(m.wp[start] in south for _,start,_ in cls.waves),
                'blocked south bank deployment')
        if cls.alarm_lines:
            require({cell(k) for k in self.sec('CellTags')}<=cls.deck.keys(),'alarm outside bridge')
            if cls.waves:
                x,y = m.wp[22]
                require(set(box(x-2,y-2,5,5))<=south-m.overlay.keys(),'blocked second tank deployment')
        return south

    def check_allies(self, lab_site):
        m, cls, sec, layout = self.m, self.trial, self.sec, self.layout
        allies = {(n,p) for k,h,n,p,_ in m.objects if k=='Structures' and h==cls.player+' House'}
        require(all((n,xy(u,v,m.w)) in allies for n,u,v in BRIDGE_GUARD) and
                sum(n=='GAPOWR' for n,p in allies)==4,'missing bridge defense or power')
        if cls.case=='kirovlab':
            buildings = {n for n,_ in allies}
            require({'GACNST','GAPILE','GAREFN','GAWEAP','GAAIRC'}<=buildings and
                    sec(cls.player+' House')['TechLevel']=='10',
                    'wrong starting tech for Allied lab trial')
            x,y = xy(*lab_site,m.w)
            site = set(box(x-1,y-1,3,3))
            require(site<=layout.land-layout.occupied-m.overlay.keys() and
                    all(m.kind(p) in cls.foundation_surfaces for p in site),'blocked Allied lab site')
        for name,label in (('MTNK','tank'),('FV','air')):
            expected = {(xy(u,v,m.w),'256','Guard') for n,u,v in (*cls.vehicles,*cls.bridge_guards)
                        if n==name}
            guards = {(p,f[2],f[6]) for k,h,n,p,f in m.objects
                      if k=='Units' and h==cls.player+' House' and n==name}
            require(guards==expected,f'wrong Allied {label} defense')
        x,y = m.wp[19]
        require(set(box(x,y-1,5,3))<=layout.land-layout.occupied,'blocked south bridge exit')
        oil_points = (2,) if cls.case in KIROV_CASES + GROUND_ATTACK_CASES + FLANK_CASES else cls.oil_targets
        if oil_points:
            wells = {p for _,h,n,p,_ in m.objects if n=='CAOILD' and h==GRAY+' House'}
            require(all(m.wp[wp] in wells for wp in oil_points),'oil well must start neutral')

    def check_equipment(self):
        m, cls, sec, layout = self.m, self.trial, self.sec, self.layout
        if cls.case in ('power','powercombo'):
            require(any(n=='NATECH' and h==RED+' House' for _,h,n,_,_ in m.objects),
                    'power trial needs a Soviet lab')
            require(all('Power' not in sec(n) and 'Prerequisite' not in sec(n)
                        for n,_,_ in self.setups[RED+' House'][0] if n in m.sec),
                    'unexpected power trial rule override')
            if cls.case=='power':
                require(not cls.waves and not sec('TeamTypes'),'unexpected combat orders')
            else:
                require(cls.defense_loss_times=={REACTOR:180,FACTORY:180} and
                        cls.rebuild_order==('NANRCT','NAWEAP'),'expected simultaneous loss and power first')
                require(not cls.waves and len(sec('TeamTypes'))==1 and
                        cls.production.assaults==(bridge_attack(60,180),),'expected one recurring Rhino order')
        if cls.partner_sites:
            for country,color in ((RED,'DarkRed'),(ORANGE,'Orange')):
                house = sec(country+' House')
                require(house['Country']==country and house['Color']==color and
                        set(house['Allies'].split(','))==set(self.setups),'wrong trial alliance or color')
            require(sec(cls.player+' House')['Allies']==cls.player+' House','wrong player alliance')
        for house,(sites,starts) in self.setups.items():
            expected = set()
            for name,u,v in sites:
                x,y = xy(u,v,m.w)
                w,h = FOUNDATIONS[name]
                expected.add((name,(x-(w-1)//2,y-(h-1)//2)))
            actual = {(n,p) for k,h,n,p,_ in m.objects if k=='Structures' and h==house}
            require(actual==expected,'wrong AI equipment for this exercise')
            if starts:
                # The bridge is also an overlay, but never counts as nearby ore.
                # Treat the sentry as a fixed obstruction when checking the mining route.
                post = {self.station} if self.sentry else set()
                north = flood(layout.land-cls.deck.keys()-post,m.wp[1])
                refinery, = [cells for n,_,cells,_,h in layout.objects if n=='NAREFN' and h==house]
                area = nearby(refinery,north,16)
                require(len(area & m.overlay.keys())>=20 and all(xy(*p,m.w) in area for p in starts),
                        'no short mining route on the north bank')

    def check_miners(self):
        m, cls, sec = self.m, self.trial, self.sec
        miners = {(p,h,f[6]) for _,h,n,p,f in m.objects if n=='HARV'}
        require(miners=={(xy(*p,m.w),h,'Harvest') for h,(_,starts) in self.setups.items() for p in starts},
                'wrong starting miners')
        if cls.scripted_miners:
            require(sec('IQ').get('Harvester')==str(cls.production.iq+1)
                    and 'HarvestersPerRefinery' not in sec('General'),
                    'scripted miner requests must be isolated from native replacement')
        if cls.case=='manual' or cls.scripted_miners:
            require('AITriggerTypes' not in m.sec and 'AITriggerTypesEnable' not in m.sec,
                    'unexpected miner stock rule')
            if not cls.scripted_miners:
                require(all(f[7]=='None' for _,_,n,_,f in m.objects if n=='HARV'),
                        'unexpected manual miner tag')

    def check_sentry(self):
        m, cls, sec = self.m, self.trial, self.sec
        defenders = [f for k,h,n,_,f in m.objects
                     if k!='Structures' and n!='HARV' and (h in self.setups or n=='HTNK')]
        if self.sentry:
            x,y = self.station
            flags = ['0','0'] if self.bridge_sentry or cls.case in ('minezero','mineshared') else ['1','0']
            task = 'Guard' if cls.case in NORMAL_GUARD_CASES else 'Area Guard'
            # verify_factories checks the exact vehicle bound to the loss trigger.
            tag = defenders[0][7] if self.loss and defenders else 'None'
            health = BRIDGE_RELIEF_HEALTH if cls.case in BRIDGE_RELIEF_CASES else 256
            require(defenders==[[RED+' House','HTNK',str(health),str(x),str(y),'144',task,
                                 tag,'0','-1','0','-1',*flags]],
                    f'expected one {task.lower()} at {self.station} with recruitment '+','.join(flags))
        else:
            require(not defenders,'mine relief must come from the factory')
        if cls.mine_posts:
            require(len(sec('TeamTypes'))==2+len(cls.production.assaults) and 'CellTags' not in m.sec,
                    'expected the raider, mine relief and configured assaults only')
        else:
            require(all(f[7]=='None' for _,_,n,_,f in m.objects if n=='HARV'),
                    'unexpected miner tag in sentry trial')
            if cls.case not in FLANK_CASES and not self.loss:
                teams = list(sec('TeamTypes').values())
                require(len(teams)==(2 if cls.case=='bridgepair' else 1)
                        and all(sec(t)['House']==cls.player for t in teams) and 'CellTags' not in m.sec,
                        'only the Allied raiders may have teams in the sentry trial')

    def check_crossing(self, south):
        m, cls = self.m, self.trial
        # Leave a clear apron from the north turn to the full width of the bridge.
        x,y = m.wp[18]
        require(set(box(x-3,y-1,3,3))<=flood(self.moves-cls.deck.keys(),m.wp[1])-m.overlay.keys(),
                'blocked north bridge entrance')
        if cls.case in BRIDGE_FEINT_CASES or cls.case=='bridgepair' or self.loss:
            require(m.wp[24] in cls.deck and m.wp[24] in flood(south | (self.moves & cls.deck.keys()),m.wp[3]),
                    'unreachable turn on the bridge')
        if cls.case in BRIDGE_FEINT_CASES:
            require(cls.approaches[20]==(3,24,3),'expected one retreat from the bridge')
        if cls.case in BRIDGE_FRONT_CASES or self.watch:
            require(24 not in m.wp and cls.approaches[20]==(3,1,3,1,3),
                    'expected two runs to the north bank')
        if self.watch:
            require(tuple(cls.reserve_orders())==((225,20,((1,'MTNK'),),(3,1,3,1,3)),)
                    and cls.reserve_target is None,'expected one delayed Allied crossing')
        if cls.case=='bridgepair' or self.loss:
            tank = ((1,'MTNK'),)
            runs = ((15,20,tank,(3,1,3,1,3)),(120,20,tank,(3,24,3)))
            if self.loss:
                runs += ((225,20,tank,(3,1,3,1,3)),)
            require(tuple(cls.reserve_orders())==runs and cls.reserve_target is None,
                    'expected a straight run followed by a timed feint and configured follow-up')

    def check_mine_route(self):
        m, cls, layout = self.m, self.trial, self.layout
        north = flood(self.moves-cls.deck.keys(),m.wp[1])
        clear = north-m.overlay.keys()
        for wp,radius in ((cls.reserve[1],2),(4,1)):
            x,y = m.wp[wp]
            site = set(box(x-radius,y-radius,2*radius+1,2*radius+1))
            if self.sentry and wp==4:
                site.remove(m.wp[4])
            require(site<=clear,f'blocked mine defense waypoint {wp}')
        for name,(x,y),_,_,house in layout.objects:
            if name=='NAWEAP' and house in self.setups:
                require((x+4,y+1) in clear,'blocked factory route to mine')

    def reserve_posts(self):
        m, cls = self.m, self.trial
        # Reserve space for a full post before checking through traffic.
        for guard in cls.production.guards:
            x,y = m.wp[guard.rally]
            post = set(box(x-1,y-1,3,3))
            # The original guard vacates exactly one cell before its replacement is requested.
            vacant = self.moves | {self.station} if self.loss else self.moves
            require(post<=flood(vacant-cls.deck.keys(),m.wp[1])-m.overlay.keys(),
                    'garrison needs clear ground on the north bank')
            self.moves -= post

    def check_bridge_post(self):
        m, cls, sec = self.m, self.trial, self.sec
        expected = BRIDGE_POST_CASES[cls.case]
        teams = list(sec('TeamTypes').values())
        raiders = 3 if self.loss else int(self.watch)
        order = BRIDGE_FIRST_ORDER if cls.case in BRIDGE_FIRST_CASES else RHINO_LOOP_ORDER
        attacks = (order,) if cls.case in BRIDGE_SHARED_CASES else ()
        require(cls.production.guards==(expected,) and m.wp[25]==self.station and cls.production.assaults==attacks
                and len(teams)==1+raiders+len(attacks) and 'CellTags' not in m.sec,
                'wrong north bridge post or attack orders')
        if attacks:
            require(sum(h==RED+' House' and n=='NAWEAP' for _,h,n,_,_ in m.objects)==1,
                    'bridge relief and assaults must share one red factory')
        if self.watch:
            require(all(f[7]=='None' for _,_,n,_,f in m.objects if n=='HARV'),
                    'unexpected miner tag in bridge watch')
        key, = [t for t in teams if sec(t)['House']==RED and sec(t)['Reinforce']=='yes']
        team = sec(key)
        require(team['House']==RED and team.get('Recruiter')=='no' and team.get('Prebuild')=='no'
                and team.get('Group')==sec(team['TaskForce']).get('Group')=='-1',
                'wrong bridge post recruitment')
        require(m.wp[19] in flood(self.moves,m.wp[1]),'bridge post blocks the crossing')

    def check_assaults(self):
        m, cls, sec = self.m, self.trial, self.sec
        if cls.case=='mineshared':
            # The single preplaced sentry was checked above. Both orders use this same factory.
            require(cls.production.assaults==(RHINO_LOOP_ORDER,) and
                    sum(n=='NAWEAP' and h in self.setups for _,h,n,_,_ in m.objects)==1,
                'expected one factory shared by mine relief and the five-tank loop')
        if self.sentry:
            trial = 'bridge sentry' if self.bridge_sentry else 'shared mine factory'
            for key in sec('TeamTypes').values():
                team = sec(key)
                if team['House'] in cls.enemy_countries:
                    require(team.get('Group')==sec(team['TaskForce']).get('Group')=='-1'
                            and team.get('Recruiter')=='no' and team.get('Prebuild')=='no',
                            f'wrong recruitment settings for {trial}')
        else:
            require(all(n=='HARV' for k,h,n,_,_ in m.objects if h in self.setups and k!='Structures'),
                    'only miners may be preplaced for the production trial')
        if any(unit=='V3' for order in cls.production.assaults for _,unit in order.force):
            require(not {'V3','V3Launcher','V3ROCKET'} & m.sec.keys(),
                    'unexpected V3 rule override')
        if cls.case in V3_CASES:
            expected_teams = 2 if cls.case=='v3follow' else 1
            require(not cls.waves and len(sec('TeamTypes'))==expected_teams and
                    sum(n=='NAWEAP' and h in self.setups for _,h,n,_,_ in m.objects)==1,
                    'wrong factory or team count in V3 trial')
        if cls.case in KIROV_CASES:
            require(sec('ZEP').get('CanPassiveAquire')==sec('ZEP').get('OpportunityFire')=='yes',
                    'wrong Kirov attack settings')
        if cls.case in FLANK_CASES or any(unit!='ZEP' and unit not in SHIPS
                                         for order in cls.production.assaults if not order.load_at_rally
                                         for _,unit in order.force):
            require(m.wp[19] in flood(self.moves,m.wp[1]),
                    'blocked tank route to the south bank')

    def check_shipyard(self):
        m, cls, layout = self.m, self.trial, self.layout
        orders = SHIP_ORDERS[cls.case]
        require(not cls.waves and len(self.sec('TeamTypes'))==len(orders) and cls.production.assaults==orders,
                'unexpected naval orders')
        expected = []
        if cls.case in ('asw','isleraid','yardrebuild','yardcut'):
            name,u,v = DESTROYER
            expected.append((cls.player+' House',name,xy(u,v,m.w),'256','Guard','None'))
        ships = [(h,n,p,f[2],f[6],f[7]) for _,h,n,p,f in m.objects if n in SHIPS]
        require(ships==expected,'wrong starting ships or destroyer guard')
        rules = {'HYD','SUB','SubTorpedo','NAYARD','GAYARD','NARADR','DEST','ASW','ASWLauncher',
                 'DRED','DredLauncher','DMISL','SAPC'}
        if cls.case=='yardhold':
            require('GAYARD' in m.sec and self.sec('GAYARD')=={'Strength':'6000'},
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
        for order in orders:
            if not order.load_at_rally:
                continue
            require(not {'HTNK','NAWEAP'} & m.sec.keys(),'unexpected pickup rule override')
            pickup = m.wp[order.lane]
            banks = self.moves-cls.deck.keys()
            north = flood(banks,m.wp[1])
            require(pickup in wide_track(north-m.overlay.keys()),'blocked transport pickup')
            factory, = [p for n,p,_,_,h in layout.objects if n=='NAWEAP' and h==RED+' House']
            require((factory[0]+4,factory[1]+1) in north,'blocked Rhino route to pickup')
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
            require(self.sec('NATECH')=={'Capturable':'yes','Unsellable':'yes'},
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

    def check_flank(self):
        m, cls, sec, layout = self.m, self.trial, self.sec, self.layout
        orders = () if cls.case=='flank' else (RHINO_LOOP_ORDER,)
        require(not cls.waves and cls.production.assaults==orders and len(sec('TeamTypes'))==3+len(orders),
                'unexpected order in bridge response trial')
        north = flood(self.moves-cls.deck.keys(),m.wp[1])
        barracks, = [cells for n,_,cells,_,h in layout.objects if n=='NAHAND' and h==RED+' House']
        require(nearby(barracks,north,1) & north and m.wp[23] in north,
                'blocked bridge response route')
        if self.bridge_sentry:
            # In bridgesentry the guard stopped on the first plank at (46,66).
            # Check each of the two remaining lanes independently.
            exits = {(x+4,y+1) for name,(x,y),_,_,h in layout.objects if name=='NAWEAP' and h in self.setups}
            for lane in (67,68):
                route = (self.moves | {self.station}) - {p for p in cls.deck if p[1]!=lane}
                require(exits | {m.wp[1],m.wp[23]} <= flood(route,m.wp[19]),
                        f'blocked bridge lane {lane} after interception')

    def check_factory_exits(self):
        m, cls, layout = self.m, self.trial, self.layout
        clear = flood(self.moves-cls.deck.keys(),m.wp[1])-m.overlay.keys()
        for order in cls.production.assaults:
            if not order.via:
                continue
            x,y = m.wp[order.lane]
            # Shift the second 5x5 area one cell away from the factory and ore.
            dx,dy = (-3,-1) if order.lane==23 else (-2,-2)
            require(set(box(x+dx,y+dy,5,5))<=clear,'tank team needs clear space at the north rally')
        # In heavy6 every tank left the 4x4 footprint past (x+4, y+1).
        for name,(x,y),_,_,house in layout.objects:
            if name=='NAWEAP' and house in self.setups:
                require((x+4,y+1) in clear,f'blocked factory route to bridge at {(x,y)}')

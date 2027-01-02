"""Allied mission lifecycle. Subclasses supply layout data and choose gameplay features."""
import random

from ra2map import maplib as ml
from ra2map.terrain import SnowTerrain, new_terrain, xy
from ra2map.placement import Placement
from ra2map.triggers import TriggerIds, TriggerWriter, act
from missions.settings import BLUE, GRAY, RED, TEMPLATE, kv, lines
from missions.mechanics.reinforcement import reinforcement
from missions.mechanics.economy import rebuild_nodes


class Campaign(SnowTerrain, Placement, TriggerWriter):
    """A new level needs no map, waypoints or objectives from another campaign mission."""
    title = '作战简报'
    labels = {}
    validator = charts = None
    island_points = ()
    variant = 'default'
    player = BLUE
    credits = 80
    economy_targets = (20000,30000,50000)
    seed = 0
    scattered = 0
    header = '; Allied campaign mission\n\n'
    goals = production = reserve = None
    extra_reserves = ()  # (timer, start, force, route) for independent Allied teams.
    reserve_target = None  # Optional attack target after each Allied reserve's route.
    reserve_strike = None  # Strike this waypoint, then move back to the deployment point.
    reserve_tasks = {}  # Start waypoint -> (target category, fixed strike waypoint).
    reveal = (98,)
    progress = ()
    waves = counterattacks = ()
    approaches = {}
    counter_routes = {}
    base = defenses = neutral = outposts = ()
    vehicles = infantry = armor = patrols = dogs = ()
    armor_recruitment = {}  # Optional (name, u, v) -> recruitment flags for that vehicle only.
    sentry_recruitment = (1,0)  # Initial E2/FLAKT patrols, independent of factory teams.
    armor_health = {}  # (name, u, v) -> initial health in 256ths of full strength.
    armor_on_guard = ()  # Armor sites (name, u, v) assigned Guard instead of Area Guard.
    deck = {}
    miners = drills = alarm_lines = naval_alarms = ()
    mine_posts = {}
    oil_targets = {}
    oil_first = 240
    flank_responses = {}
    flank_forces = {}  # Optional composition per breached line, shared by the first raid and its follow-ups.
    flank_clear_defenses = frozenset()  # Attack defenses before the main raid target.
    flank_assembly = {}  # Breached line -> movement waypoint for the first raid and its repeats.
    flank_only_target_house_enemy = True
    flank_target_overrides = {}  # Per breached rally, independent of the local intercept.
    intercepts = {}
    intercept_routes = {}  # A single factory team can cover two local positions after a breach.
    intercept_staging = {}  # Optional first guard post and hold time, outside the route loop.
    perimeter_patrols = {}  # First entry enables one local team with a looping route.
    intercept_only_target_house_enemy = True
    miner_rally = None
    oil_rallies = {}
    foundation_surfaces = ('snow','concrete','grass')
    auto_harvest = True
    scripted_miners = False
    miner_script = ('11,10',)
    first_miner_order_delay = None
    miner_loss_time = None
    defense_loss_times = {}  # (building, u, v) -> event 13 delay, original building only
    air_alert = depot_limit = None
    alarm_origins = {}
    alarm_sound = None
    enemy_countries = (RED,)
    ignore_global_ai = True
    reactor_rules = 'Capturable=no\nUnsellable=yes'

    @classmethod
    def command_for(cls, waypoint):
        return RED

    @classmethod
    def owner_at(cls, side, u):
        return side

    @classmethod
    def flank_restricted(cls, rally):
        return cls.flank_target_overrides.get(rally, cls.flank_only_target_house_enemy)

    @classmethod
    def flank_force(cls, rally):
        return cls.flank_forces.get(rally, ((4,'HTNK'),))

    @classmethod
    def reserve_task(cls, start):
        return cls.reserve_tasks.get(start,(cls.reserve_target,cls.reserve_strike))

    def __init__(self):
        self.points = dict(self.points)
        if any(line not in self.flank_responses or not force for line,force in self.flank_forces.items()):
            raise ValueError('a counter raid needs a defined response and a force')
        if any(line not in self.flank_responses or type(wp) is not int or wp not in self.points
               or wp==self.flank_responses[line][0] for line,wp in self.flank_assembly.items()):
            raise ValueError('counter raid assembly needs a response and a separate waypoint')
        if any(line not in self.flank_responses or self.flank_responses[line][1] in (1,7)
               for line in self.flank_clear_defenses):
            raise ValueError('a defense-first counter raid needs a distinct follow-up target')
        outer = {line for line,*bounds in self.alarm_lines if len(bounds)==3}
        if any(line not in outer or self.intercepts[line][1] or len(route)!=2 or route[0]==route[1]
               for line,route in self.intercept_routes.items()):
            raise ValueError('a local interception needs an outer factory order and two distinct stops')
        if any(line not in self.intercept_routes or point in self.intercept_routes[line]
               or type(ticks) is not int or ticks<=0
               for line,(point,ticks) in self.intercept_staging.items()):
            raise ValueError('staging needs a separate post and a positive guard time before a local patrol')
        if any(wp not in self.flank_responses or type(value) is not bool
               for wp,value in self.flank_target_overrides.items()):
            raise ValueError('flank targeting needs an existing response and a boolean')
        if not self.production and (self.scripted_miners or self.alarm_lines or self.mine_posts or self.oil_targets):
            raise ValueError('factory support requires a production configuration')
        if self.scripted_miners and self.mine_posts:
            raise ValueError('a starting miner has only one tag for either loss or attack')
        if self.reserve_tasks:
            starts = {wp for _,wp,_,_ in self.reserve_orders()}
            for wp,(target,strike) in self.reserve_tasks.items():
                if wp not in starts or (target is None)==(strike is None):
                    raise ValueError('reserve task needs a deployed start and exactly one target')
                if target is not None and (type(target) is not int or target not in range(1,12)):
                    raise ValueError('invalid reserve task category')
                if strike is not None and (type(strike) is not int or strike not in self.points):
                    raise ValueError('invalid reserve strike point')
        if self.reserve_target is not None and (not (self.reserve or self.extra_reserves)
                                                or type(self.reserve_target) is not int
                                                or self.reserve_target not in range(1,12)):
            raise ValueError('reserve target needs an Allied reserve and a valid attack category')
        if self.reserve_strike is not None and (self.reserve_target is not None
                or not (self.reserve or self.extra_reserves) or type(self.reserve_strike) is not int
                or self.reserve_strike not in self.points):
            raise ValueError('reserve strike needs an Allied reserve, a waypoint and no attack category')
        self.rng = random.Random(self.seed)
        self.tiles = new_terrain(self.width,self.height)
        self.buildings, self.units, self.troops = [], [], []
        self.busy = set()
        self.protected = {xy(*p,self.width) for p in self.points.values()}
        self.trees = {}
        self.ore = {}
        self.sections = {}
        self.ids = TriggerIds()
        self.production_ids = None
        flags = (name for _,_,name in self.goals.targets) if self.goals else self.progress
        self.variables = [f'{name},0' for name in flags]
        if self.production and self.production.watch_lab:
            self.lab_flag = len(self.variables)
            self.variables.append('AlliedLabSeen,0')
        self.triggers, self.tags, self.events, self.actions = {}, {}, {}, {}

    def place_objects(self):
        if not self.goals:
            raise ValueError('declare Objectives or override place_objects for custom goals')
        for wp,site in self.oil_targets.items():
            if self.oil_rallies.get(wp) not in self.points:
                raise ValueError(f'missing engineer rally for target {wp}')
            if self.points.get(wp,site)!=site:
                raise ValueError(f'conflicting oil waypoint {wp}')
            self.points[wp] = site
        self.goals.place(self)
        if any(site not in self.defenses for site in self.defense_loss_times):
            raise ValueError('timed building loss needs a preplaced enemy building')
        for owner,sites in ((BLUE,self.base),(RED,self.defenses),(GRAY,self.neutral)):
            for site in sites:
                if owner!=RED or not self.defense_loss_times or site not in self.defense_loss_times:
                    self.structure(owner,*site)
                    continue
                name,u,v = site
                delay = self.defense_loss_times[site]
                if type(delay) is not int or delay<=0:
                    raise ValueError('timed building loss needs a positive delay')
                label = f'Initial {name} loss'
                num = self.ids.claim_block(1,label,70)
                self.trigger(num,label,[(13,delay)],[act(32)],owner=self.owner_at(owner,u))
                self.structure(owner,name,u,v,tag=f'0200{num:04d}')
        if self.production and self.production.depot_groups():
            self.production.place_depots(self)
        self.deploy()
        self.place_miners()
        self.place_drills()

    def reserve_production(self):
        # A vehicle loss tag needs its trigger ID before the unit is placed.
        if self.production_ids is None:
            self.production_ids = self.production.allocate(self.ids)
        return self.production_ids

    def garrison_vehicles(self):
        """Original vehicles eligible for a single loss-triggered order."""
        return {site:self.owner_at(RED,site[1]) for site in self.armor}

    def deploy(self):
        for name,u,v in self.vehicles:
            self.unit(BLUE,name,u,v,task='Harvest' if self.auto_harvest and name=='CMIN' else 'Guard')
        for troop in self.infantry:
            self.unit(BLUE,*troop,foot=True)
        if any(site not in self.armor for site in self.armor_recruitment):
            raise ValueError('recruitment override needs a preplaced armor unit')
        if any(site not in self.armor for site in self.armor_health):
            raise ValueError('initial health override needs a preplaced armor unit')
        if any(site not in self.armor for site in self.armor_on_guard):
            raise ValueError('Guard assignment needs a preplaced armor unit')
        self.loss_tags = {}
        if self.production:
            owners = self.garrison_vehicles()
            for index,guard in enumerate(self.production.guards):
                for country,name,u,v in guard.on_attack:
                    site = name,u,v
                    if country not in self.enemy_countries or owners.get(site)!=country or site in self.loss_tags:
                        raise ValueError('attack alarm needs distinct preplaced allied defenders')
                    self.loss_tags[site] = f'0200{self.reserve_production().guards[index]:04d}'
                site = guard.on_loss
                if site is None:
                    continue
                if site not in owners or site in self.loss_tags:
                    raise ValueError('garrison loss needs a distinct preplaced armor unit')
                if owners[site]!=self.command_for(guard.rally):
                    raise ValueError('garrison loss must belong to the responding house')
                self.loss_tags[site] = f'0200{self.reserve_production().guards[index]:04d}'
        for vehicle in self.armor:
            site = tuple(vehicle)
            self.unit(RED,*vehicle,task='Guard' if site in self.armor_on_guard else None,
                      tag=self.loss_tags.get(site,'None'),
                      health=self.armor_health.get(site,256),
                      recruitment=self.armor_recruitment.get(site,(1,0)))
        for u,v in self.patrols:
            self.unit(RED,'E2',u,v,True,recruitment=self.sentry_recruitment)
            self.unit(RED,'FLAKT',u+1,v,True,recruitment=self.sentry_recruitment)
        for u,v in self.dogs:
            self.unit(RED,'DOG',u,v,True)

    @classmethod
    def miner_order_event(cls,index):
        """Optionally request the first team on a timer without destroying its miner."""
        delay = cls.first_miner_order_delay
        if index==0 and delay is not None:
            if type(delay) is not int or delay<=0:
                raise ValueError('expected a positive first miner order delay')
            return (13,delay)
        return (48,0)

    @classmethod
    def miner_loss_times(cls):
        """Event 13 time for each starting miner, in placement order."""
        times = cls.miner_loss_time
        if times is None:
            return ()
        if isinstance(times,int):
            times = (times,)*len(cls.miners)
        if not cls.miners or cls.scripted_miners or cls.mine_posts:
            raise ValueError('timed miner loss needs untagged initial miners')
        if len(times)!=len(cls.miners) or any(type(t) is not int or t<=0 for t in times):
            raise ValueError('expected one positive loss time per starting miner')
        return times

    def place_miners(self):
        if self.scripted_miners and (not self.miners or self.miner_rally not in self.points):
            raise ValueError('scripted replacement needs miners and a rally waypoint')
        miners = self.miners or tuple(site for _,sites in self.mine_posts.values() for site in sites)
        tags = {}
        times = self.miner_loss_times()
        if times:
            first = self.ids.claim_block(len(miners),'Timed miner losses',70)
            for i,site in enumerate(miners):
                tags[site] = first+i
                self.trigger(first+i,f'Initial loss {i+1}',[(13,times[i])],[act(32)],
                             owner=self.owner_at(RED,site[0]))
        elif self.scripted_miners:
            self.miner_start = self.ids.claim_block(len(miners),'Initial miner losses',70)
            tags = {site:self.miner_start+i for i,site in enumerate(miners)}
        elif self.mine_posts:
            first = self.ids.claim_block(len(self.mine_posts),'Mine defenses',70)
            self.mine_ids = {wp:first+i for i,wp in enumerate(self.mine_posts)}
            for wp,(rally,sites) in self.mine_posts.items():
                if self.points.get(wp,rally)!=rally or not 0<=wp<26:
                    raise ValueError(f'invalid mine waypoint {wp}')
                self.points[wp] = rally
                for site in sites:
                    if site in tags:
                        raise ValueError(f'duplicate mine assignment {site}')
                    tags[site] = self.mine_ids[wp]
            if set(tags)!=set(miners):
                raise ValueError('mine posts must cover all starting miners')
        for u,v in miners:
            tag = f'0200{tags[u,v]:04d}' if tags else 'None'
            self.unit(RED,'HARV',u,v,task='Harvest',tag=tag)

    def place_drills(self):
        for u,v in self.drills:
            p = xy(u,v,self.width)
            if not self.available(p) or p in self.trees or p in self.ore:
                raise ValueError(f'blocked ore drill at {u,v}')
            self.trees[p] = 'TIBTRE01'
            self.protected.add(p)

    def layout(self):
        self.landscape()
        self.busy.update(self.deck)
        self.place_objects()
        masks = self.scatter()
        # Preserve the random stream and remove only decorative trees inside
        # physical buildings which extend beyond their original scatter pads.
        self.clear_foundation_trees()
        # Keep the random sequence independent of infill. Pave before LAT transitions.
        for name,u,v in self.outposts:
            self.structure(RED,name,u,v)
        return masks

    def reserve_objectives(self):
        self.end_start = self.ids.claim_block(3,'Outcome and introduction')

    def register_objectives(self,trigger,act,wave_start):
        self.goals.register(self,trigger,act)

    @classmethod
    def reserve_orders(cls):
        """Allow separate routes for Allied teams arriving at the same waypoint."""
        if cls.reserve:
            timer,start,force = cls.reserve
            yield timer,start,force,cls.approaches[start]
        yield from cls.extra_reserves

    def triggers_for_mission(self):
        self.reserve_objectives()
        reserves = tuple(self.reserve_orders())
        count = len(self.waves)+len(reserves)
        # These are preferred starts, not fixed slots. Each group can move
        # when the preceding one grows, including the Allied reserves.
        wave_start = self.ids.claim_block(count, 'Waves and reserve', 10) if count else None
        if self.production:
            self.reserve_production()
        if self.counterattacks:
            counter_start = self.ids.claim_block(len(self.counterattacks), 'Counterattacks', 30)

        self.register_objectives(self.trigger,act,wave_start)
        for n,(seconds,start,force) in enumerate(self.waves):
            reinforcement(self,n,wave_start+n,f'Wave {n+1}',seconds,start,force,self.approaches[start])
        announced = set()
        for i,(seconds,start,force,route) in enumerate(reserves):
            n = len(self.waves)+i
            label = 'Allied reserve' if i==0 else f'Allied reserve {i+1}'
            reinforcement(self,n,wave_start+n,label,seconds,start,force,route,friendly=True,
                          announce=seconds not in announced)
            announced.add(seconds)
        for i,(name,seconds,start,force) in enumerate(self.counterattacks):
            reinforcement(self,count+i, counter_start+i, name, seconds, start, force,
                          self.counter_routes[start])
        count += len(self.counterattacks)
        if self.production:
            count = self.production.register(self,count,self.trigger,act)
        for k,index in enumerate(['TaskForces','ScriptTypes','TeamTypes'],1):
            self.sections[index] = lines([f'03{k:02d}{n:04d}' for n in range(count)])

    rebuild_order = ('NANRCT','NACNST','NAWEAP','NAHAND','NAREFN','NADEPT','NARADR')

    def rebuild_nodes(self, country=RED):
        return rebuild_nodes(self.buildings,self.rebuild_order,country)

    def configure_enemy(self, country, data):
        data.update(Color='DarkRed',Credits=30)
        if self.production:
            data.update(IQ=self.production.iq,Credits=self.production.credits)
            nodes = self.rebuild_nodes(country)
            data['NodeCount'] = str(len(nodes))
            data.update({f'{i:03d}':f'{name},{x},{y}' for i,(name,x,y) in enumerate(nodes)})

    def write(self, path):
        self.check_sections()
        src = ml.sections(TEMPLATE.read_text(encoding='ascii'))
        for name in ('Countries','Houses'):
            self.sections[name] = src[name]
            for _,item in ml.entries(src[name]):
                data = dict(ml.entries(src[item]))
                if name=='Houses':
                    data = {k:v for k,v in data.items() if not k.isdigit()}
                    data.update(NodeCount=0,Allies=item,Credits=0,IQ=0,PlayerControl='no')
                    if item==BLUE+' House':
                        data.update(Credits=self.credits,Color='DarkBlue',PlayerControl='yes',IQ=1)
                    if data['Country'] in self.enemy_countries:
                        self.configure_enemy(data['Country'],data)
                self.sections[item] = kv(data)
        basic = dict(ml.entries(src['Basic']))
        basic.update(Name=f'all{self.number:02d}',Player=BLUE+' House',NextScenario='',EndOfGame='yes',
                     IgnoreGlobalAITriggers='yes' if self.ignore_global_ai else 'no',FreeRadar='yes')
        light = dict(ml.entries(src['Lighting']))
        light.update(Ambient='0.92',Red='0.98',Green='1.00',Blue='1.04',Level='0.016')
        self.sections.update(Basic=kv(basic),Map=f'Size=0,0,{self.width},{self.height}\nTheater=SNOW\nLocalSize='+','.join(map(str,self.local)),
             Lighting=kv(light),SpecialFlags=src['SpecialFlags'],Preview='',PreviewPack='',
             NANRCT=self.sections.get('NANRCT',self.reactor_rules),
             NATECH=self.sections.get('NATECH','Capturable=yes\nUnsellable=yes'),
             Structures=lines(self.buildings),Units=lines(self.units),Infantry=lines(self.troops),
             Terrain=kv({ml.code(k):v for k,v in self.trees.items()}),
             Waypoints=kv({k:ml.code(xy(*p,self.width)) for k,p in self.points.items()}),
             VariableNames=lines(self.variables),
             Triggers=kv(self.triggers),Tags=kv(self.tags),Events=kv(self.events),Actions=kv(self.actions))
        ids, frames = bytearray([255])*512**2, bytearray(512**2)
        for (x,y),(typ,frame) in (self.ore | self.deck).items():
            ids[x+512*y],frames[x+512*y] = typ,frame
        ordered = sorted(self.tiles.values(),key=lambda t:(t['y'],t['x']))
        self.sections.update(IsoMapPack5=ml.rebuild_iso(ml.compress(ml.serialize_tiles(ordered))),
                             OverlayPack=ml.pack_overlay(ids), OverlayDataPack=ml.pack_overlay(frames))
        content = self.header
        content += '\n\n'.join(f'[{name}]\n{body.strip()}' for name,body in self.sections.items())+'\n'
        path.write_bytes(content.encode('latin1'))


def generate(path, variant):
    mission = variant()
    masks = mission.layout()
    mission.finish_ground(masks)
    # Map cell tags must follow physical obstacles, never legacy padding.
    mission.busy = mission.physical_cells()
    mission.triggers_for_mission()
    mission.write(path)
    return mission

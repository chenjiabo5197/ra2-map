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
    reserve_target = None  # Optional attack target after the Allied reserve's route.
    reveal = (98,)
    progress = ()
    waves = counterattacks = ()
    approaches = {}
    counter_routes = {}
    base = defenses = neutral = outposts = ()
    vehicles = infantry = armor = patrols = dogs = ()
    armor_recruitment = {}  # Optional (name, u, v) -> recruitment flags for that vehicle only.
    deck = {}
    miners = drills = alarm_lines = naval_alarms = ()
    mine_posts = {}
    oil_targets = {}
    oil_first = 240
    flank_responses = {}
    flank_only_target_house_enemy = True
    intercepts = {}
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

    def __init__(self):
        self.points = dict(self.points)
        if not self.production and (self.scripted_miners or self.alarm_lines or self.mine_posts or self.oil_targets):
            raise ValueError('factory support requires a production configuration')
        if self.scripted_miners and self.mine_posts:
            raise ValueError('a starting miner has only one tag for either loss or attack')
        if self.reserve_target is not None and (not self.reserve or type(self.reserve_target) is not int
                                                or self.reserve_target not in range(1,12)):
            raise ValueError('reserve target needs an Allied reserve and a valid attack category')
        self.rng = random.Random(self.seed)
        self.tiles = new_terrain(self.width,self.height)
        self.buildings, self.units, self.troops = [], [], []
        self.busy = set()
        self.protected = {xy(*p,self.width) for p in self.points.values()}
        self.trees = {}
        self.ore = {}
        self.sections = {}
        self.ids = TriggerIds()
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

    def deploy(self):
        for name,u,v in self.vehicles:
            self.unit(BLUE,name,u,v,task='Harvest' if self.auto_harvest and name=='CMIN' else 'Guard')
        for troop in self.infantry:
            self.unit(BLUE,*troop,foot=True)
        if any(site not in self.armor for site in self.armor_recruitment):
            raise ValueError('recruitment override needs a preplaced armor unit')
        for vehicle in self.armor:
            self.unit(RED,*vehicle,recruitment=self.armor_recruitment.get(tuple(vehicle),(1,0)))
        for u,v in self.patrols:
            self.unit(RED,'E2',u,v,True)
            self.unit(RED,'FLAKT',u+1,v,True)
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
        # Keep the random sequence independent of infill. Pave before LAT transitions.
        for name,u,v in self.outposts:
            self.structure(RED,name,u,v)
        return masks

    def reserve_objectives(self):
        self.end_start = self.ids.claim_block(3,'Outcome and introduction')

    def register_objectives(self,trigger,act,wave_start):
        self.goals.register(self,trigger,act)

    def triggers_for_mission(self):
        self.reserve_objectives()
        waves = list(self.waves)
        if self.reserve:
            waves.append(self.reserve)
        # These are preferred starts, not fixed slots. Each group can move
        # when the preceding one grows, including the allied reserve.
        wave_start = self.ids.claim_block(len(waves), 'Waves and reserve', 10) if waves else None
        self.production_ids = self.production.allocate(self.ids) if self.production else None
        if self.counterattacks:
            counter_start = self.ids.claim_block(len(self.counterattacks), 'Counterattacks', 30)

        self.register_objectives(self.trigger,act,wave_start)
        for n,(seconds,start,force) in enumerate(waves):
            friendly = n == len(self.waves)
            label = 'Allied reserve' if friendly else f'Wave {n+1}'
            reinforcement(self,n, wave_start+n, label, seconds, start, force,
                          self.approaches[start], friendly)
        count = len(waves)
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
    mission.triggers_for_mission()
    mission.write(path)
    return mission

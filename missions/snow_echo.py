"""Generate the first Allied mission. All coordinates in the map file are raw RA2 X,Y."""
import math
import random
from pathlib import Path

from ra2map import maplib as ml
from ra2map.triggers import TriggerIds

TEMPLATE = Path(__file__).with_name('allied.ini')
OUTPUT_ROOT = TEMPLATE.parents[1] / '新关卡'
OUT = OUTPUT_ROOT / '01-雪原回声'
W, H = 84, 90
LOCAL = (3, 5, 78, 80)
BLUE, RED, GRAY = 'Alliance', 'Russians', 'Neutral'
# Corners of a 2 x 2 shore tile, in raw X,Y order. One bit per wet vertex.
SHORE = {1:125, 2:123, 3:105, 4:127, 5:113, 7:111, 8:121,
         10:97, 11:103, 12:89, 13:119, 14:95}
# Trigger waypoints A/B/C and D/E/F use the same numbering as the scripts.
POINTS = {0:(14,31), 1:(18,41), 2:(20,51), 3:(67,32), 4:(57,42),
          5:(42,58), 6:(26,68), 7:(20,28), 8:(68,22), 9:(38,11),
          10:(45,21), 98:(23,69), 99:(24,69)}


def xy(u, v, width=W):
    return u+v+1, width-u+v


def uv(p, width=W):
    return ml.project(*p, width)


def box(x, y, w, h):
    for j in range(y, y+h):
        for i in range(x, x+w):
            yield i, j


def near(center, rx, ry, p, width=W):
    u, v = uv(p,width)
    return ((u-center[0])/rx)**2 + ((v-center[1])/ry)**2


def lines(rows):
    return '\n'.join(f'{i}={v}' for i, v in enumerate(rows))


def kv(d):
    return '\n'.join(f'{k}={v}' for k, v in d.items())


def new_terrain(width=W,height=H):
    if width+height>ml.STRIDE:
        raise ValueError('map exceeds overlay bounds')
    tiles = {}
    for v in range(height):
        for col in range(2*width-1):
            x, y = col//2 + col%2 + v + 1, width-col//2 + v
            tiles[x, y] = dict(x=x, y=y, index=0, sub=0, level=0, ice=0)
    return tiles


class Mission:
    variant = 'default'
    width, height, local = W, H, LOCAL
    # Optional Soviet structures added on vacant cells after ore and tree placement.
    outposts = ()
    production = None
    tree_density, scattered = .39, .015
    points = POINTS
    credits = 60
    reveal = (98,7,8,9,10)
    ridges = [(10,20,10,14),(27,17,10,8),(36,29,6,6),(56,20,8,8),
              (75,13,14,12),(11,59,10,12),(39,53,8,8),(63,64,14,10),
              (49,74,10,16),(72,77,12,10),(9,79,10,8)]
    base = [('GACNST',22,70),('GAPOWR',18,70),('GAPILE',24,66),('GAREFN',17,66),
            ('GAPILL',20,62),('GAPILL',29,68)]
    neutral = [('CAOILD',9,34),('CAOILD',62,54),('CAOILD',30,55),
               ('CATHOSP',53,32),('CAOUTP',38,48),('CAAIRP',51,63),
               ('CAHSE01',46,64),('CAHSE02',48,66),('CAHSE03',53,59),
               ('CAHSE04',19,45),('CAHSE02',21,47),('CAHSE01',13,35),
               ('CAHSE03',58,38),('CAHSE04',60,34),('CAFARM01',22,58)]
    vehicles = [('CMIN',14,67),('MTNK',24,61),('MTNK',26,62),('MTNK',28,63),
                ('FV',28,66),('FV',22,63)]
    infantry = [('ENGINEER',25,69),('ENGINEER',26,69),('SPY',24,71),
                ('E1',22,61),('E1',23,61),('E1',29,65),('E1',30,65)]
    deposits = [(11,68,4,False),(26,76,4,False),(27,52,3,True),
                (60,58,4,False),(37,43,2,True),(72,30,3,False),
                (11,30,3,False),(59,15,4,True),(54,67,3,False)]
    waves = [(95,0,[(5,'E2'),(2,'FLAKT')]),
             (185,3,[(3,'HTNK'),(1,'HTK')]),
             (310,0,[(4,'HTNK'),(2,'HTK')]),
             (445,3,[(2,'V3'),(4,'HTNK'),(2,'HTK')]),
             (600,0,[(2,'APOC'),(4,'HTNK')]),
             (615,3,[(3,'HTNK'),(2,'V3')])]
    # Soviet counterattacks after the opening: (name, timer, start waypoint, force).
    counterattacks = ()
    counter_routes = {}
    approaches = {0:(1,2,6),3:(4,5,6)}
    reserve = None
    cut_supply = False
    defenses = [
        ('NAHAND',16,27),('NALASR',18,32),('NALASR',23,30),('NAFLAK',20,24),
        ('NARADR',72,24),('NAFLAK',65,20),('NALASR',65,26),('TESLA',69,27),
        ('NAHAND',52,12),('NAWEAP',47,10),('NAFLAK',42,9),('NAFLAK',35,14),
        ('TESLA',41,14),('NALASR',33,11),('NAFLAK',48,21),('NAFLAK',42,21),
        ('TESLA',42,24),('TESLA',48,24),('TESLA',45,18),('NALASR',51,24),
        ('NALASR',40,21),('NALASR',25,32),('NALASR',57,34),
        ('NALASR',37,36),('NALASR',63,38)]
    armor = [('HTNK',16,33),('HTK',23,32),('HTNK',61,29),('HTNK',64,30),
             ('HTK',56,36),('HTNK',36,33),('HTNK',35,34),('APOC',45,26),
             ('HTNK',42,17),('HTNK',49,17),('HTK',34,14),('HTNK',58,13)]
    patrols = [(19,34),(25,31),(62,31),(56,32),(34,36),(51,25),(41,19),(35,16),(41,10)]
    dogs = [(43,26),(49,25),(67,26),(20,31),(40,13)]
    forests = [(7,10,9,12),(22,10,5,5),(10,27,4,7),(23,21,6,3),(30,29,4,5),
               (60,10,7,5),(76,22,7,9),(60,24,3,6),(51,29,3,5),
               (8,50,4,5),(20,54,4,6),(35,59,4,4),(49,53,5,3),
               (61,73,7,5),(71,68,5,6),(75,81,10,5),(36,78,8,6),
               (12,76,6,3),(6,63,3,5),(31,35,3,3),(68,56,3,5)]

    def __init__(self):
        self.rng = random.Random(24001)
        self.tiles = new_terrain(self.width,self.height)
        self.buildings, self.units, self.troops = [], [], []
        self.busy = set()
        self.protected = {xy(*p,self.width) for p in self.points.values()}
        self.trees = {}
        self.ore = {}
        self.sections = {}
        self.triggers, self.tags, self.events, self.actions = {}, {}, {}, {}

    def set_tile(self, p, i, sub=0, z=0):
        self.tiles[p].update(index=i, sub=sub, level=z)

    def stamp(self, i, x, y, w, h):
        for sub, p in enumerate(box(x,y,w,h)):
            if p in self.tiles:
                if self.tiles[p]['index']:
                    raise ValueError(f'tile overlap {p} {i}')
                self.set_tile(p, i, sub)

    def highways(self):
        # A ring road. Straight sections and all four bends retain complete TMP footprints.
        self.stamp(306,59,54,3,4)
        self.stamp(303,98,54,4,3)
        self.stamp(302,59,114,4,3)
        self.stamp(305,99,113,3,4)
        for x in range(62,98):
            self.stamp(293,x,54,1,3)
        for x in range(63,99):
            self.stamp(293,x,114,1,3)
        for y in range(58,114):
            self.stamp(294,59,y,3,1)
        for y in range(57,113):
            self.stamp(294,99,y,3,1)

    def river(self):
        # Water samples define a continuous shoreline, leaving two highway crossings
        # and a narrow foot/vehicle route between the two central inlets.
        wet = set()
        for a, b in box(0,0,89,89):
            p = (2*a,2*b)
            u, v = uv(p)
            if not (0 <= u < W and 0 <= v < H):
                continue
            west = (u < 16 and 34 + .38*u < v < 47 + .23*u) or near((9,45),4.5,7,p)<1
            middle = (near((28,42),7.4,6,p) < 1 or near((24,38),4.6,6.2,p) < 1 or
                      near((31,47),4.0,4.4,p) < 1)
            east = (near((46,42),9.2,5.0,p) < 1 or near((43,38),5.1,6.8,p) < 1 or
                    near((49,47),6.2,5,p) < 1)
            gulf = (u>60 and 38 + 3*math.sin(u/4) < v < 50 + 4*math.sin(u/3.6))
            cove = near((73,55),5.6,8,p)<1 or near((76,34),4,6,p)<1
            if 33.5 <= u <= 39.5 and 33 <= v <= 52:
                continue
            if not (west or middle or east or gulf or cove):
                continue
            if ((50 <= p[1] <= 120 and min(abs(p[0]-60),abs(p[0]-100))<6) or
                (55 <= p[0] <= 105 and min(abs(p[1]-115),abs(p[1]-55))<6)):
                continue
            wet.add((a,b))
        self.stamp_water(wet)

    def stamp_water(self,wet):
        span = (self.width+self.height)//2+2
        for a, b in box(0,0,span,span):
            mask = sum(1<<i for i,q in enumerate(box(a,b,2,2)) if q in wet)
            if mask == 0:
                continue
            index = self.rng.randint(314,318) if mask==15 else SHORE[mask]
            self.stamp(index,2*a-1,2*b-1,2,2)

    def mesa(self, u, v, w, h):
        # Height 4 on the plateau. The north and west cliff faces have no low row.
        x, y = xy(u,v,self.width)
        x, y = x-w//2, y-h//2
        r, b = x+w-1, y+h-1
        assert w%2==h%2==0
        for p in box(x,y,w+1,h+1):
            if self.tiles[p]['index']:
                raise ValueError(f'cliff overlap {u,v} at {uv(p,self.width)}')
        for p in box(x,y,w,h):
            self.set_tile(p,0,z=4)
        def place(i, px, py, cells):
            for dx,dy,sub,z in cells:
                self.set_tile((px+dx,py+dy),i,sub,z)
        place(75,x,y,[(0,0,0,4),(1,0,1,4),(0,1,2,4)])
        place(49,x,b-1,[(0,0,0,4),(0,1,2,0),(1,1,3,4),(1,2,5,0)])
        place(69,r-1,y,[(0,0,0,4),(1,0,1,0),(1,1,4,4),(2,1,5,0)])
        self.set_tile((r,b),60)
        for a in range(x+2,r-1,2):
            place(self.rng.choice([71,72]),a,y,[(0,0,0,4),(1,0,1,4)])
            place(self.rng.randint(53,55),a,b,[(0,0,0,4),(1,0,1,4),(0,1,2,0),(1,1,3,0)])
        for j in range(y+2,b-1,2):
            place(self.rng.choice([83,84]),x,j,[(0,0,0,4),(0,1,1,4)])
            place(self.rng.randint(63,65),r,j,[(0,0,0,4),(1,0,1,0),(0,1,2,4),(1,1,3,0)])
        # Short end pieces close the two remaining front segments.
        for p,i,s,z in [((r-1,b),56,0,4),((r-1,b+1),56,1,0),
                        ((r,b-1),66,0,4),((r+1,b-1),66,1,0)]:
            self.set_tile(p,i,s,z)

    def landscape(self):
        self.highways()
        self.river()
        for spec in self.ridges:
            self.mesa(*spec)

    def available(self, p):
        t = self.tiles.get(p)
        return (t and t['level']==0 and t['index'] in (0,293,294,734,298,299,300,301,302,303,305,306)
                and p not in self.busy)

    def foundation(self, name, u, v):
        w,h = FOUNDATIONS[name]
        x,y = xy(u,v,self.width)
        x,y = x-(w-1)//2,y-(h-1)//2
        left,top,width,height = self.local
        for p in box(x,y,w,h):
            a,b = uv(p,self.width)
            if not (left<=a<left+width and top<=b<top+height):
                reason = 'outside LocalSize'
            elif p in self.busy:
                reason = 'occupied'
            elif p in self.ore or p in self.trees:
                reason = 'ore or tree'
            elif self.tiles[p]['level'] or self.tiles[p]['index'] not in (0,734):
                reason = 'terrain'
            else:
                continue
            raise ValueError(f'building {name} at {u,v}: {reason} at XY={p} UV={a,b}')
        return x,y,w,h

    def structure(self, house, name, u, v, tag='None'):
        x,y,w,h = self.foundation(name,u,v)
        self.busy.update(box(x,y,w,h))
        self.buildings.append(f'{house} House,{name},256,{x},{y},64,{tag},1,0,1,0,0,None,None,None,0,0')
        if name not in ('CAOILD','CAOUTP','CATHOSP'):
            for p in box(x-1,y-1,w+2,h+2):
                t = self.tiles.get(p)
                if t and not t['index'] and not t['level'] and p not in self.ore and p not in self.trees:
                    self.set_tile(p,734)

    def place_objects(self):
        for name,u,v in self.base:
            self.structure(BLUE,name,u,v)
        for tag,(u,v) in enumerate([self.points[7],self.points[8],self.points[9]]):
            self.structure(RED,'NANRCT',u,v,f'0200000{tag}')
        self.structure(RED,'NATECH',*self.points[10],tag='02000003')
        for name,u,v in self.defenses:
            self.structure(RED,name,u,v)
        for name,u,v in self.neutral:
            self.structure(GRAY,name,u,v)

        for name,u,v in self.vehicles:
            self.unit(BLUE,name,u,v)
        for name,u,v in self.infantry:
            self.unit(BLUE,name,u,v,True)
        for name,u,v in self.armor:
            self.unit(RED,name,u,v)
        for u,v in self.patrols:
            self.unit(RED,'E2',u,v,True)
            self.unit(RED,'FLAKT',u+1,v,True)
        for u,v in self.dogs:
            self.unit(RED,'DOG',u,v,True)

    def unit(self,side,name,u,v,foot=False,task=None):
        p = xy(u,v,self.width)
        if not self.available(p) or p in self.trees or p in self.ore:
            raise ValueError(f'unit {name} at {u,v} blocked {self.tiles.get(p)}')
        self.busy.add(p)
        x,y = p
        facing = 32 if side==BLUE else 144
        task = task or ('Guard' if side==BLUE else 'Area Guard')
        head = f'{side} House,{name},256,{x},{y}'
        if foot:
            self.troops.append(f'{head},1,{task},{facing},None,0,-1,0,1,0')
        else:
            self.units.append(f'{head},{facing},{task},None,0,-1,0,-1,1,0')

    def tree_zone(self,u,v):
        return not (34<=u<=39 and 32<=v<=51) and 4<u<80 and 6<v<84

    def scatter(self):
        rnd = self.rng
        for u,v,r,gem in self.deposits:
            for p,t in self.tiles.items():
                if t['index'] or not self.available(p) or p in self.protected:
                    continue
                d = near((u,v),r,r*.78,p,self.width)
                if d<1.45 and d < .45 + rnd.random():
                    self.ore[p] = (30 if gem else rnd.randint(102,113),rnd.randint(6,11))
        masks = {}
        for p,t in self.tiles.items():
            if t['index'] or p in self.ore or p in self.busy or p in self.protected:
                continue
            u,v = uv(p,self.width)
            d = min(((u-a)/r)**2 + ((v-b)/s)**2 for a,b,r,s in self.forests)
            if self.tree_zone(u,v) and rnd.random() < (self.tree_density*(1.25-d) if d<1.1 else self.scattered):
                self.trees[p] = rnd.choice(('TREE06','TREE11','TREE12','TREE06','TREE01'))
            if d < rnd.uniform(.63,1.08) or t['level']:
                masks[p] = 131 if (not t['level'] or d<.6) else 696
            elif any(self.tiles.get(q,{}).get('index',0) in range(89,131)
                     for q in box(p[0]-1,p[1]-1,3,3)):
                masks[p] = 713
        return masks

    def layout(self):
        self.landscape()
        self.place_objects()
        masks = self.scatter()
        # Keep the random sequence independent of infill. Pave before LAT transitions.
        for name,u,v in self.outposts:
            self.structure(RED,name,u,v)
        return masks

    def finish_ground(self, masks):
        for p,i in masks.items():
            if not self.tiles[p]['index']:
                self.set_tile(p,i,z=self.tiles[p]['level'])
        # LAT transition mask in the order south, west, north, east on the raw grid.
        for (x,y),t in self.tiles.items():
            if t['index'] or (x,y) in self.ore:
                continue
            adj = [masks.get(p) for p in [(x,y+1),(x-1,y),(x,y-1),(x+1,y)]]
            for base in (713,131,696,734):
                if base==734:
                    adj=[self.tiles.get(p,{}).get('index') for p in [(x,y+1),(x-1,y),(x,y-1),(x+1,y)]]
                mask = sum(1<<j for j,n in enumerate(adj) if n==base)
                if mask:
                    t['index'] = (749 if base==734 else base+1)+mask
                    break

    def triggers_for_mission(self):
        def act(n,arg=0,kind=0,wp='A'):
            return f'{n},{kind},{arg},0,0,0,0,{wp}'

        self.ids = TriggerIds()
        for num, name in enumerate(('Reactor 1','Reactor 2','Reactor 3',
                                    'Lab lost','Outpost lost','Recover lab','Begin')):
            self.ids.claim(num, name)
        waves = list(self.waves)
        if self.reserve:
            waves.append(self.reserve)
        wave_ids = []
        for n,(seconds,start,force) in enumerate(waves):
            label = 'Allied reserve' if n == len(self.waves) else f'Wave {n+1}'
            wave_ids.append(self.ids.claim(10+n, label))
        self.production_ids = self.production.allocate(self.ids) if self.production else None
        counter_ids = [self.ids.claim(30+i, name)
                       for i,(name,_,_,_) in enumerate(self.counterattacks)]

        def trigger(num, name, tests, actions, repeat=False, owner=BLUE, disabled=False):
            self.ids.check(num)
            key,tag = f'0100{num:04d}',f'0200{num:04d}'
            self.triggers[key] = f'{owner},<none>,{name},{int(disabled)},1,1,1,0'
            self.tags[tag] = f'{2 if repeat else 0},{name} 1,{key}'
            self.events[key] = ','.join([str(len(tests)),*(f'{e},0,{v}' for e,v in tests)])
            self.actions[key] = ','.join([str(len(actions)),*actions])

        for j in range(3):
            actions = [act(56,j)]
            if self.cut_supply and j < 2:
                actions.extend(act(54,f'0100{wave_ids[n]:04d}',2)
                               for n,(_,start,_) in enumerate(self.waves)
                               if start == (0,3)[j])
                if self.production and j < len(self.production_ids.assaults):
                    actions.extend(act(54,f'0100{num:04d}',2)
                                   for num in self.production_ids.assaults[j])
            trigger(j, f'Reactor {j+1}', [(48,0)], actions)
        trigger(3,'Lab lost',[(48,0)],[act(68)])
        trigger(4,'Outpost lost',[(11,1)],[act(68)])
        # Building types use zero-based ordering, not the numeric keys of rules.ini.
        trigger(5,'Recover lab',[(36,0),(36,1),(36,2),(32,10)],
                [act(113,1),act(21,'EVA_MissionAccomplished',6),act(67)])
        trigger(6,'Begin',[(13,0)],[act(112,98,wp='CU'),act(21,'EVA_EstablishBattlefieldControl',6),
                                     *(act(17,j) for j in self.reveal)])
        # Each one-shot wave has its own TaskForce, route, and team. No automatic rebuilding.
        for n,(seconds,start,force) in enumerate(waves):
            friendly = n == len(self.waves)
            tf,sc,team = (f'03{k:02d}{n:04d}' for k in (1,2,3))
            label = 'Allied reserve' if friendly else f'Wave {n+1}'
            wp = chr(65+start)
            # Action 80 preloads a Full team into its transport. HTK escorts must drive separately.
            full = 'no' if any(unit == 'HTK' for _,unit in force) else 'yes'
            self.sections[tf] = lines([f'{count},{unit}' for count,unit in force])+f'\nName={label}\nGroup=-1'
            orders = [f'3,{node}' for node in self.approaches[start]]
            orders.append('5,1' if friendly else '0,0')
            self.sections[sc] = lines(orders)+f'\nName={label}'
            side = BLUE if friendly else RED
            self.sections[team] = kv(dict(Name=label,House=side,Script=sc,TaskForce=tf,Waypoint=wp,
                Max=1,Full=full,Group=-1,Priority=5,TechLevel=0,VeteranLevel=1,Aggressive='yes',
                Autocreate='no',Prebuild='no',Recruiter='no',Reinforce='no',Suicide='no',
                OnlyTargetHouseEnemy='yes',AreTeamMembersRecruitable='no'))
            actions = [act(80,team,1,wp)]
            if friendly:
                actions += [act(17,start),act(21,'EVA_ReinforcementsHaveArrived',6)]
            trigger(wave_ids[n],label,[(13,seconds)],actions,owner=side)
        count = len(waves)
        for i,(name,seconds,start,force) in enumerate(self.counterattacks):
            tf,sc,team = (f'03{k:02d}{count+i:04d}' for k in (1,2,3))
            wp = chr(65+start)
            full = 'no' if any(unit in ('ENGINEER','HTK') for _,unit in force) else 'yes'
            self.sections[tf] = lines([f'{n},{unit}' for n,unit in force])+f'\nName={name}\nGroup=-1'
            route = self.counter_routes[start]
            self.sections[sc] = lines([f'3,{node}' for node in route]+['0,0'])+f'\nName={name}'
            self.sections[team] = kv(dict(Name=name,House=RED,Script=sc,TaskForce=tf,Waypoint=wp,
                Max=1,Full=full,Group=-1,Priority=5,TechLevel=0,VeteranLevel=1,Aggressive='yes',
                Autocreate='no',Prebuild='no',Recruiter='no',Reinforce='no',Suicide='no',
                OnlyTargetHouseEnemy='yes',AreTeamMembersRecruitable='no'))
            trigger(counter_ids[i],name,[(13,seconds)],[act(80,team,1,wp)],owner=RED)
        count += len(self.counterattacks)
        if self.production:
            count = self.production.register(self,count,trigger,act)
        for k,index in enumerate(['TaskForces','ScriptTypes','TeamTypes'],1):
            self.sections[index] = lines([f'03{k:02d}{n:04d}' for n in range(count)])

    rebuild_order = ('NANRCT','NACNST','NAWEAP','NAHAND','NAREFN','NADEPT','NARADR')

    def rebuild_nodes(self):
        """Base-plan nodes for engine-driven rebuilding of key Soviet buildings.

        Coordinates are the raw top-left XY already used in [Structures]. The
        three mission reactors are included: winning is driven by variables set
        on their destruction, so a rebuilt reactor cannot undo a goal. Objective
        lab and defensive towers are excluded so capture and player pushes hold.
        """
        red = [row.split(',') for row in self.buildings
               if row.startswith(RED+' House,')]
        rank = {name:i for i,name in enumerate(self.rebuild_order)}
        sites = [(rank[row[1]],row[1],int(row[3]),int(row[4])) for row in red
                 if row[1] in rank]
        sites.sort()
        return [(name,x,y) for _,name,x,y in sites]

    def check_sections(self):
        """Fail before writing if trigger ids or their references are inconsistent."""
        if not (set(self.triggers) == set(self.events) == set(self.actions) ==
                {row.split(',')[2] for row in self.tags.values()}):
            raise ValueError('unmatched trigger/tag/event/action keys')
        for key, row in self.actions.items():
            parts = row.split(',')
            count, items = int(parts[0]), parts[1:]
            if len(items) != count * 8:
                raise ValueError(f'bad action count in {key}')
            for i in range(0, len(items), 8):
                op, arg = items[i], items[i+2]
                if op in ('53', '54') and arg not in self.triggers:
                    raise ValueError(f'action in {key} references missing trigger {arg}')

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
                    if item==RED+' House':
                        data.update(Color='DarkRed',Credits=30)
                        if self.production:
                            data.update(IQ=self.production.iq,Credits=self.production.credits)
                            # Base-plan nodes let the engine rebuild destroyed buildings in
                            # priority order, honoring prerequisites and a single build queue.
                            # Reactors first so a blackout restores power; defense towers are
                            # omitted so the player can still break through.
                            nodes = self.rebuild_nodes()
                            data['NodeCount'] = str(len(nodes))
                            data.update({f'{i:03d}':f'{name},{x},{y}'
                                         for i,(name,x,y) in enumerate(nodes)})
                self.sections[item] = kv(data)
        basic = dict(ml.entries(src['Basic']))
        basic.update(Name='all01',Player=BLUE+' House',NextScenario='',EndOfGame='yes',
                     IgnoreGlobalAITriggers='yes',FreeRadar='yes')
        light = dict(ml.entries(src['Lighting']))
        light.update(Ambient='0.92',Red='0.98',Green='1.00',Blue='1.04',Level='0.016')
        self.sections.update(Basic=kv(basic),Map=f'Size=0,0,{self.width},{self.height}\nTheater=SNOW\nLocalSize='+','.join(map(str,self.local)),
             Lighting=kv(light),SpecialFlags=src['SpecialFlags'],Preview='',PreviewPack='',
             NANRCT='Capturable=no\nUnsellable=yes',NATECH='Capturable=yes\nUnsellable=yes',
             Structures=lines(self.buildings),Units=lines(self.units),Infantry=lines(self.troops),
             Terrain=kv({ml.code(k):v for k,v in self.trees.items()}),
             Waypoints=kv({k:ml.code(xy(*p,self.width)) for k,p in self.points.items()}),
             VariableNames=lines(['WestOffline,0','EastOffline,0','NorthOffline,0']),
             Triggers=kv(self.triggers),Tags=kv(self.tags),Events=kv(self.events),Actions=kv(self.actions))
        ids, frames = bytearray([255])*512**2, bytearray(512**2)
        for (x,y),(typ,frame) in self.ore.items():
            ids[x+512*y],frames[x+512*y] = typ,frame
        ordered = sorted(self.tiles.values(),key=lambda t:(t['y'],t['x']))
        self.sections.update(IsoMapPack5=ml.rebuild_iso(ml.compress(ml.serialize_tiles(ordered))),
                             OverlayPack=ml.pack_overlay(ids), OverlayDataPack=ml.pack_overlay(frames))
        content = '; Snow Echo | Allied mission 01\n; Destroy three reactors and capture the Soviet battle lab.\n\n'
        content += '\n\n'.join(f'[{name}]\n{body.strip()}' for name,body in self.sections.items())+'\n'
        path.write_bytes(content.encode('latin1'))


# Conservative placement bounds for buildings and the refinery/war factory exits.
FOUNDATIONS = {'GACNST':(4,4),'GAPOWR':(2,2),'GAREFN':(4,4),'GAPILE':(2,3),'GAPILL':(1,1),
               'NACNST':(4,4),'NADEPT':(4,4),'NAREFN':(4,4),
               'NANRCT':(4,4),'NATECH':(3,3),'NARADR':(2,2),'NAHAND':(3,3),'NAWEAP':(4,4),
               'NAFLAK':(1,1),'NALASR':(1,1),'TESLA':(1,1),'CAOILD':(2,2),'CAOUTP':(3,3),
               'CATHOSP':(3,3),'CAAIRP':(5,4),'CAFARM01':(3,3),
               'GAWEAP':(4,5),'ATESLA':(1,1),'GAAIRC':(4,4),'NASAM':(2,2),
               **{f'CAHSE0{n}':(3,3) for n in range(1,5)}}


def generate(path, variant=Mission):
    mission = variant()
    masks = mission.layout()
    mission.finish_ground(masks)
    mission.triggers_for_mission()
    mission.write(path)
    return mission


if __name__ == '__main__':
    from .build_echo import build
    build()

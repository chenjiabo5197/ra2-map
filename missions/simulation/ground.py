"""Offline ground combat on real passable South Bay cells.

Three columns of Prism Tanks take independent routes, halt to fire and
retain battle damage across waves. This is a sensitivity test, not RA2 AI.
"""
from collections import Counter
from dataclasses import dataclass
from heapq import heappop, heappush
from math import ceil, dist

from ra2map.maplib import cell
from .air import HP, buildings, lane
from .defense import GROUND, MIN_RANGE
from missions.levels.rich_start import RichStart
from missions.validators.common import inspect_layout, sections

# Range, frames between salvos, damage to a light target. Count the two
# Apocalypse shells as a single salvo. Non-combatants do not block a shot.
ARMS = {
    'GTGCAN': (GROUND['GTGCAN'],120,150), 'ATESLA': (GROUND['ATESLA'],60,120),
    'TESLA': (GROUND['TESLA'],120,170), 'NALASR': (GROUND['NALASR'],26,25),
    'HTNK': (5.75,65,67.5), 'APOC': (5.75,80,150), 'MTNK': (5,60,48.75),
    'HTK': (5,40,15),
}
ARMOR = {'HTNK','APOC','MTNK','HTK'}


def route(land, start, goal, reach, used=()):
    """A* with paid overlap between columns and no cutting blocked corners."""
    queue = [(0,0,start)]
    costs = {start:0}
    prev = {start:None}
    while queue:
        _,cost,p = heappop(queue)
        if costs[p]!=cost:
            continue
        if dist(p,goal)<=reach:
            path = []
            while p is not None:
                path.append(p)
                p = prev[p]
            return path[::-1]
        x,y = p
        for dx,dy in ((1,0),(0,1),(-1,0),(0,-1),(1,1),(-1,1),(1,-1),(-1,-1)):
            q = x+dx,y+dy
            if q not in land or (dx and dy and ((x+dx,y) not in land or (x,y+dy) not in land)):
                continue
            value = cost+dist(p,q)+(3 if q in used else 0)
            if value < costs.get(q,1e9):
                costs[q],prev[q] = value,p
                heappush(queue,(value+dist(q,goal),value,q))
    raise ValueError(f'no route from {start} to {goal}')


def patrol_cycle(land, stops, *, speed=.085, hold=30):
    """One hypothetical unobstructed loop, one raw cell per game frame.

    The defaults approximate the observed western Rhino cycle. This assumes
    a live, formed patrol and omits combat, steering and replacement time.
    """
    if len(stops)<2 or speed<=0 or hold<0 or not set(stops)<=land:
        raise ValueError('invalid patrol route or timing')
    cycle = []
    for a,b in zip(stops,stops[1:]+stops[:1]):
        cycle.extend([a]*hold)
        path = route(land,a,b,0)
        for p,q in zip(path,path[1:]):
            cycle.extend([p]*max(1,round(dist(p,q)/speed)))
    return cycle


def repair_overlap(cycle, fv, tank, frames, reach=ARMS['HTNK'][0]):
    """Fraction of starting phases with both vehicles in range at least once."""
    if not cycle or frames<1:
        raise ValueError('need a patrol cycle and a positive repair duration')
    hits = [i for i,p in enumerate(cycle) if max(dist(p,fv),dist(p,tank))<=reach]
    if not hits:
        return 0.
    # Each hit covers up to 'frames' starts since the previous hit, including
    # the wrap across the end. Count each possible starting frame only once.
    return sum(min(b-a,frames) for a,b in zip(hits,hits[1:]+[hits[0]+len(cycle)]))/len(cycle)


@dataclass(frozen=True)
class GroundModel:
    speed: float = .045
    cannon_range: int = 15
    turn: int = 60
    flight: int = 20
    splash: bool = True
    guards: bool = True
    hold: bool = False


@dataclass
class Wave:
    remaining: int
    closest: float
    destroyed: Counter
    first: dict
    reached: bool
    lost: frozenset


class Corridor:
    def __init__(self, m, index, cls=RichStart):
        sec = sections(m)
        layout = inspect_layout(m,sec,cls)
        self.m = m
        self.land = layout.land
        self.sites = buildings(m)
        self.goal, = [p for p,n in self.sites.items() if n=='NANRCT' and lane(m,p)==index]
        self.mobile = set()
        for k,h,n,p,row in m.objects:
            if k=='Units' and n in ARMOR and h in {c+' House' for c in cls.enemy_countries}:
                self.sites[p] = n
                if row[6]=='Area Guard':
                    self.mobile.add(p)
        tags = {tag:int(name.split()[1]) for tag,row in sec('Tags').items()
                if (name:=row.split(',')[1]).startswith('Intercept ')}
        self.alarms = {cell(p):tags[tag] for p,tag in sec('CellTags').items() if tag in tags}
        # All columns start by the common rally point just outside the gate.
        clear = {p for p in layout.land-layout.occupied
                 if not 66<=layout.coords[p][1]<=95 or lane(m,p)==index}
        x,y = m.wp[11]
        self.paths = []
        taken = set()
        for offset in (0,-1,1):
            start = x+offset,y-offset
            if start not in clear:
                raise ValueError('departure obstructed')
            path = route(clear,start,self.goal,9.8,taken)
            self.paths.append(path)
            taken.update(path)
        self.near = {p:[q for q in self.sites if dist(q,p)<=16] for p in sorted(taken)}

    def assault(self, count, model=GroundModel(), waves=1, disabled=()):
        hp = {p:HP[n] for p,n in self.sites.items() if p not in disabled and
              (model.guards or n not in ARMOR)}
        alarms = set()
        for _ in range(waves):
            if self.goal not in hp:
                break
            yield self.wave(count,model,hp,alarms)

    def wave(self, count, model, hp, alarms, *, unpowered=()):
        """Advance a shared battle state. Unpowered towers remain valid targets."""
        if count < 1 or self.goal not in hp:
            raise ValueError('need attackers and a surviving reactor')
        initial = set(hp)
        first = {}
        losses = Counter()
        ready = {}
        shells = []
        positions = {}
        tanks = [150]*count
        advance = [0]*count
        paths = [self.paths[i%3] for i in range(count)]
        arrival = [i//3*45 for i in range(count)]
        fire = [0]*count
        closest = 1e6
        posts = {q:q for q in self.mobile if q in hp}
        driving = {}
        # Movement and fire updates every five frames. An upper bound is a
        # failure to finish the scenario, never recorded as a defensive win.
        for t in range(0,20000,5):
            while shells and shells[0][0]<=t:
                _,point = heappop(shells)
                for i,p in positions.items():
                    d = dist(p,point)
                    if d==0 or (model.splash and d<=2):
                        tanks[i] -= 150*(1-.4*d)
            positions = {i:p for i,p in positions.items() if tanks[i]>0}
            occupied = set(positions.values())
            for i,path in enumerate(paths):
                if tanks[i]<=0 or t<arrival[i]:
                    continue
                j = advance[i]
                if i not in positions:
                    if path[0] in occupied:
                        continue
                    p = path[0]
                elif j+1<len(path) and path[j+1] not in occupied:
                    occupied.remove(path[j])
                    advance[i] += 1
                    p = path[j+1]
                else:
                    continue
                positions[i] = p
                occupied.add(p)
                closest = min(closest,dist(p,self.goal))
                if p in self.alarms:
                    wp = self.alarms[p]
                    if wp not in alarms:
                        first[wp] = t
                        alarms.add(wp)
                if advance[i]+1<len(path):
                    arrival[i] = t+ceil(dist(p,path[advance[i]+1])/model.speed)
            if not positions:
                if max(tanks)<=0:
                    break
                continue
            visible = set().union(*(self.near[p] for p in positions.values()))
            visible.update(driving)
            active = [q for q in sorted(visible) if q in hp]
            for q in active:
                n = self.sites[q]
                if n not in ARMS or q in unpowered:
                    continue
                reach,period,hit = ARMS[n]
                if n=='GTGCAN':
                    reach = model.cannon_range
                location = posts.get(q,q)
                near = MIN_RANGE.get(n,0)
                d,i = min(((r,i) for i,p in positions.items()
                           if tanks[i]>0 and (r:=dist(location,p))>=near),default=(100,None))
                if q in posts and reach<d<=12 and t>=driving.get(q,0):
                    try:
                        move = route(self.land,location,positions[i],reach)
                    except ValueError:
                        driving[q] = t+100
                        continue
                    if len(move)>1 and move[1] not in posts.values() and move[1] not in occupied:
                        posts[q] = move[1]
                    driving[q] = t+(25 if n=='APOC' else 20)
                    continue
                if d>reach:
                    continue
                if q in posts:
                    first.setdefault('预备队到位',t)
                if t<ready.setdefault(q,t+(model.turn if n=='GTGCAN' else 10)):
                    continue
                ready[q] = t+period
                if n=='GTGCAN':
                    first.setdefault('炮击',t)
                    heappush(shells,(t+model.flight,positions[i]))
                else:
                    if n in ARMOR:
                        first.setdefault('预备队' if q in posts else '驻军',t)
                    tanks[i] -= hit
            for i,p in positions.items():
                if tanks[i]<=0 or (t<fire[i] and not model.hold):
                    continue
                choices = [(0 if q==self.goal else 1 if self.sites[q]=='GTGCAN' else
                            2 if self.sites[q] in ARMS else 3, hp[q],d,q)
                           for q in active if q in hp and (d:=dist(p,posts.get(q,q)))<=10]
                if not choices:
                    continue
                if model.hold:
                    arrival[i] = max(arrival[i],t+10)
                if t<fire[i]:
                    continue
                target = min(choices)[-1]
                first.setdefault('光棱',t)
                fire[i] = t+100
                arrival[i] = max(arrival[i],t+15)
                origin = posts.get(target,target)
                fragments = sorted((d,q) for q in active if q in hp and q!=target and
                                   (d:=dist(origin,posts.get(q,q)))<=3)[:5]
                for q,damage in [(target,100)]+[(q,30) for _,q in fragments]:
                    n = self.sites[q]
                    hp[q] -= damage*(.5 if n in ARMOR else 2)
                    if hp[q]<=0:
                        losses[n] += 1
                        del hp[q]
                        posts.pop(q,None)
            if self.goal not in hp:
                break
        else:
            raise RuntimeError('unresolved ground assault')
        return Wave(sum(h>0 for h in tanks),round(closest,1),losses,first,self.goal not in hp,
                    frozenset(initial-hp.keys()))

"""Formation stress tests for the published South Bay map, not an engine replay.

Distances use raw XY cells and time uses game frames. Weapon data and
assumptions are documented separately in docs/snow-echo.md.
"""
from collections import Counter
from dataclasses import dataclass
from math import ceil, cos, dist, floor, sin, sqrt, tau

from ra2map.render_minimap import center
from ra2map.terrain import uv, xy
from .defense import AIR
from missions.levels.rich_start import RichStart

AA = {**AIR, 'HTK':10, 'AEGIS':12, 'HYD':12}

# Unpromoted targets. One effective missile per Eagle as in the reactor trials.
HP = {'GTGCAN':900, 'NAFLAK':900, 'NASAM':900, 'NANRCT':1000, 'NAPOWR':750,
      'GAPOWR':750, 'TESLA':600, 'ATESLA':600, 'NALASR':400,
      'HTNK':400, 'APOC':800, 'MTNK':300, 'HTK':180, 'AEGIS':800}
LANES = ('西路','中路','东路')
SIZES = (1,8,16,32)


def lane(m, p):
    u,_ = uv(p,m.w)
    return 0 if u<62 else 2 if u>=100 else 1


def buildings(m):
    houses = {c+' House' for c in RichStart.enemy_countries}
    return {center(p,n):n for k,h,n,p,_ in m.objects
            if k=='Structures' and h in houses and n in HP}


@dataclass(frozen=True)
class AirModel:
    speed: float = .137
    interval: int = 6
    flak_delay: int = 52
    flak_damage: int = 32
    sam_delay: int = 52
    retarget: int = 12
    # Resolve simultaneous hits together, or redirect immediately after a kill.
    split: bool = False


def weapon(n, model):
    if n in ('NAFLAK','HYD'):
        return model.flak_delay,20,model.flak_damage
    if n=='HTK':
        return model.flak_delay,25,round(model.flak_damage*35/40)
    if n=='AEGIS':
        return model.sam_delay,15,100
    return model.sam_delay,55,75


def contact_segments(path, batteries, release):
    """Distances along the flight path inside each AA circle, ending at release."""
    elapsed = release-sum(map(dist,path,path[1:]))
    if elapsed >= 0:
        raise ValueError('flight starts within release range')
    legs = []
    for a,b in zip(path,path[1:]):
        length = dist(a,b)
        if length:
            legs.append((a,(b[0]-a[0])/length,(b[1]-a[1])/length,length,elapsed))
            elapsed += length
    for p,n in batteries.items():
        hits = []
        for (x,y),dx,dy,length,start in legs:
            rx,ry = p[0]-x,p[1]-y
            d2 = AA[n]**2 - (rx*dy-ry*dx)**2
            if d2 < 0:
                continue
            along, half = rx*dx+ry*dy,sqrt(d2)
            enter = start+max(0,along-half)
            leave = min(0,start+min(length,along+half))
            if leave <= enter:
                continue
            if hits and enter <= hits[-1][1]+1e-7:
                hits[-1] = hits[-1][0],leave
            else:
                hits.append((enter,leave))
        for enter,leave in hits:
            yield p,n,enter,leave


def windows(path, batteries, model):
    """Eagle contact windows in frames relative to release, across turns."""
    for p,n,enter,leave in contact_segments(path,batteries,6):
        yield p,n,ceil(enter/model.speed),min(-1,floor(leave/model.speed))


def through(contacts, count, model=AirModel(), lost=()):
    """Count planes able to release. Do not count kills after release as saves."""
    if model.interval<0:
        raise ValueError('formation spacing must be nonnegative')
    hp = [200]*count
    shots = {}
    ready = {}
    for p,n,entry,last in contacts:
        if p in lost:
            continue
        delay,period,hit = weapon(n,model)
        # Once facing a continuous stream, allow quicker retargeting on followers.
        first = entry+min(delay,model.retarget)
        start = entry+delay
        if first<=last and start<=last+(count-1)*model.interval:
            shots.setdefault(start,[]).append((p,period,hit,first,last))
    while shots:
        t = min(shots)
        damage = Counter()
        for p,period,hit,first,last in shots.pop(t):
            if t < ready.get(p,t):
                continue
            if model.interval:
                lo = max(0,ceil((t-last)/model.interval))
                hi = min(count-1,(t-first)//model.interval)
            else:
                # In airgroup all eight crossed within the same sample bracket.
                # They share the contact window. This does not model splash.
                lo,hi = 0,count-1
            victim = next((i for i in range(lo,hi+1) if hp[i]>0),None)
            if victim is None:
                if hi+1<count:
                    shots.setdefault(first+(hi+1)*model.interval,[]).append((p,period,hit,first,last))
                continue
            if model.split:
                hp[victim] -= hit
            else:
                damage[victim] += hit
            ready[p] = t+period
            if t+period <= last+(count-1)*model.interval:
                shots.setdefault(t+period,[]).append((p,period,hit,first,last))
        for i,hit in damage.items():
            hp[i] -= hit
    return sum(v>0 for v in hp)


def approaches(m, airport, target, alternate=False):
    """The second set shifts both bearing and turn distance for a cross-check."""
    u,v = uv(target,m.w)
    if not alternate:
        yield '直飞',(airport,target)
        for flank in (12,63,102,156):
            for offset in (-10,0,10):
                corner = xy(flank,v+offset,m.w)
                if abs(flank-u)>5 and m.inside(tuple(map(round,corner))):
                    yield f'{flank}/{offset:+}',(airport,xy(flank,109,m.w),corner,target)
    radius = 26 if alternate else 20
    for i in range(24):
        turn = i+.5 if alternate else i
        a = tau*turn/24
        corner = xy(round(u+radius*cos(a)),round(v+radius*sin(a)),m.w)
        if m.inside(corner):
            yield f'{15*turn}°',(airport,corner,target)


@dataclass(frozen=True)
class Raid:
    target: tuple
    route: str
    released: tuple


def raids(m, sites, model=AirModel(), sizes=SIZES, lost=(), targets=None, *, alternate=False):
    batteries = {p:n for p,n in sites.items() if n in AA}
    airport, = [center(p,n) for k,h,n,p,_ in m.objects
                if h==RichStart.player+' House' and n=='GAAIRC']
    if targets is None:
        targets = [p for p,n in sites.items() if n in ('GTGCAN','NANRCT')]
    for target in targets:
        for name,path in approaches(m,airport,target,alternate):
            contacts = list(windows(path,batteries,model))
            yield Raid(target,name,tuple(through(contacts,k,model,lost) for k in sizes))


def network(m):
    """Read the mobile screen as well as fixed AA, without counting allied units."""
    sites = buildings(m)
    houses = {c+' House' for c in RichStart.enemy_countries}
    for k,h,n,p,row in m.objects:
        if k=='Units' and h in houses and n in AA:
            sites[p] = n
    return sites


def screen(m, sites):
    ships = {p for p,n in sites.items() if n=='AEGIS'}
    tracks = {p for p,n in sites.items() if n=='HTK' and uv(p,m.w)[1]>=92}
    return ships,tracks


def ranking(raids, slot):
    """Best run for the attacker at each target. Never add up alternate routes."""
    best = {}
    for run in raids:
        if run.target not in best or run.released[slot]>best[run.target].released[slot]:
            best[run.target] = run
    return {p:r.released[slot] for p,r in best.items()}


def losses(m, hits, threshold=5):
    return tuple(sum(n>=threshold and lane(m,p)==i for p,n in hits.items()) for i in range(3))


def front(m, sites):
    return [p for p,n in sites.items() if n=='GTGCAN' and uv(p,m.w)[1]>=70]


def stress_front(m, ground_losses):
    """Worst releases per gun under independent changes to the opening defense.

    ground_losses maps each scenario to the losses on each of the three lanes.
    Reuse each path's contact windows. These models change firing delay or
    spacing only. A change in speed would need its own contact windows.
    """
    sites = network(m)
    ships,tracks = screen(m,sites)
    batteries = {p:n for p,n in sites.items() if n in AA}
    airport, = [center(p,n) for _,h,n,p,_ in m.objects
                if h==RichStart.player+' House' and n=='GAAIRC']
    model = AirModel()
    grids = {country:{center(p,n) for _,h,n,p,_ in m.objects if n in AIR and h==country+' House'}
             for country in RichStart.enemy_countries}
    scenarios = [
        ('单机',1,model,()), ('八机',8,model,()), ('十六机',16,model,()),
        ('间隔三帧',8,AirModel(interval=3),()), ('同时进入',8,AirModel(interval=0),()),
        ('十六机同时进入',16,AirModel(interval=0),()),
        ('同时进入且首伤六十帧',8,AirModel(interval=0,flak_delay=60,sam_delay=60),()),
        ('首伤延迟六十帧',8,AirModel(flak_delay=60,sam_delay=60),()),
        ('撤去神盾',8,model,ships), ('撤去前沿履带车',8,model,tracks),
        *((country+' 固定防空断电',8,model,off) for country,off in grids.items()),
    ]
    peaks = {label:Counter() for label,_,_,_ in scenarios}
    peaks.update({label:Counter() for label in ground_losses})
    peaks['移除两处主力防空'] = Counter()
    samples = 0
    for p in front(m,sites):
        sector = lane(m,p)
        combined = [(label,8,model,losses[sector]) for label,losses in ground_losses.items()]
        for alternate in (False,True):
            for _,path in approaches(m,airport,p,alternate):
                contacts = list(windows(path,batteries,model))
                samples += 1
                # Select the two batteries with most potential damage before
                # the last plane releases. This is one targeted loss scenario.
                potential = Counter()
                for q,n,entry,last in contacts:
                    delay,period,hit = weapon(n,model)
                    shots = 1+(last+7*model.interval-entry-delay)//period
                    potential[q] += max(0,shots)*hit
                pair = {q for q,v in potential.most_common(2) if v}
                for label,size,flight,lost in (*scenarios,*combined,('移除两处主力防空',8,model,pair)):
                    if p in lost:
                        continue  # A destroyed gun cannot be attacked again.
                    hits = through(contacts,size,flight,lost)
                    best = peaks[label]
                    best[p] = max(best[p],hits)
    return samples,peaks

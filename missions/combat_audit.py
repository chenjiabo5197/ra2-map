"""Formation stress tests for the published South Bay map, not an engine replay.

Distances use raw XY cells and time uses game frames. Weapon data and
assumptions are documented separately in docs/snow-echo.md.
"""
from collections import Counter
from dataclasses import dataclass
from math import ceil, cos, dist, floor, sin, sqrt, tau

from ra2map.render_minimap import center
from ra2map.terrain import uv, xy
from .defense_audit import AIR
from .levels.rich_start import RichStart

AA = {**AIR, 'HTK':10, 'AEGIS':12}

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
    if n=='NAFLAK':
        return model.flak_delay,20,model.flak_damage
    if n=='HTK':
        return model.flak_delay,25,round(model.flak_damage*35/40)
    if n=='AEGIS':
        return model.sam_delay,15,100
    return model.sam_delay,55,75


def windows(path, batteries, model):
    """Continuous contact windows in frames relative to release, across turns."""
    elapsed = 6-sum(map(dist,path,path[1:]))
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


def review(m):
    """Opening salvo, screen removals, damage retention and timing sensitivity."""
    from .prism_audit import Corridor, GroundModel

    sites = network(m)
    ships,tracks = screen(m,sites)
    guns = front(m,sites)
    runs = list(raids(m,sites,targets=guns))
    print(f'前沿炮位 {len(guns)}，航线与目标组合 {len(runs)}。以下为各路可被拆的炮位数，顺序西、中、东。')
    stats = {}
    for j,k in enumerate(SIZES):
        hits = ranking(runs,j)
        stats[k] = losses(m,hits)
        direct = losses(m,ranking((r for r in runs if r.route=='直飞'),j))
        print(k,'架',stats[k],'仅直飞',direct,'首击可命中',losses(m,hits,1))
    hits = ranking(runs,1)
    # Fresh aircraft each sortie, same vulnerable target. The guns do not
    # repair. Each salvo is independent, with all AA weapons ready to fire.
    for k in (2,3):
        stats[f'x{k}'] = losses(m,{p:n*k for p,n in hits.items()})
        print(k,'轮各 8 架，重复攻击同一门炮',stats[f'x{k}'])
    variants = [
        ('原布防',ships|tracks,AirModel()), ('只加舰艇',tracks,AirModel()),
        ('只加车辆',ships,AirModel()), ('快速防空',(),AirModel(flak_delay=30,sam_delay=30,split=True)),
        ('慢速防空',(),AirModel(flak_delay=60,sam_delay=60)),
        ('密集编队',(),AirModel(interval=3)), ('分散编队',(),AirModel(interval=12)),
    ]
    for label,removed,model in variants:
        hits = ranking(raids(m,sites,model,(8,),removed,guns),0)
        stats[label] = losses(m,hits)
        print('8 架',label,stats[label])
    rear = [p for p,n in sites.items() if n=='NANRCT' or (n=='GTGCAN' and p not in guns)]
    deep = list(raids(m,sites,targets=rear))
    for n in ('GTGCAN','NANRCT'):
        print('后方',n, '按 1/8/16/32 架',
              [sum(value*(150 if n=='NANRCT' else 200)>=HP[n] for p,value in ranking(deep,j).items()
                   if sites[p]==n) for j in range(len(SIZES))])
    extra = list(raids(m,sites,sizes=(1,8),alternate=True))
    print('交叉检查',len(extra),'条航线，单机可命中',sum(r.released[0]>0 for r in extra),
          '条，8 架可拆',sum(r.released[1]*(150 if sites[r.target]=='NANRCT' else 200)
                          >=HP[sites[r.target]] for r in extra),'条')
    results = []
    for i,label in enumerate(LANES):
        road = Corridor(m,i)
        one,ten = (next(road.assault(k)) for k in (1,10))
        chain = list(road.assault(30,waves=3))
        cautious = next(road.assault(10,GroundModel(hold=True)))
        delayed = next(road.assault(30,GroundModel(cannon_range=10,turn=120,splash=False)))
        static = next(road.assault(30,GroundModel(guards=False)))
        for scenario,wave in [('单车',one),('10 辆',ten),('停车点射 10 辆',cautious),
                              ('无守军 30 辆',static),('慢炮无溅射 30 辆',delayed),
                              *[(f'30 辆第{j+1}波',w) for j,w in enumerate(chain)]]:
            print(label,scenario,'存活',wave.remaining,'最近距核电',wave.closest,
                  '摧毁',dict(wave.destroyed),'首次接战帧与路点',wave.first)
        local = [p for p in guns if lane(m,p)==i]
        after = ranking(raids(m,sites,sizes=(8,),lost=ten.lost,targets=local),0)
        combined = sum(n>=5 for p,n in after.items() if p not in ten.lost)
        print(label,'10 辆光棱后，8 架可再拆的完整炮位',combined)
        results.append((one,ten,chain,combined))
    return stats,results


def main():
    import argparse
    from .pipeline import verify_published
    from .registry import lookup
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--chart',action='store_true',help='write 集群推演.png beside the map')
    args = parser.parse_args()
    spec = lookup(1,'rich-start')
    m,_,_ = verify_published(spec)
    stats,results = review(m)
    if args.chart:
        from .rendering.rich_start import combat_chart
        combat_chart(m,stats,results).save(spec.out/'集群推演.png')


if __name__=='__main__':
    main()

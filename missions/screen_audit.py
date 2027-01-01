"""Compare alternative cruiser positions in memory only, on the existing South Bay export."""
from collections import Counter
from dataclasses import replace
from itertools import combinations
from math import cos, dist, sin, tau

from ra2map.terrain import box, uv, xy
from .breach_audit import Airspace, EAST_SHIPS, HIT
from .simulation.air import HP, approaches, through, windows
from .levels.rich_start import RichStart
from .validators.common import inspect_layout, sections


def positions(sky, pair):
    m = sky.m
    layout = inspect_layout(m,sections(m),RichStart)
    ships = {p for p,n in sky.batteries.items() if n=='AEGIS'}
    return sorted(p for p in layout.sea-layout.occupied
                  if all(v==int(v) for v in uv(p,m.w))
                  and min(dist(p,q) for q in pair)<=18
                  and min(dist(p,q) for q in ships)>=3
                  and set(box(p[0]-1,p[1]-1,3,3))<=layout.sea)


def moved(sky, before, after):
    """Fresh contacts for the modified screen. Keep the original map immutable."""
    other = Airspace(sky.m,sky.model)
    for p,q in zip(before,after,strict=True):
        if other.batteries.get(p)!='AEGIS' or q in other.sites:
            raise ValueError('invalid cruiser move')
        for table in (other.batteries,other.sites):
            table[q] = table.pop(p)
    return other


def place(sky, pair, donors):
    """Rank posts on the original breach routes; check all other routes separately."""
    weak = []
    for p in sky.targets:
        for alt in (False,True):
            for _,path in approaches(sky.m,sky.airport,p,alt):
                contacts = list(windows(path,sky.batteries,sky.model))
                if through(contacts,8,sky.model,pair)*HIT[sky.sites[p]]>=HP[sky.sites[p]]:
                    weak.append((path,contacts))
    if not weak:
        raise ValueError('no original breaches on this map')
    pool = positions(sky,pair)
    extra = {q:[list(windows(path,{q:'AEGIS'},sky.model)) for path,_ in weak] for q in pool}

    def score(posts,lost):
        releases = []
        for i,(_,contacts) in enumerate(weak):
            added = [row for q in posts for row in extra[q][i]]
            releases.append(through(contacts+added,8,sky.model,lost))
        return max(releases),sum(releases)

    # Lose the two original ships. The nearest donor leaves its old post too.
    single = min((score([q],(*pair,donors[0])),q) for q in pool)
    # Exactly two of the four posts survive. Precompute the one-new-ship cases.
    original = score([],donors)
    half = {q:[score([q],(*donors,lost)) for lost in pair] for q in pool}
    options = []
    for q,r in combinations(pool,2):
        if dist(q,r)<3:
            continue
        values = [original,*half[q],*half[r],score([q,r],(*pair,*donors))]
        options.append((max(x for x,_ in values),sum(y for _,y in values),(q,r)))
    print('筛选航线',len(weak),'单舰候选',len(pool),'双舰候选',len(options))
    return (single[1],),min(options)[2]


def holdout(sky, p, radii=(17,23,29), offset=.25):
    """New approach radii and bearings, kept out of the placement search."""
    m = sky.m
    u,v = uv(p,m.w)
    for radius in radii:
        for j in range(24):
            angle = tau*(j+offset)/24
            corner = xy(round(u+radius*cos(angle)),round(v+radius*sin(angle)),m.w)
            if m.inside(corner):
                yield list(windows([sky.airport,corner,p],sky.batteries,sky.model))


def losses(sky, four, *, extra=False, model=None):
    """Only re-run a route when one of the removed cruisers had contact."""
    model = model or sky.model
    if model.speed!=sky.model.speed:
        raise ValueError('a speed change requires new contact windows')
    pairs = list(combinations(four,2))
    exposed = {key:set() for key in [(),*pairs]}
    planes = Counter()
    total = 0
    for p in sky.targets:
        routes = holdout(sky,p) if extra else (c for _,c in sky.routes(p))
        for contacts in routes:
            total += 1
            facing = {q for q,n,_,_ in contacts if n=='AEGIS'}
            full = through(contacts,8,model)
            for key in exposed:
                hits = full if facing.isdisjoint(key) else through(contacts,8,model,key)
                planes[key] = max(planes[key],hits)
                if hits*HIT[sky.sites[p]]>=HP[sky.sites[p]]:
                    exposed[key].add(p)
    print('交叉检查' if extra else '原航线','共',total,'八机可拆目标数',
          [len(group) for group in exposed.values()],'各组最多投弹',list(planes.values()))
    return exposed


def main():
    import argparse
    from .breach_audit import Battle, Grid
    from .pipeline import verify_published
    from .simulation.ground import Corridor
    from .registry import lookup
    from .settings import OUTPUT_ROOT

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--chart',action='store_true',help='save the comparison under 新关卡/分析')
    parser.add_argument('--stress',action='store_true',help='vary formation spacing and first-hit delays')
    args = parser.parse_args()
    m,_,_ = verify_published(lookup(1,'rich-start'))
    pair = tuple(xy(u,v,m.w) for u,v in EAST_SHIPS)
    donors = (xy(134,83,m.w),xy(136,81,m.w))
    base = Airspace(m)
    single,double = place(base,pair,donors)
    road,grid = Corridor(m,2),Grid(m)
    results = []
    for targets in ((),single,double):
        sky = moved(base,donors[:len(targets)],targets)
        four = pair+targets+donors[len(targets):]
        print('东岸四舰',[uv(p,m.w) for p in four])
        print('损失至多两处防空后单机可投弹目标数',len({p for p,_,_ in sky.weak_points()}))
        results.append((four,losses(sky,four),losses(sky,four,extra=True)))
        if args.stress and targets in ((),double):
            for interval in (3,4,5):
                print('八机间隔',interval,'帧')
                model = replace(sky.model,interval=interval)
                for extra in (False,True):
                    groups = losses(sky,four,model=model,extra=extra)
                    print('各组合可拆目标并集',[uv(p,m.w) for p in sorted(set.union(*groups.values()))])
        if args.stress and targets==double:
            for delta in (dict(interval=12),dict(sam_delay=40),dict(sam_delay=60),
                          dict(flak_delay=50,sam_delay=50),dict(flak_delay=56,sam_delay=56)):
                print('双舰调位对照',delta)
                variation = losses(sky,four,model=replace(sky.model,**delta))
                print('各组合可拆目标并集',[uv(p,m.w) for p in sorted(set.union(*variation.values()))])
        battle = Battle(sky,road,grid)
        ships = list(four)
        while ships:
            target = max(ships,key=lambda p:sky.best(p,4,battle.lost)[0])
            attack = battle.strike(target,4)
            print('四机袭舰',uv(target,m.w),attack.route,attack.released,attack.remaining)
            ships.remove(target)
        print('追击可拆炮位',[uv(s.target,m.w) for s in battle.soften(2,12)])
        flank = Battle(sky,road,grid)
        flank.advance(10)
        print('地面先遣后可拆炮位',[uv(s.target,m.w) for s in flank.soften(2,12)])
    if args.chart:
        from .rendering.combat import screen_chart
        out = OUTPUT_ROOT/'分析'/'南湾东岸舰位对照.png'
        out.parent.mkdir(parents=True,exist_ok=True)
        screen_chart(m,results).save(out)
        print(out)


if __name__=='__main__':
    main()

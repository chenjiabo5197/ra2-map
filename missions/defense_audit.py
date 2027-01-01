"""Read-only, single-unit approach check for South Bay. Run with python -m missions.defense_audit."""
import argparse
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, replace
from itertools import combinations
from math import ceil, cos, dist, floor, sin, tau
from pathlib import Path
from tempfile import TemporaryDirectory

from ra2map.maplib import cell
from ra2map.render_minimap import center
from ra2map.terrain import box, xy
from .levels.grand_bay import GrandBay
from .levels.rich_start import WEST, EAST, NORTH, RichStart
from .pipeline import checked_generate, verify_published
from .registry import lookup
from .validators.common import flood, inspect_layout, sections, wide_track

# Unpromoted, uncharged weapons in the stock RA2 rules. Distances use raw XY cells.
GROUND = {'NALASR': 5.5, 'TESLA': 7, 'ATESLA': 8, 'GTGCAN': 15}
MIN_RANGE = {'GTGCAN': 3}
AIR = {'NAFLAK': 12, 'NASAM': 12}
TARGETS = {'NAREFN', 'NAWEAP', 'NANRCT', 'GAREFN', 'GAWEAP'}
LOAD = {'NAREFN': 50, 'NAWEAP': 25, 'NAHAND': 10, 'NATECH': 100,
        'NADEPT': 20, 'NARADR': 50, 'TESLA': 75, 'NAFLAK': 50,
        'GAREFN': 50, 'GAWEAP': 25, 'GAPILE': 10, 'GAAIRC': 50, 'GTGCAN': 100, 'NASAM': 50,
        'ATESLA': 75}


def disk(point, radius):
    x, y = point
    for i in range(ceil(x-radius), floor(x+radius)+1):
        for j in range(ceil(y-radius), floor(y+radius)+1):
            if (x-i)**2 + (y-j)**2 <= radius**2:
                yield i, j


def coverage(guns):
    return Counter(cell for point, radius in guns for cell in disk(point, radius))


def ground_coverage(towers, margin=0):
    """Count firing arcs, including the dead zone around each Grand Cannon."""
    return Counter(q for p,n in towers if n in GROUND for q in disk(p,GROUND[n]+margin)
                   if n not in MIN_RANGE or dist(p,q)>=MIN_RANGE[n])


def straight_hits(start, target, reach, guns):
    """Count distinct gun circles touched before the first possible shot on a direct flight."""
    length = dist(start, target)
    dx, dy = (b-a for a, b in zip(start, target))
    hits = 0
    for (x, y), radius in guns:
        x, y = x-start[0], y-start[1]
        t = 0 if length <= reach else min(1-reach/length, max(0, (x*dx+y*dy)/length**2))
        hits += (x-t*dx)**2 + (y-t*dy)**2 <= radius**2
    return hits


@dataclass
class Approach:
    peak: int
    path: list


def approaches(cells, start, targets, reach, cover):
    """Minimize peak simultaneous coverage, then distance. Omit unreachable targets."""
    if start not in cells:
        raise ValueError(f'blocked start {start}')
    pending = {key: set(disk(point, reach)) & cells for key, point in targets.items()}
    result = {}
    # Only cardinal steps. Stay on valid cells and never squeeze through diagonal gaps.
    for limit in sorted({0, *cover.values()}):
        if not pending:
            break
        if cover.get(start, 0) > limit:
            continue
        parent = {start: None}
        queue = deque([start])
        while queue:
            x, y = queue.popleft()
            for p in ((x-1,y), (x,y-1), (x+1,y), (x,y+1)):
                if p in cells and p not in parent and cover.get(p, 0) <= limit:
                    parent[p] = (x, y)
                    queue.append(p)
        # Dict iteration follows BFS distance. Recover only one witness for each target.
        for key, ends in list(pending.items()):
            if ends.isdisjoint(parent):
                continue
            p = next(p for p in parent if p in ends)
            path = []
            while p is not None:
                path.append(p)
                p = parent[p]
            result[key] = Approach(limit, path[::-1])
            del pending[key]
    return result


def audit(m, cls, margin=0):
    layout = inspect_layout(m, sections(m), cls)
    houses = {h+' House' for h in cls.enemy_countries}
    enemy = [(h, n, center(p,n)) for k,h,n,p,_ in m.objects if k=='Structures' and h in houses]
    targets = {(h,n,p): p for h,n,p in enemy if n in TARGETS}
    ground = ground_coverage(((p,n) for _,n,p in enemy), margin)
    flak = [(p, AIR[n]+margin) for _,n,p in enemy if n in AIR]
    airport, = [center(p,n) for k,h,n,p,_ in m.objects
                if k=='Structures' and n=='GAAIRC' and h==cls.player+' House']
    sky = {p for p in m.tiles if m.inside(p)}
    tank = approaches(layout.land, m.wp[6], targets, 5-margin, ground)
    flight = approaches(sky, tuple(map(round,airport)), targets, 6-margin, coverage(flak))
    direct = {key: straight_hits(airport, p, 6-margin, flak) for key,p in targets.items()}
    return tank, flight, direct


def power(m, cls, multiplier=1):
    """Per-house opening demand vs. supply, scaling just the fixed defenses."""
    for country in cls.enemy_countries:
        counts = Counter(n for k,h,n,_,_ in m.objects if k=='Structures' and h==country+' House')
        demand = sum(counts[n]*cost*(multiplier if n in GROUND or n in AIR else 1)
                     for n,cost in LOAD.items())
        yield country, demand, counts['NANRCT']*2000 + counts['NAPOWR']*150 + counts['GAPOWR']*200


# Recreate the original 53-tower input in a temporary directory for historical probes.
class BeforeFortification(RichStart):
    enemy_countries = (NORTH,WEST,EAST)
    economy_targets = (150000,160000,180000)
    reinforcements_at_start = ()
    rebuild_order = GrandBay.rebuild_order
    core_defenses = {}
    alarm_lines = GrandBay.alarm_lines
    alarm_origins = {}
    rallies = GrandBay.rallies
    # Keep the original 50,000 per house in the historical three-base comparison.
    production = replace(RichStart.production, credits=500, guards=GrandBay.production.guards, without_depots=())


# Two forward pairs per side, recorded in the same order as the earlier probe.
FRONTS = {
    WEST: ((39,77), (45,77), (46,70), (52,70)),
    EAST: ((129,77), (135,77), (126,70), (133,70)),
    NORTH: ((81,77), (87,77), (80,71), (86,71)),
}


def open_sites(m, cls, layout):
    original = cls()
    original.layout()
    sites = {p for p in layout.land-layout.occupied-m.overlay.keys()-original.protected
             if layout.coords[p][0].is_integer() and 13 <= layout.coords[p][1] <= 65
             and original.tiles[p]['index'] in (0,734)
             and all(q in layout.land for q in box(p[0]-1,p[1]-1,3,3))}
    sites.difference_update(map(cell, sections(m)('CellTags')))
    for x,y in m.wp.values():
        sites.difference_update(box(x-3,y-3,7,7))
    # Reserve a 5-cell-wide path out of each vehicle spawn before attempting any infill.
    wide = wide_track(layout.land)
    for origin,lo,hi in ((0,6,85), (3,79,161)):
        lane = {p for p in wide if lo <= layout.coords[p][0] <= hi and layout.coords[p][1] <= 114}
        route = approaches(lane, m.wp[origin], {origin+1: m.wp[origin+1]}, 0, {})
        for x,y in route[origin+1].path:
            sites.difference_update(box(x-2,y-2,5,5))
    return sites


def infill(pool, guns, targets, name, count):
    """Prefer poorly covered sectors at firing distance and three cells farther out."""
    ranges, reach = (AIR, 6) if name in AIR else (GROUND, 5)
    samples = [(x+r*cos(i*tau/24), y+r*sin(i*tau/24))
               for x,y in targets for r in (reach,reach+3) for i in range(24)]
    covered = [sum(dist(t,p) <= ranges[n] for n,p in guns if n in ranges) for t in samples]
    hits = {p: [i for i,t in enumerate(samples) if dist(t,p) <= ranges[name]] for p in pool}
    for _ in range(count):
        weights = [0.3**v for v in covered]
        p = max(pool, key=lambda q: sum(weights[i] for i in hits[q]))
        for i in hits[p]:
            covered[i] += 1
        pool[:] = [q for q in pool if dist(p,q)>2]
        yield p


def additions(m, cls, factor, *, fronts=True):
    """Hold powered tower counts constant between 3x and 10x. Vary only sentry density."""
    layout = inspect_layout(m, sections(m), cls)
    sites = open_sites(m, cls, layout)
    extra = []
    for side in (WEST, EAST, NORTH):
        pool = sorted(p for p in sites if cls.owner_at(NORTH,layout.coords[p][0]) == side)
        objects = [(n,center(p,n)) for k,h,n,p,_ in m.objects
                   if k=='Structures' and h==side+' House']
        targets = [p for n,p in objects if n in TARGETS]
        guns = [(n,p) for n,p in objects if n in GROUND or n in AIR]
        coils, flak = (10,15) if side==NORTH else (11,16)
        desired = {'NAFLAK':flak, 'TESLA':coils, 'NALASR':len(guns)*factor-coils-flak}
        fixed = [('TESLA',u,v) for u,v in FRONTS[side]] if fronts else []
        if side == NORTH:
            # Protect the southern approach to the refinery and the exposed
            # release cell beside the northern reactor in the 10x probe.
            fixed.extend([('NAFLAK',77,61),('NAFLAK',78,26)])
        extra.extend(fixed)
        guns.extend((n,xy(u,v,m.w)) for n,u,v in fixed)
        fixed_cells = {xy(u,v,m.w) for _,u,v in fixed}
        pool = [p for p in pool if p not in fixed_cells]
        for name, count in desired.items():
            needed = count - sum(n==name for n,p in guns)
            if needed < 0:
                raise ValueError(f'cannot keep existing {name} at {factor}x')
            for p in infill(pool, guns, targets, name, needed):
                guns.append((name,p))
                extra.append((name,*map(int,layout.coords[p])))
    return extra


def probe(spec, extra):
    class Trial(spec.cls):
        outposts = (*spec.cls.outposts, *extra)

    with TemporaryDirectory() as folder:
        m, _, _ = checked_generate(Path(folder)/spec.filename, Trial)
        return m


def cannon_losses(land, start, towers, base, cannons, limit=3):
    """Find reachable firing cells after any losses up to limit, including diagonal steps.

    A step requires removing every covering cannon and any gun occupying that cell.
    At a cell only minimal loss sets matter. Losing extra guns can only open paths.
    """
    costs = defaultdict(set)
    for p,cells in cannons.items():
        for q in cells | set(ground_coverage([(p,'GTGCAN')])):
            costs[q].add(p)
    open_land = land.union(*cannons.values()) - base.keys()
    costs = {q:frozenset(ps) for q,ps in costs.items()}
    empty = frozenset()
    initial = costs.get(start,empty)
    if start not in open_land or initial:
        raise ValueError("player gate inside enemy fire or blocked")
    reached = {start:[initial]}
    queue = deque([(start,initial)])
    while queue:
        (x,y),lost = queue.popleft()
        for q in box(x-1,y-1,3,3):
            if q not in open_land:
                continue
            visited = reached.get(q,())
            if empty in visited or lost in visited:
                continue
            need = lost | costs.get(q,empty)
            if len(need)>limit or any(prev<=need for prev in visited):
                continue
            reached[q] = [prev for prev in visited if not need<prev]+[need]
            queue.append((q,need))

    hits = defaultdict(set)
    for p in towers:
        for q in disk(p,10):
            for lost in reached.get(q,()):
                if p not in lost:
                    hits[lost].add(p)
    for count in range(1,limit+1):
        for lost in combinations(cannons,count):
            targets = set()
            for n in range(count+1):
                for subset in combinations(lost,n):
                    targets.update(hits.get(frozenset(subset),()))
            yield lost,len(targets.difference(lost))


def stress(data, cls):
    """Stationary towers only. Compare a breach, disabled powered defenses and standoff fire."""
    layout = inspect_layout(data, sections(data), cls)
    houses = {c+' House' for c in cls.enemy_countries}
    structures = [(h,n,center(p,n)) for k,h,n,p,_ in data.objects if k=='Structures' and h in houses]
    targets = [p for h,n,p in structures if n in TARGETS]
    towers = {p:(h,n) for h,n,p in structures if n in GROUND or n in AIR}
    start = data.wp[6]
    sky = {p for p in data.tiles if data.inside(p)}
    airport, = [center(p,n) for k,h,n,p,_ in data.objects
                if k=='Structures' and n=='GAAIRC' and h==cls.player+' House']

    def exposed(area, points, reach):
        return [p for p in points if not area.isdisjoint(disk(p,reach))]

    def scenario(offline=None, removed=()):
        active = {p:n for p,(h,n) in towers.items() if p not in removed
                  and (offline!=h or n=='NALASR')}
        land = layout.land.union(removed)
        flak = [(p,AIR[n]) for p,n in active.items() if n in AIR]
        clear = land-ground_coverage(active.items()).keys()
        safe = flood(clear, start)
        coils = ground_coverage((p,n) for p,n in active.items() if n=='TESLA')
        no_coils = flood(land-coils.keys(),start)
        aa = coverage(flak)
        no_flak = flood(sky-aa.keys(), tuple(map(round,airport)))
        flank = flood(clear,start,diagonal=True)
        metrics = dict(tank=len(exposed(safe,targets,5)), avoid_coils=len(exposed(no_coils,targets,5)),
                       prism=len(exposed(flank,towers.keys()-set(removed),10)),
                       air=len(exposed(no_flak,targets,6)),
                       direct=sum(straight_hits(airport,p,6,flak)==0 for p in targets),
                       exposed_flak=len(exposed(safe,[p for p,r in flak],5)))
        # Only count operational guns after a blackout, including those on the other grid.
        if offline and 'GTGCAN' in active.values():
            metrics['cannon_AA'] = min(aa[q] for p,n in active.items() if n=='GTGCAN'
                                       for q in disk(p,6) if q in sky)
        return metrics

    results = {'intact':scenario()}
    for country in cls.enemy_countries:
        results[country+' offline'] = scenario(country+' House')
    front = {xy(u,v,data.w) for pairs in FRONTS.values() for u,v in pairs}
    if not all(p in towers and towers[p][1]=='TESLA' for p in front):
        raise ValueError('forward coils do not match the breach scenarios')
    for country,sites in FRONTS.items():
        results[country+' breach'] = scenario(removed={xy(*sites[i],data.w) for i in (0,2)})
    flak = [(p,AIR[n]) for p,(_,n) in towers.items() if n in AIR]
    results['front direct AA'] = sorted(straight_hits(airport,p,6,flak) for p in front)
    # Include the AA network itself and the ordinary power plants in the bypass check.
    secondary = {(n,p):p for h,n,p in structures if n in ('NAPOWR','GAPOWR','TESLA','GTGCAN','ATESLA',*AIR)}
    air_cover = coverage(flak)
    routes = approaches(sky,tuple(map(round,airport)),secondary,6,air_cover)
    if routes.keys()!=secondary.keys():
        raise ValueError('unreachable air target')
    for name in sorted({n for n,p in secondary}):
        peaks = Counter(r.peak for (n,p),r in routes.items() if n==name)
        direct = [straight_hits(airport,p,6,flak) for n,p in secondary if n==name]
        # Count only simultaneous coverage at release, even for an aircraft that
        # arrives from the least defended bearing with no prior damage.
        minimum = min(air_cover[q] for n,p in secondary if n==name for q in disk(p,6) if q in sky)
        results[name] = dict(total=len(direct),uncovered=peaks[0],single=peaks[1],
                             min_direct=min(direct),min_release=minimum)
    sec = sections(data)
    names = {f'Intercept {wp} 1' for wp in (14,15,17)}
    tags = {tag for tag,row in sec('Tags').items() if row.split(',')[1] in names}
    if len(tags)!=3:
        raise ValueError('missing road alarms')
    outer = {cell(p) for p,tag in sec('CellTags').items() if tag in tags}
    ground = ground_coverage((p,n) for p,(_,n) in towers.items())
    # One opening shot, no chained destruction or assumption about actual damage.
    for label,area in [('before road alarm',layout.land-outer), ('after road alarm',layout.land)]:
        safe = flood(area-ground.keys(),start)
        results['prism '+label] = Counter(towers[p][1] for p in exposed(safe,towers,10))
    cannons = {center(p,n):set(box(*p,2,2)) for k,h,n,p,_ in data.objects
               if k=='Structures' and h in houses and n=='GTGCAN'}
    if cannons:
        # Losing power leaves the guns in place. Destroying a gun opens its foundation.
        base = ground_coverage((p,n) for p,(_,n) in towers.items() if p not in cannons)
        safe = flood(layout.land-base.keys(),start)
        results['prism cannons offline'] = Counter(towers[p][1] for p in exposed(safe,towers,10))
        losses = {size:Counter() for size in (1,2,3)}
        for lost,total in cannon_losses(layout.land,start,towers,base,cannons):
            losses[len(lost)][total] += 1
        for size,stats in losses.items():
            results[f'prism loss {size}'] = dict(tested=stats.total(),breaches=stats.total()-stats[0],
                                                 worst=max(stats,default=0))
        arcs = {p:set(ground_coverage([(p,'GTGCAN')])) for p in cannons}
        aim = {p:set(disk(p,10)) for p in towers}
        results['uncovered blind cells'] = sum(1 for p in cannons for q in disk(p,MIN_RANGE['GTGCAN'])
                                                if q in layout.land and not ground[q])
        # Sensitivity only. Sight and weapon range need not be the same in a live game.
        caps = {}
        for radius in range(10,16):
            cells = layout.land-base.keys()
            for p,arc in arcs.items():
                cells.difference_update(q for q in arc if dist(p,q)<=radius)
            safe = flood(cells,start,diagonal=True)
            caps[radius] = sum(not safe.isdisjoint(area) for area in aim.values())
        results['prism vs capped cannon range'] = caps
        conservative = ground_coverage(((p,n) for p,(_,n) in towers.items()),-1)
        safe = flood(layout.land-conservative.keys(),start,diagonal=True)
        results['prism range 11 vs reduced defenses'] = Counter(towers[p][1] for p in exposed(safe,towers,11))
    return results


def report(data, cls, margin):
    print('Opening demand / supply', *power(data, cls))
    tank, flight, direct = audit(data, cls, margin)
    print(f'Margin {margin} | tank peak | free flight peak | straight flight guns (- = no route)')
    for key in sorted(direct):
        print(*key, *(r[key].peak if key in r else '-' for r in (tank,flight)), direct[key])
    print('Zero coverage (tank, free flight, direct) / targets:',
          *(sum(r.peak==0 for r in table.values()) for table in (tank,flight)),
          sum(v==0 for v in direct.values()), '/', len(direct))
    land = inspect_layout(data, sections(data), cls).land
    coils = coverage((p, GROUND['TESLA']+margin) for k,h,n,p,_ in data.objects
                     if k=='Structures' and n=='TESLA' and h in {c+' House' for c in cls.enemy_countries})
    routes = approaches(land, data.wp[6], {k:k[2] for k in direct}, 5-margin, coils)
    print('Avoid all coils:', sum(r.peak==0 for r in routes.values()),
          '| Reach with peak ground coverage below two:', sum(r.peak<2 for r in tank.values()),
          '| Direct flights touching fewer than five AA guns:', sum(v<5 for v in direct.values()))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compare', action='store_true', help='compare the old release and historical probes')
    parser.add_argument('--stress', action='store_true', help='test breaches, power cuts and prism range')
    parser.add_argument('--margin', type=int, choices=(-1,0,1), default=0,
                        help='add to tower ranges and subtract from attacker ranges')
    args = parser.parse_args()
    spec = lookup(1, 'rich-start')
    data, _, _ = verify_published(spec)
    print('Published map')
    report(data, spec.cls, args.margin)
    if args.stress:
        if args.margin:
            parser.error('--stress uses nominal range only')
        for name,measure in stress(data,spec.cls).items():
            print(name,measure)
    if args.compare:
        spec = replace(spec, cls=BeforeFortification)
        data = probe(spec, [])
        print('Original layout')
        report(data,spec.cls,args.margin)
        print('10x unchanged proportions, demand / supply', *power(data, spec.cls, 10))
        for factor,fronts in ((3,True),(10,False),(10,True)):
            print(f'{factor}x experimental layout, forward coils: {fronts}')
            extra = additions(data, spec.cls, factor, fronts=fronts)
            report(probe(spec, extra), spec.cls, args.margin)

"""Read-only, single-unit approach check for South Bay. Run with python -m missions.defense_audit."""
import argparse
from dataclasses import replace
from math import cos, dist, sin, tau
from pathlib import Path
from tempfile import TemporaryDirectory

from ra2map.maplib import cell
from ra2map.render_minimap import center
from ra2map.terrain import box, xy
from .levels.grand_bay import GrandBay
from .levels.rich_start import WEST, EAST, NORTH, RichStart
from .pipeline import checked_generate, verify_published
from .registry import bay_keys, lookup
from .validators.common import inspect_layout, sections, wide_track

from missions.simulation.defense import (
    FRONTS, GROUND, MIN_RANGE, AIR, TARGETS, LOAD, disk, coverage, ground_coverage, straight_hits,
    Approach, approaches, audit, power, cannon_losses, stress,
)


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
    parser.add_argument('--variant',choices=bay_keys(),default='rich-start')
    args = parser.parse_args()
    if args.compare and args.variant!='rich-start':
        parser.error('--compare uses the historical rich-start layouts')
    spec = lookup(1,args.variant)
    data, _, _ = verify_published(spec)
    print('Published map',spec.key)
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

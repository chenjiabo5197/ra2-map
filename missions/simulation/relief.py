"""南湾西岸两队的路线与重工排期。只读成品，不推断引擎选敌或战果。"""
from collections import Counter
from itertools import product
from math import dist
from statistics import median

from missions.levels.bay_push import RichSectorPush
from missions.levels.rich_start import EAST, WEST
from missions.pipeline import verify_published
from missions.registry import bay_keys, lookup
from missions.validators.common import inspect_layout, sections
from .combined_arms import V3_PAIRS
from .factories import FRAMES, PAIRS, factories, production_queue
from .ground import patrol_cycle, route
from .orders import read_orders


def loops(m,cls):
    """Count the cells visited per frame, including the return to the first stop."""
    layout = inspect_layout(m,sections(m),cls)
    clear = layout.land-layout.occupied
    paths = (cls.intercept_routes[14],cls.perimeter_patrols[14].route)
    return clear,tuple(Counter(patrol_cycle(clear,tuple(m.wp[i] for i in path))) for path in paths)


def separation(first,second,radius=6):
    """Independent start phases, not a probability of hitting or even seeing an enemy."""
    close = 0
    maximum = 0
    for (p,a),(q,b) in product(first.items(),second.items()):
        d = dist(p,q)
        maximum = max(maximum,d)
        if d<=radius:
            close += a*b
    return maximum,close/(first.total()*second.total()),len(first.keys() & second.keys())


def approach_gap(m,cls,clear,speed=.085):
    """Hypothesis using the first guard steps in 192157, not a fresh engine replay.

    Follow the old approach to the first post, then walk the additional leg.
    Positive values mean the second patrol is later. Combat may interrupt either.
    """
    stage,hold = cls.intercept_staging[14]
    def travel(a,b):
        cells = route(clear,a,b,0)
        return round(sum(dist(p,q) for p,q in zip(cells,cells[1:]))/speed)
    front = m.wp[cls.intercept_routes[14][0]]
    road = m.wp[cls.perimeter_patrols[14].route[0]]
    # The recorded arrival was at the old post (124,219). Moving the stop
    # changes both legs. Do not give the new route a free trip to its first stop.
    first = 94793+travel((124,219),m.wp[stage])+travel(m.wp[stage],front)
    second = 96894+travel((133,214),road)
    return second-first,second-first-hold*FRAMES


def pressure(m,cls):
    """All 720 possible offsets of the breach across the repeating coastal schedule."""
    for tick in range(5760,6480):
        groups = factories(read_orders(m,cls,600,breaches={14:tick}))
        def finish(house,pairs):
            queue = production_queue(groups[house],tick+720,True,pairs=pairs)
            return {o.name:end-tick*FRAMES for o,_,_,end in queue
                    if o.name in ('Intercept 14','Perimeter patrol 14','Counter raid 14')}
        west = finish(WEST,PAIRS)
        yield (west['Perimeter patrol 14']-west['Intercept 14'],
               finish(EAST,PAIRS)['Counter raid 14'],finish(EAST,V3_PAIRS)['Counter raid 14'])


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--variant',choices=bay_keys(RichSectorPush),default='rich-sector-relief')
    spec = lookup(1,parser.parse_args().variant)
    m,_,_ = verify_published(spec)
    clear,cycles = loops(m,spec.cls)
    maximum,near,shared = separation(*cycles)
    print(f'西岸两条路线最远 {maximum:.1f} 格，独立相位相距 6 格内占 {near:.1%}，共用 {shared} 格')
    if 14 in spec.cls.intercept_staging:
        guard = next(g for g in spec.cls.production.guards if g.name=='West armor post 3')
        standing = Counter(patrol_cycle(clear,tuple(m.wp[i] for i in (guard.destination,*guard.via))))
        stage,_ = spec.cls.intercept_staging[14]
        for label,cells in (('首次警戒',{m.wp[stage]:1}),('前沿巡逻',cycles[0]),('侧翼巡逻',cycles[1])):
            far,close,overlap = separation(standing,Counter(cells))
            print(f'第三常备队与{label}最远 {far:.1f} 格，相距 6 格内占 {close:.1%}，共用 {overlap} 格')
        for speed in (.065,.085,.105):
            print('按旧局首岗时间外推，格/帧',speed,'直接前出和警戒后前出的抵达时差',*approach_gap(m,spec.cls,clear,speed))
    print('双厂逐单新造，不含招募、战损、争抢优先级和行军。时差及等候均按帧。')
    for name,values in zip(('西岸两队造齐时差','东岸串行 V3','东岸成对 V3'),zip(*pressure(m,spec.cls))):
        print(name,'样本数',len(values),'最小、中位、最大',min(values),median(values),max(values))


if __name__=='__main__':
    main()

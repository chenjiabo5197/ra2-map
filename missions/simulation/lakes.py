"""Static South Bay naval contacts. Never infer kills or orders from range alone."""
from collections import Counter
from math import dist, hypot

from ra2map.terrain import box
from .air import AA, contact_segments, network
from .fleet import Screen, clear_water, simultaneous


# RA2-20270102-192157-343765. Observations only, never inputs to the layout.
TRANSFERS = (
    ('DEST 98240', ((12.5,74.5),(13.5,74.5),(13,75),(13,74),(14,74),(12.5,73.5),(13.5,73.5))),
    ('CARRIER 108590', ((12,68),(11,68),(13,68),(12,67),(12,69),
                        (11.5,67.5),(11.5,68.5),(12.5,67.5),(12.5,68.5))),
    ('DEST 117466', ((22,72),(21.5,71.5))),
)


def contacts(screen, lake, radius=7, lost=()):
    """Separate torpedo and destroyer gun contacts. Ignore pursuit and sonar sharing."""
    ships = (screen.guards['DEST'] & lake).difference(lost)
    return {p:((screen.contacts(p,radius) & lake).difference(lost),
               {q for q in ships if q!=p and dist(p,q)<=8 and clear_water(p,q,lake)})
            for p in lake}


def matches(links, cells):
    """Independent targets per weapon class. The two counts cannot be added."""
    return tuple(simultaneous([links[p][i] for p in cells]) for i in range(2))


def fleet_positions(available):
    for x,y in available:
        cells = tuple(box(x-1,y-1,3,3))
        if available.issuperset(cells):
            yield (x,y),cells


def landings(screen, lake, radius=7, lost=()):
    """Reopen cleared squares after a loss, even if the original formation did not fit."""
    available = lake & screen.free.union(lost)
    links = contacts(screen,lake,radius,lost)
    for p,cells in fleet_positions(available):
        yield p,matches(links,cells)


def protection(screen, lake):
    """Scorpions covering the entire 3-cell ASW release circle around each sub."""
    ships = screen.guards['HYD'] & lake
    return {p:{q for q in ships if dist(p,q)+3<=AA['HYD']} for p in screen.guards['SUB'] & lake}


def carrier_tracks(screen, lake, targets, starts=None):
    """Local AA intervals before release. Keep short and immediate releases in the sample."""
    ships = {p:n for n in ('AEGIS','HYD') for p in screen.guards[n] & lake}
    available = screen.free & lake
    if starts is not None:
        available.intersection_update(starts)
    for p in available:
        for target in targets:
            length = dist(p,target)
            if length>25:
                continue
            aegis,hyd = 0,{}
            if length>=11:
                for q,n,start,end in contact_segments((p,target),ships,5):
                    if end-start>=6:
                        if n=='AEGIS':
                            aegis += 1
                        else:
                            hyd[q] = start,end
            yield p,target,aegis,hyd


def carrier_runs(screen, lake, targets):
    """Ships with six cells of contact each, even on separate parts of a flight."""
    for p,target,aegis,hyd in carrier_tracks(screen,lake,targets):
        yield p,target,aegis,len(hyd)


def overlap(intervals):
    """Most escorts covering the same six cells of pre-release flight."""
    spans = list(intervals)
    return max((sum(a<=start and end-start>=6 for a,end in spans)
                for start,_ in spans),default=0)


def hull_distance(q, p, formation):
    if not formation:
        return dist(p,q)
    # The center launches, but any of the nine hulls may draw surface fire.
    return hypot(max(0,abs(p[0]-q[0])-1),max(0,abs(p[1]-q[1])-1))


def route_stats(screen, lake, targets, starts=None, *, formation=False):
    """Stress surface distraction and one escort loss. No assumed automatic target switching."""
    counts = Counter()
    if formation:
        free = screen.free & lake
        starts = {p for p,_ in fleet_positions(free if starts is None else starts & free)}
    for p,target,aegis,hyd in carrier_tracks(screen,lake,targets,starts):
        counts['routes'] += 1
        counts['short'] += dist(p,target)<11
        counts['instant'] += dist(p,target)<=5
        counts['no_navy'] += not aegis and not hyd
        counts['no_hyd'] += not hyd
        counts['pairs'] += len(hyd)>=2
        # A ship close enough to shoot a hull may ignore the Hornets. Test
        # the surface range and a one-cell margin, independently of Aegis.
        far = [(distance,span) for q,span in hyd.items()
               if (distance:=hull_distance(q,p,formation))>5]
        counts['distant'] += len(far)>=2
        shared = overlap(span for _,span in far)
        counts['simultaneous'] += shared>=2
        counts['after_loss'] += shared>=3
        counts['buffered'] += overlap(span for distance,span in far if distance>6)>=2
    return counts


def comparison(before, after):
    """Pair identical launches and targets across two exported maps, lake by lake."""
    old,new = Screen(before),Screen(after)
    common = old.free & new.free
    def guns_on(m):
        return {p for p,n in network(m).items() if n=='GTGCAN'}
    guns = guns_on(before) & guns_on(after)
    cruisers = old.guards['AEGIS'] & new.guards['AEGIS'] & set.union(*new.lakes)
    for name,targets,group in (('guns',guns,False),('fleet',guns,True),('cruisers',cruisers,False)):
        for i,(a,b) in enumerate(zip(old.lakes,new.lakes),1):
            starts = common & a & b
            yield name,i,tuple(route_stats(s,lake,targets,starts,formation=group)
                               for s,lake in ((old,a),(new,b)))


def waves(screen):
    """Compare fresh defenses to losing every local gun and sub reaching the prior waves."""
    west = screen.lakes[0]
    links = contacts(screen,west)
    lost = set()
    for wave,points in TRANSFERS:
        cells = tuple(map(screen.raw,points))
        remaining = contacts(screen,west,lost=lost)
        blocked = sum(p not in screen.free for p in cells)
        yield wave,blocked,matches(links,cells),matches(remaining,cells)
        for p in cells:
            lost.update(*links[p])


def eagle_report(m, screen):
    """Rerun the same approaches without the lake Scorpions, keeping the shore fixed."""
    from .air import front, losses, raids, ranking
    sites = network(m)
    targets = front(m,sites)
    inner = screen.guards['HYD'] & set.union(*screen.lakes)
    outer = screen.outer | (screen.guards['HYD']-inner)
    for name,lost in (('intact',set()),('bays lost',outer),('bays and all cruisers lost',outer | screen.guards['AEGIS'])):
        for erase in (True,False):
            remove = lost | inner if erase else lost
            runs = [r for alt in (False,True) for r in raids(m,sites,targets=targets,sizes=(8,16),
                                                             lost=remove,alternate=alt)]
            print(name,'lake Scorpions',0 if erase else len(inner),'runs',len(runs),
                  'five releases per lane at 8 and 16',[losses(m,ranking(runs,i)) for i in range(2)])


def report(m, *, air=False):
    screen = Screen(m)
    guns = [p for p,n in network(m).items() if n=='GTGCAN']
    mobile = {p for _,_,n,p,row in m.objects if n=='SUB' and row[6]=='Area Guard'}
    for i,lake in enumerate(screen.lakes,1):
        print('lake',i,'Scorpions covering ASW release circle',Counter(map(len,protection(screen,lake).values())))
        links = contacts(screen,lake)
        lone = {p for p in lake & screen.free if not any(links[p])}
        print('unopposed individual cells / with a gun in range',len(lone),
              sum(any(dist(p,t)<=25 for t in guns) for p in lone))
        for radius,lost in ((7,set()),(6,set()),(7,mobile),(6,mobile)):
            counts = Counter(pair for _,pair in landings(screen,lake,radius,lost))
            print('radius',radius,'away',len(lake & lost),'open / no sub / two+ subs / both / neither',
                  sum(counts.values()),sum(k for (s,d),k in counts.items() if not s),
                  sum(k for (s,d),k in counts.items() if s>=2),sum(k for (s,d),k in counts.items() if s and d),
                  counts[0,0])
        runs = route_stats(screen,lake,guns)
        print('gun routes / no sustained naval cover / same after Aegis loss / two or more Scorpions',
              runs['routes'],runs['no_navy'],runs['no_hyd'],runs['pairs'])
        print('pairs beyond 5 / simultaneous / still paired after one loss / simultaneous beyond 6',
              runs['distant'],runs['simultaneous'],runs['after_loss'],runs['buffered'])
        print('under 6 cells of flight / already within release range',runs['short'],runs['instant'])
        exposed = Counter(p for p in lone for gun in guns if dist(p,gun)<=5)
        print('immediate releases out of surface contact, cells / routes',len(exposed),sum(exposed.values()))
    for wave,blocked,fresh,remaining in waves(screen):
        print(wave,'obstructed',blocked,'subs / destroyers, fresh',fresh,'after prior losses',remaining)
    if air:
        eagle_report(m,screen)


if __name__=='__main__':
    import argparse
    from missions.pipeline import verify_published
    from missions.registry import bay_keys, lookup
    from missions.levels.rich_defense import RichDefense
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--variant',choices=bay_keys(RichDefense),default='rich-sector-lakes')
    parser.add_argument('--compare',choices=bay_keys(RichDefense),help='baseline for matched routes')
    parser.add_argument('--air',action='store_true',help='compare Eagle access after losing the bay fleets')
    args = parser.parse_args()
    current = verify_published(lookup(1,args.variant))[0]
    report(current,air=args.air)
    if args.compare:
        baseline = verify_published(lookup(1,args.compare))[0]
        for name,i,(a,b) in comparison(baseline,current):
            print(name,i,'shared routes',a['routes'],'simultaneous / after loss / beyond 6',
                  *((row['simultaneous'],row['after_loss'],row['buffered']) for row in (a,b)))

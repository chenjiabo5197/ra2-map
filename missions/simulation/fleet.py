"""South Bay opening contacts, patrol clearance and naval AA snapshots in raw cells.

No simulation of ship AI, pursuit, hits or actual sinkings. --response tests
air access with assumed losses and a patrol at one stop at a time.
"""
from collections import Counter
from math import dist

from ra2map.naval import YARDS as YARD_TYPES, open_water
from ra2map.terrain import box, uv, xy
from missions.validators.common import flood, require

# RA2-20270102-015350-470397. UV positions, not object IDs or engine events.
# Last observed cell while targeting each of the 20 outer Aegis cruisers.
# Two engagements used the same cell. Count both, not two distinct positions.
DOLPHINS = (
    (90,118), (96,116), (97,116), (106,117), (111,112), (116,112),
    (131,114), (135.5,114.5), (153,116), (74.5,118.5), (74.5,118.5),
    (72.5,117.5), (68.5,116.5), (63.5,116.5), (49.5,114.5), (46,116),
    (36.5,112.5), (34,112), (26.5,111.5), (12.5,115.5),
)
# Same order before and after each abrupt change to the disconnected lake.
TRANSFERS = (
    (((48.5,121.5),(49.5,121.5),(49,122),(49,121),(48.5,120.5)),
     ((11.5,71.5),(12.5,71.5),(12,72),(12,71),(11.5,70.5))),
    (((48.5,122.5),(48,122),(48.5,121.5),(49,123)),
     ((9,77),(8.5,76.5),(9,76),(9.5,77.5))),
)
YARDS = ((71.5,120.5),(95.5,120.5))
OUTLETS = ((73.5,122.5),(69.5,122.5),(97,123),(97.5,122.5))
LAKES = ((12,72),(65,80),(101,80),(148,75))


def clear_water(p,q,water):
    """Sample the straight segment at cell intervals. Reject any intervening land."""
    x,y = p
    dx,dy = q[0]-x,q[1]-y
    n = max(abs(dx),abs(dy))
    return all((round(x+i*dx/n),round(y+i*dy/n)) in water for i in range(1,n))


def simultaneous(links):
    """Maximum distinct targets with a different submarine available for each."""
    assigned = {}
    def assign(i,seen):
        for sub in links[i]:
            if sub in seen:
                continue
            seen.add(sub)
            if sub not in assigned or assign(assigned[sub],seen):
                assigned[sub] = i
                return True
        return False
    return sum(assign(i,set()) for i in range(len(links)))


class Screen:
    def __init__(self,m):
        self.width = m.w
        self.sea = {p for p in m.tiles if m.inside(p) and open_water(m.tiles,p)}
        self.yards = [(h,p) for _,h,n,p,_ in m.objects if n in YARD_TYPES]
        for _,p in self.yards:
            self.sea.difference_update(box(*p,4,4))
        self.lakes = [flood(self.sea,self.raw(q)) for q in LAKES]
        self.guards = {n:{p for _,h,name,p,_ in m.objects if name==n and h!='Alliance House'}
                       for n in ('SUB','DEST','AEGIS','HYD')}
        self.home = {p for _,h,n,p,_ in m.objects if h=='Alliance House'}
        self.outer = {p for p in self.guards['AEGIS'] if uv(p,m.w)[1]>=110}
        self.west = {p for p in self.outer if uv(p,m.w)[0]<m.w/2}
        self.free = self.sea-set.union(*self.guards.values())

    def raw(self,q):
        return tuple(map(int,xy(*q,self.width)))

    def contacts(self,p,radius=7):
        return {q for q in self.guards['SUB'] if p!=q and dist(p,q)<=radius and clear_water(p,q,self.sea)}

    def sensors(self,p,radius=8):
        return sum(dist(p,q)<=radius for q in self.guards['DEST'])

    def close_cover(self):
        """Count independent escorts near each asset, not shots at an attacker."""
        return {p:(self.sensors(p),len(self.contacts(p))) for p in self.outer}

    def approaches(self, *, sensor=8, reach=6, diagonal=False, lost=()):
        """Reachable firing cells per cruiser before any pursuit. No automatic decloak."""
        destroyers = self.guards['DEST'].difference(lost)
        subs = self.guards['SUB'].difference(lost)
        safe = {p for p in self.free.union(lost) if not any(dist(p,q)<=sensor for q in destroyers)
                and not any(dist(p,q)<=4 for q in subs)}
        reached = set()
        for start in map(self.raw,OUTLETS):
            if start in safe and start not in reached:
                reached.update(flood(safe,start,diagonal=diagonal))
        result = {}
        for target in self.outer.difference(lost):
            cells = {p for p in reached if dist(p,target)<=reach and clear_water(p,target,self.sea)}
            if cells:
                result[target] = cells
        return result

    def patrols(self,m,cls):
        """Check launch and return with the other ships still in their opening cells."""
        from missions.simulation.ground import route
        from missions.validators.common import around
        lane = {p for p in self.free if set(box(p[0]-1,p[1]-1,3,3))<=self.free}
        ports = {p for q in YARDS for p in box(*self.raw(q),4,4)} | set(map(self.raw,OUTLETS))
        for order in cls.production.guards:
            if order.factory!='NAYARD':
                continue
            owner = cls.command_for(order.rally)
            yard, = [p for h,p in self.yards if h==owner+' House']
            stops = [m.wp[i] for i in (order.destination,*order.via)]
            require(all(set(box(x-2,y-2,5,5))<=self.free for x,y in stops),'crowded naval stop')
            accessible = flood(lane,stops[0])
            rim = {q for p in box(*yard,4,4) for q in around(p) if q in self.sea}
            require(rim and all(any(q in accessible for q in around(p)) for p in rim)
                    and set(stops)<=accessible,'blocked naval patrol')
            bay = flood(self.sea,stops[0])
            expected = bay & self.outer
            if getattr(cls,'escort_alarm',False):
                expected = bay & set.union(*self.guards.values())
                require(order.needs_shipyard and order.needs_radar and not order.reinforce,
                        'unsafe naval production after loss of a prerequisite')
            require({self.raw((u,v)) for _,_,u,v in order.on_attack}==expected,
                    'alarm must cover exactly the assigned local ships')
            path = []
            for start,end in zip(stops,stops[1:]+stops[:1]):
                path.extend(route(lane,start,end,0)[:-1])
            require(all(dist(p,q)>9 for p in path for q in ports),'patrol too close to southern ports')
            yield owner,stops,path,bay & self.outer

    def landing_options(self,lake,radius=7,*,contacts=None):
        """Contacts at each free center and whether any cell in the 3x3 area is exposed."""
        occupied = set.union(*self.guards.values())
        if contacts is None:
            contacts = {p:len(self.contacts(p,radius)) for p in lake}
        for p in lake:
            patch = tuple(box(p[0]-1,p[1]-1,3,3))
            if all(q in lake and q not in occupied for q in patch):
                yield p,contacts[p],any(contacts[q] for q in patch)

    def lake_counts(self,radius=7):
        # Count all water, even occupied squares, as possible attack positions.
        # Only count 3x3 landing centers with all nine cells initially free.
        all_cells,centers = Counter(),Counter()
        for lake in self.lakes:
            counts = {p:len(self.contacts(p,radius)) for p in lake}
            all_cells.update(counts.values())
            centers.update(n for _,n,_ in self.landing_options(lake,radius,contacts=counts))
        return all_cells,centers

    def approach_counts(self,radius=8):
        # Union, so a cell shared by adjacent cruisers is counted once.
        approaches = {p for p in self.sea if any(dist(p,q)<=6 for q in self.outer)}
        return Counter(self.sensors(p,radius) for p in approaches)


def verify_screen(m,cls=None):
    screen = Screen(m)
    extra = screen.guards['SUB'] | screen.guards['DEST'] | screen.guards['HYD']
    require(len(screen.outer)==20 and len(screen.guards['AEGIS'])==65,'changed cruiser deployment')
    require(all(dist(p,q)>9 for p in extra for q in map(screen.raw,YARDS))
            and all(dist(p,q)>10 for p in extra for q in screen.home),'guards too close to the player')
    ports = {p for x,y in map(screen.raw,YARDS) for p in box(x,y,4,4)}
    ports.update(map(screen.raw,OUTLETS))
    require(ports<=screen.sea and all(dist(p,q)>8 for p in extra for q in ports),
            'naval guard covers a recorded shipyard or exit')
    require(len(set.union(*screen.lakes))==sum(map(len,screen.lakes)),'inner lakes unexpectedly joined')
    if cls:
        attached = {p for _,_,n,p,row in m.objects if n in screen.guards and row[7]!='None'}
        expected = {screen.raw((u,v)) for g in cls.production.guards if g.factory=='NAYARD'
                    for _,_,u,v in g.on_attack}
        require(attached==expected,'unexpected naval alarm attachments')
    # Require support for the defended assets. Specific historic player
    # coordinates are descriptive evidence only, never build requirements.
    for lake in screen.lakes:
        require(any(screen.contacts(p) for p in lake & screen.guards['AEGIS']),
                'inner lake cruisers lack support')
    for port in YARDS:
        bay = flood(screen.sea,screen.raw(port))
        require(any(screen.sensors(p) for p in bay & screen.outer),
                'outer cruisers lack sonar support')
    if cls and getattr(cls,'shipyards',None):
        responses = list(screen.patrols(m,cls))
        require(len(screen.yards)==len(responses)==len(cls.shipyards) and
                {o for o,*_ in responses}==set(cls.shipyards),'missing local naval response')
        require(cls.mobile_subs<={uv(p,m.w) for p in screen.guards['SUB']},'missing mobile submarine')


def air_options(m, lost, *, alternate=False, sizes=(1,8,16)):
    """Best releases per gun across the sampled routes, after a naval loss."""
    from .air import front, network, raids, ranking
    sites = network(m)
    guns = front(m,sites)
    runs = [r for shifted in ((False,True) if alternate else (False,))
            for r in raids(m,sites,sizes=sizes,targets=guns,lost=lost,alternate=shifted)]
    return {size:ranking(runs,i) for i,size in enumerate(sizes)}


def paired_screen(m,scenarios):
    """Eight-plane snapshot per gun. Reuse identical contacts across naval scenarios."""
    from .air import AA, AirModel, approaches, front, network, through, windows
    from missions.levels.rich_start import RichStart
    from ra2map.render_minimap import center
    sites = network(m)
    airport, = [center(p,n) for _,h,n,p,_ in m.objects
                if h==RichStart.player+' House' and n=='GAAIRC']
    batteries = {p:n for p,n in sites.items() if n in AA}
    mobile = {p:'HYD' for _,ships in scenarios.values() for p in ships}
    require(batteries.keys().isdisjoint(mobile),'overlapping air defenses')
    model = AirModel()
    scores = {key:Counter() for key in scenarios}
    for target in front(m,sites):
        for shifted in (False,True):
            for _,path in approaches(m,airport,target,shifted):
                fixed = list(windows(path,batteries,model))
                extra = list(windows(path,mobile,model))
                ships_in_range = {p for p,n,*_ in fixed if n in ('AEGIS','HYD')}
                present = {p for p,*_ in extra}
                cache = {}
                for key,(lost,ships) in scenarios.items():
                    remove = frozenset(ships_in_range & lost)
                    add = frozenset(present & ships)
                    if (remove,add) not in cache:
                        active = fixed+[row for row in extra if row[0] in add]
                        cache[remove,add] = through(active,8,model,remove)
                    scores[key][target] = max(scores[key][target],cache[remove,add])
    return scores


def response_report(m,cls):
    """Separate the initial approach, assumed damage, and delayed shipyard response."""
    from .air import losses
    screen = Screen(m)
    approaches = screen.approaches()
    short = screen.approaches(reach=5)
    wide = screen.approaches(diagonal=True,sensor=7)
    cover = screen.close_cover()
    print('outer Aegis near both a destroyer and a submarine',
          sum(d>0 and s>0 for d,s in cover.values()),'/',len(cover))
    for label,shots in [('opening',approaches),('weaker sonar + diagonals',wide)]:
        print(label,'accessible cruisers / target-cell pairs',len(shots),sum(map(len,shots.values())))

    scenarios = {'intact':(set(),set())}
    # Removing the two bay fleets must not also sink the ships in isolated lakes.
    scorpions = screen.guards['HYD'].difference(*screen.lakes)
    if scorpions:
        scenarios['both bays, accessible Aegis lost'] = set(approaches),set()
        scenarios['both bays, outer Aegis lost'] = screen.outer,set()
        scenarios['both bays, outer Aegis and standing Scorpions lost'] = screen.outer | scorpions,set()
    for owner,stops,path,cruisers in screen.patrols(m,cls):
        exposed = cruisers & approaches.keys()
        print(owner,'outer cruisers',len(cruisers),'accessible at 6 / 5 / weaker sonar + diagonals',
              len(exposed),len(cruisers & short.keys()),len(cruisers & wide.keys()))
        bay = flood(screen.sea,stops[0])
        counts = Counter(len(cruisers & screen.approaches(lost={p}).keys())
                         for p in screen.guards['DEST'] & bay)
        print('one destroyer removed, accessible count: cases',dict(sorted(counts.items())))
        # In the recorded east opening the player neutralized a sub and a
        # destroyer first. Remove the closest sub to each candidate destroyer
        # in turn, freeing both cells. Never carry these losses to the next bay.
        subs = screen.guards['SUB'] & bay
        if subs:
            pairs = [{p,min(subs,key=lambda q:(dist(p,q),q))} for p in screen.guards['DEST'] & bay]
            counts = Counter(len(cruisers & screen.approaches(lost=pair).keys()) for pair in pairs)
            print('destroyer + nearest submarine removed, accessible count: cases',dict(sorted(counts.items())))
        supported = {c for c in cruisers if any(dist(p,c)<=7 and clear_water(p,c,screen.sea) for p in path)}
        print('route steps',len(path),'cruisers with potential torpedo support',len(supported))
        for label,lost in (('accessible',exposed),('patrol area',supported),('all local naval AA',cruisers | (scorpions & bay))):
            name = f'{owner} {label} -{len(lost)}'
            scenarios[name] = lost,set()
            for x,y in stops:
                # Alternative stationary formations. Do not sum different stops.
                stop = f'{name} at {uv((x,y),m.w)}'
                scenarios[stop+' single'] = lost,{(x,y)}
                scenarios[stop+' pair X'] = lost,{(x-1,y),(x+1,y)}
                scenarios[stop+' pair Y'] = lost,{(x,y-1),(x,y+1)}
    print('eight Eagles, five releases by lane, each gun evaluated separately')
    for label,scores in paired_screen(m,scenarios).items():
        print(label,losses(m,scores))


def report(m, *, air=False):
    screen = Screen(m)
    print('guards', {name:len(ps) for name,ps in screen.guards.items()})
    for i,lake in enumerate(screen.lakes,1):
        options = list(screen.landing_options(lake))
        print('lake',i,'unexposed 3x3 areas',sum(not exposed for _,_,exposed in options),
              '/',len(options),'centers in range',sum(n>0 for _,n,_ in options))
    if air:
        from .air import losses
        for name,lost in [('intact',set()),('west',screen.west),('east',screen.outer-screen.west),
                          ('both',screen.outer)]:
            for size,hits in air_options(m,lost,alternate=True).items():
                print('outer cruisers lost',name,len(lost),'Eagles',size,
                      'guns within release',sum(v>0 for v in hits.values()),'of',len(hits),
                      'five releases by lane',losses(m,hits))
    for margin in (0,-1):
        sensor = Counter(screen.sensors(screen.raw(q),8+margin) for q in DOLPHINS)
        approaches = screen.approach_counts(8+margin)
        print('sensor radius',8+margin,'observed',sensor,'uncovered approach cells',
              approaches[0],'/',sum(approaches.values()))
        cells,pads = screen.lake_counts(7+margin)
        print('torpedo radius',7+margin,'uncovered inner water',cells[0],'/',sum(cells.values()),
              '3x3 centers',pads[0],'/',sum(pads.values()),'less than two',pads[0]+pads[1])
        for wave,(start,end) in enumerate(TRANSFERS,1):
            for label,points in [('south',start),('lake',end)]:
                links = [screen.contacts(screen.raw(q),7+margin) for q in points]
                print(wave,label,'per carrier',list(map(len,links)),'distinct submarines',
                      len(set.union(*links)),'simultaneous',simultaneous(links))


if __name__=='__main__':
    import argparse
    from missions.pipeline import verify_published
    from missions.levels.rich_defense import RichDefense
    from missions.registry import bay_keys, lookup
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--variant',choices=bay_keys(RichDefense),default='rich-sector')
    parser.add_argument('--air',action='store_true',help='compare air access after clearing each bay')
    parser.add_argument('--response',action='store_true',help='compare local reinforcements at each patrol stop')
    args = parser.parse_args()
    spec = lookup(1,args.variant)
    m = verify_published(spec)[0]
    if args.response:
        if not getattr(spec.cls,'shipyards',None):
            parser.error('response needs a map with shipyards')
        response_report(m,spec.cls)
    if args.air or not args.response:
        report(m,air=args.air)

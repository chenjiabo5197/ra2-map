"""Shared checks on exported maps. Route and objective contracts belong to each mission."""
from collections import deque
from dataclasses import dataclass
from ra2map import maplib as ml
from ra2map.naval import NAVAL, YARDS
from ra2map.placement import FOUNDATIONS, PADS, factory_exit
from ra2map.terrain import box, uv, xy


def require(test, message):
    if not test:
        raise ValueError(message)


def groups(row, width):
    count,*items = row.split(',')
    require(len(items)==int(count)*width, f'bad argument count {row}')
    return [tuple(items[i:i+width]) for i in range(0,len(items),width)]


def around(p):
    x,y = p
    return [(x+1,y),(x-1,y),(x,y+1),(x,y-1)]


def wide_track(land):
    """Centers with 5 by 5 clearance from static obstacles in raw map cells."""
    return {(x,y) for x,y in land if all(q in land for q in box(x-2,y-2,5,5))}


def flood(passable, start, *, diagonal=False):
    require(start in passable, f'blocked starting point {start}')
    seen = {start}
    todo = deque([start])
    while todo:
        x,y = todo.popleft()
        for q in (box(x-1,y-1,3,3) if diagonal else around((x,y))):
            if q in passable and q not in seen:
                seen.add(q)
                todo.append(q)
    return seen


def verify_settings(sec,cls):
    basic = sec('Basic')
    expected = {
        'Name': f'all{cls.number:02d}', 'Player': cls.player+' House',
        'NextScenario': '', 'EndOfGame': 'yes', 'HomeCell': '98',
        'IgnoreGlobalAITriggers': 'yes' if cls.ignore_global_ai else 'no',
    }
    for key,value in expected.items():
        require(basic.get(key)==value,f'standalone settings: expected {key}={value}')
    player = sec(basic['Player'])
    require(player.get('Credits')==str(cls.credits) and player.get('PlayerControl')=='yes','wrong player')


def verify_economy(m, sec, triggers, tags, ev, ac, variant, *, north_of=None):
    # Compute both per-house ore bonuses and the total initial grant, including
    # transfers. Each conditional building needs its own one-shot trigger.
    general = sec('General')
    groups = variant.production.depot_groups()
    bonus = 50//groups[0].fixed
    require(general.get('CampaignMoneyDeltaEasy')==general.get('CampaignMoneyDeltaHard')=='0'
            and general.get('PurifierBonus')==f'{bonus}%', 'wrong campaign economy')
    countries = {v:k for k,v in sec('Countries').items()}
    buildings = {p:(h,n,f[6]) for kind,h,n,p,f in m.objects
                 if kind=='Structures' and n in {g[1] for g in groups}}
    masks = {}
    ordinary = set(variant.production.without_depots)
    require(ordinary == set(variant.enemy_countries)-{g.owner for g in groups},'unexpected depot owners')
    totals = [sum(int(sec(c+' House')['Credits'])*100 for c in ordinary)]*3
    for owner,name,grant,fixed,sites in groups:
        silo = sec(name)
        require(silo.get('OrePurifier')=='yes' and silo.get('Powered')=='no'
                and silo.get('NeedsEngineer')=='no' and silo.get('ProduceCashStartup')==str(grant)
                and silo.get('ProduceCashAmount')=='0' and silo.get('Capturable')=='no'
                and silo.get('Unsellable')=='yes','wrong ore depot rules')
        active = [0,0,0]
        w,h = PADS[name]
        for i,(u,v) in enumerate(sites):
            x,y = xy(u,v,m.w)
            pos = x-(w-1)//2,y-(h-1)//2
            require(pos in buildings and (north_of is None or v<north_of),'missing or misplaced ore depot')
            house,kind,tag = buildings.pop(pos)
            require(kind==name,'wrong ore depot type')
            if i<fixed:
                require(house==owner+' House' and tag=='None','unexpected Soviet depot tag')
                continue
            require(house=='Neutral House' and tag in tags,'unattached ore depot')
            key = tags[tag].split(',')[2]
            require(key not in masks and ev[key]==[('13','0','0')]
                    and ac[key]==[('14','0',countries[owner],'0','0','0','0','A')]
                    and triggers[key].startswith(owner+','),'invalid ore depot transfer')
            mask = tuple(triggers[key].split(',')[4:7])
            require(mask in (('0','1','1'),('0','0','1')),'invalid ore depot difficulty')
            masks[key] = mask
            for level,bit in enumerate(mask):
                active[level] += int(bit)
        for level,extra in enumerate(active):
            totals[level] += int(sec(owner+' House')['Credits'])*100 + extra*grant
            require(100+(fixed+extra)*bonus==(150,200,300)[level],
                    f'wrong economy at difficulty {level} for {owner}')
    transfers = {k for k,rows in ac.items() if any(a[0]=='14' for a in rows)}
    require(not buildings and transfers==masks.keys(),'wrong ore depot count')
    require(tuple(totals)==variant.economy_targets,'wrong economy across enemy bases')
    return masks


def sections(m):
    """Read each INI table once, refusing duplicate keys instead of silently dropping them."""
    cache = {}
    def sec(name):
        if name not in cache:
            require(name in m.sec,f'missing section {name}')
            pairs = list(ml.entries(m.sec[name]))
            cache[name] = dict(pairs)
            require(len(cache[name])==len(pairs),f'duplicate key in {name}')
        return cache[name]
    return sec


def trigger_tables(sec):
    triggers,tags,events,actions = map(sec,('Triggers','Tags','Events','Actions'))
    ev = {k:groups(v,3) for k,v in events.items()}
    ac = {k:groups(v,8) for k,v in actions.items()}
    bound = {t:row.split(',')[2] for t,row in tags.items()}
    modes = {bound[t]:row.split(',')[0] for t,row in tags.items()}
    require(triggers.keys()==ev.keys()==ac.keys()==modes.keys() and
            len(tags)==len(triggers),'unmatched trigger sections')
    return triggers,tags,ev,ac,bound,modes


def nearby(start, allowed, steps):
    reached = edge = set(start)
    for _ in range(steps):
        edge = {q for p in edge for q in around(p) if q in allowed and q not in reached}
        reached = reached | edge
    return reached


def verify_rebuild(m,sec,country,order, *, selected=()):
    house = country+' House'
    houses = sec(house)
    red = [(k,n,p,f) for k,h,n,p,f in m.objects if h==house]
    sites = {(name,pos) for kind,name,pos,_ in red if kind=='Structures' and name in order}
    if selected:
        extra = {(n,xy(u,v,m.w)) for n,u,v in selected}
        require(extra <= {(n,p) for k,n,p,_ in red if k=='Structures'},
                'rebuild plan: missing selected defense')
        sites.update(extra)
        order = (*order,*dict.fromkeys(n for n,_,_ in selected))
    keys = sorted(k for k in houses if k.isdigit())
    require(houses.get('NodeCount')==str(len(sites)) and
            keys==[f'{i:03d}' for i in range(len(sites))],'rebuild plan: base plan count or numbering mismatch')
    previous = -1
    for key in keys:
        row = houses[key].split(',')
        require(len(row)==3 and row[1].isdigit() and row[2].isdigit(),f'bad base node {key}')
        site = (row[0],(int(row[1]),int(row[2])))
        require(site in sites,f'rebuild plan: duplicate or unexpected base node {key}')
        sites.remove(site)
        rank = order.index(row[0])
        require(rank>=previous,'rebuild plan: base plan out of dependency order')
        previous = rank


@dataclass
class Layout:
    coords: dict
    flat: set
    land: set
    sea: set
    occupied: set
    objects: list
    buildings: list
    units: list


def verify_foundations(objects):
    """Check actual cells independently of any extra layout or exit clearances."""
    physical = {}
    for kind,_,name,p,_ in objects:
        for q in box(*p,*FOUNDATIONS[name]) if kind=='Structures' else (p,):
            if q in physical:
                raise ValueError(f'foundation overlap at {q}: {physical[q]} and {name} {p}')
            physical[q] = f'{name} {p}'


def inspect_layout(m,sec,cls):
    require((m.w,m.h,m.local,m.theater)==(cls.width,cls.height,cls.local,'SNOW'),'map bounds')
    require(len(m.tiles)==(2*m.w-1)*m.h,'terrain count')
    coords = {p:uv(p,m.w) for p in m.tiles}
    for p,(u,v) in coords.items():
        require(0<=u<=m.w-1 and 0<=v<m.h and m.kind(p)!='unknown',f'invalid tile {p}')
    require(all(p in coords and m.inside(p) for p in (*m.terrain,*m.overlay,*m.wp.values())),
            'outside LocalSize')
    require(m.terrain.keys().isdisjoint(m.overlay),'tree on ore')
    require(cls.deck.items()<=m.overlay.items(),'missing or misaligned bridge overlay')
    require(all((i==30 or 102<=i<=113) and 0<=f<=11 for p,(i,f) in m.overlay.items()
                if p not in cls.deck),
            'resource encoding')
    flat = {p for p,t in m.tiles.items() if not t['level'] and m.inside(p)}
    sea = {p for p in flat if m.kind(p)=='water'}
    land = {p for p in flat if m.kind(p) not in ('water','cliff','shore')} - m.terrain.keys()
    if cls.deck:
        require(cls.deck.keys()<=flat and all(p in land if i in (92,94,96,98)
                else m.kind(p) in ('water','shore') for p,(i,_) in cls.deck.items()),
                'bridge ends must meet dry banks and the deck must span water')
        land.update(cls.deck)
        sea.difference_update(cls.deck)
    occupied = set()
    verify_foundations(m.objects)
    blocked = m.overlay.keys() | m.terrain.keys()
    buildings,units = [],[]
    objects = []
    for kind,house,name,p,row in m.objects:
        require(house in sec('Houses').values(),f'unknown house {house}')
        building = kind=='Structures'
        cells = set(box(*p,*FOUNDATIONS[name])) if building else {p}
        require(cells.isdisjoint(occupied) and cells.isdisjoint(blocked),f'overlap at {name} {p}')
        area = sea if name in NAVAL else land
        require(cells<=area,f'invalid surface for {name} {p}')
        if building:
            require(name in YARDS or all(m.kind(q) in cls.foundation_surfaces for q in cells),
                    f'bad foundation {name}')
            area -= cells
            buildings.append((name,cells,row[6]))
        else:
            if kind=='Units':
                site = (name,*coords[p])
                if site in cls.armor:
                    require(row[2]==str(cls.armor_health.get(site,256)),f'wrong initial health for {name} at {p}')
            units.append((name,p))
        occupied.update(cells)
        objects.append((name,p,cells,building,house))

    require(98 in m.wp and 99 in m.wp,'missing camera waypoints')
    for name,p,cells,building,house in objects:
        if name=='NAWEAP':
            exit_cell = factory_exit(*p)
            require(exit_cell in land and exit_cell not in occupied,
                    f'blocked factory route at NAWEAP {p}: exit XY={exit_cell} UV={coords.get(exit_cell)}')
        if name in YARDS:
            x,y = p
            require((set(box(x-2,y-2,8,8))-cells)<=sea-occupied,'blocked shipyard exit')
        if name in ('NAWEAP','NAHAND','NAREFN','GAWEAP','GAPILE','GAREFN'):
            w,h = FOUNDATIONS[name]
            require(len(set(box(p[0],p[1]+h,w,1)) & (land-occupied))>=2,f'blocked exit {name}')
    return Layout(coords,flat,land,sea,occupied,objects,buildings,units)

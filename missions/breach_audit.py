"""Read-only South Bay analysis. Run python -m missions.breach_audit.

A route is an alternative for one target. A sortie spends its entire formation
on that one target. Only the opening front, not the game process, is read.
"""
from collections import Counter
from dataclasses import dataclass, replace
from itertools import combinations

from ra2map.render_minimap import center
from ra2map.terrain import uv, xy
from .simulation.air import (AA, HP, LANES, AirModel, approaches, front, lane,
                           network, screen, through, weapon, windows)
from .simulation.defense import AIR, GROUND, LOAD, power
from .simulation.economy import COST
from .factory_audit import report_budget
from .levels.rich_start import EAST, FRANCE, NORTH, WEST, RichStart
from .pipeline import verify_published
from .simulation.ground import Corridor, GroundModel
from .registry import lookup
from .validators.common import sections

# Two exposed ships in the original scan. UV is used only for human-readable sites.
EAST_SHIPS = ((132,86),(130,87))
POWERED = (GROUND.keys() | AIR.keys()) - {'NALASR'}
SUPPLY = {'NANRCT':2000, 'NAPOWR':150, 'GAPOWR':200}
# One effective hit per release. Treat a stationary ship as a light target.
HIT = {'GTGCAN':200, 'NANRCT':150, 'AEGIS':200}


def cuts(contacts, model):
    """Minimal deletions (up to two) allowing one Eagle to release on this route.

    Bound candidates by each battery's total pre-release damage. Cooldowns
    carry over across disconnected windows, as in through(). On a single
    target no other battery can affect the firing schedule before its death.
    """
    ready, damage = {}, Counter()
    for p,n,start,last in contacts:
        lag,period,hit = weapon(n,model)
        first = start+lag
        if first>last or first<ready.get(p,first):
            continue
        shots = (last-first)//period+1
        damage[p] += shots*hit
        ready[p] = first+period*shots
    total = damage.total()
    if total < 200:
        return [()]
    singles = [(p,) for p,v in damage.items() if total-v<200]
    if singles:
        return singles
    return [(p,q) for p,q in combinations(damage,2) if total-damage[p]-damage[q]<200]


@dataclass(frozen=True)
class Sortie:
    target: tuple
    size: int
    route: str
    released: int
    remaining: int


class Airspace:
    def __init__(self, m, model=AirModel()):
        self.m = m
        self.model = model
        self.sites = network(m)
        self.batteries = {p:n for p,n in self.sites.items() if n in AA}
        self.guns = front(m,self.sites)
        self.targets = [p for p,n in self.sites.items() if n in ('GTGCAN','NANRCT')]
        self.airport, = [center(p,n) for k,h,n,p,_ in m.objects
                         if h==RichStart.player+' House' and n=='GAAIRC']
        self.paths = {}

    def routes(self, p):
        if p not in self.paths:
            self.paths[p] = [(label,list(windows(path,self.batteries,self.model)))
                             for alt in (False,True)
                             for label,path in approaches(self.m,self.airport,p,alt)]
        return self.paths[p]

    def best(self, p, size, lost=()):
        if size<1 or p in lost:
            raise ValueError('need aircraft and an available target')
        return max((through(c,size,self.model,lost),label) for label,c in self.routes(p))

    def weak_points(self):
        # Preserve distinct routes to distinguish one exposed gun from many.
        for p in self.targets:
            for label,contacts in self.routes(p):
                for removed in cuts(contacts,self.model):
                    yield p,label,removed


class Grid:
    """Full output until destroyed. Recompute load and supply between waves."""
    def __init__(self, m):
        self.opening = {c:supply-demand for c,demand,supply in power(m,RichStart)}
        self.owner, self.sites = {}, {}
        for k,h,n,p,_ in m.objects:
            country = h.removesuffix(' House')
            if k=='Structures' and country in self.opening and n in HP:
                q = center(p,n)
                self.owner[q],self.sites[q] = country,n

    def margins(self, lost):
        left = self.opening.copy()
        for p in self.owner.keys() & lost:
            n = self.sites[p]
            left[self.owner[p]] += LOAD.get(n,0)-SUPPLY.get(n,0)
        return left

    def offline(self, lost):
        margins = self.margins(lost)
        return {p for p,c in self.owner.items()
                if p not in lost and margins[c]<0 and self.sites[p] in POWERED}

    def outage(self, country, lost=()):
        """One reactor first if available, then the fewest ordinary plants."""
        margin = self.margins(lost)[country]
        candidates = sorted((SUPPLY[n],p) for p,n in self.sites.items()
                            if self.owner[p]==country and n in SUPPLY and p not in lost)
        removed = set()
        while margin>=0 and candidates:
            value,p = candidates.pop()
            margin -= value
            removed.add(p)
        if margin>=0:
            raise ValueError(f'cannot induce outage for {country}')
        return removed


class Battle:
    """Keep partial damage, lost AA and consumed road alarms between phases."""
    def __init__(self, sky, road, grid):
        self.sky, self.road, self.grid = sky,road,grid
        self.sites = sky.sites | road.sites
        self.hp = {p:HP[n] for p,n in self.sites.items()}
        self.alarms = set()

    @property
    def lost(self):
        return self.sites.keys()-self.hp.keys()

    def strike(self, p, size):
        if p not in self.hp:
            raise ValueError('target already lost')
        lost = self.lost
        unavailable = lost | (self.grid.offline(lost) & self.sky.batteries.keys())
        released,route = self.sky.best(p,size,unavailable)
        self.hp[p] -= HIT[self.sites[p]]*released
        if self.hp[p]<=0:
            del self.hp[p]
        return Sortie(p,size,route,released,self.hp.get(p,0))

    def advance(self, count, model=GroundModel()):
        return self.road.wave(count,model,self.hp,self.alarms,
                              unpowered=self.grid.offline(self.lost))

    def soften(self, index, limit, size=8):
        """Prefer high-release runs. Each surviving gun gets at most one sortie."""
        lost = self.lost
        unavailable = lost | (self.grid.offline(lost) & self.sky.batteries.keys())
        candidates = []
        for p in self.sky.guns:
            if lane(self.sky.m,p)==index and p in self.hp:
                hits,_ = self.sky.best(p,size,unavailable)
                if hits*HIT['GTGCAN']>=self.hp[p]:
                    candidates.append((hits,p))
        # Guns have no AA weapon. Recheck power and all hits on every sortie.
        return [self.strike(p,size) for _,p in sorted(candidates,reverse=True)[:limit]]


def screen_report(sky, pair):
    m = sky.m
    print('目标',len(sky.targets),'航线组合',sum(len(sky.routes(p)) for p in sky.targets))
    for delay in (52,55,60):
        scan = Airspace(m,replace(sky.model,flak_delay=delay,sam_delay=delay))
        scan.paths = sky.paths  # Only delays change, not speed or contact windows.
        gaps = list(scan.weak_points())
        print('首伤延迟',delay,'无损、单损、双损可达目标数',
              [len({p for p,_,lost in gaps if len(lost)==i}) for i in range(3)])
        for p,label,lost in gaps:
            print('  ',uv(p,m.w),label,[(sky.sites[q],uv(q,m.w)) for q in lost])
    ships,tracks = screen(m,sky.sites)
    for label,removed in [('完整',set()),('失去第一艘',set(pair[:1])),('失去第二艘',set(pair[1:])),
                          ('失去两艘',set(pair)),('无舰艇',ships),('无前置防空车',tracks),
                          ('无舰艇和前置车',ships|tracks)]:
        singles = [p for p in sky.targets if sky.best(p,1,removed)[0]]
        print(label,'单机可投弹目标',len(singles),Counter(sky.sites[p] for p in singles))
        if len(removed)<=2:
            salvos = {p:sky.best(p,8,removed)[0] for p in sky.targets}
            print('  八机单轮可拆候选',
                  [uv(p,m.w) for p,r in salvos.items() if HIT[sky.sites[p]]*r>=HP[sky.sites[p]]],
                  '核电最多投弹',max(r for p,r in salvos.items() if sky.sites[p]=='NANRCT'))


def report_chain(sky, road, grid, index, label, *, fleet=(), probe=0, limit=0,
                 waves=4, model=GroundModel()):
    battle = Battle(sky,road,grid)
    print(LANES[index],label)
    if probe:
        w = battle.advance(probe,model)
        print('  先遣',probe,'拆防空车',w.destroyed['HTK'],'拆炮',w.destroyed['GTGCAN'])
    strikes = [battle.strike(p,4) for p in fleet]
    if limit:
        strikes.extend(battle.soften(index,limit))
    if strikes:
        print('  架次',sum(s.size for s in strikes),'逐轮目标、航线、投弹数、剩余生命',
              [(uv(s.target,sky.m.w),s.route,s.released,s.remaining) for s in strikes])
    for i in range(waves):
        if road.goal not in battle.hp:
            break
        w = battle.advance(30,model)
        print('  第',i+1,'波  最近',w.closest,'拆炮',w.destroyed['GTGCAN'],
              '存活',w.remaining,'核电生命',battle.hp.get(road.goal,0),
              '最低电力余量',min(grid.margins(battle.lost).values()))
    return battle


def rebuild(m,grid,country,lost):
    """Only match actual plan coordinates. This says nothing about rebuild time."""
    house = sections(m)(country+' House')
    planned = set()
    for key,row in house.items():
        if key.isdigit():
            n,x,y = row.split(',')
            if n in HP:
                p = center((int(x),int(y)),n)
                if p in lost and grid.owner.get(p)==country and grid.sites[p]==n:
                    planned.add(p)
    return planned


def pack_report(path):
    import csv
    from pathlib import Path
    from statistics import median
    from ra2map.pack_survey import measure_map

    index = Path(__file__).resolve().parents[1]/'data/pack-survey/maps.csv'
    with index.open(encoding='utf-8-sig',newline='') as stream:
        unique = {r['MD5']:r for r in csv.DictReader(stream)}
    current = measure_map(path)
    for field in ('敌对防御','敌对单位','敌对重工','循环调兵触发'):
        def density(row):
            return int(row[field])*10000/int(row['可玩面积'])
        for size in (0,12000):
            rows = [r for r in unique.values() if int(r['可玩面积'])>=size]
            if rows:
                print(field,'每万格',round(density(current),2),'样本数',len(rows),
                      '中位',round(median(map(density,rows)),2),
                      '达到本图密度',sum(density(r)>=density(current) for r in rows))


def review(m):
    sky,grid = Airspace(m),Grid(m)
    pair = tuple(xy(u,v,m.w) for u,v in EAST_SHIPS)
    if any(sky.sites.get(p)!='AEGIS' for p in pair):
        raise ValueError('east ship positions changed, review the scenario')
    screen_report(sky,pair)
    for index in range(3):
        road = Corridor(m,index)
        for count in (1,5,10,30):
            w = next(road.assault(count))
            print(LANES[index],count,'辆，最近',w.closest,'拆炮',w.destroyed['GTGCAN'],
                  '拆防空车',w.destroyed['HTK'])
        report_chain(sky,road,grid,index,'纯地面')
        report_chain(sky,road,grid,index,'先遣后空袭',probe=10,limit=5)
    # Last corridor is the east lane. Each alternative starts from full health.
    report_chain(sky,road,grid,2,'先遣后不空袭',probe=10)
    for label,fleet,limit in [('先打单舰',pair[:1],1),('先打双舰',pair,5),
                              ('双舰后只拆四炮',pair,4)]:
        report_chain(sky,road,grid,2,label,fleet=fleet,limit=limit)
    for delay in (40,60):
        variant = Airspace(m,AirModel(flak_delay=delay,sam_delay=delay))
        report_chain(variant,road,grid,2,f'首伤延迟 {delay}',fleet=pair,limit=5)
    for c in (WEST,EAST,NORTH,FRANCE):
        lost = grid.outage(c)
        dark = grid.offline(lost)
        planned = rebuild(m,grid,c,lost)
        print(c,'开局余量',grid.opening[c],'致停电损失',Counter(grid.sites[p] for p in lost),
              '停电差额',grid.margins(lost)[c],'停用',Counter(grid.sites[p] for p in dark),
              '计划内电厂',len(planned),'全部补回估价',sum(COST[grid.sites[p]] for p in planned))
    return sky,grid


def main():
    spec = lookup(1,'rich-start')
    m,_,_ = verify_published(spec)
    review(m)
    report_budget(m,RichStart)
    pack_report(spec.out/spec.filename)


if __name__=='__main__':
    main()

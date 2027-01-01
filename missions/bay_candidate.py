"""Rehearse combined South Bay changes in a temporary directory. Never publish."""
from collections import Counter
from dataclasses import replace
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

from ra2map.terrain import uv, xy
from .attack_audit import trial
from .simulation.orders import read_orders
from .simulation.timing import overlaps
from .breach_audit import Airspace, Battle, EAST_SHIPS, Grid, HIT
from .simulation.air import HP, LANES, through
from .simulation.factories import factories, pressure, shift_starts
from .levels.rich_start import EAST, FRANCE, NORTH, WEST, RichStart
from .pipeline import checked_generate, verify_published
from .simulation.ground import Corridor
from .registry import lookup
from .screen_audit import holdout

MOVES = {(134,83):(133,88), (136,81):(135,87)}
CRUISER = (62,66)
TRACKS = ((19,96),(42,101),(90,98),(110,100),(116,98),(127,96),(132,93),(132,95),(132,101))
FLAK = ((14,103),(38,99),(87,99),(110,101),(130,100))
# Four sets for mobile posts, a fifth for fixed flak. Keep the last one independent.
ROUTES = (None, ((17,23,29),.25), ((19,25,31),.75), ((16,22,28),.125),
          ((18,24,30),.625), ((15,21,27),.375))


def candidate(base, *, flak=True):
    """Preserve every order's repeat period and the production composition."""
    orders = list(read_orders(base,RichStart))
    sites = Counter((h,n) for k,h,n,_,_ in base.objects if k=='Structures')
    changes = shift_starts(orders,sites,30,4300)

    class Combined(trial(RichStart,changes,first_only=True)):
        def structure(self,house,name,u,v,tag='None',*,pave=True):
            # Isolate the new guns from pavement and terrain scatter.
            if flak and name=='NAFLAK' and (u,v) in FLAK:
                pave = False
            return super().structure(house,name,u,v,tag,pave=pave)

        @classmethod
        def additional_sites(cls):
            for country,name,u,v,task in super().additional_sites():
                if name=='AEGIS':
                    u,v = MOVES.get((u,v),(u,v))
                yield country,name,u,v,task
            yield FRANCE,'AEGIS',*CRUISER,'Guard'
            for u,v in TRACKS:
                yield cls.owner_at(NORTH,u),'HTK',u,v,'Guard'
            if flak:
                for u,v in FLAK:
                    yield cls.owner_at(NORTH,u),'NAFLAK',u,v,None

    with TemporaryDirectory() as tmp:
        m,_,_ = checked_generate(Path(tmp)/'candidate.map',Combined)
    changed = {k for k in base.sec.keys()|m.sec.keys() if base.sec.get(k)!=m.sec.get(k)}
    allowed = {'Units','Triggers','Tags','Events','Actions'}
    if flak:
        allowed.add('Structures')
    if (changed - allowed or
            (base.tiles,base.terrain,base.overlay)!=(m.tiles,m.terrain,m.overlay)):
        raise ValueError('联合候选改变了预期之外的地图字段')
    after = list(read_orders(m,Combined))
    if after!=[replace(o,first=changes.get(o.name,o.first)) for o in orders]:
        raise ValueError('补防首单以外的请求变化')
    for i in range(3):
        if Corridor(base,i).paths!=Corridor(m,i).paths:
            raise ValueError(f'{LANES[i]}行车路线变化')
    return m,orders,after


def exposure(sky, four, group, models):
    """Maximum releases and union of exposed targets, never sum overlapping routes."""
    losses = [(),*combinations(four,1),*combinations(four,2)]
    weak = [set() for model in models]
    worst = [0 for model in models]
    total = 0
    if any(model.speed!=sky.model.speed for model in models):
        raise ValueError('航速变化需要重新计算接敌时间')
    for p in sky.targets:
        paths = holdout(sky,p,*group) if group else (c for _,c in sky.routes(p))
        for contacts in paths:
            total += 1
            facing = {q for q,n,_,_ in contacts if n=='AEGIS'}
            # Different losses outside this route have exactly the same effect.
            unique = {frozenset(facing.intersection(pair)) for pair in losses}
            for i,model in enumerate(models):
                hits = max(through(contacts,8,model,lost) for lost in unique)
                worst[i] = max(worst[i],hits)
                if hits*HIT[sky.sites[p]]>=HP[sky.sites[p]]:
                    weak[i].add(p)
    return total,worst,weak


def packed(base):
    """Sensitivity when all eight enter together, without assuming an observed splash radius."""
    for label,flak in (('现有布防',None),('调整舰车',False),('舰车加五炮',True)):
        m = base if flak is None else candidate(base,flak=flak)[0]
        sky = Airspace(m)
        posts = MOVES.keys() if flak is None else MOVES.values()
        four = tuple(xy(u,v,m.w) for u,v in (*EAST_SHIPS,*posts))
        models = [replace(sky.model,interval=k,flak_delay=d,sam_delay=d)
                  for k,d in ((0,52),(1,52),(0,56))]
        for ships in ((),four):
            total,worst,weak = exposure(sky,ships,ROUTES[-1],models)
            print(label,'东岸损失 0–2 艘' if ships else '完整',total,
                  '间距/首伤 0/52、1/52、0/56','最多投弹',worst,'可拆目标',list(map(len,weak)))
            print('同时进场，首伤 52 帧',[uv(p,m.w) for p in sorted(weak[0])])


def compare(base):
    """Use only the last, unselected route set to compare the three layouts."""
    from .rendering.combat import candidate_chart
    from .settings import OUTPUT_ROOT
    rows = []
    for version in range(3):
        m = candidate(base,flak=version==2)[0] if version else base
        sky = Airspace(m)
        posts = MOVES.values() if version else MOVES.keys()
        four = tuple(xy(u,v,m.w) for u,v in (*EAST_SHIPS,*posts))
        models = [replace(sky.model,interval=k) for k in range(2,7)]
        total,worst,weak = exposure(sky,four,ROUTES[-1],models)
        rows.append(list(map(len,weak)))
        print('方案',version,'航线',total,'最多投弹',worst,'可拆目标',rows[-1])
    out = OUTPUT_ROOT/'分析'/'南湾联合布防对照.png'
    out.parent.mkdir(parents=True,exist_ok=True)
    candidate_chart(m,rows,total,TRACKS,FLAK,MOVES,CRUISER).save(out)
    print(out)


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--without-flak',action='store_true',help='以仅调整舰艇和防空车为对照')
    mode.add_argument('--chart',action='store_true',help='以独立航线比较三种布防，输出分析图')
    mode.add_argument('--stress',action='store_true',help='在独立航线上改变防空延迟')
    mode.add_argument('--packed',action='store_true',help='八机同时进场，对比三种布防的敏感性')
    args = parser.parse_args()
    base,_,_ = verify_published(lookup(1,'rich-start'))
    if args.chart:
        return compare(base)
    if args.packed:
        return packed(base)
    m,before,after = candidate(base,flak=not args.without_flak)
    print('同厂同刻请求对',len(list(overlaps(before))),'→',len(list(overlaps(after))))
    for owner in (WEST,EAST):
        for until in (4300,8600,12900):
            a,b = (pressure(factories(orders)[owner],until,dual=True) for orders in (before,after))
            print(owner,until,'双厂累计等待帧',a.wait,'→',b.wait,'单数',a.requests,'→',b.requests)
    sky,grid = Airspace(m),Grid(m)
    four = tuple(xy(u,v,m.w) for u,v in (*EAST_SHIPS,*MOVES.values()))
    if not all(sky.batteries.get(p)=='AEGIS' for p in four):
        raise ValueError('东岸舰位已变动')
    if args.stress:
        for delta in (dict(flak_delay=56,sam_delay=56),dict(retarget=24),
                      dict(sam_delay=60),dict(flak_delay=50,sam_delay=50)):
            models = [replace(sky.model,interval=k,**delta) for k in range(1,7)]
            total,worst,weak = exposure(sky,four,ROUTES[-1],models)
            print(delta,total,'机间隔 1 至 6 帧','最多投弹',worst,'可拆目标',list(map(len,weak)))
        return
    print('开局余电',grid.opening)
    print('守方损失至多两处防空后单机可投弹的目标数',len({p for p,_,_ in sky.weak_points()}))
    for i in range(3):
        road = Corridor(m,i)
        battle = Battle(sky,road,grid)
        probe = battle.advance(10)
        attacks = battle.soften(i,5)
        waves = []
        while road.goal in battle.hp and len(waves)<10:
            waves.append(battle.advance(30).closest)
        print(LANES[i],'先遣拆车',probe.destroyed['HTK'],'八机拆炮',len(attacks),
              '每波最近距离',waves,'拆核电',road.goal not in battle.hp)
    models = [replace(sky.model,interval=k) for k in (2,3,4,5,6)]
    print('八机间距依次取 2、3、4、5、6 帧，东岸四舰损失 0 至 2 艘')
    for routes in ROUTES:
        total,worst,weak = exposure(sky,four,routes,models)
        print(routes or '原航线',total,'最多投弹',worst,'可拆目标并集大小',list(map(len,weak)))
        for model,group in zip(models,weak):
            if group:
                print(model.interval,'帧',[uv(p,m.w) for p in sorted(group)])


if __name__=='__main__':
    main()

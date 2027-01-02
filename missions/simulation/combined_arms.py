"""南湾循环进攻。按已导出订单对照排队和抵近时差，不模拟引擎分车或战果。"""
from dataclasses import replace
from itertools import product
from statistics import median

from missions.levels.rich_defense import RichEscort
from missions.levels.rich_start import EAST, NORTH, WEST
from missions.pipeline import verify_published
from missions.registry import lookup
from .factories import FRAMES, PAIRS, FactoryLoss, factories, production_queue
from .orders import read_orders
from .timing import overlaps, resolve_trips


# 015350: report_formation with --after 0. Median assembly and travel frames.
# Launchers use their first 15-cell approach. Armor uses 8 cells, excluding
# flak tracks even when they lead. This historical reference predates mixed siege teams.
LAG = {
    'West armor':79+1311, 'East armor':76+1272,
    'West escort':71.5+1411, 'East escort':75+1275,
    'West siege':149+1823, 'East siege':148+2128,
    'North heavy':144.5+1647.5, 'North tesla':78+1270.5,
}
SHORE = {o.name:o for o in RichEscort.production.assaults if o.name in LAG and o.lane in (0,3)}
V3_PAIRS = {**PAIRS,'V3':389}


def previous(orders):
    """Restore just the six coastal requests in the queue, keeping current defenses."""
    for o in orders:
        old = SHORE.get(o.name)
        if old:
            yield replace(o,first=old.first,period=old.period,
                          force=tuple(f'{n},{unit}' for n,unit in old.force))
        else:
            yield o


def arrivals(orders, *, paired=True, loss=None, until=10600):
    """Index by nominal request, never rematch a delayed order to a different cycle."""
    result = {}
    for owner,group in factories(orders).items():
        if owner not in (NORTH,EAST,WEST):
            continue
        north = owner==NORTH
        queue = production_queue(group,until,dual=not north,triple=north,
                                 loss=None if north else loss,pairs=V3_PAIRS if paired else PAIRS)
        for order,request,_,end in queue:
            if order.name in LAG:
                result[order.name,request//FRAMES] = end+LAG[order.name]
    return result


def gaps(orders, **options):
    """Compare each support request with its scheduled slot after the two scouts."""
    arrived = arrivals(orders,**options)
    for (name,tick),frame in arrived.items():
        if name not in SHORE or name.endswith(' armor'):
            continue
        side,role = name.split()
        # One frontal request every 360 ticks. Select by timer, not arrival.
        slot = 1050+((tick-1050+180)//360)*360
        if slot<2850 or slot>10410:
            continue
        main = 'North tesla' if (slot-2850)%720==0 else 'North heavy'
        yield role,frame-arrived[main,slot],frame-arrived[side+' armor',slot]


def scenarios(m,cls):
    fronts = ({},{14:5300},{15:5300},{14:5000,15:6500,17:6800})
    for lab,breaches,trips in product((None,152,600,1200),fronts,((114,113),(180,130))):
        orders = list(read_orders(m,cls,lab,breaches=breaches))
        plan,_ = resolve_trips(m,cls,orders,trips,dual=False,triple=True)
        yield plan


def alarm_waits(m,cls,line):
    """Sample one full cycle, including alarms that hit an already busy factory."""
    for tick in range(4800,5520,15):
        orders = list(read_orders(m,cls,600,breaches={line:tick}))
        for label,plan in (('原排期',previous(orders)),('协同版',orders)):
            for owner,group in factories(plan).items():
                if owner not in (WEST,EAST):
                    continue
                for o,request,start,_ in production_queue(group,tick,dual=True,pairs=V3_PAIRS):
                    if o.name in (f'Intercept {line}',f'Counter raid {line}'):
                        yield label,o.name,start-request


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    from missions.levels.bay_fleet import RichSector
    from missions.registry import bay_keys
    parser.add_argument('--variant',choices=bay_keys(RichSector),default='rich-sector')
    spec = lookup(1,parser.parse_args().variant)
    m,_,_ = verify_published(spec)
    plans = list(scenarios(m,spec.cls))
    print('按请求依次新造，忽略招募、队伍上限、优先级、阻塞和途中损失。时差小不代表命中。')
    if spec.cls.flank_assembly:
        print('集合版沿用旧局行军时间，未计路点等候。北岭参照仅取常规队，不含额外磁能支援。')
    elif any(o.gather_before_attack for o in spec.cls.production.assaults):
        print('集合版沿用旧局行军时间，未计脚本 53 的等待。北岭参照仅取常规队，不含额外磁能支援。')
    print(f'{len(plans)} 组已知请求中同厂同刻的订单',sorted({x for plan in plans for x in overlaps(plan)}) or '无')
    print('工况  排期  参照  样本  绝对时差中位帧  相差不超过 300 / 450 / 600 帧')
    for label,options in (('双厂成对',{}),('V3串行',dict(paired=False)),
                          ('两岸各损一厂',dict(loss=FactoryLoss(5000)))):
        for version in ('原排期','协同版'):
            rows = [row for plan in plans
                    for row in gaps(list(previous(plan)) if version=='原排期' else plan,**options)]
            for role,index,title in (('siege',1,'V3与北岭'),('siege',2,'V3与本岸装甲'),
                                     ('escort',1,'履带车队与北岭')):
                values = [r[index] for r in rows if r[0]==role]
                hits = [sum(abs(v)<=limit for v in values) for limit in (300,450,600)]
                print(label,version,title,len(values),median(map(abs,values)),*hits)
                if role=='siege':
                    print('  V3行军少或多用300帧，450帧内',
                          *(sum(abs(v+shift)<=450 for v in values) for shift in (-300,300)))
    print('一岸越线  排期  订单  立即开工 / 样本  平均等待帧  最长等待帧')
    for line in (14,15):
        waits = {}
        for label,name,wait in alarm_waits(m,spec.cls,line):
            waits.setdefault((label,name),[]).append(wait)
        for (label,name),values in sorted(waits.items()):
            print(line,label,name,values.count(0),'/',len(values),round(sum(values)/len(values)),max(values))


if __name__=='__main__':
    main()

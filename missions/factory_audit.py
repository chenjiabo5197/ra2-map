"""Offline stress comparison using archived trials and South Bay factory batches."""
from bisect import bisect_right
from dataclasses import dataclass, replace
from fractions import Fraction
from math import gcd


# Frames from first observation in production to first observation on the map.
# heavy6, v3pair, splitair, kirov3 and 20 TTNK from branch2/open/split.
SINGLE = {'HTNK':542, 'HTK':275, 'APOC':1080, 'V3':482, 'ZEP':1245, 'TTNK':701}
# dual6 observed identical vehicles produced in pairs, including surplus units.
PAIRS = {'HTNK':433, 'HTK':218, 'APOC':864}
# South Bay 191746, northern factories. Slowest complete triplet of each type.
# No V3 sample here. The fallback siege team is built on the west bank.
TRIPLES = {'HTNK':331, 'HTK':161, 'APOC':709, 'TTNK':440, 'ZEP':760}
FRAMES = 15


@dataclass(frozen=True)
class Pressure:
    requests: int
    busy: int
    wait: int
    worst: int
    tail: int


@dataclass(frozen=True)
class FactoryLoss:
    """One of two factories is down on [at, restored), in trigger ticks."""
    at: int
    restored: int | None = None

    def __post_init__(self):
        if self.at < 0 or self.restored is not None and self.restored <= self.at:
            raise ValueError('拆厂计时需非负，重建完成须晚于拆厂')

    def active(self, frame):
        return self.at*FRAMES <= frame and (self.restored is None or frame < self.restored*FRAMES)


@dataclass(frozen=True)
class Impact:
    intact: int
    damaged: int
    peak_gap: int
    recovered: int | None


def factories(orders):
    groups = {}
    for o in orders:
        if o.first is not None and 'NAWEAP' in o.sites:
            groups.setdefault(o.owner,[]).append(o)
    return groups


def missing(group):
    return {row.split(',')[1] for o in group for row in o.force} - SINGLE.keys()


def service(order, dual, *, single=SINGLE, triple=False):
    if dual and triple:
        raise ValueError('不能同时套用双厂和三厂样本')
    total = 0
    for row in order.force:
        n, unit = row.split(',')
        # No dual V3, ZEP or TTNK observations. Keep those blocks serial in both models.
        if triple:
            if unit not in TRIPLES:
                raise ValueError(f'缺少北岭三厂同批样本 {unit}')
            total += ((int(n)+2)//3)*TRIPLES[unit]
        elif dual and unit in PAIRS:
            total += ((int(n)+1)//2)*PAIRS[unit]
        else:
            total += int(n)*single[unit]
    return total


def recurring_load(group, dual, *, guards=True):
    """Long-run work per frame after all finite orders and handoffs end."""
    return sum((Fraction(service(o,dual),o.period*FRAMES) for o in group
                if o.first is not None and o.period and o.stop is None
                and (guards or o.role!='补防')), Fraction())


def _finish_with_loss(order, start, loss, single):
    # An in-flight vehicle or pair can finish. Recheck for each new batch,
    # even inside a team that was requested before the loss or restoration.
    frame = start
    for row in order.force:
        count, unit = row.split(',')
        remaining = int(count)
        while remaining > 0:
            paired = unit in PAIRS and not loss.active(frame)
            frame += PAIRS[unit] if paired else single[unit]
            remaining -= 2 if paired else 1
    return frame


def times(order, until):
    """Inclusive horizon, exclusive cancellation time. No inferred event times."""
    if order.first is None:
        return ()
    end = min(until+1,order.stop) if order.stop is not None else until+1
    return range(order.first,end,order.period or (until+1))


def production_queue(group, until, dual=False, *, single=SINGLE, loss=None, triple=False):
    """Yield the order, request, start and finish in frames. Break ties in file order."""
    if loss is not None and not dual:
        raise ValueError('中途拆厂需要双厂开局')
    queue = []
    for i,o in enumerate(group):
        duration = service(o,dual,single=single,triple=triple)
        for tick in times(o,until):
            queue.append((tick*FRAMES,i,duration,o))
    finish = 0
    for tick,_,duration,o in sorted(queue):
        start = max(tick,finish)
        finish = start+duration if loss is None else _finish_with_loss(o,start,loss,single)
        yield o,tick,start,finish


def loss_impact(group, until, loss):
    """Compare attack teams built by the horizon and the peak shortfall.

    Use every order for queue recovery, including guards and immediate support.
    Once the last delayed job finishes after restoration, idle time or identical
    service on a common request makes the remaining schedules coincide.
    """
    if not 0 <= loss.at <= until or loss.restored is not None and loss.restored > until:
        raise ValueError('拆厂和重建计时不能晚于统计终点')
    intact, damaged = [], []
    last = 0
    normal = production_queue(group,until,True)
    changed = production_queue(group,until,True,loss=loss)
    for (o,_,_,a),(_,_,_,b) in zip(normal,changed,strict=True):
        if b != a:
            last = b
        if o.role == '进攻':
            if a <= until*FRAMES:
                intact.append(a)
            if b <= until*FRAMES:
                damaged.append(b)
    # The deficit can only increase on a completion in the intact schedule.
    peak = max((i-bisect_right(damaged,t) for i,t in enumerate(intact,1)),default=0)
    recovered = None
    if loss.restored is not None and last <= until*FRAMES:
        recovered = max(loss.restored,(last+FRAMES-1)//FRAMES)
    return Impact(len(intact),len(damaged),peak,recovered)


def pressure(group, until, dual=False, *, single=SINGLE):
    """All timed requests are built from scratch in request order, with no reuse."""
    finish = wait = worst = busy = count = 0
    for _,tick,start,finish in production_queue(group,until,dual,single=single):
        count += 1
        delay = start-tick
        wait += delay
        worst = max(worst,delay)
        busy += finish-start
    return Pressure(count,busy,wait,worst,max(0,finish-until*FRAMES))


def gap(first, period, peer):
    if not peer.period and peer.first<first:
        return first-peer.first
    step = gcd(period,peer.period) if peer.period else period
    return min((first-peer.first)%step,(peer.first-first)%step)


def shift_starts(orders, sites, window, until):
    """Keep the frequency and all three sample counts. Never accept a worse collision count."""
    known = [o for o in orders if o.first is not None]
    changes = {}
    horizons = (until,2*until,3*until)
    for i,guard in enumerate(known):
        if guard.role!='补防' or not guard.period or guard.first>until:
            continue
        peers = [o for o in known if o is not guard and o.owner==guard.owner and o.sites & guard.sites]
        if not peers:
            continue
        measured = (guard.sites=={'NAWEAP'} and sites[guard.owner+' House','NAWEAP']==2
                    and not missing([guard,*peers]))
        if not measured and all(gap(guard.first,guard.period,p)>0 for p in peers):
            continue
        group = [o for o in known if o in peers or o is guard]
        baseline = {(h,d):pressure(group,h,d).wait for h in horizons for d in (False,True)} if measured else {}

        def score(first):
            gaps = [gap(first,guard.period,p) for p in peers]
            ratios = []
            if measured:
                candidate = [replace(o, first=first) if o is guard else o for o in group]
                for (h,d),wait in baseline.items():
                    ratios.append((pressure(candidate,h,d).wait+1)/(wait+1))
            # Do not hide a worse two-factory outcome behind a large saving
            # after factory loss. Prefer a real gap to a one-tick near miss.
            worst = max(ratios,default=1)
            return (gaps.count(0),max(1,worst),-min(gaps),worst,sum(ratios),
                    abs(first-guard.first),first)

        options = range(max(1,guard.first-window),guard.first+window+1)
        best = min(score(first) for first in options if all(
            (h-first)//guard.period==(h-guard.first)//guard.period for h in horizons))[-1]
        if best!=guard.first:
            changes[guard.name] = best
            known[i] = replace(guard,first=best)
    return changes


def role_waits(group, until, dual):
    """Cumulative waits by requesting role, plus the first attack's own wait."""
    totals = {'进攻':0, '补防':0, '支援':0}
    first = None
    for order,request,start,_ in production_queue(group,until,dual):
        totals[order.role] += start-request
        if first is None and order.role=='进攻':
            first = start-request
    return totals,first


def report_pressure(before, after, sites, until):
    print(f'重工排队推演至 {until}  按请求顺序全部新造，未模拟招募、优先级和战损。')
    updated = factories(after)
    for owner,group in factories(before).items():
        unknown = missing(group)
        if unknown:
            print(f'  {owner} 缺 {", ".join(sorted(unknown))} 生产样本，跳过整组')
            continue
        for dual in (False,True):
            if dual and sites[owner+' House','NAWEAP']<2:
                continue
            label = f'  {owner}  {"双厂同型成对" if dual else "只余一厂"}'
            a = pressure(group,until,dual)
            if before is after:
                full = recurring_load(group,dual)
                attacks = recurring_load(group,dual,guards=False)
                print(f'{label}  请求 {a.requests}  累计等待帧 {a.wait}  '
                      f'最长等待帧 {a.worst}  期末剩余帧 {a.tail}')
                waits,first = role_waits(group,until,dual)
                print('    按下单方累计等待帧  ' + '  '.join(f'{k} {v}' for k,v in waits.items())
                      + f'  首单进攻等待帧 {first if first is not None else "—"}')
                print(f'    长期循环需求  含补防 {float(full):.1%}  不计补防 {float(attacks):.1%}')
            else:
                b = pressure(updated[owner],until,dual)
                print(f'{label}  请求 {a.requests} → {b.requests}  累计等待帧 {a.wait} → {b.wait}  '
                      f'最长等待帧 {a.worst} → {b.worst}  期末剩余帧 {a.tail} → {b.tail}')


# Scenario prices. See docs/snow-echo.md for sample provenance and omissions.
COST = {'E2':100,'FLAKT':300,'SHK':500,'HTNK':900,'HTK':500,'TTNK':1200,
        'APOC':1750,'V3':800,'ZEP':2000,'NANRCT':1000,'NAWEAP':2000,
        'NAPOWR':600,'GAPOWR':800}


def budget(orders, until, credits):
    """Price requested slots, not actual purchases, in trigger time order."""
    due = []
    for o in orders:
        if o.first is None or o.first>until:
            continue
        price = sum(int(n)*COST[unit] for n,unit in (row.split(',') for row in o.force))
        due.extend((t,o.role,price) for t in times(o,until))
    first = None
    totals = {}
    for t,role,price in sorted(due):
        totals[role] = totals.get(role,0)+price
        credits -= price
        if credits<0 and first is None:
            first = t
    return totals,first


def report_budget(m, cls, until=4300):
    from .attack_audit import read_orders
    from .validators.common import sections

    sec = sections(m)
    # branch2: first four TTNK on the field by frame 3736, order at 900.
    # Keep the published budget scenario reproducible, including its initial delay.
    samples = dict(SINGLE,TTNK=709)
    for lab in (None,600):
        orders = list(read_orders(m,cls,lab))
        groups = factories(orders)
        for c in cls.enemy_countries:
            cash = int(sec(c+' House')['Credits'])*100
            local = [o for o in orders if o.owner==c]
            total,first = budget(local,until,cash)
            print(c,'实验室',lab,'名义订单',total,'合计',sum(total.values()),'首次超预算',first)
            if lab is None or c not in groups:
                continue
            for dual in (False,True):
                p = pressure(groups[c],until,dual,single=samples)
                print('  ', '同型成对' if dual else '单厂串行','重工请求',p.requests,
                      '需求帧',p.busy,'最长排队',p.worst,'期末剩余',p.tail)

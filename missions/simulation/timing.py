"""Find simultaneous requests and model travel, handoffs and factory losses."""
from collections import defaultdict
from dataclasses import replace
from itertools import combinations
from math import gcd, lcm
from missions.simulation.factories import FRAMES, factories, production_queue
from missions.validators.common import sections, trigger_tables


def first_overlap(a, b):
    """First equal timer value, including late repeats and one-off requests."""
    tick = _unbounded_overlap(a,b)
    if tick is not None and all(o.stop is None or tick<o.stop for o in (a,b)):
        return tick
    return None


def _unbounded_overlap(a, b):
    if a.first is None or b.first is None:
        return None
    if b.period is None:
        a, b = b, a
    if a.period is None:
        if a.first == b.first or (b.period and a.first > b.first and (a.first-b.first) % b.period == 0):
            return a.first
        return None
    # Solve a.first + n*a.period = b.first (mod b.period), then skip any
    # solution before b's first request. No arbitrary simulation horizon.
    step = gcd(a.period, b.period)
    delta = b.first - a.first
    if delta % step:
        return None
    modulus = b.period // step
    n = (delta // step * pow(a.period // step, -1, modulus)) % modulus
    tick = a.first + n*a.period
    cycle = lcm(a.period, b.period)
    return tick + max(0, (b.first-tick+cycle-1)//cycle)*cycle


def overlaps(orders):
    """Group by actual producing house and factory type, not by lane."""
    by_site = defaultdict(list)
    for order in orders:
        if order.first is not None:
            for site in order.sites:
                by_site[order.owner, site].append(order)
    for (owner, site), group in by_site.items():
        for a, b in combinations(group, 2):
            tick = first_overlap(a, b)
            if tick is not None:
                yield tick, owner, site, a.name, b.name


def relief_gap(period, order):
    """Minimum distance between period, 2*period, ... and a known schedule."""
    if order.period is None and order.first < period:
        return period - order.first
    step = gcd(period, order.period) if order.period else period
    return min(order.first % step, -order.first % step)


def stagger(orders, window):
    """Vary periodic relief only. Other relief orders always share a future multiple."""
    orders = list(orders)
    changes = {}
    for guard in orders:
        if guard.role != '补防' or not guard.period or guard.first != guard.period:
            continue
        peers = [o for o in orders if o.owner == guard.owner and o.first is not None
                 and o.sites & guard.sites and not (o.role == '补防' and o.period)]
        if not any(first_overlap(guard, o) is not None for o in peers):
            continue

        def score(period):
            return min(relief_gap(period, o) for o in peers), -abs(period-guard.period), period

        candidates = range(max(1, guard.period-window), guard.period+window+1)
        gap, _, best = max(map(score, candidates))
        if gap:
            changes[guard.name] = best
    return changes


def resolve_trips(m, cls, orders, trips, *, dual=True, triple=False):
    """Resolve the two follow-ups in order, letting the first delay the second scout.

    Times are projected from completed production plus six assembly ticks.
    Travel is supplied separately. Never guess the order of simultaneous events.
    """
    tr,_,ev,_,_,_ = trigger_tables(sections(m))
    timers = {v.split(',')[2]:int(ev[k][0][2]) for k,v in tr.items() if ev[k][0][0]=='13'}
    resolved = list(orders)
    notes = []
    for branch,trip in zip(cls.rounds,trips,strict=True):
        scout = next(o for o in resolved if o.name==branch.scout)
        group = factories(resolved)[scout.owner]
        queue = production_queue(group,scout.first,dual,triple=triple)
        finish = next(end for o,_,_,end in queue if o==scout)
        depart = (finish+FRAMES-1)//FRAMES+6
        timeout = timers[branch.scout+' timeout']
        if trip<0 or trip==timeout:
            raise ValueError('行军时长要非负，抵达与超时同刻的先后未知')
        name = branch.advance if trip<timeout else branch.fallback
        due = depart+min(trip,timeout)+timers[name]
        if due==branch.deadline:
            raise ValueError('跟进与截止同刻的先后未知')
        if due>branch.deadline:
            name = '已过截止'
        resolved = [replace(o,first=due) if o.name==name else o for o in resolved
                    if o.name not in (branch.advance,branch.fallback) or o.name==name]
        notes.append((depart,trip,name,due))
    return resolved,notes


def northern_batches(m, cls, orders, trips, until):
    """Recompute branch times under the three-factory assumption, before filtering the queue."""
    plan,notes = resolve_trips(m,cls,orders,trips,dual=False,triple=True)
    owner = next(o.owner for o in plan if o.name==cls.rounds[0].scout)
    group = factories(plan)[owner]
    queue = list(production_queue(group,until,triple=True))
    return notes,queue


def response_timing(groups, line, until, loss=None):
    """First interception, counter and follow-up. Only the local base loses a factory."""
    intercept = f'Intercept {line}'
    raid = f'Counter raid {line}'
    first = {}
    for group in groups.values():
        local = any(o.name==intercept for o in group)
        if not local and not any(o.name==raid for o in group):
            continue
        for o,request,start,end in production_queue(group,until,True,loss=loss if local else None):
            if o.name in (intercept,raid,raid+' follow') and o.name not in first:
                first[o.name] = tuple((t+FRAMES-1)//FRAMES for t in (request,start,end))
    return {name:first[name] for name in (intercept,raid,raid+' follow') if name in first}

"""离线核对正式关卡的工厂请求。只读成品或在临时目录生成，不发布地图。"""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from heapq import heappop, heappush
from itertools import combinations
from math import dist, gcd, inf, lcm, sqrt
from pathlib import Path
from tempfile import TemporaryDirectory

from missions.air_audit import check_air_timing, sync_trial
from missions.attack_branches import branch_trial, response_trial, verify_branches
from missions.factory_audit import (FRAMES, FactoryLoss, budget, factories, loss_impact, missing,
                                    production_queue, report_pressure, shift_starts)
from missions.pipeline import checked_generate, verify_published
from missions.registry import lookup, variants
from missions.validators.common import inspect_layout, sections, trigger_tables
from missions.validators.orders import production_site


# Historical open-targeting observations. Match both composition and the entire
# script. In particular, a V3 power raid is not the tested V3 siege order.
OPEN_CASES = {
    (('4,HTNK',), ('0,1',)): 'rhino4open',
    (('5,HTNK',), ('0,1',)): 'rhino5',
    (('1,ZEP',), ('0,2', '0,1')): 'kirovdirect',
    (('3,ZEP',), ('0,2', '0,1')): 'kirov3',
    (('2,V3',), ('0,7', '0,1')): 'v3pair',
    (('4,HTNK',), ('0,9', '0,1')): 'flankloop',
}


@dataclass(frozen=True)
class Order:
    name: str
    owner: str
    role: str
    first: int | None  # None means the start depends on an unknown event.
    period: int | None  # None means one request.
    force: tuple[str, ...]
    script: tuple[str, ...]
    restricted: bool
    stop: int | None = None  # Exclusive. A breach closes future requests only.

    @property
    def sites(self):
        return {production_site(row.split(',')[1]) for row in self.force}

    @property
    def contrast(self):
        return OPEN_CASES.get((self.force, self.script)) if self.restricted else None


def read_orders(m, cls, lab_at=None, *, breaches=None):
    """Read a validated project map. Collapse the starter and its action 53 loop."""
    sec = sections(m)
    triggers, _, events, actions, _, modes = trigger_tables(sec)
    assaults = {o.name for o in cls.production.assaults} if cls.production else set()
    clock = cls.production.air_clock if cls.production else None
    lab = next((i for i, v in sec('VariableNames').items() if v == 'AlliedLabSeen,0'), None)
    breaches = breaches or {}
    variables = sec('VariableNames')
    alarms = {i:int(v[6:-2]) for i,v in variables.items() if v.startswith('Breach')}
    windows = {i:int(v[10:-2]) for i,v in variables.items() if v.startswith('RaidWindow')}

    def numbered(key):
        table = sec(key)
        return tuple(table[i] for i in sorted((i for i in table if i.isdigit()), key=int))

    for key, rows in actions.items():
        if triggers[key].split(',')[3] != '0':  # disabled loops are read via their starter
            continue
        for op, _, team_id, *_ in rows:
            if op != '4':
                continue
            team = sec(team_id)
            if team['House'] not in cls.enemy_countries:
                continue
            name = team['Name']
            role = '补防' if team['Reinforce'] == 'yes' else '进攻' if name in assaults else '支援'
            loop = next((arg for action, _, arg, *_ in rows if action == '53'), None)
            if modes[key] == '2':
                loop = key  # periodic garrisons repeat from the opening
            period = int(events[loop][0][2]) if loop and events[loop][0][0] == '13' else None
            first = None
            stop = None
            event, *conditions = events[key]
            if (event[0]=='13' and len(conditions)==1 and conditions[0][0]=='37'
                    and conditions[0][2] in alarms):
                first = int(event[2])
                stop = breaches.get(alarms[conditions[0][2]])
            elif (event[0]=='13' and len(conditions)==2 and conditions[0][2] in windows
                  and conditions[1][2] in alarms):
                crossed = breaches.get(alarms[conditions[1][2]])
                if crossed is None:
                    continue
                name += ' follow'
                role = '进攻'
                first = max(windows[conditions[0][2]],crossed)+int(event[2])
            elif event[0]=='36' and event[2] in alarms:
                first = breaches.get(alarms[event[2]])
            elif event[0]=='1' and name.startswith('Intercept '):
                first = breaches.get(int(name.split()[-1]))
            elif event[0] == '13' and (not loop or len(events[loop]) == 1):
                if not conditions:
                    first = int(event[2])
                elif lab_at is not None and conditions == [('36', '0', lab)]:
                    # Observed in kirovlab. This is a scenario, not a battle prediction.
                    first = lab_at + int(event[2])
            order = Order(name, team['House'], role, first, period, numbered(team['TaskForce']),
                          numbered(team['Script']), team['OnlyTargetHouseEnemy'] == 'yes',stop)
            if clock and clock.name==name and lab_at is not None:
                for i,tick in enumerate(clock.starts(lab_at),1):
                    label = name if i==1 else f'{name} phase {i}'
                    yield replace(order,name=label,first=tick,period=clock.cycle)
            else:
                yield order


def requested_units(orders, until):
    """Count nominal attack slots through an inclusive timer, before any queue or team limits."""
    units = Counter()
    requests = 0
    for order in orders:
        end = min(until,order.stop-1) if order.stop is not None else until
        if order.role != '进攻' or order.first is None or order.first > end:
            continue
        count = 1 + (end-order.first)//order.period if order.period else 1
        requests += count
        for row in order.force:
            n, unit = row.split(',')
            units[unit] += count*int(n)
    return requests, units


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


def trial(cls, changes, targets=(), *, first_only=False):
    """Create a temporary subclass, without changing the registry or shared orders."""
    field = 'first_at' if first_only else 'period'
    guards = tuple(replace(g, **{field:changes[g.name]}) if g.name in changes else g
                   for g in cls.production.guards)
    assaults = tuple(replace(o, only_target_house_enemy=False) if o.name in targets else o
                     for o in cls.production.assaults)
    overrides = {wp:False for wp in cls.flank_responses if f'Counter raid {wp}' in targets}

    class Candidate(cls):
        production = replace(cls.production, guards=guards, assaults=assaults)
        flank_target_overrides = {**cls.flank_target_overrides, **overrides}

    return Candidate


def verify_trial(original, alternate, changes, targets, *, first_only=False):
    """Allow only the declared guard clocks and individual TeamType flags to differ."""
    sec = sections(original)
    expected = {}
    if changes and not first_only:
        events = sec('Events').copy()
        timers = {name+' relief':period for name,period in changes.items()}
        for key, row in sec('Triggers').items():
            label = row.split(',')[2]
            if label in timers:
                events[key] = f'1,13,0,{timers[label]}'
        expected['Events'] = events
    for key in sec('TeamTypes').values():
        team = sec(key)
        if team['Name'] in targets:
            expected[key] = {**team, 'OnlyTargetHouseEnemy':'no'}
    changed = {k for k in original.sec.keys() | alternate.sec.keys()
               if original.sec.get(k) != alternate.sec.get(k)}
    if changes and first_only:
        # Extra trigger references and disabled loops have already been read
        # back by verify_factories. No other map or team changes are allowed.
        changed -= {'Triggers','Tags','Events','Actions'}
    new = sections(alternate)
    if changed != expected.keys() or any(new(k) != v for k,v in expected.items()):
        raise ValueError('临时方案改变了预期之外的地图字段')


def land_distances(land, goal):
    """Geometric distances to a shared landmark. No corner cuts or terrain speeds."""
    if goal not in land:
        return {}
    best = {goal: 0.0}
    queue = [(0.0, goal)]
    steps = [(dx, dy, sqrt(2) if dx and dy else 1)
             for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]
    while queue:
        cost, (x, y) = heappop(queue)
        if cost > best[x, y]:
            continue
        for dx, dy, length in steps:
            pos = x+dx, y+dy
            if pos not in land or cost+length >= best.get(pos, inf):
                continue
            if dx and dy and ((x+dx, y) not in land or (x, y+dy) not in land):
                continue
            best[pos] = cost+length
            heappush(queue, (best[pos], pos))
    return best


def factory_routes(m, cls, attacks, waypoint=6):
    """Compare possible factories by owner. A team is not tied to one factory."""
    if waypoint not in m.wp:
        raise ValueError(f'缺少比较路点 {waypoint}')
    layout = inspect_layout(m, sections(m), cls)
    goal = m.wp[waypoint]
    free = land_distances(layout.land, goal)
    occupied = land_distances(layout.land-layout.occupied, goal)
    ground, air = set(), set()
    for order in attacks:
        for row in order.force:
            unit = row.split(',')[1]
            if production_site(unit) == 'NAWEAP':
                (air if unit == 'ZEP' else ground).add(order.owner)
    for kind, house, name, (x, y), _ in m.objects:
        owner = house.removesuffix(' House')
        if kind != 'Structures' or name != 'NAWEAP' or owner not in ground | air:
            continue
        # The vehicle at (+4,+1) in dual6 is still on the last foundation
        # column. Start the walk on the first free tile outside that edge.
        exit_cell = x+5, y+1
        yield (owner, layout.coords[x+1, y+1],
               free.get(exit_cell, inf) if owner in ground else None,
               occupied.get(exit_cell, inf) if owner in ground else None,
               dist((x+2, y), goal) if owner in air else None)


def paired_air(air, armor, lead):
    """One hypothetical cycle, anchored to armor without advancing the air unlock."""
    if (air.first is None or armor.first is None or not air.period or not armor.period
            or air.period < armor.period):
        return ()
    cycle = lcm(armor.period, air.period)
    first = armor.first-lead
    if first < air.first:
        first += (air.first-first+armor.period-1)//armor.period * armor.period
    # Snap each ideal interval to the preceding armor slot. The cycle retains
    # exactly the original number of requests, including the wraparound interval.
    return tuple(replace(air, first=first + t//armor.period * armor.period, period=cycle)
                 for t in range(0, cycle, air.period))


def report_routes(m, cls, orders, lead):
    attacks = [o for o in orders if o.role == '进攻']
    print('到路点 6 的参考距离（格）  重工 UV  陆路 / 开局单位不动 / 飞艇直线')

    def show(value):
        return '—' if value is None else '不通' if value == inf else f'{value:.1f}'

    for owner, (u, v), *lengths in factory_routes(m, cls, attacks):
        print(f'  {owner}  ({u:g},{v:g})  ' + ' / '.join(map(show, lengths)))
    print('  仅比较几何路程，未指定出车工厂、实际目标或接战时刻。')
    armor_groups = defaultdict(list)
    for o in attacks:
        if o.period and len(o.force) == 1 and o.force[0].endswith(',HTNK') and o.script == ('0,1',):
            armor_groups[o.first, o.period].append(o)
    for air in attacks:
        if not air.period or not any(row.endswith(',ZEP') for row in air.force):
            continue
        for group in armor_groups.values():
            armor = group[0]
            name = ' / '.join(o.name for o in group)
            cycle = lcm(air.period, armor.period)
            print(f'  {air.name} 对 {name}  每轮空袭相对装甲计时偏移 +{air.period % armor.period}，'
                  f'{cycle//air.period} 轮后重复（周期 {cycle}）')
            if lead is None:
                continue
            plan = paired_air(air, armor, lead)
            if not plan:
                print('    首单未知或空袭更频繁，跳过配对。')
                continue
            starts = [o.first for o in plan]
            gaps = [b-a for a,b in zip(starts, starts[1:]+[starts[0]+cycle])]
            peers = {o.name for o in orders if o is not air and o.owner == air.owner
                     and o.sites & air.sites and any(first_overlap(p, o) is not None for p in plan)}
            print(f'    假设空袭比装甲早 {lead}  原首单 {air.first}  候选 {starts}  循环间隔 {gaps}  '
                  f'同方同类工厂同刻请求（已知排期） {", ".join(sorted(peers)) or "无"}')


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


def report_northern_batches(m, cls, orders, trips, until):
    notes,queue = northern_batches(m,cls,orders,trips,until)
    print('另算北岭三厂，按旧局同型三辆的最长工时，各单均新造，不调余车。队列表只算到出厂。')
    for depart,travel,name,due in notes:
        print(f'  先遣预计出发 {depart}  假设行军 {travel}  跟进 {name}  计时 {due}')
    print('  各队首单  请求帧 / 估计开工帧 / 估计末批出厂帧')
    for order,tick,start,end in queue:
        if order.first==tick//FRAMES:
            print(f'  {order.name}  {tick} / {start} / {end}')
    print(f'  共 {len(queue)} 单，累计排队 {sum(start-tick for _,tick,start,_ in queue)} 帧。'
          '出厂不保证入队。')


def branch_windows(cls, current, branch):
    """Bound each follow-up by its deadline. Every integer signal time is hypothetical."""
    config = {o.name:o for o in cls.production.assaults}
    scout = config[branch.scout]
    for name, offset in ((branch.advance, 0), (branch.fallback, scout.arrival_timeout)):
        earliest = scout.first + offset + config[name].first
        window = replace(current[name], first=earliest, period=1)
        possible = []
        for peer in current.values():
            if peer.first is None or peer.owner != window.owner or not peer.sites & window.sites:
                continue
            tick = first_overlap(window, peer)
            if tick is not None and tick < branch.deadline:
                possible.append((tick, peer.name))
        yield name, earliest, branch.deadline-1, sorted(possible)


def report_branches(path, cls, timeout, lab_at):
    branched, rounds = branch_trial(cls, timeout)
    result, _, _ = checked_generate(path, branched)
    count = verify_branches(result, rounds)
    current = {o.name:o for o in read_orders(result, branched, lab_at)}
    print(f'临时替换北岭前两轮  出发后时限 {timeout}  {count} 种信号组合通过')
    for branch in rounds:
        print(f'  {current[branch.scout].first}  {branch.scout}  关闭跟进 {branch.deadline}')
        for name, start, end, peers in branch_windows(branched, current, branch):
            conflicts = ' / '.join(f'{tick} {peer}' for tick,peer in peers)
            label = '到位' if name == branch.advance else '超时'
            print(f'    {label} → {name}  理论请求范围 {start}–{end}  可能同刻（各取首次） {conflicts or "无"}')
    for name in ('North tesla', 'North heavy'):
        print(f'  {name}  恢复计时 {current[name].first}  周期 {current[name].period}')
    print('  未出发则本轮不追加。范围未扣生产和行军，截止同刻不计。分支未纳入上面的同刻统计。')
    return branched


def report_responses(path, cls, at, lab_at, until):
    candidate = response_trial(cls)
    m,_,_ = checked_generate(path,candidate)
    if candidate.production.air_pair:
        check_air_timing(m,candidate.production)
    print(f'临时持续反扑  假设在 {at} 分别首次越过两条警戒线，同刻按越线先处理。')
    for line,old in sorted(candidate.production.handoffs.items()):
        orders = list(read_orders(m,candidate,lab_at,breaches={line:at}))
        by_name = {o.name:o for o in orders}
        raid = by_name[f'Counter raid {line}']
        follow = by_name[raid.name+' follow']
        prev = by_name[old.name]
        if (raid.first!=at or prev.stop!=at or follow.first!=max(old.first,at+old.period)
                or follow.period!=old.period or follow.force!=raid.force or follow.owner!=prev.owner):
            raise ValueError('跨区反扑交接不符')
        clashes = [(t,b if a==follow.name else a) for t,_,_,a,b in overlaps(orders) if follow.name in (a,b)]
        print(f'  线 {line}  {old.name} 停单  {raid.owner} 当刻反扑  '
              f'{follow.first} 起每 {follow.period} 请求 {"/".join(follow.force)}  '
              f'后续同刻 {sorted(clashes) or "无"}')
        if until is not None:
            count,units = requested_units([prev,follow],until)
            print(f'    截至 {until} 该路后期袭击 {count} 次 {dict(units)}，另计即时反扑。')


def report_sync(path, cls, lead, lab_at, until):
    candidate = sync_trial(cls, lead)
    m, _, _ = checked_generate(path, candidate)
    clock = candidate.production.air_clock
    check_air_timing(m, candidate.production)
    gaps = [b-a for a,b in zip(clock.offsets, (*clock.offsets[1:],clock.cycle))]
    print(f'临时地空同步  参照 {candidate.production.air_pair.armor}  提前 {lead}  间隔 {gaps}  '
          f'同一飞艇队  {clock.step} 种晚建余数通过')
    print('  假设动作 57 能清除过期信号。就绪和装甲信号同刻时，先后顺序可能使首单再等一个装甲周期。')
    if lab_at is not None:
        orders = list(read_orders(m,candidate,lab_at))
        air = [o for o in orders if any(s.endswith(',ZEP') for s in o.force)]
        print(f'  首个循环的空袭计时 {[o.first for o in air]}  '
              f'配对装甲 {[o.first+lead for o in air]}')
        collisions = [row for row in overlaps(orders) if any(o.name in row[-2:] for o in air)]
        print(f'  空袭与其余已知订单同方同类工厂同刻 {len(collisions)} 对')
        if until is not None:
            print(f'  同步后截至 {until}  飞艇编制名额 {requested_units(air,until)[1]["ZEP"]}')
    return candidate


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


def report_shore(orders, sites, line, loss, until):
    owner = next(o.owner for o in orders if o.name==f'Intercept {line}')
    groups = factories(orders)
    for base,group in groups.items():
        if any(o.name in (f'Intercept {line}',f'Counter raid {line}') for o in group):
            if sites[base+' House','NAWEAP'] != 2 or missing(group):
                raise ValueError(f'{base} 需要两座开局重工和已知生产样本')
    print('  双厂完好时首次响应  请求 / 估计开工 / 估计造齐（向上取整，不含行军）')
    intact = response_timing(groups,line,until)
    damaged = response_timing(groups,line,until,loss) if loss is not None else intact
    for name,(request,start,end) in intact.items():
        _,a,b = damaged[name]
        change = f'  拆厂后开工 / 造齐 {a} / {b}' if (start,end)!=(a,b) else ''
        print(f'    {name}  {request} / {start} / {end}{change}')
    follow = next(o for o in orders if o.name==f'Counter raid {line} follow')
    if follow.first > until:
        print(f'    截至 {until} 尚未到续攻首单 {follow.first}，不能据此判定续攻失效。')
    if loss is None:
        return
    group = groups[owner]
    restore = '期内未重建' if loss.restored is None else f'{loss.restored} 恢复双厂'
    print(f'  {owner} 在 {loss.at} 拆掉一厂，{restore}。已开工的单车或同型一对保留，后续按开工帧换速。')
    print(f'  至 {until} 本地重工累计造齐进攻队（完好 → 拆厂），即时支援占用工厂但不计入队数。')
    for label,selected in (('含补防',group),('不计补防',[o for o in group if o.role!='补防'])):
        result = loss_impact(selected,until,loss)
        timing = ''
        if loss.restored is not None:
            when = result.recovered if result.recovered is not None else '截至终点仍未追平'
            timing = f'  重建后全部订单追平计时 {when}'
        print(f'    {label}  {result.intact} → {result.damaged}  最大差距 {result.peak_gap} 队{timing}')


def report(spec, *, published=False, lab_at=None, window=0, routes=False, lead=None,
           open_targets=False, branch_timeout=None, until=None, sync_air=None, queue=False, shift=0,
           react_at=None, trips=None, react_line=None, loss=None):
    cls = spec.cls
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/spec.filename
        m, _, _ = verify_published(spec) if published else checked_generate(path, cls)
        active = cls.production.handoffs if cls.production else {}
        lines = active if react_line is None else (react_line,)
        breaches = {line:react_at for line in lines} if react_at is not None else {}
        orders = list(read_orders(m, cls, lab_at, breaches=breaches))
        sites = Counter((house, unit) for kind, house, unit, _, _ in m.objects if kind == 'Structures')
        print(f'\n{spec.out.name}  |  {"成品读回" if published else "源码试生成"}')
        if breaches:
            where = '两岸外线' if react_line is None else f'外线 {react_line}'
            print(f'假设在 {react_at} 首次越过{where}，越线优先。即时拦截和反扑单列为支援。')
            for o in orders:
                if o.stop is not None or o.name.endswith(' follow'):
                    stop = o.stop if o.stop is not None else '—'
                    print(f'  {o.name}  首单 {o.first}  周期 {o.period}  停止 {stop}')
        if trips is not None:
            original_orders = orders
            orders,notes = resolve_trips(m, cls, orders, trips)
            print('按双厂样本估算北岭出车，磁能与飞艇串行，造齐后再等 6 计时单位出发。')
            for depart,travel,name,due in notes:
                print(f'  先遣出发 {depart}  假设行军 {travel}  跟进 {name}  计时 {due}')
        attacks = [o for o in orders if o.role == '进攻']
        # Air phases reuse a TeamType. Immediate counter raids are counted as support.
        teams = {o.name.split(' phase ')[0]:o for o in attacks}
        print(f'进攻 {len(teams)}  补防 {sum(o.role == "补防" for o in orders)}  '
              f'进攻队限制选敌 {sum(o.restricted for o in teams.values())}/{len(teams)}')
        for o in orders:
            if o.contrast:
                print(f'  选敌设置不同  {o.name}  对照 {o.contrast}（同编制、同脚本）')
        unknown = Counter(o.role for o in orders if o.first is None)
        if unknown:
            print('  条件时刻未知，未排入时间表  ', '  '.join(f'{k} {v}' for k,v in unknown.items()))
        if lab_at is not None:
            for o in attacks:
                if any(row.endswith(',ZEP') for row in o.force) and o.first is not None:
                    print(f'  {o.name}  首单推演 {o.first}')
        if until is not None:
            count, units = requested_units(orders, until)
            label = '情景推演' if trips is not None or breaches else '原排期'
            print(f'  {label}截至 {until}  已知进攻请求 {count} 次  编制名额 {sum(units.values())}'
                  '（未扣上限、复用和排队）')
            print('  ' + ' / '.join(f'{name} × {n}' for name,n in sorted(units.items())))
            if trips is not None:
                sec = sections(m)
                print('  已知工厂订单按全新造价估算，含补防和已触发的支援，不计采矿收入、难度补贴和重建。')
                for owner in factories(orders):
                    credits = int(sec(owner+' House')['Credits'])*100
                    cost,exceeded = budget([o for o in orders if o.owner==owner],until,credits)
                    print(f'  {owner}  名额总价 {sum(cost.values())}  '
                          f'首次超过启动金 {exceeded if exceeded is not None else "—"}')

        clocks = defaultdict(list)
        for o in attacks:
            if o.first is not None and o.period:
                clocks[o.first, o.period].append(o)
        for (first, period), group in sorted(clocks.items()):
            if len({o.owner for o in group if o.stop is None or o.first<o.stop}) > 1:
                print(f'  跨基地同刻请求  首单 {first}  周期 {period}  ' + ' / '.join(o.name for o in group))

        if routes or lead is not None:
            report_routes(m, cls, orders, lead)
        before = sorted(overlaps(orders))
        print(f'同方同类工厂同刻请求 {len(before)} 对，逐对列首次计时和开局工厂数')
        for tick, owner, site, a, b in before:
            print(f'  {tick:5}  {owner}  {site} × {sites[owner+" House",site]}  {a} / {b}')
        changes = stagger(orders, window) if window and before else {}
        if shift:
            changes = shift_starts(orders, sites, shift, until)
        if window and before and not changes:
            print(f'补防周期 ±{window} 范围内无可消除冲突的调整')
        raids = {f'Counter raid {rally}' for rally in cls.flank_responses}
        targets = {o.name for o in orders if open_targets and o.contrast
                   and (o.role == '进攻' or o.name in raids)}
        updated = orders
        if targets or changes:
            candidate = trial(cls, changes, targets, first_only=bool(shift))
            alternate, _, _ = checked_generate(path, candidate)
            verify_trial(m, alternate, changes, targets, first_only=bool(shift))
            updated = list(read_orders(alternate, candidate, lab_at))
            expected = [replace(o, first=changes[o.name], period=o.period if shift else changes[o.name])
                        if o.role == '补防' and o.name in changes else
                        replace(o, restricted=False) if o.name in targets else o for o in orders]
            if updated != expected:
                raise ValueError('临时方案改变了预期之外的订单')
            if targets:
                print(f'临时放宽选敌 {len(targets)} 队，已读回核对  ' + ' / '.join(sorted(targets)))
            if changes:
                after = sorted(overlaps(updated))
                change = f'只移补防首单 ±{shift}' if shift else f'补防周期 ±{window}'
                print(f'临时错峰方案（{change}）  同刻请求 {len(before)} → {len(after)} 对')
                for o in orders:
                    if o.role == '补防' and o.name in changes:
                        print(f'  {o.name}  {o.first if shift else o.period} → {changes[o.name]}')
                for tick, owner, site, a, b in after:
                    print(f'  仍同刻  {tick}  {owner}  {site}  {a} / {b}')
            cls = candidate
        if (queue or loss is not None) and trips is not None:
            print('下列单双厂比较沿用上面的同一份请求表，仅改变出车耗时。')
        if queue or shift or loss is not None:
            report_pressure(orders, updated, sites, until)
        if queue and trips is not None and sites['Russians House','NAWEAP']==3:
            report_northern_batches(m,cls,original_orders,trips,until)
        if react_line is not None and (queue or loss is not None):
            report_shore(orders,sites,react_line,loss,until)
        if sync_air is not None:
            cls = report_sync(path, cls, sync_air, lab_at, until)
        if branch_timeout is not None:
            cls = report_branches(path, cls, branch_timeout, lab_at)
        if react_at is not None and not active:
            report_responses(path,cls,react_at,lab_at,until)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('mission', type=int, nargs='?', help='关卡号，省略时检查所有正式版本')
    parser.add_argument('--variant', help='版本名，如 rich-start')
    parser.add_argument('--published', action='store_true', help='以已发布成品为基准，默认临时生成')
    parser.add_argument('--lab-at', type=int, help='假设玩家在指定计时获得实验室，首单从此开始计时')
    parser.add_argument('--until', type=int, help='累计原排期中已知进攻请求和兵种名额，含指定计时')
    parser.add_argument('--queue', action='store_true', help='按历史样本推演重工等待，与 --until 同用')
    parser.add_argument('--shift-first', type=int, default=0, metavar='N', help='只挪补防首单，保持周期，含 --queue')
    parser.add_argument('--stagger', type=int, default=0, metavar='N', help='临时试算补防周期上下浮动 N')
    parser.add_argument('--open-targets', action='store_true', help='临时放宽有同编制同脚本接战对照的进攻和跨区反扑')
    parser.add_argument('--branch-timeout', type=int, metavar='N', help='富资金版临时替换北岭前两轮，出发后 N 超时')
    parser.add_argument('--react-at', type=int, metavar='N', help='分别在 N 越过两岸外线，富资金原版临时生成持续反扑')
    parser.add_argument('--react-line', type=int, choices=(14,15), help='协同进攻版只过西岸 14 或东岸 15，配合 --react-at')
    parser.add_argument('--loss-at', type=int, metavar='N', help='在 N 拆掉越线当地一座重工，需 --react-line 和 --until，含 --queue')
    parser.add_argument('--restore-at', type=int, metavar='N', help='假设被拆重工在 N 重建完成')
    parser.add_argument('--trips', nargs=2, type=int, metavar=('FIRST','SECOND'),
                        help='协同进攻版两轮先遣的假设行军时长，按工厂队列推演跟进')
    parser.add_argument('--routes', action='store_true', help='比较重工到路点 6 的距离和地空计时偏移')
    parser.add_argument('--lead', type=int, help='按空袭提前量试算地空配对，需指定 --lab-at，含 --routes')
    parser.add_argument('--sync-air', type=int, metavar='N', help='临时生成地空同步触发器，飞艇比首支正面犀牛早 N')
    args = parser.parse_args(argv)
    if args.variant is not None and args.mission is None:
        parser.error('--variant 需要关卡号')
    if (args.queue or args.shift_first) and not args.until:
        parser.error('--queue 和 --shift-first 需要正数 --until')
    if args.shift_first and args.stagger:
        parser.error('请分别比较 --shift-first 和 --stagger')
    if args.lead is not None and args.lab_at is None:
        parser.error('--lead 需要 --lab-at')
    if args.lead is not None and args.sync_air is not None:
        parser.error('--lead 仅用于试算，生成候选时请单独指定 --sync-air')
    coordinated = args.mission==1 and args.variant in ('rich-assault','rich-sortie')
    if args.trips is not None and not coordinated:
        parser.error('--trips 需要第一关 rich-assault 或 rich-sortie')
    alternate = any((args.open_targets,args.stagger,args.shift_first,args.sync_air is not None,
                     args.lead is not None))
    if coordinated and alternate:
        parser.error('协同进攻版已包含选敌、错峰和空袭调整。临时改动请用 rich-start 作为基准')
    if args.react_at is not None and (not (coordinated or (args.mission,args.variant)==(1,'rich-start')) or args.react_at<0):
        parser.error('--react-at 需要南湾富资金版或协同进攻版和非负计时')
    if args.react_line is not None and (not coordinated or args.react_at is None):
        parser.error('--react-line 需要第一关 rich-assault 或 rich-sortie 和 --react-at')
    if args.restore_at is not None and args.loss_at is None:
        parser.error('--restore-at 需要 --loss-at')
    loss = None
    if args.loss_at is not None:
        if args.react_line is None or not args.until:
            parser.error('--loss-at 需要 --react-line 和正数 --until')
        if not 0 <= args.loss_at <= args.until or args.react_at > args.until:
            parser.error('越线与拆厂计时应在统计范围内')
        if args.restore_at is not None and not args.loss_at < args.restore_at <= args.until:
            parser.error('重建应晚于拆厂且不超过统计终点')
        loss = FactoryLoss(args.loss_at,args.restore_at)
    if args.branch_timeout is not None:
        if (args.mission, args.variant) != (1, 'rich-start'):
            parser.error('--branch-timeout 需要 1 --variant rich-start')
        if args.branch_timeout <= 0:
            parser.error('行军时限必须为正整数')
    if any(n is not None and n < 0 for n in (args.stagger,args.lab_at,args.lead,args.until,args.sync_air,args.shift_first)):
        parser.error('计时和浮动范围需为非负整数')
    try:
        selected = variants() if args.mission is None else [lookup(args.mission, args.variant or 'default')]
    except ValueError as error:
        parser.error(str(error))
    print('仅推演动作 4 的请求时刻。直接增援不占工厂，同刻请求无法证明积压或同时接战。')
    if args.lab_at is not None:
        print(f'按试验场晚建情形推演，实验室计时 {args.lab_at}，正式大图未实测。')
    failures = []
    for spec in selected:
        if spec.key in ('rich-assault','rich-sortie') and alternate:
            print(f'{spec.cls.title}已包含这些调整，临时方案只比较原始版本。')
            continue
        try:
            report(spec, published=args.published, lab_at=args.lab_at, window=args.stagger,
                   routes=args.routes, lead=args.lead, open_targets=args.open_targets,
                   branch_timeout=args.branch_timeout, until=args.until, sync_air=args.sync_air,
                   queue=args.queue, shift=args.shift_first, react_at=args.react_at, trips=args.trips,
                   react_line=args.react_line, loss=loss)
        except (OSError, ValueError) as error:
            failures.append(f'{spec.out.name} 校验失败  {error}')
    if failures:
        parser.exit(1, '\n'.join(failures)+'\n')


if __name__ == '__main__':
    main()

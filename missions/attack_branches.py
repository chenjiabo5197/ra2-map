"""South Bay alternatives and the proving ground's independent vanguard rounds."""
from dataclasses import dataclass, replace
from itertools import product

from missions.levels.rich_start import RichStart
from missions.validators.common import require, sections, trigger_tables


@dataclass(frozen=True)
class Branch:
    scout: str
    advance: str
    fallback: str
    deadline: int
    waypoint: int


def handoff_orders(orders):
    """Let each existing cross-base response take over its own lane's late raid."""
    lines = {'East power raid':14, 'West miners raid':15}
    require(lines.keys()<={o.name for o in orders}, '缺少后期经济袭击订单')
    return tuple(replace(o,handoff_on_breach=lines[o.name]) if o.name in lines else o for o in orders)


def response_trial(cls):
    require(issubclass(cls,RichStart), '跨区持续反扑只适用于南湾富资金版')

    class Responding(cls):
        production = replace(cls.production,assaults=handoff_orders(cls.production.assaults))

    return Responding


def northern_orders(orders, timeout, *, follow_delay=None):
    """Substitute two normal northern attack rounds, then resume both original loops."""
    by_name = {o.name:o for o in orders}
    require({'North tesla', 'North heavy', 'West siege'} <= by_name.keys(), '缺少分支原始订单')
    scout, heavy, siege = (by_name[name] for name in ('North tesla', 'North heavy', 'West siege'))
    extra, rounds = branch_orders(scout, heavy, siege, waypoint=11, timeouts=(timeout, timeout),
                                  follow_delay=follow_delay)
    resumed = tuple(replace(o, first=o.first+len(rounds)*o.period)
                    if o in (scout, heavy) else o for o in orders)

    return resumed+extra, rounds


def branch_trial(cls, timeout):
    require(issubclass(cls, RichStart), '两轮分支只适用于南湾富资金版')
    orders, rounds = northern_orders(cls.production.assaults,timeout)

    class Branched(cls):
        production = replace(cls.production, assaults=orders)

    return Branched, rounds


def branch_orders(scout, heavy, siege, *, waypoint, timeouts, follow_delay=None):
    """One independent decision per departure. The lab can vary the travel allowance."""
    gap = heavy.first - scout.first
    require(scout.period and scout.period == heavy.period and 0 < gap < scout.period,
            '北岭先遣和天启必须在同一周期内依次请求')
    # Only the response runs from the signal. Closing and resuming use the original clock.
    delay = gap if follow_delay is None else follow_delay
    require(type(delay) is int and 0 < delay < scout.period,'无效的跟进等待时间')
    rounds = []
    extra = []
    for i, timeout in enumerate(timeouts):
        # Leave one timer unit before the next heavy slot. Do not rely on
        # the ordering of two triggers expiring on the same frame.
        deadline = heavy.first+(i+1)*heavy.period-1
        names = Branch(f'Tesla scout {i+1}', f'Heavy follow {i+1}', f'V3 fallback {i+1}', deadline, waypoint)
        rounds.append(names)
        extra.extend((
            replace(scout, name=names.scout, first=scout.first+i*scout.period, via=(waypoint,),
                    period=None, limit=1, arrival_timeout=timeout),
            replace(heavy, name=names.advance, first=delay, period=None, after_arrival_of=names.scout,
                    request_deadline=deadline),
            replace(siege, name=names.fallback, first=delay, period=None, after_timeout_of=names.scout,
                    request_deadline=deadline),
        ))
    return tuple(extra), tuple(rounds)


def verify_branches(m, rounds):
    """Check exported gates for every joint state, independent of factory or travel time."""
    sec = sections(m)
    triggers, _, events, actions, _, modes = trigger_tables(sec)
    keys = {row.split(',')[2]:k for k,row in triggers.items()}
    states = ('idle', 'moving', 'arrived', 'expired', 'late')
    signals = []
    closed = []
    for branch in rounds:
        end = keys[f'Close follow-ups {branch.deadline}']
        require(events[end]==[('13','0',str(branch.deadline))] and actions[end][0][0]=='56',
                '截止信号必须按开局计时')
        closed.append(actions[end][0][2])
        scout, advance, fallback, watch = (keys[name] for name in
            (branch.scout, branch.advance, branch.fallback, branch.scout+' timeout'))
        require(all(modes[k]=='0' and triggers[k].split(',')[3]=='0' and len(actions[k])==1
                    for k in (scout, advance, fallback, watch, end)), '分支必须为独立的一次性触发器')
        team = sec(actions[scout][0][2])
        script = sec(team['Script'])
        require(script['1']==f'3,{branch.waypoint}' and all(script[i].startswith('39,') for i in ('0','2')),
                '先遣脚本必须在汇合点前后各发一次信号')
        depart, arrive = (script[i].split(',')[1] for i in ('0','2'))
        require(actions[watch][0][0]=='56', '缺少超时标记')
        signals.append((depart, arrive, actions[watch][0][2], watch, advance, fallback))
    flags = {v for row in signals for v in row[:3]} | set(closed)
    require(len(flags)==4*len(rounds) and all(sec('VariableNames')[v].endswith(',0') for v in flags),
            '各轮出发、到位、超时和截止信号必须独立且开局未置位')

    def enabled(k, active):
        # Ask which order may fire once its delay has elapsed. Ignore elapsed
        # time itself. The engine's same-frame event ordering is not known.
        timer, *conditions = events[k]
        require(timer[0]=='13' and all(op in ('36','37') for op,_,_ in conditions),
                '未知分支计时条件')
        return all((flag in active)==(op=='36') for op,_,flag in conditions)

    for scenario in product(states, repeat=len(rounds)):
        rows = list(zip(scenario, signals))
        active = {s[0] for state,s in rows if state!='idle'}
        active.update(s[1] for state,s in rows if state=='arrived')
        for state, (_, _, expired, watch, _, _) in rows:
            require(enabled(watch, active)==(state in ('moving','expired','late')),
                    f'超时计时信号串轮 {scenario}')
            if state in ('expired','late'):
                active.add(expired)
        # A late scout writes Arrival after TimedOut has latched, even if
        # the fallback factory has not started work yet.
        active.update(s[1] for state,s in rows if state=='late')
        for n in range(len(rounds)+1):
            active.update(closed[:n])
            for i, (state, (_, _, _, _, advance, fallback)) in enumerate(rows):
                allowed = enabled(advance, active), enabled(fallback, active)
                expected = (False, False) if i < n else (state=='arrived', state in ('expired','late'))
                require(allowed==expected, f'后续订单分支错误 {scenario} 已截止 {n} 轮')
    return len(states)**len(rounds) * (len(rounds)+1)

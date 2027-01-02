"""Decode scheduled factory requests from a validated map, including alarm-activated patrols."""
from collections import Counter
from dataclasses import dataclass, replace

from missions.validators.common import sections, trigger_tables
from missions.validators.factories import production_site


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
    """Read a validated project map. Only merge a starter with a repeat of the same team."""
    sec = sections(m)
    triggers, _, events, actions, _, modes = trigger_tables(sec)
    assaults = {o.name for o in cls.production.assaults} if cls.production else set()
    guards = {g.name for g in cls.production.guards} if cls.production else set()
    clock = cls.production.air_clock if cls.production else None
    lab = next((i for i, v in sec('VariableNames').items() if v == 'AlliedLabSeen,0'), None)
    breaches = breaches or {}
    variables = sec('VariableNames')
    alarms = {i:int(v[6:-2]) for i,v in variables.items() if v.startswith('Breach')}
    windows = {i:int(v[10:-2]) for i,v in variables.items() if v.startswith('RaidWindow')}

    def numbered(key):
        table = sec(key)
        return tuple(table[i] for i in sorted((i for i in table if i.isdigit()), key=int))

    # A crossing may spawn a team directly (80) or request one (4), and
    # independently enable a different factory order (53). Follow the trigger
    # reference, including when the one-shot action has no factory order.
    patrols = {}
    for source, rows in actions.items():
        if events[source][0][0] != '1':
            continue
        for op, _, target, *_ in rows:
            if op == '53':
                # The alarm's first action deploys at its validated rally.
                patrols[target] = ord(rows[0][7])-ord('A')

    for key, rows in actions.items():
        if triggers[key].split(',')[3] != '0' and key not in patrols:
            continue
        for op, _, team_id, *_ in rows:
            if op != '4':
                continue
            team = sec(team_id)
            if team['House'] not in cls.enemy_countries:
                continue
            name = team['Name']
            role = '补防' if name in guards or key in patrols else '进攻' if name in assaults else '支援'
            loop = next((arg for action, _, arg, *_ in rows if action == '53'
                         and any(a[0]=='4' and a[2]==team_id for a in actions[arg])), None)
            if modes[key] == '2':
                loop = key  # periodic garrisons repeat from the opening
            period = int(events[loop][0][2]) if loop and events[loop][0][0] == '13' else None
            first = None
            stop = None
            event, *conditions = events[key]
            if key in patrols:
                crossed = breaches.get(patrols[key])
                if crossed is not None:
                    first = crossed + int(event[2])
            elif (event[0]=='13' and len(conditions)==1 and conditions[0][0]=='37'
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
            elif event[0]=='1':
                first = breaches.get(ord(team['Waypoint'])-ord('A'))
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


def times(order, until):
    """Inclusive horizon, exclusive cancellation time. No inferred event times."""
    if order.first is None:
        return ()
    end = min(until+1,order.stop) if order.stop is not None else until+1
    return range(order.first,end,order.period or (until+1))


def requested_units(orders, until):
    """Count nominal attack slots through an inclusive timer, before any queue or team limits."""
    units = Counter()
    requests = 0
    for order in orders:
        if order.role != '进攻':
            continue
        count = len(times(order,until))
        if not count:
            continue
        requests += count
        for row in order.force:
            n, unit = row.split(',')
            units[unit] += count*int(n)
    return requests, units

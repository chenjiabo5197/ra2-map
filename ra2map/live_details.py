"""Optional evidence for campaign diagnostics. Each group fails independently."""
from collections import defaultdict
import re
import struct

TEAMS, TRIGGERS, DEFINITIONS, FACTORIES, INFANTRY = 0x866178, 0xA40AA0, 0x866208, 0xA35E90, 0xA35E48
AI_RULES, AI_RULE = 0xA3D260, 0x79B780
TEAM, SCRIPT, TEAM_TYPE, SCRIPT_TYPE, FORCE = 0x7AC950, 0x7A9328, 0x7AC9F0, 0x7A93B8, 0x7AC8A0
TRIGGER, TRIGGER_TYPE, EVENT, ACTION = 0x7AD9E0, 0x7ADA8C, 0x7AD700, 0x7AC65C
UNIT_TYPE, BUILDING_TYPE, FACTORY = 0x7AE328, 0x79D1F8, 0x7A0EE0
AIRCRAFTS, AIRCRAFT_TYPE = 0xA40398, 0x79B678
TYPES = {UNIT_TYPE, BUILDING_TYPE, 0x7A3A78, AIRCRAFT_TYPE}
FOOT, CELL, TAG, TAG_TYPE = 0x7A3540, 0x79DB04, 0x7AC700, 0x7AC7E4
AIRCRAFT = 0x79B12C  # All 1,712 archived single-Eagle samples on original RA2 1.006.
MAX_FLIGHT = 32


def number(data, offset=0):
    return struct.unpack_from('<I', data, offset)[0]


def airborne(obj):
    x,y,z = struct.unpack_from('<iii',obj,136)
    return 0<number(obj,108)<0x80000000 and 0<x<512*256 and 0<y<512*256 and z>0


def ore_slots(unit):
    """Only slot zero is calibrated for the proving ground's standard ore."""
    return struct.unpack_from('<4f', unit, 660)


def label(data):
    raw, end, _ = data.partition(b'\0')
    if not end or not re.fullmatch(rb'[a-zA-Z0-9_][a-zA-Z0-9_. -]*', raw):
        raise ValueError('名称与原版布局不符')
    return raw.decode('ascii')


def vector(read, base, limit):
    _, items, capacity, _, count = struct.unpack('<5I', read(base, 20))
    if not count:
        return ()
    if count > min(capacity, limit):
        raise ValueError('对象数量异常')
    result = struct.unpack(f'<{count}I', read(items, count * 4))
    if not all(result) or len(set(result)) != count:
        raise ValueError('对象列表正在变化')
    return result


class Evidence:
    """Keep bounded reads of known gameplay objects only, never a process dump."""
    def __init__(self, source):
        self.source = source
        self.records = {}
        self.errors = set()
        self.rules = {}
        self.triggers = {}
        self.teams = {}
        self.eagle_sizes = {}
        self.flight_teams = {}
        self.aircraft = {}
        self.power = {}
        self.queues = {}
        self.production = {}
        self.objects = {}
        self.links = defaultdict(list)
        self.plants = defaultdict(list)
        self.span = 0

    def read(self, address, size):
        data = self.source(address, size)
        # Preserve the opening frame for replay. The closing one is stored as a span.
        self.records.setdefault((address, size), data)
        return data

    def checked(self, key, kind, size):
        data = self.read(key, size)
        if number(data) != kind:
            raise ValueError('扩展对象布局变化')
        return data

    def attempt(self, group, fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except (ValueError, OSError, struct.error) as exc:
            self.errors.add(f'{group}缺读({exc})')
            return None

    def typename(self, key):
        data = self.read(key, 100)
        if number(data) not in TYPES:
            raise ValueError('类型不符')
        return label(data[36:])

    def template(self, key):
        team = self.checked(key, TEAM_TYPE, 224)
        code = label(team[36:100])
        script = self.checked(number(team, 216), SCRIPT_TYPE, 564)
        force = self.checked(number(team, 220), FORCE, 212)
        count, size = number(script, 160), number(force, 156)
        if count > 50 or size > 6:
            raise ValueError('脚本或队伍长度异常')
        steps = '→'.join('%d,%d' % struct.unpack_from('<ii', script, 164+8*i) for i in range(count))
        units = [(self.typename(number(force,168+8*i)),number(force,164+8*i)) for i in range(size)]
        members = ' '.join(f'{name}×{amount}' for name,amount in units)
        if units and all(name=='BEAG' and amount>0 for name,amount in units):
            self.eagle_sizes[code] = sum(amount for _,amount in units)
        self.rules[code] = f'{members} 脚本 {label(script[36:100])} [{steps}]'
        return code

    def definition(self, key):
        data = self.checked(key, TRIGGER_TYPE, 180)
        code = label(data[36:100])
        parts = []
        for off, kind, size, title in ((172, EVENT, 56, '事件'), (176, ACTION, 120, '动作')):
            ref = number(data, off)
            for _ in range(64):
                if not ref:
                    break
                step = self.checked(ref, kind, size)
                op = number(step, 44)
                text = f'{title}{op}'
                if kind == ACTION and op in (4, 80) and number(step, 48):
                    text += ' ' + self.template(number(step, 48))
                parts.append(text)
                ref = number(step, 40)
            else:
                raise ValueError('触发链过长')
        self.rules[code] = ' '.join(parts)

    def ai_rule(self, key):
        data = self.checked(key, AI_RULE, 260)
        target, primary = number(data, 216), number(data, 220)
        if target and primary:
            name = self.typename(target)
            if name in ('HARV', 'CMIN'):
                team = self.template(primary)
                code = label(data[36:100])
                self.rules[code] = f'AI 条件对象 {name} 主小队 {team}'

    def trigger(self, key):
        data = self.checked(key, TRIGGER, 68)
        kind = self.checked(number(data, 36), TRIGGER_TYPE, 180)
        if data[64] not in (0, 1):
            raise ValueError('触发状态不符')
        self.triggers[label(kind[36:100])] = data[64]

    def team(self, key):
        data = self.checked(key, TEAM, 156)
        code = self.template(number(data, 36))
        cursor = '?'
        if number(data, 40):
            script = self.checked(number(data, 40), SCRIPT, 48)
            active = self.checked(number(script, 36), SCRIPT_TYPE, 564)
            step, = struct.unpack_from('<i', script, 44)
            cursor = f'{label(active[36:100])}@{step}'
        self.teams[key] = (number(data, 44), f'{code} 实例={key:X} 步位参考={cursor} 编组参考={number(data, 72)}')
        if code in self.eagle_sizes:
            capacity = self.eagle_sizes[code]
            self.flight_teams[key] = (code,capacity)
            if number(data,72):
                self.attempt('黑鹰单机' if capacity==1 else f'黑鹰编队 {code}/{key:X}',
                             self.eagles,key,data,capacity)

    def eagles(self, key, team, capacity):
        """Commit only a complete, checked chain. Keep old single-plane traces readable."""
        count,owner = number(team,72),number(team,44)
        if not owner or not 1<=count<=capacity<=MAX_FLIGHT:
            raise ValueError('编组人数异常')
        size = 1224 if capacity==1 else 1228
        member = number(team,84)
        planes = {}
        ids = {number(p,16) for p in self.aircraft.values()}
        for _ in range(count):
            if not member or member in planes or member in self.aircraft:
                raise ValueError('成员链中断、重复或成环')
            data = self.source(member,size)
            if (len(data)!=size or number(data)!=AIRCRAFT or
                    number(data,1220)!=key or number(data,436)!=owner):
                raise ValueError('机体类别、小队或所属方不符')
            ident = number(data,16)
            if not ident or ident in ids:
                raise ValueError('机体编号无效或重复')
            planes[member] = data
            ids.add(ident)
            member = number(data,1224) if capacity>1 else 0
        # +56 can be any current member, +84 is the head.
        if member or number(team,56) not in planes:
            raise ValueError('成员链与编组不符')
        if capacity>1:
            end = self.source(key,156)
            if any(number(team,i)!=number(end,i) for i in (0,36,44,56,72,84)):
                raise ValueError('采样时编组变化')
        self.records.update({(addr,size):blob for addr,blob in planes.items()})
        self.aircraft.update(planes)

    def player_eagles(self, player):
        """Observe airborne player BEAGs without inferring a team or a player command."""
        keys = vector(self.read,AIRCRAFTS,256)
        pending = {target for owner,target in self.production.values() if owner==player}
        ids = {number(obj,16) for obj in self.aircraft.values()}
        planes = {}
        for key in keys:
            if key in self.aircraft or key in pending:
                continue
            obj = self.checked(key,AIRCRAFT,1456)
            if number(obj,436)!=player or number(obj,1220) or not airborne(obj):
                continue
            kind = self.checked(number(obj,1452),AIRCRAFT_TYPE,100)
            if label(kind[36:])!='BEAG':
                continue
            ident = number(obj,16)
            if not ident or ident in ids:
                raise ValueError('机体编号无效或重复')
            ids.add(ident)
            planes[key] = obj
        if keys!=vector(self.read,AIRCRAFTS,256):
            raise ValueError('飞机列表变化')
        self.aircraft.update(planes)

    def queue(self, key):
        factory = self.checked(key, FACTORY, 108)
        items, capacity, count = (number(factory, i) for i in (64, 68, 76))
        if count > min(capacity, 1024):
            raise ValueError('队列长度异常')
        # Repeated types are valid here, unlike a vector of distinct instances.
        types = struct.unpack(f'<{count}I', self.read(items, 4*count)) if count else ()
        self.queues[key] = ','.join(self.typename(item) for item in types) or '空'
        self.production[key] = (number(factory, 104), number(factory, 84))

    def infantry(self, key):
        data = self.checked(key, FOOT, 1452)
        self.objects[key] = f'{self.typename(number(data, 1448))}#{number(data, 16)}'

    def group(self, base, title, fn):
        keys = vector(self.read, base, 8192)
        for key in keys:
            self.attempt(title, fn, key)
        if keys != vector(self.read, base, 8192):
            raise ValueError('列表变化')

    def collect(self, houses):
        for key in houses:
            data = self.attempt('供电', self.read, key+21200, 32)
            if data is not None:
                self.power[key] = struct.unpack_from('<ii', data)
        for base, title, fn in ((FACTORIES, '生产队列', self.queue), (TEAMS, '小队', self.team),
                                (TRIGGERS, '触发实例', self.trigger), (DEFINITIONS, '触发定义', self.definition),
                                (AI_RULES, 'AI规则', self.ai_rule), (INFANTRY, '步兵', self.infantry)):
            self.attempt(title, self.group, base, title, fn)

    def tag(self, key):
        data = self.checked(key, TAG, 56)
        return label(self.checked(number(data, 36), TAG_TYPE, 100)[36:])

    def location(self, key):
        if key in self.objects:
            return self.objects[key]
        # A destination may also be a terrain cell. Never follow an unknown class.
        if number(self.read(key, 4)) == CELL:
            x, y = struct.unpack_from('<hh', self.checked(key, CELL, 40), 36)
            return f'({x},{y})'
        return '?'

    def miner(self, owner, data):
        fields = [f'#{number(data, 16)}', '任务组=' + '/'.join(map(str, struct.unpack_from('<iii', data, 152))),
                  f'阶段参考={number(data, 168)}']
        ore = ore_slots(data)
        fields.append('矿槽参考=' + '/'.join(f'{x:g}' if 0 <= x <= 10000 else '?' for x in ore))
        for offset, title, resolve in ((52, '标签', self.tag), (48, '关联对象', self.location),
                                       (432, '目标参考', self.location), (1172, '目的地参考', self.location)):
            ref = number(data, offset)
            if ref:
                fields.append(f'{title}={self.attempt(title, resolve, ref) or "?"}')
        team = number(data, 1220)
        fields.append('小队=' + (self.teams.get(team, (None, '?'))[1] if team else '无引用'))
        self.links[owner].append(' '.join(fields))

    def columns(self, owner):
        teams = [text for house, text in self.teams.values() if house == owner]
        return (*self.power.get(owner, ('', '')), ' | '.join(self.plants.get(owner, ())),
                ' | '.join(self.links.get(owner, ())), ' | '.join(teams), ' / '.join(sorted(self.errors)))

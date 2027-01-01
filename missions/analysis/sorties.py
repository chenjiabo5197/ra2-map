"""从南湾 .r2log 逐队核对造齐、选敌和抵近入口。只读回放和参考图。"""
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from ra2map import live, live_report
from ra2map.live_details import number, vector
from ra2map.maplib import Map
from ra2map.terrain import xy
from missions.settings import RED
from missions.validators.common import require, sections


CHECKS = {
    ('Russians','APOC'): ('北岭天启',('Heavy follow 1','Heavy follow 2')),
    ('Arabs','HTK'): ('西岸护航',('West escort','West escort')),
    ('Confederation','HTK'): ('东岸护航',('East escort','East escort')),
}


@dataclass
class Sortie:
    name: str
    first: int
    full: int | None = None
    peak: int = 0
    target: tuple | None = None
    near: set = field(default_factory=set)
    joined: dict = field(default_factory=dict)


def definitions(m, cls, rules):
    """Check the actual force and script, independent of the opening balance."""
    sec = sections(m)
    names = {o.name for o in cls.production.assaults if o.force[0][1] not in ('E2','FLAKT')}
    names.update(f'Counter raid {line}' for line in cls.flank_responses)
    expected = {}
    for key in sec('TeamTypes').values():
        team = sec(key)
        if team['Name'] not in names:
            continue
        force = Counter()
        for i,row in sec(team['TaskForce']).items():
            if i.isdigit():
                n,kind = row.split(',')
                force[kind] += int(n)
        script = team['Script']
        steps = '→'.join(v for i,v in sec(script).items() if i.isdigit())
        units = ' '.join(f'{kind}×{n}' for kind,n in force.items())
        require(rules.get(key)==f'{units} 脚本 {script} [{steps}]',f'回放和参考图队伍定义不一致 {key}')
        expected[key] = team['Name'],team['House'],force
    require({name for name,_,_ in expected.values()}==names,'参考图缺少南湾进攻队')
    return expected


def vehicles(row, detail):
    for key in vector(row.read,live.UNITS,8192):
        # live.sample omits factory products from the on-map object table.
        if key not in detail.objects:
            continue
        unit = row.read(key,1456)
        if live.cell(unit):
            pos = number(unit,136)//256,number(unit,140)//256
            yield unit,detail.objects[key].split('#')[0],pos


def members(row, detail, player, owners, on_map):
    """Use only same-sample, on-map vehicles and identified player objects."""
    found = defaultdict(list)
    for unit,kind,pos in on_map:
        ref = number(unit,1220)
        if ref not in owners or number(unit,436)!=owners[ref]:
            continue
        target = number(unit,552)
        label = None
        if target in detail.objects:
            for size in (1056,1456,1452):
                other = row.records.get((target,size))
                if other and number(other,436)==player:
                    label = detail.objects[target]
                    break
        found[ref].append((kind,pos,label))
    return found


class Tracker:
    def __init__(self, expected, gate, radius):
        self.expected = expected
        self.gate = gate
        self.radius = radius
        self.active = {}
        self.sorties = []
        self.mismatches = 0

    def observe(self, frame, teams, vehicles, *, partial=False):
        # One address can serve another team after disbanding. A missing
        # team list alone is not evidence of a disband.
        if not partial:
            self.active = {a:s for a,s in self.active.items() if a in teams}
        for address,(code,count) in teams.items():
            name,_,force = self.expected[code]
            current = self.active.get(address)
            if current is None or current.name!=name:
                current = self.active[address] = Sortie(name,frame)
                self.sorties.append(current)
            group = vehicles.get(address,())
            if len(group)!=count:
                self.mismatches += 1
                continue
            current.peak = max(current.peak,count)
            if current.full is None and Counter(n for n,_,_ in group)==force:
                current.full = frame
            for kind,(x,y),target in group:
                current.joined.setdefault(kind,frame)
                if target and current.target is None:
                    current.target = frame,target
                if (x-self.gate[0])**2+(y-self.gate[1])**2 <= self.radius**2:
                    current.near.add(frame)


def readiness(sorties, products):
    """Keep absent branches and unresolved sampling ties separate from observed delays."""
    for (house,kind),(label,names) in CHECKS.items():
        group = [s for s in sorties if s.name in names][:2]
        print(label,kind,'本方首次在造',products.get((house,kind),'—'),
              '前两队首次见该兵种入队',[s.joined.get(kind,'—') for s in group])
        if tuple(s.name for s in group)!=names:
            print('  未按顺序观测到两队，跳过先后比较。')
            continue
        first,second = group
        if first.full is None:
            print('  未观测到第一队满编。')
        elif first.full==second.first:
            print('  第一队满编与第二队首见在同次采样，先后未知。')
        else:
            delta = second.first-first.full
            print(f'  第一队满编比第二队首见{"早" if delta>0 else "晚"} {abs(delta)} 帧。')


class BuildingDamage:
    """Adjacent positive HP observations only. A disappearance does not identify a kill."""
    def __init__(self):
        self.previous = {}
        self.drops = {}

    def observe(self, frame, buildings):
        current = {key:hp for key,hp in buildings if hp>0}
        for key,hp in current.items():
            if hp < self.previous.get(key,hp):
                first,_,low = self.drops.get(key,(frame,frame,hp))
                self.drops[key] = first,frame,min(low,hp)
        self.previous = current


def player_buildings(row, detail, player):
    for address,label in detail.objects.items():
        obj = row.records.get((address,1056))
        if obj and number(obj,436)==player and live.cell(obj):
            yield label.partition('(')[0],number(obj,108)


def summarize(sorties, buildings):
    groups = defaultdict(list)
    for s in sorties:
        groups[s.name].append(s)
    print('进攻队  首见实例数  满编数  抵近数  有玩家目标数')
    for name,group in groups.items():
        print(name,len(group),sum(s.full is not None for s in group),
              sum(bool(s.near) for s in group),sum(s.target is not None for s in group))
    print('玩家建筑  首次掉血帧  最后掉血帧  掉血后最低生命  末帧生命')
    for label,values in buildings.drops.items():
        print(label,*values,buildings.previous.get(label,'未见'))
    print('只比较相邻采样仍在场的同号建筑。未归因于特定队伍，可能遗漏瞬毁或采样间修复。')


def report(path, spec, radius=8):
    m = Map(spec.out/spec.filename)
    tracker = None
    damage = BuildingDamage()
    stations = {(spec.cls.owner_at(RED,u),kind,xy(u,v,m.w))
                for kind,u,v in (*spec.cls.armor,*spec.cls.reserve_armor)}
    original,assigned,products = {},{},{}
    last = failures = partial = gap = 0
    for index,(row,(frame,player,mission,sides),detail) in enumerate(live_report.replay(path),1):
        if tracker is None:
            require(mission==spec.filename.upper(),'回放地图文件名不符')
            tracker = Tracker(definitions(m,spec.cls,detail.rules),m.wp[6],radius)
            print('回放各方初始资金', {s.name:s.initial for s in sides if s.active})
            print('仅核对进攻编制和脚本。相同定义不能区分驻军招募标志，请另核对当局地图。')
        if last:
            gap = max(gap,frame-last)
        last = frame
        failures += row.failed
        partial += bool(detail.errors)
        damage.observe(frame,player_buildings(row,detail,player))
        houses = {s.owner:s.name.removesuffix(' House') for s in sides}
        for side in sides:
            for _,kind,_ in side.in_progress.values():
                product = houses[side.owner],kind
                if product in CHECKS:
                    products.setdefault(product,frame)
        teams,owners = {},{}
        for address,(owner,text) in detail.teams.items():
            code = text.split()[0]
            if code in tracker.expected:
                require(houses.get(owner)==tracker.expected[code][1],f'{code} 所属方不符')
                teams[address] = code,number(row.read(address,156),72)
                owners[address] = owner
        on_map = list(vehicles(row,detail))
        for unit,kind,pos in on_map:
            ident,owner,ref = number(unit,16),number(unit,436),number(unit,1220)
            if index==1 and (houses.get(owner),kind,pos) in stations:
                original[ident] = (owner,kind)
            if (original.get(ident)==(owner,kind) and ref in detail.teams
                    and detail.teams[ref][0]==owner):
                assigned.setdefault(ident,(frame,kind,detail.teams[ref][1].split()[0]))
        units = members(row,detail,player,owners,on_map)
        tracker.observe(frame,teams,units,partial=any('小队' in e for e in detail.errors))
    require(tracker is not None,'没有可读取的帧')
    print(f'共 {index} 次采样，末帧 {last}，间隔最大 {gap} 帧，期间失败 {failures} 次，'
          f'扩展缺读 {partial} 次，跳过人数与车辆引用不一致的队伍采样 {tracker.mismatches} 条。')
    print(f'队名  首见  最多人数  满编  首次进入路点 6 周围 {radius} 格  首次指向玩家对象')
    for s in tracker.sorties:
        print(s.name,s.first,s.peak,s.full or '—',min(s.near,default='—'),s.target or '—')
    print(f'首样本原位匹配 {len(original)}/{len(stations)} 辆驻军，可识别的同方小队引用',assigned or '未见')
    readiness(tracker.sorties,products)
    summarize(tracker.sorties,damage)
    print('空地同次采样抵近入口，仅按在队成员统计，不代表命中。')
    for air in tracker.sorties:
        if air.name=='North air':
            peers = [f'{s.name}@{s.first}' for s in tracker.sorties
                     if s.name!=air.name and not s.near.isdisjoint(air.near)]
            print(air.first,' / '.join(peers) or '未见')
    return tracker.sorties

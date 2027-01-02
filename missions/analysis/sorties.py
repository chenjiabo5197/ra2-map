"""从南湾 .r2log 逐队核对造齐、选敌和抵近入口。只读回放和参考图。"""
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from math import dist
from statistics import median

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
    contacts: dict = field(default_factory=dict)
    engagements: dict = field(default_factory=dict)
    armor_near: set = field(default_factory=set)
    launcher_entry: int | None = None
    nearby_armor: tuple = ()
    formed: tuple = ()
    best_crew: Counter | None = None
    missing: Counter = field(default_factory=Counter)
    visits: dict = field(default_factory=dict)
    circuit: tuple = ()


@dataclass
class Contact:
    """Observations of one member in one continuous team instance."""
    first: str = ''
    last: str = ''
    previous_hp: int = 0
    lost_hp: bool = False
    prism: bool = False
    near: int | None = None
    kind: str = ''

    def observe(self, label, hp, locked):
        if label:
            self.last = label.partition('(')[0]
            self.first = self.first or self.last
        self.lost_hp |= 0 < hp < self.previous_hp
        self.previous_hp = hp
        self.prism |= locked


def response_lines(cls):
    """Only vehicle orders. The inner dog and infantry teams need a separate census."""
    lines = {f'Intercept {wp}':wp for wp in cls.intercepts}
    lines.update({g.name:g.rally for g in cls.production.guards if g.factory=='NAWEAP'})
    lines.update({f'Perimeter patrol {wp}':wp for wp,p in cls.perimeter_patrols.items()
                  if p.force[0][1]!='DOG'})
    return lines


def definitions(m, cls, rules, *, extra=()):
    """Check the actual force and script, independent of the opening balance."""
    sec = sections(m)
    names = {o.name for o in cls.production.assaults if o.force[0][1] not in ('E2','FLAKT')}
    names.update(f'Counter raid {line}' for line in cls.flank_responses)
    names.update(extra)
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


def members(row, detail, player, owners, on_map, observations=None, positions=None):
    """Use only same-sample, on-map vehicles and identified player objects."""
    found = defaultdict(list)
    locked = set()
    if observations is not None:
        for unit,kind,_ in on_map:
            if kind=='SREF' and number(unit,436)==player:
                target = number(unit,552)
                other = row.records.get((target,1456))
                if target in detail.objects and other:
                    locked.add(number(other,16))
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
                    if positions is not None and live.cell(other):
                        positions[label] = number(other,136)//256,number(other,140)//256
                    break
        found[ref].append((kind,pos,label))
        if observations is not None:
            ident = number(unit,16)
            observations[ref].append((ident,number(unit,108),ident in locked))
    return found


def post_routes(m, cls):
    """Only multi-stop land guards. End at the initial station to check a return trip."""
    return {g.name:tuple(m.wp[i] for i in (g.destination,*g.via,g.destination))
            for g in cls.production.guards if g.factory=='NAWEAP' and g.via}


class Tracker:
    def __init__(self, expected, gate, radius, *, defenses=(), routes=None):
        self.expected = expected
        self.gate = gate
        self.radius = radius
        self.defenses = defenses
        self.routes = routes or {}
        self.active = {}
        self.sorties = []
        self.mismatches = 0

    def observe(self, frame, teams, vehicles, *, partial=False, observations=None, positions=None):
        # One address can serve another team after disbanding. A missing
        # team list alone is not evidence of a disband.
        if not partial:
            self.active = {a:s for a,s in self.active.items() if a in teams}
        armor,launchers = [],defaultdict(list)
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
            crew = Counter(n for n,_,_ in group)
            if name in self.defenses and (current.best_crew is None or count>current.peak or
                    (count==current.peak and current.missing and crew==force)):
                current.best_crew = crew
                current.missing = force-crew
            current.peak = max(current.peak,count)
            if current.full is None and crew==force:
                current.full = frame
                if observations is not None:
                    owner = self.expected[code][1]
                    current.formed = tuple((owner,kind,obs[0]) for (kind,_,_),obs in
                                           zip(group,observations[address],strict=True))
            for index,(kind,(x,y),target) in enumerate(group):
                current.joined.setdefault(kind,frame)
                if target and current.target is None:
                    current.target = frame,target
                if positions is not None and target in positions:
                    pair = kind,target.split('#')[0]
                    # Retain the first lock and nearest valid sample for each weapon/target class.
                    sample = dist((x,y),positions[target]),frame,target
                    first,closest = current.engagements.get(pair,(frame,sample))
                    current.engagements[pair] = first,min(closest,sample)
                near = (x-self.gate[0])**2+(y-self.gate[1])**2 <= self.radius**2
                if near:
                    current.near.add(frame)
                if current.full is not None and name not in self.defenses:
                    if kind in ('HTNK','TTNK','APOC'):
                        armor.append((address,(x,y)))
                        if near:
                            current.armor_near.add(frame)
                    elif (kind=='V3' and name in ('West siege','East siege')
                          and current.launcher_entry is None and dist((x,y),self.gate)<=15):
                        launchers[address].append((x,y))
                if observations is not None:
                    ident,hp,locked = observations[address][index]
                    route = self.routes.get(name)
                    if route and current.full is not None and not current.circuit:
                        # Do not splice together visits by different vehicles or instances.
                        visits = current.visits.setdefault(ident,[])
                        if dist((x,y),route[len(visits)])<=2:
                            visits.append(frame)
                            if len(visits)==len(route):
                                current.circuit = ident,tuple(visits)
                    track = current.contacts.setdefault(ident,Contact(kind=kind))
                    track.observe(target,hp,locked)
                    if near and track.near is None:
                        track.near = frame
        # Wait until every team has been visited. A rhino at the gate does
        # not place its team's launchers there, nor count as nearby by itself.
        for address,positions in launchers.items():
            team = self.active[address]
            team.launcher_entry = frame
            team.nearby_armor = tuple('同队' if other==address else self.active[other].name
                                      for other,pos in armor if any(dist(pos,p)<=8 for p in positions))


def formation_lags(sorties, factory, deployed, after):
    """Match the first complete roster, never later replacements or just the leader."""
    for s in sorties:
        if s.full is None or s.full<=after or not s.formed:
            continue
        siege = s.name in ('West siege','East siege')
        if not siege and s.name not in ('West armor','East armor','West escort','East escort',
                                        'North heavy','North tesla'):
            continue
        arrived = s.launcher_entry if siege else min(s.armor_near,default=None)
        departure = [deployed[k] for k in s.formed if k in deployed and deployed[k]<=s.full]
        in_factory = [factory[k] for k in s.formed if k in factory and k in deployed
                      and factory[k]<=deployed[k]<=s.full]
        yield (s.name,s.full-s.first,
               max(in_factory)-s.first if len(in_factory)==len(s.formed) else None,
               s.full-max(departure) if len(departure)==len(s.formed) else None,
               arrived-s.full if arrived is not None else None)


def report_formation(sorties, factory, deployed, after):
    groups = defaultdict(list)
    for name,*lags in formation_lags(sorties,factory,deployed,after):
        groups[name].append(lags)
    print('分界帧后满编的队伍，各列为中位帧数及有效队数。按首次满编名单核对所属方、车型和编号。')
    print('队名  首见到满编  最晚首见在造相对队伍首见  末车上图到满编  满编到抵近')
    for name,rows in groups.items():
        stats = []
        for column in zip(*rows):
            valid = [v for v in column if v is not None]
            stats.append(f'{median(valid):g}({len(valid)})' if valid else '—')
        print(name,*stats)


def report_support(sorties, after, radius):
    print('常规攻坚队  首见  满编  V3首次进15格  当次距入圈V3不超过8格的进攻装甲')
    siege = [s for s in sorties if s.name in ('West siege','East siege')]
    launchers = [s for s in siege if s.launcher_entry is not None and s.launcher_entry>after]
    for s in launchers:
        print(s.name,s.first,s.full,s.launcher_entry,dict(Counter(s.nearby_armor)) or '未见')
    print('分界帧后满编但未见 V3 抵近',dict(Counter(s.name for s in siege
          if s.full is not None and s.full>after and s.launcher_entry is None)) or '无')
    print('首次抵近有装甲在旁',sum(bool(s.nearby_armor) for s in launchers),'/',len(launchers),
          '其中有同队犀牛',sum('同队' in s.nearby_armor for s in launchers))
    print(f'北岭主力与两岸装甲同次进入 {radius} 格，按实际在圈采样，不能据此推断命中。')
    for s in sorties:
        if s.name not in ('North heavy','North tesla') or min(s.armor_near,default=0)<=after:
            continue
        peers = [f'{p.name}@{p.first}' for p in sorties
                 if p.name in ('West armor','East armor','West escort','East escort','West siege','East siege')
                 and not s.armor_near.isdisjoint(p.armor_near)]
        print(s.name,s.first,s.full,min(s.armor_near),' / '.join(peers) or '未见')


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


def contact_groups(sorties, after):
    """Select by first arrival, except for ranged siege teams which can fire outside the gate."""
    groups = defaultdict(list)
    for s in sorties:
        if s.name in ('West siege','East siege'):
            event = s.full
        else:
            event = min(s.near,default=None)
        if event is not None and event>after:
            groups[s.name].append(s)
    return groups


def report_contacts(sorties, after, air_sites):
    print(f'第 {after} 帧后首次抵近的队伍，两岸常规攻坚队按满编帧。统计各队在队全程。')
    print('队名  队数  车次  曾被玩家光棱坦克锁定  观察到掉血  首末可识别目标')
    for name,group in contact_groups(sorties,after).items():
        # A tank's target cannot be attributed to the launchers in a mixed team.
        kinds = {c.kind for s in group for c in s.contacts.values()}
        for kind in sorted(kinds) if len(kinds)>1 else (None,):
            rows = [[c for c in s.contacts.values() if kind is None or c.kind==kind] for s in group]
            contacts = [c for row in rows for c in row]
            changes = Counter((c.first or '—',c.last or '—') for c in contacts)
            print(f'{name} {kind}' if kind else name,sum(map(bool,rows)),len(contacts),
                  sum(c.prism for c in contacts),sum(c.lost_hp for c in contacts),
                  ' '.join(f'{a}→{b}×{n}' for (a,b),n in changes.most_common()))
    print('同队按编号去重。首末目标仅取可识别的玩家对象，不能据此归因伤害。')
    print('北岭各轮飞艇首见帧、满编帧、各重工所造飞艇的首次抵近帧（全局）')
    for s in sorties:
        if s.name=='North air':
            arrivals = [f'{air_sites.get(i,"未知厂")}#{i}={c.near if c.near is not None else "—"}'
                        for i,c in s.contacts.items()]
            print(s.first,s.full or '—',*arrivals)


def report_responses(sorties, lines):
    print('区域响应以拦截队首见为时间参考。负数表示该队更早出现。距离取原始 XY 格，选敌和抵近不能证明命中。')
    for wp in sorted(set(lines.values())):
        alarm = next((s.first for s in sorties if s.name==f'Intercept {wp}'),None)
        print(f'防区 {wp}  拦截队首见 {alarm or "未见"}  队伍 / 首见 / 相差帧 / 满编 / 首次选敌帧和最近距离')
        for s in sorties:
            if lines.get(s.name)!=wp and s.name!=f'Counter raid {wp}':
                continue
            contacts = [f'{unit}→{kind} 首见{first} 最近{d:.1f}格@{frame} {target}'
                        for (unit,kind),(first,(d,frame,target)) in s.engagements.items()]
            delta = s.first-alarm if alarm is not None else '—'
            print(s.name,s.first,delta,s.full or '—',' / '.join(contacts) or '未见可定位的玩家目标')
            if s.best_crew is not None and s.full is None:
                print('  首次达到峰值时在队',dict(s.best_crew),'缺编',dict(s.missing))
            if s.circuit:
                print('  满编后同车依次接近各岗并返回首岗（2 格内）',*s.circuit)


def report(path, spec, radius=8, *, after=None, responses=False):
    m = Map(spec.out/spec.filename)
    lines = response_lines(spec.cls) if responses else {}
    tracker = None
    damage = BuildingDamage()
    stations = {(spec.cls.owner_at(RED,u),kind,xy(u,v,m.w))
                for kind,u,v in (*spec.cls.armor,*spec.cls.reserve_armor)}
    original,assigned,products = {},{},{}
    air_sites,factory,deployed = {},{},{}
    last = failures = partial = gap = 0
    for index,(row,(frame,player,mission,sides),detail) in enumerate(live_report.replay(path),1):
        if tracker is None:
            require(mission==spec.filename.upper(),'回放地图文件名不符')
            tracker = Tracker(definitions(m,spec.cls,detail.rules,extra=lines),m.wp[6],radius,
                              defenses=lines,routes=post_routes(m,spec.cls) if responses else None)
            print('回放各方初始资金', {s.name:s.initial for s in sides if s.active})
            print('核对所选编制和脚本。相同定义不能区分路点位置和驻军招募标志，请另核对当局地图。')
        if last:
            gap = max(gap,frame-last)
        last = frame
        failures += row.failed
        partial += bool(detail.errors)
        damage.observe(frame,player_buildings(row,detail,player))
        houses = {s.owner:s.name.removesuffix(' House') for s in sides}
        for side in sides:
            for ident,(site,kind,_) in side.in_progress.items():
                if after is not None or responses:
                    factory.setdefault((houses[side.owner],kind,ident),frame)
                if after is not None and kind=='ZEP' and houses[side.owner]=='Russians':
                    air_sites.setdefault(ident,site)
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
            if after is not None:
                deployed.setdefault((houses.get(owner),kind,ident),frame)
            if index==1 and (houses.get(owner),kind,pos) in stations:
                original[ident] = (owner,kind)
            if (original.get(ident)==(owner,kind) and ref in detail.teams
                    and detail.teams[ref][0]==owner):
                assigned.setdefault(ident,(frame,kind,detail.teams[ref][1].split()[0]))
        observations = defaultdict(list) if after is not None or responses else None
        positions = {} if responses else None
        units = members(row,detail,player,owners,on_map,observations,positions)
        tracker.observe(frame,teams,units,partial=any('小队' in e for e in detail.errors),
                        observations=observations,positions=positions)
    require(tracker is not None,'没有可读取的帧')
    print(f'共 {index} 次采样，末帧 {last}，间隔最大 {gap} 帧，期间失败 {failures} 次，'
          f'扩展缺读 {partial} 次，跳过人数与车辆引用不一致的队伍采样 {tracker.mismatches} 条。')
    if responses:
        for kind in ('HTNK','HTK'):
            built = [f for (owner,typ,_),f in factory.items() if owner==RED and typ==kind]
            print('北岭重工',kind,'在造车号数',len(built),'最早在造帧',min(built,default='—'))
        report_responses(tracker.sorties,lines)
        tracker.sorties = [s for s in tracker.sorties if s.name not in lines]
    print(f'队名  首见  最多人数  满编  首次进入路点 6 周围 {radius} 格  首次指向玩家对象')
    for s in tracker.sorties:
        print(s.name,s.first,s.peak,s.full or '—',min(s.near,default='—'),s.target or '—')
    print(f'首样本原位匹配 {len(original)}/{len(stations)} 辆驻军，可识别的同方小队引用',assigned or '未见')
    readiness(tracker.sorties,products)
    summarize(tracker.sorties,damage)
    if after is not None:
        report_formation(tracker.sorties,factory,deployed,after)
        report_contacts(tracker.sorties,after,air_sites)
        report_support(tracker.sorties,after,radius)
    print('空地同次采样抵近入口，仅按在队成员统计，不代表命中。')
    for air in tracker.sorties:
        if air.name=='North air':
            peers = [f'{s.name}@{s.first}' for s in tracker.sorties
                     if s.name!=air.name and not s.near.isdisjoint(air.near)]
            print(air.first,' / '.join(peers) or '未见')
    return tracker.sorties

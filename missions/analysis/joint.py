"""Read-only replay of the joint exercises and their historical controls."""
from collections import Counter, defaultdict
from hashlib import sha256
from math import dist
from pathlib import Path
from tempfile import TemporaryDirectory

from missions.analysis import lakes, sorties
from missions.checks import flood, inspect_layout, require, sections
from missions.experiments.joint import RELIEF_CASES
from missions.pipeline import checked_generate
from missions.trials import configure
from ra2map import live_report
from ra2map.live_details import AIRCRAFT, AIRCRAFTS, airborne, number, vector
from ra2map.recording.identity import read_metadata


BRIDGE_CASES = ('bridgefront','flankrelief','flankrally',*RELIEF_CASES)
CASES = ('jointpush',*BRIDGE_CASES,'v3gather','splitair')


class FirstCrossing:
    """Keep the original sentry and the scripted scout even when the scout leaves its team."""
    def __init__(self,m,cls):
        self.north = flood(inspect_layout(m,sections(m),cls).land-cls.deck.keys(),m.wp[1])
        self.deck = cls.deck
        self.post = next((p for k,_,n,p,_ in m.objects if k=='Units' and n=='HTNK'),None)
        self.guard = self.scout = None
        self.first = {}
        self.last = {}
        self.hits = {}
        self.previous = {}

    def observe(self,frame,units,opening=False):
        # Only the first sample can identify the original guard. Later recruits
        # can cross its cell or inherit a freed object address.
        current = {}
        for kind,uid,cell,hp,allied,assigned,target in units:
            if not 0<hp<0x80000000:
                continue
            if kind=='HTNK' and not allied and opening and cell==self.post and self.guard is None:
                self.guard = uid
            if kind=='MTNK' and allied and assigned and self.scout is None:
                self.scout = uid
            if kind=='HTNK' and not allied and uid==self.guard:
                label = '驻军'
                if assigned:
                    self.first.setdefault('驻军入队',frame)
            elif kind=='MTNK' and allied and uid==self.scout:
                label = '灰熊'
                if cell in self.deck:
                    self.first.setdefault('灰熊上桥',frame)
                if cell in self.north:
                    self.first.setdefault('灰熊抵北岸',frame)
            else:
                continue
            if target:
                self.first.setdefault(label+'选敌',(frame,target))
            if hp<self.previous.get(label,hp):
                self.hits.setdefault(label,(frame,cell,hp))
            current[label] = hp
            self.last[label] = frame,cell,hp
        self.previous = current

    def report(self):
        print('开局驻军、越线灰熊编号',self.guard,self.scout,'首次观测',self.first,
              '首伤',self.hits,'末见',self.last)


class ShoreBattle(lakes.Battle):
    """Keep individual Scorpion assignments while airborne Hornets are visible."""
    def __init__(self):
        super().__init__()
        self.strike_samples = 0
        self.focus = defaultdict(Counter)
        self.air_pairs = []

    def observe(self,frame,units):
        super().observe(frame,units)
        if not any(key[:2]==(True,'HORNET') for key,_,_ in units.values()):
            return
        self.strike_samples += 1
        aiming = []
        for (player,kind,uid),_,target in units.values():
            if player or kind!='HYD':
                continue
            enemy = units[target][0] if target in units else None
            name = enemy[1] if enemy and enemy[0] else '?'
            self.focus[uid][name] += 1
            if name=='HORNET':
                aiming.append(enemy[2])
        if len(aiming)>=2:
            self.air_pairs.append((frame,len(set(aiming))))

    def report(self):
        super().report()
        print('舰载机在场采样',self.strike_samples,'各海蝎指向次数（? 为无可辨认目标）',
              {uid:dict(counts) for uid,counts in self.focus.items()})
        print('海蝎同时指向舰载机的帧与不同目标数',self.air_pairs)


class FleetEntries:
    """Check actual Allied hull positions, even when several share one waypoint."""
    def __init__(self):
        self.first = {}
        self.last = {}
        self.low = {}
        self.samples = Counter()
        self.stacked = Counter()
        self.shared_hp = Counter()

    def observe(self,frame,ships):
        groups = defaultdict(list)
        for kind,uid,cell,hp in ships:
            if hp<=0 or hp>=0x80000000:
                continue
            key = kind,uid
            self.first.setdefault(key,(frame,cell,hp))
            self.last[key] = frame
            self.low[key] = min(self.low.get(key,hp),hp)
            groups[kind].append((cell,hp))
        for kind,group in groups.items():
            if len(group)<2:
                continue
            self.samples[kind] += 1
            if len({cell for cell,_ in group})<len(group):
                self.stacked[kind] += 1
                if len(set(group))<len(group):
                    self.shared_hp[kind] += 1

    def report(self):
        for key,(frame,cell,hp) in self.first.items():
            print(*key,'首见帧和格位',frame,cell,'末见帧',self.last[key],'初见和最低生命',hp,self.low[key])
        for kind,count in self.samples.items():
            print(kind,'多舰同时在场采样',count,'其中同格',self.stacked[kind],
                  '其中同格且同生命',self.shared_hp[kind])


class RaidFlights:
    """Infer possible launches near the raid's V3s. The log may lack aircraft type names."""
    def __init__(self):
        self.seen = set()
        self.targets = {}
        self.locks = set()
        self.last = {}
        self.missing = 0

    def observe(self,frame,launchers,air):
        for key,point,hp,locked in air:
            if key not in self.seen:
                self.seen.add(key)
                # Match only the first airborne sample to one same-house launcher.
                near = [target for owner,pos,target in launchers if owner==key[0] and dist(pos,point)<=1]
                if hp==50 and len(near)==1 and near[0] and near[0].startswith('GAPOWR#'):
                    self.targets[key] = near[0]
            if key in self.targets:
                self.last[key] = frame
                if locked:
                    self.locks.add(key)

    def sample(self,row,detail,player,vehicles):
        if (AIRCRAFTS,20) not in row.records or any('玩家飞机缺读' in s for s in row.warnings()):
            self.missing += 1
            return
        def point(obj):
            return number(obj,136)/256,number(obj,140)/256
        launchers = [(number(v,436),point(v),detail.objects.get(number(v,552)))
                     for v,kind,_ in vehicles if kind=='V3' and number(v,436)!=player]
        # Match a target address only within the current sample, then use the flight ID.
        aimed = {number(v,552) for v,kind,_ in vehicles if kind=='FV' and number(v,436)==player}
        air = []
        for addr in vector(row.read,AIRCRAFTS,256):
            obj = row.records.get((addr,1456))
            if not obj or number(obj)!=AIRCRAFT or not airborne(obj) or number(obj,436)==player:
                continue
            key = number(obj,436),number(obj,16)
            air.append((key,point(obj),number(obj,108),addr in aimed))
        self.observe(row.frame,launchers,air)

    def report(self,end):
        print('袭电时疑似 V3 弹体，仅按首见位置关联，缺飞机组',self.missing)
        for target in dict.fromkeys(self.targets.values()):
            keys = {key for key,t in self.targets.items() if t==target}
            finished = {key for key in keys if self.last[key]<end}
            print(target,'末帧前消失',len(finished),'其中防空车选中过',len(finished & self.locks),
                  '末帧仍在空中',len(keys-finished))


class Contacts:
    """Only compare adjacent observations of the same living vehicle in the same team."""
    def __init__(self):
        self.previous = {}
        self.hits = defaultdict(list)
        self.overlap = []
        self.cover = {}
        self.assembled = None
        self.assembled_team = None
        self.escort = {}
        self.locks = {}
        self.steps = {}

    def observe(self,frame,groups,mark):
        current = {}
        hurt = set()
        for team,step,crew in groups:
            # The team key includes first sighting, since the engine can reuse an address.
            name = team[0]
            self.steps.setdefault((team,step),frame)
            launchers = [pos for unit,_,pos,hp,_ in crew if unit=='V3' and 0<hp<0x80000000]
            tanks = [pos for unit,_,pos,hp,_ in crew if unit=='HTNK' and 0<hp<0x80000000]
            siege = name in ('V3 siege','Counter raid 1')
            if mark and siege and self.assembled is None and len(launchers)==len(tanks)==2:
                if all(dist(pos,mark)<=3 for pos in launchers+tanks):
                    self.assembled = frame
                    self.assembled_team = team
            for kind,uid,pos,hp,target in crew:
                key = team,kind,uid
                if target and kind in ('V3','HTNK') and name in ('V3 siege','Counter raid 1'):
                    self.locks.setdefault((kind,target),frame)
                if not 0<hp<0x80000000:
                    continue
                if kind=='HTNK' and team==self.assembled_team:
                    distance = min((dist(pos,p) for p in launchers),default=None)
                    stats = self.escort.setdefault(uid,Counter())
                    stats['在队'] += 1
                    stats['末见帧'] = frame
                    if distance is None:
                        stats['未见同队V3'] += 1
                    else:
                        stats['最远格数'] = max(stats['最远格数'],round(distance,1))
                        stats['超过8格'] += int(distance>8)
                current[key] = hp
                if hp>=self.previous.get(key,hp):
                    continue
                hurt.add(name)
                self.hits[team].append(frame)
                if kind=='HTNK' and name in ('V3 siege','Counter raid 1'):
                    nearest = min((dist(pos,p) for p in launchers),default=None)
                    self.cover.setdefault(uid,(frame,round(nearest,1) if nearest is not None else None))
        if {'Kirov sortie','Rhino assault'}<=hurt:
            self.overlap.append(frame)
        self.previous = current


def reference(path,case):
    entry = read_metadata(path).get('entry') or {}
    case = case or entry.get('case')
    require(case in CASES,'无法识别合测配置，旧局请显式指定 --case')
    cls = configure(case)
    with TemporaryDirectory() as folder:
        output = Path(folder)/'all01t.map'
        m,_,_ = checked_generate(output,cls)
        digest = entry.get('sha256')
        if digest:
            require(sha256(output.read_bytes()).hexdigest()==digest,'入口与配置不一致，请复核本局版本')
        else:
            print('旧局无入口哈希，仅比对编制和脚本')
    return m,cls


def replay(path,case=None):
    m,cls = reference(path,case)
    sec = sections(m)
    names = [sec(t)['Name'] for t in sec('TeamTypes').values()]
    lines = sorties.response_lines(cls)
    damage = sorties.BuildingDamage()
    contacts = Contacts()
    naval = defaultdict(ShoreBattle)
    entries = FleetEntries()
    crossing = FirstCrossing(m,cls) if cls.case in BRIDGE_CASES else None
    flights = RaidFlights() if cls.case in (*RELIEF_CASES,'flankrelief','flankrally') else None
    zones = dict.fromkeys(m.tiles,1) if cls.case in RELIEF_CASES else {}
    wp = 24 if cls.case=='jointpush' else cls.flank_assembly.get(1)
    mark = tuple(v+.5 for v in m.wp[wp]) if wp is not None else None
    starts,prisms,shore = {},{},{}
    samples = partial = failed = gap = missing = last = 0
    for row,(frame,player,mission,sides),detail in live_report.replay(path):
        if not samples:
            require(mission=='ALL01T.MAP','战役入口不符')
            definitions = sorties.definitions(m,cls,detail.rules,extra=names)
            tracker = sorties.Tracker(definitions,m.wp[98],8,defenses=lines,routes=sorties.post_routes(m,cls))
            print(cls.case,'首帧',frame)
        samples += 1
        failed += row.failed
        gap = max(gap,frame-last if last else 0)
        last = frame
        partial += bool(detail.errors)
        if zones:
            missing += lakes.observe(row,zones,naval)
            for addr,label in detail.objects.items():
                if label.startswith('NAFLAK#'):
                    obj = row.records.get((addr,1056))
                    if obj:
                        shore[frame] = number(obj,108)
        damage.observe(frame,sorties.player_buildings(row,detail,player))
        houses = {side.owner:side.name.removesuffix(' House') for side in sides}
        for side in sides:
            for uid,(site,kind,_) in side.in_progress.items():
                starts.setdefault((houses[side.owner],kind,uid),(frame,site))
        teams,owners,steps = {},{},{}
        for addr,(owner,text) in detail.teams.items():
            code = text.split()[0]
            if code not in definitions or owner==player:
                continue
            require(houses.get(owner)==definitions[code][1],'队伍所属方不符')
            teams[addr] = code,number(row.read(addr,156),72)
            owners[addr] = owner
            steps[addr] = text.partition('@')[2].partition(' ')[0] or '?'
        vehicles = list(sorties.vehicles(row,detail))
        if crossing:
            crossing.observe(frame,((kind,number(v,16),cell,number(v,108),number(v,436)==player,
                                     bool(number(v,1220)),detail.objects.get(number(v,552)))
                                    for v,kind,cell in vehicles if kind in ('HTNK','MTNK')),
                             opening=samples==1 and frame<225)
        if flights:
            flights.sample(row,detail,player,vehicles)
        if zones:
            entries.observe(frame,((kind,number(unit,16),cell,number(unit,108)) for unit,kind,cell in vehicles
                                   if kind in ('DEST','CARRIER') and number(unit,436)==player))
        positions,observations,xy = {},defaultdict(list),{}
        for unit,kind,_ in vehicles:
            uid = number(unit,16)
            xy[uid] = number(unit,136)/256,number(unit,140)/256
            if kind=='SREF' and number(unit,436)==player:
                hp = number(unit,108)
                prisms[uid] = min(prisms.get(uid,hp),hp)
        found = sorties.members(row,detail,player,owners,vehicles,observations,positions)
        tracker.observe(frame,teams,found,partial=bool(detail.errors),observations=observations,positions=positions)
        groups = []
        for addr,(_,count) in teams.items():
            if len(found[addr])!=count:
                continue
            s = tracker.active[addr]
            crew = [(kind,uid,xy[uid],hp,label.partition('(')[0] if label else None)
                    for (kind,_,label),(uid,hp,_) in zip(found[addr],observations[addr],strict=True)]
            groups.append(((s.name,s.first),steps[addr],crew))
        contacts.observe(frame,groups,mark)
    require(samples>0,'空回放')
    print('末帧',last,'采样',samples,'最大间隔',gap,'读取失败',failed,'缺读样本',partial,
          '人数不符跳过',tracker.mismatches)
    counts = Counter()
    for s in tracker.sorties:
        key = s.name,s.first
        counts[s.name] += int(s.full is not None)
        hits = contacts.hits[key]
        sites = Counter(starts[u][1] for u in s.formed if u in starts and starts[u][0]<=s.full)
        print(s.name,'首见',s.first,'满编',s.full,'在造来源',dict(sites),'首末掉血帧',
              (hits[0],hits[-1]) if hits else None,'首次选敌',s.target,
              '各步首见',[(step,f) for (k,step),f in contacts.steps.items() if k==key])
    print('各队满编次数',{name:counts[name] for name,owner,_ in definitions.values() if owner!=cls.player})
    if 'Kirov sortie' in names:
        print('飞艇与正面犀牛同一采样间隔掉血',len(contacts.overlap),'次',contacts.overlap)
    if mark:
        print('四车同时在集合点 3 格内首帧',contacts.assembled)
        print('集合后同队犀牛与最近 V3', {uid:dict(s) for uid,s in contacts.escort.items()})
    if crossing:
        crossing.report()
    print('混编队犀牛首伤帧和最近同队 V3 距离',contacts.cover)
    print('混编队首次选中各目标',[(f,*pair) for pair,f in contacts.locks.items()])
    print('盟军建筑首次掉血帧、末次掉血帧、最低生命',damage.drops)
    if flights:
        flights.report(last)
        print('末帧在场电厂生命',{k:v for k,v in damage.previous.items() if k.startswith('GAPOWR#')})
    if lines:
        sorties.report_responses(tracker.sorties,lines)
        print('光棱坦克最低在场生命',prisms)
    if zones:
        entries.report()
        print('海军采样缺飞机组',missing,'岸防炮末见帧',max(shore,default=None),'初始生命',next(iter(shore.values()),None),
              '最低生命',min(shore.values(),default=None))
        naval[1].report()
    print('仅统计同帧可辨认的目标和相邻观测的生命变化，不能逐发归因。')


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log',type=Path)
    parser.add_argument('--case',choices=CASES)
    args = parser.parse_args()
    replay(args.log,args.case)

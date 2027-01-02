"""Replay South Bay inner-lake ship and aircraft targets from a local .r2log."""
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from hashlib import sha256
from math import dist
from pathlib import Path

from missions.simulation.fleet import Screen
from ra2map import live, trace
from ra2map.live_details import AIRCRAFT, AIRCRAFTS, AIRCRAFT_TYPE, airborne, label, number, vector
from ra2map.maplib import Map
from ra2map.recording.identity import read_metadata


@dataclass
class Battle:
    first: dict = field(default_factory=dict)
    last: dict = field(default_factory=dict)
    low: dict = field(default_factory=dict)
    targets: dict = field(default_factory=dict)

    def observe(self, frame, units):
        # Only resolve a reference within this sample. Addresses can be reused.
        for identity,hp,target in units.values():
            self.first.setdefault(identity,frame)
            self.last[identity] = frame
            self.low[identity] = min(self.low.get(identity,hp),hp)
            if target in units and units[target][0][0]!=identity[0]:
                self.targets.setdefault((identity,units[target][0]),frame)

    def report(self):
        print('玩家舰艇首见',Counter((n,f) for (player,n,_),f in self.first.items()
                                  if player and n in live.SHIPS))
        print('不同编号选敌组合',Counter((a[1],b[1]) for a,b in self.targets))
        for k in sorted(self.first,key=self.first.get):
            player,n,uid = k
            if (player,n) not in ((True,'CARRIER'),(False,'SUB')):
                continue
            aimed = Counter(b[1] for a,b in self.targets if a==k)
            incoming = Counter(a[1] for a,b in self.targets if b==k)
            print(n,uid,'首末见',self.first[k],self.last[k],'最低在场生命',self.low[k],
                  '选中',dict(aimed),'被选中',dict(incoming))


@dataclass
class ShoreTarget:
    first: int
    last: int
    initial: int
    locked_low: int
    low: int
    seen: int


class ShoreBattle(Battle):
    """Keep individual Scorpion assignments while airborne Hornets are visible."""
    def __init__(self):
        super().__init__()
        self.strike_samples = 0
        self.focus = defaultdict(Counter)
        self.air_pairs = []
        self.bands = defaultdict(Counter)
        self.shore = {}
        self.pending = {}

    def observe(self,frame,units,positions=None):
        super().observe(frame,units)
        if not any(key[:2]==(True,'HORNET') for key,_,_ in units.values()):
            return
        self.strike_samples += 1
        aiming = []
        carriers = [positions[k] for k,(key,_,_) in units.items()
                    if positions and key[:2]==(True,'CARRIER')]
        for addr,((player,kind,uid),_,target) in units.items():
            if player or kind!='HYD':
                continue
            enemy = units[target][0] if target in units else None
            name = enemy[1] if enemy and enemy[0] else '?'
            self.focus[uid][name] += 1
            if carriers and name in ('CARRIER','HORNET'):
                nearest = min(dist(positions[addr],p) for p in carriers)
                self.bands['5 格内' if nearest<=5 else '5 格外'][name] += 1
            if name=='HORNET':
                aiming.append(enemy[2])
        if len(aiming)>=2:
            self.air_pairs.append((frame,len(set(aiming))))

    def shore_locks(self,row,units):
        """Follow delayed impacts briefly. Never transfer observations to a reused address."""
        aimed = {target for key,_,target in units.values() if key[:2]==(True,'HORNET') and target}
        pending,self.pending = self.pending,{}
        for target in aimed.union(pending):
            obj = row.records.get((target,1056))
            if not obj or number(obj)!=live.BUILDING or not live.cell(obj):
                continue
            typ = row.records.get((number(obj,1048),100))
            if not typ or number(typ)!=live.BUILDING_TYPE:
                continue
            site = label(typ[36:]),number(obj,16),live.cell(obj)
            hp = number(obj,108)
            if target in aimed:
                record = self.shore.setdefault(site,ShoreTarget(row.frame,row.frame,hp,hp,hp,row.frame))
                record.last = row.frame
                record.locked_low = min(record.locked_low,hp)
            elif pending[target]==site and row.frame-self.shore[site].last<=150:
                record = self.shore[site]
            else:
                continue
            self.pending[target] = site
            record.low = min(record.low,hp)
            record.seen = row.frame

    def report(self):
        super().report()
        print('舰载机在场采样',self.strike_samples,'各海蝎指向次数（? 为无可辨认目标）',
              {uid:dict(counts) for uid,counts in self.focus.items()})
        print('双舰及以上同时对空采样',len(self.air_pairs),'其中分打不同飞机',
              sum(n>1 for _,n in self.air_pairs),'首批帧与目标数',self.air_pairs[:12])
        print('按距同湖最近航母分组选敌次数',{k:dict(v) for k,v in self.bands.items()})
        for site,r in self.shore.items():
            print('舰载机指向建筑',site,'首末帧',r.first,r.last,'跟踪至',r.seen,
                  '首见 / 指向期间最低 / 含后续 150 帧最低生命',r.initial,r.locked_low,r.low)


def observe(row, zones, battles):
    player = number(row.read(live.PLAYER,4))
    local = defaultdict(dict)
    positions = {}
    missing = (AIRCRAFTS,20) not in row.records or any('玩家飞机缺读' in s for s in row.warnings())
    groups = [(live.vector(row.read,live.UNITS,8192),live.UNIT,live.UNIT_TYPE)]
    if not missing:
        groups.append((vector(row.read,AIRCRAFTS,256),AIRCRAFT,AIRCRAFT_TYPE))
    for addresses,kind,expected in groups:
        for address in addresses:
            obj = row.records.get((address,1456))
            if not obj or number(obj)!=kind:
                continue
            lake = zones.get((number(obj,136)//256,number(obj,140)//256))
            if lake is None or not 0<number(obj,108)<0x80000000:
                continue
            if kind==AIRCRAFT and not airborne(obj):
                continue
            typ = row.records.get((number(obj,1452),100))
            if not typ or number(typ)!=expected:
                continue
            name = label(typ[36:])
            if name in live.SHIPS or name in ('ASW','HORNET','BEAG'):
                key = number(obj,436)==player,name,number(obj,16)
                local[lake][address] = key,number(obj,108),number(obj,552)
                positions[address] = number(obj,136)/256,number(obj,140)/256
    for i,units in local.items():
        battles[i].observe(row.frame,units,positions)
    for i,battle in battles.items():
        battle.shore_locks(row,local.get(i,{}))
    return missing


def replay(path, reference):
    digest = (read_metadata(path).get('entry') or {}).get('sha256')
    if digest and digest!=sha256(reference.read_bytes()).hexdigest():
        raise ValueError('记录的游戏入口与参考图不同，请核对地图版本和存档')
    if not digest:
        print('无入口哈希，请另核对参考图')
    screen = Screen(Map(reference))
    zones = {p:i for i,lake in enumerate(screen.lakes,1) for p in lake}
    battles = defaultdict(ShoreBattle)
    missing = failed = samples = 0
    for row in trace.frames(path):
        samples += 1
        failed += row.failed
        missing += observe(row,zones,battles)
    print('采样',samples,'读取失败',failed,'缺少飞机组',missing)
    print('仅统计同湖同帧的舰机选敌和舰载机指向的建筑。生命变化不能逐发归因。')
    for i in sorted(battles):
        print('内湖',i)
        battles[i].report()


if __name__=='__main__':
    import argparse
    from missions.registry import lookup
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log',type=Path)
    parser.add_argument('--variant',default='rich-sector-lakes')
    args = parser.parse_args()
    spec = lookup(1,args.variant)
    replay(args.log,spec.out/spec.filename)

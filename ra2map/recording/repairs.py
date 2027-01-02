"""Stationary player IFV / Prism pairs and concurrent AI vehicle targets."""
from dataclasses import dataclass, field
from math import dist

from .. import live
from ..live_details import number


def position(unit):
    return number(unit,136)//256,number(unit,140)//256


@dataclass
class Stop:
    first: int
    last: int
    fv: int
    tank: int
    here: tuple
    there: tuple
    initial: tuple
    hp: tuple
    samples: int = 0
    damaged: bool = False
    fv_targets: set = field(default_factory=set)
    tank_targets: set = field(default_factory=set)

    @property
    def gained(self):
        return self.hp[1]>self.initial[1]


def pairs(row, player, detail):
    """Use only in-play vehicles from this sample. Never reuse a target pointer."""
    units = row.records
    for address,label in detail.objects.items():
        if not label.startswith('FV#'):
            continue
        fv = units.get((address,1456))
        if not fv or number(fv,436)!=player or not live.cell(fv):
            continue
        target = number(fv,552)
        if not detail.objects.get(target,'').startswith('SREF#'):
            continue
        tank = units.get((target,1456))
        if not tank or number(tank,436)!=player or not live.cell(tank):
            continue
        key = number(fv,16),number(tank,16),position(fv),position(tank)
        if key[0] and key[1] and dist(*key[2:])<=2:
            yield key,(number(fv,108),number(tank,108)),address,target


def targets(row, sides, detail, addresses):
    owners = {side.owner for side in sides}
    locks = {address:set() for address in addresses}
    for address,label in detail.objects.items():
        unit = row.records.get((address,1456))
        if not unit or (target:=number(unit,552)) not in locks:
            continue
        owner = number(unit,436)
        if owner not in owners or not live.cell(unit):
            continue
        ref = number(unit,1220)
        team = detail.teams.get(ref)
        code = team[1].split()[0] if team and team[0]==owner else '?' if ref else '无队'
        locks[target].add(f'{label.partition("(")[0]}/{code}')
    return locks


def stops(samples):
    """Require consecutive observations of both vehicle IDs in the same cells."""
    running = {}
    previous = None
    for row,(_,player,_,sides),detail in samples:
        consecutive = (previous is not None and 0<row.frame-previous[0]<=40
                       and 0<row.micros-previous[1]<=1_000_000)
        previous = row.frame,row.micros
        seen = list(pairs(row,player,detail))
        current = {key for key,*_ in seen} if consecutive else set()
        for key in running.keys()-current:
            stop = running.pop(key)
            if stop.samples>=3:
                yield stop
        if not seen:
            continue
        locks = targets(row,sides,detail,{p for _,_,a,b in seen for p in (a,b)})
        for key,hp,a,b in seen:
            if key not in running:
                running[key] = Stop(row.frame,row.frame,*key,hp,hp)
            stop = running[key]
            stop.damaged |= any(new<old for new,old in zip(hp,stop.hp))
            stop.hp,stop.last = hp,row.frame
            stop.samples += 1
            stop.fv_targets.update(locks[a])
            stop.tank_targets.update(locks[b])
    for stop in running.values():
        if stop.samples>=3:
            yield stop


def report(samples, emit=print):
    total = gained = damaged = locked = 0
    emit('停车观察  原图 XY  至少连续 3 次同格近距指向  仅统计 AI 车辆的目标引用')
    for s in stops(samples):
        total += 1
        gained += s.gained
        damaged += s.damaged
        locked += bool(s.fv_targets)
        emit(f'{s.first}–{s.last} 帧  {s.samples} 次  '
             f'FV#{s.fv}{s.here} {s.initial[0]}→{s.hp[0]}  '
             f'SREF#{s.tank}{s.there} {s.initial[1]}→{s.hp[1]}  '
             f'期间掉血={"有" if s.damaged else "未见"}  '
             f'指向 FV={",".join(sorted(s.fv_targets)) or "未见"}  '
             f'指向 SREF={",".join(sorted(s.tank_targets)) or "未见"}')
    emit(f'共 {total} 段  光棱净回血 {gained} 段  任一车掉血 {damaged} 段  '
         f'AI 车辆指向维修车 {locked} 段。目标引用不证明命中，回血可能包含自修。')

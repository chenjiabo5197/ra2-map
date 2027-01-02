"""Summarize recorded Black Eagle formations, observed target changes and inbound spacing."""
import argparse
from collections import Counter, defaultdict
from contextlib import nullcontext
import csv
from dataclasses import dataclass
from itertools import pairwise
from math import isfinite
from pathlib import Path

from .air_tracking import AA, PLAYER_FLIGHT, scans
from .live_report import replay


@dataclass(frozen=True)
class Crossing:
    plane: str
    begin: int
    end: int
    estimate: float


def crossing(gate, before, old, current, obj):
    """First inward passage only. Frame brackets include both read spans."""
    x,y,dx,dy = gate

    def distance(track):
        a,b = track.xy
        return (a-x)*dx+(b-y)*dy

    a,b = distance(old),distance(obj)
    if a<0<=b:
        t0,t1 = before.frame+before.span/2,current.frame+current.span/2
        return Crossing(obj.name,before.frame,current.frame+current.span,t0+(t1-t0)*(-a)/(b-a))


def spacing(first, second):
    if first.end>=second.begin:
        return '时窗重叠，先后未定'
    return (f'间隔估计 {second.estimate-first.estimate:.2f} 帧 '
            f'范围 {second.begin-first.end}–{second.end-first.begin} 帧')


def mean_spacing(points):
    """Bound (last - first) / (n - 1) without assuming a particular order."""
    gaps = len(points)-1
    if gaps<1:
        raise ValueError('至少需要两架飞机过线')
    low = max(0,max(p.begin for p in points)-min(p.end for p in points))
    high = max(p.end for p in points)-min(p.begin for p in points)
    estimates = [p.estimate for p in points]
    return (max(estimates)-min(estimates))/gaps,low/gaps,high/gaps


class Analysis:
    def __init__(self, gate, emit, writer=None):
        self.gate,self.emit,self.writer = gate,emit,writer
        self.previous = None
        self.objects = {}
        self.last_full = {}
        self.full_frame = None
        self.flights = defaultdict(dict)
        self.gates = defaultdict(dict)
        self.max_size = Counter()
        self.planned = {}
        self.turns = Counter()
        self.aa_samples = defaultdict(Counter)
        self.ammo = {}
        self.count = self.partial = self.widest = self.gap = 0
        self.epoch = {}
        if writer:
            writer.writerow(('游戏帧','采样跨帧数','来源','有缺读','编队','对象','XY横','XY纵',
                             '高度参考','生命','目标参考','弹药参考'))

    def consume(self, scan, source='常规'):
        if self.previous and scan.frame<=self.previous.frame:
            raise ValueError('空袭样本帧序异常')
        self.count += 1
        self.partial += scan.partial
        now = {t.name:t for t in scan.tracks}
        groups = {t.group for t in scan.tracks if t.group}
        if not scan.partial:
            self.epoch = {key:start for key,start in self.epoch.items() if key in groups}
        for group in groups:
            self.epoch.setdefault(group,scan.frame)
        active = Counter()
        before = self.previous
        clean = before and not (scan.partial or before.partial)
        if not clean:
            self.ammo.clear()
            self.last_full = {}
        else:
            self.ammo = {name:value for name,value in self.ammo.items() if name in now}
        if groups:
            self.widest = max(self.widest,scan.span)
            if before and any(t.group in groups for t in self.objects.values()):
                self.gap = max(self.gap,scan.frame-before.frame)
        for obj in scan.tracks:
            kind = obj.name.split('#')[0]
            old = self.objects.get(obj.name)
            team = f'{obj.group}@{self.epoch[obj.group]}' if obj.group else ''
            if kind in AA and groups and not scan.partial:
                self.aa_samples[obj.name][obj.target] += 1
            if self.writer:
                self.writer.writerow((scan.frame,scan.span,source,int(scan.partial),team,obj.name,
                                      *obj.xy,obj.height,obj.hp,obj.target,obj.ammo_hint))
            if obj.group:
                if not scan.partial and obj.ammo_hint is not None:
                    prior = self.ammo.get(obj.name)
                    if prior and prior[0]==team and prior[2]!=obj.ammo_hint:
                        self.emit(f'{prior[1]}–{scan.frame+scan.span}  {obj.name} 弹药参考 '
                                  f'{prior[2]}→{obj.ammo_hint}，无法单独确认命中')
                    self.ammo[obj.name] = team,scan.frame,obj.ammo_hint
                active[team] += 1
                history = self.flights[team]
                first = history.get(obj.name,(scan.frame,))[0]
                history[obj.name] = first,scan.frame,obj.hp
                if (self.gate and clean and old and old.group==obj.group and
                        obj.name not in self.gates[team]):
                    point = crossing(self.gate,before,old,scan,obj)
                    if point:
                        self.gates[team][obj.name] = point
            if not clean or not old:
                # An unselected defender can still take damage between two full reads.
                if clean and not old and not obj.group and source=='常规':
                    prior = self.last_full.get(obj.name)
                    if prior and prior.hp!=obj.hp:
                        self.emit(f'{self.full_frame}–{scan.frame+scan.span}  {obj.name} 生命 {prior.hp}→{obj.hp}')
                if obj.target.startswith('BEAG#') and kind in AA:
                    self.emit(f'{scan.frame}  {obj.name} 见指向 {obj.target}')
                continue
            if old.hp!=obj.hp:
                self.emit(f'{before.frame}–{scan.frame+scan.span}  {obj.name} 生命 {old.hp}→{obj.hp}')
            if old.target!=obj.target and (obj.group or
                    (kind in AA and any(t.startswith('BEAG#') for t in (old.target,obj.target)))):
                switch = kind in AA and all(t.startswith('BEAG#') for t in (old.target,obj.target))
                if switch:
                    self.turns[obj.name] += 1
                action = '连续采样换靶' if switch else '目标变化'
                self.emit(f'{before.frame}–{scan.frame+scan.span}  {obj.name} {action} '
                          f'{old.target}→{obj.target}')
        for team,n in active.items():
            self.max_size[team] = max(self.max_size[team],n)
        self.previous,self.objects = scan,now
        if source=='常规' and not scan.partial:
            self.full_frame,self.last_full = scan.frame,now

    def finish(self):
        for group,planes in self.flights.items():
            planned = self.planned.get(group.rsplit('@',1)[0])
            formation = f'计划 {planned} 架，' if planned else ''
            status = '，未见满编' if planned and self.max_size[group]<planned else ''
            manual = group.startswith(PLAYER_FLIGHT+'@')
            title = '观察时段' if manual else '编队'
            self.emit(f'{title} {group} {formation}共见 {len(planes)} 架，同次最多 {self.max_size[group]} 架{status}')
            if manual:
                self.emit('仅按玩家无小队引用的空中黑鹰统计，同期可见不能证明同批出击。')
            for name,(begin,end,hp) in planes.items():
                self.emit(f'  {name} 第 {begin}–{end} 帧可见，末次生命 {hp}')
            if self.gate:
                points = sorted(self.gates[group].values(),key=lambda p:p.estimate)
                self.emit(f'  入向过线 {len(points)} 架，仅比较观测到的机体，缺失机体可能夹在其间')
                for p in points:
                    self.emit(f'  {p.plane} 过线估计 {p.estimate:.2f} 帧，采样范围 {p.begin}–{p.end}')
                for p,q in pairwise(points):
                    self.emit(f'  {p.plane} / {q.plane}  {spacing(p,q)}')
                if planned==len(points)==len(planes)==self.max_size[group] and len(points)>1:
                    mean,low,high = mean_spacing(points)
                    self.emit(f'  全队平均过线间隔估计 {mean:.2f} 帧，范围 {low:.2f}–{high:.2f} 帧，'
                              '不代表每两架都等距')
        if not self.flights:
            self.emit('未采到有效黑鹰成员，请核对小队定义及缺读。')
        for name,refs in self.aa_samples.items():
            seen = {t for t in refs if t.startswith('BEAG#')}
            count = sum(refs[t] for t in seen)
            self.emit(f'{name} 飞机可见期间指向黑鹰 {count}/{refs.total()} 次，'
                      f'涉及 {len(seen)} 架，空引用 {refs["-"]} 次，未知引用 {refs["?"]} 次')
        if self.aa_samples and not any(self.turns.values()):
            self.emit('未观测到连续换靶，无法确定换靶用时。空引用也不能排除开火。')
        self.emit(f'共 {self.count} 次采样，含缺读 {self.partial} 次，飞行中最大间隔 {self.gap} 帧，'
                  f'最大跨帧 {self.widest}，连续采样换靶 {self.turns.total()} 次。')
        self.emit('目标引用只代表选敌。未见机体不等于击落。过线值按两次采样线性插值。')


def report(path, *, gate=None, output=None, emit=print):
    if gate is not None and (len(gate)!=4 or not all(map(isfinite,gate)) or not any(gate[2:])):
        raise ValueError('过线参数需要 XY 坐标和非零入向向量')
    stream = output.open('x',encoding='utf-8-sig',newline='') if output else nullcontext()
    with stream as file:
        analysis = Analysis(gate,emit,csv.writer(file) if file else None)
        pending = []
        for i,(row,_,detail) in enumerate(replay(path)):
            # The next full read can start on the last burst frame (e.g. pause).
            # Keep the full observation, never count the same instant twice.
            for scan in pending:
                if scan.frame<row.frame:
                    analysis.consume(scan,'加采')
            analysis.planned.update({f'{code}/{key:X}':size
                                     for key,(code,size) in detail.flight_teams.items()})
            if not i:
                for code,rule in detail.rules.items():
                    if 'BEAG×' in rule:
                        emit(f'本局定义 {code} {rule}')
            if detail.errors or row.failed:
                emit(f'{row.frame}  读取失败 {row.failed} 次 {" / ".join(sorted(detail.errors))}')
            primary,*pending = scans(row,detail)
            analysis.consume(primary)
        for scan in pending:
            analysis.consume(scan,'加采')
        analysis.finish()
        return analysis


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path',type=Path)
    parser.add_argument('--gate',type=float,nargs=4,metavar=('X','Y','DX','DY'),
                        help='原始 XY 上的截面点和入向向量，例如 --gate 63 28 -16 10')
    parser.add_argument('--csv',type=Path,help='另存逐帧机体、火力点和目标，拒绝覆盖')
    args = parser.parse_args()
    try:
        report(args.path,gate=args.gate,output=args.csv)
    except (OSError,ValueError) as exc:
        parser.exit(1,f'空袭回放中止。{exc}\n')


if __name__=='__main__':
    main()

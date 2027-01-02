"""Offline checks for dispersed South Bay infantry posts and looping patrols."""
from collections import Counter, defaultdict
import re
from statistics import mean

from .. import live
from ..live_details import INFANTRY, number, vector


def is_patrol(rule):
    # Jump lines count from one. A single staging move and hold are outside the loop.
    circuit = r'(?:3,\d+→5,2→){2,}'
    return bool(re.search(r'\[' + circuit + r'6,1\]$', rule) or
                re.search(r'\[3,\d+→5,[1-9]\d*→' + circuit + r'6,3\]$', rule))


def assignments(row, sides, detail):
    """Match observed scripts, not a TeamType number from a particular export."""
    owners = {s.owner for s in sides}
    posts, patrols = {}, Counter()
    tracked, members = {}, defaultdict(set)
    for ref,(owner,text) in detail.teams.items():
        if owner not in owners:
            continue
        code = text.split()[0]
        rule = detail.rules.get(code,'')
        match = re.fullmatch(r'E2×4 FLAKT×2 脚本 \S+ \[3,(\d+)→5,2→6,1\]',rule)
        if match:
            posts[ref] = (owner,int(match[1]),'@0 ' in text)
        elif is_patrol(rule):
            patrols[code] += 1
        else:
            continue
        tracked[ref] = owner,code

    def count_member(unit,ref,owner):
        team = tracked.get(ref)
        if team and team[0]==owner and (ident:=number(unit,16)):
            members[team[1]].add((owner,ident))

    infantry = guards = 0
    stopped = set()
    for pointer in vector(row.read,INFANTRY,8192):
        unit = row.read(pointer,1452)
        owner = number(unit,436)
        if owner not in owners or not live.cell(unit):
            continue
        infantry += 1
        ref = number(unit,1220)
        count_member(unit,ref,owner)
        if ref not in posts or posts[ref][0]!=owner:
            continue
        guards += 1
        _,wp,moving = posts[ref]
        if moving and number(unit,152)==2 and not number(unit,552):
            stopped.add((wp,ref,number(unit,16),number(unit,136),number(unit,140)))
    # The recorder omits pending production from the identified object list.
    for pointer in detail.objects:
        unit = row.records.get((pointer,1456))
        if unit and number(unit,1220) in tracked and live.cell(unit):
            count_member(unit,number(unit,1220),number(unit,436))
    total = infantry + sum(sum(side.vehicles.values()) for side in sides)
    return total,guards,stopped,patrols,members


def report(samples, emit=print, *, window=5000, minimum=600):
    """Backfill a stop only after observing the entire qualifying interval."""
    rows, changing, running, peaks = [], Counter(), {}, Counter()
    seen, most = defaultdict(set), Counter()
    previous = None
    skipped = pauses = 0
    for row,(_,_,_,sides),detail in samples:
        frame = row.frame
        df = dt = 0
        if previous is not None:
            elapsed = row.micros-previous[1]
            if 0<elapsed<=1_000_000 and frame>previous[0]:
                df,dt = frame-previous[0],elapsed
            else:
                pauses += 1
        previous = frame,row.micros
        if any(e.startswith(('步兵','小队')) for e in detail.errors):
            skipped += 1
            total = guards = None
            stopped = set()
        else:
            total,guards,stopped,patrols,members = assignments(row,sides,detail)
            peaks |= patrols
            for code,ids in members.items():
                most[code] = max(most[code],len(ids))
                seen[code].update(ids)
        # Each qualifying run contributes +1 from its first through its last
        # sample. A changed cell, team, target or partial read closes the run.
        for key in running.keys()-stopped:
            if running.pop(key)[1]:
                changing[len(rows)] -= 1
        for key in stopped:
            start,qualified = running.setdefault(key,(len(rows),False))
            if not qualified and start<len(rows) and frame-rows[start][0]>=minimum:
                changing[start] += 1
                running[key] = start,True
        rows.append((frame,df,dt,total,guards))
    emit('游戏帧区间  游戏帧/秒  AI总兵力均值  补防步兵均值  移动滞留均值  滞留峰值')
    count = 0
    bins = {}
    for i,(frame,df,dt,total,guards) in enumerate(rows):
        count += changing[i]
        group = bins.setdefault(frame//window,[frame,frame,0,0,[],[],[]])
        group[1] = frame
        group[2] += df
        group[3] += dt
        if total is not None:
            group[4].append(total)
            group[5].append(guards)
            group[6].append(count)
    for first,last,df,dt,units,guards,delayed in bins.values():
        speed = f'{df*1_000_000/dt:.2f}' if dt else '—'
        values = (f'{mean(units):.1f}  {mean(guards):.1f}  {mean(delayed):.1f}  {max(delayed)}'
                  if units else '缺读')
        emit(f'{first}–{last}  {speed}  {values}')
    emit(f'补防步兵仅计四动员兵加两防空步兵的单岗队。移动步原地无目标至少 {minimum} 帧。'
         f'缺读 {skipped} 次，测速排除间隔 {pauses} 次。')
    for code,n in sorted(peaks.items()):
        emit(f'多点巡逻 {code}  同型队伍同时存在峰值 {n}')
    for code,ids in sorted(seen.items()):
        emit(f'驻防与巡逻 {code}  同时在队成员峰值 {most[code]}  累计不同成员 {len(ids)}')

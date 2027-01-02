"""Condensed ship contacts from existing full campaign samples."""
from collections import Counter

from .. import air_tracking, live
from ..live_details import number
from ..naval import SHIPS, YARDS


def ships(row,player,sides,detail):
    """Resolve both ends of each target reference in this sample only."""
    owners = {s.owner:s.name for s in sides}
    owners[player] = '玩家'
    labels = air_tracking.names(detail)
    for addr,label in labels.items():
        kind = label.partition('#')[0]
        if kind not in SHIPS:
            continue
        unit = row.records.get((addr,1456))
        if not unit or not (pos:=live.cell(unit)):
            continue
        owner = number(unit,436)
        if owner not in owners or not number(unit,16):
            continue
        target = number(unit,552)
        ref = number(unit,1220)
        team = detail.teams.get(ref)
        code = team[1].split()[0] if team and team[0]==owner else '?' if ref else '-'
        yield (owners[owner],label),(pos,number(unit,108),labels.get(target,'?' if target else '-'),code)


def report(samples,emit=print):
    """Separate target changes, HP loss, team activity and production. No kill attribution."""
    previous = None
    alarms, teams, products = {}, {}, set()
    yard_counts, busy = {}, {}
    count = partial = gap = 0
    last = None
    for row,(frame,player,_,sides),detail in samples:
        count += 1
        if last is not None:
            gap = max(gap,frame-last)
        last = frame
        if row.failed or detail.errors:
            partial += 1
            previous = None
            teams,alarms = {},{}
        current = dict(ships(row,player,sides,detail))
        if previous is None:
            opening = Counter((owner,label.partition('#')[0]) for owner,label in current)
            emit(f'{frame} 在场舰艇 '+' '.join(f'{h} {n}×{k}' for (h,n),k in sorted(opening.items())))
        for side in sides:
            old = yard_counts.get(side.owner)
            yards = len(side.yards)
            # Start only after actually seeing this house with a yard. A trace
            # excerpt can begin long after the yard was lost.
            if yards or old is not None:
                yard_counts[side.owner] = yards
            if old is not None and old!=yards:
                running = ' | '.join(side.products) or '未见在造车辆'
                emit(f'{frame} {side.name} 船厂 {old}→{yards} 重工 {len(side.factories)} {running}')
            absent = old is not None and not yards
            if absent and side.factories and busy.get(side.owner) and not side.products:
                emit(f'{frame} {side.name} 船厂缺位，重工 {len(side.factories)} 未见在造车辆')
            busy[side.owner] = bool(side.products)
            for ident,(site,kind,progress) in side.in_progress.items():
                key = side.name,kind,ident
                if key in products:
                    continue
                products.add(key)
                if site.partition('#')[0] in YARDS:
                    emit(f'{frame} {side.name} {site} 在造 {kind}#{ident} {progress}/54')
                elif absent and old==0:
                    # A product first visible in the loss sample is ambiguous.
                    emit(f'{frame} {side.name} 船厂缺位，重工{site} 首见在造 {kind}#{ident} {progress}/54')
        codes = {code for code,rule in detail.rules.items() if '×' in rule and any(n+'×' in rule for n in SHIPS)}
        for key,rule in detail.rules.items():
            # Event 32 may precede or follow the attack or timer event.
            parts = rule.split()
            if not any(op=='动作4' and team in codes for op,team in zip(parts,parts[1:])):
                continue
            state = detail.triggers.get(key,'未见')
            if alarms.get(key)!=state:
                emit(f'{frame} 舰队警报 {key} {rule} 实例状态 {state}')
                alarms[key] = state
        active = {ref:(owner,text) for ref,(owner,text) in detail.teams.items() if text.split()[0] in codes}
        for ref in teams.keys()-active.keys():
            emit(f'{frame} 舰队 {teams[ref][1].split()[0]} 实例={ref:X} 不再可见')
        for ref,(owner,text) in active.items():
            if teams.get(ref)!=(owner,text):
                emit(f'{frame} 舰队 {text}')
        teams = active
        if previous is not None:
            for owner,label in sorted(previous.keys()-current.keys()):
                emit(f'{frame} {owner} {label} 不再可见')
        for key,(pos,hp,target,team) in current.items():
            prior = previous.get(key) if previous is not None else None
            if prior is None and previous is None and target=='-' and team=='-':
                continue
            if prior and hp>=prior[1] and (target,team)==prior[2:]:
                continue
            health = f'{prior[1]}→{hp}' if prior and hp<prior[1] else str(hp)
            emit(f'{frame} {key[0]} {key[1]}{pos} 生命 {health} 指向 {target} 小队 {team}')
        previous = current if not (row.failed or detail.errors) else None
        if previous is None:
            teams,alarms = {},{}
    emit(f'{count} 次采样，最大间隔 {gap} 帧，缺读或重试 {partial} 次。指向不代表命中。')

"""Replay a local .r2log offline, following production, ships and miner stops."""
import argparse
from collections import Counter
from pathlib import Path

from . import live, trace
from .live_details import AIRCRAFTS, number
from .naval import SHIPS


def transport_loads(row, detail):
    """Read the SAPC cargo indicators from this sample only, without following live pointers."""
    for address,label in detail.objects.items():
        if not label.startswith('SAPC#'):
            continue
        unit = row.read(address,1456)
        count,first = number(unit,248),number(unit,252)
        # A carried tank keeps its boarding coordinates. Do not show them as its location.
        passenger = detail.objects.get(first,'?').split('(')[0] if first else ('?' if count else '无')
        yield label.split('(')[0], f'载员数参考={count} 首位引用={passenger}'


def replay(path, start=0, end=None):
    for row in trace.frames(path):
        if row.frame < start:
            continue
        if end is not None and row.frame > end:
            break
        warnings = row.warnings()
        # Old records have no aircraft vector. A failed end-of-read recheck
        # is only visible in warnings, never revive the discarded observations.
        manual = (AIRCRAFTS,20) in row.records and not any(s.startswith('玩家飞机缺读') for s in warnings)
        snapshot, detail = live.capture(row.read,player_aircraft=manual)
        if not snapshot or snapshot[0] != row.frame:
            raise ValueError(f'第{row.frame}帧无法复核')
        detail.span = row.span
        detail.errors.update(warnings)
        yield row, snapshot, detail


def vehicle_teams(row, sides, detail, kinds):
    """Match by owner, type and vehicle ID. Only compare adjacent, identified samples."""
    owners = {s.owner:s.name for s in sides}
    for address, label in detail.objects.items():
        kind = label.partition('#')[0]
        if kind not in kinds:
            continue
        # Objects omit production links. Buildings and infantry have other record sizes.
        unit = row.records.get((address,1456))
        if not unit or not live.cell(unit):
            continue
        owner, ident, ref = (number(unit,i) for i in (436,16,1220))
        if owner not in owners:
            continue
        team = '未编队'
        if ref:
            data = detail.teams.get(ref)
            if not data or data[0] != owner:
                continue
            team = f'{data[1].split()[0]}@{ref:X}'
        yield (owners[owner],kind,ident), team


def report(path, start=0, end=None, miner=None, *, stops=60, verbose=False, emit=print, unit_teams=()):
    previous = {}
    products = {}
    assignments = {}
    moves = Counter()
    parked = {}
    statuses = {}
    seen = set()
    count = failures = largest_gap = widest = partial = 0
    last = None

    def match_product(name, unit, prefix):
        key = name, unit.ident
        if key not in seen and key in products and products[key][2] == unit.name:
            prior, site, _, stage = products[key]
            emit(f'{prefix}{unit.name}#{unit.ident} 在场，与第{prior}帧{site}在造编号相同，进度 {stage}/54')
        seen.add(key)

    def finish(key):
        begin, until, first, final, net = parked.pop(key)
        if until - begin >= stops:
            emit(f'{begin}–{until} 帧  {key[0]}  {first.name}#{first.ident} {first.pos} '
                 f'同格 {until-begin} 帧  HP {first.hp}→{final.hp}  '
                 f'首矿槽参考 {first.ore_candidate:g}→{final.ore_candidate:g}  '
                 f'全阵营现金差额加支出增量 {net if net is not None else "未知"}')

    for row, snapshot, detail in replay(path, start, end):
        frame, _, mission, sides = snapshot
        if last is None:
            emit(f'{mission}  第{frame}帧起。仅列观察结果。入账来源、任务和矿量需交叉核对。')
            for code, rule in detail.rules.items():
                if ('动作4 ' in rule or 'HARV×' in rule or 'CMIN×' in rule or 'BEAG×' in rule or 'AI 条件对象' in rule
                        or any(kind+'×' in rule for kind in SHIPS)):
                    emit(f'本局定义 {code} {rule}')
        else:
            largest_gap = max(largest_gap, frame-last)
        count += 1
        failures += row.failed
        widest = max(widest, row.span)
        partial += bool(detail.errors)
        if row.failed or detail.errors != statuses.get('errors', set()):
            emit(f'{frame}  期间读取失败 {row.failed} 次  {" / ".join(sorted(detail.errors)) or "扩展完整"}')
        statuses['errors'] = detail.errors
        for flight in live.flight_reports(detail):
            emit(f'{frame}  {flight}')
        cargo = dict(transport_loads(row,detail))
        for name,load in cargo.items():
            if verbose or statuses.get('cargo',{}).get(name)!=load:
                emit(f'{frame}  {name}  {load}')
        statuses['cargo'] = cargo
        if not any(s.startswith('触发实例') for s in detail.errors):
            old = statuses.get('triggers', {})
            for code in sorted(old.keys() | detail.triggers.keys()):
                flag = detail.triggers.get(code)
                if old.get(code) != flag:
                    emit(f'{frame}  触发器 {code} ' + {None:'未见实例', 0:'禁用', 1:'启用'}[flag])
            statuses['triggers'] = detail.triggers
        active = set()
        for side in sides:
            name = side.name
            prev = previous.get(name)
            if not prev and not side.active:
                continue
            prefix = f'{frame}  {name}  '
            delta = None
            if prev and side.spent >= prev.spent:
                delta = side.cash - prev.cash + side.spent - prev.spent
            if delta or not prev or delta is None:
                change = f'  其他净变动 {delta:+d}' if delta is not None else ''
                emit(f'{prefix}现金 {side.cash}  累计支出 {side.spent}{change}')
            plant = (side.refineries, detail.plants[side.owner], detail.power.get(side.owner))
            if statuses.get(name) != plant:
                emit(f'{prefix}矿厂 {plant[0]}  重工 {plant[1]}  供电/耗电参考 {plant[2]}')
                statuses[name] = plant
            if side.yards != (prev.yards if prev else []):
                emit(f'{prefix}船厂 {side.yards}')
            for ident, (pos, kind, stage) in side.in_progress.items():
                key = name, ident
                if key not in products or verbose:
                    emit(f'{prefix}{pos} 在造 {kind}#{ident} {stage}/54')
                products[key] = (frame, pos, kind, stage)
            if prev:
                for ident in prev.in_progress.keys() - side.in_progress.keys():
                    _, pos, kind, stage = products[name, ident]
                    emit(f'{prefix}{pos} 不再关联 {kind}#{ident}，上次进度 {stage}/54')
                for ident in prev.ships.keys() - side.ships.keys():
                    emit(f'{prefix}{prev.ships[ident].name}#{ident} 不再见于在场舰艇')
            for ident, ship in side.ships.items():
                match_product(name, ship, prefix)
                if verbose or not prev or prev.ships.get(ident) != ship:
                    emit(f'{prefix}在场舰艇 {ship.detail()}')
            for m, info in zip(side.tracked, detail.links[side.owner], strict=True):
                if miner is not None and miner != m.ident:
                    continue
                key = name, m.ident
                active.add(key)
                match_product(name, m, prefix)
                state = (m.hp, m.mission, info.split('矿槽参考=')[0], info.split('小队=')[-1])
                if verbose or statuses.get(key) != state:
                    emit(f'{prefix}{m.name}{m.pos} HP={m.hp} {info}')
                    statuses[key] = state
                if key in parked and parked[key][2].pos != m.pos:
                    finish(key)
                if key not in parked:
                    parked[key] = (frame, frame, m, m, 0)
                else:
                    begin, _, first, _, net = parked[key]
                    net = None if net is None or delta is None else net + delta
                    parked[key] = (begin, frame, first, m, net)
            previous[name] = side
        if unit_teams:
            current = dict(vehicle_teams(row,sides,detail,unit_teams))
            active_teams = {(owner, f'{text.split()[0]}@{ref:X}') for ref,(owner,text) in detail.teams.items()}
            owners = {s.name:s.owner for s in sides}
            for key, team in current.items():
                if assignments.get(key)==team:
                    continue
                name,kind,ident = key
                old = assignments.get(key)
                prior = f'第{last}帧 {old} → ' if old else ''
                if old and '@' in old and '@' in team:
                    still = (owners[name],old) in active_teams
                    moves[name,kind,old.partition('@')[0],team.partition('@')[0],still] += 1
                product = products.get((name,ident))
                source = ''
                if product and product[2]==kind and product[0]<frame:
                    source = f'，第{product[0]}帧 {product[1]} 同号在造'
                emit(f'{frame}  {name}  {kind}#{ident}  车辆编组 {prior}{team}{source}')
            assignments = current
        for key in list(parked.keys() - active):
            finish(key)
            statuses.pop(key)
            emit(f'{frame}  {key[0]}  #{key[1]} 不再见于在场矿车')
        last = frame
    for key in list(parked):
        finish(key)
    for (name,kind,old,new,still),total in sorted(moves.items()):
        state = '原队仍可见' if still else '原队未见'
        emit(f'在队变更  {name}  {kind}  {old} → {new}  {state}  {total} 次')
    emit(f'共 {count} 次采样  最大间隔 {largest_gap} 帧  单次最多跨 {widest} 帧  '
         f'成功采样前读取失败 {failures} 次  扩展缺读 {partial} 次')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', type=Path)
    parser.add_argument('--start', type=int, default=0)
    parser.add_argument('--end', type=int)
    parser.add_argument('--miner', type=int, help='按本局矿车编号筛选')
    parser.add_argument('--unit-teams', nargs='+', type=str.upper, default=(),
                        help='另列指定车型的在场编组变化，例如 HTNK HTK APOC')
    parser.add_argument('--verbose', action='store_true', help='逐样本输出矿车、舰艇和在造状态')
    exclusive = parser.add_mutually_exclusive_group()
    exclusive.add_argument('--posts', action='store_true', help='单独统计推进速度、补防步兵滞留和多点巡逻队峰值')
    exclusive.add_argument('--repairs', action='store_true', help='单独复核停车抢修、掉血和 AI 车辆指向')
    exclusive.add_argument('--fleet', action='store_true', help='复核海军受袭、目标变化、船厂生产和巡逻队')
    args = parser.parse_args()
    try:
        if args.posts or args.repairs or args.fleet:
            if args.miner is not None or args.unit_teams or args.verbose:
                parser.error('独立报告仅可与 --start、--end 合用')
            from .recording import naval, posts, repairs
            module = naval if args.fleet else posts if args.posts else repairs
            module.report(replay(args.path,args.start,args.end))
            return
        report(args.path, args.start, args.end, args.miner, verbose=args.verbose, unit_teams=args.unit_teams)
    except (OSError, ValueError) as exc:
        parser.exit(1, f'记录读取中止。{exc}\n')


if __name__ == '__main__':
    main()

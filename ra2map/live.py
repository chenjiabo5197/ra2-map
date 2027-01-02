"""Automatically sample the verified RA2 1.006 single-player campaign on Windows."""
import argparse
import csv
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
import shutil
import struct
import time

from . import air_tracking, trace
from .live_details import BUILDING_TYPE, FACTORY, UNIT_TYPE, Evidence, label, number, ore_slots, vector
from .naval import SHIPS, YARDS
from .ra2process import CampaignProcess, game_image
from .recording.identity import begin_run, recorder_revision, save_metadata

OUTPUT = Path(__file__).resolve().parents[1] / '新关卡' / '运行记录'
MODE, FRAME, PLAYER, SCENARIO = 0xA3D298, 0xA40D2C, 0xA35DB4, 0xA3D290
HOUSES, UNITS, BUILDINGS = 0xA32298, 0x866198, 0xA40AF8
HOUSE, UNIT, BUILDING = 0x7A2DE0, 0x7ADDF8, 0x79CBBC
COLUMNS = ('采样时间', '游戏帧', '战役地图', 'AI所属方', '现金', '在场矿车', '武装采矿车', '超时空采矿车',
           '矿车位置', '重工数', '重工位置和在造车型', '重工进度', '在场车辆',
           '矿车跟踪', '矿厂血量', '在造车辆编号', '累计支出', '现金差额加支出增量',
           '相邻采样帧差', '采样跨帧数', '期间读取失败次数', '供电参考', '耗电参考',
           '重工血量及排队参考', '矿车任务细节', '活动小队参考', '扩展缺读',
           '船厂数', '船厂状态及排队参考', '在造舰艇及进度', '在场舰艇')


@dataclass(frozen=True)
class Miner:
    name: str
    ident: int
    pos: str
    hp: int
    mission: int
    ore_candidate: float

    def detail(self):
        # Check the other slots and the cash ledger before inferring a delivery.
        ore = f'{self.ore_candidate:g}' if 0 <= self.ore_candidate <= 10000 else '?'
        return (f'{self.name}#{self.ident}{self.pos} HP={self.hp} '
                f'任务={self.mission} 矿量参考={ore}')


@dataclass(frozen=True)
class Ship:
    name: str
    ident: int
    pos: str
    hp: int
    mission: int
    team: int

    def detail(self):
        return (f'{self.name}#{self.ident}{self.pos} HP={self.hp} '
                f'任务={self.mission} 小队={self.team:X}')


@dataclass
class Side:
    name: str
    cash: int
    initial: int = 0
    miners: list = field(default_factory=list)
    factories: list = field(default_factory=list)
    progress: list = field(default_factory=list)
    vehicles: dict = field(default_factory=dict)
    tracked: list = field(default_factory=list)
    refineries: list = field(default_factory=list)
    products: list = field(default_factory=list)
    spent: int = 0
    owner: int = 0
    in_progress: dict = field(default_factory=dict)
    yards: list = field(default_factory=list)
    yard_progress: list = field(default_factory=list)
    ships: dict = field(default_factory=dict)

    @property
    def active(self):
        return bool(self.cash or self.initial or self.factories or self.vehicles or self.refineries or self.yards)

    def naval_row(self):
        return (len(self.yards), ' | '.join(self.yards), ' | '.join(self.yard_progress),
                ' | '.join(ship.detail() for ship in self.ships.values()))

    def row(self):
        return (self.name, self.cash, len(self.miners), self.vehicles.get('HARV', 0),
                self.vehicles.get('CMIN', 0), ' | '.join(self.miners), len(self.factories),
                ' | '.join(self.factories), ' | '.join(self.progress),
                ' '.join(f'{k}×{v}' for k, v in sorted(self.vehicles.items())),
                ' | '.join(m.detail() for m in self.tracked), ' | '.join(self.refineries),
                ' | '.join(self.products))


def cell(obj):
    x, y = struct.unpack_from('<ii', obj, 136)
    if 0 < x < 512*256 and 0 < y < 512*256 and 0 < number(obj, 108) < 0x80000000:
        return f'({x//256},{y//256})'


def flight_reports(evidence):
    """Keep the old single-Eagle text when only fixed flak is present."""
    locked = air_tracking.locks(evidence)
    for member,plane in evidence.aircraft.items():
        guns = locked[member]
        team = number(plane,1220)
        group = air_tracking.flight_group(evidence,plane)
        limit = evidence.flight_teams[team][1] if team else None
        line = f'BEAG#{number(plane,16)} 位置={cell(plane) or "?"} 生命参考={number(plane,108)} '
        if limit==1 and all(gun.startswith('NAFLAK#') for gun in guns):
            line += f'防空炮指向参考={len(guns)}'
        else:
            ref = number(plane,552)
            target = evidence.objects.get(ref,'?' if ref else '无')
            line += f'编队={group} 目标参考={target} 防空指向参考={len(guns)}'
        yield ' '.join([line,*guns])


def sample(read, evidence=None, *, player_aircraft=True):
    """Read only campaign objects. Reject incomplete snapshots instead of logging zeros."""
    def word(address):
        return number(read(address, 4))

    def checked(address, kind, size):
        obj = read(address, size)
        if number(obj) != kind:
            raise ValueError(f'对象布局不符 {kind:X}')
        return obj

    types = {}

    def type_id(address, kind):
        key = address, kind
        if key not in types:
            types[key] = label(checked(address, kind, 100)[36:])
        return types[key]

    if word(MODE) != 0:
        return None
    player, frame, scenario = word(PLAYER), word(FRAME), word(SCENARIO)
    if not player or not scenario or not 0 < frame <= 0x7FFFFFFF:
        return None
    mission = label(read(scenario + 2108, 64)).upper()
    if not mission.endswith('.MAP'):
        return None
    houses = vector(read, HOUSES, 64)
    if player not in houses:
        return None
    sides = {}
    for index, key in enumerate(houses):
        house = checked(key, HOUSE, 592)
        if number(house, 48) != index:
            raise ValueError('所属方编号不符')
        name = label(read(key + 89824, 64))
        if key != player and name.lower() not in ('neutral house', 'special house'):
            sides[key] = Side(name, struct.unpack_from('<i', house, 588)[0], number(house, 292),
                              spent=number(house, 540), owner=key)

    buildings = vector(read, BUILDINGS, 8192)
    units = vector(read, UNITS, 8192)
    if evidence:
        evidence.collect(houses)
        if player_aircraft:
            evidence.attempt('玩家飞机',evidence.player_eagles,player)
    pending = set()
    if evidence:
        for owner, target in evidence.production.values():
            if target and target in units and owner in sides:
                unit = checked(target, UNIT, 1456)
                if number(unit, 436) != owner:
                    raise ValueError('生产对象归属变化')
                pending.add(target)
    for key in buildings:
        building = checked(key, BUILDING, 1056)
        owner = number(building, 436)
        pos = cell(building)
        if evidence:
            kind = evidence.attempt('建筑类型', type_id, number(building, 1048), BUILDING_TYPE)
            evidence.objects[key] = f'{kind or "?"}#{number(building, 16)}{pos or ""}'
        if owner not in sides or not pos:
            continue
        name = type_id(number(building, 1048), BUILDING_TYPE)
        if name in ('NAREFN','GAREFN'):
            sides[owner].refineries.append(f'{name}{pos} HP={number(building,108)}')
        naval = name in YARDS
        if not naval and name not in ('NAWEAP', 'GAWEAP'):
            continue
        link = number(building, 1052)
        side = sides[owner]
        site = f'{name}#{number(building, 16)}{pos}' if naval else pos
        queue = '无关联生产对象'
        if link:
            queue = evidence.queues.get(link, '?') if evidence else '?'
        if evidence and not naval:
            evidence.plants[owner].append(f'{evidence.objects[key]} HP={number(building, 108)} 排队={queue}')
        product = '空闲'
        if link:
            factory = checked(link, FACTORY, 108)
            if number(factory, 104) != owner:
                raise ValueError('生产设施归属变化')
            target = number(factory, 84)
            product = '无当前舰艇' if naval else '无当前车型'
            if target:
                unit = checked(target, UNIT, 1456)
                if number(unit, 436) != owner:
                    raise ValueError('生产对象归属变化')
                # Old traces may have the global factory link but no ship type record.
                if naval and evidence:
                    product = evidence.attempt('在造舰艇类型', type_id, number(unit, 1452), UNIT_TYPE) or '?'
                else:
                    product = type_id(number(unit, 1452), UNIT_TYPE)
                stage = number(factory, 36)
                if stage > 54:
                    raise ValueError('生产进度异常')
                ident = number(unit, 16)
                side.in_progress[ident] = (site, product, stage)
                if naval:
                    product = f'{product}#{ident}'
                    side.yard_progress.append(f'{site} {product} {stage}/54')
                else:
                    side.progress.append(f'{pos} {product} {stage}/54')
                    side.products.append(f'{pos} {product}#{ident}')
                pending.add(target)
        if naval:
            side.yards.append(f'{site} HP={number(building,108)} 排队={queue} {product}')
        else:
            side.factories.append(f'{name}{pos} {product}')

    miners = []
    for key in units:
        if key in pending:
            continue
        unit = checked(key, UNIT, 1456)
        side = sides.get(number(unit, 436))
        pos = cell(unit)
        if evidence:
            kind = evidence.attempt('车辆类型', type_id, number(unit, 1452), UNIT_TYPE)
            evidence.objects[key] = f'{kind or "?"}#{number(unit, 16)}{pos or ""}'
        if not side or not pos:
            continue
        name = type_id(number(unit, 1452), UNIT_TYPE)
        side.vehicles[name] = side.vehicles.get(name, 0) + 1
        if name in SHIPS:
            ident = number(unit, 16)
            side.ships[ident] = Ship(name, ident, pos, number(unit, 108),
                                     struct.unpack_from('<i',unit,152)[0], number(unit,1220))
        if name in ('HARV', 'CMIN'):
            miners.append((side.owner, unit))
            side.miners.append(name + pos)
            side.tracked.append(Miner(name, number(unit,16), pos, number(unit,108),
                                       struct.unpack_from('<i',unit,152)[0],
                                       ore_slots(unit)[0]))

    if evidence:
        for owner, unit in miners:
            evidence.miner(owner, unit)
    if word(MODE) != 0 or word(PLAYER) != player or word(SCENARIO) != scenario:
        return None
    if (vector(read, HOUSES, 64) != houses
            or vector(read, UNITS, 8192) != units or vector(read, BUILDINGS, 8192) != buildings):
        raise ValueError('采样时场景变化')
    end = word(FRAME)
    if end < frame:
        raise ValueError('采样时帧数回退')
    if evidence:
        evidence.span = end - frame
    return frame, player, mission, list(sides.values())


def capture(read, *, player_aircraft=True):
    evidence = Evidence(read)
    return sample(evidence.read, evidence, player_aircraft=player_aircraft), evidence


class Recorder:
    """Keep one file per run, including zeros after a side loses its last asset."""
    def __init__(self, directory, *, game=None, revision=None):
        self.game = game
        self.revision = revision
        self.metadata = None
        self.metadata_error = ""
        self.directory = directory
        self.file = None
        self.events = None
        self.seen = {}
        self.previous = None
        self.active = set()
        self.last_sides = {}
        self.rules = {}
        self.triggers = None
        self.failed = 0
        self.errors = set()
        self.archive = None
        self.warning = ''
        self.disk_check = 0
        self.flight_until = 0
        self.flight_focus = ((),())

    def close(self):
        if self.events and self.failed:
            print(f'记录结束前仍有 {self.failed} 次连续读取失败', file=self.events)
        if self.archive:
            self.archive.file.close()
        self.archive = None
        if self.file:
            self.file.close()
        if self.events:
            self.events.close()
        self.events = None
        self.metadata = None
        self.metadata_error = ""
        self.seen.clear()
        self.file = self.previous = None
        self.active.clear()
        self.last_sides.clear()
        self.rules.clear()
        self.triggers = None
        self.errors.clear()
        self.failed = self.disk_check = 0
        self.flight_until = 0
        self.flight_focus = ((),())
        self.warning = ''

    def follow_flight(self, snapshot, detail):
        # airlayer lost the last team before reactor damage could be observed.
        # Only extend the cadence. Rebuild the list of live objects every time.
        frame,player,mission,_ = snapshot
        if not self.previous or self.previous[1:]!=(player,mission) or frame<self.previous[0]:
            self.flight_until = 0
            self.flight_focus = ((),())
        if air_tracking.needs_burst(detail):
            self.flight_until = frame+detail.span+60
            self.flight_focus = air_tracking.focus(detail)
        return frame<=self.flight_until

    def sample_flight(self, snapshot, detail):
        if self.follow_flight(snapshot,detail):
            last = detail.attempt('空袭加采',air_tracking.burst,detail,snapshot[0],
                                  FRAME,(MODE,PLAYER,SCENARIO),follow=True,previous_focus=self.flight_focus)
            if last is not None:
                self.flight_until = last+60

    def failure(self, exc):
        self.failed += 1
        if self.events and self.failed == 1:
            print(f'第{self.previous[0]}帧后读取失败 {exc}', file=self.events, flush=True)
        return f'本次未采集，连续 {self.failed} 次 {exc}'

    def save_details(self, now, frame, evidence):
        for report in flight_reports(evidence):
            print(f'第{frame}帧  {report}', file=self.events)
        for code, rule in evidence.rules.items():
            if self.rules.get(code) != rule:
                print(f'第{frame}帧  本局定义 {code} {rule}', file=self.events)
                self.rules[code] = rule
        if self.errors != evidence.errors:
            self.errors = evidence.errors.copy()
            print(f'第{frame}帧  {" / ".join(sorted(self.errors)) or "扩展读取恢复"}', file=self.events)
        if not any(s.startswith('触发实例') for s in self.errors):
            if self.triggers != evidence.triggers:
                old = self.triggers or {}
                for code in sorted(old.keys() | evidence.triggers.keys()):
                    flag = evidence.triggers.get(code)
                    if old.get(code) != flag:
                        status = {None: '未见实例', 0: '禁用', 1: '启用'}[flag]
                        print(f'第{frame}帧  触发器 {code} {status}', file=self.events)
                self.triggers = evidence.triggers
        if self.warning:
            return
        try:
            if time.monotonic() >= self.disk_check:
                self.disk_check = time.monotonic() + 5
                if shutil.disk_usage(self.directory).free < 512 << 20:
                    raise OSError('磁盘可用空间不足 512 MiB')
            if not self.archive:
                self.archive = trace.Writer(Path(self.file.name).with_suffix('.r2log').open('xb'))
            self.archive.append(round(now.timestamp() * 1e6), frame, evidence.span, self.failed,
                                evidence.records, evidence.errors)
        except (OSError, ValueError) as exc:
            self.warning = f'本局压缩记录已停，继续 CSV 和 TXT。{exc}'
            print(f'第{frame}帧  {self.warning}', file=self.events, flush=True)

    def record(self, snapshot, evidence=None):
        if snapshot is None:
            self.close()
            return '等待单人战役'
        frame, player, mission, sides = snapshot
        if self.previous:
            old_frame, old_player, old_mission = self.previous
            if old_player != player or old_mission != mission or frame < old_frame:
                self.close()
            elif frame == old_frame:
                return self.status() + '（帧未推进）'
        self.active.update(s.name for s in sides if s.active)
        if not self.active:
            return '等待 AI 数据'
        now = datetime.now()
        if not self.file:
            path = self.directory / now.strftime('RA2-%Y%m%d-%H%M%S-%f.csv')
            self.file = path.open('x', newline='', encoding='utf-8-sig')
            self.events = path.with_suffix('.txt').open('x', encoding='utf-8-sig')
            print(f'{mission}  从第{frame}帧开始观察。轨迹与账目见同名 CSV。'
                  '\n定义、实例和在造项目分开记录。实例消失不等于触发成功。'
                  '\n现金差额加支出增量含其他资金来源，不能单独认定卸矿。', file=self.events)
            self.writer = csv.writer(self.file)
            self.writer.writerow(COLUMNS)
        if self.failed:
            print(f'第{frame}帧  读取恢复，期间失败 {self.failed} 次', file=self.events)
        changed = evidence and any(self.rules.get(k)!=v for k,v in evidence.rules.items())
        if evidence:
            self.save_details(now, frame, evidence)
        if not self.metadata_error and (self.metadata is None or changed):
            try:
                if self.metadata is None:
                    self.metadata = begin_run(self.game,self.directory.parent,self.revision,snapshot)
                save_metadata(self.file.name,self.metadata,self.rules)
            except (OSError,ValueError) as exc:
                self.metadata_error = f'版本记录失败 {exc}'
                print(self.metadata_error,file=self.events,flush=True)
        gap = frame - self.previous[0] if self.previous else ''
        for side in sides:
            if side.name in self.active:
                row = side.row()
                prev = self.last_sides.get(side.name)
                delta = ''
                if prev and side.spent >= prev.spent:
                    delta = side.cash - prev.cash + side.spent - prev.spent
                columns = evidence.columns(side.owner) if evidence else ('',)*6
                naval = side.naval_row()
                self.writer.writerow((now.isoformat(timespec='milliseconds'), frame, mission, *row,
                                      side.spent, delta, gap, evidence.span if evidence else '',
                                      self.failed, *columns, *naval))
                if delta:
                    print(f'第{frame}帧  {side.name}  现金 {prev.cash}→{side.cash}  '
                          f'支出增量 {side.spent-prev.spent}  其他净变动 {delta:+d}  {row[5]}',
                          file=self.events)
                key = (tuple(sorted(side.factories)), tuple(sorted(side.vehicles.items())),
                       tuple(sorted((m.ident, m.hp, m.mission) for m in side.tracked)),
                       tuple(sorted(side.refineries)), tuple(sorted(side.products)),
                       columns[:3], columns[4], naval[1], naval[3])
                if self.seen.get(side.name) != key:
                    self.seen[side.name] = key
                    factories = ' | '.join(side.factories) or '无重工'
                    vehicles, miners, refineries, products = row[-4:]
                    details = '  '.join(v for v in (vehicles or '无在场车辆', miners, refineries, products,
                                                     columns[2], columns[4], *naval[1:]) if v)
                    print(f'{now:%H:%M:%S}  第{frame}帧  {side.name}  现金 {side.cash}  累计支出 {side.spent}  '
                          f'矿车 {len(side.miners)}  {factories}  {details}', file=self.events, flush=True)
                self.last_sides[side.name] = side
        self.file.flush()
        self.events.flush()
        self.failed = 0
        self.previous = frame, player, mission
        return self.status()

    def status(self):
        state = f'记录中 {Path(self.file.name).name}  游戏帧 {self.previous[0]}'
        if self.archive:
            size = self.file.tell() + self.events.tell() + self.archive.file.tell()
            state += f'  本段共 {size/1048576:.2f} MiB'
        return '  '.join(s for s in (state, self.warning, self.metadata_error, ' / '.join(sorted(self.errors))) if s)


def watch(image, directory):
    recorder = Recorder(directory,game=image.parent if image else None,revision=recorder_revision())
    process = None
    state = directory / '状态.txt'
    last = 0
    message = ''
    try:
        while not (directory / 'stop').exists():
            start = time.monotonic()
            burst_time = 0
            delay = 1.5
            if process and not process.running():
                process.close()
                process = None
                recorder.close()
            try:
                if not process:
                    process = CampaignProcess.find(image)
                if process:
                    delay = 0.1
                    snapshot, evidence = capture(process.read)
            except (OSError, ValueError) as exc:
                message = recorder.failure(exc)
            else:
                if process and snapshot:
                    # A fighter can cross the flak screen between normal ground samples.
                    delay = 0.01 if evidence.eagle_sizes or evidence.aircraft else 0.05
                    advanced = not recorder.previous or snapshot[0] != recorder.previous[0]
                    if advanced:
                        before = time.monotonic()
                        recorder.sample_flight(snapshot,evidence)
                        burst_time = time.monotonic()-before
                message = recorder.record(snapshot, evidence) if process else '等待原版 RA2 启动'
            if time.monotonic() - last >= 1:
                state.write_text(f'{datetime.now():%Y-%m-%d %H:%M:%S}  {message}\n', encoding='utf-8')
                last = time.monotonic()
            # A bounded burst already includes sleeps. Do not multiply them by four.
            elapsed = time.monotonic() - start
            time.sleep(max(0,delay-elapsed,min(4*(elapsed-burst_time),.25)-burst_time))
    finally:
        recorder.close()
        if process:
            process.close()
        state.write_text('已停止\n', encoding='utf-8')


def watcher_locked(directory):
    """An existing file is not evidence that a watcher still owns its byte lock."""
    path = directory / 'watch.lock'
    if not path.exists():
        return False
    import errno
    import msvcrt
    with path.open('r+b') as lock:
        try:
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError as exc:
            if exc.errno!=errno.EACCES:
                raise
            return True
        msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)
    return False


def watcher_status(directory):
    if not watcher_locked(directory):
        return False,'记录器未运行，请忽略旧状态文件'
    if (directory/'stop').exists():
        return False,'记录器正在停止'
    state = directory/'状态.txt'
    if not state.is_file():
        return False,'记录器已启动，尚无状态'
    line = state.read_text(encoding='utf8').strip()
    if not line or line.startswith('已停止') or not 0<=time.time()-state.stat().st_mtime<=10:
        return False,'记录器状态无效或超过 10 秒未更新'
    return True,line


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, help='原版 RA2 目录，默认读取注册表')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--stop', action='store_true', help='停止本项目的记录器')
    mode.add_argument('--status', action='store_true', help='仅核对记录器锁与状态更新时间')
    args = parser.parse_args()
    if args.status:
        try:
            ok,message = watcher_status(OUTPUT)
        except (OSError,ValueError) as exc:
            parser.exit(1,f'无法核对记录器状态 {exc}\n')
        print(message)
        if not ok:
            raise SystemExit(1)
        return
    OUTPUT.mkdir(exist_ok=True, parents=True)
    stop = OUTPUT / 'stop'
    if args.stop:
        stop.touch()
        return
    import msvcrt
    with (OUTPUT / 'watch.lock').open('a+b') as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return
        stop.unlink(missing_ok=True)
        try:
            watch(game_image(args.game), OUTPUT)
        except KeyboardInterrupt:
            pass
        except (OSError, ValueError) as exc:
            (OUTPUT / '状态.txt').write_text(f'已停止 {exc}\n', encoding='utf-8')
            raise


if __name__ == '__main__':
    main()

"""Read-only RA2 1.006 campaign snapshots. See docs/skill/references/format-notes.md.

Record offsets are relative to the serialized class ID. Object keys identify
references inside ONE save only. Never compare their numeric values across saves.
"""
from collections import Counter
from io import BytesIO
from pathlib import Path
import re
import struct

import lzo
import olefile

VERSION = 166092
MAX_FILE = 32 << 20
MAX_OUTPUT = 96 << 20
MINERS = {'HARV', 'CMIN'}
# Serialized COM class IDs in file byte order, followed by a four-byte object key.
HOUSE = bytes.fromhex('10a9d4d9c687d111b70700a024ddafd1')
VEHICLE = bytes.fromhex('ca2d270e0f9cd111b70900a024ddafd1')
VEHICLE_TYPE = bytes.fromhex('ea42bddc4605d211aca4006008055bb5')
BUILDING = bytes.fromhex('c62d270e0f9cd111b70900a024ddafd1')
BUILDING_TYPE = bytes.fromhex('db338bae1c06d211aca4006008055bb5')
FACTORY = bytes.fromhex('a8d9ec34b00ad211aca7006008055bb5')
TAG = bytes.fromhex('32e4f654ed09d211aca5006008055bb5')
TAG_TYPE = bytes.fromhex('33e4f654ed09d211aca5006008055bb5')
TRIGGER = bytes.fromhex('90152dc02a0ad211aca7006008055bb5')
TRIGGER_TYPE = bytes.fromhex('91152dc02a0ad211aca7006008055bb5')
AI_RULE = bytes.fromhex('243509baf44cd211bc2600104b8fb04d')
TEAM = bytes.fromhex('4ea6dbd17807d211aca5006008055bb5')
SCRIPT = bytes.fromhex('47a6f3428907d211aca5006008055bb5')
FORCE = bytes.fromhex('1e34de617407d211aca5006008055bb5')


def decompress(data):
    """Unlike IsoMapPack5, the second uint32 is a capacity, even for the tail."""
    raw = bytearray()
    i = 0
    while i < len(data):
        if i + 8 > len(data):
            raise ValueError('存档压缩块头不完整')
        length, capacity = struct.unpack_from('<II', data, i)
        i += 8
        if not 0 < length <= 131072 or i + length > len(data) or not 0 < capacity <= 65536:
            raise ValueError('存档压缩块长度异常')
        if len(raw) + capacity > MAX_OUTPUT:
            raise ValueError('存档解压结果超出限制')
        try:
            chunk = lzo.decompress(data[i:i+length], False, capacity, algorithm='LZO1X')
        except lzo.error as exc:
            raise ValueError('存档 LZO 数据无效') from exc
        i += length
        if not chunk or (i < len(data) and len(chunk) != capacity):
            raise ValueError('存档压缩块内容不完整')
        raw.extend(chunk)
    return raw


def load(path):
    """Read one bounded file image. Only use two streams, never player metadata."""
    with Path(path).open('rb') as f:
        data = f.read(MAX_FILE + 1)
    if len(data) > MAX_FILE:
        raise ValueError('存档超过 32 MiB')
    try:
        with olefile.OleFileIO(BytesIO(data)) as doc:
            if doc.get_size('Internal Version') != 4:
                raise ValueError('存档版本字段长度异常')
            version = int.from_bytes(doc.openstream('Internal Version').read(), 'little')
            if version != VERSION:
                raise ValueError(f'不支持的存档内部版本 {version}，预期 {VERSION}')
            size = doc.get_size('CONTENTS')
            if not 0 < size <= len(data):
                raise ValueError('存档 CONTENTS 长度异常')
            contents = doc.openstream('CONTENTS').read()
            if len(contents) != size:
                raise ValueError('存档 CONTENTS 被截断')
    except (OSError, IndexError, struct.error, RecursionError) as exc:
        raise ValueError('无法读取 RA2 复合存档或缺少必要的数据流') from exc
    return Snapshot(decompress(contents)).report()


class Snapshot:
    def __init__(self, raw):
        self.raw = raw

    def text(self, start, length=64, *, label=False):
        field = self.raw[start:start+length].partition(b'\0')[0]
        if len(field) == length or (not label and (not field or any(c < 32 for c in field))):
            raise ValueError('存档名称缺失或布局不符')
        return field.decode('latin1')

    def number(self, start):
        return struct.unpack_from('<I', self.raw, start)[0]

    def records(self, guid, size):
        """Index by in-file object key. Reject duplicate keys and short records."""
        items = {}
        for match in re.finditer(re.escape(guid), self.raw):
            i = match.start()
            if i + size > len(self.raw):
                raise ValueError('存档对象不完整')
            key = self.number(i + 16)
            if not key or key in items:
                raise ValueError('存档对象标识异常')
            items[key] = i
        return items

    def types(self, guid):
        return {k: self.text(i+56) for k, i in self.records(guid, 120).items()}

    def houses(self):
        names, rows = {}, {}
        for key, i in self.records(HOUSE, 90140).items():
            name = self.text(i+89844)
            if self.number(i+90136) != key or name in rows:
                raise ValueError('所属方记录与已知存档布局不符')
            names[key] = name
            rows[name] = dict(start_credits=self.number(i+312), cash_candidate=self.number(i+608),
                              vehicles=Counter(), buildings=Counter(), miners=[])
        if not rows:
            raise ValueError('没有找到 RA2 所属方')
        return names, rows

    def triggers(self):
        definitions = self.records(TRIGGER_TYPE, 176)
        ids = {k: self.text(i+56) for k, i in definitions.items()}
        # Some legacy maps include arbitrary bytes in trigger names. Keep these
        # in Latin-1 (like maplib) for comparison, never use them as identifiers.
        result = {ids[k]: dict(name=self.text(i+120, 52, label=True), enabled=None)
                  for k, i in definitions.items()}
        if len(result) != len(ids):
            raise ValueError('重复的地图触发器 ID')
        for i in self.records(TRIGGER, 85).values():
            entry = result[ids[self.number(i+56)]]
            flag = self.raw[i+84]
            if flag not in (0, 1) or entry['enabled'] is not None:
                raise ValueError('触发器实例状态不明确')
            entry['enabled'] = bool(flag)
        return result

    def miner_rules(self, vehicles):
        """Only report primary single-miner teams with a matching type reference."""
        teams = self.records(TEAM, 244)
        scripts = self.records(SCRIPT, 184)
        forces = self.records(FORCE, 192)
        rules = []
        for a in self.records(AI_RULE, 280).values():
            target = self.number(a+236)
            if vehicles.get(target) not in MINERS:
                continue
            team = teams[self.number(a+240)]
            force = forces[self.number(team+240)]
            if (self.number(force+176) != 1 or self.number(force+184) != 1
                    or self.number(force+188) != target):
                continue
            script = scripts[self.number(team+236)]
            n = self.number(script+180)
            if n > 50 or script+184+8*n > len(self.raw):
                raise ValueError('矿车脚本长度异常')
            steps = [list(struct.unpack_from('<ii', self.raw, script+184+8*j)) for j in range(n)]
            rules.append(dict(id=self.text(a+56), name=self.text(a+120, 52),
                              team=self.text(team+56), script=self.text(script+56),
                              force=self.text(force+56), target=vehicles[target],
                              condition=self.number(a+184), comparator=self.raw[a+248:a+280].hex(),
                              steps=steps))
        return rules

    def cell(self, i):
        x, y = struct.unpack_from('<ii', self.raw, i+156)
        # Units in production can have no map position.
        return [x//256, y//256] if 0 < x < 512*256 and 0 < y < 512*256 else None

    def inventory(self, owners, houses, types):
        tags = self.types(TAG_TYPE)
        attached = {k: tags[self.number(i+56)] for k, i in self.records(TAG, 60).items()}
        units = self.records(VEHICLE, 1476)
        factories = self.records(FACTORY, 128)
        buildings = self.types(BUILDING_TYPE)
        matched, production = set(), []
        for i in self.records(BUILDING, 1076).values():
            name = buildings[self.number(i+1068)]
            owner = owners[self.number(i+456)]
            houses[owner]['buildings'][name] += 1
            factory = self.number(i+1072)
            if not factory:
                continue
            f = factories[factory]
            if self.number(f+124) != self.number(i+456):
                raise ValueError('生产记录所属方不一致')
            unit = units.get(self.number(f+104))
            if unit is not None:
                if self.number(unit+456) != self.number(i+456):
                    raise ValueError('在造车辆所属方不一致')
                matched.add(factory)
                production.append(dict(owner=owner, factory=name, cell=self.cell(i),
                                       vehicle=types[self.number(unit+1472)]))
        # Exclude all factory-linked vehicles, including those lacking a building link.
        pending = {self.number(f+104) for f in factories.values()}
        unlocated = 0
        for key, i in units.items():
            if key in pending:
                continue
            cell = self.cell(i)
            if cell is None:
                unlocated += 1
                continue
            house = houses[owners[self.number(i+456)]]
            name = types[self.number(i+1472)]
            house['vehicles'][name] += 1
            if name in MINERS:
                tag = self.number(i+72)
                house['miners'].append(dict(type=name, cell=cell, tag=attached[tag] if tag else None))
        return dict(production=production, other_factories=len(factories)-len(matched),
                    unlocated_vehicles=unlocated)

    def report(self):
        scenario = self.text(2108)
        if not re.fullmatch(r'[\w.-]+\.map', scenario, re.I | re.ASCII):
            raise ValueError('不支持的任务标识或存档布局')
        try:
            owners, houses = self.houses()
            types = self.types(VEHICLE_TYPE)
            if not types or not self.types(BUILDING_TYPE):
                raise ValueError('存档缺少类型表')
            inventory = self.inventory(owners, houses, types)
            return dict(scenario=scenario.upper(), version=VERSION, houses=houses,
                        triggers=self.triggers(), miner_rules=self.miner_rules(types), **inventory)
        except (KeyError, struct.error) as exc:
            raise ValueError('存档存在未解析的引用或记录不完整') from exc

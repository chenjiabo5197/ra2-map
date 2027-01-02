"""Synthetic campaign fixtures shared by recorder and replay tests."""

import struct
import unittest

from ra2map import live as l
from ra2map import live_details as d


def record(size, fields):
    data = bytearray(size)
    for offset, value in fields.items():
        if isinstance(value, str):
            value = value.encode('ascii') + b'\0'
            data[offset:offset+len(value)] = value
        else:
            struct.pack_into('<I', data, offset, value)
    return data


def fixture():
    player, ai, neutral = 0x10000, 0x30000, 0x50000
    miner, pending, factory, plant = 0x80000, 0x81000, 0x82000, 0x83000
    data = {l.MODE: record(4, {0: 0}), l.FRAME: record(4, {0: 150}),
            l.PLAYER: record(4, {0: player}), l.SCENARIO: record(4, {0: 0xA0000}),
            0xA0000+2108: record(64, {0: 'all01t.map'})}
    for i, (house, name) in enumerate(((player, 'Alliance'), (ai, 'Russians'), (neutral, 'Neutral'))):
        data[house] = record(592, {0: l.HOUSE, 48: i, 292: 40000, 588: 38500})
        data[house+89824] = record(64, {0: name + ' House'})
    for base, items in ((l.HOUSES, (player, ai, neutral)), (l.UNITS, (miner, pending)),
                        (l.BUILDINGS, (plant,))):
        data[base] = record(20, {4: base+32, 8: len(items), 16: len(items)})
        data[base+32] = struct.pack(f'<{len(items)}I', *items)
    data[0x90000] = record(100, {0: l.UNIT_TYPE, 36: 'HARV'})
    data[0x91000] = record(100, {0: l.BUILDING_TYPE, 36: 'NAWEAP'})
    on_map = {108: 500, 136: 48*256+128, 140: 47*256+128, 436: ai}
    for unit in (miner, pending):
        data[unit] = record(1456, {**on_map, 0: l.UNIT, 1452: 0x90000})
    data[plant] = record(1056, {**on_map, 0: l.BUILDING, 1048: 0x91000, 1052: factory})
    data[factory] = record(108, {0: l.FACTORY, 36: 23, 84: pending, 104: ai})
    return data


class LiveTestCase(unittest.TestCase):
    def setUp(self):
        self.data = fixture()

    def read(self, address, size):
        self.assertEqual(len(self.data[address]), size)
        return self.data[address]

    def change(self, address, offset, value):
        struct.pack_into('<I', self.data[address], offset, value)

    def expanded(self):
        for key in (0x10000, 0x30000, 0x50000):
            self.data[key+21200] = record(32, {0:2000, 4:85})
        for base, key in ((d.TRIGGERS, 0xb0000), (d.DEFINITIONS, 0xb1000),
                          (d.FACTORIES, 0x82000), (d.TEAMS, 0xb7000), (d.INFANTRY, 0),
                          (d.AI_RULES, 0xba000), (d.AIRCRAFTS, 0)):
            self.data[base] = record(20, {4:base+8, 8:1, 16:int(bool(key))})
            self.data[base+8] = record(4, {0:key})
        self.data.update({
            0xb0000: record(68, {0:d.TRIGGER, 36:0xb1000, 64:1}),
            0xb1000: record(180, {0:d.TRIGGER_TYPE, 36:'Loss1', 172:0xb2000, 176:0xb3000}),
            0xb2000: record(56, {0:d.EVENT, 44:48}),
            0xb3000: record(120, {0:d.ACTION, 44:4, 48:0xb4000}),
            0xb4000: record(224, {0:d.TEAM_TYPE, 36:'Replace', 216:0xb5000, 220:0xb6000}),
            0xb5000: record(564, {0:d.SCRIPT_TYPE, 36:'Return', 160:1, 164:58, 168:15}),
            0xb6000: record(212, {0:d.FORCE, 156:1, 164:1, 168:0x90000}),
            0xb7000: record(156, {0:d.TEAM, 36:0xb4000, 40:0xb8000, 44:0x30000, 72:1}),
            0xb8000: record(48, {0:d.SCRIPT, 36:0xb5000}),
            0xb9000: record(8, {0:0x90000, 4:0x90000}),
            0xba000: record(260, {0:d.AI_RULE, 36:'Miners', 216:0x90000, 220:0xb4000}),
        })
        for offset, value in ((64, 0xb9000), (68, 2), (76, 2)):
            self.change(0x82000, offset, value)
        self.change(0x80000, 16, 41)
        self.change(0x80000, 1220, 0xb7000)
        self.change(0x81000, 16, 42)

    def detailed(self, address, size):
        if address not in self.data:
            raise OSError('模拟读取失败')
        return bytes(self.read(address, size))

    def single_eagle(self):
        self.expanded()
        self.data[0x94000] = record(100,{0:0x79B678,36:'BEAG'})
        self.change(0xb6000,168,0x94000)
        self.change(0xb7000,44,0x10000)
        self.change(0xb7000,56,0x95000)
        self.change(0xb7000,84,0x95000)
        self.data[0x95000] = record(1224,{0:d.AIRCRAFT,16:73,108:160,136:55*256,140:48*256,
                                          436:0x10000,1220:0xb7000})
        self.data[0x91000] = record(100,{0:l.BUILDING_TYPE,36:'NAFLAK'})
        self.change(0x83000,16,99)
        self.change(0x83000,552,0x95000)

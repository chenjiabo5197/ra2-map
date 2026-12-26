"""Synthetic serialized records only. Neither a game installation nor a save is required."""
from contextlib import redirect_stdout, redirect_stderr
from io import BytesIO, StringIO
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import lzo

from ra2map import savegame as sg, savecheck


class Records:
    def __init__(self):
        self.data = bytearray(3000)
        self.text(2108, 'ALL01T.MAP')

    def text(self, i, name):
        self.data[i:i+len(name)+1] = name.encode('ascii') + b'\0'

    def number(self, i, *values):
        struct.pack_into('<' + 'I' * len(values), self.data, i, *values)

    def record(self, kind, key, name=None, size=300):
        base = len(self.data)
        self.data.extend(bytes(size))
        self.data[base:base+16] = kind
        self.number(base+16, key)
        if name:
            self.text(base+56, name)
        return base

    def snapshot(self):
        return sg.Snapshot(self.data).report()


def example():
    r = Records()
    h = r.record(sg.HOUSE, 10, size=90500)
    r.text(h+89844, 'Russians House')
    r.number(h+90136, 10)
    r.number(h+312, 40000)
    r.number(h+608, 36000)
    r.record(sg.VEHICLE_TYPE, 11, 'HARV')
    r.record(sg.BUILDING_TYPE, 12, 'NAWEAP')
    b = r.record(sg.BUILDING, 13, size=1100)
    r.number(b+156, 1280, 2560)
    r.number(b+456, 10)
    r.number(b+1068, 12, 14)
    f = r.record(sg.FACTORY, 14)
    r.number(f+104, 16)
    r.number(f+124, 10)
    r.record(sg.TAG_TYPE, 21, '02000070')
    r.number(r.record(sg.TAG, 22)+56, 21)
    for key in (15, 16, 17):
        v = r.record(sg.VEHICLE, key, size=1500)
        r.number(v+456, 10)
        r.number(v+1472, 11)
        if key != 17:
            # A production reference must take precedence over even a valid position.
            r.number(v+156, 256*48+128, 256*47+128)
        if key == 15:
            r.number(v+72, 22)
    t = r.record(sg.TRIGGER_TYPE, 31, '01000070')
    r.text(t+120, 'Initial loss 1')
    trigger = r.record(sg.TRIGGER, 32)
    r.number(trigger+56, 31)
    r.number(trigger+84, 1)
    rule = r.record(sg.AI_RULE, 41, '04000090')
    r.text(rule+120, 'Restock miners')
    r.number(rule+184, 1)
    r.number(rule+236, 11, 42, 0, 2)
    r.number(r.record(sg.TEAM, 42, '03030002')+236, 43, 44)
    r.number(r.record(sg.SCRIPT, 43, '03020002')+180, 1, 58, 15)
    r.number(r.record(sg.FORCE, 44, '03010002')+176, 1, 0, 1, 11)
    return r


def block(raw, capacity=65536):
    part = lzo.compress(raw, 1, False, algorithm='LZO1X')
    return struct.pack('<II', len(part), capacity) + part


class SaveTest(unittest.TestCase):
    def test_short_tail_and_bounds(self):
        first = block(b'x' * 65536)
        last = block(b'final')
        self.assertEqual(sg.decompress(first+last), b'x' * 65536 + b'final')
        for invalid in (b'123', last[:-1], last+last, block(b'x', 80000), bytes(8)):
            with self.subTest(data=invalid[:8]), self.assertRaises(ValueError):
                sg.decompress(invalid)
        with patch.object(sg, 'MAX_OUTPUT', 65536), self.assertRaises(ValueError):
            sg.decompress(first+last)

    def test_read_only_streams(self):
        with TemporaryDirectory() as directory, patch.object(sg.olefile, 'OleFileIO') as ole:
            path = Path(directory)/'snapshot.sav'
            raw = example().data
            packed = block(bytes(raw[:65536])) + block(bytes(raw[65536:]))
            streams = {'CONTENTS': packed, 'Internal Version': struct.pack('<I', sg.VERSION)}
            path.write_bytes(packed)
            doc = ole.return_value.__enter__.return_value
            doc.get_size.side_effect = lambda name: len(streams[name])
            doc.openstream.side_effect = lambda name: BytesIO(streams[name])
            self.assertEqual(sg.load(path)['scenario'], 'ALL01T.MAP')
            streams['Internal Version'] = bytes(4)
            with self.assertRaisesRegex(ValueError, '不支持'):
                sg.load(path)
            self.assertEqual(path.read_bytes(), packed)

    def test_vehicle_factory_and_rule(self):
        x = example().snapshot()
        house = x['houses']['Russians House']
        self.assertEqual(house['vehicles'], {'HARV': 1})
        self.assertEqual(house['miners'], [dict(type='HARV', cell=[48,47], tag='02000070')])
        self.assertEqual(x['unlocated_vehicles'], 1)
        self.assertEqual(x['production'], [dict(owner='Russians House', factory='NAWEAP',
                                              cell=[5,10], vehicle='HARV')])
        self.assertEqual(x['miner_rules'][0]['steps'], [[58,15]])
        self.assertTrue(x['triggers']['01000070']['enabled'])

    def test_missing_references_and_ambiguous_layout(self):
        for kind, offset in ((sg.HOUSE, 90136), (sg.VEHICLE, 1472),
                             (sg.FACTORY, 124), (sg.SCRIPT, 180), (sg.TEAM, 236)):
            r = example()
            r.number(r.data.index(kind)+offset, 999)
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                r.snapshot()
        r = example()
        r.record(sg.VEHICLE_TYPE, 11, 'HTNK')
        with self.assertRaisesRegex(ValueError, '标识'):
            r.snapshot()

    def test_trigger_without_instance_and_comparison(self):
        r = example()
        r.data[r.data.index(sg.TRIGGER)] = 0
        x, y = r.snapshot(), example().snapshot()
        self.assertIsNone(x['triggers']['01000070']['enabled'])
        y['houses']['Russians House']['vehicles']['HARV'] = 0
        delta = savecheck.compare(x, y)
        self.assertEqual(delta['Russians House']['vehicles'], {'HARV': -1})
        y['scenario'] = 'OTHER.MAP'
        with self.assertRaisesRegex(ValueError, '不能'):
            savecheck.compare(x, y)

    def test_cli_map_and_changed_script(self):
        text = ('[Map]\n[Basic]\n[Triggers]\n01000070=Russians,<none>,Initial loss 1,0,1,1,1,0\n'
                '[AITriggerTypes]\n04000090=Restock miners,03030002,Russians,1,1,HARV,'
                + '02' + '00'*31 + ',5000,5000,5000,0,0,2,0,<none>,1,1,1\n'
                '[03030002]\nScript=03020002\nTaskForce=03010002\n'
                '[03020002]\n0=58,15\n[03010002]\n0=1,HARV\n'
                '[Units]\n0=Russians House,HARV,256,15,40,32,Harvest,02000070\n'
                '1=Russians House,HARV,256,45,42,32,Harvest,02000071\n')
        with TemporaryDirectory() as directory, patch.object(savecheck, 'load', return_value=example().snapshot()):
            path = Path(directory)/'check.map'
            for data, code in ((text, 0), (text.replace('58,15','58,1'), 1),
                               (text.replace('01000070', '01000099'), 1)):
                path.write_text(data, encoding='ascii')
                with redirect_stdout(StringIO()) as out:
                    self.assertEqual(savecheck.main(['first.sav', '--map', str(path), '--json']), code)
                check = json.loads(out.getvalue())['snapshots'][0]['map_check']
                self.assertEqual(bool(check['issues']), bool(code))
                self.assertEqual((check['matching_miner_tags'], check['starting_miner_tags']), (1, 2))

    def test_bad_input(self):
        with TemporaryDirectory() as directory, redirect_stderr(StringIO()):
            path = Path(directory)/'bad.sav'
            path.write_bytes(b'invalid')
            with self.assertRaises(SystemExit) as error:
                savecheck.main([str(path)])
            self.assertEqual(error.exception.code, 2)

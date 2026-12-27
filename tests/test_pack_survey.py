"""Pack survey: CSF XOR decoding and map counters on synthetic inputs only."""
import csv
from contextlib import redirect_stderr
from io import StringIO
import json
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from ra2map import pack_survey as ps


def csf_bytes(labels):
    """Build a minimal version-3 CSF with XORed UTF-16LE strings."""
    out = bytearray(b' FSC' + struct.pack('<III', 3, len(labels), sum(len(v) for _, v in labels)))
    out += bytes(8)
    for name, strings in labels:
        raw = name.encode('latin1')
        out += b' LBL' + struct.pack('<II', len(strings), len(raw)) + raw
        for text in strings:
            data = bytes(b ^ 0xff for b in text.encode('utf-16le'))
            out += b' RTS' + struct.pack('<I', len(text)) + data
    return bytes(out)


class PackSurveyTest(unittest.TestCase):
    def test_csf_xor_decode(self):
        blob = csf_bytes([('MISSION:ALL01a', ['任务目标一：摧毁敌军']),
                          ('THEME:Intro', ['开场'])])
        with TemporaryDirectory() as temp:
            path = Path(temp) / 'ra2.csf'
            path.write_bytes(blob)
            version, labels = ps.parse_csf(path)
        self.assertEqual(version, 3)
        self.assertEqual(dict(labels)['MISSION:ALL01a'], '任务目标一：摧毁敌军')
        self.assertEqual(dict(labels)['THEME:Intro'], '开场')

    def test_csf_rejects_bad_tag(self):
        blob = bytearray(csf_bytes([('A', ['x'])]))
        blob[24:28] = b'XXXX'
        with TemporaryDirectory() as temp:
            path = Path(temp) / 'bad.csf'
            path.write_bytes(bytes(blob))
            with self.assertRaises(ValueError):
                ps.parse_csf(path)

    def test_measure_map_counts_and_dedupe(self):
        text = '\n'.join([
            '[Basic]\nPlayer=Blue House\nIgnoreGlobalAITriggers=yes',
            '[Map]\nSize=0,0,60,60\nLocalSize=2,2,56,56\nTheater=SNOW',
            '[Countries]\n0=Blue\n1=Red',
            '[Houses]\n0=Blue House\n1=Red House\n11=Neutral House',
            '[Blue House]\nCountry=Blue\nAllies=Blue House\nCredits=80',
            '[Red House]\nCountry=Red\nCredits=200\nIQ=5\nNodeCount=1\n000=NAWEAP,10,10',
            '[Neutral House]\nCountry=Neutral',
            '[Structures]\n0=Red House,NAWEAP,10,10\n1=Red House,NAREFN,20,20',
            '[Units]\n0=Red House,HARV,22,22',
            '[Triggers]\na=Red,<none>,raid,0,1,1,1,0',
            '[Tags]\nt=2,raid,a',
            '[Events]\na=1,13,0,300',
            '[Actions]\na=1,4,1,team,0,0,0,0,A',
            '[team]\nHouse=Red\nTaskForce=squad',
            '[squad]\n0=2,HTNK',
        ])
        with TemporaryDirectory() as temp:
            folder = Path(temp) / 'packA'
            folder.mkdir()
            (folder / 'all01t.map').write_bytes(text.encode('latin1'))
            row = ps.measure_map(folder / 'all01t.map')
        self.assertEqual(row['玩家资金'], 8000)
        self.assertEqual(row['敌对重工'], 1)
        self.assertEqual(row['敌对矿厂'], 1)
        self.assertEqual(row['敌对矿车'], 1)
        self.assertEqual(row['循环调兵触发'], 1)
        self.assertEqual(row['建设计划节点'], 1)

    def test_survey_writes_outputs(self):
        with TemporaryDirectory() as temp:
            root = Path(temp) / 'packs'
            pack = root / '001 test'
            pack.mkdir(parents=True)
            (pack / 'all01t.map').write_bytes(b'[Basic]\nPlayer=Blue House\n[Map]\nSize=0,0,60,60\nTheater=SNOW\n[Countries]\n[Blue House]\nCountry=Blue\n[Houses]\n0=Blue House\n')
            (pack / 'ra2.csf').write_bytes(csf_bytes([('Brief:ALL01', ['简报']) ]))
            result = ps.survey(root, Path(temp) / 'out')
            self.assertEqual(result['maps'], 1)
            self.assertEqual(result['csf'], 1)
            self.assertTrue((Path(temp) / 'out' / 'maps.csv').exists())
            self.assertTrue((Path(temp) / 'out' / 'csf_labels.csv').exists())

    def test_failed_scan_never_replaces_previous_outputs(self):
        with TemporaryDirectory() as temp:
            root, out = Path(temp) / 'packs', Path(temp) / 'out'
            pack = root / '001'
            pack.mkdir(parents=True)
            out.mkdir()
            previous = {out / name: name.encode() for name in ('maps.csv','summary.json','csf_labels.csv')}
            for path, data in previous.items():
                path.write_bytes(data)
            for problem in ('empty','broken.map','broken.csf'):
                with self.subTest(problem=problem):
                    if problem != 'empty':
                        (pack / 'good.map').write_bytes(b'[Map]\nSize=0,0,60,60\n')
                        (pack / problem).write_bytes(csf_bytes([('Brief:1',['abc'])])[:-1])
                    errors = StringIO()
                    with redirect_stderr(errors), self.assertRaises(SystemExit) as failure:
                        ps.main(['--packs',str(root),'--out',str(out)])
                    self.assertNotEqual(failure.exception.code, 0)
                    self.assertIn('no maps' if problem == 'empty' else problem, errors.getvalue())
                    self.assertNotIn('good.map', errors.getvalue())
                    self.assertEqual({p:p.read_bytes() for p in out.iterdir()}, previous)
                    if problem != 'empty':
                        (pack / problem).unlink()

    def test_publication_rolls_back_after_late_io_error(self):
        with TemporaryDirectory() as temp:
            root, out = Path(temp) / 'packs', Path(temp) / 'out'
            pack = root / '001'
            pack.mkdir(parents=True)
            (pack / 'example.map').write_bytes(b'[Map]\nSize=0,0,60,60\n')
            out.mkdir()
            (out / 'maps.csv').write_bytes(b'old index')
            replace = Path.replace

            def fail_last(source, dest):
                if dest == out / 'summary.json':
                    raise PermissionError('locked file')
                return replace(source, dest)

            with patch.object(Path, 'replace', fail_last), self.assertRaisesRegex(PermissionError,'locked file'):
                ps.survey(root, out)
            self.assertEqual(list(out.iterdir()), [out / 'maps.csv'])
            self.assertEqual((out / 'maps.csv').read_bytes(), b'old index')

    def test_text_actions_use_only_same_pack_csf(self):
        # Identical maps can come with different translations or no CSF at all.
        data = (b'[Map]\nSize=0,0,60,60\n[Actions]\n'
                b'a=2,11,4,A01b,0,0,0,0,A,11,4,A01b,0,0,0,0,A\n'
                b'b=1,103,4,COOP:Timer,0,0,0,0,A\n'
                b'c=1,80,1,unrelated,0,0,0,0,A\n')
        with TemporaryDirectory() as temp:
            root, out = Path(temp) / 'packs', Path(temp) / 'out'
            for folder in ('first', 'second', 'third'):
                pack = root / folder
                pack.mkdir(parents=True)
                (pack / 'sov01t.map').write_bytes(data)
            (root / 'first' / 'ra2.csf').write_bytes(csf_bytes([
                ('A01b', ['保护雷达']), ('COOP:Timer', ['援军到达前']),
                ('unrelated', ['无关']), ('brief:sov01', ['目标一\n目标二'])]))
            (root / 'second' / 'RA2.CSF').write_bytes(csf_bytes([
                ('a01B', ['Hold the radar']), ('mission:goal', ['Goal'])]))
            ps.survey(root, out)
            summary = json.loads((out / 'summary.json').read_text(encoding='utf-8'))
            with (out / 'csf_labels.csv').open(encoding='utf-8-sig', newline='') as f:
                labels = [(r['包'], r['标签'], r['文本']) for r in csv.DictReader(f)]
            with (out / 'maps.csv').open(encoding='utf-8-sig', newline='') as f:
                self.assertEqual([r['文字提示动作'] for r in csv.DictReader(f)], ['2'] * 3)
        self.assertEqual(summary['failures'], [])
        self.assertEqual(summary['text_actions'], {
            '11': dict(exact=2, case_only=2, unmatched=0, no_csf=2),
            '103': dict(exact=1, case_only=0, unmatched=1, no_csf=1),
        })
        self.assertEqual(summary['csf_labels'], 5)
        self.assertEqual(labels, [
            ('first', 'A01b', '保护雷达'), ('first', 'COOP:Timer', '援军到达前'),
            ('first', 'brief:sov01', '目标一\n目标二'), ('second', 'a01B', 'Hold the radar'),
            ('second', 'mission:goal', 'Goal'),
        ])


if __name__ == '__main__':
    unittest.main()

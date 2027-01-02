"""Campaign recorder, run metadata, read failures and lifecycle."""

import csv
from pathlib import Path
import struct
import tempfile
from unittest.mock import patch

from ra2map.publication import digest, write_manifest
from ra2map.recording.identity import identify_entry, metadata_path, read_metadata
from ra2map import live as l
from ra2map import live_details as d, live_report, trace

from tests.live_support import LiveTestCase, record, fixture


class LiveTest(LiveTestCase):
    def test_recording_identity_keeps_entry_distinct_from_observed_rules(self):
        self.expanded()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            game,logs = root/'installed',root/'logs'
            game.mkdir()
            logs.mkdir()
            entry = game/'ALL01T.MAP'
            entry.write_bytes(b'[Basic]\nName=Example\n[Structures]\n0=French House,GTGCAN,256\n')
            write_manifest(game,1,'rich-defense',entry.name)
            self.assertIsNone(identify_entry(game,'../ALL01T.MAP',root))
            logger = l.Recorder(logs,game=game,revision='abc')
            try:
                snapshot,extra = l.capture(self.detailed)
                logger.record(snapshot,extra)
                path = Path(logger.file.name).with_suffix('.r2log')
                info = read_metadata(path)
                self.assertEqual(info['recorder_commit'],'abc')
                self.assertEqual(info['first_frame'],150)
                self.assertEqual(info['entry']['variant'],'rich-defense')
                self.assertEqual(info['entry']['sha256'],digest(entry))
                self.assertEqual(info['entry']['structures'],{'GTGCAN':1})
                self.assertFalse(info['entry_is_evidence_of_loaded_save'])
                self.assertTrue(extra.rules)
                self.assertEqual(info['observed_rules'],extra.rules)
                entry.write_bytes(b'changed after startup')
                self.change(l.FRAME,0,151)
                snapshot,extra = l.capture(self.detailed)
                extra.rules['later'] = 'new rule'
                logger.record(snapshot,extra)
                updated = read_metadata(path)
                self.assertEqual(updated['entry'],info['entry'])
                self.assertEqual(updated['observed_rules']['later'],'new rule')
            finally:
                logger.close()
            metadata_path(path).write_text('{',encoding='utf8')
            self.assertEqual(read_metadata(path),{})
            metadata_path(path).unlink()
            self.assertEqual(read_metadata(path),{})
            self.assertEqual(len(list(live_report.replay(path))),2)

    def test_metadata_error_does_not_interrupt_recording(self):
        self.expanded()
        with tempfile.TemporaryDirectory() as tmp:
            logger = l.Recorder(Path(tmp))
            try:
                with patch.object(l,'save_metadata',side_effect=OSError('simulated')):
                    status = logger.record(*l.capture(self.detailed))
                self.assertIn('版本记录失败',status)
                path = Path(logger.file.name).with_suffix('.r2log')
            finally:
                logger.close()
            self.assertEqual(len(list(live_report.replay(path))),1)

    def test_details_and_replay(self):
        self.expanded()
        with tempfile.TemporaryDirectory() as tmp:
            logger = l.Recorder(Path(tmp))
            try:
                first, extra = l.capture(self.detailed)
                self.assertFalse(extra.errors)
                self.assertIn('58,15', extra.rules['Replace'])
                self.assertEqual(extra.rules['Loss1'], '事件48 动作4 Replace')
                self.assertEqual(extra.rules['Miners'], 'AI 条件对象 HARV 主小队 Replace')
                self.assertEqual(extra.queues[0x82000], 'HARV,HARV')
                self.assertIn('Replace', extra.links[0x30000][0])
                logger.record(first, extra)
                path = Path(logger.file.name)
                logger.failure(ValueError('引用变化'))
                logger.failure(OSError('不可读'))
                self.change(l.FRAME, 0, 154)
                self.change(0x30000, 540, 26)
                self.change(0x30000, 588, 39249)
                self.change(0x80000, 108, 360)
                self.change(0x83000, 1052, 0)
                self.change(d.FACTORIES, 16, 0)
                self.change(d.TRIGGERS, 16, 0)
                logger.record(*l.capture(self.detailed))
                self.change(l.FRAME, 0, 220)
                self.change(0x80000, 108, 0)
                self.change(0x81000, 108, 230)
                logger.record(*l.capture(self.detailed))
            finally:
                logger.close()
            with path.open(encoding='utf-8-sig', newline='') as f:
                rows = list(csv.DictReader(f))
            self.assertTrue(all(None not in row and None not in row.values() for row in rows))
            self.assertEqual(rows[1]['现金差额加支出增量'], '775')
            self.assertEqual(rows[1]['期间读取失败次数'], '2')
            self.assertEqual(rows[1]['相邻采样帧差'], '4')
            self.assertEqual(rows[2]['期间读取失败次数'], '0')
            binary = path.with_suffix('.r2log')
            samples = list(live_report.replay(binary))
            self.assertEqual(samples[0][1], first)
            self.assertNotIn((0x82000,108), samples[1][0].records)
            self.assertEqual(samples[-1][1][3][0].tracked[0].hp, 230)
            output = []
            live_report.report(binary, emit=output.append)
            text = '\n'.join(output)
            self.assertIn('在造编号相同', text)
            self.assertIn('同格 66 帧', text)
            self.assertIn('Loss1 未见实例', text)
            self.assertIn('其他净变动 +775', text)
            self.assertIn('读取失败 2 次', text)
            binary.write_bytes(binary.read_bytes()[:-1])
            frames = trace.frames(binary)
            self.assertEqual(next(frames).frame, 150)
            self.assertEqual(next(frames).frame, 154)
            with self.assertRaisesRegex(ValueError, '末尾'):
                next(frames)

    def test_optional_failure_does_not_erase_main_sample(self):
        self.expanded()
        self.change(0x82000, 76, 9999)
        self.change(0xb5000, 160, 51)
        snap, extra = l.capture(self.detailed)
        self.assertEqual(snap[3][0].progress, ['(48,47) HARV 23/54'])
        self.assertNotIn(0x82000, extra.queues)
        self.assertIn('排队=?', extra.plants[0x30000][0])
        self.assertTrue(any('生产队列' in err for err in extra.errors))
        self.assertTrue(any('小队' in err for err in extra.errors))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'optional.r2log'
            with path.open('wb') as f:
                writer = trace.Writer(f)
                writer.append(1, 150, 0, 0, extra.records, extra.errors)
                writer.append(2, 151, 0, 0, extra.records)
            failed, recovered = trace.frames(path)
            self.assertEqual(failed.warnings(), extra.errors)
            self.assertFalse(recovered.warnings())

    def test_partial_return_then_full_delivery_in_offline_replay(self):
        self.expanded()
        with tempfile.TemporaryDirectory() as tmp:
            logger = l.Recorder(Path(tmp))
            try:
                # The same wounded miner leaves with its partial load, then unloads a full one.
                for frame, x, cargo, cash, mission in (
                        (4269, 46, 34, 40200, 7), (4364, 46, 34, 40200, 2),
                        (4698, 51, 34, 40200, 10), (5184, 46, 40, 41200, 7),
                        (5253, 46, 0, 42200, 16)):
                    self.change(l.FRAME, 0, frame)
                    self.change(0x80000, 108, 250)
                    self.change(0x80000, 136, x*256)
                    self.change(0x80000, 152, mission)
                    struct.pack_into('<4f', self.data[0x80000], 660, cargo, 0, 0, 0)
                    self.change(0x30000, 588, cash)
                    snap, extra = l.capture(self.detailed)
                    self.assertEqual(snap[3][0].tracked[0].ore_candidate, cargo)
                    self.assertIn(f'矿槽参考={cargo}/0/0/0', extra.links[0x30000][0])
                    logger.record(snap, extra)
                path = Path(logger.file.name).with_suffix('.r2log')
            finally:
                logger.close()
            lines = []
            live_report.report(path, miner=41, emit=lines.append)
            self.assertTrue(any('34→34' in line and line.endswith('增量 0') for line in lines))
            self.assertTrue(any('40→0' in line and line.endswith('增量 1000') for line in lines))

    def test_disk_pressure_keeps_summary(self):
        self.expanded()
        with tempfile.TemporaryDirectory() as tmp, patch('ra2map.live.shutil.disk_usage') as disk:
            disk.return_value.free = 1024
            logger = l.Recorder(Path(tmp))
            try:
                status = logger.record(*l.capture(self.detailed))
                path = Path(logger.file.name)
            finally:
                logger.close()
            self.assertIn('空间不足', status)
            self.assertFalse(path.with_suffix('.r2log').exists())
            self.assertIn('Russians', path.read_text(encoding='utf-8-sig'))

    def test_loading_excluded_and_read_span_preserved(self):
        self.expanded()
        self.change(l.FRAME, 0, 0)
        self.assertIsNone(l.capture(self.detailed)[0])
        frames = iter((210, 212))
        def read(address, size):
            if address == l.FRAME:
                return struct.pack('<I', next(frames))
            return self.detailed(address, size)
        snap, extra = l.capture(read)
        self.assertEqual((snap[0], extra.span), (210, 2))
        self.assertEqual(l.number(extra.records[l.FRAME, 4]), 210)

    def test_production_is_separate_from_units_in_play(self):
        frame, _, mission, (side,) = l.sample(self.read)
        self.assertEqual((frame, mission, side.name, side.cash), (150, 'ALL01T.MAP', 'Russians House', 38500))
        self.assertEqual(side.miners, ['HARV(48,47)'])
        self.assertEqual(side.vehicles, {'HARV': 1})
        self.assertEqual(side.factories, ['NAWEAP(48,47) HARV'])
        self.assertEqual(side.progress, ['(48,47) HARV 23/54'])
        self.change(0x83000, 1052, 0)
        side = l.sample(self.read)[3][0]
        self.assertEqual(side.vehicles, {'HARV': 2})
        self.assertEqual(side.factories, ['NAWEAP(48,47) 空闲'])
        self.change(0x80000, 108, 0)
        self.change(0x81000, 136, 0)
        self.assertFalse(l.sample(self.read)[3][0].miners)

    def test_non_campaign_skipped_before_object_reads(self):
        for mode in (1, 2, 3, 4, 5):
            self.data = {l.MODE: record(4, {0: mode})}
            self.assertIsNone(l.sample(self.read))

    def test_watcher_can_start_before_game(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(l.CampaignProcess, 'find', return_value=None):
            directory = Path(tmp)
            def stop(_):
                self.assertIn('等待原版 RA2', (directory/'状态.txt').read_text(encoding='utf-8'))
                (directory/'stop').touch()
            with patch.object(l.time, 'sleep', side_effect=stop):
                l.watch(None, directory)
            self.assertFalse(list(directory.glob('*.r2log')))

    def test_status_requires_both_live_lock_and_recent_heartbeat(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            status = folder/'状态.txt'
            status.write_text('等待原版 RA2 启动',encoding='utf8')
            self.assertFalse(l.watcher_status(folder)[0])
            with patch.object(l,'watcher_locked',return_value=True):
                self.assertEqual(l.watcher_status(folder),(True,'等待原版 RA2 启动'))
                with patch.object(l.time,'time',return_value=status.stat().st_mtime+11):
                    self.assertFalse(l.watcher_status(folder)[0])
                (folder/'stop').touch()
                self.assertFalse(l.watcher_status(folder)[0])

    def test_miner_damage_and_consecutive_factory_orders(self):
        self.change(0x80000,16,41)
        self.change(0x80000,152,10)
        self.change(0x81000,16,42)
        struct.pack_into('<4f', self.data[0x80000], 660, 23.0, 0.0, 0.0, 0.0)
        with tempfile.TemporaryDirectory() as tmp:
            logger = l.Recorder(Path(tmp))
            try:
                logger.record(l.sample(self.read))
                path = Path(logger.file.name)
                self.change(l.FRAME,0,151)
                self.change(0x80000,136,50*256+128)
                logger.record(l.sample(self.read))  # Moving alone is not a damage event.
                self.change(l.FRAME,0,152)
                self.change(0x80000,108,301)
                logger.record(l.sample(self.read))
                self.change(l.FRAME,0,153)
                self.change(0x81000,16,43)
                logger.record(l.sample(self.read))
            finally:
                logger.close()
            with path.open(encoding='utf-8-sig', newline='') as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(rows[2]['矿车跟踪'],'HARV#41(50,47) HP=301 任务=10 矿量参考=23')
            self.assertIn('HARV#43',rows[3]['在造车辆编号'])
            events = path.with_suffix('.txt').read_text(encoding='utf-8-sig')
            self.assertNotIn('第151帧',events)
            self.assertIn('第152帧',events)
            self.assertIn('第153帧',events)

    def test_refinery_is_distinct_from_factory(self):
        self.data[0x91000] = record(100,{0:l.BUILDING_TYPE,36:'NAREFN'})
        self.change(0x83000,1052,0)
        side = l.sample(self.read)[3][0]
        self.assertEqual(side.refineries,['NAREFN(48,47) HP=500'])
        self.assertEqual(side.factories,[])

    def test_missing_player_and_unverified_image(self):
        self.change(l.PLAYER, 0, 0)
        self.assertIsNone(l.sample(self.read))
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'game.exe').write_bytes(b'other')
            with self.assertRaises(ValueError):
                l.game_image(tmp)

    def test_inconsistent_samples_rejected(self):
        for address, offset, value in ((l.UNITS, 16, 999999), (0x82000, 104, 0x10000),
                                       (0x82000, 36, 55), (0x90000, 0, 0)):
            with self.subTest(address=address, offset=offset):
                self.data = fixture()
                self.change(address, offset, value)
                with self.assertRaises(ValueError):
                    l.sample(self.read)

    def test_pause_reload_and_zero_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            logger = l.Recorder(directory)
            try:
                start = l.sample(self.read)
                logger.record(start)
                logger.record(start)
                first = Path(logger.file.name)
                logger.record((151, start[1], start[2], [l.Side('Russians House', 0)]))
                logger.record(start)
                self.assertNotEqual(first, Path(logger.file.name))
                logger.record(None)
                self.assertIsNone(logger.file)
            finally:
                logger.close()
            with first.open(encoding='utf-8-sig', newline='') as f:
                rows = list(csv.DictReader(f))
            self.assertEqual([r['在场矿车'] for r in rows], ['1', '0'])
            self.assertEqual([r['重工数'] for r in rows], ['1', '0'])
            self.assertIn('23/54', rows[0]['重工进度'])
            self.assertIn('无重工', first.with_suffix('.txt').read_text(encoding='utf-8-sig'))
